#!/usr/bin/env python3
"""Verify the current repair and full-language evidence."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from language_gate import verify
import json
if __name__=='__main__':print(json.dumps(verify(),indent=2))
