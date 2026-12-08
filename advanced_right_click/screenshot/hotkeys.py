"""Global shortcuts through GNOME's own custom keyboard shortcuts.

Each shortcut runs `gdbus call … org.gtk.Actions.Activate <action>` on the running app
(D-Bus starts it if needed). When a shortcut takes a key GNOME already uses (for example
Print for GNOME's screenshot UI), GNOME's binding is removed and remembered so it can be put
back later.
"""

from __future__ import annotations

from gi.repository import Gdk, Gio, Gtk

from . import APP_ID, OBJECT_PATH

MEDIA_KEYS = "org.gnome.settings-daemon.plugins.media-keys"
CUSTOM_SCHEMA = MEDIA_KEYS + ".custom-keybinding"
CUSTOM_BASE = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/"
PREFIX = "advanced-screenshot-"
SCANNED = ["org.gnome.shell.keybindings", "org.gnome.desktop.wm.keybindings",
           "org.gnome.mutter.keybindings", "org.gnome.mutter.wayland.keybindings", MEDIA_KEYS]


def _schema_exists(schema_id: str) -> bool:
    source = Gio.SettingsSchemaSource.get_default()
    return source is not None and source.lookup(schema_id, True) is not None


def available() -> bool:
    return _schema_exists(CUSTOM_SCHEMA)


def command(action: str) -> str:
    return (f"gdbus call --session --dest {APP_ID} --object-path {OBJECT_PATH} "
            f"--method org.gtk.Actions.Activate \"'{action}'\" '@av []' '@a{{sv}} {{}}'")


def normalize(accel: str):
    if not accel:
        return None
    key, mods = Gtk.accelerator_parse(accel)
    if not key:
        return None
    return (Gdk.keyval_to_lower(key), int(mods))


def label(accel: str) -> str:
    if not accel:
        return ""
    key, mods = Gtk.accelerator_parse(accel)
    return Gtk.accelerator_get_label(key, mods) if key else accel


def _custom(path):
    return Gio.Settings.new_with_path(CUSTOM_SCHEMA, path)


def _our_path(action):
    return f"{CUSTOM_BASE}{PREFIX}{action}/"


def current() -> dict:
    """action → accelerator for the shortcuts this app has registered."""
    if not available():
        return {}
    out = {}
    for path in Gio.Settings.new(MEDIA_KEYS).get_strv("custom-keybindings"):
        name = path.rstrip("/").rsplit("/", 1)[-1]
        if name.startswith(PREFIX):
            out[name[len(PREFIX):]] = _custom(path).get_string("binding")
    return out


def conflicts(accel: str, ignore_action: str | None = None):
    """Where else the accelerator is bound: a list of (schema, key, human name)."""
    target = normalize(accel)
    if target is None:
        return []
    found = []
    for schema_id in SCANNED:
        if not _schema_exists(schema_id):
            continue
        settings = Gio.Settings.new(schema_id)
        schema = settings.props.settings_schema
        for key in schema.list_keys():
            if schema.get_key(key).get_value_type().dup_string() != "as":
                continue
            for value in settings.get_strv(key):
                if normalize(value) == target:
                    found.append((schema_id, key, key.replace("-", " ")))
    if available():
        for path in Gio.Settings.new(MEDIA_KEYS).get_strv("custom-keybindings"):
            name = path.rstrip("/").rsplit("/", 1)[-1]
            if ignore_action and name == PREFIX + ignore_action:
                continue
            custom = _custom(path)
            if normalize(custom.get_string("binding")) == target:
                found.append((CUSTOM_SCHEMA, path, custom.get_string("name") or name))
    return found


def set_binding(action: str, accel: str, title: str, settings: dict) -> None:
    """Bind (or with accel "" unbind) one action, taking the key over from GNOME if needed."""
    if not available():
        raise RuntimeError("GNOME custom shortcuts are not available on this desktop")
    replaced = settings.setdefault("shortcuts_replaced_gnome", {})
    settings.setdefault("shortcuts", {})[action] = accel
    if accel:
        # Another of our own actions with this key gives it up first ...
        for other, other_accel in list(current().items()):
            if other != action and normalize(other_accel) == normalize(accel):
                set_binding(other, "", "", settings)
        # ... then GNOME's own bindings (remembered, so they can be restored later).
        for schema_id, key, _name in conflicts(accel, ignore_action=action):
            if schema_id == CUSTOM_SCHEMA:
                continue  # leave the user's other custom shortcuts alone
            gs = Gio.Settings.new(schema_id)
            values = gs.get_strv(key)
            replaced.setdefault(f"{schema_id} {key}", values)
            gs.set_strv(key, [v for v in values if normalize(v) != normalize(accel)])

    media = Gio.Settings.new(MEDIA_KEYS)
    paths = media.get_strv("custom-keybindings")
    path = _our_path(action)
    if accel:
        custom = _custom(path)
        custom.set_string("name", title or action)
        custom.set_string("command", command(action))
        custom.set_string("binding", accel)
        if path not in paths:
            media.set_strv("custom-keybindings", paths + [path])
    else:
        if path in paths:
            media.set_strv("custom-keybindings", [p for p in paths if p != path])
        custom = _custom(path)
        for key in ("name", "command", "binding"):
            custom.reset(key)
    _restore_unused(settings)
    Gio.Settings.sync()


def _restore_unused(settings: dict) -> None:
    """Give GNOME back keys we no longer use."""
    replaced = settings.get("shortcuts_replaced_gnome", {})
    in_use = {normalize(a) for a in settings.get("shortcuts", {}).values() if a}
    for record in list(replaced):
        schema_id, key = record.split(" ", 1)
        original = replaced[record]
        if not _schema_exists(schema_id):
            replaced.pop(record)
            continue
        gs = Gio.Settings.new(schema_id)
        current_values = gs.get_strv(key)
        missing = [v for v in original if normalize(v) not in in_use
                   and normalize(v) not in {normalize(c) for c in current_values}]
        if missing:
            gs.set_strv(key, current_values + missing)
        if all(normalize(v) not in in_use for v in original):
            replaced.pop(record)


def apply_scheme(scheme: dict, titles: dict, settings: dict) -> None:
    for action, accel in scheme.items():
        set_binding(action, accel, titles.get(action, action), settings)


def remove_all(settings: dict) -> None:
    """Remove every shortcut of this app and restore GNOME's own."""
    if not available():
        return
    for action in list(current()):
        set_binding(action, "", "", settings)
    settings["shortcuts"] = {}
    _restore_unused(settings)
    Gio.Settings.sync()

