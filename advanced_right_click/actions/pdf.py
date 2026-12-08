"""PDF and document actions (pypdf, Ghostscript, Poppler, LibreOffice)."""

from __future__ import annotations

import glob
import io
import os
import re
import shutil
import subprocess
import tempfile

from pypdf import PdfReader, PdfWriter

from .. import config
from ..job import Ctx, Skip, count, human_size, natural_key, split_name
from . import handler


def _reader(path: str) -> PdfReader:
    reader = PdfReader(path)
    if reader.is_encrypted:
        try:
            if not reader.decrypt(""):
                raise Skip("password-protected PDF")
        except Exception:  # noqa: BLE001
            raise Skip("password-protected PDF")
    return reader


def _stem(path: str) -> str:
    return split_name(path)[1]


@handler("pdf.combine")
def combine(ctx: Ctx, files: list[str]):
    from .images import image_pdf_page

    files = sorted(files, key=natural_key)
    folder = os.path.dirname(files[0])
    default = _stem(files[0]) if len(files) == 1 else "Combined"
    name = ctx.opt("name", lambda: ctx.ui.entry("Name of the new PDF:", default), default)
    name = (name or default).strip().replace("/", "-")
    if not name.lower().endswith(".pdf"):
        name += ".pdf"
    dest = ctx.unique(os.path.join(folder, name))
    writer = PdfWriter()

    def one(path, _progress):
        if path.lower().endswith(".pdf"):
            writer.append(_reader(path))
        else:
            writer.append(io.BytesIO(image_pdf_page(path)))

    ctx.each(files, one, verb="Adding")
    if ctx.cancelled or not ctx.result.done:
        ctx.report("No PDF was created")
        return
    with ctx.temp_for(dest) as tmp:
        with open(tmp, "wb") as fh:
            writer.write(fh)
        ctx.commit_new(tmp, dest)
    pages = len(writer.pages)
    ctx.report(f"Created {os.path.basename(dest)}",
               f"{count(pages, 'page')} from {count(len(ctx.result.done), 'file')}")


@handler("pdf.split")
def split(ctx: Ctx, files: list[str]):
    made = []

    def one(path, progress):
        reader = _reader(path)
        total = len(reader.pages)
        if total < 2:
            raise Skip("only one page")
        out_dir = ctx.unique(os.path.join(os.path.dirname(path), f"{_stem(path)} pages"))
        with ctx.temp_for(out_dir) as tmp_dir:
            os.makedirs(tmp_dir)
            width = max(2, len(str(total)))
            for i, page in enumerate(reader.pages, 1):
                writer = PdfWriter()
                writer.add_page(page)
                with open(os.path.join(tmp_dir, f"{_stem(path)} - page {i:0{width}d}.pdf"),
                          "wb") as fh:
                    writer.write(fh)
                progress(i / total)
            ctx.commit_new(tmp_dir, out_dir)
        made.append(out_dir)

    ctx.each(files, one, verb="Splitting")
    ctx.report(f"Split {count(len(made), 'PDF')} into pages",
               "\n".join(f"→ {os.path.basename(d)}/" for d in made[:5]))


def parse_ranges(spec: str, total: int) -> list[int]:
    """'1-3, 5, 8-' → zero-based page indexes, in the order given."""
    pages: list[int] = []
    for part in re.split(r"[,\s;]+", spec.strip()):
        if not part:
            continue
        m = re.fullmatch(r"(\d*)\s*-\s*(\d*)|(\d+)", part)
        if not m:
            raise ValueError(part)
        if m.group(3):
            a = b = int(m.group(3))
        else:
            a = int(m.group(1)) if m.group(1) else 1
            b = int(m.group(2)) if m.group(2) else total
        if a < 1 or b > total or a > b:
            raise ValueError(part)
        pages.extend(range(a - 1, b))
    if not pages:
        raise ValueError(spec)
    return pages


@handler("pdf.extract")
def extract(ctx: Ctx, files: list[str]):
    spec = ctx.opt("pages", lambda: ctx.ui.entry(
        "Pages to keep, for example: 1-3, 5, 8-   (8- means 8 to the end)", "1"), None)
    if not spec:
        return
    made = []

    def one(path, _progress):
        reader = _reader(path)
        try:
            pages = parse_ranges(spec, len(reader.pages))
        except ValueError:
            raise Skip(f"has only {len(reader.pages)} pages")
        writer = PdfWriter()
        for idx in pages:
            writer.add_page(reader.pages[idx])
        label = re.sub(r"\s+", "", spec).replace(",", ", ")
        dest = ctx.unique(os.path.join(os.path.dirname(path),
                                       f"{_stem(path)} (pages {label}).pdf"))
        with ctx.temp_for(dest) as tmp:
            with open(tmp, "wb") as fh:
                writer.write(fh)
            ctx.commit_new(tmp, dest)
        made.append(dest)

    ctx.each(files, one, verb="Extracting from")
    ctx.report(f"Created {count(len(made), 'PDF')}",
               "\n".join(os.path.basename(d) for d in made[:5]))


@handler("pdf.rotate")
def rotate(ctx: Ctx, files: list[str]):
    plan = ctx.plan([(p, ctx.target(p, None, "rotated")) for p in files])

    def one(path, _progress):
        reader = _reader(path)
        writer = PdfWriter(clone_from=reader)
        for page in writer.pages:
            page.rotate(90)
        target, overwrite = plan[path]
        with ctx.temp_for(target) as tmp:
            with open(tmp, "wb") as fh:
                writer.write(fh)
            ctx.commit(path, tmp, target, overwrite)

    ctx.each(files, one, verb="Rotating")
    ctx.report(f"Rotated the pages of {count(len(ctx.result.done), 'PDF')}")


@handler("pdf.compress")
def compress(ctx: Ctx, files: list[str]):
    levels = [("ebook", "Balanced: 150 dpi images (recommended)"),
              ("screen", "Smallest: 72 dpi images"),
              ("printer", "High quality: 300 dpi images")]
    level = ctx.opt("level", lambda: ctx.ui.choose("How much to compress?", levels, "ebook"),
                    "ebook")
    if level not in {k for k, _ in levels}:
        level = "ebook"
    plan = ctx.plan([(p, ctx.target(p, None, "compressed")) for p in files])
    saved = [0]

    def one(path, _progress):
        target, overwrite = plan[path]
        before = os.path.getsize(path)
        with ctx.temp_for(target) as tmp:
            proc = subprocess.run(
                ["gs", "-sDEVICE=pdfwrite", "-dCompatibilityLevel=1.5",
                 f"-dPDFSETTINGS=/{level}", "-dNOPAUSE", "-dBATCH", "-dQUIET", "-dSAFER",
                 "-dDetectDuplicateImages=true", f"-sOutputFile={tmp}", path],
                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
            if proc.returncode != 0 or not os.path.exists(tmp):
                raise RuntimeError(proc.stderr.strip().splitlines()[-1] if proc.stderr.strip()
                                   else "Ghostscript failed")
            after = os.path.getsize(tmp)
            if after >= before * 0.97:
                raise Skip("already compact")
            ctx.commit(path, tmp, target, overwrite)
            saved[0] += before - after

    ctx.each(files, one, verb="Compressing")
    ctx.report(f"Compressed {count(len(ctx.result.done), 'PDF')}",
               f"Saved {human_size(saved[0])}" if saved[0] else "")


@handler("pdf.images")
def to_images(ctx: Ctx, files: list[str]):
    opts = [("png150", "PNG, 150 dpi (screen)"), ("png300", "PNG, 300 dpi (print)"),
            ("jpeg150", "JPEG, 150 dpi (smaller files)"), ("jpeg300", "JPEG, 300 dpi")]
    choice = ctx.opt("format", lambda: ctx.ui.choose("Export each page as:", opts, "png150"),
                     "png150")
    fmt = "jpeg" if choice.startswith("jpeg") else "png"
    dpi = "300" if choice.endswith("300") else "150"
    made = []

    def one(path, progress):
        out_dir = ctx.unique(os.path.join(os.path.dirname(path), f"{_stem(path)} images"))
        with ctx.temp_for(out_dir) as tmp_dir:
            os.makedirs(tmp_dir)
            args = ["pdftoppm", f"-{fmt}", "-r", dpi]
            if fmt == "jpeg":
                args += ["-jpegopt", "quality=90"]
            proc = subprocess.run(args + [path, os.path.join(tmp_dir, f"{_stem(path)} - page")],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
            if proc.returncode != 0:
                raise RuntimeError(proc.stderr.strip() or "pdftoppm failed")
            ctx.commit_new(tmp_dir, out_dir)
        made.append(out_dir)

    ctx.each(files, one, verb="Exporting")
    ctx.report(f"Exported pages of {count(len(made), 'PDF')}",
               "\n".join(f"→ {os.path.basename(d)}/" for d in made[:5]))


@handler("pdf.text")
def to_text(ctx: Ctx, files: list[str]):
    made = []

    def one(path, _progress):
        dest = ctx.unique(os.path.join(os.path.dirname(path), f"{_stem(path)}.txt"))
        with ctx.temp_for(dest) as tmp:
            proc = subprocess.run(["pdftotext", "-layout", "-enc", "UTF-8", path, tmp],
                                  stderr=subprocess.PIPE, text=True)
            if proc.returncode != 0:
                raise RuntimeError(proc.stderr.strip() or "pdftotext failed")
            if os.path.getsize(tmp) < 4:
                raise Skip("no text layer (scanned?)")
            ctx.commit_new(tmp, dest)
        made.append(dest)

    ctx.each(files, one, verb="Reading")
    ctx.report(f"Saved text from {count(len(made), 'PDF')}")


@handler("doc.pdf")
def office_to_pdf(ctx: Ctx, files: list[str]):
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    profile = os.path.join(config.CACHE_DIR, "libreoffice-profile")
    os.makedirs(profile, exist_ok=True)

    def one(path, _progress):
        dest = ctx.unique(os.path.join(os.path.dirname(path), f"{_stem(path)}.pdf"))
        with tempfile.TemporaryDirectory(prefix="arc-") as tmp_dir:
            proc = subprocess.run(
                [soffice, f"-env:UserInstallation=file://{profile}", "--headless",
                 "--norestore", "--convert-to", "pdf", "--outdir", tmp_dir, path],
                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, timeout=600)
            produced = glob.glob(os.path.join(tmp_dir, "*.pdf"))
            if proc.returncode != 0 or not produced:
                raise RuntimeError(proc.stderr.strip() or "LibreOffice could not convert it")
            with ctx.temp_for(dest) as tmp:
                shutil.move(produced[0], tmp)
                ctx.commit_new(tmp, dest)

    ctx.each(files, one, verb="Converting")
    ctx.report(f"Converted {count(len(ctx.result.done), 'document')} to PDF")

