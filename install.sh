#!/usr/bin/env bash
# Set up two Claude Code accounts, "claude" (~/.claude) and "claude1" (~/.claude1), that share their chats.
# Usage: install.sh [--names FIRST SECOND]   what to call them on screen, for example: --names personal work
# Safe to run again. Nothing is deleted: what it replaces is kept next to it with a ".before-..." name.
set -euo pipefail

repo=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
main="$HOME/.claude"
second="$HOME/.claude1"
stamp=$(date +%Y%m%d-%H%M%S)

if (($#)); then
  if [[ "$1" != --names || $# -ne 3 || ! "$2" =~ ^[A-Za-z0-9_-]{1,12}$ || ! "$3" =~ ^[A-Za-z0-9_-]{1,12}$ || "$2" == "$3" ]]; then
    echo "Usage: install.sh [--names FIRST SECOND]   two different names of up to 12 letters, digits, - or _" >&2
    exit 1
  fi
fi

missing=()
for tool in claude fzf jq python3 less flock setsid; do
  command -v "$tool" >/dev/null || missing+=("$tool")
done
# cwork and cdel run this one, whatever python3 comes first on the PATH.
/usr/bin/python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))' 2>/dev/null || missing+=("/usr/bin/python3 (3.9 or newer)")
if ((${#missing[@]})); then
  echo "Install these first: ${missing[*]}" >&2
  exit 1
fi

# link <target> <path>: make <path> a link to <target>, keeping whatever was there
link() {
  [[ "$(readlink -f "$2" 2>/dev/null)" == "$(readlink -f "$1")" ]] && return
  mkdir -p "$(dirname "$2")"
  if [[ -e "$2" || -L "$2" ]]; then
    # Not beside it: Claude Code would load a second copy of a skill from there.
    mkdir -p "$main/before-two-accounts/$stamp"
    mv "$2" "$main/before-two-accounts/$stamp/$(basename "$(dirname "$(dirname "$2")")")-$(basename "$2")"
  fi
  ln -s "$1" "$2"
  echo "linked $2"
}

# share <folder>: both accounts use the one in ~/.claude
share() {
  local from="$second/$1" to="$main/$1"
  mkdir -p "$to" "$second"
  [[ "$(readlink -f "$from" 2>/dev/null)" == "$(readlink -f "$to")" ]] && return
  if [[ -e "$from" ]]; then
    cp -an "$from/." "$to/" || true # some versions call a file that is already there an error
    # A chat that is in both keeps the longer copy: chats only grow.
    (cd "$from" && find . -type f -print0) | while IFS= read -r -d '' f; do
      if [[ -f "$to/$f" ]] && (($(stat -c %s "$from/$f") > $(stat -c %s "$to/$f"))); then
        cp -a "$from/$f" "$to/$f" && echo "kept the longer copy of $f from $from"
      fi
    done
    (cd "$from" && find . -type f -print0) | while IFS= read -r -d '' f; do
      [[ -e "$to/$f" ]] || { echo "could not copy $from/$f, stopped; $to may already hold part of it, $from is unchanged" >&2; exit 1; }
    done
    mv "$from" "$from.before-merge-$stamp"
    echo "merged $from into $to (the original is in $from.before-merge-$stamp)"
  fi
  ln -s "$to" "$from"
}

# Moving the chats away under a running claude1 could split one in two.
if [[ -d "$second/projects" && ! -L "$second/projects" ]]; then
  for f in "$second"/sessions/*.json; do
    [[ -e "$f" ]] || continue
    if kill -0 "$(jq -r .pid "$f")" 2>/dev/null; then
      echo "claude1 is running. Close it, then run this again." >&2
      exit 1
    fi
  done
fi

share projects
share file-history

for tool in cwork cdel; do
  link "$repo/bin/$tool" "$HOME/.local/bin/$tool"
  link "$repo/skills/$tool" "$main/skills/$tool"
  link "$repo/skills/$tool" "$second/skills/$tool"
done
link "$repo/hooks/tag-session.sh" "$main/hooks/tag-session.sh"
link "$repo/statusline/statusline.sh" "$main/statusline/statusline.sh"
link "$repo/statusline/refresh-usage.sh" "$main/statusline/refresh-usage.sh"

if (($#)); then
  # The old names stay known, to take them off the chats' titles.
  old=$(jq -c '[.claude, .claude1] + (.old // []) | map(strings)' "$main/account-names.json" 2>/dev/null) || old=""
  jq -n --arg first "$2" --arg second "$3" --argjson old "${old:-[]}" \
    '{claude: $first, claude1: $second, old: ($old - [$first, $second] | unique)}' >"$main/account-names.json"
  echo "the accounts are called $2 and $3"
fi

python3 - "$stamp" <<'PY'
import json, os, shutil, sys

for label, folder in (("claude", "~/.claude"), ("claude1", "~/.claude1")):
    path = os.path.expanduser(folder + "/settings.json")
    old = {}
    if os.path.exists(path):
        with open(path) as h:
            old = json.load(h)
    new = json.loads(json.dumps(old))
    tag = os.path.expanduser("~/.claude/hooks/tag-session.sh ") + label
    for event, matcher in (("UserPromptSubmit", None), ("SessionStart", "resume")):
        entries = new.setdefault("hooks", {}).setdefault(event, [])
        if not any(h.get("command") == tag for e in entries for h in e.get("hooks", [])):
            entry = {"hooks": [{"type": "command", "command": tag}]}
            entries.append({"matcher": matcher, **entry} if matcher else entry)
    line = {"type": "command", "command": os.path.expanduser("~/.claude/statusline/statusline.sh ") + label,
            "refreshInterval": 60}
    if new.setdefault("statusLine", line).get("command") != line["command"]:
        print(f"kept your own status line in {path}; for this one, set statusLine.command to: {line['command']}")
    new.setdefault("cleanupPeriodDays", 3650)  # otherwise Claude Code deletes chats after 30 days
    if new != old:
        if old:
            shutil.copy2(path, f"{path}.before-{sys.argv[1]}")
        real = os.path.realpath(path)
        with open(real + ".tmp", "w") as h:
            json.dump(new, h, indent=2, ensure_ascii=False)
            h.write("\n")
        os.replace(real + ".tmp", real)
        print("updated", path)
PY

echo
echo "Done. Restart Claude Code, then type /cwork in it, or run cwork in a terminal."
[[ ":$PATH:" == *":$HOME/.local/bin:"* ]] || echo "Add ~/.local/bin to your PATH."
if ! grep -qs '\.claude1' "$HOME/.zshrc" "$HOME/.bashrc"; then
  echo "Add this line to your ~/.zshrc or ~/.bashrc, then run claude1 and log in to the second account:"
  echo "  alias claude1='CLAUDE_CONFIG_DIR=\"\$HOME/.claude1\" claude'"
fi
