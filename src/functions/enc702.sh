#!/usr/bin/env bash
# MForce Encoding Workbench: delegated offline encoding, decoding and JWT inspection.
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
exec bash "$ROOT_DIR/src/lib/enc702/enc702.sh" "$@"
