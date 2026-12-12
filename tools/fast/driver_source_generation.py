#!/usr/bin/env python3
"""Compatibility gate for standalone compiler source and image qualification.

Loader source generation has been retired. Native x64 and full-system ARM64
images reproduce their maintained sources; Windows PE is inspected here and
its native execution remains separately qualified on Windows.
"""
import argparse
import json
from pathlib import Path
from standalone_gate import qualify
from driver_packs import backend

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", type=Path, default=backend())
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.compiler.resolve() != backend().resolve():
        parser.error("this compatibility gate qualifies the installed standalone compiler")
    report = qualify(args.output)
    print(json.dumps(dict(passed=report["passed"], standalone=True, compiler_size_cap=False,
                          sources_generated=False, managed_artifacts_unchanged=True)))
    return 0 if report["passed"] else 1

if __name__ == "__main__":
    raise SystemExit(main())
