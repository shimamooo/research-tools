"""The Annotate window."""

from __future__ import annotations

import math
import os

import cairo
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, Pango

from . import capture as cap
from . import output
from .icons import icon_button
from .shapes import (ASPECTS, GRADIENTS, PALETTE, Document, Shape,
                     hex_rgb)
from . import theme
from .theme import TitleBar, checkerboard, palette, pill, rounded_rect, soft_shadow, text_size

TOOLS = [
    ("select", "select", "Select and move (V)", "v"),
    ("arrow", "arrow", "Arrow (A)", "a"),
    ("rect", "rect", "Rectangle (R)", "r"),
    ("ellipse", "ellipse", "Ellipse (O)", "o"),
    ("line", "line", "Line (L)", "l"),
    ("text", "textA", "Text (T)", "t"),
    ("pen", "pen", "Pen (P)", "p"),
    ("highlighter", "highlighter", "Highlighter (H)", "h"),
    ("blur", "blur", "Pixelate / Blur (B)", "b"),
    ("counter", "counter", "Step counter (N)", "n"),
    ("spotlight", "spotlight", "Spotlight (S)", "s"),
    ("crop", "crop", "Crop (C) — Enter to apply", "c"),
]
STYLE_OPTIONS = {
    "rect": [("stroke", "Outline"), ("fill", "Filled")],
    "text": [("outline", "Outline"), ("background", "Background")],
    "blur": [("pixelate", "Pixelate"), ("blur", "Blur")],
}
DEFAULT_STYLE = {"rect": "stroke", "text": "outline", "blur": "pixelate"}
HANDLE_TOL = 8


def surface_from_pixbuf(pixbuf):
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, pixbuf.get_width(), pixbuf.get_height())
    cr = cairo.Context(surf)
    Gdk.cairo_set_source_pixbuf(cr, pixbuf, 0, 0)
    cr.paint()
    surf.flush()
    return surf


class Swatch(Gtk.Button):
    def __init__(self, color, on_click, size=18, custom=False):
        super().__init__()
        self.color, self.custom, self.selected = color, custom, False
        self.picked = None          # custom swatch: the colour chosen from the picker
        self.set_relief(Gtk.ReliefStyle.NONE)
        self.get_style_context().add_class("tool")
        self.get_style_context().add_class("swatch")
        area = Gtk.DrawingArea()
        area.set_size_request(size + 6, size + 6)
        area.connect("draw", self._draw)
        self.area, self.size = area, size
        self.add(area)
        self.connect("clicked", lambda *_: on_click(self))
        self.set_focus_on_click(False)

    def set_selected(self, value):
        self.selected = value
        self.area.queue_draw()

    def _draw(self, _w, cr):
        s = self.size
        cx = cy = (s + 6) / 2
        if self.custom:
            for i in range(12):
                a0, a1 = i * math.pi / 6, (i + 1) * math.pi / 6
                cr.move_to(cx, cy)
                cr.arc(cx, cy, s / 2, a0, a1 + 0.02)
                h = i / 12
                r, g, b = _hsv(h, 0.75, 1)
                cr.set_source_rgb(r, g, b)
                cr.fill()
            if self.picked is not None:
                cr.arc(cx, cy, s / 2 - 3.2, 0, 2 * math.pi)
                cr.set_source_rgb(1, 1, 1)
                cr.fill()
                cr.arc(cx, cy, s / 2 - 4.4, 0, 2 * math.pi)
                cr.set_source_rgb(*self.picked[:3])
                cr.fill()
        else:
            cr.arc(cx, cy, s / 2, 0, 2 * math.pi)
            cr.set_source_rgb(*self.color[:3])
            cr.fill()
        cr.arc(cx, cy, s / 2, 0, 2 * math.pi)
        cr.set_source_rgba(0.5, 0.5, 0.5, 0.45)
        cr.set_line_width(1)
        cr.stroke()
        if self.selected:
            cr.arc(cx, cy, s / 2 + 2.2, 0, 2 * math.pi)
            p = palette()
            cr.set_source_rgba(1, 1, 1, 0.95) if p["dark"] else cr.set_source_rgba(0, 0, 0, 0.7)
            cr.set_line_width(1.6)
            cr.stroke()
        return True


def _hsv(h, s, v):
    i = int(h * 6) % 6
    f = h * 6 - int(h * 6)
    p, q, t = v * (1 - s), v * (1 - f * s), v * (1 - (1 - f) * s)
    return [(v, t, p), (q, v, p), (p, v, t), (p, q, v), (t, p, v), (v, p, q)][i]


class ColorPopover(Gtk.Popover):
    """A grid of colours like the macOS colour grid, plus a link to the full picker."""

    COLS, CELL, GAP = 12, 18, 3
    HUES = [i / 12 for i in range(12)]
    ROWS = [(0.30, 1.0), (0.55, 1.0), (0.85, 1.0), (0.90, 0.78), (0.90, 0.55)]

    def __init__(self, relative_to, current, on_pick, on_more):
        super().__init__(relative_to=relative_to)
        self.current, self.on_pick, self.on_more = tuple(current[:3]), on_pick, on_more
        self.hot = None
        self.colors = [[(v, v, v) for v in [1 - i / 11 for i in range(12)]]]
        for sat, val in self.ROWS:
            self.colors.append([_hsv(h, sat, val) for h in self.HUES])
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.area = Gtk.DrawingArea()
        step = self.CELL + self.GAP
        self.area.set_size_request(self.COLS * step - self.GAP, len(self.colors) * step - self.GAP)
        self.area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.POINTER_MOTION_MASK
                             | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        self.area.connect("draw", self._draw)
        self.area.connect("button-press-event", self._press)
        self.area.connect("motion-notify-event", self._motion)
        self.area.connect("leave-notify-event", lambda *_: self._set_hot(None))
        box.pack_start(self.area, False, False, 0)
        more = Gtk.Button(label="More Colours…")
        more.get_style_context().add_class("mac")
        more.connect("clicked", lambda *_: (self.popdown(), GLib.idle_add(self._more)))
        box.pack_start(more, False, False, 0)
        box.show_all()
        self.add(box)
        self.set_position(Gtk.PositionType.BOTTOM)

    def _more(self):
        self.on_more()
        return False

    def _cell_at(self, x, y):
        step = self.CELL + self.GAP
        c, r = int(x // step), int(y // step)
        if 0 <= r < len(self.colors) and 0 <= c < self.COLS:
            return r, c
        return None

    def _set_hot(self, hot):
        if hot != self.hot:
            self.hot = hot
            self.area.queue_draw()

    def _motion(self, _w, event):
        self._set_hot(self._cell_at(event.x, event.y))

    def _press(self, _w, event):
        cell = self._cell_at(event.x, event.y)
        if cell:
            self.on_pick(self.colors[cell[0]][cell[1]])
            self.popdown()
        return True

    def _draw(self, _w, cr):
        step = self.CELL + self.GAP
        dark = palette()["dark"]
        for r, row in enumerate(self.colors):
            for c, color in enumerate(row):
                x, y = c * step, r * step
                rounded_rect(cr, x, y, self.CELL, self.CELL, 4)
                cr.set_source_rgb(*color)
                cr.fill_preserve()
                cr.set_source_rgba(*((1, 1, 1, 0.12) if dark else (0, 0, 0, 0.12)))
                cr.set_line_width(1)
                cr.stroke()
                chosen = all(abs(a - b) < 0.01 for a, b in zip(color, self.current))
                if chosen or self.hot == (r, c):
                    rounded_rect(cr, x + 1, y + 1, self.CELL - 2, self.CELL - 2, 3.5)
                    light = color[0] * 0.299 + color[1] * 0.587 + color[2] * 0.114 > 0.6
                    cr.set_source_rgba(*((0, 0, 0, 0.75) if light else (1, 1, 1, 0.95)))
                    cr.set_line_width(2 if chosen else 1.5)
                    cr.stroke()
        return True


class SizeDot(Gtk.DrawingArea):
    def __init__(self, radius):
        super().__init__()
        self.radius = radius
        self.set_size_request(22, 18)
        self.connect("draw", self._draw)

    def _draw(self, widget, cr):
        ctx = widget.get_parent().get_style_context()
        c = ctx.get_color(ctx.get_state())
        cr.arc(11, 9, self.radius, 0, 2 * math.pi)
        cr.set_source_rgba(c.red, c.green, c.blue, c.alpha)
        cr.fill()
        return True


class Editor(Gtk.Window):
    def __init__(self, app, capture: output.Capture, from_capture=True):
        super().__init__()
        self.app, self.capture, self.from_capture = app, capture, from_capture
        self.settings = app.settings
        self.doc = Document(surface_from_pixbuf(capture.pixbuf))
        self.fast_base = None
        self.tool = "arrow"
        self.color = PALETTE[0]
        self.size = "M"
        self.styles = dict(DEFAULT_STYLE)
        self.selected: Shape | None = None
        self.undo_stack = [self.doc.snapshot()]
        self.redo_stack = []
        self.dirty = False
        self.zoom = None            # None = fit
        self.pan = [0.0, 0.0]
        self.drag = None
        self.crop_edit = None
        self.text_edit = None
        self.space = False
        self.toast = None
        self.toast_id = None
        self._bg_undo_id = None
        self._updating = False

        title = os.path.basename(capture.path) if capture.path else "Screenshot"
        self.set_title(f"Annotate — {title}")
        self.get_style_context().add_class("mac")
        _geo, wa = cap.monitor_at(*cap.pointer_position())
        iw, ih = capture.pixbuf.get_width(), capture.pixbuf.get_height()
        w = int(min(max(iw + 120, 900), wa.w * 0.88))
        h = int(min(max(ih + 200, 600), wa.h * 0.88))
        self.set_default_size(w, h)
        self.set_position(Gtk.WindowPosition.CENTER)
        self._build()
        self.connect("delete-event", self._on_delete)
        self.connect("key-press-event", self._on_key)
        self.connect("key-release-event", self._on_key_release)
        self._select_tool("arrow")

    # ------------------------------------------------------------------ UI
    def _build(self):
        titlebar = TitleBar(self, tall=True)
        bar = titlebar.box
        self.tool_buttons = {}
        tools = Gtk.Box(spacing=1)
        tools.get_style_context().add_class("segmented")
        tools.get_style_context().add_class("tools")
        for tool_id, icon, tip, _key in TOOLS:
            btn = icon_button(icon, tip, toggle=True, size=18)
            btn.connect("toggled", self._on_tool_toggled, tool_id)
            self.tool_buttons[tool_id] = btn
            tools.pack_start(btn, False, False, 0)
        tools.set_valign(Gtk.Align.CENTER)
        bar.set_center_widget(tools)

        right = Gtk.Box(spacing=4)
        self.undo_btn = icon_button("undo", "Undo (Ctrl+Z)")
        self.undo_btn.connect("clicked", lambda *_: self.undo())
        self.redo_btn = icon_button("redo", "Redo (Ctrl+Shift+Z)")
        self.redo_btn.connect("clicked", lambda *_: self.redo())
        self.bg_btn = icon_button("background", "Background", toggle=True)
        self.bg_btn.connect("toggled", self._on_bg_toggled)
        self.drag_btn = icon_button("share", "Drag the image into another app")
        self.drag_btn.drag_source_set(Gdk.ModifierType.BUTTON1_MASK,
                            [Gtk.TargetEntry.new("text/uri-list", 0, 0),
                             Gtk.TargetEntry.new("image/png", 0, 1)], Gdk.DragAction.COPY)
        self.drag_btn.connect("drag-data-get", self._drag_data_get)
        self.drag_btn.connect("drag-begin", self._drag_begin)
        copy_btn = Gtk.Button(label="Copy")
        copy_btn.get_style_context().add_class("mac")
        copy_btn.set_tooltip_text("Copy to clipboard (Ctrl+C)")
        copy_btn.connect("clicked", lambda *_: self.copy())
        save_btn = Gtk.Button(label="Save")
        save_btn.get_style_context().add_class("mac")
        save_btn.get_style_context().add_class("primary")
        save_btn.set_tooltip_text("Save and close (Ctrl+S) · Save As: Ctrl+Shift+S")
        save_btn.connect("clicked", lambda *_: self.save())
        for w in (self.undo_btn, self.redo_btn):
            right.pack_start(w, False, False, 0)
        right.pack_start(self._vsep(), False, False, 4)
        right.pack_start(self.bg_btn, False, False, 0)
        right.pack_start(self.drag_btn, False, False, 0)
        right.pack_start(self._vsep(), False, False, 4)
        right.pack_start(copy_btn, False, False, 0)
        right.pack_start(save_btn, False, False, 2)
        right.set_valign(Gtk.Align.CENTER)
        bar.pack_end(right, False, False, 0)
        self.set_titlebar(titlebar)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        root.get_style_context().add_class("content")
        root.pack_start(self._build_inspector(), False, False, 0)

        body = Gtk.Box()
        self.canvas = Gtk.DrawingArea()
        self.canvas.set_can_focus(True)
        self.canvas.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
                               | Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.SCROLL_MASK
                               | Gdk.EventMask.SMOOTH_SCROLL_MASK)
        self.canvas.connect("draw", self._draw)
        self.canvas.connect("button-press-event", self._press)
        self.canvas.connect("button-release-event", self._release)
        self.canvas.connect("motion-notify-event", self._motion)
        self.canvas.connect("scroll-event", self._scroll)
        self.canvas.connect("realize", self._canvas_realize)
        self.overlay = Gtk.Overlay()
        self.overlay.add(self.canvas)
        body.pack_start(self.overlay, True, True, 0)
        self.bg_revealer = Gtk.Revealer()
        self.bg_revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_LEFT)
        self.bg_revealer.add(self._build_bg_panel())
        body.pack_start(self.bg_revealer, False, False, 0)
        root.pack_start(body, True, True, 0)
        self.add(root)
        self._update_undo_buttons()

    def _vsep(self):
        sep = Gtk.Separator(orientation=Gtk.Orientation.VERTICAL)
        sep.set_margin_top(6)
        sep.set_margin_bottom(6)
        return sep

    def _build_inspector(self):
        bar = Gtk.Box(spacing=6)
        bar.get_style_context().add_class("inspector")
        self.swatches = []
        for color in PALETTE:
            sw = Swatch(color, self._on_swatch)
            self.swatches.append(sw)
            bar.pack_start(sw, False, False, 0)
        self.custom_swatch = Swatch((1, 1, 1), self._on_custom_color, custom=True)
        self.custom_swatch.set_tooltip_text("Other colour…")
        bar.pack_start(self.custom_swatch, False, False, 0)
        self.swatches[0].set_selected(True)
        bar.pack_start(self._vsep(), False, False, 6)

        sizes = Gtk.Box(spacing=1)
        sizes.get_style_context().add_class("segmented")
        self.size_buttons = {}
        for key, radius, tip in (("S", 2.5, "Thin"), ("M", 4, "Medium"), ("L", 6, "Thick")):
            btn = Gtk.ToggleButton()
            btn.get_style_context().add_class("tool")
            btn.set_relief(Gtk.ReliefStyle.NONE)
            btn.set_focus_on_click(False)
            btn.add(SizeDot(radius))
            btn.set_tooltip_text(tip)
            btn.connect("toggled", self._on_size_toggled, key)
            self.size_buttons[key] = btn
            sizes.pack_start(btn, False, False, 0)
        sizes.set_valign(Gtk.Align.CENTER)
        bar.pack_start(sizes, False, False, 0)

        self.style_box = Gtk.Box(spacing=1)
        self.style_box.get_style_context().add_class("segmented")
        self.style_box.set_valign(Gtk.Align.CENTER)
        self.style_holder = Gtk.Box()
        self.style_holder.pack_start(self.style_box, False, False, 0)
        bar.pack_start(self.style_holder, False, False, 8)

        self.hint = Gtk.Label()
        self.hint.get_style_context().add_class("caption")
        bar.pack_start(self.hint, False, False, 8)

        zoom_box = Gtk.Box(spacing=1)
        zoom_box.get_style_context().add_class("segmented")
        zoom_box.set_valign(Gtk.Align.CENTER)
        zoom_minus = icon_button("minus", "Zoom out (Ctrl+−)", size=14)
        zoom_minus.connect("clicked", lambda *_: self.set_zoom(self._current_zoom() / 1.25))
        self.zoom_label = Gtk.Button(label="Fit")
        self.zoom_label.get_style_context().add_class("tool")
        self.zoom_label.get_style_context().add_class("zoom-label")
        self.zoom_label.set_focus_on_click(False)
        self.zoom_label.set_tooltip_text("Fit to window (Ctrl+0) · Actual size (Ctrl+1)")
        self.zoom_label.connect("clicked", lambda *_: self.set_zoom(
            None if self.zoom is not None else 1.0))
        zoom_in = icon_button("plus", "Zoom in (Ctrl++)", size=14)
        zoom_in.connect("clicked", lambda *_: self.set_zoom(self._current_zoom() * 1.25))
        for w in (zoom_minus, self.zoom_label, zoom_in):
            zoom_box.pack_start(w, False, False, 0)
        bar.pack_end(zoom_box, False, False, 0)
        size_label = Gtk.Label(label=f"{self.capture.pixbuf.get_width()} × "
                                     f"{self.capture.pixbuf.get_height()}")
        size_label.get_style_context().add_class("caption")
        self.size_label = size_label
        bar.pack_end(size_label, False, False, 8)
        return bar

    def _build_bg_panel(self):
        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        panel.set_size_request(252, -1)
        panel.get_style_context().add_class("side-panel")
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        inner.set_margin_start(14)
        inner.set_margin_end(14)
        inner.set_margin_top(14)
        head = Gtk.Box()
        title = Gtk.Label(label="Background", xalign=0)
        title.get_style_context().add_class("heading")
        head.pack_start(title, True, True, 0)
        self.bg_switch = Gtk.Switch()
        self.bg_switch.connect("notify::active", self._on_bg_setting)
        head.pack_end(self.bg_switch, False, False, 0)
        inner.pack_start(head, False, False, 0)

        grid = Gtk.FlowBox()
        grid.set_max_children_per_line(4)
        grid.set_min_children_per_line(4)
        grid.set_selection_mode(Gtk.SelectionMode.NONE)
        grid.set_row_spacing(6)
        grid.set_column_spacing(6)
        self.preset_areas = []
        for idx, (name, stops) in enumerate(GRADIENTS):
            btn = Gtk.Button()
            btn.get_style_context().add_class("tool")
            btn.set_relief(Gtk.ReliefStyle.NONE)
            btn.set_tooltip_text(name)
            area = Gtk.DrawingArea()
            area.set_size_request(44, 30)
            area.connect("draw", self._draw_preset, idx)
            btn.add(area)
            btn.connect("clicked", self._on_preset, idx)
            self.preset_areas.append(area)
            grid.add(btn)
        inner.pack_start(grid, False, False, 0)

        def slider(label, lo, hi, value, attr):
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            lab = Gtk.Label(label=label, xalign=0)
            lab.get_style_context().add_class("caption")
            scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, lo, hi, 1)
            scale.set_value(value)
            scale.set_draw_value(False)
            scale.connect("value-changed", self._on_bg_slider, attr)
            box.pack_start(lab, False, False, 0)
            box.pack_start(scale, False, False, 0)
            inner.pack_start(box, False, False, 0)
            return scale

        self.pad_scale = slider("Padding", 0, 240, self.doc.bg.padding, "padding")
        self.radius_scale = slider("Corner radius", 0, 48, self.doc.bg.radius, "radius")
        row = Gtk.Box()
        lab = Gtk.Label(label="Shadow", xalign=0)
        lab.get_style_context().add_class("caption")
        row.pack_start(lab, True, True, 0)
        self.shadow_switch = Gtk.Switch(active=self.doc.bg.shadow)
        self.shadow_switch.connect("notify::active", self._on_bg_setting)
        row.pack_end(self.shadow_switch, False, False, 0)
        inner.pack_start(row, False, False, 0)
        row = Gtk.Box()
        lab = Gtk.Label(label="Aspect ratio", xalign=0)
        lab.get_style_context().add_class("caption")
        row.pack_start(lab, True, True, 0)
        self.aspect_combo = Gtk.ComboBoxText()
        for key in ASPECTS:
            self.aspect_combo.append(key, "Auto" if key == "auto" else key)
        self.aspect_combo.set_active_id("auto")
        self.aspect_combo.connect("changed", self._on_bg_setting)
        row.pack_end(self.aspect_combo, False, False, 0)
        inner.pack_start(row, False, False, 0)
        panel.pack_start(inner, False, False, 0)
        return panel

    def _draw_preset(self, widget, cr, idx):
        w, h = widget.get_allocated_width(), widget.get_allocated_height()
        _name, stops = GRADIENTS[idx]
        grad = cairo.LinearGradient(0, 0, w, h)
        for i, stop in enumerate(stops):
            grad.add_color_stop_rgb(i / max(1, len(stops) - 1), *hex_rgb(stop))
        rounded_rect(cr, 1, 1, w - 2, h - 2, 6)
        cr.set_source(grad)
        cr.fill()
        if idx == self.doc.bg.preset:
            rounded_rect(cr, 0.75, 0.75, w - 1.5, h - 1.5, 6)
            cr.set_source_rgba(*hex_rgb(palette()["accent"]), 1)
            cr.set_line_width(2)
            cr.stroke()
        return True

    # ------------------------------------------------------------------ state helpers
    def _commit(self):
        self.undo_stack.append(self.doc.snapshot())
        if len(self.undo_stack) > 100:
            self.undo_stack.pop(0)
        self.redo_stack.clear()
        self.dirty = True
        self._update_undo_buttons()
        self.canvas.queue_draw()

    def _update_undo_buttons(self):
        self.undo_btn.set_sensitive(len(self.undo_stack) > 1)
        self.redo_btn.set_sensitive(bool(self.redo_stack))

    def undo(self):
        if len(self.undo_stack) <= 1:
            return
        self.redo_stack.append(self.undo_stack.pop())
        self.doc.restore(self.undo_stack[-1])
        self._after_restore()

    def redo(self):
        if not self.redo_stack:
            return
        snap = self.redo_stack.pop()
        self.undo_stack.append(snap)
        self.doc.restore(snap)
        self._after_restore()

    def _after_restore(self):
        self.selected = None
        self.dirty = True
        self._sync_bg_controls()
        self._update_undo_buttons()
        self.canvas.queue_draw()

    def _sync_bg_controls(self):
        self._updating = True
        bg = self.doc.bg
        self.bg_switch.set_active(bg.enabled)
        self.pad_scale.set_value(bg.padding)
        self.radius_scale.set_value(bg.radius)
        self.shadow_switch.set_active(bg.shadow)
        self.aspect_combo.set_active_id(bg.aspect)
        for area in self.preset_areas:
            area.queue_draw()
        self._updating = False

    def _show_toast(self, text):
        self.toast = text
        if self.toast_id:
            GLib.source_remove(self.toast_id)

        def clear():
            self.toast, self.toast_id = None, None
            self.canvas.queue_draw()
            return False
        self.toast_id = GLib.timeout_add(1400, clear)
        self.canvas.queue_draw()

    # ------------------------------------------------------------------ tools & options
    def _select_tool(self, tool_id):
        for tid, btn in self.tool_buttons.items():
            if btn.get_active() != (tid == tool_id):
                btn.handler_block_by_func(self._on_tool_toggled)
                btn.set_active(tid == tool_id)
                btn.handler_unblock_by_func(self._on_tool_toggled)
        if self.text_edit:
            self._end_text()
        if self.tool == "crop" and tool_id != "crop":
            self._apply_crop()
        self.tool = tool_id
        if tool_id == "crop":
            self.crop_edit = list(self.doc.crop_rect())
            self.selected = None
        if tool_id != "select" and self.selected and tool_id != self.selected.kind:
            self.selected = None
        self._rebuild_style_box()
        hints = {"select": "Click a shape to select it · Delete removes it",
                 "crop": "Drag the edges · Enter applies · Esc cancels",
                 "counter": "Click to place numbered steps",
                 "spotlight": "Drag to highlight an area; the rest is dimmed",
                 "text": "Click to type · Enter to finish"}
        self.hint.set_text(hints.get(tool_id, "Shift: straight lines / squares"))
        cursor = "default" if tool_id == "select" else ("text" if tool_id == "text" else "crosshair")
        if self.canvas.get_window():
            self.canvas.get_window().set_cursor(Gdk.Cursor.new_from_name(self.get_display(), cursor))
        self.canvas.queue_draw()

    def _on_tool_toggled(self, btn, tool_id):
        if btn.get_active():
            self._select_tool(tool_id)
        elif self.tool == tool_id:
            btn.handler_block_by_func(self._on_tool_toggled)
            btn.set_active(True)
            btn.handler_unblock_by_func(self._on_tool_toggled)

    def _rebuild_style_box(self):
        for child in self.style_box.get_children():
            self.style_box.remove(child)
        kind = self.selected.kind if self.selected else self.tool
        options = STYLE_OPTIONS.get(kind)
        self.style_holder.set_visible(bool(options))
        if options:
            current = (self.selected.style if self.selected else self.styles.get(kind))
            for key, label in options:
                btn = Gtk.ToggleButton(label=label)
                btn.get_style_context().add_class("tool")
                btn.set_focus_on_click(False)
                btn.set_active(key == current)
                btn.connect("toggled", self._on_style_toggled, kind, key)
                self.style_box.pack_start(btn, False, False, 0)
            self.style_box.show_all()
        self._sync_size_buttons()

    def _sync_size_buttons(self):
        size = self.selected.size if self.selected else self.size
        for key, btn in self.size_buttons.items():
            btn.handler_block_by_func(self._on_size_toggled)
            btn.set_active(key == size)
            btn.handler_unblock_by_func(self._on_size_toggled)

    def _on_style_toggled(self, btn, kind, key):
        if not btn.get_active():
            return
        for other in self.style_box.get_children():
            if other is not btn and other.get_active():
                other.handler_block_by_func(self._on_style_toggled)
                other.set_active(False)
                other.handler_unblock_by_func(self._on_style_toggled)
        self.styles[kind] = key
        if self.text_edit and kind == "text":
            self.text_edit["style"] = key
            self.canvas.queue_draw()
        if self.selected and self.selected.kind == kind:
            self.selected.style = key
            self._commit()

    def _on_size_toggled(self, btn, key):
        if not btn.get_active():
            if (self.selected.size if self.selected else self.size) == key:
                btn.handler_block_by_func(self._on_size_toggled)
                btn.set_active(True)
                btn.handler_unblock_by_func(self._on_size_toggled)
            return
        self.size = key
        if self.selected:
            self.selected.size = key
            self._commit()
        self._sync_size_buttons()
        self.canvas.queue_draw()

    def _on_swatch(self, swatch):
        self._set_color(swatch.color)
        for sw in self.swatches:
            sw.set_selected(sw is swatch)
        self.custom_swatch.set_selected(False)

    def _on_custom_color(self, swatch):
        ColorPopover(swatch, self.color, self._picked_color, self._more_colors).popup()

    def _picked_color(self, color):
        self._set_color(color)
        for sw in self.swatches:
            sw.set_selected(False)
        self.custom_swatch.picked = tuple(color[:3])
        self.custom_swatch.set_selected(True)

    def _more_colors(self):
        dialog = Gtk.ColorChooserDialog(title="Colours", transient_for=self)
        dialog.get_style_context().add_class("mac")
        dialog.set_use_alpha(False)
        rgba = Gdk.RGBA()
        rgba.red, rgba.green, rgba.blue, rgba.alpha = (*self.color[:3], 1)
        dialog.set_rgba(rgba)
        dialog.props.show_editor = True
        if dialog.run() == Gtk.ResponseType.OK:
            c = dialog.get_rgba()
            self._picked_color((c.red, c.green, c.blue))
        dialog.destroy()

    def _set_color(self, color):
        self.color = tuple(color[:3])
        if self.selected:
            self.selected.color = self.color
            self._commit()
        self.canvas.queue_draw()

    # ------------------------------------------------------------------ background
    def _on_bg_toggled(self, btn):
        self.bg_revealer.set_reveal_child(btn.get_active())
        if btn.get_active() and not self.doc.bg.enabled:
            self.bg_switch.set_active(True)

    def _on_preset(self, _btn, idx):
        self.doc.bg.preset = idx
        if not self.doc.bg.enabled:
            self.bg_switch.set_active(True)
        for area in self.preset_areas:
            area.queue_draw()
        self._commit()

    def _on_bg_setting(self, *_):
        if self._updating:
            return
        bg = self.doc.bg
        bg.enabled = self.bg_switch.get_active()
        bg.shadow = self.shadow_switch.get_active()
        bg.aspect = self.aspect_combo.get_active_id() or "auto"
        self._commit()

    def _on_bg_slider(self, scale, attr):
        if self._updating:
            return
        setattr(self.doc.bg, attr, int(scale.get_value()))
        if not self.doc.bg.enabled:
            self.bg_switch.set_active(True)
        self.canvas.queue_draw()
        if self._bg_undo_id:
            GLib.source_remove(self._bg_undo_id)

        def push():
            self._bg_undo_id = None
            self._commit()
            return False
        self._bg_undo_id = GLib.timeout_add(400, push)

    # ------------------------------------------------------------------ view transform
    def _canvas_realize(self, widget):
        surf = widget.get_window().create_similar_surface(cairo.CONTENT_COLOR_ALPHA,
                                                          self.doc.W, self.doc.H)
        cr = cairo.Context(surf)
        cr.set_source_surface(self.doc.base, 0, 0)
        cr.paint()
        self.fast_base = surf
        self._select_tool(self.tool)

    def _extent(self):
        if self.tool == "crop":
            return self.doc.W, self.doc.H, 0.0, 0.0
        return self.doc.layout()

    def _fit_zoom(self):
        W, H, _ox, _oy = self._extent()
        aw, ah = self.canvas.get_allocated_width(), self.canvas.get_allocated_height()
        return max(0.05, min((aw - 64) / W, (ah - 64) / H, 1.0))

    def _current_zoom(self):
        return self.zoom if self.zoom is not None else self._fit_zoom()

    def set_zoom(self, zoom):
        if zoom is not None:
            zoom = max(0.05, min(zoom, 8.0))
            if abs(zoom - self._fit_zoom()) < 0.01 and zoom <= 1.0:
                zoom = None
        self.zoom = zoom
        if zoom is None:
            self.pan = [0.0, 0.0]
        self.zoom_label.set_label("Fit" if zoom is None else f"{round(zoom * 100)}%")
        if self.text_edit:
            self._end_text()
        self.canvas.queue_draw()

    def _view(self):
        z = self._current_zoom()
        W, H, ox, oy = self._extent()
        aw, ah = self.canvas.get_allocated_width(), self.canvas.get_allocated_height()
        vx = (aw - W * z) / 2 + self.pan[0]
        vy = (ah - H * z) / 2 + self.pan[1]
        cx, cy = (0.0, 0.0) if self.tool == "crop" else self.doc.crop_rect()[:2]
        return z, vx, vy, ox - cx, oy - cy

    def to_image(self, sx, sy):
        z, vx, vy, dx, dy = self._view()
        return (sx - vx) / z - dx, (sy - vy) / z - dy

    def to_screen(self, ix, iy):
        z, vx, vy, dx, dy = self._view()
        return (ix + dx) * z + vx, (iy + dy) * z + vy

    # ------------------------------------------------------------------ drawing
    def _window_rounded(self):
        win = self.get_window()
        if win is None:
            return True
        flat = (Gdk.WindowState.MAXIMIZED | Gdk.WindowState.FULLSCREEN | Gdk.WindowState.TILED
                | Gdk.WindowState.LEFT_TILED | Gdk.WindowState.RIGHT_TILED)
        return not (win.get_state() & flat)

    def _draw(self, widget, cr):
        p = palette()
        aw, ah = widget.get_allocated_width(), widget.get_allocated_height()
        if self._window_rounded():
            # The canvas fills the window's bottom corners: keep them rounded like the frame.
            r = theme.RADIUS
            right = 0 if self.bg_revealer.get_child_revealed() else r
            cr.move_to(0, 0)
            cr.line_to(aw, 0)
            cr.line_to(aw, ah - right)
            if right:
                cr.arc(aw - r, ah - r, r, 0, math.pi / 2)
            cr.line_to(r, ah)
            cr.arc(r, ah - r, r, math.pi / 2, math.pi)
            cr.close_path()
            cr.clip()
        cr.set_source_rgba(*_rgba(p["canvas"]))
        cr.paint()
        z, vx, vy, dx, dy = self._view()
        W, H, ox, oy = self._extent()
        self.doc.fast_base = self.fast_base
        if self.tool == "crop":
            self._draw_crop(cr, z, vx, vy)
        else:
            if not self.doc.bg.enabled:
                soft_shadow(cr, vx, vy, W * z, H * z, 2, blur=16, alpha=0.4, dy=4)
                if self.capture.pixbuf.get_has_alpha():
                    checkerboard(cr, vx, vy, W * z, H * z, 8, p["dark"])
            cr.save()
            cr.translate(vx, vy)
            cr.scale(z, z)
            skip = self.text_edit["shape"] if self.text_edit else None
            self.doc.render(cr, skip=skip)
            cr.restore()
            if not self.doc.bg.enabled:
                # A hairline keeps the image's edge visible on a canvas of the same tone.
                cr.rectangle(round(vx) - 0.5, round(vy) - 0.5, round(W * z) + 1, round(H * z) + 1)
                cr.set_source_rgba(*((1, 1, 1, 0.12) if p["dark"] else (0, 0, 0, 0.14)))
                cr.set_line_width(1)
                cr.stroke()
            if self.text_edit:
                self._draw_text_edit(cr)
            elif self.selected and self.selected in self.doc.shapes:
                self._draw_selection(cr, self.selected)
        if self.toast:
            tw, th = text_size(cr, self.toast, 13, "Semi-Bold")
            pill(cr, aw / 2, ah - th - 40, self.toast, 13, bg=(0.1, 0.1, 0.11, 0.9),
                 align="center", weight="Semi-Bold", pad=(16, 8))
        return True

    def _draw_selection(self, cr, shape):
        x, y, w, h = shape.bbox()
        sx0, sy0 = self.to_screen(x, y)
        sx1, sy1 = self.to_screen(x + w, y + h)
        accent = hex_rgb(palette()["accent"])
        cr.set_line_width(1)
        cr.set_dash([4, 3])
        cr.set_source_rgba(*accent, 0.9)
        cr.rectangle(int(sx0) - 3.5, int(sy0) - 3.5, int(sx1 - sx0) + 7, int(sy1 - sy0) + 7)
        cr.stroke()
        cr.set_dash([])
        for _name, hx, hy in shape.handles():
            sx, sy = self.to_screen(hx, hy)
            cr.arc(sx, sy + 0.5, 5.5, 0, 2 * math.pi)
            cr.set_source_rgba(0, 0, 0, 0.3)
            cr.fill()
            cr.arc(sx, sy, 5, 0, 2 * math.pi)
            cr.set_source_rgb(1, 1, 1)
            cr.fill_preserve()
            cr.set_source_rgba(*accent, 1)
            cr.set_line_width(1.5)
            cr.stroke()

    def _draw_crop(self, cr, z, vx, vy):
        cr.save()
        cr.translate(vx, vy)
        cr.scale(z, z)
        cr.rectangle(0, 0, self.doc.W, self.doc.H)
        cr.clip()
        self.doc.draw_content(cr)
        cr.restore()
        x, y, w, h = self.crop_edit
        sx0, sy0 = self.to_screen(x, y)
        sx1, sy1 = self.to_screen(x + w, y + h)
        cr.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
        cr.rectangle(vx, vy, self.doc.W * z, self.doc.H * z)
        cr.rectangle(sx0, sy0, sx1 - sx0, sy1 - sy0)
        cr.set_source_rgba(0, 0, 0, 0.55)
        cr.fill()
        cr.set_fill_rule(cairo.FILL_RULE_WINDING)
        cr.set_source_rgba(1, 1, 1, 0.35)
        cr.set_line_width(1)
        for i in (1, 2):
            gx = sx0 + (sx1 - sx0) * i / 3
            gy = sy0 + (sy1 - sy0) * i / 3
            cr.move_to(int(gx) + 0.5, sy0); cr.line_to(int(gx) + 0.5, sy1)
            cr.move_to(sx0, int(gy) + 0.5); cr.line_to(sx1, int(gy) + 0.5)
        cr.stroke()
        cr.set_source_rgb(1, 1, 1)
        cr.set_line_width(1.5)
        cr.rectangle(sx0, sy0, sx1 - sx0, sy1 - sy0)
        cr.stroke()
        cr.set_line_width(4)
        arm = 16
        for cx, cy, ddx, ddy in ((sx0, sy0, 1, 1), (sx1, sy0, -1, 1), (sx0, sy1, 1, -1),
                                 (sx1, sy1, -1, -1)):
            cr.move_to(cx, cy + ddy * arm)
            cr.line_to(cx, cy)
            cr.line_to(cx + ddx * arm, cy)
        cr.stroke()
        label = f"{round(w)} × {round(h)}"
        pill(cr, (sx0 + sx1) / 2, sy1 + 10, label, 12, bg=(0.1, 0.1, 0.11, 0.85), align="center")

    # ------------------------------------------------------------------ mouse
    def _shape_at(self, ix, iy):
        tol = 6 / self._current_zoom()
        for shape in reversed(self.doc.shapes):
            if shape.hit(ix, iy, tol):
                return shape
        return None

    def _handle_at(self, sx, sy):
        if not self.selected:
            return None
        for name, hx, hy in self.selected.handles():
            hsx, hsy = self.to_screen(hx, hy)
            if abs(sx - hsx) <= HANDLE_TOL and abs(sy - hsy) <= HANDLE_TOL:
                return name
        return None

    def _crop_handle_at(self, sx, sy):
        x, y, w, h = self.crop_edit
        pts = {"nw": (x, y), "n": (x + w / 2, y), "ne": (x + w, y), "e": (x + w, y + h / 2),
               "se": (x + w, y + h), "s": (x + w / 2, y + h), "sw": (x, y + h),
               "w": (x, y + h / 2)}
        for name, (hx, hy) in pts.items():
            hsx, hsy = self.to_screen(hx, hy)
            if abs(sx - hsx) <= 12 and abs(sy - hsy) <= 12:
                return name
        return None

    def _press(self, widget, event):
        widget.grab_focus()
        if self.text_edit:
            self._end_text()
        ix, iy = self.to_image(event.x, event.y)
        if event.button == 2 or (event.button == 1 and self.space):
            self.drag = {"kind": "pan", "start": (event.x, event.y), "pan": list(self.pan)}
            return True
        if event.button == 3:
            self._context_menu(event, ix, iy)
            return True
        if event.button != 1:
            return True
        if self.tool == "crop":
            handle = self._crop_handle_at(event.x, event.y)
            x, y, w, h = self.crop_edit
            if handle:
                self.drag = {"kind": "crop-handle", "handle": handle, "orig": list(self.crop_edit)}
            elif x <= ix <= x + w and y <= iy <= y + h:
                self.drag = {"kind": "crop-move", "start": (ix, iy), "orig": list(self.crop_edit)}
            else:
                self.drag = {"kind": "crop-new", "start": (ix, iy)}
            return True

        handle = self._handle_at(event.x, event.y)
        if handle:
            self.drag = {"kind": "handle", "handle": handle, "shape": self.selected,
                         "changed": False}
            return True
        hit = self._shape_at(ix, iy)
        if hit and event.type == Gdk.EventType._2BUTTON_PRESS and hit.kind == "text":
            self._begin_text(hit.x0, hit.y0, hit)
            return True
        if hit and self.tool not in ("pen", "highlighter", "counter"):
            self.selected = hit
            self._sync_inspector_to(hit)
            self.drag = {"kind": "move", "last": (ix, iy), "changed": False}
            self.canvas.queue_draw()
            return True
        if self.tool == "select":
            self.selected = None
            self._rebuild_style_box()
            self.canvas.queue_draw()
            return True
        self.selected = None
        if self.tool == "text":
            self._begin_text(ix, iy)
            return True
        shape = Shape(kind=self.tool, color=self.color, size=self.size,
                      x0=ix, y0=iy, x1=ix, y1=iy, style=self.styles.get(self.tool, ""))
        if self.tool == "counter":
            shape.number = self.doc.next_number()
            self.doc.shapes.append(shape)
            self._commit()
            return True
        if self.tool in ("pen", "highlighter"):
            shape.points = [(ix, iy)]
        self.doc.shapes.append(shape)
        self.drag = {"kind": "new", "shape": shape, "start": (ix, iy)}
        self.canvas.queue_draw()
        return True

    def _motion(self, widget, event):
        if not self.drag:
            self._update_cursor(event)
            return True
        ix, iy = self.to_image(event.x, event.y)
        d = self.drag
        shift = bool(event.state & Gdk.ModifierType.SHIFT_MASK)
        if d["kind"] == "pan":
            self.pan = [d["pan"][0] + event.x - d["start"][0], d["pan"][1] + event.y - d["start"][1]]
            if self.zoom is None:
                self.zoom = self._fit_zoom()
                self.zoom_label.set_label(f"{round(self.zoom * 100)}%")
        elif d["kind"] == "new":
            s = d["shape"]
            if s.kind in ("pen", "highlighter"):
                lx, ly = s.points[-1]
                if math.hypot(ix - lx, iy - ly) * self._current_zoom() >= 1.5:
                    s.points.append((ix, iy))
            else:
                x0, y0 = d["start"]
                if shift:
                    ix, iy = _constrain(s.kind, x0, y0, ix, iy)
                s.x1, s.y1 = ix, iy
        elif d["kind"] == "move":
            lx, ly = d["last"]
            self.selected.move(ix - lx, iy - ly)
            d["last"] = (ix, iy)
            d["changed"] = True
        elif d["kind"] == "handle":
            d["shape"].drag_handle(d["handle"], ix, iy)
            d["changed"] = True
        elif d["kind"].startswith("crop"):
            self._crop_drag(d, ix, iy)
        self.canvas.queue_draw()
        return True

    def _crop_drag(self, d, ix, iy):
        W, H = self.doc.W, self.doc.H
        ix, iy = max(0, min(W, ix)), max(0, min(H, iy))
        if d["kind"] == "crop-new":
            x0, y0 = d["start"]
            self.crop_edit = [min(x0, ix), min(y0, iy), abs(ix - x0), abs(iy - y0)]
        elif d["kind"] == "crop-move":
            x, y, w, h = d["orig"]
            nx = max(0, min(W - w, x + ix - d["start"][0]))
            ny = max(0, min(H - h, y + iy - d["start"][1]))
            self.crop_edit = [nx, ny, w, h]
        else:
            x, y, w, h = d["orig"]
            x0, y0, x1, y1 = x, y, x + w, y + h
            hd = d["handle"]
            if "w" in hd:
                x0 = ix
            if "e" in hd:
                x1 = ix
            if "n" in hd:
                y0 = iy
            if "s" in hd:
                y1 = iy
            self.crop_edit = [min(x0, x1), min(y0, y1), abs(x1 - x0), abs(y1 - y0)]

    def _release(self, widget, event):
        d, self.drag = self.drag, None
        if not d:
            return True
        if d["kind"] == "new":
            s = d["shape"]
            if s.is_empty():
                self.doc.shapes.remove(s)
            else:
                s.normalize()
                self.selected = s if s.kind not in ("pen", "highlighter") else None
                self._commit()
        elif d["kind"] in ("move", "handle") and d.get("changed"):
            if self.selected:
                self.selected.normalize()
            self.doc._blur_cache.clear()
            self._commit()
        elif d["kind"].startswith("crop"):
            x, y, w, h = self.crop_edit
            if w < 4 or h < 4:
                self.crop_edit = list(self.doc.crop_rect())
        self.canvas.queue_draw()
        return True

    def _update_cursor(self, event):
        win = self.canvas.get_window()
        if not win:
            return
        name = None
        if self.tool == "crop":
            h = self._crop_handle_at(event.x, event.y)
            name = {"n": "n-resize", "s": "s-resize", "e": "e-resize", "w": "w-resize",
                    "ne": "ne-resize", "nw": "nw-resize", "se": "se-resize",
                    "sw": "sw-resize"}.get(h, "move")
        elif self._handle_at(event.x, event.y):
            name = "pointer"
        else:
            ix, iy = self.to_image(event.x, event.y)
            if self._shape_at(ix, iy) and self.tool not in ("pen", "highlighter", "counter"):
                name = "move"
            else:
                name = {"select": "default", "text": "text"}.get(self.tool, "crosshair")
        win.set_cursor(Gdk.Cursor.new_from_name(self.get_display(), name))

    def _scroll(self, _w, event):
        ok, dx, dy = event.get_scroll_deltas()
        if not ok:
            dy = {Gdk.ScrollDirection.UP: -1, Gdk.ScrollDirection.DOWN: 1}.get(event.direction, 0)
            dx = {Gdk.ScrollDirection.LEFT: -1, Gdk.ScrollDirection.RIGHT: 1}.get(event.direction, 0)
        if event.state & Gdk.ModifierType.CONTROL_MASK:
            self.set_zoom(self._current_zoom() * (1 - dy * 0.1))
        elif self.zoom is not None:
            self.pan[0] -= dx * 40
            self.pan[1] -= dy * 40
            self.canvas.queue_draw()
        return True

    def _sync_inspector_to(self, shape):
        self._rebuild_style_box()
        for sw in self.swatches:
            sw.set_selected(tuple(sw.color[:3]) == tuple(shape.color[:3]))

    def _context_menu(self, event, ix, iy):
        hit = self._shape_at(ix, iy)
        menu = theme.menu()

        def add(label, cb, sensitive=True):
            item = Gtk.MenuItem(label=label)
            item.set_sensitive(sensitive)
            item.connect("activate", lambda *_: cb())
            menu.append(item)
        if hit:
            self.selected = hit
            self.canvas.queue_draw()
            add("Delete", self.delete_selected)
            add("Bring to Front", lambda: self._restack(hit, front=True))
            add("Send to Back", lambda: self._restack(hit, front=False))
            menu.append(Gtk.SeparatorMenuItem())
        add("Undo", self.undo, len(self.undo_stack) > 1)
        add("Copy Image", self.copy)
        add("Save As…", lambda: self.save(as_=True))
        menu.show_all()
        menu.attach_to_widget(self.canvas, None)
        menu.popup_at_pointer(event)

    def _restack(self, shape, front):
        self.doc.shapes.remove(shape)
        if front:
            self.doc.shapes.append(shape)
        else:
            self.doc.shapes.insert(0, shape)
        self._commit()

    def delete_selected(self):
        if self.selected and self.selected in self.doc.shapes:
            self.doc.shapes.remove(self.selected)
            self.selected = None
            self._commit()

    # ------------------------------------------------------------------ crop
    def _apply_crop(self):
        if not self.crop_edit:
            return
        x, y, w, h = [round(v) for v in self.crop_edit]
        new = None if (x, y, w, h) == (0, 0, self.doc.W, self.doc.H) else (x, y, w, h)
        if new != self.doc.crop:
            self.doc.crop = new
            self._commit()
        self.crop_edit = None
        self.size_label.set_text(f"{w} × {h}")

    # ------------------------------------------------------------------ text editing
    def _begin_text(self, ix, iy, shape=None):
        """Edit text in place. A hidden TextView takes the keystrokes (and input methods);
        the text itself is drawn on the canvas exactly as it will look."""
        view = Gtk.TextView()
        view.set_wrap_mode(Gtk.WrapMode.NONE)
        view.set_accepts_tab(False)
        view.set_opacity(0)
        view.get_style_context().add_class("annot-text")
        style = self.styles["text"]
        if shape:
            view.get_buffer().set_text(shape.text)
            self.color, self.size, style = shape.color, shape.size, shape.style or style
        self.text_edit = {"view": view, "pos": (ix, iy), "shape": shape, "style": style,
                          "caret": True}
        view.set_halign(Gtk.Align.START)
        view.set_valign(Gtk.Align.START)
        sx, sy = self.to_screen(ix, iy)
        view.set_margin_start(max(0, int(sx)))
        view.set_margin_top(max(0, int(sy)))
        buf = view.get_buffer()
        buf.connect("changed", lambda *_: self._text_activity())
        buf.connect("mark-set", lambda *_: self._text_activity())
        view.connect("key-press-event", self._text_key)
        view.connect("focus-out-event", lambda *_: GLib.idle_add(self._end_text))
        self.overlay.add_overlay(view)
        self.overlay.set_overlay_pass_through(view, True)
        view.show()
        view.grab_focus()
        if shape is None:
            # A new text is selected like any other shape once it is done; show its colour.
            self._sync_size_buttons()
        GLib.timeout_add(530, self._blink, view)
        self.canvas.queue_draw()

    def _text_activity(self):
        if self.text_edit:
            self.text_edit["caret"] = True
        self.canvas.queue_draw()

    def _blink(self, view):
        if not self.text_edit or self.text_edit["view"] is not view:
            return False
        self.text_edit["caret"] = not self.text_edit["caret"]
        self.canvas.queue_draw()
        return True

    def _text_preview(self):
        edit = self.text_edit
        buf = edit["view"].get_buffer()
        text = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False)
        ix, iy = edit["pos"]
        return Shape(kind="text", color=self.color, size=self.size, x0=ix, y0=iy, text=text,
                     style=edit["style"]), text, buf

    def _draw_text_edit(self, cr):
        shape, text, buf = self._text_preview()
        z, vx, vy, dx, dy = self._view()
        accent = hex_rgb(palette()["accent"])
        cr.save()
        cr.translate(vx, vy)
        cr.scale(z, z)
        cr.translate(dx, dy)
        layout = shape._layout(cr)
        # selection highlight
        bounds = buf.get_selection_bounds()
        if bounds:
            a, b = (len(text[:it.get_offset()].encode()) for it in bounds)
            for i in range(a, b):
                pos = layout.index_to_pos(i)
                cr.rectangle(shape.x0 + pos.x / Pango.SCALE, shape.y0 + pos.y / Pango.SCALE,
                             max(pos.width, 0) / Pango.SCALE, pos.height / Pango.SCALE)
            cr.set_source_rgba(*accent, 0.35)
            cr.fill()
        shape.draw(cr, self.doc)
        # editing frame
        x, y, w, h = shape.bbox()
        pad = 4 / z
        w = max(w, 24)
        cr.rectangle(x - pad, y - pad, w + 2 * pad, h + 2 * pad)
        cr.set_source_rgba(*accent, 0.8)
        cr.set_line_width(1 / z)
        cr.set_dash([4 / z, 3 / z])
        cr.stroke()
        cr.set_dash([])
        # caret
        if self.text_edit["caret"] and not bounds:
            offset = buf.get_iter_at_mark(buf.get_insert()).get_offset()
            strong, _weak = layout.get_cursor_pos(len(text[:offset].encode()))
            cx = shape.x0 + strong.x / Pango.SCALE
            cy = shape.y0 + strong.y / Pango.SCALE
            cr.rectangle(cx - 1 / z, cy, 2 / z, strong.height / Pango.SCALE)
            cr.set_source_rgba(*accent, 1)
            cr.fill()
        cr.restore()

    def _text_key(self, view, event):
        if event.keyval == Gdk.KEY_Escape or (
                event.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter)
                and not event.state & Gdk.ModifierType.SHIFT_MASK):
            self._end_text()
            return True
        return False

    def _end_text(self):
        edit, self.text_edit = self.text_edit, None
        if not edit:
            return False
        buf = edit["view"].get_buffer()
        text = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False).rstrip()
        shape = edit["shape"]
        if edit["view"].get_parent() is self.overlay:
            self.overlay.remove(edit["view"])
        if shape is not None:
            if not text:
                self.doc.shapes.remove(shape)
            else:
                shape.text, shape.color, shape.size = text, self.color, self.size
                shape.style = edit["style"]
            self._commit()
        elif text:
            ix, iy = edit["pos"]
            self.doc.shapes.append(Shape(kind="text", color=self.color, size=self.size, x0=ix,
                                         y0=iy, text=text, style=edit["style"]))
            self._commit()
        self.canvas.queue_draw()
        return False

    # ------------------------------------------------------------------ keyboard
    def _on_key(self, _w, event):
        if self.text_edit:
            return False
        key = event.keyval
        ctrl = event.state & Gdk.ModifierType.CONTROL_MASK
        shift = event.state & Gdk.ModifierType.SHIFT_MASK
        name = Gdk.keyval_name(key) or ""
        if ctrl:
            if name.lower() == "z":
                self.redo() if shift else self.undo()
            elif name.lower() == "y":
                self.redo()
            elif name.lower() == "c":
                self.copy()
            elif name.lower() == "s":
                self.save(as_=bool(shift))
            elif name.lower() == "w":
                self.close()
            elif key in (Gdk.KEY_0, Gdk.KEY_KP_0):
                self.set_zoom(None)
            elif key in (Gdk.KEY_1, Gdk.KEY_KP_1):
                self.set_zoom(1.0)
            elif key in (Gdk.KEY_plus, Gdk.KEY_equal, Gdk.KEY_KP_Add):
                self.set_zoom(self._current_zoom() * 1.25)
            elif key in (Gdk.KEY_minus, Gdk.KEY_KP_Subtract):
                self.set_zoom(self._current_zoom() / 1.25)
            return True
        if key == Gdk.KEY_space:
            self.space = True
            return True
        if key in (Gdk.KEY_Delete, Gdk.KEY_BackSpace):
            self.delete_selected()
            return True
        if key == Gdk.KEY_Escape:
            if self.tool == "crop":
                self.crop_edit = list(self.doc.crop_rect())
                self._select_tool("arrow")
            elif self.selected:
                self.selected = None
                self._rebuild_style_box()
                self.canvas.queue_draw()
            return True
        if key in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and self.tool == "crop":
            self._select_tool("arrow")
            return True
        if self.selected and key in (Gdk.KEY_Left, Gdk.KEY_Right, Gdk.KEY_Up, Gdk.KEY_Down):
            step = 10 if shift else 1
            self.selected.move({Gdk.KEY_Left: -step, Gdk.KEY_Right: step}.get(key, 0),
                               {Gdk.KEY_Up: -step, Gdk.KEY_Down: step}.get(key, 0))
            self._commit()
            return True
        for tool_id, _icon, _tip, shortcut in TOOLS:
            if name.lower() == shortcut and not shift:
                self._select_tool(tool_id)
                return True
        return False

    def _on_key_release(self, _w, event):
        if event.keyval == Gdk.KEY_space:
            self.space = False
        return False

    # ------------------------------------------------------------------ output
    def _rendered(self):
        if self.text_edit:
            self._end_text()
        if self.tool == "crop":
            self._apply_crop()
            self._select_tool("arrow")
        self.doc.fast_base = None
        surf = self.doc.export()
        return surf, cap.pixbuf_from_surface(surf)

    def copy(self):
        _surf, pixbuf = self._rendered()
        output.copy_image(pixbuf)
        self._show_toast("Copied to clipboard")

    def _target_path(self):
        cap_path = self.capture.path
        if self.from_capture:
            if cap_path and not self.capture.temporary:
                return cap_path
            folder = os.path.expanduser(self.settings["save_dir"])
            os.makedirs(folder, exist_ok=True)
            return output.unique(os.path.join(folder, output.file_name(self.settings)))
        stem = os.path.splitext(cap_path)[0] if cap_path else os.path.join(
            os.path.expanduser(self.settings["save_dir"]), "Screenshot")
        return output.unique(f"{stem} (annotated).png")

    def save(self, as_=False):
        surf, pixbuf = self._rendered()
        if as_:
            path = self.app.ask_save_path(self, self._target_path())
            if not path:
                return
        else:
            path = self._target_path()
        if path.lower().endswith((".jpg", ".jpeg")):
            output.save_pixbuf(pixbuf, path, self.settings)
        else:
            surf.write_to_png(path)
        self.capture.path, self.capture.temporary = path, False
        self.capture.pixbuf = pixbuf
        self.dirty = False
        self.app.after_saved(path)
        if not as_:
            self.destroy()
        else:
            self._show_toast(f"Saved as {os.path.basename(path)}")

    def _drag_begin(self, _w, context):
        _surf, pixbuf = self._rendered()
        self._drag_pixbuf = pixbuf
        w, h = pixbuf.get_width(), pixbuf.get_height()
        k = min(160 / w, 120 / h, 1)
        icon = pixbuf.scale_simple(max(1, int(w * k)), max(1, int(h * k)),
                                   GdkPixbuf.InterpType.BILINEAR)
        Gtk.drag_set_icon_pixbuf(context, icon, icon.get_width() // 2, icon.get_height() // 2)

    def _drag_data_get(self, _w, _ctx, data, info, _time):
        pixbuf = getattr(self, "_drag_pixbuf", None) or self._rendered()[1]
        if info == 0:
            tmp = output.Capture(pixbuf)
            data.set_uris([output.uri(tmp.ensure_file(self.settings))])
        else:
            data.set_pixbuf(pixbuf)

    def _on_delete(self, *_):
        if not self.dirty:
            return False
        response = theme.alert(
            self, "Do you want to save the changes to this screenshot?",
            "Your changes will be lost if you don't save them.",
            [("Save", Gtk.ResponseType.ACCEPT, "primary"),
             ("Don't Save", Gtk.ResponseType.REJECT, ""),
             ("Cancel", Gtk.ResponseType.CANCEL, "")])
        if response == Gtk.ResponseType.ACCEPT:
            self.save()
            return True
        return response != Gtk.ResponseType.REJECT


def _constrain(kind, x0, y0, x1, y1):
    if kind in ("arrow", "line"):
        ang = math.atan2(y1 - y0, x1 - x0)
        snap = round(ang / (math.pi / 4)) * (math.pi / 4)
        length = math.hypot(x1 - x0, y1 - y0)
        return x0 + length * math.cos(snap), y0 + length * math.sin(snap)
    side = max(abs(x1 - x0), abs(y1 - y0))
    return x0 + math.copysign(side, x1 - x0 or 1), y0 + math.copysign(side, y1 - y0 or 1)


def _rgba(text):
    c = Gdk.RGBA()
    c.parse(text)
    return (c.red, c.green, c.blue, c.alpha)
