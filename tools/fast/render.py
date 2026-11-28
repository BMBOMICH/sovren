#!/usr/bin/env python3
"""Forward to the release renderer using the complete cold-suite receipt."""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]

if __name__ == "__main__":
    args = sys.argv[1:]
    if not any(a == "--evidence" or a.startswith("--evidence=") for a in args):
        args = ["--evidence", ROOT / "tools/fast/evidence/final-suite.json", *args]
    sys.exit(subprocess.call([sys.executable, "-B", ROOT / "tools/verification/render.py", *args], cwd=ROOT))
