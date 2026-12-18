#!/usr/bin/env bash
# SessionStart and UserPromptSubmit hook: prefix the session title with the account
# that last opened or continued it.
# Usage: tag-session.sh <claude|claude1>
names="$HOME/.claude/account-names.json" # written by install.sh --names
me="$1"
# Started in the home folder, the second account also gets ~/.claude/settings.json, as the settings of that folder,
# and with it the wrong label. So the config folder in use decides.
[[ "${CLAUDE_CONFIG_DIR%/}" == */.claude1 ]] && me=claude1
label=$(jq -r --arg a "$me" '.[$a] // $a' "$names" 2>/dev/null) || label=""
label="${label:-$me}"
input=$(cat)
event=$(jq -r '.hook_event_name' <<<"$input")
title=$(jq -r '.session_title // empty' <<<"$input")
transcript=$(jq -r '.transcript_path // empty' <<<"$input")
[[ "$title" == "[$label] "* ]] && exit 0
known=$(jq -r '[.[]] | join("|")' "$names" 2>/dev/null)
base=$(sed -E "s/^\[(claude1?${known:+|$known})\] //" <<<"$title")
if [[ -z "$base" && -f "$transcript" ]]; then
  base=$(grep '^{"type":"ai-title"' "$transcript" | tail -n 1 | jq -r '.aiTitle // empty')
fi
if [[ -z "$base" ]]; then
  base=$(jq -r '.prompt // "" | gsub("<[^>]*>"; " ") | gsub("\\s+"; " ") | ltrimstr(" ") | .[0:60]' <<<"$input")
fi
[[ -z "$base" ]] && exit 0
jq -n --arg t "[$label] $base" --arg e "$event" \
  '{hookSpecificOutput: {hookEventName: $e, sessionTitle: $t}}'
