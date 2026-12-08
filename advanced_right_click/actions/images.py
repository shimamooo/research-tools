"""Image actions: convert (HEIC/JPEG/PNG/WebP/AVIF), resize, rotate, strip metadata, etc."""

from __future__ import annotations

import io
import math
import os

from PIL import Image, ImageDraw, ImageFont, ImageOps, JpegImagePlugin

try:
    import pillow_heif

    pillow_heif.register_heif_opener()
    HEIF_OK = True
except ImportError:  # pragma: no cover
    HEIF_OK = False

from ..job import Ctx, Skip, count, human_size, natural_key
from . import handler

Image.MAX_IMAGE_PIXELS = 500_000_000  # allow big panoramas; still guards against bombs

WORKERS = max(1, min(4, os.cpu_count() or 2))

# key: (extension, Pillow format, supports alpha, quality setting)
FORMATS = {
    "jpeg": (".jpg", "JPEG", False, "jpeg_quality"),
    "png": (".png", "PNG", True, None),
    "webp": (".webp", "WEBP", True, "webp_quality"),
    "heic": (".heic", "HEIF", True, "heic_quality"),
    "avif": (".avif", "AVIF", True, "avif_quality"),
}
PIL_TO_KEY = {"JPEG": "jpeg", "MPO": "jpeg", "PNG": "png", "WEBP": "webp", "HEIF": "heic",
              "AVIF": "avif"}
ANIMATED_FORMATS = {"GIF", "PNG", "WEBP", "AVIF"}


class Loaded:
    def __init__(self, img, fmt, icc, exif, qtables, sampling):
        self.img, self.fmt, self.icc, self.exif = img, fmt, icc, exif
        self.qtables, self.sampling = qtables, sampling


def load(path: str) -> Loaded:
    try:
        src = Image.open(path)
    except Image.UnidentifiedImageError:
        raise Skip("not a readable image")
    fmt = src.format or ""
    if fmt in ANIMATED_FORMATS and getattr(src, "is_animated", False):
        raise Skip("animated image")
    icc = src.info.get("icc_profile")
    qtables = sampling = None
    if fmt in ("JPEG", "MPO"):
        qtables = getattr(src, "quantization", None)
        try:
            sampling = JpegImagePlugin.get_sampling(src)
        except Exception:  # noqa: BLE001
            sampling = None
    src.load()
    img = ImageOps.exif_transpose(src)  # bake in the camera rotation; clears Orientation
    exif = img.getexif()
    return Loaded(img, fmt, icc, exif, qtables, sampling)


def flatten(img: Image.Image, background=(255, 255, 255)) -> Image.Image:
    """RGB (or L/CMYK) without transparency, composited on white."""
    if img.mode in ("I;16", "I;16B", "I;16L", "I"):
        img = img.point(lambda v: v / 256).convert("L")
    if img.mode == "P":
        img = img.convert("RGBA" if "transparency" in img.info else "RGB")
    if img.mode in ("RGBA", "LA", "PA", "RGBa", "La"):
        rgba = img.convert("RGBA")
        bg = Image.new("RGB", rgba.size, background)
        bg.paste(rgba, mask=rgba.getchannel("A"))
        return bg
    if img.mode not in ("RGB", "L", "CMYK"):
        return img.convert("RGB")
    return img


def for_format(img: Image.Image, key: str) -> Image.Image:
    if key == "jpeg":
        return flatten(img)
    if img.mode in ("I;16", "I;16B", "I;16L", "I", "F"):
        img = img.point(lambda v: v / 256).convert("L")
    has_alpha = img.mode in ("RGBA", "LA", "PA") or (img.mode == "P" and "transparency" in img.info)
    if key == "png":
        if img.mode == "CMYK":
            return img.convert("RGB")
        return img
    if key in ("webp", "heic", "avif"):
        return img.convert("RGBA" if has_alpha else "RGB")
    return img


def _icc_matches(icc: bytes, mode: str) -> bool:
    """Only keep a colour profile that fits the output (a CMYK profile on RGB pixels is wrong)."""
    space = icc[16:20] if len(icc) >= 20 else b""
    if mode in ("RGB", "RGBA", "P", "PA", "RGBa"):
        return space == b"RGB "
    if mode in ("L", "LA", "La", "I", "I;16", "1"):
        return space == b"GRAY"
    if mode == "CMYK":
        return space == b"CMYK"
    return False


def save(ctx: Ctx, loaded: Loaded, img: Image.Image, out: str, key: str | None, *,
         strip: bool = False, quality: int | None = None, reuse_tables: bool = False) -> None:
    params: dict = {}
    if key is None:  # keep an unusual source format (TIFF, BMP, GIF)
        pil_fmt = loaded.fmt or "PNG"
    else:
        _ext, pil_fmt, _alpha, qkey = FORMATS[key]
        img = for_format(img, key)
        if qkey:
            params["quality"] = int(quality or ctx.settings.get(qkey, 90))
        if key == "jpeg":
            params["optimize"] = True
            if reuse_tables and loaded.qtables and quality is None:
                params.pop("quality")
                params["qtables"] = loaded.qtables
                if loaded.sampling is not None and loaded.sampling >= 0:
                    params["subsampling"] = loaded.sampling
        elif key == "png":
            params["compress_level"] = 6
        elif key == "webp":
            params["method"] = 4
    # Some writers fall back to the image's own metadata when a parameter is missing, so
    # clear it here and pass exactly what we want below.
    for key in ("exif", "icc_profile"):
        img.info.pop(key, None)
    if strip:
        for key in ("xmp", "XML:com.adobe.xmp", "photoshop", "comment", "iptc"):
            img.info.pop(key, None)
    if loaded.icc and _icc_matches(loaded.icc, img.mode):
        params["icc_profile"] = loaded.icc
    if not strip and loaded.exif and len(loaded.exif) and pil_fmt in (
            "JPEG", "PNG", "WEBP", "HEIF", "AVIF", "TIFF"):
        try:
            params["exif"] = loaded.exif.tobytes()
        except Exception:  # noqa: BLE001 - damaged EXIF should not block a conversion
            pass
    try:
        img.save(out, format=pil_fmt, **params)
    except (OSError, ValueError) as exc:
        if "exif" in params or "icc_profile" in params:
            params.pop("exif", None)
            params.pop("icc_profile", None)
            img.save(out, format=pil_fmt, **params)
            ctx.result.notes.append("Some files had unreadable metadata, which was dropped.")
        else:
            raise exc


def run_transform(ctx: Ctx, files: list[str], fn, *, key_for, tag: str, verb: str,
                  workers: int = WORKERS):
    """Common flow: plan names, then for each file load → fn(img) → save → commit."""
    def target_for(path):
        key = key_for(path)
        if key is None:
            return ctx.target(path, None, tag)
        return ctx.target(path, FORMATS[key][0], tag)

    plan = ctx.plan([(p, target_for(p)) for p in files])

    def one(path, _progress):
        loaded = load(path)
        img = fn(loaded)
        target, overwrite = plan[path]
        key = key_for(path)
        if key is None:
            key = PIL_TO_KEY.get(loaded.fmt)
        with ctx.temp_for(target) as tmp:
            save(ctx, loaded, img, tmp, key, **getattr(fn, "save_args", {}))
            ctx.commit(path, tmp, target, overwrite)

    ctx.each(files, one, workers=workers, verb=verb)


def src_key(path: str):
    ext = os.path.splitext(path)[1].lower()
    for key, (fext, *_rest) in FORMATS.items():
        if ext == fext or (key == "jpeg" and ext in (".jpeg", ".jpe", ".jfif")) or (
                key == "heic" and ext in (".heif", ".hif")):
            return key
    return None


def _summary(ctx: Ctx, what: str):
    n = len(ctx.result.done)
    ctx.report(f"{what} {count(n, 'image')}" if n else f"No images were changed ({what.lower()})")


# --------------------------------------------------------------------------- converting

def _convert(key: str, label: str):
    def run(ctx: Ctx, files: list[str]):
        if key == "heic" and not HEIF_OK:
            ctx.ui.error("HEIC support (pillow-heif) is not installed.")
            return

        def same(loaded: Loaded):
            return loaded.img

        todo = []
        for path in files:
            if src_key(path) == key:
                ctx.result.skipped.append((path, f"already {label}"))
            else:
                todo.append(path)
        run_transform(ctx, todo, same, key_for=lambda p: key, tag=label, verb="Converting")
        n = len(ctx.result.done)
        noun = count(n, "image")
        if ctx.mode == "keep":
            ctx.report(f"Converted {noun} to {label}")
        elif ctx.mode == "trash":
            ctx.report(f"Converted {noun} to {label}", "The originals are in the Trash.")
        else:
            ctx.report(f"Converted {noun} to {label}",
                       "The originals were replaced. Use “Undo last action” to get them back.")
    return run


for _key, _label in (("jpeg", "JPEG"), ("png", "PNG"), ("webp", "WebP"), ("heic", "HEIC"),
                     ("avif", "AVIF")):
    handler(f"img.{_key}")(_convert(_key, _label))


# --------------------------------------------------------------------------- editing

@handler("img.resize")
def resize(ctx: Ctx, files: list[str]):
    presets = [("3840", "3840 px (4K)"), ("2560", "2560 px"), ("1920", "1920 px (Full HD)"),
               ("1600", "1600 px"), ("1280", "1280 px"), ("1024", "1024 px"), ("800", "800 px"),
               ("50%", "50 % of the original"), ("25%", "25 % of the original"),
               ("custom", "Custom…")]

    def ask():
        choice = ctx.ui.choose("Longest side at most (images are never enlarged):", presets,
                               "1920")
        if choice == "custom":
            choice = ctx.ui.entry("Longest side in pixels, or a percentage like 40%:", "1200")
        return choice

    raw = str(ctx.opt("size", ask, "1920")).strip().replace(" ", "")
    try:
        if raw.endswith("%"):
            pct, max_px = float(raw[:-1]) / 100, None
            if not 0 < pct <= 1:
                raise ValueError
        else:
            pct, max_px = None, int(raw)
            if max_px < 1:
                raise ValueError
    except ValueError:
        ctx.ui.error(f"“{raw}” is not a size. Use pixels (1600) or a percentage (50%).")
        return

    def fn(loaded: Loaded):
        img = loaded.img
        w, h = img.size
        if pct is not None:
            new = (max(1, round(w * pct)), max(1, round(h * pct)))
        else:
            scale = min(1.0, max_px / max(w, h))
            new = (max(1, round(w * scale)), max(1, round(h * scale)))
        if new == (w, h):
            raise Skip("already small enough")
        if img.mode == "P":
            img = img.convert("RGBA")
        return img.resize(new, Image.Resampling.LANCZOS)

    tag = raw if raw.endswith("%") else f"{raw}px"
    run_transform(ctx, files, fn, key_for=lambda p: src_key(p), tag=tag, verb="Resizing")
    _summary(ctx, "Resized")


def _rotate(direction: str):
    transpose = Image.Transpose.ROTATE_270 if direction == "right" else Image.Transpose.ROTATE_90

    def run(ctx: Ctx, files: list[str]):
        def fn(loaded: Loaded):
            return loaded.img.transpose(transpose)

        fn.save_args = {"reuse_tables": True}
        run_transform(ctx, files, fn, key_for=src_key, tag=f"rotated {direction}",
                      verb="Rotating")
        _summary(ctx, f"Rotated {direction}")
    return run


handler("img.rotate-right")(_rotate("right"))
handler("img.rotate-left")(_rotate("left"))


@handler("img.strip")
def strip_metadata(ctx: Ctx, files: list[str]):
    def fn(loaded: Loaded):
        img = loaded.img
        for key in ("exif", "xmp", "XML:com.adobe.xmp", "comment", "photoshop", "dpi"):
            img.info.pop(key, None)
        return img

    fn.save_args = {"strip": True, "reuse_tables": True}
    run_transform(ctx, files, fn, key_for=src_key, tag="no metadata", verb="Cleaning")
    _summary(ctx, "Removed metadata from")


def _jpeg_bytes(img: Image.Image, quality: int, icc) -> bytes:
    buf = io.BytesIO()
    params = {"quality": quality, "optimize": True}
    if icc:
        params["icc_profile"] = icc
    img.save(buf, "JPEG", **params)
    return buf.getvalue()


def fit_jpeg(img: Image.Image, limit: int, icc=None) -> bytes:
    """Highest-quality JPEG under `limit` bytes, shrinking the image if it has to."""
    img = flatten(img)
    for _attempt in range(12):
        lo, hi, best = 35, 95, None
        while lo <= hi:
            mid = (lo + hi) // 2
            data = _jpeg_bytes(img, mid, icc)
            if len(data) <= limit:
                best, lo = data, mid + 1
            else:
                hi = mid - 1
        if best is not None:
            return best
        w, h = img.size
        if max(w, h) < 64:
            break
        img = img.resize((max(1, int(w * 0.8)), max(1, int(h * 0.8))), Image.Resampling.LANCZOS)
    raise Skip("cannot get that small")


@handler("img.fit")
def fit_size(ctx: Ctx, files: list[str]):
    presets = [("0.5", "500 KB"), ("1", "1 MB"), ("2", "2 MB"), ("5", "5 MB"), ("10", "10 MB"),
               ("custom", "Custom…")]

    def ask():
        choice = ctx.ui.choose("Save each image as a JPEG no larger than:", presets, "1")
        if choice == "custom":
            choice = ctx.ui.entry("Maximum size in MB:", "1.5")
        return choice

    raw = str(ctx.opt("mb", ask, "1")).lower().replace("mb", "").strip()
    try:
        limit = int(float(raw) * 1024 * 1024)
        if limit < 10_000:
            raise ValueError
    except ValueError:
        ctx.ui.error(f"“{raw}” is not a size in MB.")
        return
    plan = ctx.plan([(p, ctx.target(p, ".jpg", f"under {raw} MB")) for p in files])

    def one(path, _progress):
        target, overwrite = plan[path]
        if src_key(path) == "jpeg" and os.path.getsize(path) <= limit:
            raise Skip("already small enough")
        loaded = load(path)
        data = fit_jpeg(loaded.img, limit, loaded.icc)
        if loaded.exif and len(loaded.exif):
            # Re-insert EXIF (without the thumbnail) so dates survive.
            img = Image.open(io.BytesIO(data))
            buf = io.BytesIO()
            img.save(buf, "JPEG", quality="keep", exif=loaded.exif.tobytes(),
                     icc_profile=loaded.icc)
            if buf.tell() <= limit:
                data = buf.getvalue()
        with ctx.temp_for(target) as tmp:
            with open(tmp, "wb") as fh:
                fh.write(data)
            ctx.commit(path, tmp, target, overwrite)

    ctx.each(files, one, workers=WORKERS, verb="Shrinking")
    _summary(ctx, f"Saved under {raw} MB:")


@handler("img.upload")
def prepare_upload(ctx: Ctx, files: list[str]):
    max_px = int(ctx.settings.get("upload_max_px", 1600))

    def fn(loaded: Loaded):
        img = flatten(loaded.img)
        img.thumbnail((max_px, max_px), Image.Resampling.LANCZOS)
        return img

    fn.save_args = {"strip": True, "quality": 85}
    run_transform(ctx, files, fn, key_for=lambda p: "jpeg", tag="for upload", verb="Preparing")
    _summary(ctx, "Prepared")


# --------------------------------------------------------------------------- contact sheet

@handler("img.sheet")
def contact_sheet(ctx: Ctx, files: list[str]):
    files = sorted(files, key=natural_key)
    n = len(files)
    cols = max(2, math.ceil(math.sqrt(n * 4 / 3)))
    rows = math.ceil(n / cols)
    cell, pad, label_h = 320, 16, 34
    width = cols * cell + (cols + 1) * pad
    height = rows * (cell + label_h) + (rows + 1) * pad
    sheet = Image.new("RGB", (width, height), (245, 245, 245))
    draw = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.load_default(size=15)
    except TypeError:  # very old Pillow
        font = ImageFont.load_default()

    def one(path, _progress):
        idx = files.index(path)
        r, c = divmod(idx, cols)
        x = pad + c * (cell + pad)
        y = pad + r * (cell + label_h + pad)
        loaded = load(path)
        thumb = flatten(loaded.img).convert("RGB")
        thumb.thumbnail((cell, cell), Image.Resampling.LANCZOS)
        sheet.paste(thumb, (x + (cell - thumb.width) // 2, y + (cell - thumb.height) // 2))
        name = os.path.basename(path)
        while draw.textlength(name, font=font) > cell and len(name) > 4:
            name = name[:-5] + "…"
        tw = draw.textlength(name, font=font)
        draw.text((x + (cell - tw) / 2, y + cell + 8), name, fill=(40, 40, 40), font=font)

    ctx.each(files, one, workers=1, verb="Adding")
    if ctx.cancelled or not ctx.result.done:
        ctx.report("No contact sheet was made")
        return
    dest = ctx.unique(os.path.join(os.path.dirname(files[0]), "Contact Sheet.jpg"))
    with ctx.temp_for(dest) as tmp:
        sheet.save(tmp, "JPEG", quality=90, optimize=True)
        ctx.commit_new(tmp, dest)
    ctx.report(f"Created {os.path.basename(dest)}",
               f"{count(len(ctx.result.done), 'image')}, {human_size(os.path.getsize(dest))}")


# Used by the PDF module
def image_pdf_page(path: str) -> bytes:
    loaded = load(path)
    img = flatten(loaded.img)
    if img.mode == "CMYK":
        img = img.convert("RGB")
    w, h = img.size
    # Large photos become roughly A4-sized pages; small images keep their natural size.
    dpi = max(72.0, max(w, h) / 11.69)
    buf = io.BytesIO()
    img.save(buf, "PDF", resolution=dpi, quality=90)
    return buf.getvalue()

