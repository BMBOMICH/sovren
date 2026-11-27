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
    print zeroed(rt, 66)
    print zeroed(copied, 32)
    copied: _sov_heap_alloc(32)
    _sov_free(copied)
    poke_byte(key, 0, bxor(peek_byte(key, 0), 2))
    rt: secret_open(box, 65, key)
    print zeroed(rt, 66)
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
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output", type=Path)
    a = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    results = []
    lanes = [("x86-64", [], "compilers/linux/compiler", 25),
             ("arm64-qemu", ["qemu-aarch64"], "compilers/linux/arm64/compiler.arm64", 216)]
    with tempfile.TemporaryDirectory(prefix="sov-secret-memory-") as tmp:
        tmp = Path(tmp)
        for lane, prefix, compiler, mremap in lanes:
            row = dict(lane=lane, compiler_sha256=hashlib.sha256(
                (ROOT / compiler).read_bytes()).hexdigest(), checks=[])
            for name, source, want in [("registry", REGISTRY, REGISTRY_WANT),
                                        ("copied-key", KEYS, [1] * 6),
                                        ("harden", HARDEN, [1, 1, 1, 0, 1])]:
                src, out = tmp / f"{lane}-{name}.sov", tmp / f"{lane}-{name}"
                if lane == "x86-64" and name == "harden":
                    source = DENY + source.replace("    return 0\n", """    print deny_sys(149)
    print secret_noswap() > 0
    return 0
""")
                    want = [1, 1, 1, 0, 1, 1, 0]
                src.write_text(source)
                p = run([*prefix, ROOT / compiler, src, "-o", out, "--unsafe"])
                assert p.returncode == 0, (lane, name, p.stderr)
                p = run([*prefix, out])
                assert p.returncode == 0 and not p.stderr, (lane, name, p.returncode, p.stderr)
                got = list(map(int, p.stdout.split()))
                # QEMU user mode does not install guest seccomp filters, and
                # its mlock/prctl behavior differs; retain memory/key checks.
                if lane == "arm64-qemu" and name == "harden":
                    assert got[:2] == [1, 1], (lane, name, got)
                else:
                    assert got == want, (lane, name, got, want)
                row["checks"].append(dict(id=name, values=got, passed=True))
            if lane == "x86-64":
                # A fresh process is required: once mlock is denied in secret
                # mode even the next BPF-buffer allocation must fail closed.
                src, out = tmp / "prctl-denied.sov", tmp / "prctl-denied"
                src.write_text("use secret\n" + DENY + "main:\n    print deny_sys(157)\n    print secret_lockdown()\n    return 0\n")
                p = run([ROOT / compiler, src, "-o", out, "--unsafe"])
                assert p.returncode == 0, p.stderr
                p = run([out])
                assert (p.returncode, p.stdout, p.stderr) == (0, b"1\n0\n", b""), p
                row["checks"].append(dict(id="lockdown-prctl-denied", passed=True))
                src, out = tmp / "grow-denied.sov", tmp / "grow-denied"
                src.write_text(fault_source(mremap))
                p = run([ROOT / compiler, src, "-o", out, "--unsafe"])
                assert p.returncode == 0, p.stderr
                p = run([out])
                assert p.returncode == 3 and b"out of memory" in p.stderr and not p.stdout, p
                row["checks"].append(dict(id="registry-growth-denied", passed=True))
            results.append(row)
            print("ok", lane, [c["id"] for c in row["checks"]], flush=True)
    if a.output:
        a.output.write_text(json.dumps(dict(passed=True, lanes=results), indent=2) + "\n")


if __name__ == "__main__":
    main()
