"""Files dropped on a terminal that is logged in to another machine over SSH.

Shared parts: which SSH login a terminal or VS Code window has (drop_target), the folder on
each machine that dropped files go to (asked once, kept in ssh-folders.json in the config
folder, changed from folders_menu()), and copying with rsync. The drops themselves are
caught by the background service in sshdropd.py, whatever they are dragged from.

rsync reuses the SSH connection that is already open (ControlMaster and ControlPersist in
~/.ssh/config), so it never asks for a password; without an open connection the copy fails
and says how to fix it.
"""

from __future__ import annotations

import getpass
import json
import os
import re
import shlex
import socket
import subprocess
import threading
import time
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk  # noqa: E402

from . import config  # noqa: E402

FOLDERS = Path(os.environ.get("SSHDROP_FOLDERS")
               or os.path.join(config.CONFIG_DIR, "ssh-folders.json"))
# taildrop kept its own list before; it is read (never changed) until FOLDERS exists
OLD_FOLDERS = None if os.environ.get("SSHDROP_FOLDERS") else \
    Path(config.HOME, ".config/taildrop/remote-dirs.json")
DEFAULT_FOLDER = "~/incoming"
SSH_BIN = shlex.split(os.environ.get("SSHDROP_SSH", "ssh"))
SSH = SSH_BIN + ["-o", "BatchMode=yes", "-o", "ConnectTimeout=10"]
SSH_VALUE_OPTS = set("BbcDEeFIiJLlmOoPpQRSWw")  # ssh options that take a value
SSH_LOGIN_OPTS = set("FiJlop")  # the ones that change where, or as whom, ssh logs in
TERMINAL_CLASSES = {
    "gnome-terminal-server", "org.gnome.ptyxis", "ptyxis", "xterm", "uxterm", "urxvt",
    "kitty", "alacritty", "tilix", "terminator", "konsole", "xfce4-terminal",
    "mate-terminal", "org.wezfurlong.wezterm", "com.mitchellh.ghostty", "guake", "tilda"}
VSCODE_CLASSES = {"code", "com.microsoft.vscode", "code-oss", "vscodium", "cursor",
                  "antigravity"}


def log(*args):
    print("sshdrop:", *args, flush=True)


# ---------------------------------------------------------------------- SSH logins

def parse_ssh(argv: list[str]):
    """(destination, login options) of an ssh command line, or None if it logs in nowhere."""
    start = next((n for n, a in enumerate(argv) if os.path.basename(a) == "ssh"), None)
    if start is None:
        return None
    args, opts, n = argv[start + 1:], [], 0
    while n < len(args):
        a = args[n]
        if a == "--":
            n += 1
            break
        if not a.startswith("-") or a == "-":
            break
        for k in range(1, len(a)):
            c = a[k]
            if c in "GOQV":  # print config, control a master, query, version
                return None
            if c in SSH_VALUE_OPTS:
                value = a[k + 1:]
                if not value:
                    n += 1
                    value = args[n] if n < len(args) else ""
                if c in SSH_LOGIN_OPTS:
                    opts += ["-" + c, value]
                break
        n += 1
    return (args[n], opts) if n < len(args) else None


class Remote:
    """An SSH login, as a running ssh command made it (so rsync can share its connection)."""
    _resolved = {}

    def __init__(self, dest: str, opts: list[str]):
        self.dest, self.opts = dest, list(opts)
        key = (dest, tuple(opts))
        if key not in Remote._resolved:
            conf = {}
            try:
                out = subprocess.run([*SSH_BIN, *opts, "-G", dest], capture_output=True,
                                     text=True, timeout=5).stdout
                conf = dict(line.split(" ", 1) for line in out.splitlines() if " " in line)
            except (OSError, subprocess.TimeoutExpired):
                pass
            Remote._resolved[key] = conf
        conf = Remote._resolved[key]
        self.user = conf.get("user") or (dest.split("@")[0] if "@" in dest else "")
        self.hostname = conf.get("hostname") or dest.split("@")[-1]
        port = conf.get("port", "22")
        self.key = f"{self.user}@{self.hostname}" + ("" if port == "22" else f":{port}")

    @classmethod
    def from_key(cls, key: str) -> "Remote":
        login, _, port = key.partition(":")
        return cls(login, ["-p", port] if port else [])

    def run(self, command: str, timeout=30):
        return subprocess.run([*SSH, *self.opts, self.dest, command], capture_output=True,
                              text=True, timeout=timeout)


def _processes() -> dict:
    """{pid: (parent pid, command name)} of every process."""
    table = {}
    for name in os.listdir("/proc"):
        if name.isdigit():
            try:
                with open(f"/proc/{name}/stat") as f:
                    stat = f.read()
            except OSError:
                continue
            fields = stat[stat.rindex(")") + 2:].split()
            table[int(name)] = (int(fields[1]), stat[stat.index("(") + 1:stat.rindex(")")])
    return table


def _cmdline(pid: int) -> list[str]:
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            return f.read().decode(errors="replace").split("\0")[:-1]
    except OSError:
        return []


def _logins_below(roots, table) -> list[Remote]:
    children = {}
    for p, (parent, _) in table.items():
        children.setdefault(parent, []).append(p)
    found, stack = {}, [c for r in roots for c in children.get(r, [])]
    while stack:
        p = stack.pop()
        stack.extend(children.get(p, []))
        if table[p][1] == "ssh":
            parsed = parse_ssh(_cmdline(p))
            if parsed:
                remote = Remote(*parsed)
                found.setdefault(remote.key, remote)
    return list(found.values())


def ssh_logins_under(pid: int) -> tuple[list[Remote], int]:
    """SSH logins running anywhere below process pid, and how many children pid has
    (for a terminal: its tabs)."""
    table = _processes()
    return _logins_below([pid], table), sum(parent == pid for parent, _ in table.values())


def vscode_logins() -> list[Remote]:
    """VS Code Remote-SSH logins. Its ssh runs under a helper outside VS Code's own
    process tree (the extension's localServer.js)."""
    table = _processes()
    helpers = [p for p, (_, comm) in table.items()
               if comm in ("code", "node", "code-oss", "codium", "cursor", "antigravity")
               and any("remote-ssh" in a and "localServer" in a for a in _cmdline(p))]
    return _logins_below(helpers, table)


def all_logins() -> list[Remote]:
    return _logins_below([1], _processes())


def login_help(remote: Remote) -> str:
    return (f"Couldn't log in to {remote.key} without a password. Log in to it once "
            f"(ssh {remote.dest} in a terminal, or reconnect VS Code to it) and try again: "
            f"copies share that login.")


# ---------------------------------------------------------------------- folders

def folders() -> dict:
    """{login key: folder there} of the folders set so far."""
    for path in (FOLDERS, OLD_FOLDERS):
        if path and path.exists():
            try:
                return json.loads(path.read_text())
            except (OSError, ValueError):
                pass
    return {}


def save_folder(key: str, folder: str):
    entries = folders()
    entries[key] = folder
    FOLDERS.parent.mkdir(parents=True, exist_ok=True)
    FOLDERS.write_text(json.dumps(entries, indent=2) + "\n")


def make_remote_dir(remote: Remote, folder: str) -> str:
    """Create folder on the remote machine (~ allowed) and return its absolute path."""
    folder = folder.strip()
    if folder == "~" or folder.startswith("~/"):
        expr = '"$HOME"' + (f"/{shlex.quote(folder[2:])}" if folder[2:] else "")
    else:
        expr = shlex.quote(folder)
    try:
        r = remote.run(f'd={expr}; mkdir -p -- "$d" && cd -- "$d" && pwd -P')
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"{remote.key} did not answer.")
    if r.returncode == 255:
        raise RuntimeError(login_help(remote))
    if r.returncode != 0 or not r.stdout.strip():
        raise RuntimeError(r.stderr.strip() or f"Could not create {folder} on {remote.key}.")
    return r.stdout.strip().splitlines()[-1]


def rsync_to(remote: Remote, folder: str, files: list):
    cmd = ["rsync", "-rt", "--partial", "-s", "--timeout=60",   # -r: folders too
           "--rsync-path", f"mkdir -p {shlex.quote(folder)} && rsync",
           "-e", shlex.join([*SSH, *remote.opts]),
           "--", *map(str, files), f"{remote.dest}:{folder}/"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        err = r.stderr.strip()
        log(f"rsync to {remote.key} failed ({r.returncode}): {err}")
        if r.returncode in (12, 255) and ("Permission denied" in err or "ssh:" in err
                                           or "connection unexpectedly closed" in err):
            raise RuntimeError(login_help(remote))
        raise RuntimeError(err.splitlines()[-1] if err else f"rsync exited {r.returncode}")


# ---------------------------------------------------------------------- drop targets

def x_window(xid: int) -> tuple[set, int | None, str]:
    """WM_CLASS names (lowercase), process id and title of an X window."""
    try:
        out = subprocess.run(["xprop", "-id", hex(xid), "WM_CLASS", "_NET_WM_PID",
                              "_NET_WM_NAME"], capture_output=True, text=True,
                             timeout=3).stdout
    except (OSError, subprocess.TimeoutExpired):
        return set(), None, ""
    classes, pid, title = set(), None, ""
    for line in out.splitlines():
        name, _, value = line.partition(" = ")
        if name.startswith("WM_CLASS"):
            classes = {c.lower() for c in re.findall(r'"([^"]*)"', value)}
        elif name.startswith("_NET_WM_PID") and value.strip().isdigit():
            pid = int(value)
        elif name.startswith("_NET_WM_NAME") and value.startswith('"'):
            title = value[1:-1]
    return classes, pid, title


def window_titles(classes: set) -> list[str]:
    """Titles of the open windows of an app (by WM_CLASS)."""
    try:
        out = subprocess.run(["xprop", "-root", "_NET_CLIENT_LIST"], capture_output=True,
                             text=True, timeout=3).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    windows = [x_window(int(w, 16)) for w in re.findall(r"0x[0-9a-f]+", out)]
    return [title for found, _pid, title in windows if found & classes]


def _names(remote: Remote) -> set:
    return {remote.dest, remote.dest.split("@")[-1], remote.hostname}


class DropTarget:
    """What dropping files on one window means: kind is "local", "remote" or "ask"."""

    def __init__(self, kind="local", app=None, remote=None, choices=()):
        self.kind, self.app, self.remote, self.choices = kind, app, remote, list(choices)


def drop_target(xid: int | None) -> DropTarget:
    """Where files dropped on window xid should go, if it is a terminal with SSH sessions."""
    if not xid:
        return DropTarget()
    classes, pid, title = x_window(xid)
    app = "vscode" if classes & VSCODE_CLASSES else "terminal" if classes & TERMINAL_CLASSES \
        else None
    if not app or not pid:
        return DropTarget()
    if app == "vscode":
        own, _ = ssh_logins_under(pid)  # ssh run in its terminals
        remote_ssh = vscode_logins()  # Remote-SSH connections, of whichever window
        m = re.search(r"\[SSH: ([^\]]+)\]", title)  # a Remote-SSH window
        if m:
            name = m.group(1)
            for r in remote_ssh + own:
                if name in _names(r):
                    return DropTarget("remote", app, r)
            return DropTarget("remote", app, Remote(name, []))
        titles = window_titles(VSCODE_CLASSES)
        claimed = {n for t in titles for n in re.findall(r"\[SSH: ([^\]]+)\]", t)}
        logins = own + [r for r in remote_ssh if not _names(r) & claimed
                        and r.key not in {x.key for x in own}]
        if not logins:
            return DropTarget(app=app)
        if len(logins) == 1 and len(titles) <= 1:
            return DropTarget("remote", app, logins[0])
        return DropTarget("ask", app, choices=logins)
    logins, tabs = ssh_logins_under(pid)
    if not logins:
        return DropTarget(app=app)
    # A shell's title is usually user@host: dir. Tabs share a window, so go by the title.
    if f"{getpass.getuser()}@{socket.gethostname()}" in title:
        return DropTarget(app=app)
    named = [r for r in logins if (r.user and f"{r.user}@" in title)
             or f"@{r.hostname}" in title or r.dest in title]
    if len(named) == 1:
        return DropTarget("remote", app, named[0])
    if len(logins) == 1 and tabs == 1:
        return DropTarget("remote", app, logins[0])
    return DropTarget("ask", app, choices=logins)


# ---------------------------------------------------------------------- GTK side

def run_beside_gtk(fn):
    """Run fn in a thread while GTK keeps handling events; return its result or raise."""
    result = {}

    def work():
        try:
            result["value"] = fn()
        except BaseException as e:
            result["error"] = e

    thread = threading.Thread(target=work, daemon=True)
    thread.start()
    while thread.is_alive():
        Gtk.main_iteration_do(False)
        time.sleep(0.01)
    if "error" in result:
        raise result["error"]
    return result["value"]


def press_keys(*names: str) -> bool:
    """Press keys together (X keysym names), as if typed, and let them go."""
    import ctypes
    try:
        x11, xtst = ctypes.CDLL("libX11.so.6"), ctypes.CDLL("libXtst.so.6")
    except OSError:
        return False
    x11.XOpenDisplay.restype = ctypes.c_void_p
    x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
    x11.XStringToKeysym.restype = ctypes.c_ulong
    x11.XStringToKeysym.argtypes = [ctypes.c_char_p]
    x11.XKeysymToKeycode.restype = ctypes.c_ubyte
    x11.XKeysymToKeycode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    xtst.XTestFakeKeyEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int,
                                       ctypes.c_ulong]
    x11.XFlush.argtypes = x11.XCloseDisplay.argtypes = [ctypes.c_void_p]
    dpy = x11.XOpenDisplay(Gdk.Display.get_default().get_name().encode())
    if not dpy:
        return False
    try:
        codes = [x11.XKeysymToKeycode(dpy, x11.XStringToKeysym(n.encode())) for n in names]
        if not all(codes):
            return False
        for code in codes:
            xtst.XTestFakeKeyEvent(dpy, code, True, 0)
        for code in reversed(codes):
            xtst.XTestFakeKeyEvent(dpy, code, False, 0)
        x11.XFlush(dpy)
        return True
    finally:
        x11.XCloseDisplay(dpy)


def notify(summary: str, body: str = ""):
    try:
        subprocess.Popen(["notify-send", "-a", "SSH drop", "-i", "folder-remote", summary, body],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass


def _dialog(parent, title: str):
    dialog = Gtk.Dialog(title=title, transient_for=parent, modal=True)
    dialog.set_keep_above(True)
    dialog.set_position(Gtk.WindowPosition.MOUSE)
    area = dialog.get_content_area()
    area.set_spacing(8)
    area.props.margin = 12
    return dialog


def ask_where(parent, target: DropTarget, count: int):
    """A Remote, None for this computer, or False if cancelled."""
    dialog = _dialog(parent, "Send to")
    area = dialog.get_content_area()
    files = f"{count} file{'s' if count > 1 else ''}"
    label = Gtk.Label(label=f"This window has SSH sessions open. Where should the {files} go?")
    label.set_xalign(0)
    area.add(label)
    entries = folders()
    for n, r in enumerate(target.choices + [None]):
        text = (f"{r.key}  →  {entries.get(r.key, 'choose a folder')}" if r
                else "This computer: just paste the local paths")
        button = Gtk.Button(label=text)
        button.connect("clicked", lambda b, n=n: dialog.response(n))
        area.add(button)
    dialog.show_all()
    response = dialog.run()
    dialog.destroy()
    if 0 <= response < len(target.choices):
        return target.choices[response]
    return None if response == len(target.choices) else False


def ask_folder(parent, remote: Remote, current: str | None = None) -> str | None:
    """Ask which folder on remote dropped files go to, create it there and remember it."""
    dialog = _dialog(parent, f"Folder on {remote.key}")
    dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
    dialog.add_button("Copy here", Gtk.ResponseType.OK)
    dialog.set_default_response(Gtk.ResponseType.OK)
    area = dialog.get_content_area()
    label = Gtk.Label(label=f"Files dropped on a terminal logged in to {remote.key} "
                            f"are copied to this folder there:")
    label.set_xalign(0)
    entry = Gtk.Entry(text=current or DEFAULT_FOLDER)
    entry.set_width_chars(56)
    entry.set_activates_default(True)
    status = Gtk.Label()
    status.set_xalign(0)
    status.set_line_wrap(True)
    status.set_max_width_chars(60)
    for widget in (label, entry, status):
        area.add(widget)
    dialog.show_all()
    status.hide()
    try:
        while dialog.run() == Gtk.ResponseType.OK:
            status.set_text("Checking…")
            status.show()
            dialog.set_sensitive(False)
            try:
                folder = run_beside_gtk(lambda: make_remote_dir(remote, entry.get_text()))
            except RuntimeError as e:
                status.set_text(str(e))
                continue
            finally:
                dialog.set_sensitive(True)
            save_folder(remote.key, folder)
            return folder
        return None
    finally:
        dialog.destroy()


def show_error(parent, title: str, text: str):
    dialog = Gtk.MessageDialog(transient_for=parent, message_type=Gtk.MessageType.ERROR,
                               buttons=Gtk.ButtonsType.CLOSE, text=title)
    dialog.format_secondary_text(text)
    dialog.set_keep_above(True)
    dialog.connect("response", lambda d, r: d.destroy())
    dialog.show()


def folders_menu(menu: Gtk.Menu | None = None, parent=None) -> Gtk.Menu:
    """A menu of the folders of the SSH logins open now and of those set before."""
    menu = menu or Gtk.Menu()
    entries = folders()
    logins = {r.key: r for r in all_logins()}
    for key in sorted(set(entries) | set(logins)):
        folder = entries.get(key)
        item = Gtk.MenuItem(label=f"{key}: {folder}  (change…)" if folder
                            else f"{key}: set a folder…")
        item.connect("activate", lambda i, k=key: ask_folder(
            parent, logins.get(k) or Remote.from_key(k), entries.get(k)))
        menu.append(item)
    if not menu.get_children():
        item = Gtk.MenuItem(label="No SSH logins open: ssh somewhere, or drop files on a "
                                  "terminal logged in over SSH")
        item.set_sensitive(False)
        menu.append(item)
    menu.show_all()
    return menu
