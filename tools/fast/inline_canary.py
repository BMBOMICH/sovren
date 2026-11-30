#!/usr/bin/env python3
"""Inline canary encodings, preserved return values and every-bit fault probes."""
import argparse
import ctypes
import hashlib
import json
import mmap
import os
from pathlib import Path
import re
import resource
import signal
import struct
import subprocess
import tempfile

import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'verification'))
from security_sources import compiler_source
from security_image_probe import x64_cookie_checks
ROOT = Path('/root/sovren_fast') if Path(__file__).resolve().parent.name != 'fast' else Path(__file__).resolve().parents[2]
COOKIE = 0xfedcba9876543210
DATA_REF = 0x123456
RETURN = 0x0123456789abcdef
SLOTS = list(range(4097)) + [8191, 32767, 65535, 69631]
FIXTURE = '''bias: 1
calc x:
    a: x + 1
    b: x + 2
    c: x + 3
    d: x + 4
    e: x + 5
    f: x + 6
    g: x + 7
    h: x + 8
    return a + b + c + d + e + f + g + h + bias
main argc argv:
    print calc(argc)
'''


def run(command):
    return subprocess.run(['timeout', '-k', '2s', '15s', *map(str, command)], cwd=ROOT, capture_output=True, timeout=18)


def reference(slot):
    return (bytes.fromhex('4c8b1d') + struct.pack('<I', DATA_REF) + bytes.fromhex('4c339d') +
            struct.pack('<i', -(slot + 1) * 8) + bytes.fromhex('4939eb74020f0b'))


def emitted(compiler, directory, helper, label):
    source = 'code: 0\nclen: 0\n' + f'''canary_data:
    return {DATA_REF}
rf_add off:
    poke_i32(code,clen,off)
    clen: clen + 4
    return 0
''' + helper + '''main:
    code: _sov_alloc(100000)
    slot: 0
    as long as slot < 4097
        dummy: emit_canary_check(slot)
        slot: slot + 1
'''
    source += ''.join(f'    dummy: emit_canary_check({slot})\n' for slot in SLOTS[4097:])
    source += '    syscall(1,1,code,clen,0,0,0)\n'
    src = directory / (label + '.sov'); src.write_text(source); out = directory / label
    p = run([compiler, src, '-o', out, '--unsafe']); assert p.returncode == 0, (label, p.returncode, p.stderr[-500:])
    p = run([out]); assert p.returncode == 0, (label, p.returncode)
    return p.stdout


def execute(check, slot, flip):
    # A small SysV wrapper constructs the cookie in its own frame, optionally
    # flips supplied bits, sets rax, runs the actual emitted bytes and returns.
    frame = ((slot + 1) * 8 + 15) // 16 * 16
    code = bytes.fromhex('554889e54881ec') + struct.pack('<I', frame)
    code += bytes.fromhex('49bb') + struct.pack('<Q', COOKIE) + bytes.fromhex('4931eb4931fb4c899d') + struct.pack('<i', -(slot + 1) * 8)
    code += bytes.fromhex('48b8') + struct.pack('<Q', RETURN)
    # Resolve the actual emitted RIP field to a private random-key cell.
    key_at = len(code) + len(check) + 2
    check = check[:3] + struct.pack('<i', key_at - len(code) - 7) + check[7:]
    code += check + bytes.fromhex('c9c3') + struct.pack('<Q', COOKIE)
    child = os.fork()
    if child == 0:
        ctypes.CDLL(None).prctl(4, 0, 0, 0, 0)
        region = mmap.mmap(-1, len(code), prot=mmap.PROT_READ | mmap.PROT_WRITE)
        region.write(code)
        address = ctypes.addressof(ctypes.c_char.from_buffer(region))
        protect = ctypes.CDLL(None).mprotect
        protect.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int]
        protect.restype = ctypes.c_int
        if protect(address, len(code), mmap.PROT_READ | mmap.PROT_EXEC):
            os._exit(18)
        got = ctypes.CFUNCTYPE(ctypes.c_uint64, ctypes.c_uint64)(address)(flip)
        os._exit(0 if got == RETURN else 17)
    expired = False
    def alarm(signum, frame):
        nonlocal expired
        expired = True
        os.kill(child, signal.SIGKILL)
    previous = signal.signal(signal.SIGALRM, alarm); signal.setitimer(signal.ITIMER_REAL, 2)
    try: _, status = os.waitpid(child, 0)
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0); signal.signal(signal.SIGALRM, previous)
    assert not expired, ('canary machine-code timeout', slot, flip)
    if flip: assert os.WIFSIGNALED(status) and os.WTERMSIG(status) == signal.SIGILL, (slot, flip, status)
    else: assert os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0, (slot, status)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--compiler', default='compilers/linux/compiler'); ap.add_argument('--source', default='tools/fast/native_core.sov'); ap.add_argument('--output'); args = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3)); resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    cc = ROOT / args.compiler; core = compiler_source(ROOT / args.source)
    helper = re.search(r'^emit_canary_compare slot:\n.*?(?=^lir_x_ret cs:)', core, re.M | re.S).group()
    expected = b''.join(reference(slot) for slot in SLOTS)
    with tempfile.TemporaryDirectory(prefix='sov-canary-', dir=os.environ.get('TMPDIR')) as td:
        directory = Path(td); actual = emitted(cc, directory, helper, 'encodings')
        assert actual == expected, 'inline canary bytes/offsets differ from independent encoding reference'
        probes = 0
        for slot in (0, 1, 7, 8, 15, 127, 4095, 65535, 69631):
            index = SLOTS.index(slot); check = actual[index * 21:(index + 1) * 21]
            for flip in [0] + [1 << bit for bit in range(64)] + [(1 << 64) - 1]:
                execute(check, slot, flip); probes += 1
        lanes = []
        for name, text in [('normal', None), ('SSA', core.replace('SSA_CHECK: 0', 'SSA_CHECK: 1', 1)), ('parser', core.replace('lower_ir_x64:\n', 'lower_ir_x64:\n  return 0\n', 1))]:
            compiler = cc
            if text is not None:
                src = directory / ('cc-' + name + '.sov'); src.write_text(text); compiler = directory / ('cc-' + name)
                p = run([cc, src, '-o', compiler, '--unsafe', '--allow-fs']); assert p.returncode == 0, (name, 'compiler build', p.returncode, p.stderr[-400:])
            src = directory / ('fixture-' + name + '.sov'); src.write_text(FIXTURE); out = directory / ('fixture-' + name)
            p = run([compiler, src, '-o', out]); assert p.returncode == 0, (name, 'build', p.returncode, p.stderr[-400:])
            image = out.read_bytes()
            matches = x64_cookie_checks(image)
            assert matches, (name, 'compiler did not use the inline check')
            p = run([out]); assert p.returncode == 0 and p.stdout == b'45\n', (name, p.returncode, p.stdout)
            lanes.append(dict(lane=name, inline_checks=len(matches), image_sha256=hashlib.sha256(image).hexdigest()))
        assert lanes[0]['image_sha256'] == lanes[1]['image_sha256'], 'SSA changed canary image'
        rejected = []
        for name, old, new in [
            ('wrong-key-ref', 'rf_add(canary_data())', 'rf_add(canary_data() + 8)'),
            ('wrong-frame-register', 'clen + 9,235', 'clen + 9,227'),
            ('truncated-compare', 'clen + 7,73', 'clen + 7,65'),
            ('wrong-displacement', '(slot + 1) * 8', '(slot + 2) * 8'),
            ('inverted-branch', 'clen,116', 'clen,117'),
            ('lost-trap', 'poke_byte(code,clen + 2,15)\n', 'poke_byte(code,clen + 2,144)\n')]:
            assert helper.count(old) == 1, name
            assert emitted(cc, directory, helper.replace(old, new, 1), 'mutant-' + name) != expected, ('mutant survived', name)
            rejected.append(name)
    result = dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(), source_sha256=hashlib.sha256(core.encode()).hexdigest(),
                  helper_sha256=hashlib.sha256(helper.encode()).hexdigest(), encoding_cases=len(SLOTS), runtime_probes=probes,
                  semantic_rule='stored == (frame_pointer xor process_AT_RANDOM_key); every cookie bit checked; rax preserved',
                  runtime_fault_dumping=False, lanes=lanes, mutants_rejected=rejected, passed=True)
    if args.output: (ROOT / args.output).write_text(json.dumps(result, indent=2) + '\n')
    print('ok', len(SLOTS), 'independent encodings;', probes, 'valid/corrupt-cookie runtime probes;', len(lanes), 'compiler lanes;', len(rejected), 'mutants rejected')


if __name__ == '__main__': main()
