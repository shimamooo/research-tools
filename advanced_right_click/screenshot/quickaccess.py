"""Quick Access Overlay: floating capture thumbnails in a screen corner.

Hover a thumbnail for Copy / Save and corner buttons (close, pin, annotate, delete); click it
to annotate; drag it into any app that accepts files or images. (Dropped on a terminal logged
in to another machine over SSH, the SSH drop service copies it there: see sshdropd.)
"""

from __future__ import annotations

import os

import cairo
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk

from .. import sshdrop
from . import capture as cap
from . import output
from .anim import Animation, ease_out
from .icons import draw_icon
from .theme import make_transparent, rounded_rect, soft_shadow, text_size, draw_text
from .theme import menu as menu_widget

MARGIN = 24          # transparent border for the shadow
EDGE = 18            # distance from the screen edge
SPACING = 12
MAX_W, MAX_H = 232, 164
MIN_W, MIN_H = 132, 86
RADIUS = 12
CORNER_R = 12        # corner button radius
MAX_CARDS = 4

TARGETS = [Gtk.TargetEntry.new("text/uri-list", 0, 0), Gtk.TargetEntry.new("image/png", 0, 1)]
VIDEO_TARGETS = TARGETS[:1]   # a recording is dragged as its file only

DOCK_SCHEMA = "org.gnome.shell.extensions.dash-to-dock"
DOCK_IDS = ("ubuntu-dock@ubuntu.com", "dash-to-dock@micxgx.gmail.com")
DOCK_PADDING = 28    # dock thickness beyond its icon size (Yaru / Ubuntu Dock)


def dock_reserve(x, y):
    """(edge, px) an auto-hiding Ubuntu Dock / Dash to Dock may cover on this monitor, or None.

    A fixed dock already shrinks the work area, but an auto-hiding one doesn't: while it is
    out it covers whatever sits at that edge and GNOME Shell takes every click over it.
    """
    # Gio.Settings aborts the process on an unknown schema or key, so check them all first.
    source = Gio.SettingsSchemaSource.get_default()
    schema = source and source.lookup(DOCK_SCHEMA, True)
    shell_schema = source and source.lookup("org.gnome.shell", True)
    needed = ("dock-fixed", "multi-monitor", "dock-position", "dash-max-icon-size")
    if not (schema and shell_schema and all(schema.has_key(k) for k in needed)):
        return None
    shell = Gio.Settings.new("org.gnome.shell")
    enabled = set(shell.get_strv("enabled-extensions"))
    disabled = set(shell.get_strv("disabled-extensions"))
    ubuntu = "ubuntu" in os.environ.get("XDG_CURRENT_DESKTOP", "").lower()
    if not (enabled & set(DOCK_IDS) or (ubuntu and DOCK_IDS[0] not in disabled)):
        return None
    dock = Gio.Settings.new(DOCK_SCHEMA)
    if dock.get_boolean("dock-fixed"):
        return None
    if not dock.get_boolean("multi-monitor"):
        display = Gdk.Display.get_default()
        monitor = display.get_monitor_at_point(int(x), int(y))
        wanted = "primary"
        if schema.has_key("preferred-monitor-by-connector"):
            wanted = dock.get_string("preferred-monitor-by-connector") or "primary"
        if wanted != "primary":
            if monitor.get_model() != wanted:
                return None
        elif not (monitor.is_primary() or display.get_primary_monitor() is None):
            return None
    edge = dock.get_string("dock-position").lower()
    return edge, dock.get_int("dash-max-icon-size") + DOCK_PADDING


class QuickAccess:
    """Keeps the stack of cards and lays them out."""

    def __init__(self, app):
        self.app = app
        self.cards: list[Card] = []

    def add(self, capture: output.Capture):
        card = Card(self, capture)
        self.cards.append(card)
        while len([c for c in self.cards if not c.closing]) > MAX_CARDS:
            next(c for c in self.cards if not c.closing).close()
        self.layout(new=card)
        return card

    def remove(self, card):
        if card in self.cards:
            self.cards.remove(card)
        self.layout()

    def layout(self, new=None):
        cards = [c for c in self.cards if not c.closing]
        if not cards:
            return
        pointer = cap.pointer_position()
        geo, wa = cap.monitor_at(*pointer)
        side = self.app.settings.get("overlay_side", "left")
        # Keep clear of an auto-hiding dock: once it slides out it eats clicks on the cards.
        left = right = bottom = 0
        dock = dock_reserve(*pointer)
        if dock:
            edge, px = dock
            if edge == "left":
                left = max(0, geo.x + px - wa.x)
            elif edge == "right":
                right = max(0, (wa.x + wa.w) - (geo.x + geo.w - px))
            elif edge == "bottom":
                bottom = max(0, (wa.y + wa.h) - (geo.y + geo.h - px))
        y = wa.y + wa.h - bottom - EDGE
        for card in reversed(cards):           # newest at the bottom
            y -= card.card_h
            if side == "right":
                x = wa.x + wa.w - right - EDGE - card.card_w
            else:
                x = wa.x + left + EDGE
            target = (int(x - MARGIN), int(y - MARGIN))
            if card is new:
                card.slide_in(target, side, wa)
            else:
                card.glide_to(target)
            y -= SPACING


class Card(Gtk.Window):
    def __init__(self, manager: QuickAccess, capture: output.Capture):
        super().__init__(type=Gtk.WindowType.POPUP)
        self.manager, self.capture = manager, capture
        self.settings = manager.app.settings
        self.closing = False
        self.hover = 0.0
        self.hovering = False
        self.hot = None
        self.pressed = None
        self.dragging = False
        self.flash_text = None
        self.flash_icon = "check"
        self.anim = None
        self.hover_anim = None
        self.autoclose_id = None

        pw, ph = capture.pixbuf.get_width(), capture.pixbuf.get_height()
        scale = min(MAX_W / pw, MAX_H / ph, 1.0)
        tw, th = max(1, int(pw * scale)), max(1, int(ph * scale))
        self.card_w, self.card_h = max(MIN_W, tw), max(MIN_H, th)
        self.thumb = capture.pixbuf.scale_simple(tw, th, GdkPixbuf.InterpType.HYPER)
        self.thumb_xy = ((self.card_w - tw) / 2, (self.card_h - th) / 2)

        make_transparent(self)
        self.set_default_size(self.card_w + 2 * MARGIN, self.card_h + 2 * MARGIN)
        self.add_events(Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.BUTTON_PRESS_MASK
                        | Gdk.EventMask.BUTTON_RELEASE_MASK | Gdk.EventMask.ENTER_NOTIFY_MASK
                        | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        self.connect("draw", self._draw)
        self.connect("motion-notify-event", self._motion)
        self.connect("enter-notify-event", self._enter)
        self.connect("leave-notify-event", self._leave)
        self.connect("button-press-event", self._press)
        self.connect("button-release-event", self._release)
        self.connect("realize", self._realize)
        self.video = capture.kind == "video"
        self.drag_source_set(Gdk.ModifierType.BUTTON1_MASK,
                             VIDEO_TARGETS if self.video else TARGETS,
                             Gdk.DragAction.COPY | Gdk.DragAction.MOVE)
        self.connect("drag-begin", self._drag_begin)
        self.connect("drag-data-get", self._drag_data_get)
        self.connect("drag-end", self._drag_end)
        self.connect("drag-failed", self._drag_failed)
        self.drag_failed = False

    # ------------------------------------------------------------------ placement
    def _realize(self, _w):
        # Only the card itself (not the shadow margin) takes clicks.
        region = cairo.Region(cairo.RectangleInt(MARGIN, MARGIN, self.card_w, self.card_h))
        self.input_shape_combine_region(region)

    def slide_in(self, target, side, wa):
        start_x = (wa.x - self.card_w - 2 * MARGIN) if side == "left" else (wa.x + wa.w)
        self.pos = (start_x, target[1])
        self.move(*map(int, self.pos))
        self.show_all()
        self.glide_to(target, 340)
        self._schedule_autoclose()

    def glide_to(self, target, duration=240):
        if self.anim:
            self.anim.cancel()
        start = getattr(self, "pos", target)

        def step(t):
            self.pos = (start[0] + (target[0] - start[0]) * t, start[1] + (target[1] - start[1]) * t)
            self.move(int(self.pos[0]), int(self.pos[1]))
        self.anim = Animation(duration, step, easing=ease_out)

    def close(self, *_):
        if self.closing:
            return
        self.closing = True
        if self.autoclose_id:
            GLib.source_remove(self.autoclose_id)
            self.autoclose_id = None
        self.manager.layout()
        _geo, wa = cap.monitor_at(*cap.pointer_position())
        side = self.settings.get("overlay_side", "left")
        start = getattr(self, "pos", (0, 0))
        end_x = (wa.x - self.card_w - 2 * MARGIN) if side == "left" else wa.x + wa.w + 10
        if self.anim:
            self.anim.cancel()

        def step(t):
            self.pos = (start[0] + (end_x - start[0]) * t, start[1])
            self.move(int(self.pos[0]), int(self.pos[1]))

        def done():
            self.destroy()
            self.manager.remove(self)
        self.anim = Animation(220, step, done, easing=lambda t: t * t)

    def _schedule_autoclose(self):
        """(Re)start the countdown; it waits while the pointer is on the card or dragging it."""
        seconds = int(self.settings.get("overlay_autoclose", 0) or 0)
        if seconds <= 0 or self.closing:
            return
        if self.autoclose_id:
            GLib.source_remove(self.autoclose_id)

        def fire():
            self.autoclose_id = None
            if self.hovering or self.dragging:
                self._schedule_autoclose()
            else:
                self.close()
            return False
        self.autoclose_id = GLib.timeout_add_seconds(seconds, fire)

    # ------------------------------------------------------------------ layout of controls
    def _controls(self):
        w, h = self.card_w, self.card_h
        m = MARGIN
        inset = 6 + CORNER_R
        corners = {
            "close": (m + inset, m + inset, "close"),
            "pin": (m + w - inset, m + inset, "pin"),
            "annotate": (m + inset, m + h - inset, "pencil"),
            "delete": (m + w - inset, m + h - inset, "trash"),
        }
        if self.video:   # nothing to annotate or pin: click the card to play it
            del corners["pin"], corners["annotate"]
        pw, ph = 86, 28
        stacked = h >= 110
        if stacked:
            pills = {"copy": (m + (w - pw) / 2, m + h / 2 - ph - 3, pw, ph),
                     "save": (m + (w - pw) / 2, m + h / 2 + 3, pw, ph)}
        else:
            pw = min(pw, (w - 16) / 2)
            pills = {"copy": (m + w / 2 - pw - 3, m + (h - ph) / 2, pw, ph),
                     "save": (m + w / 2 + 3, m + (h - ph) / 2, pw, ph)}
        return corners, pills

    def _hit(self, x, y):
        corners, pills = self._controls()
        for name, (cx, cy, _icon) in corners.items():
            if (x - cx) ** 2 + (y - cy) ** 2 <= (CORNER_R + 2) ** 2:
                return name
        for name, (px, py, pw, ph) in pills.items():
            if px <= x <= px + pw and py <= y <= py + ph:
                return name
        if MARGIN <= x <= MARGIN + self.card_w and MARGIN <= y <= MARGIN + self.card_h:
            return "card"
        return None

    # ------------------------------------------------------------------ drawing
    def _draw(self, _w, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        m, w, h = MARGIN, self.card_w, self.card_h
        soft_shadow(cr, m, m, w, h, RADIUS, blur=18, alpha=0.5, dy=6)
        cr.save()
        rounded_rect(cr, m, m, w, h, RADIUS)
        cr.clip()
        cr.set_source_rgb(0.16, 0.16, 0.17)
        cr.paint()
        if self.capture.pixbuf.get_has_alpha():
            from .theme import checkerboard
            checkerboard(cr, m, m, w, h, 7)
        Gdk.cairo_set_source_pixbuf(cr, self.thumb, m + self.thumb_xy[0], m + self.thumb_xy[1])
        cr.paint()
        if self.hover > 0.01:
            cr.set_source_rgba(0, 0, 0, 0.42 * self.hover)
            cr.paint()
        cr.restore()
        if self.video and self.hover < 0.99:
            self._draw_video_badge(cr, 1 - self.hover)
        rounded_rect(cr, m + 0.5, m + 0.5, w - 1, h - 1, RADIUS)
        cr.set_source_rgba(1, 1, 1, 0.16)
        cr.set_line_width(1)
        cr.stroke()
        if self.hover > 0.01:
            self._draw_controls(cr, self.hover)
        if self.flash_text:
            tw, th = text_size(cr, self.flash_text, 14, "Semi-Bold")
            bw, bh = tw + 44, th + 16
            bx, by = m + (w - bw) / 2, m + (h - bh) / 2
            rounded_rect(cr, bx, by, bw, bh, bh / 2)
            cr.set_source_rgba(0.1, 0.1, 0.11, 0.9)
            cr.fill()
            if self.flash_icon:
                draw_icon(cr, self.flash_icon, bx + 10, by + (bh - 18) / 2, 18,
                          (0.2, 0.85, 0.4, 1))
                draw_text(cr, bx + 32, by + 8, self.flash_text, 14, (1, 1, 1, 1), "Semi-Bold")
            else:
                draw_text(cr, bx + 22, by + 8, self.flash_text, 14, (1, 1, 1, 1), "Semi-Bold")
        return True

    def _draw_video_badge(self, cr, a):
        """A play mark and the length of the recording, bottom left."""
        from .record import clock
        text = clock(getattr(self.capture, "duration", 0) or 0)
        tw, th = text_size(cr, text, 12, "Semi-Bold")
        bw, bh = tw + 30, th + 8
        bx, by = MARGIN + 8, MARGIN + self.card_h - bh - 8
        rounded_rect(cr, bx, by, bw, bh, bh / 2)
        cr.set_source_rgba(0, 0, 0, 0.62 * a)
        cr.fill()
        cy = by + bh / 2
        cr.move_to(bx + 10, cy - 5)
        cr.line_to(bx + 18, cy)
        cr.line_to(bx + 10, cy + 5)
        cr.close_path()
        cr.set_source_rgba(1, 1, 1, 0.95 * a)
        cr.fill()
        draw_text(cr, bx + 23, by + 4, text, 12, (1, 1, 1, 0.95 * a), "Semi-Bold")

    def _draw_controls(self, cr, a):
        corners, pills = self._controls()
        for name, (cx, cy, icon) in corners.items():
            cr.arc(cx, cy, CORNER_R, 0, 6.2832)
            cr.set_source_rgba(0.08, 0.08, 0.09, (0.82 if self.hot == name else 0.55) * a)
            cr.fill_preserve()
            cr.set_source_rgba(1, 1, 1, 0.18 * a)
            cr.set_line_width(1)
            cr.stroke()
            draw_icon(cr, icon, cx - 7, cy - 7, 14, (1, 1, 1, 0.95 * a))
        for name, (px, py, pw, ph) in pills.items():
            rounded_rect(cr, px, py, pw, ph, 7)
            cr.set_source_rgba(1, 1, 1, (0.34 if self.hot == name else 0.2) * a)
            cr.fill_preserve()
            cr.set_source_rgba(1, 1, 1, 0.22 * a)
            cr.stroke()
            label = "Copy" if name == "copy" else ("Save As…" if self._saved() else "Save")
            tw, th = text_size(cr, label, 13, "Semi-Bold")
            draw_text(cr, px + (pw - tw) / 2, py + (ph - th) / 2, label, 13, (1, 1, 1, a),
                      "Semi-Bold")

    def _saved(self):
        return bool(self.capture.path and not self.capture.temporary
                    and os.path.exists(self.capture.path))

    # ------------------------------------------------------------------ events
    def _fade_hover(self, target):
        if self.hover_anim:
            self.hover_anim.cancel()
        start = self.hover

        def step(t):
            self.hover = start + (target - start) * t
            self.queue_draw()
        self.hover_anim = Animation(130, step)

    def _enter(self, *_):
        self.hovering = True
        self._fade_hover(1.0)

    def _leave(self, _w, event):
        if event.detail == Gdk.NotifyType.INFERIOR:
            return
        self.hovering = False
        self.hot = None
        self._fade_hover(0.0)
        self._schedule_autoclose()   # full delay again once you move away

    def _motion(self, _w, event):
        hot = self._hit(event.x, event.y)
        if hot != self.hot:
            self.hot = hot
            self.queue_draw()
        return False

    def _press(self, _w, event):
        if event.button == 3:
            self._menu(event)
            return True
        self.pressed = self._hit(event.x, event.y)
        self.dragging = False
        return False

    def _release(self, _w, event):
        if event.button != 1 or self.dragging:
            return False
        hit = self._hit(event.x, event.y)
        if hit and hit == self.pressed:
            self.activate_control(hit)
        self.pressed = None
        return False

    def activate_control(self, name):
        app = self.manager.app
        after = self.settings.get("overlay_close_after_action", True)
        if name == "close":
            self.close()
        elif name == "copy":
            if self.video:
                output.copy_files([self.capture.path])
            else:
                output.copy_image(self.capture.pixbuf)
            self._flash("Copied", close=after)
        elif name == "save":
            if self._saved():
                app.save_as(self.capture)
            else:
                path = self.capture.save_to_folder(self.settings)
                app.after_saved(path)
                self._flash("Saved", close=after)
        elif self.video and name == "card":
            output.open_path(self.capture.path)
            self.close()
        elif name in ("card", "annotate"):
            app.open_editor(self.capture)
            self.close()
        elif name == "pin":
            app.pin(self.capture)
            self.close()
        elif name == "delete":
            if self.capture.path and os.path.exists(self.capture.path):
                output.trash(self.capture.path)
            self.close()

    def _flash(self, text, close=False, ms=700):
        self.flash_text, self.flash_icon = text, "check"
        self.queue_draw()

        def done():
            self.flash_text = None
            if close:
                self.close()
            else:
                self.queue_draw()
            return False
        GLib.timeout_add(ms, done)

    def _menu(self, event):
        menu = menu_widget()
        items = [("Copy", "copy"), ("Save" if not self._saved() else "Save As…", "save")]
        if not self.video:
            items += [("Annotate", "annotate"), ("Pin to Screen", "pin")]
        if self._saved():
            items += [("Show in Files", "reveal"), ("Open", "open")]
        items += [None, ("SSH Folders", "ssh"), None, ("Move to Trash", "delete"),
                  ("Close", "close")]
        for entry in items:
            if entry is None:
                menu.append(Gtk.SeparatorMenuItem())
                continue
            if entry[1] == "ssh":  # where drops on terminals logged in over SSH copy to
                item = Gtk.MenuItem(label=entry[0])
                item.set_submenu(sshdrop.folders_menu(menu_widget()))
                menu.append(item)
                continue
            label, action = entry
            item = Gtk.MenuItem(label=label)
            if action == "reveal":
                item.connect("activate", lambda *_: output.reveal(self.capture.path))
            elif action == "open":
                item.connect("activate", lambda *_: output.open_path(self.capture.path))
            else:
                item.connect("activate", lambda _i, a=action: self.activate_control(a))
            menu.append(item)
        menu.show_all()
        menu.attach_to_widget(self, None)
        menu.popup_at_pointer(event)

    # ------------------------------------------------------------------ drag and drop
    def _drag_begin(self, _w, context):
        self.dragging = True
        self.drag_failed = False
        w, h = self.thumb.get_width(), self.thumb.get_height()
        icon = self.thumb.scale_simple(max(1, int(w * 0.7)), max(1, int(h * 0.7)),
                                       GdkPixbuf.InterpType.BILINEAR)
        Gtk.drag_set_icon_pixbuf(context, icon, icon.get_width() // 2, icon.get_height() // 2)

    def _drag_data_get(self, _w, _context, data, info, _time):
        if info == 0:
            path = self.capture.ensure_file(self.settings)
            data.set_uris([output.uri(path)])
        else:
            data.set_pixbuf(self.capture.pixbuf)

    def _drag_failed(self, *_):
        self.drag_failed = True
        return False

    def _drag_end(self, *_):
        self.dragging = False
        if not self.drag_failed:
            self.close()
        else:
            self._schedule_autoclose()
