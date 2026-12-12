#!/usr/bin/env python3
"""Build and execute the WASI target with Node, retaining reproducible evidence."""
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
SOURCE_TEXT = "main:\n    print 42\n    return 0\n"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(command: list[str], timeout: int = 180) -> dict:
    started = time.monotonic()
    proc = subprocess.run(
        command,
        cwd=ROOT,
        capture_output=True,
        timeout=timeout,
        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", NODE_NO_WARNINGS="1"),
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
    if platform.system() != "Linux" or platform.machine().lower() not in {"x86_64", "amd64"}:
        raise SystemExit("Node WASI lane requires the ubuntu-24.04 x86-64 host")

    node = shutil.which("node")
    taskset = shutil.which("taskset")
    compiler = ROOT / "compilers/webassembly/webassembly-system-interface/compiler"
    runner = ROOT / "tools/verification/run_wasm_node.cjs"
    if not node or not taskset:
        raise SystemExit("Node WASI lane requires node and taskset")

    result = {
        "schema": 1,
        "kind": "wasm-wasi-node-execution",
        "host": {
            "platform": platform.platform(),
            "machine": platform.machine(),
            "processor": platform.processor(),
        },
        "compiler": str(compiler.relative_to(ROOT)),
        "compiler_sha256": sha(compiler),
        "compiler_source_status": "target compiler is shipped without its generated .sov source",
        "source_text": SOURCE_TEXT,
        "source_sha256": hashlib.sha256(SOURCE_TEXT.encode("utf-8")).hexdigest(),
        "node_version": subprocess.run(
            [node, "--version"], cwd=ROOT, check=True, capture_output=True,
            text=True, env=dict(os.environ, NODE_NO_WARNINGS="1"),
        ).stdout.strip(),
        "node_binary_sha256": sha(Path(node).resolve()),
        "cpu_pin": "taskset -c 0",
        "sample_count": SAMPLES,
        "build_median_seconds": None,
        "runtime_median_seconds": None,
        "build_samples": [],
        "runtime_validation": [],
        "passed": False,
        "artifact_path": str(args.output.resolve()),
    }

    with tempfile.TemporaryDirectory(prefix="sovren-wasm-node-") as temp:
        directory = Path(temp)
        source = directory / "hello.sov"
        source.write_text(SOURCE_TEXT, encoding="utf-8")
        for sample in range(1, SAMPLES + 1):
            image = directory / f"hello-{sample}.wasm"
            command = [
                taskset,
                "-c",
                "0",
                sys.executable,
                "-B",
                str(ROOT / "bin/sov"),
                "build",
                "--target",
                "wasm32",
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
            validation = run([taskset, "-c", "0", node, str(runner), str(image)])
            validation["sample"] = sample
            validation["image_sha256"] = built["image_sha256"]
            try:
                validation["runtime_result"] = json.loads(validation["stdout"])
            except json.JSONDecodeError:
                validation["runtime_result"] = None
            result["runtime_validation"].append(validation)

    if result["build_samples"]:
        result["build_median_seconds"] = statistics.median(
            sample["seconds"] for sample in result["build_samples"]
        )
    if result["runtime_validation"]:
        result["runtime_median_seconds"] = statistics.median(
            sample["seconds"] for sample in result["runtime_validation"]
        )
    result["passed"] = (
        len(result["build_samples"]) == SAMPLES
        and len(result["runtime_validation"]) == SAMPLES
        and all(sample["returncode"] == 0 for sample in result["build_samples"])
        and all(
            sample["returncode"] == 0
            and sample["runtime_result"]
            and sample["runtime_result"].get("valid") is True
            and sample["runtime_result"].get("executed") is True
            and sample["runtime_result"].get("rc") == 0
            and sample["runtime_result"].get("stdout") == "42\n"
            and sample["runtime_result"].get("stderr") == ""
            and not sample["stderr"]
            for sample in result["runtime_validation"]
        )
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"passed": result["passed"], "samples": len(result["build_samples"])}))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
