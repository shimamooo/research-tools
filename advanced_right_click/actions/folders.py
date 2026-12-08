"""Folder actions: largest files, duplicates, organize by type/month, new files."""

from __future__ import annotations

import hashlib
import os
import stat
import subprocess
import time
import urllib.parse
from collections import defaultdict

from .. import catalog, history
from ..job import Ctx, count, human_size
from ..ui import Cancelled
from . import handler

MAX_ENTRIES = 200_000


def walk_files(root: str, stop, hidden: bool = False):
    """Yield (path, size) under root, skipping hidden items and symlinks."""
    n = 0
    for folder, dirs, names in os.walk(root):
        if stop():
            raise Cancelled
        if not hidden:
            dirs[:] = [d for d in dirs if not d.startswith(".")]
        dirs.sort()
        for name in names:
            if not hidden and name.startswith("."):
                continue
            path = os.path.join(folder, name)
            try:
                st = os.lstat(path)
            except OSError:
                continue
            if not stat.S_ISREG(st.st_mode):
                continue
            n += 1
            if n > MAX_ENTRIES:
                return
            yield path, st.st_size


def reveal(path: str) -> None:
    uri = "file://" + urllib.parse.quote(path)
    try:
        subprocess.Popen(["gdbus", "call", "--session", "--dest", "org.freedesktop.FileManager1",
                          "--object-path", "/org/freedesktop/FileManager1", "--method",
                          "org.freedesktop.FileManager1.ShowItems", f"['{uri}']", ""],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        subprocess.Popen(["nautilus", "--select", uri])


def _folder(ctx: Ctx, files: list[str]) -> str:
    folder = files[0]
    if not os.path.isdir(folder):
        raise ValueError(f"{folder} is not a folder")
    return folder


@handler("dir.largest")
def largest(ctx: Ctx, files: list[str]):
    root = _folder(ctx, files)
    with ctx.ui.progress(f"Scanning {os.path.basename(root)}…") as prog:
        prog.set(0.5)
        entries = sorted(walk_files(root, lambda: prog.cancelled), key=lambda e: -e[1])
    top = entries[:100]
    if not top:
        ctx.ui.info("This folder has no files.")
        return
    total = sum(s for _p, s in entries)
    rows = [[human_size(s), os.path.basename(p), os.path.relpath(os.path.dirname(p), root)]
            for p, s in top]
    picked = ctx.ui.table(
        f"The {len(top)} largest of {len(entries):,} files ({human_size(total)} in total). "
        "Select one and press “Show” to open its folder.",
        ["Size", "Name", "Folder"], rows, ok="Show", width=900, height=640)
    if picked:
        reveal(top[picked[0]][0])


def _quick_hash(path: str, size: int) -> str:
    """Whole content for small files; first and last 64 KB for big ones."""
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        if size <= 131072:
            h.update(fh.read())
        else:
            h.update(fh.read(65536))
            fh.seek(-65536, os.SEEK_END)
            h.update(fh.read(65536))
    return h.hexdigest()


def _full_hash(path: str, stop) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while chunk := fh.read(4 * 1024 * 1024):
            if stop():
                raise Cancelled
            h.update(chunk)
    return h.hexdigest()


def find_duplicates(root: str, stop, progress=lambda f, t: None) -> list[list[str]]:
    by_size = defaultdict(list)
    for path, size in walk_files(root, stop):
        if size > 0:
            by_size[size].append(path)
    candidates = [(s, ps) for s, ps in by_size.items() if len(ps) > 1]
    groups = []
    total = sum(len(ps) for _s, ps in candidates) or 1
    done = 0
    for size, paths in candidates:
        by_quick = defaultdict(list)
        for p in paths:
            try:
                by_quick[_quick_hash(p, size)].append(p)
            except OSError:
                pass
            done += 1
            progress(done / total, os.path.basename(p))
        for same in by_quick.values():
            if len(same) < 2:
                continue
            by_full = defaultdict(list)
            for p in same:
                try:
                    by_full[_full_hash(p, stop) if size > 131072 else "small"].append(p)
                except OSError:
                    pass
            groups += [g for g in by_full.values() if len(g) > 1]
    for g in groups:  # keep the oldest copy (then the shortest path) first
        g.sort(key=lambda p: (os.path.getmtime(p), len(p), p))
    groups.sort(key=lambda g: -os.path.getsize(g[0]))
    return groups


@handler("dir.dupes")
def duplicates(ctx: Ctx, files: list[str]):
    root = _folder(ctx, files)
    with ctx.ui.progress(f"Looking for duplicates in {os.path.basename(root)}…") as prog:
        groups = find_duplicates(root, lambda: prog.cancelled,
                                 lambda f, name: prog.set(f, f"Comparing {name}"))
        if prog.cancelled:
            return
    if not groups:
        ctx.ui.info("No duplicate files found.")
        return
    rows, paths, checked = [], [], set()
    wasted = 0
    for gi, group in enumerate(groups, 1):
        size = os.path.getsize(group[0])
        wasted += size * (len(group) - 1)
        for i, p in enumerate(group):
            if i:
                checked.add(len(rows))
            rows.append([str(gi), human_size(size), "keep" if i == 0 else "copy",
                         os.path.relpath(p, root)])
            paths.append(p)
    picked = ctx.ui.table(
        f"{count(len(groups), 'group')} of identical files; {human_size(wasted)} could be freed.\n"
        "Checked files will be moved to the Trash (the oldest copy in each group is unchecked).",
        ["Group", "Size", "", "File"], rows, checklist=True, checked=checked,
        ok="Move checked to Trash", width=960, height=640)
    if not picked:
        return
    # Never trash every copy of a group.
    by_group = defaultdict(list)
    for idx in picked:
        by_group[rows[idx][0]].append(idx)
    for gi, idxs in by_group.items():
        if len(idxs) == sum(1 for r in rows if r[0] == gi):
            idxs.pop(0)
    trashed = 0
    for idxs in by_group.values():
        for idx in idxs:
            try:
                history.trash(paths[idx])
                ctx.batch.add("trashed", src=paths[idx], out=None)
                trashed += 1
            except OSError as exc:
                ctx.result.failed.append((paths[idx], str(exc)))
    ctx.report(f"Moved {count(trashed, 'duplicate')} to the Trash")


TYPE_FOLDERS = [
    ("Images", catalog.EXT["image"] | {"svg", "psd", "xcf", "ico", "raw", "cr2", "cr3", "nef",
                                        "arw", "dng", "raf", "orf", "rw2", "jxl"}),
    ("Videos", catalog.EXT["video"]),
    ("Audio", catalog.EXT["audio"] | {"mid", "midi"}),
    ("Documents", catalog.EXT["pdf"] | catalog.EXT["office"] | {
        "txt", "md", "markdown", "rtf", "epub", "mobi", "csv", "tsv", "odg", "key", "numbers",
        "tex", "djvu", "xps"}),
    ("Archives", {"zip", "tar", "gz", "tgz", "bz2", "xz", "txz", "zst", "7z", "rar", "deb",
                  "rpm", "iso", "dmg", "appimage", "snap", "flatpak", "jar", "apk"}),
    ("Code", catalog.EXT["text"] - {"txt", "md", "markdown", "csv", "tsv", "svg", "log"}),
]
PARTIAL = {"part", "crdownload", "partial", "download", "tmp"}


def _organize(ctx: Ctx, root: str, folder_for, describe: str):
    plan = defaultdict(list)
    for name in sorted(os.listdir(root)):
        path = os.path.join(root, name)
        if name.startswith(".") or os.path.islink(path) or not os.path.isfile(path):
            continue
        if catalog.ext_of(name) in PARTIAL:
            continue
        sub = folder_for(path)
        if sub:
            plan[sub].append(path)
    if not plan:
        ctx.ui.info("There are no loose files to organize here.")
        return
    total = sum(len(v) for v in plan.values())
    summary = "\n".join(f"  {sub}/  ← {count(len(v), 'file')}" for sub, v in sorted(plan.items()))
    if ctx.ui.question(f"Move {count(total, 'file')} into {describe}?\n\n{summary}\n\n"
                       "You can undo this afterwards.", ok="Organize") != "ok":
        raise Cancelled
    moved = 0
    for sub, paths in sorted(plan.items()):
        dest_dir = os.path.join(root, sub)
        if not os.path.isdir(dest_dir):
            if os.path.lexists(dest_dir):
                ctx.result.failed.append((dest_dir, "a file has the folder's name"))
                continue
            os.mkdir(dest_dir)
            ctx.record_mkdir(dest_dir)
        for path in paths:
            dest = ctx.unique(os.path.join(dest_dir, os.path.basename(path)))
            try:
                os.rename(path, dest)
                ctx.record_move(path, dest)
                moved += 1
            except OSError as exc:
                ctx.result.failed.append((path, str(exc)))
    ctx.report(f"Organized {count(moved, 'file')}", f"into {count(len(plan), 'folder')}")


@handler("dir.by-type")
def by_type(ctx: Ctx, files: list[str]):
    root = _folder(ctx, files)
    existing = {name for name, _ in TYPE_FOLDERS} | {"Other"}

    def folder_for(path):
        ext = catalog.ext_of(path)
        for name, exts in TYPE_FOLDERS:
            if ext in exts:
                return name
        return "Other" if os.path.basename(path) not in existing else None

    _organize(ctx, root, folder_for, "folders by type")


def photo_date(path: str) -> float | None:
    if catalog.ext_of(path) not in catalog.EXT["image"]:
        return None
    try:
        from PIL import Image

        from . import images  # noqa: F401 - registers the HEIC opener

        with Image.open(path) as im:
            exif = im.getexif()
            raw = exif.get_ifd(0x8769).get(0x9003) or exif.get(0x0132)
        if raw:
            return time.mktime(time.strptime(str(raw).strip()[:19], "%Y:%m:%d %H:%M:%S"))
    except Exception:  # noqa: BLE001 - fall back to the file date
        return None
    return None


@handler("dir.by-month")
def by_month(ctx: Ctx, files: list[str]):
    root = _folder(ctx, files)

    def folder_for(path):
        stamp = photo_date(path) or os.path.getmtime(path)
        return time.strftime("%Y-%m", time.localtime(stamp))

    _organize(ctx, root, folder_for, "one folder per month (photo date, else modified date)")


def _new_file(ctx: Ctx, files: list[str], default: str, content: str):
    root = _folder(ctx, files)
    name = ctx.opt("name", lambda: ctx.ui.entry("File name:", default), default).strip()
    if not name or "/" in name or name in (".", ".."):
        if name:
            ctx.ui.error(f"“{name}” is not a valid file name.")
        return
    dest = ctx.unique(os.path.join(root, name))
    with open(dest, "x", encoding="utf-8") as fh:
        fh.write(content.replace("{title}", os.path.splitext(os.path.basename(dest))[0]))
    ctx.batch.add("create", out=dest, sig=history.stat_sig(dest))
    reveal(dest)


@handler("dir.new-text")
def new_text(ctx: Ctx, files: list[str]):
    _new_file(ctx, files, "New text file.txt", "")


@handler("dir.new-md")
def new_markdown(ctx: Ctx, files: list[str]):
    _new_file(ctx, files, "Notes.md", "# {title}\n\n")
