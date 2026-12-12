#!/usr/bin/env python3
"""XMM value intervals: IEEE DAGs, pressure, clobbers and independent proof."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import random
import resource
import struct
import subprocess
import sys
import tempfile

ROOT=Path('/root/sovren_fast') if Path(__file__).resolve().parent.name!='fast' else Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tools/fast'))
from intervals import TRACE as INTERVAL_TRACE, reference, direct
import f64
from fixture_source import unsafe_tasks
from source_dependencies import stage_relative_includes

CALL='  dummy: lir_x_fvals(f,n)\n'
ASSIGN='''                  poke_i64(lfv_occ,lfv_k * 8,lfv_d)
'''
ASSIGN_TRACE='''                  print 941
                  print lfv_i
                  print lfv_d
                  print lfv_k
                  print lfv_end
                  print lfv_nc
                  print peek_byte(arena + IR_XUSE_AT,lfv_d)
'''
MASK=(1<<64)-1
ORDER_REPRO='''use f64
flip_sub value other:
    total: value
    i: 0
    as long as i < 4
        total: f64_sub(other,total)
        i: i + 1
    return total
flip_div value other:
    total: value
    i: 0
    as long as i < 4
        total: f64_div(other,total)
        i: i + 1
    return total
main:
    print f64_to_i64(flip_sub(f64_from_i64(6),f64_from_i64(1)))
    print f64_to_i64(flip_div(f64_from_i64(8),f64_from_i64(2)))
'''


RHS_REPRO = """use f64
rhs_home x y:
    right: f64_add(x,y)
    difference: f64_sub(x,right)
    return f64_add(difference,x)
main:
    print f64_to_i64(rhs_home(f64_from_i64(6),f64_from_i64(2)))
"""


def run(cmd, data=None):
    return subprocess.run(list(map(str,cmd)),cwd=ROOT,input=data,capture_output=True,timeout=4)


def proof(data):
    nums=iter(map(int,data.split()));tasks=[];task=None
    while (tag:=next(nums,None)) is not None:
        if tag==935:
            tid,first,end,top=[next(nums) for _ in range(4)]
            task=dict(id=tid,first=first,end=end,top=top,rows=[],args={},values={},assignments=[],mask=None)
            tasks.append(task)
        elif tag==936:task['rows'].append([next(nums) for _ in range(5)])
        elif tag==937:
            row,v=next(nums),next(nums);task['args'].setdefault(row,[]).append(v)
        elif tag==938:
            v,definition,last=[next(nums) for _ in range(3)];task['values'][v]=(definition,last)
        elif tag==940:task['mask']=next(nums)
        elif tag==941:task['assignments'].append([next(nums) for _ in range(6)])
        elif tag==942:
            evicted=next(nums)
            task['assignments']=[row for row in task['assignments'] if row[1]!=evicted]
        else:raise AssertionError(('trace tag',tag))
    assignments=reuses=multi=0;ops=set();bank=set();global_bank=set();global_count=0
    for task in tasks:
        reference(task)
        if task['assignments']:
            assert not any(op in (46,47) for _,op,*_ in task['rows']),('synthetic vector-prefix clobber',task['id'])
        rows={row[0]:row for row in task['rows']}
        active={}
        for i,v,k,end,nc,reads in task['assignments']:
            _,op,d,_,_=rows[i]
            assert op in (29,48,49,50,51) and v==d and 1<=v<=task['top']
            assert task['values'][v]==(i,end) and end>i
            assert 2<=k<=15 and not task['mask']&(1<<k),('reserved xmm',task['id'],v,k)
            clobbers=[r for r,o,*_ in task['rows'] if r>=i and o in (28,41,58,59,60)]
            assert nc==min(clobbers,default=task['end']) and end<nc,('call clobber',task['id'],v,i,end,nc)
            assert reads&3==1
            actual_reads=[]
            for row,o,d,a,b in task['rows']:
                if v in direct(o,a,b)+task['args'].get(row,[]):actual_reads.append((row,o))
            assert all(o in (25,26,48,49,50,51,53,54,55,56,57) for _,o in actual_reads),('non-FP consumer',task['id'],v,actual_reads)
            if k in active:
                assert active[k][0]<i or (active[k][0]==i and op in (48,49,50,51) and rows[i][3]==active[k][1]),('overlapping xmm values',task['id'],v,k,active[k],i)
                reuses+=1
            active[k]=(end,v);assignments+=1;multi+=bool(reads&4);ops.add(op);bank.add(k)
            if op==29:global_bank.add(k);global_count+=1
    return dict(tasks=len(tasks),assignments=assignments,reuses=reuses,multiple_reads=multi,opcodes=sorted(ops),registers=sorted(bank),global_assignments=global_count,global_registers=sorted(global_bank))


def fixtures():
    constants={f'K{i}':f64.bits((i+1)/8.) for i in range(20)}
    head='use f64\ncoefficient: 4609434218613702656\nmarks: 0\n'+''.join(f'{k}: {v}\n' for k,v in constants.items())
    tasks=[];expressions=[]
    def task(name,lines,expr):
        tasks.append(name+' a b c:\n'+''.join('    '+line+'\n' for line in lines));expressions.append((name,expr))
    task('rhs_sub',['value: f64_add(a,b)','other: coefficient','return f64_sub(other,value)'],lambda op,a,b,c:op('sub',c,op('add',a,b)))
    task('rhs_div',['value: f64_mul(a,b)','other: coefficient','return f64_div(other,value)'],lambda op,a,b,c:op('div',c,op('mul',a,b)))
    task('rhs_add',['value: f64_sub(a,b)','other: coefficient','return f64_add(other,value)'],lambda op,a,b,c:op('add',c,op('sub',a,b)))
    task('rhs_mul',['value: f64_sub(a,b)','other: coefficient','return f64_mul(other,value)'],lambda op,a,b,c:op('mul',c,op('sub',a,b)))
    task('diamond',['value: f64_add(a,b)','other: coefficient','left: f64_sub(other,value)','right: f64_div(value,other)','return f64_add(left,right)'],
         lambda op,a,b,c:op('add',op('sub',c,op('add',a,b)),op('div',op('add',a,b),c)))
    for operation in ['sub','div','add','mul']:
        task('rhs_integer_'+operation,['value: f64_add(a,b)','other: band(coefficient,9223372036854775807)',f'return f64_{operation}(other,value)'],
             lambda op,a,b,c,operation=operation:op(operation,c&((1<<63)-1),op('add',a,b)))
    task('global_snapshot',['saved: coefficient','coefficient: a','coefficient: saved','return f64_sub(saved,b)'],lambda op,a,b,c:op('sub',c,b))
    for operation in ['sub','div','add','mul']:
        task('retain_rhs_'+operation,['value: f64_add(a,b)','other: band(coefficient,9223372036854775807)',f'left: f64_{operation}(other,value)','return f64_add(left,value)'],
             lambda op,a,b,c,operation=operation:op('add',op(operation,c&((1<<63)-1),op('add',a,b)),op('add',a,b)))
    def global_pressure_ref(op,a,b,c):
        value=a
        for constant in constants.values():value=op('add',value,constant)
        return value
    task('global_pressure',[f'g{i}: K{i}' for i in range(20)]+['total: a']+[f'total: f64_add(total,g{i})' for i in range(20)]+['return total'],global_pressure_ref)
    serial=['value: a']
    sequence=[]
    for i in range(96):
        operand='b' if i%2==0 else 'coefficient';operation=['add','sub','mul','div'][i%4]
        serial.append(f'value: f64_{operation}(value,{operand})');sequence.append((operation,'b' if i%2==0 else 'c'))
    serial.append('return value')
    def serial_ref(op,a,b,c):
        value=a
        for operation,operand in sequence:value=op(operation,value,b if operand=='b' else c)
        return value
    task('serial',serial,serial_ref)
    pressure=[f'p{i}: f64_mul(a,K{i})' for i in range(20)]+['total: p0']+[f'total: f64_add(total,p{i})' for i in range(1,20)]+['return total']
    def pressure_ref(op,a,b,c):
        values=[op('mul',a,v) for v in constants.values()];total=values[0]
        for value in values[1:]:total=op('add',total,value)
        return total
    task('pressure',pressure,pressure_ref)
    # The clobber computes with the full bank and has a real global effect.
    tasks.append('clobber a b c:\n    marks: marks + 1\n'+''.join('    '+line+'\n' for line in pressure))
    task('across_call',['held: f64_add(a,b)','other: clobber(b,a,c)','return f64_sub(other,held)'],lambda op,a,b,c:op('sub',pressure_ref(op,b,a,c),op('add',a,b)))
    task('across_store',['held: f64_mul(a,b)','marks: marks + 1','return f64_sub(c,held)'],lambda op,a,b,c:op('sub',c,op('mul',a,b)))
    task('memory_chain',['p: _sov_alloc(8)','poke_i64(p,0,c)','held: f64_add(a,b)','other: coefficient','return f64_sub(other,held)'],lambda op,a,b,c:op('sub',c,op('add',a,b)))
    task('branch',['if f64_lt(a,b)','    chosen: f64_sub(a,c)','if not','    chosen: f64_sub(b,c)','return f64_div(chosen,f64_add(a,b))'],
         lambda op,a,b,c:op('div',op('sub',a if f64.from_bits(a)<f64.from_bits(b) else b,c),op('add',a,b)))
    def loop_ref(op,a,b,c,operation):
        total=op('mul',a,b)
        for _ in range(4):total=op(operation,c,total)
        return total
    for operation in ['sub','div']:
        task('rhs_loop_'+operation,['total: f64_mul(a,b)','i: 0','as long as i < 4',f'    total: f64_{operation}(c,total)','    i: i + 1','return total'],
             lambda op,a,b,c,operation=operation:loop_ref(op,a,b,c,operation))
    # A value also consumed by an integer bit operation must retain its home.
    task('mixed_bits',['held: f64_mul(a,b)','other: coefficient','bits: band(held,9223372036854775807)','return bxor(bits,f64_add(held,other))'],
         lambda op,a,b,c:(op('mul',a,b)&((1<<63)-1))^op('add',op('mul',a,b),c))
    rng=random.Random(0xF10A7A11)
    triples=[(a,b,f64.VALUES[(i*7)%len(f64.VALUES)]) for i,(a,b) in enumerate(__import__('itertools').product(f64.VALUES,repeat=2))]
    triples += [(rng.getrandbits(64),rng.getrandbits(64),rng.getrandbits(64)) for _ in range(512)]
    triples += [(0x7ff8000000000123,0x7ff8000000000456,0xfff8000000000789),
                (f64.bits(2.),f64.bits(3.),f64.bits(1.5)),(f64.bits(7.),f64.bits(-2.),f64.bits(3.5)),
                (f64.bits(6.),f64.bits(1.),f64.bits(1.)),(f64.bits(8.),f64.bits(1.),f64.bits(2.))]
    source=head+''.join(tasks)+f'''matrix data output n:
    i: 0
    as long as i < n
        a: peek_i64(data,i * 24)
        b: peek_i64(data,i * 24 + 8)
        c: peek_i64(data,i * 24 + 16)
        coefficient: c
        offset: i * {len(expressions)*8}
'''
    for j,(name,_) in enumerate(expressions):source+=f'        poke_i64(output,offset + {j*8},{name}(a,b,c))\n'
    source+='''        i: i + 1
    return 0
'''
    source+=f'''main:
    nodump: syscall(157,4,0,0,0,0,0)
    data: _sov_alloc({len(triples)*24})
    output: _sov_alloc({len(triples)*len(expressions)*8+8})
    have: 0
    as long as have < {len(triples)*24}
        at: data + have
        left: {len(triples)*24} - have
        got: syscall(0,0,at,left,0,0,0)
        if got <= 0
            return 1
        have: have + got
    matrix(data,output,{len(triples)})
    poke_i64(output,{len(triples)*len(expressions)*8},marks)
    sent: 0
    as long as sent < {len(triples)*len(expressions)*8+8}
        at: output + sent
        left: {len(triples)*len(expressions)*8+8} - sent
        got: syscall(1,1,at,left,0,0,0)
        if got <= 0
            return 1
        sent: sent + got
    return 0
'''
    inp=b''.join(struct.pack('<QQQ',*triple) for triple in triples)
    def calculate(operation,a,b):
        kind,value=f64.py_op(operation,a,b)
        return 0x7ff8000000000000 if kind=='nan' else value&MASK
    expected=[]
    for a,b,c in triples:
        for name,expr in expressions:
            value=expr(calculate,a,b,c)&MASK
            # Mixed-bit results with NaNs retain payloads; use the independent
            # unchanged emitter lane for those opaque patterns instead.
            opaque=name=='mixed_bits' and any(f64.is_nan_bits(x) for x in [calculate('mul',a,b),calculate('add',calculate('mul',a,b),c)])
            expected.append(('opaque' if opaque else 'nan' if f64.is_nan_bits(value) else 'bits',value))
    expected.append(('bits',len(triples)*2))
    return source,inp,expected


def verify(data,expected):
    assert len(data)==len(expected)*8,(len(data),len(expected)*8)
    for index,((kind,want),(got,)) in enumerate(zip(expected,struct.iter_unpack('<Q',data))):
        if kind=='opaque':continue
        assert (f64.is_nan_bits(got) if kind=='nan' else got==want),(index,kind,hex(got),hex(want))


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--source',default='tools/fast/native_core.sov');ap.add_argument('--output');args=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    cc=ROOT/args.compiler;core=(ROOT/args.source).read_text();source,inp,expected=fixtures()
    trace=INTERVAL_TRACE[:INTERVAL_TRACE.index('  lxt_s: 0\n')]
    trace='  if lir_xon is 1\n'+''.join('  '+line+'\n' for line in trace.splitlines() if line.strip())+'    print 940\n    print lir_xmask\n'
    eviction='                    poke_i32(arena + IR_XHOM_AT,lfv_owner * 4,0)\n'
    eviction_trace='                    print 942\n                    print lfv_owner\n'
    diagnostic=core.replace(CALL,trace+CALL,1).replace(ASSIGN,ASSIGN+ASSIGN_TRACE,1).replace(eviction,eviction_trace+eviction,1)
    assert core.count(CALL)==core.count(ASSIGN)==1
    checks=[]
    with tempfile.TemporaryDirectory(prefix='sov-float-values-',dir=os.environ.get('TMPDIR')) as td:
        t=Path(td)
        def build(compiler,text,name,flags=()):
            src=t/(name+'.sov');src.write_text(text if flags else unsafe_tasks(text));out=t/name
            if flags:stage_relative_includes(ROOT/args.source,t,text)
            p=run([compiler,src,'-o',out,*flags]);assert p.returncode==0,(name,p.returncode,p.stderr[-600:]);return out,p.stdout
        compilers={'normal':cc}
        for lane,text in [('trace',diagnostic),('SSA',core.replace('SSA_CHECK: 0','SSA_CHECK: 1',1)),('disabled',core.replace(CALL,'',1))]:
            compilers[lane]=build(cc,text,'cc-'+lane,['--unsafe','--allow-fs'])[0]
        images={};outputs={};allocation=None
        for lane,compiler in compilers.items():
            out,data=build(compiler,source,'fixture-'+lane);images[lane]=out.read_bytes()
            if lane=='trace':allocation=proof(data)
            p=run([out],inp);assert p.returncode==0,(lane,'run',p.returncode,p.stderr[-500:]);verify(p.stdout,expected);outputs[lane]=p.stdout
            checks.append(dict(lane=lane,results=len(expected),output_sha256=hashlib.sha256(p.stdout).hexdigest(),image_sha256=hashlib.sha256(images[lane]).hexdigest()))
            print('ok',lane,len(expected),'IEEE and effect results',flush=True)
        assert images['normal']==images['trace']==images['SSA'],'trace/SSA changed image'
        assert all(x==outputs['disabled'] for x in outputs.values()),'bit payload or evaluation order changed'
        for lane,compiler in compilers.items():
            out,_=build(compiler,ORDER_REPRO,'order-repro-'+lane);p=run([out])
            assert p.returncode==0 and p.stdout==b'6\n8\n',(lane,'RHS destination regression',p.returncode,p.stdout)
        assert allocation['assignments']>=40 and allocation['reuses']>=20 and allocation['multiple_reads']>=1,allocation
        assert set(allocation['opcodes'])=={29,48,49,50,51} and len(allocation['registers'])>=8,allocation
        mutants=[('live-overlap',diagnostic.replace('if peek_i32(arena + IR_VLU_AT,lfv_owner * 4) - 1 < lfv_i','if lfv_owner > 0',1)),
                 ('call-clobber',diagnostic.replace('lfv_end < lfv_nc','lfv_end < n',1)),
                 ('reserved-bank',diagnostic.replace('band(bshr(lir_xmask,lfv_k),1) is 0','lfv_k > 0')),
                 ('integer-consumer',diagnostic.replace('if band(peek_byte(arena + IR_XUSE_AT,lfv_d),3) is 1','if peek_byte(arena + IR_XUSE_AT,lfv_d) > 0',1)),
                 ('vector-prefix-clobber',diagnostic.replace('if lfv_sop is IROP_MEM_LD or lfv_sop is IROP_MEM_ST','if lfv_sop is 0',1))]
        rejected=[]
        for name,text in mutants:
            assert text!=diagnostic,name
            compiler=build(cc,text,'cc-mutant-'+name,['--unsafe','--allow-fs'])[0]
            out,data=build(compiler,source,'mutant-'+name)
            try:proof(data)
            except AssertionError:rejected.append(name)
            else:raise AssertionError(('allocation mutant survived',name))
        old='''      if not
        dummy: lir_x_fldx(lfb_k,u0 - 1)
        if lfb_b > 0
          lfb_s: lfb_b
        if not
          dummy: lir_x_fldx(1,u1 - 1)
          lfb_s: 1
'''
        replacement='''      if not
        if lfb_b > 0
          dummy: lir_x_xmov(lfb_k,lfb_b)
          dummy: lir_x_fldx(1,u0 - 1)
          lfb_s: 1
        if not
          dummy: lir_x_fldx(lfb_k,u0 - 1)
          dummy: lir_x_fldx(1,u1 - 1)
          lfb_s: 1
'''
        assert core.count(old)==1
        compiler=build(cc,core.replace(old,replacement,1),'cc-mutant-order',['--unsafe','--allow-fs'])[0]
        out,_=build(compiler,source,'mutant-order');p=run([out],inp)
        assert p.returncode!=0 or p.stdout!=outputs['normal'],'source-order mutant survived';rejected.append('operand-order')
        old='''      if lfb_b is lfb_k
        # Preserve left/right order even for NaN payloads in add/multiply.
        dummy: lir_x_xmov(1,lfb_b)
        dummy: lir_x_fldx(lfb_k,u0 - 1)
        lfb_s: 1
'''
        replacement='''      if lfb_b is lfb_k
        if lfb_a > 0
          lfb_s: lfb_a
        if not
          dummy: lir_x_fldx(1,u0 - 1)
          lfb_s: 1
'''
        assert core.count(old)==1
        # The shipping allocator releases an operand after its final row.
        # Let this private lane reuse an operand at that row, to exercise the
        # emitter's right-operand alias handling with the same input homes
        # in the reference and mutant.
        release='if peek_i32(arena + IR_VLU_AT,lfv_owner * 4) - 1 < lfv_i'
        assert core.count(release)==1
        sharing=core.replace(release, release.replace(' < ', ' <= '), 1)
        ref=build(cc,sharing,'cc-share-rhs',['--unsafe','--allow-fs'])[0]
        compiler=build(cc,sharing.replace(old,replacement,1),'cc-mutant-rhs-destination',['--unsafe','--allow-fs'])[0]
        out,_=build(ref,RHS_REPRO,'rhs-destination-reference');p=run([out])
        assert (p.returncode,p.stdout)==(0,b'4\n'),('RHS destination reference',p.returncode,p.stdout)
        out,_=build(compiler,RHS_REPRO,'mutant-rhs-destination');p=run([out])
        assert p.returncode!=0 or p.stdout!=b'4\n','RHS-destination mutant survived'
        rejected.append('RHS-destination')
        for name,old,new in [
            ('global-rip-offset','  dummy: rf_add(off)\n  return 0\nlir_x_fldx k v:', '  dummy: rf_add(off + 8)\n  return 0\nlir_x_fldx k v:'),
            ('global-high-bank','  if k >= 8\n    poke_byte(code,clen,68)\n    clen: clen + 1\n  poke_byte(code,clen,15)',
             '  if k >= 8\n    poke_byte(code,clen,64)\n    clen: clen + 1\n  poke_byte(code,clen,15)')]:
            # Both global snapshots and FP literal operands use RIP-relative
            # SSE encodings. Mutate only the global-load helper under test.
            start=core.index('lir_x_fglob k off:\n')
            end=core.index('lir_x_fldx k v:\n',start)+len('lir_x_fldx k v:\n')
            target=core[start:end]
            assert target.count(old)==1,(name,target.count(old))
            changed=core[:start]+target.replace(old,new,1)+core[end:]
            compiler=build(cc,changed,'cc-mutant-'+name,['--unsafe','--allow-fs'])[0]
            out,_=build(compiler,source,'mutant-'+name);p=run([out],inp)
            assert p.returncode!=0 or p.stdout!=outputs['normal'],('global load mutant survived',name)
            rejected.append(name)
        assert allocation['global_assignments']>=20 and any(k>=8 for k in allocation['global_registers']),allocation
        print('ok',allocation,'and nine actual compiler mutants',flush=True)
    result=dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),source_sha256=hashlib.sha256(core.encode()).hexdigest(),fixture_source=source,
                input_sha256=hashlib.sha256(inp).hexdigest(),checks=checks,allocation=allocation,
                operand_order_reproducer=ORDER_REPRO,operand_order_expected='6\n8\n',mutants_rejected=rejected,passed=True)
    if args.output:(ROOT/args.output).write_text(json.dumps(result,indent=2)+'\n')
    print('float value allocation passed')


if __name__=='__main__':main()
