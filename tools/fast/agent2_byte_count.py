#!/usr/bin/env python3
"""Byte predicate reduction: scalar oracle, checked tails and rejected effects."""
import argparse,hashlib,json,resource,subprocess,sys,tempfile
from pathlib import Path
from fixture_source import unsafe_tasks
ROOT=Path(__file__).resolve().parents[2]
def run(cmd):return subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=ROOT,capture_output=True,timeout=18)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--output');a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    cc=ROOT/a.compiler;core=(ROOT/'tools/fast/native_core.sov').read_text();rows=[]
    with tempfile.TemporaryDirectory(prefix='sov-byte-count-') as td:
        t=Path(td);lanes={'native':cc}
        for lane,source in [('off',core.replace('  if lir_x_vec_byte(head,n) > 0','  if 0 > 0',1)),('ssa',core.replace('SSA_CHECK: 0','SSA_CHECK: 1',1)),('dump',core.replace('CFG_DUMP: 0','CFG_DUMP: 1',1))]:
            p=t/(lane+'.sov');p.write_text(source);out=t/lane;r=run([cc,p,'-o',out,'--unsafe','--allow-fs']);assert r.returncode==0,(lane,r.returncode,r.stderr);lanes[lane]=out
        def case(name,source,want,vector=False,trap=False):
            src=t/(name+'.sov');src.write_text(source);images={}
            for lane,builder in lanes.items():
                out=t/(name+'-'+lane);r=run([builder,src,'-o',out]);assert r.returncode==0,(name,lane,'compile',r.returncode,r.stderr)
                images[lane]=out.read_bytes();r=run([out])
                assert r.stdout==want.encode(),(name,lane,r.returncode,r.stdout,r.stderr)
                assert r.returncode in (-4,-8,132,136) if trap else r.returncode==0,(name,lane,r.returncode,r.stderr)
            assert images['native']==images['ssa']==images['dump'],(name,'diagnostic drift')
            assert (images['native']!=images['off'])==vector,(name,'vector selection',vector)
            rows.append(dict(name=name,source_sha256=hashlib.sha256(source.encode()).hexdigest(),vectorized=vector,trap=trap,passed=True));print('ok',name,flush=True)
        loop="""count p n start:
    c: 0
    i: start
    as long as i < n
        unsafe:
            byte: peek_byte(p,i)
        if byte is 10
            c: c + 1
        i: i + 1
    return c
"""
        source=loop+"""main argc argv:
    unsafe:
        p: _sov_alloc(4096)
        i: 0
        as long as i < 4096
            poke_byte(p,i,band(i,255))
            i: i + 1
        i: 0
        as long as i < 130
            print count(p,i,argc - 1)
            i: i + 1
        print count(p,4096,argc)
"""
        want=''.join(str(sum((j&255)==10 for j in range(n)))+'\n' for n in range(130))+'16\n'
        case('runtime-zero-short-odd-and-many-vectors',source,want,True)
        want_ne=''.join(str(sum((j&255)!=10 for j in range(n)))+'\n' for n in range(130))+'4079\n'
        case('not-equal-and-nonzero-origin',source.replace(' is 10',' is not 10'),want_ne,True)
        case('commuted-byte-predicate',source.replace('byte is 10','10 is byte'),want,True)
        guard=loop+"""main argc argv:
    unsafe:
        p: syscall(9,0,12288,3,34,0 - 1,0)
        unused: syscall(10,p,4096,0,0,0,0)
        unused: syscall(10,p + 8192,4096,0,0,0,0)
        i: 0
        as long as i < 4096
            poke_byte(p + 4096,i,10)
            i: i + 1
        print count(p + 8192 - 127,127,argc - 1)
        print count(p + 8192,0,argc - 1)
        unused: syscall(11,p,12288,0,0,0,0)
"""
        case('guard-pages-exact-end-and-zero-no-read',guard,'127\n0\n',True)
        base=loop+"""main argc argv:
    unsafe:
        p: _sov_alloc(128)
        i: 0
        as long as i < 128
            poke_byte(p,i,10)
            i: i + 1
        print count(p,argc + 64,0)
"""
        case('literal-zero-trip',base.replace('argc + 64','0'),'0\n',True)
        case('negative-bound',base.replace('argc + 64','0 - argc'),'0\n',True)
        case('overflow-falls-back-to-original-trap',base.replace('c: 0','c: 9223372036854775806'),'',True,True)
        case('negative-accumulator',base.replace('c: 0','c: 0 - 100'),'-35\n',True)
        case('float-local-survives-prefix',base.replace('    c: 0','    f: 1.25\n    c: 0').replace('    return c','    print f + 2.0\n    return c'),'4614500768194494464\n65\n',True)
        case('extra-observable-memory-store',base.replace('        i: i + 1\n    return','        unsafe:\n            poke_byte(p,127,3)\n        i: i + 1\n    return'),'65\n',False)
        case('extra-unused-checked-trap',base.replace('        i: i + 1\n    return','        unused: 9223372036854775807 + i\n        i: i + 1\n    return'),'',False,True)
        case('extra-counter-update',base.replace('        i: i + 1\n    return','        c: c + 1\n        i: i + 1\n    return'),'130\n',False)
        case('byte-constant-outside-range',base.replace(' is 10',' is 256'),'0\n',False)
        case('nonunit-induction',base.replace('        i: i + 1\n    return','        i: i + 2\n    return'),'33\n',False)
        case('changing-bound',base.replace('        i: i + 1\n    return','        n: n - 1\n        i: i + 1\n    return'),'33\n',False)
        dense=loop+"""main argc argv:
    p: _sov_alloc(1048592)
    i: 0
    as long as i < 1048592
        poke_byte(p,i,10)
        i: i + 1
    i: 0
    as long as i < 32
        print count(p + i,1048576 - i,argc - 1)
        i: i + 1
"""
        case('dense-large-lane-sums-and-all-alignments',unsafe_tasks(dense),''.join(str(1048576-i)+'\n' for i in range(32)),True)
        case('dense-large-negative-initial-accumulator',unsafe_tasks(dense).replace('c: 0','c: 0 - 9223372036854775807'),''.join(str(-9223372036854775807+1048576-i)+'\n' for i in range(32)),True)
        case('dense-large-ne-and-runtime-start',unsafe_tasks(dense).replace(' is 10',' is not 10'),'0\n'*32,True)
        runtime_report=t/'runtime-byte-count.json'
        subprocess.run([sys.executable,'-B',ROOT/'tools/fast/runtime_byte_count.py',
                        '--compiler',cc,'--output',runtime_report],
                       cwd=ROOT,check=True,timeout=90)
        runtime=json.loads(runtime_report.read_text())
    result=dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),lanes=4,cases=rows,runtime=runtime,passed=True)
    if a.output:(ROOT/a.output).write_text(json.dumps(result,indent=2)+'\n')
    print(len(rows),'byte-count cases x four lanes')
if __name__=='__main__':main()
