#!/usr/bin/env python3
"""Bounded template decoding against independent byte interpreters and guards."""
import argparse
import base64
import binascii
import hashlib
import json
from pathlib import Path
import random
import resource
import struct
import tempfile
from compiler_rows import support, run
from compiler_native import longest_signature
from gen_compiler_native import compile_kernels
from keyword_ids import function
from native_pack import packed

ROOT = Path(__file__).resolve().parents[2]


def reference(encoded, cap):
    output = bytearray([165]) * max(cap, 0)
    try:
        if len(encoded) % 4 == 1:
            raise ValueError('base64 extent')
        raw = base64.b64decode(encoded + b'=' * (-len(encoded) % 4), validate=True)
        if base64.b64encode(raw).rstrip(b'=') != encoded:
            raise ValueError('noncanonical base64')
    except (ValueError, binascii.Error):
        return -1, output
    if cap < 0:
        return -1, output
    i = o = 0
    try:
        while i < len(raw):
            token = raw[i]
            i += 1
            literal = token >> 4
            if literal == 15:
                while True:
                    more = raw[i]
                    i += 1
                    literal += more
                    if more != 255:
                        break
            if literal > len(raw) - i or literal > cap - o:
                return -1, output
            output[o:o+literal] = raw[i:i+literal]
            i += literal
            o += literal
            if i == len(raw):
                return o, output
            distance = raw[i] + raw[i+1] * 256
            i += 2
            if not 0 < distance <= o:
                return -1, output
            count = (token & 15) + 4
            if (token & 15) == 15:
                while True:
                    more = raw[i]
                    i += 1
                    count += more
                    if more != 255:
                        break
            if count > cap - o:
                return -1, output
            for _ in range(count):
                output[o] = output[o-distance]
                o += 1
    except IndexError:
        return -1, output
    return o, output


def cases():
    rng = random.Random(0x4C5A34)
    rows = []
    for n in [*range(65), 127, 128, 129, 254, 255, 256, 257, 4095, 4096, 4097, 16384]:
        for data in (b'A' * n, bytes(i & 255 for i in range(n)), bytes(rng.randrange(256) for _ in range(n))):
            encoded = packed(data).encode()
            for cap in sorted({max(0, n-1), n, n+7}):
                result, actual = reference(encoded, cap)
                if cap >= n:
                    assert result == n and actual[:n] == data
                rows.append((encoded, cap))
    # Distances not divisible by eight must retain overlapping byte semantics
    # even when a maintained implementation moves words and GCC vectorizes it.
    for period in range(2, 34):
        data = bytes((i * 37) & 255 for i in range(period)) * 64 + b'tail'
        rows.append((packed(data).encode(), len(data)))
    raw_cases = [b'', b'\xf0', b'\xf0\xff', b'\x10', b'\x10A', b'\x00\x00\x00', b'\x00\x01\x00', b'\x1fA\x01\x00', b'\x1fA\x01\x00\xff', b'\x10A\x01\x00', b'\x8fABCDEFGH\x08\x00\x01']
    raw_cases += [bytes(rng.randrange(256) for _ in range(rng.randrange(128))) for _ in range(128)]
    for raw in raw_cases:
        encoded = base64.b64encode(raw).rstrip(b'=')
        for cap in (0, 1, 7, 8, 31, 512):
            rows.append((encoded, cap))
    for encoded in (b'A', b'AB', b'ABC', b'ABCD', b'=AAA', b'AA=A', b'AAAA=', b'AA?A', b'AA\xffA', b'/w', b'////', b'AAAA'):
        rows.append((encoded, 64))
    # Invalid alphabet bytes around every grouped/vector boundary must fail
    # before exposing decoded template bytes to the caller's output span.
    alphabet = set(b'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/')
    valid = base64.b64encode(bytes([0xF0, 49]) + b'Z' * 64).rstrip(b'=')
    for offset in (0, 1, 2, 3, 15, 16, 30, 31, 32, 33, 62, 63, 64, 65):
        for value in range(256):
            if value not in alphabet:
                encoded = valid[:offset] + bytes([value]) + valid[offset + 1:]
                rows.append((encoded, 71))
    rows += [(b'', -1), (packed(b'negative').encode(), -1)]
    return rows


def b64_state_oracle(core, directory, compiler, kernels):
    # Compare every destination byte, including partial output on malformed
    # input, short capacities and overlapping input/output. Valid decodes also
    # have an independent Python-standard-library result.
    rng = random.Random(0xB64032)
    samples = []
    for count in range(97):
        data = bytes(rng.randrange(256) for _ in range(count))
        encoded = base64.b64encode(data).rstrip(b'=')
        for cap in sorted({0, max(0, count-1), count, count+7}):
            samples.append((encoded, cap, 65536))
    valid = base64.b64encode(bytes(range(96))).rstrip(b'=')
    for offset in (0, 1, 2, 3, 30, 31, 32, 33, 62, 63, 64, 65, 94, 95, 96, 97, 126, 127):
        for value in (0, 9, 10, 32, 61, 63, 127, 128, 255):
            samples.append((valid[:offset] + bytes([value]) + valid[offset+1:], 103, 65536))
    for delta in range(-33, 34):
        samples.append((valid, 103, delta))
    payload = b''.join(struct.pack('<3q',len(encoded),cap,delta)+encoded for encoded,cap,delta in samples)
    text = support(core) + ''.join(function(core,n) for n in ('native_b64val','native_b64'))
    text += f'''main:
  dummy: oracle_init()
  input: _sov_alloc({len(payload)})
  got: 0
  as long as got < {len(payload)}
    part: syscall(0,0,input + got,{len(payload)} - got,0,0,0)
    if part <= 0
      return 3
    got: got + part
  sm: syscall(9,0,8192,3,34,0 - 1,0)
  om: syscall(9,0,8192,3,34,0 - 1,0)
  if syscall(10,sm + 4096,4096,0,0,0,0) is not 0
    return 4
  if syscall(10,om + 4096,4096,0,0,0,0) is not 0
    return 5
  result: _sov_alloc(8)
  at: 0
  as long as at < {len(payload)}
    count: peek_i64(input,at)
    cap: peek_i64(input,at + 8)
    delta: peek_i64(input,at + 16)
    source: sm + 4096 - count
    output: om + 4096 - cap
    dummy: simd_set(sm,165,4096)
    dummy: simd_set(om,165,4096)
    if delta is not 65536
      source: sm + 1024
      output: source + delta
    dummy: simd_copy(source,input + at + 24,count)
    poke_i64(result,0,native_b64(source,count,output,cap))
    dummy: syscall(1,1,result,8,0,0,0)
    dummy: syscall(1,1,output,cap,0,0,0)
    at: at + 24 + count
  return 0
'''
    data, relocs = kernels['auto_native_b64']
    signature = longest_signature(data, relocs)
    outputs = {}
    for lane in ('source', 'native', 'native-scalar'):
        lane_text = text.replace('compile_src', 'probe_compile') if lane == 'source' else text
        if lane == 'native-scalar':
            lane_text = lane_text.replace('source_avx: hw_avx2_have()', 'source_avx: 0')
        src, image = directory/'b64.sov', directory/'b64'
        src.write_text(lane_text)
        run([compiler,src,'-o',image,'--unsafe','--allow-fs'])
        assert (signature in image.read_bytes()) == (lane != 'source'), (lane,'b64 selection')
        outputs[lane] = run([image],payload).stdout
    assert outputs['source'] == outputs['native'] == outputs['native-scalar'], 'full b64 destination state differs'
    at = 0
    valid_checks = 0
    for encoded, cap, delta in samples:
        result = struct.unpack_from('<q',outputs['source'],at)[0]
        actual = outputs['source'][at+8:at+8+cap]
        at += 8 + cap
        if delta == 65536:
            try:
                wanted = base64.b64decode(encoded+b'='*(-len(encoded)%4),validate=True)
                canonical = base64.b64encode(wanted).rstrip(b'=') == encoded
            except binascii.Error:
                canonical = False
            if canonical and len(wanted) <= cap:
                assert result == len(wanted) and actual[:len(wanted)] == wanted
                valid_checks += 1
    assert at == len(outputs['source'])
    return dict(cases=len(samples), independent_valid_decodes=valid_checks,
                overlapping_cases=67, complete_destination_sha256=hashlib.sha256(outputs['source']).hexdigest())


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--output', type=Path)
    a = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024**3, 1024**3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    core = (ROOT/'tools/fast/native_core.sov').read_text()
    cc = ROOT/'compilers/linux/compiler'
    records = bytearray()
    wanted = bytearray()
    samples = cases()
    for encoded, cap in samples:
        records += struct.pack('<Qq', len(encoded), cap) + encoded
        result, output = reference(encoded, cap)
        wanted += struct.pack('<q', result) + output
    text = support(core) + 'arena: 0\n' + ''.join(function(core, n) for n in ('native_b64val', 'native_b64', 'native_unpack'))
    text += f"""main:
  dummy: oracle_init()
  arena: syscall(9,0,4194304,3,34,0 - 1,0)
  if arena < 0
    return 3
  input: _sov_alloc({len(records)})
  got: 0
  as long as got < {len(records)}
    part: syscall(0,0,input + got,{len(records)} - got,0,0,0)
    if part <= 0
      return 4
    got: got + part
  answer: _sov_alloc(8)
  at: 0
  as long as at < {len(records)}
    count: peek_i64(input,at)
    cap: peek_i64(input,at + 8)
    visible: cap
    if visible < 0
      visible: 0
    span: (count + 4095) / 4096 * 4096
    if span is 0
      span: 4096
    output_span: (visible + 4095) / 4096 * 4096
    if output_span is 0
      output_span: 4096
    sm: syscall(9,0,span + 4096,3,34,0 - 1,0)
    om: syscall(9,0,output_span + 4096,3,34,0 - 1,0)
    if syscall(10,sm + span,4096,0,0,0,0) is not 0
      return 5
    if syscall(10,om + output_span,4096,0,0,0,0) is not 0
      return 6
    source: sm + span - count
    output: om + output_span - visible
    dummy: simd_copy(source,input + at + 16,count)
    dummy: simd_set(output,165,visible)
    poke_i64(answer,0,native_unpack(source,count,output,cap))
    dummy: syscall(1,1,answer,8,0,0,0)
    dummy: syscall(1,1,output,visible,0,0,0)
    dummy: syscall(11,sm,span + 4096,0,0,0,0)
    dummy: syscall(11,om,output_span + 4096,0,0,0,0)
    at: at + 16 + count
  return 0
"""
    kernels = compile_kernels()
    data, relocs = kernels['auto_native_unpack']
    signature = longest_signature(data, relocs)
    lanes = []
    with tempfile.TemporaryDirectory(prefix='sov-template-pack-') as td:
        t = Path(td)
        raw_b64 = b64_state_oracle(core, t, cc, kernels)
        for lane in ('source', 'native', 'native-scalar', 'mutant'):
            lane_text = text.replace('compile_src', 'probe_compile') if lane == 'source' else text
            if lane == 'native-scalar':
                lane_text = lane_text.replace('source_avx: hw_avx2_have()', 'source_avx: 0')
            if lane == 'mutant':
                lane_text = lane_text.replace('native_unpack p n out cap:\n', 'native_unpack p n out cap:\n  return 0 - 123\n')
            src, out = t/'probe.sov', t/'probe'
            src.write_text(lane_text)
            run([cc, src, '-o', out, '--unsafe', '--allow-fs'])
            assert (signature in out.read_bytes()) == (lane in ('native', 'native-scalar')), (lane, 'selection')
            actual = run([out], bytes(records)).stdout
            expected = bytearray(wanted)
            if lane == 'mutant':
                expected.clear()
                for _, cap in samples:
                    expected += struct.pack('<q', -123) + bytes([165]) * max(cap, 0)
            assert actual == expected, (lane, 'decoder bytes', len(actual), len(expected), next((i for i, (x, y) in enumerate(zip(actual, expected)) if x != y), None))
            lanes.append(dict(lane=lane, cases=len(samples), stdout_sha256=hashlib.sha256(actual).hexdigest()))
    report = dict(passed=True, raw_b64=raw_b64, lanes=lanes, guard='encoded input and output end at PROT_NONE', compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest())
    if a.output:
        a.output.write_text(json.dumps(report, indent=2)+'\n')
    print(len(samples), 'bounded template decoding cases per source/native/mutant lane; full output and sentinels')
if __name__ == '__main__':
    main()
