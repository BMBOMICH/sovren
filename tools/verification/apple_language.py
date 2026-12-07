#!/usr/bin/env python3
"""Execute maintained language cases with a native macOS compiler.

Positional arguments select the compiler, receipt and optional native source.
The source permits three fresh self-builds before the language checks.
"""
import hashlib
import json
import os
from pathlib import Path
import platform
import sys
import tempfile
import uuid

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/fast"))
from native_fleet import invoke, native_image
from security_desktop import macho
from windows_language import fixtures


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    if platform.system() != "Darwin":
        raise SystemExit("Native macOS execution required")
    arch = platform.machine()
    target = "macos-arm64" if arch == "arm64" else "macos"
    compiler = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "compilers/apple" / target / "compiler.macos"
    output = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else ROOT / "native-apple-language.json"
    source = Path(sys.argv[3]).resolve() if len(sys.argv) > 3 else None
    os.chdir(ROOT)
    before = sha(compiler)
    rows, bootstrap = [], []
    valid, detail = native_image(compiler, "Darwin", arch == "arm64")
    signature = invoke(["codesign", "--verify", "--strict", compiler])
    diagnostics = None
    with tempfile.TemporaryDirectory(prefix="sov-apple-language-", dir=output.parent) as directory:
        tmp = Path(directory)
        if valid and signature["rc"] == 0 and source:
            seed = compiler
            for generation in range(1, 4):
                image = tmp / ("compiler-" + str(generation))
                build = invoke([seed, source, "-o", image, "--unsafe"])
                verify = invoke(["codesign", "--verify", "--strict", image]) if image.is_file() else None
                passed = build["rc"] == 0 and verify is not None and verify["rc"] == 0
                bootstrap.append(dict(generation=generation, build=build, verify=verify,
                    sha256=sha(image) if image.is_file() else None, passed=passed))
                if not passed:
                    diagnostics = invoke(["lldb", "--batch", "-o", "run", "-k", "thread backtrace",
                        "-k", "register read", "-k", "disassemble --pc --count 12", "--",
                        compiler, source, "-o", image, "--unsafe"])
                    break
                image.chmod(0o755)
                seed = image
        module = ROOT / "library" / ("apple_gate_" + uuid.uuid4().hex + ".sov")
        try:
            if valid and signature["rc"] == 0:
                for case in fixtures():
                    module_path = tmp / case["sibling"] if case.get("sibling") else module
                    module_path.write_text(case["module"], encoding="utf-8")
                    src = tmp / "case.sov"
                    src.write_text(case["source"].replace("WT7_MODULE", module.stem), encoding="utf-8")
                    image = tmp / "case"
                    image.unlink(missing_ok=True)
                    build = invoke([compiler, src, "-o", image])
                    execute = hardening = verify = None
                    if case["reject"]:
                        passed = build["rc"] == 2 and "error:" in build["stderr"] and not image.exists()
                    else:
                        passed = build["rc"] == 0 and image.is_file()
                        if passed:
                            hardening = macho(image, arch)
                            verify = invoke(["codesign", "--verify", "--strict", image])
                            image.chmod(0o755)
                            execute = invoke([image])
                            if case["trap"]:
                                passed = execute["rc"] in (-4, -5) and not execute["stdout"]
                            else:
                                passed = execute["rc"] == case["rc"]
                                if case["group"] == "semantics":
                                    passed = passed and execute["stderr"] == case.get("stderr", "")
                                passed = passed and (execute["stdout"].startswith(case["stdout"]) if case["rc"] else execute["stdout"] == case["stdout"])
                            passed = passed and verify["rc"] == 0
                    rows.append(dict(group=case["group"], name=case["name"], passed=passed,
                        source_sha256=sha(src), build=build, execute=execute, verify=verify,
                        hardening=hardening, expected={key: case[key] for key in ("stdout", "reject", "trap", "rc")}))
                    if not passed:
                        print("FAILED", case["group"], case["name"], json.dumps(dict(build=build, execute=execute))[:1800], flush=True)
        finally:
            module.unlink(missing_ok=True)
    groups = {name: dict(passed=sum(row["passed"] for row in rows if row["group"] == name),
        total=sum(row["group"] == name for row in rows)) for name in sorted({row["group"] for row in rows})}
    fixed = not source or len(bootstrap) == 3 and all(row["passed"] for row in bootstrap) and len({before, *(row["sha256"] for row in bootstrap)}) == 1
    report = dict(schema=1, host=platform.platform(), architecture=arch, execution="Native macOS kernel and dyld",
        compiler=str(compiler), compiler_sha256=before, compiler_drift=sha(compiler) != before,
        container=detail, compiler_signature=signature, bootstrap=bootstrap, fixed_point=fixed, diagnostics=diagnostics,
        groups=groups, rows=rows, passed=sum(row["passed"] for row in rows), total=len(rows),
        pass_all=valid and signature["rc"] == 0 and fixed and bool(rows) and all(row["passed"] for row in rows) and sha(compiler) == before)
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(dict(groups=groups, fixed_point=fixed, pass_all=report["pass_all"])))
    return 0 if report["pass_all"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
