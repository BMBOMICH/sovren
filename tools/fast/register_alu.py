#!/usr/bin/env python3
"""Integer ALU homes: all overlaps, spills, encodings, flags and checked traps."""
import argparse
import ctypes
import hashlib
import json
import mmap
import os
from pathlib import Path
import random
import re
import resource
import signal
import struct
import subprocess
import tempfile
from fixture_source import unsafe_tasks

ROOT=Path(__file__).resolve().parents[2] if Path(__file__).resolve().parent.name=='fast' else Path('/root/sovren_fast')
HOMES=[0,6,7,8,9,3,12,13,14,15]
OPS=[11,12,13,16,17,18,22,23,24]
MIN=-(1<<63);MAX=(1<<63)-1

def run(cmd):return subprocess.run(list(map(str,cmd)),cwd=ROOT,capture_output=True,timeout=4)
def signed(x):return (x+(1<<63))%(1<<64)-(1<<63)
def value(op,x,y):
    if op==11:return x|y
    if op==12:return x^y
    if op==13:return x&y
    if op in (16,22):return x+y
    if op in (17,23):return x-y
    return x*y

def emitter_probe(cc,t,core):
    def task(name):
        match=re.search(r'^'+name+r'(?: [^\n]*)?:\n',core,re.M);assert match,name
        end=re.search(r'^[A-Za-z_][^\n]*:\n',core[match.end():],re.M);assert end,name
        return core[match.start():match.end()+end.start()]
    regn = next(l for l in core.splitlines() if l.startswith('LIR_REGN:'))
    source=regn+'\n'+'code: 0\nclen: 0\narena: 0\nloc_n: 2\nIR_VLOC_AT: 0\nIR_VSPILL_AT: 16\ncli_unsafe: 0\n'
    source+='safe_checks:\n  return 1\nlir_x_xhom v:\n  return 0\nlir_x_x2r r h:\n  return 0\n'
    # Force the real helper's label-capacity fallback in this isolated
    # instruction encoder. The full cold-label path has a separate executable
    # gate; these 8100 encodings also keep testing every inline overflow trap.
    source+='cfg_n: 1\nCFG_MAX: 2\nlir_cold_n: 0\nlir_x_jcc_cc lab cc:\n  return 0\n'
    # The overflow guard consults the compiler's own arithmetic-safety
    # predicate, so the isolated encoder needs both the predicate and the
    # flag it reads; the probe pins that flag safe and every inline trap is
    # still exercised.
    source+=''.join(task(n) for n in ('safe_arith','rr_rex','rr_me','imul_rr','overflow_guard','lir_x_cold_overflow','lir_x_lreg','lir_x_vslot','lir_x_vreg','lir_x_movrr','lir_x_getr','lir_x_dalu'))
    body=['main:','  code: _sov_alloc(128)','  arena: _sov_alloc(32)','  poke_i32(arena,20,2)','  poke_i32(arena,24,3)','  hs: _sov_alloc(80)','  ops: _sov_alloc(72)']
    body += [f'  poke_i64(hs,{i*8},{v})' for i,v in enumerate(HOMES)]
    body += [f'  poke_i64(ops,{i*8},{v})' for i,v in enumerate(OPS)]
    body += ['  di: 1','  as long as di < 10','    li: 0','    as long as li < 10','      ri: 0','      as long as ri < 10',
             '        oi: 0','        as long as oi < 9','          poke_i32(arena,4,li)','          poke_i32(arena,8,ri)',
             '          clen: 0','          d: peek_i64(hs,di * 8)','          op: peek_i64(ops,oi * 8)',
             '          hit: lir_x_dalu(op,d,1,2)','          print hit','          print clen',
             '          j: 0','          as long as j < clen','            print peek_byte(code,j)','            j: j + 1',
             '          oi: oi + 1','        ri: ri + 1','      li: li + 1','    di: di + 1']
    src=t/'probe.sov';src.write_text(unsafe_tasks(source+'\n'.join(body)+'\n'));exe=t/'probe'
    p=run([cc,src,'-o',exe,'--unsafe']);assert p.returncode==0,('probe compile',p.returncode,p.stderr)
    p=run([exe]);assert p.returncode==0,('probe run',p.returncode,p.stderr)
    nums=iter(map(int,p.stdout.split()))
    def mov(d,s):
        return b'' if d==s else bytes([0x48|((s>>3)<<2)|(d>>3),0x89,0xc0|((s&7)<<3)|(d&7)])
    def get(d,s,slot):
        if s:return mov(d,s)
        return bytes([0x48|((d>>3)<<2),0x8b,0x85|((d&7)<<3)])+struct.pack('<i',-slot)
    def expected(op,d,l,r):
        if r and r!=d:
            prefix=get(d,l,16);right=r
        elif r==d and op not in (17,23):
            prefix=b'' if l else get(0,0,16);right=l
        else:
            prefix=get(0,r,24)+get(d,l,16);right=0
        if op in (18,24):
            ins=bytes([0x48|((d>>3)<<2)|(right>>3),0x0f,0xaf,0xc0|((d&7)<<3)|(right&7)])
        else:
            opcode={11:9,12:49,13:33,16:1,17:41,22:1,23:41}[op]
            ins=bytes([0x48|((right>>3)<<2)|(d>>3),opcode,0xc0|((right&7)<<3)|(d&7)])
        return prefix+ins+(bytes.fromhex('71 02 0f 0b') if op in (16,17,18) else b'')
    push=bytes.fromhex('53 41 54 41 55 41 56 41 57 55 48 89 e5 48 83 ec 20')
    pop=bytes.fromhex('c9 41 5f 41 5e 41 5d 41 5c 5b c3')
    inputs=[(MIN,MAX),(MAX,1),(MIN,-1),(-1,MIN),(0,0),(1,-1),(123456789,-987654321),(77,99)]
    encodings=products=flags=0
    with mmap.mmap(-1,4096,prot=mmap.PROT_READ|mmap.PROT_WRITE|mmap.PROT_EXEC) as page:
        address=ctypes.addressof(ctypes.c_char.from_buffer(page))
        result_fn=ctypes.CFUNCTYPE(ctypes.c_int64,ctypes.c_int64,ctypes.c_int64)(address)
        flag_fn=ctypes.CFUNCTYPE(ctypes.c_int64,ctypes.c_int64,ctypes.c_int64)(address+256)
        for d in HOMES[1:]:
            for l in HOMES:
                for r in HOMES:
                    setup=push+mov(10,7)+mov(11,6)
                    setup+=mov(l,10) if l else bytes.fromhex('4c 89 55 f0')
                    setup+=mov(r,11) if r else bytes.fromhex('4c 89 5d e8')
                    for op in OPS:
                        hit,size=next(nums),next(nums);assert hit==1 and 0<size<32,(d,l,r,op,hit,size)
                        actual=bytes(next(nums) for _ in range(size));want=expected(op,d,l,r)
                        assert actual==want,('encoding',d,l,r,op,actual.hex(),want.hex())
                        page.seek(0);page.write(setup+actual+mov(0,d)+pop)
                        if op in (16,17,18):
                            page.seek(256);page.write(setup+actual[:-4]+bytes.fromhex('0f 90 c0 48 0f b6 c0')+pop)
                        for x,y in inputs:
                            if l==r and l:y=x
                            exact=value(op,x,y);overflow=not MIN<=exact<=MAX
                            if op in (16,17,18):
                                got=flag_fn(x,y);assert got==overflow,('overflow flags',d,l,r,op,x,y,got,overflow)
                                flags+=1
                                if overflow:continue
                            got=result_fn(x,y);assert got==signed(exact),('result',d,l,r,op,x,y,got,signed(exact))
                            products+=1
                        encodings+=1
    assert next(nums,None) is None
    return dict(source_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),image_sha256=hashlib.sha256(exe.read_bytes()).hexdigest(),
                encodings=encodings,exact_results=products,overflow_flags=flags,source_homes=HOMES,destination_homes=HOMES[1:],passed=True)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--output');a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    cc=ROOT/a.compiler;core=(ROOT/'tools/fast/native_core.sov').read_text();rows=[];forms=set()
    with tempfile.TemporaryDirectory(prefix='sov-register-alu-',dir=os.environ.get('TMPDIR')) as td:
        t=Path(td);compilers={'normal':cc}
        anchor='lir_x_dalu op dv u0 u1:\n';assert core.count(anchor)==1
        diag=core.replace(anchor,anchor+'  print 956\n  print op\n  print dv\n  print lir_x_vreg(u0)\n  print lir_x_vreg(u1)\n')
        for lane,source in [('trace',diag),('SSA',core.replace('SSA_CHECK: 0','SSA_CHECK: 1',1))]:
            src=t/(lane+'.sov');src.write_text(source);out=t/lane
            p=run([cc,src,'-o',out,'--unsafe','--allow-fs']);assert p.returncode==0,(lane,p.returncode,p.stderr)
            compilers[lane]=out
        def case(name,source,want=b'',trap=False):
            src=t/(name+'.sov');src.write_text(unsafe_tasks(source));images={}
            for lane,compiler in compilers.items():
                out=t/(name+'.'+lane);p=run([compiler,src,'-o',out]);assert p.returncode==0,(name,lane,p.returncode,p.stderr)
                images[lane]=out.read_bytes()
                if lane=='trace':
                    nums=list(map(int,p.stdout.split()));assert len(nums)%5==0
                    for i in range(0,len(nums),5):assert nums[i]==956;forms.add(tuple(nums[i+1:i+5]))
                # The other lanes are required to emit the same executable.
                # Execute it once; repeating identical traps delays WSL reaping.
                if lane!='normal':continue
                p=run([out])
                if trap:assert p.returncode in (-signal.SIGILL,-signal.SIGFPE),(name,lane,p.returncode,p.stdout)
                else:assert p.returncode==0 and p.stdout==want,(name,lane,p.returncode,p.stdout[:200],want[:200])
            assert images['normal']==images['trace']==images['SSA'],(name,'image mismatch')
            rows.append(dict(name=name,source_sha256=hashlib.sha256(source.encode()).hexdigest(),image_sha256=hashlib.sha256(images['normal']).hexdigest(),passed=True))
            print('ok',name,flush=True)
        rng=random.Random(0xDA1A2026)
        full=[(MIN,MAX),(MAX,1),(MIN,-1),(0,0),(-1,-1)]+[(rng.randrange(MIN,MAX+1),rng.randrange(MIN,MAX+1)) for _ in range(27)]
        small=[(rng.randrange(-100000,100001),rng.randrange(-100000,100001)) for _ in range(32)]
        expressions={11:'bor(x,y)',12:'bxor(x,y)',13:'band(x,y)',16:'x + y',17:'x - y',18:'x * y',22:'wrap_add(x,y)',23:'wrap_sub(x,y)',24:'wrap_mul(x,y)'}
        for op in OPS:
            pairs=small if op in (16,17,18) else full
            body=['alu p:','    x: peek_i64(p,0)','    y: peek_i64(p,8)','    return '+expressions[op],'main:',f'    p: _sov_alloc({len(pairs)*16})']
            for i,(x,y) in enumerate(pairs):
                def lit(v):return 'bshl(1,63)' if v==MIN else str(v) if v>=0 else '(0 - '+str(-v)+')'
                body += [f'    poke_i64(p,{i*16},{lit(x)})',f'    poke_i64(p,{i*16+8},{lit(y)})']
            body += ['    i: 0',f'    as long as i < {len(pairs)}','        print alu(p + i * 16)','        i: i + 1','    _sov_free(p)']
            expected=''.join(str(signed(value(op,x,y)))+'\n' for x,y in pairs).encode()
            case('operator-'+str(op),'\n'.join(body)+'\n',expected)
        for op,x,y in [(16,MAX,1),(16,MIN,-1),(17,MAX,-1),(17,MIN,1),(18,MAX,2),(18,MIN,-1)]:
            expression={16:'x + y',17:'x - y',18:'x * y'}[op]
            literal=lambda v:'bshl(1,63)' if v==MIN else str(v) if v>=0 else '(0 - '+str(-v)+')'
            source=f'fail p:\n    x: peek_i64(p,0)\n    y: peek_i64(p,8)\n    unused: {expression}\n    return 0\nmain:\n    p: _sov_alloc(16)\n    poke_i64(p,0,{literal(x)})\n    poke_i64(p,8,{literal(y)})\n    print fail(p)\n'
            case(f'checked-overflow-{op}-{int(x<0)}',source,trap=True)
        assert set(OPS)<={op for op,d,l,r in forms},('operators not lowered',forms)
        probe=emitter_probe(cc,t,core)
        print('ok all-register probe',probe['encodings'],'encodings',probe['exact_results'],'results',probe['overflow_flags'],'overflow flags',flush=True)
    result=dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),cases=rows,emitted_forms=sorted(forms),emitter_probe=probe,passed=True)
    if a.output:(ROOT/a.output).write_text(json.dumps(result,indent=2)+'\n')
    print(f'{len(rows)}/{len(rows)} ALU fixtures; all register and spill overlap combinations')

if __name__=='__main__':main()
