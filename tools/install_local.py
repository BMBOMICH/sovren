#!/usr/bin/env python3
"""Install the pinned package using the same local installer as sov upgrade."""
from pathlib import Path
import sys
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
from sov_install import main
if __name__ == "__main__":
    raise SystemExit(main())
