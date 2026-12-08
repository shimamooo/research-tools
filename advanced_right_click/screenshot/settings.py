"""Screenshot settings (JSON next to the file-action settings)."""

from __future__ import annotations

import json
import os

from .. import config

FILE = os.path.join(config.CONFIG_DIR, "screenshots.json")
STATE_FILE = os.path.join(config.DATA_DIR, "screenshot-state.json")
CLIPBOARD_DIR = os.path.join(config.DATA_DIR, "clipboard")
TEMP_DIR = os.path.join(config.CACHE_DIR, "captures")
LAUNCHER = os.path.join(config.DATA_DIR, "bin", "advanced-screenshot")
AUTOSTART_FILE = os.path.join(os.path.dirname(config.CONFIG_DIR), "autostart",
                              "advanced-screenshot.desktop")


def _pictures() -> str:
    try:
        import subprocess
        out = subprocess.run(["xdg-user-dir", "PICTURES"], capture_output=True, text=True,
                             timeout=2).stdout.strip()
        if out and os.path.isdir(out):
            return out
    except (OSError, subprocess.SubprocessError):
        pass
    return os.path.expanduser("~/Pictures")


DEFAULTS = {
    # After capture
    "show_overlay": True,
    "copy_to_clipboard": True,
    "save": True,
    "open_annotate": False,
    "save_dir": os.path.join(_pictures(), "Screenshots"),
    "format": "png",              # png | jpg
    "jpeg_quality": 92,
    "play_sound": True,
    "window_shadow": True,
    "freeze_screen": True,
    "show_magnifier": True,
    "crosshair": False,
    # Quick Access Overlay
    "overlay_side": "left",       # left | right
    "overlay_autoclose": 30,      # seconds, 0 = never
    "overlay_close_after_action": True,
    # Recent screenshots shelf
    "shelf_enabled": True,
    "shelf_hover": True,
    "shelf_hover_width": 75,      # percent of the top edge, centered
    "shelf_keep_clipboard": True,
    "shelf_folder": "",           # "" = screenshot folders
    "shelf_cleared_before": 0.0,
    # Shortcuts: action → GNOME accelerator ("" = none)
    "shortcuts": {},
    "shortcuts_replaced_gnome": {},
    "start_at_login": True,
}

SHORTCUT_ACTIONS = [
    ("area", "Capture Area"),
    ("window", "Capture Window"),
    ("fullscreen", "Capture Fullscreen"),
    ("previous", "Capture Previous Area"),
    ("aio", "All-In-One"),
    ("record", "Record Area"),
    ("text", "Capture Text (OCR)"),
    ("timer-5", "Self-Timer (5 s)"),
    ("shelf", "Recent Screenshots"),
]

SCHEMES = {
    "print": {"area": "Print", "fullscreen": "<Shift>Print", "window": "<Alt>Print",
              "record": "<Control>Print", "aio": "<Control><Alt>Print",
              "text": "<Control><Shift>Print",
              "previous": "", "timer-5": "", "shelf": "<Super><Shift>s"},
    "mac": {"fullscreen": "<Control><Shift>3", "area": "<Control><Shift>4",
            "aio": "<Control><Shift>5", "window": "<Control><Shift>6",
            "text": "<Control><Shift>2", "record": "", "previous": "", "timer-5": "",
            "shelf": "<Super><Shift>s"},
}


def load() -> dict:
    data = dict(DEFAULTS)
    try:
        with open(FILE, encoding="utf-8") as fh:
            user = json.load(fh)
        if isinstance(user, dict):
            data.update({k: v for k, v in user.items() if k in DEFAULTS})
    except (OSError, ValueError):
        pass
    return data


def save(data: dict) -> None:
    os.makedirs(os.path.dirname(FILE), exist_ok=True)
    tmp = FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump({k: data[k] for k in DEFAULTS if k in data}, fh, indent=2)
    os.replace(tmp, FILE)


def load_state() -> dict:
    try:
        with open(STATE_FILE, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def save_state(state: dict) -> None:
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    tmp = STATE_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(state, fh)
    os.replace(tmp, STATE_FILE)


def autostart_enabled() -> bool:
    try:
        with open(AUTOSTART_FILE, encoding="utf-8") as fh:
            return "X-GNOME-Autostart-enabled=false" not in fh.read()
    except OSError:
        return False


def set_autostart(enabled: bool) -> None:
    if not enabled:
        try:
            os.unlink(AUTOSTART_FILE)
        except FileNotFoundError:
            pass
        return
    os.makedirs(os.path.dirname(AUTOSTART_FILE), exist_ok=True)
    with open(AUTOSTART_FILE, "w", encoding="utf-8") as fh:
        fh.write("[Desktop Entry]\nType=Application\nName=Advanced Screenshot\n"
                 "Comment=Screenshot shortcuts, Quick Access and recent screenshots\n"
                 f"Exec={LAUNCHER} --background\nIcon=advanced-screenshot\n"
                 "NoDisplay=true\nX-GNOME-Autostart-enabled=true\n"
                 "X-GNOME-Autostart-Delay=2\n")
