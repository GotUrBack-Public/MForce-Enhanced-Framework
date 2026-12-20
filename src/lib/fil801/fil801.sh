#!/usr/bin/env bash
# File Permission Auditor — Educational Purpose / Professional Usage.
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
source "$ROOT_DIR/src/core/runtime.sh" || exit 1
mf_module_resources "fil801" "${1:-}" || exit 1
if ! command -v python3 >/dev/null 2>&1; then
  printf '%s\n' 'Python 3 required (Termux: pkg install python).' >&2
  exit 1
fi
TOOL="$ROOT_DIR/src/files/permission_audit.py"
if (($#)); then exec python3 "$TOOL" "$@"; fi
stty echo icanon 2>/dev/null || :
if [[ -t 1 ]]; then show_cursor; fi
printf '%s\n' 'File Permission Auditor — offline, symlinks are never followed'
IFS= read -r -p 'Directory to audit: ' target || exit 1
read -r -p 'Minimum severity (info/low/medium/high) [low]: ' severity || exit 1
python3 "$TOOL" --min-severity "${severity:-low}" -- "$target"
status=$?
if [[ -t 0 && -t 1 ]]; then
  read -r -p 'Press Enter to return...' _ || :
fi
exit "$status"
