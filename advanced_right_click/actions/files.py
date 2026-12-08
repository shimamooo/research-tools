"""General file actions: batch rename, ZIP each, compare, checksums."""

from __future__ import annotations

import difflib
import hashlib
import os
import shutil
import subprocess
import time
import uuid
import zipfile

from ..job import Ctx, Skip, count, human_size, natural_key, split_name
from ..ui import Cancelled
from . import handler

STORED_EXT = {"jpg", "jpeg", "png", "heic", "heif", "webp", "avif", "gif", "mp4", "mov", "m4v",
              "mkv", "webm", "mp3", "m4a", "aac", "ogg", "opus", "flac", "zip", "gz", "tgz",
              "xz", "bz2", "7z", "rar", "zst", "docx", "xlsx", "pptx", "odt", "ods", "odp",
              "epub", "jar", "apk"}


# --------------------------------------------------------------------------- rename

NUMBERING = {"None": 0, "1, 2, 3 …": 1, "01, 02, 03 …": 2, "001, 002, 003 …": 3}
CASES = ["Unchanged", "lowercase", "UPPERCASE", "Title Case"]


def new_names(paths: list[str], *, name="", find="", replace="", prefix="", suffix="",
              digits=0, case="Unchanged") -> list[tuple[str, str]]:
    """[(old_path, new_path)] for the given rules (paths in natural order)."""
    out = []
    auto_digits = digits or (max(2, len(str(len(paths)))) if name and len(paths) > 1 else 0)
    for n, path in enumerate(paths, 1):
        folder, stem, ext = split_name(path)
        if name:
            stem = name
        if find:
            stem = stem.replace(find, replace)
        if case == "lowercase":
            stem, ext = stem.lower(), ext.lower()
        elif case == "UPPERCASE":
            stem, ext = stem.upper(), ext.upper()
        elif case == "Title Case":
            stem = stem.title()
        stem = f"{prefix}{stem}{suffix}"
        if auto_digits:
            stem = f"{stem} {n:0{auto_digits}d}" if stem else f"{n:0{auto_digits}d}"
        out.append((path, os.path.join(folder, stem + ext)))
    return out


def validate(pairs: list[tuple[str, str]]) -> str | None:
    olds = {o for o, _ in pairs}
    seen = set()
    for old, new in pairs:
        base = os.path.basename(new)
        if not base or base in (".", "..") or "/" in base or "\0" in base:
            return f"“{base}” is not a valid name."
        if len(base.encode()) > 255:
            return f"“{base[:40]}…” is too long."
        if new in seen:
            return f"Two files would both be called “{base}”. Try numbering."
        seen.add(new)
        if new != old and os.path.lexists(new) and new not in olds:
            # Allow case-only renames on case-insensitive drives.
            if not (os.path.normcase(new) == os.path.normcase(old)
                    or os.path.samefile(new, old)):
                return f"“{base}” already exists in that folder."
    return None


@handler("file.rename")
def batch_rename(ctx: Ctx, files: list[str]):
    files = sorted(files, key=natural_key)
    keys = ["name", "find", "replace", "prefix", "suffix", "number", "case"]
    if any(k in ctx.options for k in keys):
        values = [ctx.options.get(k, "") for k in keys]
    elif ctx.ui.gui:
        values = ctx.ui.forms(
            f"Rename {count(len(files), 'item')}. Leave fields empty to skip them.\n"
            "Numbering is added at the end of the name, e.g. “Holiday 01”.",
            [("entry", "New name (replaces the whole name)"), ("entry", "Find text"),
             ("entry", "Replace with"), ("entry", "Add before"), ("entry", "Add after"),
             ("combo", "Numbering", list(NUMBERING)), ("combo", "Letter case", CASES)])
    else:
        ctx.ui.error("Give rename rules, e.g. -o find=IMG_ -o replace=Holiday_")
        return
    name, find, replace, prefix, suffix, number, case = values
    digits = NUMBERING.get(number, 0)
    if number and number.isdigit():  # CLI: number=01 → 2 digits
        digits = len(number)
    pairs = new_names(files, name=name.strip(), find=find, replace=replace, prefix=prefix,
                      suffix=suffix, digits=digits, case=case or "Unchanged")
    changes = [(o, n) for o, n in pairs if o != n]
    if not changes:
        ctx.ui.info("Those rules do not change any names.")
        return
    problem = validate(pairs)
    if problem:
        ctx.ui.error(problem)
        return
    if ctx.ui.gui:
        rows = [[os.path.basename(o), os.path.basename(n)] for o, n in changes]
        picked = ctx.ui.table(f"Rename {count(len(changes), 'item')}?", ["Current name", "New name"],
                              rows, ok="Rename", width=760)
        if picked is None:
            raise Cancelled

    # Two steps (old → temporary → new) so swaps and case-only changes work.
    temps = []
    try:
        for old, new in changes:
            tmp = os.path.join(os.path.dirname(old), f".arc-rename-{uuid.uuid4().hex[:10]}")
            os.rename(old, tmp)
            temps.append((old, tmp, new))
        for old, tmp, new in temps:
            if os.path.lexists(new):
                raise FileExistsError(f"{os.path.basename(new)} appeared while renaming")
            os.rename(tmp, new)
            ctx.record_move(old, new)
            ctx.result.done.append(new)
    except OSError as exc:
        for old, tmp, _new in temps:  # put back anything still under a temporary name
            if os.path.lexists(tmp) and not os.path.lexists(old):
                os.rename(tmp, old)
        ctx.result.failed.append((changes[0][0], str(exc)))
    ctx.report(f"Renamed {count(len(ctx.result.done), 'item')}")


# --------------------------------------------------------------------------- zip

def zip_item(path: str, dest_tmp: str, progress, stop) -> None:
    parent = os.path.dirname(path.rstrip("/"))
    entries = []
    if os.path.isdir(path):
        for root, dirs, names in os.walk(path):
            dirs.sort()
            rel_root = os.path.relpath(root, parent)
            if not names and not dirs:
                entries.append((root, rel_root + "/", True))
            for name in sorted(names):
                full = os.path.join(root, name)
                if os.path.isfile(full):
                    entries.append((full, os.path.join(rel_root, name), False))
    else:
        entries.append((path, os.path.basename(path), False))
    total = sum(os.path.getsize(p) for p, _a, is_dir in entries if not is_dir) or 1
    done = 0
    with zipfile.ZipFile(dest_tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=6,
                         allowZip64=True) as zf:
        for full, arc, is_dir in entries:
            if stop():
                raise Cancelled
            if is_dir:
                zf.writestr(zipfile.ZipInfo.from_file(full, arc), "")
                continue
            ext = arc.rsplit(".", 1)[-1].lower() if "." in arc else ""
            method = zipfile.ZIP_STORED if ext in STORED_EXT else zipfile.ZIP_DEFLATED
            zf.write(full, arc, compress_type=method)
            done += os.path.getsize(full)
            progress(done / total)


@handler("file.zip-each")
def zip_each(ctx: Ctx, files: list[str]):
    made = []

    def one(path, progress):
        if os.path.islink(path):
            raise Skip("symbolic link")
        folder, stem, _ext = split_name(path.rstrip("/"))
        dest = ctx.unique(os.path.join(folder, f"{stem}.zip"))
        with ctx.temp_for(dest) as tmp:
            zip_item(path, tmp, progress, ctx.stop_requested)
            ctx.commit_new(tmp, dest)
        made.append(dest)

    ctx.each(files, one, verb="Compressing")
    size = sum(os.path.getsize(m) for m in made if os.path.exists(m))
    ctx.report(f"Created {count(len(made), 'ZIP file')}", human_size(size))


# --------------------------------------------------------------------------- compare & hash

def sha256(path: str, stop=lambda: False, progress=lambda f: None) -> str:
    h = hashlib.sha256()
    size = os.path.getsize(path) or 1
    done = 0
    with open(path, "rb") as fh:
        while chunk := fh.read(4 * 1024 * 1024):
            if stop():
                raise Cancelled
            h.update(chunk)
            done += len(chunk)
            progress(done / size)
    return h.hexdigest()


def _read_text(path: str, limit: int = 5 * 1024 * 1024):
    if os.path.getsize(path) > limit:
        return None
    with open(path, "rb") as fh:
        data = fh.read()
    if b"\0" in data[:8192]:
        return None
    for enc in ("utf-8", "utf-16"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return None


def _describe(path: str) -> list[str]:
    st = os.stat(path)
    lines = [f"  Size:      {human_size(st.st_size)} ({st.st_size:,} bytes)",
             f"  Modified:  {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(st.st_mtime))}"]
    try:
        from .images import load
        loaded = load(path)
        lines.append(f"  Image:     {loaded.img.width} × {loaded.img.height} px, {loaded.fmt}")
    except Exception:  # noqa: BLE001 - not an image
        pass
    return lines


@handler("file.compare")
def compare(ctx: Ctx, files: list[str]):
    a, b = files[:2]
    text_a, text_b = _read_text(a), _read_text(b)
    if text_a is not None and text_b is not None and shutil.which("meld") and ctx.ui.gui:
        subprocess.Popen(["meld", a, b], start_new_session=True)
        return
    same_size = os.path.getsize(a) == os.path.getsize(b)
    ha, hb = sha256(a), sha256(b)
    name_a, name_b = os.path.basename(a), os.path.basename(b)
    if a != b and os.path.dirname(a) != os.path.dirname(b):
        name_a, name_b = a, b
    if ha == hb:
        verdict = "The two files are IDENTICAL (same content, byte for byte)."
    elif same_size:
        verdict = "The files are the same size but their content DIFFERS."
    else:
        verdict = "The files are DIFFERENT."
    out = [verdict, "", f"A: {name_a}", *_describe(a), f"  SHA-256:   {ha}", "",
           f"B: {name_b}", *_describe(b), f"  SHA-256:   {hb}"]
    if ha != hb and text_a is not None and text_b is not None:
        diff = list(difflib.unified_diff(text_a.splitlines(), text_b.splitlines(),
                                         fromfile=f"A: {name_a}", tofile=f"B: {name_b}",
                                         lineterm="", n=2))
        out += ["", "Differences (- only in A, + only in B):", ""]
        out += diff[:4000] if diff else ["(only whitespace or line endings differ)"]
        if len(diff) > 4000:
            out.append(f"… {len(diff) - 4000} more lines")
    ctx.ui.text_info("\n".join(out), width=900, height=600)


@handler("file.checksum")
def checksums(ctx: Ctx, files: list[str]):
    files = sorted(files, key=natural_key)
    sums = {}

    def one(path, progress):
        if os.path.isdir(path):
            raise Skip("folder")
        sums[path] = sha256(path, ctx.stop_requested, progress)

    ctx.each(files, one, verb="Hashing")
    if not sums:
        return
    folder = os.path.commonpath(list(sums)) if len(sums) > 1 else os.path.dirname(files[0])
    if os.path.isfile(folder):
        folder = os.path.dirname(folder)
    lines = [f"{sums[p]}  {os.path.relpath(p, folder)}" for p in files if p in sums]
    ctx.ui.text_info("SHA-256 checksums (same format as `sha256sum`):\n\n" + "\n".join(lines),
                     width=900)
