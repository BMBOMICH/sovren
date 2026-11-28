#!/usr/bin/env python3
"""Regenerate loop-prefix byte emitters from kernels_loop.S; --check is read-only.

GNU as + objcopy are developer tools; normal Sovren builds use neither.
No object or binary is retained, and generation is strictly sequential.
"""
from compact_emitters import compact
import argparse
from pathlib import Path
import re
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[2]

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--check',action='store_true')
    a=ap.parse_args()
    asm=ROOT/'tools/fast/kernels_loop.S'
    core=ROOT/'tools/fast/native_core.sov'
    s=core.read_text()
    names=re.findall(r'^\.section \.text\.(\w+),',asm.read_text()+(ROOT/'tools/fast/kernels_stencil.S').read_text(),re.M)
    with tempfile.TemporaryDirectory(prefix='sov-loop-gen-') as td:
        tmp=Path(td); obj=tmp/'loop.o'
        subprocess.run(['timeout','-k','2s','15s','as','--64',asm,ROOT/'tools/fast/kernels_stencil.S','-o',obj],check=True,timeout=3)
        reloc=subprocess.run(['timeout','-k','2s','15s','readelf','-r',obj],capture_output=True,check=True).stdout
        assert b'There are no relocations' in reloc,reloc
        for name in names:
            binary=tmp/'loop.bin'
            subprocess.run(['timeout','-k','2s','15s','objcopy','-O','binary','-j','.text.'+name,obj,binary],check=True,timeout=3)
            data=binary.read_bytes()
            lines=[name+':']
            for i in range(0,len(data),8):
                b=data[i:i+8]
                lines += [f'  poke_i64(code,clen,{int.from_bytes(b,"little")})', f'  clen: clen + {len(b)}']
            lines+=['  return 0','']
            generated=compact('\n'.join(lines))
            pattern=r'^'+name+r':\n.*?^  return 0\n'
            found=re.search(pattern,s,re.M|re.S)
            assert found is not None,name
            if a.check:
                assert found.group()==generated,name+' byte emitter is stale'
            else:
                s=s[:found.start()]+generated+s[found.end():]
    if not a.check: core.write_text(s)
    print(f'{len(names)}/{len(names)} instruction emitters '+('verified' if a.check else 'regenerated'))

if __name__=='__main__': main()
