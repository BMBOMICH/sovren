#!/usr/bin/env python3
"""Local reload forwarding checked against CFG reaching-store sets."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import resource
import signal
import subprocess
import tempfile

from frontend_schedule import eager_features

from intervals import DEFS
from fixture_source import unsafe_tasks

ROOT = Path('/root/sovren_fast') if Path(__file__).resolve().parent.name != 'fast' else Path(__file__).resolve().parents[2]
MASK = (1<<64)-1
TRACE = '''  print 944
  print task_id
  print cfg_n
  lbt_b: 0
  as long as lbt_b < cfg_n
    print 945
    print lbt_b
    lbt_e: peek_i32(arena + P3_CFG_24576,lbt_b * 4)
    as long as lbt_e is not NONE32
      print peek_i32(arena + P3_CFG_32768,lbt_e * 4)
      lbt_e: peek_i32(arena + P3_CFG_557056,lbt_e * 4)
    print 0 - 1
    lbt_b: lbt_b + 1
  lbt_i: f
  as long as lbt_i < n
    print 946
    print lbt_i
    print peek_i64(ir_base + lbt_i * 16,0)
    print peek_i64(ir_base + lbt_i * 16,8)
    lbt_i: lbt_i + 1
'''


def run(cmd):
    return subprocess.run(list(map(str,cmd)),cwd=ROOT,capture_output=True,timeout=30)


def reference_trace(data):
    nums=iter(map(int,data.split())); tasks=[]; task=None
    while (tag:=next(nums,None)) is not None:
        if tag==944:
            tid,count=next(nums),next(nums)
            task=dict(id=tid,count=count,preds={},rows=[],changes={});tasks.append(task)
        elif tag==945:
            block=next(nums);preds=[]
            while (pred:=next(nums))!=-1:preds.append(pred)
            task['preds'][block]=set(preds)
        elif tag==946:
            row,w0,w1=next(nums),next(nums)&MASK,next(nums)&MASK
            task['rows'].append((row,w0&255,(w0>>24)&0xffffff,(w0>>48)|((w1&255)<<16),(w1>>8)&0xffffff))
        elif tag==947:
            row,value=next(nums),next(nums)
            assert row not in task['changes'],('duplicate rewrite',row)
            task['changes'][row]=value
        else:raise AssertionError(('trace tag',tag))
    checked=0;details=[]
    for task in tasks:
        count=task['count'];preds=task['preds'];by_block={b:[] for b in range(count)}
        assert set(preds)==set(by_block)
        slots=set();definitions={};rows={}
        for row,op,block,d,u0 in task['rows']:
            assert block in by_block
            by_block[block].append((row,op,d,u0));rows[row]=(op,block,d,u0)
            if op in DEFS:definitions[d]=(block,row)
            if op in (26,30):slots.add(d-1)
            if op==27:slots.add(u0-1)
        if any(row[1]==34 for row in task['rows']):
            assert not task['changes'],('address-taken task changed',task['id'])
            details.append(dict(task=task['id'],rewrites=0,address_taken=True));continue
        reachable={0}
        while True:
            new=reachable|{b for b,ps in preds.items() if ps&reachable}
            if new==reachable:break
            reachable=new
        dom={b:({0} if b==0 else set(reachable)) for b in reachable}
        while True:
            change=False
            for block in sorted(reachable-{0}):
                ps=preds[block]&reachable
                value={block}|set.intersection(*(dom[p] for p in ps))
                if value!=dom[block]:dom[block]=value;change=True
            if not change:break
        empty={s:frozenset() for s in slots}
        unknown={s:frozenset({0}) for s in slots}
        incoming={b:dict(empty) for b in by_block};outgoing={b:dict(empty) for b in by_block}
        # Set union over every predecessor: unlike the compiler's linear-region
        # generation map, this includes joins and reaches a loop fixed point.
        for iteration in range(count*len(slots)+count+2):
            changed=False
            for block in range(count):
                state={s:frozenset.union(*(outgoing[p][s] for p in preds[block])) if preds[block] else frozenset() for s in slots}
                if block==0:state={s:state[s]|unknown[s] for s in slots}
                incoming[block]=dict(state)
                for row,op,d,u0 in by_block[block]:
                    if op in (26,30):state[d-1]=frozenset({u0 if op==26 else 0})
                if state!=outgoing[block]:changed=True;outgoing[block]=state
            if not changed:break
        else:raise AssertionError('reference reaching stores did not converge')
        for block in range(count):
            state=dict(incoming[block])
            for row,op,d,u0 in by_block[block]:
                if row in task['changes']:
                    value=task['changes'][row]
                    assert op==27 and state[u0-1]==frozenset({value}),('reaching-store mismatch',task['id'],row,value,state.get(u0-1))
                    definition_block,definition_row=definitions[value]
                    assert block in reachable and definition_block in dom[block],('definition does not dominate load',task['id'],row,value)
                    assert definition_block!=block or definition_row<row,('forward definition',task['id'],row,value)
                    checked+=1
                if op in (26,30):state[d-1]=frozenset({u0 if op==26 else 0})
        details.append(dict(task=task['id'],rewrites=len(task['changes']),address_taken=False))
    return dict(checked_rewrites=checked,tasks=details)


def diagnostic_core(core):
    anchor='lir_x_bforward f n:\n';assert core.count(anchor)==1
    diag=eager_features(core).replace(anchor,anchor+TRACE)
    anchor='                lbf_count: lbf_count + 1\n';assert diag.count(anchor)==1
    diag=diag.replace("lir_x_bforward f n:","source_bforward f n:").replace("lir_x_bforward(","source_bforward(")
    return diag.replace(anchor,'                print 947\n                print lbf_i\n                print lbf_value\n'+anchor)


def mutation_probe(compiler,directory,core):
    mutations=[
        ('lost-cfg-reset','if lbf_keep is 0','if lbf_keep is 2',
         'main argc argv:\n    x: argc\n    if argc is 1\n        x: 71\n    if not\n        x: 83\n    print x\n',
         'reaching-store mismatch'),
        ('lost-address-bailout','if band(peek_i64(ir_base + lbf_i * 16,0),255) is IROP_LEA_LOC','if 0 is 1',
         'main argc argv:\n    x: argc\n    p: addr_of x\n    x: x + 1\n    poke_i64(p,0,99)\n    print x\n',
         'address-taken task changed'),
        ('raw-param-as-value','if lbf_op is IROP_ST_LOC\n','if lbf_op is IROP_ST_LOC or lbf_op is IROP_PARAM\n',
         'f a b c:\n    print a\n    print b\n    print c\nmain argc argv:\n    f(argc,7,9)\n',
         'reaching-store mismatch'),
    ]
    rows=[]
    for name,old,new,fixture,want in mutations:
        assert core.count(old)==1,(name,'mutation target')
        source=diagnostic_core(core.replace(old,new))
        src=directory/(name+'.sov');src.write_text(source);cc=directory/name
        p=run([compiler,src,'-o',cc,'--unsafe','--allow-fs'])
        assert p.returncode==0,(name,'mutant build',p.returncode,p.stderr[-300:])
        src=directory/(name+'-fixture.sov');src.write_text(unsafe_tasks(fixture))
        p=run([cc,src,'-o',directory/(name+'-fixture')])
        assert p.returncode==0,(name,'fixture compile',p.returncode,p.stderr[-300:])
        try:
            reference_trace(p.stdout)
        except AssertionError as exc:
            assert want in str(exc),(name,'unexpected rejection',str(exc))
            rows.append(dict(name=name,rejected=True,reason=str(exc)))
        else:
            raise AssertionError(('mutant survived',name))
        print('rejected',name,flush=True)
    return rows


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--output');a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    compiler=ROOT/a.compiler;core=(ROOT/'tools/fast/native_core.sov').read_text();rows=[]
    with tempfile.TemporaryDirectory(prefix='sov-block-forward-',dir=os.environ.get('TMPDIR')) as td:
        t=Path(td);diag=diagnostic_core(core)
        call='dummy: lir_x_bforward(ir_fn_start,ir_body_n)'
        sites=[line for line in core.splitlines(keepends=True) if line.strip()==call]
        assert len(sites)==3, sites
        off=core
        for line in sites:
            off=off.replace('\n'+line,'\n')
        compilers={'normal':compiler}
        for lane,source in [('trace',diag),('SSA',core.replace('SSA_CHECK: 0','SSA_CHECK: 1',1)),('off',off)]:
            src=t/(lane+'.sov');src.write_text(source);out=t/lane
            p=run([compiler,src,'-o',out,'--unsafe','--allow-fs']);assert p.returncode==0,(lane,p.returncode,p.stderr[-300:])
            compilers[lane]=out

        def case(name,source,want=b'',argv=(),trap=False,first_min=0,first_exact=None):
            src=t/(name+'.sov');src.write_text(unsafe_tasks(source));images={};proof=None
            for lane,cc in compilers.items():
                out=t/(name+'.'+lane);p=run([cc,src,'-o',out]);assert p.returncode==0,(name,lane,p.returncode,p.stderr[-300:])
                images[lane]=out.read_bytes()
                if lane=='trace':proof=reference_trace(p.stdout)
                if lane not in ('normal','off'):continue
                p=run([out,*argv])
                if trap:assert p.returncode in (-signal.SIGILL,-signal.SIGFPE),(name,lane,p.returncode,p.stdout)
                else:assert p.returncode==0 and p.stdout==want,(name,lane,p.returncode,p.stdout[:300],want[:300])
            assert images['normal']==images['trace']==images['SSA'],(name,'image mismatch')
            first=proof['tasks'][0]['rewrites'];assert first>=first_min,(name,'missing reload forwarding',first,first_min)
            if first_exact is not None:assert first==first_exact,(name,'unexpected forwarding',first,first_exact)
            rows.append(dict(name=name,source_sha256=hashlib.sha256(source.encode()).hexdigest(),image_sha256=hashlib.sha256(images['normal']).hexdigest(),disabled_image_sha256=hashlib.sha256(images['off']).hexdigest(),proof=proof,passed=True))
            print('ok',name,proof['checked_rewrites'],'reference-checked rewrites',flush=True)

        case('same-block-store-chain','main argc argv:\n    x: argc\n    print x\n    x: x + 1\n    print x\n    x: x + 2\n    print x\n',b'1\n2\n4\n',first_min=2)
        case('preserve-loaded-snapshot','main argc argv:\n    x: argc\n    old: x\n    x: x + 5\n    print old\n    print x\n',b'1\n6\n',first_min=1)
        branch='main argc argv:\n    x: argc\n    if argc is 1\n        x: 71\n    if not\n        x: 83\n    print x\n    x: x + 2\n    print x\n'
        case('join-true',branch,b'71\n73\n',first_min=1)
        case('join-false',branch,b'83\n85\n',argv=('extra',),first_min=1)
        one='main argc argv:\n    x: argc\n    if argc is 1\n        x: 71\n    print x\n    x: x + 2\n    print x\n'
        case('one-arm-join-true',one,b'71\n73\n',first_min=1)
        case('one-arm-join-false',one,b'2\n4\n',argv=('extra',),first_min=1)
        loop='f n:\n    x: 0\n    i: 0\n    as long as i < n\n        x: x + i\n        print x\n        i: i + 1\n    print x\nmain:\n    f(5)\n'
        case('back-edge-retains-current-value',loop,b'0\n1\n3\n6\n10\n10\n',first_min=1)
        case('zero-loop-preserves-entry',loop.replace('f(5)','f(0)'),b'0\n')
        nested='f n:\n    x: 0\n    i: 0\n    as long as i < 3\n        j: 0\n        as long as j < n\n            x: x + i + j\n            print x\n            j: j + 1\n        i: i + 1\n    print x\nmain:\n    f(2)\n'
        case('nested-loop',nested,b'0\n1\n2\n4\n6\n9\n9\n',first_min=1)
        case('address-taken-no-forward','main argc argv:\n    x: argc\n    p: addr_of x\n    old: x\n    poke_i64(p,0,99)\n    print old\n    print x\n    x: x + 3\n    print x\n',b'1\n99\n102\n',first_exact=0)
        case('raw-param-slot','f x:\n    print x\n    x: x + 7\n    print x\nmain argc argv:\n    f(argc)\n',b'1\n8\n',first_min=1)
        case('call-preserves-snapshot','call p:\n    poke_i64(p,0,99)\n    return 0\nf p:\n    x: peek_i64(p,0)\n    x: x + 3\n    call(p)\n    print x\n    print peek_i64(p,0)\nmain:\n    p: _sov_alloc(8)\n    poke_i64(p,0,7)\n    f(p)\n',b'10\n99\n')
        for op,expression,x,y in [(16,'x + y',9223372036854775807,1),(17,'x - y',-9223372036854775807,2),(18,'x * y',9223372036854775807,2)]:
            lit=str(x) if x>=0 else '(0 - '+str(-x)+')'
            source='f p:\n    x: peek_i64(p,0)\n    y: peek_i64(p,8)\n    x: '+expression+'\n    print x\nmain:\n    p: _sov_alloc(16)\n    poke_i64(p,0,'+lit+')\n    poke_i64(p,8,'+str(y)+')\n    f(p)\n'
            case('checked-trap-'+str(op),source,trap=True,first_min=1)
        case('goose-blur',(ROOT/'tests/goose/blur.sov').read_text(),b'8140433\n',first_min=2)
        mutants=mutation_probe(compiler,t,core)
    result=dict(compiler_sha256=hashlib.sha256(compiler.read_bytes()).hexdigest(),cases=rows,mutants=mutants,passed=True)
    if a.output:(ROOT/a.output).write_text(json.dumps(result,indent=2)+'\n')
    print(f'{len(rows)}/{len(rows)} reload-forwarding fixtures; CFG reaching-store and dominance reference')


if __name__=='__main__':main()
