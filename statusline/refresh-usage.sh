#!/usr/bin/env bash
# Cache "/usage" of both accounts. Local command, sends no prompt to a model.
# No -e: one account that cannot be asked must not keep the other from being asked.
set -uo pipefail
cache="$HOME/.cache/claude-usage"
mkdir -p "$cache"
exec 9>"$cache/lock"
flock -n 9 || exit 0
touch "$cache/last-try"
cd "$HOME" || exit 1
# Started from a status line, this would otherwise run as if a chat had started it.
unset CLAUDECODE CLAUDE_PID CLAUDE_EFFORT CLAUDE_CODE_CHILD_NOTES_DIR CLAUDE_CODE_CHILD_SESSION CLAUDE_CODE_ENTRYPOINT CLAUDE_CODE_EXECPATH CLAUDE_CODE_MESSAGING_SOCKET CLAUDE_CODE_MESSAGING_TOKEN CLAUDE_CODE_PERSONS_COREDUMP_FILTER CLAUDE_CODE_SESSION_ATTENDED CLAUDE_CODE_SESSION_ID CLAUDE_CODE_STARTER_READS_FOLDER_SETTINGS
fetch() {
  local label="$1" out
  shift
  out=$(env -u CLAUDE_CONFIG_DIR "$@" timeout 60 claude -p "/usage" --no-session-persistence \
    --strict-mcp-config </dev/null 2>/dev/null 9>&- | grep '^Current')
  [[ -n "$out" ]] && printf '%s\n' "$out" >"$cache/$label.tmp" && mv "$cache/$label.tmp" "$cache/$label"
}
fetch claude
fetch claude1 CLAUDE_CONFIG_DIR="$HOME/.claude1"
