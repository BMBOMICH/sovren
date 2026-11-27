#!/usr/bin/env python3
"""Install into an isolated prefix, execute both names, and check integrity."""
from pathlib import Path
import subprocess
import tempfile
from fixture_source import unsafe_tasks

ROOT = Path(__file__).resolve().parents[2]


def main():
    with tempfile.TemporaryDirectory(prefix="sov-install-test-") as tmp:
        cwd = Path(tmp)
        prefix = cwd / "test prefix"
        installer = ROOT / "install.sh"

        def run(*args):
            return subprocess.run(["timeout", "-k", "2s", "15s", *map(str, args)],
                                  cwd=cwd, capture_output=True, timeout=18)

        cmd = [installer, "--prefix", prefix]
        p = run(*cmd)
        assert p.returncode == 0, p.stderr
        source = cwd / "hello.sov"
        source.write_text(unsafe_tasks("use arg\nmain:\n    print arg_at(1)\n"))
        for name in ("sov", "sovren"):
            alias = prefix / "bin" / name
            assert alias.is_symlink()
            p = run(alias, "run", source, "--", "installed hello")
            assert (p.returncode, p.stdout, p.stderr) == (0, b"installed hello\n", b""), p
        assert run(*cmd).returncode == 0
        entry = (prefix / "bin/sov").resolve()
        entry.write_bytes(entry.read_bytes() + b"\n# changed\n")
        p = run(*cmd)
        assert p.returncode == 2 and b"SHA-256 mismatch: bin/sov.py" in p.stderr, p.stderr
        manual = cwd / "other prefix"
        path = manual / "bin/sov"
        path.parent.mkdir(parents=True)
        path.write_bytes(b"mine")
        p = run(installer, "--prefix", manual)
        assert p.returncode == 2 and path.read_bytes() == b"mine"
    print("isolated package install, both aliases, idempotence and SHA-256 refusal passed")


if __name__ == "__main__":
    main()
