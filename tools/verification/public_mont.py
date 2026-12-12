#!/usr/bin/env python3
"""Independent pow oracle for bounded public Montgomery arithmetic and Sovren ABI."""
import argparse,ctypes,hashlib,json,random,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tools/fast'))
from build_public_mont import generated

def run(cmd):
 p=subprocess.run(list(map(str,cmd)),cwd=ROOT,capture_output=True,timeout=120)
 assert p.returncode==0,(cmd,p.returncode,p.stderr[-2000:]);return p.stdout

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--output',required=True,type=Path);a=ap.parse_args();rows=[];rng=random.Random(0x4D3230)
 assert (ROOT/'library/collections/public_mont.sov').read_text()==generated()
 with tempfile.TemporaryDirectory(prefix='sov-mont-oracle-',dir='/tmp') as td:
  t=Path(td);wrapper=t/'wrapper.c';wrapper.write_text('#include "'+str(ROOT/'library/collections/public_mont.c')+'"\nlong test_entry(const uintptr_t*p){return mln_entry(p);}\n');lib=t/'oracle.so';run(['gcc','-O3','-shared','-fPIC','-fsanitize=undefined',wrapper,'-o',lib]);fn=ctypes.CDLL(str(lib)).test_entry;fn.argtypes=[ctypes.POINTER(ctypes.c_uint64)];fn.restype=ctypes.c_long
  for z in [1,2,3,4,8,16,32,64,128,256]:
   for i in range(25):
    bits=z*32-(0 if i%2 else 9);mod=rng.getrandbits(bits)|1|(1<<(bits-1));x=rng.randrange(mod);exp=[0,1,17,65537,0xffffffff][i%5];eb=exp.to_bytes(4,'big');arrays=[(ctypes.c_uint64*(z+4))() for _ in range(8)];n,r2,xx,xr,rr,one,scratch,res=arrays
    for j in range(z):n[j]=(mod>>(j*32))&0xffffffff;xx[j]=(x>>(j*32))&0xffffffff
    r2[0]=one[0]=1;ex=(ctypes.c_ubyte*len(eb)).from_buffer_copy(eb);ctx=(ctypes.c_uint64*11)(*[ctypes.addressof(q) for q in arrays],z,ctypes.addressof(ex),len(eb));status=fn(ctx);actual=sum(int(res[j])<<(32*j) for j in range(z));want=pow(x,exp,mod);assert status==1 and actual==want,(z,i,status,actual,want)
    rows.append(dict(limbs=z,modulus_bits=mod.bit_length(),exponent=exp,oracle=want,passed=True))
  hx="""hx s:
    unsafe:
        n: str_len(s) / 2
        p: _sov_heap_alloc(n)
        i: 0
        as long as i < n
            a: peek_byte(s,i * 2)
            b: peek_byte(s,i * 2 + 1)
            if a >= 97
                a: a - 87
            if not
                a: a - 48
            if b >= 97
                b: b - 87
            if not
                b: b - 48
            poke_byte(p,i,a * 16 + b)
            i: i + 1
        return p
"""
  source='use tls\n'+hx+'main:\n    unsafe:\n';expected=[]
  for bits in (32,61,256,1024,2048,4096,8192):
   mod=rng.getrandbits(bits)|1|(1<<(bits-1));x=rng.randrange(mod);e=65537;nb=(bits+7)//8;mb=mod.to_bytes(nb,'big');xb=x.to_bytes(nb,'big');eb=e.to_bytes(3,'big');want=pow(x,e,mod).to_bytes(nb,'big')
   source+=f'        m: hx("{mb.hex()}")\n        x: hx("{xb.hex()}")\n        e: hx("{eb.hex()}")\n        want: hx("{want.hex()}")\n        out: _sov_heap_alloc({nb})\n        bi_mont_pow(x,{nb},out,m,{nb},e,3)\n        print ct_eq(out,want,{nb})\n';expected.append('1')
  src=t/'integration.sov';image=t/'integration';src.write_text(source);run([ROOT/'compilers/linux/compiler',src,'-o',image]);out=run([image]);assert out.decode().splitlines()==expected
  run(['strace','-o',t/'trace','-e','trace=mmap,mprotect,munmap',image]);text=(t/'trace').read_text();assert 'PROT_WRITE|PROT_EXEC' not in text and 'PROT_EXEC|PROT_WRITE' not in text
  original=(ROOT/'library/collections/bigint.sov').read_text();fb=t/'fallback-main.sov';scalar=source.replace('bi_mont_pow(', 'scalar_mont_pow(')+original[original.index('bi_mont_pow m '):original.index('bi_from_bytes p n:')].replace('bi_mont_pow m ','scalar_mont_pow m ',1).replace('native: mln_open()','native: 0',1)
  fb.write_text(scalar);fbi=t/'fallback';run([ROOT/'compilers/linux/compiler',fb,'-o',fbi]);assert run([fbi]).decode().splitlines()==expected
  a.output.write_text(json.dumps(dict(item='M20-public-RSA',seed=0x4D3230,public_values_only=True,ct_claim=False,rows=rows,sovren_integration_bits=[32,61,256,1024,2048,4096,8192],independent_oracle='Python pow',undefined_behavior_sanitizer=True,fallback_correct=True,wx_absent=True,passed=True),indent=2)+'\n')
 print(len(rows),'independent modular exponentiation cases and native/scalar Sovren integrations passed')
if __name__=='__main__':main()
