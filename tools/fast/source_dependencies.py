"""Retain relative compiler-source includes in temporary inspection builds."""
from pathlib import Path
import re
import shutil


def relative_includes(source, text=None):
    source = Path(source).resolve()
    base = source.parent
    pending = [(source, source.read_text() if text is None else text)]
    seen = set()
    while pending:
        parent, content = pending.pop()
        for name in re.findall(r'^include ([^\s]+)\s*$', content, re.M):
            dependency = (parent.parent / name).resolve()
            relative = dependency.relative_to(base)
            if dependency in seen:
                continue
            seen.add(dependency)
            yield relative, dependency
            pending.append((dependency, dependency.read_text()))


def stage_relative_includes(source, destination, text=None):
    for relative, dependency in relative_includes(source, text):
        target = Path(destination) / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(dependency, target)
