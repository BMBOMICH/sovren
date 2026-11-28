#!/usr/bin/env python3
"""Runtime u32 division selection versus full signed i64 truncation oracles."""
import argparse,hashlib,json,random,resource,struct,subprocess,tempfile
from pathlib import Path
from fixture_source import unsafe_tasks
ROOT=Path(__file__).resolve().parents[2]
SOURCE='''quot a b:
    return a / b
rem a b:
    return a % b
main:
    p: _sov_alloc(16)
    as long as syscall(0,0,p,16,0,0,0) is 16
        a: peek_i64(p,0)
        b: peek_i64(p,8)
        q: quot(a,b)
        r: rem(a,b)
        poke_i64(p,0,q)
        poke_i64(p,8,r)
        syscall(1,1,p,16,0,0,0)
'''
def run(cmd,data=None):return subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=ROOT,input=data,capture_output=True,timeout=18)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--output');a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0));cc=ROOT/a.compiler;core=(ROOT/'tools/fast/native_core.sov').read_text();rng=random.Random(20261127);vals=[-(1<<63),-(1<<32)-1,-(1<<32),-1,0,1,2,31,1<<31,(1<<32)-1,1<<32,(1<<32)+1,(1<<63)-1]
    pairs=[(x,y) for x in vals for y in vals if y and (x,y)!=(-(1<<63),-1)]
    pairs += [(rng.randrange(-(1<<63),1<<63),rng.choice([-1,1])*rng.randrange(1,1<<63)) for _ in range(2500)]
    pairs += [(rng.randrange(1<<32),rng.randrange(1,1<<32)) for _ in range(2500)]
    data=b''.join(struct.pack('<qq',*p) for p in pairs);expected=b''
    for x,y in pairs:
        q=abs(x)//abs(y)
        if (x<0)!=(y<0):q=-q
        expected+=struct.pack('<qq',q,x-q*y)
    with tempfile.TemporaryDirectory(prefix='sov-div-width-') as td:
        t=Path(td);lanes={'native':cc}
        for lane,key,new in [('disabled','DIV32_PASS: 1','DIV32_PASS: 0'),('ssa','SSA_CHECK: 0','SSA_CHECK: 1')]:
            src=t/(lane+'.sov');src.write_text(core.replace(key,new,1));out=t/lane;p=run([cc,src,'-o',out,'--unsafe','--allow-fs']);assert p.returncode==0,(lane,p.returncode,p.stderr);lanes[lane]=out
        images={}
        for lane,builder in lanes.items():
            src=t/'case.sov';src.write_text(unsafe_tasks(SOURCE));out=t/('case-'+lane);p=run([builder,src,'-o',out]);assert p.returncode==0,(lane,p.returncode,p.stderr);images[lane]=out.read_bytes();p=run([out],data);assert p.returncode==0 and p.stdout==expected,(lane,p.returncode,len(p.stdout))
            for pair in [(1,0),(-(1<<63),-1)]:
                p=run([out],struct.pack('<qq',*pair));assert p.returncode in (-4,132) and not p.stdout,(lane,pair,p.returncode,p.stdout)
        assert images['native']==images['ssa'] and images['native']!=images['disabled']
    report=dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),source_sha256=hashlib.sha256(SOURCE.encode()).hexdigest(),input_sha256=hashlib.sha256(data).hexdigest(),output_sha256=hashlib.sha256(expected).hexdigest(),pairs=len(pairs),lanes=3,traps_per_lane=2,passed=True)
    if a.output:(ROOT/a.output).write_text(json.dumps(report,indent=2)+'\n')
    print(len(pairs),'signed divide/remainder pairs x three lanes; zero/overflow traps retained')
if __name__=='__main__':main()
