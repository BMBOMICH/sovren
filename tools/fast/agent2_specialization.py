#!/usr/bin/env python3
"""Bounded nonescaping i64 records: native scalar replacement versus a pass-off lane.

Fresh compilers and images, exact output/exit parity, structural expansion checks,
SSA/CFG verification, 15-second children, a 1-GiB cap and temporary cleanup.
"""
import argparse,hashlib,json,os,resource,subprocess,tempfile
from pathlib import Path
from fixture_source import unsafe_tasks
ROOT=Path(__file__).resolve().parents[2]
def run(cmd):
    return subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=ROOT,capture_output=True,timeout=18)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--output');a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    cc=(ROOT/a.compiler).resolve();core=(ROOT/'tools/fast/native_core.sov').read_text();rows=[]
    with tempfile.TemporaryDirectory(prefix='sov-record-') as td:
        t=Path(td);lanes={'native':cc}
        for lane,source in [('disabled',core.replace('ESCAPE_PASS: 1','ESCAPE_PASS: 0',1)),('ssa',core.replace('SSA_CHECK: 0','SSA_CHECK: 1',1)),('dump',core.replace('CFG_DUMP: 0','CFG_DUMP: 1',1))]:
            src=t/(lane+'.sov');src.write_text(source);out=t/lane
            p=run([cc,src,'-o',out,'--unsafe','--allow-fs']);assert p.returncode==0,(lane,p.returncode,p.stderr)
            lanes[lane]=out
        def case(name,source,want,expanded,trap=False):
            src=t/(name+'.sov');src.write_text(unsafe_tasks(source));images={}
            for lane,builder in lanes.items():
                out=t/(name+'-'+lane);p=run([builder,src,'-o',out]);assert p.returncode==0,(name,lane,'compile',p.returncode,p.stderr)
                images[lane]=out.read_bytes();p=run([out])
                assert p.stdout==want.encode(),(name,lane,p.returncode,p.stdout)
                assert p.returncode in (-4,-8,132,136) if trap else p.returncode==0,(name,lane,p.returncode,p.stderr)
            assert images['native']==images['ssa']==images['dump'],(name,'verification changed emitted bytes')
            assert (images['native']!=images['disabled'])==expanded,(name,'scalar replacement',expanded)
            rows.append(dict(name=name,source_sha256=hashlib.sha256(source.encode()).hexdigest(),scalar_replaced=expanded,trap=trap,passed=True))
            print('ok',name,flush=True)
        base='main argc argv:\n    p: _sov_alloc(32)\n    poke_i64(p,0,argc)\n    poke_i64(p,8,argc + 10)\n    poke_i64(p,16,argc + 20)\n    print peek_i64(p,0) + peek_i64(p,8) + peek_i64(p,16)\n'
        case('three-field-record',base,'33\n',True)
        case('repeated-stores-preserve-snapshots',base.replace('    print peek_i64','    old: peek_i64(p,8)\n    poke_i64(p,8,100)\n    print old\n    print peek_i64',1),'11\n122\n',True)
        case('largest-bounded-record',base.replace('_sov_alloc(32)','_sov_alloc(256)').replace('p,16','p,248'),'33\n',True)
        case('multiple-allocations-retain-address-spacing',base.replace('    print peek_i64','    q: _sov_alloc(8)\n    poke_i64(q,0,77)\n    print peek_i64(q,0)\n    print peek_i64',1),'77\n33\n',False)
        # Current span-registry ABI excludes the primary bump reservation.
        # Exact auxiliary counts and identical pass-off images remain required.
        case('indirect-heap-registry-observer-retains-allocation','observe:\n    return _sov_span_count()\n'+base+'    print observe()\n','33\n1\n',False)
        case('opaque-syscall-retains-allocation',base+'    unused: syscall(39,0,0,0,0,0,0)\n','33\n',False)
        case('closed-entry-promotes-callee-record','record x:\n    p: _sov_alloc(32)\n    poke_i64(p,0,x + 32)\n    return peek_i64(p,0)\nmain argc argv:\n    print record(argc)\n','33\n',True)
        helper='record x:\n    p: _sov_alloc(32)\n    poke_i64(p,0,x + 32)\n    return peek_i64(p,0)\n'
        entry='main argc argv:\n    print record(argc)\n'
        case('callee-record-then-metadata-observer',helper+entry+'    print _sov_span_count()\n','33\n1\n',False)
        case('callee-record-after-metadata-observer',helper+entry.replace('    print record','    print _sov_span_count()\n    print record'),'0\n33\n',False)
        case('callee-record-unrelated-heap-observer',helper+entry+'    q: _sov_alloc(8)\n    poke_i64(q,0,77)\n    print peek_i64(q,0)\n','33\n77\n',False)
        case('callee-record-opaque-observer',helper+entry+'    unused: syscall(39,0,0,0,0,0,0)\n','33\n',False)
        case('callee-record-two-calls',helper+entry+'    print record(2)\n','33\n34\n',False)
        # Raw wrappers have no managed arena retirement. The unpromoted
        # auxiliary allocation remains registered after either wrapper returns.
        case('callee-record-in-nonentry',helper+'wrap x:\n    return record(x)\nmain argc argv:\n    print wrap(argc)\n    print _sov_span_count()\n','33\n1\n',False)
        case('callee-record-branch',helper.replace('    return peek_i64','    if x > 1\n        poke_i64(p,0,77)\n    return peek_i64')+entry,'33\n',True)
        case('callee-record-loop',helper.replace('    return peek_i64','    i: 0\n    as long as i < x + 3\n        poke_i64(p,0,peek_i64(p,0) + i)\n        i: i + 1\n    return peek_i64')+entry,'39\n',True)
        case('fallback-entry-retains-heap',base.replace('main argc argv:','#~\nlaunch argc argv:'),'33\n',False)
        case('marked-task-does-not-override-named-main','#~\nlaunch:\n    return 17\n'+base,'33\n',True)
        case('earlier-call-retains-allocator-state','observe:\n    return _sov_span_count()\n'+base.replace('    p:','    prior: observe()\n    p:',1)+'    print prior\n','33\n0\n',False)
        case('variable-offset-retains-heap',base.replace('poke_i64(p,8,','poke_i64(p,argc * 8,'),'33\n',False)
        case('pointer-observation-retains-heap',base+'    print p > 0\n','33\n1\n',False)
        case('byte-alias-retains-heap',base.replace('    print peek_i64','    poke_byte(p,0,9)\n    print peek_i64',1),'41\n',False)
        case('wide-allocation-retains-heap',base.replace('_sov_alloc(32)','_sov_alloc(264)'),'33\n',False)
        case('checked-trap-retains-allocation','main:\n    p: _sov_slice_new(32)\n    print bounds_i64(p,4,4)\n','',False,True)
        case('initialized-record-crosses-branch',base.replace('    print peek_i64','    if argc > 0\n        print peek_i64',1),'33\n',True)
        case('both-arms-initialize',"""main argc argv:
    p: _sov_alloc(16)
    if argc > 1
        poke_i64(p,0,3)
    if not
        poke_i64(p,0,7)
    print peek_i64(p,0)
""",'7\n',True)
        case('one-arm-does-not-initialize',"""main argc argv:
    p: _sov_alloc(16)
    if argc > 1
        poke_i64(p,0,3)
    print peek_i64(p,0)
""",'0\n',False)
        case('initialized-loop-carried-field',"""main argc argv:
    p: _sov_alloc(16)
    poke_i64(p,0,1)
    i: 0
    as long as i < argc + 4
        poke_i64(p,0,peek_i64(p,0) + i)
        i: i + 1
    print peek_i64(p,0)
""",'11\n',True)
        case('zero-trip-does-not-initialize',"""main argc argv:
    p: _sov_alloc(16)
    i: 0
    as long as i < argc - 1
        poke_i64(p,0,7)
        i: i + 1
    print peek_i64(p,0)
""",'0\n',False)
        case('loop-allocation-starts-new-object',"""main argc argv:
    i: 0
    total: 0
    as long as i < argc + 2
        p: _sov_alloc(16)
        poke_i64(p,0,i)
        total: total + peek_i64(p,0)
        i: i + 1
    print total
""",'3\n',True)
        case('new-loop-object-does-not-inherit-field',"""main argc argv:
    i: 0
    total: 0
    as long as i < argc + 2
        p: _sov_alloc(16)
        if i > 0
            poke_i64(p,0,i)
        total: total + peek_i64(p,0)
        i: i + 1
    print total
""",'3\n',False)
    result=dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),cases=rows,lanes=4,passed=True)
    if a.output:(ROOT/a.output).write_text(json.dumps(result,indent=2)+'\n')
    print(len(rows),'record cases x four compiler lanes')
if __name__=='__main__':main()
