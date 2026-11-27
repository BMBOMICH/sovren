#!/usr/bin/env python3
"""Blocked i64/FMA GEMM against ordered scalar oracles on shared runtime data."""
import argparse,ctypes as ct,ctypes.util,hashlib,json,math,random,resource,signal,struct,subprocess,tempfile
from pathlib import Path
from matrix_kernel import TASK
from fixture_source import unsafe_tasks
ROOT=Path(__file__).resolve().parents[2];SIZE=1048576;CAP=bytes.fromhex('f7c320000000');MIN,MAX=-(1<<63),(1<<63)-1
MAIN='''map_input:
    dump_off: syscall(157,4,0,0,0,0,0)
    return syscall(9,0,1048576,3,1,0,0)
main:
    p: map_input()
    n: peek_i64(p,0)
    a: p + peek_i64(p,8)
    b: p + peek_i64(p,16)
    c: p + peek_i64(p,24)
    CALL(a,b,c,n)
    return 0
'''
def run(cmd,stdin=None):return subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=ROOT,stdin=stdin,capture_output=True,timeout=18)
def is_nan(raw):return raw&0x7fffffffffffffff>0x7ff0000000000000

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--output');args=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0));rng=random.Random(0xb10c4ed)
    libm=ct.CDLL(ctypes.util.find_library('m'));fma=libm.fma;fma.argtypes=[ct.c_double]*3;fma.restype=ct.c_double
    cc=ROOT/args.compiler;rows=[]
    with tempfile.TemporaryDirectory(prefix='sov-gemm-') as td:
        t=Path(td);core=(ROOT/'tools/fast/native_core.sov').read_text();ssa=t/'ssa.sov';ssa.write_text(core.replace('SSA_CHECK: 0','SSA_CHECK: 1',1));ssacc=t/'ssa'
        p=run([cc,ssa,'-o',ssacc,'--unsafe','--allow-fs']);assert p.returncode==0,p.stderr
        for dtype in ['i64','f64']:
            source=TASK+MAIN.replace('CALL','multiply') if dtype=='i64' else 'use matmul\n'+MAIN.replace('CALL','matmul_f64')
            src=t/(dtype+'.sov');src.write_text(unsafe_tasks(source));image=t/dtype
            for compiler,out in [(cc,image),(ssacc,t/'checked')]:
                p=run([compiler,src,'-o',out]);assert p.returncode==0,(dtype,p.returncode,p.stderr)
            data=image.read_bytes();assert (t/'checked').read_bytes()==data,('SSA image',dtype)
            assert CAP in data,('missing blocked CPU gate',dtype)
            fallback=t/(dtype+'-fallback');fallback.write_bytes(data.replace(CAP,bytes.fromhex('f7c300000000')));fallback.chmod(0o755)
            cases=[(n,'random',0) for n in [-1,0,1,3,7,8,16,24,72]]
            cases += [(8,k,0) for k in (['positive-limit','negative-limit','outside-proof','product-overflow','prefix-overflow'] if dtype=='i64' else ['subnormal','cancellation','special'])]
            cases += [(8,'alias',shift) for shift in [1,8,-8,65536]]
            for n,kind,shift in cases:
                raw=bytearray([0xA5])*SIZE;a=4096+(1 if kind=='alias' and shift==1 else 0);b=262144;c=524288
                if kind=='alias':c=a+shift
                struct.pack_into('<4q',raw,0,n,a,b,c)
                for base in [a,b]:
                    for i in range(max(1,n*n)):
                        if dtype=='i64':
                            val=rng.randint(-31,31)
                            if kind=='positive-limit':val=1048575
                            if kind=='negative-limit':val=-1048575
                            if kind=='outside-proof':val=1048576
                            struct.pack_into('<q',raw,base+i*8,val)
                        else:
                            val=math.ldexp(rng.uniform(-1,1),rng.randint(-500,500))
                            if kind=='subnormal':val=math.ldexp(1.,-1074) if base==a else 1.
                            if kind=='cancellation':val=(-1. if i%2 else 1.)*(1.+2**-27 if base==a else 1.-2**-27)
                            if kind=='special':val=[0.,-0.,math.inf,-math.inf,math.nan,1.,-1.][i%7]
                            struct.pack_into('<d',raw,base+i*8,val)
                if kind=='product-overflow':struct.pack_into('<q',raw,a+7*8,MAX);struct.pack_into('<q',raw,b+7*n*8,2)
                if kind=='prefix-overflow':
                    for base in [a,b]:
                        for i in range(n*n):struct.pack_into('<q',raw,base+i*8,1)
                    struct.pack_into('<q',raw,a,MAX)
                want=bytearray(raw);trap=False
                for i in range(max(0,n)):
                    if trap:break
                    for j in range(n):
                        total=0 if dtype=='i64' else 0.
                        for k in range(n):
                            if dtype=='i64':
                                av=struct.unpack_from('<q',want,a+8*(i*n+k))[0];bv=struct.unpack_from('<q',want,b+8*(k*n+j))[0];product=av*bv
                                if not MIN<=product<=MAX:trap=True;break
                                total+=product
                                if not MIN<=total<=MAX:trap=True;break
                            else:total=fma(struct.unpack_from('<d',want,a+8*(i*n+k))[0],struct.unpack_from('<d',want,b+8*(k*n+j))[0],total)
                        if trap:break
                        struct.pack_into('<q' if dtype=='i64' else '<d',want,c+8*(i*n+j),total)
                for lane,binary in [('native',image),('blocked-disabled',fallback)]:
                    state=t/'state';state.write_bytes(raw)
                    with state.open('r+b') as f:p=run([binary],stdin=f)
                    assert p.returncode==(-signal.SIGILL if trap else 0),(dtype,n,kind,lane,p.returncode,p.stderr)
                    got=bytearray(state.read_bytes())
                    if dtype=='f64' and kind=='special':
                        for i in range(n*n):
                            at=c+8*i;ga=struct.unpack_from('<Q',got,at)[0];wa=struct.unpack_from('<Q',want,at)[0]
                            if is_nan(ga) and is_nan(wa):got[at:at+8]=want[at:at+8]
                    if got!=want:
                        at=next(i for i,(x,y) in enumerate(zip(got,want)) if x!=y)
                        raise AssertionError((dtype,n,kind,lane,'shared memory differs',at,got[at:at+8].hex(),want[at:at+8].hex()))
                rows.append(dict(type=dtype,dimension=n,case=kind,alias_shift=shift,checked_trap=trap,mapping_bytes=SIZE,ordered_scalar_oracle=True,blocked_disabled_equal=True))
            print('ok',dtype,len(cases),'runtime matrices; native/blocked-disabled/SSA',flush=True)
        forced_source=t/'soft.sov';forced_source.write_text(core.replace('FMA_FORCE_SOFT: 0','FMA_FORCE_SOFT: 1',1));forced=t/'soft'
        p=run([cc,forced_source,'-o',forced,'--unsafe','--allow-fs']);assert p.returncode==0,p.stderr
        source='''use matmul
main:
    a: _sov_alloc(32)
    b: _sov_alloc(32)
    c: _sov_alloc(32)
    i: 0
    as long as i < 4
        value: f64_from_i64(i + 1)
        poke_i64(a,i * 8,value)
        poke_i64(b,i * 8,value)
        i: i + 1
    print matmul_f64(a,b,c,2)
    i: 0
    as long as i < 4
        print f64_to_i64(peek_i64(c,i * 8))
        i: i + 1
'''
        src=t/'soft-case.sov';src.write_text(unsafe_tasks(source));out=t/'soft-case';p=run([forced,src,'-o',out]);assert p.returncode==0,p.stderr
        p=run([out]);assert p.returncode==0 and p.stdout==b'0\n7\n10\n15\n22\n',('portable matmul',p.returncode,p.stdout,p.stderr)
        rows.append(dict(type='f64',dimension=2,case='forced-software-FMA',exact_results=[7,10,15,22],passed=True))
        print('ok portable software-FMA matrix composition',flush=True)
    report=dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),checks=rows,cases=len(rows),passed=True)
    if args.output:(ROOT/args.output).write_text(json.dumps(report,indent=2)+'\n')
    print(len(rows),'blocked GEMM cases passed')
if __name__=='__main__':main()
