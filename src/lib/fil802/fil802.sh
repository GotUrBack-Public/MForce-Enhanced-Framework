#!/usr/bin/env bash
# Integrity Baseline — Educational Purpose / Professional Usage.
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
source "$ROOT_DIR/src/core/runtime.sh" || exit 1
mf_module_resources "fil802" "${1:-}" || exit 1
if ! command -v python3 >/dev/null 2>&1; then
  printf '%s\n' 'Python 3 required (Termux: pkg install python).' >&2
  exit 1
fi
TOOL="$ROOT_DIR/src/files/integrity_baseline.py"
if (($#)); then exec python3 "$TOOL" "$@"; fi
stty echo icanon 2>/dev/null || :
if [[ -t 1 ]]; then show_cursor; fi
printf '%s\n' 'Integrity Baseline — offline SHA-256 baseline of a directory'
printf '%s\n' '  1) create a baseline' '  2) compare a directory with a baseline' '  3) show a baseline'
read -r -p 'Choice [1-3]: ' choice || exit 1
case "$choice" in
  1)
    IFS= read -r -p 'Directory to record: ' target || exit 1
    IFS= read -r -p 'Baseline file to write: ' baseline || exit 1
    python3 "$TOOL" create --output="$baseline" -- "$target"
    ;;
  2)
    IFS= read -r -p 'Directory to verify: ' target || exit 1
    IFS= read -r -p 'Baseline file: ' baseline || exit 1
    python3 "$TOOL" compare --baseline="$baseline" -- "$target"
    ;;
  3)
    IFS= read -r -p 'Baseline file: ' baseline || exit 1
    python3 "$TOOL" show -- "$baseline"
    ;;
  *)
    printf '%s\n' 'Error: choose 1, 2 or 3.' >&2
    (exit 2)
    ;;
esac
status=$?
if [[ -t 0 && -t 1 ]]; then
  read -r -p 'Press Enter to return...' _ || :
fi
exit "$status"
