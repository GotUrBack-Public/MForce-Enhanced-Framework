#!/usr/bin/env bash
# Validate every shell script and every Bash library. Only suppress known
# cross-file false positives.
set -euo pipefail
command -v shellcheck >/dev/null || { printf 'shellcheck is required\n' >&2; exit 127; }

# ShellCheck analyzes each file independently. The color palette and runtime
# exports are consumed after being sourced from other scripts (SC2034).
# runtime.sh sources dynamically assembled classes*.lib files (SC1090).
# These exceptions are scoped to the exact existing files, not the whole repo.
#
# Bash libraries (*.lib, including classes1-5.lib at the repository root) have
# no .sh suffix, so the dialect is set explicitly. Libraries define variables
# and arrays for the scripts that source them (SC2034) and some source other
# files through computed paths (SC1090).
status=0
while IFS= read -r -d '' file; do
  case "$file" in
    ./src/colors/*.sh|./src/auth/sns.sh|./src/ui/fp.sh|./src/ui/fs.sh|./src/ui/ap.sh|./src/ui/cs.sh)
      shellcheck --severity=warning --exclude=SC2034 "$file" || status=1
      ;;
    ./src/core/runtime.sh)
      shellcheck --severity=warning --exclude=SC2034,SC1090 "$file" || status=1
      ;;
    *.lib)
      shellcheck --shell=bash --severity=warning --exclude=SC2034,SC1090 "$file" || status=1
      ;;
    *)
      shellcheck --severity=warning "$file" || status=1
      ;;
  esac
done < <(find . -type f \( -name '*.sh' -o -name '*.bash' -o -name '*.lib' \) \
           -not -path './.git/*' -not -path './node_modules/*' -print0 | sort -z)
exit "$status"
