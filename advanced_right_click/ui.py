"""Dialogs, progress and notifications (zenity + notify-send), with a terminal fallback."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
import time

from . import APP_NAME


class Cancelled(Exception):
    """The user closed a dialog or pressed Cancel."""


def _plain(text: str) -> str:
    # zenity renders some labels as Pango markup; keep file names from breaking it.
    return text.replace("&", "+").replace("<", "‹").replace(">", "›")


def _cells(cells: list[str]) -> str:
    # zenity reads list cells from stdin, one per line.
    return "".join(str(c).replace("\n", " ") + "\n" for c in cells)


class UI:
    def __init__(self, gui: bool):
        self.zenity = shutil.which("zenity")
        self.gui = bool(gui and self.zenity and (os.environ.get("DISPLAY")
                                                 or os.environ.get("WAYLAND_DISPLAY")))

    # -- low level -------------------------------------------------------------------
    def _z(self, *args, stdin: str | None = None, width: int | None = None,
           height: int | None = None):
        cmd = [self.zenity, *args, f"--title={APP_NAME}"]
        if width:
            cmd.append(f"--width={width}")
        if height:
            cmd.append(f"--height={height}")
        proc = subprocess.run(cmd, input=stdin, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, text=True)
        return proc.returncode, proc.stdout.rstrip("\n")

    # -- messages --------------------------------------------------------------------
    def notify(self, summary: str, body: str = "", error: bool = False) -> None:
        if not self.gui or not shutil.which("notify-send"):
            print(summary + (f"\n{body}" if body else ""), file=sys.stderr)
            return
        icon = "dialog-warning" if error else "emblem-ok-symbolic"
        subprocess.Popen(["notify-send", "-a", APP_NAME, "-i", icon, summary, body],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def info(self, text: str) -> None:
        if not self.gui:
            print(text, file=sys.stderr)
            return
        self._z("--info", "--no-markup", f"--text={text}", width=420)

    def error(self, text: str, details: str = "") -> None:
        if not self.gui:
            print(text, file=sys.stderr)
            if details:
                print(details, file=sys.stderr)
            return
        if details:
            self._z("--text-info", stdin=f"{text}\n\n{details}", width=640, height=360)
        else:
            self._z("--error", "--no-markup", f"--text={text}", width=420)

    def question(self, text: str, ok: str = "OK", cancel: str = "Cancel",
                 extra: str | None = None, default: str = "ok") -> str:
        """Return 'ok', 'cancel' or 'extra'. Without a GUI the default answer is used."""
        if not self.gui:
            print(f"{text} -> {default}", file=sys.stderr)
            return default
        args = ["--question", "--no-markup", f"--text={text}", f"--ok-label={ok}",
                f"--cancel-label={cancel}"]
        if extra:
            args.append(f"--extra-button={extra}")
        rc, out = self._z(*args, width=460)
        if rc == 0:
            return "ok"
        if extra and out.strip() == extra:
            return "extra"
        return "cancel"

    def text_info(self, text: str, width: int = 720, height: int = 460) -> None:
        if not self.gui:
            print(text)
            return
        self._z("--text-info", "--font=monospace", stdin=text, width=width, height=height)

    # -- input -----------------------------------------------------------------------
    def entry(self, text: str, default: str = "") -> str:
        if not self.gui:
            return default
        rc, out = self._z("--entry", f"--text={_plain(text)}", f"--entry-text={default}",
                          width=440)
        if rc != 0:
            raise Cancelled
        return out

    def choose(self, text: str, options: list[tuple[str, str]], default: str) -> str:
        """Radio list. options = [(key, label)]; returns the chosen key."""
        if not self.gui:
            return default
        args = ["--list", "--radiolist", f"--text={_plain(text)}", "--column=", "--column=key",
                "--column=Option", "--hide-column=2", "--print-column=2", "--hide-header"]
        cells = []
        for key, label in options:
            cells += ["TRUE" if key == default else "FALSE", key, label]
        rc, out = self._z(*args, stdin=_cells(cells), width=460, height=150 + 38 * len(options))
        if rc != 0 or not out:
            raise Cancelled
        return out.split("|")[0]

    def forms(self, text: str, fields: list[tuple]) -> list[str]:
        """fields: ("entry", label) or ("combo", label, [values]). Returns the values."""
        if not self.gui:
            return ["" for _ in fields]
        sep = "\x1f"
        args = ["--forms", f"--text={_plain(text)}", f"--separator={sep}"]
        for field in fields:
            if field[0] == "entry":
                args.append(f"--add-entry={field[1]}")
            else:
                args += [f"--add-combo={field[1]}", "--combo-values=" + "|".join(field[2])]
        rc, out = self._z(*args, width=460)
        if rc != 0:
            raise Cancelled
        values = out.split(sep)
        values += [""] * (len(fields) - len(values))
        return values[:len(fields)]

    def table(self, text: str, columns: list[str], rows: list[list[str]], *,
              checklist: bool = False, checked: set[int] | None = None, multiple=False,
              ok: str = "OK", width: int = 820, height: int = 520) -> list[int] | None:
        """Show rows; returns the selected/checked row indexes (None if cancelled)."""
        if not self.gui:
            for row in rows:
                print("  ".join(row))
            return sorted(checked or [])
        args = ["--list", f"--text={_plain(text)}", f"--ok-label={ok}", "--separator=\n"]
        if checklist:
            args += ["--checklist", "--column=", "--column=id", "--hide-column=2",
                     "--print-column=2"]
        else:
            args += ["--column=id", "--hide-column=1", "--print-column=1"]
            if multiple:
                args.append("--multiple")
        args += [f"--column={c}" for c in columns]
        cells = []
        for idx, row in enumerate(rows):
            if checklist:
                cells.append("TRUE" if checked and idx in checked else "FALSE")
            cells.append(str(idx))
            cells += [cell if cell else " " for cell in row]
        rc, out = self._z(*args, stdin=_cells(cells), width=width, height=height)
        if rc != 0:
            return None
        return [int(x) for x in out.split("\n") if x.strip().isdigit()]

    # -- progress --------------------------------------------------------------------
    def progress(self, title: str) -> "Progress":
        return Progress(self, title)


class Progress:
    """A zenity progress window that only appears if the work takes longer than a moment."""

    DELAY = 0.8

    def __init__(self, ui: UI, title: str):
        self.ui, self.title = ui, title
        self.fraction, self.text = 0.0, title
        self.cancelled = False
        self._done = False
        self._proc = None
        self._lock = threading.Lock()
        self._start = time.monotonic()
        self._thread = None
        self._last_tty = 0.0
        if ui.gui:
            self._thread = threading.Thread(target=self._loop, daemon=True)
            self._thread.start()

    def set(self, fraction: float, text: str | None = None) -> None:
        with self._lock:
            self.fraction = max(0.0, min(fraction, 1.0))
            if text is not None:
                self.text = text
        if not self.ui.gui and time.monotonic() - self._last_tty > 1.0:
            self._last_tty = time.monotonic()
            print(f"  {int(self.fraction * 100):3d}%  {self.text}", file=sys.stderr)

    def _loop(self):
        sent = (None, None)
        while not self._done:
            time.sleep(0.15)
            if self._done:
                break
            if self._proc is None:
                if time.monotonic() - self._start < self.DELAY:
                    continue
                self._proc = subprocess.Popen(
                    [self.ui.zenity, "--progress", f"--title={APP_NAME}",
                     f"--text={_plain(self.title)}", "--percentage=0", "--auto-close",
                     "--width=460"],
                    stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL, text=True)
            if self._proc.poll() is not None:
                if self._proc.returncode != 0 and not self._done:
                    self.cancelled = True
                return
            with self._lock:
                state = (min(int(self.fraction * 100), 99), self.text)
            if state != sent:
                try:
                    self._proc.stdin.write(f"{state[0]}\n# {_plain(state[1])}\n")
                    self._proc.stdin.flush()
                except (BrokenPipeError, OSError):
                    self.cancelled = not self._done
                    return
                sent = state

    def close(self) -> None:
        self._done = True
        if self._thread:
            self._thread.join(timeout=1)
        if self._proc and self._proc.poll() is None:
            try:
                self._proc.stdin.write("100\n")
                self._proc.stdin.close()
            except (BrokenPipeError, OSError):
                pass
            try:
                self._proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self._proc.terminate()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
