#!/usr/bin/env python3
"""Paired native fib cost versus a supplied preceding compiler."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import resource
import statistics
import subprocess
import sys
import tempfile
import time
from compiler_sources import read_source

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools/verification'))
from security_common import floor, file_at
from security_image_probe import observer, LANES, x64_cookie_checks
PROTECTED = """fib n:
    if n < 2
        return n
    a: n - 1
    b: n - 2
    c: n - 3
    d: n - 4
    e: n - 5
    f: n - 6
    g: n - 7
    h: n - 8
    result: fib(a) + fib(b)
    return result + a + b + c + d + e + f + g + h - (n * 8 - 36)
main:
    print fib(30)
    return 0
"""


def run(command):
    start = time.perf_counter_ns()
    p = subprocess.run(["timeout", "-k", "2s", "15s", *map(str, command)],
                       cwd=ROOT, capture_output=True, timeout=18)
    elapsed = (time.perf_counter_ns() - start) / 1e6
    assert p.returncode == 0 and not p.stderr, (command, p)
    return p.stdout, elapsed


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--baseline", required=True, type=Path)
    ap.add_argument("--compiler", type=Path, default=ROOT / "compilers/linux/compiler",
                    help="protected compiler to measure (default: checked-in x64 compiler)")
    ap.add_argument("--output", required=True, type=Path)
    a = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    current = a.compiler.resolve()
    assert a.baseline.is_file() and current.is_file()
    allowed = sorted(os.sched_getaffinity(0))
    cpu = allowed[min(3, len(allowed)-1)]
    os.sched_setaffinity(0, {cpu})
    rows = []
    with tempfile.TemporaryDirectory(prefix="sov-canary-cost-") as td:
        td = Path(td)
        LANES['x64'] = (str(current), 'tools/fast/native_core.sov', [])
        compile_probe = observer(td, 'x64', ['fib', 'main'])
        core = read_source(ROOT / "tools/fast/native_core.sov")
        controls = {}
        for condition in ("if frame_n >= 0", "if lxo_slots >= 0"):
            assert core.count(condition) >= 1, condition
            controls[condition] = core.count(condition)
            core = core.replace(condition, "if 0")
        # This temporary diagnostic compiler is solely a measurement control.
        # It adds no public flag or second shipped compilation mode.
        control_source, control = td / "control.sov", td / "control"
        control_source.write_text(core)
        run([current, control_source, "-o", control, "--unsafe", "--allow-fs"])
        control_identity = dict(source_sha256=hashlib.sha256(control_source.read_bytes()).hexdigest(),
                                compiler_sha256=hashlib.sha256(control.read_bytes()).hexdigest())
        for name, source, expected in [("fib34", (ROOT/"tests/exec/fib.sov").read_text(), b"5702887\n"),
                                        ("fib35", (ROOT/"tests/exec/fib.sov").read_text().replace("fib(34)", "fib(35)"), b"9227465\n"),
                                        ("protected-fib30", PROTECTED, b"832040\n"),
                                        ("protected-fib35", PROTECTED.replace('fib(30)', 'fib(35)'), b"9227465\n")]:
            src = td / f"{name}.sov"
            src.write_text(source)
            images, samples = {}, {"baseline": [], "current": [], "control": []}
            for tag, cc in [("baseline", a.baseline.resolve()), ("current", current), ("control", control)]:
                out = td / (name + tag)
                run([cc, src, "-o", out])
                assert run([out])[0] == expected
                images[tag] = out
            guarded_fib = None
            if name.startswith("protected"):
                # Locate fib itself; a check in main cannot certify recursion.
                probe = td / 'probe-image'
                symbols = compile_probe(src, probe)
                assert probe.read_bytes() == images['current'].read_bytes()
                start = file_at(floor(probe), floor(probe)['entry'])
                body = probe.read_bytes()[start+symbols['fib']:start+symbols['main']]
                assert symbols['fib'] > 0 and x64_cookie_checks(body), 'fib was unprotected'
                guarded_fib = dict(symbols=symbols, body_sha256=hashlib.sha256(body).hexdigest(),
                                   observer_matches_production=True)
            for i in range(21):
                order = ["baseline", "current", "control"]
                order = order[i % 3:] + order[:i % 3]
                for tag in order:
                    stdout, ms = run([images[tag]])
                    assert stdout == expected
                    samples[tag].append(ms)
            med = {tag: statistics.median(values) for tag, values in samples.items()}
            ratio = med["current"] / med["baseline"]
            guard_ratio = med["current"] / med["control"]
            rows.append(dict(workload=name, source_sha256=hashlib.sha256(source.encode()).hexdigest(),
                             guarded_recursive_function=guarded_fib,
                             image_sha256={tag: hashlib.sha256(image.read_bytes()).hexdigest()
                                           for tag, image in images.items()},
                             baseline_ms=med["baseline"], current_ms=med["current"],
                             historical_baseline_ratio=ratio,
                             no_guard_control_ms=med["control"],
                             total_guard_ratio=guard_ratio,
                             within_three_percent=guard_ratio <= 1.03, samples_ms=samples))
            print(name, f"{med['baseline']:.3f} -> {med['current']:.3f} ms",
                  f"{ratio:.4f}x vs historical baseline;",
                  f"{guard_ratio:.4f}x vs current no-guard control", flush=True)
    a.output.write_text(json.dumps(dict(
        passed=all(row["within_three_percent"] for row in rows),
        host=dict(system=platform.system(),release=platform.release(),machine=platform.machine()),
        pinned_cpu=cpu,
        statistic="median of 21 interleaved fresh processes per lane; milliseconds",
        cache_conditions="No persisted build/result cache; OS page cache not flushed",
        control_replacements=controls,
        control_identity=control_identity,
        tested_commit=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT).decode().strip(),
        worktree_diff_sha256=hashlib.sha256(subprocess.check_output(["git", "diff", "--binary", "HEAD"], cwd=ROOT)).hexdigest(),
        cpu_info=subprocess.check_output(["lscpu", "--json"]).decode(),
        baseline_compiler_sha256=hashlib.sha256(a.baseline.read_bytes()).hexdigest(),
        compiler_sha256=hashlib.sha256(current.read_bytes()).hexdigest(),
        current_source_sha256=hashlib.sha256((ROOT/"tools/fast/native_core.sov").read_bytes()).hexdigest(),
        rows=rows), indent=2) + "\n")
    return 0 if all(row["within_three_percent"] for row in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
