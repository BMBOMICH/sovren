#!/usr/bin/env python3
"""Independent P-256 modular multiplication and alias oracles on both ISAs."""
import argparse
from pathlib import Path
import random
import tempfile
from common import ROOT,constrain,pins,report,run,sha
import sys
sys.path.insert(0,str(ROOT/"tools/fast"))
from fixture_source import unsafe_tasks

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--lane',choices=('x86','arm64'),required=True)
    ap.add_argument('--shard',default='1/4')
    ap.add_argument('--output',type=Path,required=True)
    a=ap.parse_args();constrain();before=pins()
    part,total=map(int,a.shard.split('/'))
    if not 1<=part<=total<=4:ap.error('invalid shard')
    moduli=((1<<256)-(1<<224)+(1<<192)+(1<<96)-1,
            int('ffffffff00000000ffffffffffffffffbce6faada7179e84f3b9cac2fc632551',16),
            (1<<255)-19)
    rng=random.Random(256233)
    cases=[]
    for mod in moduli:
        pairs=[(0,0),(0,mod-1),(1,1),(mod-1,mod-1),(mod-1,1),(1,mod-1),
               (mod//2,mod-2),(1<<254,(1<<255)-1)]
        pairs += [(rng.randrange(mod),rng.randrange(mod)) for _ in range(64)]
        for x,y in pairs:
            for alias in ('separate','a','b'):
                cases.append((mod,x,y,alias))
    selected=cases[len(cases)*(part-1)//total:len(cases)*part//total]
    lines=['use crypto/p256','main:','    a: _sov_heap_alloc(64)',
           '    b: _sov_heap_alloc(64)','    m: _sov_heap_alloc(64)','    out: _sov_heap_alloc(64)']
    expected=[]
    for mod,x,y,alias in selected:
        for name,value in [('a',x),('b',y),('m',mod)]:
            lines += [f'    poke_i64({name}, {i*8}, {(value>>(i*32))&0xffffffff})' for i in range(8)]
        target='out' if alias=='separate' else alias
        lines += [f'    p2_mul(a, b, m, {target})']
        lines += [f'    print peek_i64({target}, {i*8})' for i in range(8)]
        value=(x*y)%mod
        expected += [(value>>(i*32))&0xffffffff for i in range(8)]
    lines+=['    return 0',''];text='\n'.join(lines)
    runner=[] if a.lane=='x86' else ['qemu-aarch64']
    cc=ROOT/('compilers/linux/compiler' if a.lane=='x86' else 'compilers/linux/arm64/compiler.arm64')
    with tempfile.TemporaryDirectory(prefix='sov-p256-math-') as td:
        src=Path(td)/'math.sov';out=Path(td)/'program';src.write_text(unsafe_tasks(text))
        build=run([*runner,cc,src,'-o',out])
        result=run([*runner,out]) if build['rc']==0 and out.is_file() else None
        try:observed=list(map(int,result['stdout'].split())) if result else []
        except ValueError:observed=[]
        ok=bool(result and result['rc']==0 and not result['stderr'] and observed==expected)
        mismatch=next(((i,x,y) for i,(x,y) in enumerate(zip(observed,expected)) if x!=y),None)
        row=dict(name='independent-modular-products',passed=ok,cases=len(selected),
                 aliases=['separate','a','b'],moduli=[hex(m) for m in moduli],
                 expected_limbs=len(expected),observed_limbs=len(observed),
                 first_mismatch=mismatch,build=build,execute=result)
    return report('p256-modular-math',[row],a.output,before,lane=a.lane,runner=runner,
                  shard=a.shard,seed=256233,source_sha256=sha(text.encode()),
                  oracle='Python arbitrary-precision integer multiplication and remainder')
if __name__=='__main__':raise SystemExit(main())
