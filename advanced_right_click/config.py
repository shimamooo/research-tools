"""Paths and user settings (standard library only; also used by the Nautilus extension)."""

from __future__ import annotations

import json
import os

HOME = os.path.expanduser("~")
DATA_DIR = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.join(HOME, ".local/share"),
                        "advanced-right-click")
CONFIG_DIR = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.join(HOME, ".config"),
                          "advanced-right-click")
CACHE_DIR = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.join(HOME, ".cache"),
                         "advanced-right-click")
HISTORY_DIR = os.path.join(DATA_DIR, "history")
SETTINGS_FILE = os.path.join(CONFIG_DIR, "settings.json")

ORIGINALS_MODES = {
    "replace": "Replace originals (undo available for a while)",
    "trash": "Replace originals and move the old files to the Trash",
    "keep": "Keep originals (save results next to them)",
}

DEFAULTS = {
    # What happens to the original when a file is converted or edited.
    "originals": "replace",
    "jpeg_quality": 92,
    "webp_quality": 90,
    "heic_quality": 85,
    "avif_quality": 80,
    "upload_max_px": 1600,
    # Days to keep backups of replaced originals (for "Undo last action").
    "keep_backups_days": 14,
    # Shown directly at the top of the Advanced Right Click menu when they apply.
    "quick_actions": ["img.jpeg", "img.png"],
    # Action ids or categories to hide from the menu, e.g. ["img.avif", "Copy"].
    "hidden": [],
}


def load() -> dict:
    settings = dict(DEFAULTS)
    try:
        with open(SETTINGS_FILE, encoding="utf-8") as fh:
            user = json.load(fh)
        if isinstance(user, dict):
            settings.update({k: v for k, v in user.items() if k in DEFAULTS})
    except (OSError, ValueError):
        pass
    if settings["originals"] not in ORIGINALS_MODES:
        settings["originals"] = DEFAULTS["originals"]
    return settings


def save(settings: dict) -> None:
    os.makedirs(CONFIG_DIR, exist_ok=True)
    tmp = SETTINGS_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump({k: settings[k] for k in DEFAULTS if k in settings}, fh, indent=2)
        fh.write("\n")
    os.replace(tmp, SETTINGS_FILE)
