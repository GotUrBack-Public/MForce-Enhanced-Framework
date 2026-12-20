#!/usr/bin/env bash
# MForce Integrity Baseline: delegated, bounded local file hashing and comparison.
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
exec bash "$ROOT_DIR/src/lib/fil802/fil802.sh" "$@"
