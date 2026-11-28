#!/usr/bin/env python3
"""Differential oracle for the Wasm32 backend.

The C backend (tools/wasm/wasm_backend.c via tools/fast/port_wasm.py) is the
reference: any native `.sov` reimplementation of the lowering must emit the
same bytes.  This tool compiles a source with both the reference path and an
alternative driver and reports the first byte difference, so a port can be
landed incrementally without ever changing the shipped facade.

  python3 tools/fast/wasm_diff.py --ref tests/exec/fib.sov ...
  python3 tools/fast/wasm_diff.py --alt compilers/webassembly/wasm32-part1/compiler
"""
from __future__ import annotations
import argparse, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REF = ROOT / "compilers/webassembly/wasm32-part1/compiler"
CORPUS = sorted((ROOT / "tests").glob("*.sov")) + sorted((ROOT / "tests/exec").glob("*.sov"))


def run(exe: Path, src: Path, out: Path) -> int:
    p = subprocess.run([str(exe), str(src), "-o", str(out)], cwd=ROOT,
                       capture_output=True, timeout=300)
    return p.returncode


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("sources", nargs="*")
    ap.add_argument("--alt", default="")
    ap.add_argument("--all", action="store_true")
    a = ap.parse_args()
    srcs = [Path(s) for s in a.sources]
    if a.all or not srcs:
        srcs = CORPUS
    alt = Path(a.alt) if a.alt else REF
    same = differ = refused = 0
    with tempfile.TemporaryDirectory(prefix="wd-", dir="/dev/shm") as td:
        d = Path(td)
        for src in srcs:
            r1 = run(REF, src, d / "ref.wasm")
            r2 = run(alt, src, d / "alt.wasm")
            if r1 != 0 or r2 != 0:
                if r1 == r2:
                    refused += 1
                else:
                    print(f"REFUSE-MISMATCH {src}: ref={r1} alt={r2}")
                    differ += 1
                continue
            b1 = (d / "ref.wasm").read_bytes()
            b2 = (d / "alt.wasm").read_bytes()
            if b1 == b2:
                same += 1
            else:
                differ += 1
                i = next((k for k in range(min(len(b1), len(b2))) if b1[k] != b2[k]), len(b1))
                print(f"DIFF {src.relative_to(ROOT)}: len {len(b1)}/{len(b2)} first@{i} "
                      f"{b1[i:i + 8].hex()} != {b2[i:i + 8].hex()}")
            (d / "ref.wasm").unlink(missing_ok=True)
            (d / "alt.wasm").unlink(missing_ok=True)
    print(f"identical={same} differing={differ} refused={refused}")
    return 1 if differ else 0


if __name__ == "__main__":
    raise SystemExit(main())
