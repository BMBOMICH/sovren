#!/usr/bin/env python3
"""Run the Android ARM64 target through QEMU user mode with fresh evidence."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SAMPLES = 3


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(command: list[str], timeout: int = 180) -> dict:
    started = time.monotonic()
    proc = subprocess.run(
        command,
        cwd=ROOT,
        capture_output=True,
        timeout=timeout,
        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
        text=True,
        errors="replace",
    )
    return {
        "command": command,
        "returncode": proc.returncode,
        "stdout": proc.stdout[-4000:],
        "stderr": proc.stderr[-4000:],
        "seconds": time.monotonic() - started,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    compiler = ROOT / "compilers/android/compiler"
    compiler_source = ROOT / "compilers/android/compiler.sov"
    source = ROOT / "tools/verification/fixtures/ci-hello.sov"
    qemu = shutil.which("qemu-aarch64")
    taskset = shutil.which("taskset")
    if platform.system() != "Linux" or platform.machine().lower() not in {"x86_64", "amd64"}:
        raise SystemExit("Android QEMU lane requires the ubuntu-24.04 x86-64 host")
    if not qemu or not taskset:
        raise SystemExit("Android QEMU lane requires qemu-aarch64 and taskset")

    result = {
        "schema": 1,
        "kind": "android-arm64-qemu-user",
        "host": {
            "platform": platform.platform(),
            "machine": platform.machine(),
            "processor": platform.processor(),
        },
        "compiler": str(compiler.relative_to(ROOT)),
        "compiler_sha256": sha(compiler),
        "compiler_source": str(compiler_source.relative_to(ROOT)),
        "compiler_source_sha256": sha(compiler_source),
        "source": str(source.relative_to(ROOT)),
        "source_sha256": sha(source),
        "cpu_pin": "taskset -c 0",
        "sample_count": SAMPLES,
        "build_median_seconds": None,
        "execution_median_seconds": None,
        "build_samples": [],
        "execution": [],
        "passed": False,
        "artifact_path": str(args.output.resolve()),
    }

    with tempfile.TemporaryDirectory(prefix="sovren-android-qemu-") as temp:
        for sample in range(1, SAMPLES + 1):
            image = Path(temp) / f"hello-{sample}"
            command = [
                taskset,
                "-c",
                "0",
                sys.executable,
                "-B",
                str(ROOT / "bin/sov"),
                "build",
                "--target",
                "android-arm64",
                str(source),
                "-o",
                str(image),
            ]
            built = run(command)
            built["sample"] = sample
            built["image_sha256"] = sha(image) if image.is_file() else None
            result["build_samples"].append(built)
            if built["returncode"] != 0 or not image.is_file():
                break
            executed = run([taskset, "-c", "0", qemu, "-L", "/usr/aarch64-linux-gnu", str(image)])
            executed["sample"] = sample
            executed["image_sha256"] = built["image_sha256"]
            result["execution"].append(executed)

    if result["build_samples"]:
        result["build_median_seconds"] = statistics.median(
            sample["seconds"] for sample in result["build_samples"]
        )
    if result["execution"]:
        result["execution_median_seconds"] = statistics.median(
            sample["seconds"] for sample in result["execution"]
        )
    expected = "42\n"
    result["passed"] = (
        len(result["build_samples"]) == SAMPLES
        and len(result["execution"]) == SAMPLES
        and all(sample["returncode"] == 0 for sample in result["build_samples"])
        and all(
            sample["returncode"] == 0 and sample["stdout"] == expected and not sample["stderr"]
            for sample in result["execution"]
        )
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"passed": result["passed"], "samples": len(result["build_samples"])}))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
