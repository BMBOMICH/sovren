#!/usr/bin/env python3
"""Immutable value copies: semantic operands, snapshots, metadata and SSA."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import resource
import signal
import subprocess
import tempfile
from fixture_source import unsafe_tasks

ROOT=Path(__file__).resolve().parents[2] if Path(__file__).resolve().parent.name=='fast' else Path('/root/sovren_fast')
MASK=(1<<64)-1

def run(cmd):
    return subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=ROOT,capture_output=True,timeout=18)

def reference_trace(output):
    nums=iter(map(int,output.split()));aliases={};rows=0;changes=0;arguments=0;seen_ops=set()
    current=None;expected_args=0;seen_args=0
    def finish():
        assert seen_args==expected_args,('argument count',current,seen_args,expected_args)
    while (tag:=next(nums,None)) is not None:
        if tag==953:
            finish(); task,top=next(nums),next(nums)
            aliases={};current=None;expected_args=seen_args=0
        elif tag==954:
            finish();row,w0,old,new=[next(nums)&MASK for _ in range(4)]
            op=w0&255;d=(w0>>48)|((old&255)<<16)
            a=(old>>8)&0xffffff;b=(old>>32)&0xffffff
            # Independent, explicit semantics; every unlisted field is metadata.
            reads=3 if 3<=op<=24 or 48<=op<=52 or op in (56,57) else 0
            if op in (25,26,28,36,37,38,53,54,55,59,60):reads=1
            if op==39:reads=2
            want=old
            if reads&1:
                value=aliases.get(a,a)
                want=(want&~(0xffffff<<8))|(value<<8)
                changes+=value!=a
                a=value
            if reads&2:
                value=aliases.get(b,b)
                want=(want&~(0xffffff<<32))|(value<<32)
                changes+=value!=b
            assert new==want,('row rewrite',task,row,op,old,new,want)
            if op==36 and 0<d<=top:aliases[d]=a
            current=row;expected_args=0
            if op in (41,46,47):expected_args=(((old>>32)&0xffffff)-1)&15
            seen_args=0;rows+=1;seen_ops.add(op)
        elif tag==955:
            row,node,old,new=[next(nums) for _ in range(4)]
            assert row==current and 0<=node<65536,('chain metadata',row,current,node)
            assert new==aliases.get(old,old),('argument rewrite',task,row,node,old,new,aliases.get(old,old))
            arguments+=1;seen_args+=1;changes+=old!=new
        else:raise AssertionError(('trace tag',tag))
    finish()
    return dict(rows=rows,arguments=arguments,rewritten_reads=changes,opcodes=sorted(seen_ops))

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--output');args=ap.parse_args()
    cc=ROOT/args.compiler
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    rows=[]
    with tempfile.TemporaryDirectory(prefix='sov-copies-',dir=os.environ.get('TMPDIR')) as td:
        t=Path(td);core=(ROOT/'tools/fast/native_core.sov').read_text()
        call='dummy: lir_x_copies(ir_fn_start,ir_body_n)'
        calls=[line for line in core.splitlines(keepends=True) if line.strip()==call]
        assert len(calls)==3, calls
        off=core
        for line in calls:
            off=off.replace('\n'+line,'\n')
        diag=core
        edits=[('lir_x_copies f n:\n','lir_x_copies f n:\n  print 953\n  print task_id\n  print ir_vn + 1\n'),
               ('    poke_i64(lcp_p,8,lcp_w1)\n','    print 954\n    print lcp_i\n    print lcp_w0\n    print peek_i64(lcp_p,8)\n    print lcp_w1\n    poke_i64(lcp_p,8,lcp_w1)\n'),
               ('        lcp_k: peek_i32(arena + IR_ARG_PV,lcp_k * 4) - 1\n','        print 955\n        print lcp_i\n        print lcp_k\n        print lcp_v\n        print peek_i32(arena + IR_ARG_AT,lcp_k * 4) + 1\n        lcp_k: peek_i32(arena + IR_ARG_PV,lcp_k * 4) - 1\n')]
        for old,new in edits:
            assert diag.count(old)==1,old
            diag=diag.replace(old,new)
        # The native dispatcher intentionally replaces lir_x_copies. Give the
        # source trace its own entry so those statements execute. Normal still
        # runs the native pass, with exact complete image equality below; the
        # separate compiler_passes oracle also compares every native state byte.
        diag=diag.replace('lir_x_copies f n:', 'trace_x_copies f n:')
        diag=diag.replace('lir_x_copies(', 'trace_x_copies(')
        compilers={'normal':cc}
        for label,source in [('trace',diag),('SSA',core.replace('SSA_CHECK: 0','SSA_CHECK: 1',1)),('off',off)]:
            src=t/(label+'.sov');src.write_text(source);out=t/label
            p=run([cc,src,'-o',out,'--unsafe','--allow-fs'])
            assert p.returncode==0,(label,'compiler build',p.returncode,p.stderr)
            compilers[label]=out

        def case(name,source,expected=b'',*,argv=(),trap=False,minimum=0):
            src=t/(name+'.sov');src.write_text(unsafe_tasks(source));images={};trace=None
            for lane,compiler in compilers.items():
                out=t/(name+'.'+lane);p=run([compiler,src,'-o',out])
                assert p.returncode==0,(name,lane,'compile',p.returncode,p.stderr)
                images[lane]=out.read_bytes()
                if lane=='trace':trace=reference_trace(p.stdout)
                p=run([out,*argv])
                if trap:
                    assert p.returncode in (-signal.SIGILL,-signal.SIGFPE),(name,lane,'trap',p.returncode,p.stdout)
                else:
                    assert p.returncode==0 and p.stdout==expected,(name,lane,p.returncode,p.stdout,expected,p.stderr)
            assert images['normal']==images['trace']==images['SSA'],(name,'image mismatch')
            assert trace['rewritten_reads']>=minimum,(name,'missing propagation',trace)
            rows.append(dict(name=name,source_sha256=hashlib.sha256(source.encode()).hexdigest(),
                             image_sha256=hashlib.sha256(images['normal']).hexdigest(),
                             disabled_image_sha256=hashlib.sha256(images['off']).hexdigest(),trace=trace,passed=True))
            print('ok',name,trace['rewritten_reads'],'reads;',trace['rows'],'reference rows',flush=True)

        chain=['main argc argv:','    root: argc + 7']
        chain += [f'    a{i}: '+('root' if i==0 else f'a{i-1}') for i in range(64)]
        chain += ['    print a63','    print root']
        case('chain-64','\n'.join(chain)+'\n',b'8\n8\n',minimum=60)
        case('slot-snapshot','main argc argv:\n    x: argc\n    saved: x\n    a: saved\n    x: x + 9\n    print a\n    print x\n',b'1\n10\n',minimum=1)
        branch='main argc argv:\n    x: argc + 7\n    alias: x\n    if argc is 1\n        print alias\n    if not\n        print alias + 3\n    print x\n'
        case('branch-first',branch,b'8\n8\n',minimum=1)
        case('branch-second',branch,b'12\n9\n',argv=('extra',),minimum=1)
        call='sink a b c d e f g:\n    print a\n    print b\n    print c\n    print d\n    print e\n    print f\n    print g\n    return 0\nmain argc argv:\n    x: argc + 6\n    a: x\n    b: a\n    sink(a,b,a,b,a,b,a)\n    print x\n'
        case('seven-call-arguments',call,b'7\n'*8,minimum=7)
        nested='main argc argv:\n    seed: argc + 2\n    alias: seed\n    i: 0\n    s: 0\n    as long as i < 8\n        j: 0\n        as long as j < 7\n            s: s + alias\n            j: j + 1\n        i: i + 1\n    print s\n    print alias\n'
        case('nested-loop-snapshot',nested,b'168\n3\n',minimum=1)
        counter='main argc argv:\n    i: argc\n    saved: i\n    as long as i < 6\n        print saved\n        i: i + 1\n    print saved\n    print i\n'
        case('counter-snapshot',counter,b'1\n'*6+b'6\n')
        memory='main:\n    p: _sov_alloc(16)\n    q: p\n    poke_i64(q,0,7)\n    saved: peek_i64(q,0)\n    a: saved\n    poke_i64(p,0,99)\n    poke_i64(q,8,a)\n    print a\n    print peek_i64(p,0)\n    print peek_i64(p,8)\n    _sov_free(p)\n'
        case('memory-snapshot',memory,b'7\n99\n7\n',minimum=2)
        bounds='main argc argv:\n    p: _sov_slice_new(16)\n    q: p\n    i: argc - 1\n    alias: i\n    bounds_poke(p,0,2,42)\n    print bounds_i64(q,alias,1)\n    _sov_slice_free(p)\n'
        case('bounded-chain',bounds,b'42\n',minimum=1)
        case('bounded-chain-trap',bounds,argv=('extra',),trap=True,minimum=1)
        floating='use f64\nmain argc argv:\n    x: f64_from_i64(argc + 3)\n    a: x\n    b: a\n    print f64_to_i64(f64_add(a,b))\n    print f64_to_i64(f64_sqrt(b))\n    print f64_lt(a,f64_add(b,b))\n'
        case('float-operands',floating,b'8\n2\n1\n',minimum=1)
        literal='main argc argv:\n    x: argc + 3\n    a: x\n    print "literal metadata"\n    print a\n    print "second offset"\n    print x\n'
        case('literal-write-metadata',literal,b'literal metadata\n4\nsecond offset\n4\n',minimum=1)
        address='main argc argv:\n    x: argc + 2\n    p: addr_of x\n    saved: x\n    alias: saved\n    poke_i64(p,0,19)\n    print alias\n    print x\n'
        case('address-taken-snapshot',address,b'3\n19\n')
        overflow='main argc argv:\n    x: argc\n    a: x\n    unused: a * 9223372036854775807 + 1\n    print 42\n'
        case('checked-trap-retained',overflow,trap=True,minimum=1)
        for count in (0,1,3,9):
            source=f'main argc argv:\n    x: argc + 7\n    a: x\n    i: 0\n    as long as i < {count}\n        print a\n        i: i + 1\n    print x\n'
            case('loop-count-'+str(count),source,b'8\n'*(count+1))
    result=dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),cases=rows,passed=True)
    if args.output:(ROOT/args.output).write_text(json.dumps(result,indent=2)+'\n')
    print(f'{len(rows)}/{len(rows)} copy-propagation fixtures; normal/trace/SSA images identical; disabled lane equivalent')

if __name__=='__main__':main()
