"""Files dropped on an SSH terminal go to that machine: the background service.

Every terminal window and VS Code window gets an XdndProxy, so the drag-and-drop messages
meant for it come here first. They are passed on to the window as they are, with one
exception: files dropped on a terminal (or VS Code) that is logged in to another machine over
SSH. Those are copied there with rsync (see sshdrop.py), and the window then gets a drop of
the copies, so the terminal pastes the paths they have on that machine. This works the same
whatever the files are dragged from: Files, a browser, the taildrop shelf, a screenshot...

Hold Ctrl while dropping to drop the files as they are. VS Code pastes only the first file of
a drop; the paths of the others are pasted after it (Ctrl+Shift+V into its terminal).

    python3 -m advanced_right_click.sshdropd        (run by advanced-sshdrop.service)
"""

from __future__ import annotations

import fcntl
import json
import os
import re
import shlex
import signal
import struct
import sys
import threading
import time
from pathlib import Path, PurePosixPath
from urllib.parse import quote, unquote, urlparse

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

from . import sshdrop, xdnd  # noqa: E402
from .sshdrop import log  # noqa: E402

CANDIDATES = sshdrop.TERMINAL_CLASSES | sshdrop.VSCODE_CLASSES
COPY = "XdndActionCopy"
CLIENT_BITS = 0x1FFFFF   # the per-connection part of an X window id
DEBUG = bool(os.environ.get("SSHDROP_DEBUG"))


# How dragged files can come: a list of URIs, or (Chromium apps, VS Code's Explorer) one URL
# followed by its title, in UTF-16 or UTF-8.
FILE_TYPES = ("text/uri-list", "text/x-moz-url", "_NETSCAPE_URL")


def local_paths(data: bytes | None, kind: str = "text/uri-list") -> list[str] | None:
    """The local files in dragged data of a FILE_TYPES kind, or None if it holds anything
    else (a web link, say)."""
    if not data:
        return None
    if kind == "text/uri-list":
        lines = data.decode(errors="replace").splitlines()
    else:
        text = data.decode("utf-16" if kind == "text/x-moz-url" else "utf-8", errors="replace")
        lines = text.replace("\0", "").splitlines()[:1]
    paths = []
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        u = urlparse(line)
        if u.scheme != "file" or u.netloc not in ("", "localhost"):
            return None
        path = unquote(u.path)
        if not os.path.exists(path):
            return None
        paths.append(path)
    return paths or None


def subtract(rects, cut):
    """The parts of rects (x, y, w, h) outside cut."""
    cx, cy, cw, ch = cut
    out = []
    for x, y, w, h in rects:
        if x >= cx + cw or cx >= x + w or y >= cy + ch or cy >= y + h:
            out.append((x, y, w, h))
            continue
        top, bottom = max(y, cy), min(y + h, cy + ch)
        if cy > y:
            out.append((x, y, w, cy - y))
        if cy + ch < y + h:
            out.append((x, cy + ch, w, y + h - cy - ch))
        if cx > x:
            out.append((x, top, cx - x, bottom - top))
        if cx + cw < x + w:
            out.append((cx + cw, top, x + w - cx - cw, bottom - top))
    return [r for r in out if r[2] > 0 and r[3] > 0]


def inside(rects, px, py) -> bool:
    return any(x <= px < x + w and y <= py < y + h for x, y, w, h in rects)


def web_custom_data(items: dict) -> bytes:
    """Chromium's chromium/x-web-custom-data: a base::Pickle of type -> text (types in
    lowercase, as Chromium keeps them)."""
    body = bytearray(struct.pack("<I", len(items)))
    for text in (t for pair in items.items() for t in pair):
        data = text.encode("utf-16-le")
        body += struct.pack("<i", len(data) // 2) + data
        body += bytes(-len(body) % 4)
    return struct.pack("<I", len(body)) + bytes(body)


def quoted(paths) -> str:
    return " ".join(shlex.quote(str(p)) for p in paths)


class Proxied:
    """A terminal or VS Code window, and the proxy window its drag messages come to."""

    def __init__(self, target: int, proxy: int, classes: set):
        self.target, self.proxy = target, proxy
        self.app = "vscode" if classes & sshdrop.VSCODE_CLASSES else "terminal"
        self.drag = None          # the drag over it now
        self.bypassed = False     # its proxy is off for a drag that started in the window
        self.covered = False      # the proxy is over the window, for a GTK 4 drag (see cover)


class Drag:
    def __init__(self, source: int, named: int):
        self.source = source
        self.named = named        # the window the source talks to: ours (Chromium) or the real one
        self.ignored = False      # a drag inside the app itself, kept away from the window
        self.types: list[str] = []
        self.pos = (0, 0)
        self.time = 0
        self.after = None         # called with the target's answer to a passed-on drop


class Service:
    def __init__(self, display_name: str):
        self.x = xdnd.Connection(display_name)
        self.x.handlers.append(self.event)
        self.windows: dict[int, Proxied] = {}
        self.proxies: dict[int, Proxied] = {}
        self.others: set[int] = set()       # windows that aren't terminals
        self.source = self.x.new_window()   # the source of our own drops
        self.outgoing = None
        self.waiting = []
        self.x.watch(self.x.root, xdnd.PROPERTY_CHANGE_MASK)
        self.rescan()
        GLib.timeout_add_seconds(3, lambda: self.rescan() or True)

    # ------------------------------------------------------------------ windows
    def rescan(self):
        clients = set(self.x.window_ids(self.x.root, "_NET_CLIENT_LIST"))
        for target in list(self.windows):
            if target not in clients:
                self.forget(target)
        self.others &= clients
        for target in clients - set(self.windows) - self.others:
            self.consider(target)

    def consider(self, target: int):
        _typ, _fmt, wm_class = self.x.get(target, "WM_CLASS")
        classes = {c.lower() for c in (wm_class or b"").decode(errors="replace").split("\0")
                   if c}
        if not classes & CANDIDATES:
            self.others.add(target)
            return
        self.x.watch(target, xdnd.PROPERTY_CHANGE_MASK | xdnd.STRUCTURE_NOTIFY_MASK)
        if not self.x.window_ids(target, "XdndAware"):
            return   # it may take drops later: XdndAware changing brings us back
        current = self.x.window_ids(target, "XdndProxy")
        if current and current[0] not in self.proxies and self.x.exists(current[0]):
            return   # someone else's proxy: leave it alone
        proxy = self.x.new_input_window()
        self.x.set(proxy, "XdndAware", "ATOM", [xdnd.XDND_VERSION])
        self.x.set(proxy, "XdndProxy", "WINDOW", [proxy])
        self.x.set(target, "XdndProxy", "WINDOW", [proxy])
        self.x.flush()
        entry = Proxied(target, proxy, classes)
        self.windows[target] = self.proxies[proxy] = entry

    def forget(self, target: int):
        entry = self.windows.pop(target, None)
        if entry:
            self.proxies.pop(entry.proxy, None)
            self.unproxy(entry)
            self.x.destroy(entry.proxy)
            self.x.flush()

    def unproxy(self, entry: Proxied):
        if self.x.window_ids(entry.target, "XdndProxy") == [entry.proxy]:
            self.x.delete(entry.target, "XdndProxy")

    def quit(self):
        for entry in list(self.windows.values()):
            self.unproxy(entry)
        self.x.x.XSync(self.x.dpy, 0)
        Gtk.main_quit()
        return False

    # ------------------------------------------------------------------ events
    def event(self, ev):
        if ev.type == xdnd.CLIENT_MESSAGE:
            cm = ev.xclient
            kind, data = self.x.name(cm.message_type), list(cm.l)
            if DEBUG and kind.startswith("Xdnd"):
                log("msg", kind, hex(cm.window), [hex(v & 0xFFFFFFFF) for v in data])
            if cm.window == self.source:
                self.our_drop_answer(kind, data)
            elif cm.window in self.windows:   # GTK and Qt sources name the real window
                self.relay(self.windows[cm.window], kind, data, cm.window)
            elif cm.window in self.proxies:   # Chromium sources name the proxy; and answers
                self.relay(self.proxies[cm.window], kind, data, cm.window)
        elif ev.type == xdnd.PROPERTY_NOTIFY:
            pe = ev.xproperty
            if pe.window == self.x.root and pe.atom == self.x.atom("_NET_CLIENT_LIST"):
                self.rescan()
            elif pe.atom == self.x.atom("XdndAware") and pe.window not in self.windows:
                self.consider(pe.window)
        elif ev.type == xdnd.DESTROY_NOTIFY:
            self.forget(ev.xdestroywindow.window)

    def to_target(self, entry, kind, data):
        """Pass a message on to the window, as if the proxy were the drag's source."""
        self.x.send(entry.target, kind, [entry.proxy] + data[1:])

    def to_source(self, entry, kind, data):
        """Pass the window's answer on to the drag's source, naming the window the source
        thinks it is talking to."""
        if entry.drag:
            self.x.send(entry.drag.source, kind, [entry.drag.named] + data[1:])

    def relay(self, entry: Proxied, kind: str, data: list, named: int):
        drag = entry.drag
        if kind == "XdndEnter":
            drag = entry.drag = Drag(data[0], named)
            if (drag.source & ~CLIENT_BITS) == (entry.target & ~CLIENT_BITS):
                # A drag inside the app (VS Code moving a tab, say), which Chromium sends
                # through the proxy too. Nothing goes on to the window, or it would see an
                # outside drag, then a late Leave that ends its own; the proxy is taken off,
                # so from the next move on the app talks to itself.
                drag.ignored = True
                self.bypass(entry)
                return
            types = [a for a in data[2:5] if a]
            if data[1] & 1:   # more than three types: they are listed on the source window
                types = self.x.window_ids(drag.source, "XdndTypeList")
                self.x.set(entry.proxy, "XdndTypeList", "ATOM", types)
            actions = self.x.window_ids(drag.source, "XdndActionList")
            if actions:
                self.x.set(entry.proxy, "XdndActionList", "ATOM", actions)
            drag.types = [self.x.name(a) for a in types]
            self.to_target(entry, kind, data)
        elif drag is None:
            return
        elif drag.ignored:
            if kind == "XdndDrop":   # let go before it moved on: nothing was dropped here
                self.to_source(entry, "XdndFinished", [0, 0, 0, 0, 0])
            if kind in ("XdndDrop", "XdndLeave"):
                entry.drag = None
        elif kind == "XdndPosition":
            drag.pos, drag.time = (data[2] >> 16, data[2] & 0xFFFF), data[3]
            self.to_target(entry, kind, data)
        elif kind == "XdndStatus":
            self.to_source(entry, kind, data)
        elif kind == "XdndLeave":
            self.to_target(entry, kind, data)
            entry.drag = None
            if entry.covered:
                self.uncover(entry)
            else:
                self.cover(entry)
        elif kind == "XdndDrop":
            if entry.covered:
                self.uncover(entry)
            self.dropped(entry, drag, data)
        elif kind == "XdndFinished":
            self.to_source(entry, kind, data)
            entry.drag = None
            if drag.after:
                drag.after(bool(data[1] & 1))

    def bypass(self, entry: Proxied):
        """Take the proxy off until the mouse button is up (Chromium looks for it again on
        every move, so the rest of the drag goes to the window itself)."""
        if entry.bypassed:
            return
        entry.bypassed = True
        self.unproxy(entry)
        self.x.flush()

        def check():
            if self.x.pointer()[2] & xdnd.BUTTON_MASKS:
                return True
            entry.bypassed = False
            if entry.target in self.windows and self.x.exists(entry.target):
                self.x.set(entry.target, "XdndProxy", "WINDOW", [entry.proxy])
                self.x.flush()
            return False
        GLib.timeout_add(150, check)

    def visible(self, target: int) -> list:
        """The parts of a window that show (root coordinates): without its client-side
        shadow, and without the windows stacked above it."""
        geo = self.x.geometry(target)
        if not geo:
            return []

        def shown(window, geo):
            x, y, w, h = geo
            ext = self.x.window_ids(window, "_GTK_FRAME_EXTENTS")
            if len(ext) == 4:   # left, right, top, bottom
                x, y, w, h = x + ext[0], y + ext[2], w - ext[0] - ext[1], h - ext[2] - ext[3]
            return x, y, w, h
        rects = [shown(target, geo)]
        stacking = self.x.window_ids(self.x.root, "_NET_CLIENT_LIST_STACKING")
        desktop = self.x.window_ids(self.x.root, "_NET_CURRENT_DESKTOP")
        hidden = self.x.atom("_NET_WM_STATE_HIDDEN")
        for above in stacking[stacking.index(target) + 1:] if target in stacking else []:
            on = self.x.window_ids(above, "_NET_WM_DESKTOP")
            if hidden in self.x.window_ids(above, "_NET_WM_STATE") or \
                    (on and desktop and on[0] not in (desktop[0], 0xFFFFFFFF)):
                continue
            top = self.x.top_level(above)
            geo = self.x.geometry(top)
            if geo:
                rects = subtract(rects, geo if top != above else shown(above, geo))
        return rects

    def cover(self, entry: Proxied):
        """GTK 4 drag sources look for a proxy only when the pointer comes to a new window
        (gdk_x11_drag_find_surface), so after one move they talk to the window itself. When
        a drag leaves the proxy with the pointer still over the window and the button still
        down, that is what happened: the proxy is put over the window, a new window under
        the pointer, and the drag comes back to it. It goes away on the drop, when the
        drag leaves, or when the button is let go."""
        px, py, mask = self.x.pointer()
        if not mask & xdnd.BUTTON_MASKS or entry.bypassed:
            return
        rects = self.visible(entry.target)
        if not inside(rects, px, py):
            return
        if DEBUG:
            log("covering", hex(entry.target), rects)
        entry.covered = True
        self.x.cover(entry.proxy, rects)

        def check():
            if not entry.covered:
                return False
            if self.x.pointer()[2] & xdnd.BUTTON_MASKS:
                return True
            GLib.timeout_add(300, lambda: entry.covered and self.uncover(entry) or False)
            return False
        GLib.timeout_add(100, check)

    def uncover(self, entry: Proxied):
        entry.covered = False
        self.x.uncover(entry.proxy)

    # ------------------------------------------------------------------ drops
    def dropped(self, entry: Proxied, drag: Drag, data: list):
        drag.time = data[2]
        ctrl = self.x.pointer()[2] & xdnd.CONTROL_MASK
        if DEBUG:
            log("drop of", drag.types, "ctrl" if ctrl else "")
        kind = next((t for t in FILE_TYPES if t in drag.types), None)
        if not kind or ctrl:
            self.to_target(entry, "XdndDrop", data)
            return

        def got(uri_list):
            if entry.drag is not drag:
                return
            paths = local_paths(uri_list, kind)
            target = sshdrop.drop_target(entry.target) if paths else None
            if DEBUG:
                log("uri-list", uri_list[:300] if uri_list else uri_list,
                    "->", target and (target.kind, target.remote and target.remote.key))
            if not paths or target.kind == "local":
                if paths and entry.app == "vscode" and len(paths) > 1:
                    drag.after = lambda ok: ok and self.paste_rest(entry, paths, drag.time)
                self.to_target(entry, "XdndDrop", data)
                return
            # Ours: the window forgets this drag, the source hears it went well.
            self.to_target(entry, "XdndLeave", [0, 0, 0, 0, 0])
            self.to_source(entry, "XdndFinished", [0, 1, self.x.atom(COPY), 0, 0])
            entry.drag = None
            GLib.idle_add(self.send_over, entry, target, paths, drag.pos, drag.time)
        self.x.convert(entry.proxy, "XdndSelection", kind, drag.time, got)

    def send_over(self, entry: Proxied, target, paths: list[str], pos, when):
        """Copy the files to the SSH machine, then drop the copies on the window."""
        remote = target.remote
        if target.kind == "ask":
            remote = sshdrop.ask_where(None, target, len(paths))
            if remote is False:
                return False
            if remote is None:   # this computer: drop the files as they are
                self.drop_on(entry, [Path(p).as_uri() for p in paths], pos, paths, when)
                return False
        folder = sshdrop.folders().get(remote.key) or sshdrop.ask_folder(None, remote)
        if not folder:
            return False
        names = f"{len(paths)} files" if len(paths) > 1 else Path(paths[0]).name
        busy = Busy(pos, f"Copying {names} to {remote.key}…")

        def work():
            try:
                sshdrop.rsync_to(remote, folder, paths)
                GLib.idle_add(done, None)
            except Exception as exc:  # noqa: BLE001 - shown to the user
                GLib.idle_add(done, str(exc))

        def done(error):
            busy.close()
            if error:
                sshdrop.show_error(None, f"Couldn't copy to {remote.key}", error)
                return False
            log(f"copied {len(paths)} to {remote.key}:{folder}")
            there = [str(PurePosixPath(folder, Path(p).name)) for p in paths]
            if entry.app == "vscode":
                # VS Code's terminal takes the copies (ResourceURLs, which it reads first);
                # its Explorer and editors still get the files themselves.
                self.drop_on(entry, [Path(p).as_uri() for p in paths], pos, there, when,
                             resources=[self.vscode_uri(entry, p) for p in there])
            else:
                self.drop_on(entry, [PurePosixPath(p).as_uri() for p in there], pos, there,
                             when)
            return False

        threading.Thread(target=work, daemon=True).start()
        return False

    # ------------------------------------------------------------------ our own drops
    def vscode_uri(self, entry: Proxied, path: str) -> str:
        """A file on the SSH machine, as VS Code names it: in a Remote-SSH window, a
        vscode-remote URI (its terminal pastes the path part either way)."""
        m = re.search(r"\[SSH: ([^\]]+)\]", self.x.text(entry.target, "_NET_WM_NAME"))
        if m:
            return f"vscode-remote://ssh-remote+{quote(m.group(1), safe='')}{quote(path)}"
        return PurePosixPath(path).as_uri()

    def drop_on(self, entry: Proxied, uris: list[str], pos, paths: list[str], when,
                resources: list[str] | None = None):
        """Drop uris on the window at pos, as a drag from here would. paths are what the
        window should paste; resources, VS Code resources for its terminal."""
        if self.outgoing:
            self.waiting.append((entry, uris, pos, paths, when, resources))
            return
        data = {"text/uri-list": ("\r\n".join(uris) + "\r\n").encode()}
        if resources:
            data["chromium/x-web-custom-data"] = web_custom_data(
                {"resourceurls": json.dumps(resources)})
        else:
            for name in ("UTF8_STRING", "text/plain;charset=utf-8", "text/plain"):
                data[name] = quoted(paths).encode()
        types = list(data)

        def provide(target):
            if target is None:
                return types
            return (target, data[target]) if target in data else None
        self.x.own(self.source, "XdndSelection", provide)
        o = self.outgoing = {"entry": entry, "stage": "position", "paths": paths,
                             "when": when, "tries": 0, "pos": pos}
        o["timer"] = GLib.timeout_add(250, self._retry_position)
        atoms = [self.x.atom(t) for t in types]
        self.x.set(self.source, "XdndTypeList", "ATOM", atoms)
        self.x.send(entry.target, "XdndEnter",
                    [self.source, (xdnd.XDND_VERSION << 24) | (len(atoms) > 3)] + atoms[:3])
        self._position()

    def _position(self):
        o = self.outgoing
        x, y = o["pos"]
        self.x.send(o["entry"].target, "XdndPosition",
                    [self.source, 0, (x << 16) | y, 0, self.x.atom(COPY)])

    def _retry_position(self):
        """Chromium answers once it has fetched the data; GTK at once. Ask a few times."""
        o = self.outgoing
        if not o or o["stage"] != "position":
            return False
        o["tries"] += 1
        if o["tries"] > 12:
            self.x.send(o["entry"].target, "XdndLeave", [self.source, 0, 0, 0, 0])
            self._our_drop_done(False)
            return False
        self._position()
        return True

    def our_drop_answer(self, kind: str, data: list):
        o = self.outgoing
        if not o or data[0] != o["entry"].target:
            return
        if kind == "XdndStatus" and o["stage"] == "position" and data[1] & 1:
            o["stage"] = "drop"
            GLib.source_remove(o["timer"])
            o["timer"] = GLib.timeout_add(6000, self._our_drop_done, False)
            self.x.send(o["entry"].target, "XdndDrop", [self.source, 0, 0, 0, 0])
        elif kind == "XdndFinished" and o["stage"] == "drop":
            GLib.source_remove(o["timer"])
            self._our_drop_done(bool(data[1] & 1))

    def _our_drop_done(self, ok: bool):
        o, self.outgoing = self.outgoing, None
        if not o:
            return False
        GLib.timeout_add(500, lambda: self.x.disown("XdndSelection") or False)
        entry, paths = o["entry"], o["paths"]
        if not ok:
            log("the window did not take the drop of the copies")
            sshdrop.notify("Copied, but the terminal didn't take the paths",
                           "Paste them yourself: they are on the clipboard.")
            Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(quoted(paths), -1)
        elif entry.app == "vscode" and len(paths) > 1:
            self.paste_rest(entry, paths, o["when"])
        if self.waiting:
            GLib.idle_add(lambda: self.drop_on(*self.waiting.pop(0)) or False)
        return False

    # ------------------------------------------------------------------ VS Code
    def paste_rest(self, entry: Proxied, paths: list[str], when: int):
        """VS Code pasted the first path (and focused its terminal): paste the others."""
        rest = paths[1:]
        Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(" " + quoted(rest), -1)
        self.x.activate(entry.target, when)
        start = time.monotonic()

        def attempt():
            if time.monotonic() - start < 0.3:   # VS Code pastes the first one asynchronously
                return True
            active = self.x.active_window()
            if active not in (None, entry.target):
                if time.monotonic() - start < 1.5:
                    return True
                sshdrop.notify(f"VS Code took 1 path; Ctrl+Shift+V pastes the other {len(rest)}")
                return False
            if sshdrop.press_keys("Control_L", "Shift_L", "v"):
                log(f"pasted {len(rest)} more paths into VS Code")
            return False
        GLib.timeout_add(50, attempt)
        return False


class Busy(Gtk.Window):
    """'Copying…' beside the drop point, once the copy takes more than a moment."""

    def __init__(self, pos, text: str):
        super().__init__(type=Gtk.WindowType.POPUP)
        self.closed = False
        label = Gtk.Label(label=text)
        label.props.margin = 10
        self.add(label)
        self.move(pos[0] + 16, pos[1] + 16)
        GLib.timeout_add(600, self._show)

    def _show(self):
        if not self.closed:
            self.show_all()
        return False

    def close(self):
        self.closed = True
        self.destroy()


def main() -> int:
    display = Gdk.Display.get_default()
    if display is None:
        print("sshdrop: can't open the display", file=sys.stderr)
        return 1   # too early in the session: the service is started again
    if type(display).__name__ != "X11Display":
        print("sshdrop: works only in an X11 session; nothing to do", file=sys.stderr)
        return 0
    runtime = os.environ.get("XDG_RUNTIME_DIR") or "/tmp"
    lock = open(os.path.join(runtime, f"advanced-sshdrop{display.get_name()}.lock"), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print("sshdrop: already running", file=sys.stderr)
        return 0
    service = Service(display.get_name())
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        GLib.unix_signal_add(GLib.PRIORITY_HIGH, sig, service.quit)
    log(f"watching drops on {len(service.windows)} terminal windows")
    Gtk.main()
    return 0


if __name__ == "__main__":
    sys.exit(main())
