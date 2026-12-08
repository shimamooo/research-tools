"""Saving, clipboard, sounds, notifications and file-manager helpers."""

from __future__ import annotations

import os
import shutil
import subprocess
import time
import urllib.parse

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk  # noqa: E402

from . import APP_TITLE  # noqa: E402
from . import settings as settings_mod  # noqa: E402


class Capture:
    """One screenshot: pixels plus where (if anywhere) it has been saved."""

    def __init__(self, pixbuf: GdkPixbuf.Pixbuf, kind: str = "area", path: str | None = None,
                 temporary: bool = False):
        self.pixbuf = pixbuf
        self.kind = kind
        self.path = path
        self.temporary = temporary
        self.created = time.time()

    @property
    def size(self):
        return self.pixbuf.get_width(), self.pixbuf.get_height()

    @property
    def video(self) -> bool:
        return self.kind == "video"

    def ensure_file(self, settings: dict) -> str:
        """A file holding this capture (saved to a temporary folder if not saved yet)."""
        if self.path and os.path.exists(self.path):
            return self.path
        if self.video:
            raise OSError(f"The recording {self.path} is gone")
        os.makedirs(settings_mod.TEMP_DIR, exist_ok=True)
        path = unique(os.path.join(settings_mod.TEMP_DIR, file_name(settings)))
        save_pixbuf(self.pixbuf, path, settings)
        self.path, self.temporary = path, True
        return path

    def save_to_folder(self, settings: dict) -> str:
        """Save into the screenshot folder (moving a temporary file there if there is one)."""
        folder = os.path.expanduser(settings["save_dir"])
        os.makedirs(folder, exist_ok=True)
        if self.path and not self.temporary and os.path.exists(self.path):
            return self.path
        dest = unique(os.path.join(folder, file_name(settings, video=self.video)))
        if self.path and self.temporary and os.path.exists(self.path):
            shutil.move(self.path, dest)
        elif self.video:
            raise OSError(f"The recording {self.path} is gone")
        else:
            save_pixbuf(self.pixbuf, dest, settings)
        self.path, self.temporary = dest, False
        return dest


def file_name(settings: dict, when: float | None = None, video: bool = False) -> str:
    stamp = time.strftime("%Y-%m-%d at %H.%M.%S", time.localtime(when or time.time()))
    if video:
        return f"Screen Recording {stamp}.mp4"
    ext = "jpg" if settings.get("format") == "jpg" else "png"
    return f"Screenshot {stamp}.{ext}"


def unique(path: str) -> str:
    stem, ext = os.path.splitext(path)
    candidate, n = path, 1
    while os.path.exists(candidate):
        n += 1
        candidate = f"{stem} ({n}){ext}"
    return candidate


def save_pixbuf(pixbuf: GdkPixbuf.Pixbuf, path: str, settings: dict | None = None) -> None:
    settings = settings or {}
    if path.lower().endswith((".jpg", ".jpeg")):
        if pixbuf.get_has_alpha():  # JPEG has no transparency: flatten onto white
            flat = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, pixbuf.get_width(),
                                        pixbuf.get_height())
            flat.fill(0xFFFFFFFF)
            pixbuf.composite(flat, 0, 0, pixbuf.get_width(), pixbuf.get_height(), 0, 0, 1, 1,
                             GdkPixbuf.InterpType.NEAREST, 255)
            pixbuf = flat
        pixbuf.savev(path, "jpeg", ["quality"], [str(settings.get("jpeg_quality", 92))])
    else:
        pixbuf.savev(path, "png", ["compression"], ["6"])


# --------------------------------------------------------------------------- clipboard

_last_own_copy = 0.0


def copied_recently(seconds: float = 2.0) -> bool:
    """True right after this process put something on the clipboard."""
    return time.monotonic() - _last_own_copy < seconds


def copy_image(pixbuf: GdkPixbuf.Pixbuf, path: str | None = None) -> None:
    global _last_own_copy
    _last_own_copy = time.monotonic()
    clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
    clipboard.set_image(pixbuf)
    clipboard.store()


_file_owner = None
_copied_files: list[str] = []
FILE_TARGETS = ("x-special/gnome-copied-files", "text/uri-list", "UTF8_STRING", "text/plain")


def copy_files(paths: list[str]) -> None:
    """Put files on the clipboard: file managers and chat apps paste the files themselves,
    text fields and terminals get their paths."""
    global _last_own_copy, _file_owner, _copied_files
    _last_own_copy = time.monotonic()
    _copied_files = list(paths)
    if _file_owner is None:
        _file_owner = Gtk.Invisible()
        _file_owner.connect("selection-get", _give_files)
    clipboard = Gdk.SELECTION_CLIPBOARD
    Gtk.selection_clear_targets(_file_owner, clipboard)
    for info, name in enumerate(FILE_TARGETS):
        Gtk.selection_add_target(_file_owner, clipboard, Gdk.Atom.intern(name, False), info)
    Gtk.selection_owner_set(_file_owner, clipboard, Gtk.get_current_event_time())


def files_payload(paths: list[str], target: str):
    """What copied files are, as one clipboard target: bytes, a URI list or text."""
    uris = [uri(p) for p in paths]
    if target == "x-special/gnome-copied-files":
        return ("copy\n" + "\n".join(uris)).encode()
    if target == "text/uri-list":
        return uris
    import shlex
    return " ".join(shlex.quote(p) for p in paths)


def _give_files(_widget, data, info, _time):
    value = files_payload(_copied_files, FILE_TARGETS[info])
    if isinstance(value, bytes):
        data.set(data.get_target(), 8, value)
    elif isinstance(value, list):
        data.set_uris(value)
    else:
        data.set_text(value, -1)


def copy_text(text: str) -> None:
    global _last_own_copy
    _last_own_copy = time.monotonic()
    clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
    clipboard.set_text(text, -1)
    clipboard.store()


# --------------------------------------------------------------------------- feedback

def play_shutter() -> None:
    if shutil.which("canberra-gtk-play"):
        cmd = ["canberra-gtk-play", "-i", "screen-capture", "-d", APP_TITLE]
    elif shutil.which("paplay") and os.path.exists(
            "/usr/share/sounds/freedesktop/stereo/camera-shutter.oga"):
        cmd = ["paplay", "/usr/share/sounds/freedesktop/stereo/camera-shutter.oga"]
    else:
        return
    try:
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass


def notify(summary: str, body: str = "", icon: str = "camera-photo-symbolic") -> None:
    try:
        subprocess.Popen(["notify-send", "-a", APP_TITLE, "-i", icon, summary, body],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass


def uri(path: str) -> str:
    return Gio.File.new_for_path(path).get_uri()


def reveal(path: str) -> None:
    try:
        Gio.bus_get_sync(Gio.BusType.SESSION, None).call_sync(
            "org.freedesktop.FileManager1", "/org/freedesktop/FileManager1",
            "org.freedesktop.FileManager1", "ShowItems",
            GLib.Variant("(ass)", ([uri(path)], "")), None, Gio.DBusCallFlags.NONE, 2000, None)
    except GLib.Error:
        subprocess.Popen(["xdg-open", os.path.dirname(path)])


def open_path(path: str) -> None:
    try:
        Gio.AppInfo.launch_default_for_uri(uri(path), None)
    except GLib.Error:
        subprocess.Popen(["xdg-open", path])


def trash(path: str) -> bool:
    try:
        return Gio.File.new_for_path(path).trash(None)
    except GLib.Error:
        return False


def quote_uri_list(paths) -> str:
    return "".join("file://" + urllib.parse.quote(p) + "\r\n" for p in paths)
