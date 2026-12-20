#!/usr/bin/env bash
# MForce SSH Config Auditor: delegated, offline configuration review.
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
exec bash "$ROOT_DIR/src/lib/sec602/sec602.sh" "$@"
