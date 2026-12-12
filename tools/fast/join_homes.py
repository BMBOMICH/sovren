#!/usr/bin/env python3
"""Short mutable local homes: independent dominance/lifetime proof and semantics."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import resource
import re
import signal
import subprocess
import tempfile

from frontend_schedule import eager_features

from intervals import DEFS, reference
from fixture_source import unsafe_tasks

ROOT=Path(__file__).resolve().parents[2] if Path(__file__).resolve().parent.name=='fast' else Path('/root/sovren_fast')
MASK=(1<<64)-1
CALLS={28,41,58,59,60}
TRACE='''  print 951
  print task_id
  print f
  print n
  print ir_vn + 1
  print ir_lab_base
  print cfg_n
  ljt_b: 0
  as long as ljt_b < cfg_n
    print 952
    print ljt_b
    ljt_e: peek_i32(arena + P3_CFG_24576,ljt_b * 4)
    as long as ljt_e is not NONE32
      print peek_i32(arena + P3_CFG_32768,ljt_e * 4)
      ljt_e: peek_i32(arena + P3_CFG_557056,ljt_e * 4)
    print 0 - 1
    ljt_b: ljt_b + 1
  ljt_i: f
  as long as ljt_i < n
    ljt_p: ir_base + ljt_i * 16
    ljt_w0: peek_i64(ljt_p,0)
    ljt_w1: peek_i64(ljt_p,8)
    ljt_op: band(ljt_w0,255)
    print 953
    print ljt_i
    print ljt_w0
    print ljt_w1
    if ljt_op is IROP_CALL or ljt_op is IROP_MEM_LD or ljt_op is IROP_MEM_ST
      ljt_pk: band(bshr(ljt_w1,32),16777215) - 1
      ljt_k: bshr(ljt_pk,4)
      ljt_j: 0
      as long as ljt_j < band(ljt_pk,15)
        print 954
        print ljt_i
        print peek_i32(arena + IR_ARG_AT,ljt_k * 4) + 1
        ljt_k: peek_i32(arena + IR_ARG_PV,ljt_k * 4) - 1
        ljt_j: ljt_j + 1
    ljt_i: ljt_i + 1
  ljt_v: 1
  as long as ljt_v <= ir_vn + 1
    print 955
    print ljt_v
    print peek_i32(arena + IR_VDEF_AT,ljt_v * 4) - 1
    print peek_i32(arena + IR_VLU_AT,ljt_v * 4) - 1
    print peek_i32(arena + IR_VLOC_AT,ljt_v * 4)
    ljt_v: ljt_v + 1
  ljt_s: 0
  as long as ljt_s < loc_n
    print 956
    print ljt_s
    print peek_byte(loc_t,ljt_s)
    print lir_x_lhom(ljt_s)
    ljt_s: ljt_s + 1
'''
AFTER='''  ljt_s: 0
  as long as ljt_s < loc_n
    print 957
    print ljt_s
    print lir_x_lhom(ljt_s)
    ljt_s: ljt_s + 1
'''


def run(cmd):
    return subprocess.run(list(map(str,cmd)),cwd=ROOT,capture_output=True,timeout=30)


def diagnostic(core):
    a='lir_x_jhome f n:\n';b='  return ljh_count\n'
    assert core.count(a)==core.count(b)==1
    return eager_features(core).replace(a,a+TRACE).replace(b,AFTER+b)


def proof(data):
    nums=iter(map(int,data.split()));tasks=[];task=None
    while (tag:=next(nums,None)) is not None:
        if tag==951:
            tid,f,n,top,lab,count=[next(nums) for _ in range(6)]
            task=dict(id=tid,first=f,end=n,top=top,lab=lab,count=count,preds={},rows=[],blocks={},args={},values={},homes={},slots={},after={})
            tasks.append(task)
        elif tag==952:
            b=next(nums);ps=set()
            while (p:=next(nums))!=-1:ps.add(p)
            task['preds'][b]=ps
        elif tag==953:
            i,w0,w1=next(nums),next(nums)&MASK,next(nums)&MASK
            task['rows'].append((i,w0&255,(w0>>48)|((w1&255)<<16),(w1>>8)&0xffffff,(w1>>32)&0xffffff))
            task['blocks'][i]=(w0>>24)&0xffffff
        elif tag==954:
            row,v=next(nums),next(nums);task['args'].setdefault(row,[]).append(v)
        elif tag==955:
            v,d,last,h=[next(nums) for _ in range(4)];task['values'][v]=(d,last);task['homes'][v]=h
        elif tag==956:
            s,flags,h=[next(nums) for _ in range(3)];task['slots'][s]=(flags,h)
        elif tag==957:
            s,h=next(nums),next(nums);task['after'][s]=h
        else:raise AssertionError(('trace tag',tag))
    details=[]
    for t in tasks:
        reference(t)
        rows=t['rows'];by_id={r[0]:r for r in rows};blocks=t['blocks']
        added={s:h for s,h in t['after'].items() if h!=t['slots'][s][1]}
        if not added:
            details.append(dict(task=t['id'],promotions=[]));continue
        assert not any(op==34 for _,op,*_ in rows),'address-taken task promoted'
        all_homes=[h for s,h in t['after'].items() if 0<h<16]
        assert len(set(all_homes))==len(all_homes),'shared persistent home'
        reachable={0}
        while (new:=reachable|{b for b,ps in t['preds'].items() if ps&reachable})!=reachable:reachable=new
        dom={b:({0} if b==0 else set(reachable)) for b in reachable}
        while True:
            new={b:({0} if b==0 else {b}|set.intersection(*(dom[p] for p in t['preds'][b]&reachable))) for b in reachable}
            if new==dom:break
            dom=new
        labels={u0:i for i,op,d,u0,u1 in rows if op==1}
        promoted=[]
        for s,h in added.items():
            assert t['slots'][s][1]==0 and 1<=h<=9
            assert t['slots'][s][0]&10==0,'secret/float local promoted'
            assert not any(op==30 and d==s+1 for i,op,d,u0,u1 in rows),'raw parameter promoted'
            stores=[(i,u0) for i,op,d,u0,u1 in rows if op==26 and d==s+1]
            loads=[(i,d) for i,op,d,u0,u1 in rows if op==27 and u0==s+1]
            assert len(stores)>=2 and len(loads)>=2
            first=min(i for i,_ in stores)
            end=max([i for i,_ in stores+loads]+[t['values'][v][1] for i,v in loads])
            # A persistent local also occupies its home after its last
            # textual use, until every intersected loop has retired. Compute
            # that lifetime from the independently decoded control-flow
            # edges, including nested loops, before checking other values.
            backedges=[(labels[u0],i) for i,op,d,u0,u1 in rows
                       if op in (39,40) and u0 in labels and labels[u0]<=i]
            while True:
                extended=max([end]+[edge for head,edge in backedges if head<=end<edge])
                if extended==end:break
                end=extended
            for i,v in loads:
                assert i>first and blocks[first] in dom.get(blocks[i],set()),'first store does not dominate load'
                assert not any(i<j<t['values'][v][1] for j,_ in stores),'snapshot crosses a store'
            assert not any(first<=i<=end and op in CALLS for i,op,*_ in rows),'call crosses local home'
            loops=[]
            for head,edge in backedges:
                assert not any(head<=j<=edge and opcode in CALLS for j,opcode,*_ in rows),'call in a loop task promoted'
                if head<first and end<edge:
                    loops.append((head,edge))
                elif first<=edge and head<=end:
                    assert first<=head,'loop returns before local initialization'
                    assert blocks[first] in dom.get(blocks[head],set()),'first store does not dominate loop header'
                    assert edge<=end,'persistent home released before back edge'
                    loops.append((head,edge))
            assert loops,'local home has no proved loop lifetime'
            related={v for _,v in loads}
            for v,(d,last) in t['values'].items():
                if t['homes'][v]!=h or d<0 or last<d or d>end or last<first:continue
                if v in related:continue
                assigned=[i for i,value in stores if value==v]
                assert assigned,('unrelated value occupies local home',t['id'],s,h,v)
                st=min(assigned)
                assert not any(st<j<last for j,_ in stores),'stored SSA snapshot outlives overwrite'
                assert not any(d<=i<st or (i<d and t['values'][value][1]>d) for i,value in loads),'stored source overwrites old snapshot early'
            promoted.append(dict(slot=s,home=h,first=first,last=end,loads=len(loads),stores=len(stores)))
        details.append(dict(task=t['id'],promotions=promoted))
    return dict(promotions=sum(len(t['promotions']) for t in details),tasks=details)


def helper_probe(compiler,directory,core):
    sr=re.search(r'^lir_x_srslot v:\n.*?(?=^# 1 when this row)',core,re.M|re.S)
    val=re.search(r'^lir_x_jvalue v s f n:\n.*?(?=^# Coalesce a short)',core,re.M|re.S)
    assert sr and val
    source='''arena: 0
ir_base: 0
IR_VMAX: 8
IR_VDEF_AT: 0
IR_VLU_AT: 128
IROP_LD_LOC: 27
IROP_ST_LOC: 26
IROP_MOV: 36
lir_sr_raw: 0
BREADTH_PASS: 1
ir_cshared: 0
IROP_CONST_I: 31
'''+sr.group()+val.group()+'''main:
    arena: _sov_alloc(4096)
    ir_base: arena + 1024
'''
    expected=[]
    for next_store in (False,True):
        for old_load in (-1,1,3):
            for old_last in (1,2,3,5):
                for last in (4,6,7):
                    rows=[(0,0,0)]*8
                    rows[2]=(31,1,1)
                    rows[4]=(26,1,0x100)
                    if next_store:rows[6]=(26,1,0x300)
                    if old_load>=0:rows[old_load]=(27,2,0x100)
                    source+='    poke_i64(arena,8,2)\n'
                    source+=f'    poke_i32(arena + IR_VDEF_AT,4,3)\n'
                    source+=f'    poke_i32(arena + IR_VLU_AT,4,{last + 1})\n'
                    if old_load>=0:
                        source+=f'    poke_i32(arena + IR_VDEF_AT,8,{old_load + 1})\n'
                    source+=f'    poke_i32(arena + IR_VLU_AT,8,{old_last + 1})\n'
                    for i,(op,d,u0) in enumerate(rows):
                        source+=f'    poke_i64(ir_base,{i*16},{op+(d<<48)})\n    poke_i64(ir_base,{i*16+8},{u0})\n'
                    source+='    print lir_x_jvalue(1,0,0,8)\n'
                    expected.append(int(not(next_store and last>6) and (old_load<0 or (old_load<2 and old_last<=2))))
    src=directory/'jvalue-probe.sov';src.write_text(source);out=directory/'jvalue-probe'
    p=run([compiler,src,'-o',out,'--unsafe']);assert p.returncode==0,('helper compile',p.returncode,p.stderr[-300:])
    p=run([out]);assert p.returncode==0,('helper run',p.returncode)
    actual=list(map(int,p.stdout.split()))
    assert actual==expected,('helper accepted a stale stored value or an early snapshot overwrite',[(i,a,e) for i,(a,e) in enumerate(zip(actual,expected)) if a!=e][:8],len(actual),len(expected))
    return dict(cases=len(expected),passed=True)


def mutation_probe(compiler,directory,core):
    changes=[('stored-source-outlives-overwrite','if ljv_i < ljv_last','if 0 is 1'),
             ('old-snapshot-live-after-definition','if (peek_i32(arena + IR_VLU_AT,ljv_d * 4) - 1) > ljv_def','if 0 is 1'),
             ('old-load-after-new-definition','if ljv_i >= ljv_def','if 0 is 1')]
    rows=[]
    for name,old,new in changes:
        assert core.count(old)==1
        try:helper_probe(compiler,directory,core.replace(old,new))
        except AssertionError as exc:
            assert 'helper accepted' in str(exc),(name,str(exc))
            rows.append(dict(name=name,rejected=True,reason=str(exc)))
        else:raise AssertionError(('mutant survived',name))
        print('rejected',name,flush=True)
    return rows


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--source',default='tools/fast/native_core.sov');ap.add_argument('--output');a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    cc=ROOT/a.compiler;core=(ROOT/a.source).read_text();results=[]
    with tempfile.TemporaryDirectory(prefix='sov-join-homes-',dir=os.environ.get('TMPDIR')) as td:
        t=Path(td);compilers={}
        call='  dummy: lir_x_jhome(ir_fn_start,ir_body_n)\n';assert core.count(call)==1
        eager=eager_features(core)
        for lane,source in [('normal',eager),('trace',diagnostic(core)),('SSA',eager.replace('SSA_CHECK: 0','SSA_CHECK: 1',1)),('off',eager.replace(call,''))]:
            src=t/(lane+'.sov');src.write_text(source);out=t/lane
            p=run([cc,src,'-o',out,'--unsafe','--allow-fs']);assert p.returncode==0,(lane,p.returncode,p.stderr[-300:]);compilers[lane]=out
        def case(name,source,want,argv=(),trap=False,minimum=0):
            src=t/(name+'.sov');src.write_text(unsafe_tasks(source));images={};verified=None
            for lane,compiler in compilers.items():
                out=t/(name+'.'+lane);p=run([compiler,src,'-o',out]);assert p.returncode==0,(name,lane,p.returncode,p.stderr[-300:])
                images[lane]=out.read_bytes()
                if lane=='trace':verified=proof(p.stdout)
                if lane not in ('normal','off'):continue
                p=run([out,*argv])
                if trap:assert p.returncode in (-signal.SIGILL,-signal.SIGFPE),(name,lane,p.returncode,p.stdout)
                else:assert p.returncode==0 and p.stdout==want,(name,lane,p.returncode,p.stdout[:300],want[:300])
            assert images['normal']==images['trace']==images['SSA'],(name,'image mismatch')
            assert verified['tasks'][0]['promotions'] or minimum==0,(name,'no user promotion')
            assert verified['promotions']>=minimum
            if minimum:
                assert images['normal']!=images['off'],(name,'promotion did not change emitted code')
            results.append(dict(name=name,source_sha256=hashlib.sha256(source.encode()).hexdigest(),image_sha256=hashlib.sha256(images['normal']).hexdigest(),disabled_image_sha256=hashlib.sha256(images['off']).hexdigest(),proof=verified,passed=True))
            print('ok',name,verified['promotions'],'independently checked homes',flush=True)
        body='''f p n:
    i: 0
    total: 0
    as long as i < n
        x: peek_i64(p,0)
        if i > 0
            x: x + peek_i64(p,8)
        if i < n - 1
            x: x + peek_i64(p,16)
        total: total + x
        i: i + 1
    return total
main:
    p: _sov_alloc(24)
    poke_i64(p,0,7)
    poke_i64(p,8,11)
    poke_i64(p,16,19)
    print f(p,NN)
'''
        for n in (0,1,2,7):case('join-loop-'+str(n),body.replace('NN',str(n)),(str(sum(7+(11 if i>0 else 0)+(19 if i<n-1 else 0) for i in range(n)))+'\n').encode(),minimum=1)
        case('join-true','main argc argv:\n    x: argc\n    if argc is 1\n        x: x + 7\n    print x\n    if argc > 0\n        x: x + 3\n    print x\n',b'8\n11\n')
        case('join-false','main argc argv:\n    x: argc\n    if argc is 1\n        x: x + 7\n    print x\n    if argc > 0\n        x: x + 3\n    print x\n',b'2\n5\n',argv=('a',))
        # Direct SSA sources and local loads must keep their old value until
        # the exact write; each has multiple loads/stores to reach the pass.
        case('old-load-after-new-source','main argc argv:\n    x: argc\n    if argc > 0\n        x: x + 2\n    fresh: argc + 17\n    old: x\n    x: fresh\n    print old\n    print x\n    if argc > 0\n        x: x + 3\n    print x\n',b'3\n18\n21\n')
        case('snapshot-outlives-final-load','main argc argv:\n    x: argc\n    if argc > 0\n        x: x + 2\n    a: x\n    if argc > 0\n        x: x + 3\n    b: x\n    y: argc + 9\n    print a\n    print b\n    print y\n',b'3\n6\n10\n')
        case('address-taken','main argc argv:\n    x: argc\n    p: addr_of x\n    if argc > 0\n        x: x + 2\n    poke_i64(p,0,99)\n    print x\n    x: x + 3\n    print x\n',b'99\n102\n')
        case('raw-param','f x n:\n    if n > 0\n        x: x + 3\n    print x\n    if n > 0\n        x: x + 5\n    print x\nmain argc argv:\n    f(argc,argc)\n',b'4\n9\n')
        case('loop-carried','main argc argv:\n    x: argc\n    i: 0\n    as long as i < 4\n        if i > 0\n            x: x + i\n        if i < 3\n            x: x + 7\n        print x\n        i: i + 1\n    print x\n',b'8\n16\n25\n28\n28\n')
        case('branch-store-not-dominating','main argc argv:\n    x: argc\n    if argc is 1\n        x: x + 3\n    if argc > 0\n        x: x + 7\n    print x\n',b'9\n',argv=('a',))
        case('source-snapshot-after-overwrite','main argc argv:\n    x: argc\n    if argc > 0\n        x: x + 3\n    a: x + 7\n    x: a\n    if argc > 0\n        x: x + 11\n    print a\n    print x\n',b'11\n22\n')
        for op,expr,x,y in [(16,'x + y',9223372036854775807,1),(17,'x - y',-9223372036854775807,2),(18,'x * y',9223372036854775807,2)]:
            lit=str(x) if x>=0 else '(0 - '+str(-x)+')'
            src='f p n:\n    x: peek_i64(p,0)\n    y: peek_i64(p,8)\n    if n > 0\n        x: '+expr+'\n    if n < 9\n        x: x + 1\n    print x\nmain argc argv:\n    p: _sov_alloc(16)\n    poke_i64(p,0,'+lit+')\n    poke_i64(p,8,'+str(y)+')\n    f(p,argc)\n'
            case('checked-trap-'+str(op),src,b'',trap=True)
        blur=(ROOT/'tests/goose/blur.sov').read_text()
        snapshot_anchor='                    s: peek_i64(a, idx)'
        assert blur.count(snapshot_anchor)==blur.count('poke_i64(b, idx, s)')==1
        snapshot=blur.replace('w: 256','w: 17').replace('h: 256','h: 4').replace(snapshot_anchor,snapshot_anchor+'\n                    saved: s').replace('poke_i64(b, idx, s)','poke_i64(b, idx, s + saved)')
        values=[i%251 for i in range(68)]
        for _ in range(3):values=[values[y*17+x]+(values[y*17+x]+(values[y*17+x-1] if x else 0)+(values[y*17+x+1] if x<16 else 0))//3 for y in range(4) for x in range(17)]
        case('stencil-source-snapshot',snapshot,(str(sum(v%1000 for v in values))+'\n').encode())
        for w,h,passes in [(1,1,3),(2,3,1),(3,2,2),(7,5,3),(17,4,2),(31,3,0)]:
            src=blur.replace('w: 256',f'w: {w}').replace('h: 256',f'h: {h}').replace('pass < 3',f'pass < {passes}')
            values=[i%251 for i in range(w*h)]
            for _ in range(passes):
                values=[(values[y*w+x]+(values[y*w+x-1] if x>0 else 0)+(values[y*w+x+1] if x<w-1 else 0))//3 for y in range(h) for x in range(w)]
            case(f'stencil-{w}-{h}-{passes}',src,(str(sum(v%1000 for v in values))+'\n').encode())
        # Earlier induction promotion/stencil lowering may consume every
        # eligible blur local. The scalar join-loop controls above must
        # independently prove this pass changes user code and preserves it.
        case('goose-blur',blur,b'8140433\n')
        helper=helper_probe(cc,t,core)
        mutants=mutation_probe(cc,t,core)
    result=dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),cases=results,helper_probe=helper,mutants=mutants,passed=True)
    if a.output:(ROOT/a.output).write_text(json.dumps(result,indent=2)+'\n')
    print(f'{len(results)}/{len(results)} join-home fixtures; independent CFG dominance, intervals and clobber proof')


if __name__=='__main__':main()
