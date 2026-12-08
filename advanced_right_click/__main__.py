"""Command line: advanced-right-click ACTION [FILES…] [-o key=value]… [--gui|--no-gui]

The Nautilus extension calls this; it also works on its own from a terminal, e.g.
    advanced-right-click img.jpeg ~/Pictures/*.HEIC
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
import traceback

from . import APP_NAME, __version__, catalog, config, history
from .ui import UI, Cancelled


def cmd_list() -> None:
    width = max(len(a.id) for a in catalog.ACTIONS)
    for category in catalog.CATEGORIES:
        print(f"\n{category}")
        for a in catalog.ACTIONS:
            if a.category == category:
                extra = "  [in Files only]" if a.inprocess else ""
                print(f"  {a.id:<{width}}  {a.label}{extra}")
    print("\nOther\n  undo" + " " * (width - 2) + "  Undo last action\n  settings"
          + " " * (width - 6) + "  Settings")


def cmd_undo(ui: UI) -> int:
    found = history.last_undoable()
    if not found:
        ui.info("There is nothing to undo.")
        return 0
    batch_dir, manifest = found
    when = time.strftime("%H:%M on %b %d", time.localtime(manifest.get("created", 0)))
    n = len(manifest.get("records", []))
    if ui.question(f"Undo “{manifest['title']}” from {when}?\n\n"
                   f"This reverses {n} file change{'s' if n != 1 else ''}.",
                   ok="Undo") != "ok":
        return 1
    restored, problems = history.undo(batch_dir, manifest)
    if problems:
        ui.error(f"Undid “{manifest['title']}” with some problems:", "\n".join(problems))
    else:
        ui.notify(f"Undid “{manifest['title']}”",
                  f"{restored} item{'s' if restored != 1 else ''} restored")
    return 0


def cmd_settings(ui: UI) -> int:
    settings = config.load()
    while True:
        size = history.backup_size()
        options = [
            ("originals", f"When converting or editing: {config.ORIGINALS_MODES[settings['originals']]}"),
            ("jpeg", f"JPEG quality: {settings['jpeg_quality']}"),
            ("days", f"Keep undo backups for: {settings['keep_backups_days']} days"),
            ("clear", f"Delete undo backups now ({_size(size)})"),
            ("file", "Open the settings file (quick actions, hidden items, other qualities)…"),
        ]
        try:
            choice = ui.choose("Choose a setting to change:", options, "originals")
        except Cancelled:
            return 0
        try:
            if choice == "originals":
                settings["originals"] = ui.choose(
                    "What should happen to the original file when you convert or edit it?",
                    list(config.ORIGINALS_MODES.items()), settings["originals"])
            elif choice == "jpeg":
                q = ui.choose("JPEG quality (higher = better looking, bigger files):",
                              [(str(v), str(v) + (" (default)" if v == 92 else ""))
                               for v in (75, 80, 85, 90, 92, 95, 98, 100)],
                              str(settings["jpeg_quality"]))
                settings["jpeg_quality"] = int(q)
            elif choice == "days":
                d = ui.choose("Delete backups of replaced originals after:",
                              [(str(v), f"{v} days") for v in (1, 3, 7, 14, 30, 90)],
                              str(settings["keep_backups_days"]))
                settings["keep_backups_days"] = int(d)
            elif choice == "clear":
                if ui.question(f"Delete all undo backups ({_size(size)})? "
                               "Undo will no longer be possible.", ok="Delete") == "ok":
                    history.clear()
                continue
            elif choice == "file":
                config.save(settings)
                subprocess.Popen(["gio", "open", config.SETTINGS_FILE])
                return 0
        except Cancelled:
            continue
        config.save(settings)


def _size(n: int) -> str:
    from .job import human_size
    return human_size(n)


def run_action(action_id: str, paths: list[str], options: dict, gui: bool) -> int:
    from . import actions
    from .job import Ctx

    ui = UI(gui)
    spec = catalog.BY_ID.get(action_id)
    if spec is None:
        ui.error(f"Unknown action “{action_id}”. Run “advanced-right-click list”.")
        return 2
    if spec.inprocess:
        ui.error(f"“{spec.label}” only works from the Files right-click menu.")
        return 2
    missing = [p for p in paths if not os.path.lexists(p)]
    if missing:
        ui.error("These files do not exist:", "\n".join(missing))
        return 2
    items = [catalog.item_from_path(p) for p in paths]
    chosen = catalog.eligible(spec, items)
    if chosen is None:
        need = [p for p in spec.needs if not catalog.have(p)]
        if need:
            ui.error(f"“{spec.label}” needs {', '.join(need)}, which is not installed.")
        else:
            ui.error(f"“{spec.label}” does not apply to the selected items.")
        return 2
    title = catalog.menu_label(spec, chosen, len(items))
    fn = actions.get(action_id)
    ctx = Ctx(action_id, title, [i.path for i in chosen], options, gui)
    try:
        fn(ctx, list(ctx.paths))
    except Cancelled:
        return 1
    except Exception as exc:  # noqa: BLE001 - show any crash to the user instead of failing silently
        detail = traceback.format_exc()
        log_error(detail)
        ui.error(f"{title} failed: {exc}", detail if os.environ.get("ARC_DEBUG") else "")
        return 1
    finally:
        ctx.finish()
    return 0 if not ctx.result.failed else 1


def log_error(text: str) -> None:
    try:
        os.makedirs(config.CACHE_DIR, exist_ok=True)
        with open(os.path.join(config.CACHE_DIR, "errors.log"), "a", encoding="utf-8") as fh:
            fh.write(time.strftime("\n== %Y-%m-%d %H:%M:%S ==\n") + text)
    except OSError:
        pass


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="advanced-right-click",
        description=f"{APP_NAME} {__version__}: batch file actions (also in the Files menu).",
        epilog="Examples:\n  advanced-right-click img.jpeg ~/Pictures/*.HEIC\n"
               "  advanced-right-click img.resize -o size=1600 *.jpg\n"
               "  advanced-right-click list",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", help="action id (see 'list'), or: list, undo, settings")
    parser.add_argument("files", nargs="*")
    parser.add_argument("-o", "--option", action="append", default=[], metavar="KEY=VALUE",
                        help="answer a dialog in advance, e.g. -o size=1600")
    gui = parser.add_mutually_exclusive_group()
    gui.add_argument("--gui", dest="gui", action="store_true", default=None,
                     help="use dialogs and notifications (default when not in a terminal)")
    gui.add_argument("--no-gui", dest="gui", action="store_false")
    args = parser.parse_intermixed_args(argv)
    use_gui = args.gui if args.gui is not None else not sys.stdin.isatty()

    if args.action == "list":
        cmd_list()
        return 0
    if args.action == "undo":
        return cmd_undo(UI(use_gui))
    if args.action == "settings":
        return cmd_settings(UI(True if args.gui is None else use_gui))
    options = {}
    for opt in args.option:
        key, sep, value = opt.partition("=")
        if not sep:
            parser.error(f"option {opt!r} should look like key=value")
        options[key.strip()] = value
    paths = [os.path.abspath(p) for p in args.files]
    if not paths:
        parser.error("no files given")
    return run_action(args.action, paths, options, use_gui)


if __name__ == "__main__":
    sys.exit(main())
