"""Execute the JavaScript and Python Goose twins against exact oracle bytes."""
import shutil
import sys
from common import ROOT, run, sha


def qualify(name, expected, repetitions=1):
    rows = []
    for language, runtime, filename in (
        ("javascript", shutil.which("node") or "node", "goose.js"),
        ("python", sys.executable, "goose.py"),
    ):
        source = ROOT / "tools/fast/twins/goose" / filename
        flags = ["-B"] if language == "python" else ["--jitless"]
        command = [runtime, *flags, source, name]
        samples = [run(command) for _ in range(repetitions)]
        passed = all((sample["rc"], sample["stdout"], sample["stderr"]) ==
                     (0, expected, "") for sample in samples)
        rows.append(dict(language=language, source=source.relative_to(ROOT).as_posix(),
                         source_sha256=sha(source.read_bytes()), command=list(map(str, command)),
                         samples=samples, passed=passed))
    return rows
