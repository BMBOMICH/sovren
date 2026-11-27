#!/usr/bin/env python3
"""Effectful frameless paths: four compiler lanes and independent mark oracle."""
import argparse,hashlib,json,random,resource,subprocess,tempfile
from pathlib import Path
from fixture_source import unsafe_tasks
ROOT=Path(__file__).resolve().parents[2]
def run(cmd):
    return subprocess.run(['timeout','-k','2s','15s','bash','-c','"$@"; s=$?; exit "$s"','sov-entry-path',*map(str,cmd)],cwd=ROOT,capture_output=True,timeout=18)
MARK_C=r"""#include <stdint.h>
#include <stdio.h>
#include <string.h>
long rt_base,rt_off,rt_mtop;long *rt_marks;
extern void entry_keep(long,long*);
static uint64_t seed=71617;static uint64_t rnd(void){seed^=seed<<13;seed^=seed>>7;return seed^=seed<<17;}
int main(void){
 long a[64],b[64],out[3];int count=0;
 for(int trial=0;trial<12000;trial++){
  rt_base=(long)(rnd()%1000000);rt_off=(long)(rnd()%1000000);
  rt_mtop=(long)(rnd()%64);rt_marks=a;
  for(int i=0;i<64;i++)a[i]=b[i]=(rnd()%5==0)?-1:(long)(rnd()%2000000);
  long v=(long)(rnd()%3000000)-100000;
  if(v>=rt_base&&v<rt_base+rt_off)
   for(long i=rt_mtop-1;i>=0;i--)if(b[i]>=0&&b[i]<=v-rt_base){if(rt_off>b[i])b[i]=rt_off;break;}
  entry_keep(v,out);
  if(memcmp(a,b,sizeof(a))||out[0]!=v||out[1]!=123456789||out[2]!=987654321)return 4;
  count++;
 }
 printf("%d independent mark/publication/register cases\n",count);return 0;
}"""
def mark_check(t):
    asm=(ROOT/'tools/fast/kernels_entry.S').read_text()
    # Retain the final fallthrough in its own section and supply a tiny ABI
    # harness. The native fragment itself never calls or modifies the stack.
    asm=asm.replace('.section .text.entry_keep,"ax",@progbits','.section .text.entry_keep,"ax",@progbits\n.global entry_keep\nentry_keep:\n    mov rax,rdi\n    mov r8,rsi\n    mov rcx,123456789\n    mov rdx,987654321',1)
    asm+='\n    mov [r8],rax\n    mov [r8+8],rcx\n    mov [r8+16],rdx\n    ret\n.section .note.GNU-stack,"",@progbits\n'
    c=t/'marks.c';c.write_text(MARK_C)
    for name,source in [('native',asm),('missing-publication',asm.replace('    mov [r10+rdx],r11','    nop',1)),('clobbered-live-register',asm.replace('    movq rcx,xmm0','    xor ecx,ecx',1))]:
        p=t/(name+'.S');p.write_text(source);out=t/name;r=run(['gcc','-O2','-no-pie',c,p,'-o',out]);assert r.returncode==0,(name,r.stderr)
        r=run([out]);assert (r.returncode==0)==(name=='native'),(name,r.returncode,r.stdout,r.stderr)
    return dict(cases=12000,mutants_rejected=2,passed=True)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--output');a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    cc=ROOT/a.compiler;core=(ROOT/'tools/fast/native_core.sov').read_text();rows=[]
    key='    dummy: lir_x_entry_path(ir_fn_start,ir_body_n,lxo_arb,lxo_tid,lxo_mark)'
    assert core.count(key)==1
    with tempfile.TemporaryDirectory(prefix='sov-entry-path-') as td:
        t=Path(td);marks=mark_check(t);lanes={'native':cc}
        for lane,source in [('disabled',core.replace(key,'    dummy: 0',1)),('ssa',core.replace('SSA_CHECK: 0','SSA_CHECK: 1',1)),('dump',core.replace('CFG_DUMP: 0','CFG_DUMP: 1',1))]:
            p=t/(lane+'.sov');p.write_text(source);out=t/lane;r=run([cc,p,'-o',out,'--unsafe','--allow-fs']);assert r.returncode==0,(lane,r.returncode,r.stderr);lanes[lane]=out
        def case(name,source,want,changed=None,trap=0):
            p=t/(name+'.sov');p.write_text(unsafe_tasks(source));images={};codes={}
            for lane,builder in lanes.items():
                out=t/(name+'-'+lane);r=run([builder,p,'-o',out]);assert r.returncode==0,(name,lane,'compile',r.returncode,r.stderr);images[lane]=out.read_bytes();r=run([out]);codes[lane]=r.returncode
                assert r.stdout==want.encode() and r.returncode==trap,(name,lane,r.returncode,r.stdout,r.stderr)
            assert len(set(codes.values()))==1
            assert images['native']==images['ssa']==images['dump'],(name,'diagnostic byte drift')
            selected=images['native']!=images['disabled']
            if changed is not None:assert selected==changed,(name,'selection',selected,changed)
            rows.append(dict(name=name,source_sha256=hashlib.sha256(source.encode()).hexdigest(),selected=selected,trap=trap,passed=True));print('ok',name,flush=True)
        for op,pred in [('is',lambda x:x==1),('is not',lambda x:x!=1),('<',lambda x:x<1),('<=',lambda x:x<=1),('>',lambda x:x>1),('>=',lambda x:x>=1)]:
            source=f'''g: 0
calc n:
    g: g + 1
    if n {op} 1
        return g + 10
    return g + 20
main argc argv:
    print calc(argc)
    print calc(0 - argc)
    print g
'''
            case('ordered-global-'+op.replace(' ','-'),source,f'{11 if pred(1) else 21}\n{12 if pred(-1) else 22}\n2\n',True)
        six='''g: 0
calc a b c d e f:
    q0: a + b
    q1: c + d
    q2: e + f
    q3: q0 + q1
    q4: q2 + q3
    q5: q4 + 11
    g: q5
    if f is 1
        return q5
    return q5 + 1
main argc argv:
    print calc(argc,2,3,4,5,argc)
    print g
'''
        case('six-register-pressure-original-arguments',six,'27\n27\n',True)
        case('register-capacity-retains-frame',six.replace('    g: q5','    q6: q5 + 1\n    g: q6').replace('return q5','return q6'),'28\n28\n',False)
        for intrinsic,poke,width in [('peek_byte','poke_byte',1),('peek_i32','poke_i32',4),('peek_i64','poke_i64',8),('peek_ptr','poke_i64',8)]:
            source=f'''calc p n:
    x: {intrinsic}(p,0)
    {poke}(p,0,x + 1)
    if n is 1
        {poke}(p,0,x + 2)
        return x
    return x + 9
main argc argv:
    p: _sov_alloc(32)
    {poke}(p,0,27)
    print calc(p,argc)
    print {intrinsic}(p,0)
'''
            case('exact-memory-width-'+str(width)+'-'+intrinsic,source,'27\n29\n',True)
        case('aliased-prior-store-read-after-store','''calc p n:
    x: peek_i64(p,0)
    poke_i64(p,0,x + 1)
    if n is 1
        poke_i64(p,8,peek_i64(p,0))
        return x
    return x + 9
main argc argv:
    p: _sov_alloc(32)
    poke_i64(p,0,27)
    print calc(p,argc)
    print peek_i64(p,0)
    print peek_i64(p,8)
''','27\n28\n28\n',True)
        case('recursive-builder-effects-and-leaf-stores','''g: 0
build p n:
    x: g
    g: g + 16
    q: p + x
    l: 0
    if n > 0
        l: build(p,n - 1)
    poke_i64(q,0,l)
    return q
main argc argv:
    p: _sov_alloc(128)
    q: build(p,argc + 2)
    print g
    print q is p
    print peek_i64(p,0) is p + 16
    print peek_i64(p,48)
''','64\n1\n1\n0\n',True)
        dump='dump_off:\n    return syscall(157,4,0,0,0,0,0)\n'
        fault='''calc p n:
    x: peek_i64(p,0)
    poke_i64(p,0,x)
    if n is 1
        return x
    return 19
main argc argv:
    dump_off()
    print calc(0,argc)
'''
        case('prior-independent-fault-preserved',dump+fault,'',True,139)
        trap='''g: 0
calc n:
    g: g + 9223372036854775807
    g: g + n
    if n is 1
        return 9
    return 11
main argc argv:
    dump_off()
    print calc(argc)
'''
        case('checked-prefix-overflow-preserved',dump+trap,'',True,132)
        case('skipped-slow-body-fault-not-speculated','''g: 0
calc n p:
    g: g + 1
    if n is 1
        return g
    return peek_i64(p,0)
main argc argv:
    print calc(argc,0)
    print g
''','1\n1\n',True)
        case('opaque-publication-call-retains-original-entry','''saved: 0
store p:
    saved: p
    _sov_keep_if_heap(p)
    return 0
publish p n:
    unused: store(p)
    if n is 1
        return 7
    return publish(p,n - 1) + 1
main argc argv:
    _sov_arena_save()
    p: _sov_bump_alloc(64)
    poke_byte(p,0,77)
    print publish(p,argc)
    _sov_arena_restore()
    print peek_byte(saved,0)
    print saved is p
''','7\n77\n1\n',False)
        case('allocation-bearing-scope-remains-disabled','''g: 0
calc n:
    g: g + 1
    if n is 1
        return 9
    p: _sov_bump_alloc(32)
    return peek_byte(p,0)
main argc argv:
    print calc(argc)
    print g
''','9\n1\n',False)
        case('scoped-memory-argument-leaf','use mem\ncalc p n:\n    poke_i64(p,0,n)\n    if n is 1\n        return 73\n    return calc(p,n - 1) + 1\nmain argc argv:\n    p: mem_new(16)\n    print calc(p,argc)\n    print peek_i64(p,0)\n','73\n1\n',True)
        case('secret-retains-frame','''g: 0
calc n:
    secret key: n
    g: n
    if n is 1
        return 7
    return 9
main argc argv:
    print calc(argc)
    print g
''','7\n1\n',False)
    result=dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),assembly_sha256=hashlib.sha256((ROOT/'tools/fast/kernels_entry.S').read_bytes()).hexdigest(),mark_oracle=marks,lanes=4,checks=len(rows),cases=rows,passed=True)
    if a.output:(ROOT/a.output).write_text(json.dumps(result,indent=2)+'\n')
    print(len(rows),'effectful entry cases x four lanes')
if __name__=='__main__':main()
