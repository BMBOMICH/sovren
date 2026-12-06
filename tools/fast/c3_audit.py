#!/usr/bin/env python3
"""Time the pinned C3 integer workloads in fresh, serial, alternating processes.

All samples must match both the independent C twin and the expected stdout
hash. The historical external fixtures and these pinned workloads are kept
distinct. Wall time includes setup, output, and the timeout wrapper.
Exit nonzero if any selected workload misses the original 1.0x GCC limit.
"""
import argparse
import hashlib
import io
import tarfile
import json
import os
from pathlib import Path
import statistics
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
FLAGS = ["-O3", "-march=native", "-flto"]
ROWS = {
    "lcg": ("200M wrapping steps", 200_000_000, "steps", None),
    "fnv": ("16 MiB FNV-1a after 24 string doublings", 2**24, "bytes", None),
    "fib": ("fib(34)", None, None, None),
    "tak": ("tak(24,16,8)", None, None, None),
    "bintrees18": ("new depth-18 pooled trees", None, None,
                   ("\n".join(str(n) for n in (2**20 - 1, *(
                       (2**(d + 1) - 1) * 2**(22 - d) for d in range(4, 19, 2)
                   ), 2**19 - 1)) + "\n").encode()),
    "sortqs": ("1M LCG values, ordered check and midpoint", 1_000_000, "values", None),
    "findscan": ("3000 no-match searches of a 160 KiB haystack", 3000 * 163_840,
                 "logical bytes", b"-3000\n163840\n"),
    "dict100k": ("new 100k decimal-key inserts plus 100k reverse lookups", 200_000,
                 "ops", b"100000\n5000050000\n"),
}


def quotient_sum(value, last):
    total=0;left=1
    while left<=last:
        q=value//left
        if q==0:break
        right=min(last,value//q)
        total+=q*(right-left+1);left=right+1
    return total


def weighted_quotient_sum(value, last):
    total=0;left=1
    while left<=last:
        q=value//left
        if q==0:break
        right=min(last,value//q)
        total+=q*(left+right)*(right-left+1)//2;left=right+1
    return total

# Independent integer formula, not a timed run of the compiler under audit.
_DIV_N=1000000007
_DIV_SUM=quotient_sum(_DIV_N,30000000)+30000000*_DIV_N-(weighted_quotient_sum(_DIV_N,30000007)-weighted_quotient_sum(_DIV_N,7))
ROWS.update({
    "divbench": ("30M signed division and remainder pairs",60000000,"divisions",f"{_DIV_SUM}\n".encode()),
    "loopsum": ("20 x 2.9M signed square accumulations",58000000,"terms",f"{20*((2900000*2900001*5800001//6)//1000000000)}\n".encode()),
    "alloc": ("2M public string concatenate/length/release iterations",2000000,"concatenations",b"24000000\n"),
    "strcat": ("30k value-semantic eight-byte appends",30000,"appends",b"240000\n"),
    "io": ("16 x 32-byte lines, 15 materialized doublings, file write/read/LF count",16777216,"file bytes",b"524288\n16777216\n"),
})


def sha(data):
    return hashlib.sha256(data).hexdigest()


def run(cmd, *, cwd=ROOT):
    start = time.perf_counter_ns()
    p = subprocess.run(
        ["timeout", "-k", "2s", "15s", *map(str, cmd)], cwd=cwd,
        capture_output=True, timeout=18,
    )
    ns = time.perf_counter_ns() - start
    if p.returncode:
        raise SystemExit(f"{cmd}: exit {p.returncode}: {p.stderr[-500:]!r}")
    return p.stdout, ns


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--only", choices=ROWS)
    ap.add_argument("--repeat", type=int, choices=range(1, 10), default=3)
    ap.add_argument("--compiler", type=Path, default=ROOT / "compilers/linux/compiler")
    ap.add_argument("--output", type=Path)
    ap.add_argument("--baseline", type=Path, help="Read-only baseline compiler, copied into private scratch before execution")
    args = ap.parse_args()
    cc = args.compiler.resolve()
    cpu = min(os.sched_getaffinity(0))
    os.sched_setaffinity(0, {cpu})
    pins = {r["name"]: r["stdout_sha256"] for r in
            json.loads((ROOT / "tools/fast/targets/bench_manifest.json").read_text())["rows"]
            if "stdout_sha256" in r}
    report = dict(compiler_sha256=sha(cc.read_bytes()), host=list(os.uname()), cpu=cpu,
                  gcc=run(["gcc", "--version"])[0].decode().splitlines()[0],
                  timing="serial alternating fresh processes, wall clock, including setup/output/timeout",
                  rows=[])
    names = [args.only] if args.only else list(ROWS)
    with tempfile.TemporaryDirectory(prefix="sov-c3-audit-") as tmp:
        images = {k: Path(tmp) / k for k in ["sov", "gcc"]}
        baseline = None
        if args.baseline:
            baseline = Path(tmp) / "baseline-compiler"
            baseline.write_bytes(args.baseline.resolve().read_bytes())
            baseline.chmod(0o700)
            report["baseline_compiler_sha256"] = sha(baseline.read_bytes())
            report["baseline_role"] = "old-cport reference, original artifact untouched"
            # The retained executable predates the current runtime and module ABI.
            # Materialize immutable historical inputs afresh, never rewrite the
            # workload or infer a result from a retained report.
            baseline_cwd = Path(tmp) / "baseline-inputs"
            baseline_cwd.mkdir()
            baseline_commit = "3e03df8fab8705bb4ed4e91a01d4eb61f8d989d8"
            archive = subprocess.check_output(["git", "archive", baseline_commit,
                "runtime.sov", "tools/fast/rt.sov", "library", "compilers/shared"], cwd=ROOT)
            with tarfile.open(fileobj=io.BytesIO(archive)) as bundle:
                bundle.extractall(baseline_cwd, filter="data")
            report["baseline_inputs"] = dict(commit=baseline_commit,
                archive_sha256=sha(archive), source_policy="exact current workload; historical runtime/library only",
                source_history_limit="earliest retained Git snapshot; original November 17 source environment is absent")

        for name in names:
            scope, units, metric, expected = ROWS[name]
            output_hash = sha(expected) if expected is not None else pins[name]
            source = Path("tests/exec") / f"{name}.sov"
            twin = Path("tools/fast/twins") / f"{name}.c"
            commands = {
                "sov": [str(cc), str(source), "-o", str(images["sov"]), *(["--allow-fs"] if name=="io" else [])],
                "gcc": ["gcc", *FLAGS, str(twin), "-o", str(images["gcc"])],
            }
            for command in commands.values():
                run(command)
            active_images = dict(images)
            baseline_error = None
            if baseline:
                image = Path(tmp) / "baseline-image"
                command = [str(baseline), str(ROOT / source), "-o", str(image), *(["--allow-fs"] if name=="io" else [])]
                commands["old_cport"] = command
                try:
                    run(command, cwd=baseline_cwd)
                    data, _ = run([image])
                    if sha(data) != output_hash:
                        baseline_error = dict(stage="output", reason="pinned stdout mismatch", actual_stdout_sha256=sha(data))
                    else:
                        active_images["old_cport"] = image
                except SystemExit as exc:
                    reason = str(exc).replace(tmp, "<scratch>")
                    # The retained old-cport predates the module system; a silent
                    # exit 2 means it cannot parse a module-era workload at all.
                    # Record that as incompatible instead of a parity regression.
                    stage = "incompatible" if reason.endswith("exit 2: b''") else "compile-or-run"
                    baseline_error = dict(stage=stage, reason=reason)
            samples = {k: [] for k in active_images}
            reference = None
            for i in range(args.repeat):
                for lane in list(active_images)[::(-1 if i % 2 else 1)]:
                    data, ns = run([active_images[lane]])
                    if sha(data) != output_hash or (reference is not None and data != reference):
                        raise SystemExit(f"{name}/{lane}: stdout mismatch: {data[:100]!r}")
                    reference = data
                    samples[lane].append(ns)
            ms = {k: statistics.median(v) / 1e6 for k, v in samples.items()}
            ratio = ms["sov"] / ms["gcc"]
            print(f"{name:12} {ms['sov']:9.3f} ms / {ms['gcc']:9.3f} ms  {ratio:.3f}x", flush=True)
            report["rows"].append(dict(name=name, workload=scope, work_units=units,
                metric=metric, commands=commands, baseline_error=baseline_error, baseline_byte_equal=("old_cport" in active_images) if baseline else None, old_cport_ratio=(ms["sov"]/ms["old_cport"]) if "old_cport" in ms else None, source_sha256=sha((ROOT / source).read_bytes()),
                twin_sha256=sha((ROOT / twin).read_bytes()), stdout_sha256=output_hash,
                samples_ns=samples, median_ms=ms, ratio=ratio, byte_equal=True,
                parity_limit=1.0, passed=ratio <= 1.0,
                units_per_second={k: units * 1000 / t for k, t in ms.items()} if units else None))
    report["passed"] = all(row["passed"] for row in report["rows"])
    if args.output:
        args.output.write_text(json.dumps(report, indent=2) + "\n")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
