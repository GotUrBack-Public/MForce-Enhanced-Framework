#!/usr/bin/env bash
# Passive authorized OSINT / no rate-limit bypass or mass scanning.
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
source "$ROOT_DIR/src/core/runtime.sh" || exit 1
mf_module_resources "rdp316" "${1:-}" || exit 1
if ! command -v python3 >/dev/null 2>&1; then
  printf "%s\n" "Python 3 is required (Termux: pkg install python; Linux: apt install python3)." >&2
  exit 1
fi

# With arguments, preserve the exit status without a menu pause.
if (($#)); then
  exec python3 "$ROOT_DIR/src/osint/osint_inspect.py" rdap "$@"
fi

stty echo icanon 2>/dev/null || :
show_cursor
python3 "$ROOT_DIR/src/osint/osint_inspect.py" rdap
status=$?

if [[ -t 0 && -t 1 ]]; then read -r -p 'Press Enter to return...' _ || :; fi
exit "$status"
