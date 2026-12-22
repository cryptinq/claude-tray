# Changelog

## Unreleased

- One-line install: `install.sh --cleanup` deletes the downloaded folder once installed.
- `claude-tray --uninstall [--purge]` removes the app (no need to keep the repository).

## 1.0.0 — 2026-12-22

First release.

- Two tray indicators: a progress ring + `5h: x%` and a progress ring + `7d: x%`.
- Reset time shown when a limit is at 100%; automatic reset to 0% once the window expires.
- Menu with percentages, reset dates, time left and last update.
- Notifications: limit almost reached, limit reached (100%), maxed-out limit reset.
- Settings window (display mode, limits shown, thresholds, notifications, data file, timings).
- Multi-distro installer (apt, dnf, pacman, zypper) with GNOME AppIndicator extension check and
  Claude Code status line setup that never overwrites an existing status line.
- English and French UI.
