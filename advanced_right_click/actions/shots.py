"""Hand images over to the screenshot tool's editor or pin windows."""

from __future__ import annotations

import os
import subprocess

from .. import config
from ..job import Ctx
from . import handler

LAUNCHER = os.path.join(config.DATA_DIR, "bin", "advanced-screenshot")


def _run(verb: str, files: list[str]) -> None:
    subprocess.Popen([LAUNCHER, verb, *files], stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)


@handler("shot.annotate")
def annotate(ctx: Ctx, files: list[str]):
    _run("annotate", files)


@handler("shot.pin")
def pin(ctx: Ctx, files: list[str]):
    _run("pin", files)
