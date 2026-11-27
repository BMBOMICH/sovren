#!/usr/bin/env python3
"""Uniform-byte FNV prefix: independent arithmetic proof and guarded compiler lanes.

For fixed byte b, f(x)=P*(x xor b) is triangular modulo 256: an
automorphism of an eight-level binary tree. Its order divides 256.
For x congruent to y mod 256, f(x)-f(y)=P*(x-y) modulo 2**64.
Consequently f**256(x)=P**256*x+C for one low-byte class; that class
is unchanged by the block. Binary affine composition is therefore exact.
The runtime validates every byte, and otherwise retains the scalar loop.
"""
import argparse,hashlib,json,resource,subprocess,tempfile
from pathlib import Path
from fixture_source import unsafe_tasks
ROOT=Path(__file__).resolve().parents[2]
def run(cmd):return subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=ROOT,capture_output=True,timeout=18)
C=r'''
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
extern uint64_t prefix(const unsigned char*,int64_t*,int64_t,uint64_t);
#define P UINT64_C(1099511628211)
static uint64_t scalar(const unsigned char*p,int64_t a,int64_t n,uint64_t h){
 for(;a<n;a++)h=(h^p[a])*P;return h;
}
static uint64_t rng=UINT64_C(0xda1d129752e8a597);
static uint64_t random64(void){rng^=rng<<13;rng^=rng>>7;rng^=rng<<17;return rng;}
static void check(unsigned char*p,int64_t start,int64_t n,uint64_t h,int selected){
 int64_t i=start;uint64_t got=prefix(p,&i,n,h);
 if(i<start||i>n||(selected&&i!=start+(n-start)/256*256)||
    (!selected&&i!=start)||scalar(p,i,n,got)!=scalar(p,start,n,h)){
  fprintf(stderr,"bad start=%ld n=%ld i=%ld h=%lx got=%lx\n",start,n,i,h,got);exit(1);
 }
}
int main(void){
 unsigned char*p=mmap(0,12288,PROT_NONE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
 if(p==MAP_FAILED||mprotect(p+4096,4096,PROT_READ|PROT_WRITE))return 2;
 unsigned char*q=p+4096;
 /* All byte/low-state pairs, independent full-state bits and odd tails. */
 for(int b=0;b<256;b++){
  memset(q,b,4096);
  for(int lo=0;lo<256;lo++)for(int high=0;high<3;high++){
   uint64_t h=(random64()&~UINT64_C(255))|lo;
   int64_t start=(b+lo)%17,n=start+256*((lo%7)+1)+(b%251);
   check(q,start,n,h,1);
  }
 }
 /* Every end alignment, including guard-page ends and empty unreadable input. */
 for(int n=0;n<=1025;n++){
  memset(q,0xa3,4096);check(q+4096-n,0,n,random64(),1);
  if(n>=256){q[4095]^=1;check(q+4096-n,0,n,random64(),0);}
 }
 int64_t i=0;if(prefix(p,&i,0,123)!=123||i)return 3;
 i=-1;if(prefix(p,&i,1024,123)!=123||i!=-1)return 4;
 i=10;if(prefix(p,&i,9,123)!=123||i!=10)return 5;
 for(int r=0;r<1000;r++){
  for(int j=0;j<4096;j++)q[j]=random64();
  check(q,7,4096,random64(),0);
 }
 munmap(p,12288);puts("all low-state/full-state, guard and arbitrary-input checks");return 0;
}
'''
LOOP='''hash p n start h:
    i: start
    as long as i < n
        h: wrap_mul(bxor(h,peek_byte(p,i)),1099511628211)
        i: i + 1
    return h
'''
def signed(x):return (x+(1<<63))%(1<<64)-(1<<63)
def oracle(data,start,n,h,prime=1099511628211):
    for b in data[start:n]:h=((h^b)*prime)%(1<<64)
    return signed(h)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--output');a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    cc=ROOT/a.compiler;core=(ROOT/'tools/fast/native_core.sov').read_text();asm=(ROOT/'tools/fast/kernels_loop.S').read_text();rows=[]
    with tempfile.TemporaryDirectory(prefix='sov-fnv-uniform-') as td:
        t=Path(td)
        section=asm.split('.section .text.lir_x_vec_code14,"ax",@progbits\n',1)[1].split('\n.section ',1)[0]
        wrapper='.intel_syntax noprefix\n.text\n.global prefix\nprefix:\n push rbx\n push r12\n mov r12,rsi\n mov r10,[rsi]\n mov r11,rdx\n mov rax,rcx\n'+section+'\n mov [r12],r10\n pop r12\n pop rbx\n ret\n.section .note.GNU-stack,"",@progbits\n'
        ss=t/'prefix.S';cs=t/'oracle.c';out=t/'oracle';ss.write_text(unsafe_tasks(wrapper));cs.write_text(C)
        p=run(['gcc','-O2',cs,ss,'-o',out]);assert p.returncode==0,p.stderr
        p=run([out]);assert p.returncode==0,(p.returncode,p.stdout,p.stderr)
        print(p.stdout.decode().strip(),flush=True)
        lanes={'native':cc}
        for lane,source in [('off',core.replace('    if lvx_rop is 24\n      if lir_x_uconst(lvx_b) is 1099511628211','    if lvx_rop is 0\n      if lir_x_uconst(lvx_b) is 1099511628211',1)),('ssa',core.replace('SSA_CHECK: 0','SSA_CHECK: 1',1)),('dump',core.replace('CFG_DUMP: 0','CFG_DUMP: 1',1))]:
            src=t/(lane+'.sov');src.write_text(unsafe_tasks(source));out=t/lane;p=run([cc,src,'-o',out,'--unsafe','--allow-fs']);assert p.returncode==0,(lane,p.returncode,p.stderr);lanes[lane]=out
        def case(name,source,want,selected=True,trap=False):
            src=t/(name+'.sov');src.write_text(unsafe_tasks(source));images={}
            for lane,builder in lanes.items():
                out=t/(name+'-'+lane);p=run([builder,src,'-o',out]);assert p.returncode==0,(name,lane,'compile',p.returncode,p.stderr)
                images[lane]=out.read_bytes();p=run([out]);assert p.stdout==want.encode(),(name,lane,p.returncode,p.stdout[:200],p.stderr)
                assert p.returncode in (-4,-8,132,136) if trap else p.returncode==0,(name,lane,p.returncode)
            assert images['native']==images['ssa']==images['dump'],(name,'diagnostic drift')
            assert (images['native']!=images['off'])==selected,(name,'selection',selected)
            rows.append(dict(name=name,source_sha256=hashlib.sha256(source.encode()).hexdigest(),selected=selected,trap=trap,passed=True));print('ok',name,flush=True)
        base='''main argc argv:
    p: _sov_alloc(4096)
    i: 0
    as long as i < 4096
        poke_byte(p,i,163)
        i: i + 1
    i: 0
    as long as i <= 1025
        print hash(p,i,argc - 1,0 - 3750763034362895579)
        i: i + 1
'''
        want=''.join(str(oracle(bytes([163])*4096,0,n,14695981039346656037))+'\n' for n in range(1026))
        case('runtime-all-tails',LOOP+base,want)
        case('nonzero-start',LOOP+base.replace('argc - 1','argc + 6'),''.join(str(oracle(bytes([163])*4096,7,n,14695981039346656037))+'\n' for n in range(1026)))
        guard='''main argc argv:
    p: syscall(9,0,12288,3,34,0 - 1,0)
    unused: syscall(10,p + 8192,4096,0,0,0,0)
    i: 0
    as long as i < 4096
        poke_byte(p + 4096,i,163)
        i: i + 1
    print hash(p + 8192 - 1025,1025,argc - 1,77)
    print hash(p + 8192,0,argc - 1,77)
    unused: syscall(11,p,12288,0,0,0,0)
'''
        case('guard-exact-end-zero-unreadable',LOOP+guard,f'{oracle(bytes([163])*1025,0,1025,77)}\n77\n')
        mixed=base.replace('poke_byte(p,i,163)','poke_byte(p,i,band(i,255))')
        case('arbitrary-input-scalar-fallback',LOOP+mixed,''.join(str(oracle(bytes(range(256))*16,0,n,14695981039346656037))+'\n' for n in range(1026)))
        one=base[:base.index('    i: 0\n    as long as i <= 1025')]+'''    print hash(p,argc + 1024,0,77)
'''
        case('mismatched-last-byte-fallback',LOOP+one.replace('    print hash','    poke_byte(p,1024,1)\n    print hash'),f'{oracle(bytes([163])*1024+bytes([1]),0,1025,77)}\n')
        case('negative-bound-no-read',LOOP+one.replace('argc + 1024','0 - argc'),'77\n')
        case('negative-start-retains-scalar',LOOP+one.replace('p,argc + 1024,0','p + 1,argc + 1024,0 - 1'),f'{oracle(bytes([163])*1026,0,1026,77)}\n')
        case('different-prime-rejected', (LOOP+one).replace('1099511628211','16777619'),f'{oracle(bytes([163])*1025,0,1025,77,16777619)}\n',False)
        checked=(LOOP+one).replace('wrap_mul(bxor(h,peek_byte(p,i)),1099511628211)','bxor(h,peek_byte(p,i)) * 1099511628211')
        case('checked-multiply-retains-trap',checked,'',False,True)
        case('extra-trap-rejected',(LOOP+one).replace('        i: i + 1\n    return','        unused: 9223372036854775807 + i\n        i: i + 1\n    return'),'',False,True)
        case('store-rejected',(LOOP+one).replace('        i: i + 1\n    return','        poke_byte(p,4095,7)\n        i: i + 1\n    return'),f'{oracle(bytes([163])*1025,0,1025,77)}\n',False)
    report=dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),kernel_source_sha256=hashlib.sha256(asm.encode()).hexdigest(),independent_oracle=True,low_byte_pairs=65536,full_states_per_pair=3,lanes=4,cases=rows,passed=True)
    if a.output:(ROOT/a.output).write_text(json.dumps(report,indent=2)+'\n')
    print(len(rows),'FNV prefix cases x four lanes')
if __name__=='__main__':main()
