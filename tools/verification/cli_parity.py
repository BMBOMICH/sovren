#!/usr/bin/env python3
"""Run one CLI behavior matrix against a fresh installation on either host."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "bin"))
import sov_install


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    rows = []
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", SOVREN_NO_UPDATE="1")
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    dirty = bool(subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT))
    with tempfile.TemporaryDirectory(prefix="sovren-cli-parity-") as td:
        scratch = Path(td)
        bindir, count, profile = sov_install.install(scratch / "install with spaces", ROOT)
        releases = list((scratch / "install with spaces/lib/sovren").iterdir())
        assert len(releases) == 1
        cli = [sys.executable, "-B", releases[0] / "bin/sov.py"]

        def run(command, expected=0, data=None, cwd=scratch):
            result = subprocess.run(list(map(str, command)), cwd=cwd, env=env,
                                    input=data, capture_output=True, timeout=30)
            assert result.returncode == expected, (command, result.returncode, result.stdout, result.stderr)
            return result.stdout.replace(b"\r\n", b"\n"), result.stderr.replace(b"\r\n", b"\n")

        def check(name, command, expected=0, stdout=None, stderr_contains=None, data=None, cwd=scratch):
            out, err = run(command, expected, data, cwd)
            if stdout is not None:
                assert out == stdout, (name, out, stdout)
            if stderr_contains is not None:
                assert stderr_contains in err, (name, err)
            rows.append(dict(name=name, passed=True, exit=expected,
                             stdout_sha256=hashlib.sha256(out).hexdigest(),
                             stderr_sha256=hashlib.sha256(err).hexdigest()))
            return out, err

        def write(name, text):
            path = scratch / name
            path.write_text(text, encoding="utf-8", newline="\n")
            return path

        version = b"sov 0.1.0 (Sovren single-mode compiler)\n"
        for command in ("version", "--version"):
            check(command, [*cli, command], stdout=version)
        check("help", [*cli, "help"], stdout=b"usage: sovren <new|init|build|run|check|test|fmt|doctor|lsp|upgrade|targets|version> ...\n")
        out, _ = check("targets", [*cli, "targets"])
        assert b"linux-x64" in out and b"windows-x64" in out
        source = write("hello.sov", "main:\n    print 42\n    return 0\n")
        image = scratch / ("hello.exe" if os.name == "nt" else "hello")
        check("build", [*cli, "build", source, "-o", image], stdout=b"")
        check("execute", [image], stdout=b"42\n")
        check("run", [*cli, "run", source], stdout=b"42\n")
        check("check", [*cli, "check", source], stdout=b"")
        source_args = write("args.sov", "use arg\nmain:\n    unsafe:\n        print arg_count()\n        print arg_at(1)\n        print arg_at(2)\n        print arg_at(3)\n")
        check("argv-spaces-empty-unicode", [*cli, "run", source_args, "--", "alpha beta", "", "Ə🙂"], stdout="4\nalpha beta\n\nƏ🙂\n".encode())
        exit_source = write("exit.sov", "main:\n    return 7\n")
        check("run-exit-propagation", [*cli, "run", exit_source], expected=7, stdout=b"")
        invalid = write("invalid.sov", "main:\n    print missing_task()\n")
        check("semantic-refusal", [*cli, "check", invalid], expected=2, stderr_contains=b"missing_task")
        unsafe = write("raw.sov", "main:\n    print peek_byte(0, 0)\n")
        check("lexical-unsafe-refusal", [*cli, "check", unsafe], expected=2, stderr_contains=b"unsafe")
        fmt = write("format.sov", "main:\n  print 42   \n  return 0\n")
        check("fmt-check-dirty", [*cli, "fmt", "--check", fmt], expected=1)
        check("fmt-write", [*cli, "fmt", fmt])
        assert fmt.read_text() == source.read_text()
        check("fmt-check-clean", [*cli, "fmt", "--check", fmt])
        check("fmt-stdin", [*cli, "fmt", "-"], data=b"main:\n  return 0\n", stdout=b"main:\n    return 0\n")
        fmt.write_text("main:\n\treturn 0\n", encoding="utf-8", newline="\n")
        check("fmt-refuses-tabs", [*cli, "fmt", fmt], expected=2)
        assert fmt.read_text() == "main:\n\treturn 0\n"
        project = scratch / "new project"
        check("new", [*cli, "new", project])
        check("project-build", [*cli, "build", "-o", image], cwd=project)
        out, _ = check("project-run", [*cli, "run"], cwd=project)
        assert b"Hello" in out
        check("new-refuses-overwrite", [*cli, "new", project], expected=2)
        empty = scratch / "init project"
        empty.mkdir()
        check("init", [*cli, "init", empty])
        check("init-project-check", [*cli, "check"], cwd=empty)
        suite = scratch / "suite"
        suite.mkdir()
        positive = suite / "test_ok.sov"
        positive.write_text(source.read_text(), encoding="utf-8", newline="\n")
        positive.with_suffix(".test.json").write_text(json.dumps({"schema": 1, "assertions": [{"stream": "stdout", "equals": "42\n"}]}))
        negative = suite / "reject_test.sov"
        negative.write_text(invalid.read_text(), encoding="utf-8", newline="\n")
        negative.with_suffix(".test.json").write_text(json.dumps({"compile_exit": 2, "assertions": [{"phase": "compile", "stream": "stderr", "contains": "error:"}]}))
        result = scratch / "tests.json"
        check("test-positive-and-refusal", [*cli, "test", suite, "--json", result])
        report = json.loads(result.read_text())
        assert report["passed"] and report["total"] == 2
        check("unknown-command", [*cli, "not-a-command"], expected=2, stderr_contains=b"unknown command")
        check("upgrade-optout", [*cli, "upgrade"], stdout=b"sovren: updates disabled by SOVREN_NO_UPDATE=1\n")
        uri = (scratch / "semantic.sov").as_uri()
        messages = [
            dict(jsonrpc="2.0", id=0, method="initialize", params={}),
            dict(jsonrpc="2.0", method="textDocument/didOpen", params=dict(textDocument=dict(uri=uri, version=1, text=invalid.read_text()))),
            dict(jsonrpc="2.0", id=1, method="shutdown"),
            dict(jsonrpc="2.0", method="exit"),
        ]
        framed = b""
        for message in messages:
            body = json.dumps(message).encode()
            framed += b"Content-Length: " + str(len(body)).encode() + b"\r\n\r\n" + body
        out, err = check("lsp-diagnostics-and-shutdown", [*cli, "lsp"], data=framed)
        assert b"missing_task" in out and b'"severity":1' in out.replace(b" ", b"") and not err
        assert not list(scratch.glob(".sov-lsp-*"))
        out, _ = check("doctor", [*cli, "doctor"])
        assert ("sovren host: " + profile).encode() in out
        for name in ("sov", "sovren"):
            alias = bindir / (name + (".cmd" if os.name == "nt" else ""))
            command = [os.environ.get("COMSPEC", "cmd.exe"), "/d", "/c", alias] if os.name == "nt" else [alias]
            check(name + "-alias-version", [*command, "version"], stdout=version)
            check(name + "-alias-run", [*command, "run", source], stdout=b"42\n")
    result = dict(schema=1, kind="installed-cli-parity", source_head=head, source_dirty=dirty,
                  host=platform.platform(), profile=profile, library_sources=count,
                  matrix=[row["name"] for row in rows], rows=rows,
                  passed=all(row["passed"] for row in rows),
                  release_manifest_sha256=hashlib.sha256((ROOT / "release-files.json").read_bytes()).hexdigest())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(dict(passed=result["passed"], profile=profile, rows=len(rows))))


if __name__ == "__main__":
    main()
