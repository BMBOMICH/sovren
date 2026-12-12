#!/usr/bin/env python3
"""Assemble relocation-free math kernels and check/update their native bytes."""
from compact_emitters import compact
from pathlib import Path
import argparse,re,subprocess,tempfile
ROOT=Path(__file__).resolve().parents[2]
def run(cmd):return subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],capture_output=True,check=True).stdout

def main():
    p=argparse.ArgumentParser();p.add_argument('--write',action='store_true');a=p.parse_args()
    with tempfile.TemporaryDirectory(prefix='sov-math-gen-') as td:
        obj=Path(td)/'math.o'
        run(['as','--64','-o',obj,ROOT/'tools/fast/math_kernels.S',ROOT/'tools/fast/kernels_gemm.S'])
        rel=run(['readelf','-r',obj]);assert b'There are no relocations' in rel,rel
        blob_path=Path(td)/'math.text'
        blob=run(['objcopy','-O','binary','--only-section=.text',obj,blob_path])
        blob=Path(blob_path).read_bytes()
        syms={}
        for line in run(['nm','-S','--defined-only',obj]).decode().splitlines():
            fields=line.split()
            if len(fields)==4:syms[fields[3]]=(int(fields[0],16),int(fields[1],16))
    blocks=[]
    for symbol,fn,field in [('k_exp_fma','emit_exp_fma_kernel','exp_fma_addr'),('k_sin_fma','emit_sin_fma_kernel','sin_fma_addr'),('k_gemm_i64','emit_gemm_i64_kernel','gemm_i64_addr'),('k_gemm_f64','emit_gemm_f64_kernel','gemm_f64_addr')]:
        off,size=syms[symbol];data=blob[off:off+size]
        block=[fn+':','  '+field+': clen']
        for i in range(0,len(data),8):
            chunk=data[i:i+8];n=len(chunk)
            if n==8:block.extend([f'  poke_i64(code,clen,{int.from_bytes(chunk,"little")})','  clen: clen + 8'])
            else:
                for byte in chunk:block.extend([f'  poke_byte(code,clen,{byte})','  clen: clen + 1'])
        blocks.append('\n'.join(block+['  return 0','']))
    generated=compact('# BEGIN generated math kernels\n'+''.join(blocks)+'# END generated math kernels\n')
    core=ROOT/'tools/fast/native_core.sov';source=core.read_text()
    begin=source.index('# BEGIN generated math kernels\n');end=source.index('# END generated math kernels\n',begin)+len('# END generated math kernels\n')
    if a.write:core.write_text(source[:begin]+generated+source[end:])
    else:assert source[begin:end]==generated,'stale math kernel bytes'
    print('math kernels verified;',len(blob),'relocation-free bytes')
if __name__=='__main__':main()
