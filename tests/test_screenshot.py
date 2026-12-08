"""Logic tests for the screenshot tool.

Run with the system Python after installing python3-gi-cairo (needs a desktop session):
    /usr/bin/python3 tests/test_screenshot.py

Safe to run on your own desktop: GNOME settings go to an in-memory backend, files go to a
temporary folder, the "screen" is synthetic, and no window, clipboard change or
notification is produced.
"""

import os
import sys
import tempfile
import time
from types import SimpleNamespace

os.environ["GSETTINGS_BACKEND"] = "memory"   # never touch the user's real dconf settings

import gi  # noqa: E402

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
import cairo  # noqa: E402
from gi.repository import Gdk, GdkPixbuf, Gio, Gtk  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRATCH = tempfile.mkdtemp(prefix="arc-shot-test-")
os.environ["XDG_CONFIG_HOME"] = os.path.join(SCRATCH, "config")
os.environ["XDG_DATA_HOME"] = os.path.join(SCRATCH, "data")
os.environ["XDG_CACHE_HOME"] = os.path.join(SCRATCH, "cache")

from advanced_right_click.screenshot import capture as cap  # noqa: E402
from advanced_right_click.screenshot import hotkeys, output, theme  # noqa: E402
from advanced_right_click.screenshot import settings as settings_mod  # noqa: E402

failures = []


def check(cond, label):
    print(("ok   " if cond else "FAIL ") + label)
    if not cond:
        failures.append(label)


# --------------------------------------------------------------------------- safety
backend = Gio.Settings.new(hotkeys.MEDIA_KEYS).props.backend
check("MemorySettingsBackend" in type(backend).__name__, f"memory settings backend ({type(backend).__name__})")
if "MemorySettingsBackend" not in type(backend).__name__:
    sys.exit("refusing to continue: not using the memory backend")
check(settings_mod.FILE.startswith(SCRATCH), "settings file in scratch")

copied = []
output.copy_image = lambda pb, path=None: copied.append(pb)
output.copy_text = lambda text: copied.append(text)
output.notify = lambda *a, **k: None
output.play_shutter = lambda: None
theme.install()

# --------------------------------------------------------------------------- hotkeys
shell = Gio.Settings.new("org.gnome.shell.keybindings")
check(shell.get_strv("show-screenshot-ui") == ["Print"], "default GNOME Print binding present")
s = dict(settings_mod.DEFAULTS)
titles = dict(settings_mod.SHORTCUT_ACTIONS)
hotkeys.apply_scheme(settings_mod.SCHEMES["print"], titles, s)
cur = hotkeys.current()
check(cur.get("area") == "Print" and cur.get("window") == "<Alt>Print", f"print scheme bound {cur}")
check(shell.get_strv("show-screenshot-ui") == [], "GNOME Print turned off")
check(shell.get_strv("screenshot") == [] and shell.get_strv("screenshot-window") == [],
      "GNOME Shift/Alt+Print turned off")
custom = Gio.Settings.new_with_path(hotkeys.CUSTOM_SCHEMA, hotkeys._our_path("area"))
check("org.gtk.Actions.Activate" in custom.get_string("command") and "'area'" in custom.get_string("command"),
      "custom command calls the app over D-Bus")
check("show-screenshot-ui" in " ".join(s["shortcuts_replaced_gnome"]), "replacement remembered")
# moving Capture Area off Print gives Print back to GNOME
hotkeys.set_binding("area", "<Control><Alt>a", titles["area"], s)
check(shell.get_strv("show-screenshot-ui") == ["Print"], "GNOME Print restored when we stop using it")
# give Print to another action of ours: GNOME loses it again, area keeps its new key
hotkeys.set_binding("aio", "Print", titles["aio"], s)
check(hotkeys.current().get("aio") == "Print" and shell.get_strv("show-screenshot-ui") == [],
      "Print taken again for All-In-One")
# assigning a key one of our own actions uses moves it
hotkeys.set_binding("text", "Print", titles["text"], s)
check(hotkeys.current().get("text") == "Print" and "aio" not in hotkeys.current(),
      "our duplicate binding is moved, not doubled")
check(shell.get_strv("show-screenshot-ui") == [], "GNOME Print still off after the move")
hotkeys.remove_all(s)
check(hotkeys.current() == {}, "all our shortcuts removed")
check(shell.get_strv("show-screenshot-ui") == ["Print"] and shell.get_strv("screenshot") == ["<Shift>Print"]
      and shell.get_strv("screenshot-window") == ["<Alt>Print"], "GNOME bindings fully restored")
check(s["shortcuts_replaced_gnome"] == {}, "nothing left to restore")
check(Gio.Settings.new(hotkeys.MEDIA_KEYS).get_strv("custom-keybindings") == [], "custom list clean")
hotkeys.apply_scheme(settings_mod.SCHEMES["mac"], titles, s)
check(hotkeys.current().get("area") == "<Control><Shift>4" and shell.get_strv("show-screenshot-ui") == ["Print"],
      "mac scheme leaves GNOME's Print alone")
hotkeys.remove_all(s)
check(hotkeys.label("<Control><Shift>4") in ("Shift+Ctrl+4", "Ctrl+Shift+4", "Shift+Control+4"),
      f"label {hotkeys.label('<Control><Shift>4')}")

# --------------------------------------------------------------------------- fake screen
W, H = 1280, 800
surf = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
cr = cairo.Context(surf)
cr.set_source_rgb(0.2, 0.4, 0.8)
cr.paint()
cr.set_source_rgb(1, 1, 1)
cr.rectangle(100, 100, 400, 300)
cr.fill()
fake = Gdk.pixbuf_get_from_surface(surf, 0, 0, W, H)
cap.grab_screen = lambda: (fake, 1.0)
cap.root_size = lambda: (W, H)
cap.pointer_position = lambda: (300, 300)
cap.monitor_at = lambda x, y: (cap.Rect(0, 0, W, H), cap.Rect(0, 32, W, H - 32))
cap.monitor_rects = lambda: [(cap.Rect(0, 0, W, H), cap.Rect(0, 32, W, H - 32))]
cap.list_windows = lambda: []

# --------------------------------------------------------------------------- app pipeline
from advanced_right_click.screenshot import app as app_mod  # noqa: E402


class FakeQuick:
    def __init__(self):
        self.cards = []

    def add(self, capture):
        self.cards.append(capture)


app = app_mod.ScreenshotApp()   # constructed only: never registered on D-Bus or run
app.settings = dict(settings_mod.DEFAULTS)
app.settings["save_dir"] = os.path.join(SCRATCH, "Screenshots")
app.state = {}
app.busy = False
app.quick = FakeQuick()
app.shelf = None
app.tray = None
app.prefs = None
app.pins = []
opened = []
app.open_editor = lambda capture, from_capture=True: opened.append((capture, from_capture))
app.pin = lambda capture: opened.append(("pin", capture))


def pump(sec=0.5):
    end = time.monotonic() + sec
    while time.monotonic() < end:
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        time.sleep(0.01)


app._direct("fullscreen")
check(len(app.quick.cards) == 1 and app.quick.cards[0].size == (W, H), "fullscreen capture → overlay")
files = os.listdir(app.settings["save_dir"])
check(len(files) == 1 and files[0].startswith("Screenshot ") and files[0].endswith(".png"),
      f"saved {files}")
check(len(copied) == 1, "copied to clipboard")
check(not app.busy, "not busy afterwards")

# area selection result → crop + previous area remembered
res = {"kind": "area", "rect": cap.Rect(100, 100, 400, 300), "timer": 0, "ocr": False}
app.busy = True
app._selected(res, fake, 1.0)
pump(0.3)
check(app.quick.cards[-1].size == (400, 300), "area crop size")
px = app.quick.cards[-1].pixbuf.get_pixels()
check(px[0] == 255 and px[1] == 255, "area crop content (white)")
check(app.state.get("previous") == [100, 100, 400, 300], "previous area remembered")
app._direct("previous")
check(app.quick.cards[-1].size == (400, 300), "capture previous area")

# window capture with shadow (not obscured)
info = cap.WindowInfo(5, "Doc", "App", cap.Rect(100, 100, 400, 300), False, None)
app.busy = True
app._selected({"kind": "window", "rect": info.rect, "window": info, "windows": [info]}, fake, 1.0)
pump(0.3)
ww, wh = app.quick.cards[-1].size
check(ww > 400 and wh > 300 and app.quick.cards[-1].pixbuf.get_has_alpha(), f"window capture with shadow {ww}x{wh}")
app.settings["window_shadow"] = False
app._selected({"kind": "window", "rect": info.rect, "window": info, "windows": [info]}, fake, 1.0)
pump(0.3)
check(app.quick.cards[-1].size == (400, 300), "window capture without shadow")

# save off → clipboard only, shelf remembers via remember_capture
app.settings["save"] = False
remembered = []
app.shelf = SimpleNamespace(remember_capture=lambda c: remembered.append(c), showing=False,
                            _schedule_refresh=lambda: None)
before = len(os.listdir(app.settings["save_dir"]))
app._direct("fullscreen")
check(len(os.listdir(app.settings["save_dir"])) == before and len(remembered) == 1,
      "save off: not written to folder, kept for the shelf")
app.settings["save"] = True
app.settings["open_annotate"] = True
app._direct("fullscreen")
check(opened and opened[-1][1] is True, "open_annotate opens the editor")
app.settings["open_annotate"] = False

# JPEG format
app.settings["format"] = "jpg"
app._direct("fullscreen")
newest = max(os.listdir(app.settings["save_dir"]))
check(any(f.endswith(".jpg") for f in os.listdir(app.settings["save_dir"])), "jpeg format saves .jpg")
app.settings["format"] = "png"

# OCR path (tesseract may be missing: must notify, not crash)
notes = []
output.notify = lambda *a, **k: notes.append(a)
app._recognise(fake)
pump(1.5 if cap.shutil.which("tesseract") else 0.5)
check(notes, f"OCR reports a result or a hint: {notes[-1][0] if notes else None}")

# command line
cl_out = []


class FakeCL:
    """Mirrors what PyGObject really exposes on Gio.ApplicationCommandLine: no print_() or
    printerr() (varargs, not introspectable), but the GLib 2.80 *_literal variants."""

    def __init__(self, args, remote=True):
        self.args, self.remote = args, remote
        self.status, self.finished = None, False

    def get_arguments(self):
        return ["advanced-screenshot", *self.args]

    def get_cwd(self):
        return SCRATCH

    def print_literal(self, text):
        cl_out.append(text)

    def printerr_literal(self, text):
        cl_out.append("ERR " + text)

    def get_is_remote(self):
        return self.remote

    def set_exit_status(self, status):
        self.status = status

    def done(self):
        self.finished = True


class OldGLibCL(FakeCL):
    """GLib < 2.80: nothing to print with."""
    print_literal = printerr_literal = done = None

    def __getattribute__(self, name):
        if name in ("print_literal", "printerr_literal", "done"):
            raise AttributeError(name)
        return super().__getattribute__(name)


real_cl = Gio.ApplicationCommandLine
check(not hasattr(real_cl, "print_") and not hasattr(real_cl, "printerr"),
      "PyGObject really has no print_/printerr (the fake must not either)")


img_path = os.path.join(app.settings["save_dir"], sorted(os.listdir(app.settings["save_dir"]))[0])
opened.clear()
check(app.do_command_line(FakeCL([])) == 0, "no-arg command line is fine")
check(app.do_command_line(FakeCL(["--background"])) == 0, "--background")
check(app.do_command_line(FakeCL(["annotate", img_path])) == 0 and opened and opened[-1][1] is False,
      "annotate PATH opens an editor for an existing file")
check(app.do_command_line(FakeCL(["pin", img_path])) == 0 and opened[-1][0] == "pin", "pin PATH")
check(app.do_command_line(FakeCL(["bogus"])) == 2, "unknown command → 2")
check(app.do_command_line(FakeCL(["annotate"])) == 2, "annotate without a file → 2")
cl_out.clear()
check(app.do_command_line(FakeCL(["shortcuts", "list"])) == 0 and any("Capture Area" in t for t in cl_out),
      "shortcuts list")
cl = FakeCL(["bogus"])
app.do_command_line(cl)
check(cl.status == 2 and cl.finished, "the caller is released with the exit status")
cl_out.clear()
check(app.do_command_line(OldGLibCL(["bogus"])) == 2 and cl_out == [],
      "old GLib: a remote command without print methods still returns")
broken = FakeCL(["annotate", "x.png"])
saved_open = app._open_path
app._open_path = lambda *a: 1 / 0
check(app.do_command_line(broken) == 1 and broken.finished
      and any("division by zero" in t for t in cl_out), "an error is reported, never hangs")
app._open_path = saved_open
# preflight: checks and `shortcuts list` happen in the process typed in the terminal
import contextlib  # noqa: E402
import io  # noqa: E402
from advanced_right_click.screenshot.app import preflight  # noqa: E402
out, err = io.StringIO(), io.StringIO()
with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
    results = {
        "list": preflight(["shortcuts", "list"]), "shortcuts": preflight(["shortcuts"]),
        "bogus": preflight(["bogus"]), "annotate": preflight(["annotate"]),
        "timer x": preflight(["timer", "x"]), "shortcuts foo": preflight(["shortcuts", "foo"]),
        "area": preflight(["area"]), "none": preflight([]), "pin f": preflight(["pin", "f.png"]),
        "timer 7": preflight(["timer", "7"]), "print": preflight(["shortcuts", "print"]),
        "bg": preflight(["--background"]),
    }
check(results["list"] == 0 and results["shortcuts"] == 0 and "Capture Area" in out.getvalue(),
      "preflight lists shortcuts itself")
check(all(results[k] == 2 for k in ("bogus", "annotate", "timer x", "shortcuts foo"))
      and "unknown command: bogus" in err.getvalue(), "preflight rejects bad commands")
check(all(results[k] is None for k in ("area", "none", "pin f", "timer 7", "print", "bg")),
      "preflight passes good commands on to the app")

# --------------------------------------------------------------------------- shelf scanning
from advanced_right_click.screenshot import shelf as shelf_mod  # noqa: E402
real_poll = shelf_mod.Shelf._poll
shelf_mod.Shelf._poll = lambda self: False
shelf_mod.Shelf._clipboard_changed = lambda *a: None
shelf_app = SimpleNamespace(settings=dict(settings_mod.DEFAULTS))
folder = os.path.join(SCRATCH, "shots")
os.makedirs(folder)
shelf_app.settings["save_dir"] = folder
shelf_app.settings["shelf_folder"] = ""
base = time.time() - 1000
for i in range(14):
    p = os.path.join(folder, f"s{i:02d}.png")
    fake.new_subpixbuf(0, 0, 50, 40).savev(p, "png", [], [])
    os.utime(p, (base + i, base + i))
open(os.path.join(folder, "notes.txt"), "w").write("x")
sh = shelf_mod.Shelf(shelf_app)
items = sh.scan()
check(len(items) == 10 and os.path.basename(items[0].path) == "s13.png", "shelf: newest 10 images, newest first")
shelf_app.settings["shelf_cleared_before"] = base + 9.5
items = sh.scan()
check([os.path.basename(i.path) for i in items] == ["s13.png", "s12.png", "s11.png", "s10.png"],
      "shelf: clear hides older items")
shelf_app.settings["shelf_cleared_before"] = 0
# clipboard images: saved, de-duplicated, pruned to 10
for i in range(13):
    pb = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 30, 30)
    pb.fill(0x10203000 + i * 0x01000000)
    sh._got_image(None, pb)
    sh._got_image(None, pb)     # same image twice → kept once
clip = os.listdir(settings_mod.CLIPBOARD_DIR)
check(len(clip) == 10, f"clipboard history pruned to 10 ({len(clip)})")
items = sh.scan()
check(any(i.source == "clipboard" for i in items), "clipboard images appear in the shelf")
sh.reload()
check(all(i.thumb is not None for i in sh.items), "thumbnails load")
sh.clear()
check(sh.items == [] and os.listdir(settings_mod.CLIPBOARD_DIR) == [], "clear list")

# top-edge trigger: the centred part of each monitor's top row (monitor_rects gives pairs)
sh.settings["shelf_hover_width"] = 50
check(sh._trigger_zone(W / 2, 0) and sh._trigger_zone(W / 2, 1), "top edge centre triggers")
check(not sh._trigger_zone(10, 0) and not sh._trigger_zone(W / 2, 40),
      "corners and points below the edge don't trigger")
# the real poll: dwell on the edge, then show; never shown while a button is held
shown = []
sh.show_shelf = lambda at=None, grab=False: shown.append(at)
sh._buttons_down = lambda: False
cap.active_window_fullscreen = lambda: False
cap.pointer_position = lambda: (W // 2, 0)
real_poll(sh)
check(shown == [] and sh.dwell_since is not None, "edge starts the dwell timer")
sh.dwell_since -= shelf_mod.DWELL_MS / 1000 + 0.05
real_poll(sh)
check(shown == [(W // 2, 0)], "shelf opens after the dwell")
shown.clear()
sh._buttons_down = lambda: True
real_poll(sh)
real_poll(sh)
check(shown == [] and sh.dwell_since is None, "no trigger while dragging")
# an error inside the poll is reported once and the timer keeps running
shelf_mod.Shelf._poll = lambda self: 1 / 0
check(sh._poll_safely() is True and sh._poll_safely() is True, "poll timer survives errors")
shelf_mod.Shelf._poll = lambda self: False
cap.pointer_position = lambda: (300, 300)
del sh.show_shelf, sh._buttons_down

# hovering the top edge over time (fake clock, window calls recorded): no open/close loop
WIDE = cap.Rect(0, 0, 2256, 1504), cap.Rect(0, 32, 2256, 1472)
saved = cap.monitor_rects, cap.monitor_at, shelf_mod.time
cap.monitor_rects = lambda: [WIDE]
cap.monitor_at = lambda x, y: WIDE
clock = [500.0]
shelf_mod.time = SimpleNamespace(monotonic=lambda: clock[0], localtime=time.localtime,
                                 strftime=time.strftime, mktime=time.mktime, time=time.time)
log, where, mouse = [], [0, 0], [0, 0]
sh.settings["shelf_hover_width"] = 75
sh.show_all = lambda: log.append("open")
sh.hide = lambda: log.append("close")
sh.move = lambda x, y: where.__setitem__(slice(None), [x + shelf_mod.M, y])
sh.get_position = lambda: (where[0] - shelf_mod.M, where[1])
sh._animate = lambda target, done=None: done() if done else None
sh._buttons_down = lambda: False
sh.reload = lambda: None
cap.pointer_position = lambda: tuple(mouse)


def hover(x, y, seconds):
    mouse[:] = [x, y]
    for _ in range(int(seconds * 1000 / shelf_mod.POLL_MS)):
        real_poll(sh)
        clock[0] += shelf_mod.POLL_MS / 1000


for x, label in ((1128, "centre"), (500, "middle-left"), (1800, "middle-right")):
    log.clear()
    hover(x, 0, 3)
    left, right = where[0], where[0] + sh.panel[2]
    check(log == ["open"] and sh.showing, f"top edge {label}: opens once and stays open {log}")
    check(left + shelf_mod.REACH - 1 <= x <= right - shelf_mod.REACH + 1,
          f"top edge {label}: the panel is under the pointer ({left}–{right}, x={x})")
    hover(x, 900, 1)
    check(log == ["open", "close"], f"top edge {label}: closes when the pointer leaves")
log.clear()
hover(1128, 0, 1)
check(where[0] == (2256 - sh.panel[2]) // 2, "touching the middle keeps the panel centred")
hover(1128, 900, 1)
# slide along the edge past the panel: it closes and doesn't pop back while still on the edge
log.clear()
for x in range(400, 2000, 100):
    hover(x, 0, 0.4)
check(log == ["open", "close"], f"sliding along the edge doesn't make it flicker {log}")
hover(1000, 300, 0.3)
log.clear()
hover(1128, 0, 1)
check(log == ["open"], "after leaving the edge, touching it again opens it")
sh.hide_shelf()
# shortcut: centred whatever the pointer
sh.show_shelf(grab=False)
check(where[0] == (2256 - sh.panel[2]) // 2, "the shortcut opens the shelf centred")
sh.hide_shelf()
# a second monitor stacked below: its top row is not a screen edge
LOWER = cap.Rect(0, 1504, 2256, 1504), cap.Rect(0, 1504, 2256, 1504)
cap.monitor_rects = lambda: [WIDE, LOWER]
check(sh._trigger_zone(1128, 0) and not sh._trigger_zone(1128, 1504),
      "the boundary between stacked monitors isn't a top edge")
cap.monitor_rects, cap.monitor_at, shelf_mod.time = saved
cap.pointer_position = lambda: (300, 300)
for name in ("show_all", "hide", "move", "get_position", "_animate", "_buttons_down", "reload"):
    delattr(sh, name)

# --------------------------------------------------------------------------- editor
from advanced_right_click.screenshot import editor as editor_mod  # noqa: E402
ed_app = SimpleNamespace(settings=dict(settings_mod.DEFAULTS), after_saved=lambda p: None,
                         ask_save_path=lambda *a: None)
ed_app.settings["save_dir"] = os.path.join(SCRATCH, "Screenshots")
src = os.path.join(SCRATCH, "photo.png")
fake.new_subpixbuf(0, 0, 600, 400).savev(src, "png", [], [])
ed = editor_mod.Editor(ed_app, output.Capture(GdkPixbuf.Pixbuf.new_from_file(src), path=src),
                       from_capture=False)
off = Gtk.OffscreenWindow()
child = ed.get_child()
ed.remove(child)
off.add(child)
off.set_size_request(1000, 650)
off.show_all()
pump(0.3)


def ev(x, y, button=1, kind=Gdk.EventType.BUTTON_PRESS, state=0):
    return SimpleNamespace(x=x, y=y, button=button, type=kind, state=state)


def drag(tool, a, b, state=0):
    ed._select_tool(tool)
    sx, sy = ed.to_screen(*a)
    ex, ey = ed.to_screen(*b)
    ed._press(ed.canvas, ev(sx, sy))
    for t in (0.3, 0.6, 1.0):
        ed._motion(ed.canvas, ev(sx + (ex - sx) * t, sy + (ey - sy) * t, state=state | Gdk.ModifierType.BUTTON1_MASK))
    ed._release(ed.canvas, ev(ex, ey))


drag("arrow", (50, 50), (200, 120))
check(len(ed.doc.shapes) == 1 and ed.doc.shapes[0].kind == "arrow", "draw arrow")
a = ed.doc.shapes[0]
check(abs(a.x1 - 200) < 1.5 and abs(a.y1 - 120) < 1.5, f"arrow end in image coords ({a.x1:.1f},{a.y1:.1f})")
drag("rect", (250, 60), (350, 200), state=Gdk.ModifierType.SHIFT_MASK)
r = ed.doc.shapes[-1]
check(r.kind == "rect" and abs((r.x1 - r.x0) - (r.y1 - r.y0)) < 1, "shift makes a square")
drag("rect", (10, 10), (11, 11))
check(len(ed.doc.shapes) == 2, "tiny accidental shapes are dropped")
# select + move
drag("select", (250, 100), (270, 120))
check(abs(r.x0 - 270) < 1.5, f"move selected shape (x0={r.x0:.1f})")
ed.undo()
check(abs(ed.doc.shapes[1].x0 - 250) < 1.5, "undo move")
ed.redo()
check(abs(ed.doc.shapes[1].x0 - 270) < 1.5, "redo move")
# counter numbering
ed._select_tool("counter")
for x in (400, 440):
    sx, sy = ed.to_screen(x, 300)
    ed._press(ed.canvas, ev(sx, sy))
    ed._release(ed.canvas, ev(sx, sy))
nums = [s.number for s in ed.doc.shapes if s.kind == "counter"]
check(nums == [1, 2], f"counters number themselves {nums}")
# text
ed._select_tool("text")
sx, sy = ed.to_screen(100, 300)
ed._press(ed.canvas, ev(sx, sy))
check(ed.text_edit is not None, "text editor opens")
check(ed.text_edit["view"].get_opacity() == 0, "text input widget is invisible (canvas draws it)")
ed.text_edit["view"].get_buffer().set_text("Hello")
# the live preview is the real shape, drawn with a caret and selection without errors
probe = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1000, 650)
ed._draw(ed.canvas, cairo.Context(probe))
buf = ed.text_edit["view"].get_buffer()
buf.select_range(buf.get_start_iter(), buf.get_iter_at_offset(3))
ed._draw(ed.canvas, cairo.Context(probe))
preview, text, _ = ed._text_preview()
check(text == "Hello" and preview.kind == "text" and preview.style == ed.styles["text"],
      "text preview matches the shape that will be committed")
ed._on_style_toggled(SimpleNamespace(get_active=lambda: True), "text", "background")
ed._end_text()
check(ed.doc.shapes[-1].kind == "text" and ed.doc.shapes[-1].text == "Hello", "text committed")
check(ed.doc.shapes[-1].style == "background", "text style chosen while typing is kept")
# re-editing keeps the shape's own style
hello = ed.doc.shapes[-1]
ed.styles["text"] = "outline"
ed._begin_text(hello.x0, hello.y0, hello)
check(ed.text_edit["style"] == "background", "re-editing starts from the shape's style")
ed._end_text()
check(ed.doc.shapes[-1].style == "background", "re-edited text keeps its style")
# a text edit that ends after its widget is gone doesn't touch the overlay
ed._begin_text(10, 10)
ed.overlay.remove(ed.text_edit["view"])
ed._end_text()
check(ed.text_edit is None, "text edit ends cleanly without its widget")
# custom colour pop-over
popover = editor_mod.ColorPopover(ed.custom_swatch, ed.color, ed._picked_color, lambda: None)
step = popover.CELL + popover.GAP
popover._press(None, SimpleNamespace(x=step * 4 + 3, y=step * 3 + 3))
picked = tuple(popover.colors[3][4])
check(ed.color == picked and ed.custom_swatch.picked == picked
      and ed.custom_swatch.selected and not any(sw.selected for sw in ed.swatches),
      "colour pop-over picks a colour and marks the custom swatch")
popover.destroy()
# macOS-style alert: buttons answer with their response; closing the window means Cancel
from advanced_right_click.screenshot import theme as theme_mod  # noqa: E402
real_run = Gtk.Dialog.run
seen = {}


def click_save(dialog):
    seen["titlebar_hidden"] = not dialog.get_titlebar().get_visible()
    buttons = []

    def collect(w):
        if isinstance(w, Gtk.Button):
            buttons.append(w)
        elif isinstance(w, Gtk.Container):
            w.foreach(collect)
    dialog.get_content_area().foreach(collect)
    seen["labels"] = [b.get_label() for b in buttons]
    buttons[0].clicked()
    return Gtk.ResponseType.ACCEPT


Gtk.Dialog.run = click_save
answer = theme_mod.alert(None, "Save?", "Body", [("Save", Gtk.ResponseType.ACCEPT, "primary"),
                                                ("Don't Save", Gtk.ResponseType.REJECT, ""),
                                                ("Cancel", Gtk.ResponseType.CANCEL, "")])
check(answer == Gtk.ResponseType.ACCEPT and seen["labels"] == ["Save", "Don't Save", "Cancel"]
      and seen["titlebar_hidden"], "alert shows stacked buttons and returns the answer")
Gtk.Dialog.run = lambda d: Gtk.ResponseType.DELETE_EVENT
check(theme_mod.alert(None, "Save?", "", [("OK", Gtk.ResponseType.OK, "primary")])
      == Gtk.ResponseType.CANCEL, "closing an alert counts as Cancel")
Gtk.Dialog.run = real_run
# colour change applies to the selected shape (undo/redo replaced the objects: look it up again)
r = ed.doc.shapes[1]
ed.selected = r
ed._set_color((0, 1, 0))
check(r.color == (0, 1, 0), "colour applies to the selection")
# delete
ed.selected = r
n = len(ed.doc.shapes)
ed.delete_selected()
check(len(ed.doc.shapes) == n - 1, "delete selected")
# crop
ed._select_tool("crop")
ed.crop_edit = [100, 50, 300, 200]
ed._select_tool("arrow")
check(ed.doc.crop == (100, 50, 300, 200), "crop applied")
surf = ed.doc.export()
check((surf.get_width(), surf.get_height()) == (300, 200), "export respects the crop")
ed.doc.bg.enabled = True
surf = ed.doc.export()
check(surf.get_width() > 300 and surf.get_height() > 200, "background adds padding")
ed.doc.bg.aspect = "16:9"
surf = ed.doc.export()
check(abs(surf.get_width() / surf.get_height() - 16 / 9) < 0.01, "aspect ratio")
# save: external file → "(annotated)" copy next to it; original untouched
before = os.path.getmtime(src)
ed.save()
annotated = os.path.join(SCRATCH, "photo (annotated).png")
check(os.path.exists(annotated) and os.path.getmtime(src) == before, "save writes '(annotated)' copy")
check(GdkPixbuf.Pixbuf.get_file_info(annotated)[1] == surf.get_width(), "saved size matches export")
# saving a fresh capture writes to the screenshot folder
ed2 = editor_mod.Editor(ed_app, output.Capture(fake.new_subpixbuf(0, 0, 80, 60).copy()), from_capture=True)
ed2.doc.shapes.append(editor_mod.Shape("rect", (1, 0, 0), "M", 5, 5, 50, 40))
before = set(os.listdir(ed_app.settings["save_dir"]))
ed2.save()
new = set(os.listdir(ed_app.settings["save_dir"])) - before
check(len(new) == 1, f"fresh capture saved into the folder {new}")

# --------------------------------------------------------------------------- catalog
from advanced_right_click import catalog  # noqa: E402
items = [catalog.Item("/x/a.png"), catalog.Item("/x/b.heic"), catalog.Item("/x/c.pdf")]
plan = catalog.eligible(catalog.BY_ID["shot.annotate"], items)
ready = catalog._rule_screenshot(None)
check((plan is not None) == ready, f"Annotate… offered only when the tool is installed (installed={ready})")

# --------------------------------------------------------------------------- window controls
from advanced_right_click.screenshot import theme as theme_mod  # noqa: E402
from advanced_right_click.screenshot import prefs as prefs_mod  # noqa: E402


def recording_window():
    win = Gtk.Window()
    calls = []
    win.close = lambda: calls.append("close")
    win.iconify = lambda: calls.append("minimize")
    win.maximize = lambda: calls.append("maximize")
    win.unmaximize = lambda: calls.append("unmaximize")
    win.begin_move_drag = lambda *a: calls.append(("move", a[1], a[2]))
    return win, calls


win, calls = recording_window()
bar = theme_mod.TitleBar(win, tall=True)
header = prefs_mod.Header(win)
# The lights hold a DrawingArea, which has its own GdkWindow: the event box must sit above
# it or clicks go past the lights to the title bar (the bug where they did nothing).
check(bar.lights.get_above_child() and header.lights.get_above_child(),
      "traffic lights receive their own clicks")
lights = bar.lights
D, GAP = theme_mod.TrafficLights.D, theme_mod.TrafficLights.GAP
for i, expected in enumerate(("close", "minimize", "maximize")):
    calls.clear()
    x = 2 + i * (D + GAP) + D / 2
    lights._press(lights, SimpleNamespace(x=x, y=8, button=1))
    lights._release(lights, SimpleNamespace(x=x, y=8, button=1))
    check(calls == [expected], f"traffic light {i + 1} → {expected} {calls}")
check(all(header.lights.enabled), "Settings (resizable) has all three lights")


def bar_event(kind, x, y, button=1):
    return SimpleNamespace(type=kind, button=button, x_root=x, y_root=y, time=0)


press, dbl = Gdk.EventType.BUTTON_PRESS, Gdk.EventType._2BUTTON_PRESS
calls.clear()
bar._drag_press(bar, bar_event(press, 500, 20))
bar._drag_release(bar, None)
check(calls == [], "a click on the title bar doesn't start a window move")
bar._drag_press(bar, bar_event(press, 500, 20))
bar._drag_motion(bar, bar_event(None, 501, 21))
check(calls == [], "a tiny wobble doesn't move the window")
bar._drag_motion(bar, bar_event(None, 540, 40))
bar._drag_motion(bar, bar_event(None, 560, 50))
check(calls == [("move", 500, 20)], f"dragging moves the window once, from the press {calls}")
calls.clear()
bar._drag_press(bar, bar_event(press, 500, 20))
bar._drag_press(bar, bar_event(dbl, 500, 20))
bar._drag_motion(bar, bar_event(None, 560, 50))
check(calls == ["maximize"], f"double-click zooms {calls}")
calls.clear()
fixed = theme_mod.WindowDragArea(win, zoom=False)
fixed._drag_press(fixed, bar_event(dbl, 500, 20))
check(calls == [], "double-click does nothing when the window can't zoom")
win.destroy()

# --------------------------------------------------------------------------- screen recording
from advanced_right_click.screenshot import record as record_mod  # noqa: E402
from advanced_right_click.screenshot import quickaccess as qa_mod  # noqa: E402

dev = record_mod.device_rect(cap.Rect(10.4, 20, 301, 199), 1.0, 1000, 800)
check((dev.x, dev.y, dev.w, dev.h) == (10, 20, 300, 198), f"recorded area has even sides {dev.tuple()}")
dev = record_mod.device_rect(cap.Rect(900, 700, 300, 300), 2.0, 1000, 800)
check(dev.w == 0 and dev.h == 0, "an area off the screen records nothing")
dev = record_mod.device_rect(cap.Rect(100, 50, 200, 100), 2.0, 2000, 1600)
check((dev.x, dev.y, dev.w, dev.h) == (200, 100, 400, 200), "HiDPI: logical area scaled to device pixels")
cmd = record_mod.ffmpeg_command(":1", dev, "/tmp/x.mp4")
check(cmd[cmd.index("-i") + 1] == ":1+200,100" and cmd[cmd.index("-video_size") + 1] == "400x200"
      and cmd[-1] == "/tmp/x.mp4", "ffmpeg grabs exactly the area")
check(record_mod.clock(5) == "0:05" and record_mod.clock(125) == "2:05"
      and record_mod.clock(3725) == "1:02:05", "recording clock")
check(output.file_name({}, when=0, video=True).startswith("Screen Recording ")
      and output.file_name({}, when=0, video=True).endswith(".mp4"), "recordings are named .mp4")
check(settings_mod.SCHEMES["print"]["record"] == "<Control>Print"
      and settings_mod.SCHEMES["print"]["area"] == "Print", "Ctrl+Print records, Print still captures")
check("record" in dict(settings_mod.SHORTCUT_ACTIONS) and "record" in app_mod.CAPTURE_ACTIONS,
      "record is an action with a shortcut")
geo, wa = cap.monitor_at(0, 0)
x, y = record_mod.ControlBar.place(cap.Rect(100, 100, 400, 300), 196)
check(y >= 100 + 300 and 100 <= x + 98 <= 500, f"control bar sits below the area {x, y}")
x, y = record_mod.ControlBar.place(cap.Rect(100, wa.y + wa.h - 300, 400, 300), 196)
check(y + record_mod.BAR_H <= wa.y + wa.h - 300, f"... or above it when there is no room below {x, y}")
x, y = record_mod.ControlBar.place(cap.Rect(wa.x, wa.y, wa.w, wa.h), 196)
check(wa.y <= y and y + record_mod.BAR_H <= wa.y + wa.h, "... or inside a full-screen area")

video_file = os.path.join(SCRATCH, "Screen Recording test.mp4")
open(video_file, "wb").write(b"not really a video")
thumb = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 320, 200)
thumb.fill(0x336699ff)
vid = output.Capture(thumb, kind="video", path=video_file, temporary=True)
vid.duration = 7.4
check(vid.ensure_file(app.settings) == video_file, "a recording is its own file")
moved = vid.save_to_folder(app.settings)
check(moved.endswith(".mp4") and os.path.exists(moved) and not os.path.exists(video_file),
      "saving a recording moves the .mp4 into the screenshot folder")
real_quick = qa_mod.QuickAccess(app)
card = qa_mod.Card(real_quick, vid)
corners, _pills = card._controls()
check(set(corners) == {"close", "delete"}, f"a recording's card has no annotate or pin {sorted(corners)}")
check(card.video and card.capture.path == moved, "the card knows it holds a video")
surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, card.card_w + 2 * qa_mod.MARGIN,
                             card.card_h + 2 * qa_mod.MARGIN)
card._draw(card, cairo.Context(surface))
check(True, "a recording's card draws (play badge)")
opened_paths = []
real_open = output.open_path
output.open_path = opened_paths.append
card.activate_control("card")
output.open_path = real_open
check(opened_paths == [moved], "clicking a recording's card plays it")
gnome = output.files_payload([moved], "x-special/gnome-copied-files")
check(gnome == ("copy\n" + output.uri(moved)).encode(), "copied recording pastes as a file in Files")
check(output.files_payload([moved], "text/uri-list") == [output.uri(moved)], "... in apps taking URIs")
check(output.files_payload([moved], "UTF8_STRING") == "'" + moved + "'", "... and as its path in text")

import shutil  # noqa: E402
shutil.rmtree(SCRATCH, ignore_errors=True)
print()
if failures:
    print("FAILED:", ", ".join(failures))
    sys.exit(1)
print("All screenshot checks passed")
