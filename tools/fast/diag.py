#!/usr/bin/env python3
"""Positioned diagnostics survive authoritative IR lowering and row splicing.

Every fixture runs with the shipped compiler and a private SSA-checked build.
The two builds must produce exactly the same diagnostic and no output image.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]

CASES = [
    ('undefined-name', "main:\n    x: undefined_global_here + 1\n    print x\n", 'undefined_global_here', 2, 8),
    ('undefined-call', "main:\n    print 1\n    y: 2\n    print nosuch(y)\n", 'nosuch', 4, None),
    ('zero-argument', "main:\n    print 1\n    print missing_zero()\n", 'missing_zero', 3, None),
    ('nested-argument', "identity x:\n    return x\nmain:\n    print identity(missing_nested())\n", 'missing_nested', 4, None),
    ('loop-call', "main argc argv:\n    i: 0\n    as long as i < argc\n        print missing_loop(i)\n        i: i + 1\n", 'missing_loop', 4, None),
    ('conditional-call', "main argc argv:\n    if argc > 0\n        print missing_conditional(argc)\n", 'missing_conditional', 3, None),
    ('after-specialization', "inc x:\n    return x + 1\nmain:\n    k: inc(3)\n    print k\n    print missing_spliced(k)\n", 'missing_spliced', 6, None),
    ('after-task-reuse', "other a:\n    return resolved(a)\nresolved a:\n    return a + 1\nmain:\n    print other(2)\n    print missing_later()\n", 'missing_later', 7, None),
    ('forward-call-before-unresolved', "main:\n    print forward(3)\n    print missing_forward()\nforward x:\n    return x + 1\n", 'missing_forward', 3, None),
    ('parser-fallback', "main:\n    p: _sov_alloc(8)\n    print peek_byte(p, 0)\n    print missing_fallback()\n", 'missing_fallback', 4, None),
    ('unresolved-runtime-prefix', "main:\n    print _sov_missing_call()\n", '_sov_missing_call', 2, None),
    ('duplicate', "f a:\n    return a\ng a:\n    return a\nf a:\n    return a + 1\n", 'f', 5, 1),
]

def run(cmd):
    return subprocess.run(list(map(str, cmd)), cwd=ROOT, capture_output=True, timeout=4)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--compiler', default='compilers/linux/compiler')
    ap.add_argument('--output')
    args = ap.parse_args()
    compiler = ROOT / args.compiler
    results = []
    with tempfile.TemporaryDirectory(prefix='sov-diag-', dir=os.environ.get('TMPDIR')) as td:
        tmp = Path(td)
        core = (ROOT / 'tools/fast/native_core.sov').read_text()
        assert core.count('SSA_CHECK: 0') == 1
        checked_src = tmp / 'checked.sov'
        checked_src.write_text(core.replace('SSA_CHECK: 0', 'SSA_CHECK: 1'))
        checked = tmp / 'checked'
        p = run([compiler, checked_src, '-o', checked, '--unsafe', '--allow-fs'])
        assert p.returncode == 0, ('SSA compiler', p.returncode, p.stdout, p.stderr)
        for name, source, symbol, line, column in CASES:
            src = tmp / (name + '.sov')
            src.write_text(source)
            out = tmp / name
            first = None
            for lane, cc in [('shipped', compiler), ('ssa', checked)]:
                p = run([cc, src, '-o', out, '--unsafe'])
                msg = (p.stdout + p.stderr).decode(errors='replace').strip()
                assert p.returncode == 2, (name, lane, p.returncode, msg)
                assert not out.exists(), (name, lane, 'failed compile emitted an image')
                where = str(src) + ':' + str(line) + ':'
                if column is not None:
                    where += str(column) + ': error:'
                assert where in msg, (name, lane, 'position', msg, where)
                if name == 'duplicate':
                    assert "duplicate top-level definition 'f'" in msg and 'first defined at line 1' in msg, (name, lane, msg)
                else:
                    assert "unresolved symbol '" + symbol + "'" in msg, (name, lane, msg)
                if first is None:
                    first = msg
                assert msg == first, (name, 'SSA changed diagnostic', first, msg)
            results.append(dict(name=name, source_sha256=hashlib.sha256(source.encode()).hexdigest(),
                                line=line, column=column, symbol=symbol, lanes=2, passed=True))
            print('ok', name, 'line', line, 'both lanes')
    result = dict(compiler_sha256=hashlib.sha256(compiler.read_bytes()).hexdigest(), cases=results, passed=True)
    if args.output:
        (ROOT / args.output).write_text(json.dumps(result, indent=2) + '\n')
    print(f'{len(results)}/{len(CASES)} diagnostic fixtures, shipped/SSA diagnostics identical')
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
