#!/usr/bin/env python3
"""Whole-mapping self-append: promotion, decline, wipe and remap failure."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
CHECK = """check p n:
    i: 0
    as long as i < n
        if peek_byte(p, i) is not 65 + i % 23
            return 0
        i: i + 1
    return 1
fill p n:
    i: 0
    as long as i < n
        poke_byte(p, i, 65 + i % 23)
        i: i + 1
    poke_byte(p, n, 0)
    return 0
twice p n:
    return check(p,n) and check(p + n,n) and peek_byte(p,n + n) is 0
"""
# Deny only mremap, after allowing the ordinary runtime policy to be installed.
DENY = """deny_remap:
    f: _sov_bump_alloc(32)
    j: _sov_bpf_ins(f, 0, 32, 0, 0, 0)
    j: _sov_bpf_ins(f, j, 21, 0, 1, 25)
    j: _sov_bpf_ins(f, j, 6, 0, 0, 327692)
    j: _sov_bpf_ins(f, j, 6, 0, 0, 2147418112)
    prog: _sov_bump_alloc(16)
    poke_i64(prog, 0, j)
    poke_i64(prog, 8, f)
    return _sov_prctl(38, 1, 0, 0, 0) is 0 and _sov_prctl(22, 2, prog, 0, 0) is 0
"""


def sources():
    for k in range(12, 20):
        cap = 16 << k
        for mode, n in [('page-slack', cap // 2), ('remap', cap - 1)]:
            yield f'class-{k}-{mode}', CHECK + f"""main:
    a: _sov_class_alloc({cap})
    fill(a,{n})
    before: _sov_span_count()
    out: _sov_strcat(a,a)
    print twice(out,{n})
    print peek_i64(out,0 - 24) is 0 - 2
    print peek_i64(out,0 - 32) is {n * 2 + 1}
    print _sov_span_count() is before
    print _sov_block_owned(out)
    print {'out is a' if mode == 'page-slack' else 'out > 0'}
    _sov_free(out)
    print _sov_span_count() is before - 1
    return 0
""", [1] * 7
    yield 'large-grow', CHECK + """main:
    n: 8388608
    a: _sov_class_alloc(n + 1)
    fill(a,n)
    before: _sov_span_count()
    out: _sov_strcat(a,a)
    print twice(out,n)
    print peek_i64(out,0 - 24) is 0 - 2
    print _sov_span_count() is before
    print _sov_block_owned(out)
    _sov_free(out)
    print _sov_span_count() is before - 1
    return 0
""", [1] * 5
    yield 'nonlast-retains-alias', CHECK + """main:
    a: _sov_class_alloc(65536)
    fill(a,65535)
    other: _sov_class_alloc(32)
    out: _sov_strcat(a,a)
    print out is not a
    print twice(out,65535)
    print check(a,65535)
    print peek_i64(a,0 - 24) is 12
    _sov_free(out)
    _sov_free(a)
    _sov_free(other)
    return 0
""", [1] * 4
    yield 'secret-mode', CHECK + """main:
    a: _sov_class_alloc(65536)
    fill(a,65535)
    print _sov_heap_lockdown()
    print _sov_strcat_grow_self(a,65535,131071) is 0
    print check(a,65535)
    print peek_i64(a,0 - 24) is 12
    _sov_free(a)
    return 0
""", [1] * 4
    # Direct helper calls isolate eligibility without freeing corrupt headers.
    changes = [
        ('bad-magic', 'poke_i64(a,0 - 8,0)', 'poke_i64(a,0 - 8,magic)'),
        ('bad-class', 'poke_i64(a,0 - 24,11)', 'poke_i64(a,0 - 24,12)'),
        ('bad-capacity', 'poke_i64(a,0 - 32,65535)', 'poke_i64(a,0 - 32,65536)'),
        ('bad-registry-length', 'poke_i64(reg,24 + ix * 16,65569)', 'poke_i64(reg,24 + ix * 16,65568)'),
        ('missing-registry-base', 'poke_i64(reg,16 + ix * 16,0)', 'poke_i64(reg,16 + ix * 16,a - 32)'),
    ]
    for name, change, restore in changes:
        yield name, CHECK + f"""main:
    a: _sov_class_alloc(65536)
    fill(a,65535)
    magic: peek_i64(a,0 - 8)
    reg: _sov_span_reg()
    ix: _sov_span_count() - 1
    {change}
    print _sov_strcat_grow_self(a,65535,131071) is 0
    {restore}
    print check(a,65535)
    print peek_i64(a,0 - 24) is 12
    _sov_free(a)
    return 0
""", [1] * 3
    for name, size, n, need in [
        ('pooled-class', 256, 255, 511),
        ('small-single-block', 4096, 4095, 8191),
        ('equal-capacity', 65536, 32767, 65536),
        ('shrink-class', 65536, 31, 63),
        ('shrink-large', 8388609, 31, 63),
    ]:
        yield name, CHECK + f"""main:
    a: _sov_class_alloc({size})
    fill(a,{n})
    cap: peek_i64(a,0 - 32)
    print _sov_strcat_grow_self(a,{n},{need}) is 0
    print peek_i64(a,0 - 32) is cap
    print check(a,{n})
    _sov_free(a)
    return 0
""", [1] * 3
    yield 'bump-declines', CHECK + """main:
    a: _sov_bump_alloc(65536)
    fill(a,65535)
    print _sov_strcat_grow_self(a,65535,131071) is 0
    print check(a,65535)
    return 0
""", [1] * 2
    yield 'remap-denied-fallback-wipes', CHECK + DENY + """main:
    print deny_remap()
    a: _sov_class_alloc(65536)
    fill(a,65535)
    magic: peek_i64(a,0 - 8)
    out: _sov_strcat(a,a)
    print twice(out,65535)
    print out is not a
    print peek_i64(a,0 - 8) is not magic
    good: 1
    i: 0
    as long as i < 65536
        if peek_byte(a,i) is not 0
            good: 0
        i: i + 1
    print good
    _sov_free(out)
    return 0
""", [1] * 5
    yield 'page-slack-under-remap-denial', CHECK + DENY + """main:
    print deny_remap()
    a: _sov_class_alloc(65536)
    fill(a,32768)
    out: _sov_strcat(a,a)
    print out is a
    print twice(out,32768)
    print peek_i64(out,0 - 24) is 0 - 2
    _sov_free(out)
    return 0
""", [1] * 4


def qualify(compiler):
    compiler = Path(compiler).resolve()
    rows = []
    with tempfile.TemporaryDirectory(prefix='sov-strcat-growth-') as directory:
        directory = Path(directory)
        for name, source, want in sources():
            src, image = directory / (name + '.sov'), directory / name
            src.write_text(source)
            p = subprocess.run([str(compiler), str(src), '-o', str(image), '--unsafe'],
                               cwd=ROOT, capture_output=True, timeout=30)
            assert p.returncode == 0, (name, 'compile', p.returncode, p.stderr)
            p = subprocess.run([str(image)], cwd=ROOT, capture_output=True, timeout=15)
            assert p.returncode == 0 and not p.stderr, (name, p.returncode, p.stderr)
            got = list(map(int, p.stdout.split()))
            assert got == want, (name, got, want)
            rows.append(dict(name=name, checks=len(want), passed=True,
                             source_sha256=hashlib.sha256(source.encode()).hexdigest()))
            print('ok', name, flush=True)
    return dict(passed=True, compiler_sha256=hashlib.sha256(compiler.read_bytes()).hexdigest(),
                runtime_sha256=hashlib.sha256((ROOT / 'tools/fast/rt.sov').read_bytes()).hexdigest(),
                cases=rows, assertions=sum(r['checks'] for r in rows))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compiler', type=Path, default=ROOT / 'compilers/linux/compiler')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    report = qualify(args.compiler)
    if args.output:
        args.output.write_text(json.dumps(report, indent=2) + '\n')
    print(f"{len(report['cases'])} growth cases; {report['assertions']} assertions")


if __name__ == '__main__':
    main()
