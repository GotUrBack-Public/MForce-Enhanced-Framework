#!/usr/bin/env bash
# Hash Toolkit — offline file hashing and checksum verification.
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
source "$ROOT_DIR/src/core/runtime.sh" || exit 1
mf_module_resources "hsh701" "${1:-}" || exit 1
if ! command -v python3 >/dev/null 2>&1; then
  printf '%s\n' 'Python 3 required (Termux: pkg install python).' >&2
  exit 1
fi
TOOL="$ROOT_DIR/src/utility/hash_tool.py"
if (($#)); then exec python3 "$TOOL" "$@"; fi
stty echo icanon 2>/dev/null || :
if [[ -t 1 ]]; then show_cursor 2>/dev/null || :; fi
printf '%s\n' 'Hash Toolkit — SHA-256 of a local file or folder (offline only)'
status=2
if IFS= read -r -p 'Local file or folder: ' target && [[ -n "$target" ]]; then
  python3 "$TOOL" -- "$target"
  status=$?
else
  printf '%s\n' 'No path given.' >&2
fi
if [[ -t 0 && -t 1 ]]; then
  read -r -p 'Press Enter to return...' _ || :
fi
exit "$status"
