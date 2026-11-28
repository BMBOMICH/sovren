#!/usr/bin/env python3
"""Regenerate explicit-FMA byte emitters; --check verifies without writing.

GNU as is a developer check, never a dependency of a normal Sovren build.
"""
from compact_emitters import compact
import argparse
from pathlib import Path
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[2]
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--check',action='store_true');a=ap.parse_args()
    core=ROOT/'tools/fast/native_core.sov';s=core.read_text()
    lines=['# BEGIN generated FMA instructions']
    with tempfile.TemporaryDirectory(prefix='sov-fma-gen-') as td:
        tmp=Path(td);obj=tmp/'fma.o'
        subprocess.run(['as','--64',ROOT/'tools/fast/kernels_fma.S','-o',obj],check=True,timeout=3)
        for name,field in [('emit_fma_kernel','fma_addr'),('emit_fma_cap_kernel','fma_cap_addr')]:
            blob=tmp/'fma.bin'
            subprocess.run(['objcopy','-O','binary','-j','.text.'+name,obj,blob],check=True,timeout=3)
            data=blob.read_bytes();assert data
            lines.extend([name+':','  '+field+': clen'])
            for i in range(0,len(data),8):
                chunk=data[i:i+8]
                lines.extend([f'  poke_i64(code,clen,{int.from_bytes(chunk,"little")})',f'  clen: clen + {len(chunk)}'])
            lines.append('  return 0')
    lines.append('# END generated FMA instructions')
    generated=compact('\n'.join(lines))
    lo=s.index('# BEGIN generated FMA instructions');hi=s.index('# END generated FMA instructions')+len('# END generated FMA instructions')
    if a.check:assert s[lo:hi]==generated,'FMA instruction emitter is stale'
    else:core.write_text(s[:lo]+generated+s[hi:])
    print('2/2 FMA instruction emitters '+('verified' if a.check else 'regenerated'))
if __name__=='__main__':main()
