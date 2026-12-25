#!/usr/bin/env bash
# Usage: statusline.sh <claude|claude1>
# One row of filled boxes: model, context left (and tokens used/size), and what is left of each account's limits.
# Bars and percentages show what is LEFT: blue > 50%, yellow > 20%,
# else orange with a "!". Safe for red-green colour blindness: no red/green pair.
# 5h: →2h14m is the time until it resets. Week: the date it resets.
# When the line is too long it gives up, in this order: bar length, "left" after ctx,
# the context size, more bar length, the countdowns, the weekly dates.
me="$1"
# Started in the home folder, the second account also gets ~/.claude/settings.json, as the settings of that folder,
# and with it the wrong label. So the config folder in use decides.
[[ "${CLAUDE_CONFIG_DIR%/}" == */.claude1 ]] && me=claude1
dir="$HOME/.claude/statusline"
cache="$HOME/.cache/claude-usage"
input=$(cat)
declare -A names=([claude]=claude [claude1]=claude1)
while IFS=$'\t' read -r key value; do # written by install.sh --names
  [[ -n "$key" ]] && names[$key]=$value
done < <(jq -r 'to_entries[] | select(.value | type == "string") | [.key, .value] | @tsv' "$HOME/.claude/account-names.json" 2>/dev/null)

reset=$'\e[0m' bold=$'\e[1m'
dim=$'\e[38;2;147;154;183m' faint=$'\e[38;2;91;96;120m'
good=$'\e[38;2;86;180;233m' mid=$'\e[38;2;245;225;110m' low=$'\e[38;2;255;165;70m'
purple=$'\e[38;2;198;160;246m' white=$'\e[38;2;235;238;250m'
box='42;45;62' box_me='54;60;92' # background of a box, and of the current account's box

# left <name> <percent left, or empty> [reset time]: name, bar, number
left() {
  local color=$low when="" on="" off="" alert="" number full i
  if [[ ! "$2" =~ ^[0-9]+$ ]]; then
    printf '%s%s %s▬▬▬▬ %s?%s' "$dim" "$1" "$faint" "$dim" "$reset"
    return
  fi
  (($2 > 20)) && color=$mid
  (($2 > 50)) && color=$good
  if [[ -n "$3" ]]; then
    [[ "$1" == wk ]] && ((resets >= 1)) && when=" →$3"
    [[ "$1" == 5h ]] && ((resets == 2)) && when=" →$3"
  fi
  [[ "$1" == wk || ("$1" == ctx && $ctx_word == 1) ]] && when=" left$when" # once per group, to save space
  number="$bold$color"
  # Low: dark text on a solid patch, so it stands out without relying on hue.
  (($2 <= 20)) && alert="!" number="$bold"$'\e[38;2;20;20;28;48;2;255;165;70m'
  full=$((($2 * cells + 50) / 100))
  (($2 > 0 && full == 0)) && full=1
  for ((i = 0; i < cells; i++)); do
    if ((i < full)); then on+="▬"; else off+="▬"; fi
  done
  printf '%s%s %s%s%s%s %s%d%%%s%s%s%s' "$dim" "$1" "$color" "$on" "$faint" "$off" "$number" "$2" "$alert" "$reset$dim" "$when" "$reset"
}

IFS=$'\t' read -r model ctx tokens live_s live_w live_at < <(jq -r '
  def short: if . >= 1000000 then "\(. / 100000 | round / 10)M" elif . >= 1000 then "\(. / 1000 | round)k" else "\(.)" end;
  def left: if . == null then "-" else ([100 - ., 0] | max | round) end;
  [ (.model.display_name // "?" | sub(" \\(.*"; "")),
    (.context_window.remaining_percentage // 100 | [., 0] | max | round),
    (.context_window | ((.current_usage // {}) | ((.input_tokens // 0) + (.cache_creation_input_tokens // 0) + (.cache_read_input_tokens // 0)) | short)
      + (if .context_window_size then "/" + (.context_window_size | short) else "" end)),
    (.rate_limits.five_hour.used_percentage | left),
    (.rate_limits.seven_day.used_percentage | left),
    (.rate_limits.five_hour.resets_at // "-")
  ] | @tsv' <<<"$input")

# Refresh in the background when the last try is over 5 minutes old.
if [[ -z $(find "$cache/last-try" -mmin -5 2>/dev/null) ]]; then
  setsid -f "$dir/refresh-usage.sh" >/dev/null 2>&1 </dev/null
fi

# at_time <date text> <zone, or empty for local time>: seconds since 1970. TZ="" would mean UTC.
at_time() {
  if [[ -n "$2" ]]; then TZ="$2" LC_ALL=C date -d "$1" +%s 2>/dev/null; else LC_ALL=C date -d "$1" +%s 2>/dev/null; fi
}

# reset_epoch <"Dec 15, 2am" or "Jan 1, 2027, 7:30am", without the zone> <zone>
reset_epoch() {
  local at when="${1//,/}"
  at=$(at_time "$when" "$2") || return
  # Without a year, Dec 31 reads Jan 1 as this year's.
  [[ ! "$when" =~ [0-9]{4} ]] && ((at < now - 86400 * 300)) && at=$(at_time "$when + 1 year" "$2")
  # A time alone ("1am") is the next one: at 23:00 that is tomorrow.
  [[ ! "$when" =~ [A-Za-z]{3}\ [0-9] ]] && ((at <= now)) && at=$(at_time "$when tomorrow" "$2")
  printf '%s' "$at"
}

# countdown <epoch>: 2h14m, or 9m
countdown() {
  local m=$((($1 - now + 59) / 60))
  if ((m >= 60)); then printf '%dh%02dm' $((m / 60)) $((m % 60)); else printf '%dm' "$m"; fi
}

now=$(date +%s)

# zone_of <cache file>: the time zone its reset times are in
zone_of() {
  sed -nE 's/^Current.*\(([A-Za-z_\/+-]+)\)$/\1/p' "$1" 2>/dev/null | head -n 1
}

# field <file> <line prefix>: "<percent left>|<reset date, time>"
field() {
  local line pct="" when=""
  line=$(sed -n "/^$2/p" "$1" 2>/dev/null | head -n 1)
  [[ "$line" =~ :\ ([0-9]+)%\ used ]] && pct=$((100 - BASH_REMATCH[1]))
  [[ "$line" =~ resets\ ([^\(]+)\ \( ]] && when="${BASH_REMATCH[1]}"
  printf '%s|%s\n' "$pct" "$when"
}

# put_box <r;g;b> <content>: one filled box with half-cell edges, which leave a gap between boxes
put_box() {
  printf '\e[0;38;2;%sm▐%s\e[0;38;2;%sm▌\e[0m' "$1" "$2" "$1"
}

build() {
  local label s s_reset s_at w w_reset w_at zone name color reset size="$tokens"
  ((with_size)) || size="${tokens%%/*}"
  # Inside a box, "reset" must go back to the background of that box.
  reset=$'\e[0;48;2;'"${box}m"
  put_box "$box" "$reset$bold$purple$model$reset $(left ctx "$ctx") $dim$size$reset"
  for label in claude claude1; do
    IFS='|' read -r s s_reset < <(field "$cache/$label" "Current session")
    IFS='|' read -r w w_reset < <(field "$cache/$label" "Current week (all models)")
    # Its numbers are asked for every 5 minutes. Much older ones mean that the account cannot be asked
    # (logged out, say), so they are not shown as if they were current.
    [[ -n $(find "$cache/$label" -mmin +30 2>/dev/null) ]] && s="" w="" s_reset="" w_reset=""
    zone=$(zone_of "$cache/$label")
    s_at="" w_at=""
    [[ -n "$s_reset" ]] && s_at=$(reset_epoch "$s_reset" "$zone")
    [[ -n "$w_reset" ]] && w_at=$(reset_epoch "$w_reset" "$zone")
    [[ -n "$w_at" ]] && ((w_at <= now)) && w=100 # the week is over, so it is full again
    color=$box
    [[ "$label" == "$me" ]] && color=$box_me
    reset=$'\e[0;48;2;'"${color}m"
    name="$dim${names[$label]}$reset"
    if [[ "$label" == "$me" ]]; then
      name="$bold$white● ${names[$label]}$reset"
      # Live numbers of this account, when Claude Code passes them.
      [[ "$live_s" =~ ^[0-9]+$ ]] && s=$live_s
      [[ "$live_w" =~ ^[0-9]+$ ]] && w=$live_w
      [[ "$live_at" =~ ^[0-9]+$ ]] && s_at=$live_at
    fi
    s_reset=""
    if [[ -n "$s_at" ]]; then
      # A window that is over is full again, whatever the cached number says.
      if ((s_at > now)); then s_reset=$(countdown "$s_at"); else s=100; fi
    fi
    put_box "$color" "$reset$name $(left 5h "$s" "$s_reset") $(left wk "$w" "${w_reset%%,*}")"
  done
}

# <bar cells> <resets: 2 all, 1 weekly only, 0 none> <"left" after ctx> <context size>
for level in "4 2 1 1" "3 2 1 1" "3 2 0 1" "3 2 0 0" "2 2 0 0" "3 1 0 0" "3 0 0 0"; do
  read -r cells resets ctx_word with_size <<<"$level"
  line=$(build)
  plain=$(sed 's/\x1b\[[0-9;]*m//g' <<<"$line")
  ((${#plain} <= ${COLUMNS:-135} - 4)) && break
done
printf '%s' "$line"
