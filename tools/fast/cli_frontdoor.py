#!/usr/bin/env python3
"""Smoke the single CLI from outside the checkout, including run arguments."""
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]


def main():
    with tempfile.TemporaryDirectory(prefix="sov-frontdoor-") as tmp:
        cwd = Path(tmp)
        (cwd / "probe.sov").write_text("use arg\nmain:\n    unsafe:\n        print arg_count()\n"
                                      "        print arg_at(1)\n        print arg_at(2)\n")
        (cwd / "test_pass.sov").write_text("main:\n    return 0\n")
        (cwd / "test_fail.sov").write_text("main:\n    return 3\n")
        fmt = cwd / "format.sov"
        fmt.write_text("main:\n    print ' -> ;; '   \n\n")

        def run(shim, *args):
            return subprocess.run(["timeout", "-k", "2s", "15s", str(ROOT / shim), *args],
                                  cwd=cwd, capture_output=True,
                                  env=dict(os.environ, SOVREN_NO_UPDATE="1"), timeout=18)

        for shim in ("sov", "bin/sov", "bin/sovren"):
            ran = run(shim, "run", "probe.sov", "--", "has a space", "")
            assert (ran.returncode, ran.stdout, ran.stderr) == (0, b"3\nhas a space\n\n", b""), ran
        assert run("sov", "build", "probe.sov", "-o", "outside").returncode == 0
        assert (cwd / "outside").read_bytes().startswith(b"\x7fELF")
        assert run("sov", "check", "probe.sov").returncode == 0
        assert run("sov", "fmt", "--check", "format.sov").returncode == 1
        assert run("sov", "fmt", "format.sov").returncode == 0
        assert fmt.read_text() == "main:\n    print ' -> ;; '\n"
        assert run("sov", "fmt", "--check", "format.sov").returncode == 0
        assert run("sov", "test", "test_pass.sov").returncode == 0
        assert run("sov", "test", "test_fail.sov").returncode == 1
        assert run("sov", "doctor").returncode == 0
        assert b"updates disabled" in run("sov", "upgrade").stdout
        assert run("sov", "build", "probe.sov", "-j", "2", "-o", "parallel").returncode == 0
        assert (cwd / "outside").read_bytes() == (cwd / "parallel").read_bytes()
        assert run("sov", "build", "probe.sov", "-j", "0").returncode == 2
    print("all CLI names, separated argv, external cwd, fmt/check/test/doctor and opt-out passed")


if __name__ == "__main__":
    main()
