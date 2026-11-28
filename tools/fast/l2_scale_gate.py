#!/usr/bin/env python3
"""Pinned L2 prerequisite gate: 200 MiB source and compiler/source binding."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMPILER = ROOT / "compilers/linux/compiler"
SOURCE = ROOT / "compilers/android/compiler.sov"
REGISTRY = ROOT / "compilers/registry.json"
LIMITS = ROOT / "tools/fast/limits.py"
OUTPUT = ROOT / "tools/fast/evidence/L2-2026-11-28.json"
INPUT_BYTES = 200 * 1024 * 1024
COMMAND = "taskset -c 0 python3 -B tools/fast/l2_scale_gate.py"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    if platform.system() != "Linux" or platform.machine().lower() not in {"x86_64", "amd64"}:
        raise SystemExit("L2 scale gate requires Linux x86-64")
    affinity = sorted(os.sched_getaffinity(0))
    if affinity != [0]:
        raise SystemExit("run this gate pinned with taskset -c 0")
    if not COMPILER.is_file() or not SOURCE.is_file():
        raise SystemExit("compiler artifact or candidate source is missing")

    spec = importlib.util.spec_from_file_location("limits", LIMITS)
    if spec is None or spec.loader is None:
        raise SystemExit("could not load the existing bounded input gate")
    limits = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(limits)

    samples = []
    failures = []
    for sample in range(1, 4):
        scratch = Path(tempfile.mkdtemp(prefix="sov-l2-200m-"))
        started = time.perf_counter()
        try:
            result = limits.case_cap(scratch, INPUT_BYTES, None)
            elapsed = time.perf_counter() - started
            passed = result.startswith("pass")
            samples.append({"sample": sample, "elapsed_seconds": elapsed,
                            "passed": passed, "result": result})
            if not passed:
                failures.append(result)
        except Exception as error:  # evidence must retain a failed sample
            elapsed = time.perf_counter() - started
            samples.append({"sample": sample, "elapsed_seconds": elapsed,
                            "passed": False, "result": type(error).__name__ + ": " + str(error)})
            failures.append(samples[-1]["result"])
        finally:
            import shutil
            shutil.rmtree(scratch, ignore_errors=True)

    with tempfile.TemporaryDirectory(prefix="sov-l2-source-build-") as temporary:
        rebuilt = Path(temporary) / "compiler"
        command = [str(COMPILER), str(SOURCE), "-o", str(rebuilt), "--unsafe", "--allow-fs"]
        started = time.perf_counter()
        try:
            build = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=15,
                                   env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
            source_build = {
                "command": command,
                "returncode": build.returncode,
                "elapsed_seconds": time.perf_counter() - started,
                "stderr": build.stderr.decode("utf-8", errors="replace")[-1200:],
                "artifact_created": rebuilt.is_file(),
            }
        except subprocess.TimeoutExpired as error:
            source_build = {"command": command, "returncode": 124,
                            "elapsed_seconds": time.perf_counter() - started,
                            "stderr": str(error), "artifact_created": rebuilt.is_file()}

    registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
    entry = next(item for item in registry["entries"] if item["id"] == "linux")
    compiler_hash = sha256(COMPILER)
    source_hash = sha256(SOURCE)
    binding = {
        "compiler_matches_registry": compiler_hash == entry["executable_sha256"],
        "source_matches_registry": source_hash == entry["source_sha256"],
        "registry_compiler_sha256": entry["executable_sha256"],
        "registry_source_sha256": entry["source_sha256"],
    }
    sample_times = [sample["elapsed_seconds"] for sample in samples]
    scale_pass = len(samples) == 3 and not failures
    source_pass = source_build["returncode"] == 0 and source_build["artifact_created"]
    binding_pass = binding["compiler_matches_registry"] and binding["source_matches_registry"]
    result = "VERIFIED" if scale_pass and source_pass and binding_pass else "BLOCKED_SOURCE_REPRODUCIBILITY"
    record = {
        "item": "L2",
        "command": COMMAND,
        "compiler": str(COMPILER.relative_to(ROOT)),
        "compiler_sha256": compiler_hash,
        "compiler_source": str(SOURCE.relative_to(ROOT)),
        "compiler_source_sha256": source_hash,
        "source_sha256": hashlib.sha256(
            json.dumps({
                str(SOURCE.relative_to(ROOT)): source_hash,
                str(LIMITS.relative_to(ROOT)): sha256(LIMITS),
                str(Path(__file__).relative_to(ROOT)): sha256(Path(__file__)),
            }, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
        "source_files_sha256": {
            str(SOURCE.relative_to(ROOT)): source_hash,
            str(LIMITS.relative_to(ROOT)): sha256(LIMITS),
            str(Path(__file__).relative_to(ROOT)): sha256(Path(__file__)),
        },
        "host": {"system": platform.system(), "release": platform.release(),
                 "machine": platform.machine(), "cpu": platform.processor()},
        "cpu_pin": "taskset -c 0",
        "sample_count": len(samples),
        "samples": samples,
        "median_seconds": statistics.median(sample_times) if sample_times else None,
        "workload": {"input_bytes": INPUT_BYTES, "input_mib": INPUT_BYTES // (1024 * 1024),
                     "expected": "compile and print the exact input length"},
        "source_rebuild": source_build,
        "registry_binding": binding,
        "scale_gate_result": "PASS" if scale_pass else "FAIL",
        "limits_changed": False,
        "result": result,
        "artifact_path": str(OUTPUT),
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(record["result"])
    print(f"200 MiB scale: {record['scale_gate_result']}; "
          f"source rebuild rc={source_build['returncode']}; "
          f"registry binding={binding_pass}")
    print(f"Evidence: {OUTPUT}")
    return 0 if result == "VERIFIED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
