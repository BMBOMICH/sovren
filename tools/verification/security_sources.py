"""Resolve maintained compiler includes before creating inspection compilers."""
from pathlib import Path
import re
from security_common import ROOT

def compiler_source(path, active=()):
    path=Path(path).resolve()
    assert path.is_relative_to(ROOT.resolve())
    assert path not in active, ('include cycle',path)
    text=path.read_text()
    def include(match):
        name=match[1].strip()
        child=(path.parent/name).resolve()
        assert child.is_file(), ('missing compiler include',child)
        return compiler_source(child,(*active,path))
    return re.sub(r'^include ([^\n]+)$',include,text,flags=re.M)
