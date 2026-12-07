#!/usr/bin/env python3
"""Run maintained module, generic, thread and exception fixtures on the native Windows compiler.

Positional arguments select a private compiler and receipt for prepromotion
qualification. With no arguments, exercise the packaged compiler in CI.
"""
import hashlib
import importlib
import json
import os
from pathlib import Path
import platform
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/fast"))
from native_windows import memory_job, run
from security_desktop import pe


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fixtures():
    import p5_values as values
    groups = [("modules", [row for row in values.CASES
        if row[0].startswith("private-") or row[0] == "exported-function-capability"], values.PRIVATE_MODULE)]
    for name in ("generics", "threads"):
        importlib.import_module("p5_" + name)
        groups.append((name, list(values.CASES), values.PRIVATE_MODULE))
    import native_semantics
    rows = []
    for group, cases, module in groups:
        for name, source, stdout, reject, trap, rc in cases:
            rows.append(dict(group=group, name=name, source=source, stdout=stdout.decode(),
                             reject=reject, trap=trap, rc=rc, module=module))
    for case in native_semantics.CASES:
        rows.append(dict(group="semantics", module="", **case))
    for name, source, reject in (
        ("mod-pub", "mod peer\nmain:\n    print peer.answer()\n", False),
        ("mod-private", "mod peer\nmain:\n    print peer.hidden()\n", True)):
        rows.append(dict(group="modules", name=name, source=source,
            module="hidden:\n    return 7\npub answer:\n    return hidden() + 35\n",
            sibling="peer.sov", stdout="42\n", reject=reject, trap=False, rc=0))
    return rows


def main():
    if os.name != "nt":
        raise SystemExit("Native Windows execution required")
    compiler = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "compilers/windows/compiler.exe"
    output = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else ROOT / "native-windows-language.json"
    os.chdir(ROOT)
    job = memory_job()
    rows = []
    before = sha(compiler)
    identities = {str(path.relative_to(ROOT)): sha(path) for path in [
        Path(__file__), ROOT / "tools/fast/p5_values.py", ROOT / "tools/fast/p5_generics.py",
        ROOT / "tools/fast/p5_threads.py", ROOT / "tools/verification/native_semantics.py",
        ROOT / "compilers/windows/rt.sov"]}
    with tempfile.TemporaryDirectory(prefix="sov-win-language-", dir=output.parent) as directory:
        tmp = Path(directory)
        # A unique module avoids collisions with every existing library name.
        import uuid
        module = ROOT / "library" / ("windows_gate_" + uuid.uuid4().hex + ".sov")
        try:
            for case in fixtures():
                module_path = tmp / case["sibling"] if case.get("sibling") else module
                module_path.write_text(case["module"], encoding="utf-8")
                source = tmp / "case.sov"
                source.write_text(case["source"].replace("WT7_MODULE", module.stem), encoding="utf-8")
                image = tmp / "case.exe"
                image.unlink(missing_ok=True)
                build = run([compiler, source, "-o", image])
                execute = None
                hardening = None
                if case["reject"]:
                    passed = build["rc"] == 2 and "error:" in build["stderr"] and not image.exists()
                else:
                    passed = build["rc"] == 0 and image.is_file()
                    if passed:
                        hardening = pe(image)
                        execute = run([image])
                        if case["trap"]:
                            passed = execute["rc"] in (0xc000001d, 0x80000003) and not execute["stdout"]
                        else:
                            passed = execute["rc"] == case["rc"]
                            if case["group"] == "semantics":
                                passed = passed and execute["stderr"] == case.get("stderr", "")
                            if case["rc"]:
                                passed = passed and execute["stdout"].startswith(case["stdout"])
                            else:
                                passed = passed and execute["stdout"] == case["stdout"]
                row = dict(group=case["group"], name=case["name"], passed=passed,
                           source_sha256=sha(source), build=build, execute=execute, hardening=hardening,
                           expected={key: case[key] for key in ("stdout", "reject", "trap", "rc")})
                rows.append(row)
                if not passed:
                    print("FAILED", case["group"], case["name"], json.dumps(dict(build=build, execute=execute))[:1500], flush=True)
        finally:
            module.unlink(missing_ok=True)
    groups = {name: dict(passed=sum(row["passed"] for row in rows if row["group"] == name),
                        total=sum(row["group"] == name for row in rows))
              for name in sorted({row["group"] for row in rows})}
    report = dict(schema=1, host=platform.platform(), execution="Native Windows kernel",
        compiler=str(compiler), compiler_sha256=before, compiler_drift=sha(compiler) != before,
        fixture_inputs=identities, process_timeout_seconds=15, memory_limit_bytes=1024 ** 3,
        groups=groups, rows=rows, passed=sum(row["passed"] for row in rows), total=len(rows),
        pass_all=all(row["passed"] for row in rows) and sha(compiler) == before)
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(dict(groups=groups, pass_all=report["pass_all"])))
    return 0 if report["pass_all"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
