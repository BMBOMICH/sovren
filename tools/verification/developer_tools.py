#!/usr/bin/env python3
"""Exercise the installed CLI and real stdio LSP on the executing native host."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
from unittest.mock import patch

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
CLI = [sys.executable, "-B", str(ROOT / "bin/sov.py")]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def pins():
    names = ["bin/sov.py", "bin/sov_tooling.py", "bin/sov_debug.py", "bin/sov_install.py",
             "compilers/drivers/index.json", "release-files.json", "library/registry.json",
             "library/stdlib.lock", "tools/verification/developer_tools.py"]
    if os.name == "nt":
        names += ["compilers/windows/compiler.exe", "compilers/drivers/sovren-backend-win-x64.pack"]
    elif platform.machine().lower() in ("arm64", "aarch64"):
        names += ["compilers/linux/arm64/compiler.arm64", "compilers/drivers/sovren-backend-arm64.pack"]
    else:
        names += ["compilers/linux/compiler", "compilers/drivers/sovren-backend-linux-x64.pack"]
    return {name: sha((ROOT / name).read_bytes()) for name in names}


def frames(messages):
    out = b""
    for message in messages:
        body = json.dumps(dict(jsonrpc="2.0", **message), ensure_ascii=False).encode()
        out += b"Content-Length: " + str(len(body)).encode() + b"\r\n\r\n" + body
    return out


def replies(raw):
    out = []
    while raw:
        header, separator, body = raw.partition(b"\r\n\r\n")
        if not separator:
            raise ValueError("invalid LSP output frame")
        size = int(header.split(b":", 1)[1])
        out.append(json.loads(body[:size]))
        raw = body[size:]
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    before, rows = pins(), []

    def run(name, arguments, code=0, stdout=None, data=None, predicate=None):
        command = [*CLI, *map(str, arguments)]
        try:
            result = subprocess.run(command, input=data, capture_output=True, timeout=30,
                                    cwd=ROOT, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
            passed = result.returncode == code and (stdout is None or result.stdout == stdout)
            if predicate:
                passed = passed and predicate(result)
            row = dict(name=name, command=command, exit=result.returncode, timeout=False,
                       stdout=result.stdout.decode("utf-8", "replace"), stderr=result.stderr.decode("utf-8", "replace"),
                       stdout_sha256=sha(result.stdout), stderr_sha256=sha(result.stderr), expected_exit=code,
                       expected_stdout_sha256=sha(stdout) if stdout is not None else None, passed=bool(passed))
        except (OSError, subprocess.TimeoutExpired) as error:
            result = None
            row = dict(name=name, command=command, passed=False, error=str(error), timeout=isinstance(error, subprocess.TimeoutExpired))
        rows.append(row)
        if not row["passed"]:
            print("FAIL " + name + ": " + json.dumps(row), flush=True)
        return result

    for command in ("--help", "--version", "version", "targets", "doctor"):
        run(command, [command])
    for command in ("version", "targets", "doctor", "lsp", "--help", "--version"):
        run(command + "-unknown-flag", [command, "--unknown"], code=2)
    for arguments in (["build", "--target"], ["run", "--target"], ["check", "--target"],
                      ["build", "-o"], ["build", "-j"], ["build", "--release"],
                      ["fmt", "--unknown"], ["test", "--target"], ["repl", "--target"], ["unknown"]):
        run("refuse-" + "-".join(arguments), arguments, code=2)
    run("explicit-no-update", ["upgrade", "--url", "http://invalid.example", "--sha256", "0" * 64], code=2)
    with patch.dict(os.environ, {"SOVREN_NO_UPDATE": "1"}):
        run("no-update-before-IO", ["upgrade", "--url", "bad"], stdout=b"sovren: updates disabled by SOVREN_NO_UPDATE=1\n" if os.name != "nt" else None,
            predicate=lambda r: b"updates disabled" in r.stdout)

    sys.path.insert(0, str(ROOT / "bin"))
    spec = importlib.util.spec_from_file_location("sov_cli_probe", ROOT / "bin/sov.py")
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    for system, machine, expected in (("linux", "x86_64", "linux-x64"), ("linux", "aarch64", "linux-arm64"),
                                       ("win32", "AMD64", "windows-x64"), ("win32", "ARM64", "windows-arm64"),
                                       ("darwin", "arm64", "macos-arm64"), ("darwin", "x86_64", "macos-x64")):
        with patch.object(sys, "platform", system), patch.object(platform, "machine", return_value=machine):
            rows.append(dict(name="host-routing-" + expected, passed=cli._host() == expected,
                             scope="routing unit control; not native execution"))
    with tempfile.TemporaryDirectory(prefix="sov-developer-tools-") as td:
        directory = Path(td)
        source, image = directory / "hello.sov", directory / ("hello.exe" if os.name == "nt" else "hello")
        source.write_text("main:\n    print 42\n    return 0\n", encoding="utf-8")
        output42 = b"42\n"
        run("run-auto-host", ["run", source], stdout=output42)
        run("build-auto-host", ["build", source, "-o", image], predicate=lambda r: image.is_file())
        if image.is_file():
            executed = subprocess.run([str(image)], capture_output=True, timeout=15)
            rows.append(dict(name="built-image-execution", passed=(executed.returncode, executed.stdout) == (0, output42),
                             image_sha256=sha(image.read_bytes()), stdout_sha256=sha(executed.stdout), exit=executed.returncode))
        run("build-explicit-host", ["build", source, "--target", cli._host(), "-o", image])
        run("unknown-target", ["build", source, "--target", "absent-target", "-o", image], code=1,
            predicate=lambda r: b"unknown target" in r.stderr)
        run("empty-target-refusal", ["build", source, "--target", "", "-o", image], code=1,
            predicate=lambda r: b"must not be empty" in r.stderr)
        run("check", ["check", source])
        testdir = directory / "tests"
        testdir.mkdir()
        (testdir / "hello_test.sov").write_bytes(source.read_bytes())
        run("test", ["test", testdir, "--json", directory / "tests.json"])
        messy = b"main:\n  print 40+2  \n  return 0\n"
        source.write_bytes(messy)
        run("fmt-check-dirty", ["fmt", source, "--check"], code=1)
        run("fmt", ["fmt", source])
        first = source.read_bytes()
        run("fmt-idempotent", ["fmt", source, "--check"])
        run("formatted-round-trip", ["run", source], stdout=output42)
        rows.append(dict(name="canonical-format", passed=first == b"main:\n    print 40 + 2\n    return 0\n",
                         observed_sha256=sha(first)))
        for index, text in enumerate(("main:\n    if 1 -> print 3\n", "main:\n    print 1 ;; print 2\n",
                                      "main:\n    emit:\n        print 1\n", "main:\n    x = 1\n    print x\n",
                                      "main:\n    <42>:\n        print 1\n")):
            source.write_text(text, encoding="utf-8")
            run("fmt-removed-form-" + str(index), ["fmt", source], code=2,
                predicate=lambda r, text=text: source.read_text(encoding="utf-8") == text)
            run("parser-removed-form-" + str(index), ["check", source], code=2)
        run("repl-expressions", ["repl"], data=b"1 + 2\n4 + 5\n:quit\n",
            predicate=lambda r: r.stdout.replace(b"\r\n", b"\n") == b"3\n9\n")
        run("repl-error-recovery", ["repl"], code=1, data=b"missing_symbol()\n6 + 7\n:quit\n",
            predicate=lambda r: r.stdout.replace(b"\r\n", b"\n") == b"13\n" and bool(r.stderr))
        with patch.object(cli, "ROOT", directory):
            try:
                cli._compiler(cli._host())
                missing = False
            except SystemExit as error:
                missing = "missing" in str(error)
            rows.append(dict(name="missing-host-compiler-refusal", passed=missing))
        other, opened = directory / "other.sov", directory / "open.sov"
        other.write_text("answer:\n    return 42\n", encoding="utf-8")
        text = "first value:\n    print '😀'  \n    local: value\n    local: local + 1\n    return local\nsecond local:\n    return local\n"
        opened.write_text(text, encoding="utf-8")
        uri = opened.as_uri()
        request = {"textDocument": {"uri": uri}, "position": {"line": 4, "character": 13}}
        messages = [
            {"id": 1, "method": "workspace/symbol", "params": {"query": "answer"}},
            {"id": 2, "method": "initialize", "params": {"rootUri": directory.as_uri()}},
            {"id": 3, "method": "initialize"},
            {"method": "initialized"},
            {"method": "textDocument/didOpen", "params": {"textDocument": dict(uri=uri, version=1, text=text)}},
            {"method": "textDocument/didChange", "params": {"textDocument": dict(uri=uri, version=2), "contentChanges": [
                {"range": {"start": {"line": 1, "character": 11}, "end": {"line": 1, "character": 13}}, "rangeLength": 2, "text": "λ"}]}},
            {"id": 4, "method": "textDocument/definition", "params": request},
            {"id": 5, "method": "textDocument/rename", "params": dict(request, newName="renamed")},
            {"id": 6, "method": "textDocument/rename", "params": dict(request, newName="value")},
            {"id": 7, "method": "workspace/symbol", "params": {"query": "answer"}},
            {"id": 8, "method": "textDocument/definition", "params": {"textDocument": {"uri": other.as_uri()}, "position": {"line": 0, "character": 2}}},
            {"id": 9, "method": "textDocument/formatting", "params": {"textDocument": {"uri": uri}}},
            {"id": 10, "method": "shutdown"},
            {"id": 11, "method": "workspace/symbol", "params": {}}, {"method": "exit"}]
        result = run("lsp-protocol-session", ["lsp"], data=frames(messages))
        if result and result.returncode == 0:
            try:
                decoded = replies(result.stdout)
                byid = {m["id"]: m for m in decoded if "id" in m}
                assertions = {
                    "pre-initialize-refusal": byid[1]["error"]["code"] == -32002,
                    "duplicate-initialize-refusal": byid[3]["error"]["code"] == -32600,
                    "utf16-negotiated": byid[2]["result"]["capabilities"]["positionEncoding"] == "utf-16",
                    "local-definition-first-assignment": byid[4]["result"]["range"]["start"]["line"] == 2,
                    "local-rename-scope": all(e["range"]["start"]["line"] < 5 for e in byid[5]["result"]["changes"][uri]),
                    "rename-collision-refusal": byid[6]["error"]["code"] == -32602,
                    "unopened-index": any(m["name"] == "answer" for m in byid[7]["result"]),
                    "unopened-definition": byid[8]["result"]["uri"] == other.as_uri(),
                    "post-shutdown-refusal": byid[11]["error"]["code"] == -32600,
                    "diagnostics-present": any(m.get("method") == "textDocument/publishDiagnostics" for m in decoded),
                    "utf16-change-applied": bool(byid[9]["result"]) and "λ" in byid[9]["result"][0]["newText"]
                    and "😀" not in byid[9]["result"][0]["newText"],
                }
                rows.extend(dict(name="lsp-" + name, passed=bool(passed)) for name, passed in assertions.items())
            except (KeyError, TypeError, ValueError) as error:
                rows.append(dict(name="lsp-result-contract", passed=False, error=str(error)))
        run("lsp-exit-without-shutdown", ["lsp"], code=1, data=frames([{"method": "exit"}]))
        recovery = run("lsp-parse-error-recovery", ["lsp"], data=b"Content-Length: 1\r\n\r\n{" + frames([
            {"id": 1, "method": "initialize"}, {"id": 2, "method": "shutdown"}, {"method": "exit"}]))
        if recovery:
            messages = replies(recovery.stdout)
            rows.append(dict(name="lsp-parse-error-response", passed=messages[0].get("error", {}).get("code") == -32700
                             and any(m.get("id") == 2 and "result" in m for m in messages)))
        rows.append(dict(name="lsp-overlays-removed", passed=not list(directory.glob(".sov-lsp-*"))))
        # Exercise rollback against the actual pinned package, not a toy
        # archive. Force failure only at the second alias commit operation.
        import sov_install
        prefix = directory / "transaction-prefix"
        bindir, count, profile = sov_install.install(prefix, root=ROOT)
        aliases = [bindir / (name + (".cmd" if os.name == "nt" else "")) for name in ("sovren", "sov")]
        snapshot = lambda: [(os.readlink(p) if p.is_symlink() else p.read_bytes()) for p in aliases]
        original_aliases = snapshot()
        replace = Path.replace
        injected = []
        def fail_second(path, target):
            if Path(target) == aliases[1] and path.name == aliases[1].name and not injected:
                injected.append(True)
                raise OSError("injected second alias replacement failure")
            return replace(path, target)
        try:
            with patch.object(Path, "replace", fail_second):
                sov_install.install(prefix, root=ROOT)
            refused = False
        except OSError:
            refused = True
        rows.append(dict(name="installed-alias-transaction-rollback", passed=bool(injected) and refused and snapshot() == original_aliases,
                         profile=profile, pinned_source_count=count))
        # An unrelated executable must survive installer refusal unchanged.
        aliases[1].unlink()
        aliases[1].write_bytes(b"unrelated user launcher\n")
        first_alias = snapshot()[0]
        try:
            sov_install.install(prefix, root=ROOT)
            refused = False
        except ValueError:
            refused = True
        rows.append(dict(name="unmanaged-alias-refusal-atomic", passed=refused and snapshot() == [first_alias, b"unrelated user launcher\n"]))
    after = pins()
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT).decode().strip()
    dirty = subprocess.check_output(["git", "status", "--porcelain=v1"], cwd=ROOT).decode()
    receipt = dict(schema=1, kind="developer-tools-native", commit=commit, dirty_state=dirty,
                   host=platform.platform(), machine=platform.machine(), processor=platform.processor(),
                   python=sys.version, input_sha256=before, input_drift=before != after,
                   timeout_seconds=30, rows=rows, pass_all=before == after and all(r["passed"] for r in rows),
                   scope="native host CLI and stdio protocol; mocked host routing is labeled separately; no performance claim",
                   cache_conditions="fresh child processes; PYTHONDONTWRITEBYTECODE=1; no persisted build/result cache")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    print(f"{sum(r['passed'] for r in rows)}/{len(rows)} developer-tool controls")
    return 0 if receipt["pass_all"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
