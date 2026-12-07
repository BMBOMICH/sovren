#!/usr/bin/env python3
"""Execute the maintained P5 language corpus in each WebAssembly profile.

Positional inputs: profile, private driver, receipt. Without a private driver,
use the shipped compiler. Engines provide cooperative guest threads; this
gate does not claim native OS threads or native target-kernel certification.
"""
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import uuid

from windows_language import fixtures

ROOT = Path(__file__).resolve().parents[2]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(command):
    try:
        p = subprocess.run(list(map(str, command)), cwd=ROOT,
                           capture_output=True, timeout=20)
        return dict(rc=p.returncode, stdout=p.stdout.decode(errors="replace"),
                    stderr=p.stderr.decode(errors="replace"))
    except subprocess.TimeoutExpired:
        return dict(rc=None, stdout="", stderr="execution timeout")


def main():
    profile = sys.argv[1] if len(sys.argv) > 1 else "wasm32-unknown-unknown"
    compiler = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else ROOT / "compilers/webassembly" / profile / "compiler"
    output = Path(sys.argv[3]).resolve() if len(sys.argv) > 3 else ROOT / "wasm-language.json"
    before = sha(compiler)
    rows = []
    with tempfile.TemporaryDirectory(prefix="sov-wasm-language-") as directory:
        tmp = Path(directory)
        module = ROOT / "library" / ("wasm_gate_" + uuid.uuid4().hex + ".sov")
        try:
            for case in fixtures():
                module_path = tmp / case["sibling"] if case.get("sibling") else module
                module_path.write_text(case["module"])
                source = tmp / "case.sov"
                source.write_text(case["source"].replace("WT7_MODULE", module.stem))
                image = tmp / "case.wasm"
                image.unlink(missing_ok=True)
                build = run([compiler, source, "-o", image])
                execute = None
                if case["reject"]:
                    passed = build["rc"] == 2 and "error:" in build["stderr"] and not image.exists()
                else:
                    passed = build["rc"] == 0 and image.is_file()
                    if passed:
                        if profile == "webassembly-text":
                            raw = tmp / "raw.wasm"
                            convert = run(["wat2wasm", "--enable-all", image, "-o", raw])
                            if convert["rc"]:
                                raise AssertionError(convert)
                        else:
                            raw = image
                        if profile == "component-model":
                            execute = run(["wasmtime", "run", "-O", "memory-reservation=0", raw])
                            trapped = execute["rc"] != 0 and "wasm trap" in execute["stderr"]
                        else:
                            command = ["node", "--no-warnings"]
                            command += [ROOT / "tools/verification/wasm_engine_probe.mjs", raw, tmp / "stdout"]
                            engine = run(command)
                            try:
                                payload = json.loads(engine["stdout"])
                            except (ValueError, TypeError):
                                payload = {}
                            execute = dict(rc=payload.get("rc"), stdout=payload.get("stdout", ""),
                                           stderr=payload.get("stderr", ""), engine=engine, observed=payload)
                            trapped = payload.get("loaded") is True and "RuntimeError" in payload.get("error", "")
                        if case["trap"]:
                            passed = trapped and not execute["stdout"]
                        else:
                            # wasi:cli/run reports success/error, with error mapped
                            # to process status 1 by the command adapter.
                            expected_rc = int(case["rc"] != 0) if profile == "component-model" else case["rc"]
                            passed = execute["rc"] == expected_rc
                            if case["group"] == "semantics":
                                passed = passed and execute["stderr"] == case.get("stderr", "")
                            passed = passed and (execute["stdout"].startswith(case["stdout"]) if case["rc"]
                                                 else execute["stdout"] == case["stdout"])
                rows.append(dict(group=case["group"], name=case["name"], passed=passed,
                                 source_sha256=sha(source), build=build, execute=execute,
                                 expected={key: case[key] for key in ("stdout", "reject", "trap", "rc")}))
                if not passed:
                    print("FAILED", profile, case["group"], case["name"], json.dumps(dict(build=build, execute=execute))[:1500], flush=True)
        finally:
            module.unlink(missing_ok=True)
    groups = {name: dict(passed=sum(row["passed"] for row in rows if row["group"] == name),
                        total=sum(row["group"] == name for row in rows)) for name in sorted({row["group"] for row in rows})}
    report = dict(schema=1, host=platform.platform(), profile=profile,
                  compiler=str(compiler), compiler_sha256=before,
                  runtime_sha256=sha(ROOT / "tools/wasm/sovren-runtime.mjs"),
                  execution="WebAssembly engine with cooperative guest threads",
                  groups=groups, rows=rows, passed=sum(row["passed"] for row in rows),
                  total=len(rows), pass_all=all(row["passed"] for row in rows) and sha(compiler) == before)
    output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(dict(profile=profile, groups=groups, pass_all=report["pass_all"])))
    return 0 if report["pass_all"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
