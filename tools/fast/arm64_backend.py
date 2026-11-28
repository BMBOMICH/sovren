#!/usr/bin/env python3
"""ARM64-only differential, structural and three-generation acceptance gate.

Run under: flock -w 300 /tmp/sovren_wsl.lock bash -lc \
  'ulimit -v 1048576; PYTHONDONTWRITEBYTECODE=1 python3 tools/fast/arm64_backend.py --section float'
Every compiler, QEMU, C-oracle and assembler child has timeout -k 2s 15s.
TemporaryDirectory removes every source/image; evidence is never a build cache.
QEMU results never set native_verified. Native execveat needs real ARM64.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import platform
import re
import resource
import struct
import subprocess
import sys
import tempfile
import zlib
from fixture_source import unsafe_tasks

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
CORE = ROOT / 'tools/fast/native_core_arm64.sov'
TIMEOUT = 15

def sha(data):
    return hashlib.sha256(data).hexdigest()

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    obj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj

def frame_sizes(data):
    words=struct.unpack('<'+'I'*(len(data)//4),data[:len(data)//4*4])
    frames=[]
    for i,w in enumerate(words):
        if w != 0xcb2963ff:  # sub sp,sp,x9
            continue
        value=0;seen=0;found=False
        for j in range(i-1,max(-1,i-5),-1):
            op=words[j] & 0xff80001f
            if op not in (0xd2800009,0xf2800009):
                break
            shift=((words[j] >> 21) & 3)*16
            lane=65535 << shift
            if not seen & lane:
                value |= ((words[j] >> 5) & 65535) << shift
                seen |= lane
            if op == 0xd2800009:
                found=True
                break
        assert found,'frame size is not a complete MOVZ/MOVK constant'
        frames.append(value)
    return frames

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--compiler', default='compilers/linux/arm64/compiler.arm64')
    ap.add_argument('--section', choices=['bootstrap', 'control', 'optimizer', 'float', 'neon', 'crypto', 'goose', 'kernels', 'values', 'cfi', 'sealed'], required=True)
    ap.add_argument('--only', default='')
    ap.add_argument('--output', type=Path)
    a = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024**3, 1024**3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    cc = (ROOT / a.compiler).resolve()
    assert cc.read_bytes()[18:20] == b'\xb7\x00', 'compiler must be AArch64 ELF'
    rows = []
    def run(args, *, allowed=(0,)):
        cmd = ['timeout', '-k', '2s', '15s', *map(str, args)]
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, timeout=18)
        assert p.returncode in allowed, (cmd, p.returncode, p.stdout[:180], p.stderr[-800:])
        return p
    with tempfile.TemporaryDirectory(prefix='sov-arm64-') as td:
        tmp = Path(td)
        def build(name, source, compiler=cc):
            src, out = tmp / (name + '.sov'), tmp / name
            src.write_text(unsafe_tasks(source))
            p = run(['qemu-aarch64', compiler, src, '-o', out])
            assert out.read_bytes()[18:20] == b'\xb7\x00'
            return out, p
        def case(name, source, expected=b'', *, trap=False, reject=False, structural=None):
            if reject:
                src = tmp / (name + '.sov'); src.write_text(source)
                run(['qemu-aarch64', cc, src, '-o', tmp/name], allowed=(2,))
                rows.append(dict(name=name, rejected=True, passed=True)); return
            out, _ = build(name, source)
            p = run(['qemu-aarch64', out], allowed=(-4, -5, 132, 133) if trap else (0,))
            if not trap:
                assert p.stdout == expected and not p.stderr, (name, p.stdout[:200], expected[:200], p.stderr)
            if structural:
                structural(out.read_bytes())
            rows.append(dict(name=name, source_sha256=sha(source.encode()), stdout_sha256=sha(p.stdout), trapped=trap, passed=True))
            print('ok', name, flush=True)
            return out
        if a.section == 'bootstrap':
            generations = [cc]
            for i in range(1, 4):
                out = tmp / ('gen' + str(i))
                run(['qemu-aarch64', generations[-1], CORE, '-o', out, '--unsafe', '--allow-fs'])
                assert out.read_bytes()[18:20] == b'\xb7\x00'
                generations.append(out)
            hashes = [sha(p.read_bytes()) for p in generations]
            assert len(set(hashes)) == 1, hashes
            rows.append(dict(name='shipped==gen1==gen2==gen3', hashes=hashes, image_bytes=cc.stat().st_size, passed=True))
            print('ok shipped == gen1 == gen2 == gen3', hashes[0], flush=True)
        elif a.section == 'cfi':
            audit=module('arm_cfi_audit',ROOT/'tools/fast/cfi_entries.py')
            core=CORE.read_text();needle='  compile_src(nlen)\n'
            assert core.count(needle)==1
            src=tmp/'entry-audit.sov';src.write_text(core.replace(needle,needle+audit.PROBE))
            dc=tmp/'entry-audit'
            run(['qemu-aarch64',cc,src,'-o',dc,'--unsafe','--allow-fs'])
            out=tmp/'self-image'
            q=run(['qemu-aarch64',dc,CORE,'-o',out,'--unsafe','--allow-fs'])
            data=out.read_bytes();assert data==cc.read_bytes(),'entry inspection changed output'
            nums=list(map(int,q.stdout.split()))
            assert nums[0]==1936876912 and nums[-1]==1936876913
            pairs=list(zip(nums[1:-1:2],nums[2:-1:2]));assert len(pairs)>100
            code_at=audit.entry_file(data);pad=bytes.fromhex('5f2403d5')
            assert data[code_at:code_at+4]==pad
            for offset,word in pairs:
                assert word==int.from_bytes(pad,'little') and data[code_at+offset:code_at+offset+4]==pad,(offset,word)
            rows.append(dict(name='resolved-task-entries',task_entries=len(pairs),self_image_byte_equal=True,passed=True))
            for label,source,want in [('main',audit.FIXTURE,b'2\n'),('fallback',audit.FALLBACK,b'42\n'),('marked',audit.MARKED,b'42\n')]:
                case('entry-'+label,source,want)
        elif a.section == 'sealed':
            src=tmp/'run-source.sov';src.write_text(unsafe_tasks('main argc argv:\n    print argc\n    return 37\n'))
            before=set(tmp.iterdir())
            q=run(['qemu-aarch64','-strace',cc,'run',src],allowed=(2,37))
            trace=q.stderr.decode(errors='replace')
            assert set(tmp.iterdir())==before,'anonymous run created a disk image'
            assert 'memfd_create(' in trace and 'fcntl(' in trace,trace[-1800:]
            fd=re.search(r'memfd_create\([^\n]*\) = (\d+)',trace)
            assert fd,trace[-1800:]
            assert re.search(r'fcntl\('+fd[1]+r',F_ADD_SEALS,(?:0x0*f|15)\)\s+= 0',trace),trace[-1800:]
            assert 'execveat(' in trace or 'syscall 281' in trace,trace[-1800:]
            if q.returncode==37:
                assert q.stdout==b'1\n'
                status='program returned 37 under QEMU; no native ARM64 qualification'
            else:
                assert not q.stdout and b'cannot execute the in-memory program' in q.stderr
                failed_at=max(trace.rfind('execveat('),trace.rfind('syscall 281'))
                assert re.search(r'close\('+fd[1]+r'\)\s+= 0',trace[failed_at:]),trace[-1800:]
                status='QEMU cannot execute the sealed ARM64 memfd; native execveat NOT TESTED'
            events=[line for line in trace.splitlines() if any(x in line for x in ('memfd_create','fcntl(','fchmod(','execveat','syscall 281','close('+fd[1]+')'))]
            rows.append(dict(name='sealed-run-emulation-boundary',returncode=q.returncode,created_disk_image=False,all_four_seals=True,closed_after_exec_failure=q.returncode==2,trace_events=events,status=status,passed=True))
            out,_=build('persistent-run-source',src.read_text())
            q=run(['qemu-aarch64',out],allowed=(37,));assert q.stdout==b'1\n' and not q.stderr
            rows.append(dict(name='explicit-image-executes-under-QEMU',returncode=37,passed=True))
            print('ok',status,flush=True)
        elif a.section == 'control':
            enum = 'enum Color:\n    Red\n    Green\n    Blue\n'
            dispatch = enum + '''main:
    color: Green
    match color:
        Red:
            print 1
        Green:
            print 2
        Blue:
            print 3
'''
            def dense(image):
                sig = struct.pack('<4I', 0x10000089, 0xb8a0792a, 0x8b0a0129, 0xd61f0120)
                assert image.count(sig) == 1, 'missing native constant-time relative jump table'
                base = image.index(sig) + 16
                for i in range(3):
                    target = base + struct.unpack_from('<i', image, base+i*4)[0]
                    assert image[target:target+4] == struct.pack('<I', 0xd50324df), 'indirect arm lacks BTI JC'
            case('enum-dense-table', dispatch, b'2\n', structural=dense)
            case('enum-exhaustive-reject', dispatch.replace('        Blue:\n            print 3\n', ''), reject=True)
            case('enum-duplicate-reject', dispatch.replace('        Blue:', '        Red:'), reject=True)
            case('enum-inline-reject', dispatch.replace('        Green:\n            print 2', '        Green: print 2'), reject=True)
            case('enum-invalid-traps', dispatch.replace('color: Green','color: Green\n    p: addr_of color\n    poke_i64(p,0,99)'), trap=True)
            case('integer-negative-and-hole', '''Neg: -3
One: 1
main:
    v: Neg
    match v:
        _:
            print 9
        Neg:
            print 3
        One:
            print 1
    v: 0
    match v:
        One:
            print 1
        _:
            print 7
''', b'3\n7\n')
            case('integer-sparse', '''Lo: -2147483648
Hi: 2147483647
main:
    match Hi:
        Lo:
            print 1
        Hi:
            print 2
        _:
            print 3
''', b'2\n')
            case('match-loop-leave-defers', enum + '''main:
    i: 0
    as long as i < 5
        match Green:
            Red:
                print 1
            Green:
                defer print 7
                leave
            Blue:
                print 3
        i: i + 1
    print i
''', b'7\n0\n')
            case('nested-match', enum + '''main:
    match Green:
        Green:
            match Blue:
                Blue:
                    print 42
                _:
                    print 0
        _:
            print 9
''', b'42\n')
            case('tail-three-million', '''sumto n acc:
    if n is 0
        return acc
    return sumto(n - 1, acc + n)
main:
    print sumto(3000000, 0)
''', b'4500001500000\n')
            case('tail-parallel-arguments', '''rotate n a b c:
    if n is 0
        return a * 100 + b * 10 + c
    return rotate(n - 1,b,c,a)
main:
    print rotate(3000001,1,2,3)
''', b'231\n')
        elif a.section == 'optimizer':
            source = '''choose x mode:
    if mode is 1
        return x + 7
    return x * 3
add a b:
    c: a + b
    return c * 2
main argc argv:
    print choose(argc, 1)
    print choose(4, 0)
    print add(argc,20)
    total: 0
    i: 0
    as long as i < 100
        dead: i * 3
        total: total + ((argc & 7) + i)
        i: i + 1
    print total
'''
            normal = case('specialize-inline-cse-licm-loop', source, b'8\n12\n42\n5050\n')
            diagnostic_source = CORE.read_text().replace('IPS_DUMP: 0','IPS_DUMP: 1',1).replace('SSA_CHECK: 0','SSA_CHECK: 1',1)
            ds = tmp/'diagnostic.sov'; ds.write_text(diagnostic_source)
            dc = tmp/'diagnostic'
            run(['qemu-aarch64',cc,ds,'-o',dc,'--unsafe','--allow-fs'])
            emitted, p = build('diagnostic-program', source, dc)
            ints = list(map(int,p.stdout.split()))
            counts = [ints[i+1:i+3] for i in range(len(ints)-2) if ints[i] == 909]
            assert any(v[0] >= 1 and v[1] >= 1 for v in counts), counts
            assert emitted.read_bytes() == normal.read_bytes(), 'diagnostics changed target bytes'
            rows.append(dict(name='inlining-specialization-fired', counts=counts, ssa_checked=True, diagnostic_byte_equal=True, passed=True))
            pressure = 'opaque x:\n    if x < 0\n        print x\n    return x\nmain argc argv:\n'
            pressure += ''.join(f'    v{i}: opaque(argc + {i})\n' for i in range(13))
            pressure += '    print ' + ' + '.join('v'+str(i) for i in range(13)) + '\n'
            def bank(image):
                ws = struct.unpack('<'+'I'*(len(image)//4),image[:len(image)//4*4])
                saved_x28 = any(w & 0xffc003ff == 0xf90003fc for w in ws)
                restored_x28 = any(w & 0xffc003ff == 0xf94003fc for w in ws)
                saved_pair = any((w & 0xffc00000) == 0xa9000000 and (w & 31) == 27 and ((w >> 10) & 31) == 28 and ((w >> 5) & 31) == 31 for w in ws)
                restored_pair = any((w & 0xffc00000) == 0xa9400000 and (w & 31) == 27 and ((w >> 10) & 31) == 28 and ((w >> 5) & 31) == 31 for w in ws)
                assert saved_x28 or saved_pair, "x28 callee save not used"
                assert restored_x28 or restored_pair, "x28 callee restore not emitted"
            case('x19-through-x28-call-pressure', pressure, b'91\n', structural=bank)
            case('alias-stores-are-visible', '''change p:
    poke_i64(p,0,9)
    return 0
main:
    x: 3
    p: addr_of x
    change(p)
    print x
''', b'9\n')
            case('zero-trip-retains-checked-traps', '''main argc argv:
    bound: argc - 1
    i: 0
    x: 9223372036854775807
    as long as i < bound
        x: x + argc
        i: i + 1
    print x
''',b'9223372036854775807\n')
        elif a.section == 'values':
            # Exceed the shipped 74,000-value metadata window, then repeat
            # with a private 64-value/no-GPR compiler. No persisted cache.
            for frame in (0,32,65536,4000000,(1 << 32)+48):
                words=[0xd2800009+((frame & 65535) << 5)]
                for shift in (16,32,48):
                    if frame >> shift:
                        words.append(0xf2800009+((shift//16) << 21)+(((frame >> shift) & 65535) << 5))
                words.append(0xcb2963ff)
                assert frame_sizes(struct.pack('<'+'I'*len(words),*words))==[frame]
            count = 50000
            source = 'sum x:\n    s: x\n' + ''.join(f'    s: s + {i%7}\n' for i in range(count)) + '    return s\nmain argc argv:\n    print sum(argc)\n'
            core = CORE.read_text()
            assert core.count('IR_VMAX: 74000') == 1
            assert core.count('LAR_REGN: 16') == 1
            diagnostic_source = core.replace('IR_VMAX: 74000','IR_VMAX: 64',1).replace('LAR_REGN: 16','LAR_REGN: 0',1)
            ds = tmp/'small-values.sov'; ds.write_text(diagnostic_source)
            dc = tmp/'small-values'
            run(['qemu-aarch64',cc,ds,'-o',dc,'--unsafe','--allow-fs'])
            for tag,compiler in [('normal',cc),('small-values-no-GPR',dc)]:
                out,_ = build(tag,source,compiler)
                data = out.read_bytes()
                frames=frame_sizes(data)
                assert len(frames)==2 and max(frames) < 16384, (tag,frames)
                for argc in (1,2,5):
                    q=run(['qemu-aarch64',out,*(['arg']*(argc-1))])
                    assert q.stdout==f'{argc+sum(i%7 for i in range(count))}\n'.encode(),(tag,argc,q.stdout)
                rows.append(dict(name=tag,statements=count,runtime_cases=3,frame_bytes=frames,max_frame_bytes=max(frames),image_bytes=len(data),passed=True))
                print('ok',tag,'metadata grows; frame',max(frames),flush=True)
        elif a.section == 'float':
            oracle = module('arm_float_oracle', ROOT/'tools/fast/f64.py')
            sources, wants = [], []
            for op in oracle.OPS:
                for x in oracle.VALUES:
                    for y in oracle.VALUES:
                        sources.append(f'    print f64_{op}({oracle.as_signed(x)},{oracle.as_signed(y)})\n')
                        wants.append(oracle.py_op(op,x,y))
            out,_=build('ieee-matrix','main:\n'+''.join(sources))
            q=run(['qemu-aarch64',out]); vals=list(map(int,q.stdout.split()))
            assert len(vals)==len(wants),(len(vals),len(wants))
            for i,(actual,(kind,want)) in enumerate(zip(vals,wants)):
                u=actual & ((1<<64)-1)
                assert oracle.is_nan_bits(u) if kind=='nan' else actual==want if kind=='int' else u==want, (i,kind,hex(u),hex(want))
            rows.append(dict(name='IEEE-754-binary64-matrix', comparisons=len(vals), stdout_sha256=sha(q.stdout), passed=True))
            case('float-types-negation-mixed-and-nan', '''main:
    x: 1.5
    y: 2.0
    z: x + y * 3
    print bits_of_float(z)
    print -x < 0.0
    nan: float_of_bits(9221120237041090560)
    print nan < x
    print nan <= x
    print nan > x
    print nan >= x
    print nan is x
    print nan != x
    print f64_to_i64(sqrt(9.0))
    print f64_to_i64(9221120237041090560)
    print f64_to_i64(9218868437227405312)
    print f64_to_i64(-4503599627370496)
''', b'4620130267728707584\n1\n0\n0\n0\n0\n0\n1\n3\n0\n9223372036854775807\n-9223372036854775808\n')
            case('f32-narrow-widen-and-tail-guards', '''main:
    p: _sov_alloc(32)
    _sov_mem_set(p,165,32)
    poke_f32(p,7,1.5)
    print peek_i32(p,7)
    print bits_of_float(peek_f32(p,7))
    print peek_byte(p,6)
    print peek_byte(p,11)
''', b'1069547520\n4609434218613702656\n165\n165\n')
            case('typed-float-call-and-global-snapshot', '''g: 1.5
blend a b:
    x: float_of_bits(a)
    y: float_of_bits(b)
    return bits_of_float(x + y * 2.0)
snapshot:
    a: g
    g: 2.5
    return bits_of_float(a + g)
main argc argv:
    print snapshot()
    print blend(f64_from_i64(argc),f64_from_i64(3))
    print bits_of_float(-0.0)
    print f64_cmp(f64_sqrt(-4616189618054758400),f64_sqrt(-4616189618054758400))
''', b'4616189618054758400\n4619567317775286272\n-9223372036854775808\n2\n')
            values=[0.0,-0.0,1.5,-2.25,2**-149,2**-150,3*2**-150,2**-126,(2-2**-23)*2**127,float('inf'),-float('inf'),1+2**-24,1+3*2**-24]
            source='main:\n    p: _sov_alloc(8)\n';expected=bytearray()
            for v in values:
                bits=struct.unpack('<q',struct.pack('<d',v))[0]
                raw=struct.pack('<f',v);narrow=struct.unpack('<I',raw)[0]
                wide=struct.unpack('<q',struct.pack('<d',struct.unpack('<f',raw)[0]))[0]
                source+=f'    poke_f32(p,1,float_of_bits({bits}))\n    print peek_i32(p,1)\n    print bits_of_float(peek_f32(p,1))\n'
                expected.extend(f'{narrow}\n{wide}\n'.encode())
            case('f32-rounding-subnormals-and-infinities',source,bytes(expected))
        elif a.section == 'neon':
            source='''main:
    p: _sov_alloc(1024)
    n: 0
    as long as n <= 257
        offset: -31
        as long as offset <= 31
            i: 0
            as long as i < 1024
                poke_byte(p,i,(i * 37 + 11) & 255)
                i: i + 1
            _sov_mem_copy(p + 128 + offset,p + 128,n)
            i: 0
            as long as i < n
                if peek_byte(p,128 + offset + i) != ((128 + i) * 37 + 11) & 255
                    return 1
                i: i + 1
            offset: offset + 1
        _sov_mem_set(p + 1, n, n)
        if n > 0
            if peek_byte(p,n) != (n & 255)
                return 2
        n: n + 1
    print 42
'''
            # Comparisons bind tighter than bitwise operators in Sovren.
            source=source.replace('!= ((128 + i) * 37 + 11) & 255','!= (((128 + i) * 37 + 11) & 255)')
            case('NEON-memmove-overlap-and-byte-tails',source,b'42\n')
            case('NEON-reductions', '''main:
    a: _sov_alloc(136)
    b: _sov_alloc(136)
    i: 0
    as long as i < 17
        poke_i64(a,i * 8,i + 1)
        poke_i64(b,i * 8,2)
        i: i + 1
    print array_sum_i64(a,17)
    print dot_product_i64(a,b,17)
''',b'153\n306\n')
            case('NEON-binary64-reductions', '''main:
    a: _sov_alloc(136)
    b: _sov_alloc(136)
    i: 0
    as long as i < 17
        poke_i64(a,i * 8,f64_from_i64(i + 1))
        poke_i64(b,i * 8,f64_from_i64(2))
        i: i + 1
    print f64_to_i64(array_sum_f64(a,17))
    print f64_to_i64(dot_product_f64(a,b,17))
    print f64_to_i64(array_sum_f64(a,0))
    print f64_to_i64(dot_product_f64(a,b,0))
''',b'153\n306\n0\n0\n')
            case('NEON-protected-page-boundaries', '''main:
    s: syscall(222,0,12288,3,34,-1,0)
    d: syscall(222,0,12288,3,34,-1,0)
    if s < 0 or d < 0
        return 1
    syscall(226,s,4096,0,0,0,0)
    syscall(226,s + 8192,4096,0,0,0,0)
    syscall(226,d,4096,0,0,0,0)
    syscall(226,d + 8192,4096,0,0,0,0)
    _sov_mem_set(s + 4096,90,4096)
    n: 0
    as long as n <= 129
        _sov_mem_set(d + 8192 - n,165,n)
        _sov_mem_copy(d + 8192 - n,s + 8192 - n,n)
        _sov_mem_copy(d + 4096,s + 4096,n)
        if n > 0
            if peek_byte(d,8191) is not 90 or peek_byte(d,4096) is not 90
                return 2
        n: n + 1
    syscall(215,s,12288,0,0,0,0)
    syscall(215,d,12288,0,0,0,0)
    print 42
''',b'42\n')
        elif a.section == 'crypto':
            cap='main:\n    print hw_have()\n    print hw_sha_have()\n    print hw_crc_have()\n'
            out=case('auxv-capabilities',cap,b'1\n1\n1\n')
            source='use crypto/sha256\nmain:\n'
            expected=bytearray()
            lengths=list(range(0,130))+[255,256,257,511,512,513,4095,4096,4097]
            source+='    data: _sov_alloc(4100)\n    out: _sov_alloc(32)\n    i: 0\n    as long as i < 4100\n        poke_byte(data,i,(i * 37 + 11) & 255)\n        i: i + 1\n'
            for n in lengths:
                source+=f'    sha256_bytes(data,{n},out)\n    syscall(64,1,out,32,0,0,0)\n'
                expected.extend(hashlib.sha256(bytes((i*37+11)%256 for i in range(n))).digest())
            artifact=case('SHA256-hardware-139-known-answers',source,bytes(expected))
            image=artifact.read_bytes()
            cap_sha=struct.pack('<I',0xd3400000+6*65536+6*1024+352)
            assert cap_sha in image, 'missing SHA HWCAP dispatch'
            soft=tmp/'sha-software';soft.write_bytes(image.replace(cap_sha,struct.pack('<I',0xd2800000)));soft.chmod(0o755)
            q=run(['qemu-aarch64',soft]);assert q.stdout==expected
            rows.append(dict(name='SHA256-forced-software',cases=len(lengths),stdout_sha256=sha(q.stdout),passed=True))
            aes=module('arm_aes_oracle',ROOT/'tools/fast/aes_portable.py')
            expected=b''.join((ct+aes.PT)*2 for ct in aes.CTS)+bytes(13)+bytes([1,0,0])
            artifact=case('AES128-192-256-portable-and-dispatched',aes.SOURCE,expected)
            cap_aes=struct.pack('<I',0xd3400000+3*65536+3*1024+352)
            image=artifact.read_bytes();assert cap_aes in image
            soft=tmp/'aes-software';soft.write_bytes(image.replace(cap_aes,struct.pack('<I',0xd2800000)));soft.chmod(0o755)
            q=run(['qemu-aarch64',soft]);assert q.stdout==expected
            rows.append(dict(name='AES-forced-software',stdout_sha256=sha(q.stdout),passed=True))
            data=bytes((i*37+11)%256 for i in range(513));expected=bytearray();src='main:\n    p: _sov_alloc(513)\n    i: 0\n    as long as i < 513\n        poke_byte(p,i,(i * 37 + 11) & 255)\n        i: i + 1\n'
            lengths=list(range(0,130))+[255,256,257,511,512,513]
            for n in lengths:
                src+=f'    print bxor(hw_crc32(4294967295,p,{n}),4294967295)\n'
                expected.extend(f'{zlib.crc32(data[:n])}\n'.encode())
            artifact=case('CRC32-IEEE-hardware-lengths',src,bytes(expected))
            cap_crc=struct.pack('<I',0xd3400000+7*65536+7*1024+352)
            image=artifact.read_bytes();assert cap_crc in image
            soft=tmp/'crc-software';soft.write_bytes(image.replace(cap_crc,struct.pack('<I',0xd2800000)));soft.chmod(0o755)
            q=run(['qemu-aarch64',soft]);assert q.stdout==expected
            rows.append(dict(name='CRC32-forced-software',cases=len(lengths),stdout_sha256=sha(q.stdout),passed=True))
        elif a.section == 'goose':
            corpus=module('arm_goose_oracle',ROOT/'tools/fast/goose.py')
            requested=set(a.only.split(',')) if a.only else set(corpus.NAMES)
            assert requested and requested <= set(corpus.NAMES), 'unknown Goose workload'
            names=[n for n in corpus.NAMES if n in requested]
            for name in names:
                src=ROOT/'tests/goose'/(name+'.sov');csrc=ROOT/'tools/fast/twins/goose'/(name+'.c')
                out=tmp/name
                run(['qemu-aarch64',cc,src,'-o',out])
                cbin=tmp/(name+'.cbin')
                run(['cc','-O2',csrc,'-o',cbin])
                q=run(['qemu-aarch64',out]);c=run([cbin]);assert q.stdout==c.stdout,(name,q.stdout[:180],c.stdout[:180])
                rows.append(dict(name=name,source=str(src.relative_to(ROOT)),source_sha256=sha(src.read_bytes()),twin_source_sha256=sha(csrc.read_bytes()),image_sha256=sha(out.read_bytes()),twin_command=f'cc -O2 {csrc.relative_to(ROOT)} -o <temporary-C-image>',execution_command='qemu-aarch64 <temporary-image>',compiler_command=f'qemu-aarch64 {cc.relative_to(ROOT)} {src.relative_to(ROOT)} -o <temporary-image>',stdout_sha256=sha(q.stdout),stdout_bytes=len(q.stdout),passed=True))
                print('ok Goose',name,sha(q.stdout),flush=True)
        elif a.section == 'kernels':
            obj=tmp/'kernels.o';blob=tmp/'kernels.bin'
            run(['aarch64-linux-gnu-as',ROOT/'tools/fast/arm64_kernels.S','-o',obj])
            run(['aarch64-linux-gnu-objcopy','-O','binary','-j','.text',obj,blob])
            code=CORE.read_text().split('emit_arm_kernels:\n',1)[1].split('  arm_copy_addr:',1)[0]
            words=[int(v) for v in re.findall(r'^  emit4\((\d+)\)$',code,re.M)]
            assert struct.pack('<'+'I'*len(words),*words)==blob.read_bytes()
            rows.append(dict(name='assembler-matches-embedded-kernels',kernel_sha256=sha(blob.read_bytes()),bytes=len(blob.read_bytes()),passed=True))
    doc=dict(schema=1,section=a.section,gate_sha256=sha(Path(__file__).read_bytes()),host_system=platform.system(),host_kernel=platform.release(),host_architecture=platform.machine(),execution_runner='qemu-aarch64 user mode',native_verified=False,native_execveat='NOT TESTED: real ARM64 hardware unavailable' if platform.machine() not in ('aarch64','arm64') else 'not exercised by this QEMU gate',compiler_sha256=sha(cc.read_bytes()),core_sha256=sha(CORE.read_bytes()),runtime_sha256=sha((ROOT/'tools/fast/rt_arm64.sov').read_bytes()),timeout_s=TIMEOUT,virtual_memory_limit_bytes=1024**3,rows=rows,passed=bool(rows) and all(r['passed'] for r in rows))
    if a.output:
        out=ROOT/a.output;out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(doc,indent=2)+'\n')
    assert doc['passed'], 'empty or failed acceptance section'
    print('ARM64',a.section,'PASS',len(rows),'checks; QEMU only; Native Verified = false',flush=True)

if __name__=='__main__':
    main()
