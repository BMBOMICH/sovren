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
    case "$(uname -m)" in
        aarch64|arm64) ;;
        *) test -n "${SOVREN_ARM64_KERNEL:-}" && test -f "$SOVREN_ARM64_KERNEL" || {
            echo "native ARM64 or SOVREN_ARM64_KERNEL is required for ARM64 bootstrap" >&2; exit 2;
        } ;;
    esac
fi
scratch=$(mktemp -d "${TMPDIR:-/tmp}/sov-bootstrap.XXXXXXXX")
trap 'rm -f "$scratch/gen1" "$scratch/gen2" "$scratch/gen3" "$scratch/gen1.raw" "$scratch/gen2.raw" "$scratch/gen3.raw" "$scratch/check" "$scratch/launcher"; rmdir "$scratch"' EXIT HUP INT TERM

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
echo 'ok standalone x86-64 compiler determinism (two seed builds identical)'
if [ "$x86_only" = 0 ]; then
    case "$(uname -m)" in
        aarch64|arm64)
            chain arm64 "$ARM" tools/fast/native_core_arm64.sov
            ;;
        *)
            if [ -n "${SOVREN_BOOTSTRAP_EVIDENCE:-}" ]; then
                python3 -B tools/verification/arm64_bootstrap.py --kernel "$SOVREN_ARM64_KERNEL" --evidence "$SOVREN_BOOTSTRAP_EVIDENCE"
            else
                python3 -B tools/verification/arm64_bootstrap.py --kernel "$SOVREN_ARM64_KERNEL"
            fi
            ;;
    esac
fi
timeout -k 2s 15s "$CC" launcher.sov -o "$scratch/launcher" --unsafe --allow-fs
echo 'ok launcher.sov builds'
echo 'bootstrap clean'
