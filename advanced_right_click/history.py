"""Undo history. Every run that changes files writes a manifest of what it did.

Replaced originals are moved into a private backup folder and restored by "Undo last action".
Backups expire after `keep_backups_days`. Standard library only (the extension reads it).
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import time
import uuid

from . import config


def stat_sig(path: str):
    try:
        st = os.stat(path)
    except OSError:
        return None
    if os.path.isdir(path):
        return ["dir"]
    return [st.st_size, st.st_mtime_ns]


def unchanged(path: str, sig) -> bool:
    if sig is None:
        return True
    return stat_sig(path) == sig


def trash(path: str) -> None:
    """Move a file or folder to the desktop Trash (raises on failure)."""
    proc = subprocess.run(["gio", "trash", "--", path], stdout=subprocess.DEVNULL,
                          stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0:
        raise OSError(proc.stderr.strip() or f"could not move {path} to the Trash")


def restore_from_trash(original: str) -> bool:
    proc = subprocess.run(["gio", "trash", "--list"], capture_output=True, text=True)
    if proc.returncode != 0:
        return False
    hits = []
    for line in proc.stdout.splitlines():
        uri, _, orig = line.partition("\t")
        if orig == original:
            hits.append(uri)
    if not hits:
        return False
    # GLib names repeated deletions "name.2.ext", "name.3.ext"…; the longest/last is newest.
    uri = sorted(hits, key=lambda u: (len(u), u))[-1]
    return subprocess.run(["gio", "trash", "--restore", uri], stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL).returncode == 0


class Batch:
    """One user action. Records are appended as files change, so a crash stays undoable."""

    def __init__(self, title: str):
        now = time.time()
        # Sortable to the microsecond, so "last" really is the most recent action.
        stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(now)) + f".{int(now % 1 * 1e6):06d}"
        self.id = f"{stamp}-{uuid.uuid4().hex[:6]}"
        self.dir = os.path.join(config.HISTORY_DIR, self.id)
        self.backup_dir = os.path.join(self.dir, "backups")
        self.title = title
        self.created = now
        self.records: list[dict] = []
        self._lock = threading.Lock()
        self._counter = 0

    def _ensure_dir(self):
        os.makedirs(self.backup_dir, exist_ok=True)

    def backup(self, path: str) -> str:
        """Move `path` into this batch's backup folder and return where it went."""
        with self._lock:
            self._ensure_dir()
            self._counter += 1
            dest = os.path.join(self.backup_dir, f"{self._counter:05d}-{os.path.basename(path)}")
        shutil.move(path, dest)
        return dest

    def add(self, op: str, **fields) -> None:
        with self._lock:
            self._ensure_dir()
            self.records.append({"op": op, **fields})
            self._write()

    def _write(self):
        manifest = {"title": self.title, "created": self.created, "undone": False,
                    "records": self.records}
        tmp = os.path.join(self.dir, "manifest.json.tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(manifest, fh, indent=1)
        os.replace(tmp, os.path.join(self.dir, "manifest.json"))

    def finish(self) -> None:
        if not self.records and os.path.isdir(self.dir):
            shutil.rmtree(self.dir, ignore_errors=True)


# --------------------------------------------------------------------------- reading/undo

def _batches_newest_first():
    try:
        names = sorted(os.listdir(config.HISTORY_DIR), reverse=True)
    except OSError:
        return
    for name in names:
        path = os.path.join(config.HISTORY_DIR, name)
        try:
            with open(os.path.join(path, "manifest.json"), encoding="utf-8") as fh:
                yield path, json.load(fh)
        except (OSError, ValueError):
            continue


def last_undoable():
    """(batch_dir, manifest) of the newest batch that can still be undone, or None."""
    for path, manifest in _batches_newest_first():
        if not manifest.get("undone") and manifest.get("records"):
            return path, manifest
    return None


def _remove(path: str) -> None:
    if os.path.isdir(path) and not os.path.islink(path):
        shutil.rmtree(path)
    else:
        os.unlink(path)


def undo(batch_dir: str, manifest: dict):
    """Reverse a batch. Returns (restored_count, problems)."""
    restored, problems = 0, []
    for rec in reversed(manifest["records"]):
        op = rec["op"]
        try:
            if op == "replace":
                src, out, backup = rec["src"], rec["out"], rec["backup"]
                if os.path.lexists(out):
                    if not unchanged(out, rec.get("sig")):
                        problems.append(f"{out} was changed afterwards; left as is")
                        continue
                    _remove(out)
                if os.path.lexists(src):
                    problems.append(f"{src} exists again; backup kept at {backup}")
                    continue
                shutil.move(backup, src)
                restored += 1
            elif op == "trashed":
                src, out = rec["src"], rec.get("out")
                aside = None
                if out and os.path.lexists(out):
                    if not unchanged(out, rec.get("sig")):
                        problems.append(f"{out} was changed afterwards; left as is")
                        continue
                    # Set the result aside first; put it back if the restore fails.
                    aside = os.path.join(os.path.dirname(out),
                                         f".arc-undo-{uuid.uuid4().hex[:8]}")
                    os.rename(out, aside)
                if restore_from_trash(src):
                    if aside:
                        _remove(aside)
                    restored += 1
                else:
                    if aside:
                        os.rename(aside, out)
                    problems.append(f"could not restore {src} from the Trash "
                                    "(open the Trash to restore it by hand)")
            elif op == "removed":  # an existing file that a result overwrote
                if os.path.lexists(rec["src"]):
                    problems.append(f"{rec['src']} exists; backup kept at {rec['backup']}")
                    continue
                shutil.move(rec["backup"], rec["src"])
                restored += 1
            elif op == "create":
                out = rec["out"]
                if not os.path.lexists(out):
                    continue
                if not unchanged(out, rec.get("sig")):
                    problems.append(f"{out} was changed afterwards; left as is")
                    continue
                try:
                    trash(out)
                except OSError:
                    _remove(out)
                restored += 1
            elif op == "move":
                src, dst = rec["src"], rec["dst"]
                if os.path.lexists(src):
                    problems.append(f"{src} already exists; {dst} left as is")
                    continue
                if not os.path.lexists(dst):
                    problems.append(f"{dst} is missing")
                    continue
                os.makedirs(os.path.dirname(src), exist_ok=True)
                os.rename(dst, src)
                restored += 1
            elif op == "mkdir":
                try:
                    os.rmdir(rec["path"])  # only if empty
                except OSError:
                    pass
        except OSError as exc:
            problems.append(f"{rec.get('src') or rec.get('out')}: {exc}")
    if problems:
        manifest["undone"] = True
        with open(os.path.join(batch_dir, "manifest.json"), "w", encoding="utf-8") as fh:
            json.dump(manifest, fh, indent=1)
    else:
        shutil.rmtree(batch_dir, ignore_errors=True)
    return restored, problems


def prune(days: float) -> None:
    cutoff = time.time() - days * 86400
    try:
        names = os.listdir(config.HISTORY_DIR)
    except OSError:
        return
    for name in names:
        path = os.path.join(config.HISTORY_DIR, name)
        try:
            if os.path.getmtime(path) < cutoff:
                shutil.rmtree(path, ignore_errors=True)
        except OSError:
            pass


def backup_size() -> int:
    total = 0
    for root, _dirs, files in os.walk(config.HISTORY_DIR):
        for f in files:
            try:
                total += os.lstat(os.path.join(root, f)).st_size
            except OSError:
                pass
    return total


def clear() -> None:
    shutil.rmtree(config.HISTORY_DIR, ignore_errors=True)
