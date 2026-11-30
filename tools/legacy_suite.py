"""Read the retained suite's task-aligned includes without dropping fixtures."""
from pathlib import Path
import re


def read_suite(root):
    directory = (Path(root) / "library/nonportable").resolve()

    def expand(path, active):
        path = path.resolve()
        if not path.is_relative_to(directory) or path in active:
            raise ValueError("unsafe or cyclic retained-suite include: " + str(path))
        text = []
        for line in path.read_text(encoding="utf-8").splitlines(keepends=True):
            match = re.fullmatch(r"include\s+([^\s#]+)\s*(?:#.*)?\n?", line)
            if match:
                text.append(expand(path.parent / match[1], active | {path}))
            else:
                text.append(line)
        return "".join(text)

    return expand(directory / "suite.sov", set())
