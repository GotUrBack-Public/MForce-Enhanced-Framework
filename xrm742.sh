#!/usr/bin/env bash
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$ROOT_DIR/src/core/runtime.sh" || exit 1
source "$ROOT_DIR/src/core/mariadb.sh" || exit 1
source "$ROOT_DIR/src/core/settings.lib" || exit 1
mf_settings_apply
mf_db_start
trap 'mf_db_stop' EXIT
# The session handles Ctrl+C itself (a running tool or module stops and the
# menu returns). This launcher only waits, so a deferred INT trap must not end
# it after the session has already recovered.
trap ':' INT
status=0
bash "$ROOT_DIR/src/ui/epos.sh" "$@" || status=$?
exit "$status"
