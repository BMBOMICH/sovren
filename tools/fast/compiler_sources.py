#!/usr/bin/env python3
"""Read maintained compiler source with includes relative to its owning file.

Derived target drivers live in temporary directories, so their implementation
includes must be expanded before relocation. Target ABI transformations remain
in their maintained builders; this resolver never substitutes a Linux backend.
"""
from pathlib import Path
import re
ROOT = Path(__file__).resolve().parents[2]
CORE = ROOT/"tools/fast/native_core.sov"

def read_source(path=CORE, *, _parents=()):
    path = Path(path).resolve()
    if path in _parents:
        raise ValueError("compiler include cycle: " + " -> ".join(map(str, (*_parents, path))))
    text = path.read_text()
    def include(match):
        child = (path.parent / match[1].strip()).resolve()
        if not child.is_relative_to(ROOT.resolve()):
            raise ValueError("compiler include escapes source tree: " + str(child))
        return read_source(child, _parents=(*_parents, path)).rstrip("\n")
    return re.sub(r"(?m)^include ([^\n]+)$", include, text)
