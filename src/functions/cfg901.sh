#!/usr/bin/env bash
# MForce Settings: delegated local preference editor.
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
exec bash "$ROOT_DIR/src/lib/cfg901/cfg901.sh" "$@"
