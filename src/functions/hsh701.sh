#!/usr/bin/env bash
# MForce Hash Toolkit: delegated, bounded offline hashing and checksum verification.
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
exec bash "$ROOT_DIR/src/lib/hsh701/hsh701.sh" "$@"
