#!/bin/sh
# Fresh, bounded three-generation self-host verification on both ISAs.
set -eu
ulimit -v 1048576
ulimit -c 0
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
cd "$ROOT"
CC=${1:-compilers/linux/compiler}
ARM=compilers/linux/arm64/compiler.arm64
command -v qemu-aarch64 >/dev/null || { echo "qemu-aarch64 is required for ARM64 bootstrap" >&2; exit 2; }
scratch=$(mktemp -d "${TMPDIR:-/tmp}/sov-bootstrap.XXXXXXXX")
trap 'rm -f "$scratch/gen1" "$scratch/gen2" "$scratch/gen3" "$scratch/check" "$scratch/launcher"; rmdir "$scratch"' EXIT HUP INT TERM

chain() {
    tag=$1
    seed=$2
    core=$3
    shift 3
    timeout -k 2s 15s "$@" "$seed" "$core" -o "$scratch/gen1" --unsafe --allow-fs
    timeout -k 2s 15s "$@" "$scratch/gen1" "$core" -o "$scratch/gen2" --unsafe --allow-fs
    timeout -k 2s 15s "$@" "$scratch/gen2" "$core" -o "$scratch/gen3" --unsafe --allow-fs
    cmp "$seed" "$scratch/gen1"
    cmp "$scratch/gen1" "$scratch/gen2"
    cmp "$scratch/gen2" "$scratch/gen3"
    printf 'ok %s shipped == gen1 == gen2 == gen3\n' "$tag"
    sha256sum "$seed"
}

chain x86-64 "$CC" tools/fast/native_core.sov
timeout -k 2s 15s "$CC" tools/fast/native_core.sov -o "$scratch/check" --unsafe --allow-fs
cmp "$scratch/gen1" "$scratch/check"
echo 'ok x86-64 determinism (two seed builds identical)'
chain arm64 "$ARM" tools/fast/native_core_arm64.sov qemu-aarch64
timeout -k 2s 15s "$CC" launcher.sov -o "$scratch/launcher" --unsafe --allow-fs
echo 'ok launcher.sov builds'
echo 'bootstrap clean'
