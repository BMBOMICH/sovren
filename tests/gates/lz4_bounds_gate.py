#!/usr/bin/env python3
"""Guarded LZ4 spans, all match widths, overlap distances and cross-decoding."""
from pathlib import Path
import ctypes
import hashlib
import json
import os
import random
import struct
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools/fast'))
from agent2_lz4 import IO
from rehost_arm64 import rehost

SOURCE = 'use lz4\n' + IO + '''guarded n:
    unsafe:
        size: ((n + 4095) / 4096 + 1) * 4096
        base: syscall(9,0,size,3,34,0 - 1,0)
        if base < 0
            return 0
        if syscall(10,base + size - 4096,4096,0,0,0,0) is not 0
            return 0
        return base
main:
    unsafe:
        h: _sov_alloc(32)
        as long as readn(h,32) is 1
            mode: peek_i64(h,0)
            n: peek_i64(h,8)
            other: peek_i64(h,16)
            cap: peek_i64(h,24)
            a: guarded(n)
            b: guarded(other)
            c: guarded(cap)
            if a is 0 or b is 0 or c is 0
                return 3
            az: ((n + 4095) / 4096 + 1) * 4096
            bz: ((other + 4095) / 4096 + 1) * 4096
            cz: ((cap + 4095) / 4096 + 1) * 4096
            p: a + az - 4096 - n
            q: b + bz - 4096 - other
            out: c + cz - 4096 - cap
            readn(p,n)
            readn(q,other)
            result: 0 - 1
            if mode is 0
                result: lz4_match_len(p,q,n)
            if mode is 1
                result: lz4_unpack(p,n,out,cap)
            if mode is 2
                result: lz4_pack(p,n,out,cap)
            poke_i64(h,0,result)
            send(h,8)
            if mode > 0 and result > 0
                if result > cap
                    return 4
                send(out,result)
            syscall(11,a,az,0,0,0,0)
            syscall(11,b,bz,0,0,0,0)
            syscall(11,c,cz,0,0,0,0)
        return 0
'''


def main():
    os.chdir(ROOT)
    compiler = Path(os.environ.get('SOVREN_TEST_COMPILER',
                                  str(ROOT / 'compilers/linux/compiler'))).resolve()
    lib = ctypes.CDLL('liblz4.so.1')
    lib.LZ4_compressBound.argtypes = [ctypes.c_int]
    lib.LZ4_compress_default.argtypes = [ctypes.c_void_p, ctypes.c_void_p,
                                       ctypes.c_int, ctypes.c_int]
    lib.LZ4_decompress_safe.argtypes = [ctypes.c_void_p, ctypes.c_void_p,
                                      ctypes.c_int, ctypes.c_int]
    rng = random.Random(20261207)
    cases = []

    def add(mode, a, b, cap, expected=None, plain=None):
        cases.append((mode, a, b, cap, expected, plain))

    sizes = [0, 1, 3, 4, 5, 7, 8, 9, 11, 12, 13, 15, 16, 19, 31, 32,
             63, 64, 65, 127, 128, 129, 255, 256, 257, 511, 512, 513,
             4095, 4096, 4097, 8193]
    for n in sizes:
        a = rng.randbytes(n)
        add(0, a, a, 0, n)
        for at in sorted({0, 1, 7, 8, 31, 32, 63, 64, 127, 128, 255, 256, n - 1}):
            if 0 <= at < n:
                b = bytearray(a)
                b[at] ^= 128
                add(0, a, bytes(b), 0, at)
        for period in [1, 2, 3, 4, 5, 7, 8, 9, 31]:
            seed = rng.randbytes(period)
            data = (seed * ((n + period - 1) // period))[:n]
            bound = lib.LZ4_compressBound(n)
            encoded = ctypes.create_string_buffer(bound)
            z = lib.LZ4_compress_default(data, encoded, n, bound)
            assert z > 0
            add(1, encoded.raw[:z], b'', n, n, data)
            if n:
                add(1, encoded.raw[:z], b'', n - 1, -1)
            add(2, data, b'', bound, plain=data)
        add(2, a, b'', lib.LZ4_compressBound(n), plain=a)
        add(2, a, b'', 0, -1)

    malformed = [(b'', 10), (b'\xf0', 20), (b'\xf0\xff', 20),
                 (b'\x10', 10), (b'\x00\x00\x00', 10),
                 (b'\x00\x01\x00', 10), (b'\x1fA\x01\x00\xff', 100),
                 (b'\x20AB', 1), (b'\xff' + b'\xff' * 30, 64)]
    for n in [7, 8, 9, 15, 16, 17, 31, 32, 33]:
        malformed.append((b'\xf0' + b'\xff' * n, 8192))
        malformed.append((b'\x1fA\x01\x00' + b'\xff' * n, 8192))
    for data, cap in malformed:
        add(1, data, b'', cap, -1)

    payload = b''.join(struct.pack('<4q', mode, len(a), len(b), cap) + a + b
                       for mode, a, b, cap, _, _ in cases)
    rows = []
    with tempfile.TemporaryDirectory(prefix='sov-lz4-guard-') as td:
        tmp = Path(td)
        arm_source = tmp / 'compiler.sov'
        arm_source.write_text(rehost((ROOT / 'tools/fast/native_core_arm64.sov').read_text()))
        arm = tmp / 'compiler'
        subprocess.run([compiler, arm_source, '-o', arm, '--unsafe', '--allow-fs'],
                       check=True, capture_output=True, timeout=30)
        for lane, cc, runner in [('x86', compiler, []),
                                 ('arm64', arm, ['qemu-aarch64'])]:
            source = SOURCE
            if lane == 'arm64':
                for a, b in [(0, 63), (1, 64), (9, 222), (10, 226), (11, 215)]:
                    source = source.replace('syscall(' + str(a) + ',',
                                            'syscall(' + str(b) + ',')
            src, image = tmp / (lane + '.sov'), tmp / lane
            src.write_text(source)
            build = subprocess.run([cc, src, '-o', image], capture_output=True, timeout=30)
            assert build.returncode == 0, (lane, build.returncode, build.stderr)
            proc = subprocess.run([*runner, image], input=payload, capture_output=True, timeout=60)
            assert proc.returncode == 0, (lane, proc.returncode, proc.stderr)
            at = 0
            for index, (mode, a, b, cap, expected, plain) in enumerate(cases):
                result, = struct.unpack_from('<q', proc.stdout, at)
                at += 8
                output = b''
                if mode > 0 and result > 0:
                    output = proc.stdout[at:at + result]
                    at += result
                if expected is not None:
                    assert (result < 0 if expected < 0 else result == expected), (
                        lane, index, mode, len(a), cap, result, expected)
                if mode == 1 and plain is not None:
                    assert output == plain, (lane, index, 'decoded bytes')
                if mode == 2 and plain is not None:
                    assert result > 0
                    decoded = ctypes.create_string_buffer(len(plain) + 1)
                    got = lib.LZ4_decompress_safe(output, decoded, result, len(plain))
                    assert got == len(plain) and decoded.raw[:got] == plain, (
                        lane, index, 'independent liblz4 cross-decoding')
            assert at == len(proc.stdout)
            rows.append(dict(lane=lane, checks=len(cases), passed=True,
                             compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),
                             source_sha256=hashlib.sha256(source.encode()).hexdigest(),
                             image_sha256=hashlib.sha256(image.read_bytes()).hexdigest()))
            print(lane, len(cases), 'guarded codec/span checks', flush=True)
    print(json.dumps(dict(schema=1, rows=rows, passed=True, guard_pages=True,
                          library_sha256=hashlib.sha256(
                              (ROOT / 'library/core/lz4.sov').read_bytes()).hexdigest())))


if __name__ == '__main__':
    main()
