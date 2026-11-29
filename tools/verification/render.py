#!/usr/bin/env python3
"""Capture a frozen sweep in the shared qualification-document pipeline."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/release"))
from qualification_report import DEFAULT, capture, render


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument("--windows-evidence", type=Path)
    parser.add_argument("--receipt", type=Path, default=DEFAULT)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--allow-partial", action="store_true")
    args = parser.parse_args()
    destination = args.receipt.resolve()
    if not destination.is_relative_to(ROOT):
        parser.error("receipt must be inside the repository")
    source = json.loads(args.evidence.read_bytes())
    if source.get("complete_sweep") is not True and not args.allow_partial:
        parser.error("final documents require a complete sweep; --allow-partial records a candidate only")
    if args.check:
        receipt = json.loads(destination.read_bytes())
        recorded = receipt.get("gates", {}).get("full-sweep", {})
        from qualification_report import sha
        if recorded.get("sha256") != sha(args.evidence.read_bytes()):
            parser.error("supplied sweep differs from the captured qualification receipt")
        if args.windows_evidence and receipt.get("gates", {}).get("native-windows", {}).get("sha256") != sha(args.windows_evidence.read_bytes()):
            parser.error("supplied Windows evidence differs from the captured qualification receipt")
    else:
        evidence = ["full-sweep=" + str(args.evidence)]
        if args.windows_evidence:
            evidence.append("native-windows=" + str(args.windows_evidence))
        receipt = capture(evidence, destination)
    render(receipt, destination, args.check)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError) as error:
        raise SystemExit("verification report: " + str(error))
