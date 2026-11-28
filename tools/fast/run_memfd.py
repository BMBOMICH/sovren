#!/usr/bin/env python3
"""Check that default run returns the program status and leaves no disk image."""
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
CC = ROOT / "compilers/linux/compiler"


def run(cwd, *args):
    return subprocess.run(["timeout", "-k", "2s", "15s", *map(str, args)],
                          cwd=cwd, capture_output=True, timeout=18)


def main():
    with tempfile.TemporaryDirectory(prefix="sov-run-fd-") as td:
        cwd = Path(td)
        src = cwd / "source.sov"
        src.write_text("main argc argv:\n    print argc\n    return 37\n")
        cmd = [CC, "run", src]
        p = run(cwd, *cmd)
        assert (p.returncode, p.stdout, p.stderr) == (37, b"1\n", b""), p
        assert sorted(cwd.iterdir()) == [src]
        if shutil.which("strace"):
            log = cwd / "trace"
            p = run(cwd, "strace", "-o", log, "-e",
                    "trace=memfd_create,fcntl,execveat,open,openat,rename", *cmd)
            assert (p.returncode, p.stdout, p.stderr) == (37, b"1\n", b""), p
            trace = log.read_text()
            assert 'memfd_create("sovren-run"' in trace
            for seal in ("F_SEAL_WRITE", "F_SEAL_GROW", "F_SEAL_SHRINK", "F_SEAL_SEAL"):
                assert seal in trace, trace
            assert "execveat(" in trace and "AT_EMPTY_PATH) = 0" in trace, trace
            assert ".sovren-run" not in trace and ".sovtmp" not in trace
            assert "O_WRONLY" not in trace and "O_CREAT" not in trace, trace
            print("strace: sealed memfd plus execveat; no file opened for writing")
        image = cwd / "kept"
        p = run(cwd, *cmd, "-o", image)
        assert (p.returncode, p.stdout, p.stderr) == (37, b"1\n", b""), p
        assert image.is_file() and image.read_bytes().startswith(b"\x7fELF")
        assert run(cwd, image).returncode == 37
    print("default in-memory run and explicit persistent image both passed")


if __name__ == "__main__":
    main()
