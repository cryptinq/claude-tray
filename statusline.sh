#!/usr/bin/env bash
# Claude Code status line for Claude Tray.
#
# Claude Code pipes a JSON object to the status line command on stdin. For Pro/Max
# subscribers (after the first response of a session) it contains
# rate_limits.five_hour and rate_limits.seven_day: { used_percentage, resets_at }.
# This script copies them to ~/.claude/usage.json (read by Claude Tray), then prints
# a short status line.
#
# Setup (done by install.sh): copy to ~/.claude/claude-tray-statusline.sh and add to
# ~/.claude/settings.json:
#   "statusLine": { "type": "command", "command": "~/.claude/claude-tray-statusline.sh" }
#
# Already have your own status line? Pipe its stdin through this script with
# CLAUDE_TRAY_QUIET=1 (writes usage.json, prints nothing), e.g. at the top of yours:
#   input=$(cat); echo "$input" | CLAUDE_TRAY_QUIET=1 ~/.claude/claude-tray-statusline.sh
#
# Requires: jq.

input=$(cat)
out="${CLAUDE_USAGE_FILE:-$HOME/.claude/usage.json}"

if echo "$input" | jq -e '.rate_limits | objects' >/dev/null 2>&1; then
  tmp="$out.tmp.$$"
  echo "$input" | jq '{five_hour: .rate_limits.five_hour, seven_day: .rate_limits.seven_day, updated_at: (now | floor)}' >"$tmp" \
    && mv -f "$tmp" "$out" || rm -f "$tmp"
fi

[ -n "$CLAUDE_TRAY_QUIET" ] && exit 0

model=$(echo "$input" | jq -r '.model.display_name // empty' 2>/dev/null)
f=$(echo "$input" | jq -r '.rate_limits.five_hour.used_percentage // empty | floor' 2>/dev/null)
w=$(echo "$input" | jq -r '.rate_limits.seven_day.used_percentage // empty | floor' 2>/dev/null)
echo "${model:+$model | }5h: ${f:-?}% | 7d: ${w:-?}%"
