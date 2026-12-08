"""Tiny timeline animations driven by GLib timeouts."""

from __future__ import annotations

import time

from gi.repository import GLib


def ease_out(t: float) -> float:
    return 1 - (1 - t) ** 3


def ease_in_out(t: float) -> float:
    return 4 * t ** 3 if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


class Animation:
    def __init__(self, duration_ms: int, step, done=None, easing=ease_out):
        self.duration = duration_ms / 1000.0
        self.step, self.done, self.easing = step, done, easing
        self.start = time.monotonic()
        self.cancelled = False
        step(easing(0.0))
        self.source = GLib.timeout_add(16, self._tick)

    def _tick(self):
        if self.cancelled:
            return False
        t = min(1.0, (time.monotonic() - self.start) / self.duration) if self.duration else 1.0
        self.step(self.easing(t))
        if t >= 1.0:
            if self.done:
                self.done()
            return False
        return True

    def cancel(self):
        self.cancelled = True
