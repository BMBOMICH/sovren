#!/usr/bin/env python3
"""Hidden publication calls preserve SSA homes; overflow branches target cold traps."""
import argparse,hashlib,json,resource,struct,subprocess,tempfile
from pathlib import Path
from ir_exec import parse_dump
from matrix_kernel import TASK as MATRIX_TASK
ROOT=Path(__file__).resolve().parents[2]
def run(cmd):
    return subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=ROOT,capture_output=True,timeout=18)
def cold_edges(image):
    result=[]
    for i in range(len(image)-6):
        if image[i:i+2]==b'\x0f\x80':
            target=i+6+struct.unpack_from('<i',image,i+2)[0]
            if target>i+6 and image[target:target+2]==b'\x0f\x0b':
                result.append((i,target))
    return result
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--output');a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    cc=ROOT/a.compiler;core=(ROOT/'tools/fast/native_core.sov').read_text();rows=[]
    # Reduced compiler emitter: inlined publication clobbers argument
    # registers even when the published value is an integer.
    rr='''code: 0
clen: 0
rr_rex g e:
    x: 72
    if g >= 8
        x: bor(x,4)
    if e >= 8
        x: bor(x,1)
    unsafe:
        poke_byte(code,clen,x)
    clen: clen + 1
    return 0
rr_me op g e:
    unsafe:
        dummy: rr_rex(g,e)
    unsafe:
        poke_byte(code,clen,op)
        poke_byte(code,clen + 1,bor(192,bor(bshl(band(g,7),3),band(e,7))))
    clen: clen + 2
    return 0
mov_rr d s:
    unsafe:
        result: rr_me(137,s,d)
    return result
main argc argv:
    unsafe:
        code: _sov_alloc(4096)
    d: 0
    as long as d < 16
        s: 0
        as long as s < 16
            clen: 0
            unsafe:
                mov_rr(d,s)
                print peek_byte(code,0)
                print peek_byte(code,1)
                print peek_byte(code,2)
            print clen
            s: s + 1
        d: d + 1
'''
    expected=''.join(f'{72|(4 if s>=8 else 0)|(1 if d>=8 else 0)}\n137\n{192|((s&7)<<3)|(d&7)}\n3\n' for d in range(16) for s in range(16))
    with tempfile.TemporaryDirectory(prefix='sov-lowering-barriers-') as td:
        t=Path(td);lanes={'native':cc}
        for lane,source in [
            ('ssa',core.replace('SSA_CHECK: 0','SSA_CHECK: 1',1)),
            ('dump',core.replace('CFG_DUMP: 0','CFG_DUMP: 1',1)),
            ('arena-wrapper',core.replace('  aw: peek_i64(arena + CF_WRAP,i * 8)','  aw: 0',1)),
            ('parameters-in-frame',core.replace('  dummy: lir_x_pprom(f,n)','  # no parameter promotion',1)),
            ('frame',core.replace('lir_x_sforward f n:\n','lir_x_sforward f n:\n  return 0\n',1)),
            ('inline-trap',core.replace('  return lir_x_jcc_cc(cfg_n + 1,0)','  return overflow_guard()',1))]:
            src=t/(lane+'.sov');src.write_text(source);out=t/lane
            p=run([cc,src,'-o',out,'--unsafe','--allow-fs']);assert p.returncode==0,(lane,p.returncode,p.stderr);lanes[lane]=out
        def case(name,source,want,trap=False,cold=False,matrix=False):
            src=t/(name+'.sov');src.write_text(source);images={}
            for lane,builder in lanes.items():
                out=t/(name+'-'+lane);p=run([builder,src,'-o',out]);assert p.returncode==0,(name,lane,'compile',p.returncode,p.stderr)
                if matrix and lane=='dump':
                    tasks=parse_dump(p.stdout.decode())
                    candidates=[task[0] for task in tasks if task[-2]==4 and task[-3]==13]
                    assert len(candidates)==1,(name,'matrix task',candidates)
                    calls=sum(row[0]==41 and row[5]==candidates[0]+1 for task in tasks for row in task[-1])
                    assert calls>=1,(name,'scalar inlining hid native matrix kernel')
                images[lane]=out.read_bytes();p=run([out])
                assert p.stdout==want.encode(),(name,lane,p.returncode,p.stdout[:200],p.stderr)
                assert p.returncode in (-4,-8,132,136) if trap else p.returncode==0,(name,lane,p.returncode)
            assert images['native']==images['ssa']==images['dump'],(name,'diagnostic drift')
            edges=cold_edges(images['native'])
            if name=='all-256-register-encodings-cross-publication':
                assert b'\xeb\x13'+b'\x90'*19 in images['native'],'arena save/restore wrapper was not skipped'
                assert images['native']!=images['arena-wrapper'],'wrapper elision not selected'
            if cold:
                assert edges,(name,'no forward JO to cold UD2')
                assert images['native']!=images['inline-trap'],(name,'layout unchanged')
            rows.append(dict(name=name,source_sha256=hashlib.sha256(source.encode()).hexdigest(),trap=trap,cold_edges=len(edges),passed=True))
            print('ok',name,flush=True)
        case('all-256-register-encodings-cross-publication',rr,expected)
        case('native-matrix-cost-survives-summary-cleanup',MATRIX_TASK+"""main:
    unsafe:
        a: _sov_alloc(72)
        b: _sov_alloc(72)
        c: _sov_alloc(72)
    i: 0
    as long as i < 9
        unsafe:
            poke_i64(a,i * 8,1)
            poke_i64(b,i * 8,1)
        i: i + 1
    unsafe:
        multiply(a,b,c,3)
        print peek_i64(c,0)
        print peek_i64(c,64)
""",'3\n3\n',matrix=True)

        case('seven-live-arguments-and-heap-mark', '''published: 0
work a b c d e f g:
    unsafe:
        p: _sov_alloc(32)
    x: a + 10
    y: b + 20
    z: c + 30
    published: p
    value: x + y + z
    unsafe:
        poke_i64(p,0,value)
        got: peek_i64(p,0)
    return got + d + e + f + g
main argc argv:
    unsafe:
        print work(argc,2,3,4,5,6,7)
        print work(argc + 100,2,3,4,5,6,7)
''','88\n188\n',cold=True)
        arithmetic='''calc x y:
    a: x + y
    b: x - y
    c: x * y
    return a + b + c
main argc argv:
    print calc(argc,argc + 2)
    print calc(argc + 2,argc)
'''
        case('normal-arithmetic-fallthrough',arithmetic,'5\n9\n',cold=True)
        for name,expr,x,y in [
            ('checked-add','x + y','9223372036854775807','argc'),
            ('checked-subtract','x - y','0 - 9223372036854775807 - 1','argc'),
            ('checked-multiply','x * y','4611686018427387904','argc + 1')]:
            case(name,f'''calc x y:
    print 17
    return {expr}
main argc argv:
    print calc({x},{y})
''','17\n',trap=True,cold=True)
        case('mutable-parameter-keeps-snapshots', """work n:
    total: 0
    as long as n > 0
        old: n
        n: n - 1
        total: total + old * n
    return total
main argc argv:
    print work(argc + 5)
""",'70\n',cold=True)
        case('seven-parameter-tail-rebinding', """work n a b c d e f:
    if n <= 0
        return a + b * 2 + c * 3 + d * 4 + e * 5 + f * 6
    return work(n - 1,b,c,d,e,f,a)
main argc argv:
    print work(argc + 1,1,2,3,4,5,6)
""",'67\n',cold=True)
        case('immutable-parameter-survives-loop-and-publication', """g: 0
work p n:
    total: 0
    i: 0
    as long as i < n
        g: i
        unsafe:
            poke_i64(p,0,total)
            got: peek_i64(p,0)
        total: total + n + got
        i: i + 1
    return total + n
main argc argv:
    unsafe:
        p: _sov_alloc(16)
        print work(p,argc + 4)
""",'160\n',cold=True)
        case('untaken-cold-branch', '''calc x y:
    if x > 1
        return y + 9223372036854775807
    return y - 1
main argc argv:
    print calc(argc,4)
''','3\n',cold=True)
        case('loop-and-tail-entry-label-stays-distinct','''sum n total:
    if n <= 0
        return total
    return sum(n - 1,total + n)
main argc argv:
    print sum(argc + 100,0)
''','5151\n',cold=True)
    report=dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),lanes=7,cases=rows,passed=True)
    if a.output:(ROOT/a.output).write_text(json.dumps(report,indent=2)+'\n')
    print(len(rows),'lowering barrier cases x seven lanes')
if __name__=='__main__':main()
