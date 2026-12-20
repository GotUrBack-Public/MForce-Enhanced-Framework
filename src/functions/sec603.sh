#!/usr/bin/env bash
# MForce Dependency Pin Auditor: delegated, bounded defensive audit.
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
exec bash "$ROOT_DIR/src/lib/sec603/sec603.sh" "$@"
