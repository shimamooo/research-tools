"""Load the Nautilus extension with a stand-in Nautilus module and print the menus it builds.

Run with the system Python (the one Nautilus uses):  /usr/bin/python3 tests/test_extension.py
"""

import importlib.util
import os
import shutil
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = tempfile.mkdtemp(prefix="arc-ext-test-")
os.environ["XDG_DATA_HOME"] = os.path.join(WORK, "data")
os.environ["XDG_CONFIG_HOME"] = os.path.join(WORK, "config")
os.environ["XDG_CACHE_HOME"] = os.path.join(WORK, "cache")
app = os.path.join(WORK, "data", "advanced-right-click", "app")
os.makedirs(app)
os.symlink(os.path.join(ROOT, "advanced_right_click"), os.path.join(app, "advanced_right_click"))

import gi  # noqa: E402
from gi.repository import Gio  # noqa: E402

# --- stand-in for gi.repository.Nautilus (only what the extension uses) -----------------
fake = types.ModuleType("gi.repository.Nautilus")


class MenuProvider:
    pass


class Menu:
    def __init__(self):
        self.items = []

    def append_item(self, item):
        self.items.append(item)


class MenuItem:
    def __init__(self, name, label, tip="", icon=None):
        self.name, self.label, self.tip = name, label, tip
        self.submenu, self.handlers = None, []

    def set_submenu(self, menu):
        self.submenu = menu

    def connect(self, signal, cb, *args):
        assert signal == "activate"
        self.handlers.append((cb, args))

    def activate(self):
        for cb, args in self.handlers:
            cb(self, *args)


class FileInfo:
    def __init__(self, path, mime="", is_dir=False):
        self.path, self.mime, self.dir = path, mime, is_dir

    def get_location(self):
        return Gio.File.new_for_path(self.path)

    def get_activation_uri(self):
        return Gio.File.new_for_path(self.path).get_uri()

    def is_directory(self):
        return self.dir

    def get_mime_type(self):
        return self.mime


fake.MenuProvider, fake.Menu, fake.MenuItem = MenuProvider, Menu, MenuItem
sys.modules["gi.repository.Nautilus"] = fake

spec = importlib.util.spec_from_file_location(
    "arc_ext", os.path.join(ROOT, "extension", "advanced_right_click_nautilus.py"))
ext = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ext)

clip, launched, notes = [], [], []
ext.set_clipboard = clip.append
ext.notify = lambda summary, body="", error=False: notes.append(summary)
provider = ext.AdvancedRightClick()
provider._launch = lambda args: launched.append(args)


def tree(items, indent=""):
    lines = []
    for item in items:
        lines.append(f"{indent}{item.label}")
        if item.submenu:
            lines += tree(item.submenu.items, indent + "    ")
    return lines


def find(items, label_start):
    for item in items:
        if item.label.startswith(label_start):
            return item
        if item.submenu:
            hit = find(item.submenu.items, label_start)
            if hit:
                return hit
    return None


d = os.path.join(WORK, "files")
os.makedirs(d)
for name in ("IMG_1.HEIC", "IMG_2.HEIC", "IMG_3.HEIC", "logo.png", "clip.mov", "doc.pdf",
             "notes.md"):
    open(os.path.join(d, name), "w").write("hello\n")
F = lambda n, m="": FileInfo(os.path.join(d, n), m)  # noqa: E731

cases = {
    "3 HEIC photos + 1 PNG": [F("IMG_1.HEIC", "image/heif"), F("IMG_2.HEIC", "image/heif"),
                             F("IMG_3.HEIC", "image/heif"), F("logo.png", "image/png")],
    "one video": [F("clip.mov", "video/quicktime")],
    "one PDF": [F("doc.pdf", "application/pdf")],
    "one folder": [FileInfo(d, "inode/directory", True)],
}
failures = 0
for title, infos in cases.items():
    menu = provider.get_file_items(infos)
    print(f"\n### Right-click on {title}")
    print("\n".join(tree(menu)))
print("\n### Right-click on empty space in a folder")
bg = provider.get_background_items(FileInfo(d, "inode/directory", True))
print("\n".join(tree(bg)))

# Activation
menu = provider.get_file_items(cases["3 HEIC photos + 1 PNG"])
find(menu, "Convert to JPEG").activate()
ok = launched and launched[-1][0] == "img.jpeg" and len(launched[-1]) == 5
print("\nactivate Convert to JPEG →", launched[-1][:2], "…", "ok" if ok else "FAIL")
failures += not ok
find(menu, "Copy path").activate()
ok = clip[-1].count("\n") == 3
print("Copy path →", repr(clip[-1][:60]), "ok" if ok else "FAIL")
failures += not ok
find(menu, "Copy as Markdown").activate()
ok = clip[-1].startswith("[IMG_1.HEIC](file://")
print("Copy as Markdown →", repr(clip[-1].splitlines()[0]), "ok" if ok else "FAIL")
failures += not ok
menu = provider.get_file_items([F("notes.md", "text/markdown")])
find(menu, "Copy text contents").activate()
ok = clip[-1] == "hello\n"
print("Copy text contents →", repr(clip[-1]), "ok" if ok else "FAIL")
failures += not ok
trash_like = FileInfo("", "")
trash_like.get_location = lambda: Gio.File.new_for_uri("trash:///x")
trash_like.get_activation_uri = lambda: "trash:///x"
ok = provider.get_file_items([trash_like]) == []
print("non-local file → no menu", "ok" if ok else "FAIL")
failures += not ok

shutil.rmtree(WORK, ignore_errors=True)
print("\nAll extension checks passed" if not failures else f"\n{failures} FAILED")
sys.exit(1 if failures else 0)
