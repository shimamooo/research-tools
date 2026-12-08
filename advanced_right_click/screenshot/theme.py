"""macOS-inspired look: palette, CSS for GTK 3 widgets, and cairo drawing helpers."""

from __future__ import annotations

import math

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

FONT = '"Inter", "SF Pro Text", "Ubuntu Sans", "Cantarell", sans-serif'

DARK = {
    "dark": True,
    "window": "#1e1e1e", "titlebar": "#2b2b2d", "content": "#1e1e1e",
    "group": "rgba(255,255,255,0.045)", "group_border": "rgba(255,255,255,0.075)",
    "label": "rgba(255,255,255,0.88)", "secondary": "rgba(235,235,245,0.55)",
    "tertiary": "rgba(235,235,245,0.30)",
    "control": "rgba(255,255,255,0.11)", "control_hover": "rgba(255,255,255,0.17)",
    "control_active": "rgba(255,255,255,0.24)", "control_border": "rgba(255,255,255,0.0)",
    "control_highlight": "rgba(255,255,255,0.10)",
    "separator": "rgba(255,255,255,0.09)", "accent": "#0a84ff", "accent_hover": "#3395ff",
    "canvas": "#161616", "menu": "rgba(38,38,40,0.97)", "inspector": "#262628",
}
LIGHT = {
    "dark": False,
    "window": "#ececec", "titlebar": "#e8e8e8", "content": "#f5f5f5",
    "group": "#ffffff", "group_border": "rgba(0,0,0,0.07)",
    "label": "rgba(0,0,0,0.85)", "secondary": "rgba(60,60,67,0.60)",
    "tertiary": "rgba(60,60,67,0.30)",
    "control": "#ffffff", "control_hover": "#f7f7f7", "control_active": "#e5e5e5",
    "control_border": "rgba(0,0,0,0.13)", "control_highlight": "rgba(255,255,255,0)",
    "separator": "rgba(0,0,0,0.09)", "accent": "#007aff", "accent_hover": "#1a87ff",
    "canvas": "#d9d9d9", "menu": "rgba(246,246,246,0.98)", "inspector": "#f0f0f0",
}

# Heads-up panels (capture toolbar, thumbnails, shelf) are always dark like macOS HUDs.
HUD_BG = (0.12, 0.12, 0.13, 0.86)
HUD_BORDER = (1, 1, 1, 0.13)
HUD_TEXT = (1, 1, 1, 0.92)
HUD_SECONDARY = (1, 1, 1, 0.55)
ACCENT = (0.04, 0.52, 1.0, 1.0)
RADIUS = 10          # window corner radius

_palette = None


def is_dark() -> bool:
    try:
        settings = Gio.Settings.new("org.gnome.desktop.interface")
        if settings.get_string("color-scheme") == "prefer-dark":
            return True
        return "dark" in settings.get_string("gtk-theme").lower()
    except GLib.Error:
        return False


def palette() -> dict:
    global _palette
    if _palette is None:
        _palette = DARK if is_dark() else LIGHT
    return _palette


def css() -> str:
    p = palette()
    on_accent = "#ffffff"
    shadow = ("0 0.5px 0 rgba(255,255,255,0.08) inset" if p["dark"]
              else "0 0.5px 1.5px rgba(0,0,0,0.18)")
    return f"""
* {{ font-family: {FONT}; font-size: 13px; -gtk-outline-radius: 6px; }}
window.mac, dialog.mac {{ background-color: {p['content']}; color: {p['label']}; }}
window.mac .content {{ color: {p['label']}; }}
window.mac.solid {{ background-color: {p['window']}; }}

/* Window chrome: rounded corners all round, soft macOS-like shadow and hairline edge */
/* ">" everywhere: menus attached to a window are its CSS children and must not match. */
window.mac.csd {{ border-radius: 0 0 {RADIUS}px {RADIUS}px; }}
window.mac.csd > decoration, dialog.mac.csd > decoration {{ border-radius: {RADIUS}px; margin: 4px;
    box-shadow: 0 8px 22px rgba(0,0,0,{0.50 if p['dark'] else 0.26}),
                0 0 0 1px rgba(0,0,0,{0.75 if p['dark'] else 0.18}); }}
window.mac.csd > decoration:backdrop, dialog.mac.csd > decoration:backdrop {{
    box-shadow: 0 4px 14px rgba(0,0,0,{0.36 if p['dark'] else 0.18}),
                0 0 0 1px rgba(0,0,0,{0.65 if p['dark'] else 0.15}); }}
window.mac.csd.maximized, window.mac.csd.tiled, window.mac.csd.tiled-left,
window.mac.csd.tiled-right, window.mac.csd.fullscreen,
window.mac.csd.maximized > decoration, window.mac.csd.tiled > decoration,
window.mac.csd.tiled-left > decoration, window.mac.csd.tiled-right > decoration {{
    border-radius: 0; }}
window.mac > .titlebar {{ background-color: {p['titlebar']}; background-image: none;
    border-radius: {RADIUS}px {RADIUS}px 0 0; border: none;
    border-bottom: 1px solid {p['separator']};
    box-shadow: inset 0 1px rgba(255,255,255,{0.07 if p['dark'] else 0.6}); padding: 0;
    min-height: 0; }}
window.mac.maximized > .titlebar, window.mac.tiled > .titlebar,
window.mac.tiled-left > .titlebar, window.mac.tiled-right > .titlebar {{ border-radius: 0; }}
window.mac > .titlebar .titlebar-mac {{ background-color: transparent; border-bottom: none; }}
/* alerts have no title bar: the content is rounded on all four corners */
dialog.mac.alert.csd {{ border-radius: {RADIUS}px; }}


.titlebar-mac {{ background-color: {p['titlebar']}; border-bottom: 1px solid {p['separator']};
    min-height: 38px; padding: 0 10px; }}
.titlebar-mac.tall {{ min-height: 32px; padding: 10px 12px; }}
/* second toolbar row: 6px above and below 28px-high controls */
.inspector {{ background-color: {p['inspector']}; border-bottom: 1px solid {p['separator']};
    min-height: 28px; padding: 6px 12px; }}
.inspector .segmented button.tool {{ min-height: 20px; padding: 2px 6px; }}
.inspector button.tool.swatch {{ min-height: 0; min-width: 0; padding: 2px; }}
.side-panel {{ background-color: {p['inspector']}; border-left: 1px solid {p['separator']};
    border-bottom-right-radius: {RADIUS}px; }}
window.mac.maximized .side-panel, window.mac.tiled .side-panel {{ border-bottom-right-radius: 0; }}
.title {{ font-weight: 600; color: {p['label']}; }}
.secondary, .dim-label {{ color: {p['secondary']}; }}
.caption {{ font-size: 11px; color: {p['secondary']}; }}
.heading {{ font-weight: 600; font-size: 13px; }}
.big-title {{ font-weight: 700; font-size: 20px; }}
separator {{ background-color: {p['separator']}; min-width: 1px; min-height: 1px; }}

button.mac {{ background-image: none; background-color: {p['control']}; color: {p['label']};
    border: 1px solid {p['control_border']}; border-radius: 6px; padding: 2px 12px;
    min-height: 22px; box-shadow: {shadow}; text-shadow: none; -gtk-icon-shadow: none; }}
button.mac:hover {{ background-color: {p['control_hover']}; }}
button.mac:active, button.mac:checked {{ background-color: {p['control_active']}; }}
button.mac.primary {{ background-color: {p['accent']}; color: {on_accent}; border-color: transparent;
    box-shadow: 0 0.5px 1px rgba(0,0,0,0.25); }}
button.mac.primary:hover {{ background-color: {p['accent_hover']}; }}
button.mac.destructive {{ color: #ff453a; }}
button.mac:disabled {{ opacity: 0.45; }}

button.tool {{ background-image: none; background-color: transparent; border: none;
    border-radius: 6px; padding: 3px 5px; min-height: 24px; min-width: 26px; box-shadow: none;
    color: {p['label']}; }}
button.tool:hover {{ background-color: {p['control']}; }}
button.tool:checked {{ background-color: {p['control_active']}; color: {p['accent']}; }}
button.tool:disabled {{ opacity: 0.35; }}
.segmented {{ background-color: {'rgba(255,255,255,0.07)' if p['dark'] else 'rgba(0,0,0,0.065)'};
    border-radius: 8px; padding: 2px; border: none; }}
.segmented button.tool {{ border-radius: 6px; min-height: 24px; padding: 2px 6px; }}
.segmented button.tool:hover {{ background-color: {'rgba(255,255,255,0.07)' if p['dark'] else 'rgba(0,0,0,0.05)'}; }}
.segmented button.tool:checked {{ background-color: {'rgba(255,255,255,0.20)' if p['dark'] else '#ffffff'};
    color: {p['label']};
    box-shadow: 0 0.5px 1.5px rgba(0,0,0,{0.45 if p['dark'] else 0.22}){'' if p['dark'] else ', 0 0 0 0.5px rgba(0,0,0,0.06)'}; }}
.segmented.tools button.tool:checked {{ color: {p['accent']}; }}
.segmented button.tool label {{ font-size: 12px; font-weight: 500; padding: 0 3px; }}
.zoom-label {{ font-size: 12px; font-weight: 500; min-width: 44px; }}

entry {{ background-image: none; background-color: {'rgba(255,255,255,0.06)' if p['dark'] else '#ffffff'};
    color: {p['label']}; border: 1px solid {p['group_border'] if p['dark'] else 'rgba(0,0,0,0.15)'};
    border-radius: 6px; padding: 3px 8px; min-height: 22px; box-shadow: none; }}
entry:focus {{ border-color: {p['accent']}; box-shadow: 0 0 0 3px alpha({p['accent']}, 0.35); }}

switch {{ background-image: none; background-color: {'rgba(255,255,255,0.16)' if p['dark'] else 'rgba(0,0,0,0.09)'};
    border: none; border-radius: 12px; min-width: 40px; min-height: 22px; box-shadow: none;
    font-size: 0; color: transparent; }}
switch:checked {{ background-color: {p['accent']}; }}
switch slider {{ background-image: none; background-color: #ffffff; border: none; border-radius: 11px;
    min-width: 20px; min-height: 20px; margin: 1px; box-shadow: 0 1px 2.5px rgba(0,0,0,0.35); }}

checkbutton check {{ background-image: none; border-radius: 4px; min-width: 14px; min-height: 14px;
    background-color: {'rgba(255,255,255,0.14)' if p['dark'] else '#ffffff'};
    border: 1px solid {p['control_border'] if not p['dark'] else 'rgba(255,255,255,0.12)'}; }}
checkbutton check:checked {{ background-color: {p['accent']}; border-color: {p['accent']};
    color: #ffffff; -gtk-icon-source: -gtk-icontheme("object-select-symbolic"); }}
checkbutton {{ color: {p['label']}; }}
radiobutton radio {{ border-radius: 8px; min-width: 14px; min-height: 14px;
    background-image: none; background-color: {'rgba(255,255,255,0.14)' if p['dark'] else '#ffffff'};
    border: 1px solid {p['control_border'] if not p['dark'] else 'rgba(255,255,255,0.12)'}; }}
radiobutton radio:checked {{ background-color: {p['accent']}; border-color: {p['accent']}; color: #fff; }}

combobox button, button.popup {{ background-image: none; background-color: {p['control']};
    color: {p['label']}; border: 1px solid {p['control_border']}; border-radius: 6px;
    padding: 1px 8px; min-height: 22px; box-shadow: {shadow}; }}
combobox button:hover {{ background-color: {p['control_hover']}; }}

scale trough {{ background-color: {p['control']}; border: none; border-radius: 2px; min-height: 4px; }}
scale highlight {{ background-image: none; background-color: {p['accent']}; border: none; border-radius: 2px; }}
scale slider {{ background-image: none; background-color: #ffffff; border: none; border-radius: 10px;
    min-width: 18px; min-height: 18px; margin: -8px; box-shadow: 0 0.5px 2px rgba(0,0,0,0.4); }}
scale value {{ color: {p['secondary']}; font-size: 11px; }}

.group {{ background-color: {p['group']}; border: 1px solid {p['group_border']}; border-radius: 10px; }}
.group > row, .group .row {{ padding: 9px 14px; min-height: 26px; }}
.group-title {{ font-weight: 600; color: {p['label']}; margin: 14px 4px 6px 4px; }}
list, list row {{ background-color: transparent; }}
list row:hover {{ background-color: transparent; }}

.tab {{ background-image: none; background-color: transparent; border: none; border-radius: 7px;
    padding: 4px 10px; color: {p['secondary']}; box-shadow: none; }}
.tab:hover {{ background-color: {p['control']}; }}
.tab:checked {{ background-color: {p['control_active']}; color: {p['accent']}; }}
.tab:checked label {{ color: {p['label']}; }}
.tab label {{ font-size: 11px; }}

.keycap {{ background-color: {p['control']}; border: 1px solid {p['control_border']};
    border-radius: 5px; padding: 1px 7px; min-height: 22px; font-weight: 500; box-shadow: {shadow}; }}
.keycap.recording {{ background-color: alpha({p['accent']}, 0.25); color: {p['accent']}; }}

menu, .menu, .context-menu {{ background-color: {p['menu']}; border-radius: 8px; padding: 5px;
    border: 1px solid {'rgba(255,255,255,0.13)' if p['dark'] else 'rgba(0,0,0,0.12)'}; }}
menuitem {{ border-radius: 5px; padding: 3px 12px; min-height: 18px; color: {p['label']}; }}
menuitem:disabled label {{ color: {p['tertiary']}; }}
popover {{ background-color: {p['menu']}; border-radius: 10px; padding: 8px;
    border: 1px solid {'rgba(255,255,255,0.13)' if p['dark'] else 'rgba(0,0,0,0.12)'};
    box-shadow: 0 1px 4px rgba(0,0,0,0.3); }}
/* macOS-style alert */
.alert-title {{ font-weight: 700; font-size: 13px; }}
.alert-text {{ font-size: 11px; color: {p['label']}; }}
.alert button.mac {{ min-height: 26px; }}
menuitem:hover {{ background-color: {p['accent']}; color: #ffffff; }}
menuitem:hover label, menuitem:hover accelerator {{ color: #ffffff; }}
menu separator {{ margin: 4px 8px; }}
tooltip {{ background-color: {p['menu']}; border-radius: 6px; border: 1px solid {p['separator']};
    padding: 3px 8px; }}
tooltip label {{ color: {p['label']}; font-size: 12px; }}

/* Heads-up surfaces (always dark) */
.hud, .hud label {{ color: rgba(255,255,255,0.92); }}
.hud .caption {{ color: rgba(255,255,255,0.55); }}
.hud button.hud-button {{ background-image: none; background-color: rgba(255,255,255,0.12);
    color: #ffffff; border: none; border-radius: 6px; padding: 2px 10px; min-height: 24px;
    box-shadow: none; text-shadow: none; }}
.hud button.hud-button:hover {{ background-color: rgba(255,255,255,0.2); }}
.hud button.hud-button.primary {{ background-color: {ACCENT_HEX}; }}
.hud button.tool {{ color: rgba(255,255,255,0.9); }}
.hud button.tool:hover {{ background-color: rgba(255,255,255,0.12); }}
.hud button.tool:checked {{ background-color: rgba(255,255,255,0.2); color: #ffffff; }}
.hud separator {{ background-color: rgba(255,255,255,0.14); }}

scrollbar {{ background-color: transparent; border: none; }}
scrollbar slider {{ background-color: {'rgba(255,255,255,0.3)' if p['dark'] else 'rgba(0,0,0,0.3)'};
    border-radius: 6px; min-width: 6px; min-height: 6px; border: 2px solid transparent; }}
"""


ACCENT_HEX = "#0a84ff"
_installed = False


def install() -> None:
    """Apply the look to this process (Adwaita as a neutral base + our CSS on top)."""
    global _installed
    if _installed:
        return
    _installed = True
    settings = Gtk.Settings.get_default()
    if settings is not None:
        settings.props.gtk_theme_name = "Adwaita"
        settings.props.gtk_application_prefer_dark_theme = palette()["dark"]
        settings.props.gtk_decoration_layout = "close,minimize,maximize:"
    provider = Gtk.CssProvider()
    provider.load_from_data(css().encode())
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider,
                                             Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)


def make_transparent(window: Gtk.Window) -> None:
    screen = window.get_screen()
    visual = screen.get_rgba_visual()
    if visual is not None and screen.is_composited():
        window.set_visual(visual)
    window.set_app_paintable(True)


# --------------------------------------------------------------------------- cairo helpers

def parse_color(text: str):
    rgba = Gdk.RGBA()
    rgba.parse(text)
    return (rgba.red, rgba.green, rgba.blue, rgba.alpha)


def rounded_rect(cr, x, y, w, h, r):
    r = max(0.0, min(r, w / 2, h / 2))
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


def soft_shadow(cr, x, y, w, h, r, blur=18.0, alpha=0.35, dy=6.0):
    """Approximate a Gaussian drop shadow with stacked translucent rounded rectangles."""
    steps = max(4, int(blur / 1.5))
    cr.save()
    for i in range(steps):
        t = i / steps
        grow = blur * (1 - t)
        a = alpha * (t ** 1.6) * (2.2 / steps)
        cr.set_source_rgba(0, 0, 0, a)
        rounded_rect(cr, x - grow, y - grow + dy, w + 2 * grow, h + 2 * grow, r + grow)
        cr.fill()
    cr.restore()


def hud_panel(cr, x, y, w, h, r=12, shadow=True, bg=HUD_BG):
    if shadow:
        soft_shadow(cr, x, y, w, h, r, blur=16, alpha=0.45, dy=4)
    rounded_rect(cr, x, y, w, h, r)
    cr.set_source_rgba(*bg)
    cr.fill_preserve()
    cr.set_line_width(1)
    cr.set_source_rgba(*HUD_BORDER)
    cr.stroke()


def font(size, weight="Regular"):
    """A Pango font at an exact pixel size (Inter if installed)."""
    from gi.repository import Pango
    return Pango.FontDescription.from_string(f"Inter, Ubuntu Sans, Cantarell {weight} {size}px")


def pill(cr, x, y, text, size=12, bg=(0, 0, 0, 0.72), fg=(1, 1, 1, 0.95), pad=(8, 4),
         align="left", weight="Medium"):
    """Draw a rounded text label; returns its (w, h)."""
    from gi.repository import PangoCairo
    layout = PangoCairo.create_layout(cr)
    layout.set_font_description(font(size, weight))
    layout.set_text(text, -1)
    tw, th = layout.get_pixel_size()
    w, h = tw + 2 * pad[0], th + 2 * pad[1]
    if align == "center":
        x -= w / 2
    elif align == "right":
        x -= w
    rounded_rect(cr, x, y, w, h, h / 2 if h < 30 else 8)
    cr.set_source_rgba(*bg)
    cr.fill()
    cr.move_to(x + pad[0], y + pad[1])
    cr.set_source_rgba(*fg)
    PangoCairo.show_layout(cr, layout)
    return w, h


def text_size(cr, text, size=12, weight="Medium"):
    from gi.repository import PangoCairo
    layout = PangoCairo.create_layout(cr)
    layout.set_font_description(font(size, weight))
    layout.set_text(text, -1)
    return layout.get_pixel_size()


def draw_text(cr, x, y, text, size=12, color=(1, 1, 1, 1), weight="Regular", width=None,
              align="left", ellipsize=True):
    from gi.repository import Pango, PangoCairo
    layout = PangoCairo.create_layout(cr)
    layout.set_font_description(font(size, weight))
    layout.set_text(text, -1)
    if width:
        layout.set_width(int(width * Pango.SCALE))
        if ellipsize:
            layout.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        layout.set_alignment({"left": Pango.Alignment.LEFT, "center": Pango.Alignment.CENTER,
                              "right": Pango.Alignment.RIGHT}[align])
    cr.move_to(x, y)
    cr.set_source_rgba(*color)
    PangoCairo.show_layout(cr, layout)
    return layout.get_pixel_size()


def checkerboard(cr, x, y, w, h, size=8, dark=True):
    a, b = ((0.20, 0.20, 0.21), (0.26, 0.26, 0.27)) if dark else ((0.93, 0.93, 0.93), (1, 1, 1))
    cr.save()
    cr.rectangle(x, y, w, h)
    cr.clip()
    cr.set_source_rgb(*a)
    cr.paint()
    cr.set_source_rgb(*b)
    for row in range(int(h // size) + 1):
        for col in range(int(w // size) + 1):
            if (row + col) % 2:
                cr.rectangle(x + col * size, y + row * size, size, size)
    cr.fill()
    cr.restore()


# --------------------------------------------------------------------------- traffic lights

class TrafficLights(Gtk.EventBox):
    """Close / minimize / zoom buttons drawn like macOS window controls."""

    COLORS = [((1.0, 0.373, 0.341), (0.88, 0.27, 0.24)),
              ((0.996, 0.737, 0.18), (0.87, 0.63, 0.14)),
              ((0.157, 0.784, 0.251), (0.10, 0.67, 0.16))]
    D, GAP = 12, 8

    def __init__(self, window: Gtk.Window, minimize=True, zoom=True):
        super().__init__()
        self.window = window
        self.enabled = [True, minimize, zoom]
        self.hover = False
        self.pressed = None
        self.set_visible_window(False)
        # The DrawingArea has a GdkWindow of its own: without this, clicks land on it and
        # pass straight up to the title bar (which moved the window) instead of to us.
        self.set_above_child(True)
        self.area = Gtk.DrawingArea()
        self.area.set_size_request(3 * self.D + 2 * self.GAP + 4, self.D + 4)
        self.area.connect("draw", self._draw)
        self.add(self.area)
        self.set_valign(Gtk.Align.CENTER)
        self.add_events(Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK
                        | Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK)
        self.connect("enter-notify-event", lambda *_: self._set_hover(True))
        self.connect("leave-notify-event", lambda *_: self._set_hover(False))
        self.connect("button-press-event", self._press)
        self.connect("button-release-event", self._release)
        window.connect("notify::is-active", lambda *_: self.area.queue_draw())

    def _set_hover(self, value):
        self.hover = value
        self.area.queue_draw()

    def _index_at(self, x):
        idx = int((x - 2) // (self.D + self.GAP))
        return idx if 0 <= idx < 3 else None

    def _press(self, _w, event):
        self.pressed = self._index_at(event.x)
        return True

    def _release(self, _w, event):
        idx = self._index_at(event.x)
        if idx is not None and idx == self.pressed and self.enabled[idx]:
            if idx == 0:
                self.window.close()
            elif idx == 1:
                self.window.iconify()
            elif self.window.is_maximized():
                self.window.unmaximize()
            else:
                self.window.maximize()
        self.pressed = None
        return True

    def _draw(self, _w, cr):
        active = self.window.is_active() or self.hover
        for i in range(3):
            cx = 2 + i * (self.D + self.GAP) + self.D / 2
            cy = 2 + self.D / 2
            cr.arc(cx, cy, self.D / 2, 0, 2 * math.pi)
            if active and self.enabled[i]:
                fill, edge = self.COLORS[i]
            else:
                g = 0.33 if palette()["dark"] else 0.82
                fill, edge = (g, g, g), (g - 0.05, g - 0.05, g - 0.05)
            cr.set_source_rgb(*fill)
            cr.fill_preserve()
            cr.set_source_rgba(*edge, 0.9)
            cr.set_line_width(0.6)
            cr.stroke()
            if self.hover and self.enabled[i]:
                glyph = [(0.3, 0.0, 0.0), (0.35, 0.2, 0.0), (0.0, 0.3, 0.0)][i]
                cr.set_source_rgba(*glyph, 0.75)
                cr.set_line_width(1.3)
                s = 3.0
                if i == 0:
                    cr.move_to(cx - s, cy - s); cr.line_to(cx + s, cy + s)
                    cr.move_to(cx + s, cy - s); cr.line_to(cx - s, cy + s)
                elif i == 1:
                    cr.move_to(cx - s - 0.5, cy); cr.line_to(cx + s + 0.5, cy)
                else:
                    cr.move_to(cx - s, cy); cr.line_to(cx + s, cy)
                    cr.move_to(cx, cy - s); cr.line_to(cx, cy + s)
                cr.stroke()
        return True


class WindowDragArea(Gtk.EventBox):
    """Drag it to move the window; double-click zooms (when the window can zoom).

    The move starts only once the pointer has really moved, as in GTK's own title bars: a
    plain click never hands the pointer to the window manager.
    """

    def __init__(self, window: Gtk.Window, zoom=True):
        super().__init__()
        self.window, self.zoom = window, zoom
        self._press_at = None
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
                        | Gdk.EventMask.BUTTON1_MOTION_MASK)
        self.connect("button-press-event", self._drag_press)
        self.connect("motion-notify-event", self._drag_motion)
        self.connect("button-release-event", self._drag_release)

    def _drag_press(self, _w, event):
        if event.button != 1:
            return False
        if event.type == Gdk.EventType._2BUTTON_PRESS:
            self._press_at = None
            if self.zoom:
                if self.window.is_maximized():
                    self.window.unmaximize()
                else:
                    self.window.maximize()
            return True
        if event.type == Gdk.EventType.BUTTON_PRESS:
            self._press_at = (event.x_root, event.y_root)
            return True
        return False

    def _drag_motion(self, _w, event):
        if self._press_at is None:
            return False
        x0, y0 = self._press_at
        if self.drag_check_threshold(int(x0), int(y0), int(event.x_root), int(event.y_root)):
            self._press_at = None
            self.window.begin_move_drag(1, int(x0), int(y0), event.time)
        return True

    def _drag_release(self, *_):
        self._press_at = None
        return False


class TitleBar(WindowDragArea):
    """A unified macOS-style title/tool bar."""

    def __init__(self, window: Gtk.Window, tall=False, minimize=True, zoom=True):
        super().__init__(window, zoom=zoom)
        self.box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.box.get_style_context().add_class("titlebar-mac")
        if tall:
            self.box.get_style_context().add_class("tall")
        self.lights = TrafficLights(window, minimize, zoom)
        self.box.pack_start(self.lights, False, False, 2)
        self.add(self.box)


# --------------------------------------------------------------------------- shared widgets

def menu(reserve_toggles=False) -> Gtk.Menu:
    """A context menu without the empty check-mark column GTK reserves by default."""
    m = Gtk.Menu()
    m.set_reserve_toggle_size(reserve_toggles)
    return m


def draw_app_icon(cr, x, y, size):
    """The app icon (a blue squircle with a capture frame), drawn with cairo."""
    import cairo
    from .icons import draw_icon
    inset = size * 0.04
    s = size - 2 * inset
    grad = cairo.LinearGradient(0, y + inset, 0, y + inset + s)
    grad.add_color_stop_rgb(0, 0.36, 0.55, 1.0)
    grad.add_color_stop_rgb(1, 0.27, 0.22, 0.86)
    soft_shadow(cr, x + inset, y + inset, s, s, s * 0.23, blur=size * 0.06, alpha=0.35,
                dy=size * 0.02)
    rounded_rect(cr, x + inset, y + inset, s, s, s * 0.23)
    cr.set_source(grad)
    cr.fill()
    draw_icon(cr, "area", x + size * 0.26, y + size * 0.26, size * 0.48, (1, 1, 1, 1), weight=1.3)


def alert(parent, title, text, buttons, icon_size=64):
    """A compact macOS-style alert: app icon, bold title, text and stacked full-width buttons.

    `buttons` is a list of (label, response, style) with style "primary", "destructive" or "".
    Returns the response of the clicked button (Gtk.ResponseType.CANCEL on Esc/close).
    """
    dialog = Gtk.Dialog(transient_for=parent, modal=True)
    dialog.get_style_context().add_class("mac")
    dialog.get_style_context().add_class("alert")
    titlebar = Gtk.Box()                      # no title bar, just the rounded window:
    titlebar.set_no_show_all(True)            # an invisible custom title bar keeps it CSD
    dialog.set_titlebar(titlebar)
    dialog.set_resizable(False)
    dialog.set_default_size(272, -1)
    area = dialog.get_content_area()
    area.set_spacing(0)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    box.set_margin_start(20)
    box.set_margin_end(20)
    box.set_margin_top(22)
    box.set_margin_bottom(18)
    art = Gtk.DrawingArea()
    art.set_size_request(icon_size, icon_size)
    art.set_halign(Gtk.Align.CENTER)
    art.connect("draw", lambda w, cr: draw_app_icon(cr, 0, 0, icon_size) or True)
    box.pack_start(art, False, False, 4)
    head = Gtk.Label(label=title)
    head.get_style_context().add_class("alert-title")
    head.set_line_wrap(True)
    head.set_justify(Gtk.Justification.CENTER)
    head.set_max_width_chars(30)
    box.pack_start(head, False, False, 4)
    if text:
        body = Gtk.Label(label=text)
        body.get_style_context().add_class("alert-text")
        body.set_line_wrap(True)
        body.set_justify(Gtk.Justification.CENTER)
        body.set_max_width_chars(36)
        box.pack_start(body, False, False, 0)
    stack = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    stack.set_margin_top(14)
    default = None
    for label, response, style in buttons:
        btn = Gtk.Button(label=label)
        btn.get_style_context().add_class("mac")
        if style:
            btn.get_style_context().add_class(style)
        btn.connect("clicked", lambda _b, r=response: dialog.response(r))
        stack.pack_start(btn, False, False, 0)
        if style == "primary":
            default = btn
    box.pack_start(stack, False, False, 0)
    area.pack_start(box, True, True, 0)
    action_box = dialog.get_action_area().get_parent()     # unused GTK button row
    action_box.hide()
    action_box.set_no_show_all(True)
    dialog.show_all()
    if default is not None:
        default.set_can_default(True)
        default.grab_default()
        default.grab_focus()
    response = dialog.run()
    dialog.destroy()
    if response in (Gtk.ResponseType.DELETE_EVENT, Gtk.ResponseType.NONE):
        response = Gtk.ResponseType.CANCEL
    return response
