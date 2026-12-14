#!/usr/bin/env bash
# Cache "/usage" of both accounts. Local command, sends no prompt to a model.
cache="$HOME/.cache/claude-usage"
mkdir -p "$cache"
exec 9>"$cache/lock"
flock -n 9 || exit 0
touch "$cache/last-try"
cd "$HOME" || exit 1
fetch() {
  local label="$1" out
  shift
  out=$(env -u CLAUDE_CONFIG_DIR "$@" timeout 60 claude -p "/usage" --no-session-persistence \
    --strict-mcp-config </dev/null 2>/dev/null 9>&- | grep '^Current')
  [[ -n "$out" ]] && printf '%s\n' "$out" >"$cache/$label.tmp" && mv "$cache/$label.tmp" "$cache/$label"
}
fetch claude
fetch claude1 CLAUDE_CONFIG_DIR="$HOME/.claude1"
