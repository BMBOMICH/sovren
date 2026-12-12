#!/usr/bin/env python3
"""Bounded timing samples and same-sweep Welch screening; never a CT proof."""
import argparse
import json
import math
import os
from pathlib import Path
import statistics
import tempfile
from common import ROOT, constrain, pins, report, run, sha

def inventory():
    return [(lane, "p256", i) for lane, pairs in (("x86", 10), ("arm64", 6))
            for i in range(pairs * 2)] + [
                (lane, "aes", i) for lane in ("x86", "arm64") for i in range(10)]
def check_id(lane, cipher, index):
    return f"security-dudect-{lane}-{cipher}-{index:02}"
def cycle_source(cipher, index):
    if cipher == "p256":
        return f"""use p256
main:
    p2c: p2_init()
    k: _sov_heap_alloc(64)
    out: _sov_heap_alloc(192)
    p2_zero(k, 8)
    seed: hw_cycles()
    cls: {index % 2}
    if cls is 0
        poke_i64(k, 0, 305419896)
        poke_i64(k, 8, 2596069104)
    if not
        i: 0
        as long as i < 8
            seed: wrap_add(wrap_mul(seed, 1664525), 1013904223)
            poke_i64(k, i * 8, band(seed, 4294967295))
            i: i + 1
    c1: hw_cycles()
    p2_pt_mul(p2c, out, p2c + 320, k)
    c2: hw_cycles()
    print cls
    print c1
    print c2
    return 0
"""
    return """use aes
main:
    st: _sov_heap_alloc(16)
    i: 0
    as long as i < 16
        poke_byte(st, i, i)
        i: i + 1
    ae_sub(st)
    seed: 610839776
    n: 0
    as long as n < 200
        cls: n % 2
        i: 0
        as long as i < 16
            if cls is 0
                poke_byte(st, i, 90)
            if not
                seed: wrap_add(wrap_mul(seed, 1664525), 1013904223)
                poke_byte(st, i, band(bshr(seed, 16), 255))
            i: i + 1
        c1: hw_cycles()
        ae_sub(st)
        c2: hw_cycles()
        print cls
        print c1
        print c2
        n: n + 1
    return 0
"""

def source(cipher, index, monotonic=False):
    text = cycle_source(cipher, index)
    if not monotonic:
        return text
    # QEMU's emulated architectural counter can move backwards on a
    # virtualized host. Use the guest kernel's monotonic clock for this
    # explicitly emulated screen; native lanes retain hardware cycles.
    helper = """timing_now timer:
    unsafe:
        rc: syscall(113,1,timer,0,0,0,0)
        if rc is not 0
            trap()
        return peek_i64(timer,0) * 1000000000 + peek_i64(timer,8)
"""
    text = text.replace("main:\n", "main:\n    timer: _sov_heap_alloc(16)\n", 1)
    text = text.replace("c1: hw_cycles()", "c1: timing_now(timer)")
    text = text.replace("c2: hw_cycles()", "c2: timing_now(timer)")
    return helper + text


def aggregate(path, before):
    from sweep_receipts import NONCE_ENV, require_current_samples
    session = os.environ.get(NONCE_ENV)
    evidence = json.loads(path.read_bytes())
    checks = require_current_samples(evidence, before, session)
    expected = {check_id(*r) for r in inventory()}
    if set(checks) != expected:
        raise ValueError("all current timing sample processes are required")
    groups = {(lane, cipher): [[], []] for lane in ("x86", "arm64") for cipher in ("p256", "aes")}
    counters = {key: set() for key in groups}
    bad = []
    for lane, cipher, index in inventory():
        name = check_id(lane, cipher, index)
        entry = checks[name]
        payload = entry.get("evidence") or {}
        if (entry.get("passed") is not True or entry.get("rc") != 0 or payload.get("pass_all") is not True
                or payload.get("session_nonce") != session or payload.get("input_sha256") != before
                or payload.get("input_drift") is not False or payload.get("lane") != lane
                or payload.get("cipher") != cipher or payload.get("sample_index") != index):
            bad.append(name)
            continue
        counter = payload.get("timing_counter")
        unit = payload.get("timing_unit")
        if (counter, unit) not in (("hw_cycles", "cycles"), ("CLOCK_MONOTONIC", "ns")):
            raise ValueError("sample has an unknown timing counter or unit: " + name)
        counters[lane, cipher].add((counter, unit))
        if not isinstance(payload.get("samples"), list) or not payload["samples"]:
            raise ValueError("empty timing sample: " + name)
        for cls, elapsed in payload["samples"]:
            if type(cls) is not int or cls not in (0, 1) or type(elapsed) is not int or elapsed <= 0:
                raise ValueError("invalid timing sample: " + name)
            groups[lane, cipher][cls].append(elapsed)
    rows = []
    if bad:
        rows.append(dict(name="complete-current-samples", passed=False, unavailable=bad))
    for (lane, cipher), values in groups.items():
        units = counters[lane, cipher]
        if len(units) > 1:
            raise ValueError("mixed timing counters in " + lane + "-" + cipher)
        counter, unit = next(iter(units)) if units else (None, None)
        needed = (10 if lane == "x86" else 6) if cipher == "p256" else 1000
        count = list(map(len, values))
        row = dict(name=lane + "-" + cipher, passed=False, samples_per_class=count,
                   minimum_per_class=needed, threshold_abs_t=4.5,
                   timing_counter=counter, timing_unit=unit)
        if min(count) >= needed:
            means = list(map(statistics.mean, values))
            variances = list(map(statistics.variance, values))
            denominator = math.sqrt(sum(v / len(g) for v, g in zip(variances, values)))
            t = (means[0] - means[1]) / denominator if denominator else (
                0.0 if means[0] == means[1] else math.inf)
            row.update(mean_elapsed=means, welch_t=t if math.isfinite(t) else str(t),
                       passed=math.isfinite(t) and abs(t) <= 4.5)
        rows.append(row)
    return rows

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--lane", choices=("x86", "arm64"))
    p.add_argument("--cipher", choices=("p256", "aes"))
    p.add_argument("--index", type=int)
    p.add_argument("--aggregate", type=Path)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    constrain(); before = pins()
    if a.aggregate:
        try:
            rows = aggregate(a.aggregate, before)
        except (ValueError, KeyError, OSError) as exc:
            rows = [dict(name="complete-current-samples", passed=False, error=str(exc))]
        return report("timing-screen", rows, a.output, before,
                      scope="fresh samples in this sweep only; Welch screening is not a constant-time proof")
    if (a.lane, a.cipher, a.index) not in inventory():
        p.error("a valid lane, cipher and sample index are required")
    cpu = min(os.sched_getaffinity(0)); os.sched_setaffinity(0, {cpu})
    compiler = ROOT / ("compilers/linux/compiler" if a.lane == "x86"
                       else "compilers/linux/arm64/compiler.arm64")
    import platform
    native_arm = platform.machine().lower() in ("aarch64","arm64")
    runner = [] if a.lane == "x86" or native_arm else ["qemu-aarch64"]
    monotonic = bool(runner)
    text = source(a.cipher, a.index, monotonic=monotonic)
    with tempfile.TemporaryDirectory(prefix="sov-timing-sample-") as td:
        src = Path(td) / "sample.sov"; image = Path(td) / "program"
        src.write_text(text)
        build = run([*runner, compiler, src, "-o", image, "--unsafe"])
        execution = run([*runner, image]) if build["rc"] == 0 and image.is_file() else None
        samples = []
        try:
            vals = list(map(int, execution["stdout"].split())) if execution else []
            if len(vals) != (3 if a.cipher == "p256" else 600):
                raise ValueError("wrong sample count")
            for cls, c1, c2 in zip(vals[0::3], vals[1::3], vals[2::3]):
                if cls not in (0, 1) or c2 <= c1:
                    raise ValueError("invalid class or nonmonotonic counter")
                samples.append([cls, c2 - c1])
            ok = execution["rc"] == 0 and not execution["stderr"]
        except ValueError:
            ok = False
        row = dict(name=check_id(a.lane, a.cipher, a.index), passed=ok, build=build, execute=execution)
    return report("timing-sample", [row], a.output, before, lane=a.lane, cipher=a.cipher,
                  sample_index=a.index, runner=runner, native_arm64=a.lane == "arm64" and native_arm, samples=samples, pinned_cpu=cpu, source_sha256=sha(text.encode()),
                  timing_counter="CLOCK_MONOTONIC" if monotonic else "hw_cycles",
                  timing_unit="ns" if monotonic else "cycles",
                  scope="QEMU timing screen" if monotonic else "native hardware timing screen")
if __name__ == "__main__":
    raise SystemExit(main())
