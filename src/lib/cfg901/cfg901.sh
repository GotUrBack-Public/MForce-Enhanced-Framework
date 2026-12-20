#!/usr/bin/env bash
# MForce Settings — local preference editor; no network access.
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
source "$ROOT_DIR/src/core/runtime.sh" || exit 1
mf_module_resources "cfg901" "${1:-}" || exit 1
if ! command -v python3 >/dev/null 2>&1; then
  printf '%s\n' 'Python 3 required (Termux: pkg install python).' >&2
  exit 1
fi
TOOL="$ROOT_DIR/src/settings/preferences.py"
if (($#)); then exec python3 "$TOOL" "$@"; fi

# Next value for setting number $n: booleans flip, enums move to the next
# allowed value. Prints "key<TAB>current<TAB>next" or nothing.
NEXT_VALUE='.settings as $s
  | if $n < 1 or $n > ($s | length) then empty else
      $s[$n - 1] as $e | ($e.allowed // empty) as $a
      | ([$a[] == $e.value] | index(true)) as $i
      | "\($e.key)\t\($e.value | tostring)\t\($a[((($i // -1) + 1) % ($a | length))] | tostring)"
    end'

stty echo icanon 2>/dev/null || :
show_cursor
printf '%s\n' 'MForce Settings — local preferences, no network'
status=0
while :; do
  if ! python3 "$TOOL" show; then
    status=2
    read -r -p 'The settings file is invalid. Remove it and use the defaults? [y/N] ' answer || break
    if [[ "$answer" =~ ^[Yy]([Ee][Ss])?$ ]]; then
      python3 "$TOOL" reset --all --force || { status=$?; break; }
      status=0
      continue
    fi
    break
  fi
  read -r -p 'Number of the setting to change (Enter to finish): ' choice || break
  [[ -z "$choice" || "$choice" == [Qq] ]] && break
  if [[ ! "$choice" =~ ^[0-9]{1,2}$ ]]; then
    printf '%s\n' 'Please enter a number from the list.'
    continue
  fi
  plan="$(python3 "$TOOL" show --json | jq -r --argjson n "$((10#$choice))" "$NEXT_VALUE")" || plan=''
  if [[ -z "$plan" ]]; then
    printf 'No setting with number %s can be toggled here.\n' "$choice"
    continue
  fi
  IFS=$'\t' read -r key current next <<< "$plan"
  read -r -p "Change $key from $current to $next? [y/N] " answer || break
  if [[ "$answer" =~ ^[Yy]([Ee][Ss])?$ ]]; then
    python3 "$TOOL" set "$key" "$next" || status=$?
  else
    printf '%s\n' 'Unchanged.'
  fi
done
if [[ -t 0 && -t 1 ]]; then
  read -r -p 'Press Enter to return...' _ || :
fi
exit "$status"
