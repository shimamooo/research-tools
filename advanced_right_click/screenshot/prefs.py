"""Settings window in the style of a macOS preferences window (toolbar tabs, grouped rows)."""

from __future__ import annotations

import os

from gi.repository import Gdk, Gtk, Pango

from .. import __version__
from . import APP_TITLE, hotkeys, theme
from . import settings as settings_mod
from .icons import Icon, icon_button
from .theme import TrafficLights

TABS = [("general", "gear", "General"), ("shortcuts", "keyboard", "Shortcuts"),
        ("quick", "sidebar", "Quick Access"), ("recent", "stack", "Recent"),
        ("about", "camera", "About")]
NO_MODIFIER_OK = {"Print", "Pause", "Scroll_Lock"} | {f"F{i}" for i in range(1, 36)}


class Header(theme.WindowDragArea):
    """Title bar with traffic lights, a centered title and a row of toolbar tabs."""

    def __init__(self, window):
        super().__init__(window, zoom=True)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        box.get_style_context().add_class("titlebar-mac")
        top = Gtk.Box()
        top.set_size_request(-1, 30)
        self.lights = TrafficLights(window, minimize=True, zoom=True)
        top.pack_start(self.lights, False, False, 0)
        self.title = Gtk.Label()
        self.title.get_style_context().add_class("title")
        top.set_center_widget(self.title)
        box.pack_start(top, False, False, 0)
        self.tabs = Gtk.Box(spacing=2)
        self.tabs.set_halign(Gtk.Align.CENTER)
        self.tabs.set_margin_bottom(6)
        box.pack_start(self.tabs, False, False, 0)
        self.add(box)


def _label(text, css=None, xalign=0.0, wrap=False):
    lab = Gtk.Label(label=text, xalign=xalign)
    if css:
        lab.get_style_context().add_class(css)
    if wrap:
        lab.set_line_wrap(True)
        lab.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        lab.set_max_width_chars(60)
    return lab


class Preferences(Gtk.Window):
    def __init__(self, app):
        super().__init__(title=f"{APP_TITLE} Settings")
        self.app = app
        self.settings = app.settings
        self.recording = None
        self.get_style_context().add_class("mac")
        self.set_default_size(660, 620)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_icon_name("advanced-screenshot")

        self.header = Header(self)
        self.set_titlebar(self.header)
        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_transition_duration(120)
        self.stack.get_style_context().add_class("content")
        self.tab_buttons = {}
        builders = {"general": self._general, "shortcuts": self._shortcuts,
                    "quick": self._quick, "recent": self._recent, "about": self._about}
        for tab_id, icon, title in TABS:
            btn = Gtk.ToggleButton()
            btn.get_style_context().add_class("tab")
            btn.set_relief(Gtk.ReliefStyle.NONE)
            btn.set_focus_on_click(False)
            inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            inner.pack_start(Icon(icon, 22), False, False, 0)
            inner.pack_start(Gtk.Label(label=title), False, False, 0)
            btn.add(inner)
            btn.set_size_request(76, -1)
            btn.connect("toggled", self._tab_toggled, tab_id)
            self.tab_buttons[tab_id] = btn
            self.header.tabs.pack_start(btn, False, False, 0)
            scroller = Gtk.ScrolledWindow()
            scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            page.set_margin_start(24)
            page.set_margin_end(24)
            page.set_margin_top(10)
            page.set_margin_bottom(24)
            builders[tab_id](page)
            scroller.add(page)
            self.stack.add_named(scroller, tab_id)
        self.add(self.stack)
        self.connect("key-press-event", self._key)
        self.select("general")

    def select(self, tab_id):
        if tab_id in self.tab_buttons:
            self.tab_buttons[tab_id].set_active(True)

    def _tab_toggled(self, btn, tab_id):
        if not btn.get_active():
            if self.stack.get_visible_child_name() == tab_id:
                btn.handler_block_by_func(self._tab_toggled)
                btn.set_active(True)
                btn.handler_unblock_by_func(self._tab_toggled)
            return
        for other_id, other in self.tab_buttons.items():
            if other is not btn and other.get_active():
                other.handler_block_by_func(self._tab_toggled)
                other.set_active(False)
                other.handler_unblock_by_func(self._tab_toggled)
        self.stack.set_visible_child_name(tab_id)
        self.header.title.set_text(dict((t, n) for t, _i, n in TABS)[tab_id])
        if self.recording:
            self.recording.stop()

    # ------------------------------------------------------------------ building blocks
    def _changed(self):
        self.app.settings_changed()

    def group(self, page, title=None, rows=(), footer=None):
        if title:
            lab = _label(title, "group-title")
            page.pack_start(lab, False, False, 0)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.get_style_context().add_class("group")
        if not title:
            box.set_margin_top(14)
        for i, row in enumerate(rows):
            if i:
                sep = Gtk.Separator()
                sep.set_margin_start(14)
                sep.set_margin_end(14)
                box.pack_start(sep, False, False, 0)
            box.pack_start(row, False, False, 0)
        page.pack_start(box, False, False, 0)
        if footer:
            note = _label(footer, "caption", wrap=True)
            note.set_margin_start(4)
            note.set_margin_top(6)
            page.pack_start(note, False, False, 0)
        return box

    def row(self, title, widget=None, caption=None):
        row = Gtk.Box(spacing=12)
        row.set_margin_start(14)
        row.set_margin_end(14)
        row.set_margin_top(9)
        row.set_margin_bottom(9)
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        texts.set_valign(Gtk.Align.CENTER)
        texts.pack_start(_label(title), False, False, 0)
        if caption:
            texts.pack_start(_label(caption, "caption", wrap=True), False, False, 0)
        row.pack_start(texts, True, True, 0)
        if widget is not None:
            widget.set_valign(Gtk.Align.CENTER)
            row.pack_end(widget, False, False, 0)
        return row

    def switch(self, key, on_change=None):
        sw = Gtk.Switch(active=bool(self.settings.get(key)))

        def changed(w, _p):
            self.settings[key] = w.get_active()
            self._changed()
            if on_change:
                on_change(w.get_active())
        sw.connect("notify::active", changed)
        return sw

    def combo(self, key, options, cast=str):
        box = Gtk.ComboBoxText()
        for value, text in options:
            box.append(str(value), text)
        box.set_active_id(str(self.settings.get(key)))

        def changed(w):
            if w.get_active_id() is not None:
                self.settings[key] = cast(w.get_active_id())
                self._changed()
        box.connect("changed", changed)
        return box

    def folder_button(self, key, empty_label="Choose…", on_change=None):
        btn = Gtk.Button()
        btn.get_style_context().add_class("mac")
        inner = Gtk.Box(spacing=6)
        inner.pack_start(Icon("folder", 15), False, False, 0)
        lab = Gtk.Label()
        lab.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        lab.set_max_width_chars(22)
        inner.pack_start(lab, False, False, 0)
        btn.add(inner)

        def refresh():
            value = self.settings.get(key) or ""
            lab.set_text(os.path.basename(value.rstrip("/")) if value else empty_label)
            btn.set_tooltip_text(value or "")

        def clicked(_b):
            dialog = Gtk.FileChooserNative.new("Choose a Folder", self,
                                               Gtk.FileChooserAction.SELECT_FOLDER, "Choose",
                                               "Cancel")
            current = os.path.expanduser(self.settings.get(key) or "~")
            if os.path.isdir(current):
                dialog.set_current_folder(current)
            if dialog.run() == Gtk.ResponseType.ACCEPT:
                self.settings[key] = dialog.get_filename()
                refresh()
                self._changed()
                if on_change:
                    on_change()
            dialog.destroy()
        btn.connect("clicked", clicked)
        refresh()
        btn.refresh = refresh
        return btn

    # ------------------------------------------------------------------ pages
    def _general(self, page):
        self.group(page, "After capture", [
            self.row("Show Quick Access Overlay", self.switch("show_overlay"),
                     "A thumbnail in the corner of the screen to copy, save, annotate or drag."),
            self.row("Copy to clipboard", self.switch("copy_to_clipboard")),
            self.row("Save to folder", self.switch("save")),
            self.row("Open the Annotate editor", self.switch("open_annotate")),
        ])
        quality = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 50, 100, 1)
        quality.set_value(self.settings.get("jpeg_quality", 92))
        quality.set_size_request(180, -1)
        quality.set_value_pos(Gtk.PositionType.RIGHT)
        quality.set_digits(0)

        def quality_changed(scale):
            self.settings["jpeg_quality"] = int(scale.get_value())
            self._changed()
        quality.connect("value-changed", quality_changed)
        fmt = self.combo("format", [("png", "PNG"), ("jpg", "JPEG")])
        quality_row = self.row("JPEG quality", quality)

        def format_changed(*_):
            quality_row.set_sensitive(fmt.get_active_id() == "jpg")
        fmt.connect("changed", format_changed)
        format_changed()
        self.group(page, "Saving", [
            self.row("Location", self.folder_button("save_dir")),
            self.row("File format", fmt),
            quality_row,
        ])
        self.group(page, "Capturing", [
            self.row("Freeze the screen while selecting", self.switch("freeze_screen")),
            self.row("Show magnifier", self.switch("show_magnifier"),
                     "Zoomed pixels, coordinates and the colour under the pointer."),
            self.row("Show crosshair", self.switch("crosshair")),
            self.row("Window shadow and rounded corners", self.switch("window_shadow"),
                     "Window captures get a transparent margin with a soft shadow."),
            self.row("Play sound", self.switch("play_sound")),
        ])
        start = Gtk.Switch(active=settings_mod.autostart_enabled())

        def start_changed(w, _p):
            settings_mod.set_autostart(w.get_active())
            self.settings["start_at_login"] = w.get_active()
            self._changed()
        start.connect("notify::active", start_changed)
        self.group(page, "System", [
            self.row("Start at login", start,
                     "Keeps shortcuts fast and the recent-screenshots shelf available."),
        ])

    def _shortcuts(self, page):
        self.shortcut_rows = {}
        if not hotkeys.available():
            self.group(page, None, [self.row(
                "Global shortcuts need GNOME",
                caption="Bind your desktop's shortcuts to commands like "
                        "“advanced-screenshot area” instead.")])
            return
        presets = Gtk.Box(spacing=6)
        for label, scheme in (("Print Key", "print"), ("Ctrl+Shift+3/4/5", "mac")):
            btn = Gtk.Button(label=label)
            btn.get_style_context().add_class("mac")
            btn.connect("clicked", lambda _b, s=scheme: self._apply_scheme(s))
            presets.pack_start(btn, False, False, 0)
        clear = Gtk.Button(label="Clear All")
        clear.get_style_context().add_class("mac")
        clear.connect("clicked", lambda *_: self._apply_scheme(None))
        presets.pack_start(clear, False, False, 0)
        self.group(page, "Presets", [self.row(
            "Use a set of shortcuts", presets,
            "Print Key: Print for an area, Shift / Alt / Ctrl + Print for screen, window and "
            "All-In-One. Ctrl+Shift+3/4/5: like a Mac.")])
        rows = []
        for action, title in settings_mod.SHORTCUT_ACTIONS:
            widget = ShortcutField(self, action, title)
            self.shortcut_rows[action] = widget
            rows.append(self.row(title, widget))
        self.shortcut_status = _label("", "caption", wrap=True)
        self.group(page, "Shortcuts", rows,
                   footer="Click a shortcut and press the new keys. Backspace removes it, Esc "
                          "cancels. If GNOME already uses the keys (for example Print for its "
                          "own screenshot tool), GNOME's shortcut is switched off and comes "
                          "back when you change or remove ours.")
        self.shortcut_status.set_margin_start(4)
        self.shortcut_status.set_margin_top(8)
        page.pack_start(self.shortcut_status, False, False, 0)

    def _apply_scheme(self, scheme):
        try:
            if scheme is None:
                hotkeys.remove_all(self.settings)
            else:
                titles = dict(settings_mod.SHORTCUT_ACTIONS)
                hotkeys.apply_scheme(settings_mod.SCHEMES[scheme], titles, self.settings)
        except Exception as exc:  # noqa: BLE001
            self.shortcut_status.set_text(f"Couldn't change shortcuts: {exc}")
            return
        self._changed()
        for field in self.shortcut_rows.values():
            field.refresh()
        self.shortcut_status.set_text("Shortcuts updated." if scheme else
                                      "All shortcuts removed; GNOME's own were restored.")

    def _quick(self, page):
        side = Gtk.Box(spacing=1)
        side.get_style_context().add_class("segmented")
        side_buttons = {}

        def side_toggled(btn, value):
            if not btn.get_active():
                if self.settings.get("overlay_side") == value:
                    btn.set_active(True)
                return
            for v, other in side_buttons.items():
                if v != value and other.get_active():
                    other.set_active(False)
            self.settings["overlay_side"] = value
            self._changed()
        for value, text in (("left", "Left"), ("right", "Right")):
            btn = Gtk.ToggleButton(label=text)
            btn.get_style_context().add_class("tool")
            btn.set_active(self.settings.get("overlay_side", "left") == value)
            btn.connect("toggled", side_toggled, value)
            side_buttons[value] = btn
            side.pack_start(btn, False, False, 0)
        self.group(page, "Overlay", [
            self.row("Show after capture", self.switch("show_overlay")),
            self.row("Position on screen", side),
            self.row("Close automatically", self.combo(
                "overlay_autoclose", [(0, "Never"), (5, "After 5 seconds"),
                                      (10, "After 10 seconds"), (30, "After 30 seconds"),
                                      (60, "After 1 minute")], int)),
            self.row("Close after Copy or Save", self.switch("overlay_close_after_action")),
        ], footer="Hover a thumbnail for Copy and Save, and the corner buttons to close, pin, "
                  "annotate or delete it. Click it to annotate, or drag it into any app.")
        self.group(page, "Pinned screenshots", [
            self.row("Drag to move  ·  Scroll to zoom  ·  Ctrl + scroll for opacity",
                     caption="Right-click a pin for more options. Esc or double-click closes "
                             "it. A locked pin lets clicks pass through it."),
        ])

    def _recent(self, page):
        width = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 20, 100, 5)
        width.set_value(self.settings.get("shelf_hover_width", 75))
        width.set_size_request(180, -1)
        width.set_value_pos(Gtk.PositionType.RIGHT)
        width.connect("format-value", lambda _s, v: f"{int(v)} %")

        def width_changed(scale):
            self.settings["shelf_hover_width"] = int(scale.get_value())
            self._changed()
        width.connect("value-changed", width_changed)
        self.group(page, "Recent screenshots", [
            self.row("Enable", self.switch("shelf_enabled"),
                     "Your last 10 screenshots in a panel at the top of the screen."),
            self.row("Open when the pointer touches the top edge", self.switch("shelf_hover")),
            self.row("Active part of the top edge", width,
                     "Centered; smaller keeps the corners free for Activities and the menus."),
            self.row("Include copied images", self.switch("shelf_keep_clipboard"),
                     "Images you copy in any app are kept here too."),
        ])
        folder = self.folder_button("shelf_folder", "Screenshots folder",
                                    on_change=self.app.settings_changed)
        reset = Gtk.Button(label="Reset")
        reset.get_style_context().add_class("mac")

        def reset_clicked(_b):
            self.settings["shelf_folder"] = ""
            folder.refresh()
            self._changed()
        reset.connect("clicked", reset_clicked)
        box = Gtk.Box(spacing=6)
        box.pack_start(reset, False, False, 0)
        box.pack_start(folder, False, False, 0)
        clear = Gtk.Button(label="Clear List")
        clear.get_style_context().add_class("mac")
        clear.get_style_context().add_class("destructive")
        clear.connect("clicked", lambda *_: self.app.shelf.clear())
        shortcut = self.settings.get("shortcuts", {}).get("shelf", "")
        hint = (f"Shortcut: {hotkeys.label(shortcut)}" if shortcut else
                "Tip: give it a shortcut in the Shortcuts tab.")
        self.group(page, "Source", [
            self.row("Folder", box, "Defaults to your screenshot folders."),
            self.row("Start the list from now", clear, "Files are not deleted."),
        ], footer=f"Click a screenshot to copy it, drag it into any app, or right-click for "
                  f"more. Number keys 1–9 copy while the shelf has focus. {hint}")

    def _about(self, page):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_margin_top(36)
        art = Gtk.DrawingArea()
        art.set_size_request(96, 96)
        art.set_halign(Gtk.Align.CENTER)
        art.connect("draw", _draw_app_icon)
        box.pack_start(art, False, False, 0)
        title = _label(APP_TITLE, "big-title", xalign=0.5)
        title.set_margin_top(8)
        box.pack_start(title, False, False, 0)
        box.pack_start(_label(f"Version {__version__}", "caption", xalign=0.5), False, False, 0)
        text = _label("Capture areas, windows and screens, annotate, pin and keep your recent "
                      "screenshots one move away. Part of Advanced Right Click for Ubuntu.",
                      "secondary", xalign=0.5, wrap=True)
        text.set_justify(Gtk.Justification.CENTER)
        text.set_margin_top(8)
        box.pack_start(text, False, False, 0)
        buttons = Gtk.Box(spacing=8)
        buttons.set_halign(Gtk.Align.CENTER)
        buttons.set_margin_top(16)
        for label, action in (("Open Screenshots Folder", "open-folder"),
                              ("Recent Screenshots", "shelf")):
            btn = Gtk.Button(label=label)
            btn.get_style_context().add_class("mac")
            btn.connect("clicked", lambda _b, a=action: self.app.activate_action(a, None))
            buttons.pack_start(btn, False, False, 0)
        box.pack_start(buttons, False, False, 0)
        page.pack_start(box, False, False, 0)

    # ------------------------------------------------------------------ keys
    def _key(self, _w, event):
        if self.recording:
            return self.recording.key(event)
        if event.keyval == Gdk.KEY_Escape or (event.state & Gdk.ModifierType.CONTROL_MASK
                                              and event.keyval in (Gdk.KEY_w, Gdk.KEY_q)):
            self.close()
            return True
        return False


def _draw_app_icon(widget, cr):
    s = min(widget.get_allocated_width(), widget.get_allocated_height())
    theme.draw_app_icon(cr, 0, 0, s)
    return True


class ShortcutField(Gtk.Box):
    """A keycap button that records a new shortcut when clicked."""

    def __init__(self, prefs, action, title):
        super().__init__(spacing=4)
        self.prefs, self.action, self.title = prefs, action, title
        self.button = Gtk.Button()
        self.button.get_style_context().add_class("keycap")
        self.button.set_size_request(150, -1)
        self.button.connect("clicked", lambda *_: self.start())
        self.clear = icon_button("close", "Remove shortcut", size=12)
        self.clear.connect("clicked", lambda *_: self._bind(""))
        self.pack_start(self.button, False, False, 0)
        self.pack_start(self.clear, False, False, 0)
        self.grabbed = False
        self.refresh()

    def refresh(self):
        accel = self.prefs.settings.get("shortcuts", {}).get(self.action, "")
        current = hotkeys.current().get(self.action)
        if current is not None:
            accel = current
        self.button.set_label(hotkeys.label(accel) if accel else "Record Shortcut")
        self.clear.set_opacity(1.0 if accel else 0.0)
        self.clear.set_sensitive(bool(accel))

    def start(self):
        if self.prefs.recording and self.prefs.recording is not self:
            self.prefs.recording.stop()
        self.prefs.recording = self
        self.button.get_style_context().add_class("recording")
        self.button.set_label("Type shortcut…")
        window = self.prefs.get_window()
        if window is not None:
            # A keyboard grab keeps GNOME from reacting to keys like Print while recording.
            seat = self.prefs.get_display().get_default_seat()
            status = seat.grab(window, Gdk.SeatCapabilities.KEYBOARD, False, None, None, None)
            self.grabbed = status == Gdk.GrabStatus.SUCCESS

    def stop(self):
        if self.grabbed:
            self.prefs.get_display().get_default_seat().ungrab()
            self.grabbed = False
        if self.prefs.recording is self:
            self.prefs.recording = None
        self.button.get_style_context().remove_class("recording")
        self.refresh()

    def key(self, event):
        mods = event.state & Gtk.accelerator_get_default_mod_mask()
        if event.is_modifier:
            return True
        keymap = Gdk.Keymap.get_for_display(self.prefs.get_display())
        ok, keyval, _group, _level, _consumed = keymap.translate_keyboard_state(
            event.hardware_keycode, Gdk.ModifierType(0), event.group)
        keyval = Gdk.keyval_to_lower(keyval if ok else event.keyval)
        name = Gdk.keyval_name(keyval) or ""
        if not mods and keyval == Gdk.KEY_Escape:
            self.stop()
            return True
        if not mods and keyval in (Gdk.KEY_BackSpace, Gdk.KEY_Delete):
            self.stop()
            self._bind("")
            return True
        if not mods and name not in NO_MODIFIER_OK:
            self.prefs.shortcut_status.set_text("Add a modifier key such as Ctrl, Alt or Super.")
            return True
        accel = Gtk.accelerator_name(keyval, mods)
        self.stop()
        self._bind(accel)
        return True

    def _bind(self, accel):
        taken = [name for schema, _key, name in hotkeys.conflicts(accel, self.action)
                 if schema != hotkeys.CUSTOM_SCHEMA] if accel else []
        others = [name for schema, _key, name in hotkeys.conflicts(accel, self.action)
                  if schema == hotkeys.CUSTOM_SCHEMA] if accel else []
        try:
            hotkeys.set_binding(self.action, accel, self.title, self.prefs.settings)
        except Exception as exc:  # noqa: BLE001
            self.prefs.shortcut_status.set_text(f"Couldn't set the shortcut: {exc}")
            return
        self.prefs._changed()
        for field in self.prefs.shortcut_rows.values():
            field.refresh()
        if not accel:
            msg = f"Removed the shortcut for {self.title}."
        else:
            msg = f"{self.title}: {hotkeys.label(accel)}."
            if taken:
                msg += " Switched off GNOME's “" + "”, “".join(taken) + "” for these keys."
            ours = [n for n in others if n not in dict(settings_mod.SHORTCUT_ACTIONS).values()]
            if ours:
                msg += " Note: your custom shortcut “" + "”, “".join(ours) + \
                       "” uses the same keys."
        self.prefs.shortcut_status.set_text(msg)
