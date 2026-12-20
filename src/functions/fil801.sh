#!/usr/bin/env bash
# MForce File Permission Auditor: delegated, bounded local permission audit.
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
exec bash "$ROOT_DIR/src/lib/fil801/fil801.sh" "$@"
