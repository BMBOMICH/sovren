#!/usr/bin/env python3
"""Run the fast, cache-free security verification gates."""
from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CHECKS = [
    ("p1_fatal_signals", [sys.executable, "tests/gates/security_p1_signal_gate.py"], 90),
]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--only", help="comma-separated gate names")
    args = parser.parse_args()
    selected = CHECKS
    if args.only:
        requested = set(args.only.split(","))
        unknown = requested - {name for name, _, _ in CHECKS}
        if unknown:
            parser.error("unknown gate: " + ", ".join(sorted(unknown)))
        selected = [check for check in CHECKS if check[0] in requested]
    if args.list:
        for name, _, timeout in CHECKS:
            print(f"{name}\t{timeout}s")
        return 0
    failed = False
    for name, command, timeout in selected:
        started = time.monotonic()
        result = subprocess.run(command, cwd=ROOT, timeout=timeout)
        elapsed_ms = round((time.monotonic() - started) * 1000)
        if result.returncode:
            failed = True
            print(f"FAIL {name} ({elapsed_ms} ms; exit {result.returncode})", file=sys.stderr)
        else:
            print(f"PASS {name} ({elapsed_ms} ms)")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
