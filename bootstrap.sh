#!/bin/sh
# Two-generation self-host gate (P0.12/P0.13, §4.0.2).
#
# bootstrap.sov builds native_core.sov (and native_core_arm64.sov) with the
# shipped compiler and requires
#     shipped == gen1 == gen2 == gen3
# on both ISAs, plus determinism and a launcher.sov build.  This wrapper exists
# so the fast sweep can call one command; it adds nothing else and never caches
# a build.
set -u
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
CC=${1:-$ROOT/compilers/linux/compiler}
OUT="$ROOT/compilers/linux/.bsboot"
trap 'rm -f "$OUT"' EXIT HUP INT TERM
"$CC" "$ROOT/bootstrap.sov" -o "$OUT" --unsafe --allow-fs || exit 2
"$OUT"
