"""Recent screenshots shelf: hover the top edge of the screen (or press its shortcut) to see
your latest screenshots and copied images. Click one to copy it, drag it into any app.
"""

from __future__ import annotations

import hashlib
import os
import time
import traceback

import cairo
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk

from . import capture as cap
from . import output
from . import settings as settings_mod
from .anim import Animation
from .icons import draw_icon
from .theme import (HUD_BORDER, draw_text, make_transparent, rounded_rect, soft_shadow,
                    text_size)
from .theme import menu as menu_widget

IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tif", ".tiff", ".heic", ".avif")
MAX_ITEMS = 10
COLS = 5
CELL_W, THUMB_H, LABEL_H = 116, 80, 20
GAP = 12
PAD = 16
HEADER_H = 28
FOOTER_H = 22
M = 28                  # transparent margin for the shadow
RADIUS = 18
POLL_MS = 100
DWELL_MS = 300
HIDE_GRACE_MS = 350
REACH = 56              # the pointer that opened the shelf stays at least this far inside it
TARGETS = [Gtk.TargetEntry.new("text/uri-list", 0, 0), Gtk.TargetEntry.new("image/png", 0, 1)]


class Item:
    def __init__(self, path, mtime, source):
        self.path, self.mtime, self.source = path, mtime, source
        self.thumb = None


def _label_for(mtime):
    now = time.localtime()
    t = time.localtime(mtime)
    clock = time.strftime("%H:%M", t)
    days = (time.mktime(now[:3] + (0, 0, 0) + now[6:]) - time.mktime(t[:3] + (0, 0, 0) + t[6:]))
    days = round(days / 86400)
    if days <= 0:
        return f"Today {clock}"
    if days == 1:
        return f"Yesterday {clock}"
    if days < 7:
        return time.strftime("%a ", t) + clock
    return time.strftime("%-d %b", t)


class Shelf(Gtk.Window):
    def __init__(self, app):
        super().__init__(type=Gtk.WindowType.POPUP)
        self.app = app
        self.items: list[Item] = []
        self.thumbs: dict = {}
        self.hot = None
        self.pressed = None
        self.press_xy = None
        self.flash = None
        self.menu_open = False
        self.dragging = None
        self.grabbed = False
        self.showing = False
        self.t = 0.0
        self.anim = None
        self.dwell_since = None
        self.armed = True           # the top edge may open the shelf (re-armed off the edge)
        self.anchor_x = None        # where the top edge was touched, if it opened the shelf
        self._poll_error_logged = False
        self.hide_since = None
        self.entered = False
        self.monitors = []
        self.refresh_id = None
        self.clip_hash = None
        self.geo = None
        self.panel = (0, 0, 0, 0)

        make_transparent(self)
        self.add_events(Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.BUTTON_PRESS_MASK
                        | Gdk.EventMask.BUTTON_RELEASE_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK
                        | Gdk.EventMask.KEY_PRESS_MASK)
        self.connect("draw", self._draw)
        self.connect("motion-notify-event", self._motion)
        self.connect("button-press-event", self._press)
        self.connect("button-release-event", self._release)
        self.connect("leave-notify-event", self._leave)
        self.connect("key-press-event", self._key)
        self.connect("grab-broken-event", self._grab_broken)
        self.connect("drag-data-get", self._drag_data_get)
        self.connect("drag-end", self._drag_end)

        self.clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        self.clipboard.connect("owner-change", self._clipboard_changed)
        GLib.timeout_add(POLL_MS, self._poll_safely)
        self.watch_folders()

    @property
    def settings(self):
        return self.app.settings

    # ------------------------------------------------------------------ sources
    def folders(self):
        custom = (self.settings.get("shelf_folder") or "").strip()
        if custom:
            return [os.path.expanduser(custom)]
        out = []
        for folder in (os.path.expanduser(self.settings["save_dir"]),
                       os.path.join(settings_mod._pictures(), "Screenshots")):
            if folder not in out:
                out.append(folder)
        return out

    def watch_folders(self):
        for mon in self.monitors:
            mon.cancel()
        self.monitors = []
        for folder in self.folders() + [settings_mod.CLIPBOARD_DIR]:
            try:
                os.makedirs(folder, exist_ok=True) if folder == settings_mod.CLIPBOARD_DIR else None
                mon = Gio.File.new_for_path(folder).monitor_directory(Gio.FileMonitorFlags.NONE,
                                                                      None)
            except GLib.Error:
                continue
            mon.connect("changed", lambda *_: self._schedule_refresh())
            self.monitors.append(mon)

    def _schedule_refresh(self):
        if not self.showing or self.refresh_id:
            return

        def run():
            self.refresh_id = None
            self.reload()
            return False
        self.refresh_id = GLib.timeout_add(400, run)

    def scan(self):
        cutoff = float(self.settings.get("shelf_cleared_before") or 0)
        found = {}
        sources = [(f, "file") for f in self.folders()]
        if self.settings.get("shelf_keep_clipboard", True):
            sources.append((settings_mod.CLIPBOARD_DIR, "clipboard"))
        for folder, source in sources:
            try:
                entries = list(os.scandir(folder))
            except OSError:
                continue
            for entry in entries:
                if not entry.name.lower().endswith(IMAGE_EXT) or entry.name.startswith("."):
                    continue
                try:
                    st = entry.stat()
                except OSError:
                    continue
                if not entry.is_file() or st.st_mtime <= cutoff:
                    continue
                found[entry.path] = Item(entry.path, st.st_mtime, source)
        items = sorted(found.values(), key=lambda i: i.mtime, reverse=True)[:MAX_ITEMS]
        return items

    def reload(self):
        self.items = self.scan()
        scale = cap.scale_factor()
        keep = {}
        for item in self.items:
            key = (item.path, item.mtime)
            thumb = self.thumbs.get(key)
            if thumb is None:
                try:
                    thumb = GdkPixbuf.Pixbuf.new_from_file_at_scale(
                        item.path, CELL_W * scale, THUMB_H * scale, True)
                    thumb = thumb.apply_embedded_orientation() or thumb
                except GLib.Error:
                    thumb = None
            keep[key] = thumb
            item.thumb = thumb
        self.thumbs = keep
        self._layout()
        self.queue_draw()

    # ------------------------------------------------------------------ clipboard history
    def _clipboard_changed(self, clipboard, _event):
        if not self.settings.get("shelf_keep_clipboard", True):
            return
        if output.copied_recently() or Gdk.selection_owner_get(Gdk.SELECTION_CLIPBOARD):
            return  # our own copy
        clipboard.request_targets(self._got_targets)

    def _got_targets(self, clipboard, atoms, *_):
        if not atoms:
            return
        names = {a.name() for a in atoms}
        if "text/uri-list" in names or "x-special/gnome-copied-files" in names:
            return  # copied files, not image data
        if Gtk.targets_include_image(atoms, False):
            clipboard.request_image(self._got_image)

    def _got_image(self, _clipboard, pixbuf, *_):
        if pixbuf is None:
            return
        digest = hashlib.blake2b(pixbuf.get_pixels(), digest_size=16).hexdigest()
        if digest == self.clip_hash:
            return
        self.clip_hash = digest
        os.makedirs(settings_mod.CLIPBOARD_DIR, exist_ok=True)
        stamp = time.strftime("%Y-%m-%d at %H.%M.%S")
        path = output.unique(os.path.join(settings_mod.CLIPBOARD_DIR, f"Copied {stamp}.png"))
        try:
            pixbuf.savev(path, "png", ["compression"], ["3"])
        except GLib.Error:
            return
        self.prune_clipboard()

    def remember_capture(self, capture: output.Capture):
        """Keep a capture that was not saved to a folder (clipboard only)."""
        if not self.settings.get("shelf_keep_clipboard", True):
            return
        os.makedirs(settings_mod.CLIPBOARD_DIR, exist_ok=True)
        path = output.unique(os.path.join(settings_mod.CLIPBOARD_DIR,
                                          output.file_name({"format": "png"})))
        try:
            capture.pixbuf.savev(path, "png", ["compression"], ["3"])
        except GLib.Error:
            return
        self.prune_clipboard()

    def prune_clipboard(self):
        try:
            entries = sorted(os.scandir(settings_mod.CLIPBOARD_DIR),
                             key=lambda e: e.stat().st_mtime, reverse=True)
        except OSError:
            return
        for entry in entries[MAX_ITEMS:]:
            try:
                os.unlink(entry.path)
            except OSError:
                pass

    def clear(self):
        self.settings["shelf_cleared_before"] = time.time()
        settings_mod.save(self.settings)
        try:
            for entry in os.scandir(settings_mod.CLIPBOARD_DIR):
                os.unlink(entry.path)
        except OSError:
            pass
        self.reload()

    # ------------------------------------------------------------------ geometry
    def _layout(self):
        rows = max(1, (len(self.items) + COLS - 1) // COLS)
        w = 2 * PAD + COLS * CELL_W + (COLS - 1) * GAP
        grid_h = rows * (THUMB_H + LABEL_H) + (rows - 1) * GAP if self.items else 120
        h = PAD + HEADER_H + 10 + grid_h + 8 + FOOTER_H + 8
        self.panel = (M, M, w, h)
        self.resize(w + 2 * M, h + 2 * M)
        if self.geo:
            geo, wa = self.geo
            left = geo.x + (geo.w - w) / 2
            if self.anchor_x is not None:
                # Opened from the top edge: centred if the pointer is over it, otherwise slid
                # just far enough to be under the pointer. A centred panel far from the
                # pointer would close at once and reopen, again and again.
                left = min(max(left, self.anchor_x - w + REACH), self.anchor_x - REACH)
                left = min(max(left, geo.x + 8), geo.x + geo.w - w - 8)
            y = max(wa.y, geo.y) + 6 - M
            self.move(int(left - M), int(y))
        if self.get_window():
            region = cairo.Region(cairo.RectangleInt(M, M, w, h))
            self.input_shape_combine_region(region)

    def _cells(self):
        x0, y0, _w, _h = self.panel
        for i, item in enumerate(self.items):
            r, c = divmod(i, COLS)
            x = x0 + PAD + c * (CELL_W + GAP)
            y = y0 + PAD + HEADER_H + 10 + r * (THUMB_H + LABEL_H + GAP)
            yield i, item, (x, y, CELL_W, THUMB_H)

    def _buttons(self):
        x0, y0, w, _h = self.panel
        y = y0 + PAD + 2
        return {"more": (x0 + w - PAD - 24, y, 24, 24), "trash": (x0 + w - PAD - 54, y, 24, 24),
                "folder": (x0 + w - PAD - 84, y, 24, 24)}

    def _hit(self, x, y):
        for name, (bx, by, bw, bh) in self._buttons().items():
            if bx <= x <= bx + bw and by <= y <= by + bh:
                return name
        for i, _item, (cx, cy, cw, ch) in self._cells():
            if cx <= x <= cx + cw and cy <= y <= cy + ch + LABEL_H:
                return i
        return None

    # ------------------------------------------------------------------ show / hide
    def _trigger_zone(self, x, y):
        monitors = cap.monitor_rects()
        for geo, _workarea in monitors:
            if geo.x <= x < geo.x + geo.w and abs(y - geo.y) <= 1:
                if any(g is not geo and g.x <= x < g.x + g.w and g.y <= geo.y - 2 < g.y + g.h
                       for g, _wa in monitors):
                    return False        # another monitor above: not the top of the screen
                pct = max(10, min(100, int(self.settings.get("shelf_hover_width", 75)))) / 100
                margin = geo.w * (1 - pct) / 2
                return geo.x + margin <= x <= geo.x + geo.w - margin
        return False

    def _inside(self, x, y, slack=24):
        if not self.geo:
            return False
        wx, wy = self.get_position()
        px, py, pw, ph = self.panel
        left, right = wx + px - slack, wx + px + pw + slack
        top = min(self.geo[0].y, wy + py) - 2
        return left <= x <= right and top <= y <= wy + py + ph + slack

    def _poll_safely(self):
        """The poll timer must survive an unexpected error: an exception would remove it and
        the top-edge trigger would stop working until the app restarts."""
        try:
            self._poll()
        except Exception:  # noqa: BLE001 - logged once, then keep polling
            if not self._poll_error_logged:
                self._poll_error_logged = True
                traceback.print_exc()
        return True

    def _poll(self):
        if not self.settings.get("shelf_enabled", True):
            if self.showing:
                self.hide_shelf()
            return True
        x, y = cap.pointer_position()
        buttons = self._buttons_down()
        now = time.monotonic()
        if not self.showing:
            in_zone = self._trigger_zone(x, y)
            if not in_zone:
                self.armed = True       # left the edge: touching it again may open the shelf
            if (self.settings.get("shelf_hover", True) and not buttons and in_zone
                    and self.armed):
                if self.dwell_since is None:
                    self.dwell_since = now
                elif (now - self.dwell_since) * 1000 >= DWELL_MS:
                    self.dwell_since = None
                    if not cap.active_window_fullscreen():
                        self.show_shelf(at=(x, y))
            else:
                self.dwell_since = None
            return True
        if self.menu_open or self.dragging is not None or (self.grabbed and not self.entered):
            self.hide_since = None
            return True
        if self._inside(x, y):
            self.hide_since = None
            if self._inside(x, y, slack=0):
                self.entered = True
        elif self.hide_since is None:
            self.hide_since = now
        elif (now - self.hide_since) * 1000 >= HIDE_GRACE_MS:
            self.hide_shelf()
        return True

    def _buttons_down(self):
        display = Gdk.Display.get_default()
        device = display.get_default_seat().get_pointer()
        root = Gdk.get_default_root_window()
        _win, _x, _y, mask = root.get_device_position(device)
        return bool(mask & (Gdk.ModifierType.BUTTON1_MASK | Gdk.ModifierType.BUTTON2_MASK
                            | Gdk.ModifierType.BUTTON3_MASK))

    def toggle(self):
        if self.showing:
            self.hide_shelf()
        else:
            self.show_shelf(grab=True)

    def show_shelf(self, at=None, grab=False):
        if self.showing:
            return
        x, y = at or cap.pointer_position()
        self.geo = cap.monitor_at(x, y)
        self.anchor_x = x if at is not None else None
        # Once shown, the top edge only opens it again after the pointer has left the edge,
        # so a shelf that closes under a resting pointer doesn't pop straight back up.
        self.armed = False
        self.showing = True
        self.entered = False
        self.hide_since = None
        self.hot = None
        self.reload()
        self.show_all()
        self._layout()
        self._animate(1.0)
        if grab:
            GLib.idle_add(self._grab, 0)

    def hide_shelf(self):
        if not self.showing:
            return
        self.showing = False
        if self.grabbed:
            self.get_display().get_default_seat().ungrab()
            self.grabbed = False
        self._animate(0.0, done=self.hide)

    def _animate(self, target, done=None):
        if self.anim:
            self.anim.cancel()
        start = self.t

        def step(v):
            self.t = start + (target - start) * v
            self.queue_draw()
        self.anim = Animation(180 if target else 140, step, done)

    def _grab(self, attempt):
        if not self.showing or not self.get_window():
            return False
        seat = self.get_display().get_default_seat()
        status = seat.grab(self.get_window(), Gdk.SeatCapabilities.ALL_POINTING
                           | Gdk.SeatCapabilities.KEYBOARD, True, None, None, None)
        if status == Gdk.GrabStatus.SUCCESS:
            self.grabbed = True
        elif attempt < 20:
            GLib.timeout_add(25, self._grab, attempt + 1)
        return False

    def _grab_broken(self, *_):
        self.grabbed = False
        self.entered = True
        return False

    # ------------------------------------------------------------------ drawing
    def _draw(self, _w, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        if self.t <= 0.001:
            return True
        cr.push_group()
        cr.translate(0, -14 * (1 - self.t))
        self._draw_panel(cr)
        cr.pop_group_to_source()
        cr.paint_with_alpha(min(1.0, self.t))
        return True

    def _draw_panel(self, cr):
        x0, y0, w, h = self.panel
        soft_shadow(cr, x0, y0, w, h, RADIUS, blur=22, alpha=0.55, dy=8)
        rounded_rect(cr, x0, y0, w, h, RADIUS)
        cr.set_source_rgba(0.11, 0.11, 0.12, 0.93)
        cr.fill_preserve()
        cr.set_source_rgba(*HUD_BORDER)
        cr.set_line_width(1)
        cr.stroke()
        draw_icon(cr, "stack", x0 + PAD, y0 + PAD + 5, 18, (1, 1, 1, 0.9))
        draw_text(cr, x0 + PAD + 26, y0 + PAD + 5, "Recent Screenshots", 14, (1, 1, 1, 0.95),
                  "Semi-Bold")
        if self.items:
            label = f"{len(self.items)}"
            tw, _th = text_size(cr, "Recent Screenshots", 14, "Semi-Bold")
            draw_text(cr, x0 + PAD + 34 + tw, y0 + PAD + 6, label, 12, (1, 1, 1, 0.45), "Medium")
        icons = {"folder": "folder", "trash": "trash", "more": "more"}
        for name, (bx, by, bw, bh) in self._buttons().items():
            if self.hot == name:
                rounded_rect(cr, bx, by, bw, bh, 6)
                cr.set_source_rgba(1, 1, 1, 0.12)
                cr.fill()
            draw_icon(cr, icons[name], bx + 4, by + 4, 16, (1, 1, 1, 0.8))

        if not self.items:
            cy = y0 + PAD + HEADER_H + 10
            draw_icon(cr, "photo", x0 + w / 2 - 16, cy + 22, 32, (1, 1, 1, 0.35))
            text = "No recent screenshots"
            tw, _ = text_size(cr, text, 13, "Medium")
            draw_text(cr, x0 + (w - tw) / 2, cy + 64, text, 13, (1, 1, 1, 0.55), "Medium")
        for i, item, (cx, cy, cw, ch) in self._cells():
            self._draw_cell(cr, i, item, cx, cy, cw, ch)

        hint = "Click to copy  ·  Drag into any app  ·  Right-click for more"
        tw, th = text_size(cr, hint, 11, "Regular")
        draw_text(cr, x0 + (w - tw) / 2, y0 + h - 8 - FOOTER_H + (FOOTER_H - th) / 2, hint, 11,
                  (1, 1, 1, 0.42))

    def _draw_cell(self, cr, i, item, cx, cy, cw, ch):
        hot = self.hot == i
        rounded_rect(cr, cx, cy, cw, ch, 9)
        cr.set_source_rgba(1, 1, 1, 0.10 if hot else 0.05)
        cr.fill()
        thumb = item.thumb
        if thumb is not None:
            scale = cap.scale_factor()
            tw, th = thumb.get_width() / scale, thumb.get_height() / scale
            k = min((cw - 8) / tw, (ch - 8) / th, 1.0)
            dw, dh = tw * k, th * k
            dx, dy = cx + (cw - dw) / 2, cy + (ch - dh) / 2
            soft_shadow(cr, dx, dy, dw, dh, 4, blur=6, alpha=0.4, dy=1.5)
            cr.save()
            rounded_rect(cr, dx, dy, dw, dh, 4)
            cr.clip()
            cr.translate(dx, dy)
            cr.scale(dw / thumb.get_width(), dh / thumb.get_height())
            Gdk.cairo_set_source_pixbuf(cr, thumb, 0, 0)
            cr.get_source().set_filter(cairo.FILTER_GOOD)
            cr.paint()
            cr.restore()
        else:
            draw_icon(cr, "photo", cx + cw / 2 - 12, cy + ch / 2 - 12, 24, (1, 1, 1, 0.3))
        if hot:
            rounded_rect(cr, cx + 0.5, cy + 0.5, cw - 1, ch - 1, 9)
            cr.set_source_rgba(0.04, 0.52, 1, 0.95)
            cr.set_line_width(2)
            cr.stroke()
        if item.source == "clipboard":
            bx, by = cx + 6, cy + 6
            cr.arc(bx + 9, by + 9, 9, 0, 6.2832)
            cr.set_source_rgba(0.08, 0.08, 0.09, 0.8)
            cr.fill()
            draw_icon(cr, "copy", bx + 3, by + 3, 12, (1, 1, 1, 0.9))
        if self.flash == i:
            rounded_rect(cr, cx, cy, cw, ch, 9)
            cr.set_source_rgba(0, 0, 0, 0.55)
            cr.fill()
            draw_icon(cr, "check", cx + cw / 2 - 12, cy + ch / 2 - 20, 24, (0.2, 0.85, 0.4, 1))
            tw, _ = text_size(cr, "Copied", 12, "Semi-Bold")
            draw_text(cr, cx + (cw - tw) / 2, cy + ch / 2 + 6, "Copied", 12, (1, 1, 1, 1),
                      "Semi-Bold")
        label = _label_for(item.mtime)
        draw_text(cr, cx, cy + ch + 4, label, 11, (1, 1, 1, 0.75 if hot else 0.5), "Medium",
                  width=cw, align="center")

    # ------------------------------------------------------------------ events
    def _motion(self, _w, event):
        self.entered = True
        hot = self._hit(event.x, event.y)
        if hot != self.hot:
            self.hot = hot
            self.queue_draw()
        if (self.press_xy and isinstance(self.pressed, int) and event.state
                & Gdk.ModifierType.BUTTON1_MASK and self.dragging is None
                and self.drag_check_threshold(*map(int, self.press_xy), int(event.x),
                                             int(event.y))):
            self._start_drag(self.pressed, event)
        return False

    def _leave(self, _w, _event):
        if self.hot is not None:
            self.hot = None
            self.queue_draw()

    def _press(self, _w, event):
        px, py, pw, ph = self.panel
        if not (px <= event.x <= px + pw and py <= event.y <= py + ph):
            self.hide_shelf()  # click outside while opened by shortcut
            return True
        hit = self._hit(event.x, event.y)
        if event.button == 3 and isinstance(hit, int):
            self._item_menu(self.items[hit], event)
            return True
        if event.button == 1:
            self.pressed, self.press_xy = hit, (event.x, event.y)
        return True

    def _release(self, _w, event):
        hit = self._hit(event.x, event.y)
        pressed, self.pressed, self.press_xy = self.pressed, None, None
        if event.button != 1 or hit != pressed or self.dragging is not None:
            return True
        if isinstance(hit, int):
            self._copy(hit)
        elif hit == "folder":
            folder = self.folders()[0]
            os.makedirs(folder, exist_ok=True)
            output.open_path(folder)
            self.hide_shelf()
        elif hit == "trash":
            self.clear()
        elif hit == "more":
            self._controls_menu(event)
        return True

    def _key(self, _w, event):
        if event.keyval == Gdk.KEY_Escape:
            self.hide_shelf()
        elif Gdk.KEY_1 <= event.keyval <= Gdk.KEY_9:
            idx = event.keyval - Gdk.KEY_1
            if idx < len(self.items):
                self._copy(idx)
        elif event.keyval == Gdk.KEY_0 and len(self.items) >= 10:
            self._copy(9)
        return True

    def _copy(self, idx):
        item = self.items[idx]
        try:
            pixbuf = GdkPixbuf.Pixbuf.new_from_file(item.path)
            pixbuf = pixbuf.apply_embedded_orientation() or pixbuf
        except GLib.Error as exc:
            output.notify("Couldn't copy image", str(exc))
            return
        output.copy_image(pixbuf, item.path)
        self.flash = idx
        self.queue_draw()

        def clear():
            if self.flash == idx:
                self.flash = None
                self.queue_draw()
            return False
        GLib.timeout_add(900, clear)

    # ------------------------------------------------------------------ drag out
    def _start_drag(self, idx, event):
        self.dragging = idx
        item = self.items[idx]
        targets = Gtk.TargetList.new(TARGETS)
        ctx = self.drag_begin_with_coordinates(targets, Gdk.DragAction.COPY, 1, event, -1, -1)
        if ctx and item.thumb is not None:
            t = item.thumb
            k = min(140 / t.get_width(), 100 / t.get_height(), 1.0)
            icon = t.scale_simple(max(1, int(t.get_width() * k)), max(1, int(t.get_height() * k)),
                                  GdkPixbuf.InterpType.BILINEAR)
            Gtk.drag_set_icon_pixbuf(ctx, icon, icon.get_width() // 2, icon.get_height() // 2)
        self.pressed = self.press_xy = None

    def _drag_data_get(self, _w, _ctx, data, info, _time):
        if self.dragging is None or self.dragging >= len(self.items):
            return
        item = self.items[self.dragging]
        if info == 0:
            data.set_uris([output.uri(item.path)])
        else:
            try:
                data.set_pixbuf(GdkPixbuf.Pixbuf.new_from_file(item.path))
            except GLib.Error:
                pass

    def _drag_end(self, *_):
        self.dragging = None
        self.entered = True

    # ------------------------------------------------------------------ menus
    def _popup(self, menu, event):
        self.menu_open = True
        menu.connect("deactivate", lambda *_: GLib.timeout_add(150, self._menu_closed))
        menu.show_all()
        menu.attach_to_widget(self, None)
        menu.popup_at_pointer(event)

    def _menu_closed(self):
        self.menu_open = False
        return False

    def _item_menu(self, item, event):
        menu = menu_widget()
        idx = self.items.index(item)

        def add(label, cb):
            mi = Gtk.MenuItem(label=label)
            mi.connect("activate", lambda *_: cb())
            menu.append(mi)

        def load():
            pb = GdkPixbuf.Pixbuf.new_from_file(item.path)
            return pb.apply_embedded_orientation() or pb

        add("Copy", lambda: self._copy(idx))
        add("Open", lambda: (output.open_path(item.path), self.hide_shelf()))
        add("Show in Files", lambda: (output.reveal(item.path), self.hide_shelf()))
        menu.append(Gtk.SeparatorMenuItem())
        add("Annotate", lambda: (self.app.open_editor(
            output.Capture(load(), path=item.path), from_capture=False), self.hide_shelf()))
        add("Pin to Screen", lambda: (self.app.pin(output.Capture(load(), path=item.path)),
                                      self.hide_shelf()))
        menu.append(Gtk.SeparatorMenuItem())
        if item.source == "clipboard":
            add("Remove from List", lambda: (os.unlink(item.path), self.reload()))
        else:
            add("Move to Trash", lambda: (output.trash(item.path), self.reload()))
        self._popup(menu, event)

    def _controls_menu(self, event):
        menu = menu_widget(reserve_toggles=True)

        def check(label, key):
            mi = Gtk.CheckMenuItem(label=label)
            mi.set_active(bool(self.settings.get(key)))

            def toggled(w):
                self.settings[key] = w.get_active()
                settings_mod.save(self.settings)
                self.reload()
            mi.connect("toggled", toggled)
            menu.append(mi)

        def add(label, cb):
            mi = Gtk.MenuItem(label=label)
            mi.connect("activate", lambda *_: cb())
            menu.append(mi)

        add("Open Screenshots Folder", lambda: (output.open_path(self.folders()[0]),
                                                self.hide_shelf()))
        add("Clear List", self.clear)
        menu.append(Gtk.SeparatorMenuItem())
        check("Open When Hovering the Top Edge", "shelf_hover")
        check("Include Copied Images", "shelf_keep_clipboard")
        menu.append(Gtk.SeparatorMenuItem())
        add("Settings…", lambda: (self.hide_shelf(), self.app.show_preferences("recent")))
        self._popup(menu, event)
