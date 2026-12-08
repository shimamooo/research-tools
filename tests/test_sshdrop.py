"""Tests for dropping files on SSH terminals (sshdrop.py, sshdropd.py, xdnd.py).

Run with the system Python in an X11 desktop session:
    /usr/bin/python3 tests/test_sshdrop.py

Safe to run on your own desktop: nothing is dragged, dropped, copied or pasted. The X part
uses two invisible windows of its own and a selection no other program uses.
"""

import os
import struct
import sys
import tempfile

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRATCH = tempfile.mkdtemp(prefix="arc-sshdrop-test-")
os.environ["SSHDROP_FOLDERS"] = os.path.join(SCRATCH, "ssh-folders.json")

from advanced_right_click import sshdrop, sshdropd, xdnd  # noqa: E402

failures = []


def check(cond, label):
    print(("ok   " if cond else "FAIL ") + label)
    if not cond:
        failures.append(label)


# ---------------------------------------------------------------------- ssh command lines
print("== ssh command lines")
check(sshdrop.parse_ssh(["ssh", "me@box"]) == ("me@box", []), "plain login")
check(sshdrop.parse_ssh(["/usr/bin/ssh", "-p", "2222", "-A", "box"]) == ("box", ["-p", "2222"]),
      "port option kept, others skipped")
check(sshdrop.parse_ssh(["ssh", "-lme", "-ifile", "box", "ls"]) == ("box", ["-l", "me", "-i", "file"]),
      "joined option values")
check(sshdrop.parse_ssh(["ssh", "-G", "box"]) is None, "ssh -G logs in nowhere")
check(sshdrop.parse_ssh(["bash"]) is None, "not ssh")

# ---------------------------------------------------------------------- dragged data
print("== dragged data")
a = os.path.join(SCRATCH, "a b.png")
b = os.path.join(SCRATCH, "c.txt")
for f in (a, b):
    open(f, "w").close()
uri_a, uri_b = "file://" + a.replace(" ", "%20"), "file://" + b
listing = f"{uri_a}\r\n# a comment\r\n{uri_b}\r\n".encode()
check(sshdropd.local_paths(listing) == [a, b], "uri-list of local files")
check(sshdropd.local_paths(b"https://example.com/x.png\r\n") is None, "a web link is not a file")
check(sshdropd.local_paths(f"{uri_a}\r\nfile:///no/such/file\r\n".encode()) is None,
      "a missing file means: not ours")
check(sshdropd.local_paths(b"file://otherhost/x\r\n") is None, "a file on another host")
check(sshdropd.local_paths(f"{uri_a}\n{os.path.basename(a)}".encode("utf-16-le"),
                           "text/x-moz-url") == [a], "Chromium's text/x-moz-url (UTF-16)")
check(sshdropd.local_paths(f"{uri_b}\nc.txt".encode(), "_NETSCAPE_URL") == [b],
      "_NETSCAPE_URL")
check(sshdropd.local_paths(b"") is None and sshdropd.local_paths(None) is None, "nothing")
check(sshdropd.quoted(["/x/a b", "/y"]) == "'/x/a b' /y", "pasted paths are shell-quoted")

# ---------------------------------------------------------------------- VS Code resources
print("== VS Code drop data")


def unpickle(data):
    size, count = struct.unpack_from("<II", data)
    out, off = {}, 8
    for _ in range(count):
        pair = []
        for _ in range(2):
            n, = struct.unpack_from("<i", data, off)
            off += 4
            pair.append(data[off:off + 2 * n].decode("utf-16-le"))
            off += 2 * n + (-2 * n % 4)
        out[pair[0]] = pair[1]
    return size == len(data) - 4 and off == len(data), out


items = {"resourceurls": '["vscode-remote://ssh-remote+box/home/me/a.png"]', "x": "odd"}
data = sshdropd.web_custom_data(items)
whole, back = unpickle(data)
check(whole and back == items, "web custom data reads back")
check(len(data) % 4 == 0, "web custom data is padded to 4 bytes")

# ---------------------------------------------------------------------- covering a window
print("== the visible part of a window")
check(sshdropd.subtract([(0, 0, 100, 100)], (200, 0, 10, 10)) == [(0, 0, 100, 100)],
      "a window elsewhere cuts nothing")
check(sshdropd.subtract([(0, 0, 100, 100)], (-5, -5, 200, 200)) == [], "a window on top of all")
parts = sshdropd.subtract([(0, 0, 100, 100)], (20, 20, 10, 10))
check(sum(w * h for _x, _y, w, h in parts) == 100 * 100 - 10 * 10, "a hole in the middle")
check(not sshdropd.inside(parts, 25, 25) and sshdropd.inside(parts, 5, 5)
      and sshdropd.inside(parts, 35, 25), "points in and out of the hole")

# ---------------------------------------------------------------------- X connection
print("== X connection")
display = Gdk.Display.get_default()
if display is None or type(display).__name__ != "X11Display":
    print("skip (no X11 display)")
else:
    x = xdnd.Connection(display.get_name())
    owner, asker = x.new_window(), x.new_input_window()
    x.set(asker, "ARC_TEST_LIST", "ATOM", [x.atom("text/uri-list"), x.atom("UTF8_STRING")])
    check([x.name(v) for v in x.window_ids(asker, "ARC_TEST_LIST")]
          == ["text/uri-list", "UTF8_STRING"], "atom list property")
    x.set(asker, "ARC_TEST_TEXT", "UTF8_STRING", "héllo".encode())
    check(x.text(asker, "ARC_TEST_TEXT") == "héllo", "text property")
    check(x.exists(asker) and not x.exists(0x1FFFFF), "whether a window exists")
    check(x.geometry(asker) is not None, "window geometry")
    big = b"0123456789" * 50_000

    def provide(target):
        if target is None:
            return ["text/plain"]
        return ("text/plain", big) if target == "text/plain" else None
    x.own(owner, "ARC_TEST_SELECTION", provide)
    got = {}
    loop = GLib.MainLoop()

    def done(value):
        got["value"] = value
        loop.quit()
    x.convert(asker, "ARC_TEST_SELECTION", "text/plain", 0, done)
    GLib.timeout_add(5000, loop.quit)
    loop.run()
    value = got.get("value")
    check(value == big, f"selection read back ({len(value or b'')} of {len(big)} bytes)")
    got.clear()
    x.convert(asker, "ARC_TEST_SELECTION", "image/png", 0, done)
    GLib.timeout_add(5000, loop.quit)
    loop.run()
    check("value" in got and got["value"] is None, "a type the owner lacks gives nothing")
    x.disown("ARC_TEST_SELECTION")
    x.destroy(owner)
    x.destroy(asker)
    x.flush()

print()
if failures:
    print(f"{len(failures)} FAILED:", *failures, sep="\n  ")
    sys.exit(1)
print("all passed")
