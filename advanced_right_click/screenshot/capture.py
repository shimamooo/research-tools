"""Grabbing pixels from the X11 screen, finding windows, and post-processing captures."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass

import cairo
import gi

gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf  # noqa: E402

try:
    gi.require_version("Wnck", "3.0")
    from gi.repository import Wnck  # noqa: E402
except (ValueError, ImportError):  # pragma: no cover
    Wnck = None

from .theme import rounded_rect, soft_shadow  # noqa: E402


@dataclass
class Rect:
    x: float
    y: float
    w: float
    h: float

    @classmethod
    def from_points(cls, x0, y0, x1, y1):
        return cls(min(x0, x1), min(y0, y1), abs(x1 - x0), abs(y1 - y0))

    def contains(self, px, py):
        return self.x <= px < self.x + self.w and self.y <= py < self.y + self.h

    def intersects(self, o: "Rect"):
        return not (o.x >= self.x + self.w or o.x + o.w <= self.x or o.y >= self.y + self.h
                    or o.y + o.h <= self.y)

    def clamp(self, w, h) -> "Rect":
        x0, y0 = max(0, self.x), max(0, self.y)
        x1, y1 = min(w, self.x + self.w), min(h, self.y + self.h)
        return Rect(x0, y0, max(0, x1 - x0), max(0, y1 - y0))

    def rounded(self) -> "Rect":
        x0, y0 = round(self.x), round(self.y)
        return Rect(x0, y0, round(self.x + self.w) - x0, round(self.y + self.h) - y0)

    def tuple(self):
        return (self.x, self.y, self.w, self.h)


@dataclass
class WindowInfo:
    xid: int
    title: str
    app: str
    rect: Rect          # logical pixels, visible frame (no invisible CSD shadow)
    maximized: bool
    window: object      # Wnck.Window


def display():
    return Gdk.Display.get_default()


def scale_factor() -> int:
    mon = display().get_monitor(0)
    return mon.get_scale_factor() if mon else 1


def root_size():
    root = Gdk.get_default_root_window()
    return root.get_width(), root.get_height()


def grab_screen():
    """The whole X screen as a pixbuf (device pixels) and the device/logical scale."""
    root = Gdk.get_default_root_window()
    w, h = root.get_width(), root.get_height()
    pixbuf = Gdk.pixbuf_get_from_window(root, 0, 0, w, h)
    if pixbuf is None:
        raise RuntimeError("Could not read the screen (is this an X11 session?)")
    return pixbuf, pixbuf.get_width() / w


def pointer_position():
    seat = display().get_default_seat()
    _screen, x, y = seat.get_pointer().get_position()
    return x, y


def monitor_rects():
    out = []
    d = display()
    for i in range(d.get_n_monitors()):
        m = d.get_monitor(i)
        g, wa = m.get_geometry(), m.get_workarea()
        out.append((Rect(g.x, g.y, g.width, g.height), Rect(wa.x, wa.y, wa.width, wa.height)))
    return out


def monitor_at(x, y):
    """(geometry, workarea) of the monitor containing the point."""
    m = display().get_monitor_at_point(int(x), int(y))
    g, wa = m.get_geometry(), m.get_workarea()
    return Rect(g.x, g.y, g.width, g.height), Rect(wa.x, wa.y, wa.width, wa.height)


_EXT_RE = re.compile(r"=\s*(\d+),\s*(\d+),\s*(\d+),\s*(\d+)")


def frame_extents(xid: int):
    """Invisible client-side-decoration margins (left, right, top, bottom) of a window."""
    if not shutil.which("xprop"):
        return None
    try:
        out = subprocess.run(["xprop", "-id", str(xid), "_GTK_FRAME_EXTENTS"],
                             capture_output=True, text=True, timeout=1).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    m = _EXT_RE.search(out)
    return tuple(int(v) for v in m.groups()) if m else None


def list_windows() -> list[WindowInfo]:
    """Visible windows on the current workspace, topmost first."""
    if Wnck is None:
        return []
    screen = Wnck.Screen.get_default()
    screen.force_update()
    workspace = screen.get_active_workspace()
    scale = scale_factor()
    skip = {Wnck.WindowType.DESKTOP, Wnck.WindowType.DOCK, Wnck.WindowType.SPLASHSCREEN,
            Wnck.WindowType.MENU}
    out = []
    for win in reversed(screen.get_windows_stacked() or []):
        if win.is_minimized() or win.get_window_type() in skip:
            continue
        if workspace is not None and not win.is_visible_on_workspace(workspace):
            continue
        x, y, w, h = win.get_geometry()
        ext = frame_extents(win.get_xid())
        if ext:
            left, right, top, bottom = ext
            x, y, w, h = x + left, y + top, w - left - right, h - top - bottom
        if w < 2 or h < 2:
            continue
        app = win.get_application()
        out.append(WindowInfo(xid=win.get_xid(), title=win.get_name() or "",
                              app=(app.get_name() if app else "") or "",
                              rect=Rect(x / scale, y / scale, w / scale, h / scale),
                              maximized=win.is_maximized(), window=win))
    return out


def active_window_fullscreen() -> bool:
    """True while a fullscreen app (video, game, presentation) has the focus."""
    if Wnck is None:
        return False
    screen = Wnck.Screen.get_default()
    if screen is None:
        return False
    screen.force_update()
    win = screen.get_active_window()
    return bool(win and win.is_fullscreen())


def window_at(windows: list[WindowInfo], x, y):
    for info in windows:
        if info.rect.contains(x, y):
            return info
    return None


def is_obscured(windows: list[WindowInfo], target: WindowInfo) -> bool:
    for info in windows:
        if info is target:
            return False
        if info.rect.intersects(target.rect):
            return True
    return False


def crop(pixbuf: GdkPixbuf.Pixbuf, rect: Rect, scale: float) -> GdkPixbuf.Pixbuf:
    """Copy a logical-pixel rectangle out of a device-pixel screen pixbuf."""
    dev = Rect(rect.x * scale, rect.y * scale, rect.w * scale, rect.h * scale).rounded()
    dev = dev.clamp(pixbuf.get_width(), pixbuf.get_height())
    if dev.w < 1 or dev.h < 1:
        raise ValueError("empty selection")
    return pixbuf.new_subpixbuf(int(dev.x), int(dev.y), int(dev.w), int(dev.h)).copy()


def surface_from_pixbuf(pixbuf: GdkPixbuf.Pixbuf) -> cairo.ImageSurface:
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, pixbuf.get_width(), pixbuf.get_height())
    cr = cairo.Context(surf)
    Gdk.cairo_set_source_pixbuf(cr, pixbuf, 0, 0)
    cr.paint()
    surf.flush()
    return surf


def pixbuf_from_surface(surf: cairo.ImageSurface) -> GdkPixbuf.Pixbuf:
    surf.flush()
    return Gdk.pixbuf_get_from_surface(surf, 0, 0, surf.get_width(), surf.get_height())


def window_effect(pixbuf: GdkPixbuf.Pixbuf, scale: float, rounded: bool = True,
                  shadow: bool = True) -> GdkPixbuf.Pixbuf:
    """Round the corners and add a soft drop shadow on a transparent margin (macOS style)."""
    w, h = pixbuf.get_width(), pixbuf.get_height()
    radius = 10 * scale if rounded else 0
    pad = int(round((44 if shadow else 0) * scale))
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w + 2 * pad, h + 2 * pad)
    cr = cairo.Context(surf)
    if shadow:
        soft_shadow(cr, pad, pad, w, h, radius, blur=30 * scale, alpha=0.42, dy=12 * scale)
    rounded_rect(cr, pad, pad, w, h, radius)
    cr.clip()
    Gdk.cairo_set_source_pixbuf(cr, pixbuf, pad, pad)
    cr.paint()
    cr.reset_clip()
    rounded_rect(cr, pad + 0.5, pad + 0.5, w - 1, h - 1, radius)
    cr.set_source_rgba(0, 0, 0, 0.25)
    cr.set_line_width(1)
    cr.stroke()
    return pixbuf_from_surface(surf)


def ocr(pixbuf: GdkPixbuf.Pixbuf, languages: str = "") -> str:
    """Recognise text with Tesseract (raises if it is not installed)."""
    if not shutil.which("tesseract"):
        raise FileNotFoundError("tesseract")
    w, h = pixbuf.get_width(), pixbuf.get_height()
    if w < 1600:  # Tesseract reads screen-sized text far better when upscaled
        factor = 2 if w >= 600 else 3
        pixbuf = pixbuf.scale_simple(w * factor, h * factor, GdkPixbuf.InterpType.BILINEAR)
    with tempfile.TemporaryDirectory(prefix="arc-ocr-") as tmp:
        path = os.path.join(tmp, "capture.png")
        pixbuf.savev(path, "png", [], [])
        cmd = ["tesseract", path, "stdout", "--psm", "3"]
        if languages:
            cmd += ["-l", languages]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip().splitlines()[-1] if proc.stderr.strip()
                           else "tesseract failed")
    lines = [ln.rstrip() for ln in proc.stdout.splitlines()]
    text = "\n".join(lines).strip()
    return re.sub(r"\n{3,}", "\n\n", text)
