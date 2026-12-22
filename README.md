# Claude Tray

**Your Claude usage limits (5-hour session and 7-day week) in the Linux system tray.**

![Claude Tray preview](docs/preview.png)

*[Version française](README.fr.md)*

Claude Tray shows two indicators in your panel: a progress ring with `5h: x%` and a progress ring with `7d: x%`. When a limit hits 100%, its reset time replaces the percentage (`5h: ⛔ 14:20`). It reads the exact numbers Claude Code receives from Anthropic, without scraping and without an API key.

> Unofficial community project, not affiliated with or endorsed by Anthropic.

## Features

- **Two tray indicators**, 5h and 7d. Each ring fills with its own limit and turns green → orange → red as it fills up (thresholds are configurable). Rings turn grey when the data is stale.
- **Reset time** shown when a limit is at 100%. A limit goes back to 0% by itself once its reset time has passed.
- **Menu** with both percentages, reset dates with the time left, and when the data was last updated.
- **Desktop notifications** when a limit is almost reached (80% by default), when it hits 100% (with the reset time), and when a maxed-out limit becomes available again. Each one is sent once per window.
- **Settings window** to choose icons + text or icons only, which limits to show, color and notification thresholds, the data file, and refresh timings.
- **Lightweight**: the file is watched with inotify, ring images are cached, and D-Bus updates are sent only when the text changes.
- **English and French** UI, chosen from your locale.

## How it works

Claude Code pipes a JSON object to its [status line](https://docs.claude.com/en/docs/claude-code/statusline) command. For Pro and Max plans it includes `rate_limits.five_hour` and `rate_limits.seven_day`. The included `statusline.sh` writes them to `~/.claude/usage.json`, which Claude Tray watches:

```json
{ "five_hour": { "used_percentage": 3, "resets_at": 1797913200 },
  "seven_day": { "used_percentage": 5, "resets_at": 1798387200 },
  "updated_at": 1797896529 }
```

The file is only refreshed while Claude Code is running. The numbers appear after the first response of a session.

## Requirements

- Linux with a StatusNotifierItem / AppIndicator tray (see the compatibility table below)
- Python 3 with GObject bindings, GTK 3, libayatana-appindicator (or libappindicator), libnotify, pycairo, jq
- Claude Code with a Pro or Max subscription

The installer installs missing packages with `apt`, `dnf`, `pacman` or `zypper`.

## Install

One line (clones to a temporary folder, installs, then deletes the clone):

```bash
d=$(mktemp -d) && git clone -q --depth 1 https://github.com/cryptinq/claude-tray.git "$d/claude-tray" && "$d/claude-tray/install.sh" --cleanup
```

Or keep a copy of the repository:

```bash
git clone https://github.com/cryptinq/claude-tray.git
cd claude-tray
./install.sh
```

Or download the [latest release](https://github.com/cryptinq/claude-tray/releases/latest), extract it and run `./install.sh`.

The installer:

1. installs missing dependencies (it asks before using `sudo`);
2. on GNOME, checks for the AppIndicator extension and offers to install it;
3. copies the app to `~/.local/share/claude-tray`, adds a `claude-tray` launcher, app menu entries and autostart;
4. sets up the Claude Code status line, only if you don't already have one (a backup of `settings.json` is kept). If you have your own status line, it leaves it alone and prints the two lines to add to your script;
5. starts the tray.

Options: `--no-start` installs without starting the tray, `--yes` answers yes to every question, and `--cleanup` deletes the downloaded folder once installed.

### Already have a custom status line?

Add these two lines at the top of your script so it also feeds Claude Tray, and use `$input` instead of reading stdin again:

```bash
input=$(cat)
echo "$input" | CLAUDE_TRAY_QUIET=1 ~/.claude/claude-tray-statusline.sh
```

## Desktop compatibility

| Desktop | Status |
|---|---|
| GNOME (Ubuntu, Zorin, Fedora, …) | ✅ with the [AppIndicator extension](https://extensions.gnome.org/extension/615/appindicator-support/), which Ubuntu and Zorin ship enabled. Tested on Zorin OS 17 (GNOME 43, Wayland). |
| KDE Plasma | ⚠️ Rings work. Plasma does not draw indicator labels, so the text is shown in the tooltip. |
| XFCE, MATE, Cinnamon, Budgie | Should work through their StatusNotifier / indicator applets. Labels depend on the applet. |

Only GNOME (Zorin OS 17) has been tested so far. Reports for other desktops are welcome.

## Usage

- **Settings**: tray menu → *Settings…*, the *Claude Tray Settings* app, or `claude-tray --settings`
- **Uninstall**: `claude-tray --uninstall` (add `--purge` to also remove your settings)

| Path | Purpose |
|---|---|
| `~/.local/share/claude-tray/` | application |
| `~/.local/bin/claude-tray` | launcher |
| `~/.config/autostart/claude-tray.desktop` | autostart |
| `~/.config/claude-tray/config.json` | settings |
| `~/.cache/claude-tray/` | cached ring images, notification state |
| `~/.claude/claude-tray-statusline.sh` | Claude Code status line script |
| `~/.claude/usage.json` | usage data written by the status line |

## Troubleshooting

- **No icons on GNOME**: enable the AppIndicator extension, then log out and back in (Wayland).
- **Rings but no text**: the text appears about 3 seconds after the icons. Some AppIndicator hosts ignore the label set at registration, so Claude Tray sends it again once connected.
- **`5h: ?` or `~` before the text**: no recent data. Start Claude Code and send a message. Check that `~/.claude/usage.json` is updated and that the `statusLine` entry in `~/.claude/settings.json` points to the script.
- **Run in a terminal to see errors**: `python3 ~/.local/share/claude-tray/claude_tray.py`

## License

[MIT](LICENSE)
