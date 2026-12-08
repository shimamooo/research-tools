"""advanced-screenshot [COMMAND] — see `advanced-screenshot help`."""

import sys

USAGE = """usage: advanced-screenshot [COMMAND]

Capture:   area | window | fullscreen | previous | aio | text | timer-3 | timer-5 | timer-10
Record:    record    (select an area and record it; run it again to stop)
Images:    annotate IMAGE…  |  pin IMAGE…
Other:     shelf | settings | open-folder | close-pins | unlock-pins | quit
Shortcuts: shortcuts print|mac|none|list
With no command the app starts in the background (shortcuts, Quick Access, shelf).
"""


def main():
    if len(sys.argv) > 1 and sys.argv[1] in ("-h", "--help", "help"):
        print(USAGE)
        return 0
    from .app import main as run, preflight
    status = preflight(sys.argv[1:])
    if status is not None:
        return status
    return run(sys.argv)


if __name__ == "__main__":
    sys.exit(main())
