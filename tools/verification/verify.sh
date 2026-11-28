#!/bin/sh
# The Python coordinator acquires flock separately for every bounded test.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
cd "$ROOT"
export PYTHONDONTWRITEBYTECODE=1
exec python3 -B tools/verification/full_sweep.py "$@"
