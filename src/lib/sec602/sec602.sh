#!/usr/bin/env bash
# SSH Config Auditor — Educational Purpose / Professional Usage.
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
source "$ROOT_DIR/src/core/runtime.sh" || exit 1
mf_module_resources "sec602" "${1:-}" || exit 1
if ! command -v python3 >/dev/null 2>&1; then
  printf '%s\n' 'Python 3 required (Termux: pkg install python).' >&2
  exit 1
fi
TOOL="$ROOT_DIR/src/defensive/ssh_audit.py"
if (($#)); then exec python3 "$TOOL" "$@"; fi
stty echo icanon 2>/dev/null || :
if [[ -t 1 ]]; then show_cursor; fi
printf '%s\n' 'SSH Config Auditor — offline only; files are read, nothing is executed or sent'
read -r -p 'Audit the [s]erver (sshd_config) or the [c]lient (~/.ssh/config) configuration? [s]: ' choice || exit 1
args=()
case "${choice,,}" in
  ''|s|server) ;;
  c|client) args+=(--client) ;;
  *) printf '%s\n' 'Unknown choice; enter s or c.' >&2; exit 2 ;;
esac
read -r -p 'Configuration file (Enter for the default location): ' target || exit 1
if [[ -n "$target" ]]; then args+=(-- "$target"); fi
python3 "$TOOL" "${args[@]}"
status=$?
if [[ -t 0 && -t 1 ]]; then
  read -r -p 'Press Enter to return...' _ || :
fi
exit "$status"
