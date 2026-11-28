#!/usr/bin/env python3
"""Run the fast verification suite available in this checkout."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GATES = [ROOT / "tools/fast/language_scope_gate.py"]


def main() -> int:
    for gate in GATES:
        result = subprocess.run(
            [sys.executable, "-B", str(gate)],
            cwd=ROOT,
            check=False,
        )
        if result.returncode != 0:
            return result.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
