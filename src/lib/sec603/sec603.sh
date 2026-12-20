#!/usr/bin/env bash
# Dependency Pin Auditor — offline review; never contacts a package registry.
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
source "$ROOT_DIR/src/core/runtime.sh" || exit 1
mf_module_resources "sec603" "${1:-}" || exit 1
if ! command -v python3 >/dev/null 2>&1; then
  printf '%s\n' 'Python 3 required (Termux: pkg install python).' >&2
  exit 1
fi
TOOL="$ROOT_DIR/src/defensive/dependency_audit.py"
if (($#)); then exec python3 "$TOOL" "$@"; fi
stty echo icanon 2>/dev/null || :
if [[ -t 1 ]]; then show_cursor; fi
printf '%s\n' 'Dependency Pin Auditor — offline only, no registry lookups'
target=''
IFS= read -r -p 'Project directory [.]: ' target || target=''
python3 "$TOOL" -- "${target:-.}"
status=$?
if [[ -t 0 && -t 1 ]]; then
  read -r -p 'Press Enter to return...' _ || :
fi
exit "$status"
