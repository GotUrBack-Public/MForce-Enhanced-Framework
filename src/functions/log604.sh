#!/usr/bin/env bash
# MForce Auth Log Analyzer: delegated, offline log aggregation.
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
exec bash "$ROOT_DIR/src/lib/log604/log604.sh" "$@"
