#!/usr/bin/env python3
'''Dominating single-store forwarding and conservative counted-loop ranges.

Python integer/loop references, trap fixtures and private emission diagnostics.
All children run serially with bounded time/address space in temporary storage.
'''
import argparse
import hashlib
import json
import os
from pathlib import Path
import resource
import signal
import subprocess
import tempfile
import sys
sys.path.insert(0,"/root/sovren-fast/tools/fast")
from fixture_source import unsafe_tasks
from source_dependencies import stage_relative_includes

ROOT = Path("/root/sovren-fast")


def run(cmd):
    return subprocess.run([str(x) for x in cmd], cwd=ROOT, capture_output=True, timeout=4)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--compiler', default='compilers/linux/compiler')
    ap.add_argument('--output')
    a = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024**3, 1024**3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    compiler = ROOT/a.compiler
    rows = []
    with tempfile.TemporaryDirectory(prefix='sov-ranges-', dir=os.environ.get('TMPDIR')) as td:
        t = Path(td)
        core = Path('/root/sovren-fast/work/completion-20261207/feature-bce-intervals/native_core.sov').read_text()
        stage_relative_includes(Path("/root/sovren-fast/tools/fast/native_core.sov"),t,core)
        checked_src = t/'checked.sov'
        checked_src.write_text(core.replace('SSA_CHECK: 0', 'SSA_CHECK: 1', 1))
        checked = t/'checked'
        p = run([compiler, checked_src, '-o', checked, '--unsafe', '--allow-fs'])
        assert p.returncode == 0, ('checked build', p.returncode, p.stderr)
        anchor = '        poke_i64(lrf_p,0,lrf_w0 + lrf_new)\n'
        assert core.count(anchor) == 1
        core = core.replace(anchor, anchor + '        print 940\n        print lrf_op\n        print lrf_new\n', 1)
        anchor = '  if lsf_count > 0\n    lir_iv_ok: 0'
        assert core.count(anchor) == 1
        core = core.replace(anchor, '  if lsf_count > 0\n    print 941\n    print lsf_count\n    lir_iv_ok: 0', 1)
        core=core.replace('lir_x_sforward f n:','source_sforward f n:').replace('lir_x_sforward(','source_sforward(')
        ss = t/'trace.sov'; ss.write_text(core)
        trace = t/'trace'
        p = run([compiler, ss, '-o', trace, '--unsafe', '--allow-fs'])
        assert p.returncode == 0, ('trace build', p.returncode, p.stderr)

        def case(name, source, expected='', *, trap=False, minimum=0, exact=None, forwarded=None, reject=False):
            src = t/(name+'.sov'); src.write_text(unsafe_tasks(source))
            normal = t/name; diag = t/(name+'.trace')
            if reject:
                for builder in (compiler, trace, checked):
                    refused = run([builder, src, '-o', normal])
                    assert refused.returncode == 2 and b'local may be read before initialization' in refused.stderr, (name, refused)
                    assert not normal.exists(), (name, 'rejected program emitted an image')
                rows.append(dict(name=name, rejected_uninitialized=True, passed=True))
                print('ok', name, 'definite assignment rejects every compiler lane', flush=True)
                return
            p = run([compiler, src, '-o', normal])
            assert p.returncode == 0, (name, 'compile', p.returncode, p.stdout, p.stderr)
            p = run([trace, src, '-o', diag])
            assert p.returncode == 0, (name, 'trace compile', p.returncode, p.stdout, p.stderr)
            assert normal.read_bytes() == diag.read_bytes(), (name, 'diagnostic changed image')
            checked_out = t/(name+'.checked')
            cp = run([checked, src, '-o', checked_out])
            assert cp.returncode == 0, (name, 'SSA verification', cp.returncode, cp.stderr)
            assert normal.read_bytes() == checked_out.read_bytes(), (name, 'SSA_CHECK changed image')
            nums = list(map(int, p.stdout.split())); j = 0; changed = 0; copies = 0
            while j < len(nums):
                if nums[j] == 940:
                    assert nums[j+1:j+3] in [[16,22],[18,24]], (name, nums[j:j+3])
                    changed += 1; j += 3
                elif nums[j] == 941:
                    copies += nums[j+1]; j += 2
                else:
                    raise AssertionError((name, 'trace tag', nums[j:j+8]))
            assert changed >= minimum, (name, 'range proof did not fire', changed, minimum)
            if exact is not None:
                assert changed == exact, (name, 'unexpected guard removal', changed, exact)
            if forwarded is not None:
                assert copies == forwarded, (name, 'unsafe or missing forwarding', copies, forwarded)
            p = run([normal])
            if trap:
                assert p.returncode in [-signal.SIGILL, -signal.SIGFPE], (name, 'missing trap', p.returncode, p.stdout)
            else:
                assert p.returncode == 0 and p.stdout == expected.encode(), (name, p.returncode, p.stdout, expected, p.stderr)
            rows.append(dict(name=name, proved_arithmetic=changed, forwarded_loads=copies,
                             source_sha256=hashlib.sha256(source.encode()).hexdigest(),
                             image_sha256=hashlib.sha256(normal.read_bytes()).hexdigest(), passed=True))
            print('ok', name, changed, 'guards proved', copies, 'loads forwarded')

        nested = '''main:
    total: 0
    i: 0
    as long as i < 64
        j: 0
        as long as j < 17
            offset: (i * 17 + j) * 8
            total: total + offset
            j: j + 1
        i: i + 1
    print total
'''
        want = str(sum((i*17+j)*8 for i in range(64) for j in range(17)))+'\n'
        case('nested-index-proof', nested, want, minimum=5)
        case('single-store-bound', nested.replace('    total: 0', '    bound: 64\n    total: 0', 1).replace('i < 64', 'i < bound'), want, minimum=5)
        for start, stop, step, label in [(-2,3,1,'negative-init'), (0,6,2,'step-two')]:
            source = f'''main:
    total: 0
    i: {start}
    as long as i < {stop}
        total: total + i * 8
        i: i + {step}
    print total
'''
            case(label, source, str(sum(i*8 for i in range(start, stop, step)))+'\n', exact=2 if step==2 else 0)
        unknown = '''f n:
    total: 0
    i: 0
    as long as i < n
        total: total + i * 8
        i: i + 1
    return total
main argc argv:
    print f(argc)
'''
        case('unknown-bound', unknown, '0\n', exact=0)
        changed_counter = '''main:
    i: 0
    total: 0
    as long as i < 8
        total: total + i * 8
        if i < 4
            i: i + 1
        i: i + 1
    print total
'''
        case('multiple-counter-writes', changed_counter, str(sum(i*8 for i in [0,2,4,5,6,7]))+'\n', exact=0)
        bound = '''main:
    n: 8
    i: 0
    total: 0
    as long as i < n
        total: total + i * 8
        n: n - 1
        i: i + 1
    print total
'''
        case('mutated-bound', bound, '48\n', exact=0)
        inner_update = '''main:
    i: 0
    total: 0
    as long as i < 10
        j: 0
        as long as j < 3
            total: total + i
            i: i + 1
            j: j + 1
    print total
'''
        case('outer-update-inside-inner', inner_update, '66\n', exact=1)
        no_trip = '''main:
    i: 0
    as long as i < 0
        print 9223372036854775807 + i
        print i / 0
        i: i + 1
    print 42
'''
        case('zero-trip-trap-order', no_trip, '42\n')
        overflow = '''main argc argv:
    i: 0
    as long as i < 4
        unused: 9223372036854775807 + argc
        i: i + 1
    print 42
'''
        case('dead-overflow-retained', overflow, trap=True)
        case('domain-cap-retains-overflow', overflow.replace('9223372036854775807 + argc', '1152921504606846976 * 16'), trap=True)
        masked = '''main:
    p: _sov_alloc(8)
    poke_i64(p, 0, bshl(1, 63))
    x: peek_i64(p, 0)
    y: band(x, 255)
    print y + 1
    _sov_free(p)
'''
        case('signed-input-positive-mask', masked, '1\n', minimum=1)
        snapshot = '''main:
    p: _sov_alloc(8)
    poke_i64(p, 0, 7)
    saved: peek_i64(p, 0)
    poke_i64(p, 0, 99)
    print saved
    print peek_i64(p, 0)
    _sov_free(p)
'''
        case('stored-value-is-snapshot', snapshot, '7\n99\n')
        inner_snapshot = '''main:
    p: _sov_alloc(8)
    total: 0
    i: 0
    as long as i < 4
        poke_i64(p, 0, i + 7)
        saved: peek_i64(p, 0)
        j: 0
        as long as j < 5
            total: total + saved
            poke_i64(p, 0, 99)
            j: j + 1
        i: i + 1
    print total
    _sov_free(p)
'''
        case('outer-definition-survives-inner', inner_snapshot, '170\n')
        nondom = '''main argc argv:
    if argc is 1
        value: 7
    print value
'''
        case('single-store-nondominating', nondom, reject=True)
        alias = '''main:
    n: 7
    ptr: addr_of n
    poke_i64(ptr, 0, 9)
    print n
'''
        case('address-taken-no-forward', alias, '9\n', forwarded=0)
        bce = '''nested a:
    s: 0
    i: 0
    as long as i < 8
        j: 0
        as long as j < 4
            s: s + bounds_i64(a, i, 8)
            j: j + 1
        i: i + 1
    return s
main:
    a: _sov_slice_new(64)
    i: 0
    as long as i < 8
        bounds_poke(a, i, 8, i)
        i: i + 1
    print nested(a)
    _sov_slice_free(a)
'''
        case('nested-bce-matching-length', bce, '112\n', minimum=3)
        case('nested-bce-short-length-traps', bce.replace('bounds_i64(a, i, 8)', 'bounds_i64(a, i, 7)'), trap=True)
        overflow = '''main:
    p: _sov_alloc(8)
    poke_i64(p, 0, 9223372036854775807)
    i: peek_i64(p, 0)
    as long as i <= 9223372036854775807
        print i * 8
        i: i + 1
'''
        case('unknown-initial-counter-overflow', overflow, trap=True)
        values = [0, 1, -1, 10, -10, 1234567890, -1234567890,
                  9223372036854775807, -9223372036854775808]
        text = 'use num\nmain:\n' + ''.join(
            f'    print num_text({v})\n' for v in values)
        case('serial-loop-slot-lifetime', text,
             ''.join(str(v)+'\n' for v in values))
        saved_counter = '''main argc argv:
    i: argc
    saved: i
    as long as i < 8
        print saved
        i: i + 1
    print saved
    print i
'''
        case('counter-load-snapshot-crosses-stores', saved_counter,
             '1\n'*8 + '8\n')
    result = dict(compiler_sha256=hashlib.sha256(compiler.read_bytes()).hexdigest(), rows=rows)
    if a.output:
        (ROOT/a.output).write_text(json.dumps(result, indent=2)+'\n')
    print(f'{len(rows)}/{len(rows)} range/forwarding cases passed')


if __name__ == '__main__':
    main()
