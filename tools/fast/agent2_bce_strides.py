#!/usr/bin/env python3
"""Nonzero starts, positive checked strides and immutable runtime BCE bounds."""
import argparse,hashlib,json,resource,subprocess,tempfile,time
from pathlib import Path
from fixture_source import unsafe_tasks
ROOT=Path(__file__).resolve().parents[2]
def run(cmd):
    return subprocess.run(['timeout','-k','2s','15s','bash','-c','"$@"; status=$?; exit "$status"','sov-trap-test',*map(str,cmd)],cwd=ROOT,capture_output=True,timeout=18)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--core',default='tools/fast/native_core.sov');ap.add_argument('--output');a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    cc=ROOT/a.compiler;core=(ROOT/a.core).read_text();rows=[]
    with tempfile.TemporaryDirectory(prefix='sov-bce-stride-') as td:
        t=Path(td);lanes={'native':cc}
        for lane,source in [('disabled',core.replace('BCE_PASS: 1','BCE_PASS: 0',1)),('ssa',core.replace('SSA_CHECK: 0','SSA_CHECK: 1',1)),('dump',core.replace('CFG_DUMP: 0','CFG_DUMP: 1',1))]:
            src=t/(lane+'.sov');src.write_text(source);out=t/lane;p=run([cc,src,'-o',out,'--unsafe','--allow-fs']);assert p.returncode==0,(lane,p.returncode,p.stderr);lanes[lane]=out
        def case(name,init,n,step,expanded,*,update=None,mutate=False,length=None,trap=False,snapshot=False):
            started=time.monotonic()
            bound='argc + '+str(n-1) if n>0 else 'argc - '+str(1-n)
            body='fill p:\n    bounds_poke(p,0,64,3)\n    bounds_poke(p,1,64,14)\n    bounds_poke(p,2,64,25)\n    bounds_poke(p,3,64,36)\n    bounds_poke(p,4,64,47)\n    bounds_poke(p,5,64,58)\n    bounds_poke(p,6,64,69)\n    bounds_poke(p,7,64,80)\n    bounds_poke(p,8,64,91)\n    bounds_poke(p,9,64,102)\n    bounds_poke(p,10,64,113)\n    bounds_poke(p,11,64,124)\n    bounds_poke(p,12,64,135)\n    bounds_poke(p,13,64,146)\n    bounds_poke(p,14,64,157)\n    bounds_poke(p,15,64,168)\n    bounds_poke(p,16,64,179)\n    bounds_poke(p,17,64,190)\n    bounds_poke(p,18,64,201)\n    bounds_poke(p,19,64,212)\n    bounds_poke(p,20,64,223)\n    bounds_poke(p,21,64,234)\n    bounds_poke(p,22,64,245)\n    bounds_poke(p,23,64,256)\n    bounds_poke(p,24,64,267)\n    bounds_poke(p,25,64,278)\n    bounds_poke(p,26,64,289)\n    bounds_poke(p,27,64,300)\n    bounds_poke(p,28,64,311)\n    bounds_poke(p,29,64,322)\n    bounds_poke(p,30,64,333)\n    bounds_poke(p,31,64,344)\n    bounds_poke(p,32,64,355)\n    bounds_poke(p,33,64,366)\n    bounds_poke(p,34,64,377)\n    bounds_poke(p,35,64,388)\n    bounds_poke(p,36,64,399)\n    bounds_poke(p,37,64,410)\n    bounds_poke(p,38,64,421)\n    bounds_poke(p,39,64,432)\n    bounds_poke(p,40,64,443)\n    bounds_poke(p,41,64,454)\n    bounds_poke(p,42,64,465)\n    bounds_poke(p,43,64,476)\n    bounds_poke(p,44,64,487)\n    bounds_poke(p,45,64,498)\n    bounds_poke(p,46,64,509)\n    bounds_poke(p,47,64,520)\n    bounds_poke(p,48,64,531)\n    bounds_poke(p,49,64,542)\n    bounds_poke(p,50,64,553)\n    bounds_poke(p,51,64,564)\n    bounds_poke(p,52,64,575)\n    bounds_poke(p,53,64,586)\n    bounds_poke(p,54,64,597)\n    bounds_poke(p,55,64,608)\n    bounds_poke(p,56,64,619)\n    bounds_poke(p,57,64,630)\n    bounds_poke(p,58,64,641)\n    bounds_poke(p,59,64,652)\n    bounds_poke(p,60,64,663)\n    bounds_poke(p,61,64,674)\n    bounds_poke(p,62,64,685)\n    bounds_poke(p,63,64,696)\ndisable_dump:\n    return syscall(157,4,0,0,0,0,0)\nmain argc argv:\n    dump_off: disable_dump()\n    p: _sov_slice_new(512)\n    fill(p)\n'
            body+=f'    n: {bound}\n    sum: 0\n    i: {init}\n    as long as i < n\n        sum: sum + bounds_i64(p,i,{length or "n"})\n'
            if mutate:body+='        n: n - 1\n'
            if snapshot:
                body=body.replace(f'    i: {init}\n',f'    i: 0 - 4\n    frozen: i\n    i: {init}\n    steps: 0\n',1)
            body+='        i: '+(update or ('i + '+str(step)))+'\n'
            if snapshot:body+='        steps: steps + 1\n        if steps >= 2\n            leave\n'
            body+='    print sum\n'
            total=0;j=init;b=n
            if not trap:
                while j<b:
                    total+=j*11+3
                    if mutate:b-=1
                    j+=step
            want='' if trap else str(total)+'\n'
            src=t/(name+'.sov');src.write_text(unsafe_tasks(body));images={}
            for lane,builder in lanes.items():
                out=t/(name+'-'+lane);p=run([builder,src,'-o',out]);assert p.returncode==0,(name,lane,'compile',p.returncode,p.stderr);images[lane]=out.read_bytes();p=run([out])
                assert p.stdout==want.encode(),(name,lane,p.returncode,p.stdout,want)
                assert p.returncode in (-4,-8,132,136) if trap else p.returncode==0,(name,lane,p.returncode,p.stderr)
            assert images['native']==images['ssa']==images['dump'],(name,'verification changed image')
            assert (images['native']!=images['disabled'])==expanded,(name,'BCE transform',expanded)
            rows.append(dict(name=name,source_sha256=hashlib.sha256(body.encode()).hexdigest(),bounds_eliminated=expanded,trap=trap,passed=True));print('ok',name,round(time.monotonic()-started,3),'s',flush=True)
        for init,step in [(0,1),(1,1),(3,1),(3,2),(1,3),(8,7)]:
            for n in [-3,0,3,19]:case(f'start-{init}-stride-{step}-bound-{n}',init,n,step,True)
        case('commuted-positive-stride',3,19,2,True,update='2 + i')
        case('negative-start-keeps-check',-1,19,1,False,trap=True)
        case('checked-stride-overflow-retains-trap',1,3,9223372036854775807,True,trap=True)
        case('negative-stride-keeps-check',1,3,1,False,update='i - 1',trap=True)
        case('stale-unit-snapshot-retains-check',0,19,1,False,update='frozen + 1',snapshot=True,trap=True)
        case('stale-wrapping-unit-snapshot-retains-check',0,19,1,False,update='wrap_add(frozen,1)',snapshot=True,trap=True)
        case('stale-stride-snapshot-retains-check',0,19,2,False,update='frozen + 2',snapshot=True,trap=True)
        case('mutable-bound-retains-check',3,19,2,False,mutate=True)
        case('different-length-retains-check',3,19,2,False,length='n + 1')
        case('wrapped-stride-keeps-check',1,3,1,False,update='wrap_add(i,9223372036854775807)',trap=True)
    result=dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),cases=rows,lanes=4,passed=True)
    if a.output:(ROOT/a.output).write_text(json.dumps(result,indent=2)+'\n')
    print(len(rows),'BCE cases x four compiler lanes')
if __name__=='__main__':main()
