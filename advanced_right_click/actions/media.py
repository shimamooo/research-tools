"""Video and audio actions (ffmpeg)."""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile

from ..job import Ctx, Skip, count, human_size, split_name, tagged
from ..ui import Cancelled
from . import handler

MP4_AUDIO = {"aac", "mp3", "alac", "ac3", "eac3"}


class Info:
    def __init__(self, data: dict):
        fmt = data.get("format", {})
        self.duration = float(fmt.get("duration") or 0) or None
        streams = data.get("streams", [])
        self.video = [s for s in streams if s.get("codec_type") == "video"
                      and not s.get("disposition", {}).get("attached_pic")]
        self.covers = [s for s in streams if s.get("codec_type") == "video"
                       and s.get("disposition", {}).get("attached_pic")]
        # Only tracks ffmpeg can decode: iPhone 16+ clips carry an extra spatial-audio
        # track (APAC) with no codec_name, and mapping it makes every conversion fail.
        self.audio = [s for s in streams if s.get("codec_type") == "audio"
                      and s.get("codec_name") not in (None, "", "none", "unknown")]

    @property
    def audio_maps(self):
        return [arg for s in self.audio for arg in ("-map", f"0:{s['index']}")]

    @property
    def a0(self):
        return f"0:{self.audio[0]['index']}" if self.audio else "0:a:0"

    @property
    def vcodec(self):
        return self.video[0].get("codec_name") if self.video else None

    @property
    def acodecs(self):
        return [s.get("codec_name") for s in self.audio]


def probe(path: str) -> Info:
    proc = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format",
                           "-show_streams", path], capture_output=True, text=True)
    if proc.returncode != 0:
        raise Skip("not a readable media file")
    return Info(json.loads(proc.stdout or "{}"))


def ffmpeg(ctx: Ctx, before_input: list, path: str, out_args: list, out: str,
           duration: float | None, progress) -> None:
    cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-y", "-loglevel", "error", "-nostats",
           "-progress", "pipe:1", *before_input, "-i", path, *out_args, out]
    with tempfile.TemporaryFile(mode="w+") as err:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=err, text=True)
        try:
            for line in proc.stdout:
                if ctx.stop_requested():
                    proc.kill()
                    proc.wait()
                    raise Cancelled
                key, _, value = line.strip().partition("=")
                if key in ("out_time_us", "out_time_ms") and duration and value.isdigit():
                    progress(int(value) / 1e6 / duration)
            proc.wait()
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
        if proc.returncode != 0:
            err.seek(0)
            lines = [ln for ln in err.read().strip().splitlines() if ln.strip()]
            raise RuntimeError(lines[-1] if lines else f"ffmpeg failed ({proc.returncode})")


def _even():
    return "scale=trunc(iw/2)*2:trunc(ih/2)*2"


def _transform(ctx: Ctx, files: list[str], ext: str, tag: str, build, verb: str):
    """Run ffmpeg per file and replace/keep the original according to settings."""
    plan = ctx.plan([(p, ctx.target(p, ext, tag)) for p in files])
    saved = [0]

    def one(path, progress):
        info = probe(path)
        target, overwrite = plan[path]
        jobs = build(path, info)  # list of attempts: [(before_input, out_args)]
        with ctx.temp_for(target) as tmp:
            for attempt, (pre, args) in enumerate(jobs):
                try:
                    ffmpeg(ctx, pre, path, args, tmp, info.duration, progress)
                    break
                except RuntimeError:
                    if attempt == len(jobs) - 1:
                        raise
            if tag == "compressed" and os.path.getsize(tmp) >= os.path.getsize(path) * 0.95:
                raise Skip("already compact")
            saved[0] += os.path.getsize(path) - os.path.getsize(tmp)
            ctx.commit(path, tmp, target, overwrite)

    ctx.each(files, one, verb=verb)
    return saved[0]


@handler("vid.mp4")
def to_mp4(ctx: Ctx, files: list[str]):
    def build(path, info: Info):
        if not info.video:
            raise Skip("no video stream")
        meta = ["-map_metadata", "0", "-movflags", "+faststart"]
        copy_ok = info.vcodec in ("h264", "hevc") and all(a in MP4_AUDIO for a in info.acodecs)
        transcode = (["-map", "0:v:0", *info.audio_maps, "-c:v", "libx264", "-crf", "20",
                      "-preset", "medium", "-pix_fmt", "yuv420p", "-vf", _even(), "-c:a", "aac",
                      "-b:a", "192k"] + meta)
        if copy_ok:
            tag = ["-tag:v", "hvc1"] if info.vcodec == "hevc" else []
            remux = ["-map", "0:v:0", *info.audio_maps, "-c", "copy", *tag] + meta
            return [([], remux), ([], transcode)]
        return [([], transcode)]

    _transform(ctx, files, ".mp4", "mp4", build, "Converting")
    ctx.report(f"Converted {count(len(ctx.result.done), 'video')} to MP4")


@handler("vid.compress")
def compress(ctx: Ctx, files: list[str]):
    def build(path, info: Info):
        if not info.video:
            raise Skip("no video stream")
        scale = ("scale='if(gte(iw,ih),min(1920,iw),-2)':'if(gte(iw,ih),-2,min(1920,ih))',"
                 + _even())
        return [([], ["-map", "0:v:0", *info.audio_maps, "-c:v", "libx264", "-crf", "26",
                      "-preset", "medium", "-pix_fmt", "yuv420p", "-vf", scale, "-c:a", "aac",
                      "-b:a", "128k", "-map_metadata", "0", "-movflags", "+faststart"])]

    saved = _transform(ctx, files, ".mp4", "compressed", build, "Compressing")
    ctx.report(f"Compressed {count(len(ctx.result.done), 'video')}",
               f"Saved {human_size(saved)}" if saved > 0 else "")


def _created(ctx: Ctx, files: list[str], make_dest, build, verb: str):
    """Run ffmpeg per file, writing a new file next to the original."""
    made = []

    def one(path, progress):
        info = probe(path)
        dest_name, jobs = build(path, info)
        dest = ctx.unique(os.path.join(os.path.dirname(path), dest_name))
        with ctx.temp_for(dest) as tmp:
            for attempt, (pre, args) in enumerate(jobs):
                try:
                    ffmpeg(ctx, pre, path, args, tmp, info.duration, progress)
                    break
                except RuntimeError:
                    if attempt == len(jobs) - 1:
                        raise
            ctx.commit_new(tmp, dest)
        made.append(dest)

    ctx.each(files, one, verb=verb)
    return made


@handler("vid.audio")
def extract_audio(ctx: Ctx, files: list[str]):
    def build(path, info: Info):
        if not info.audio:
            raise Skip("no sound")
        stem = split_name(path)[1]
        codec = info.acodecs[0]
        encode = ["-map", info.a0, "-vn", "-c:a", "aac", "-b:a", "192k", "-map_metadata", "0"]
        if codec == "aac":
            return f"{stem}.m4a", [([], ["-map", info.a0, "-vn", "-c:a", "copy",
                                         "-map_metadata", "0"]), ([], encode)]
        if codec == "mp3":
            return f"{stem}.mp3", [([], ["-map", info.a0, "-vn", "-c:a", "copy"])]
        return f"{stem}.m4a", [([], encode)]

    made = _created(ctx, files, None, build, "Extracting from")
    ctx.report(f"Extracted audio from {count(len(made), 'video')}",
               "\n".join(os.path.basename(m) for m in made[:5]))


@handler("vid.mute")
def mute(ctx: Ctx, files: list[str]):
    def build(path, info: Info):
        if not info.video:
            raise Skip("no video stream")
        name = os.path.basename(tagged(path, "no sound"))
        faststart = ["-movflags", "+faststart"] if path.lower().endswith(
            (".mp4", ".mov", ".m4v")) else []
        return name, [([], ["-map", "0:v", "-c", "copy", "-an", "-map_metadata", "0",
                            *faststart])]

    made = _created(ctx, files, None, build, "Muting")
    n = len(made)
    ctx.report(f"Made {n} silent {'copy' if n == 1 else 'copies'}",
               "\n".join(os.path.basename(m) for m in made[:5]))


@handler("vid.gif")
def make_gif(ctx: Ctx, files: list[str]):
    def build(path, info: Info):
        if not info.video:
            raise Skip("no video stream")
        graph = ("fps=12,scale='if(gte(iw,ih),480,-1)':'if(gte(iw,ih),-1,480)':flags=lanczos,"
                 "split[a][b];[a]palettegen=stats_mode=diff[p];"
                 "[b][p]paletteuse=dither=bayer:bayer_scale=4")
        return f"{split_name(path)[1]}.gif", [([], ["-t", "30", "-filter_complex", graph,
                                                    "-loop", "0"])]

    made = _created(ctx, files, None, build, "Making GIF from")
    long_ones = []
    for path in files:
        try:
            if (probe(path).duration or 0) > 30:
                long_ones.append(path)
        except Skip:
            pass
    ctx.report(f"Created {count(len(made), 'GIF')}",
               "Only the first 30 seconds were used." if long_ones else "")


def parse_time(text: str) -> float | None:
    """'90', '1:30', '1:02:03.5' → seconds; '' → None."""
    text = text.strip().replace(",", ".")
    if not text:
        return None
    if not re.fullmatch(r"\d+(?::\d{1,2}){0,2}(?:\.\d+)?", text):
        raise ValueError(text)
    secs = 0.0
    for part in text.split(":"):
        secs = secs * 60 + float(part)
    return secs


def fmt_time(secs: float) -> str:
    m, s = divmod(secs, 60)
    h, m = divmod(int(m), 60)
    return f"{h}:{m:02d}:{s:06.3f}" if h else f"{m}:{s:06.3f}"


@handler("av.trim")
def trim(ctx: Ctx, files: list[str]):
    def ask():
        hint = ""
        if len(files) == 1:
            try:
                d = probe(files[0]).duration
                hint = f"\nLength: {fmt_time(d).rstrip('0').rstrip('.')}" if d else ""
            except Skip:
                pass
        start, end = ctx.ui.forms(
            "Keep the part between these times (like 0:05 or 1:02:30).\n"
            f"Leave End empty to keep everything after Start.{hint}",
            [("entry", "Start"), ("entry", "End")])
        return f"{start or '0'}-{end}"

    spec = ctx.opt("range", ask, None)
    if not spec:
        return
    start_s, _, end_s = spec.partition("-")
    try:
        start = parse_time(start_s) or 0.0
        end = parse_time(end_s)
    except ValueError as exc:
        ctx.ui.error(f"“{exc}” is not a time. Use seconds (90) or minutes:seconds (1:30).")
        return
    if end is not None and end <= start:
        ctx.ui.error("End must be after Start.")
        return

    def build(path, info: Info):
        if info.duration and start >= info.duration:
            raise Skip("shorter than the start time")
        length = ((min(end, info.duration) if info.duration else end) - start) if end else None
        pre = ["-ss", f"{start:.3f}"]
        dur = ["-t", f"{length:.3f}"] if length else []
        folder, stem, ext = split_name(path)
        if info.video:
            if ext.lower() not in (".mp4", ".mov", ".m4v", ".mkv"):
                ext = ".mp4"
            args = [*dur, "-map", "0:v:0", *info.audio_maps, "-c:v", "libx264", "-crf", "18",
                    "-preset", "veryfast", "-pix_fmt", "yuv420p", "-vf", _even(), "-c:a", "aac",
                    "-b:a", "192k", "-map_metadata", "0"]
            if ext != ".mkv":
                args += ["-movflags", "+faststart"]
        else:
            args = [*dur, *info.audio_maps, "-c", "copy", "-map_metadata", "0"]
        return f"{stem} (trimmed){ext}", [(pre, args)]

    made = _created(ctx, files, None, build, "Trimming")
    ctx.report(f"Trimmed {count(len(made), 'file')}",
               "\n".join(os.path.basename(m) for m in made[:5]))


def _audio(ext: str, label: str, codec_args: list):
    def run(ctx: Ctx, files: list[str]):
        def build(path, info: Info):
            if not info.audio:
                raise Skip("no sound")
            base = ["-map", info.a0, *codec_args, "-map_metadata", "0"]
            with_cover = ["-map", info.a0, "-map", "0:v:0?", *codec_args, "-c:v", "copy",
                          "-disposition:v:0", "attached_pic", "-map_metadata", "0"]
            return [([], with_cover), ([], base)] if info.covers else [([], base)]

        _transform(ctx, files, ext, label.lower(), build, "Converting")
        ctx.report(f"Converted {count(len(ctx.result.done), 'file')} to {label}")
    return run


handler("aud.mp3")(_audio(".mp3", "MP3", ["-c:a", "libmp3lame", "-q:a", "2",
                                          "-id3v2_version", "3"]))
handler("aud.m4a")(_audio(".m4a", "M4A", ["-c:a", "aac", "-b:a", "192k", "-movflags",
                                          "+faststart"]))
