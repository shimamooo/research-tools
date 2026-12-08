"""Line icons drawn with cairo on a 24×24 grid (rounded caps, SF-Symbols-like weight)."""

from __future__ import annotations

import math

from gi.repository import Gtk

from .theme import rounded_rect

PAINTERS = {}


def icon(name):
    def register(fn):
        PAINTERS[name] = fn
        return fn
    return register


def draw_icon(cr, name, x, y, size, color, weight=1.0):
    """Draw icon `name` with its top-left at (x, y), `size` pixels square."""
    painter = PAINTERS.get(name)
    if painter is None:
        return
    cr.save()
    cr.translate(x, y)
    s = size / 24.0
    cr.scale(s, s)
    cr.set_source_rgba(*color)
    px = max(1.25, 1.75 * s) * weight      # stroke width in screen pixels
    cr.set_line_width(px / s)
    cr.set_line_cap(1)   # round
    cr.set_line_join(1)  # round
    painter(cr)
    cr.restore()


def _corners(cr, x0, y0, x1, y1, arm):
    for (cx, cy, dx, dy) in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
        cr.move_to(cx, cy + dy * arm)
        cr.line_to(cx, cy + dy * 1.5)
        cr.curve_to(cx, cy, cx, cy, cx + dx * 1.5, cy)
        cr.line_to(cx + dx * arm, cy)
    cr.stroke()


@icon("area")
def _area(cr):
    _corners(cr, 3.5, 4.5, 20.5, 19.5, 5)
    cr.move_to(12, 9); cr.line_to(12, 15); cr.move_to(9, 12); cr.line_to(15, 12)
    cr.stroke()


@icon("window")
def _window(cr):
    rounded_rect(cr, 3, 4.5, 18, 15, 2.5)
    cr.stroke()
    cr.move_to(3, 8.5); cr.line_to(21, 8.5); cr.stroke()
    for i in range(3):
        cr.arc(5.6 + i * 2.2, 6.5, 0.65, 0, 2 * math.pi)
        cr.fill()


@icon("fullscreen")
def _fullscreen(cr):
    rounded_rect(cr, 2.5, 4, 19, 13, 2)
    cr.stroke()
    cr.move_to(9, 20.5); cr.line_to(15, 20.5)
    cr.move_to(12, 17); cr.line_to(12, 20.5)
    cr.stroke()


@icon("previous")
def _previous(cr):
    _corners(cr, 3.5, 4.5, 20.5, 19.5, 4)
    cr.arc_negative(12, 12, 3.6, math.radians(-30), math.radians(200))
    cr.stroke()
    cr.move_to(13.2, 7.0); cr.line_to(15.4, 10.2); cr.line_to(11.6, 10.8)
    cr.stroke()


@icon("timer")
def _timer(cr):
    cr.arc(12, 13.2, 7.8, 0, 2 * math.pi); cr.stroke()
    cr.move_to(9.5, 2.8); cr.line_to(14.5, 2.8); cr.stroke()
    cr.move_to(12, 13.2); cr.line_to(12, 8.6); cr.stroke()
    cr.move_to(18.6, 6.2); cr.line_to(19.8, 5.0); cr.stroke()


@icon("text")
def _text_ocr(cr):
    _corners(cr, 3.5, 4.5, 20.5, 19.5, 4)
    cr.move_to(8.5, 8.8); cr.line_to(15.5, 8.8)
    cr.move_to(12, 8.8); cr.line_to(12, 15.6)
    cr.stroke()


@icon("aio")
def _aio(cr):
    rounded_rect(cr, 2.5, 6, 19, 13.5, 3); cr.stroke()
    cr.move_to(8, 6); cr.line_to(9.3, 3.8); cr.line_to(14.7, 3.8); cr.line_to(16, 6); cr.stroke()
    cr.arc(12, 12.6, 3.6, 0, 2 * math.pi); cr.stroke()


@icon("camera")
def _camera(cr):
    _aio(cr)


@icon("copy")
def _copy(cr):
    rounded_rect(cr, 8, 8, 12.5, 12.5, 2.5); cr.stroke()
    cr.move_to(16, 5.5); cr.line_to(16, 5.2)
    cr.curve_to(16, 4, 15.5, 3.5, 14.3, 3.5)
    cr.line_to(5.2, 3.5); cr.curve_to(4, 3.5, 3.5, 4, 3.5, 5.2)
    cr.line_to(3.5, 14.3); cr.curve_to(3.5, 15.5, 4, 16, 5.2, 16); cr.line_to(5.5, 16)
    cr.stroke()


@icon("save")
def _save(cr):
    cr.move_to(12, 3.5); cr.line_to(12, 14.5); cr.stroke()
    cr.move_to(7.5, 10.2); cr.line_to(12, 14.7); cr.line_to(16.5, 10.2); cr.stroke()
    cr.move_to(4, 15); cr.line_to(4, 18.5); cr.curve_to(4, 19.8, 4.7, 20.5, 6, 20.5)
    cr.line_to(18, 20.5); cr.curve_to(19.3, 20.5, 20, 19.8, 20, 18.5); cr.line_to(20, 15)
    cr.stroke()


@icon("share")
def _share(cr):
    cr.move_to(12, 14); cr.line_to(12, 2.8); cr.stroke()
    cr.move_to(8, 6.6); cr.line_to(12, 2.6); cr.line_to(16, 6.6); cr.stroke()
    cr.move_to(8.5, 9); cr.line_to(6.5, 9); cr.curve_to(5.2, 9, 4.5, 9.7, 4.5, 11)
    cr.line_to(4.5, 19); cr.curve_to(4.5, 20.3, 5.2, 21, 6.5, 21); cr.line_to(17.5, 21)
    cr.curve_to(18.8, 21, 19.5, 20.3, 19.5, 19); cr.line_to(19.5, 11)
    cr.curve_to(19.5, 9.7, 18.8, 9, 17.5, 9); cr.line_to(15.5, 9)
    cr.stroke()


@icon("pencil")
def _pencil(cr):
    cr.move_to(4, 20); cr.line_to(4.8, 16.2); cr.line_to(15.8, 5.2)
    cr.curve_to(16.8, 4.2, 18.2, 4.2, 19.2, 5.2); cr.curve_to(20.2, 6.2, 20.2, 7.6, 19.2, 8.6)
    cr.line_to(8.2, 19.6); cr.close_path(); cr.stroke()
    cr.move_to(14, 7); cr.line_to(17.4, 10.4); cr.stroke()


@icon("pin")
def _pin(cr):
    cr.move_to(9, 3.5); cr.line_to(15, 3.5); cr.stroke()
    cr.move_to(10, 3.8); cr.line_to(9.5, 9.5); cr.curve_to(7.2, 10.6, 6.5, 12, 6.5, 14)
    cr.line_to(17.5, 14); cr.curve_to(17.5, 12, 16.8, 10.6, 14.5, 9.5); cr.line_to(14, 3.8)
    cr.stroke()
    cr.move_to(12, 14); cr.line_to(12, 20.5); cr.stroke()


@icon("close")
def _close(cr):
    cr.move_to(6.5, 6.5); cr.line_to(17.5, 17.5)
    cr.move_to(17.5, 6.5); cr.line_to(6.5, 17.5)
    cr.stroke()


@icon("trash")
def _trash(cr):
    cr.move_to(3.5, 6); cr.line_to(20.5, 6); cr.stroke()
    cr.move_to(9, 6); cr.line_to(9, 4.5); cr.curve_to(9, 3.7, 9.5, 3.2, 10.3, 3.2)
    cr.line_to(13.7, 3.2); cr.curve_to(14.5, 3.2, 15, 3.7, 15, 4.5); cr.line_to(15, 6); cr.stroke()
    cr.move_to(5.5, 6); cr.line_to(6.5, 19); cr.curve_to(6.6, 20.2, 7.3, 20.8, 8.5, 20.8)
    cr.line_to(15.5, 20.8); cr.curve_to(16.7, 20.8, 17.4, 20.2, 17.5, 19); cr.line_to(18.5, 6)
    cr.stroke()
    cr.move_to(10, 10); cr.line_to(10.3, 17); cr.move_to(14, 10); cr.line_to(13.7, 17); cr.stroke()


@icon("folder")
def _folder(cr):
    cr.move_to(3, 7); cr.curve_to(3, 5.6, 3.6, 5, 5, 5); cr.line_to(9.2, 5)
    cr.line_to(11.2, 7.2); cr.line_to(19, 7.2); cr.curve_to(20.4, 7.2, 21, 7.8, 21, 9.2)
    cr.line_to(21, 17.5); cr.curve_to(21, 18.9, 20.4, 19.5, 19, 19.5); cr.line_to(5, 19.5)
    cr.curve_to(3.6, 19.5, 3, 18.9, 3, 17.5); cr.close_path(); cr.stroke()


@icon("gear")
def _gear(cr):
    for i in range(8):
        a = i * math.pi / 4
        cr.move_to(12 + 7.2 * math.cos(a), 12 + 7.2 * math.sin(a))
        cr.line_to(12 + 9.4 * math.cos(a), 12 + 9.4 * math.sin(a))
    cr.stroke()
    cr.arc(12, 12, 6.6, 0, 2 * math.pi); cr.stroke()
    cr.arc(12, 12, 2.6, 0, 2 * math.pi); cr.stroke()


@icon("keyboard")
def _keyboard(cr):
    rounded_rect(cr, 2.5, 6, 19, 12.5, 2.5); cr.stroke()
    for row, y in enumerate((9.4, 12.4)):
        for i in range(6):
            cr.rectangle(5 + i * 2.6, y - 0.6, 1.3, 1.3)
    cr.fill()
    cr.move_to(8, 15.6); cr.line_to(16, 15.6); cr.stroke()


@icon("photo")
def _photo(cr):
    rounded_rect(cr, 3, 4.5, 18, 15, 2.5); cr.stroke()
    cr.arc(8.3, 9.4, 1.7, 0, 2 * math.pi); cr.stroke()
    cr.move_to(3.4, 17.2); cr.line_to(9, 12.6); cr.line_to(12.6, 15.4)
    cr.line_to(16, 11.6); cr.line_to(20.6, 16.2); cr.stroke()


@icon("stack")
def _stack(cr):
    rounded_rect(cr, 3, 8, 15, 12.5, 2.5); cr.stroke()
    cr.move_to(6.5, 5.2); cr.line_to(18.5, 5.2); cr.curve_to(20, 5.2, 21, 6.2, 21, 7.7)
    cr.line_to(21, 17); cr.stroke()


# --- annotation tools ----------------------------------------------------------------

@icon("select")
def _select(cr):
    cr.move_to(6, 3.5); cr.line_to(6, 18.5); cr.line_to(9.8, 14.8); cr.line_to(12.6, 20.6)
    cr.line_to(15, 19.5); cr.line_to(12.2, 13.8); cr.line_to(17.5, 13.6); cr.close_path()
    cr.stroke()


@icon("arrow")
def _arrow(cr):
    cr.move_to(5, 19); cr.line_to(18.5, 5.5); cr.stroke()
    cr.move_to(10.5, 5); cr.line_to(19, 5); cr.line_to(19, 13.5); cr.stroke()


@icon("line")
def _line(cr):
    cr.move_to(5, 19); cr.line_to(19, 5); cr.stroke()


@icon("rect")
def _rect(cr):
    rounded_rect(cr, 4, 5.5, 16, 13, 2.5); cr.stroke()


@icon("rect-filled")
def _rect_filled(cr):
    rounded_rect(cr, 4, 5.5, 16, 13, 2.5); cr.fill()


@icon("ellipse")
def _ellipse(cr):
    cr.save(); cr.translate(12, 12); cr.scale(8.5, 7.2)
    cr.arc(0, 0, 1, 0, 2 * math.pi); cr.restore(); cr.stroke()


@icon("textA")
def _text_a(cr):
    cr.move_to(5, 19.5); cr.line_to(11, 4.5); cr.line_to(13, 4.5); cr.line_to(19, 19.5)
    cr.stroke()
    cr.move_to(7.6, 13.6); cr.line_to(16.4, 13.6); cr.stroke()


@icon("pen")
def _pen(cr):
    cr.move_to(3.5, 16); cr.curve_to(6, 9, 8.5, 7, 10, 10)
    cr.curve_to(11.5, 13, 12.5, 17.5, 15, 14); cr.curve_to(17, 11, 18.5, 8.5, 20.5, 8)
    cr.stroke()


@icon("highlighter")
def _highlighter(cr):
    cr.move_to(9, 15); cr.line_to(16.5, 4.5); cr.line_to(20.5, 7.5); cr.line_to(13, 18)
    cr.close_path(); cr.stroke()
    cr.move_to(9, 15); cr.line_to(7.5, 19); cr.line_to(11, 18.6); cr.stroke()
    cr.save(); cr.set_line_width(2.6); cr.move_to(3.5, 21.2); cr.line_to(20.5, 21.2)
    cr.stroke(); cr.restore()


@icon("blur")
def _blur(cr):
    rounded_rect(cr, 3.5, 3.5, 17, 17, 2.5); cr.stroke()
    for r in range(3):
        for c in range(3):
            if (r + c) % 2 == 0:
                cr.rectangle(6 + c * 4.2, 6 + r * 4.2, 3.6, 3.6)
    cr.fill()


@icon("counter")
def _counter(cr):
    cr.arc(12, 12, 8.6, 0, 2 * math.pi); cr.stroke()
    cr.move_to(10, 9.2); cr.line_to(12.6, 7.4); cr.line_to(12.6, 16.6); cr.stroke()


@icon("spotlight")
def _spotlight(cr):
    rounded_rect(cr, 3, 3, 18, 18, 3)
    cr.save(); cr.set_fill_rule(1)
    cr.arc(12, 12, 5.4, 0, 2 * math.pi)
    r, g, b, a = cr.get_source().get_rgba()
    cr.set_source_rgba(r, g, b, a * 0.45)
    cr.fill(); cr.restore()
    cr.arc(12, 12, 5.4, 0, 2 * math.pi); cr.stroke()


@icon("crop")
def _crop(cr):
    cr.move_to(7, 3); cr.line_to(7, 17); cr.line_to(21, 17); cr.stroke()
    cr.move_to(3, 7); cr.line_to(17, 7); cr.line_to(17, 21); cr.stroke()


@icon("undo")
def _undo(cr):
    cr.move_to(8.5, 5); cr.line_to(4.5, 9); cr.line_to(8.5, 13); cr.stroke()
    cr.move_to(4.8, 9); cr.line_to(14.5, 9); cr.curve_to(18, 9, 20, 11.5, 20, 14.2)
    cr.curve_to(20, 17, 18, 19.4, 14.5, 19.4); cr.line_to(10, 19.4); cr.stroke()


@icon("redo")
def _redo(cr):
    cr.save(); cr.translate(24, 0); cr.scale(-1, 1); _undo(cr); cr.restore()


@icon("background")
def _background(cr):
    rounded_rect(cr, 2.5, 3.5, 19, 17, 3); cr.stroke()
    r, g, b, a = cr.get_source().get_rgba()
    cr.set_source_rgba(r, g, b, a * 0.35)
    rounded_rect(cr, 2.5, 3.5, 19, 17, 3); cr.fill()
    cr.set_source_rgba(r, g, b, a)
    rounded_rect(cr, 6.5, 7.5, 11, 9, 1.5); cr.fill()


@icon("chevron-down")
def _chev(cr):
    cr.move_to(7, 9.5); cr.line_to(12, 14.5); cr.line_to(17, 9.5); cr.stroke()


@icon("more")
def _more(cr):
    for x in (6, 12, 18):
        cr.arc(x, 12, 1.5, 0, 2 * math.pi)
        cr.fill()


@icon("zoom")
def _zoom(cr):
    cr.arc(10.5, 10.5, 6.5, 0, 2 * math.pi); cr.stroke()
    cr.move_to(15.3, 15.3); cr.line_to(20.5, 20.5); cr.stroke()


@icon("minus")
def _minus(cr):
    cr.move_to(6, 12); cr.line_to(18, 12); cr.stroke()


@icon("plus")
def _plus(cr):
    cr.move_to(6, 12); cr.line_to(18, 12); cr.stroke()
    cr.move_to(12, 6); cr.line_to(12, 18); cr.stroke()


@icon("check")
def _check(cr):
    cr.move_to(5, 12.5); cr.line_to(9.8, 17.2); cr.line_to(19, 7); cr.stroke()


@icon("sidebar")
def _sidebar(cr):
    rounded_rect(cr, 2.5, 4.5, 19, 15, 2.5); cr.stroke()
    cr.move_to(15, 4.5); cr.line_to(15, 19.5); cr.stroke()


class Icon(Gtk.DrawingArea):
    """An icon that follows the widget's CSS text colour (so :hover/:checked restyle it)."""

    def __init__(self, name: str, size: int = 18, color=None):
        super().__init__()
        self.name, self.size, self.color = name, size, color
        self.set_size_request(size, size)
        self.set_valign(3)  # CENTER
        self.set_halign(3)
        self.connect("draw", self._draw)

    def set_name_(self, name):
        self.name = name
        self.queue_draw()

    def _draw(self, widget, cr):
        if self.color:
            color = self.color
        else:
            parent = widget.get_parent() or widget
            ctx = parent.get_style_context()
            c = ctx.get_color(ctx.get_state())
            color = (c.red, c.green, c.blue, c.alpha)
        draw_icon(cr, self.name, 0, 0, self.size, color)
        return True


def icon_button(name, tooltip="", toggle=False, size=18, css=("tool",), label=None):
    btn = Gtk.ToggleButton() if toggle else Gtk.Button()
    btn.set_relief(Gtk.ReliefStyle.NONE)
    for c in css:
        btn.get_style_context().add_class(c)
    if label:
        box = Gtk.Box(spacing=6)
        box.pack_start(Icon(name, size), False, False, 0)
        box.pack_start(Gtk.Label(label=label), False, False, 0)
        btn.add(box)
    else:
        btn.add(Icon(name, size))
    if tooltip:
        btn.set_tooltip_text(tooltip)
    btn.set_focus_on_click(False)
    return btn
