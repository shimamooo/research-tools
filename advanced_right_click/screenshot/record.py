"""Screen recording of a selected area.

The area is picked with the same overlay as a screenshot; ffmpeg (x11grab) then records it
to an MP4 while a thin frame marks it and a small control bar (outside the area, so it is not
recorded) shows the time with Stop and Discard buttons. Running the record action again
stops the recording. The finished video gets a Quick Access card like a screenshot.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import threading
import time

import cairo
from gi.repository import Gdk, GLib, Gtk

from . import capture as cap
from . import output
from . import settings as settings_mod
from .capture import Rect
from .icons import draw_icon
from .theme import draw_text, hud_panel, make_transparent, text_size

FRAMERATE = 30
FRAME = 2            # thickness of the frame drawn around the recorded area
FRAME_GAP = 1        # space between the area and its frame
BAR_H = 40
BAR_GAP = 10         # space between the area and the control bar
RED = (1.0, 0.27, 0.23, 1.0)


def available() -> bool:
    return shutil.which("ffmpeg") is not None


def device_rect(rect: Rect, scale: float, screen_w: int, screen_h: int) -> Rect:
    """The area in device pixels, inside the screen, with an even width and height (the
    H.264 colour format needs them)."""
    x = max(0, int(round(rect.x * scale)))
    y = max(0, int(round(rect.y * scale)))
    w = min(int(round(rect.w * scale)), screen_w - x)
    h = min(int(round(rect.h * scale)), screen_h - y)
    return Rect(x, y, max(0, w - w % 2), max(0, h - h % 2))


def ffmpeg_command(display: str, dev: Rect, path: str) -> list[str]:
    return ["ffmpeg", "-hide_banner", "-loglevel", "error",
            "-f", "x11grab", "-framerate", str(FRAMERATE), "-draw_mouse", "1",
            "-video_size", f"{int(dev.w)}x{int(dev.h)}",
            "-i", f"{display}+{int(dev.x)},{int(dev.y)}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", "-y", path]


def clock(seconds: float) -> str:
    seconds = int(seconds)
    return (f"{seconds // 3600}:{seconds // 60 % 60:02d}:{seconds % 60:02d}" if seconds >= 3600
            else f"{seconds // 60}:{seconds % 60:02d}")


class Recording:
    """One recording, from start() to the finished video handed to on_done(capture)."""

    def __init__(self, settings: dict, rect: Rect, scale: float, thumb, on_done, on_end):
        self.settings, self.rect, self.scale, self.thumb = settings, rect, scale, thumb
        self.on_done = on_done    # on_done(capture) with the finished video
        self.on_end = on_end      # on_end() once it is over, whatever happened
        self.proc = None
        self.log = None
        self.started = 0.0
        self.stopping = False
        self.windows = []
        self.bar = None
        saved = settings.get("save", True)
        folder = (os.path.expanduser(settings["save_dir"]) if saved
                  else settings_mod.TEMP_DIR)
        self.temporary = not saved
        self.path = output.unique(os.path.join(folder, output.file_name(settings, video=True)))

    def start(self) -> bool:
        display = Gdk.Display.get_default()
        root = Gdk.get_default_root_window()
        dev = device_rect(self.rect, self.scale, int(root.get_width() * self.scale),
                          int(root.get_height() * self.scale))
        if dev.w < 2 or dev.h < 2:
            output.notify("Nothing to record", "The selected area is too small.")
            return False
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            self.log = tempfile.TemporaryFile()
            self.proc = subprocess.Popen(ffmpeg_command(display.get_name(), dev, self.path),
                                         stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                         stderr=self.log)
        except OSError as exc:
            output.notify("Couldn't start recording", str(exc))
            return False
        self.started = time.monotonic()
        self._show_frame()
        self.bar = ControlBar(self)
        self.bar.show_all()
        GLib.timeout_add(250, self._tick)
        return True

    def elapsed(self) -> float:
        return time.monotonic() - self.started if self.started else 0.0

    def _tick(self):
        if self.stopping:
            return False
        if self.proc.poll() is not None:  # ffmpeg gave up
            self.stop()
            return False
        if self.bar:
            self.bar.queue_draw()
        return True

    def stop(self, keep: bool = True):
        if self.stopping:
            return
        self.stopping = True
        duration = self.elapsed()
        for win in self.windows + [self.bar]:
            if win:
                win.destroy()
        self.windows, self.bar = [], None
        proc = self.proc

        def work():
            if proc.poll() is None:
                try:
                    proc.stdin.write(b"q")  # ffmpeg finishes the file and exits
                    proc.stdin.flush()
                except OSError:
                    pass
                try:
                    proc.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    proc.terminate()
                    proc.wait(timeout=5)
            GLib.idle_add(self._finished, keep, proc.returncode, duration)

        threading.Thread(target=work, daemon=True).start()

    def _finished(self, keep, code, duration):
        self.log.seek(0)
        errors = self.log.read().decode(errors="replace").strip()
        self.log.close()
        made = os.path.exists(self.path) and os.path.getsize(self.path) > 0
        if not keep:
            if made:
                os.unlink(self.path)
        elif not made or code not in (0, 255):
            if made:
                os.unlink(self.path)
            last = errors.splitlines()[-1] if errors else f"ffmpeg exited with {code}"
            output.notify("Recording failed", last)
        else:
            capture = output.Capture(self.thumb, kind="video", path=self.path,
                                     temporary=self.temporary)
            capture.duration = duration
            self.on_done(capture)
        self.on_end()
        return False

    # ------------------------------------------------------------------ on screen
    def _show_frame(self):
        """Four thin bars just outside the area (so they aren't recorded)."""
        r, t, g = self.rect, FRAME, FRAME_GAP
        for x, y, w, h in ((r.x - g - t, r.y - g - t, r.w + 2 * (g + t), t),
                           (r.x - g - t, r.y + r.h + g, r.w + 2 * (g + t), t),
                           (r.x - g - t, r.y - g, t, r.h + 2 * g),
                           (r.x + r.w + g, r.y - g, t, r.h + 2 * g)):
            win = Gtk.Window(type=Gtk.WindowType.POPUP)
            win.set_app_paintable(True)
            win.connect("draw", self._draw_frame)
            win.move(int(x), int(y))
            win.set_default_size(max(1, int(w)), max(1, int(h)))
            win.resize(max(1, int(w)), max(1, int(h)))
            win.show()
            self.windows.append(win)

    @staticmethod
    def _draw_frame(_w, cr):
        cr.set_source_rgba(*RED)
        cr.paint()
        return True


class ControlBar(Gtk.Window):
    """Elapsed time, Stop and Discard, beside the recorded area."""

    def __init__(self, recording: Recording):
        super().__init__(type=Gtk.WindowType.POPUP)
        self.recording = recording
        self.hot = None
        self.w = 196
        make_transparent(self)
        self.set_app_paintable(True)
        self.set_default_size(self.w, BAR_H)
        self.add_events(Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.BUTTON_PRESS_MASK
                        | Gdk.EventMask.BUTTON_RELEASE_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        self.connect("draw", self._draw)
        self.connect("motion-notify-event", self._motion)
        self.connect("leave-notify-event", self._leave)
        self.connect("button-release-event", self._release)
        self.move(*self.place(recording.rect, self.w))

    @staticmethod
    def place(rect: Rect, width: int):
        """Below the area, else above it, else inside its bottom edge; on its monitor."""
        geo, wa = cap.monitor_at(rect.x + rect.w / 2, rect.y + rect.h / 2)
        x = rect.x + (rect.w - width) / 2
        x = min(max(x, wa.x + 8), wa.x + wa.w - width - 8)
        below = rect.y + rect.h + FRAME_GAP + FRAME + BAR_GAP
        above = rect.y - FRAME_GAP - FRAME - BAR_GAP - BAR_H
        if below + BAR_H <= wa.y + wa.h:
            y = below
        elif above >= wa.y:
            y = above
        else:
            y = min(rect.y + rect.h, wa.y + wa.h) - BAR_H - 16
        return int(x), int(y)

    def _buttons(self):
        size = 28
        y = (BAR_H - size) / 2
        return {"stop": (self.w - 2 * size - 12, y, size), "discard": (self.w - size - 6, y, size)}

    def _hit(self, x, y):
        for name, (bx, by, size) in self._buttons().items():
            if bx <= x <= bx + size and by <= y <= by + size:
                return name
        return None

    def _draw(self, _w, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        hud_panel(cr, 0.5, 0.5, self.w - 1, BAR_H - 1, r=BAR_H / 2 - 0.5, shadow=False)
        elapsed = self.recording.elapsed()
        if int(elapsed * 2) % 2 == 0 or elapsed < 1:  # the dot blinks once a second
            cr.arc(20, BAR_H / 2, 6, 0, 6.2832)
            cr.set_source_rgba(*RED)
            cr.fill()
        text = clock(elapsed)
        _tw, th = text_size(cr, text, 14, "Semi-Bold")
        draw_text(cr, 34, (BAR_H - th) / 2, text, 14, (1, 1, 1, 0.95), "Semi-Bold")
        for name, (bx, by, size) in self._buttons().items():
            if self.hot == name:
                cr.arc(bx + size / 2, by + size / 2, size / 2, 0, 6.2832)
                cr.set_source_rgba(1, 1, 1, 0.16)
                cr.fill()
            if name == "stop":
                cr.rectangle(bx + 8, by + 8, size - 16, size - 16)
                cr.set_source_rgba(*RED)
                cr.fill()
            else:
                draw_icon(cr, "close", bx + 6, by + 6, size - 12, (1, 1, 1, 0.85))
        return True

    def _motion(self, _w, event):
        hot = self._hit(event.x, event.y)
        if hot != self.hot:
            self.hot = hot
            self.set_tooltip_text({"stop": "Stop and keep the recording",
                                   "discard": "Stop and throw the recording away"}.get(hot))
            self.queue_draw()
        return False

    def _leave(self, *_):
        self.hot = None
        self.queue_draw()
        return False

    def _release(self, _w, event):
        hit = self._hit(event.x, event.y)
        if event.button == 1 and hit:
            self.recording.stop(keep=hit == "stop")
        return True
