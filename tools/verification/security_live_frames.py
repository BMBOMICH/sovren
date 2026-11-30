#!/usr/bin/env python3
"""Corrupt live source-task frame cookies, keeping production checks intact.

A named helper is replaced by a leaf which flips a bit in its caller's live
cookie. The unmodified and zero-flip controls must return 42. The compiler
observer only prints symbols: its output must match the shipping compiler.
Neither the victim, seed, stored key, startup nor checker is patched.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import resource
import signal
import struct
import subprocess
import tempfile

from security_common import ROOT, file_at, floor, receipt, sha
from security_image_probe import observer, LANES, x64_cookie_checks


def fixture(slots):
    # A syscall prevents the helper from being optimized into the victim.
    source = ('clobber x:\n    unsafe:\n'
              '        return syscall(9999,x,0,0,0,0,0)\n'
              'victim x:\n')
    for i in range(slots):
        source += f'    v{i}: x + {i + 1}\n'
    source += '    ignored: clobber(x)\n'
    source += '    return x + 41'
    for i in range(slots):
        source += f' + v{i} - v{i}'
    return source + '\nmain argc argv:\n    print victim(argc)\n    return 0\n'


def cookie_offset(body, arch):
    if arch == 'x64':
        matches = x64_cookie_checks(body)
        offsets = {struct.unpack('<i', value)[0] for value in matches}
        assert len(offsets) == 1, ('ambiguous cookie check', offsets)
        offset = -offsets.pop()
    else:
        words = struct.unpack('<' + 'I' * (len(body) // 4), body[:len(body)//4*4])
        offsets = {((word >> 10) & 4095) for i, word in enumerate(words[:-3])
                   if word & 0xffc003ff == 0xd10003a9 and
                   words[i+1:i+3] == (0xf9400120, 0xaa1d03e1) and
                   words[i+3] >> 26 == 0b100101}
        assert len(offsets) == 1, ('ambiguous cookie check', offsets)
        offset = offsets.pop()
    assert 0 < offset < 4096 and offset % 8 == 0
    return offset


def shim(directory, arch, offset, flip):
    if arch == 'x64':
        # Flip exactly the selected bit, including bits 8..63. An imm8 XOR
        # would sign extend bit 7 and would not be a one-bit control.
        return (bytes.fromhex('f30f1efa49ba') + struct.pack('<Q', flip) +
                bytes.fromhex('4c3195') + struct.pack('<i', -offset) + bytes.fromhex('31c0c3'))
    source = directory/'clobber.S'
    source.write_text(f'.text\n.global clobber\nclobber:\n bti c\n'
                      f' sub x9,x29,#{offset}\n ldr x10,[x9]\n'
                      f' mov x11,#{flip}\n eor x10,x10,x11\n'
                      ' str x10,[x9]\n mov x0,#0\n ret\n')
    obj, raw = directory/'clobber.o', directory/'clobber.bin'
    subprocess.run(['aarch64-linux-gnu-gcc','-c',source,'-o',obj],check=True,timeout=30)
    subprocess.run(['aarch64-linux-gnu-objcopy','-O','binary','-j','.text',obj,raw],check=True,timeout=30)
    return raw.read_bytes()


def execute(prefix, image):
    result = subprocess.run([*prefix,image],capture_output=True,timeout=10)
    return dict(exit=result.returncode, stdout=result.stdout.decode(errors='replace'),
                stderr=result.stderr.decode(errors='replace'),
                stdout_sha256=hashlib.sha256(result.stdout).hexdigest())


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',required=True,type=Path)
    parser.add_argument('--lane',choices=['both',*LANES],default='both')
    args=parser.parse_args()
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    rows=[]
    with tempfile.TemporaryDirectory(prefix='sovren-live-canary-') as td:
        directory=Path(td)
        for arch in LANES if args.lane=='both' else [args.lane]:
            binary,core,prefix=LANES[arch]
            compile_image=observer(directory,arch,['clobber','victim','main'])
            for slots in (1,8,64):
                source,original=directory/'victim.sov',directory/'original'
                source.write_text(fixture(slots))
                symbols=compile_image(source,original,['--unsafe'])
                info=floor(original)
                data=original.read_bytes()
                base=file_at(info,info['entry'])
                victim=data[base+symbols['victim']:base+symbols['main']]
                offset=cookie_offset(victim,arch)
                control=execute(prefix,original)
                assert (control['exit'],control['stdout'])==(0,'42\n'),control
                outcomes=[]
                for flip in (0, *(1 << bit for bit in range(64))):
                    patch=shim(directory,arch,offset,flip)
                    start=base+symbols['clobber']
                    assert 0 < symbols['clobber'] and start+len(patch)<=base+symbols['victim']
                    clone=bytearray(data);clone[start:start+len(patch)]=patch
                    assert clone[base+symbols['victim']:] == data[base+symbols['victim']:]
                    image=directory/'corrupt'
                    image.write_bytes(clone);image.chmod(0o700)
                    outcome=execute(prefix,image)
                    if flip:
                        assert outcome['exit'] in (-signal.SIGILL,-signal.SIGTRAP,132,133),outcome
                        assert not outcome['stdout'],outcome
                    else:
                        assert (outcome['exit'],outcome['stdout'])==(0,'42\n'),outcome
                    outcomes.append(dict(flip=flip,sha256=sha(image),shim_hex=patch.hex(),**outcome))
                rows.append(dict(architecture=arch,slots=slots,cookie_offset=offset,
                    compiler_sha256=sha(ROOT/binary),source_sha256=sha(source),
                    production_image_sha256=sha(original),symbols=symbols,
                    observer_matches_production=True,victim_and_checker_unchanged=True,
                    original_control=control,live_cookie_corruptions=64,outcomes=outcomes))
    receipt('S08-live-frame-corruption',rows,args.output,
        limits=['ARM64 uses user QEMU for software checker execution; this does not qualify physical BTI.',
                'CFI hardware enforcement and the <=3% fib benchmark are separate gates.'])


if __name__=='__main__':main()
