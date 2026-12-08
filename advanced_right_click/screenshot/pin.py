"""Pinned screenshots: borderless always-on-top image windows.

Drag to move · scroll to zoom · Ctrl+scroll for opacity · right-click for options ·
Esc or double-click to close.
"""

from __future__ import annotations

import cairo
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk

from . import capture as cap
from . import output
from .icons import draw_icon
from .theme import make_transparent, pill, rounded_rect, soft_shadow
from .theme import menu as menu_widget

M = 18          # shadow margin
RADIUS = 8


class PinWindow(Gtk.Window):
    def __init__(self, app, pixbuf: GdkPixbuf.Pixbuf, path: str | None = None, at=None):
        super().__init__()
        self.app, self.pixbuf, self.path = app, pixbuf, path
        self.zoom = 1.0
        self.alpha = 1.0
        self.locked = False
        self.hover = False
        self.close_hot = False
        self.badge = None
        self.badge_id = None
        self.scaled = None

        scale = cap.scale_factor()
        self.base_w, self.base_h = pixbuf.get_width() / scale, pixbuf.get_height() / scale
        geo, wa = cap.monitor_at(*cap.pointer_position())
        fit = min(1.0, wa.w * 0.6 / self.base_w, wa.h * 0.6 / self.base_h)
        self.zoom = fit

        self.set_decorated(False)
        self.set_keep_above(True)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_type_hint(Gdk.WindowTypeHint.UTILITY)
        self.set_title("Pinned Screenshot")
        self.stick()
        make_transparent(self)
        w, h = self._size()
        self.set_default_size(w, h)
        if at is not None:
            self.move(int(at[0] - M), int(at[1] - M))
        else:
            self.move(int(wa.x + (wa.w - w) / 2), int(wa.y + (wa.h - h) / 2))
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.SCROLL_MASK
                        | Gdk.EventMask.SMOOTH_SCROLL_MASK | Gdk.EventMask.POINTER_MOTION_MASK
                        | Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK
                        | Gdk.EventMask.KEY_PRESS_MASK)
        self.connect("draw", self._draw)
        self.connect("button-press-event", self._press)
        self.connect("scroll-event", self._scroll)
        self.connect("key-press-event", self._key)
        self.connect("motion-notify-event", self._motion)
        self.connect("enter-notify-event", self._enter)
        self.connect("leave-notify-event", self._leave)
        self.connect("size-allocate", lambda *_: self._update_input_shape())

    def _size(self):
        return int(self.base_w * self.zoom) + 2 * M, int(self.base_h * self.zoom) + 2 * M

    def _update_input_shape(self):
        if self.get_window() is None:
            return
        w, h = self._size()
        if self.locked:
            region = cairo.Region()
        else:
            region = cairo.Region(cairo.RectangleInt(M, M, w - 2 * M, h - 2 * M))
        self.input_shape_combine_region(region)

    # ------------------------------------------------------------------ drawing
    def _draw(self, _w, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        w, h = self._size()
        iw, ih = w - 2 * M, h - 2 * M
        cr.push_group()
        soft_shadow(cr, M, M, iw, ih, RADIUS, blur=14, alpha=0.45, dy=4)
        cr.save()
        rounded_rect(cr, M, M, iw, ih, RADIUS)
        cr.clip()
        if self.scaled is None or self.scaled.get_width() != iw:
            interp = GdkPixbuf.InterpType.HYPER if self.zoom < 1 else GdkPixbuf.InterpType.BILINEAR
            self.scaled = self.pixbuf.scale_simple(max(1, iw), max(1, ih), interp)
        Gdk.cairo_set_source_pixbuf(cr, self.scaled, M, M)
        cr.paint()
        cr.restore()
        rounded_rect(cr, M + 0.5, M + 0.5, iw - 1, ih - 1, RADIUS)
        cr.set_source_rgba(1, 1, 1, 0.18) if not self.locked else cr.set_source_rgba(
            0.04, 0.52, 1, 0.6)
        cr.set_line_width(1)
        cr.stroke()
        if self.hover and not self.locked:
            cx, cy = M + 15, M + 15
            cr.arc(cx, cy, 11, 0, 6.2832)
            cr.set_source_rgba(0.08, 0.08, 0.09, 0.85 if self.close_hot else 0.6)
            cr.fill()
            draw_icon(cr, "close", cx - 7, cy - 7, 14, (1, 1, 1, 0.95))
        if self.badge:
            pill(cr, w / 2, h - M - 34, self.badge, 12, bg=(0.08, 0.08, 0.09, 0.82),
                 align="center")
        cr.pop_group_to_source()
        cr.paint_with_alpha(self.alpha)
        return True

    def _show_badge(self, text):
        self.badge = text
        if self.badge_id:
            GLib.source_remove(self.badge_id)

        def clear():
            self.badge, self.badge_id = None, None
            self.queue_draw()
            return False
        self.badge_id = GLib.timeout_add(900, clear)
        self.queue_draw()

    # ------------------------------------------------------------------ behaviour
    def set_zoom(self, zoom):
        zoom = max(0.1, min(zoom, 4.0))
        if abs(zoom - self.zoom) < 1e-3:
            return
        ow, oh = self._size()
        x, y = self.get_position()
        self.zoom = zoom
        nw, nh = self._size()
        self.scaled = None
        self.resize(nw, nh)
        self.move(int(x + (ow - nw) / 2), int(y + (oh - nh) / 2))
        self._show_badge(f"{round(zoom * 100)} %")

    def set_alpha(self, alpha):
        self.alpha = max(0.15, min(alpha, 1.0))
        self._show_badge(f"Opacity {round(self.alpha * 100)} %")

    def set_locked(self, locked):
        self.locked = locked
        self._update_input_shape()
        self.queue_draw()
        if getattr(self.app, "tray", None):
            self.app.tray.refresh()
        if locked:
            output.notify("Pinned screenshot locked",
                          "Clicks pass through it. Unlock from the tray menu.")

    def _press(self, _w, event):
        if event.button == 3:
            self._menu(event)
            return True
        if event.button == 1:
            if event.type == Gdk.EventType._2BUTTON_PRESS:
                self.close()
                return True
            if self.hover and (event.x - M - 15) ** 2 + (event.y - M - 15) ** 2 <= 121:
                self.close()
                return True
            self.begin_move_drag(event.button, int(event.x_root), int(event.y_root), event.time)
        return True

    def _scroll(self, _w, event):
        ok, dx, dy = event.get_scroll_deltas()
        if not ok:
            dy = {Gdk.ScrollDirection.UP: -1, Gdk.ScrollDirection.DOWN: 1}.get(event.direction, 0)
        if event.state & Gdk.ModifierType.CONTROL_MASK:
            self.set_alpha(self.alpha - dy * 0.05)
            self.queue_draw()
        else:
            self.set_zoom(self.zoom * (1 - dy * 0.08))
        return True

    def _key(self, _w, event):
        key, ctrl = event.keyval, event.state & Gdk.ModifierType.CONTROL_MASK
        if key == Gdk.KEY_Escape or (ctrl and key == Gdk.KEY_w):
            self.close()
        elif ctrl and key == Gdk.KEY_c:
            output.copy_image(self.pixbuf)
            self._show_badge("Copied")
        elif key in (Gdk.KEY_plus, Gdk.KEY_equal, Gdk.KEY_KP_Add):
            self.set_zoom(self.zoom * 1.1)
        elif key in (Gdk.KEY_minus, Gdk.KEY_KP_Subtract):
            self.set_zoom(self.zoom / 1.1)
        elif key == Gdk.KEY_0:
            self.set_zoom(1.0)
        elif key in (Gdk.KEY_Left, Gdk.KEY_Right, Gdk.KEY_Up, Gdk.KEY_Down):
            step = 10 if event.state & Gdk.ModifierType.SHIFT_MASK else 1
            x, y = self.get_position()
            self.move(x + {Gdk.KEY_Left: -step, Gdk.KEY_Right: step}.get(key, 0),
                      y + {Gdk.KEY_Up: -step, Gdk.KEY_Down: step}.get(key, 0))
        return True

    def _motion(self, _w, event):
        hot = (event.x - M - 15) ** 2 + (event.y - M - 15) ** 2 <= 121
        if hot != self.close_hot:
            self.close_hot = hot
            self.queue_draw()

    def _enter(self, *_):
        self.hover = True
        self.queue_draw()

    def _leave(self, _w, event):
        if event.detail != Gdk.NotifyType.INFERIOR:
            self.hover = False
            self.queue_draw()

    def _menu(self, event):
        menu = menu_widget()

        def add(label, cb, parent=menu):
            item = Gtk.MenuItem(label=label)
            item.connect("activate", lambda *_: cb())
            parent.append(item)
            return item

        add("Copy", lambda: (output.copy_image(self.pixbuf), self._show_badge("Copied")))
        add("Save As…", lambda: self.app.save_as(output.Capture(self.pixbuf, path=self.path)))
        add("Annotate", lambda: (self.app.open_editor(output.Capture(self.pixbuf, path=self.path)),
                                 self.close()))
        menu.append(Gtk.SeparatorMenuItem())
        zoom_item = Gtk.MenuItem(label="Zoom")
        zoom_menu = menu_widget()
        for pct in (50, 75, 100, 150, 200):
            add(f"{pct} %", lambda p=pct: self.set_zoom(p / 100), zoom_menu)
        zoom_item.set_submenu(zoom_menu)
        menu.append(zoom_item)
        op_item = Gtk.MenuItem(label="Opacity")
        op_menu = menu_widget()
        for pct in (100, 80, 60, 40, 25):
            add(f"{pct} %", lambda p=pct: (self.set_alpha(p / 100), self.queue_draw()), op_menu)
        op_item.set_submenu(op_menu)
        menu.append(op_item)
        add("Lock (click-through)", lambda: self.set_locked(True))
        menu.append(Gtk.SeparatorMenuItem())
        add("Close", self.close)
        menu.show_all()
        menu.attach_to_widget(self, None)
        menu.popup_at_pointer(event)
