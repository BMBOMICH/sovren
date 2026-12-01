#!/usr/bin/env python3
"""Compile and execute the exact large-local populations: 4095, 4096, 131073.

The source is generated in a private directory with one assignment per local;
the last local is 7 and is printed.  A successful run therefore proves the
frame, symbol table and lookup path handled every declared local, not merely
that the file parsed.
"""
from __future__ import annotations
import argparse, json, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CC = ROOT / "compilers/linux/compiler"


def build_source(count: int) -> str:
    lines = ["main:"]
    for i in range(count):
        lines.append(f"    v{i}: {7 if i == count - 1 else 0}")
    lines.append(f"    print v{count - 1}")
    lines.append(f"    return v{count - 1}")
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output", type=Path)
    ap.add_argument("--only", type=int, action="append", default=[])
    a = ap.parse_args()
    counts = a.only or [4095, 4096, 131073]
    rows = []
    with tempfile.TemporaryDirectory(prefix="large-locals-") as td:
        d = Path(td)
        for count in counts:
            source = d / f"locals{count}.sov"
            image = d / f"locals{count}"
            source.write_text(build_source(count))
            started = time.monotonic()
            compile_result = subprocess.run([str(CC), str(source), "-o", str(image)],
                                            capture_output=True, timeout=300)
            compile_ms = round((time.monotonic() - started) * 1000, 3)
            execution = subprocess.run([str(image)], capture_output=True, timeout=30) if image.is_file() else None
            passed = (compile_result.returncode == 0 and image.is_file() and execution is not None
                      and execution.returncode == 7 and execution.stdout == b"7\n" and not execution.stderr)
            rows.append(dict(locals=count, source_bytes=source.stat().st_size,
                              compile_ms=compile_ms, image_bytes=image.stat().st_size if image.is_file() else 0,
                              compile_rc=compile_result.returncode,
                              run_rc=execution.returncode if execution else None,
                              stdout=(execution.stdout.decode() if execution else ""),
                              stderr=(compile_result.stderr.decode(errors="replace")[-400:] if not passed else ""),
                              passed=passed))
            print(f"locals {count}: {'PASS' if passed else 'FAIL'} compile {compile_ms} ms", file=sys.stderr)
    report = dict(schema=1, kind="large-locals", total=len(rows),
                  passed=sum(r["passed"] for r in rows), rows=rows)
    report["pass_all"] = bool(rows) and all(r["passed"] for r in rows)
    if a.output:
        a.output.parent.mkdir(parents=True, exist_ok=True)
        a.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    return 0 if report["pass_all"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
