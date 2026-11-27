#!/usr/bin/env python3
"""Checked i64 matrix idiom: scalar semantics, aliases, guards and IR mutations.

The fixture uses runtime inputs in a shared stdin mapping. Its entire mapping,
including stores made before a checked trap, is compared to a Python oracle.
No benchmark names or source offsets participate in production recognition.
"""
import argparse
from compact_emitters import compact
import hashlib
import json
import os
from pathlib import Path
import random
import re
import resource
import signal
import struct
import subprocess
import tempfile

ROOT = Path('/root/sovren_fast') if Path(__file__).resolve().parent.name != 'fast' else Path(__file__).resolve().parents[2]
SIZE = 16384
MIN, MAX = -(1 << 63), (1 << 63) - 1
CALL = '  lxo_matrix: lir_x_matrix(ir_fn_start,ir_body_n)\n'
GUARD = bytes.fromhex('4883f9010f8c')
TASK = '''multiply left right result dimension:
    row: 0
    as long as row < dimension
        column: 0
        as long as column < dimension
            total: 0
            inner: 0
            as long as inner < dimension
                first: row * dimension + inner
                second: inner * dimension + column
                unsafe:
                    lhs: peek_i64(left,first * 8)
                    rhs: peek_i64(right,second * 8)
                total: total + lhs * rhs
                inner: inner + 1
            output: row * dimension + column
            unsafe:
                poke_i64(result,output * 8,total)
            column: column + 1
        row: row + 1
    return 0
'''
MAIN = f'''main:
    unsafe:
        nodump: syscall(157,4,0,0,0,0,0)
        mapping: syscall(9,0,{SIZE*128+4096},3,1,0,0)
        if mapping < 0
            return 2
        count: peek_i64(mapping,0)
        base: mapping + 8
        item: 0
        as long as item < count
            data: base + item * {SIZE}
            n: peek_i64(data,0)
            a: data + peek_i64(data,8)
            b: data + peek_i64(data,16)
            c: data + peek_i64(data,24)
            if peek_i64(data,32) is 1
                a: 0
                b: 0
                c: 0
            answer: multiply(a,b,c,n)
            poke_i64(data,40,answer)
            item: item + 1
        return 0
'''
PROBE = '''# Private gate only: flip each byte of every eligible row, then restore it.
matrix_probe start finish:
  mp_i: 0
  mp_reject: 0
  as long as mp_i < 1360
    mp_p: ir_base + start * 16
    mp_byte: band(mp_i,15)
    mp_op: peek_byte(mp_p,mp_i - mp_byte)
    mp_test: 1
    if mp_byte >= 12 and mp_byte <= 14
      if mp_op is 26 or mp_op is 27 or mp_op is 30
        mp_test: 0
    if mp_test is 1
      mp_old: peek_byte(mp_p,mp_i)
      poke_byte(mp_p,mp_i,bxor(mp_old,1))
      mp_match: lir_x_matrix(start,finish)
      poke_byte(mp_p,mp_i,mp_old)
      if mp_match is 0
        mp_reject: mp_reject + 1
      if not
        print 979
        print mp_i
    mp_i: mp_i + 1
  print 978
  print mp_reject
  mp_row: 0
  mp_args: 0
  as long as mp_row < 3
    mp_at: 45
    if mp_row is 1
      mp_at: 49
    if mp_row is 2
      mp_at: 69
    mp_w1: peek_i64(ir_base + (start + mp_at) * 16,8)
    mp_tail: band(bshr(mp_w1,32),16777215) - 1
    mp_count: band(mp_tail,15)
    mp_node: bshr(mp_tail,4)
    as long as mp_count > 0
      mp_old: peek_i32(arena + IR_ARG_AT,mp_node * 4)
      poke_i32(arena + IR_ARG_AT,mp_node * 4,bxor(mp_old,1))
      mp_match: lir_x_matrix(start,finish)
      poke_i32(arena + IR_ARG_AT,mp_node * 4,mp_old)
      if mp_match is 0
        mp_args: mp_args + 1
      mp_node: peek_i32(arena + IR_ARG_PV,mp_node * 4) - 1
      mp_count: mp_count - 1
    mp_row: mp_row + 1
  print 975
  print mp_args
  return 0
'''
TRACE = '''  if lxo_matrix is 1
    print 977
    dummy: matrix_probe(ir_fn_start,ir_body_n)
'''


def run(cmd, *, stdin=None):
    return subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=ROOT,stdin=stdin,
                          capture_output=True,timeout=18)


def oracle(raw):
    data = bytearray(raw)
    n, a, b, c, mode = struct.unpack_from('<5q', data)
    if mode and n > 0:
        return -signal.SIGSEGV, bytes(data)
    def load(offset):
        return struct.unpack_from('<q', data, offset)[0]
    for i in range(max(0, n)):
        for j in range(n):
            total = 0
            for k in range(n):
                product = load(a + 8 * (i*n+k)) * load(b + 8 * (k*n+j))
                if not MIN <= product <= MAX:
                    return -signal.SIGILL, bytes(data)
                total += product
                if not MIN <= total <= MAX:
                    return -signal.SIGILL, bytes(data)
            struct.pack_into('<q', data, c + 8 * (i*n+j), total)
    struct.pack_into('<q', data, 40, 0)
    return 0, bytes(data)


def inputs():
    rng = random.Random(0xA771CE)
    rows = []
    layouts = [(128,4096,8192), (128,4096,128), (128,4096,4096),
               (128,128,128), (128,4096,136), (136,4096,128),
               (128,136,8192), (128,4104,4096), (129,4099,8197)]
    for n in list(range(-2, 18)) + [19, 23]:
        for layout in layouts if 0 <= n <= 9 else layouts[:1]:
            data = bytearray([0xa5] * SIZE)
            # Initialize one contiguous region so aliases get consistent inputs.
            for off in range(128, 12288, 8):
                struct.pack_into('<q', data, off, rng.randint(-2,2))
            if layout[0] % 8:
                for base in layout:
                    for k in range(max(1,n*n)):
                        struct.pack_into('<q', data, base+8*k, rng.randint(-4,4))
            struct.pack_into('<5q',data,0,n,*layout,0)
            rows.append((f'n{n}-layout{len(rows)}',bytes(data)))
    # Cancellation never excuses an earlier checked product or prefix overflow.
    vectors = [([MAX],[2]), ([MIN],[-1]), ([MIN],[0]), ([MAX],[1]),
               ([MAX,1,0,0],[1,0,1,0]),
               ([MIN,-1,0,0],[1,0,1,0]),
               ([MAX,1,-1,0,0,0,0,0,0],[1,0,0,1,0,0,1,0,0]),
               ([MAX,1,0,0],[0,1,0,1]),
               ([3,-4,7,2],[5,6,-1,9])]
    for index,(av,bv) in enumerate(vectors):
        n = int(len(av)**.5); assert n*n == len(av)
        data = bytearray([0xa5]*SIZE); struct.pack_into('<5q',data,0,n,128,4096,8192,0)
        for base, values in [(128,av),(4096,bv)]:
            struct.pack_into('<'+str(len(values))+'q',data,base,*values)
        rows.append((f'checked-extreme-{index}',bytes(data)))
    return rows


def emitted(blob):
    lines=[]
    for at in range(0,len(blob),8):
        chunk=blob[at:at+8]
        assert len(chunk)==8
        lines += [f'  poke_i64(code,clen,{int.from_bytes(chunk,"little")})','  clen: clen + 8']
    return compact('\n'.join(lines)+'\n')


def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--compiler',default='compilers/linux/compiler')
    ap.add_argument('--source',default='tools/fast/native_core.sov'); ap.add_argument('--assembly',default='tools/fast/matrix_kernel_x64.S')
    ap.add_argument('--output'); args=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3)); resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    cc=ROOT/args.compiler; core=(ROOT/args.source).read_text(); assembly=ROOT/args.assembly
    assert core.count(CALL)==1
    manifest=json.loads((ROOT/'tools/fast/targets/matrix_i64_ir.json').read_text())['scoped']
    pattern=bytes.fromhex(re.findall(r'lmm_pattern: "([0-9a-f]+)"',core)[-1])
    assert len(pattern)==85*8 and hashlib.sha256(pattern).hexdigest()==manifest['pattern_sha256']
    fields=['opcode','type','flags','block','destination','use0','use1','spare']
    assert manifest['rows']==[dict(row=i,**dict(zip(fields,pattern[i*8:i*8+8]))) for i in range(85)]
    checks=[]; cases=inputs()
    with tempfile.TemporaryDirectory(prefix='sov-matrix-',dir=os.environ.get('TMPDIR')) as td:
        t=Path(td)
        p=run(['as','--64',assembly,'-o',t/'kernel.o']); assert p.returncode==0,p.stderr
        p=run(['objcopy','-O','binary','--only-section=.text',t/'kernel.o',t/'kernel.bin']); assert p.returncode==0,p.stderr
        kernel=(t/'kernel.bin').read_bytes(); assert len(kernel)==112
        assert hashlib.sha256(kernel).hexdigest()=='e77a546aed49bca74dcfd02054f76261fb91d4e171725abf0964363ded4defe1'
        assert core.count(emitted(kernel))==1
        def build(compiler, source, name, flags=()):
            src=t/(name+'.sov'); src.write_text(source); out=t/name
            p=run([compiler,src,'-o',out,*flags]); assert p.returncode==0,(name,p.returncode,p.stderr[-600:])
            return out,p.stdout
        compilers={'normal':cc}
        for lane,source in [('trace',core.replace('lower_ir_x64:\n',PROBE+'lower_ir_x64:\n',1).replace(CALL,CALL+TRACE,1)),
                            ('SSA',core.replace('SSA_CHECK: 0','SSA_CHECK: 1',1)),
                            ('disabled',core.replace('lir_x_matrix f n:\n','lir_x_matrix f n:\n  return 0\n',1))]:
            compilers[lane]=build(cc,source,'cc-'+lane,['--unsafe','--allow-fs'])[0]
        def execute_batch(image,raws):
            data=t/'shared-input'; data.write_bytes(struct.pack('<q',len(raws))+b''.join(raws))
            with data.open('r+b') as inp:
                p=run([image],stdin=inp)
            assert not p.stdout and not p.stderr,('unexpected output',p.stdout,p.stderr)
            return p.returncode,data.read_bytes()[8:]
        def execute(image,raw):
            return execute_batch(image,[raw])
        expected={name:oracle(raw) for name,raw in cases}
        safe=[(name,raw) for name,raw in cases if expected[name][0]==0]
        traps=[(name,raw) for name,raw in cases if expected[name][0]!=0]
        def verify_cases(image):
            got=execute_batch(image,[raw for _,raw in safe])
            assert got==(0,b''.join(expected[name][1] for name,_ in safe)),'safe-case full shared mapping mismatch'
            for name,raw in traps:
                assert execute(image,raw)==expected[name],('trap/partial stores',name)
        images={}
        for lane,compiler in compilers.items():
            out,trace=build(compiler,TASK+MAIN,'run-'+lane); images[lane]=out.read_bytes()
            assert images[lane].count(kernel)==(0 if lane=='disabled' else 1),(lane,'kernel count')
            if lane=='trace':
                tokens=list(map(int,trace.split())); assert tokens==[977,978,1255,975,7],trace
                rejected_bytes=tokens[2]
            verify_cases(out)
            checks.append(dict(lane=lane,cases=len(cases),image_sha256=hashlib.sha256(images[lane]).hexdigest()))
            print('ok',lane,len(cases),'full-memory/trap results',flush=True)
        assert images['normal']==images['trace']==images['SSA'],'trace/SSA changed executable'
        data=images['normal']; pos=data.index(GUARD); assert data.count(GUARD)==1
        # Force runtime fallback without adding a compiler switch.
        fallback=t/'forced-fallback'; patched=bytearray(data); patched[pos+4:pos+6]=bytes.fromhex('90e9')
        fallback.write_bytes(patched); fallback.chmod(0o755)
        verify_cases(fallback)
        print('ok forced runtime fallback',flush=True)
        # Poison only the fast kernel entry to prove both range boundaries.
        poison=t/'guard-probe'; patched=bytearray(data); at=data.index(kernel); patched[at:at+2]=b'\x0f\x0b'
        poison.write_bytes(patched); poison.chmod(0o755)
        for n in [MIN,-1,0,1,1073741823,1073741824,MAX]:
            raw=bytearray([0xa5]*SIZE); struct.pack_into('<5q',raw,0,n,128,4096,8192,1)
            want=0 if n<=0 else -signal.SIGILL if n<=1073741823 else -signal.SIGSEGV
            got=execute(poison,raw)
            assert got[0]==want,('range guard',n,got[0],want)
        print('ok zero/negative/i64 offset proof boundaries',flush=True)
        # Source names and local identifiers are irrelevant; changed semantics decline.
        variants=[('renamed',TASK.replace('multiply','ordinary').replace('inner','element').replace('total','dot'),True),
                  ('initial-one',TASK.replace('total: 0','total: 1'),False),
                  ('subtract',TASK.replace('total: total +','total: total -'),False),
                  ('transpose',TASK.replace('inner * dimension + column','column * dimension + inner'),False),
                  ('different-step',TASK.replace('inner: inner + 1','inner: inner + 2'),False),
                  ('different-bound',TASK.replace('inner < dimension','inner <= dimension'),False),
                  ('different-width',TASK.replace('peek_i64(right','peek_i32(right'),False),
                  ('return-one',TASK.replace('return 0','return 1'),False),
                  ('effect',TASK.replace('    row: 0','    print 77\n    row: 0'),False)]
        for name,task,match in variants:
            main=MAIN.replace('multiply(','ordinary(') if name=='renamed' else MAIN
            out,trace=build(compilers['trace'],task+main,'shape-'+name)
            assert (kernel in out.read_bytes())==match,(name,'recognition')
            assert bool(trace)==match,(name,'trace')
        # Wrapping arithmetic has different flags and must retain its own lowering.
        out,_=build(compilers['trace'],TASK+MAIN,'wrapping',['--unsafe'])
        assert kernel not in out.read_bytes()
        print('ok renamed shape, eight semantic deviations and wrapping bailout',flush=True)
        # Actual compiler mutants exercise both arithmetic traps, stride and guard.
        mutants=[]
        for name,old,new in [('stride',bytes.fromhex('4d01f1'),bytes.fromhex('4d01f9')),
                             ('product-trap',bytes.fromhex('490faf0171020f0b'),bytes.fromhex('490faf0171029090')),
                             ('sum-trap',bytes.fromhex('4901c371020f0b'),bytes.fromhex('4901c371029090'))]:
            assert kernel.count(old)==1,(name,kernel.hex())
            changed=kernel.replace(old,new,1); source=core.replace(emitted(kernel),emitted(changed),1)
            mutant,_=build(cc,source,'cc-mutant-'+name,['--unsafe','--allow-fs'])
            out,_=build(mutant,TASK+MAIN,'mutant-'+name)
            rejected=execute_batch(out,[raw for _,raw in safe])!=(0,b''.join(expected[name][1] for name,_ in safe))
            if not rejected:
                rejected=any(execute(out,raw)!=expected[name] for name,raw in traps)
            assert rejected,('mutant survived',name); mutants.append(name)
        old='  poke_i32(code,clen + 3,1073741823)\n'; assert core.count(old)==1
        mutant,_=build(cc,core.replace(old,old.replace('1073741823','2147483647'),1),'cc-mutant-guard',['--unsafe','--allow-fs'])
        out,_=build(mutant,TASK+MAIN,'mutant-guard'); changed=bytearray(out.read_bytes())
        at=changed.index(kernel); changed[at:at+2]=b'\x0f\x0b'; out.write_bytes(changed)
        raw=bytearray([0xa5]*SIZE);struct.pack_into('<5q',raw,0,1073741824,128,4096,8192,1)
        assert execute(out,raw)[0]==-signal.SIGILL,'guard mutant survived'
        mutants.append('unsafe-dimension-guard')
        print('ok four actual compiler mutants rejected',flush=True)
    result=dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),source_sha256=hashlib.sha256(core.encode()).hexdigest(),
                fixture_source=TASK+MAIN,fixture_sha256=hashlib.sha256((TASK+MAIN).encode()).hexdigest(),
                kernel_sha256=hashlib.sha256(kernel).hexdigest(),kernel_bytes=len(kernel),checks=checks,
                row_byte_mutations_rejected=rejected_bytes,memory_argument_mutations_rejected=7,shared_mapping_bytes=SIZE,range_boundaries=7,
                semantic_shape_variants=len(variants)+1,mutants_rejected=mutants,passed=True)
    if args.output:(ROOT/args.output).write_text(json.dumps(result,indent=2)+'\n')
    print('matrix kernel semantics and structural guards passed')


if __name__=='__main__':main()
