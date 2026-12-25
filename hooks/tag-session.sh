#!/usr/bin/env bash
# SessionStart and UserPromptSubmit hook: prefix the session title with the account
# that last opened or continued it.
# Usage: tag-session.sh <claude|claude1>
# No -e: a grep that finds nothing is an answer here, not a failure.
set -uo pipefail
names="$HOME/.claude/account-names.json" # written by install.sh --names
me="${1:-claude}"
# Started in the home folder, the second account also gets ~/.claude/settings.json, as the settings of that folder,
# and with it the wrong label. So the config folder in use decides.
config_dir="${CLAUDE_CONFIG_DIR:-}"
[[ "${config_dir%/}" == */.claude1 ]] && me=claude1
label=$(jq -r --arg a "$me" '.[$a] // $a' "$names" 2>/dev/null) || label=""
label="${label:-$me}"
input=$(cat)
event=$(jq -r '.hook_event_name' <<<"$input")
title=$(jq -r '.session_title // empty' <<<"$input")
transcript=$(jq -r '.transcript_path // empty' <<<"$input")
[[ "$title" == "[$label] "* ]] && exit 0
# Opening a chat of the other account first resumes the original, before Claude Code copies it:
# leave the original's name alone.
if [[ -f "$transcript" ]]; then
  config="$HOME/.claude.json"
  [[ "$me" == claude1 ]] && config="$HOME/.claude1/.claude.json"
  mine=$(jq -r '.oauthAccount.accountUuid // empty' "$config" 2>/dev/null)
  owner=$(grep -E '"type": ?"session-owner"' "$transcript" | tail -n 1 | jq -r '.accountUuid // empty' 2>/dev/null)
  [[ -n "$mine" && -n "$owner" && "$mine" != "$owner" ]] && exit 0
fi
# Every name the accounts had, so that a renamed account does not stack its new name on the old one.
known=$(jq -r '[.claude, .claude1] + (.old // []) | map(strings) | join("|")' "$names" 2>/dev/null)
base=$(sed -E "s/^\[(claude1?${known:+|$known})\] //" <<<"$title")
if [[ -z "$base" && -f "$transcript" ]]; then
  base=$(grep -E '"type": ?"ai-title"' "$transcript" | tail -n 1 | jq -r '.aiTitle // empty')
fi
if [[ -z "$base" ]]; then
  base=$(jq -r '.prompt // "" | gsub("<[^>]*>"; " ") | gsub("\\s+"; " ") | ltrimstr(" ") | .[0:60]' <<<"$input")
fi
[[ -z "$base" ]] && exit 0
jq -n --arg t "[$label] $base" --arg e "$event" \
  '{hookSpecificOutput: {hookEventName: $e, sessionTitle: $t}}'
