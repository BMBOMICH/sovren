#!/usr/bin/env python3
"""Exact trig dispatch results and observable quadrant state versus retained wrappers."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import resource
import struct
import tempfile

from f64_transcendentals import ROOT, function, inputs, reduction_proof, run
from fixture_source import unsafe_tasks

FROZEN = ROOT / 'tools/fast/fixtures/f64_trig_dispatch_reference.sov'
SENTINEL = 1311768467463790320
IO = '''evaluate data out n:
    i: 0
    as long as i < n
        op: peek_i64(data,i * 16)
        x: peek_i64(data,i * 16 + 8)
        f64_rq: 1311768467463790320
        y: 0
        if op is 0
            y: f64_sin(x)
        if op is 1
            y: f64_cos(x)
        poke_i64(out,i * 16,y)
        poke_i64(out,i * 16 + 8,f64_rq)
        i: i + 1
    return 0
main:
    n: CASE_COUNT
    data: _sov_alloc(n * 16)
    out: _sov_alloc(n * 16)
    have: 0
    as long as have < n * 16
        at: data + have
        left: n * 16 - have
        got: syscall(0,0,at,left,0,0,0)
        if got <= 0
            return 1
        have: have + got
    evaluate(data,out,n)
    sent: 0
    as long as sent < n * 16
        at: out + sent
        left: n * 16 - sent
        got: syscall(1,1,at,left,0,0,0)
        if got <= 0
            return 1
        sent: sent + got
    return 0
'''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--output')
    args = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024**3, 1024**3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    native_library = (ROOT / 'library/core/f64.sov').read_text()
    assert native_library.count('private f64_math_cap: 0 - 1') == 1
    library = native_library.replace('private f64_math_cap: 0 - 1','private f64_math_cap: 0',1)
    core = (ROOT / 'tools/fast/native_core.sov').read_text()
    frozen = FROZEN.read_text()
    boundaries = reduction_proof(library)
    retained = library
    for name in ('f64_sin', 'f64_cos'):
        retained = retained.replace(function(retained, name), function(frozen, name))
    cases = [(op-2, raw) for op, raw in inputs() if op in (2, 3)]
    data = b''.join(struct.pack('<QQ', *case) for case in cases)
    io = IO.replace('CASE_COUNT', str(len(cases)))
    compiler = ROOT / 'compilers/linux/compiler'
    lanes = []
    mutants = []
    with tempfile.TemporaryDirectory(prefix='sov-trig-dispatch-', dir=os.environ.get('TMPDIR')) as td:
        tmp = Path(td)

        def build(name, prefix, cc=compiler):
            src = tmp / (name + '.sov')
            src.write_text(unsafe_tasks(prefix + '\n' + io))
            image = tmp / name
            process = run([cc, src, '-o', image])
            assert process.returncode == 0, (name, 'build', process.returncode, process.stderr[-500:])
            process = run([image], data)
            assert process.returncode == 0 and len(process.stdout) == len(data), (name, 'execute', process.returncode, process.stderr[-500:])
            metadata = dict(lane=name, source_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),
                            image_sha256=hashlib.sha256(image.read_bytes()).hexdigest(),
                            output_sha256=hashlib.sha256(process.stdout).hexdigest())
            return process.stdout, metadata

        baseline, metadata = build('retained-wrappers', retained)
        lanes.append(metadata)
        no_write = 0
        small_writes = 0
        for index, (op, raw) in enumerate(cases):
            observed = struct.unpack_from('<Q', baseline, index*16+8)[0]
            magnitude = raw & ((1 << 63)-1)
            if magnitude == 0 or magnitude >= 0x7ff0000000000000:
                assert observed == SENTINEL, ('retained special state', op, hex(raw), hex(observed))
                no_write += 1
            elif magnitude <= 4612488097114038737:
                expected = 0 if magnitude <= 4605249457297304854 else (-1 if raw >> 63 else 1)
                assert observed == expected & ((1 << 64)-1), ('retained quadrant', op, hex(raw), observed)
                small_writes += 1
        current, metadata = build('current', library)
        assert current == baseline, 'dispatch result/quadrant state changed'
        current_image = metadata['image_sha256']
        lanes.append(metadata)
        for name, before, after in [
            ('ssa', 'SSA_CHECK: 0', 'SSA_CHECK: 1'),
            ('no-inline', '  ir_n: ips_run(ir_fn_start,ir_body_n)\n', '  ir_n: ir_body_n\n'),
        ]:
            assert core.count(before) == 1
            src = tmp / (name + '-compiler.sov')
            src.write_text(core.replace(before, after, 1))
            cc = tmp / (name + '-compiler')
            process = run([compiler, src, '-o', cc, '--unsafe', '--allow-fs'])
            assert process.returncode == 0, (name, 'compiler', process.returncode, process.stderr[-500:])
            output, metadata = build(name, library, cc)
            assert output == baseline, (name, 'dispatch result/state changed')
            if name == 'ssa':
                assert metadata['image_sha256'] == current_image, 'SSA changed image'
            lanes.append(metadata)
        hardware, metadata = build('native-fma', native_library)
        # FMA changes permitted rounding, while quadrant writes and exceptional
        # values remain exact. Independent MPFR accuracy is gated separately.
        import math
        for index, (op, raw) in enumerate(cases):
            before, q_before = struct.unpack_from('<QQ', baseline, index*16)
            after, q_after = struct.unpack_from('<QQ', hardware, index*16)
            assert q_after == q_before, ('native quadrant state',op,hex(raw),q_before,q_after)
            magnitude = raw & ((1 << 63)-1)
            if op == 0 and 0 < magnitude <= 4612488097114038737:
                a = struct.unpack('<d',struct.pack('<Q',before))[0]
                b = struct.unpack('<d',struct.pack('<Q',after))[0]
                assert math.isfinite(b) and abs(a-b) <= 2**-50, ('native dispatch value',hex(raw),a,b)
            else:
                assert after == before, ('native changed fallback',op,hex(raw))
        lanes.append(metadata)
        wrapper = function(library, 'f64_sin')
        for name, before, after in [
            ('zero-state', 'if magnitude is 0\n                return x', 'if magnitude is 0\n                f64_rq: 0\n                return x'),
            ('upper-quadrant-edge', 'magnitude <= 4612488097114038737', 'magnitude <= 4612488097114038738'),
            ('zero-quadrant-edge', 'magnitude <= 4605249457297304854', 'magnitude <= 4605249457297304855'),
            ('negative-quadrant', 'f64_rq: 0 - 1', 'f64_rq: 1'),
            ('negative-split', 'r: f64_add(r,F64C_PIO2H2)', 'r: r'),
            ('positive-dispatch', 'f64_rq: 1\n            return f64_poly_cos(r)', 'f64_rq: 1\n            return f64_poly_sin(r)'),
        ]:
            assert wrapper.count(before) == 1, name
            changed = library.replace(wrapper, wrapper.replace(before, after, 1), 1)
            output, metadata = build('mutant-' + name, changed)
            assert output != baseline, ('dispatch mutant survived', name)
            mutants.append(dict(name=name, rejected=True))
            print('rejected', name, flush=True)
    result = dict(compiler_sha256=hashlib.sha256(compiler.read_bytes()).hexdigest(),
                  library_sha256=hashlib.sha256(native_library.encode()).hexdigest(),portable_lane_capability=0,
                  retained_sha256=hashlib.sha256(frozen.encode()).hexdigest(),
                  input_sha256=hashlib.sha256(data).hexdigest(),
                  output_sha256=hashlib.sha256(baseline).hexdigest(),
                  cases_per_lane=len(cases), output_bytes_per_lane=len(baseline),
                  special_no_write_cases=no_write, small_quadrant_state_cases=small_writes,
                  boundaries=boundaries, lanes=lanes, mutants=mutants, passed=True)
    if args.output:
        (ROOT / args.output).write_text(json.dumps(result, indent=2) + '\n')
    print('5/5 trig dispatch lanes;', len(cases), 'portable exact results/native quadrant states;', len(mutants), 'mutants rejected')


if __name__ == '__main__':
    main()
