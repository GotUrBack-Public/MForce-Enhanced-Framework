#!/usr/bin/env bash
# Cookie Flag Auditor — Educational Purpose / Professional Usage.
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
source "$ROOT_DIR/src/core/runtime.sh" || exit 1
mf_module_resources "coo406" "${1:-}" || exit 1
if ! command -v python3 >/dev/null 2>&1; then
  printf '%s\n' 'Python 3 required (Termux: pkg install python).' >&2
  exit 1
fi

# With arguments, preserve the exit status without a menu pause.
if (($#)); then
  exec python3 "$ROOT_DIR/src/offensive/http_audit.py" cookies "$@"
fi

stty echo icanon 2>/dev/null || :
show_cursor
printf '%s\n' 'Cookie Flag Auditor — authorized targets only'
read -r -p 'Authorized http(s) URL: ' target || exit 1
read -r -p 'Confirm authorization for this target? [yes/NO] ' confirm || exit 1
[[ "$confirm" == yes ]] || {
  printf '%s\n' 'Cancelled.'
  exit 1
}
python3 "$ROOT_DIR/src/offensive/http_audit.py" cookies "$target" --authorized
status=$?

if [[ -t 0 && -t 1 ]]; then
  read -r -p 'Press Enter to return...' _ || :
fi
exit "$status"
