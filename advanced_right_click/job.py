"""Running an action over a selection: options, output naming, safe replacement, reporting."""

from __future__ import annotations

import contextlib
import os
import re
import shutil
import stat
import threading
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor

from . import config, history
from .ui import UI, Cancelled


class Skip(Exception):
    """This file is left alone (the reason is shown in the summary)."""


def natural_key(path: str):
    name = os.path.basename(path).lower()
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", name)]


def split_name(path: str):
    """('/dir', 'photo', '.jpg'); dotfiles and folders have no extension."""
    folder, name = os.path.split(path)
    if os.path.isdir(path) or name.startswith(".") and name.count(".") == 1:
        return folder, name, ""
    stem, dot, ext = name.rpartition(".")
    if not dot or not stem:
        return folder, name, ""
    return folder, stem, "." + ext


def tagged(path: str, tag: str, ext: str | None = None) -> str:
    folder, stem, old_ext = split_name(path)
    return os.path.join(folder, f"{stem} ({tag}){old_ext if ext is None else ext}")


def human_size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n} B"


class Result:
    def __init__(self):
        self.done: list[str] = []
        self.skipped: list[tuple[str, str]] = []
        self.failed: list[tuple[str, str]] = []
        self.notes: list[str] = []
        self.lock = threading.Lock()


class Ctx:
    """Everything an action handler needs."""

    def __init__(self, action_id: str, title: str, paths: list[str], options: dict, gui: bool):
        self.action_id = action_id
        self.title = title
        self.paths = paths
        self.options = options
        self.settings = config.load()
        self.ui = UI(gui)
        self.mode = self.settings["originals"]
        self.batch = history.Batch(title)
        self.result = Result()
        self._claimed: set[str] = set()
        self._claim_lock = threading.Lock()
        self.cancelled = False
        self._prog = None
        history.prune(float(self.settings.get("keep_backups_days", 14)))

    # -- options ---------------------------------------------------------------------
    def opt(self, key: str, ask, default=None):
        """A value from `-o key=value`, else from a dialog (`ask()`), else the default."""
        if key in self.options:
            return self.options[key]
        if self.ui.gui:
            return ask()
        return default

    # -- naming ----------------------------------------------------------------------
    def target(self, src: str, ext: str | None = None, tag: str = "edited") -> str:
        """Where the result for `src` goes. `ext` (with dot) changes the format."""
        folder, stem, old_ext = split_name(src)
        if ext is not None and ext.lower() != old_ext.lower():
            return os.path.join(folder, stem + ext)
        if self.mode == "keep":
            return tagged(src, tag, ext if ext is not None else old_ext)
        return src

    def unique(self, path: str) -> str:
        """`path`, or 'name (2).ext' etc. if it exists or is already taken by this run."""
        with self._claim_lock:
            folder, stem, ext = split_name(path)
            if os.path.isdir(path):
                stem, ext = os.path.basename(path), ""
            candidate, n = path, 1
            while os.path.lexists(candidate) or candidate in self._claimed:
                n += 1
                candidate = os.path.join(folder, f"{stem} ({n}){ext}")
            self._claimed.add(candidate)
            return candidate

    def plan(self, pairs: list[tuple[str, str]]) -> dict[str, tuple[str, bool]]:
        """Resolve collisions for [(src, target)] -> {src: (target, overwrite_existing)}.

        Asks once if some targets already exist (or two sources would get the same name).
        """
        seen: dict[str, str] = {}
        conflicts = []
        for src, dst in pairs:
            if dst != src and (os.path.lexists(dst) or dst in seen):
                conflicts.append((src, dst))
            seen.setdefault(dst, src)
        choice = "keep"
        if conflicts:
            example = os.path.basename(conflicts[0][1])
            n = len(conflicts)
            msg = (f"{n} result{'s' if n > 1 else ''} would get a name that is already taken, "
                   f"for example “{example}”.\n\nKeep both (the new file gets a number), "
                   f"or replace the existing file{'s' if n > 1 else ''}?")
            ans = self.ui.question(msg, ok="Keep both", cancel="Cancel", extra="Replace")
            if ans == "cancel":
                raise Cancelled
            choice = "replace" if ans == "extra" else "keep"
        conflict_srcs = {s for s, _ in conflicts}
        plan = {}
        with self._claim_lock:
            for src, dst in pairs:
                if dst == src or src not in conflict_srcs:
                    self._claimed.add(dst)
        for src, dst in pairs:
            if src in conflict_srcs:
                if choice == "replace" and dst not in self._claimed:
                    with self._claim_lock:
                        self._claimed.add(dst)
                    plan[src] = (dst, True)
                else:
                    plan[src] = (self.unique(dst), False)
            else:
                plan[src] = (dst, False)
        return plan

    @contextlib.contextmanager
    def temp_for(self, target: str):
        """A hidden temporary path next to `target` (same extension); removed on failure."""
        folder, stem, ext = split_name(target)
        tmp = os.path.join(folder, f".{stem[:60]}.arc-{uuid.uuid4().hex[:8]}{ext}")
        try:
            yield tmp
        finally:
            if os.path.lexists(tmp):
                if os.path.isdir(tmp):
                    shutil.rmtree(tmp, ignore_errors=True)
                else:
                    os.unlink(tmp)

    # -- committing results ----------------------------------------------------------
    def _displace_existing(self, path: str) -> None:
        """Make room for a result that overwrites an unrelated existing file."""
        if self.mode == "trash":
            history.trash(path)
            self.batch.add("trashed", src=path, out=None)
        else:
            backup = self.batch.backup(path)
            self.batch.add("removed", src=path, backup=backup)

    def commit(self, src: str, tmp: str, target: str, overwrite: bool = False,
               copy_times: bool = True) -> None:
        """Put a finished result in place of (or next to) its original `src`."""
        st = os.stat(src)
        os.chmod(tmp, stat.S_IMODE(st.st_mode) | stat.S_IRUSR | stat.S_IWUSR)
        if copy_times:
            os.utime(tmp, ns=(st.st_atime_ns, st.st_mtime_ns))
        if target != src and os.path.lexists(target):
            if not overwrite:
                raise FileExistsError(f"{os.path.basename(target)} appeared while working")
            self._displace_existing(target)

        if self.mode == "keep":
            os.replace(tmp, target)
            self.batch.add("create", out=target, sig=history.stat_sig(target))
        elif self.mode == "trash":
            if target == src:
                history.trash(src)
                os.replace(tmp, target)
            else:
                os.replace(tmp, target)
                history.trash(src)
            self.batch.add("trashed", src=src, out=target, sig=history.stat_sig(target))
        else:  # replace, keeping a private backup for undo
            if target == src:
                backup = self.batch.backup(src)
                try:
                    os.replace(tmp, target)
                except OSError:
                    shutil.move(backup, src)
                    raise
            else:
                os.replace(tmp, target)
                backup = self.batch.backup(src)
            self.batch.add("replace", src=src, backup=backup, out=target,
                           sig=history.stat_sig(target))

    def commit_new(self, tmp: str, dest: str) -> None:
        """Put a brand-new output (not replacing anything) at `dest`."""
        if os.path.lexists(dest):
            raise FileExistsError(f"{os.path.basename(dest)} appeared while working")
        os.replace(tmp, dest)
        self.batch.add("create", out=dest, sig=history.stat_sig(dest))

    def record_move(self, src: str, dst: str) -> None:
        self.batch.add("move", src=src, dst=dst)

    def record_mkdir(self, path: str) -> None:
        self.batch.add("mkdir", path=path)

    # -- iterating -------------------------------------------------------------------
    def each(self, files: list[str], fn, *, workers: int = 1, verb: str = "Working on"):
        """Call fn(path, progress_cb) for each file with a progress window."""
        total = len(files)
        res = self.result
        counter = {"started": 0, "finished": 0}
        lock = threading.Lock()

        with self.ui.progress(self.title) as prog:
            self._prog = prog

            def sub_progress(fraction: float):
                with lock:
                    done = counter["finished"]
                prog.set((done + max(0.0, min(fraction, 1.0))) / total)

            def run_one(path: str):
                if prog.cancelled or self.cancelled:
                    return
                with lock:
                    counter["started"] += 1
                    n = counter["started"]
                prog.set(counter["finished"] / total,
                         f"{verb} {os.path.basename(path)} ({n} of {total})")
                try:
                    fn(path, sub_progress if workers == 1 else (lambda f: None))
                    with res.lock:
                        res.done.append(path)
                except Skip as exc:
                    with res.lock:
                        res.skipped.append((path, str(exc)))
                except Cancelled:
                    self.cancelled = True
                except Exception as exc:  # noqa: BLE001 - report every failure per file
                    msg = str(exc) or exc.__class__.__name__
                    if os.environ.get("ARC_DEBUG"):
                        traceback.print_exc()
                    with res.lock:
                        res.failed.append((path, msg))
                finally:
                    with lock:
                        counter["finished"] += 1
                    prog.set(counter["finished"] / total)

            if workers > 1 and total > 1:
                with ThreadPoolExecutor(max_workers=min(workers, total)) as pool:
                    list(pool.map(run_one, files))
            else:
                for path in files:
                    run_one(path)
            if prog.cancelled:
                self.cancelled = True
            self._prog = None

    def stop_requested(self) -> bool:
        """True once the user pressed Cancel on the progress window."""
        return self.cancelled or bool(self._prog and self._prog.cancelled)

    # -- reporting -------------------------------------------------------------------
    def report(self, summary: str, body: str = "") -> None:
        res = self.result
        lines = [body] if body else []
        if self.cancelled:
            summary = f"Stopped: {summary}"
        if res.skipped:
            reasons = {}
            for _p, why in res.skipped:
                reasons[why] = reasons.get(why, 0) + 1
            lines.append("Skipped " + ", ".join(f"{n} ({why})" for why, n in reasons.items()))
        lines += res.notes
        if res.failed:
            details = "\n".join(f"• {os.path.basename(p)}: {msg}" for p, msg in res.failed[:50])
            if len(res.failed) > 50:
                details += f"\n… and {len(res.failed) - 50} more"
            head = f"{summary}\n{len(res.failed)} file(s) could not be processed:"
            if lines:
                head = f"{summary}\n" + "\n".join(lines) + f"\n\n{len(res.failed)} failed:"
            self.ui.error(head, details)
        else:
            self.ui.notify(summary, "\n".join(lines))

    def finish(self) -> None:
        self.batch.finish()


def count(n: int, word: str) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {word}s"
