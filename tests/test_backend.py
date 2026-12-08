"""End-to-end tests for the command-line backend (no dialogs).

Run with the app's virtualenv Python:
    ~/.local/share/advanced-right-click/venv/bin/python tests/test_backend.py
It works in a temporary folder and never touches your real settings or history.
"""

from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = tempfile.mkdtemp(prefix="arc-test-")
for var in ("XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME"):
    os.environ[var] = os.path.join(WORK, "_" + var.lower())
sys.path.insert(0, ROOT)

from PIL import Image, ImageDraw  # noqa: E402
import pillow_heif  # noqa: E402

pillow_heif.register_heif_opener()

from advanced_right_click import catalog, config, history  # noqa: E402
from advanced_right_click.__main__ import main  # noqa: E402

FAILURES = []


def run(*args):
    return main([*args, "--no-gui"])


def check(name, cond, detail=""):
    if cond:
        print(f"  ok   {name}")
    else:
        print(f"  FAIL {name} {detail}")
        FAILURES.append(name)


def fresh(name):
    path = os.path.join(WORK, name)
    shutil.rmtree(path, ignore_errors=True)
    os.makedirs(path)
    return path


def set_mode(mode):
    s = config.load()
    s["originals"] = mode
    config.save(s)


def exif_with(orientation=None, gps=False):
    exif = Image.Exif()
    exif[0x010F] = "TestCam"
    exif[0x0132] = "2023:07:14 10:20:30"
    if orientation:
        exif[0x0112] = orientation
    if gps:
        exif[0x8825] = {1: "N", 2: (37.0, 52.0, 10.0), 3: "W", 4: (122.0, 16.0, 0.0)}
    return exif


def portrait_marker(w=400, h=300):
    """A landscape image with a red block in the top-left corner."""
    im = Image.new("RGB", (w, h), (30, 120, 200))
    ImageDraw.Draw(im).rectangle([0, 0, 60, 40], fill=(255, 0, 0))
    return im


def make_heic(path, orientation=None, gps=True):
    im = portrait_marker()
    im.save(path, format="HEIF", quality=80, exif=exif_with(orientation, gps).tobytes())


def sh(*cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


# ----------------------------------------------------------------------------- tests

def test_catalog():
    print("catalog")
    items = [catalog.Item("/x/a.HEIC"), catalog.Item("/x/b.heic"), catalog.Item("/x/c.png"),
             catalog.Item("/x/d.mp4"), catalog.Item("/x/folder", is_dir=True)]
    jpeg = catalog.BY_ID["img.jpeg"]
    chosen = catalog.eligible(jpeg, items)
    check("jpeg applies to the 3 images in a mixed selection", len(chosen) == 3)
    check("label shows the count", catalog.menu_label(jpeg, chosen, 5) ==
          "Convert to JPEG (3 images)", catalog.menu_label(jpeg, chosen, 5))
    png = catalog.eligible(catalog.BY_ID["img.png"], items)
    check("png skips files that are already PNG", [i.name for i in png] == ["a.HEIC", "b.heic"])
    check("compare needs exactly two files",
          catalog.eligible(catalog.BY_ID["file.compare"], items[:2]) is not None
          and catalog.eligible(catalog.BY_ID["file.compare"], items[:3]) is None)
    check("combine: one PDF alone is not offered",
          catalog.eligible(catalog.BY_ID["pdf.combine"], [catalog.Item("/x/a.pdf")]) is None)
    check("folder actions need one folder",
          catalog.eligible(catalog.BY_ID["dir.largest"], [items[4]]) is not None
          and catalog.eligible(catalog.BY_ID["dir.largest"], items) is None)
    menu = catalog.plan_menu([catalog.Item("/x/a.heic", mime="image/heif")])
    cats = [c for c, _ in menu]
    check("single HEIC menu has Images/Documents/Files/Copy", cats ==
          ["Images", "Documents", "Files", "Copy"], cats)
    ts_video = catalog.kinds_of(catalog.Item("/x/a.ts", mime="video/mp2t"))
    ts_code = catalog.kinds_of(catalog.Item("/x/a.ts", mime="text/vnd.trolltech.linguist"))
    check(".ts is video or code depending on MIME", "video" in ts_video and "video" not in ts_code)


def test_heic_to_jpeg_replace_and_undo():
    print("HEIC → JPEG (replace originals, then undo)")
    set_mode("replace")
    d = fresh("heic")
    for i in range(6):
        make_heic(os.path.join(d, f"IMG_{i:04d}.HEIC"), orientation=6 if i == 0 else None)
    os.utime(os.path.join(d, "IMG_0001.HEIC"), (1_600_000_000, 1_600_000_000))
    before = sorted(os.listdir(d))
    rc = run("img.jpeg", *[os.path.join(d, f) for f in before])
    after = sorted(os.listdir(d))
    check("exit code 0", rc == 0, rc)
    check("all HEIC replaced by JPEG", after == [f.replace(".HEIC", ".jpg") for f in before],
          after)
    im = Image.open(os.path.join(d, "IMG_0000.jpg"))
    check("rotation applied (portrait 300×400)", im.size == (300, 400), im.size)
    exif = im.getexif()
    check("EXIF kept (camera, date)", exif.get(0x010F) == "TestCam"
          and exif.get(0x0132) == "2023:07:14 10:20:30", dict(exif))
    check("orientation tag reset", exif.get(0x0112) in (None, 1), exif.get(0x0112))
    check("GPS kept on plain conversion", bool(exif.get_ifd(0x8825)))
    check("modified date preserved",
          int(os.path.getmtime(os.path.join(d, "IMG_0001.jpg"))) == 1_600_000_000)
    found = history.last_undoable()
    check("undo history recorded", found and len(found[1]["records"]) == 6)
    rc = run("undo")
    check("undo restores the HEIC files", sorted(os.listdir(d)) == before, os.listdir(d))
    check("history empty after undo", history.last_undoable() is None)


def test_keep_and_trash_modes():
    print("keep mode / name collisions")
    set_mode("keep")
    d = fresh("keep")
    make_heic(os.path.join(d, "a.heic"))
    portrait_marker().save(os.path.join(d, "a.png"))  # also becomes a.jpg → collision
    Image.new("RGB", (10, 10)).save(os.path.join(d, "b.jpg"))
    make_heic(os.path.join(d, "b.heic"))  # b.jpg exists already
    run("img.jpeg", os.path.join(d, "a.heic"), os.path.join(d, "a.png"), os.path.join(d, "b.heic"))
    names = sorted(os.listdir(d))
    check("originals kept and collisions numbered",
          names == ["a (2).jpg", "a.heic", "a.jpg", "a.png", "b (2).jpg", "b.heic", "b.jpg"],
          names)
    run("img.rotate-right", os.path.join(d, "b.jpg"))
    check("in-place edit in keep mode makes a tagged copy",
          os.path.exists(os.path.join(d, "b (rotated right).jpg")))
    set_mode("replace")


def test_image_edits():
    print("image edits")
    set_mode("replace")
    d = fresh("edits")
    p = os.path.join(d, "photo.jpg")
    big = portrait_marker(3000, 2000)
    big.save(p, quality=95, exif=exif_with(gps=True).tobytes())
    run("img.resize", "-o", "size=1000", p)
    check("resize to 1000 px", Image.open(p).size == (1000, 667), Image.open(p).size)
    run("img.rotate-left", p)
    check("rotate left", Image.open(p).size == (667, 1000))
    run("img.strip", p)
    ex = Image.open(p).getexif()
    check("metadata removed", not ex.get_ifd(0x8825) and 0x010F not in ex, dict(ex))

    alpha = os.path.join(d, "logo.png")
    im = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
    ImageDraw.Draw(im).ellipse([20, 20, 180, 180], fill=(255, 0, 0, 255))
    im.save(alpha)
    for fmt, ext in (("img.webp", ".webp"), ("img.avif", ".avif"), ("img.heic", ".heic")):
        src = os.path.join(d, f"copy-{ext[1:]}.png")
        shutil.copy(alpha, src)
        run(fmt, src)
        out = src[:-4] + ext
        ok = os.path.exists(out) and not os.path.exists(src)
        check(f"PNG → {ext} keeps transparency",
              ok and Image.open(out).mode in ("RGBA", "LA", "PA"),
              Image.open(out).mode if ok else os.listdir(d))
    run("img.jpeg", alpha)
    j = Image.open(os.path.join(d, "logo.jpg"))
    check("transparent PNG → JPEG on white", j.getpixel((2, 2)) == (255, 255, 255),
          j.getpixel((2, 2)))

    noisy = os.path.join(d, "noisy.png")
    Image.effect_noise((2000, 2000), 80).convert("RGB").save(noisy)
    run("img.fit", "-o", "mb=0.5", noisy)
    fitted = os.path.join(d, "noisy.jpg")
    check("fit under 500 KB", os.path.exists(fitted)
          and os.path.getsize(fitted) <= 0.5 * 1024 * 1024, os.listdir(d))

    up = os.path.join(d, "upload.heic")
    make_heic(up)
    Image.open(up)  # sanity
    big.save(os.path.join(d, "huge.png"))
    run("img.upload", os.path.join(d, "huge.png"))
    u = Image.open(os.path.join(d, "huge.jpg"))
    check("prepare for upload: 1600 px JPEG", max(u.size) == 1600, u.size)

    gif = os.path.join(d, "anim.gif")
    frames = [Image.new("RGB", (20, 20), c) for c in ((255, 0, 0), (0, 255, 0), (0, 0, 255))]
    frames[0].save(gif, save_all=True, append_images=frames[1:])
    run("img.png", gif)
    check("animated GIF is skipped, not flattened", os.path.exists(gif)
          and not os.path.exists(os.path.join(d, "anim.png")))

    sheet_src = []
    for i in range(5):
        s = os.path.join(d, f"s{i}.png")
        portrait_marker(200 + i * 30, 150).save(s)
        sheet_src.append(s)
    run("img.sheet", *sheet_src)
    check("contact sheet created", os.path.exists(os.path.join(d, "Contact Sheet.jpg")))


def test_metadata():
    print("metadata & colour profiles")
    from PIL import ImageCms
    set_mode("replace")
    d = fresh("meta")
    srgb = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    cmyk_profile = bytearray(srgb)
    cmyk_profile[16:20] = b"CMYK"
    Image.new("CMYK", (40, 40), (0, 255, 255, 0)).save(os.path.join(d, "c.jpg"),
                                                       icc_profile=bytes(cmyk_profile))
    run("img.png", os.path.join(d, "c.jpg"))
    check("CMYK profile not copied onto RGB output",
          "icc_profile" not in Image.open(os.path.join(d, "c.png")).info)
    for fmt, ext in (("HEIF", "heic"), ("WEBP", "webp"), ("PNG", "png"), ("AVIF", "avif"),
                     ("JPEG", "jpg")):
        path = os.path.join(d, f"meta.{ext}")
        Image.new("RGB", (40, 40), (1, 2, 3)).save(path, format=fmt, icc_profile=srgb,
                                                   exif=exif_with(gps=True).tobytes())
        run("img.strip", path)
        im = Image.open(path)
        e = im.getexif()
        check(f"remove metadata from .{ext} (keeps colour profile)",
              not e.get(0x010F) and not e.get_ifd(0x8825) and im.info.get("icc_profile"))


def make_pdf(path, pages):
    ims = [Image.new("RGB", (595, 842), (255, 255, 255)) for _ in range(pages)]
    for i, im in enumerate(ims):
        ImageDraw.Draw(im).text((100, 100), f"Page {i + 1}", fill=(0, 0, 0))
    ims[0].save(path, save_all=True, append_images=ims[1:])


def test_pdf():
    print("PDF")
    from pypdf import PdfReader
    set_mode("replace")
    d = fresh("pdf")
    a, b = os.path.join(d, "a.pdf"), os.path.join(d, "b.pdf")
    make_pdf(a, 3)
    make_pdf(b, 2)
    img = os.path.join(d, "c.heic")
    make_heic(img)
    run("pdf.combine", "-o", "name=All", a, b, img)
    check("combine 3+2 pages + 1 image", len(PdfReader(os.path.join(d, "All.pdf")).pages) == 6)
    run("pdf.split", a)
    split_dir = os.path.join(d, "a pages")
    check("split into 3 files", os.path.isdir(split_dir) and len(os.listdir(split_dir)) == 3)
    run("pdf.extract", "-o", "pages=2-", a)
    ex = os.path.join(d, "a (pages 2-).pdf")
    check("extract pages 2-", os.path.exists(ex) and len(PdfReader(ex).pages) == 2,
          os.listdir(d))
    run("pdf.rotate", b)
    check("rotate pages", PdfReader(b).pages[0].rotation == 90)
    run("pdf.images", "-o", "format=jpeg150", b)
    check("export pages as images", len(os.listdir(os.path.join(d, "b images"))) == 2)
    run("pdf.compress", os.path.join(d, "All.pdf"))
    check("compress ran (kept or skipped)", os.path.exists(os.path.join(d, "All.pdf")))
    run("pdf.text", a)
    check("image-only PDF has no text to extract", not os.path.exists(os.path.join(d, "a.txt")))
    ps = os.path.join(d, "t.ps")
    with open(ps, "w") as fh:
        fh.write("%!PS\n/Helvetica findfont 24 scalefont setfont\n"
                 "72 700 moveto (Hello from page one) show showpage\n")
    text_pdf = os.path.join(d, "text.pdf")
    sh("gs", "-q", "-sDEVICE=pdfwrite", "-o", text_pdf, ps)
    run("pdf.text", text_pdf)
    check("extract text", "Hello from page one" in open(os.path.join(d, "text.txt")).read())


def test_media():
    print("video & audio")
    from advanced_right_click.actions.media import probe
    set_mode("replace")
    d = fresh("media")
    mov = os.path.join(d, "clip.mov")
    sh("ffmpeg", "-y", "-f", "lavfi", "-i", "testsrc=size=640x360:rate=25:duration=4", "-f",
       "lavfi", "-i", "sine=frequency=440:duration=4", "-c:v", "libx264", "-pix_fmt", "yuv420p",
       "-c:a", "aac", "-shortest", mov)
    webm = os.path.join(d, "web.webm")
    sh("ffmpeg", "-y", "-f", "lavfi", "-i", "testsrc=size=321x241:rate=25:duration=2", "-f",
       "lavfi", "-i", "sine=duration=2", "-c:v", "libvpx-vp9", "-b:v", "200k", "-c:a",
       "libopus", "-shortest", webm)
    wav = os.path.join(d, "tone.wav")
    sh("ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=300:duration=3", wav)

    run("vid.audio", mov)
    check("extract audio (AAC copy → .m4a)", probe(os.path.join(d, "clip.m4a")).acodecs ==
          ["aac"])
    run("vid.mute", mov)
    muted = probe(os.path.join(d, "clip (no sound).mov"))
    check("silent copy has no audio", muted.video and not muted.audio)
    run("vid.gif", mov)
    check("GIF created", os.path.getsize(os.path.join(d, "clip.gif")) > 1000)
    run("av.trim", "-o", "range=1-3", mov)
    t = probe(os.path.join(d, "clip (trimmed).mov"))
    check("trim to 2 s", t.duration and 1.8 < t.duration < 2.3, t.duration)
    run("vid.mp4", mov)
    m = probe(os.path.join(d, "clip.mp4"))
    check("MOV → MP4 remux (h264 kept)", not os.path.exists(mov) and m.vcodec == "h264")
    run("vid.mp4", webm)
    w = probe(os.path.join(d, "web.mp4"))
    check("WebM (VP9, odd size) → MP4 transcode", w.vcodec == "h264" and w.acodecs == ["aac"],
          (w.vcodec, w.acodecs))
    run("aud.mp3", wav)
    check("WAV → MP3", probe(os.path.join(d, "tone.mp3")).acodecs == ["mp3"])
    run("aud.m4a", os.path.join(d, "tone.mp3"))
    check("MP3 → M4A", probe(os.path.join(d, "tone.m4a")).acodecs == ["aac"])
    run("undo")
    check("undo restores the MP3", os.path.exists(os.path.join(d, "tone.mp3"))
          and not os.path.exists(os.path.join(d, "tone.m4a")))


def test_files_and_folders():
    print("files & folders")
    d = fresh("files")
    for i in (1, 2, 10):
        open(os.path.join(d, f"IMG_{i}.txt"), "w").write(f"file {i}\n")
    paths = [os.path.join(d, f) for f in os.listdir(d)]
    run("file.rename", "-o", "name=Holiday", *paths)
    check("rename with auto numbering (natural order)",
          sorted(os.listdir(d)) == ["Holiday 01.txt", "Holiday 02.txt", "Holiday 03.txt"]
          and open(os.path.join(d, "Holiday 03.txt")).read() == "file 10\n", os.listdir(d))
    run("undo")
    check("undo rename", sorted(os.listdir(d)) == ["IMG_1.txt", "IMG_10.txt", "IMG_2.txt"])
    # swap names via find/replace on case
    run("file.rename", "-o", "case=UPPERCASE", *[os.path.join(d, f) for f in os.listdir(d)])
    check("case-only rename", sorted(os.listdir(d)) == ["IMG_1.TXT", "IMG_10.TXT", "IMG_2.TXT"])

    sub = os.path.join(d, "folder")
    os.makedirs(os.path.join(sub, "inner"))
    open(os.path.join(sub, "inner", "x.txt"), "w").write("x" * 1000)
    run("file.zip-each", sub, os.path.join(d, "IMG_1.TXT"))
    import zipfile
    names = zipfile.ZipFile(os.path.join(d, "folder.zip")).namelist()
    check("zip each (folder keeps its name inside)", names == ["folder/inner/x.txt"], names)
    check("zip each (file)", os.path.exists(os.path.join(d, "IMG_1.zip")))

    org = fresh("organize")
    for name in ("a.jpg", "b.pdf", "c.mp3", "d.py", "e.zip", "f.xyz", "g.part", ".hidden"):
        open(os.path.join(org, name), "w").write(name)
    os.mkdir(os.path.join(org, "existing"))
    run("dir.by-type", org)
    tree = {k: sorted(os.listdir(os.path.join(org, k))) for k in os.listdir(org)
            if os.path.isdir(os.path.join(org, k))}
    check("organize by type", tree.get("Images") == ["a.jpg"] and tree.get("Code") == ["d.py"]
          and tree.get("Other") == ["f.xyz"] and os.path.exists(os.path.join(org, "g.part")),
          tree)
    run("undo")
    check("undo organize removes the new folders", sorted(os.listdir(org)) ==
          sorted(["a.jpg", "b.pdf", "c.mp3", "d.py", "e.zip", "f.xyz", "g.part", ".hidden",
                  "existing"]), os.listdir(org))

    photo = os.path.join(org, "a.heic")
    make_heic(photo)
    os.utime(photo, (1_700_000_000, 1_700_000_000))
    run("dir.by-month", org)
    check("organize by month uses the photo date",
          os.path.exists(os.path.join(org, "2023-07", "a.heic")), os.listdir(org))

    from advanced_right_click.actions.folders import find_duplicates
    dup = fresh("dupes")
    big = os.urandom(300_000)
    for name in ("one.bin", "two.bin"):
        open(os.path.join(dup, name), "wb").write(big)
    open(os.path.join(dup, "three.bin"), "wb").write(big[:-1] + b"!")  # same size, differs
    mid = os.urandom(100_000)
    open(os.path.join(dup, "m1"), "wb").write(mid)
    open(os.path.join(dup, "m2"), "wb").write(mid[:-1] + b"?")  # 64–128 KB, differs at end
    groups = find_duplicates(dup, lambda: False)
    check("duplicates: exact content only",
          [sorted(map(os.path.basename, g)) for g in groups] == [["one.bin", "two.bin"]], groups)


def main_tests():
    tests = [test_catalog, test_heic_to_jpeg_replace_and_undo, test_keep_and_trash_modes,
             test_image_edits, test_metadata, test_pdf, test_media, test_files_and_folders]
    for t in tests:
        try:
            t()
        except Exception:  # noqa: BLE001
            traceback.print_exc()
            FAILURES.append(t.__name__)
    shutil.rmtree(WORK, ignore_errors=True)
    print(f"\n{'FAILED: ' + ', '.join(FAILURES) if FAILURES else 'All tests passed'}")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main_tests())
