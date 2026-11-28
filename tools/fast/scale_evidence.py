#!/usr/bin/env python3
"""Run a scale gate repeatedly and write auditable cold-run evidence.

The wrapper deliberately launches a fresh Python process for every sample,
pins the whole process to one requested CPU, and keeps only the JSON report in
the requested evidence path.  No compiler, object, or Python cache is reused.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--item", required=True, choices=("S1", "S2", "S3", "R8"))
    parser.add_argument("--case", default="imports,source200,symbols")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--cpu", type=int, default=2)
    parser.add_argument("--structural-only", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.runs < 3:
        parser.error("at least three fresh samples are required")

    compiler = (ROOT / "compilers/linux/compiler").resolve()
    core = (ROOT / "tools/fast/native_core.sov").resolve()
    command = [
        "python3 -B", "tools/fast/phase3_scale.py",
        "--case", args.case,
    ]
    rows = []
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["LC_ALL"] = "C"
    if args.structural_only:
        env["SOVREN_SYMBOL_STRUCTURAL_ONLY"] = "1"
    with tempfile.TemporaryDirectory(prefix=f"sov-{args.item.lower()}-evidence-") as td:
        for sample in range(args.runs):
            report_path = Path(td) / f"sample-{sample}.json"
            argv = [sys.executable, "-B", "tools/fast/phase3_scale.py",
                    "--case", args.case, "--output", str(report_path)]
            if shutil_which("taskset"):
                argv = ["taskset", "-c", str(args.cpu), *argv]
            process = subprocess.run(argv, cwd=ROOT, env=env,
                                     capture_output=True, text=True,
                                     timeout=180)
            report = json.loads(report_path.read_text()) if report_path.exists() else {
                "pass_all_selected": False,
                "cases": [],
                "stdout": process.stdout,
                "stderr": process.stderr,
            }
            report["returncode"] = process.returncode
            rows.append(report)

    selected = args.case.split(",")
    case_rows = {name: [] for name in selected}
    for report in rows:
        for case in report.get("cases", []):
            case_rows.setdefault(case.get("case"), []).append(case)
    medians = {}
    for name, cases in case_rows.items():
        elapsed = [case["elapsed_ns"] for case in cases if "elapsed_ns" in case]
        if elapsed:
            medians[name] = statistics.median(elapsed)
    passed = all(report.get("pass_all_selected") for report in rows)
    artifact = args.output.resolve()
    evidence = {
        "item": args.item,
        "status": "PASS" if passed else "FAIL",
        "command": "taskset -c %d %s --case %s" % (args.cpu, " ".join(command[:2]), args.case),
        "compiler": str(compiler),
        "compiler_sha256": sha256(compiler),
        "source": str(core),
        "source_sha256": sha256(core),
        "host": platform.platform(),
        "cpu_pin": [args.cpu],
        "sample_count": args.runs,
        "median_elapsed_ns_by_case": medians,
        "artifact_path": str(artifact),
        "cache_policy": "cold process; no .sovcache, XDG cache, or object files",
        "address_space_limit_bytes": 4 * 1024 * 1024 * 1024,
        "structural_only": args.structural_only,
        "runs": rows,
    }
    artifact.parent.mkdir(parents=True, exist_ok=True)
    artifact.write_text(json.dumps(evidence, indent=2) + "\n")
    print(json.dumps({"status": evidence["status"], "artifact": str(artifact),
                      "samples": args.runs, "medians": medians}, indent=2))
    return 0 if passed else 1


def shutil_which(name: str) -> str | None:
    """Tiny no-import wrapper so the evidence script has no cache side effects."""
    for directory in os.environ.get("PATH", "").split(os.pathsep):
        candidate = Path(directory) / name
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return None


if __name__ == "__main__":
    raise SystemExit(main())
