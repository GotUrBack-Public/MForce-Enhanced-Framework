#!/usr/bin/env bash
# Auth Log Analyzer — Educational Purpose / Professional Usage.
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
source "$ROOT_DIR/src/core/runtime.sh" || exit 1
mf_module_resources "log604" "${1:-}" || exit 1
if ! command -v python3 >/dev/null 2>&1; then
  printf '%s\n' 'Python 3 required (Termux: pkg install python).' >&2
  exit 1
fi
TOOL="$ROOT_DIR/src/defensive/authlog_audit.py"
if (($#)); then exec python3 "$TOOL" "$@"; fi
stty echo icanon 2>/dev/null || :
if [[ -t 1 ]]; then show_cursor; fi
printf '%s\n' 'Auth Log Analyzer — offline only; the report shows aggregated counts'
read -r -p 'Log file (Enter for /var/log/auth.log or /var/log/secure): ' target || exit 1
read -r -p 'Failures per source that mark a brute-force candidate [10]: ' threshold || exit 1
args=()
if [[ -n "$threshold" ]]; then args+=(--threshold "$threshold"); fi
if [[ -n "$target" ]]; then args+=(-- "$target"); fi
python3 "$TOOL" "${args[@]}"
status=$?
if [[ -t 0 && -t 1 ]]; then
  read -r -p 'Press Enter to return...' _ || :
fi
exit "$status"
