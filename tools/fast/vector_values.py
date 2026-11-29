#!/usr/bin/env python3
"""Vector SSA allocation: expression DAGs, spills, aliases and CPU fallback."""
import argparse
import hashlib
import json
from pathlib import Path
import random
import re
import struct
import subprocess
import tempfile
from fixture_source import unsafe_tasks, relocated_core

ROOT = Path(__file__).resolve().parents[2]
CAP = bytes.fromhex('f7c320000000')
DISABLED = bytes.fromhex('f7c300000000')


def run(argv, timeout=15):
    result = subprocess.run(list(map(str,argv)),cwd=ROOT,capture_output=True,timeout=timeout)
    assert result.returncode == 0,(list(map(str,argv)),result.returncode,result.stdout[-1000:],result.stderr[-1000:])
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compiler',type=Path,default=ROOT/'compilers/linux/compiler')
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    rows=[]
    rng=random.Random(0x24DAD)
    values=[0,1,1<<63,0x7ff0000000000000,0xfff0000000000000,
            0x7ff8123456789abc,0xfff8123456789def,0x3ff0000000000000,
            0xbff0000000000000,0x0010000000000000]
    values += [rng.getrandbits(64) for _ in range(70)]
    def signed(value): return (value+(1<<63))%(1<<64)-(1<<63)
    with tempfile.TemporaryDirectory(prefix='sov-vector-values-') as temp:
        tmp=Path(temp)
        core=(ROOT/'tools/fast/native_core.sov').read_text()
        # This changes the exact-body fingerprint, selecting the retained
        # source allocator in this private proof compiler. Native allocation
        # and the retained implementation must select identical homes.
        match=re.search(r'^lir_x_vdag_alloc:\n.*?(?=^lir_x_vdag_match )',core,re.M|re.S)
        assert match is not None
        old=match[0]
        trace='''  lda_i: 0
  as long as lda_i < lir_vdn
    lda_p: lir_vdag + lda_i * 64
    print 947
    print lir_vdn
    print lda_i
    print peek_i64(lda_p,8)
    print peek_i64(lda_p,16)
    print peek_i64(lda_p,24)
    print peek_i64(lda_p,40)
    print peek_i64(lda_p,48)
    print peek_i64(lda_p,56)
    lda_i: lda_i + 1
'''
        assert core.count(old)==1
        traced=tmp/'traced.sov'
        assert old.endswith('  return 0\n')
        traced.write_text(relocated_core(core.replace(old,old[:-len('  return 0\n')]+trace+'  return 0\n')))
        proof=tmp/'traced'
        run([args.compiler,traced,'-o',proof,'--unsafe','--allow-fs'],timeout=60)

        def case(name,expression,*,width=3,alias=None,pressure=False,vector=True,keep=False,body_prefix=''):
            # Each base has a disjoint 1 KiB payload. Aliases deliberately
            # move d inside a source by one element in either direction.
            decl=''.join(f'    a{k}: p + {k*1024+8}\n' for k in range(width))
            destination='    d: q + 8\n' if alias is None else f'    d: p + {8+alias*8}\n'
            init=[]
            for k in range(width):
                for i in range(80):
                    v=(struct.unpack('<Q',struct.pack('<d',(k+1)/8.0+i/1024.0))[0]
                       if pressure else values[(i+k*7)%len(values)])
                    init.append(f'    poke_i64(p,{k*1024+8+i*8},{signed(v)})')
            loops=[]
            # Every residue, zero trip, short trip and final scalar tail.
            for n in (-2,-1,0,1,2,3,4,5,7,8,15,16,17,31,32,33,63,64,65):
                loops.append(f'    {"print " if keep else ""}map(p,q,{n})')
                loops.extend(f'    print peek_i64(q,{8+i*8})' for i in range(70))
            setup='    kept: f64_add(peek_i64(a0,0),peek_i64(a1,0))\n' if keep else ''
            text='use f64\nmap p q n:\n'+decl+destination+setup+'''    i: 0
    as long as i < n
BODY_PREFIX\
        poke_i64(d,i * 8,EXPRESSION)
        i: i + 1
    RETURN
main:
    p: _sov_alloc(ALLOCATION)
    q: _sov_alloc(1024)
'''.replace('ALLOCATION',str(width*1024+1024)).replace('EXPRESSION',expression).replace('BODY_PREFIX',body_prefix).replace('RETURN','return f64_add(kept,peek_i64(a2,0))' if keep else 'return 0')+'\n'.join(init)+'\n'+'''    i: 0
    as long as i < 128
        poke_i64(q,i * 8,0)
        i: i + 1
'''+ '\n'.join(loops)+'\n'
            if alias is not None:
                # Print the entire modified source region as well, so a
                # missing store or incorrect overlap cannot evade comparison.
                text+=''.join(f'    print peek_i64(p,{i*8})\n' for i in range(90))
            src=tmp/(name+'.sov');src.write_text(unsafe_tasks(text))
            image=tmp/name;run([args.compiler,src,'-o',image,'--unsafe'])
            data=image.read_bytes()
            private=tmp/(name+'-traced')
            trace_data=run([proof,src,'-o',private,'--unsafe']).stdout
            assert private.read_bytes()==data,(name,'retained allocator differs')
            numbers=list(map(int,trace_data.split()))
            assert len(numbers)%9==0,(name,numbers[:30])
            assignments=[]
            for off in range(0,len(numbers),9):
                tag,count,node,opcode,left,right,last,uses,home=numbers[off:off+9]
                assert tag==947 and 0<=node<count<=128 and -1<=home<14
                assert last>=node and uses>=0
                assignments.append((count,node,opcode,left,right,last,uses,home))
            assert bool(assignments) is vector,(name,'generic allocator missing/unexpected',len(assignments))
            active={};coalesced=0;spills=0;bank=set()
            group=[]
            def validate(nodes):
                if not nodes:return
                count=nodes[0][0]
                assert len(nodes)==count
                lasts=list(range(count));reads=[0]*count
                for _,node,opcode,left,right,_,_,_ in nodes:
                    assert opcode in (46,48,49,50,51)
                    for child in (left,right):
                        if child:
                            assert 0<child<=node,('non-topological vector edge',node,child)
                            lasts[child-1]=node;reads[child-1]+=1
                lasts[-1]=count;reads[-1]+=1
                assert [(v[5],v[6]) for v in nodes]==list(zip(lasts,reads)),('incorrect vector live ranges',name)
            for count,node,opcode,left,right,last,uses,home in assignments:
                if node==0:
                    validate(group);group=[];active={}
                group.append((count,node,opcode,left,right,last,uses,home))
                if home<0:
                    spills+=1;continue
                if home in active and active[home][0]>=node:
                    assert active[home][0]==node and active[home][1]==left-1,(name,'overlapping live vector homes',node,home,active[home])
                    coalesced+=1
                active[home]=(last,node);bank.add(home)
            validate(group)
            if pressure:
                assert spills>0 and len(bank)==14,(name,'pressure did not exhaust bank',spills,bank)
            native=run([image]).stdout
            scalar=tmp/(name+'-scalar')
            scalar.write_bytes(data.replace(CAP,DISABLED));scalar.chmod(0o755)
            reference=run([scalar]).stdout
            assert native==reference,(name,'scalar/vector output mismatch',native[:300],reference[:300])
            rows.append(dict(name=name,passed=True,vector=vector,assignments=len(assignments),
                             coalesced=coalesced,spills=spills,registers=sorted(bank),
                             scalar_output_sha256=hashlib.sha256(reference).hexdigest()))
            print('ok',name,'assignments',len(assignments),'spills',spills,'bank',sorted(bank),flush=True)

        load=lambda k:f'peek_i64(a{k},i * 8)'
        for outer in ('add','sub','mul','div'):
            expr=f'f64_{outer}(f64_mul({load(0)},{load(1)}),f64_sub({load(2)},{load(0)}))'
            case('dag-'+outer,expr)
        expr=f'f64_add(f64_mul({load(0)},{load(1)}),f64_sub({load(2)},{load(0)}))'
        for alias in (-1,0,1,20):case('alias-'+str(alias),expr,alias=alias)
        case('scalar-xmm-homes-survive-ymm',expr,keep=True)
        case('observable-syscall-veto',expr,body_prefix='        syscall(39,0,0,0,0,0,0)\n',vector=False)
        # Repeated memory loads are deliberately shared by the live memory
        # forwarding pass, retaining all first-half operands into the second.
        left=load(0);right=load(0)
        for k in range(1,20):
            left=f'f64_add({left},{load(k)})'
            right=f'f64_sub({right},{load(k)})'
        case('shared-pressure',f'f64_mul({left},{right})',width=20,pressure=True)
    report=dict(compiler_sha256=hashlib.sha256(args.compiler.read_bytes()).hexdigest(),
                passed=True,rows=rows,scope='x86-64 binary64 pointwise SSA DAGs; 14 YMM homes, two reload temporaries; complete scalar tails')
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(json.dumps(report,indent=2)+'\n')
    print(f'{len(rows)}/{len(rows)} vector SSA fixtures passed')


if __name__=='__main__':main()
