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
ulimit -v 1048576
ulimit -c 0
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
CC=${1:-$ROOT/compilers/linux/compiler}
# SOV_X86_ONLY must never enter or clean the parked ARM64 lane.
if [ "${SOV_X86_ONLY:-0}" = 1 ]; then
    set -e
    cd "$ROOT"
    G1="$ROOT/compilers/linux/.bs-g1"
    G2="$ROOT/compilers/linux/.bs-g2"
    G3="$ROOT/compilers/linux/.bs-g3"
    D1="$ROOT/compilers/linux/.bs-d1"
    D2="$ROOT/compilers/linux/.bs-d2"
    LC="$ROOT/compilers/linux/.bs-lc"
    trap 'rm -f "$G1" "$G2" "$G3" "$D1" "$D2" "$LC"' EXIT HUP INT TERM
    timeout -k 2s 15s "$CC" tools/fast/native_core.sov -o "$G1" --unsafe --allow-fs
    timeout -k 2s 15s "$G1" tools/fast/native_core.sov -o "$G2" --unsafe --allow-fs
    timeout -k 2s 15s "$G2" tools/fast/native_core.sov -o "$G3" --unsafe --allow-fs
    cmp "$CC" "$G1"
    cmp "$G1" "$G2"
    cmp "$G2" "$G3"
    echo 'ok x86-64 shipped == gen1 == gen2 == gen3'
    timeout -k 2s 15s "$CC" tools/fast/native_core.sov -o "$D1" --unsafe --allow-fs
    timeout -k 2s 15s "$CC" tools/fast/native_core.sov -o "$D2" --unsafe --allow-fs
    cmp "$D1" "$D2"
    echo 'ok x86-64 determinism (two seed builds identical)'
    if [ -f launcher.sov ]; then
        timeout -k 2s 15s "$CC" launcher.sov -o "$LC" --unsafe --allow-fs
        echo 'ok launcher.sov builds'
    fi
    echo 'bootstrap clean (SOV_X86_ONLY=1)'
    exit 0
fi
OUT="$ROOT/compilers/linux/.bsboot"
trap 'rm -f "$OUT"' EXIT HUP INT TERM
"$CC" "$ROOT/bootstrap.sov" -o "$OUT" --unsafe --allow-fs || exit 2
"$OUT"
