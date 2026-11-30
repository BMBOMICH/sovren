#!/usr/bin/env python3
"""Disassemble small, large, recursive and secret frames on both backends."""
from __future__ import annotations
import argparse
import json
import os
import re
import resource
import signal
import struct
import tempfile
from pathlib import Path
from security_common import ROOT, elf, file_at, floor, pin, receipt, run, sha

from security_sources import compiler_source
from security_image_probe import x64_cookie_checks

LANES = {
    'x86': ('compilers/linux/compiler', 'tools/fast/native_core.sov', [], 'lower_ir_x64'),
    'arm': ('compilers/linux/arm64/compiler.arm64', 'tools/fast/native_core_arm64.sov', ['qemu-aarch64'], 'lower_ir_arm64'),
}
for _lane, _env in (('x86', 'SOVREN_SECURITY_X64_COMPILER'),
                    ('arm', 'SOVREN_SECURITY_ARM64_COMPILER')):
    if os.environ.get(_env):
        _binary, _core, _prefix, _lower = LANES[_lane]
        LANES[_lane] = (os.environ[_env], _core, _prefix, _lower)
PROBE = '''  print clen
  print AUDIT_CHECKER
  audit_i: 1
  as long as audit_i <= nsym
    if kind_of(audit_i) is 1 and val_of(audit_i) > 0
      print val_of(audit_i)
      print peek_byte(id_sov,audit_i)
    audit_i: audit_i + 1
'''

def fixture(slots):
    # argc is dynamic, so a literal-only return cannot hide missing frames.
    text = 'small x:\n'
    if slots == 0:
        text += '    return x\n'
    else:
        for i in range(slots):
            text += f'    v{i}: x + {i+1}\n'
        text += '    return '+ ' + '.join(f'v{i}' for i in range(slots))+'\n'
    return text+'main argc argv:\n    print small(argc)\n    return 0\n'

SPECIAL = '''recur x:
    if x < 2
        return x
    return recur(x - 1) + recur(x - 2)
wide a b c d e f g:
    return a + b + c + d + e + f + g
main argc argv:
    secret token: argc
    print recur(8)
    print wide(1,2,3,4,5,6,7)
    return 0
'''

def inspect(image, offsets, arm, scratch):
    info = floor(image)
    data = image.read_bytes()
    base = file_at(info, info['entry'])
    end, checker, *pairs = offsets
    assert len(pairs) % 2 == 0
    markers = dict(zip(pairs[::2], pairs[1::2]))
    starts = sorted(markers)
    assert starts and starts[0] > 0 and end > starts[-1]
    rows = []
    for i, start in enumerate(starts):
        stop = starts[i+1] if i+1 < len(starts) else end
        if markers[start]:
            continue
        body = data[base+start:base+stop]
        raw = scratch / 'function.bin'
        raw.write_bytes(body)
        command = ['aarch64-linux-gnu-objdump','-D','-b','binary','-m','aarch64',raw] if arm else ['objdump','-D','-b','binary','-m','i386:x86-64',raw]
        decoded = run(command).stdout.decode()
        if arm:
            assert body[:4] in (bytes.fromhex('5f2403d5'),bytes.fromhex('df2403d5')), 'missing BTI'
            framed = bool(re.search(r'\bstp\s+x29, x30, \[sp', decoded))
            if framed:
                # LIR stores inline; the parser stores through its local BL stub.
                assert bytes.fromhex('aa030aca') in body or bytes.fromhex('a9030aca') in body, 'missing frame cookie store'
                calls = []
                for at in range(0,len(body)-3,4):
                    word = struct.unpack_from('<I',body,at)[0]
                    if word >> 26 == 0b100101:
                        imm = word & 0x3ffffff
                        if imm & 0x2000000:
                            imm -= 0x4000000
                        calls.append(start+at+imm*4)
                assert checker in calls, 'missing shared canary check'
                assert 'ldp\tx29, x30' in decoded or re.search(r'\bldp\s+x29, x30', decoded)
        else:
            assert body[:4] == bytes.fromhex('f30f1efa'), 'missing ENDBR64'
            framed = bytes.fromhex('554889e5') in body
            if framed:
                stores = re.findall(bytes.fromhex('4831e8')+b'\x90?'+bytes.fromhex('488985')+b'(.{4})', body, re.S)
                checks = x64_cookie_checks(body)
                assert stores and checks and set(stores) <= set(checks), 'missing or mismatched frame cookie check'
        if not framed:
            # A frame-free entry may return early, but may never call another
            # task, write through sp/fp, or change sp before that return.
            assert not re.search(r'\b(call|bl|blr)\s', decoded), ('unguarded non-leaf', start, stop, decoded)
            assert not re.search(r'\b(push|pop|enter|leave)\b', decoded), 'unguarded stack storage'
            assert not re.search(r'\b(?:sub|add|mov)\s+[^\n]*,%rsp', decoded)
        rows.append(dict(start=start, end=stop, framed=framed, bytes=len(body)))
    return rows

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--lane', choices=['both',*LANES], default='both')
    ap.add_argument('--runs', type=int, default=3)
    ap.add_argument('--cpu', type=int)
    ap.add_argument('--output', type=Path, required=True)
    args = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    assert args.runs == 3, 'exactly three fresh pinned runs required'
    cpu = pin(args.cpu)
    rows = []
    with tempfile.TemporaryDirectory(prefix='sovren-p3-', dir='/tmp') as td:
        d = Path(td)
        for lane in LANES if args.lane == 'both' else [args.lane]:
            binary, core, prefix, lower = LANES[lane]
            cc = ROOT / binary
            text = compiler_source(ROOT / core)
            assert text.count('  compile_src(nlen)\n') == 1
            probe = PROBE.replace('AUDIT_CHECKER','canary_addr' if lane=='arm' else '0')
            spytext = text.replace('  compile_src(nlen)\n', '  compile_src(nlen)\n'+probe)
            for mode in ['optimized', 'parser']:
                source = d / f'{lane}-{mode}.sov'
                spy = d / f'{lane}-{mode}'
                source.write_text(spytext if mode == 'optimized' else spytext.replace(lower+':\n', lower+':\n  return 0\n',1))
                run([*prefix, cc, source, '-o', spy, '--unsafe', '--allow-fs'])
                for sample in range(1,4):
                    cases = []
                    for slots in [0,1,2,3,4,5,6,7,8,9,16,64,-1]:
                        src, out = d/'fixture.sov', d/'fixture'
                        src.write_text(SPECIAL if slots == -1 else fixture(slots))
                        built = run([*prefix,spy,src,'-o',out])
                        spans = inspect(out, list(map(int,built.stdout.split())), lane=='arm', d)
                        execution = run([*prefix,out])
                        expected = '21\n28\n' if slots == -1 else str(1 if slots == 0 else slots+slots*(slots+1)//2)+'\n'
                        assert execution.stdout.decode() == expected
                        cases.append(dict(slots=slots, image_sha256=sha(out), functions=spans))
                    rows.append(dict(lane=lane, mode=mode, sample=sample, compiler_sha256=sha(cc), core_sha256=sha(ROOT/core), cases=cases))
    receipt('P3', rows, args.output, pinned_cpu=cpu, runs=3,
            policy='Every materialized source task frame is guarded; an entry without a frame must pass the decoded leaf proof.',
            limits=['ARM64 execution here uses QEMU user mode. Hardware CFI qualification is separate.',
                    'The static frame corpus covers source task emission in parser and optimized modes; hand written ABI kernels have separate audits.'])

if __name__ == '__main__':
    main()
