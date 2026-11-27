#!/usr/bin/env python3
"""Physical frame compaction against an independently disabled lowering lane."""
import argparse,hashlib,json,random,resource,subprocess,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def run(cmd):return subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=ROOT,capture_output=True,timeout=18)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--output');a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    cc=ROOT/a.compiler;core=(ROOT/'tools/fast/native_core.sov').read_text();rows=[]
    with tempfile.TemporaryDirectory(prefix='sov-compact-frame-') as td:
        t=Path(td);lanes={'native':cc}
        key='    lxo_live: lir_x_frame_compact(ir_fn_start,ir_body_n,lxo_sc)'
        assert core.count(key)==1
        for lane,source in [('disabled',core.replace(key,'    lxo_live: loc_n',1)),('ssa',core.replace('SSA_CHECK: 0','SSA_CHECK: 1',1)),('dump',core.replace('CFG_DUMP: 0','CFG_DUMP: 1',1))]:
            src=t/(lane+'.sov');src.write_text(source);out=t/lane;p=run([cc,src,'-o',out,'--unsafe','--allow-fs']);assert p.returncode==0,(lane,p.returncode,p.stderr);lanes[lane]=out
        def case(name,source,want,changed=None,trap=False):
            src=t/(name+'.sov');src.write_text(source);images={};signals={}
            for lane,builder in lanes.items():
                out=t/(name+'-'+lane);p=run([builder,src,'-o',out]);assert p.returncode==0,(name,lane,'compile',p.returncode,p.stderr);images[lane]=out.read_bytes();p=run([out]);signals[lane]=p.returncode
                assert p.stdout==want.encode(),(name,lane,p.returncode,p.stdout,p.stderr)
                assert p.returncode in (-4,-8,132,136) if trap else p.returncode==0,(name,lane,p.returncode,p.stderr)
            assert len(set(signals.values()))==1,(name,signals)
            assert images['native']==images['ssa']==images['dump'],(name,'diagnostic drift')
            if changed is not None:assert (images['native']!=images['disabled'])==changed,(name,'compaction selection',changed)
            rows.append(dict(name=name,source_sha256=hashlib.sha256(source.encode()).hexdigest(),frame_changed=images['native']!=images['disabled'],passed=True));print('ok',name,flush=True)
        rng=random.Random(0xF2A9)
        for count in (7,8,9,15,24,48):
            source='calc a b c d e f g:\n'
            for i in range(count):source+=f'    dead{i}: a + {i}\n'
            source+='    if b > 3\n        r: c + d\n    if not\n        r: e + f\n    return r + g\nmain argc argv:\n    print calc(argc,argc,3,4,5,6,7)\n    print calc(argc,argc + 8,3,4,5,6,7)\n'
            case(f'dead-locals-{count}-join-seven-arguments',source,'18\n14\n',True)
        for trial in range(8):
            source='g: 0\nsink x:\n    g: x\n    return x + 3\ncalc a b:\n';val={};expr=[]
            for i in range(18):
                c=rng.randrange(-50,51);val[i]=trial+1+c;source+=f'    x{i}: a + ({c})\n'
            for i in range(8):
                u,v=rng.sample(range(18),2);expr.append(f'x{u} * x{v}')
            source+='    r: sink(b)\n    return r + '+' + '.join(expr)+'\n'
            source+=f'main argc argv:\n    print calc(argc + {trial},argc + 4)\n    print g\n'
            want=8+sum(val[int(e.split()[0][1:])]*val[int(e.split()[2][1:])] for e in expr)
            case(f'live-spills-cross-hidden-call-{trial}',source,f'{want}\n5\n')
        case('recursive-join','''calc n a b c d e f:
    unused: n + 7
    if n <= 0
        return a + b + c + d + e + f
    x: calc(n - 1,a + 1,b + 2,c + 3,d + 4,e + 5,f + 6)
    return x + n
main argc argv:
    print calc(argc + 7,1,2,3,4,5,6)
''','225\n',True)
        case('dead-checked-producer-still-traps','''calc a:
    dead: a + 9223372036854775807
    return 8
main argc argv:
    print calc(argc)
''','',trap=True)
        case('secret-frame-fallback','''calc a:
    secret key: a + 11
    dead: a + 15
    return a + 1
main argc argv:
    print calc(argc)
''','2\n')
        case('loop-frame-layout-retained','''calc n:
    i: 0
    total: 0
    as long as i < n
        total: total + i
        i: i + 1
    return total
main argc argv:
    print calc(argc + 17)
''','153\n')
    report=dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),cases=rows,checks=len(rows),lanes=4,passed=True)
    if a.output:(ROOT/a.output).write_text(json.dumps(report,indent=2)+'\n')
    print(len(rows),'frame compaction cases x four lanes')
if __name__=='__main__':main()
