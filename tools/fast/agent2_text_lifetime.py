#!/usr/bin/env python3
"""Dead temporary text release: materialization, aliases, observers and loop paths."""
import argparse,hashlib,json,resource,subprocess,tempfile
from pathlib import Path
from cfg import parse_dump as cfg_dump,check_one
from ir_exec import parse_dump
from fixture_source import unsafe_tasks
ROOT=Path(__file__).resolve().parents[2]
def run(cmd):return subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=ROOT,capture_output=True,timeout=18)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--output');a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    cc=ROOT/a.compiler;core=(ROOT/'tools/fast/native_core.sov').read_text();rows=[]
    with tempfile.TemporaryDirectory(prefix='sov-text-life-') as td:
        t=Path(td);lanes={'native':cc}
        for name,source in [('off',core.replace('    ir_body_n: lir_x_textlife(ir_fn_start,ir_body_n)','    ir_body_n: ir_body_n',1).replace('CFG_DUMP: 0','CFG_DUMP: 1',1)),('ssa',core.replace('SSA_CHECK: 0','SSA_CHECK: 1',1)),('dump',core.replace('CFG_DUMP: 0','CFG_DUMP: 1',1))]:
            p=t/(name+'.sov');p.write_text(source);out=t/name;r=run([cc,p,'-o',out,'--unsafe','--allow-fs']);assert r.returncode==0,(name,r.returncode,r.stderr);lanes[name]=out
        def case(name,source,want,released=False,trap=False,args=()):
            p=t/(name+'.sov');p.write_text(unsafe_tasks(source));images={};counts={}
            for lane,builder in lanes.items():
                out=t/(name+'-'+lane);r=run([builder,p,'-o',out]);assert r.returncode==0,(name,lane,'compile',r.returncode,r.stderr)
                if lane in ('off','dump'):
                    dump=r.stdout.decode();counts[lane]=sum(row[0]==41 for task in parse_dump(dump) for row in task[-1])
                    for n,succ,dom,reach in cfg_dump(dump):check_one(n,succ,dom,reach)
                images[lane]=out.read_bytes();r=run([out,*args])
                assert r.stdout==want.encode(),(name,lane,r.returncode,r.stdout,r.stderr)
                assert r.returncode in (-4,-8,132,136) if trap else r.returncode==0,(name,lane,r.returncode,r.stderr)
            assert images['native']==images['ssa']==images['dump'],(name,'diagnostics changed code')
            assert counts['dump']-counts['off']==int(released),(name,'release count',counts,released)
            rows.append(dict(name=name,calls=counts,released=released,source_sha256=hashlib.sha256(source.encode()).hexdigest(),passed=True));print('ok',name,flush=True)
        base='''use string
main argc argv:
    sum: 0
    i: 0
    as long as i < argc + 6
        t: str_cat("hello ", "world!")
        sum: sum + str_len(t)
        i: i + 1
    print sum
'''
        case('repeated-single-use-materialized-text',base,'84\n',True)
        case('runtime-longer-loop',base,'120\n',True,args=('a','b','c'))
        case('zero-trip',base.replace('argc + 6','argc - 1'),'0\n',True)
        case('slow-concat-still-materialized',base.replace('hello ','abcdefghijklmnop'),'154\n',True)
        case('two-consumers-retain-allocation',base.replace('sum + str_len(t)','sum + str_len(t) + str_len(t)'),'168\n')
        case('forwarded-private-alias',base.replace('        sum: sum + str_len(t)','        alias: t\n        sum: sum + str_len(alias)'),'84\n',True)
        case('pointer-comparison-retains',base.replace('        i:','        print t > 0\n        i:',1),'1\n'*7+'84\n')
        case('text-output-retains',base.replace('        i:','        print t\n        i:',1),'hello world!\n'*7+'84\n')
        case('published-pointer-retains','saved: 0\n'+base.replace('        i:','        saved: wrap_add(t,0)\n        i:',1)+'    print str_len(saved)\n','84\n12\n')
        case('metadata-observer-retains',base.replace('        i:','        unused: _sov_span_count()\n        i:',1),'84\n')
        case('indirect-observer-retains','observe:\n    return _sov_span_count()\n'+base.replace('        i:','        unused: observe()\n        i:',1),'84\n')
        case('memory-alias-retains',base.replace('        i:','        print peek_byte(t,0)\n        i:',1),'104\n'*7+'84\n')
        case('repeated-read-inner-loop-retains',base.replace('        sum: sum + str_len(t)','        j: 0\n        as long as j < 3\n            sum: sum + str_len(t)\n            j: j + 1'),'252\n')
        case('conditional-last-use-retains',base.replace('        sum:','        if argc > 0\n            sum:',1),'84\n')
        case('nonentry-task-retains','use string\nmake n:\n    print n\n    t: str_cat("abc","def")\n    return str_len(t) + n\nmain argc argv:\n    print make(argc)\n','1\n7\n')
        case('intervening-trap-preserved',base.replace('        sum:','        x: argc + 9223372036854775807\n        sum:',1),'',False,True)
    result=dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),cases=rows,lanes=4,passed=True)
    if a.output:(ROOT/a.output).write_text(json.dumps(result,indent=2)+'\n')
    print(len(rows),'text lifetime cases x four compiler lanes')
if __name__=='__main__':main()
