#!/usr/bin/env bash
# Remove Research Tools (all of them). Your files are not touched.
set -euo pipefail

DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
APP="$DATA/advanced-right-click"
CONFIG="${XDG_CONFIG_HOME:-$HOME/.config}/advanced-right-click"

if [ -d "$APP/history" ] && [ -n "$(ls -A "$APP/history" 2>/dev/null)" ]; then
    echo "Undo backups of replaced originals are kept in:"
    echo "    $APP/history"
    read -r -p "Delete them too? Undo will no longer be possible. [y/N] " answer
    if [[ ! "$answer" =~ ^[Yy] ]]; then
        echo "Keeping $APP/history; removing everything else."
        KEEP_HISTORY=1
    fi
fi

# Screenshot tool: give GNOME its own shortcuts back (e.g. Print), then stop the service.
APP_ID=io.github.advancedrightclick.Screenshot
if [ -x "$APP/bin/advanced-screenshot" ]; then
    timeout 20 "$APP/bin/advanced-screenshot" shortcuts none >/dev/null 2>&1 || true
    timeout 5 "$APP/bin/advanced-screenshot" quit >/dev/null 2>&1 || true
fi
rm -f "$HOME/.local/bin/advanced-screenshot" \
      "$DATA/applications/$APP_ID.desktop" \
      "$DATA/dbus-1/services/$APP_ID.service" \
      "$DATA/icons/hicolor/scalable/apps/advanced-screenshot.svg" \
      "$DATA/icons/hicolor/scalable/apps/advanced-screenshot-symbolic.svg" \
      "${XDG_CONFIG_HOME:-$HOME/.config}/autostart/advanced-screenshot.desktop"

# SSH drop service
UNIT="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/advanced-sshdrop.service"
if [ -f "$UNIT" ]; then
    systemctl --user disable --now advanced-sshdrop.service >/dev/null 2>&1 || true
    rm -f "$UNIT"
    systemctl --user daemon-reload >/dev/null 2>&1 || true
fi

# Taildrop shelf (only what this installer put there)
UNIT="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/taildrop.service"
if [ -f "$UNIT" ] && grep -qF "$APP/bin/taildrop" "$UNIT"; then
    systemctl --user disable --now taildrop.service >/dev/null 2>&1 || true
    rm -f "$UNIT" "$DATA/applications/taildrop.desktop"
    systemctl --user daemon-reload >/dev/null 2>&1 || true
fi
if [ "$(readlink "$HOME/.local/bin/taildrop" 2>/dev/null)" = "$APP/bin/taildrop" ]; then
    rm -f "$HOME/.local/bin/taildrop"
fi

rm -f "$DATA/nautilus-python/extensions/advanced_right_click_nautilus.py"
rm -f "$HOME/.local/bin/advanced-right-click"
if [ -n "${KEEP_HISTORY:-}" ]; then
    rm -rf "$APP/app" "$APP/venv" "$APP/bin" "$APP/clipboard" "$APP/screenshot-state.json"
else
    rm -rf "$APP"
fi
rm -rf "${XDG_CACHE_HOME:-$HOME/.cache}/advanced-right-click"
read -r -p "Delete your settings ($CONFIG)? [y/N] " answer
[[ "$answer" =~ ^[Yy] ]] && rm -rf "$CONFIG"

echo "Removed. Restart Files with:  nautilus -q"
echo "(The python3-nautilus package was left installed; remove it with apt if you like.)"
