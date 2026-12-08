"""Annotation document model and rendering (pure cairo, no widgets)."""

from __future__ import annotations

import copy
import math
from dataclasses import dataclass, field

import cairo

from .theme import font, rounded_rect, soft_shadow

PALETTE = [
    (1.00, 0.23, 0.19), (1.00, 0.58, 0.00), (1.00, 0.80, 0.00), (0.20, 0.78, 0.35),
    (0.00, 0.48, 1.00), (0.69, 0.32, 0.87), (1.00, 1.00, 1.00), (0.07, 0.07, 0.08),
]
SIZES = {"S": 3.0, "M": 5.0, "L": 9.0}
TEXT_SIZES = {"S": 18, "M": 26, "L": 40}
COUNTER_SIZES = {"S": 24, "M": 32, "L": 44}

GRADIENTS = [
    ("Peach", ["#ff9a9e", "#fad0c4"]), ("Lavender", ["#a18cd1", "#fbc2eb"]),
    ("Mint", ["#84fab0", "#8fd3f4"]), ("Dusk", ["#fccb90", "#d57eeb"]),
    ("Ocean", ["#4facfe", "#00f2fe"]), ("Lagoon", ["#43e97b", "#38f9d7"]),
    ("Coral", ["#fa709a", "#fee140"]), ("Indigo", ["#30cfd0", "#330867"]),
    ("Violet", ["#667eea", "#764ba2"]), ("Slate", ["#0f2027", "#2c5364"]),
    ("Light", ["#f2f2f7", "#e5e5ea"]), ("Graphite", ["#2c2c2e", "#1c1c1e"]),
]
ASPECTS = {"auto": None, "1:1": 1.0, "4:3": 4 / 3, "16:9": 16 / 9, "16:10": 1.6, "9:16": 9 / 16}

TWO_POINT = {"arrow", "line"}
BOXED = {"rect", "ellipse", "blur", "spotlight"}


def hex_rgb(text: str):
    text = text.lstrip("#")
    return tuple(int(text[i:i + 2], 16) / 255 for i in (0, 2, 4))


@dataclass
class Shape:
    kind: str
    color: tuple = PALETTE[0]
    size: str = "M"
    x0: float = 0
    y0: float = 0
    x1: float = 0
    y1: float = 0
    points: list = field(default_factory=list)
    text: str = ""
    number: int = 1
    style: str = ""          # rect: stroke|fill · text: outline|background · blur: pixelate|blur

    @property
    def width(self):
        return SIZES.get(self.size, 5.0)

    def bbox(self):
        if self.kind in ("pen", "highlighter") and self.points:
            xs = [p[0] for p in self.points]
            ys = [p[1] for p in self.points]
            pad = self.width * (3 if self.kind == "highlighter" else 1)
            return (min(xs) - pad, min(ys) - pad, max(xs) - min(xs) + 2 * pad,
                    max(ys) - min(ys) + 2 * pad)
        if self.kind == "counter":
            r = COUNTER_SIZES[self.size] / 2
            return (self.x0 - r, self.y0 - r, 2 * r, 2 * r)
        if self.kind == "text":
            w, h = self.text_extent()
            pad = 6 if self.style == "background" else 0
            return (self.x0 - pad, self.y0 - pad, w + 2 * pad, h + 2 * pad)
        return (min(self.x0, self.x1), min(self.y0, self.y1), abs(self.x1 - self.x0),
                abs(self.y1 - self.y0))

    def normalize(self):
        if self.kind in BOXED:
            x, y, w, h = self.bbox()
            self.x0, self.y0, self.x1, self.y1 = x, y, x + w, y + h

    def is_empty(self):
        if self.kind in TWO_POINT:
            return math.hypot(self.x1 - self.x0, self.y1 - self.y0) < 4
        if self.kind in BOXED:
            return abs(self.x1 - self.x0) < 3 or abs(self.y1 - self.y0) < 3
        if self.kind in ("pen", "highlighter"):
            return len(self.points) < 2
        if self.kind == "text":
            return not self.text.strip()
        return False

    # ------------------------------------------------------------------ editing
    def move(self, dx, dy):
        self.x0 += dx
        self.y0 += dy
        self.x1 += dx
        self.y1 += dy
        self.points = [(x + dx, y + dy) for x, y in self.points]

    def handles(self):
        if self.kind in TWO_POINT:
            return [("p0", self.x0, self.y0), ("p1", self.x1, self.y1)]
        if self.kind in BOXED:
            x, y, w, h = self.bbox()
            return [("nw", x, y), ("n", x + w / 2, y), ("ne", x + w, y), ("e", x + w, y + h / 2),
                    ("se", x + w, y + h), ("s", x + w / 2, y + h), ("sw", x, y + h),
                    ("w", x, y + h / 2)]
        return []

    def drag_handle(self, name, x, y):
        if name == "p0":
            self.x0, self.y0 = x, y
        elif name == "p1":
            self.x1, self.y1 = x, y
        else:
            if "w" in name:
                self.x0 = x
            if "e" in name:
                self.x1 = x
            if "n" in name:
                self.y0 = y
            if "s" in name:
                self.y1 = y

    def hit(self, x, y, tol=6.0):
        if self.kind in TWO_POINT:
            return _seg_dist(x, y, self.x0, self.y0, self.x1, self.y1) <= max(tol, self.width * 1.5)
        if self.kind in ("pen", "highlighter"):
            reach = self.width * (1.8 if self.kind == "highlighter" else 0.5) + tol
            return any(_seg_dist(x, y, *a, *b) <= reach
                       for a, b in zip(self.points, self.points[1:]))
        bx, by, bw, bh = self.bbox()
        inside = bx - tol <= x <= bx + bw + tol and by - tol <= y <= by + bh + tol
        if not inside:
            return False
        if self.kind == "rect" and self.style != "fill":
            inner = (bx + tol + self.width <= x <= bx + bw - tol - self.width
                     and by + tol + self.width <= y <= by + bh - tol - self.width)
            return not inner
        if self.kind == "ellipse":
            cx, cy, rx, ry = bx + bw / 2, by + bh / 2, max(bw / 2, 1), max(bh / 2, 1)
            d = math.hypot((x - cx) / rx, (y - cy) / ry)
            return abs(d - 1) * min(rx, ry) <= tol + self.width
        return True

    # ------------------------------------------------------------------ text
    def _layout(self, cr):
        from gi.repository import PangoCairo
        layout = PangoCairo.create_layout(cr)
        layout.set_font_description(font(TEXT_SIZES.get(self.size, 26), "Bold"))
        layout.set_text(self.text or " ", -1)
        return layout

    def text_extent(self):
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1, 1)
        return self._layout(cairo.Context(surf)).get_pixel_size()

    # ------------------------------------------------------------------ drawing
    def draw(self, cr, doc: "Document"):
        r, g, b = self.color[:3]
        w = self.width
        cr.save()
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        k = self.kind
        if k == "arrow":
            _arrow(cr, self.x0, self.y0, self.x1, self.y1, w, (r, g, b))
        elif k == "line":
            _with_shadow(cr, lambda: (cr.move_to(self.x0, self.y0), cr.line_to(self.x1, self.y1)),
                         w, (r, g, b))
        elif k == "rect":
            x, y, bw, bh = self.bbox()
            radius = min(6.0, bw / 2, bh / 2)
            if self.style == "fill":
                cr.set_source_rgba(0, 0, 0, 0.18)
                rounded_rect(cr, x, y + 1.5, bw, bh, radius)
                cr.fill()
                cr.set_source_rgb(r, g, b)
                rounded_rect(cr, x, y, bw, bh, radius)
                cr.fill()
            else:
                _with_shadow(cr, lambda: rounded_rect(cr, x, y, bw, bh, radius + w / 2), w,
                             (r, g, b))
        elif k == "ellipse":
            x, y, bw, bh = self.bbox()

            def path():
                cr.save()
                cr.translate(x + bw / 2, y + bh / 2)
                cr.scale(max(bw / 2, 0.5), max(bh / 2, 0.5))
                cr.new_sub_path()
                cr.arc(0, 0, 1, 0, 2 * math.pi)
                cr.restore()
            _with_shadow(cr, path, w, (r, g, b))
        elif k in ("pen", "highlighter") and len(self.points) > 1:
            if k == "highlighter":
                cr.set_line_cap(cairo.LINE_CAP_SQUARE)
                cr.set_line_width(w * 3.4)
                cr.set_source_rgba(r, g, b, 0.42)
                _smooth_path(cr, self.points)
                cr.stroke()
            else:
                _with_shadow(cr, lambda: _smooth_path(cr, self.points), w, (r, g, b))
        elif k == "text":
            self._draw_text(cr, (r, g, b))
        elif k == "counter":
            d = COUNTER_SIZES.get(self.size, 32)
            soft_shadow(cr, self.x0 - d / 2, self.y0 - d / 2, d, d, d / 2, blur=4, alpha=0.4,
                        dy=1.5)
            cr.arc(self.x0, self.y0, d / 2, 0, 2 * math.pi)
            cr.set_source_rgb(r, g, b)
            cr.fill_preserve()
            cr.set_source_rgba(1, 1, 1, 0.9)
            cr.set_line_width(max(1.5, d / 16))
            cr.stroke()
            from gi.repository import PangoCairo
            layout = PangoCairo.create_layout(cr)
            layout.set_font_description(font(int(d * 0.55), "Bold"))
            layout.set_text(str(self.number), -1)
            tw, th = layout.get_pixel_size()
            light = (r * 0.299 + g * 0.587 + b * 0.114) > 0.7
            cr.set_source_rgb(*((0.1, 0.1, 0.1) if light else (1, 1, 1)))
            cr.move_to(self.x0 - tw / 2, self.y0 - th / 2)
            PangoCairo.show_layout(cr, layout)
        elif k == "blur":
            x, y, bw, bh = self.bbox()
            doc.draw_blur(cr, x, y, bw, bh, self.style or "pixelate")
        cr.restore()

    def _draw_text(self, cr, rgb):
        from gi.repository import PangoCairo
        layout = self._layout(cr)
        tw, th = layout.get_pixel_size()
        if self.style == "background":
            pad = 6
            rounded_rect(cr, self.x0 - pad, self.y0 - pad, tw + 2 * pad, th + 2 * pad, 7)
            cr.set_source_rgb(*rgb)
            cr.fill()
            light = rgb[0] * 0.299 + rgb[1] * 0.587 + rgb[2] * 0.114 > 0.7
            cr.set_source_rgb(*((0.08, 0.08, 0.08) if light else (1, 1, 1)))
            cr.move_to(self.x0, self.y0)
            PangoCairo.show_layout(cr, layout)
            return
        # Outlined text: a contrasting halo keeps it readable on any background.
        light = rgb[0] * 0.299 + rgb[1] * 0.587 + rgb[2] * 0.114 > 0.6
        cr.move_to(self.x0, self.y0)
        PangoCairo.layout_path(cr, layout)
        cr.set_source_rgba(*((0, 0, 0, 0.75) if light else (1, 1, 1, 0.95)))
        cr.set_line_width(max(3.0, TEXT_SIZES.get(self.size, 26) / 7))
        cr.stroke()
        cr.move_to(self.x0, self.y0)
        cr.set_source_rgb(*rgb)
        PangoCairo.show_layout(cr, layout)


def _seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    if dx == dy == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _smooth_path(cr, pts):
    cr.move_to(*pts[0])
    if len(pts) == 2:
        cr.line_to(*pts[1])
        return
    for i in range(1, len(pts) - 1):
        mx, my = (pts[i][0] + pts[i + 1][0]) / 2, (pts[i][1] + pts[i + 1][1]) / 2
        cr.curve_to(pts[i][0], pts[i][1], pts[i][0], pts[i][1], mx, my)
    cr.line_to(*pts[-1])


def _with_shadow(cr, path, width, rgb):
    cr.save()
    cr.translate(0, 1.5)
    path()
    cr.set_source_rgba(0, 0, 0, 0.22)
    cr.set_line_width(width + 1.5)
    cr.stroke()
    cr.restore()
    path()
    cr.set_source_rgb(*rgb)
    cr.set_line_width(width)
    cr.stroke()


def _arrow(cr, x0, y0, x1, y1, width, rgb):
    """A tapered arrow with a broad head, in the style of modern annotation tools."""
    length = math.hypot(x1 - x0, y1 - y0)
    if length < 1:
        return
    ux, uy = (x1 - x0) / length, (y1 - y0) / length
    nx, ny = -uy, ux
    head_len = min(max(width * 4.2, 16), length * 0.6)
    head_w = max(width * 3.6, 14)
    shaft_end = width * 0.95
    tail = width * 0.28
    bx, by = x1 - ux * head_len * 0.78, y1 - uy * head_len * 0.78
    wx, wy = x1 - ux * head_len, y1 - uy * head_len
    pts = [
        (x0 + nx * tail, y0 + ny * tail),
        (bx + nx * shaft_end / 2, by + ny * shaft_end / 2),
        (wx + nx * head_w / 2, wy + ny * head_w / 2),
        (x1, y1),
        (wx - nx * head_w / 2, wy - ny * head_w / 2),
        (bx - nx * shaft_end / 2, by - ny * shaft_end / 2),
        (x0 - nx * tail, y0 - ny * tail),
    ]

    def path():
        cr.move_to(*pts[0])
        for p in pts[1:]:
            cr.line_to(*p)
        cr.close_path()
    cr.save()
    cr.translate(0, 1.5)
    path()
    cr.set_source_rgba(0, 0, 0, 0.25)
    cr.set_line_width(2.5)
    cr.fill_preserve()
    cr.stroke()
    cr.restore()
    path()
    cr.set_source_rgb(*rgb)
    cr.set_line_width(max(1.0, width * 0.35))
    cr.fill_preserve()
    cr.stroke()


# --------------------------------------------------------------------------- document

@dataclass
class Background:
    enabled: bool = False
    preset: int = 8
    padding: int = 64
    radius: int = 12
    shadow: bool = True
    aspect: str = "auto"


class Document:
    def __init__(self, base: cairo.ImageSurface):
        self.base = base
        self.W, self.H = base.get_width(), base.get_height()
        self.shapes: list[Shape] = []
        self.crop: tuple | None = None
        self.bg = Background()
        self._blur_cache = {}
        self.fast_base = None   # optional on-screen copy of `base` for faster drawing

    # -- state for undo
    def snapshot(self):
        return (copy.deepcopy(self.shapes), self.crop, copy.deepcopy(self.bg))

    def restore(self, snap):
        self.shapes, self.crop, bg = copy.deepcopy(snap[0]), snap[1], copy.deepcopy(snap[2])
        self.bg = bg

    def next_number(self):
        nums = [s.number for s in self.shapes if s.kind == "counter"]
        return max(nums) + 1 if nums else 1

    def crop_rect(self):
        return self.crop or (0, 0, self.W, self.H)

    def layout(self, with_bg=True):
        """(canvas_w, canvas_h, image_x, image_y) for the current crop and background."""
        cx, cy, cw, ch = self.crop_rect()
        if not (with_bg and self.bg.enabled):
            return cw, ch, 0.0, 0.0
        pad = self.bg.padding * max(1.0, max(cw, ch) / 1600)
        W, H = cw + 2 * pad, ch + 2 * pad
        ratio = ASPECTS.get(self.bg.aspect)
        if ratio:
            if W / H < ratio:
                W = H * ratio
            else:
                H = W / ratio
        return W, H, (W - cw) / 2, (H - ch) / 2

    # -- rendering
    def draw_blur(self, cr, x, y, w, h, style):
        if w < 1 or h < 1:
            return
        block = max(6, int(min(max(w, h) / 18, 18))) if style == "pixelate" else 10
        key = (round(x), round(y), round(w), round(h), style)
        small = self._blur_cache.get(key)
        if small is None:
            sw, sh = max(1, math.ceil(w / block)), max(1, math.ceil(h / block))
            small = cairo.ImageSurface(cairo.FORMAT_ARGB32, sw, sh)
            c2 = cairo.Context(small)
            c2.scale(sw / w, sh / h)
            c2.set_source_surface(self.base, -x, -y)
            c2.get_source().set_filter(cairo.FILTER_GOOD)
            c2.get_source().set_extend(cairo.EXTEND_PAD)
            c2.paint()
            if len(self._blur_cache) > 64:
                self._blur_cache.clear()
            self._blur_cache[key] = small
        cr.save()
        cr.rectangle(x, y, w, h)
        cr.clip()
        cr.translate(x, y)
        cr.scale(w / small.get_width(), h / small.get_height())
        cr.set_source_surface(small, 0, 0)
        pattern = cr.get_source()
        pattern.set_filter(cairo.FILTER_NEAREST if style == "pixelate" else cairo.FILTER_BILINEAR)
        pattern.set_extend(cairo.EXTEND_PAD)
        cr.paint()
        cr.restore()

    def draw_content(self, cr, skip=None, crop_preview=False):
        """Image plus annotations, in image coordinates."""
        cr.set_source_surface(self.fast_base or self.base, 0, 0)
        cr.paint()
        spot_done = False
        for shape in self.shapes:
            if shape is skip:
                continue
            if shape.kind == "spotlight":
                if not spot_done:
                    self._draw_spotlights(cr, skip)
                    spot_done = True
                continue
            shape.draw(cr, self)

    def _draw_spotlights(self, cr, skip):
        cr.save()
        cr.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
        cr.rectangle(-10, -10, self.W + 20, self.H + 20)
        for s in self.shapes:
            if s.kind == "spotlight" and s is not skip:
                x, y, w, h = s.bbox()
                rounded_rect(cr, x, y, w, h, min(10, w / 2, h / 2))
        cr.set_source_rgba(0, 0, 0, 0.55)
        cr.fill()
        cr.restore()

    def render(self, cr, with_bg=True, skip=None):
        """Draw the finished picture at (0, 0) in canvas coordinates."""
        W, H, ox, oy = self.layout(with_bg)
        cx, cy, cw, ch = self.crop_rect()
        if with_bg and self.bg.enabled:
            self._draw_background(cr, W, H)
            radius = self.bg.radius * max(1.0, max(cw, ch) / 1600)
            if self.bg.shadow:
                soft_shadow(cr, ox, oy, cw, ch, radius, blur=max(18, min(cw, ch) * 0.04),
                            alpha=0.45, dy=max(6, min(cw, ch) * 0.012))
            cr.save()
            rounded_rect(cr, ox, oy, cw, ch, radius)
            cr.clip()
        else:
            cr.save()
            cr.rectangle(ox, oy, cw, ch)
            cr.clip()
        cr.translate(ox - cx, oy - cy)
        self.draw_content(cr, skip)
        cr.restore()

    def _draw_background(self, cr, W, H):
        _name, stops = GRADIENTS[self.bg.preset % len(GRADIENTS)]
        grad = cairo.LinearGradient(0, 0, W, H)
        for i, stop in enumerate(stops):
            grad.add_color_stop_rgb(i / max(1, len(stops) - 1), *hex_rgb(stop))
        cr.rectangle(0, 0, W, H)
        cr.set_source(grad)
        cr.fill()

    def export(self) -> cairo.ImageSurface:
        W, H, _ox, _oy = self.layout()
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, max(1, round(W)), max(1, round(H)))
        cr = cairo.Context(surf)
        fast, self.fast_base = self.fast_base, None
        try:
            self.render(cr)
        finally:
            self.fast_base = fast
        surf.flush()
        return surf
