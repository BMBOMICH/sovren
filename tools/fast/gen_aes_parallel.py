#!/usr/bin/env python3
"""Keep the guarded AES parallel prefix reproducible from native assembly."""
import argparse,subprocess,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent
BEGIN='  # BEGIN generated parallel AES\n'
END='  # END generated parallel AES\n'
def blob():
    with tempfile.TemporaryDirectory(prefix='sov-aes-gen-') as td:
        obj=Path(td)/'aes.o'
        subprocess.run(['timeout','-k','2s','15s','as','--64','-o',str(obj),str(ROOT/'kernels_aes_parallel.S')],check=True)
        rel=subprocess.check_output(['timeout','-k','2s','15s','readelf','-Wr',str(obj)])
        assert b'There are no relocations' in rel,rel
        out=Path(td)/'aes.text'
        subprocess.check_output(['timeout','-k','2s','15s','objcopy','-O','binary','--only-section=.text',str(obj),str(out)])
        return out.read_bytes()
def emit(data):
    out=[]
    for i in range(0,len(data),8):
        b=data[i:i+8]
        if len(b)==8:out += [f'  poke_i64(code,clen,{int.from_bytes(b,"little")})','  clen: clen + 8']
        else:
            for v in b:out += [f'  poke_byte(code,clen,{v})','  clen: clen + 1']
    return '\n'.join(out)+'\n'
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--write',action='store_true');a=ap.parse_args()
    p=ROOT/'native_core.sov';s=p.read_text();generated=BEGIN+emit(blob())+END
    if BEGIN in s:
        lo=s.index(BEGIN);hi=s.index(END,lo)+len(END)
    else:
        assert a.write,'missing parallel AES prefix'
        lo=hi=s.index('  hw_aes_enc_addr: clen\n')+len('  hw_aes_enc_addr: clen\n')
    if a.write:p.write_text(s[:lo]+generated+s[hi:])
    else:assert s[lo:hi]==generated,'stale parallel AES prefix'
    print('parallel AES prefix matches relocation-free assembly')
if __name__=='__main__':main()
