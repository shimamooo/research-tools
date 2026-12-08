"""Simulated mouse/keyboard input on the capture overlay (never shown, never grabs).

Run with the system Python after installing python3-gi-cairo:
    /usr/bin/python3 tests/test_screenshot_overlay.py
"""

import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
import cairo  # noqa: E402
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

from advanced_right_click.screenshot import capture as cap  # noqa: E402
from advanced_right_click.screenshot import settings as settings_mod  # noqa: E402

W, H = 1280, 800
surf = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
fake = Gdk.pixbuf_get_from_surface(surf, 0, 0, W, H)
cap.root_size = lambda: (W, H)
cap.pointer_position = lambda: (10, 10)
cap.monitor_at = lambda x, y: (cap.Rect(0, 0, W, H), cap.Rect(0, 32, W, H - 32))
WIN = cap.WindowInfo(9, "Doc", "Editor", cap.Rect(500, 300, 400, 300), False, None)
cap.list_windows = lambda: [WIN]

from advanced_right_click.screenshot.overlay import CaptureOverlay  # noqa: E402

failures = []


def check(cond, label):
    print(("ok   " if cond else "FAIL ") + label)
    if not cond:
        failures.append(label)


def make(**kw):
    out = {}
    settings = dict(settings_mod.DEFAULTS)
    ov = CaptureOverlay(fake, 1.0, settings, lambda r: out.setdefault("done", r),
                        lambda: out.setdefault("cancel", True), **kw)
    ov.get_window = lambda: SimpleNamespace(set_cursor=lambda c: None)
    ov.queue_draw = lambda: None
    # draw once so the AIO toolbar lays itself out
    img = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    ov.img = img
    ov._draw(ov, cairo.Context(cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)))
    return ov, out


def pump():
    for _ in range(5):
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        GLib.MainContext.default().iteration(False)


def press(ov, x, y, button=1, kind=Gdk.EventType.BUTTON_PRESS):
    ov._press(ov, SimpleNamespace(x_root=x, y_root=y, button=button, type=kind, state=0))


def move(ov, x, y):
    ov._motion(ov, SimpleNamespace(x_root=x, y_root=y, state=Gdk.ModifierType.BUTTON1_MASK))


def release(ov, x, y, button=1):
    ov._release(ov, SimpleNamespace(x_root=x, y_root=y, button=button, state=0))


def key(ov, keyval, release_too=True):
    ev = SimpleNamespace(keyval=keyval, state=0)
    ov._key_press(ov, ev)
    if release_too:
        ov._key_release(ov, ev)


# 1. area drag
ov, out = make()
press(ov, 100, 100); move(ov, 200, 180); move(ov, 300, 250); release(ov, 300, 250)
pump()
r = out.get("done")
check(r and r["kind"] == "area" and r["rect"].tuple() == (100, 100, 200, 150), f"area drag {r and r['rect']}")

# 2. click on a window / on the desktop
ov, out = make()
press(ov, 600, 400); release(ov, 600, 400)
pump()
check(out.get("done", {}).get("kind") == "window", "click on a window captures it")
ov, out = make()
press(ov, 50, 700); release(ov, 50, 700)
pump()
check(out.get("done", {}).get("kind") == "fullscreen", "click on the desktop captures the screen")

# 3. shift → square
ov, out = make()
press(ov, 100, 100)
key(ov, Gdk.KEY_Shift_L, release_too=False)
move(ov, 300, 180); release(ov, 300, 180)
pump()
rr = out.get("done", {}).get("rect")
check(rr is not None and rr.w == rr.h == 200, f"shift square {rr}")

# 4. space moves the selection while dragging
ov, out = make()
press(ov, 100, 100); move(ov, 200, 200)
ov._key_press(ov, SimpleNamespace(keyval=Gdk.KEY_space, state=0))
move(ov, 250, 260)
ov._key_release(ov, SimpleNamespace(keyval=Gdk.KEY_space, state=0))
release(ov, 250, 260)
pump()
rr = out.get("done", {}).get("rect")
check(rr is not None and (rr.x, rr.y, rr.w, rr.h) == (150, 160, 100, 100), f"space moves selection {rr}")

# 5. AIO: select, then move, resize, Enter
ov, out = make(mode="area", aio=True)
press(ov, 100, 100); move(ov, 300, 260); release(ov, 300, 260)
check(ov.state == "selected" and "done" not in out, "AIO keeps the selection for editing")
press(ov, 200, 180); move(ov, 220, 190); release(ov, 220, 190)
check(ov.sel.tuple() == (120, 110, 200, 160), f"AIO move selection {ov.sel}")
press(ov, 320, 270); move(ov, 400, 300); release(ov, 400, 300)
check(ov.sel.tuple() == (120, 110, 280, 190), f"AIO resize from corner {ov.sel}")
key(ov, Gdk.KEY_Return)
pump()
check(out.get("done", {}).get("rect") and out["done"]["rect"].tuple() == (120, 110, 280, 190),
      "AIO Enter captures")

# 6. AIO toolbar → window mode → click
ov, out = make(mode="area", aio=True)
rects = dict(ov.toolbar_rects)
check({"close", "area", "window", "fullscreen", "previous", "timer", "text", "capture"} <= set(rects),
      "toolbar laid out")
wr = rects["window"]
press(ov, wr.x + wr.w / 2, wr.y + wr.h / 2); release(ov, wr.x + wr.w / 2, wr.y + wr.h / 2)
check(ov.mode == "window", "toolbar switches to window mode")
tr = rects["timer"]
press(ov, tr.x + 2, tr.y + 2); release(ov, tr.x + 2, tr.y + 2)
check(ov.timer == 3, "timer cycles to 3 s")
press(ov, 600, 400); release(ov, 600, 400)
pump()
check(out.get("done", {}).get("kind") == "window" and out["done"].get("timer") == 3, "AIO window + timer")

# 7. cancel paths
ov, out = make()
key(ov, Gdk.KEY_Escape)
pump()
check(out.get("cancel"), "Esc cancels")
ov, out = make()
press(ov, 10, 10, button=3)
pump()
check(out.get("cancel"), "right-click cancels")

# 8. space toggles window mode when idle
ov, out = make()
key(ov, Gdk.KEY_space)
check(ov.mode == "window", "space switches to window picking")

# 9. previous area preselected
ov, out = make(mode="previous", aio=True, previous=cap.Rect(10, 20, 30, 40))
check(ov.sel.tuple() == (10, 20, 30, 40) and ov.state == "selected", "previous area preselected")

print()
if failures:
    print("FAILED:", ", ".join(failures))
    sys.exit(1)
print("All overlay checks passed")
