#!/usr/bin/env python3
"""Explicit wrapping affine chains: independent full-i64 oracles and disabled lanes."""
import argparse, hashlib, json, random, resource, signal, struct, subprocess, tempfile
from pathlib import Path
from fixture_source import unsafe_tasks
ROOT=Path(__file__).resolve().parents[2]
MASK=(1<<64)-1

def signed(x):
    return ((x+(1<<63))&MASK)-(1<<63)

def literal(x):
    return str(x) if x>=0 else '('+str(x)+')'

def run(cmd, **kw):
    return subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=ROOT,capture_output=True,timeout=18,**kw)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--output');a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    cc=ROOT/a.compiler;core=(ROOT/'tools/fast/native_core.sov').read_text();rows=[]
    rng=random.Random(20261127)
    values=[0,1,-1,-(1<<63),(1<<63)-1]+[signed(rng.getrandbits(64)) for _ in range(27)]
    with tempfile.TemporaryDirectory(prefix='sov-affine-') as td:
        t=Path(td);lanes={'native':cc}
        for lane,s in [('disabled',core.replace('AFFINE_PASS: 1','AFFINE_PASS: 0',1)),('ssa',core.replace('SSA_CHECK: 0','SSA_CHECK: 1',1))]:
            src=t/(lane+'.sov');src.write_text(s);out=t/lane
            p=run([cc,src,'-o',out,'--unsafe','--allow-fs']);assert p.returncode==0,(lane,p.returncode,p.stderr)
            lanes[lane]=out
        def case(name,coefficients,checked=False,observe=False,contract=True):
            expr='x';observed=None
            for i,(m,b) in enumerate(coefficients):
                expr=f'({expr} * {literal(m)} + {literal(b)})' if checked else f'wrap_add(wrap_mul({expr},{literal(m)}),{literal(b)})'
                if i==0:observed=expr
            source='''map_input:
    return syscall(9,0,4096,3,1,0,0)
main:
    p: map_input()
    i: 0
    as long as i < 32
        x: peek_i64(p,i * 8)
'''
            if observe:source+='        print '+observed+'\n'
            source+='        print '+expr+'\n        i: i + 1\n'
            src=t/(name+'.sov');src.write_text(unsafe_tasks(source))
            expected=[]
            for x in values:
                if observe:expected.append(signed(x*coefficients[0][0]+coefficients[0][1]))
                for m,b in coefficients:x=signed(x*m+b)
                expected.append(x)
            want=('\n'.join(map(str,expected))+'\n').encode();images={}
            for lane,builder in lanes.items():
                out=t/(name+'-'+lane);p=run([builder,src,'-o',out]);assert p.returncode==0,(name,lane,'compile',p.returncode,p.stderr)
                images[lane]=out.read_bytes()
                state=t/'mapping';state.write_bytes(struct.pack('<32q',*values)+bytes(4096-256))
                with state.open('r+b') as f:p=run([out],stdin=f)
                if checked:assert p.returncode in (-signal.SIGILL,-signal.SIGFPE),(name,lane,p.returncode)
                else:assert p.returncode==0 and p.stdout==want,(name,lane,p.returncode,p.stdout[:200],want[:200])
                assert state.read_bytes()==struct.pack('<32q',*values)+bytes(4096-256),(name,lane,'input mapping modified')
            assert images['native']==images['ssa'],(name,'SSA image mismatch')
            changed=images['native']!=images['disabled']
            assert changed==(contract and not checked),(name,'unexpected affine contraction',changed,contract)
            rows.append(dict(name=name,coefficients=coefficients,inputs=len(values),contracted=changed,checked_trap=checked,observed_prefix=observe,source_sha256=hashlib.sha256(source.encode()).hexdigest(),passed=True))
            print('ok',name,flush=True)
        case('wide-lcg-x4',[(6364136223846793005,1442695040888963407)]*4)
        case('shared-first-stage',[(17,11),(31,23),(7,13)],observe=True)
        case('identity-and-zero',[(17,11),(0,0),(1,0),(0,19)],contract=False)
        case('negative-and-min-retains-checked-negation',[(17,-1),(-1,7),(-(1<<63),-17),(7,0)],contract=False)
        for i in range(8):case('random-'+str(i),[(rng.randrange(1,1<<63),rng.randrange(0,1<<63)) for _ in range(2+i%7)])
        case('checked-retains-trap',[(17,11),(31,23)],checked=True)
    result=dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),cases=rows,lanes=3,passed=True)
    if a.output:(ROOT/a.output).write_text(json.dumps(result,indent=2)+'\n')
    print(len(rows),'affine cases x three lanes x',len(values),'runtime i64 inputs')
if __name__=='__main__':main()
