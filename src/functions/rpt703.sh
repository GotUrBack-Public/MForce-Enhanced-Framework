#!/usr/bin/env bash
# MForce Report Builder: delegated, offline report rendering.
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
exec bash "$ROOT_DIR/src/lib/rpt703/rpt703.sh" "$@"
