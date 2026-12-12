#!/usr/bin/env python3
"""Run a gate with SIGTERM unwinding so its finally blocks clean owned scratch."""
import runpy
import signal
import sys
from pathlib import Path

def terminated(signum, frame):
    raise SystemExit(124)

def main():
    if len(sys.argv) < 2:
        raise SystemExit("a Python gate path is required")
    script = Path(sys.argv[1]).resolve()
    sys.argv = [str(script), *sys.argv[2:]]
    sys.path[0] = str(script.parent)
    signal.signal(signal.SIGTERM, terminated)
    runpy.run_path(str(script), run_name="__main__")

if __name__ == "__main__":
    main()
