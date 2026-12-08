"""Execute the JavaScript and Python Goose twins against exact oracle bytes."""
import shutil
import functools
import re
import subprocess
import sys
from common import ROOT, run, sha


@functools.lru_cache(maxsize=None)
def javascript_flags(runtime):
    options = subprocess.run([runtime, "--v8-options"], capture_output=True,
                             text=True, timeout=15)
    if options.returncode:
        raise RuntimeError(f"cannot inspect Node runtime options: {options.stderr}")
    flags = ["--jitless"]
    exposed = re.search(r"(?m)^\s+--(expose[-_]wasm)\s", options.stdout)
    if exposed:
        flags.append("--no-" + exposed[1])
    return flags


def qualify(name, expected, repetitions=1):
    rows = []
    for language, runtime, filename in (
        ("javascript", shutil.which("node") or "node", "goose.js"),
        ("python", sys.executable, "goose.py"),
    ):
        source = ROOT / "tools/fast/twins/goose" / filename
        flags = ["-B"] if language == "python" else javascript_flags(runtime)
        command = [runtime, *flags, source, name]
        samples = [run(command) for _ in range(repetitions)]
        passed = all((sample["rc"], sample["stdout"], sample["stderr"]) ==
                     (0, expected, "") for sample in samples)
        rows.append(dict(language=language, source=source.relative_to(ROOT).as_posix(),
                         source_sha256=sha(source.read_bytes()), command=list(map(str, command)),
                         samples=samples, passed=passed))
    return rows
