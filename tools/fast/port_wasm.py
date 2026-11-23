#!/usr/bin/env python3
"""Compile Sovren through the Part 1 frontend to a Wasm32 module.

The Part 1 frontend is unchanged: it is the promoted Linux x86-64 compiler.
Its single-pass ELF image is translated by the first-party static x86->Wasm
backend in tools/wasm/wasm_backend.c (the same backend that emits its own
LEB128 sections and helper bodies).  This tool only supplies the process and
file plumbing, so it leaves no build cache in the tree.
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
    with tempfile.TemporaryDirectory(prefix="sovren-wasm-") as td:
        work = Path(td)
        driver = build_driver(work)
        elf = work / "frontend.elf"
        p = subprocess.run(
            # --no-simd: the AVX2 string kernels use VEX encodings the x86->wasm
            # translator cannot decode, so this path builds the byte-loop variants
            # of the same three kernels (identical ABI, identical semantics).
            [str(FRONTEND), "--no-simd", str(src), "-o", str(elf)],
            cwd=ROOT, capture_output=True, text=True,
        )
        if p.returncode != 0:
            sys.stdout.write(p.stdout)
            sys.stderr.write(p.stderr)
            return p.returncode
        q = subprocess.run(
            [str(driver), str(elf), str(out), str(variant)],
            cwd=ROOT, capture_output=True, text=True,
        )
        if q.returncode != 0:
            sys.stderr.write(q.stdout + q.stderr)
            return q.returncode
    return 0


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
