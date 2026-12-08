#!/usr/bin/env bash
# Install Research Tools: Advanced Right Click (the Files menu), Advanced Screenshot,
# SSH drops and, with --taildrop, the Taildrop shelf.
# Re-run at any time to update. Everything except system packages goes into your home folder.
#
#   ./install.sh                      install or update
#   ./install.sh --shortcuts print    also set screenshot shortcuts: Print, Shift+Print, …
#   ./install.sh --shortcuts mac      … or Ctrl+Shift+3 / 4 / 5 / 6 / 2
#   ./install.sh --taildrop           also install the Taildrop shelf (needs Tailscale)
set -euo pipefail

SHORTCUTS=""
TAILDROP=""
while [ $# -gt 0 ]; do
    case "$1" in
        --shortcuts) SHORTCUTS="${2:-}"; shift 2 ;;
        --shortcuts=*) SHORTCUTS="${1#*=}"; shift ;;
        --taildrop) TAILDROP=1; shift ;;
        *) echo "unknown option: $1"; exit 2 ;;
    esac
done

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
APP="$DATA/advanced-right-click"
EXT_DIR="$DATA/nautilus-python/extensions"
SYS_PY=/usr/bin/python3   # Nautilus uses the system Python, so the app does too

say() { printf '\033[1m==>\033[0m %s\n' "$*"; }

# 1. System packages ----------------------------------------------------------------------
need=()
dpkg -s python3-nautilus >/dev/null 2>&1 || need+=(python3-nautilus)
"$SYS_PY" -c 'import venv, ensurepip' >/dev/null 2>&1 || need+=(python3-venv)
command -v ffmpeg      >/dev/null || need+=(ffmpeg)
command -v gs          >/dev/null || need+=(ghostscript)
command -v pdftoppm    >/dev/null || need+=(poppler-utils)
command -v zenity      >/dev/null || need+=(zenity)
command -v notify-send >/dev/null || need+=(libnotify-bin)
command -v gio         >/dev/null || need+=(libglib2.0-bin)
# Screenshot tool (GTK 3 on the system Python)
"$SYS_PY" -c 'import gi; gi.require_foreign("cairo")' >/dev/null 2>&1 || need+=(python3-gi-cairo)
"$SYS_PY" -c 'import gi; gi.require_version("Wnck", "3.0")' >/dev/null 2>&1 || need+=(gir1.2-wnck-3.0)
"$SYS_PY" -c 'import gi; gi.require_version("AyatanaAppIndicator3", "0.1")' >/dev/null 2>&1 \
    || need+=(gir1.2-ayatanaappindicator3-0.1)
command -v xprop       >/dev/null || need+=(x11-utils)
# Files dropped on SSH terminals are copied over with rsync
command -v rsync       >/dev/null || need+=(rsync)
command -v ssh         >/dev/null || need+=(openssh-client)
command -v tesseract   >/dev/null || need+=(tesseract-ocr)
# (no `fc-list | grep -q`: with pipefail, grep quitting early makes the pipeline fail)
[[ "$(fc-match -f '%{family}' Inter 2>/dev/null)" == *Inter* ]] || need+=(fonts-inter)

if ((${#need[@]})); then
    say "Installing system packages: ${need[*]} (needs your password)"
    if ! sudo apt-get install -y "${need[@]}"; then
        echo
        echo "!! Could not install: ${need[*]}"
        echo "!! Run this yourself, then run ./install.sh again:"
        echo "!!     sudo apt install ${need[*]}"
        echo
        MISSING_APT=1
    fi
fi

# 2. App files ----------------------------------------------------------------------------
say "Copying the app to $APP"
mkdir -p "$APP/app" "$APP/bin"
rm -rf "$APP/app/advanced_right_click"
cp -r "$SRC/advanced_right_click" "$APP/app/"
find "$APP/app" -name '__pycache__' -prune -exec rm -rf {} +

# 3. Python libraries (Pillow, pillow-heif for HEIC, pypdf) in a private virtualenv -------
if [ ! -x "$APP/venv/bin/python" ]; then
    say "Creating a Python environment"
    "$SYS_PY" -m venv "$APP/venv"
fi
say "Installing Python libraries (Pillow, pillow-heif, pypdf)"
"$APP/venv/bin/python" -m pip install --quiet --disable-pip-version-check --upgrade pip
"$APP/venv/bin/python" -m pip install --quiet --disable-pip-version-check --upgrade \
    -r "$SRC/requirements.txt"

# 4. Command-line launcher ----------------------------------------------------------------
cat > "$APP/bin/advanced-right-click" <<EOF
#!/bin/sh
PYTHONPATH="$APP/app" exec "$APP/venv/bin/python" -m advanced_right_click "\$@"
EOF
chmod +x "$APP/bin/advanced-right-click"
mkdir -p "$HOME/.local/bin"
ln -sf "$APP/bin/advanced-right-click" "$HOME/.local/bin/advanced-right-click"

cat > "$APP/bin/advanced-screenshot" <<EOF
#!/bin/sh
PYTHONPATH="$APP/app" exec $SYS_PY -m advanced_right_click.screenshot "\$@"
EOF
chmod +x "$APP/bin/advanced-screenshot"
ln -sf "$APP/bin/advanced-screenshot" "$HOME/.local/bin/advanced-screenshot"

cat > "$APP/bin/advanced-sshdrop" <<EOF
#!/bin/sh
PYTHONPATH="$APP/app" exec $SYS_PY -m advanced_right_click.sshdropd "\$@"
EOF
chmod +x "$APP/bin/advanced-sshdrop"

# 5. Screenshot tool: icons, app menu entry, D-Bus activation, start at login -------------
APP_ID=io.github.advancedrightclick.Screenshot
SCREENSHOT_OK=""
"$SYS_PY" -c 'import gi; gi.require_foreign("cairo")' >/dev/null 2>&1 && SCREENSHOT_OK=1
if [ -n "$SCREENSHOT_OK" ]; then   # (needs python3-gi-cairo; skipped until it is installed)
    say "Installing the screenshot tool"
    ICONS="$DATA/icons/hicolor/scalable/apps"
    mkdir -p "$ICONS" "$DATA/applications" "$DATA/dbus-1/services"
    cp "$SRC/data/advanced-screenshot.svg" "$SRC/data/advanced-screenshot-symbolic.svg" "$ICONS/"
    {
        echo "[Desktop Entry]"
        echo "Type=Application"
        echo "Name=Advanced Screenshot"
        echo "GenericName=Screenshot Tool"
        echo "Comment=Capture, annotate and pin screenshots; recent screenshots at the top of the screen"
        echo "Exec=$APP/bin/advanced-screenshot settings"
        echo "Icon=advanced-screenshot"
        echo "Categories=Utility;Graphics;"
        echo "Keywords=screenshot;capture;annotate;ocr;pin;"
        echo "StartupWMClass=$APP_ID"
        echo "Actions=area;window;fullscreen;aio;text;recent;"
        for pair in "area:Capture Area" "window:Capture Window" "fullscreen:Capture Fullscreen" \
                    "aio:All-In-One" "text:Capture Text" "recent:Recent Screenshots"; do
            id="${pair%%:*}"; name="${pair#*:}"; verb="$id"
            [ "$id" = recent ] && verb=shelf
            printf '\n[Desktop Action %s]\nName=%s\nExec=%s %s\n' "$id" "$name" \
                "$APP/bin/advanced-screenshot" "$verb"
        done
    } > "$DATA/applications/$APP_ID.desktop"
    printf '[D-BUS Service]\nName=%s\nExec=%s --gapplication-service\n' "$APP_ID" \
        "$APP/bin/advanced-screenshot" > "$DATA/dbus-1/services/$APP_ID.service"
    AUTOSTART="${XDG_CONFIG_HOME:-$HOME/.config}/autostart/advanced-screenshot.desktop"
    SHOT_SETTINGS="${XDG_CONFIG_HOME:-$HOME/.config}/advanced-right-click/screenshots.json"
    if ! grep -q '"start_at_login": false' "$SHOT_SETTINGS" 2>/dev/null; then
        mkdir -p "$(dirname "$AUTOSTART")"
        printf '%s\n' "[Desktop Entry]" "Type=Application" "Name=Advanced Screenshot" \
            "Comment=Screenshot shortcuts, Quick Access and recent screenshots" \
            "Exec=$APP/bin/advanced-screenshot --background" "Icon=advanced-screenshot" \
            "NoDisplay=true" "X-GNOME-Autostart-enabled=true" "X-GNOME-Autostart-Delay=2" \
            > "$AUTOSTART"
    fi
    if command -v update-desktop-database >/dev/null; then
        update-desktop-database -q "$DATA/applications" || true
    fi
    if command -v gtk-update-icon-cache >/dev/null && [ -f "$DATA/icons/hicolor/index.theme" ]; then
        gtk-update-icon-cache -q -t "$DATA/icons/hicolor" || true
    fi
fi

# 6. Nautilus extension -------------------------------------------------------------------
say "Installing the Files extension"
mkdir -p "$EXT_DIR"
cp "$SRC/extension/advanced_right_click_nautilus.py" "$EXT_DIR/"

# 7. Check --------------------------------------------------------------------------------
"$APP/bin/advanced-right-click" list >/dev/null
"$APP/venv/bin/python" -c 'import PIL, pillow_heif, pypdf' \
    || { echo "!! The Python libraries did not install correctly"; exit 1; }

# 8. SSH drops: a user service that sees every drop on a terminal or VS Code window -------
UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
SSHDROP_OK=""
if command -v systemctl >/dev/null && "$SYS_PY" -c 'import gi; gi.require_version("Gtk", "3.0")' \
        >/dev/null 2>&1; then
    say "Installing the SSH drop service"
    mkdir -p "$UNIT_DIR"
    cat > "$UNIT_DIR/advanced-sshdrop.service" <<EOF
[Unit]
Description=Files dropped on SSH terminals go to that machine (Advanced Right Click)
PartOf=graphical-session.target
After=graphical-session.target

[Service]
ExecStart=$APP/bin/advanced-sshdrop
Restart=on-failure
RestartSec=3

[Install]
WantedBy=graphical-session.target
EOF
    PYTHONPATH="$APP/app" "$SYS_PY" -c 'import advanced_right_click.sshdropd' \
        || { echo "!! The SSH drop service failed to load"; exit 1; }
    systemctl --user daemon-reload || true
    systemctl --user enable advanced-sshdrop.service >/dev/null 2>&1 || true
    if [ "${XDG_SESSION_TYPE:-}" = x11 ]; then
        systemctl --user restart advanced-sshdrop.service && SSHDROP_OK=1 || true
    fi
fi

# 9. Taildrop shelf (optional): files sent from a phone with Tailscale pop up to drag -------
TAILDROP_OK=""
if [ -n "$TAILDROP" ]; then
    if ! command -v tailscale >/dev/null; then
        echo "!! --taildrop needs Tailscale (https://tailscale.com/download/linux); skipped"
    else
        say "Installing the Taildrop shelf"
        cp "$SRC/taildrop/taildrop" "$APP/bin/taildrop"
        chmod +x "$APP/bin/taildrop"
        ln -sf "$APP/bin/taildrop" "$HOME/.local/bin/taildrop"
        mkdir -p "$UNIT_DIR" "$DATA/applications"
        cat > "$UNIT_DIR/taildrop.service" <<EOF
[Unit]
Description=Receive Taildrop files (HEIC->PNG, MOV->MP4) and show them in a drag shelf
PartOf=graphical-session.target
After=graphical-session.target

[Service]
ExecStart=$APP/bin/taildrop watch
Restart=on-failure
RestartSec=10

[Install]
WantedBy=graphical-session.target
EOF
        printf '%s\n' "[Desktop Entry]" "Type=Application" "Name=Taildrop Photos" \
            "Comment=Drag recent photos and videos from your phone into other apps" \
            "Exec=$APP/bin/taildrop drag" "Icon=image-x-generic" "Terminal=false" \
            "Categories=Utility;" > "$DATA/applications/taildrop.desktop"
        systemctl --user daemon-reload || true
        systemctl --user enable taildrop.service >/dev/null 2>&1 || true
        if [ "${XDG_SESSION_TYPE:-}" = x11 ]; then
            systemctl --user restart taildrop.service && TAILDROP_OK=1 || true
        else
            TAILDROP_OK=1
        fi
    fi
fi

# 10. (Re)start the screenshot service so it runs the new code ----------------------------
if [ -n "$SCREENSHOT_OK" ]; then
    PYTHONPATH="$APP/app" "$SYS_PY" -c 'import advanced_right_click.screenshot.app' \
        || { echo "!! The screenshot tool failed to load"; exit 1; }
    running="$(gdbus call --session --dest org.freedesktop.DBus --object-path /org/freedesktop/DBus \
            --method org.freedesktop.DBus.NameHasOwner "$APP_ID" 2>/dev/null || true)"
    if [[ "$running" == *true* ]]; then
        timeout 5 "$APP/bin/advanced-screenshot" quit >/dev/null 2>&1 || true
        sleep 0.5
    fi
    if [ -n "$SHORTCUTS" ]; then
        say "Setting screenshot shortcuts ($SHORTCUTS)"
        timeout 20 "$APP/bin/advanced-screenshot" shortcuts "$SHORTCUTS" || true
        sleep 0.3
    fi
    (setsid "$APP/bin/advanced-screenshot" --background >/dev/null 2>&1 &)
fi

echo
if [ -n "${MISSING_APT:-}" ]; then
    say "Almost done. Install the missing packages (see above), then restart Files:  nautilus -q"
else
    say "Done. Restart Files to load the menu:  nautilus -q"
    echo "    Then right-click any file → Advanced Right Click."
fi
echo "    Command line: advanced-right-click --help   (e.g. advanced-right-click img.jpeg *.HEIC)"
if [ -n "$SCREENSHOT_OK" ]; then
    echo
    say "Advanced Screenshot is running (icon in the top bar)."
    echo "    Settings: open “Advanced Screenshot” from the app grid."
    echo "    Shortcuts: advanced-screenshot shortcuts print   (Print, ⇧Print, ⌥Print, ⌃Print)"
    echo "           or: advanced-screenshot shortcuts mac     (⌃⇧3, ⌃⇧4, ⌃⇧5, ⌃⇧6, ⌃⇧2)"
    echo "    Recent screenshots: touch the top edge of the screen with the pointer."
else
    echo
    echo "    The screenshot tool needs python3-gi-cairo (see above); run ./install.sh again after."
fi
if [ -n "$SSHDROP_OK" ]; then
    echo
    say "SSH drops are on: files dropped on a terminal logged in over SSH are copied there."
    echo "    Hold Ctrl while dropping to paste the local paths instead."
    echo "    Log:  journalctl --user -u advanced-sshdrop"
fi
if [ -n "$TAILDROP_OK" ]; then
    echo
    say "Taildrop shelf is on: files sent to this computer with Tailscale land in ~/iphone."
    echo "    Tailscale has to let you receive files without sudo. Run this once:"
    echo "        sudo tailscale set --operator=\$USER"
    echo "    Log:  journalctl --user -u taildrop"
fi
