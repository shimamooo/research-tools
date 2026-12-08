"""The action catalog: what each menu item is called and which selections it applies to.

This module is imported by the Nautilus extension, which runs inside the file manager's
own Python, so it must use the standard library only and stay fast.
"""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field

# --------------------------------------------------------------------------- file kinds

EXT = {
    "heic": {"heic", "heif", "hif"},
    "jpeg": {"jpg", "jpeg", "jpe", "jfif"},
    "png": {"png"},
    "webp": {"webp"},
    "avif": {"avif"},
    "image": {"heic", "heif", "hif", "jpg", "jpeg", "jpe", "jfif", "png", "webp", "avif",
              "tif", "tiff", "bmp", "gif"},
    "pdf": {"pdf"},
    "video": {"mp4", "m4v", "mov", "mkv", "webm", "avi", "wmv", "flv", "mpg", "mpeg", "3gp",
              "ts", "mts", "m2ts", "ogv"},
    "audio": {"mp3", "m4a", "aac", "wav", "flac", "ogg", "oga", "opus", "wma", "aif", "aiff",
              "caf", "alac"},
    "office": {"doc", "docx", "odt", "rtf", "ppt", "pptx", "odp", "xls", "xlsx", "ods", "pages"},
    "text": {"txt", "md", "markdown", "rst", "csv", "tsv", "json", "jsonl", "yaml", "yml", "toml",
             "ini", "cfg", "conf", "xml", "html", "htm", "css", "scss", "js", "mjs", "cjs", "ts",
             "tsx", "jsx", "py", "rb", "go", "rs", "c", "h", "cc", "cpp", "hpp", "java", "kt",
             "swift", "m", "cs", "php", "pl", "lua", "r", "sql", "sh", "bash", "zsh", "fish",
             "ps1", "bat", "log", "tex", "srt", "vtt", "env", "gitignore", "dockerfile",
             "makefile", "properties", "gradle", "vue", "svelte", "dart", "scala", "hs", "ex",
             "exs", "erl", "clj", "nix", "lock", "patch", "diff", "svg"},
}
TEXT_NAMES = {"makefile", "dockerfile", "readme", "license", "changelog", ".gitignore", ".env",
              ".bashrc", ".profile", ".zshrc", ".editorconfig"}
TEXT_MIMES = {"application/json", "application/xml", "application/javascript",
              "application/x-shellscript", "application/toml", "application/x-yaml",
              "application/sql", "application/x-desktop", "image/svg+xml"}
# "ts" is both TypeScript and MPEG transport stream; trust the MIME type when we have one.
AMBIGUOUS = {"ts"}


def ext_of(name: str) -> str:
    base = os.path.basename(name).lower()
    if "." not in base.lstrip("."):
        return base.lstrip(".") if base.startswith(".") else ""
    return base.rsplit(".", 1)[1]


@dataclass(frozen=True)
class Item:
    path: str
    is_dir: bool = False
    mime: str = ""

    @property
    def name(self) -> str:
        return os.path.basename(self.path.rstrip("/")) or self.path

    @property
    def ext(self) -> str:
        return "" if self.is_dir else ext_of(self.name)


def item_from_path(path: str) -> Item:
    return Item(path=os.path.abspath(path), is_dir=os.path.isdir(path))


def kinds_of(item: Item) -> set[str]:
    if item.is_dir:
        return {"folder", "any"}
    kinds = {"file", "any"}
    ext, mime = item.ext, item.mime or ""
    for kind, exts in EXT.items():
        if ext in exts:
            if ext in AMBIGUOUS and mime:
                if kind == "video" and not mime.startswith("video/"):
                    continue
                if kind == "text" and mime.startswith("video/"):
                    continue
            kinds.add(kind)
    if mime.startswith("text/") or mime in TEXT_MIMES or item.name.lower() in TEXT_NAMES:
        kinds.add("text")
    if mime.startswith("image/") and ext in EXT["image"]:
        kinds.add("image")
    return kinds


# --------------------------------------------------------------------------- actions

CATEGORIES = ["Images", "Documents", "Video & Audio", "Files", "Copy", "Folder"]


@dataclass(frozen=True)
class Action:
    id: str
    label: str
    category: str
    accepts: frozenset = frozenset({"file"})  # item kinds this action processes
    min_count: int = 1
    max_count: int | None = None
    strict: bool = False          # the whole selection must be accepted, not just part of it
    skip_ext: frozenset = frozenset()  # files already in the target format are left out
    needs: tuple = ()             # external programs that must be installed
    inprocess: bool = False       # handled inside the file manager (clipboard actions)
    background: bool = False      # also offered when right-clicking empty space in a folder
    files_menu: bool = True       # offered when right-clicking selected items
    tip: str = ""
    count_label: bool = True      # append "(12 files)" for multi-selections
    custom: str = ""              # name of an extra rule in RULES


def A(id, label, category, accepts=("file",), **kw) -> Action:
    for key in ("skip_ext",):
        if key in kw:
            kw[key] = frozenset(kw[key])
    return Action(id=id, label=label, category=category, accepts=frozenset(accepts), **kw)


IMG = ("image",)
ACTIONS: list[Action] = [
    # Images
    A("img.jpeg", "Convert to JPEG", "Images", IMG, skip_ext=EXT["jpeg"],
      tip="Replace the selected images with JPEG versions"),
    A("img.png", "Convert to PNG", "Images", IMG, skip_ext=EXT["png"],
      tip="Replace the selected images with PNG versions"),
    A("img.webp", "Convert to WebP", "Images", IMG, skip_ext=EXT["webp"]),
    A("img.heic", "Convert to HEIC", "Images", IMG, skip_ext=EXT["heic"]),
    A("img.avif", "Convert to AVIF", "Images", IMG, skip_ext=EXT["avif"]),
    A("img.resize", "Resize…", "Images", IMG, tip="Shrink to a maximum width/height"),
    A("img.rotate-right", "Rotate right", "Images", IMG),
    A("img.rotate-left", "Rotate left", "Images", IMG),
    A("img.strip", "Remove metadata (GPS, camera info)", "Images", IMG,
      tip="Remove EXIF/GPS data; keeps the colour profile"),
    A("img.fit", "Shrink to a file size…", "Images", IMG,
      tip="Save as JPEG under a chosen size"),
    A("img.upload", "Prepare for upload", "Images", IMG,
      tip="JPEG, max 1600 px, metadata removed"),
    A("img.sheet", "Create contact sheet", "Images", IMG, min_count=2, max_count=200),
    A("shot.annotate", "Annotate…", "Images", IMG, max_count=8, custom="screenshot",
      tip="Open in the Advanced Screenshot editor (arrows, text, blur, crop…)"),
    A("shot.pin", "Pin to screen", "Images", IMG, max_count=8, custom="screenshot",
      tip="Keep the image floating above other windows"),
    # Documents
    A("pdf.combine", "Combine into PDF", "Documents", ("image", "pdf"), custom="combine",
      tip="Images and PDFs, in filename order"),
    A("doc.pdf", "Convert to PDF", "Documents", ("office",), needs=("soffice",)),
    A("pdf.images", "Export pages as images…", "Documents", ("pdf",), needs=("pdftoppm",)),
    A("pdf.split", "Split into single pages", "Documents", ("pdf",)),
    A("pdf.extract", "Extract pages…", "Documents", ("pdf",)),
    A("pdf.rotate", "Rotate pages right", "Documents", ("pdf",)),
    A("pdf.compress", "Compress PDF", "Documents", ("pdf",), needs=("gs",)),
    A("pdf.text", "Save text as .txt", "Documents", ("pdf",), needs=("pdftotext",)),
    # Video & audio
    A("vid.mp4", "Convert to MP4", "Video & Audio", ("video",), skip_ext={"mp4"},
      needs=("ffmpeg", "ffprobe")),
    A("vid.compress", "Compress video", "Video & Audio", ("video",), needs=("ffmpeg", "ffprobe"),
      tip="H.264 MP4, at most 1080p"),
    A("vid.audio", "Extract audio", "Video & Audio", ("video",), needs=("ffmpeg", "ffprobe")),
    A("vid.mute", "Make a copy without sound", "Video & Audio", ("video",),
      needs=("ffmpeg", "ffprobe")),
    A("vid.gif", "Create GIF", "Video & Audio", ("video",), needs=("ffmpeg", "ffprobe")),
    A("av.trim", "Trim…", "Video & Audio", ("video", "audio"), needs=("ffmpeg", "ffprobe")),
    A("aud.mp3", "Convert to MP3", "Video & Audio", ("audio",), skip_ext={"mp3"},
      needs=("ffmpeg", "ffprobe")),
    A("aud.m4a", "Convert to M4A (AAC)", "Video & Audio", ("audio",), skip_ext={"m4a"},
      needs=("ffmpeg", "ffprobe")),
    # Files
    A("file.rename", "Batch rename…", "Files", ("any",)),
    A("file.zip-each", "Compress each to ZIP", "Files", ("any",)),
    A("file.compare", "Compare two files", "Files", ("file",), min_count=2, max_count=2,
      strict=True, count_label=False),
    A("file.checksum", "Show checksums (SHA-256)", "Files", ("file",)),
    # Copy (runs inside Nautilus so the clipboard survives)
    A("copy.path", "Copy path", "Copy", ("any",), inprocess=True),
    A("copy.name", "Copy name", "Copy", ("any",), inprocess=True),
    A("copy.markdown", "Copy as Markdown link", "Copy", ("any",), inprocess=True),
    A("copy.contents", "Copy text contents", "Copy", ("text",), inprocess=True, max_count=1),
    A("copy.pdftext", "Copy text from PDF", "Copy", ("pdf",), inprocess=True, max_count=1,
      needs=("pdftotext",)),
    # Folder (one selected folder, or the open folder when clicking empty space)
    A("dir.largest", "Find largest files", "Folder", ("folder",), max_count=1, strict=True,
      background=True, count_label=False),
    A("dir.dupes", "Find duplicate files", "Folder", ("folder",), max_count=1, strict=True,
      background=True, count_label=False),
    A("dir.by-type", "Organize by file type", "Folder", ("folder",), max_count=1, strict=True,
      background=True, count_label=False),
    A("dir.by-month", "Organize by month", "Folder", ("folder",), max_count=1, strict=True,
      background=True, count_label=False),
    A("dir.new-text", "New text file…", "Folder", ("folder",), max_count=1, strict=True,
      background=True, files_menu=False, count_label=False),
    A("dir.new-md", "New Markdown file…", "Folder", ("folder",), max_count=1, strict=True,
      background=True, files_menu=False, count_label=False),
    A("dir.paste", "Paste clipboard as file", "Folder", ("folder",), max_count=1, strict=True,
      background=True, files_menu=False, inprocess=True, count_label=False),
]
BY_ID = {a.id: a for a in ACTIONS}

# Actions that take no selection.
UTILITY = {"undo": "Undo last action", "settings": "Settings…"}

NOUNS = {"image": "images", "pdf": "PDFs", "video": "videos", "audio": "files",
         "office": "documents", "text": "files", "folder": "folders"}


def _rule_combine(eligible: list[Item]) -> bool:
    # One image becomes a PDF; PDFs only make sense to combine when there are two or more.
    return any("image" in kinds_of(i) for i in eligible) or len(eligible) >= 2


_screenshot_ready: list = []


def _rule_screenshot(_chosen) -> bool:
    """The screenshot tool is installed (its launcher and GTK's cairo bindings exist)."""
    if not _screenshot_ready:
        import glob

        from . import config
        launcher = os.path.join(config.DATA_DIR, "bin", "advanced-screenshot")
        _screenshot_ready.append(os.path.exists(launcher) and bool(
            glob.glob("/usr/lib/python3/dist-packages/gi/_gi_cairo*.so")))
    return _screenshot_ready[0]


RULES = {"combine": _rule_combine, "screenshot": _rule_screenshot}

_which_cache: dict[str, bool] = {}


def have(program: str) -> bool:
    if program not in _which_cache:
        _which_cache[program] = shutil.which(program) is not None
    return _which_cache[program]


def eligible(action: Action, items: list[Item]) -> list[Item] | None:
    """The items the action would process, or None when it should not be shown."""
    if not items or not all(have(p) for p in action.needs):
        return None
    chosen = []
    for item in items:
        kinds = kinds_of(item)
        if not (kinds & action.accepts):
            if action.strict:
                return None
            continue
        if action.skip_ext and item.ext in action.skip_ext:
            continue
        chosen.append(item)
    if len(chosen) < action.min_count:
        return None
    if action.max_count is not None and len(chosen) > action.max_count:
        return None
    if action.custom and not RULES[action.custom](chosen):
        return None
    return chosen


def menu_label(action: Action, chosen: list[Item], selected: int) -> str:
    n = len(chosen)
    if not action.count_label or (n == 1 and selected == 1):
        return action.label
    noun = "items" if "any" in action.accepts else "files"
    if len(action.accepts) == 1:
        noun = NOUNS.get(next(iter(action.accepts)), noun)
    if n == 1:
        noun = noun[:-1] if noun.endswith("s") else noun
    return f"{action.label} ({n} {noun})"


def plan_menu(items: list[Item], background: bool = False):
    """Return [(category, [(action, chosen_items, label)])] for the given selection."""
    out = []
    for category in CATEGORIES:
        entries = []
        for action in ACTIONS:
            if action.category != category:
                continue
            if background and not action.background:
                continue
            if not background and not action.files_menu:
                continue
            chosen = eligible(action, items)
            if chosen is None:
                continue
            label = action.label if background else menu_label(action, chosen, len(items))
            entries.append((action, chosen, label))
        if entries:
            out.append((category, entries))
    return out
