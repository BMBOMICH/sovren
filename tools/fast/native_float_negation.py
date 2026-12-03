#!/usr/bin/env python3
"""Native floating unary minus: exact sign bits, authoritative IR and mutants.

The field oracle independently flips bit 63, including signed zero and every
NaN payload. Dynamic arithmetic is checked against Python binary64 and then
against the same exact sign invariant. All commands run serially, in fresh
processes, with individual 15-second timeouts and a 1-GiB address-space cap.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import random
import resource
import struct
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
SIGN = 1 << 63
MASK = (1 << 64) - 1
IR_BLOCK = """        # Preserve the IEEE sign flip in the authoritative IR as raw bits.
        # Integer negation and subtraction from +0 do not preserve -0/NaNs.
        un_fv: ir_cur
        un_fs: ir_const_i(0 - 9223372036854775807 - 1)
        dummy: p3_ir_row(12,TW_I64,0,0 - 2,un_fv,un_fs,cfg_cur)
"""
IR_ROW = '        dummy: p3_ir_row(12,TW_I64,0,0 - 2,un_fv,un_fs,cfg_cur)\n'
TRACE = """        print 978
        print un_fv
        print un_fs
        print ir_cur
        print peek_i64(ir_base,(ir_n - 1) * 16)
        print peek_i64(ir_base,(ir_n - 1) * 16 + 8)
        print peek_i64(ir_side_base,(ir_side_n - 1) * 8)
"""
INLINE = '  ir_n: ips_run(ir_fn_start,ir_body_n)\n'
WRAPPERS = """ng_literal_zero:
    return bits_of_float(-0.0)
ng_literal_fraction:
    return bits_of_float(-1.5)
ng_double_zero:
    return bits_of_float(-(-0.0))
ng_double_fraction:
    return bits_of_float(-(-1.5))
ng_parenthesized_fraction:
    return bits_of_float(-(1.5))
ng_dynamic x:
    return bits_of_float(-bits_to_f64(x))
ng_local x:
    native: bits_to_f64(x)
    return bits_of_float(-native)
ng_double_dynamic x:
    return bits_of_float(-(-bits_to_f64(x)))
ng_parenthesized_dynamic x:
    return bits_of_float(-(bits_to_f64(x)))
ng_mutated_local x:
    native: bits_to_f64(x)
    native: -native
    native: -native
    return bits_of_float(-native)
ng_returned_native x:
    return -bits_to_f64(x)
"""


def digest(value):
    return hashlib.sha256(value).hexdigest()


def is_nan(value):
    return value & 0x7ff0000000000000 == 0x7ff0000000000000 and value & ((1 << 52) - 1) != 0


def double(value):
    return struct.unpack('<d', struct.pack('<Q', value))[0]


def bits(value):
    return struct.unpack('<Q', struct.pack('<d', value))[0]


def run(command, data=None):
    return subprocess.run(['timeout', '-k', '2s', '15s', *map(str, command)],
                          cwd=ROOT, input=data, capture_output=True, timeout=17)


def fixture():
    # All exponent classes, both signs, zeros, subnormals, infinities, quiet
    # and signaling NaNs; the sign-only reference preserves every payload.
    values = [(sign << 63) | (exponent << 52) | mantissa
              for exponent in range(2048) for sign in (0, 1)
              for mantissa in (0, 1, 1 << 51, (1 << 52) - 1)]
    rng = random.Random(0xf106a71)
    values += [rng.getrandbits(64) for _ in range(256)]
    calls = ['ng_literal_zero()', 'ng_literal_fraction()', 'ng_double_zero()',
             'ng_double_fraction()', 'ng_parenthesized_fraction()',
             'ng_dynamic(x)', 'ng_local(x)', 'ng_double_dynamic(x)',
             'ng_parenthesized_dynamic(x)', 'ng_mutated_local(x)',
             'ng_returned_native(x)']
    source = 'use f64\n' + WRAPPERS
    for op, symbol, constant in [('add', '+', '1.5'), ('sub', '-', '1.5'),
                                 ('mul', '*', '1.5'), ('div', '/', '2.0')]:
        source += ('ng_base_' + op + ' x:\n'
                   '    return bits_of_float(bits_to_f64(x) ' + symbol + ' ' + constant + ')\n'
                   'ng_negative_' + op + ' x:\n'
                   '    return bits_of_float(-(bits_to_f64(x) ' + symbol + ' ' + constant + '))\n')
        calls += ['ng_base_' + op + '(x)', 'ng_negative_' + op + '(x)']
    stride = len(calls) * 8
    source += ('ng_matrix data out n:\n'
               '    i: 0\n'
               '    as long as i < n\n'
               '        x: peek_i64(data,i * 8)\n'
               '        off: i * ' + str(stride) + '\n')
    for column, call in enumerate(calls):
        source += '        poke_i64(out,off + ' + str(column * 8) + ',' + call + ')\n'
    source += '''        i: i + 1
    return 0
main:
    n: CASE_COUNT
    data: _sov_alloc(n * 8)
    out: _sov_alloc(n * STRIDE)
    have: 0
    as long as have < n * 8
        at: data + have
        left: n * 8 - have
        got: syscall(0,0,at,left,0,0,0)
        if got <= 0
            return 1
        have: have + got
    ng_matrix(data,out,n)
    sent: 0
    as long as sent < n * STRIDE
        at: out + sent
        left: n * STRIDE - sent
        got: syscall(1,1,at,left,0,0,0)
        if got <= 0
            return 2
        sent: sent + got
    return 0
'''.replace('CASE_COUNT', str(len(values))).replace('STRIDE', str(stride))
    # The byte-oracle transport uses raw addresses and descriptor syscalls.
    # Keep that transport explicitly unsafe; every floating wrapper and the
    # independent expected-bit/mutation assertions remain unchanged.
    lines=[];raw_transport=False
    for line in source.splitlines():
        if line and not line[0].isspace():
            raw_transport=line.startswith('ng_matrix ') or line=='main:'
            lines.append(line)
            if raw_transport:lines.append('    unsafe:')
        else:
            lines.append(('    ' if raw_transport and line else '')+line)
    source='\n'.join(lines)+'\n'
    return source, b''.join(struct.pack('<Q', value) for value in values), values, calls


def verify(output, values, calls):
    width = len(calls)
    assert len(output) == len(values) * width * 8, ('result size', len(output))
    for row, raw in enumerate(values):
        words = struct.unpack_from('<' + str(width) + 'Q', output, row * width * 8)
        expected = [SIGN, bits(-1.5), 0, bits(1.5), bits(-1.5),
                    raw ^ SIGN, raw ^ SIGN, raw, raw ^ SIGN, raw ^ SIGN, raw ^ SIGN]
        for column, wanted in enumerate(expected):
            assert words[column] == wanted, ('exact sign bits', row, calls[column],
                                             hex(raw), hex(words[column]), hex(wanted))
        number = double(raw)
        references = [number + 1.5, number - 1.5, number * 1.5, number / 2.0]
        for op, reference in enumerate(references):
            column = 11 + op * 2
            before, after = words[column:column + 2]
            if math.isnan(reference):
                assert is_nan(before), ('dynamic NaN', row, calls[column], hex(before))
            else:
                assert before == bits(reference), ('dynamic IEEE', row, calls[column],
                                                    hex(raw), hex(before), hex(bits(reference)))
            # The language's unary minus is a sign-bit operation: it must
            # preserve all mantissa/payload bits of the computed result.
            assert after == before ^ SIGN, ('dynamic sign bits', row, calls[column + 1],
                                             hex(before), hex(after))


def trace_rows(output):
    words = list(map(int, output.split()))
    assert words and len(words) % 7 == 0, ('trace shape', words[-14:])
    result = []
    for i in range(0, len(words), 7):
        tag, operand, sign, definition, w0, w1, mask = words[i:i + 7]
        w0 &= MASK
        w1 &= MASK
        assert tag == 978 and min(operand, sign, definition) >= 0
        assert mask & MASK == SIGN, ('sign constant', mask)
        assert w0 & 255 == 12 and (w0 >> 8) & 255 == 65, ('XOR row opcode/type', w0)
        assert (w0 >> 16) & 255 == 0, ('XOR row flags', w0)
        actual_def = ((w0 >> 48) & 65535) | ((w1 & 255) << 16)
        assert actual_def == definition + 1
        assert (w1 >> 8) & 0xffffff == operand + 1
        assert (w1 >> 32) & 0xffffff == sign + 1
        result.append(dict(operand=operand, sign=sign, definition=definition,
                           opcode=12, type_width=65, mask=hex(SIGN)))
    return result


def build_compiler(tmp, name, core, seed):
    src = tmp / (name + '-compiler.sov')
    out = tmp / (name + '-compiler')
    if name in ('trace', 'missing-xor-row'):
        # Execute the modified retained implementation, including recursive
        # calls, while keeping the native dispatch string independent.
        core = core.replace('unary_expr:', 'source_unary_expr:').replace('unary_expr(', 'source_unary_expr(')
    src.write_text(core)
    result = run([seed, src, '-o', out, '--unsafe', '--allow-fs'])
    assert result.returncode == 0, (name, 'compiler build', result.returncode,
                                    result.stderr[-600:], result.stdout[-300:])
    return out, dict(lane=name, source_sha256=digest(core.encode()),
                     image_sha256=digest(out.read_bytes()))


def build_fixture(tmp, name, source, compiler):
    src = tmp / (name + '.sov')
    out = tmp / name
    src.write_text(source)
    result = run([compiler, src, '-o', out])
    assert result.returncode == 0, (name, 'fixture build', result.returncode,
                                    result.stderr[-600:], result.stdout[-300:])
    return out, result.stdout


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
    assert core.count(IR_BLOCK) == core.count(IR_ROW) == 1
    assert core.count('SSA_CHECK: 0') == core.count(INLINE) == 1
    source, data, values, calls = fixture()
    compiler_meta, lanes, images, outputs = [], [], {}, {}
    trace = []
    with tempfile.TemporaryDirectory(prefix='sov-native-float-negation-',
                                     dir=os.environ.get('TMPDIR')) as td:
        tmp = Path(td)
        variants = [
            ('normal', core),
            ('trace', core.replace(IR_ROW, IR_ROW + TRACE, 1)),
            ('SSA', core.replace('SSA_CHECK: 0', 'SSA_CHECK: 1', 1)),
            ('no-inline', core.replace(INLINE, '  ir_n: ir_body_n\n', 1)),
        ]
        for lane, variant in variants:
            compiler, meta = build_compiler(tmp, lane, variant, seed)
            compiler_meta.append(meta)
            target, build_stdout = build_fixture(tmp, lane, source, compiler)
            if lane == 'trace':
                trace = trace_rows(build_stdout)
                assert len(trace) >= 15, ('unary paths not exercised', len(trace))
            else:
                assert not build_stdout.strip(), (lane, 'unexpected compiler output', build_stdout[-300:])
            result = run([target], data)
            assert result.returncode == 0, (lane, 'fixture run', result.returncode, result.stderr[-400:])
            verify(result.stdout, values, calls)
            images[lane], outputs[lane] = target.read_bytes(), result.stdout
            lanes.append(dict(lane=lane, image_sha256=digest(images[lane]),
                              output_sha256=digest(result.stdout), output_bytes=len(result.stdout),
                              patterns=len(values), values_per_pattern=len(calls), passed=True))
            print('ok', lane, len(values), 'patterns;', len(calls), 'exact unary/dynamic results', flush=True)
        assert images['normal'] == images['trace'] == images['SSA'], 'trace/SSA changed generated image'
        assert len(set(outputs.values())) == 1, 'compiler lanes differ in raw result bytes'
        mutant, meta = build_compiler(tmp, 'missing-xor-row', core.replace(IR_BLOCK, '', 1), seed)
        compiler_meta.append(meta)
        target, _ = build_fixture(tmp, 'missing-xor-fixture', source, mutant)
        result = run([target], data)
        assert result.returncode == 0 and len(result.stdout) == len(outputs['normal']), (
            'missing-XOR mutant did not execute', result.returncode, len(result.stdout), result.stderr[-300:])
        assert result.stdout != outputs['normal'], 'missing-XOR IR mutant survived'
        try:
            verify(result.stdout, values, calls)
        except AssertionError as exc:
            mutant_failure = str(exc)
        else:
            raise AssertionError('independent reference accepted missing-XOR mutant')
        print('rejected missing-XOR IR mutant:', mutant_failure, flush=True)
    result = dict(compiler_sha256=digest(seed.read_bytes()), core_sha256=digest(core.encode()),
                  gate_sha256=digest(Path(__file__).read_bytes()), source_sha256=digest(source.encode()),
                  input_sha256=digest(data), output_sha256=digest(outputs['normal']),
                  patterns=len(values), values_per_pattern=len(calls), operations=calls,
                  reference='independent bit-63 XOR; Python binary64 arithmetic; exact computed-result sign/payload invariant',
                  coverage=['negative literal zero/fraction', 'double negation', 'parentheses', 'typed locals',
                            'mutated locals', 'raw runtime payloads', 'all exponents and both signs',
                            'quiet/signaling NaN payloads', 'dynamic add/subtract/multiply/divide'],
                  compiler_variants=compiler_meta, lanes=lanes, traced_xor_rows=trace,
                  trace_ssa_images_equal=True, exact_nan_payload_signs=True,
                  mutants=[dict(name='missing-xor-row', rejected=True, reason=mutant_failure)],
                  limits='Default MXCSR only; no claim about unmasked floating exceptions or alternate rounding modes.',
                  processes='fresh private builds, serial commands, 15-second limits, 1-GiB address-space cap, temporary files removed',
                  passed=True)
    if args.output:
        (ROOT / args.output).write_text(json.dumps(result, indent=2) + '\n')
    print('4/4 native floating negation lanes; exact sign bits; missing-XOR mutant rejected', flush=True)


if __name__ == '__main__':
    main()
