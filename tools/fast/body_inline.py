#!/usr/bin/env python3
"""Bounded pure-body inlining: real CFG cloning, fallthrough, effects and SSA.

Fresh serial processes; anonymous compiler state; every child has an external
15-second bound and inherits the 1-GiB cap. No generated result is a cache.
"""
import argparse, hashlib, json, resource, subprocess, tempfile
from pathlib import Path
from cfg import parse_dump as cfg_dump, check_one
from ir_exec import parse_dump
from fixture_source import unsafe_tasks, relocated_core
ROOT=Path(__file__).resolve().parents[2]
def run(cmd):
    return subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=ROOT,capture_output=True,timeout=18)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--output');a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    cc=(ROOT/a.compiler).resolve();core=(ROOT/'tools/fast/native_core.sov').read_text();results=[]
    with tempfile.TemporaryDirectory(prefix='sov-body-inline-') as td:
        tmp=Path(td);lanes={'native':cc}
        for lane,source in [('disabled',core.replace('IPS_BODY: 1','IPS_BODY: 0',1)),('ssa',core.replace('SSA_CHECK: 0','SSA_CHECK: 1',1)),('dump',core.replace('CFG_DUMP: 0','CFG_DUMP: 1',1))]:
            src=tmp/(lane+'.sov');src.write_text(relocated_core(source));out=tmp/lane
            p=run([cc,src,'-o',out,'--unsafe','--allow-fs']);assert p.returncode==0,(lane,'compiler',p.returncode,p.stderr)
            lanes[lane]=out
        def case(name,body,want,*,args=(),trap=False,inline=True):
            src=tmp/(name+'.sov');src.write_text(unsafe_tasks(body));images={};counts={}
            for lane,builder in lanes.items():
                out=tmp/(name+'-'+lane);p=run([builder,src,'-o',out]);assert p.returncode==0,(name,lane,'compile',p.returncode,p.stderr)
                images[lane]=out.read_bytes()
                if lane=='dump':
                    tasks=parse_dump(p.stdout.decode());counts[lane]=sum(row[0]==41 for task in tasks for row in task[-1])
                    for n,succ,dom,reach in cfg_dump(p.stdout.decode()):
                        check_one(n,succ,dom,reach)
                p=run([out,*args])
                if trap:assert p.returncode in (-4,-8,132,136) and p.stdout==want.encode(),(name,lane,p.returncode,p.stdout,p.stderr)
                else:assert p.returncode==0 and p.stdout==want.encode(),(name,lane,p.returncode,p.stdout,p.stderr)
            assert images['native']==images['ssa']==images['dump'],(name,'verification changed emitted bytes')
            if inline:assert images['native']!=images['disabled'],(name,'body inliner did not fire')
            results.append(dict(name=name,source_sha256=hashlib.sha256(body.encode()).hexdigest(),lanes=4,pass_=True,remaining_calls=counts.get('dump')));print('ok',name,flush=True)
        choose="""choose x y:
    if x < y
        return x + 7
    return x * 3
main argc argv:
    print choose(argc,4)
    print choose(argc,0)
    print choose(argc + 10,argc)
"""
        case('unknown-branches-multiple-returns',choose,'8\n3\n33\n')
        case('both-branches-other-argc',choose,'15\n15\n45\n',args=('a','b','c','d'))
        case('local-join',"""choose x:
    result: 77
    if x < 2
        result: x + 4
    if not
        result: x * 3
    return result
main argc argv:
    print choose(argc)
    print choose(argc + 10)
""",'5\n33\n')
        case('bottom-up-wrapper',"""choose x:
    if x < 3
        return x * 7
    return x + 5
wrap x:
    return choose(x) + 3
main argc argv:
    print wrap(argc)
    print wrap(argc + 5)
""",'10\n14\n')
        loop="""sumto n:
    total: 0
    i: 0
    as long as i < n
        total: total + i * i
        i: i + 1
    return total
main argc argv:
    print sumto(argc - 1)
    print sumto(argc * 10)
    print sumto(argc * 11)
"""
        case('back-edges-zero-trip-and-repeated-calls',loop,'0\n285\n385\n')
        case('inlined-loop-inside-caller-loop',loop[:loop.index('main argc')]+"""main:
    i: 0
    as long as i < 7
        print sumto(i)
        i: i + 1
""",'0\n0\n1\n5\n14\n30\n55\n')
        case('implicit-zero-return',"""maybe x:
    if x > 2
        return x + 7
main argc argv:
    print maybe(argc)
    print maybe(argc + 4)
""",'0\n12\n')
        case('seven-argument-snapshot',"""choose a b c d e f g:
    if a < 2
        return b + c + d + e + f + g
    return g
main argc argv:
    print choose(argc,2,3,4,5,6,7)
    print choose(argc + 2,2,3,4,5,6,17)
""",'27\n17\n')
        case('runtime-checked-trap',"""choose x:
    if x > 1
        return x + 9223372036854775807
    return 7
main argc argv:
    print choose(argc)
    print choose(argc + 1)
""",'7\n',trap=True)
        case('argument-order-and-branch',"""mark x:
    print x
    return x
choose x y:
    if x < y
        return x + 1
    return y + 2
main:
    print choose(mark(3),mark(4))
""",'3\n4\n4\n')
        case('call-free-float-branches',"""choose x mode:
    if mode > 2
        return f64_mul(x,4611686018427387904)
    return f64_add(x,4607182418800017408)
main argc argv:
    print choose(4607182418800017408,argc)
    print choose(4613937818241073152,argc + 3)
""",'4611686018427387904\n4618441417868443648\n')
        case('readonly-memory-branches-and-call-site-mutation',"""write p i v:
    bounds_poke(p,i,4,v)
read p i n:
    if i < 2
        return bounds_i64(p,i,n)
    return bounds_i64(p,2,n)
main:
    p: _sov_slice_new(32)
    write(p,0,11)
    write(p,1,22)
    write(p,2,33)
    print read(p,0,3)
    write(p,0,44)
    print read(p,0,3)
    print read(p,2,3)
""",'11\n44\n33\n')
        case('readonly-summaries-own-memory-arguments',"""left p:
    return peek_i64(p,0)
right p:
    return peek_byte(p,8)
pair p:
    return left(p) + right(p)
main:
    p: _sov_alloc(16)
    poke_i64(p,0,900)
    poke_byte(p,8,17)
    print pair(p)
""",'917\n')
        case('dead-checked-load-still-traps',"""read p i n:
    ignored: bounds_i64(p,i,n)
    return 7
main:
    p: _sov_slice_new(16)
    print read(p,0,2)
    print read(p,2,2)
""",'',trap=True)
        case('mutable-global-at-each-call',"""value: 11
read x:
    if x > 0
        return value + x
    return value
main argc argv:
    print read(argc)
    value: 20
    print read(argc)
""",'12\n21\n')
        large='wide x:\n'+''.join('    a'+str(i)+': '+('x' if i==0 else 'a'+str(i-1))+' + 1\n' for i in range(24))+'    if x < 2\n        return a23\n    return a22\nmain argc argv:\n    print wide(argc)\n'
        case('more-than-sixteen-locals-and-sixty-four-values',large,'25\n')
        case('recursion-still-a-real-call',"""fact n:
    if n < 2
        return 1
    return n * fact(n - 1)
main argc argv:
    print fact(argc + 5)
""",'720\n',inline=False)
        case('ordered-global-and-memory-writes',"""total: 0
put p x:
    old: peek_i64(p,0)
    total: total + x
    poke_i64(p,0,old + x)
    return old
main argc argv:
    p: _sov_alloc(8)
    poke_i64(p,0,7)
    print put(p,argc)
    print put(p,argc + 1)
    print peek_i64(p,0)
    print total
""",'7\n8\n10\n3\n')
        case('conditional-effects-keep-order',"""state: 0
put p x:
    if x < 2
        state: state + 1
        poke_byte(p,x,17)
        return state
    poke_byte(p,0,9)
    state: state + 3
    return peek_byte(p,0)
main argc argv:
    p: _sov_alloc(8)
    print put(p,argc)
    print peek_byte(p,1)
    print put(p,argc + 2)
    print state
""",'1\n17\n9\n4\n')
        case('checked-store-return-and-repeated-order',"""put p i n x:
    return bounds_poke(p,i,n,x)
main:
    p: _sov_slice_new(16)
    print put(p,0,2,77)
    print bounds_i64(p,0,2)
    print put(p,0,2,99)
    print bounds_i64(p,0,2)
""",'77\n77\n99\n99\n')
        case('checked-store-preserves-live-float-homes',"""put p n x:
    saved: f64_add(x,4607182418800017408)
    stored: bounds_poke(p,0,n,77)
    return f64_add(saved,x)
main:
    p: _sov_slice_new(16)
    print put(p,2,4607182418800017408)
    print bounds_i64(p,0,2)
""",'4613937818241073152\n77\n')
        case('checked-store-keeps-trap-and-prior-effects',"""put p i n:
    bounds_poke(p,0,1,13)
    return bounds_poke(p,i,n,77)
main argc argv:
    p: _sov_slice_new(8)
    print put(p,argc,argc)
""",'',trap=True)
        case('write-result-and-repeated-alias',"""put p x:
    poke_i64(p,0,x)
    result: peek_i64(p,0)
    return result + x
main argc argv:
    p: _sov_alloc(8)
    print put(p,argc + 6)
    print put(p,peek_i64(p,0) + 3)
""",'14\n20\n')
        case('recursive-pool-writes',"""used: 0
make pool depth:
    off: used
    used: used + 16
    p: pool + off
    left: 0
    right: 0
    if depth > 0
        left: make(pool,depth - 1)
        right: make(pool,depth - 1)
    poke_i64(p,0,left)
    poke_i64(p,8,right)
    return p
size p:
    left: peek_i64(p,0)
    if left is 0
        return 1
    return 1 + size(left) + size(peek_i64(p,8))
main argc argv:
    p: _sov_alloc(65536)
    root: make(p,argc + 6)
    print size(root)
    print used
""",'255\n4080\n')
        with tempfile.NamedTemporaryFile(mode='w',dir=ROOT/'library',prefix='body_',suffix='.sov') as module:
            module.write(choose[:choose.index('main argc')]);module.flush()
            case('cross-module-unknown-branch','use '+Path(module.name).stem+'\nmain argc argv:\n    print choose(argc,4)\n','8\n')
    report=dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),cases=results,checks=len(results),lanes=4,passed=True)
    if a.output:(ROOT/a.output).write_text(json.dumps(report,indent=2)+'\n')
    print(f'{len(results)}/{len(results)} body-inline cases; four compiler lanes')
if __name__=='__main__':main()
