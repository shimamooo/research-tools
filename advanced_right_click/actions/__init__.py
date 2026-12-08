"""Action handlers. Each module registers functions with @handler(action_id)."""

from __future__ import annotations

import importlib

HANDLERS: dict = {}

MODULES = {"img": "images", "pdf": "pdf", "doc": "pdf", "vid": "media", "aud": "media",
           "av": "media", "file": "files", "dir": "folders", "shot": "shots"}


def handler(action_id: str):
    def register(fn):
        HANDLERS[action_id] = fn
        return fn
    return register


def get(action_id: str):
    prefix = action_id.split(".", 1)[0]
    module = MODULES.get(prefix)
    if module:
        importlib.import_module(f"{__name__}.{module}")
    return HANDLERS.get(action_id)
