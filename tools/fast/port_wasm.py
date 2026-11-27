#!/usr/bin/env python3
"""Compatibility entry for the prebuilt native Sovren Wasm writers.

build_driver is retained only as an independent maintenance/test oracle.
User compilation performs one native invocation, with no generated C, linker,
temporary ELF, persisted build cache, or Python/C backend in the driver.
"""
from __future__ import annotations
import argparse, os, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "compilers/linux/compiler"
DRIVER_SRC = ROOT / "tools/fast/wasm_driver.c"
CFLAGS = [
    # -O0: every module the translator emits is byte-identical at -O0, -O1 and
    # -O2 (checked over the corpus), and gcc's optimization pass is ~80% of the
    # per-invocation build cost: 1479 ms at -O2, 318 ms at -O0.  The translator
    # itself runs in single-digit milliseconds either way, so the level only
    # trades build latency for nothing.
    "-O0", "-fno-tree-vectorize", "-fno-jump-tables",
    "-fno-tree-switch-conversion", "-fno-stack-protector",
    "-fno-asynchronous-unwind-tables", "-fno-unwind-tables",
    "-fcf-protection=none", "-fno-builtin", "-ffreestanding",
]


def build_driver(work: Path) -> Path:
    exe = work / "wasm_driver"
    p = subprocess.run(
        ["gcc", "-I", str(ROOT), *CFLAGS, str(DRIVER_SRC), "-o", str(exe)],
        cwd=ROOT, capture_output=True, text=True,
    )
    if p.returncode != 0:
        raise SystemExit("wasm driver build failed:\n" + p.stdout + p.stderr)
    return exe


def compile_wasm(src: Path, out: Path, variant: int) -> int:
    from build_wasm_direct import PROFILES
    profiles = {value: key for key, value in PROFILES.items()}
    if variant not in profiles:
        raise ValueError("unknown retained Wasm profile")
    driver = ROOT / "compilers/webassembly" / profiles[variant] / "compiler"
    return subprocess.call([str(driver), str(src), "-o", str(out)], cwd=ROOT)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("source")
    ap.add_argument("-o", "--output")
    ap.add_argument("--browser", action="store_true")
    ap.add_argument("--wasi", action="store_true")
    args = ap.parse_args()
    src = Path(args.source)
    out = Path(args.output) if args.output else src.with_suffix(".wasm")
    variant = 6 if args.browser and not args.wasi else 1
    return compile_wasm(src.resolve(), out.resolve(), variant)


if __name__ == "__main__":
    raise SystemExit(main())
