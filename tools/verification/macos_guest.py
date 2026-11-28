#!/usr/bin/env python3
"""Verify Linux-emitted Mach-O under the macOS kernel on its matching ISA."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import shutil
import tempfile
from native_fleet import invoke, native_image

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--arch", choices=("x86_64", "arm64"), required=True)
    p.add_argument("--artifact", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    digest = hashlib.sha256(a.artifact.read_bytes()).hexdigest()
    expected = a.artifact.with_suffix(".sha256").read_text().strip()
    native = platform.system() == "Darwin" and platform.machine() == a.arch
    container, detail = native_image(a.artifact, "Darwin", a.arch == "arm64")
    report = dict(host=platform.platform(), architecture=platform.machine(), input_sha256=digest,
                  input_matches=digest == expected, native_host=native, container=detail, passed=False)
    if native and container and digest == expected:
        with tempfile.TemporaryDirectory(prefix="sov-macos-") as td:
            binary = Path(td) / "hello"
            shutil.copyfile(a.artifact, binary)
            binary.chmod(0o755)
            sign = invoke(["codesign", "--force", "--sign", "-", binary])
            execute = invoke([binary]) if sign["rc"] == 0 else None
            report.update(sign=sign, execute=execute,
                          signed_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                          passed=bool(execute and (execute["rc"], execute["stdout"], execute["stderr"]) == (0, "42\n", "")))
    a.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report))
    return 0 if report["passed"] else 1

if __name__ == "__main__":
    raise SystemExit(main())
