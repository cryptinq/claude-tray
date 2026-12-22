#!/usr/bin/env bash
# Claude Tray installer (per user, no root needed except to install missing packages).
#
#   ./install.sh             install, enable autostart, set up the status line, start the tray
#   ./install.sh --no-start  install without starting the tray
#   ./install.sh --yes       answer "yes" to every question (non-interactive)
#   ./install.sh --cleanup   delete this source folder once installed (used by the one-line install)
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="$HOME/.local/share/claude-tray"
BIN="$HOME/.local/bin/claude-tray"
APPS="$HOME/.local/share/applications"
AUTOSTART="${XDG_CONFIG_HOME:-$HOME/.config}/autostart"
CLAUDE_DIR="$HOME/.claude"
CLAUDE_SETTINGS="$CLAUDE_DIR/settings.json"
STATUSLINE_DST="$CLAUDE_DIR/claude-tray-statusline.sh"

START=1
CLEANUP=0
YES=0
for arg in "$@"; do
  case "$arg" in
    --no-start) START=0 ;;
    --yes|-y) YES=1 ;;
    --cleanup) CLEANUP=1 ;;
    -h|--help) sed -n '2,8p' "$0"; exit 0 ;;
    *) echo "Unknown option: $arg" >&2; exit 1 ;;
  esac
done

say()  { printf '\033[1;34m==>\033[0m %s\n' "$*"; }
info() { printf '    %s\n' "$*"; }
warn() { printf '\033[1;33m    ! %s\033[0m\n' "$*"; }
ask()  { # ask "question" -> 0 = yes (default yes)
  [[ $YES -eq 1 ]] && return 0
  [[ -t 0 ]] || return 0
  local r; read -r -p "    $1 [Y/n] " r
  [[ -z "$r" || "$r" =~ ^[YyOo] ]]
}

# --------------------------------------------------------------------------- dependencies
say "Checking dependencies"

PM=""
if   command -v apt-get >/dev/null; then PM=apt
elif command -v dnf     >/dev/null; then PM=dnf
elif command -v pacman  >/dev/null; then PM=pacman
elif command -v zypper  >/dev/null; then PM=zypper
fi

has_py() { python3 -c "$1" >/dev/null 2>&1; }
need=()   # logical dependency names
has_py "import gi; gi.require_version('Gtk','3.0')" || need+=(gtk)
has_py "import gi
try:
    gi.require_version('AyatanaAppIndicator3','0.1')
except ValueError:
    gi.require_version('AppIndicator3','0.1')" || need+=(appindicator)
has_py "import gi; gi.require_version('Notify','0.7')" || need+=(notify)
has_py "import cairo" || need+=(cairo)
command -v jq >/dev/null || need+=(jq)
command -v python3 >/dev/null || need=(python "${need[@]}")

pkgs_for() { # $1 = logical name -> package names for $PM
  case "$PM:$1" in
    apt:python)          echo python3 ;;
    apt:gtk)             echo python3-gi gir1.2-gtk-3.0 ;;
    apt:appindicator)    echo gir1.2-ayatanaappindicator3-0.1 ;;
    apt:notify)          echo gir1.2-notify-0.7 ;;
    apt:cairo)           echo python3-gi-cairo ;;
    dnf:python)          echo python3 ;;
    dnf:gtk)             echo python3-gobject gtk3 ;;
    dnf:appindicator)    echo libayatana-appindicator-gtk3 ;;
    dnf:notify)          echo libnotify ;;
    dnf:cairo)           echo python3-cairo ;;
    pacman:python)       echo python ;;
    pacman:gtk)          echo python-gobject gtk3 ;;
    pacman:appindicator) echo libayatana-appindicator ;;
    pacman:notify)       echo libnotify ;;
    pacman:cairo)        echo python-cairo ;;
    zypper:python)       echo python3 ;;
    zypper:gtk)          echo python3-gobject python3-gobject-Gdk typelib-1_0-Gtk-3_0 ;;
    zypper:appindicator) echo typelib-1_0-AyatanaAppIndicator3-0_1 ;;
    zypper:notify)       echo typelib-1_0-Notify-0_7 ;;
    zypper:cairo)        echo python3-gobject-cairo python3-cairo ;;
    *:jq)                echo jq ;;
  esac
}

if ((${#need[@]})); then
  if [[ -z "$PM" ]]; then
    warn "Missing: ${need[*]}"
    warn "Unknown package manager: install Python 3 GObject bindings, GTK 3, libayatana-appindicator (GTK 3),"
    warn "libnotify, pycairo and jq with your distribution's tools, then run this script again."
    exit 1
  fi
  pkgs=()
  for n in "${need[@]}"; do read -r -a p <<<"$(pkgs_for "$n")"; pkgs+=("${p[@]}"); done
  info "Missing packages ($PM): ${pkgs[*]}"
  if ask "Install them now with sudo?"; then
    case "$PM" in
      apt)    sudo apt-get update -qq && sudo apt-get install -y "${pkgs[@]}" ;;
      dnf)    sudo dnf install -y "${pkgs[@]}" ;;
      pacman) sudo pacman -S --needed --noconfirm "${pkgs[@]}" ;;
      zypper) sudo zypper --non-interactive install "${pkgs[@]}" ;;
    esac
  else
    warn "Install them manually, then run this script again."; exit 1
  fi
else
  info "OK"
fi

# --------------------------------------------------------------------------- desktop support
say "Checking tray support"
DESKTOP="${XDG_CURRENT_DESKTOP:-unknown}"
info "Desktop: $DESKTOP (${XDG_SESSION_TYPE:-?})"
if [[ "$DESKTOP" == *GNOME* ]]; then
  if gnome-extensions list --enabled 2>/dev/null | grep -qi appindicator; then
    info "GNOME AppIndicator extension enabled"
  else
    warn "GNOME has no system tray by default: the \"AppIndicator and KStatusNotifierItem Support\" extension is needed."
    ext_pkg=""
    case "$PM" in apt|dnf|pacman|zypper) ext_pkg="gnome-shell-extension-appindicator" ;; esac
    if [[ -n "$ext_pkg" ]] && ask "Install and enable it ($ext_pkg)?"; then
      case "$PM" in
        apt)    sudo apt-get install -y "$ext_pkg" ;;
        dnf)    sudo dnf install -y "$ext_pkg" ;;
        pacman) sudo pacman -S --needed --noconfirm "$ext_pkg" ;;
        zypper) sudo zypper --non-interactive install "$ext_pkg" ;;
      esac
      gnome-extensions enable appindicatorsupport@rgcjonas.gmail.com 2>/dev/null \
        || warn "Enable it in the Extensions app after logging out and back in."
      warn "On Wayland, log out and back in for the extension to load."
    else
      warn "Get it from https://extensions.gnome.org/extension/615/appindicator-support/"
    fi
  fi
elif [[ "$DESKTOP" == *KDE* ]]; then
  info "KDE Plasma: icons are supported; Plasma does not draw indicator labels, the text is shown on hover."
fi

# --------------------------------------------------------------------------- files
say "Installing to $APP_DIR"
mkdir -p "$APP_DIR" "$(dirname "$BIN")" "$APPS" "$AUTOSTART"
install -m 755 "$SRC/claude_tray.py" "$APP_DIR/claude_tray.py"
install -m 755 "$SRC/statusline.sh" "$APP_DIR/statusline.sh"
install -m 755 "$SRC/uninstall.sh" "$APP_DIR/uninstall.sh"
rm -f "$BIN"
cat >"$BIN" <<EOF
#!/bin/sh
# Claude Tray launcher. "claude-tray --uninstall [--purge]" removes the app.
if [ "\$1" = "--uninstall" ]; then shift; exec "$APP_DIR/uninstall.sh" "\$@"; fi
exec python3 "$APP_DIR/claude_tray.py" "\$@"
EOF
chmod 755 "$BIN"
case ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) warn "$HOME/.local/bin is not in your PATH (the launcher still works from the app menu)." ;; esac

say "Desktop entries and autostart"
write_desktop() { # $1 = file, $2 = name, $3 = exec, $4 = icon, $5 = extra lines
  cat >"$1" <<EOF
[Desktop Entry]
Type=Application
Name=$2
Comment=Claude usage limits (5h / 7d) in the system tray
Exec=$3
Icon=$4
Terminal=false
Categories=Utility;
$5
EOF
}
write_desktop "$APPS/claude-tray.desktop" "Claude Tray" "$BIN" utilities-system-monitor ""
write_desktop "$APPS/claude-tray-settings.desktop" "Claude Tray Settings" "$BIN --settings" preferences-system ""
write_desktop "$AUTOSTART/claude-tray.desktop" "Claude Tray" "$BIN" utilities-system-monitor \
  $'X-GNOME-Autostart-enabled=true\nX-GNOME-Autostart-Delay=5'
update-desktop-database "$APPS" 2>/dev/null || true

# --------------------------------------------------------------------------- Claude Code status line
say "Claude Code status line (source of the usage data)"
mkdir -p "$CLAUDE_DIR"
install -m 755 "$SRC/statusline.sh" "$STATUSLINE_DST"

current=""
if [[ -f "$CLAUDE_SETTINGS" ]]; then
  current=$(jq -r '.statusLine.command // empty' "$CLAUDE_SETTINGS" 2>/dev/null || true)
fi
current_file="${current/#\~/$HOME}"
current_file="${current_file%% *}"

if [[ -n "$current" ]] && { [[ "$current" == *claude-tray-statusline* ]] \
     || { [[ -f "$current_file" ]] && grep -q "usage.json" "$current_file"; }; }; then
  info "Already set up: $current"
elif [[ -z "$current" ]]; then
  if ask "Set the Claude Code status line to $STATUSLINE_DST in $CLAUDE_SETTINGS?"; then
    if [[ -f "$CLAUDE_SETTINGS" ]]; then
      cp "$CLAUDE_SETTINGS" "$CLAUDE_SETTINGS.bak.$(date +%s)"
      tmp=$(mktemp)
      jq '.statusLine = {"type": "command", "command": "~/.claude/claude-tray-statusline.sh"}' \
        "$CLAUDE_SETTINGS" >"$tmp" && mv "$tmp" "$CLAUDE_SETTINGS"
    else
      echo '{ "statusLine": { "type": "command", "command": "~/.claude/claude-tray-statusline.sh" } }' \
        | jq . >"$CLAUDE_SETTINGS"
    fi
    info "Done (a backup of the previous settings.json was kept). Restart Claude Code sessions."
  else
    warn "Skipped: add this to $CLAUDE_SETTINGS yourself:"
    info '"statusLine": { "type": "command", "command": "~/.claude/claude-tray-statusline.sh" }'
  fi
else
  warn "You already have a status line: $current"
  warn "It was left untouched. To feed Claude Tray, add these lines at the top of your script:"
  info 'input=$(cat)'
  info 'echo "$input" | CLAUDE_TRAY_QUIET=1 ~/.claude/claude-tray-statusline.sh'
  info '(then use "$input" instead of reading stdin again)'
fi

# --------------------------------------------------------------------------- start
if [[ $START -eq 1 ]]; then
  say "Starting Claude Tray"
  pkill -f "$APP_DIR/claude_tray.py" 2>/dev/null || true
  sleep 0.5
  if command -v setsid >/dev/null; then
    setsid -f "$BIN" >/dev/null 2>&1 </dev/null
  else
    nohup "$BIN" >/dev/null 2>&1 </dev/null &
    disown
  fi
fi

say "Done. Settings: tray menu > Settings…, or \"claude-tray --settings\". Uninstall: \"claude-tray --uninstall\""
info "Data appears once a Claude Code session has received its first response (Pro/Max plans)."

# --------------------------------------------------------------------------- cleanup
if [[ $CLEANUP -eq 1 ]]; then
  # Only delete a real Claude Tray checkout, never $HOME, / or the installed copy.
  if [[ -f "$SRC/claude_tray.py" && -f "$SRC/install.sh" && "$SRC" != "$HOME" && "$SRC" != "/" \
        && "$SRC" != "$APP_DIR" && ( "$(basename "$SRC")" == *claude-tray* || "$SRC" == "${TMPDIR:-/tmp}"/* ) ]]; then
    rm -rf "$SRC"
    # Also remove the empty temporary parent created by the one-line install (mktemp -d).
    parent="$(dirname "$SRC")"
    [[ "$parent" == "${TMPDIR:-/tmp}"/tmp.* ]] && rmdir "$parent" 2>/dev/null || true
    info "Removed the source folder $SRC"
  else
    warn "Not removing $SRC (does not look like a Claude Tray download)."
  fi
fi
