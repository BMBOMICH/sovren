#!/usr/bin/env python3
"""Bounded recursive specialization with independent values and pass-off/SSA lanes."""
import argparse,hashlib,json,resource,subprocess,tempfile
from pathlib import Path
from ir_exec import parse_dump
from cfg import parse_dump as cfg_dump,check_one
ROOT=Path(__file__).resolve().parents[2]
def run(cmd):return subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=ROOT,capture_output=True,timeout=18)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--output');a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    cc=ROOT/a.compiler;core=(ROOT/'tools/fast/native_core.sov').read_text();rows=[]
    with tempfile.TemporaryDirectory(prefix='sov-recursive-') as td:
        t=Path(td);lanes={'native':cc}
        for lane,key,new in [('disabled','IPS_RECUR: 1','IPS_RECUR: 0'),('ssa','SSA_CHECK: 0','SSA_CHECK: 1'),('dump','CFG_DUMP: 0','CFG_DUMP: 1')]:
            src=t/(lane+'.sov');src.write_text(core.replace(key,new,1));out=t/lane;p=run([cc,src,'-o',out,'--unsafe','--allow-fs']);assert p.returncode==0,(lane,p.returncode,p.stderr);lanes[lane]=out
        def case(name,source,want,fold=False,trap=False,execute=True):
            src=t/(name+'.sov');src.write_text(source);images={};main_calls=None
            for lane,builder in lanes.items():
                out=t/(name+'-'+lane);p=run([builder,src,'-o',out]);assert p.returncode==0,(name,lane,'compile',p.returncode,p.stderr);images[lane]=out.read_bytes()
                if lane=='dump':
                    tasks=parse_dump(p.stdout.decode());main_calls=sum(r[0]==41 for r in tasks[-1][-1])
                    for n,succ,dom,reach in cfg_dump(p.stdout.decode()):check_one(n,succ,dom,reach)
                if execute:
                    p=run([out]);assert p.stdout==want.encode(),(name,lane,p.returncode,p.stdout,p.stderr)
                    assert p.returncode in (-4,-8,132,136) if trap else p.returncode==0,(name,lane,p.returncode,p.stderr)
            assert images['native']==images['ssa']==images['dump'],(name,'diagnostic byte drift')
            if fold:assert main_calls==0 and images['native']!=images['disabled'],(name,'call not specialized',main_calls)
            if not execute:assert main_calls>0,(name,'nontermination removed')
            rows.append(dict(name=name,source_sha256=hashlib.sha256(source.encode()).hexdigest(),folded=fold,main_calls=main_calls,executed=execute,passed=True));print('ok',name,flush=True)
        for name,want in [('fib','5702887\n'),('tak','9\n')]:case(name+'-constant',(ROOT/'tests/exec'/f'{name}.sov').read_text(),want,True)
        rec='sum n:\n    if n < 1\n        return 0\n    return n + sum(n - 1)\n'
        case('memo-keys-and-invocations',rec+'main:\n    print sum(12)\n    print sum(10)\n    print sum(12)\n','78\n55\n78\n',True)
        case('depth-budget-retains-runtime',rec+'main:\n    print sum(200)\n','20100\n')
        case('runtime-unknown-and-negative',rec+'main argc argv:\n    print sum(argc + 10)\n    print sum(0 - argc)\n','66\n0\n')
        case('wide-value-retains-runtime','f n:\n    if n < 1\n        return 0\n    return 10000000 + f(n - 1)\nmain:\n    print f(2)\n','20000000\n')
        case('checked-overflow-retains-trap','f n:\n    if n < 1\n        return 9223372036854775807\n    return f(n - 1) + 1\nmain:\n    print f(1)\n','',trap=True)
        case('recursive-global-effects','g: 0\nf n:\n    g: g + 1\n    if n < 1\n        return g\n    return f(n - 1) + g\nmain:\n    print f(4)\n    print g\n','25\n5\n')
        case('global-read-at-each-call','g: 3\nf n:\n    if n < 1\n        return g\n    return f(n - 1) + g\nmain:\n    print f(3)\n    g: 7\n    print f(3)\n','12\n28\n')
        seven='f n a b c d e g:\n    if n < 1\n        return a + b + c + d + e + g\n    return f(n - 1,a + 1,b,c,d,e,g + 2)\n'
        case('seven-argument-constant',seven+'main:\n    print f(4,1,2,3,4,5,6)\n','33\n',True)
        case('seven-argument-clone-and-stack',seven+'main argc argv:\n    print f(argc + 3,1,2,3,4,5,6)\n','33\n')
        case('unresolved-cycle-is-not-folded','cycle n:\n    return cycle(n)\nmain:\n    print cycle(1)\n','',execute=False)
        with tempfile.NamedTemporaryFile(mode='w',dir=ROOT/'library',prefix='rec_',suffix='.sov') as mod:
            mod.write(rec);mod.flush();case('cross-module-recursive-constant','use '+Path(mod.name).stem+'\nmain:\n    print sum(12)\n','78\n')
    report=dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),cases=rows,checks=len(rows),lanes=4,passed=True)
    if a.output:(ROOT/a.output).write_text(json.dumps(report,indent=2)+'\n')
    print(len(rows),'recursive-specialization cases x four lanes')
if __name__=='__main__':main()
