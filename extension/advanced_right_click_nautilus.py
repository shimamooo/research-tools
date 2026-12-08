"""Advanced Right Click — GNOME Files (Nautilus) extension.

Adds an "Advanced Right Click" submenu to the right-click menu. Heavy work runs in a
separate process (the `advanced-right-click` command); clipboard actions run here so the
copied text stays available after the menu closes.

Installed to ~/.local/share/nautilus-python/extensions/ by install.sh.
"""

import os
import subprocess
import sys
import time
import traceback

import gi

from gi.repository import GLib, GObject, Gio, Nautilus

DATA_HOME = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
APP_DIR = os.path.join(DATA_HOME, "advanced-right-click")
LAUNCHER = os.path.join(APP_DIR, "bin", "advanced-right-click")
sys.path.insert(0, os.path.join(APP_DIR, "app"))

from advanced_right_click import APP_NAME, catalog, config, history  # noqa: E402

LOG = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"),
                   "advanced-right-click", "extension.log")
MAX_SELECTION = 5000


def log_exception():
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as fh:
            fh.write(time.strftime("\n== %Y-%m-%d %H:%M:%S ==\n") + traceback.format_exc())
    except OSError:
        pass


def notify(summary, body="", error=False):
    try:
        subprocess.Popen(["notify-send", "-a", APP_NAME, "-i",
                          "dialog-warning" if error else "edit-copy-symbolic", summary, body],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
    except OSError:
        pass


def _gdk():
    gi.require_version("Gdk", "4.0")
    from gi.repository import Gdk
    return Gdk


def clipboard():
    return _gdk().Display.get_default().get_clipboard()


def set_clipboard(text):
    value = GObject.Value(GObject.TYPE_STRING, text)
    clipboard().set(value)


def to_item(file_info):
    """Nautilus.FileInfo → catalog.Item, or None for non-local files (trash://, network…)."""
    location = file_info.get_location()
    path = location.get_path() if location else None
    if not path:
        uri = file_info.get_activation_uri() if hasattr(file_info, "get_activation_uri") else ""
        if uri and uri.startswith("file://"):
            path = Gio.File.new_for_uri(uri).get_path()
    if not path:
        return None
    return catalog.Item(path=path, is_dir=file_info.is_directory(),
                        mime=file_info.get_mime_type() or "")


class AdvancedRightClick(GObject.GObject, Nautilus.MenuProvider):

    # Nautilus 43+ calls get_file_items(files); older versions pass (window, files).
    def get_file_items(self, *args):
        try:
            files = args[-1]
            if not files or len(files) > MAX_SELECTION:
                return []
            items = [to_item(f) for f in files]
            if any(i is None for i in items):
                return []
            return self._menu(items, background=False)
        except Exception:  # noqa: BLE001 - never break the file manager's menu
            log_exception()
            return []

    def get_background_items(self, *args):
        try:
            item = to_item(args[-1])
            if item is None or not item.is_dir:
                return []
            return self._menu([item], background=True)
        except Exception:  # noqa: BLE001
            log_exception()
            return []

    # ------------------------------------------------------------------ menu building
    def _menu(self, items, background):
        settings = config.load()
        hidden = set(settings.get("hidden") or [])
        plan = catalog.plan_menu(items, background=background)
        suffix = "-bg" if background else ""
        root = Nautilus.MenuItem(name=f"ARC::root{suffix}", label="Advanced Right Click",
                                 tip="Convert, resize, rename and more")
        menu = Nautilus.Menu()
        root.set_submenu(menu)
        count = 0

        available = {action.id: (action, chosen, label)
                     for _cat, entries in plan for action, chosen, label in entries}
        for action_id in settings.get("quick_actions") or []:
            if action_id in available and action_id not in hidden:
                action, chosen, label = available[action_id]
                menu.append_item(self._action_item(f"quick{suffix}", action, chosen, label))
                count += 1

        for category, entries in plan:
            if category in hidden:
                continue
            entries = [e for e in entries if e[0].id not in hidden]
            if not entries:
                continue
            cat_item = Nautilus.MenuItem(name=f"ARC::cat::{category}{suffix}", label=category)
            cat_menu = Nautilus.Menu()
            cat_item.set_submenu(cat_menu)
            for action, chosen, label in entries:
                cat_menu.append_item(self._action_item(f"cat{suffix}", action, chosen, label))
                count += 1
            menu.append_item(cat_item)

        last = history.last_undoable()
        if last:
            title = last[1].get("title", "last action")
            undo = Nautilus.MenuItem(name=f"ARC::undo{suffix}", label=f"Undo “{title}”",
                                     tip="Put the files back the way they were")
            undo.connect("activate", lambda *_: self._launch(["undo"]))
            menu.append_item(undo)
        settings_item = Nautilus.MenuItem(name=f"ARC::settings{suffix}", label="Settings…")
        settings_item.connect("activate", lambda *_: self._launch(["settings"]))
        menu.append_item(settings_item)

        if count == 0 and not last and background:
            return []
        return [root]

    def _action_item(self, prefix, action, chosen, label):
        item = Nautilus.MenuItem(name=f"ARC::{prefix}::{action.id}", label=label,
                                 tip=action.tip or "")
        paths = [i.path for i in chosen]
        item.connect("activate", self._on_activate, action.id, paths)
        return item

    # ------------------------------------------------------------------ running
    def _on_activate(self, _menu_item, action_id, paths):
        try:
            action = catalog.BY_ID[action_id]
            if action.inprocess:
                getattr(self, "_do_" + action_id.replace(".", "_").replace("-", "_"))(paths)
            else:
                self._launch([action_id, *paths])
        except Exception as exc:  # noqa: BLE001
            log_exception()
            notify("Advanced Right Click failed", str(exc), error=True)

    def _launch(self, args):
        if not os.path.exists(LAUNCHER):
            notify("Advanced Right Click is not fully installed",
                   "Run install.sh again.", error=True)
            return
        launcher = Gio.SubprocessLauncher.new(Gio.SubprocessFlags.NONE)
        launcher.set_cwd(os.path.expanduser("~"))
        launcher.spawnv([LAUNCHER, "--gui", *args])

    # ------------------------------------------------------------------ clipboard actions
    def _copied(self, text, what):
        set_clipboard(text)
        preview = text if len(text) < 120 else text[:117] + "…"
        notify(f"Copied {what}", preview)

    def _do_copy_path(self, paths):
        self._copied("\n".join(paths), "path" if len(paths) == 1 else f"{len(paths)} paths")

    def _do_copy_name(self, paths):
        names = [os.path.basename(p.rstrip("/")) for p in paths]
        self._copied("\n".join(names), "name" if len(names) == 1 else f"{len(names)} names")

    def _do_copy_markdown(self, paths):
        links = [f"[{os.path.basename(p.rstrip('/'))}]({Gio.File.new_for_path(p).get_uri()})"
                 for p in paths]
        self._copied("\n".join(links),
                     "Markdown link" if len(links) == 1 else f"{len(links)} Markdown links")

    def _do_copy_contents(self, paths):
        path = paths[0]
        if os.path.getsize(path) > 5 * 1024 * 1024:
            notify("File is too large to copy", "The limit is 5 MB.", error=True)
            return
        with open(path, "rb") as fh:
            data = fh.read()
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            notify("Not a UTF-8 text file", os.path.basename(path), error=True)
            return
        set_clipboard(text)
        notify(f"Copied the contents of {os.path.basename(path)}",
               f"{len(text.splitlines())} lines")

    def _do_copy_pdftext(self, paths):
        proc = Gio.Subprocess.new(["pdftotext", "-layout", "-enc", "UTF-8", paths[0], "-"],
                                  Gio.SubprocessFlags.STDOUT_PIPE
                                  | Gio.SubprocessFlags.STDERR_SILENCE)
        name = os.path.basename(paths[0])

        def done(p, result):
            try:
                ok, out, _err = p.communicate_utf8_finish(result)
            except GLib.Error as exc:
                notify("Could not read the PDF", str(exc.message), error=True)
                return
            if not out or not out.strip():
                notify("No text found in the PDF", f"{name} may be a scan.", error=True)
                return
            set_clipboard(out)
            notify(f"Copied the text of {name}", f"{len(out.split())} words")

        proc.communicate_utf8_async(None, None, done)

    def _do_dir_paste(self, paths):
        folder = paths[0]
        cb = clipboard()
        formats = cb.get_formats()
        if formats.contain_mime_type("x-special/gnome-copied-files"):
            notify("The clipboard holds files", "Use the normal Paste for those.", error=True)
            return
        stamp = time.strftime("%Y-%m-%d %H-%M-%S")

        def unique(name):
            stem, ext = os.path.splitext(name)
            path, n = os.path.join(folder, name), 1
            while os.path.lexists(path):
                n += 1
                path = os.path.join(folder, f"{stem} ({n}){ext}")
            return path

        def record(path):
            batch = history.Batch(f"Paste as {os.path.basename(path)}")
            batch.add("create", out=path, sig=history.stat_sig(path))

        def got_text(c, result):
            try:
                text = c.read_text_finish(result)
            except GLib.Error:
                text = None
            if not text:
                notify("The clipboard is empty", "Nothing to paste.", error=True)
                return
            path = unique(f"Pasted text {stamp}.txt")
            with open(path, "x", encoding="utf-8") as fh:
                fh.write(text)
            record(path)
            notify("Pasted text as a file", os.path.basename(path))

        def got_texture(c, result):
            try:
                texture = c.read_texture_finish(result)
            except GLib.Error:
                texture = None
            if texture is None:
                c.read_text_async(None, got_text)
                return
            path = unique(f"Pasted image {stamp}.png")
            if not texture.save_to_png(path):
                notify("Could not save the image", error=True)
                return
            record(path)
            notify("Pasted image as a file", os.path.basename(path))

        if formats.contain_gtype(_gdk().Texture.__gtype__) or any(
                m.startswith("image/") for m in (formats.get_mime_types() or [])):
            cb.read_texture_async(None, got_texture)
        else:
            cb.read_text_async(None, got_text)
