#!/usr/bin/env bash
# Claude Tray uninstaller.
#   ./uninstall.sh          remove the app (keeps ~/.config/claude-tray and the status line)
#   ./uninstall.sh --purge  also remove the settings
#
# The Claude Code status line (~/.claude/claude-tray-statusline.sh and the "statusLine"
# entry in ~/.claude/settings.json) is left in place: remove it yourself if you no longer
# want it (installer backups are named settings.json.bak.<timestamp>).
set -euo pipefail
APP_DIR="$HOME/.local/share/claude-tray"

pkill -f "$APP_DIR/claude_tray.py" 2>/dev/null || true
rm -f "$HOME/.local/bin/claude-tray" \
      "$HOME/.local/share/applications/claude-tray.desktop" \
      "$HOME/.local/share/applications/claude-tray-settings.desktop" \
      "${XDG_CONFIG_HOME:-$HOME/.config}/autostart/claude-tray.desktop"
rm -rf "$APP_DIR" "${XDG_CACHE_HOME:-$HOME/.cache}/claude-tray"
if [[ "${1:-}" == "--purge" ]]; then
  rm -rf "${XDG_CONFIG_HOME:-$HOME/.config}/claude-tray"
fi
echo "Claude Tray uninstalled."
