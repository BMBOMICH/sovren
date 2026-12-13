#!/usr/bin/env python3
"""Live secret coverage, growing mmap ownership and copied-key cleanup."""
import argparse
import hashlib
import json
from pathlib import Path
import resource
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
REGISTRY = """main:
    hb: _sov_heap_base()
    initial: _sov_heap_len()
    p: _sov_bump_alloc(32769)
    print _sov_heap_len() >= p + 32769 - hb
    before: _sov_span_count()
    ptrs: _sov_bump_alloc(520 * 8)
    i: 0
    as long as i < 520
        q: _sov_heap_alloc(4096)
        poke_i64(ptrs, i * 8, q)
        poke_byte(q, 4095, 77)
        i: i + 1
    print _sov_span_count() - before
    good: 1
    i: 0
    as long as i < 520
        q: peek_i64(ptrs, i * 8)
        if _sov_span_base(before + i) is not q - 32
            good: 0
        if _sov_span_len(before + i) is not 4128
            good: 0
        if peek_byte(q, 4095) is not 77
            good: 0
        i: i + 1
    print good
    print _sov_span_base(0 - 1)
    print _sov_span_len(_sov_span_count())
    before: _sov_span_count()
    big0: _sov_heap_alloc(8388624)
    big1: _sov_heap_alloc(8388640)
    big2: _sov_alloc(8388656)
    print _sov_span_count() - before
    print peek_i64(big2, 0 - 24)
    _sov_free(big1)
    print _sov_span_count() - before
    print _sov_span_base(before + 1) is big2 - 32
    _sov_free(big2)
    _sov_free(big0)
    print _sov_span_count() is before
    i: 0
    good: 1
    as long as i < _sov_span_count()
        if _sov_madvise(_sov_span_base(i), _sov_span_len(i), 16) is not 0
            good: 0
        i: i + 1
    print good
    return 0
"""
REGISTRY_WANT = [1, 520, 1, 0, 0, 3, -2, 2, 1, 1, 1]

KEYS = """use secret
zeroed p n:
    i: 0
    as long as i < n
        if peek_byte(p, i) is not 0
            return 0
        i: i + 1
    return 1
main:
    key: _sov_heap_alloc(32)
    pt: _sov_heap_alloc(65)
    i: 0
    as long as i < 65
        poke_byte(pt, i, i + 1)
        if i < 32
            poke_byte(key, i, i + 7)
        i: i + 1
    box: secret_seal(pt, 65, key)
    # Reserve then release the exact next 32-byte block. The output is 66
    # bytes, so this becomes secret_open's copied key, not its output/tag.
    copied: _sov_heap_alloc(32)
    _sov_free(copied)
    rt: secret_open(box, 65, key)
    print ct_eq(rt, pt, 65)
    print zeroed(copied, 32)
    copied: _sov_heap_alloc(32)
    _sov_free(copied)
    poke_byte(box, 16 + 65, bxor(peek_byte(box, 16 + 65), 1))
    rt: secret_open(box, 65, key)
    print rt is 0
    print zeroed(copied, 32)
    copied: _sov_heap_alloc(32)
    _sov_free(copied)
    poke_byte(key, 0, bxor(peek_byte(key, 0), 2))
    rt: secret_open(box, 65, key)
    print rt is 0
    print zeroed(copied, 32)
    return 0
"""
HARDEN = """use secret
main:
    base: _sov_heap_base()
    initial: _sov_heap_len()
    p: _sov_bump_alloc(65537)
    expected: p + 65537 - base
    print _sov_heap_len() >= expected
    print secret_harden() is 2 * (_sov_span_count() + 1)
    print secret_lockdown()
    print _sov_prctl(3, 0, 0, 0, 0)
    print secret_noswap() > 0
    return 0
"""


DENY = """deny_sys nr:
    f: _sov_bump_alloc(32)
    j: _sov_bpf_ins(f, 0, 32, 0, 0, 0)
    j: _sov_bpf_ins(f, j, 21, 0, 1, nr)
    j: _sov_bpf_ins(f, j, 6, 0, 0, 327681)
    j: _sov_bpf_ins(f, j, 6, 0, 0, 2147418112)
    prog: _sov_bump_alloc(16)
    poke_i64(prog, 0, j)
    poke_i64(prog, 8, f)
    return _sov_prctl(22, 2, prog, 0, 0) is 0
"""


def run(command):
    return subprocess.run(["timeout", "-k", "2s", "15s", *map(str, command)],
                          cwd=ROOT, capture_output=True, timeout=18)


def fault_source(mremap):
    return f"""main:
    hb: _sov_heap_base()
    registry: _sov_span_reg()
    cap: peek_i64(registry, 8)
    i: _sov_span_count()
    as long as i < cap
        _sov_span_add(hb, 4096)
        i: i + 1
    f: _sov_bump_alloc(32)
    j: _sov_bpf_ins(f, 0, 32, 0, 0, 0)
    j: _sov_bpf_ins(f, j, 21, 0, 1, {mremap})
    j: _sov_bpf_ins(f, j, 6, 0, 0, 327692)
    j: _sov_bpf_ins(f, j, 6, 0, 0, 2147418112)
    prog: _sov_bump_alloc(16)
    poke_i64(prog, 0, j)
    poke_i64(prog, 8, f)
    if _sov_prctl(38, 1, 0, 0, 0) is not 0
        return 90
    if _sov_prctl(22, 2, prog, 0, 0) is not 0
        return 91
    p: _sov_heap_alloc(4096)
    print 999
    return 0
"""


def main():
    import sys
    sys.path.insert(0, str(ROOT / "tools/verification"))
    from case_batch import arguments, native_arm64, run_batch
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output", type=Path)
    ap.add_argument("--lane", choices=("all", "x86", "arm64"), default="all")
    arguments(ap)
    a = ap.parse_args()
    # Cap this controller while retaining the parent ceiling for the separately
    # bounded full-system QEMU transport (2 GiB including guest infrastructure).
    _, ceiling = resource.getrlimit(resource.RLIMIT_AS)
    resource.setrlimit(resource.RLIMIT_AS, (min(1024 ** 3, ceiling) if ceiling >= 0 else 1024 ** 3, ceiling))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    if a.lane in ("all", "arm64") and not native_arm64() and (not a.arm64_kernel or not a.arm64_kernel.is_file()):
        ap.error("ARM64 secret-memory checks require native ARM64 Linux or --arm64-kernel")
    results = []
    with tempfile.TemporaryDirectory(prefix="sov-secret-memory-") as tmp:
        work = a.artifacts or (a.output.parent / (a.output.stem + "-artifacts") if a.output else Path(tmp) / "artifacts")
        work.mkdir(parents=True, exist_ok=False)
        for lane, compiler, mremap in [("x86", "compilers/linux/compiler", 25),
                                       ("arm64", "compilers/linux/arm64/compiler.arm64", 216)]:
            if a.lane != "all" and a.lane != lane:
                continue
            specs = [
                ("registry", REGISTRY, REGISTRY_WANT, 0),
                ("copied-key", KEYS, [1] * 6, 0),
                ("harden", HARDEN, [1, 1, 1, 0, 1], 0),
                ("lockdown-prctl-denied", "use secret\n" + DENY + "main:\n    print deny_sys(157)\n    print secret_lockdown()\n    return 0\n" if lane == "x86" else "use secret\n" + DENY + "main:\n    print deny_sys(167)\n    print secret_lockdown()\n    return 0\n", [1, 0], 0),
                ("registry-growth-denied", fault_source(mremap), None, 3),
            ]
            if lane == "x86":
                name, source, _, code = specs[2]
                source = DENY + source.replace("    return 0\n", "    print deny_sys(149)\n    print secret_noswap() > 0\n    return 0\n")
                specs[2] = (name, source, [1, 1, 1, 0, 1, 1, 0], code)
            cases = [dict(name=name, source=source, flags=["--unsafe"]) for name, source, _, _ in specs]
            observed = run_batch(compiler=ROOT / compiler, cases=cases, lane=lane,
                                 evidence=work / lane, kernel=a.arm64_kernel, child_timeout=30)
            checks = []
            for (name, _, want, code), record in zip(specs, observed):
                build, execute = record["build"], record["execute"]
                stdout = "".join(str(value) + "\n" for value in want) if want is not None else ""
                good = bool(build["rc"] == 0 and execute and execute["rc"] == code
                            and execute["stdout"] == stdout
                            and ((not execute["stderr"]) if code == 0 else "out of memory" in execute["stderr"]))
                checks.append(dict(id=name, passed=good, build=build, execute=execute,
                                   expected_rc=code, expected_stdout=stdout))
            results.append(dict(lane=lane, compiler_sha256=hashlib.sha256((ROOT / compiler).read_bytes()).hexdigest(),
                                execution_scope="native x86-64 Linux" if lane == "x86" else "native ARM64 Linux" if native_arm64() else "full-system ARM64 Linux guest; QEMU TCG; no native hardware claim",
                                checks=checks))
            print(lane, sum(check["passed"] for check in checks), "/", len(checks), "secret-memory contracts", flush=True)
    expected_lanes = 2 if a.lane == "all" else 1
    passed = len(results) == expected_lanes and all(len(row["checks"]) == 5 and all(check["passed"] for check in row["checks"]) for row in results)
    report = dict(passed=passed, lanes=results, expected_cases=5 * expected_lanes,
                  scope="Full exact outputs and statuses; ARM64 compiler and program execute under an actual guest kernel or native ARM64, including hardening and failure injections.")
    if a.output:
        a.output.write_text(json.dumps(report, indent=2) + "\n")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
