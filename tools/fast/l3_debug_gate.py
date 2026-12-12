#!/usr/bin/env python3
"""Rebuild the current core and repeat the bounded Linux x64 debug gate."""
from pathlib import Path
import hashlib
import json
import os
import platform
import shutil
import statistics
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
SEED = ROOT / "compilers/linux/compiler"
CORE = ROOT / "tools/fast/native_core.sov"
GATE = ROOT / "tools/fast/agent8_tooling_gate.py"
FAST_VERIFY = ROOT / "tools/fast/fast_verify.py"
OUT = ROOT / "tools/fast/evidence/L3-2026-11-28.json"
FAST_OUT = ROOT / "tools/fast/evidence/L3-fast-verify-2026-11-28.json"
FAST_LOG = ROOT / "tools/fast/evidence/L3-fast-verify-2026-11-28.log"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run(args, *, cwd=ROOT, limit=120):
    return subprocess.run(["timeout", "-k", "2s", f"{limit}s", *map(str, args)],
                          cwd=cwd, capture_output=True, timeout=limit + 5)


def main():
    seed_bytes = SEED.read_bytes()
    seed_mode = SEED.stat().st_mode
    seed_sha = hashlib.sha256(seed_bytes).hexdigest()
    source_sha = sha(CORE)
    cpu_model = next((line.split(":", 1)[1].strip()
                      for line in Path("/proc/cpuinfo").read_text().splitlines()
                      if line.startswith("model name")), "unknown")
    build_command = "taskset -c 0 ./compilers/linux/compiler tools/fast/native_core.sov -o <temporary compiler> --unsafe --allow-fs"
    gate_command = "taskset -c 0 python3 -B tools/fast/agent8_tooling_gate.py --section debug"
    evidence = {
        "item": "L3",
        "result": "BLOCKED_REBUILD",
        "build_command": build_command,
        "command": gate_command,
        "seed_compiler_sha256": seed_sha,
        "compiler_source": "tools/fast/native_core.sov",
        "compiler_source_sha256": source_sha,
        "source_sha256": source_sha,
        "host": {"system": platform.system(), "release": platform.release(),
                 "machine": platform.machine(), "cpu": cpu_model},
        "cpu_pin": "taskset -c 0",
        "sample_count": 0,
        "samples": [],
        "median_seconds": None,
        "artifact_path": str(OUT),
        "verified_scope": [],
        "open_scope": ["statement stepping", "local variable locations",
                        "PE debug information", "Mach-O debug information",
                        "Wasm debug information"],
        "verified": False,
    }
    with tempfile.TemporaryDirectory(prefix="sov-l3-debug-") as td:
        temp_compiler = Path(td) / "compiler"
        started = time.perf_counter()
        built = run([SEED, CORE, "-o", temp_compiler, "--unsafe", "--allow-fs"])
        build_seconds = time.perf_counter() - started
        evidence["build"] = {
            "command": build_command,
            "sample_count": 1,
            "elapsed_seconds": build_seconds,
            "median_seconds": build_seconds,
            "seed_compiler_sha256": seed_sha,
            "compiler_source_sha256": source_sha,
            "host": evidence["host"],
            "cpu_pin": evidence["cpu_pin"],
            "artifact_path": str(OUT),
            "temporary_compiler_path": str(temp_compiler),
            "returncode": built.returncode,
            "stderr": built.stderr.decode(errors="replace"),
        }
        if built.returncode == 0:
            evidence["compiler"] = str(temp_compiler)
            evidence["compiler_sha256"] = sha(temp_compiler)
            samples = []
            try:
                SEED.write_bytes(temp_compiler.read_bytes())
                SEED.chmod(seed_mode)
                for index in range(1, 4):
                    started = time.perf_counter()
                    p = run(["python3", "-B", GATE, "--section", "debug"])
                    elapsed = time.perf_counter() - started
                    sample = {"sample": index, "elapsed_seconds": elapsed,
                              "passed": p.returncode == 0,
                              "stdout": p.stdout.decode(errors="replace"),
                              "stderr": p.stderr.decode(errors="replace")}
                    samples.append(sample)
                    if p.returncode != 0:
                        break
            finally:
                SEED.write_bytes(seed_bytes)
                SEED.chmod(seed_mode)
            if len(samples) == 3 and all(sample["passed"] for sample in samples):
                evidence["result"] = "PARTIAL_PASS_LINUX_X64_TASK_ENTRY_DEBUG_ONLY"
                evidence["verified_scope"] = ["Linux x86-64 ELF", "DWARF v4 task-entry source locations",
                                              "GDB source breakpoint", "deterministic output",
                                              "existing executable protections retained"]
            else:
                evidence["result"] = "GATE_FAILED"
            evidence["sample_count"] = len(samples)
            evidence["samples"] = samples
            if samples:
                evidence["median_seconds"] = statistics.median(
                    sample["elapsed_seconds"] for sample in samples)
            evidence["source_files_sha256"] = {
                "tools/fast/native_core.sov": source_sha,
                "tools/fast/l3_debug_gate.py": sha(__file__),
                "tools/fast/agent8_tooling_gate.py": sha(GATE),
                "bin/sov.py": sha(ROOT / "bin/sov.py"),
                "bin/sov_debug.py": sha(ROOT / "bin/sov_debug.py"),
            }
        else:
            evidence["compiler_sha256"] = None
    fast_command = ["python3", "-B", FAST_VERIFY, "--output", FAST_OUT]
    fast_started = time.perf_counter()
    fast = run(fast_command, limit=1200)
    fast_seconds = time.perf_counter() - fast_started
    FAST_LOG.write_bytes(fast.stdout + fast.stderr)
    if FAST_OUT.is_file():
        fast_evidence = json.loads(FAST_OUT.read_text(encoding="utf-8"))
    else:
        fast_evidence = {}
    fast_evidence.update({
        "command": "taskset -c 0 python3 -B tools/fast/fast_verify.py --output tools/fast/evidence/L3-fast-verify-2026-11-28.json",
        "returncode": fast.returncode,
        "source_sha256": sha(FAST_VERIFY),
        "source_files_sha256": {
            "tools/fast/fast_verify.py": sha(FAST_VERIFY),
            "tools/fast/native_core.sov": source_sha,
        },
        "cpu_pin": "taskset -c 0",
        "sample_count": 1,
        "median_seconds": fast_seconds,
        "artifact_path": str(FAST_OUT),
        "log_artifact_path": str(FAST_LOG),
    })
    FAST_OUT.write_text(json.dumps(fast_evidence, indent=2) + "\n", encoding="utf-8")
    evidence["fast_verify"] = fast_evidence
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"item_result": evidence["result"],
                      "fast_verify_returncode": fast.returncode,
                      "fast_verify_passed": fast_evidence.get("passed"),
                      "fast_verify_total": fast_evidence.get("total"),
                      "fast_verify_seconds": fast_seconds,
                      "fast_verify_log": str(FAST_LOG),
                      "artifact_path": str(OUT)}, indent=2))
    if evidence["result"] == "GATE_FAILED":
        raise SystemExit(1)
    if evidence["result"] == "BLOCKED_REBUILD":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
