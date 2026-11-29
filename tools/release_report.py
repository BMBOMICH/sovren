#!/usr/bin/env python3
"""Render current release documentation from a matching qualification receipt."""
from pathlib import Path
import runpy

if __name__ == "__main__":
    runpy.run_path(str(Path(__file__).resolve().parent / "release/qualification_report.py"), run_name="__main__")
