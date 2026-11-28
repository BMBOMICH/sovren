#!/usr/bin/env python3
"""Read-only summarized call motion: exact effects, traps and definite entry."""
import argparse,hashlib,json,resource,subprocess,tempfile,time
from pathlib import Path
from fixture_source import unsafe_tasks
from cfg import parse_dump,check_one
ROOT=Path(__file__).resolve().parents[2]
def run(cmd):return subprocess.run(['timeout','-k','2s','15s','bash','-c','"$@"; status=$?; exit "$status"','sov-trap-test',*map(str,cmd)],cwd=ROOT,capture_output=True,timeout=18)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--core',default='tools/fast/native_core.sov');ap.add_argument('--output');a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    cc=ROOT/a.compiler;core=(ROOT/a.core).read_text();rows=[]
    with tempfile.TemporaryDirectory(prefix='sov-call-motion-') as td:
        t=Path(td);lanes={'native':cc}
        key='    dummy: ips_hoist(ir_fn_start,ir_body_n)'
        assert core.count(key)==1
        for lane,source in [('disabled',core.replace(key,'    dummy: 0',1)),('ssa',core.replace('SSA_CHECK: 0','SSA_CHECK: 1',1)),('dump',core.replace('CFG_DUMP: 0','CFG_DUMP: 1',1))]:
            src=t/(lane+'.sov');src.write_text(source);out=t/lane;p=run([cc,src,'-o',out,'--unsafe','--allow-fs']);assert p.returncode==0,(lane,p.returncode,p.stderr);lanes[lane]=out
        def case(name,source,want,moved,trap=False):
            source='disable_dump:\n    return syscall(157,4,0,0,0,0,0)\n'+source.replace('main argc argv:\n','main argc argv:\n    dump_off: disable_dump()\n',1)
            started=time.monotonic()
            src=t/(name+'.sov');src.write_text(unsafe_tasks(source));images={};signals={}
            for lane,builder in lanes.items():
                out=t/(name+'-'+lane);p=run([builder,src,'-o',out]);assert p.returncode==0,(name,lane,'compile',p.returncode,p.stderr);images[lane]=out.read_bytes()
                if lane=='dump':
                    for n,succ,dom,reach in parse_dump(p.stdout.decode()):check_one(n,succ,dom,reach)
                p=run([out]);assert p.stdout==want.encode(),(name,lane,p.returncode,p.stdout,p.stderr)
                signals[lane]=p.returncode
                assert p.returncode in (-4,-8,-11,132,136,139) if trap else p.returncode==0,(name,lane,p.returncode,p.stderr)
            assert len(set(signals.values()))==1,(name,'trap signal/order differs',signals)
            assert images['native']==images['ssa']==images['dump'],(name,'diagnostic image drift')
            assert (images['native']!=images['disabled'])==moved,(name,'unexpected call motion',moved)
            rows.append(dict(name=name,source_sha256=hashlib.sha256(source.encode()).hexdigest(),moved=moved,trap=trap,passed=True));print('ok',name,round(time.monotonic()-started,3),'s',flush=True)
        base='''work p n:
    i: 0
    s: 0
    as long as i < n
        s: s + peek_i64(p,i * 8)
        i: i + 1
    return s
main argc argv:
    p: _sov_alloc(32)
    poke_i64(p,0,2)
    poke_i64(p,8,3)
    poke_i64(p,16,5)
    poke_i64(p,24,7)
    n: argc + 3
    r: 0
    total: 0
    as long as r < 4
        total: total + work(p,n)
        r: r + 1
    print total
'''
        case('invariant-read-only-memory',base,'68\n',True)
        case('checked-invariant-pointer-offset',base.replace('work(p,n)','work(p + 8,n - 1)'),'60\n',True)
        case('zero-inner-trip-avoids-invalid-read',base.replace('work(p,n)','work(1,0)'),'0\n',True)
        case('zero-outer-trip-avoids-invalid-read',base.replace('r < 4','r < 0').replace('work(p,n)','work(1,n)'),'0\n',False)
        case('negative-outer-trip-avoids-invalid-read',base.replace('r < 4','r < 0 - 2').replace('work(p,n)','work(1,n)'),'0\n',False)
        case('runtime-zero-trip-avoids-invalid-read',base.replace('r < 4','r < argc - 1').replace('work(p,n)','work(1,n)'),'0\n',False)
        case('nonzero-start-at-bound',base.replace('r: 0','r: 4').replace('work(p,n)','work(1,n)'),'0\n',False)
        case('nonzero-start-above-bound',base.replace('r: 0','r: 9').replace('work(p,n)','work(1,n)'),'0\n',False)
        case('nonzero-start-executes',base.replace('r: 0','r: 2'),'34\n',False)
        case('outer-stores-alias',base.replace('        r: r + 1','        poke_i64(p,0,r + 3)\n        r: r + 1'),'74\n',False)
        case('mutable-call-argument',base.replace('        r: r + 1','        n: n - 1\n        r: r + 1'),'34\n',False)
        case('outer-induction-is-argument',base.replace('work(p,n)','work(p,r)'),'17\n',False)
        case('branch-before-call',base.replace('        total:','        if r is 2\n            leave\n        total:'),'34\n',False)
        case('print-before-call',base.replace('        total:','        print r\n        total:'),'0\n1\n2\n3\n68\n',False)
        case('global-store-after-call','g: 0\n'+base.replace('        r: r + 1','        g: r\n        r: r + 1'),'68\n',False)
        case('callee-global-read','g: 7\n'+base.replace('s: s + peek_i64(p,i * 8)','s: s + g'),'112\n',False)
        case('callee-raw-write',base.replace('    return s','    poke_i64(p,0,s)\n    return s'),'158\n',False)
        case('callee-output',base.replace('    return s','    print s\n    return s'),'17\n17\n17\n17\n68\n',False)
        case('earlier-trap-retains-order',base.replace('        total:','        bad: 1 / (argc - 1)\n        total:').replace('    return s','    print 91\n    return s'),'',False,True)
        case('prior-division-before-invalid-memory',base.replace('        total:','        bad: 1 / (argc - 1)\n        total:').replace('work(p,n)','work(1,n)'),'',False,True)
        case('callee-trap-retains-order',base.replace('    return s','    return s / (n - 4)'),'',True,True)
        case('later-trap-retains-first-call',base.replace('        r: r + 1','        bad: 1 / (argc - 1)\n        r: r + 1'),'',True,True)
        fp='''use f64
work x n:
    i: 0
    s: f64_from_i64(0)
    as long as i < n
        s: f64_add(s,x)
        i: i + 1
    return s
main argc argv:
    r: 0
    total: f64_from_i64(0)
    as long as r < 4
        total: f64_add(total,work(bits_of_float(0.1),argc + 9))
        r: r + 1
    print total
'''
        import struct
        v=0.0
        for _ in range(10):v+=0.1
        total=0.0
        for _ in range(4):total+=v
        want=str(struct.unpack('<q',struct.pack('<d',total))[0])+'\n'
        case('floating-operation-order-bits',fp,want,True)
    report=dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),core_sha256=hashlib.sha256(core.encode()).hexdigest(),cases=rows,checks=len(rows),lanes=4,passed=True)
    if a.output:(ROOT/a.output).write_text(json.dumps(report,indent=2)+'\n')
    print(len(rows),'read-only call motion cases x four lanes')
if __name__=='__main__':main()
