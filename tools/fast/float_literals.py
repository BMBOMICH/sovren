#!/usr/bin/env python3
'''Exact right-literal SSE operands versus a privately disabled compiler.

Fresh private builds run serially under individual 15-second limits and a
1-GiB address-space limit. Raw outputs, including NaN payloads, must match the
unchanged register-operand emitter. Python independently checks finite basic
arithmetic results and NaN classifications. Instrumentation proves actual
memory-SSE use, all four opcodes, extended XMM registers and shifted data
relocations; it must not change the generated image. No timing is claimed.
'''
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import random
import re
import resource
import struct
import subprocess
import tempfile
from fixture_source import unsafe_tasks

ROOT = Path(__file__).resolve().parents[2]
MASK = (1 << 64) - 1
FCONST_HEADER = 'lir_x_fcdef v:\n'
FMEM_HEADER = 'lir_x_fmem o k off:\n'
FMEM_TRACE = '''  print 976
  print o
  print k
  print off
'''
LITERALS = [
    0x0000000000000000, 0x8000000000000000,
    0x0000000000000001, 0x8000000000000001,
    0x000fffffffffffff, 0x800fffffffffffff,
    0x0010000000000000, 0x8010000000000000,
    0x3fe0000000000000, 0x3ff0000000000000,
    0xbff0000000000000, 0x3ff0000000000001,
    0x3ff8000000000000, 0x4000000000000000,
    0x7fefffffffffffff, 0xffefffffffffffff,
    0x7ff0000000000000, 0xfff0000000000000,
    0x7ff8000000000001, 0xfff8000000000042,
    0x7ff0000000000001, 0xfff0000000000400,
    0x7ff8deadbeef1234, 0xfff8abcdef123456,
]
OPS = ('add', 'sub', 'mul', 'div')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def sov_literal(raw):
    # Avoid spelling INT64_MIN through checked unary integer negation. A
    # native -0.0 literal carries the same bits and also covers CONST_F.
    if raw == 1 << 63:
        return '-0.0'
    return str(raw if raw < 1 << 63 else raw - (1 << 64))


def run(command, data=None):
    return subprocess.run(['timeout', '-k', '2s', '15s', *map(str, command)],
                          cwd=ROOT, input=data, capture_output=True, timeout=17)


def core_function(source, name):
    found = re.search(r'^' + re.escape(name) + r' [^\n]*:\n.*?(?=^[A-Za-z_]|\Z)',
                      source, re.M | re.S)
    assert found, ('missing helper', name)
    return found.group()


def build_compiler(tmp, name, source, seed):
    path = tmp / (name + '.sov')
    image = tmp / name
    path.write_text(source)
    command = [seed, path, '-o', image, '--unsafe', '--allow-fs']
    result = run(command)
    assert result.returncode == 0, (name, 'compiler build', result.returncode,
                                    result.stderr[-600:], result.stdout[-300:])
    return image, dict(name=name, source_sha256=digest(source.encode()),
                       image_sha256=digest(image.read_bytes()),
                       command=list(map(str, command)))


def trace_rows(output):
    words = list(map(int, output.split()))
    assert len(words) % 4 == 0, ('trace shape', words[-12:])
    rows = []
    for i in range(0, len(words), 4):
        tag, opcode, register, offset = words[i:i + 4]
        assert tag == 976 and opcode in (88, 92, 89, 94)
        assert 0 <= register < 14 and offset >= 0 and offset % 8 == 0
        rows.append(dict(opcode=opcode, xmm=register, data_offset=offset))
    return rows


def matrix_fixture():
    lines = ['use f64', 'fl_marks: 0']
    calls = []
    for op in OPS:
        for i, raw in enumerate(LITERALS):
            name = 'fl_right_' + op + '_' + str(i)
            lines += [name + ' x:',
                      '    return f64_' + op + '(x,' + sov_literal(raw) + ')']
            calls.append(name + '(x)')
    lines += ['fl_keep x:',
              '    fl_marks: bxor(fl_marks,x)',
              '    return bxor(x,fl_marks)',
              'fl_mix_integer x:',
              '    k: 4609434218613702656',
              '    y: f64_add(x,k)',
              '    return bxor(y,k)',
              'fl_mix_call x:',
              '    k: 4609434218613702656',
              '    y: f64_sub(x,k)',
              '    return bxor(y,fl_keep(k))',
              'fl_mix_store x p:',
              '    k: 4609434218613702656',
              '    y: f64_mul(x,k)',
              '    poke_i64(p,0,k)',
              '    return bxor(y,peek_i64(p,0))',
              'fl_mix_branch x:',
              '    k: 4609434218613702656',
              '    y: f64_div(x,k)',
              '    if x < k',
              '        return bxor(y,k)',
              '    return bxor(y,7)',
              'fl_mix_return x:',
              '    k: 4609434218613702656',
              '    y: f64_add(x,k)',
              '    if x < 0',
              '        return k',
              '    return y',
              'fl_mix_twice x:',
              '    k: 4609434218613702656',
              '    y: f64_add(x,k)',
              '    z: f64_mul(x,k)',
              '    return f64_sub(y,z)',
              'fl_same_literal x:',
              '    k: 4609434218613702656',
              '    y: f64_add(k,k)',
              '    return f64_add(x,y)',
              'fl_left_sub x:',
              '    return f64_sub(4609434218613702656,x)',
              'fl_left_div x:',
              '    return f64_div(4609434218613702656,x)',
              'fl_pressure x:']
    # All twelve values stay live until reduction. The allocator should use
    # xmm8+; the trace assertion below makes that an observed requirement.
    for i in range(12):
        raw = struct.unpack('<Q', struct.pack('<d', 1.25 + i / 8))[0]
        lines.append('    flp' + str(i) + ': f64_mul(x,' + str(raw) + ')')
    lines.append('    flsum: f64_add(flp0,flp1)')
    for i in range(2, 12):
        lines.append('    flsum: f64_add(flsum,flp' + str(i) + ')')
    lines += ['    return flsum', 'fl_long_branch x:',
              '    if band(x,1) is 0',
              '        flb: f64_add(x,4609434218613702656)']
    for i in range(24):
        raw = struct.unpack('<Q', struct.pack('<d', 1.0 + (i + 1) / 32))[0]
        lines.append('        flb: f64_add(flb,' + str(raw) + ')')
    lines += ['        return flb',
              '    return f64_sub(x,4609434218613702656)']
    calls += ['fl_mix_integer(x)', 'fl_mix_call(x)',
              'fl_mix_store(x,scratch)', 'fl_mix_branch(x)',
              'fl_mix_return(x)', 'fl_mix_twice(x)', 'fl_same_literal(x)',
              'fl_left_sub(x)', 'fl_left_div(x)', 'fl_pressure(x)',
              'fl_long_branch(x)']
    stride = len(calls) * 8
    rng = random.Random(0xf1c057)
    values = list(LITERALS) + [rng.getrandbits(64) for _ in range(72)]
    data = b''.join(struct.pack('<Q', raw) for raw in values)
    lines += ['fl_matrix data out n scratch:', '    i: 0',
              '    as long as i < n', '        x: peek_i64(data,i * 8)',
              '        off: i * ' + str(stride)]
    for i, call in enumerate(calls):
        lines.append('        poke_i64(out,off + ' + str(i * 8) + ',' + call + ')')
    lines += ['        i: i + 1', '    return 0', 'main:',
              '    n: ' + str(len(values)), '    data: _sov_alloc(n * 8)',
              '    out: _sov_alloc(n * ' + str(stride) + ')',
              '    scratch: _sov_alloc(8)', '    have: 0',
              '    as long as have < n * 8', '        at: data + have',
              '        left: n * 8 - have',
              '        got: syscall(0,0,at,left,0,0,0)',
              '        if got <= 0', '            return 1',
              '        have: have + got', '    fl_matrix(data,out,n,scratch)',
              '    sent: 0', '    as long as sent < n * ' + str(stride),
              '        at: out + sent',
              '        left: n * ' + str(stride) + ' - sent',
              '        got: syscall(1,1,at,left,0,0,0)',
              '        if got <= 0', '            return 2',
              '        sent: sent + got', '    return 0']
    return '\n'.join(lines) + '\n', data, values, len(calls)


def readonly_fixture(padding):
    # No heap, mutable globals or stores into the data segment: the result
    # resides in a stack local, exposing the shared RX literal/data layout.
    return '''use f64
fl_padding: "PADDING"
fl_readonly x:
    if band(x,1) is 0
        y: f64_mul(x,4609434218613702656)
        y: f64_add(y,4608308318706860032)
        return f64_div(y,4607182418800017409)
    return f64_sub(x,4609434218613702656)
main:
    x: 0
    got: syscall(0,0,addr_of x,8,0,0,0)
    if got is not 8
        return 1
    first: peek_byte(fl_padding,0)
    if first is not 65
        return 2
    result: fl_readonly(x)
    sent: syscall(1,1,addr_of result,8,0,0,0)
    if sent is not 8
        return 3
    return 0
'''.replace('PADDING', 'A' * padding)


def verify_basic(output, values, width):
    spec = importlib.util.spec_from_file_location('float_literals_reference', ROOT / 'tools/fast/f64.py')
    reference = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reference)
    assert len(output) == len(values) * width * 8
    for row, raw in enumerate(values):
        for column, (op, literal) in enumerate((op, literal) for op in OPS for literal in LITERALS):
            actual = struct.unpack_from('<Q', output, (row * width + column) * 8)[0]
            kind, wanted = reference.py_op(op, raw, literal)
            assert (reference.is_nan_bits(actual) if kind == 'nan' else actual == wanted & MASK), (
                'independent IEEE result', row, op, hex(raw), hex(literal), hex(actual), kind, hex(wanted & MASK))


def build_fixture(tmp, name, source, compiler):
    src = tmp / (name + '.sov')
    out = tmp / name
    src.write_text(unsafe_tasks(source))
    command = [compiler, src, '-o', out]
    result = run(command)
    assert result.returncode == 0, (name, 'fixture build', result.returncode,
                                    result.stderr[-600:], result.stdout[-300:])
    return out, result.stdout, dict(source_sha256=digest(source.encode()),
                                    image_sha256=digest(out.read_bytes()),
                                    command=list(map(str, command)))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--compiler', default='compilers/linux/compiler')
    parser.add_argument('--source', default='tools/fast/native_core.sov')
    parser.add_argument('--output')
    args = parser.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    seed = ROOT / args.compiler
    core = (ROOT / args.source).read_text()
    assert core.count(FCONST_HEADER) == core.count(FMEM_HEADER) == 1
    assert core.count('SSA_CHECK: 0') == 1
    matrix, data, values, width = matrix_fixture()
    fixtures = {'matrix': (matrix, data, len(values) * width * 8),
                'readonly-short': (readonly_fixture(1), struct.pack('<Q', 0x3ff0000000000000), 8),
                'readonly-shifted': (readonly_fixture(258), struct.pack('<Q', 0x3ff0000000000000), 8)}
    compiler_meta = []
    fixture_meta = []
    all_trace = []
    disabled_outputs = {}
    images = {}
    trace_offsets = {}
    mutants = []
    with tempfile.TemporaryDirectory(prefix='sov-float-literals-', dir=os.environ.get('TMPDIR')) as td:
        tmp = Path(td)
        compilers = {}
        variants = [
            ('current', core),
            ('disabled', core.replace(FCONST_HEADER, FCONST_HEADER + '  return 0 - 1\n', 1)),
            ('trace', core.replace(FMEM_HEADER, FMEM_HEADER + FMEM_TRACE, 1)),
            ('SSA', core.replace('SSA_CHECK: 0', 'SSA_CHECK: 1', 1)),
        ]
        for lane, source in variants:
            compilers[lane], meta = build_compiler(tmp, lane, source, seed)
            compiler_meta.append(meta)
        # First capture the retained register-operand outputs. Each subsequent
        # lane is byte-compared, including every NaN sign/payload/quiet bit.
        for lane in ('disabled', 'current', 'trace', 'SSA'):
            for name, (source, payload, length) in fixtures.items():
                image, build_stdout, meta = build_fixture(tmp, lane + '-' + name, source, compilers[lane])
                result = run([image], payload)
                assert result.returncode == 0 and len(result.stdout) == length, (
                    lane, name, 'fixture run', result.returncode, len(result.stdout), result.stderr[-400:])
                if name == 'matrix':
                    verify_basic(result.stdout, values, width)
                if lane == 'disabled':
                    disabled_outputs[name] = result.stdout
                else:
                    assert result.stdout == disabled_outputs[name], (lane, name, 'raw output differs from disabled emitter')
                if lane == 'trace':
                    rows = trace_rows(build_stdout)
                    assert rows, (name, 'no actual memory-SSE emission')
                    all_trace.extend(rows)
                    trace_offsets[name] = [row['data_offset'] for row in rows]
                    meta['memory_sse_rows'] = rows
                else:
                    assert not build_stdout.strip(), (lane, name, 'unexpected compiler stdout', build_stdout[-300:])
                images[lane, name] = image.read_bytes()
                meta.update(lane=lane, fixture=name, output_bytes=length,
                            output_sha256=digest(result.stdout), passed=True)
                fixture_meta.append(meta)
            print('ok', lane, '3 literal fixtures; raw results match', flush=True)
        for name in fixtures:
            assert images['current', name] == images['trace', name] == images['SSA', name], (name, 'trace/SSA image mismatch')
        assert {row['opcode'] for row in all_trace} == {88, 92, 89, 94}, 'all four opcodes must actually fold'
        assert any(row['xmm'] >= 8 for row in all_trace), 'pressure fixture failed to exercise REX.R'
        assert trace_offsets['readonly-short'] != trace_offsets['readonly-shifted'], 'padding did not shift pool relocations'
        assert disabled_outputs['readonly-short'] == disabled_outputs['readonly-shifted'], 'data padding changed output'
        assert images['current', 'matrix'] != images['disabled', 'matrix'], 'optimization was not exercised'

        data_body = core_function(core, 'lir_x_fcdata')
        bits_line = '  lfd_bits: peek_i64(ir_side_base,lfd_index * 8)\n'
        assert data_body.count(bits_line) == 1
        wrong_bits = data_body.replace(bits_line,
            '  lfd_bits: bxor(peek_i64(ir_side_base,lfd_index * 8),1)\n', 1)
        mem_body = core_function(core, 'lir_x_fmem')
        rex_line = '    poke_byte(code,clen,68)\n'
        assert mem_body.count(rex_line) == 1
        wrong_rex = mem_body.replace(rex_line, '    poke_byte(code,clen,64)\n', 1)
        for name, before, after in [('coefficient-lsb', data_body, wrong_bits),
                                    ('high-xmm-rex-r', mem_body, wrong_rex)]:
            mutant_source = core.replace(before, after, 1)
            compiler, meta = build_compiler(tmp, 'mutant-' + name, mutant_source, seed)
            compiler_meta.append(meta)
            src = tmp / ('mutant-fixture-' + name + '.sov')
            target = tmp / ('mutant-fixture-' + name)
            src.write_text(unsafe_tasks(matrix))
            result = run([compiler, src, '-o', target])
            reason = 'fixture compilation rejected' if result.returncode else None
            if result.returncode == 0:
                result = run([target], data)
                if result.returncode != 0:
                    reason = 'fixture execution rejected: ' + str(result.returncode)
                elif result.stdout != disabled_outputs['matrix']:
                    reason = 'exact raw result mismatch'
            assert reason, (name, 'mutant survived')
            mutants.append(dict(name=name, rejected=True, reason=reason))
            print('rejected', name, reason, flush=True)
    result = dict(compiler_sha256=digest(seed.read_bytes()), core_sha256=digest(core.encode()),
                  gate_sha256=digest(Path(__file__).read_bytes()),
                  input_sha256=digest(data), runtime_inputs=len(values),
                  basic_literal_operations_per_input=len(OPS) * len(LITERALS),
                  result_words_per_input=width, fixture_sources={name: src for name, (src, _, _) in fixtures.items()},
                  compiler_variants=compiler_meta, fixture_lanes=fixture_meta,
                  memory_sse_opcodes=sorted({row['opcode'] for row in all_trace}),
                  memory_sse_xmm=sorted({row['xmm'] for row in all_trace}),
                  exact_nan_payload_differential=True, independent_finite_ieee_reference=True,
                  mutable_consumer_coverage=['integer xor', 'call argument', 'store argument', 'branch', 'return', 'multiple FP reads', 'both operands'],
                  left_literal_controls=True, data_shift_relocations=True, trace_ssa_images_equal=True,
                  limits='Default process MXCSR only; no claim about unmasked FP exceptions or changed rounding modes.',
                  processes='fresh private compilers and fixtures, strictly sequential, 15-second command timeout, 1-GiB limit, temporary files removed',
                  mutants=mutants, passed=True)
    if args.output:
        (ROOT / args.output).write_text(json.dumps(result, indent=2) + '\n')
    print('4/4 compiler lanes; 3 fixtures; exact raw results; both mutants rejected', flush=True)


if __name__ == '__main__':
    main()
