#!/usr/bin/env python3
"""Paired native fib cost versus a supplied preceding compiler."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import resource
import statistics
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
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
    ap.add_argument("--output", required=True, type=Path)
    a = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    current = ROOT / "compilers/linux/compiler"
    rows = []
    with tempfile.TemporaryDirectory(prefix="sov-canary-cost-") as td:
        td = Path(td)
        core = (ROOT / "tools/fast/native_core.sov").read_text()
        for condition in ("if frame_n >= 8", "if lxo_slots >= 8"):
            assert core.count(condition) == 1, condition
            core = core.replace(condition, "if 0", 1)
        # This temporary diagnostic compiler is solely a measurement control.
        # It adds no public flag or second shipped compilation mode.
        control_source, control = td / "control.sov", td / "control"
        control_source.write_text(core)
        run([current, control_source, "-o", control, "--unsafe", "--allow-fs"])
        for name, source, expected in [("fib34", (ROOT/"tests/exec/fib.sov").read_text(), b"5702887\n"),
                                        ("protected-fib30", PROTECTED, b"832040\n")]:
            src = td / f"{name}.sov"
            src.write_text(source)
            images, samples = {}, {"baseline": [], "current": [], "control": []}
            for tag, cc in [("baseline", a.baseline.resolve()), ("current", current), ("control", control)]:
                out = td / (name + tag)
                run([cc, src, "-o", out])
                assert run([out])[0] == expected
                images[tag] = out
            if name.startswith("protected"):
                # Main has no locals; these return checks belong to fib.
                pattern = bytes.fromhex("4c8b1d") + b".{4}" + bytes.fromhex("4931eb4c399d") + b".{4}" + bytes.fromhex("74020f0b")
                assert re.search(pattern, images["current"].read_bytes(), re.S), "fib was unprotected"
            for i in range(21):
                order = ["baseline", "current", "control"]
                order = order[i % 3:] + order[:i % 3]
                for tag in order:
                    stdout, ms = run([images[tag]])
                    assert stdout == expected
                    samples[tag].append(ms)
            med = {tag: statistics.median(values) for tag, values in samples.items()}
            ratio = med["current"] / med["baseline"]
            rows.append(dict(workload=name, source_sha256=hashlib.sha256(source.encode()).hexdigest(),
                             baseline_ms=med["baseline"], current_ms=med["current"],
                             ratio=ratio, within_three_percent=ratio <= 1.03,
                             no_guard_control_ms=med["control"],
                             total_guard_ratio=med["current"] / med["control"], samples_ms=samples))
            print(name, f"{med['baseline']:.3f} -> {med['current']:.3f} ms",
                  f"{ratio:.4f}x vs old cookie;",
                  f"{med['current']/med['control']:.4f}x vs no guard", flush=True)
    a.output.write_text(json.dumps(dict(
        baseline_compiler_sha256=hashlib.sha256(a.baseline.read_bytes()).hexdigest(),
        compiler_sha256=hashlib.sha256(current.read_bytes()).hexdigest(), rows=rows), indent=2) + "\n")


if __name__ == "__main__":
    main()
