#!/usr/bin/env python3
"""Narrow hardware arithmetic, exact half rounding, and baseline CPU fallback."""
import argparse,ctypes,hashlib,json,math,random,struct,subprocess,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def bits(x):return struct.unpack('<Q',struct.pack('<d',x))[0]
def signed(x):return x if x<1<<63 else x-(1<<64)
def narrow(x,kind):
    try:return struct.unpack('<'+kind,struct.pack('<'+kind,x))[0]
    except OverflowError:return math.copysign(math.inf,x)
def literal(x):
    if math.isnan(x):return '(f64(0) / f64(0))'
    if math.isinf(x):return ('-' if x<0 else '')+'(f64(1) / f64(0))'
    return repr(x)
def run(args,**kw):
    p=subprocess.run(list(map(str,args)),cwd=ROOT,capture_output=True,timeout=30,**kw)
    assert p.returncode==0,(args,p.returncode,p.stdout[-500:],p.stderr[-1500:]);return p.stdout

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',type=Path,default=ROOT/'compilers/linux/compiler');a=ap.parse_args()
    with tempfile.TemporaryDirectory(prefix='sov-l9-',dir='/tmp') as temporary:
        d=Path(temporary)
        (d/'wrap.S').write_text('.text\n.global pack\npack:\nmov %rdi,%rax\njmp f16_pack\n.global widen\nwiden:\nmov %rdi,%rax\njmp f16_widen\n.section .note.GNU-stack,"",@progbits\n')
        run(['gcc','-shared','-fPIC',ROOT/'tools/fast/f16_hardware.S',d/'wrap.S','-o',d/'half.so'])
        lib=ctypes.CDLL(str(d/'half.so'))
        for f in (lib.pack,lib.widen):f.argtypes=[ctypes.c_uint64];f.restype=ctypes.c_uint64
        half_values=[]
        for h in range(65536):
            x=struct.unpack('<e',struct.pack('<H',h))[0]
            got=lib.widen(h)
            if math.isnan(x):assert math.isnan(struct.unpack('<d',struct.pack('<Q',got))[0])
            else:
                assert got==bits(x),(h,got,bits(x))
                assert lib.pack(got)==h,(h,lib.pack(got))
                if h<0x7bff:half_values.append(x)
        rng=random.Random(919)
        values=[0.0,-0.0,2**-25,math.nextafter(2**-25,math.inf),65504.0,65520.0,1+2**-11,
                math.nextafter(1+2**-11,math.inf),math.nextafter(1+2**-11,-math.inf)]
        for h in rng.sample(range(0x7bff),150):
            lo,hi=struct.unpack('<e',struct.pack('<H',h))[0],struct.unpack('<e',struct.pack('<H',h+1))[0]
            mid=(lo+hi)/2
            values += [mid,math.nextafter(mid,math.inf),math.nextafter(mid,-math.inf),-mid]
        lines=[];expected=[]
        for x in values:
            want=narrow(x,'e');got=lib.pack(bits(x))
            oracle=struct.unpack('<H',struct.pack('<e',want))[0]
            assert got==oracle,(x,got,oracle)
            lines.append('    print f64_to_bits(f64(f16('+literal(x)+')))')
            expected.append(signed(bits(want)))
        for kind,fmt in [('f16','e'),('f32','f')]:
            for op in ['+','-','*','/']:
                for _ in range(24):
                    left=narrow(rng.uniform(-100,100),fmt);right=narrow(rng.uniform(0.1,100),fmt)
                    result={'+':lambda:left+right,'-':lambda:left-right,'*':lambda:left*right,'/':lambda:left/right}[op]()
                    want=narrow(result,fmt)
                    lines.append('    print f64_to_bits(f64('+kind+'('+literal(left)+') '+op+' '+kind+'('+literal(right)+')))')
                    expected.append(signed(bits(want)))
        text='main:\n'+'\n'.join(lines)+'\n'
        src=d/'native.sov';image=d/'native';src.write_text(text)
        run([a.compiler,src,'-o',image])
        raw=image.read_bytes()
        for opcode in (0x58,0x5c,0x59,0x5e):assert bytes([0xf3,0x0f,opcode,0xc1]) in raw,opcode
        assert b'\xc4\xe3\x79\x1d' in raw,'F16C conversion missing'
        for prefix in ([],['qemu-x86_64','-cpu','qemu64,-f16c']):
            got=list(map(int,run([*prefix,image]).splitlines()))
            assert got==expected,next((i,x,y) for i,(x,y) in enumerate(zip(got,expected)) if x!=y)
        src.write_text('take a f16 b f16:\n    return a + b\nmain:\n    a: array(f16,2)\n    a[0]: f16(20.5)\n    a[1]: f16(21.5)\n    print take(a[0],a[1]) is f16(42)\n')
        run([a.compiler,src,'-o',image]);assert run([image])==b'1\n'
        src.write_text('extern "libc.so.6" bad x f16 returns f16\nmain:\n    return 0\n')
        p=subprocess.run([str(a.compiler),str(src),'-o',str(image)],cwd=ROOT,capture_output=True,timeout=10)
        assert p.returncode==2,'unqualified half C ABI accepted'
    print(json.dumps(dict(passed=True,all_half_encodings=65536,native_results=len(expected),
                          baseline_cpu_fallback=True,double_rounding_boundaries=True,hardware_opcodes=True,
                          compiler_sha256=hashlib.sha256(a.compiler.read_bytes()).hexdigest())))
if __name__=='__main__':main()
