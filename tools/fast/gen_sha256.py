#!/usr/bin/env python3
"""Generate/verify the standalone portable SHA-256 compression blob."""
from compact_emitters import compact
import argparse
from pathlib import Path
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[2]
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--check',action='store_true');a=ap.parse_args()
    lines=['# BEGIN generated portable SHA-256','  sw_sha_addr: clen']
    with tempfile.TemporaryDirectory(prefix='sov-sha-gen-') as td:
        tmp=Path(td);obj=tmp/'sha.o';out=tmp/'sha.bin'
        source=tmp/'sha.S'
        source.write_text((ROOT/'tools/fast/kernels_sha256_avx2.S').read_text()+(ROOT/'tools/fast/kernels_sha256.S').read_text())
        subprocess.run(['as','--64',source,'-o',obj],check=True,timeout=3)
        reloc=subprocess.run(['readelf','-r',obj],capture_output=True,text=True,check=True,timeout=3).stdout
        assert 'There are no relocations' in reloc,reloc
        subprocess.run(['objcopy','-O','binary','-j','.text.k_sha256_sw',obj,out],check=True,timeout=3)
        data=out.read_bytes();assert data
        for i in range(0,len(data),8):
            chunk=data[i:i+8]
            lines.extend([f'  poke_i64(code,clen,{int.from_bytes(chunk,"little")})',f'  clen: clen + {len(chunk)}'])
    lines.append('# END generated portable SHA-256')
    generated=compact('\n'.join(lines))
    p=ROOT/'tools/fast/native_core.sov';s=p.read_text()
    start=s.index('# BEGIN generated portable SHA-256');end=s.index('# END generated portable SHA-256')+len('# END generated portable SHA-256')
    if a.check:assert s[start:end]==generated,'portable SHA-256 emitter is stale'
    else:p.write_text(s[:start]+generated+s[end:])
    print('portable SHA-256 instruction emitter '+('verified' if a.check else 'regenerated'))
if __name__=='__main__':main()
