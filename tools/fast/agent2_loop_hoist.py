#!/usr/bin/env python3
"""Whole invariant inner-loop motion: differential output, traps and CFG/SSA."""
import argparse,hashlib,json,resource,subprocess,tempfile
from pathlib import Path
from cfg import parse_dump,check_one
from fixture_source import unsafe_tasks
ROOT=Path(__file__).resolve().parents[2]
def run(cmd):return subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=ROOT,capture_output=True,timeout=18)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--output');a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    cc=ROOT/a.compiler;core=(ROOT/'tools/fast/native_core.sov').read_text();rows=[]
    with tempfile.TemporaryDirectory(prefix='sov-loop-hoist-') as td:
        t=Path(td);lanes={'native':cc}
        for lane,key,new in [('disabled','LOOP_HOIST: 1','LOOP_HOIST: 0'),('ssa','SSA_CHECK: 0','SSA_CHECK: 1'),('dump','CFG_DUMP: 0','CFG_DUMP: 1')]:
            src=t/(lane+'.sov');src.write_text(core.replace(key,new,1));out=t/lane;p=run([cc,src,'-o',out,'--unsafe','--allow-fs']);assert p.returncode==0,(lane,p.returncode,p.stderr);lanes[lane]=out
        def case(name,source,want,moved,trap=False):
            src=t/(name+'.sov');src.write_text(unsafe_tasks(source));images={}
            for lane,builder in lanes.items():
                out=t/(name+'-'+lane);p=run([builder,src,'-o',out]);assert p.returncode==0,(name,lane,'compile',p.returncode,p.stderr);images[lane]=out.read_bytes()
                if lane=='dump':
                    for n,succ,dom,reach in parse_dump(p.stdout.decode()):check_one(n,succ,dom,reach)
                p=run([out]);assert p.stdout==want.encode(),(name,lane,p.returncode,p.stdout,p.stderr)
                assert p.returncode in (-4,-8,132,136) if trap else p.returncode==0,(name,lane,p.returncode,p.stderr)
            assert images['native']==images['ssa']==images['dump'],(name,'diagnostic byte drift')
            assert (images['native']!=images['disabled'])==moved,(name,'unexpected motion',moved)
            rows.append(dict(name=name,source_sha256=hashlib.sha256(source.encode()).hexdigest(),hoisted=moved,trap=trap,passed=True));print('ok',name,flush=True)
        base='''main argc argv:
    n: argc * 10
    total: 0
    r: 0
    as long as r < 4
        s: 0
        i: 1
        as long as i < n
            s: s + i * i
            i: i + 1
        total: total + s
        r: r + 1
    print total
'''
        case('runtime-invariant-input',base,'1140\n',True)
        case('constant-square-sum',base.replace('n: argc * 10','n: 20'),'9880\n',True)
        case('empty-inner-loop',base.replace('n: argc * 10','n: 0'),'0\n',True)
        case('zero-trip-outer',base.replace('r < 4','r < 0'),'0\n',False)
        case('unknown-outer-trip-count',base.replace('r < 4','r < argc - 1'),'0\n',False)
        case('outer-mutates-inner-input',base.replace('        s: 0','        n: n + 1\n        s: 0'),'2360\n',False)
        case('inner-depends-on-outer-induction',base.replace('i < n','i < r + 2'),'50\n',False)
        case('output-local-mutated-after-region',base.replace('        total: total + s','        total: total + s\n        s: s + 10'),'1140\n',False)
        case('branch-before-inner',base.replace('        s: 0','        if r is 2\n            leave\n        s: 0'),'570\n',False)
        case('observable-print-before-inner',base.replace('        s: 0','        print r\n        s: 0'),'0\n1\n2\n3\n1140\n',False)
        case('global-effect-after-inner','g: 0\n'+base.replace('        total: total + s','        total: total + s\n        g: g + 1'),'1140\n',False)
        case('invariant-ordinary-memory-loop',base.replace('    n: argc * 10','    p: _sov_alloc(8)\n    poke_i64(p,0,2)\n    n: argc * 10').replace('s + i * i','s + peek_i64(p,0)'),'72\n',True)
        mem=base.replace('    n: argc * 10','    p: _sov_alloc(8)\n    poke_i64(p,0,2)\n    n: argc * 10').replace('s + i * i','s + peek_i64(p,0)')
        case('outer-store-invalidates-memory',mem.replace('        total: total + s','        total: total + s\n        poke_i64(p,0,r + 3)'),'126\n',False)
        case('zero-trip-read-does-not-fault',mem.replace('n: argc * 10','n: 0').replace('s + peek_i64(p,0)','s + peek_i64(1,0)'),'0\n',True)
        case('read-address-depends-on-outer',mem.replace('_sov_alloc(8)','_sov_alloc(32)').replace('    n: argc','    poke_i64(p,8,3)\n    poke_i64(p,16,4)\n    poke_i64(p,24,5)\n    n: argc').replace('s + peek_i64(p,0)','s + peek_i64(p,r * 8)'),'126\n',False)
        case('checked-inner-overflow',base.replace('s: 0','s: 9223372036854775807').replace('s + i * i','s + 1'),'',True,True)
        case('trap-before-inner-retains-order',base.replace('        s: 0','        ignored: 1 / (argc - 1)\n        s: 0'),'',True,True)
        case('nonzero-outer-at-bound-retains-zero-trip',mem.replace('r: 0','r: 4').replace('s + peek_i64(p,0)','s + peek_i64(1,0)'),'0\n',False)
        case('nonzero-outer-above-bound-retains-zero-trip',mem.replace('r: 0','r: 9').replace('s + peek_i64(p,0)','s + peek_i64(1,0)'),'0\n',False)
        case('canonical-loopsum',(ROOT/'tests/exec/loopsum.sov').read_text(),'162593417420\n',True)
    report=dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),cases=rows,checks=len(rows),lanes=4,passed=True)
    if a.output:(ROOT/a.output).write_text(json.dumps(report,indent=2)+'\n')
    print(len(rows),'loop-motion cases x four lanes')
if __name__=='__main__':main()
