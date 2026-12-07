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
from driver_packs import backend
CC = backend()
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
    # Force every presence bailout, including the post-transformation refresh.
    # GVN versus block CSE selects a distinct optimization algorithm; retain
    # the real loop fact for those two choices while forcing applicability.
    forced = source.replace(call, '  ot_bits: 9223372019674906623\n')
    selectors = [
        '    if BREADTH_PASS is 1 and band(ot_bits,2305843009213693952) is not 0\n      dummy: lir_x_gvn',
        '      if band(ot_bits,2305843009213693952) is not 0\n        dummy: lir_x_gvn',
    ]
    for selector in selectors:
        assert forced.count(selector) == 1
        forced = forced.replace(selector, selector.replace('ot_bits', 'lir_x_features(ir_fn_start,ir_body_n)'), 1)
    return forced


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--output', type=Path)
    a = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    core = CORE.read_text()
    # Keep the declaration index, dependency scan and verifier in both lanes.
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
        # An edited compiler cannot install the canonical complete template
        # table. Compare the full compiler in the same source-seed state on
        # both sides, then require both results to recover the shipped image.
        seed_compilers = {}
        install = 'native_install_ok:\n'
        assert core.count(install) == forced.count(install) == 1
        for lane, text in [('normal', core), ('forced', forced)]:
            src = tmp / ('seed-' + lane + '.sov')
            src.write_text(text.replace(install, install + '  return 0\n', 1))
            compiler = tmp / ('seed-' + lane)
            p = run([CC, src, '-o', compiler, '--unsafe', '--allow-fs'])
            assert p.returncode == 0, (lane, p.stderr)
            seed_compilers[lane] = compiler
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
        # Compare every executable byte except the validated source build ID.
        for source in [CORE, *sorted((ROOT / 'tests/goose').glob('*.sov'))]:
            hashes = []; bins = []
            compilers = seed_compilers.items() if source == CORE else [('shipped', CC), ('forced', eager)]
            for lane, cc in compilers:
                out = tmp / ('corpus.' + lane)
                p = run([cc, source, '-o', out, '--unsafe', '--allow-fs'])
                assert p.returncode == 0, (source.name, lane, p.stderr)
                hashes.append(executable_sha(out)); bins.append(out)
            if hashes[0] != hashes[1]:
                assert source.name == 'tree.sov', (source.name, 'scheduling changed emitted code')
                ra, rb = run([bins[0]]), run([bins[1]])
                assert (ra.returncode, ra.stdout) == (rb.returncode, rb.stdout), (source.name, 'forced scheduling changed behavior')
            recovery = []
            if source == CORE:
                for lane, compiler in zip(seed_compilers, bins):
                    previous = compiler
                    stages = []
                    for generation in range(3):
                        image = tmp / ('recovery-' + lane + '-' + str(generation))
                        p = run([previous, CORE, '-o', image, '--unsafe', '--allow-fs'])
                        assert p.returncode == 0, (lane, generation, p.stderr)
                        stages.append(hashlib.sha256(image.read_bytes()).hexdigest())
                        previous = image
                    assert previous.read_bytes() == CC.read_bytes(), (lane, 'canonical compiler did not recover')
                    assert stages[-1] == stages[-2], (lane, 'canonical recovery is not stable')
                    recovery.append(dict(lane=lane, generation_sha256=stages, passed=True))
            results.append(dict(name=str(source.relative_to(ROOT)),
                                executable_sha256=hashes[0], recovery=recovery, passed=True))
    report = dict(compiler_sha256=hashlib.sha256(CC.read_bytes()).hexdigest(),
                  source_sha256=hashlib.sha256(CORE.read_bytes()).hexdigest(),
                  exact_trait_answers=trait_count, cases=results, passed=True)
    if a.output:
        a.output.write_text(json.dumps(report, indent=2) + '\n')
    print(f'{trait_count} exact opcode answers and {len(results)} scheduling/tail cases passed')


if __name__ == '__main__':
    main()
