#!/usr/bin/env python3
"""Authoritative production-mode policy.

The compiler has one production mode.  This module is shared by CI and the
receipt tools so a flag accepted by a harness cannot silently become a second
compiler mode.  Internal controls (the source-level NOOPT/FIXED_LAYOUT values)
are deliberately not part of this public CLI.
"""
from __future__ import annotations
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

FORBIDDEN = {
    "-O0", "-O1", "-O2", "-O3", "-Os", "-Oz",
    "--release", "--tiny", "--debug", "--fast", "--optimize",
    "--noopt", "--fixed-layout", "--dynamic-layout",
}
# Options which do not select an optimisation/layout profile.
ALLOWED = {
    "--unsafe", "--no-simd", "--allow-fs", "--allow-net",
    "--debug-symbols", "--no-warnings", "--warnings-as-errors",
    "--driver-core", "--help", "--version", "-o", "-j", "--",
}


def validate(argv: list[str], *, internal: bool = False) -> list[str]:
    """Return policy errors for a compiler argv (excluding executable)."""
    errors: list[str] = []
    for i, arg in enumerate(argv):
        if arg in FORBIDDEN:
            errors.append(f"{arg}: production mode is automatic; flag is not public")
            continue
        if arg.startswith("-") and arg not in ALLOWED:
            # -j and -o consume one value; values are not options here.
            if i and argv[i - 1] in {"-j", "-o"}:
                continue
            errors.append(f"{arg}: unknown option")
    # A public invocation cannot select internal layout or noopt through env.
    if not internal and (os.environ.get("SOVREN_FIXED_LAYOUT") or
                         os.environ.get("SOVREN_NOOPT")):
        errors.append("internal layout/noopt environment controls are not public")
    return errors


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--internal", action="store_true")
    ap.add_argument("--", dest="dashdash", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("command", nargs=argparse.REMAINDER)
    a = ap.parse_args()
    argv = list(a.command)
    if argv and argv[0] == "--":
        argv = argv[1:]
    errors = validate(argv, internal=a.internal)
    report = {"schema": 1, "one_production_mode": True,
              "forbidden": sorted(FORBIDDEN), "argv": argv,
              "errors": errors, "passed": not errors}
    if a.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print("PASS one production mode" if not errors else "FAIL one production mode")
        for e in errors:
            print("  " + e)
    return 0 if not errors else 2


if __name__ == "__main__":
    raise SystemExit(main())
