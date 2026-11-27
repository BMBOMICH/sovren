#!/usr/bin/env python3
"""Parallel AES: original scalar ABI, guard pages and OpenSSL bulk oracles."""
import argparse,hashlib,json,re,resource,subprocess,tempfile
from pathlib import Path
from compact_emitters import instruction_bytes
ROOT=Path(__file__).resolve().parents[2]
def run(cmd,**kw):
    p=subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=ROOT,capture_output=True,timeout=18,**kw)
    assert p.returncode==0,(cmd,p.returncode,p.stdout[-200:],p.stderr[-500:])
    return p
HARNESS=r"""
#define _GNU_SOURCE
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
extern uintptr_t aes_parallel(void*,void*,void*,long);
extern uintptr_t aes_reference(void*,void*,void*,long);
static unsigned state=123;
static unsigned rnd(void){state^=state<<13;state^=state>>17;return state^=state<<5;}
#define CHECK(x) do{if(!(x)){fprintf(stderr,"line %d nr=%d n=%d shift=%d\n",__LINE__,nr,n,shift);return 1;}}while(0)
int main(void){
  int nr=0,n=0,shift=0,cases=0;
  unsigned char *a=mmap(0,24576,3,0x22,-1,0),*b=mmap(0,24576,3,0x22,-1,0);
  CHECK(a!=(void*)-1&&b!=(void*)-1);
  CHECK(!mprotect(a,4096,0)&&!mprotect(a+20480,4096,0));
  CHECK(!mprotect(b,4096,0)&&!mprotect(b+20480,4096,0));
  unsigned char cx[320],cy[320];
  for(nr=10;nr<=14;nr+=2)for(n=0;n<=129;n++)for(shift=0;shift<17;shift++){
    for(int i=0;i<16384;i++)a[4096+i]=rnd();
    memcpy(b+4096,a+4096,16384);
    for(int i=0;i<320;i++)cx[i]=rnd();
    memcpy(cy,cx,320);cx[shift]=cy[shift]=nr;
    unsigned char *src=a+20480-16*n,*dst=a+4096+shift;
    unsigned char *refsrc=b+(src-a),*refdst=b+(dst-a);
    uintptr_t x=aes_parallel(cx+shift,src,dst,n),y=aes_reference(cy+shift,refsrc,refdst,n);
    CHECK(!memcmp(a+4096,b+4096,16384)&&!memcmp(cx,cy,320));
    CHECK(n==0?x==y:x-(uintptr_t)(cx+shift)==y-(uintptr_t)(cy+shift));
    src=a+4096+shift;dst=a+20480-16*n;
    refsrc=b+(src-a);refdst=b+(dst-a);
    x=aes_parallel(cx+shift,src,dst,n);y=aes_reference(cy+shift,refsrc,refdst,n);
    CHECK(!memcmp(a+4096,b+4096,16384));
    CHECK(n==0?x==y:x-(uintptr_t)(cx+shift)==y-(uintptr_t)(cy+shift));
    cases+=2;
  }
  for(nr=10;nr<=14;nr+=2)for(n=1;n<=65;n++)for(shift=-129;shift<=129;shift++){
    for(int i=0;i<4096;i++)a[4096+i]=rnd();
    memcpy(b+4096,a+4096,4096);
    for(int i=0;i<320;i++)cx[i]=rnd();
    memcpy(cy,cx,320);cx[0]=cy[0]=nr;
    aes_parallel(cx,a+4608,a+4608+shift,n);
    aes_reference(cy,b+4608,b+4608+shift,n);
    CHECK(!memcmp(a+4096,b+4096,4096));
    cases++;
  }
  /* A destination touching the context must preserve per-block key reloads. */
  for(nr=10;nr<=14;nr+=2)for(n=8;n<=24;n++)for(shift=-256;shift<=256;shift++){
    for(int i=0;i<4096;i++)a[4096+i]=rnd();
    a[5120]=nr;memcpy(b+4096,a+4096,4096);
    aes_parallel(a+5120,a+6144,a+5120+shift,n);
    aes_reference(b+5120,b+6144,b+5120+shift,n);
    CHECK(!memcmp(a+4096,b+4096,4096));
    cases++;
  }
  munmap(a,24576);munmap(b,24576);
  printf("%d scalar ABI/alignment/tail/guard/overlap cases\n",cases);
  return 0;
}
"""
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--output');a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    cc=ROOT/a.compiler;core=(ROOT/'tools/fast/native_core.sov').read_text()
    scalar=core.split('  # END generated parallel AES\n',1)[1].split('  hw_aes_dec_addr: clen\n',1)[0]
    data=instruction_bytes(scalar)
    assert len(data)>100
    asm=(ROOT/'tools/fast/kernels_aes_parallel.S').read_text();rows=[]
    with tempfile.TemporaryDirectory(prefix='sov-aes-parallel-') as td:
        t=Path(td);old=t/'scalar.bin';old.write_bytes(data);src=t/'bulk.S'
        src.write_text(asm.replace('aes_scalar:\n','aes_scalar:\n.incbin "'+str(old)+'"\n')+'\n.text\n.global aes_reference\naes_reference:\n.incbin "'+str(old)+'"\n')
        c=t/'check.c';c.write_text(HARNESS);out=t/'check';run(['gcc','-O2','-no-pie',c,src,'-o',out])
        check=run([out]).stdout.decode().strip();print(check,flush=True)
        rows.append(dict(name='scalar-ABI-and-memory',result=check,passed=True))
        for bits in (128,192,256):
            for count in (1,5,6,7,8,9,11,12,13,15,16,17,31,32,33,129,257):
                key=bytes(range(bits//8));plain=bytes((i*17+i//16)%256 for i in range(count*16))
                source=f"""use crypto/aes
main:
    unsafe:
        key: _sov_alloc(32)
        rk: _sov_alloc(240)
        data: _sov_alloc({len(plain)+16})
        out: _sov_alloc({len(plain)+16})
        i: 0
        as long as i < {bits//8}
            poke_byte(key,i,i)
            i: i + 1
        i: 0
        as long as i < {len(plain)}
            poke_byte(data,i,(i * 17 + i / 16) % 256)
            i: i + 1
        nr: ae_expand_k(key,{bits//8},rk)
        ae_ecb_enc(rk,nr,data,out,{count})
        syscall(1,1,out,{len(plain)},0,0,0)
"""
                sov=t/'check.sov';sov.write_text(source);exe=t/'sov';run([cc,sov,'-o',exe])
                got=run([exe]).stdout
                expected=run(['openssl','enc','-aes-'+str(bits)+'-ecb','-K',key.hex(),'-nopad'],input=plain).stdout
                assert got==expected,(bits,count)
                rows.append(dict(name=f'OpenSSL-{bits}-{count}-blocks',sha256=hashlib.sha256(got).hexdigest(),passed=True))
    result=dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),assembly_sha256=hashlib.sha256(asm.encode()).hexdigest(),cases=rows,passed=True)
    if a.output:(ROOT/a.output).write_text(json.dumps(result,indent=2)+'\n')
    print(len(rows)-1,'complete bulk outputs match OpenSSL',flush=True)
if __name__=='__main__':main()
