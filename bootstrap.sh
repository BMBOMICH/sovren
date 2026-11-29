#!/bin/sh
# Fresh, bounded three-generation self-host verification on both ISAs.
set -eu
ulimit -v 1048576
ulimit -c 0
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
cd "$ROOT"
x86_only=0
if [ "${1:-}" = --x86-only ]; then
    x86_only=1
    shift
fi
CC=${1:-compilers/linux/compiler}
ARM=compilers/linux/arm64/compiler.arm64
if [ "$x86_only" = 0 ]; then
    command -v qemu-aarch64 >/dev/null || { echo "qemu-aarch64 is required for ARM64 bootstrap" >&2; exit 2; }
fi
scratch=$(mktemp -d "${TMPDIR:-/tmp}/sov-bootstrap.XXXXXXXX")
trap 'rm -f "$scratch/gen1" "$scratch/gen2" "$scratch/gen3" "$scratch/gen1.raw" "$scratch/gen2.raw" "$scratch/gen3.raw" "$scratch/check" "$scratch/launcher"; rmdir "$scratch"' EXIT HUP INT TERM

chain() {
    tag=$1
    seed=$2
    core=$3
    shift 3
    if [ "$tag" = x86-64 ]; then
        # The complete build includes the deterministic in-memory envelope.
        # Raw payloads must ALSO remain exact through all three generations.
        timeout -k 2s 15s "$seed" "$core" -o "$scratch/gen1.raw" --unsafe --allow-fs --driver-core
        timeout -k 2s 15s python3 -B tools/fast/pack_compiler.py "$scratch/gen1.raw" -o "$scratch/gen1" >/dev/null
        timeout -k 2s 15s "$scratch/gen1" "$core" -o "$scratch/gen2.raw" --unsafe --allow-fs --driver-core
        timeout -k 2s 15s python3 -B tools/fast/pack_compiler.py "$scratch/gen2.raw" -o "$scratch/gen2" >/dev/null
        timeout -k 2s 15s "$scratch/gen2" "$core" -o "$scratch/gen3.raw" --unsafe --allow-fs --driver-core
        timeout -k 2s 15s python3 -B tools/fast/pack_compiler.py "$scratch/gen3.raw" -o "$scratch/gen3" >/dev/null
        cmp "$scratch/gen1.raw" "$scratch/gen2.raw"
        cmp "$scratch/gen2.raw" "$scratch/gen3.raw"
    else
        timeout -k 2s 15s "$@" "$seed" "$core" -o "$scratch/gen1" --unsafe --allow-fs
        timeout -k 2s 15s "$@" "$scratch/gen1" "$core" -o "$scratch/gen2" --unsafe --allow-fs
        timeout -k 2s 15s "$@" "$scratch/gen2" "$core" -o "$scratch/gen3" --unsafe --allow-fs
    fi
    cmp "$seed" "$scratch/gen1"
    cmp "$scratch/gen1" "$scratch/gen2"
    cmp "$scratch/gen2" "$scratch/gen3"
    printf 'ok %s shipped == gen1 == gen2 == gen3\n' "$tag"
    sha256sum "$seed"
}

chain x86-64 "$CC" tools/fast/core_driver.sov
timeout -k 2s 15s "$CC" tools/fast/core_driver.sov -o "$scratch/check" --unsafe --allow-fs --driver-core
cmp "$scratch/gen1.raw" "$scratch/check"
echo 'ok x86-64 core determinism (two seed builds identical)'
chain x86-64-backend compilers/drivers/sovren-backend-linux-x64.pack tools/fast/native_core.sov
if [ "$x86_only" = 0 ]; then
    chain arm64-core "$ARM" tools/fast/core_driver_arm64.sov qemu-aarch64
    chain arm64-backend compilers/drivers/sovren-backend-arm64.pack tools/fast/native_core_arm64.sov qemu-aarch64
fi
timeout -k 2s 15s "$CC" launcher.sov -o "$scratch/launcher" --unsafe --allow-fs
echo 'ok launcher.sov builds'
echo 'bootstrap clean'
