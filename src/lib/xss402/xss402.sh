#!/usr/bin/env bash
# MForce XSS Payload Lab — no simulated output.
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
source "$ROOT_DIR/src/core/runtime.sh" || exit 1
mf_module_resources "xss402" "${1:-}" || exit 1
if ! command -v python3 >/dev/null 2>&1; then
  printf '%s\n' 'Python 3 is required (Termux: pkg install python; Linux: install python3).' >&2
  exit 1
fi

# With arguments, preserve the exit status without a menu pause.
if (($#)); then
  exec python3 "$ROOT_DIR/src/offensive/xss_lab.py" "$@"
fi

stty echo icanon 2>/dev/null || :
show_cursor
printf '%s\n' 'XSS Payload Lab — Educational Purpose / Professional Usage'
python3 "$ROOT_DIR/src/offensive/xss_lab.py" --list-categories
printf '%s\n' 'Showing the offline library. Use --category / --search / --format / --output to filter.'
python3 "$ROOT_DIR/src/offensive/xss_lab.py" --format text
status=$?

if [[ -t 0 && -t 1 ]]; then
  read -r -p 'Press Enter to return...' _ || :
fi
exit "$status"
