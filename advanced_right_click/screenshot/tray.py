"""Top-bar menu (AppIndicator). Optional: needs gir1.2-ayatanaappindicator3-0.1 and the
Ubuntu AppIndicators extension, which Ubuntu enables by default."""

from __future__ import annotations

import os

import gi

try:
    gi.require_version("AyatanaAppIndicator3", "0.1")
    from gi.repository import AyatanaAppIndicator3 as AppIndicator  # noqa: E402
except (ValueError, ImportError):
    gi.require_version("AppIndicator3", "0.1")       # raises if neither exists
    from gi.repository import AppIndicator3 as AppIndicator  # noqa: E402

from gi.repository import Gtk  # noqa: E402

from . import APP_TITLE  # noqa: E402

ICON = "advanced-screenshot-symbolic"
ICON_DIR = os.path.expanduser("~/.local/share/icons/hicolor/scalable/apps")


class Tray:
    def __init__(self, app):
        self.app = app
        self.indicator = AppIndicator.Indicator.new(
            "advanced-screenshot", ICON, AppIndicator.IndicatorCategory.APPLICATION_STATUS)
        if os.path.isdir(ICON_DIR):
            self.indicator.set_icon_theme_path(ICON_DIR)
        self.indicator.set_title(APP_TITLE)
        self.indicator.set_status(AppIndicator.IndicatorStatus.ACTIVE)
        self.refresh()

    def refresh(self):
        self.indicator.set_menu(self._menu())

    def _menu(self):
        menu = Gtk.Menu()
        shortcuts = self.app.settings.get("shortcuts", {})

        def add(label, action, parent=menu, accel_action=None):
            item = Gtk.MenuItem(label=label)
            accel = shortcuts.get(accel_action or action, "")
            if accel and isinstance(item.get_child(), Gtk.AccelLabel):
                key, mods = Gtk.accelerator_parse(accel)
                if key:
                    item.get_child().set_accel(key, mods)
            item.connect("activate", lambda *_: self.app.activate_action(action, None))
            parent.append(item)
            return item

        if self.app.recording:
            add("Stop Recording", "record")
            menu.append(Gtk.SeparatorMenuItem())
        add("Capture Area", "area")
        add("Capture Window", "window")
        add("Capture Fullscreen", "fullscreen")
        add("Capture Previous Area", "previous")
        add("All-In-One…", "aio")
        if not self.app.recording:
            add("Record Area…", "record")
        menu.append(Gtk.SeparatorMenuItem())
        add("Capture Text", "text")
        timer = Gtk.MenuItem(label="Self-Timer")
        sub = Gtk.Menu()
        for seconds in (3, 5, 10):
            add(f"{seconds} seconds", f"timer-{seconds}", sub)
        timer.set_submenu(sub)
        menu.append(timer)
        menu.append(Gtk.SeparatorMenuItem())
        add("Recent Screenshots", "shelf")
        add("Open Screenshots Folder", "open-folder")
        if self.app.pins:
            menu.append(Gtk.SeparatorMenuItem())
            if any(p.locked for p in self.app.pins):
                add("Unlock Pinned Screenshots", "unlock-pins")
            add("Close Pinned Screenshots", "close-pins")
        menu.append(Gtk.SeparatorMenuItem())
        add("Settings…", "preferences")
        add(f"Quit {APP_TITLE}", "quit")
        menu.show_all()
        return menu
