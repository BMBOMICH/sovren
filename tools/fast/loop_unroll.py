#!/usr/bin/env python3
"""Counted x2/x4 bodies: exact ordered effects, snapshots, checked traps and SSA."""
import argparse,hashlib,json,resource,struct,subprocess,tempfile
from pathlib import Path
from fixture_source import unsafe_tasks
ROOT=Path(__file__).resolve().parents[2]
def run(cmd,stdin=None):return subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=ROOT,stdin=stdin,capture_output=True,timeout=18)
def signed(v):return (v+(1<<63))%(1<<64)-(1<<63)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--output');a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0));cc=(ROOT/a.compiler).resolve()
    core=(ROOT/'tools/fast/native_core.sov').read_text();rows=[]
    with tempfile.TemporaryDirectory(prefix='sov-unroll-') as td:
        t=Path(td);lanes={'native':cc}
        for name,source in [('disabled',core.replace('UNROLL_PASS: 1','UNROLL_PASS: 0',1)),('ssa',core.replace('SSA_CHECK: 0','SSA_CHECK: 1',1))]:
            src=t/(name+'.sov');src.write_text(source);out=t/name;p=run([cc,src,'-o',out,'--unsafe','--allow-fs']);assert p.returncode==0,(name,p.returncode,p.stderr);lanes[name]=out
        def case(name,source,expected,*,expanded=None,trap=False):
            src=t/(name+'.sov');src.write_text(unsafe_tasks(source));images={}
            for lane,builder in lanes.items():
                out=t/(name+'-'+lane);p=run([builder,src,'-o',out]);assert p.returncode==0,(name,lane,p.returncode,p.stderr);images[lane]=out.read_bytes()
                p=run([out]);assert p.stdout==expected.encode(),(name,lane,p.returncode,p.stdout,expected)
                if trap:assert p.returncode in (-4,-8,132,136),(name,lane,'missing trap',p.returncode)
                else:assert p.returncode==0,(name,lane,p.returncode,p.stderr)
            assert images['native']==images['ssa'],(name,'SSA changed image')
            changed=images['native']!=images['disabled']
            if expanded is not None:assert changed==expanded,(name,'expansion',changed,expanded)
            rows.append(dict(name=name,source_sha256=hashlib.sha256(source.encode()).hexdigest(),expanded=changed,trap=trap,three_lanes_equal=True));print('ok',name,'expanded',changed,flush=True)
        template="""main argc argv:
    x: argc
    i: 0
    as long as i < COUNT
        x: wrap_add(wrap_mul(x,17),i)
        i: i + 1
    print x
    print i
"""
        for n in (0,1,2,3,4,6,8,10,12,15,16,32,66):
            value=1
            for i in range(n):value=signed(value*17+i)
            case('count-'+str(n),template.replace('COUNT',str(n)),str(value)+'\n'+str(n)+'\n',expanded=n>1)
        for bound in (-17,-1,0,1,2,3,4,5,7,9,15,17,31,33):
            source=template.replace('COUNT','bound').replace('    i: 0','    bound: argc + '+str(bound-1)+'\n    i: 0')
            value=1
            for i in range(max(0,bound)):value=signed(value*17+i)
            case('runtime-count-'+str(bound),source,str(value)+'\n'+str(max(0,bound))+'\n',expanded=True)
        source=template.replace('COUNT','bound').replace('    i: 0','    bound: wrap_add(0 - 9223372036854775807,argc - 2)\n    i: 0')
        case('runtime-min-signed-bound',source,'1\n0\n',expanded=True)
        source=template.replace('COUNT','8').replace('    i: 0','    i: argc')
        value=1
        for i in range(1,8):value=signed(value*17+i)
        case('nonzero-origin-retains-loop',source,str(value)+'\n8\n',expanded=False)
        source=template.replace('COUNT','8').replace('        i: i + 1','        i: i + 2')
        value=1
        for i in range(0,8,2):value=signed(value*17+i)
        case('nonunit-step-retains-loop',source,str(value)+'\n8\n',expanded=False)
        source=template.replace('COUNT','bound').replace('    i: 0','    bound: 8\n    i: 0').replace('        i: i + 1','        bound: bound - 1\n        i: i + 1')
        value=1
        for i in range(4):value=signed(value*17+i)
        case('moving-bound-retains-loop',source,str(value)+'\n4\n',expanded=False)
        case('ordered-overlap-memory',"""main:
    p: _sov_alloc(128)
    poke_i64(p,0,2)
    i: 0
    as long as i < 8
        poke_i64(p,(i + 1) * 8,peek_i64(p,i * 8) * 3 + i)
        i: i + 1
    j: 0
    as long as j < 9
        print peek_i64(p,j * 8)
        j: j + 1
""",'2\n6\n19\n59\n180\n544\n1637\n4917\n14758\n',expanded=True)
        case('runtime-ordered-memory-and-odd-tail',"""main argc argv:
    p: _sov_alloc(128)
    poke_i64(p,0,2)
    n: argc + 8
    i: 0
    as long as i < n
        poke_i64(p,(i + 1) * 8,peek_i64(p,i * 8) * 3 + i)
        i: i + 1
    print peek_i64(p,72)
    print i
""",'44282\n9\n',expanded=True)
        case('runtime-tail-checked-trap',"""main argc argv:
    n: argc + 8
    x: 9223372036854775798
    i: 0
    as long as i < n
        x: x + argc + argc
        i: i + 1
    print x
""",'',trap=True,expanded=True)
        case('partial-output-before-checked-trap',"""main argc argv:
    x: 4611686018427387903
    i: 0
    as long as i < 8
        x: x + argc
        x: x * 2
        i: i + 1
    print x
""",'',trap=True,expanded=True)
        case('early-exit-retains-control-flow',template.replace('COUNT','8').replace('        i: i + 1','        i: i + 1\n        if i is 3\n            leave'),'4932\n3\n',expanded=False)
        case('address-taken-retains-loop',template.replace('COUNT','8').replace('    i: 0','    ptr: addr_of x\n    i: 0'),'7003006493\n8\n',expanded=False)
        case('wide-side-table-bound','main argc argv:\n    x: argc\n    i: 0\n    as long as i < 20000000\n        x: x + argc\n        i: i + 1\n    print x\n','20000001\n',expanded=True)
        case('ordered-binary64',"""main:
    x: 4607182418800017408
    i: 0
    as long as i < 8
        x: f64_add(x,4607182418800017408)
        i: i + 1
    print x
""",'4621256167635550208\n',expanded=True)
        source="""map_input:
    return syscall(9,0,4096,3,1,0,0)
main argc argv:
    p: map_input()
    x: 9223372036854775805
    i: 0
    as long as i < 8
        poke_i64(p,i * 8,i + 100)
        x: x + argc
        i: i + 1
    return 0
"""
        src=t/'trap-mapping.sov';src.write_text(unsafe_tasks(source));images={}
        expected=bytearray([0xa5])*4096;struct.pack_into('<qqq',expected,0,100,101,102)
        for lane,builder in lanes.items():
            out=t/('trap-mapping-'+lane);p=run([builder,src,'-o',out]);assert p.returncode==0,(lane,p.stderr);images[lane]=out.read_bytes()
            state=t/'mapping';state.write_bytes(bytes([0xa5])*4096)
            with state.open('r+b') as f:p=run([out],stdin=f)
            assert p.returncode in (-4,132),(lane,p.returncode,p.stderr)
            assert state.read_bytes()==expected,(lane,'stores before trap changed')
        assert images['native']==images['ssa'] and images['native']!=images['disabled']
        rows.append(dict(name='checked-partial-shared-mapping',expanded=True,trap=True,whole_mapping_equal=True,three_lanes_equal=True));print('ok checked-partial-shared-mapping',flush=True)
    report=dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),cases=rows,checks=len(rows),passed=True)
    if a.output:(ROOT/a.output).write_text(json.dumps(report,indent=2)+'\n')
    print(len(rows),'unroll cases x three compiler lanes')
if __name__=='__main__':main()
