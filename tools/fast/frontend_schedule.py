#!/usr/bin/env python3
"""Exact opcode traits and emitted-image equivalence across scheduling paths."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import resource
import subprocess
import tempfile

from frontend_bench import executable_sha
from fixture_source import unsafe_tasks

ROOT = Path(__file__).resolve().parents[2]
CC = ROOT / 'compilers/linux/compiler'
CORE = ROOT / 'tools/fast/native_core.sov'


def run(cmd):
    return subprocess.run(['timeout', '-k', '2s', '15s', *map(str, cmd)],
                          cwd=ROOT, capture_output=True, timeout=18)


def function(source, name):
    match = re.search(r'^' + re.escape(name) + r' [^\n]*:\n(.*?)(?=^[A-Za-z_]\w*(?: [\w ]+)?:|\Z)',
                      source, re.M | re.S)
    assert match, name
    return match.group(0)


def traits(tmp, core):
    definitions = set(range(3, 25)) | {27, 29, 30, 31, 32, 33, 36, 37, 38, 41, 45, 46} | set(range(48, 58))
    pure = set(range(3, 16)) | set(range(21, 25)) | {27, 29, 31, 32, 33, 34, 35, 36, 37, 38, 44} | set(range(52, 58))
    barrier = {1, 2, 25, 26, 28, 30, 34, 39, 40, 41, 42, 43, 47, 59, 60}
    call = {28, 41, 58, 59, 60}
    zero = {1, 2, 27, 29, 30, 31, 32, 33, 34, 35, 40, 41, 46, 47}
    one = {25, 26, 28, 36, 37, 38, 59, 60}
    sets = {'lir_x_defs': definitions, 'lir_x_pure': pure, 'lir_x_cse_bar': barrier,
            'lir_x_cse_pure': (set(range(3, 25)) - {19, 20}) | {27, 29},
            'lir_x_iscall': call, 'lir_x_fcls': set(range(52, 58))}
    names = [*sets, 'lir_x_reads']
    source = 'main:\n  op: 0 - 1\n  as long as op < 257\n'
    source += ''.join(f'    print {name}(op)\n' for name in names)
    source += '    op: op + 1\n  return 0\n'
    source += '\n'.join(function(core, name) for name in names)
    src, out = tmp / 'traits.sov', tmp / 'traits'
    src.write_text(source)
    p = run([CC, src, '-o', out]); assert p.returncode == 0, p.stderr
    p = run([out]); assert p.returncode == 0, p.stderr
    expected = []
    for op in range(-1, 257):
        expected += [int(op in sets[name]) for name in sets]
        expected.append(0 if op in zero else 1 if op in one else 2 if op == 39 else 3)
    assert list(map(int, p.stdout.split())) == expected, 'opcode traits changed semantics'
    return len(expected)


def eager_features(source):
    """Trace every applicability bailout, including the paths now skipped."""
    call = '  ot_bits: lir_x_features(ir_fn_start,ir_body_n)\n'
    assert source.count(call) == 2
    # Force both the initial walk and the post-transformation refresh. All
    # presence bits are set and LEA_LOC is clear, so every call executes.
    return source.replace(call, '  ot_bits: 9223372019674906623\n')


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--output', type=Path)
    a = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    core = CORE.read_text()
    # Both normal and diagnostic builds now keep the declaration index,
    # dependency scan and verifier. Only runtime-tail scheduling differs.
    assert core.count('  p3_mod_index(nlen)\n') == 1
    assert core.count('  dummy: dce_scan(nlen)\n') == 1
    tail = '      if root_tail > 0\n'
    guard = '      if root_tail is 0\n'
    assert core.count(guard) == core.count(tail) == 1
    forced = eager_features(core.replace(guard, '    if 0 is 1\n', 1).replace(tail, '      if 1 is 1\n', 1))
    cases = [
        ('runtime-free', 'main argc argv:\n    print argc + 6\n', b'7\n'),
        ('no-final-newline', 'main:\n    print 42', b'42\n'),
        ('public-runtime-export', 'main:\n    print arena_blank() > 0\n', b'1\n'),
        ('opaque-intrinsic', 'main:\n    print hw_avx2_have() >= 0\n', b'1\n'),
        ('opaque-call-and-pure-inline', '''plus x:
    return x + 41
main argc argv:
    p: syscall(9,0,4096,3,34,0 - 1,0)
    poke_i64(p,0,plus(argc))
    print peek_i64(p,0)
    ignored: syscall(11,p,4096,0,0,0,0)
''', b'42\n'),
    ]
    results = []
    with tempfile.TemporaryDirectory(prefix='sov-frontend-schedule-') as td:
        tmp = Path(td)
        trait_count = traits(tmp, core)
        src, eager = tmp / 'forced.sov', tmp / 'forced'
        src.write_text(forced)
        p = run([CC, src, '-o', eager, '--unsafe', '--allow-fs'])
        assert p.returncode == 0, p.stderr
        for name, text, expected in cases:
            src = tmp / (name + '.sov'); src.write_text(unsafe_tasks(text))
            images, hashes = [], {}
            for lane, cc in [('shipped', CC), ('forced-runtime-tail', eager)]:
                out = tmp / (name + '.' + lane)
                p = run([cc, src, '-o', out]); assert p.returncode == 0, (name, lane, p.stderr)
                images.append(executable_sha(out))
                hashes[lane] = hashlib.sha256(out.read_bytes()).hexdigest()
                p = run([out]); assert (p.returncode, p.stdout, p.stderr) == (0, expected, b''), (name, lane, p)
            assert len(set(images)) == 1, (name, 'image bytes differ beyond source build ID')
            results.append(dict(name=name, output_sha256=hashes, executable_sha256=images[0], passed=True))
            print('ok', name, flush=True)
        # The real core and every Goose source must retain their executable
        # bytes with every pipeline call forced on. Runtime-tail source IDs
        # may differ, which executable_sha validates and excludes explicitly.
        for source in [CORE, *sorted((ROOT / 'tests/goose').glob('*.sov'))]:
            hashes = []; bins = []
            for lane, cc in [('shipped', CC), ('forced', eager)]:
                out = tmp / ('corpus.' + lane)
                p = run([cc, source, '-o', out, '--unsafe', '--allow-fs'])
                assert p.returncode == 0, (source.name, lane, p.stderr)
                hashes.append(executable_sha(out)); bins.append(out)
            if hashes[0] != hashes[1]:
                assert source.name == 'tree.sov', (source.name, 'scheduling changed emitted code')
                ra, rb = run([bins[0]]), run([bins[1]])
                assert (ra.returncode, ra.stdout) == (rb.returncode, rb.stdout), (source.name, 'forced scheduling changed behavior')
            results.append(dict(name=str(source.relative_to(ROOT)),
                                executable_sha256=hashes[0], passed=True))
    report = dict(compiler_sha256=hashlib.sha256(CC.read_bytes()).hexdigest(),
                  source_sha256=hashlib.sha256(CORE.read_bytes()).hexdigest(),
                  exact_trait_answers=trait_count, cases=results, passed=True)
    if a.output:
        a.output.write_text(json.dumps(report, indent=2) + '\n')
    print(f'{trait_count} exact opcode answers and {len(results)} scheduling/tail cases passed')


if __name__ == '__main__':
    main()
