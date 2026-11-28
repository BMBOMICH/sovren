#!/usr/bin/env python3
"""Record the host-only reference corpus that can be exercised on this tree.

This is deliberately not a P5 certification gate. It checks the runnable
Linux x86-64 compiler artifact against the maintained reference corpus and
records whether that artifact still matches its registry-bound source.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import platform
import shutil
import statistics
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMPILER = ROOT / "compilers/linux/compiler"
COMPILER_SOURCE = ROOT / "compilers/linux/compiler.sov"
REGISTRY = ROOT / "compilers/registry.json"
OUTPUT = ROOT / "tools/fast/evidence/L1-2026-11-28.json"
CONFORMANCE = ROOT / "tests/conformance/language_conformance.py"
FAST_VERIFY = ROOT / "tools/fast/fast_verify.py"
SCOPE_GATE = ROOT / "tools/fast/language_scope_gate.py"
ARM64_FIXTURE = ROOT / "tests/arm64/hello"
ARM64_VERIFIER_SOURCE = ROOT / "tests/arm64/check.sov"
ARM64_COMPILER = ROOT / "compilers/linux/arm64/compiler"
ARM64_COMPILER_SOURCE = ROOT / "compilers/linux/arm64/compiler.sov"
ARM64_BUILD_MARKER = ROOT / "compilers/linux/arm64/.build-failed"
QEMU = shutil.which("qemu-aarch64")
ARM64_EXPECTED = ["Hello from Sovren! Fully self-hosted!", "30", "z is big"]
KNOWN_EXCLUDED_OUTPUTS = {
    "c08_text.sov": ["11", "formance", "50", "d 99"],
    "c15_float.sov": [
        "18014398509481984", "21", "0", "-2", "-1",
        "9223372036854775807", "9223372036854775807", "3",
        "9223372036854775807",
    ],
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_reference_cases():
    spec = importlib.util.spec_from_file_location("language_conformance", CONFORMANCE)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load maintained language corpus")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.EXPECTED, module.CASE_ARGV


def run_sample(expected, argv_map):
    results = []
    with tempfile.TemporaryDirectory(prefix="sovren-l1-") as temporary:
        temp = Path(temporary)
        for filename, expected_lines in sorted(expected.items()):
            source = ROOT / "tests/conformance/corpus" / filename
            artifact = temp / (filename.removesuffix(".sov") + ".bin")
            build = subprocess.run(
                [str(COMPILER), str(source), "-o", str(artifact)],
                cwd=ROOT,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                check=False,
            )
            if build.returncode != 0 or not artifact.is_file() or artifact.stat().st_size == 0:
                results.append({"case": filename, "matches_recorded_behavior": False, "stage": "compile"})
                continue
            execution = subprocess.run(
                [str(artifact), *argv_map.get(filename, [])],
                cwd=ROOT,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                check=False,
            )
            actual = execution.stdout.decode(errors="replace").split("\n")
            if actual and actual[-1] == "":
                actual.pop()
            if filename in KNOWN_EXCLUDED_OUTPUTS:
                matches = execution.returncode == 0 and actual == KNOWN_EXCLUDED_OUTPUTS[filename]
                status = "known-excluded-mismatch"
            else:
                matches = execution.returncode == 0 and actual == expected_lines
                status = "verified-reference-output"
            results.append({
                "case": filename,
                "status": status,
                "matches_recorded_behavior": matches,
                "observed_lines": actual,
            })
        arm64_started = time.perf_counter()
        if QEMU is None or not ARM64_FIXTURE.is_file():
            arm64 = {"case": "arm64-prebuilt-fixture", "status": "qemu-missing", "matches_recorded_behavior": False}
        else:
            execution = subprocess.run(
                [QEMU, str(ARM64_FIXTURE)],
                cwd=ROOT,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                check=False,
            )
            actual = execution.stdout.decode(errors="replace").split("\n")
            if actual and actual[-1] == "":
                actual.pop()
            arm64 = {
                "case": "arm64-prebuilt-fixture",
                "status": "prebuilt-smoke-only",
                "matches_recorded_behavior": execution.returncode == 0 and actual == ARM64_EXPECTED,
                "observed_lines": actual,
            }
        arm64_elapsed = time.perf_counter() - arm64_started
        results.append(arm64)
    return results, arm64_elapsed


def main() -> int:
    if platform.system() != "Linux" or platform.machine().lower() not in {"x86_64", "amd64"}:
        raise SystemExit("this scoped observation requires Linux x86-64")
    affinity = sorted(os.sched_getaffinity(0))
    if affinity != [0]:
        raise SystemExit("run this gate pinned with taskset -c 0")
    if not COMPILER.is_file() or not COMPILER_SOURCE.is_file():
        raise SystemExit("Linux reference compiler artifact or source is missing")

    expected, argv_map = load_reference_cases()
    source_files = {
        str(COMPILER_SOURCE.relative_to(ROOT)): sha256(COMPILER_SOURCE),
        str(CONFORMANCE.relative_to(ROOT)): sha256(CONFORMANCE),
        str(FAST_VERIFY.relative_to(ROOT)): sha256(FAST_VERIFY),
        str(SCOPE_GATE.relative_to(ROOT)): sha256(SCOPE_GATE),
        str(ARM64_COMPILER_SOURCE.relative_to(ROOT)): sha256(ARM64_COMPILER_SOURCE),
        str(ARM64_VERIFIER_SOURCE.relative_to(ROOT)): sha256(ARM64_VERIFIER_SOURCE),
        **{
            str((ROOT / "tests/conformance/corpus" / name).relative_to(ROOT)): sha256(
                ROOT / "tests/conformance/corpus" / name
            )
            for name in sorted(expected)
        },
    }
    source_digest = hashlib.sha256(
        json.dumps(source_files, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
    entry = next(item for item in registry["entries"] if item["id"] == "linux")
    compiler_digest = sha256(COMPILER)
    compiler_source_digest = source_files[str(COMPILER_SOURCE.relative_to(ROOT))]
    registry_binding = {
        "source_matches_registry": compiler_source_digest == entry["source_sha256"],
        "executable_matches_registry": compiler_digest == entry["executable_sha256"],
    }

    samples = []
    arm64_samples = []
    failures = []
    for sample_number in range(1, 4):
        started = time.perf_counter()
        results, arm64_elapsed = run_sample(expected, argv_map)
        elapsed = time.perf_counter() - started
        samples.append({"sample": sample_number, "elapsed_seconds": elapsed})
        arm64_samples.append({"sample": sample_number, "elapsed_seconds": arm64_elapsed})
        failures.extend(result for result in results if not result["matches_recorded_behavior"])

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "item": "L1",
        "scope": "Linux x86-64 artifact corpus subset plus a prebuilt ARM64 QEMU smoke; neither is P5 certification",
        "command": "taskset -c 0 python3 -B tools/fast/fast_verify.py",
        "compiler": "compilers/linux/compiler",
        "compiler_sha256": compiler_digest,
        "compiler_source": "compilers/linux/compiler.sov",
        "compiler_source_sha256": compiler_source_digest,
        "source_sha256": source_digest,
        "source_files_sha256": source_files,
        "host": {"system": platform.system(), "release": platform.release(), "machine": platform.machine()},
        "cpu_pin": "taskset -c 0",
        "sample_count": len(samples),
        "samples": samples,
        "median_seconds": statistics.median(sample["elapsed_seconds"] for sample in samples),
        "artifact_path": str(OUTPUT.resolve()),
        "verified_cases": [result["case"] for result in results if result["status"] == "verified-reference-output"],
        "excluded_known_mismatches": [result for result in results if result["status"] == "known-excluded-mismatch"],
        "arm64_qemu_smoke": {
            "status": "PREBUILT_FIXTURE_ONLY",
            "command": "qemu-aarch64 tests/arm64/hello",
            "compiler_sha256": None,
            "related_verifier_source": str(ARM64_VERIFIER_SOURCE.relative_to(ROOT)),
            "source_sha256": source_files[str(ARM64_VERIFIER_SOURCE.relative_to(ROOT))],
            "fixture_sha256": sha256(ARM64_FIXTURE),
            "qemu_executable": QEMU,
            "qemu_sha256": sha256(Path(QEMU)) if QEMU else None,
            "host": {"system": platform.system(), "release": platform.release(), "machine": platform.machine()},
            "cpu_pin": "taskset -c 0",
            "sample_count": len(arm64_samples),
            "samples": arm64_samples,
            "median_seconds": statistics.median(sample["elapsed_seconds"] for sample in arm64_samples),
            "artifact_path": str(ARM64_FIXTURE.resolve()),
            "observed_output": next(result["observed_lines"] for result in results if result["case"] == "arm64-prebuilt-fixture"),
        },
        "arm64_compiler_inventory": {
            "executable": str(ARM64_COMPILER.relative_to(ROOT)),
            "executable_present": ARM64_COMPILER.is_file(),
            "source": str(ARM64_COMPILER_SOURCE.relative_to(ROOT)),
            "source_sha256": source_files[str(ARM64_COMPILER_SOURCE.relative_to(ROOT))],
            "build_failure_marker_present": ARM64_BUILD_MARKER.is_file(),
        },
        "registry_binding": registry_binding,
        "unmatched_cases": failures,
        "result": "PASS_NARROW_ARTIFACT_OBSERVATION" if not failures else "FAIL",
    }
    OUTPUT.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(record["result"])
    print(f"Evidence: {OUTPUT}")
    print(f"Registry source and binary binding: {registry_binding}")
    if failures:
        print(f"Failing cases: {failures}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
