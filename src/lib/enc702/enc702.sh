#!/usr/bin/env bash
# Encoding Workbench — offline encode, decode, identify and unverified JWT inspection.
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
source "$ROOT_DIR/src/core/runtime.sh" || exit 1
mf_module_resources "enc702" "${1:-}" || exit 1
if ! command -v python3 >/dev/null 2>&1; then
  printf '%s\n' 'Python 3 required (Termux: pkg install python).' >&2
  exit 1
fi
TOOL="$ROOT_DIR/src/utility/encoding_tool.py"
if (($#)); then exec python3 "$TOOL" "$@"; fi
stty echo icanon 2>/dev/null || :
if [[ -t 1 ]]; then show_cursor 2>/dev/null || :; fi
printf '%s\n' 'Encoding Workbench — offline only' \
  '  1) encode   2) decode   3) identify   4) inspect a JWT (unverified)'
status=2
choose_codec() {
  printf '%s\n' 'Codecs: base64, base64url, base32, hex, url, html'
  read -r -p 'Codec [base64]: ' codec || return 1
  codec="${codec:-base64}"
}
if read -r -p 'Choice [1-4]: ' choice; then
  case "$choice" in
    1|encode|2|decode)
      command=encode
      [[ "$choice" == 2 || "$choice" == decode ]] && command=decode
      # IFS= keeps leading and trailing spaces: they are part of the text to encode.
      if choose_codec && IFS= read -r -p 'Text: ' text; then
        # Text goes through stdin so it does not appear in the process list.
        printf '%s' "$text" | python3 "$TOOL" "$command" --codec "$codec" -
        status=$?
      fi
      ;;
    3|identify)
      if IFS= read -r -p 'Text: ' text; then
        printf '%s' "$text" | python3 "$TOOL" identify -
        status=$?
      fi
      ;;
    4|jwt)
      printf '%s\n' 'The token is sensitive; input is hidden and it is never printed.'
      if IFS= read -r -s -p 'Token: ' token; then
        printf '\n'
        printf '%s' "$token" | python3 "$TOOL" jwt -
        status=$?
      fi
      unset token
      ;;
    *)
      printf '%s\n' 'Unknown choice.' >&2
      ;;
  esac
fi
if [[ -t 0 && -t 1 ]]; then
  read -r -p 'Press Enter to return...' _ || :
fi
exit "$status"
