#!/usr/bin/env python3
"""Time the pinned C3 integer workloads in fresh, serial, alternating processes.

All samples must match both the independent C twin and the expected stdout
hash. The historical external fixtures and these pinned workloads are kept
distinct. Wall time includes setup, output, and the timeout wrapper.
"""
import argparse
import hashlib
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


def sha(data):
    return hashlib.sha256(data).hexdigest()


def run(cmd):
    start = time.perf_counter_ns()
    p = subprocess.run(
        ["timeout", "-k", "2s", "15s", *map(str, cmd)], cwd=ROOT,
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
        for name in names:
            scope, units, metric, expected = ROWS[name]
            output_hash = sha(expected) if expected is not None else pins[name]
            source = Path("tests/exec") / f"{name}.sov"
            twin = Path("tools/fast/twins") / f"{name}.c"
            commands = {
                "sov": [str(cc), str(source), "-o", str(images["sov"])],
                "gcc": ["gcc", *FLAGS, str(twin), "-o", str(images["gcc"])],
            }
            for command in commands.values():
                run(command)
            samples = {k: [] for k in images}
            reference = None
            for i in range(args.repeat):
                for lane in list(images)[::(-1 if i % 2 else 1)]:
                    data, ns = run([images[lane]])
                    if sha(data) != output_hash or (reference is not None and data != reference):
                        raise SystemExit(f"{name}/{lane}: stdout mismatch: {data[:100]!r}")
                    reference = data
                    samples[lane].append(ns)
            ms = {k: statistics.median(v) / 1e6 for k, v in samples.items()}
            ratio = ms["sov"] / ms["gcc"]
            print(f"{name:12} {ms['sov']:9.3f} ms / {ms['gcc']:9.3f} ms  {ratio:.3f}x", flush=True)
            report["rows"].append(dict(name=name, workload=scope, work_units=units,
                metric=metric, commands=commands, source_sha256=sha((ROOT / source).read_bytes()),
                twin_sha256=sha((ROOT / twin).read_bytes()), stdout_sha256=output_hash,
                samples_ns=samples, median_ms=ms, ratio=ratio, byte_equal=True,
                units_per_second={k: units * 1000 / t for k, t in ms.items()} if units else None))
    if args.output:
        args.output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
