#!/usr/bin/env python3
"""Build bounded variable-time public RSA kernels; require relocation-free text."""
import hashlib,subprocess,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def run(args):
 p=subprocess.run(list(map(str,args)),capture_output=True,timeout=30)
 if p.returncode:raise RuntimeError((args,p.returncode,p.stderr.decode()))
 return p.stdout

def build(arm=False):
 with tempfile.TemporaryDirectory(prefix='sov-public-mont-',dir='/tmp') as td:
  t=Path(td);prefix='aarch64-linux-gnu-' if arm else '';o=t/'kernel.o';elf=t/'kernel';raw=t/'kernel.bin';ld=t/'layout.ld'
  ld.write_text('ENTRY(mln_entry)\nSECTIONS { . = 0; .text : { KEEP(*(.text.mln_entry)) *(.text*) *(.rodata*) } /DISCARD/ : { *(.eh_frame*) *(.note*) *(.comment*) } }\n')
  flags=['-march=armv8-a','-mbranch-protection=standard'] if arm else ['-march=x86-64','-fcf-protection=branch']
  run([prefix+'gcc','-O3','-ffreestanding','-fno-builtin','-fno-stack-protector','-fno-asynchronous-unwind-tables','-fno-unwind-tables','-fPIC','-fvisibility=hidden','-ffunction-sections','-fdata-sections',*flags,'-c',ROOT/'library/collections/public_mont.c','-o',o])
  run([prefix+'ld','--gc-sections','-T',ld,'-Bsymbolic','--no-undefined','-o',elf,o])
  assert b'There are no relocations' in run([prefix+'readelf','-r',elf])
  run([prefix+'objcopy','-O','binary','--only-section=.text',elf,raw]);b=raw.read_bytes();assert 0<len(b)<=8192
  return b

def generated():
 s="""# Generated from public_mont.c by tools/fast/build_public_mont.py.
# Variable-time PUBLIC RSA values only. Each call owns a fresh RW then RX
# mapping and releases it. No persistent profile, result or mutable cache.
use crypto/native
mln_open:
    unsafe:
        code: cn_map(8192)
        if code is 0
            return 0
        if arch_arm64() is 1
            mln_arm(code)
        if not
            mln_x64(code)
        if cn_seal(code,8192) is 0
            cn_unmap(code,8192)
            return 0
        return code
"""
 for arm in (False,True):
  b=build(arm);name='arm' if arm else 'x64';s+=f'# {name}: {len(b)} bytes, SHA-256 {hashlib.sha256(b).hexdigest()}\nmln_{name} code:\n    unsafe:\n'
  b+=bytes((-len(b))%8)
  s+=''.join(f'        poke_i64(code,{i},{int.from_bytes(b[i:i+8],"little")})\n' for i in range(0,len(b),8));s+='        return 0\n'
 return s
if __name__=='__main__':
 import argparse
 p=argparse.ArgumentParser();p.add_argument('--write',action='store_true');a=p.parse_args();s=generated();out=ROOT/'library/collections/public_mont.sov'
 if a.write:out.write_text(s)
 else:assert out.read_text()==s,'stale public Montgomery instruction data'
 print('public Montgomery: both relocation-free instruction images match')
