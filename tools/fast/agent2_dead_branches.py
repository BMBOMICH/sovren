#!/usr/bin/env python3
"""Constant control-flow specialization, physical tails, effects and CFG/SSA."""
import argparse,hashlib,json,resource,subprocess,tempfile
from pathlib import Path
from cfg import parse_dump as cfg_dump,check_one
from ir_exec import parse_dump
ROOT=Path(__file__).resolve().parents[2]
def run(cmd):return subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=ROOT,capture_output=True,timeout=18)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--output');a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    cc=ROOT/a.compiler;core=(ROOT/'tools/fast/native_core.sov').read_text();rows=[]
    with tempfile.TemporaryDirectory(prefix='sov-dead-branches-') as td:
        t=Path(td);lanes={'native':cc}
        for name,source in [('off',core.replace('  ir_body_n: lir_x_deadbranches(ir_fn_start,ir_body_n)','  ir_body_n: ir_body_n',1).replace('CFG_DUMP: 0','CFG_DUMP: 1',1)),('ssa',core.replace('SSA_CHECK: 0','SSA_CHECK: 1',1)),('dump',core.replace('CFG_DUMP: 0','CFG_DUMP: 1',1))]:
            p=t/(name+'.sov');p.write_text(source);out=t/name;r=run([cc,p,'-o',out,'--unsafe','--allow-fs']);assert r.returncode==0,(name,r.returncode,r.stderr);lanes[name]=out
        def case(name,source,want,pruned=False,trap=False,args=()):
            p=t/(name+'.sov');p.write_text(source);images={};counts={}
            for lane,builder in lanes.items():
                out=t/(name+'-'+lane);r=run([builder,p,'-o',out]);assert r.returncode==0,(name,lane,'compile',r.returncode,r.stderr)
                if lane in ('off','dump'):
                    dump=r.stdout.decode();counts[lane]=sum(len(task[-1]) for task in parse_dump(dump))
                    for n,succ,dom,reach in cfg_dump(dump):check_one(n,succ,dom,reach)
                images[lane]=out.read_bytes();r=run([out,*args])
                assert r.stdout==want.encode(),(name,lane,r.returncode,r.stdout,r.stderr)
                assert r.returncode in (-4,-8,132,136) if trap else r.returncode==0,(name,lane,r.returncode,r.stderr)
            assert images['native']==images['ssa']==images['dump'],(name,'diagnostics changed code')
            if pruned:assert counts['dump']<counts['off'],(name,'no unreachable rows removed',counts)
            rows.append(dict(name=name,rows=counts,source_sha256=hashlib.sha256(source.encode()).hexdigest(),passed=True));print('ok',name,flush=True)
        case('false-arm-effect','''main:
    if 0 is 1
        print 999
    print 7
''','7\n',True)
        case('true-arm-else','''main:
    if 1 is 1
        print 8
    if not
        print 999
    print 9
''','8\n9\n',True)
        case('nested-physical-tails','''main:
    if 1 is 1
        if 0 is 1
            print 999
        if not
            print 11
    if not
        print 998
    print 12
''','11\n12\n',True)
        case('specialized-user-branches','''choose x y:
    if x < 4
        return y + 1
    return y * 7
main argc argv:
    print choose(2,argc)
    print choose(8,argc)
''','2\n7\n')
        case('runtime-condition-retained','''main argc argv:
    if argc > 1
        print 8
    if not
        print 4
    print argc
''','8\n2\n',args=('x',))
        case('zero-loop-dead-trap','''main argc argv:
    i: 0
    as long as 0 is 1
        print argc + 9223372036854775807
        i: i + 1
    print i
''','0\n',True)
        case('runtime-loop-and-constant-inner','''main argc argv:
    i: 0
    as long as i < argc + 4
        if 1 is 1
            print i
        if not
            print 999
        i: i + 1
''','0\n1\n2\n3\n4\n',True)
        case('taken-trap-preserved','''main argc argv:
    if 1 is 1
        print argc + 9223372036854775807
    print 999
''','',True,True)
        case('text-type-marker-and-wrappers','''use string
main:
    unsafe:
        print str_cat("hello", " world")
        print str_len(str_cat("", "abcd"))
''','hello world\n4\n',True)
        case('seven-args-float-and-readonly-data','''use string
choose a b c d e f g:
    if a is 0
        unsafe:
            length: str_len("hello")
        return length + b + c
    return d + e + f + g
main argc argv:
    unsafe:
        print choose(0,argc,3,4,5,6,7)
        print choose(1,argc,3,4,5,6,7)
''','9\n22\n')
    report=dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),lanes=4,cases=rows,passed=True)
    if a.output:(ROOT/a.output).write_text(json.dumps(report,indent=2)+'\n')
    print(len(rows),'dead branch cases x four lanes')
if __name__=='__main__':main()
