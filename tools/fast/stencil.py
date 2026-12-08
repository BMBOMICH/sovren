#!/usr/bin/env python3
"""Bounded horizontal stencil: runtime data, tails, aliases and checked stores."""
import argparse,hashlib,json,random,resource,struct,subprocess,tempfile
from pathlib import Path
from fixture_source import unsafe_tasks
ROOT=Path(__file__).resolve().parents[2]
SIZE=65536
MARK=struct.pack('<8II',0,2,4,6,0,2,4,6,0xaaaaaaab)
CAP=bytes.fromhex('f7c320000000')
MIN,MAX=-(1<<63),(1<<63)-1
SOURCE='''map_input:
    return syscall(9,0,65536,3,1,0,0)
main:
    p: map_input()
    if p < 0
        return 2
    a: p + peek_i64(p,0)
    b: p + peek_i64(p,8)
    w: WIDTH
    h: 3
    y: 0
    as long as y < h
        x: 0
        as long as x < w
            idx: (y * w + x) * 8
            s: peek_i64(a,idx)
            if x > 0
                s: s + peek_i64(a,idx - 8)
            if x < w - 1
                s: s + peek_i64(a,idx + 8)
            s: s / 3
            poke_i64(b,idx,s)
            x: x + 1
        y: y + 1
    return 0
'''
def run(cmd,stdin=None):
    return subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=ROOT,stdin=stdin,capture_output=True,timeout=18)
def oracle(raw,w,wrapping=False):
    raw=bytearray(raw);a,b=struct.unpack_from('<qq',raw)
    for y in range(3):
        for x in range(w):
            at=(y*w+x)*8
            s=struct.unpack_from('<q',raw,a+at)[0]
            for off,enabled in [(-8,x>0),(8,x<w-1)]:
                if enabled:
                    s+=struct.unpack_from('<q',raw,a+at+off)[0]
                    if wrapping:s=(s+(1<<63))%(1<<64)-(1<<63)
                    elif not MIN<=s<=MAX:return bytes(raw),True
            q=abs(s)//3*(-1 if s<0 else 1)
            struct.pack_into('<q',raw,b+at,q)
    return bytes(raw),False

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--output');ap.add_argument('--widths',default='9,10,17,257');args=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    cc=ROOT/args.compiler;rng=random.Random(0x57e4c11);rows=[]
    with tempfile.TemporaryDirectory(prefix='sov-stencil-') as td:
        t=Path(td);core=(ROOT/'tools/fast/native_core.sov').read_text()
        checked_source=t/'ssa.sov';checked_source.write_text(core.replace('SSA_CHECK: 0','SSA_CHECK: 1',1));checked=t/'ssa'
        p=run([cc,checked_source,'-o',checked,'--unsafe','--allow-fs']);assert p.returncode==0,p.stderr
        for w in map(int,args.widths.split(',')):
            for mode,flags,fixture in [('checked',[],SOURCE),('unsafe',['--unsafe'],SOURCE),('shifted',[],SOURCE.replace('    p: map_input()','    extra1: 31\n    extra2: 37\n    p: map_input()'))]:
                src=t/f'w{w}.sov';src.write_text(unsafe_tasks(fixture.replace('WIDTH',str(w))));image=t/f'w{w}'
                for compiler,dest in [(cc,image),(checked,t/'checked')]:
                    p=run([compiler,src,'-o',dest,*flags]);assert p.returncode==0,(w,p.returncode,p.stderr)
                data=image.read_bytes();assert (t/'checked').read_bytes()==data,('SSA image',w)
                emitted=MARK in data
                assert emitted == (w>=10),('stencil presence',w,emitted)
                scalar=t/'scalar';scalar.write_bytes(data.replace(CAP,bytes.fromhex('f7c300000000')));scalar.chmod(0o755)
                for kind,delta in [('narrow',8192),('negative',8192),('wide',8192),('exact-alias',0),('forward-alias',8),('backward-alias',-8),('overflow-first',8192),('overflow-after-strip',8192)]:
                    raw=bytearray([0xA5])*SIZE;a=4096;b=a+delta;struct.pack_into('<qq',raw,0,a,b)
                    for i in range(w*3):
                        value=rng.randrange(1<<29) if kind=='narrow' else rng.randrange(251)
                        if kind=='negative':value=-value
                        if kind=='wide' and i>=12:value=(1<<60)+i
                        struct.pack_into('<q',raw,a+i*8,value)
                    if kind.startswith('overflow'):
                        i=0 if kind=='overflow-first' else min(14,w-2)
                        struct.pack_into('<qq',raw,a+i*8,MAX,1)
                    want,trap=oracle(raw,w,mode=='unsafe')
                    for lane,binary in [('native',image),('cpu-fallback',scalar)]:
                        state=t/'state';state.write_bytes(raw)
                        with state.open('r+b') as f:p=run([binary],stdin=f)
                        assert (p.returncode in (-4,132)) if trap else p.returncode==0,(w,kind,lane,p.returncode,p.stderr)
                        got=state.read_bytes();assert got==want,(w,kind,lane,'mapping/partial stores differ')
                    rows.append(dict(mode=mode,width=w,case=kind,vector_emitted=emitted,trap=trap,entire_mapping_equal=True,cpu_fallback_equal=True))
                print('ok stencil',mode,w,'8 runtime cases; scalar/native/SSA',flush=True)
        # Structural changes must retain their original scalar semantics.
        for name,old,new in [('divisor','s: s / 3','s: s / 5'),('left-edge','if x > 0','if x > 1'),('load-offset','idx - 8','idx - 16')]:
            src=t/'negative.sov';src.write_text(unsafe_tasks(SOURCE.replace('WIDTH','25').replace(old,new,1)));image=t/'negative'
            p=run([cc,src,'-o',image]);assert p.returncode==0,(name,p.stderr)
            assert MARK not in image.read_bytes(),('unexpected structural match',name)
            rows.append(dict(case=name,structural_rejection=True))
    result=dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),checks=rows,cases=len(rows),passed=True)
    if args.output:(ROOT/args.output).write_text(json.dumps(result,indent=2)+'\n')
    print(len(rows),'stencil checks pass')
if __name__=='__main__':main()
