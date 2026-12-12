#!/usr/bin/env python3
"""Wide-literal motion, persistent homes and immediate shifts against bit oracles."""

import argparse
import hashlib
import json
from pathlib import Path
import resource
import struct
import subprocess
import tempfile
from fixture_source import unsafe_tasks

ROOT = Path(__file__).resolve().parents[2]
MASK = (1 << 64) - 1


def signed(v):
    return (v + (1 << 63)) % (1 << 64) - (1 << 63)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--compiler', default='compilers/linux/compiler')
    ap.add_argument('--output', type=Path)
    args = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024**3, 1024**3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    compiler = (ROOT / args.compiler).resolve()
    core = (ROOT / 'tools/fast/native_core.sov').read_text()
    rows = []

    def run(cmd):
        return subprocess.run(list(map(str, cmd)), cwd=ROOT, capture_output=True, timeout=15)

    with tempfile.TemporaryDirectory(prefix='sov-loop-invariants-') as td:
        tmp = Path(td)
        lanes = {'native': compiler}
        for name, old, new in [
            ('licm_off', 'LICM_PASS: 1', 'LICM_PASS: 0'),
            ('frame', '      dummy: lir_x_jhome(ir_fn_start,ir_body_n)', '      dummy: 0'),
            ('ssa', 'SSA_CHECK: 0', 'SSA_CHECK: 1'),
        ]:
            assert core.count(old) == 1, name
            src = tmp / (name + '.sov')
            src.write_text(core.replace(old, new, 1))
            cc = tmp / name
            result = run([compiler, src, '-o', cc, '--unsafe', '--allow-fs'])
            assert result.returncode == 0, (name, result.returncode, result.stderr)
            lanes[name] = cc

        def case(name, source, expected, *, literal=None, trap=False):
            src = tmp / (name + '.sov')
            src.write_text(unsafe_tasks(source))
            images = {}
            for lane, cc in lanes.items():
                target = tmp / (name + '-' + lane)
                built = run([cc, src, '-o', target])
                assert built.returncode == 0, (name, lane, built.returncode, built.stderr)
                images[lane] = target.read_bytes()
                result = run([target])
                assert result.stdout == expected.encode(), (name, lane, result.stdout, expected)
                assert (result.returncode in (-4, -8, 132, 136) if trap else result.returncode == 0), (name, lane, result.returncode)
            assert images['native'] == images['ssa'], (name, 'SSA changed code')
            if literal is not None:
                pattern = struct.pack('<Q', literal & MASK)
                counts = {lane: image.count(pattern) for lane, image in images.items()}
                assert counts['native'] == 1 and counts['licm_off'] > 1, (name, counts)
            else:
                counts = None
            rows.append(dict(name=name, source_sha256=hashlib.sha256(source.encode()).hexdigest(),
                             literal_copies=counts, frame_image_changed=images['native'] != images['frame'],
                             trap=trap, four_lanes_correct=True))

        template = '''main argc argv:
    x: argc
    n: argc + OFFSET
    i: 0
    as long as i < n
        x: wrap_mul(bxor(x,bshr(x,13)),MULTIPLIER)
        i: i + 1
    print x
    print i
'''
        for multiplier in (2147483647, 2147483648, 6364136223846793005, 9223372036854775807):
            for n in (-3, 0, 1, 3, 8, 17):
                source = template.replace('OFFSET', str(n - 1)).replace('MULTIPLIER', str(multiplier))
                x = 1
                for _ in range(max(0, n)):
                    x = ((x ^ (x >> 13)) * multiplier) & MASK
                case(f'wide-{multiplier}-{n}', source, f'{signed(x)}\n{max(0,n)}\n',
                     literal=multiplier if multiplier > 2147483647 else None)

        multiplier, units, value = 6364136223846793005, 17, 1
        for _ in range(units):
            value = ((value ^ (value >> 13)) * multiplier) & MASK
        worker = 'worker n:\n    x: 1\n    i: 0\n    as long as i < n\n        x: wrap_mul(bxor(x,bshr(x,13)),6364136223846793005)\n        i: i + 1\n    return x\nmain argc argv:\n    t: spawn(worker,argc + 16)\n    print join(t)\n'
        case('persistent-worker-home', worker, f'{signed(value)}\n', literal=multiplier)

        # These old snapshots remain live after stores to the mutable local.
        snapshots = '''main argc argv:
    x: argc
    i: 0
    total: 0
    as long as i < 17
        old: x
        x: x + i
        total: total + old * 3 + x
        i: i + 1
    print x
    print total
'''
        x, total = 1, 0
        for i in range(17):
            old = x
            x += i
            total += old * 3 + x
        case('live-old-snapshots', snapshots, f'{x}\n{total}\n')
        case('address-taken-retains-frame', snapshots.replace('    i: 0', '    ptr: addr_of x\n    i: 0'), f'{x}\n{total}\n')
        case('zero-trip-retains-body-trap', '''main argc argv:
    i: 0
    n: argc - 1
    as long as i < n
        x: 9223372036854775807 + argc
        print x
        i: i + 1
    print i
''', '0\n')
        case('checked-body-trap', '''main argc argv:
    i: 0
    n: argc + 16
    as long as i < n
        x: 9223372036854775807 + argc
        print x
        i: i + 1
''', '', trap=True)
        shifts = ['main argc argv:', '    p: _sov_alloc(128)']
        values = [0, 1, (1<<63)-1, 1<<63, MASK, 0xA5C34E761029BD8F]
        expected = []
        for index, value in enumerate(values):
            shifts += [f'    poke_i64(p,{index*8},{value})']
        for count in range(64):
            for op in ('bshl', 'bshr', 'ashr'):
                for index, value in enumerate(values):
                    expr = f'v{index} >> {count}' if op == 'ashr' else f'{op}(v{index},{count})'
                    shifts += [f'    v{index}: peek_i64(p,{index*8})', f'    print {expr}', f'    print v{index}']
                    result = (signed(value) >> count) if op == 'ashr' else (value << count) if op == 'bshl' else value >> count
                    expected += [str(signed(result)), str(signed(value))]
        case('shift-counts-and-live-sources', '\n'.join(shifts)+'\n', '\n'.join(expected)+'\n')
        assert any(row['frame_image_changed'] for row in rows), 'no persistent home exercised'
    report = dict(compiler_sha256=hashlib.sha256(compiler.read_bytes()).hexdigest(),
                  source_sha256=hashlib.sha256(core.encode()).hexdigest(), checks=len(rows),
                  shift_answers=64*3*len(values)*2, cases=rows, passed=True)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2)+'\n')
    print(f"{len(rows)} loop fixtures in four lanes; {report['shift_answers']} shift answers per lane")


if __name__ == '__main__':
    main()
