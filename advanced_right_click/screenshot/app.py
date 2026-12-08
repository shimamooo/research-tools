"""The long-running screenshot service: actions, capture pipeline and windows."""

from __future__ import annotations

import os
import sys
import threading
import traceback

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk  # noqa: E402

from . import APP_ID, APP_TITLE  # noqa: E402
from . import capture as cap  # noqa: E402
from . import output, theme  # noqa: E402
from . import settings as settings_mod  # noqa: E402
from .capture import Rect  # noqa: E402

CAPTURE_ACTIONS = ["area", "window", "fullscreen", "previous", "aio", "text",
                   "timer-3", "timer-5", "timer-10", "record"]
OTHER_ACTIONS = ["shelf", "preferences", "open-folder", "close-pins", "unlock-pins", "quit"]
FILE_VERBS = ("annotate", "pin", "open")
PLAIN_VERBS = ("--background", "--gapplication-service", "--quit", "settings", "preferences",
               "--settings")


def _say(command_line, text, error=False):
    """Print on the terminal the command was typed in.

    Gio's print()/printerr() are varargs C functions that PyGObject cannot call; GLib 2.80
    added print_literal()/printerr_literal(). Without them only a local command can print,
    which is why preflight() answers everything that prints before the app is contacted.
    """
    method = getattr(command_line, "printerr_literal" if error else "print_literal", None)
    if method is not None:
        method(text)
    elif not command_line.get_is_remote():
        (sys.stderr if error else sys.stdout).write(text)


def shortcut_listing():
    from . import hotkeys
    current = hotkeys.current()
    return "".join(f"{title:<24} {hotkeys.label(current.get(action, '')) or '—'}\n"
                   for action, title in settings_mod.SHORTCUT_ACTIONS)


def preflight(args):
    """Check a command in the process that was started for it, before any running instance
    is contacted: errors and `shortcuts list` print here, on any GLib version.

    Returns an exit status when the command is finished (or wrong), None to go on.
    """
    if not args:
        return None
    verb, rest = args[0], args[1:]
    if verb in PLAIN_VERBS or verb in CAPTURE_ACTIONS or verb in OTHER_ACTIONS:
        return None
    if verb in FILE_VERBS:
        if rest:
            return None
        sys.stderr.write(f"usage: advanced-screenshot {verb} IMAGE…\n")
        return 2
    if verb == "timer":
        if not rest or (rest[0].isdigit() and 0 < int(rest[0]) <= 60):
            return None
        sys.stderr.write("usage: advanced-screenshot timer [SECONDS 1–60]\n")
        return 2
    if verb == "shortcuts":
        choice = rest[0] if rest else "list"
        if choice == "list":
            sys.stdout.write(shortcut_listing())
            return 0
        if choice != "none" and choice not in settings_mod.SCHEMES:
            sys.stderr.write("usage: advanced-screenshot shortcuts print|mac|none|list\n")
            return 2
        return None
    sys.stderr.write(f"unknown command: {verb}\nRun `advanced-screenshot --help` for the list.\n")
    return 2


class ScreenshotApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID,
                         flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.settings = settings_mod.load()
        self.state = settings_mod.load_state()
        self.busy = False
        self.recording = None
        self.quick = None
        self.shelf = None
        self.tray = None
        self.prefs = None
        self.pins = []
        self.editors = []

    # ------------------------------------------------------------------ lifecycle
    def do_startup(self):
        Gtk.Application.do_startup(self)
        theme.install()
        GLib.set_application_name(APP_TITLE)
        for name in CAPTURE_ACTIONS + OTHER_ACTIONS:
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", self._on_action, name)
            self.add_action(action)
        for name in ("annotate", "pin"):
            action = Gio.SimpleAction.new(name, GLib.VariantType.new("s"))
            action.connect("activate", self._on_path_action, name)
            self.add_action(action)
        from .quickaccess import QuickAccess
        from .shelf import Shelf
        self.quick = QuickAccess(self)
        self.shelf = Shelf(self)
        try:
            from .tray import Tray
            self.tray = Tray(self)
        except (ImportError, ValueError):
            self.tray = None
        self.hold()   # keep running in the background for shortcuts and the shelf

    def do_command_line(self, command_line):
        try:
            status = self._command_line(command_line)
        except Exception as exc:  # noqa: BLE001 - report it rather than leave the caller hanging
            traceback.print_exc()
            _say(command_line, f"advanced-screenshot: {exc}\n", error=True)
            status = 1
        command_line.set_exit_status(status)
        done = getattr(command_line, "done", None)      # GLib ≥ 2.80
        if done is not None:
            done()          # a command typed in a terminal returns now, not when GC runs
        return status

    def _command_line(self, command_line):
        args = command_line.get_arguments()[1:]
        cwd = command_line.get_cwd() or os.getcwd()
        if not args or args[0] in ("--background", "--gapplication-service"):
            return 0
        verb, rest = args[0], args[1:]
        if verb in ("--quit", "quit"):
            self.quit()
            return 0
        if verb in ("settings", "preferences", "--settings"):
            self.show_preferences()
            return 0
        if verb == "shortcuts":
            status = self._shortcuts_command(command_line, rest)
            if not command_line.get_is_remote():
                # This process was started only for the command: don't stay in the background.
                GLib.idle_add(self.quit)
            return status
        if verb in ("annotate", "pin", "open"):
            if not rest:
                _say(command_line, f"usage: advanced-screenshot {verb} IMAGE…\n", error=True)
                return 2
            for path in rest:
                full = os.path.join(cwd, path) if not os.path.isabs(path) else path
                self._open_path(verb if verb != "open" else "annotate", full)
            return 0
        if verb in CAPTURE_ACTIONS + OTHER_ACTIONS:
            self.activate_action(verb, None)
            return 0
        if verb == "timer":
            seconds = int(rest[0]) if rest and rest[0].isdigit() else 5
            GLib.idle_add(self.start_capture, "area", seconds)
            return 0
        _say(command_line, f"unknown command: {verb}\n", error=True)
        return 2

    def _shortcuts_command(self, command_line, rest):
        from . import hotkeys
        choice = rest[0] if rest else "list"
        if choice == "list":
            _say(command_line, shortcut_listing())
            return 0
        if not hotkeys.available():
            _say(command_line, "GNOME custom shortcuts are not available here\n", error=True)
            return 1
        if choice == "none":
            hotkeys.remove_all(self.settings)
        elif choice in settings_mod.SCHEMES:
            hotkeys.apply_scheme(settings_mod.SCHEMES[choice],
                                 dict(settings_mod.SHORTCUT_ACTIONS), self.settings)
        else:
            _say(command_line, "usage: advanced-screenshot shortcuts print|mac|none|list\n",
                 error=True)
            return 2
        self.settings_changed()
        if self.prefs is not None:
            for field in getattr(self.prefs, "shortcut_rows", {}).values():
                field.refresh()
        return 0

    def do_activate(self):
        self.show_preferences()

    # ------------------------------------------------------------------ actions
    def _on_action(self, _action, _param, name):
        if name in ("area", "window", "fullscreen", "previous", "aio"):
            self.start_capture(name)
        elif name == "text":
            self.start_capture("area", ocr=True)
        elif name.startswith("timer-"):
            self.start_capture("area", timer=int(name.split("-")[1]))
        elif name == "record":
            self.toggle_recording()
        elif name == "shelf":
            self.shelf.toggle()
        elif name == "preferences":
            self.show_preferences()
        elif name == "open-folder":
            folder = os.path.expanduser(self.settings["save_dir"])
            os.makedirs(folder, exist_ok=True)
            output.open_path(folder)
        elif name == "close-pins":
            for pin in list(self.pins):
                pin.close()
        elif name == "unlock-pins":
            for pin in self.pins:
                pin.set_locked(False)
        elif name == "quit":
            self.quit()

    def _on_path_action(self, _action, param, name):
        self._open_path(name, param.get_string())

    def _open_path(self, verb, path):
        try:
            pixbuf = GdkPixbuf.Pixbuf.new_from_file(path)
            pixbuf = pixbuf.apply_embedded_orientation() or pixbuf
        except GLib.Error:
            pixbuf = self._load_with_pillow(path)
        if pixbuf is None:
            output.notify("Can't open image", os.path.basename(path))
            return
        capture = output.Capture(pixbuf, kind="file", path=path)
        if verb == "pin":
            self.pin(capture)
        else:
            self.open_editor(capture, from_capture=False)

    @staticmethod
    def _load_with_pillow(path):
        """HEIC/AVIF and other formats GdkPixbuf can't read, via the bundled Pillow venv."""
        import subprocess
        import tempfile
        venv_python = os.path.expanduser("~/.local/share/advanced-right-click/venv/bin/python")
        if not os.path.exists(venv_python):
            return None
        with tempfile.TemporaryDirectory(prefix="arc-open-") as tmp:
            out = os.path.join(tmp, "image.png")
            code = ("import sys\nfrom PIL import Image, ImageOps\n"
                    "try:\n import pillow_heif; pillow_heif.register_heif_opener()\n"
                    "except ImportError: pass\n"
                    "im = ImageOps.exif_transpose(Image.open(sys.argv[1]))\n"
                    "im.convert('RGBA').save(sys.argv[2])\n")
            proc = subprocess.run([venv_python, "-c", code, path, out], capture_output=True)
            if proc.returncode != 0:
                return None
            try:
                return GdkPixbuf.Pixbuf.new_from_file(out)
            except GLib.Error:
                return None

    # ------------------------------------------------------------------ capture pipeline
    def start_capture(self, mode, timer=0, ocr=False):
        if self.busy:
            return False
        self.busy = True
        if self.shelf and self.shelf.showing:
            self.shelf.hide_shelf()
        if timer and mode in ("area", "window", "aio"):
            # A timer before an interactive selection: select first, then count down.
            return self._interactive(mode, ocr=ocr, timer=timer)
        if timer:
            from .overlay import Countdown
            Countdown(timer, lambda: self._direct(mode, ocr), self._cancelled).start()
            return False
        if mode in ("fullscreen", "previous"):
            GLib.timeout_add(60, self._direct, mode, ocr)   # let a just-closed menu vanish
            return False
        return self._interactive(mode, ocr=ocr)

    def _cancelled(self):
        self.busy = False
        return False

    def _previous_rect(self):
        prev = self.state.get("previous")
        if not prev:
            return None
        rect = Rect(*prev)
        W, H = cap.root_size()
        rect = rect.clamp(W, H)
        return rect if rect.w >= 2 and rect.h >= 2 else None

    def _direct(self, mode, ocr=False):
        try:
            pixbuf, scale = cap.grab_screen()
        except RuntimeError as exc:
            self.busy = False
            output.notify("Screenshot failed", str(exc))
            return False
        if mode == "previous":
            rect = self._previous_rect()
            if rect is None:
                self.busy = False
                # No earlier area yet: fall back to a normal area selection.
                return self._interactive("area", ocr=ocr)
            kind = "area"
        else:
            rect, _wa = cap.monitor_at(*cap.pointer_position())
            kind = "fullscreen"
        self._deliver(cap.crop(pixbuf, rect, scale), kind, rect, ocr, scale)
        return False

    def _interactive(self, mode, ocr=False, timer=0):
        from .overlay import CaptureOverlay
        try:
            frozen, scale = cap.grab_screen()
        except RuntimeError as exc:
            self.busy = False
            output.notify("Screenshot failed", str(exc))
            return False
        aio = mode == "aio"
        screen = Gdk.Screen.get_default()
        # "Freeze the screen" off: select over the live desktop (needs a compositor), then
        # grab the pixels once the overlay has gone.
        live = not self.settings.get("freeze_screen", True) and screen.is_composited()

        def done(result):
            result["live"] = live
            return self._selected(result, frozen, scale, timer)
        overlay = CaptureOverlay(frozen, scale, self.settings, on_done=done,
                                 on_cancel=self._cancelled,
                                 mode="area" if aio else mode, aio=aio, ocr=ocr,
                                 previous=self._previous_rect(), live=live)
        overlay.start()
        return False

    def _selected(self, result, frozen, scale, timer=0):
        timer = result.get("timer") or timer
        rect: Rect = result["rect"]
        kind = result["kind"]
        ocr = result.get("ocr", False)
        if kind in ("area",):
            self.state["previous"] = list(rect.tuple())
            settings_mod.save_state(self.state)
        if timer:
            from .overlay import Countdown

            def after():
                self._regrab(kind, rect, result, ocr)
                return False
            Countdown(timer, after, self._cancelled).start()
            return False
        if kind == "window":
            info = result.get("window")
            if info is not None and cap.is_obscured(result.get("windows", []), info):
                # Something covers part of the window: bring it forward and grab it fresh.
                try:
                    info.window.activate(Gtk.get_current_event_time() or 0)
                except Exception:  # noqa: BLE001 - Wnck can refuse; capture what we have
                    pass
                GLib.timeout_add(280, self._regrab, kind, rect, result, ocr)
                return False
        if result.get("live"):
            GLib.timeout_add(150, self._regrab, kind, rect, result, ocr)   # overlay fades out
            return False
        GLib.timeout_add(40, self._finish_from, frozen, scale, kind, rect, result, ocr)
        return False

    def _regrab(self, kind, rect, result, ocr):
        try:
            pixbuf, scale = cap.grab_screen()
        except RuntimeError as exc:
            self.busy = False
            output.notify("Screenshot failed", str(exc))
            return False
        self._finish_from(pixbuf, scale, kind, rect, result, ocr)
        return False

    def _finish_from(self, pixbuf, scale, kind, rect, result, ocr):
        try:
            image = cap.crop(pixbuf, rect, scale)
        except ValueError:
            self.busy = False
            return False
        if kind == "window":
            info = result.get("window")
            rounded = not (info and info.maximized)
            if self.settings.get("window_shadow", True) and rounded:
                image = cap.window_effect(image, scale, rounded=True, shadow=True)
        self._deliver(image, kind, rect, ocr, scale)
        return False

    def _deliver(self, pixbuf, kind, rect, ocr, scale):
        self.busy = False
        if ocr:
            self._recognise(pixbuf)
            return
        if self.settings.get("play_sound", True):
            output.play_shutter()
        self.handle_capture(output.Capture(pixbuf, kind=kind))

    def handle_capture(self, capture):
        s = self.settings
        if s.get("copy_to_clipboard", True):
            output.copy_image(capture.pixbuf)
        if s.get("save", True):
            try:
                path = capture.save_to_folder(s)
            except (OSError, GLib.Error) as exc:
                output.notify("Couldn't save screenshot", str(exc))
                path = None
        else:
            path = None
            if self.shelf:
                self.shelf.remember_capture(capture)
        if s.get("open_annotate", False):
            self.open_editor(capture)
        elif s.get("show_overlay", True):
            self.quick.add(capture)
        elif path:
            output.notify("Screenshot saved", os.path.basename(path))
        elif s.get("copy_to_clipboard", True):
            output.notify("Screenshot copied", "The image is on the clipboard.")

    # ------------------------------------------------------------------ screen recording
    def toggle_recording(self):
        """Pick an area and record it; while recording, stop."""
        from . import record
        if self.recording:
            self.recording.stop()
            return
        if self.busy:
            return
        if not record.available():
            output.notify("Screen recording needs ffmpeg", "Install it: sudo apt install ffmpeg")
            return
        from .overlay import CaptureOverlay
        try:
            frozen, scale = cap.grab_screen()
        except RuntimeError as exc:
            output.notify("Recording failed", str(exc))
            return
        self.busy = True
        if self.shelf and self.shelf.showing:
            self.shelf.hide_shelf()
        live = not self.settings.get("freeze_screen", True) and \
            Gdk.Screen.get_default().is_composited()
        CaptureOverlay(frozen, scale, self.settings,
                       on_done=lambda result: self._record_area(result, frozen, scale),
                       on_cancel=self._cancelled, mode="area", previous=self._previous_rect(),
                       live=live, record=True).start()

    def _record_area(self, result, frozen, scale):
        from . import record
        rect = result["rect"]
        try:
            thumb = cap.crop(frozen, rect, scale)
        except ValueError:
            self.busy = False
            return False

        def go():   # once the overlay is off the screen
            self.busy = False
            rec = record.Recording(self.settings, rect, scale, thumb,
                                   on_done=self.handle_recording, on_end=self._recording_over)
            if rec.start():
                self.recording = rec
                if self.tray:
                    self.tray.refresh()
            return False
        GLib.timeout_add(200, go)
        return False

    def _recording_over(self):
        self.recording = None
        if self.tray:
            self.tray.refresh()

    def handle_recording(self, capture):
        s = self.settings
        if s.get("copy_to_clipboard", True):
            output.copy_files([capture.path])
        if not capture.temporary:
            self.after_saved(capture.path)
        if s.get("show_overlay", True):
            self.quick.add(capture)
        else:
            output.notify("Screen recording saved", os.path.basename(capture.path))

    def _recognise(self, pixbuf):
        def work():
            try:
                text = cap.ocr(pixbuf)
                error = None
            except FileNotFoundError:
                text, error = "", ("Text recognition needs Tesseract",
                                   "Install it with:  sudo apt install tesseract-ocr")
            except Exception as exc:  # noqa: BLE001
                text, error = "", ("Text recognition failed", str(exc))
            GLib.idle_add(done, text, error)

        def done(text, error):
            if error:
                output.notify(*error)
            elif not text.strip():
                output.notify("No text found", "Try selecting a larger or clearer area.")
            else:
                output.copy_text(text)
                preview = " ".join(text.split())
                preview = preview[:120] + ("…" if len(preview) > 120 else "")
                output.notify("Text copied", preview, icon="edit-copy-symbolic")
            return False
        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------------ windows
    def open_editor(self, capture, from_capture=True):
        from .editor import Editor
        editor = Editor(self, capture, from_capture=from_capture)
        self.add_window(editor)
        editor.show_all()
        editor.present()
        return editor

    def pin(self, capture):
        from .pin import PinWindow
        win = PinWindow(self, capture.pixbuf, capture.path)
        self.pins.append(win)
        win.connect("destroy", self._pin_closed)
        win.show_all()
        win.present()
        if self.tray:
            self.tray.refresh()
        return win

    def _pin_closed(self, win):
        if win in self.pins:
            self.pins.remove(win)
        if self.tray:
            self.tray.refresh()

    def show_preferences(self, tab=None):
        from .prefs import Preferences
        if self.prefs is None:
            self.prefs = Preferences(self)
            self.add_window(self.prefs)
            self.prefs.connect("destroy", lambda *_: setattr(self, "prefs", None))
        if tab:
            self.prefs.select(tab)
        self.prefs.show_all()
        self.prefs.present()

    def ask_save_path(self, parent, suggested, video=False):
        dialog = Gtk.FileChooserNative.new("Save Recording" if video else "Save Screenshot",
                                           parent, Gtk.FileChooserAction.SAVE, "Save", "Cancel")
        dialog.set_do_overwrite_confirmation(True)
        dialog.set_current_folder(os.path.dirname(suggested))
        dialog.set_current_name(os.path.basename(suggested))
        kinds = ((("MP4 video", "*.mp4"),) if video else
                 (("PNG image", "*.png"), ("JPEG image", "*.jpg")))
        for name, pattern in kinds:
            flt = Gtk.FileFilter()
            flt.set_name(name)
            flt.add_pattern(pattern)
            dialog.add_filter(flt)
        response = dialog.run()
        path = dialog.get_filename() if response == Gtk.ResponseType.ACCEPT else None
        dialog.destroy()
        if video and path and not path.lower().endswith(".mp4"):
            path += ".mp4"
        elif not video and path and not path.lower().endswith((".png", ".jpg", ".jpeg")):
            path += ".png"
        return path

    def save_as(self, capture):
        video = capture.kind == "video"
        suggested = capture.path if capture.path and not capture.temporary else os.path.join(
            os.path.expanduser(self.settings["save_dir"]),
            output.file_name(self.settings, video=video))
        path = self.ask_save_path(None, suggested, video=video)
        if not path:
            return None
        if video:
            import shutil
            if os.path.abspath(path) != os.path.abspath(capture.path):
                shutil.copyfile(capture.path, path)
        else:
            output.save_pixbuf(capture.pixbuf, path, self.settings)
        capture.path, capture.temporary = path, False
        self.after_saved(path)
        return path

    def after_saved(self, path):
        if self.shelf:
            self.shelf._schedule_refresh()

    def settings_changed(self):
        settings_mod.save(self.settings)
        if self.shelf:
            self.shelf.watch_folders()
        if self.tray:
            self.tray.refresh()


def main(argv=None):
    GLib.set_prgname(APP_ID)          # window class matches the .desktop file
    app = ScreenshotApp()
    return app.run(argv if argv is not None else sys.argv)
