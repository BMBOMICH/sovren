#!/usr/bin/env python3
"""Exercise the pinned Windows package and CLI in fresh native child processes."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "bin"))
import sov_install


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--scratch", required=True, type=Path)
    ap.add_argument("--output", required=True, type=Path)
    args = ap.parse_args()
    if sys.platform != "win32":
        raise SystemExit("This gate requires native Windows Python and child processes")
    rows = []
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", SOVREN_NO_UPDATE="1")

    def run(argv, cwd, expected=0, data=None):
        p = subprocess.run(argv if isinstance(argv, str) else list(map(str, argv)), cwd=cwd, env=env, input=data,
                           capture_output=True, timeout=15)
        if p.returncode != expected:
            raise AssertionError((argv, p.returncode, p.stdout, p.stderr))
        return p

    with tempfile.TemporaryDirectory(prefix="sov8-installed-cli-", dir=args.scratch) as td:
        d = Path(td)
        prefix = d / "package with spaces"
        bindir, count, profile = sov_install.install(prefix, ROOT)
        expected_count, expected_profile = sov_install.validate(ROOT)
        assert profile == expected_profile == "windows-x64"
        assert count == expected_count and count >= 494
        releases = list((prefix / "lib/sovren").iterdir())
        assert len(releases) == 1
        release = releases[0]
        cli = [sys.executable, "-B", release / "bin/sov.py"]
        for name in ("sov", "sovren"):
            alias = bindir / (name + ".cmd")
            # cmd consumes its own quoting grammar, rather than CRT argv.
            p = run('"' + os.environ.get("COMSPEC", "cmd.exe")
                    + '" /d /s /c ""' + str(alias) + '" version"', d)
            assert p.stdout.startswith(b"sov 0.1.0") and not p.stderr
        source = d / "hello.sov"
        source.write_text("main:\n    print 42\n    return 0\n", encoding="utf-8")
        image = d / "hello.exe"
        p = run([*cli, "build", source, "-o", image], d)
        assert not p.stdout and not p.stderr and image.stat().st_size == 2048
        p = run([image], d)
        assert (p.stdout, p.stderr) == (b"42\n", b"")
        rows.append(dict(check="installed hello", bytes=image.stat().st_size,
                         image_sha256=hashlib.sha256(image.read_bytes()).hexdigest()))
        argv_source = d / "args.sov"
        argv_source.write_text("use arg\nmain:\n    unsafe:\n        print arg_count()\n        print arg_at(1)\n        print arg_at(2)\n        print arg_at(3)\n", encoding="utf-8")
        p = run([*cli, "run", argv_source, "--", "alpha beta", "", "Ə🙂"], d)
        assert (p.stdout, p.stderr) == ("4\nalpha beta\n\nƏ🙂\n".encode(), b"")
        run([*cli, "check", argv_source], d)
        run([*cli, "doctor"], d)
        p = run([*cli, "upgrade"], d)
        assert b"updates disabled" in p.stdout
        fmt = d / "format.sov"
        fmt.write_text("main:\n  print 42   \n  return 0\n", encoding="utf-8")
        run([*cli, "fmt", "--check", fmt], d, expected=1)
        run([*cli, "fmt", fmt], d)
        run([*cli, "fmt", "--check", fmt], d)
        assert fmt.read_text() == "main:\n    print 42\n    return 0\n"
        uri = (d / "semantic.sov").as_uri()
        messages = [
            dict(jsonrpc="2.0", id=0, method="initialize", params={}),
            dict(jsonrpc="2.0", method="textDocument/didOpen", params=dict(
                textDocument=dict(uri=uri, version=1, text="main:\n    print missing_task()\n"))),
            dict(jsonrpc="2.0", id=1, method="shutdown"),
            dict(jsonrpc="2.0", method="exit"),
        ]
        framed = b""
        for message in messages:
            body = json.dumps(message).encode()
            framed += b"Content-Length: " + str(len(body)).encode() + b"\r\n\r\n" + body
        p = run([*cli, "lsp"], d, data=framed)
        assert b"missing_task" in p.stdout and b'"severity":1' in p.stdout.replace(b" ", b"")
        assert not list(d.glob(".sov-lsp-*"))
        sov_install.install(prefix, ROOT)
        entry = release / "bin/sov.py"
        entry.write_bytes(entry.read_bytes() + b"\n# integrity probe\n")
        try:
            sov_install.install(prefix, ROOT)
        except ValueError as error:
            assert "SHA-256 mismatch" in str(error)
        else:
            raise AssertionError("changed installed entry accepted")
        rows.append(dict(check="aliases/argv/check/fmt/doctor/LSP/optout/integrity", passed=True))
    result = dict(schema=1, date="2026-11-27", host=sys.platform,
                  deadline_seconds=15,
                  compiler_sha256=hashlib.sha256((ROOT / "compilers/windows/compiler.exe").read_bytes()).hexdigest(),
                  release_manifest_sha256=hashlib.sha256((ROOT / "release-files.json").read_bytes()).hexdigest(),
                  rows=rows, passed=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", newline="\n")
    print("Windows pinned installation and native CLI gates: passed")


if __name__ == "__main__":
    main()
