"""Full-screen capture overlay: area selection with magnifier, window picking, and the
All-In-One toolbar. Also the self-timer countdown HUD."""

from __future__ import annotations

import math

import cairo
from gi.repository import Gdk, GLib, Gtk

from . import capture as cap
from .capture import Rect
from .icons import draw_icon
from .theme import (ACCENT, HUD_BG, draw_text, hud_panel, make_transparent, pill, rounded_rect,
                    soft_shadow, text_size)

ZOOM, CELLS = 10, 13           # magnifier: 13×13 pixels at 10×
HANDLE_R = 4.5
TOOLBAR_H = 50

TOOLBAR = [
    ("close", "close", "Cancel (Esc)", "action"),
    ("sep", None, None, None),
    ("area", "area", "Capture Selected Area", "mode"),
    ("window", "window", "Capture Window", "mode"),
    ("fullscreen", "fullscreen", "Capture Entire Screen", "mode"),
    ("previous", "previous", "Previous Area", "mode"),
    ("sep", None, None, None),
    ("timer", "timer", "Self-Timer", "cycle"),
    ("text", "text", "Capture Text (OCR)", "toggle"),
    ("sep", None, None, None),
    ("capture", None, "Capture (Enter)", "primary"),
]
TIMER_STEPS = [0, 3, 5, 10]


def _once(callback, *args):
    """Run a callback from an idle/timeout source exactly once, whatever it returns."""
    callback(*args)
    return False


class CaptureOverlay(Gtk.Window):
    def __init__(self, frozen, scale, settings, on_done, on_cancel, mode="area", aio=False,
                 ocr=False, previous: Rect | None = None, live=False, record=False):
        super().__init__(type=Gtk.WindowType.POPUP)
        self.record = record   # picking the area for a screen recording
        self.frozen, self.scale, self.settings = frozen, scale, settings
        self.on_done, self.on_cancel = on_done, on_cancel
        self.mode, self.aio, self.ocr, self.live = mode, aio, ocr, live
        self.previous = previous
        self.timer = 0
        self.sel: Rect | None = None
        self.state = "idle"            # idle | dragging | selected | moving | resizing
        self.anchor = (0.0, 0.0)
        self.press_at = (0.0, 0.0)
        self.orig: Rect | None = None
        self.handle = None
        self.moved = False
        self.space = self.shift = False
        self.space_last = None
        self.pointer = cap.pointer_position()
        self.windows = cap.list_windows() if mode == "window" or not aio else []
        self.hover_win = None
        self.toolbar_rects = []
        self.toolbar_hover = None
        self.toolbar_rect = None
        self.finished = False
        self.img = None
        self.pixels = frozen.get_pixels()
        self.rowstride = frozen.get_rowstride()
        self.channels = frozen.get_n_channels()
        self.W, self.H = cap.root_size()
        if mode == "previous" and previous:
            self.mode, self.sel, self.state = "area", Rect(*previous.tuple()), "selected"

        if live:
            make_transparent(self)
        self.set_app_paintable(True)
        self.move(0, 0)
        self.set_default_size(self.W, self.H)
        self.resize(self.W, self.H)
        self.add_events(Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.BUTTON_PRESS_MASK
                        | Gdk.EventMask.BUTTON_RELEASE_MASK | Gdk.EventMask.KEY_PRESS_MASK
                        | Gdk.EventMask.KEY_RELEASE_MASK | Gdk.EventMask.SCROLL_MASK)
        self.connect("realize", self._on_realize)
        self.connect("draw", self._draw)
        self.connect("motion-notify-event", self._motion)
        self.connect("button-press-event", self._press)
        self.connect("button-release-event", self._release)
        self.connect("key-press-event", self._key_press)
        self.connect("key-release-event", self._key_release)

    # ------------------------------------------------------------------ lifecycle
    def start(self):
        self.show_all()
        self.get_window().raise_()
        GLib.idle_add(self._grab, 0)

    def _on_realize(self, _w):
        gdk_win = self.get_window()
        self.cursor = Gdk.Cursor.new_from_name(self.get_display(), "crosshair")
        gdk_win.set_cursor(self.cursor)
        self.img = gdk_win.create_similar_surface(cairo.CONTENT_COLOR_ALPHA, self.W, self.H)
        cr = cairo.Context(self.img)
        cr.scale(1 / self.scale, 1 / self.scale)
        Gdk.cairo_set_source_pixbuf(cr, self.frozen, 0, 0)
        cr.paint()

    def _grab(self, attempt):
        if self.finished or self.get_window() is None:
            return False
        seat = self.get_display().get_default_seat()
        status = seat.grab(self.get_window(), Gdk.SeatCapabilities.ALL, True, self.cursor,
                           None, None, None)
        if status != Gdk.GrabStatus.SUCCESS and attempt < 40:
            GLib.timeout_add(25, self._grab, attempt + 1)
        return False

    def _finish(self, result):
        if self.finished:
            return
        self.finished = True
        self.get_display().get_default_seat().ungrab()
        self.hide()
        self.destroy()
        if result is None:
            GLib.idle_add(_once, self.on_cancel)
        else:
            result.setdefault("timer", self.timer)
            result.setdefault("ocr", self.ocr)
            GLib.idle_add(_once, self.on_done, result)

    def cancel(self):
        self._finish(None)

    # ------------------------------------------------------------------ geometry helpers
    def _monitor(self):
        return cap.monitor_at(*self.pointer)

    def _target(self) -> Rect | None:
        """What would be captured right now (drawn undimmed)."""
        if self.mode == "window":
            return self.hover_win.rect if self.hover_win else None
        if self.mode == "fullscreen":
            return self._monitor()[0]
        return self.sel if self.sel and (self.sel.w > 0 or self.sel.h > 0) else None

    def _handles(self, r: Rect):
        xs = (r.x, r.x + r.w / 2, r.x + r.w)
        ys = (r.y, r.y + r.h / 2, r.y + r.h)
        names = {(0, 0): "nw", (1, 0): "n", (2, 0): "ne", (0, 1): "w", (2, 1): "e",
                 (0, 2): "sw", (1, 2): "s", (2, 2): "se"}
        return [(name, xs[i], ys[j]) for (i, j), name in names.items()]

    def _handle_at(self, x, y):
        if not self.sel:
            return None
        for name, hx, hy in self._handles(self.sel):
            if abs(x - hx) <= 9 and abs(y - hy) <= 9:
                return name
        return None

    def _pixel(self, x, y):
        dx, dy = int(x * self.scale), int(y * self.scale)
        if not (0 <= dx < self.frozen.get_width() and 0 <= dy < self.frozen.get_height()):
            return (0, 0, 0)
        off = dy * self.rowstride + dx * self.channels
        return tuple(self.pixels[off:off + 3])

    # ------------------------------------------------------------------ drawing
    def _draw(self, _w, cr):
        if self.live:
            cr.set_operator(cairo.OPERATOR_SOURCE)
            cr.set_source_rgba(0, 0, 0, 0)
            cr.paint()
            cr.set_operator(cairo.OPERATOR_OVER)
        elif self.img is not None:
            cr.set_source_surface(self.img, 0, 0)
            cr.paint()
        target = self._target()
        dim = 0.42 if target else 0.22
        cr.set_source_rgba(0, 0, 0, dim)
        cr.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
        cr.rectangle(0, 0, self.W, self.H)
        if target:
            cr.rectangle(*target.tuple())
        cr.fill()
        cr.set_fill_rule(cairo.FILL_RULE_WINDING)

        if target and self.mode == "window":
            self._draw_window_highlight(cr, target)
        elif target and self.mode == "area":
            self._draw_selection(cr, target)

        px, py = self.pointer
        if self.mode == "area" and self.state in ("idle", "dragging", "resizing"):
            if self.settings.get("crosshair"):
                self._draw_crosshair(cr, px, py)
            if self.settings.get("show_magnifier", True) and not self._over_toolbar(px, py):
                self._draw_magnifier(cr, px, py)
        if self.aio:
            self._draw_toolbar(cr)
        elif self.state == "idle":
            self._draw_hint(cr)
        return True

    def _draw_selection(self, cr, r: Rect):
        cr.set_line_width(1)
        cr.set_source_rgba(0, 0, 0, 0.35)
        cr.rectangle(r.x - 1.5, r.y - 1.5, r.w + 3, r.h + 3)
        cr.stroke()
        cr.set_source_rgba(1, 1, 1, 0.95)
        cr.rectangle(r.x - 0.5, r.y - 0.5, r.w + 1, r.h + 1)
        cr.stroke()
        if self.aio and self.state in ("selected", "moving", "resizing"):
            for _name, hx, hy in self._handles(r):
                cr.arc(hx, hy + 0.5, HANDLE_R + 1, 0, 2 * math.pi)
                cr.set_source_rgba(0, 0, 0, 0.25)
                cr.fill()
                cr.arc(hx, hy, HANDLE_R, 0, 2 * math.pi)
                cr.set_source_rgb(1, 1, 1)
                cr.fill()
        if self.state != "idle":
            self._draw_dimensions(cr, r)

    def _draw_dimensions(self, cr, r: Rect):
        w, h = round(r.w * self.scale), round(r.h * self.scale)
        label = f"{w} × {h}"
        tw, th = text_size(cr, label, 12, "Medium")
        bw, bh = tw + 16, th + 8
        x = r.x + r.w - bw
        y = r.y + r.h + 8
        geo = self._monitor()[0]
        if y + bh > geo.y + geo.h - 4:
            y = r.y + r.h - bh - 8
        x = max(geo.x + 4, min(x, geo.x + geo.w - bw - 4))
        pill(cr, x, y, label, 12, bg=(0.08, 0.08, 0.09, 0.82))

    def _draw_window_highlight(self, cr, r: Rect):
        cr.set_source_rgba(ACCENT[0], ACCENT[1], ACCENT[2], 0.16)
        cr.rectangle(*r.tuple())
        cr.fill()
        cr.set_source_rgba(*ACCENT[:3], 0.95)
        cr.set_line_width(2)
        cr.rectangle(r.x + 1, r.y + 1, r.w - 2, r.h - 2)
        cr.stroke()
        win = self.hover_win
        if win:
            name = win.title or win.app
            if win.app and win.title and win.app.lower() not in win.title.lower():
                name = f"{win.app} — {win.title}"
            if len(name) > 70:
                name = name[:68] + "…"
            dims = f"{round(r.w * self.scale)} × {round(r.h * self.scale)}"
            cx, cy = r.x + r.w / 2, r.y + r.h / 2
            draw_icon_bg = (0.08, 0.08, 0.09, 0.82)
            w1, h1 = text_size(cr, name, 13, "Semi-Bold")
            pill(cr, cx, cy - h1 - 16, name, 13, bg=draw_icon_bg, align="center",
                 weight="Semi-Bold", pad=(12, 6))
            pill(cr, cx, cy + 10, dims, 12, bg=draw_icon_bg, align="center")

    def _draw_crosshair(self, cr, x, y):
        cr.set_line_width(1)
        for color, off in (((0, 0, 0, 0.35), 1), ((1, 1, 1, 0.7), 0)):
            cr.set_source_rgba(*color)
            cr.move_to(0, int(y) + 0.5 + off); cr.line_to(self.W, int(y) + 0.5 + off)
            cr.move_to(int(x) + 0.5 + off, 0); cr.line_to(int(x) + 0.5 + off, self.H)
            cr.stroke()

    def _draw_magnifier(self, cr, px, py):
        size = ZOOM * CELLS
        info_h = 26
        mw, mh = size, size + info_h
        geo = self._monitor()[0]
        x, y = px + 24, py + 24
        if x + mw > geo.x + geo.w - 4:
            x = px - 24 - mw
        if y + mh > geo.y + geo.h - 4:
            y = py - 24 - mh
        soft_shadow(cr, x, y, mw, mh, 12, blur=14, alpha=0.5, dy=4)
        cr.save()
        rounded_rect(cr, x, y, mw, mh, 12)
        cr.clip()
        cr.set_source_rgb(0.1, 0.1, 0.1)
        cr.paint()
        # zoomed pixels
        cr.save()
        cr.rectangle(x, y, size, size)
        cr.clip()
        cr.translate(x, y)
        k = ZOOM * self.scale
        cr.scale(k, k)
        dx, dy = int(px * self.scale), int(py * self.scale)
        half = CELLS // 2
        if self.img is not None and not self.live:
            cr.set_source_surface(self.img, -(dx - half) / self.scale, -(dy - half) / self.scale)
        else:
            Gdk.cairo_set_source_pixbuf(cr, self.frozen, -(dx - half), -(dy - half))
        cr.get_source().set_filter(cairo.FILTER_NEAREST)
        cr.paint()
        cr.restore()
        # pixel grid + centre pixel
        cr.set_line_width(1)
        cr.set_source_rgba(0, 0, 0, 0.13)
        for i in range(1, CELLS):
            cr.move_to(x + i * ZOOM + 0.5, y); cr.line_to(x + i * ZOOM + 0.5, y + size)
            cr.move_to(x, y + i * ZOOM + 0.5); cr.line_to(x + size, y + i * ZOOM + 0.5)
        cr.stroke()
        cx, cy = x + half * ZOOM, y + half * ZOOM
        cr.set_source_rgba(0, 0, 0, 0.8)
        cr.rectangle(cx - 0.5, cy - 0.5, ZOOM + 1, ZOOM + 1)
        cr.stroke()
        cr.set_source_rgba(1, 1, 1, 0.95)
        cr.rectangle(cx + 0.5, cy + 0.5, ZOOM - 1, ZOOM - 1)
        cr.stroke()
        # info strip: coordinates + colour
        cr.set_source_rgba(0.09, 0.09, 0.1, 0.96)
        cr.rectangle(x, y + size, mw, info_h)
        cr.fill()
        r, g, b = self._pixel(px, py)
        draw_text(cr, x + 9, y + size + 6, f"{dx}, {dy}", 11, (1, 1, 1, 0.85), "Medium")
        hex_label = f"#{r:02X}{g:02X}{b:02X}"
        tw, _th = text_size(cr, hex_label, 11, "Medium")
        draw_text(cr, x + mw - tw - 9, y + size + 6, hex_label, 11, (1, 1, 1, 0.6), "Medium")
        rounded_rect(cr, x + mw - tw - 23, y + size + 8, 10, 10, 3)
        cr.set_source_rgb(r / 255, g / 255, b / 255)
        cr.fill_preserve()
        cr.set_source_rgba(1, 1, 1, 0.4)
        cr.stroke()
        cr.restore()
        rounded_rect(cr, x + 0.5, y + 0.5, mw - 1, mh - 1, 12)
        cr.set_source_rgba(1, 1, 1, 0.22)
        cr.stroke()

    def _draw_hint(self, cr):
        geo = self._monitor()[0]
        text = ("Drag to capture an area  ·  Click a window  ·  Space: window mode  ·  "
                "Esc: cancel") if self.mode == "area" else (
            "Click a window to capture it  ·  Space: area mode  ·  Esc: cancel"
            if self.mode == "window" else "Click to capture this screen  ·  Esc: cancel")
        if self.ocr:
            text = "Select the text to copy  ·  Esc: cancel"
        elif self.record:
            text = ("Drag to select the area to record  ·  Click a window to record it  ·  "
                    "Esc: cancel") if self.mode == "area" else (
                "Click a window to record it  ·  Space: area mode  ·  Esc: cancel")
        tw, th = text_size(cr, text, 13, "Medium")
        x = geo.x + geo.w / 2
        y = geo.y + geo.h - th - 64
        pill(cr, x, y, text, 13, bg=(0.1, 0.1, 0.11, 0.85), align="center", pad=(16, 9))

    # -- All-In-One toolbar
    def _toolbar_layout(self, cr):
        items = []
        x = 0
        for item_id, icon, tip, kind in TOOLBAR:
            if item_id == "sep":
                items.append((item_id, x + 8, 1))
                x += 17
                continue
            if kind == "primary":
                tw, _ = text_size(cr, "Capture", 13, "Semi-Bold")
                w = tw + 28
            elif item_id == "timer":
                label = "Off" if not self.timer else f"{self.timer}s"
                tw, _ = text_size(cr, label, 12, "Medium")
                w = 38 + tw
            else:
                w = 38
            items.append((item_id, x, w))
            x += w + 4
        total = x - 4
        geo = self._monitor()[0]
        tx = geo.x + (geo.w - total - 20) / 2
        ty = geo.y + geo.h - TOOLBAR_H - 44
        self.toolbar_rect = Rect(tx, ty, total + 20, TOOLBAR_H)
        self.toolbar_rects = [(i, Rect(tx + 10 + ox, ty + 7, w, TOOLBAR_H - 14))
                              for i, ox, w in items if i != "sep"]
        return [(i, tx + 10 + ox, w) for i, ox, w in items]

    def _over_toolbar(self, x, y):
        return self.aio and self.toolbar_rect is not None and self.toolbar_rect.contains(x, y)

    def _draw_toolbar(self, cr):
        layout = self._toolbar_layout(cr)
        r = self.toolbar_rect
        hud_panel(cr, r.x, r.y, r.w, r.h, 13, bg=HUD_BG)
        meta = {i: (icon, tip, kind) for i, icon, tip, kind in TOOLBAR}
        for item_id, x, w in layout:
            if item_id == "sep":
                cr.set_source_rgba(1, 1, 1, 0.16)
                cr.rectangle(x, r.y + 13, 1, r.h - 26)
                cr.fill()
                continue
            icon, tip, kind = meta[item_id]
            br = Rect(x, r.y + 7, w, r.h - 14)
            active = (kind == "mode" and item_id == self.mode and not (
                item_id == "area" and self.state == "selected" and self._is_previous())) or (
                item_id == "previous" and self._is_previous()) or (
                item_id == "text" and self.ocr) or (item_id == "timer" and self.timer)
            hovered = self.toolbar_hover == item_id
            if kind == "primary":
                rounded_rect(cr, br.x, br.y + 4, br.w, br.h - 8, 7)
                cr.set_source_rgba(*ACCENT[:3], 1.0 if not hovered else 0.85)
                cr.fill()
                tw, th = text_size(cr, "Capture", 13, "Semi-Bold")
                draw_text(cr, br.x + (br.w - tw) / 2, br.y + (br.h - th) / 2, "Capture", 13,
                          (1, 1, 1, 1), "Semi-Bold")
                continue
            if active or hovered:
                rounded_rect(cr, br.x, br.y, br.w, br.h, 8)
                cr.set_source_rgba(1, 1, 1, 0.22 if active else 0.11)
                cr.fill()
            color = (1, 1, 1, 0.95)
            draw_icon(cr, icon, br.x + 8, br.y + (br.h - 22) / 2, 22, color)
            if item_id == "timer":
                label = "Off" if not self.timer else f"{self.timer}s"
                _tw, th = text_size(cr, label, 12, "Medium")
                draw_text(cr, br.x + 33, br.y + (br.h - th) / 2, label, 12, (1, 1, 1, 0.85),
                          "Medium")
        if self.toolbar_hover:
            tip = meta[self.toolbar_hover][1]
            hr = dict(self.toolbar_rects)[self.toolbar_hover]
            tw, th = text_size(cr, tip, 12, "Medium")
            pill(cr, hr.x + hr.w / 2, r.y - th - 18, tip, 12, bg=(0.1, 0.1, 0.11, 0.9),
                 align="center")

    def _is_previous(self):
        return bool(self.previous and self.sel and self.sel.tuple() == self.previous.tuple())

    def _toolbar_click(self, item_id):
        if item_id == "close":
            self.cancel()
        elif item_id in ("area", "window", "fullscreen"):
            self.mode = item_id
            if item_id == "window" and not self.windows:
                self.windows = cap.list_windows()
                self.hover_win = cap.window_at(self.windows, *self.pointer)
            if item_id != "area":
                self.sel, self.state = None, "idle"
        elif item_id == "previous":
            if self.previous:
                self.mode, self.sel, self.state = "area", Rect(*self.previous.tuple()), "selected"
        elif item_id == "timer":
            self.timer = TIMER_STEPS[(TIMER_STEPS.index(self.timer) + 1) % len(TIMER_STEPS)]
        elif item_id == "text":
            self.ocr = not self.ocr
            if self.ocr and self.mode != "area":
                self.mode = "area"
        elif item_id == "capture":
            self._capture_now()
        self.queue_draw()

    def _capture_now(self):
        if self.mode == "area":
            if self.sel and self.sel.w >= 2 and self.sel.h >= 2:
                self._finish({"kind": "area", "rect": self.sel})
        elif self.mode == "fullscreen":
            self._finish({"kind": "fullscreen", "rect": self._monitor()[0]})
        elif self.mode == "window" and self.hover_win:
            self._finish({"kind": "window", "rect": self.hover_win.rect, "window": self.hover_win,
                          "windows": self.windows})

    # ------------------------------------------------------------------ input
    def _motion(self, _w, event):
        x, y = event.x_root, event.y_root
        prev = self.pointer
        self.pointer = (x, y)
        if self.aio:
            hit = None
            for item_id, rect in self.toolbar_rects:
                if rect.contains(x, y):
                    hit = item_id
            self.toolbar_hover = hit
        if self.state == "dragging":
            if self.space and self.space_last:
                ddx, ddy = x - self.space_last[0], y - self.space_last[1]
                self.anchor = (self.anchor[0] + ddx, self.anchor[1] + ddy)
            self.space_last = (x, y)
            ax, ay = self.anchor
            ex, ey = x, y
            if self.shift:
                side = max(abs(ex - ax), abs(ey - ay))
                ex = ax + math.copysign(side, ex - ax or 1)
                ey = ay + math.copysign(side, ey - ay or 1)
            self.sel = Rect.from_points(ax, ay, ex, ey)
            if abs(x - self.press_at[0]) > 3 or abs(y - self.press_at[1]) > 3:
                self.moved = True
        elif self.state == "moving" and self.orig:
            nx = min(max(0, self.orig.x + x - self.press_at[0]), self.W - self.orig.w)
            ny = min(max(0, self.orig.y + y - self.press_at[1]), self.H - self.orig.h)
            self.sel = Rect(nx, ny, self.orig.w, self.orig.h)
        elif self.state == "resizing" and self.orig:
            o = self.orig
            x0, y0, x1, y1 = o.x, o.y, o.x + o.w, o.y + o.h
            if "w" in self.handle:
                x0 = x
            if "e" in self.handle:
                x1 = x
            if "n" in self.handle:
                y0 = y
            if "s" in self.handle:
                y1 = y
            self.sel = Rect.from_points(x0, y0, x1, y1)
        if self.mode == "window":
            self.hover_win = cap.window_at(self.windows, x, y)
        if self.aio and self.state == "selected" and self.sel:
            h = self._handle_at(x, y)
            name = {"n": "n-resize", "s": "s-resize", "e": "e-resize", "w": "w-resize",
                    "ne": "ne-resize", "nw": "nw-resize", "se": "se-resize",
                    "sw": "sw-resize"}.get(h)
            if not name:
                name = "move" if self.sel.contains(x, y) else "crosshair"
            if self._over_toolbar(x, y):
                name = "default"
            self.get_window().set_cursor(Gdk.Cursor.new_from_name(self.get_display(), name))
        if prev != self.pointer:
            self.queue_draw()
        return True

    def _press(self, _w, event):
        x, y = event.x_root, event.y_root
        if event.button == 3:
            self.cancel()
            return True
        if event.button != 1:
            return True
        if self._over_toolbar(x, y):
            for item_id, rect in self.toolbar_rects:
                if rect.contains(x, y):
                    self._toolbar_click(item_id)
            return True
        if event.type == Gdk.EventType._2BUTTON_PRESS:
            if self.aio and self.sel and self.sel.contains(x, y):
                self._capture_now()
            return True
        self.press_at = (x, y)
        self.moved = False
        if self.mode != "area":
            return True
        if self.aio and self.sel and self.state == "selected":
            handle = self._handle_at(x, y)
            if handle:
                self.state, self.handle, self.orig = "resizing", handle, Rect(*self.sel.tuple())
                return True
            if self.sel.contains(x, y):
                self.state, self.orig = "moving", Rect(*self.sel.tuple())
                return True
        self.state = "dragging"
        self.anchor = (x, y)
        self.space_last = (x, y)
        self.sel = Rect(x, y, 0, 0)
        self.queue_draw()
        return True

    def _release(self, _w, event):
        if event.button != 1:
            return True
        x, y = event.x_root, event.y_root
        if self._over_toolbar(x, y) and self.state not in ("dragging", "moving", "resizing"):
            return True
        if self.mode == "window":
            win = cap.window_at(self.windows, x, y)
            if win:
                self._finish({"kind": "window", "rect": win.rect, "window": win,
                              "windows": self.windows})
            return True
        if self.mode == "fullscreen":
            self._finish({"kind": "fullscreen", "rect": cap.monitor_at(x, y)[0]})
            return True
        if self.state == "dragging":
            if not self.moved or not self.sel or self.sel.w < 3 or self.sel.h < 3:
                self.sel, self.state = None, "idle"
                if not self.aio and not self.ocr:
                    # A click without dragging captures the window under the pointer.
                    win = cap.window_at(self.windows or cap.list_windows(), x, y)
                    if win:
                        self._finish({"kind": "window", "rect": win.rect, "window": win,
                                      "windows": self.windows})
                    else:
                        self._finish({"kind": "fullscreen", "rect": cap.monitor_at(x, y)[0]})
                self.queue_draw()
                return True
            self.sel = self.sel.rounded()
            if self.aio:
                self.state = "selected"
            else:
                self._finish({"kind": "area", "rect": self.sel})
        elif self.state in ("moving", "resizing"):
            self.sel = self.sel.rounded() if self.sel else None
            self.state = "selected"
        self.queue_draw()
        return True

    def _key_press(self, _w, event):
        key = event.keyval
        if key == Gdk.KEY_Escape:
            self.cancel()
        elif key in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            self._capture_now()
        elif key == Gdk.KEY_space:
            if self.state == "dragging":
                self.space = True
                self.space_last = self.pointer
            elif not self.space:
                self.space = True
                self.mode = "window" if self.mode == "area" else "area"
                if self.mode == "window":
                    self.windows = self.windows or cap.list_windows()
                    self.hover_win = cap.window_at(self.windows, *self.pointer)
                self.sel, self.state = None, "idle"
        elif key in (Gdk.KEY_Shift_L, Gdk.KEY_Shift_R):
            self.shift = True
        elif key in (Gdk.KEY_Left, Gdk.KEY_Right, Gdk.KEY_Up, Gdk.KEY_Down):
            step = 10 if event.state & Gdk.ModifierType.SHIFT_MASK else 1
            dx = {Gdk.KEY_Left: -step, Gdk.KEY_Right: step}.get(key, 0)
            dy = {Gdk.KEY_Up: -step, Gdk.KEY_Down: step}.get(key, 0)
            if self.aio and self.sel and self.state == "selected":
                if event.state & Gdk.ModifierType.MOD1_MASK:   # Alt: resize
                    self.sel = Rect(self.sel.x, self.sel.y, max(1, self.sel.w + dx),
                                    max(1, self.sel.h + dy))
                else:
                    self.sel = Rect(self.sel.x + dx, self.sel.y + dy, self.sel.w, self.sel.h)
            else:
                seat = self.get_display().get_default_seat()
                x, y = self.pointer
                seat.get_pointer().warp(self.get_screen(), int(x + dx), int(y + dy))
                self.pointer = (x + dx, y + dy)
        self.queue_draw()
        return True

    def _key_release(self, _w, event):
        if event.keyval == Gdk.KEY_space:
            self.space = False
        elif event.keyval in (Gdk.KEY_Shift_L, Gdk.KEY_Shift_R):
            self.shift = False
        return True


class Countdown(Gtk.Window):
    """A macOS-style HUD that counts down before a timed capture."""

    SIZE = 168

    def __init__(self, seconds: int, on_done, on_cancel):
        super().__init__(type=Gtk.WindowType.POPUP)
        self.left = seconds
        self.on_done, self.on_cancel = on_done, on_cancel
        make_transparent(self)
        self.set_default_size(self.SIZE, self.SIZE)
        geo, _wa = cap.monitor_at(*cap.pointer_position())
        self.move(int(geo.x + (geo.w - self.SIZE) / 2), int(geo.y + (geo.h - self.SIZE) / 2))
        self.connect("draw", self._draw)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.connect("button-press-event", lambda *_: self._cancel())

    def start(self):
        self.show_all()
        GLib.timeout_add(1000, self._tick)

    def _cancel(self):
        self.left = -1
        self.destroy()
        GLib.idle_add(_once, self.on_cancel)

    def _tick(self):
        if self.left < 0:
            return False
        self.left -= 1
        if self.left <= 0:
            self.destroy()
            GLib.timeout_add(150, _once, self.on_done)   # let the HUD disappear first
            return False
        self.queue_draw()
        return True

    def _draw(self, _w, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        s = self.SIZE
        rounded_rect(cr, 0, 0, s, s, 28)
        cr.set_source_rgba(0.1, 0.1, 0.11, 0.82)
        cr.fill()
        num = str(max(self.left, 0))
        tw, th = text_size(cr, num, 76, "Bold")
        draw_text(cr, (s - tw) / 2, (s - th) / 2 - 12, num, 76, (1, 1, 1, 0.95), "Bold")
        cap_text = "Click to cancel"
        tw, th = text_size(cr, cap_text, 12, "Medium")
        draw_text(cr, (s - tw) / 2, s - th - 18, cap_text, 12, (1, 1, 1, 0.55), "Medium")
        return True
