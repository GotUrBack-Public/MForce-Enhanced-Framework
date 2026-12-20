#!/usr/bin/env bash
# Report Builder — renders saved MForce JSON output offline.
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
source "$ROOT_DIR/src/core/runtime.sh" || exit 1
mf_module_resources "rpt703" "${1:-}" || exit 1
if ! command -v python3 >/dev/null 2>&1; then
  printf '%s\n' 'Python 3 required (Termux: pkg install python).' >&2
  exit 1
fi
TOOL="$ROOT_DIR/src/utility/report_builder.py"
if (($#)); then exec python3 "$TOOL" "$@"; fi
stty echo icanon 2>/dev/null || :
show_cursor
printf '%s\n' 'Report Builder — offline; input files are saved --json output of MForce modules'
inputs=()
while ((${#inputs[@]} < 50)); do
  line=''
  read -r -p "JSON file $(( ${#inputs[@]} + 1 )) (empty line to finish): " line || break
  [[ -z "$line" ]] && break
  inputs+=("$line")
done
if ((${#inputs[@]} == 0)); then
  printf '%s\n' 'No input file given; nothing to do.'
  status=2
else
  args=()
  format=''
  read -r -p 'Format [markdown/html/text/json] (default markdown): ' format || format=''
  args+=(--format "${format:-markdown}")
  output=''
  read -r -p 'Write to file (empty = show here): ' output || output=''
  [[ -n "$output" ]] && args+=(--output "$output")
  redact=''
  read -r -p 'Mask e-mail, IP and token-like values? [y/N]: ' redact || redact=''
  [[ "$redact" == [yY]* ]] && args+=(--redact)
  python3 "$TOOL" "${args[@]}" -- "${inputs[@]}"
  status=$?
fi
if [[ -t 0 && -t 1 ]]; then
  read -r -p 'Press Enter to return...' _ || :
fi
exit "$status"
