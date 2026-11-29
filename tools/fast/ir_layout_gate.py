#!/usr/bin/env python3
"""Static gate for the semantic 24-byte IR row contract.

This is intentionally source-only: FIXED_LAYOUT/NOOPT/diagnostic switches are
bootstrap or test constants and never public compiler modes.
"""
from __future__ import annotations
import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT = ROOT / "tools" / "fast" / "native_core.sov"

def check(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    errors: list[str] = []
    if text.count("IR_ROW_BYTES: 24") != 1:
        errors.append("IR_ROW_BYTES must be declared exactly once as 24")
    if text.count("IR_MAX_LIMIT: 2600000") != 1:
        errors.append("IR_MAX_LIMIT must be declared exactly once as 2600000")
    if text.count("IR_MAX: 2600000") != 1:
        errors.append("production IR_MAX ceiling must be 2600000")
    # Every direct row-base access is parameterized. Temporary IPS_ROWS/IPS_TMP
    # records remain 16-byte pairs and are excluded from this check.
    bad_stride = []
    for n, line in enumerate(text.splitlines(), 1):
        if "ir_base" in line and "* 16" in line:
            if "arena + IPS_TMP" not in line:
                bad_stride.append(n)
    if bad_stride:
        errors.append("IR row access still uses * 16 at lines " + ",".join(map(str, bad_stride[:8])))
    if "\np3_ir_row op " in text or "\np3_ivforward " in text:
        errors.append("unversioned 16-byte seed hook symbol is active")
    row_start = text.find("p3_ir_row24 op tw fl def u0 u1 blk:")
    row_end = text.find("\n# A 64-bit immediate", row_start)
    if row_start < 0 or row_end < 0:
        errors.append("p3_ir_row24 block not found")
    else:
        row = text[row_start:row_end]
        if "irr_p: ir_base + ir_n * IR_ROW_BYTES" not in row:
            errors.append("p3_ir_row24 does not use IR_ROW_BYTES")
        if not re.search(r"poke_i64\(irr_p,16,0\)", row):
            errors.append("p3_ir_row24 does not initialize reserved metadata word")
    if text.count("FIXED_LAYOUT: 0") != 1:
        errors.append("FIXED_LAYOUT production default is not source-only 0")
    if "SOVREN_FIXED_LAYOUT" in text or "SOVREN_NOOPT" in text:
        errors.append("environment layout/noopt controls leaked into compiler source")
    return {"schema": 1, "source": str(path), "row_bytes": 24,
            "bad_stride_lines": bad_stride, "passed": not errors, "errors": errors}

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", type=Path, default=DEFAULT)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    report = check(a.source)
    if a.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print("PASS IR layout gate" if report["passed"] else "FAIL IR layout gate")
        for e in report["errors"]:
            print("  " + e)
    return 0 if report["passed"] else 2

if __name__ == "__main__":
    raise SystemExit(main())
