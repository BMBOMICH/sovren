#!/usr/bin/env python3
"""ARM64 optimizer activation, ordered unrolling and exact FP sign proofs.

Private compiler copies enable verification or disable one pass for a
differential reference. No production flag, cached compiler or cached result
is introduced. Every child has an external 15-second timeout and inherits
the 1-GiB address-space ceiling. QEMU never qualifies native ARM64 hardware.
"""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import random
import re
import resource
import struct
import subprocess
import tempfile
from fixture_source import unsafe_tasks

ROOT = Path(__file__).resolve().parents[2]
CORE = ROOT / 'tools/fast/native_core_arm64.sov'
CC = ROOT / 'compilers/linux/arm64/compiler.arm64'
MASK = (1 << 64) - 1


def sha(data):
    return hashlib.sha256(data).hexdigest()


def run(command, *, data=None, stdin=None, allowed=(0,)):
    result = subprocess.run(
        ['timeout', '-k', '2s', '15s', *map(str, command)],
        cwd=ROOT, input=data, stdin=stdin, capture_output=True, timeout=18)
    assert result.returncode in allowed, (
        list(map(str, command)), result.returncode,
        result.stdout[-300:], result.stderr[-900:])
    return result


def trace_core(core):
    # Trace only main's actual transformations. Runtime/helper activity cannot
    # satisfy a positive assertion or contaminate a negative fixture.
    def add(anchor, lines):
        nonlocal core
        assert core.count(anchor) == 1, anchor
        core = core.replace(anchor, anchor + lines, 1)
    def event(tag, value, indent):
        pad = ' ' * indent
        return (pad + 'if kw_is(task_src,"main",4) is 1\n'
                + pad + '  print ' + str(tag) + '\n'
                + pad + '  print ' + value + '\n')
    add('  if lcv_mv > 0\n', event(980, 'lcv_mv', 4))
    add('      lic_t1: lic_w1 - 72057594037927936\n',
        event(981, 'band(lic_t0,255)', 6))
    add('  if lrf_changed > 0\n', event(982, 'lrf_changed', 4))
    add('  if lsf_count > 0\n', event(983, 'lsf_count', 4))
    add('  if lbf_count > 0\n', event(984, 'lbf_count', 4))
    add('  if lds_out is not n\n', event(985, 'n - lds_out', 4))
    add('  poke_i64(ir_base + row * 16,8,lsf_w + bshl(lsf_t,56))\n',
        event(986, 'lsf_k', 2))
    add('  ir_lower_n: ir_lower_n + 1\n', event(988, '1', 2))
    add('  return f + luo_out\n', '')  # uniqueness also guards the next replacement
    anchor = '  return f + luo_out\n'
    core = core.replace(anchor, event(987, 'luo_factor', 2) + anchor, 1)
    return core.replace('SSA_CHECK: 0', 'SSA_CHECK: 1', 1)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--compiler', default=str(CC))
    ap.add_argument('--section', required=True, choices=('passes', 'unroll-counts', 'unroll-effects', 'float-sign', 'arena'))
    ap.add_argument('--output', type=Path)
    args = ap.parse_args()
    cc = (ROOT / args.compiler).resolve()
    resource.setrlimit(resource.RLIMIT_AS, (1024**3, 1024**3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    rows = []
    report = dict(schema=1, section=args.section,
                  gate_sha256=sha(Path(__file__).read_bytes()),
                  compiler_sha256=sha(cc.read_bytes()), core_sha256=sha(CORE.read_bytes()),
                  runtime_sha256=sha((ROOT/'tools/fast/rt_arm64.sov').read_bytes()),
                  host_architecture=platform.machine(), execution_runner='qemu-aarch64 user mode',
                  native_verified=False, native_execveat='NOT TESTED: real ARM64 hardware unavailable',
                  timeout_seconds=15, virtual_memory_limit_bytes=1024**3, rows=rows, passed=False)
    try:
        with tempfile.TemporaryDirectory(prefix='sov-arm64-proof-') as directory:
            tmp = Path(directory)
            core = CORE.read_text()
            assert cc.read_bytes()[18:20] == b'\xb7\x00'

            def private(name, text):
                src, out = tmp/(name+'.sov'), tmp/name
                src.write_text(text)
                run(['qemu-aarch64', cc, src, '-o', out, '--unsafe', '--allow-fs'])
                return out

            def build(name, source, compiler):
                src, out = tmp/(name+'.sov'), tmp/name
                src.write_text(unsafe_tasks(source))
                result = run(['qemu-aarch64', compiler, src, '-o', out])
                assert out.read_bytes()[18:20] == b'\xb7\x00'
                return out, result

            if args.section == 'passes':
                diagnostic = private('trace-ssa', trace_core(core))

                def case(name, source, expected, *, minimum=None, absent=(), moved=(), lowered=True):
                    normal, _ = build(name, source, cc)
                    verified, log = build(name+'-trace', source, diagnostic)
                    assert normal.read_bytes() == verified.read_bytes(), (name, 'trace/SSA changed image')
                    nums = list(map(int, log.stdout.split()))
                    assert len(nums) % 2 == 0, (name, nums)
                    events = list(zip(nums[::2], nums[1::2]))
                    assert all(980 <= tag <= 988 for tag, _ in events), (name, events)
                    counts = {tag: sum(value for key, value in events if key == tag) for tag in range(980, 989)}
                    assert counts[988] == int(lowered), (name, 'IR emission was not consumed', counts)
                    for tag, value in (minimum or {}).items():
                        assert counts[tag] >= value, (name, 'pass did not fire', tag, counts, events)
                    for tag in absent:
                        assert counts[tag] == 0, (name, 'unsafe transformation', tag, events)
                    for op in moved:
                        assert (981, op) in events, (name, 'nontrivial invariant was not hoisted', op, events)
                    for image in (normal, verified):
                        result = run(['qemu-aarch64', image])
                        assert result.stdout == expected and not result.stderr, (name, result.stdout, expected)
                    rows.append(dict(name=name, source_sha256=sha(source.encode()),
                                     image_sha256=sha(normal.read_bytes()), events=events,
                                     ssa_checked=True, diagnostic_byte_equal=True, optimized_ir_consumed=lowered, passed=True))
                    print('ok', name, counts, flush=True)

                case('GVN-CSE-repeated-runtime-operands', '''main argc argv:
    print (argc & 7) + (argc & 7)
''', b'2\n', minimum={980: 1})
                case('LICM-hoists-nontrivial-runtime-invariant', '''main argc argv:
    k: wrap_add(argc,2)
    total: 0
    i: 0
    as long as i < 17
        term: k & 7
        total: wrap_add(total,wrap_mul(term,17))
        i: i + 1
    print total
''', b'867\n', moved=(13, 24))
                case('dominating-and-block-reload-forwarding', '''main argc argv:
    k: argc * 3
    x: argc
    x: x + 2
    if argc > 0
        print k
        print x
    if not
        print 0
''', b'3\n3\n', minimum={983: 1, 984: 1})
                case('dead-local-store-removal', '''main argc argv:
    unused: argc + 5
    x: argc
    x: x + 2
    print x
''', b'3\n', minimum={985: 1})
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
                case('affine-induction-SCEV-range-proofs', nested,
                     (str(sum((i*17+j)*8 for i in range(64) for j in range(17)))+'\n').encode(),
                     minimum={982: 5})
                for start, step, label in ((-2, 1, 'negative-origin'), (0, 2, 'nonunit-step')):
                    source = f'''main:
    total: 0
    i: {start}
    as long as i < 6
        total: total + i * 8
        i: i + {step}
    print total
'''
                    case(label+'-keeps-checked-arithmetic', source,
                         (str(sum(i*8 for i in range(start, 6, step)))+'\n').encode(), absent=(982,))
                case('address-taken-alias-keeps-reloads', '''main argc argv:
    x: argc
    p: addr_of x
    poke_i64(p,0,99)
    print x
''', b'99\n', absent=(983, 984), lowered=False)
                case('native-scaled-address-selection', '''main:
    p: _sov_alloc(80)
    i: 0
    as long as i < 9
        poke_i64(p,wrap_mul(i,8),i + 10)
        i: i + 1
    print peek_i64(p,64)
''', b'18\n', minimum={986: 1})
            elif args.section in ('unroll-counts', 'unroll-effects'):
                disabled = private('unroll-disabled', core.replace('UNROLL_PASS: 1', 'UNROLL_PASS: 0', 1))
                verified = private('unroll-ssa', core.replace('SSA_CHECK: 0', 'SSA_CHECK: 1', 1))
                lanes = {'production': cc, 'disabled': disabled, 'ssa': verified}

                def case(name, source, expected, *, expanded, trap=False):
                    if name.startswith('count-') != (args.section == 'unroll-counts'):
                        return
                    images = {}
                    for lane, compiler in lanes.items():
                        out, _ = build(name+'-'+lane, source, compiler)
                        images[lane] = out.read_bytes()
                        result = run(['qemu-aarch64', out], allowed=(-4, -5, -8, 132, 133, 136) if trap else (0,))
                        assert result.stdout == expected, (name, lane, result.stdout, expected)
                        if trap:
                            assert re.fullmatch(rb'qemu: uncaught target signal [458] \([^\n]+\) - core dumped\n(?:timeout: the monitored command dumped core\n)?', result.stderr), (name, lane, result.stderr)
                        else:
                            assert not result.stderr, (name, lane, result.stderr)
                    assert images['production'] == images['ssa'], (name, 'SSA changed image')
                    assert (images['production'] != images['disabled']) == expanded, (name, 'missing/unexpected expansion')
                    rows.append(dict(name=name, source_sha256=sha(source.encode()),
                                     image_sha256=sha(images['production']), expanded=expanded,
                                     trap=trap, three_execution_lanes_match_oracle=True, passed=True))
                    print('ok', name, 'expanded', expanded, flush=True)

                template = '''main argc argv:
    x: argc
    i: 0
    as long as i < COUNT
        x: wrap_add(wrap_mul(x,17),i)
        i: i + 1
    print x
    print i
'''
                for count in (0, 1, 2, 3, 4, 6, 8, 10, 12, 15, 16, 32, 66):
                    value = 1
                    for i in range(count):
                        value = ((value*17+i+(1 << 63)) & MASK) - (1 << 63)
                    case('count-'+str(count), template.replace('COUNT', str(count)),
                         f'{value}\n{count}\n'.encode(), expanded=count > 1 and count % 2 == 0)
                source = template.replace('COUNT', '8').replace('    i: 0', '    i: argc')
                value = 1
                for i in range(1, 8):
                    value = ((value*17+i+(1 << 63)) & MASK) - (1 << 63)
                case('nonzero-origin', source, f'{value}\n8\n'.encode(), expanded=False)
                source = template.replace('COUNT', '8').replace('        i: i + 1', '        i: i + 2')
                value = 1
                for i in range(0, 8, 2):
                    value = ((value*17+i+(1 << 63)) & MASK) - (1 << 63)
                case('nonunit-step', source, f'{value}\n8\n'.encode(), expanded=False)
                case('early-exit', template.replace('COUNT', '8').replace('        i: i + 1', '        i: i + 1\n        if i is 3\n            leave'),
                     b'4932\n3\n', expanded=False)
                case('ordered-overlap-memory', '''main:
    p: _sov_alloc(128)
    poke_i64(p,0,2)
    i: 0
    as long as i < 8
        poke_i64(p,(i + 1) * 8,peek_i64(p,i * 8) * 3 + i)
        i: i + 1
    j: 0
    as long as j < 9
        print peek_i64(p,j * 8)
        j: j + 1
''', b'2\n6\n19\n59\n180\n544\n1637\n4917\n14758\n', expanded=True)
                case('checked-overflow-keeps-trap', '''main argc argv:
    x: 4611686018427387903
    i: 0
    as long as i < 8
        x: x + argc
        x: x * 2
        i: i + 1
    print x
''', b'', expanded=True, trap=True)
                if args.section == 'unroll-effects':
                    source = '''map_input:
    return syscall(222,0,4096,3,1,0,0)
main argc argv:
    p: map_input()
    x: 9223372036854775805
    i: 0
    as long as i < 8
        poke_i64(p,i * 8,i + 100)
        x: x + argc
        i: i + 1
    return 0

'''
                    expected = bytearray([0xa5])*4096
                    struct.pack_into('<qqq', expected, 0, 100, 101, 102)
                    images = {}
                    for lane, compiler in lanes.items():
                        out, _ = build('shared-trap-'+lane, source, compiler)
                        images[lane] = out.read_bytes()
                        state = tmp/('mapping-'+lane)
                        state.write_bytes(bytes([0xa5])*4096)
                        with state.open('r+b') as handle:
                            result = run(['qemu-aarch64', out], stdin=handle, allowed=(-4, -5, 132, 133))
                        assert state.read_bytes() == expected, (lane, 'stores before trap changed')
                    assert images['production'] == images['ssa'] != images['disabled']
                    rows.append(dict(name='checked-partial-shared-mapping', source_sha256=sha(source.encode()),
                                     expanded=True, whole_mapping_equal=True, three_execution_lanes_match_oracle=True, passed=True))
                    print('ok checked-partial-shared-mapping', flush=True)
            elif args.section == 'arena':
                runtime = tmp/'observed-runtime.sov'
                runtime.write_text((ROOT/'tools/fast/rt_arm64.sov').read_text() + """
_sov_gate_depth:
    return rt_tdepth * 10000 + rt_mtop
_sov_gate_offset:
    return rt_off
""")
                anchor = '  dummy: resolve_paths(startup_exec(argc,argv))\n'
                assert core.count(anchor) == 1
                observed = private('arena-observed', core.replace(anchor, anchor + '  rtpath: "'+str(runtime)+'"\n', 1))
                def case(name, source, expected, compiler=cc):
                    out, _ = build(name, source, compiler)
                    result = run(['qemu-aarch64', out])
                    assert result.stdout == expected and not result.stderr, (name, result.stdout, expected, result.stderr)
                    rows.append(dict(name=name, source_sha256=sha(source.encode()),
                                     image_sha256=sha(out.read_bytes()), stdout_sha256=sha(result.stdout), passed=True))
                    print('ok', name, flush=True)
                case('wrapped-tail-three-million-balanced-marks', """sumto n acc:
    if n is 0
        print _sov_gate_depth()
        dummy: _sov_bump_alloc(16)
        return acc
    return sumto(n - 1,wrap_add(acc,n))
main:
    print _sov_gate_depth()
    print sumto(3000000,0)
    print _sov_gate_depth()
""", b'10002\n20004\n4500001500000\n10002\n', observed)
                case('wrapped-tail-cyclic-arguments-balanced-marks', """rotate n a b c:
    if n is 0
        print _sov_gate_depth()
        dummy: _sov_bump_alloc(16)
        return a * 100 + b * 10 + c
    return rotate(n - 1,wrap_add(b,0),c,a)
main:
    print rotate(3000001,1,2,3)
    print _sov_gate_depth()
""", b'20004\n231\n10002\n', observed)
                case('arena-return-escape-and-scalar-reclaim', """scratch n:
    p: _sov_bump_alloc(n)
    return 7
make:
    return _sov_bump_alloc(32)
initialize p:
    poke_i64(p,0,987654321)
    return p
main:
    dummy: _sov_heap()
    before: _sov_gate_offset()
    print scratch(64)
    print _sov_gate_offset() is before
    p: make()
    dummy: initialize(p)
    print peek_i64(p,0)
    print _sov_gate_offset() > before
    print _sov_gate_depth()
""", b'7\n1\n987654321\n1\n10002\n', observed)
                case('nested-intrinsic-operands', """load classes text:
    return peek_byte(classes,peek_byte(text,1))
store data indexes source:
    poke_i64(data,peek_i64(indexes,0),peek_i64(source,peek_i64(indexes,8)))
    return peek_i64(data,16)
identity value:
    return value
main:
    classes: _sov_alloc(256)
    text: _sov_alloc(16)
    data: _sov_alloc(160)
    indexes: _sov_alloc(16)
    source: _sov_alloc(32)
    poke_byte(text,1,97)
    poke_byte(classes,97,23)
    poke_i64(indexes,0,16)
    poke_i64(indexes,8,8)
    poke_i64(source,8,123456)
    print load(classes,text)
    print store(data,indexes,source)
    checked: _sov_slice_new(128)
    index: peek_i64(indexes,8)
    length: peek_i64(indexes,0)
    value: load(classes,text)
    bounds_poke(checked,identity(index),identity(length),identity(value))
    print bounds_i64(checked,8,16)
""", b'23\n123456\n23\n')
            else:
                verified = private('float-sign-ssa', core.replace('SSA_CHECK: 0', 'SSA_CHECK: 1', 1))
                values = [(sign << 63) | (exponent << 52) | mantissa
                          for exponent in range(2048) for sign in (0, 1)
                          for mantissa in (0, 1, 1 << 51, (1 << 52)-1)]
                rng = random.Random(0xa6451)
                values += [rng.getrandbits(64) for _ in range(256)]
                source = '''negative x:
    return bits_of_float(-float_of_bits(x))
double_negative x:
    return bits_of_float(-(-float_of_bits(x)))
mutated x:
    v: float_of_bits(x)
    v: -v
    v: -v
    return bits_of_float(-v)
returned x:
    return -float_of_bits(x)
main:
    n: COUNT
    data: _sov_alloc(n * 8)
    out: _sov_alloc(n * 40)
    have: 0
    as long as have < n * 8
        got: syscall(63,0,data + have,n * 8 - have,0,0,0)
        if got <= 0
            return 1
        have: have + got
    i: 0
    as long as i < n
        x: peek_i64(data,i * 8)
        off: i * 40
        poke_i64(out,off,negative(x))
        poke_i64(out,off + 8,double_negative(x))
        poke_i64(out,off + 16,mutated(x))
        poke_i64(out,off + 24,bits_of_float(-(float_of_bits(x))))
        poke_i64(out,off + 32,bits_of_float(returned(x)))
        i: i + 1
    sent: 0
    as long as sent < n * 40
        got: syscall(64,1,out + sent,n * 40 - sent,0,0,0)
        if got <= 0
            return 2
        sent: sent + got
    return 0
'''.replace('COUNT', str(len(values)))
                data = b''.join(struct.pack('<Q', value) for value in values)
                images = {}
                for lane, compiler in (('production', cc), ('ssa', verified)):
                    out, _ = build('float-sign-'+lane, source, compiler)
                    images[lane] = out.read_bytes()
                    assert struct.pack('<I', 509689856) in images[lane], 'native FNEG missing'
                    result = run(['qemu-aarch64', out], data=data)
                    assert len(result.stdout) == len(values)*40
                    for row, raw in enumerate(values):
                        actual = struct.unpack_from('<5Q', result.stdout, row*40)
                        expected = (raw ^ (1 << 63), raw, raw ^ (1 << 63),
                                    raw ^ (1 << 63), raw ^ (1 << 63))
                        assert actual == expected, (lane, row, hex(raw), actual, expected)
                    rows.append(dict(name=lane+'-all-exponent-sign-payloads', inputs=len(values),
                                     exact_results=len(values)*5, source_sha256=sha(source.encode()),
                                     stdout_sha256=sha(result.stdout), native_fneg=True, passed=True))
                    print('ok', lane, len(values)*5, 'exact sign results', flush=True)
                assert images['production'] == images['ssa'], 'SSA changed float image'
            report['passed'] = bool(rows) and all(row['passed'] for row in rows)
    except Exception as error:
        report['error'] = repr(error)
        raise
    finally:
        if args.output:
            output = ROOT/args.output
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(json.dumps(report, indent=2)+'\n')
    assert report['passed']
    print('ARM64', args.section, 'PASS', len(rows), 'checks; QEMU only; Native Verified = false', flush=True)


if __name__ == '__main__':
    main()
