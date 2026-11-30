#!/usr/bin/env python3
"""Agent 4 runtime/secret/IEEE/privacy regression checks; no persistent caches.

Run one section at a time under the shared WSL flock. Every child command has
an independent 15-second timeout; Python and children inherit a 1-GiB AS cap.
ARM results are QEMU execution only, never native hardware qualification.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import random
import re
import resource
import signal
import shutil
import struct
import subprocess
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[2]


def run(cmd, *, cwd=ROOT, data=None, preexec_fn=None, env=None):
    return subprocess.run(['timeout', '-k', '2s', '15s', *map(str, cmd)],
                          cwd=cwd, input=data, capture_output=True, timeout=18, preexec_fn=preexec_fn, env=env)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--lane', choices=['x86', 'arm'], default='x86')
    ap.add_argument('--compiler')
    ap.add_argument('--section', choices=['flow', 'memory', 'ieee', 'io', 'privacy', 'contract'], required=True)
    ap.add_argument('--output', type=Path)
    args = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    cc = (ROOT / (args.compiler or ('compilers/linux/compiler' if args.lane == 'x86'
                   else 'compilers/linux/arm64/compiler.arm64'))).resolve()
    prefix = [] if args.lane == 'x86' else ['qemu-aarch64']
    checks = []
    built_artifacts = {}
    temporary_directory_mode = 0
    with tempfile.TemporaryDirectory(prefix='sov-agent4-', dir=os.environ.get('TMPDIR')) as td:
        td = Path(td)
        temporary_directory_mode = td.stat().st_mode & 0o777
        assert temporary_directory_mode == 0o700

        def build(name, source, flags=(), reject=False):
            src, out = td / (name + '.sov'), td / name
            src.write_text(source)
            source_sha256 = hashlib.sha256(src.read_bytes()).hexdigest()
            p = run([*prefix, cc, src, '-o', out, *flags])
            if reject:
                assert p.returncode == 2 and b'secret value cannot' in p.stderr and not out.exists(), (name, p)
                built_artifacts[name] = dict(source_sha256=source_sha256)
                checks.append(dict(id=name, source_sha256=source_sha256, rejected=True))
            else:
                assert p.returncode == 0 and not p.stderr and out.is_file(), (name, p.returncode, p.stderr)
                mode = out.stat().st_mode & 0o777
                assert mode == 0o755, (name, oct(mode))
                built_artifacts[name] = dict(source_sha256=source_sha256,
                                             image_sha256=hashlib.sha256(out.read_bytes()).hexdigest(),
                                             executable_mode=mode)
            return out

        def case(name, source, want=b'', code=0, flags=()):
            out = build(name, source, flags)
            p = run([*prefix, out])
            assert (p.returncode, p.stdout) == (code, want), (name, p.returncode, p.stdout, p.stderr)
            checks.append(dict(id=name, exit=code,
                               source_sha256=built_artifacts[name]['source_sha256'],
                               image_sha256=built_artifacts[name]['image_sha256'],
                               executable_mode=built_artifacts[name]['executable_mode'],
                               output_sha256=hashlib.sha256(p.stdout).hexdigest(),
                               expected_stdout_sha256=hashlib.sha256(want).hexdigest()))
            return out

        if args.section == 'flow':
            denied = {
                'alias': 'main:\n    secret token: 7\n    alias: token\n    print alias\n',
                'arithmetic-rhs': 'main:\n    secret token: 7\n    print 1 + token\n',
                'reassignment': 'main:\n    secret token: 7\n    token: 9\n    print token\n',
                'parameter': 'sink token:\n    print token\nmain:\n    secret key: 7\n    sink(key)\n',
                'return-forward': 'source:\n    secret key: 7\n    return key\nforward:\n    return source()\nmain:\n    print forward()\n',
                'call-chain': 'outer key:\n    inner(key)\ninner x:\n    print x\nmain:\n    secret key: 7\n    outer(key)\n',
                'raw-store': 'main:\n    p: _sov_alloc(8)\n    secret key: 7\n    poke_i64(p,0,key)\n',
                'syscall-escape': 'main:\n    secret key: 7\n    syscall(1,1,key,8,0,0,0)\n',
                'global-escape': 'published: 0\nmain:\n    secret key: 7\n    published: key\n',
                'short-circuit-side-effect': 'effect:\n    print 1\n    return 1\nmain:\n    secret key: 7\n    x: key and effect()\n',
                'implicit-output': 'main:\n    secret key: 7\n    if key > 0\n        print 1\n',
                'secret-branch-only': 'main:\n    secret key: 7\n    if key > 0\n        x: 1\n    return 0\n',
                'secret-index': 'main:\n    values: array(i64,2)\n    secret index: 0\n    selected: values[index]\n    return 0\n',
                'secret-index-through-return': 'secret_index:\n    secret index: 1\n    return index\nmain:\n    values: array(i64,2)\n    selected: values[secret_index()]\n    return 0\n',
                'marked-entry-exit': '#~\nentry:\n    secret key: 7\n    return key\n',
                'deferred-global-escape': 'published: 0\nchild:\n    secret key: 7\n    defer published: key\nmain:\n    child()\n    print published\n',
                'deferred-output': 'main:\n    secret key: 7\n    defer print key\n',
                'address-escape': 'main:\n    secret key: 7\n    p: addr_of key\n    print p\n',
                'exit-status': 'main:\n    secret key: 7\n    return key\n',
                'recursive-flow': 'relay x n:\n    if n > 0\n        return relay(x,n - 1)\n    print x\nmain:\n    secret key: 7\n    relay(key,2)\n',
                'branch-assignment': 'main:\n    x: 0\n    if 1\n        secret y: 7\n        x: y\n    print x\n',
            }
            for name, source in denied.items():
                build(name, source, reject=True)
            # Arithmetic, aliases and user returns remain usable without output.
            case('accepted-and-wiped', '''identity x:
    return x + 1
child:
    secret key: 123
    alias: identity(key)
    return 0
main:
    child()
    print _sov_secret_last_word()
    print _sov_secret_last_byte()
    print _sov_secret_active()
    print _sov_secret_wipe_failures()
    return 0
''', b'0\n0\n0\n0\n')
            # Many simultaneously live secret-derived locals force homes and
            # spill slots; seven parameters exercise both target stack ABIs.
            source='combine a b c d e f g:\n    return a + b + c + d + e + f + g\nchild:\n    secret seed: 123\n'
            for index in range(128):
                source+=f'    v{index}: seed + {index}\n'
            source+='    total: combine(v0,v21,v42,v63,v84,v105,v127)\n'
            for index in range(128):
                source+=f'    total: total + v{index}\n'
            source+='    return 0\nmain:\n    child()\n    print _sov_secret_last_word()\n    print _sov_secret_last_byte()\n    print _sov_secret_active()\n    print _sov_secret_wipe_failures()\n    return 0\n'
            case('wide-secret-frames-and-seven-arguments',source,b'0\n0\n0\n0\n')
            case('literal-and-comment', '''main:
    # secret ignored: "unterminated comment
    print "secret token: 7"
    return 0
''', b'secret token: 7\n')
            case('ordinary-secret-parameter', '''derive tc secret out:
    return secret + out
main:
    print derive(0,20,22)
    return 0
''', b'42\n')
        elif args.section == 'memory':
            case('keep-multiple-owners', '''main:
    _sov_arena_save()
    _sov_arena_save()
    p: _sov_bump_alloc(32)
    poke_i64(p,0,77)
    keep(p)
    _sov_arena_restore()
    _sov_arena_restore()
    q: _sov_bump_alloc(32)
    print peek_i64(p,0)
    print p is not q
    return 0
''', b'77\n1\n', flags=('--unsafe',))
            case('mark-growth-6000', '''main:
    i: 0
    as long as i < 6000
        _sov_arena_save()
        _sov_bump_alloc(16)
        i: i + 1
    print _sov_arena_depth() >= 6000
    print _sov_arena_capacity() >= 6000
    i: 0
    as long as i < 6000
        _sov_arena_restore()
        i: i + 1
    print _sov_arena_scopes()
    return 0
''', b'1\n1\n0\n', flags=('--unsafe',))
            for name, expr, code in [('bad-global', 'addr_of target', 72),
                                     ('bad-unmapped', '4096', 72),
                                     ('bad-interior', 'p + 8', 71)]:
                case(name, 'target: 0\nmain:\n    p: _sov_alloc(32)\n    _sov_free(' + expr + ')\n', code=code, flags=('--unsafe',))
            case('nonsecret-free-retains-payload-and-reuses', '''main:
    p: _sov_heap_alloc(32)
    poke_i64(p,0,165)
    _sov_free(p)
    q: _sov_heap_alloc(32)
    print p is q
    print peek_i64(q,0)
    return 0
''', b'1\n165\n', flags=('--unsafe',))
            case('secret-free-wipes-and-retires', '''main:
    p: _sov_heap_alloc(32)
    _sov_secret_lockdown(p,32)
    poke_i64(p,0,165)
    poke_i64(p,8,165)
    _sov_free(p)
    print peek_i64(p,0)
    print peek_i64(p,8)
    print _sov_secret_active()
    return 0
''', b'0\n0\n0\n', flags=('--unsafe',))
            case('nonsecret-scope-retains-payload', '''main:
    _sov_arena_save()
    p: _sov_bump_alloc(32)
    poke_i64(p,0,165)
    _sov_arena_restore()
    print peek_i64(p,0)
    return 0
''', b'165\n', flags=('--unsafe',))
            if args.lane == 'x86':
                case('secret-scope-wipes', '''main:
    _sov_arena_save()
    p: _sov_bump_alloc(32)
    _sov_secret_lockdown(p,32)
    poke_i64(p,0,165)
    _sov_arena_restore()
    print peek_i64(p,0)
    return 0
''', b'0\n', flags=('--unsafe',))
            case('clear-active-stack-and-heap', """main:
    value: 165
    p: _sov_bump_alloc(32)
    q: _sov_heap_alloc(8192)
    poke_i64(p,0,165)
    poke_i64(q,0,165)
    _sov_secret_lockdown(addr_of value,8)
    print _sov_secret_active()
    _sov_secret_clear()
    print value
    print peek_i64(p,0)
    print peek_i64(q,0)
    print _sov_secret_active()
    print _sov_secret_wipe_failures()
    return 0
""", b'1\n0\n0\n0\n0\n0\n', flags=('--unsafe',))
            case('overlapping-registration-keeps-full-extent', '''main:
    unsafe:
        p: _sov_bump_alloc(32)
        _sov_secret_lockdown(p,8)
        _sov_secret_lockdown(p,32)
        print _sov_secret_active()
        _sov_secret_release(p,8)
        print _sov_secret_active()
        _sov_secret_release(p,32)
        print _sov_secret_active()
        return 0
''', b'1\n1\n0\n')
            # A shared observation slot survives child exit, proving stores
            # occurred before normal, explicit, stop and allocator-error exits.
            mmap_nr = 9 if args.lane == 'x86' else 222
            for tag, ending, status in [('return','return 0',0),
                                        ('sys-exit','sys_exit(7)',7),
                                        ('stop','stop',0),
                                        ('allocator-error','_sov_free(4096)',72)]:
                source = f"""use sys
child p:
    _sov_secret_lockdown(p,8)
    {ending}
main:
    p: syscall({mmap_nr},0,4096,3,33,0 - 1,0)
    if p < 0
        return 90
    poke_i64(p,0,165)
    pid: sys_fork()
    if pid < 0
        return 91
    if pid is 0
        child(p)
        sys_exit(0)
    print sys_wait(pid)
    print peek_i64(p,0)
    return 0
"""
                case('wipe-before-' + tag, source,
                     f'{status * 256}\n0\n'.encode(), flags=('--unsafe','--allow-fs'))
            if args.lane=='x86':
                case('wipe-before-initial-lock-failure', """use sys
child p:
    f: _sov_bump_alloc(32)
    j: _sov_bpf_ins(f,0,32,0,0,0)
    j: _sov_bpf_ins(f,j,21,0,1,149)
    j: _sov_bpf_ins(f,j,6,0,0,327681)
    j: _sov_bpf_ins(f,j,6,0,0,2147418112)
    prog: _sov_bump_alloc(16)
    poke_i64(prog,0,j)
    poke_i64(prog,8,f)
    if _sov_prctl(22,2,prog,0,0) is not 0
        sys_exit(91)
    _sov_secret_lockdown(p,8)
    sys_exit(92)
main:
    p: syscall(9,0,4096,3,33,0 - 1,0)
    if p < 0
        return 90
    poke_i64(p,0,165)
    pid: sys_fork()
    if pid < 0
        return 91
    if pid is 0
        child(p)
    print sys_wait(pid)
    print peek_i64(p,0)
    return 0
""", b'19200\n0\n', flags=('--unsafe','--allow-fs'))
            # Explicit lockdown protects subsequent bump growth and new slabs.
            image = case('dynamic-lockdown', '''use secret
main:
    print secret_lockdown()
    p: _sov_bump_alloc(65537)
    q: _sov_heap_alloc(8192)
    poke_i64(p,0,165)
    poke_i64(q,0,165)
    print _sov_prctl(3,0,0,0,0)
    return 0
''', b'1\n0\n' if args.lane == 'x86' else b'1\n1\n', flags=('--unsafe',)) if args.lane == 'x86' else None
            if image:
                trace = td / 'secret.trace'
                p = run(['strace', '-qq', '-e', 'trace=mlock,munlock,madvise,prctl', '-o', trace, image])
                log = trace.read_text()
                assert p.returncode == 0 and log.count('mlock(') >= 3, log
                assert 'PR_SET_DUMPABLE, SUID_DUMP_DISABLE' in log or 'PR_SET_DUMPABLE, 0' in log, log
                assert 'MADV_DONTNEED) = 0' in log and 'MADV_REMOVE' not in log, log
                assert 'MADV_DONTDUMP) = 0' in log and 'MADV_WIPEONFORK) = 0' in log, log
                checks.append(dict(id='dynamic-lock-and-cleanup-syscalls', passed=True))
            if args.lane == 'x86':
                status_source = '''use secret
main:
    print secret_lockdown()
    print 999
    return 0
'''
                for tag, injection, expected, code, syscall_pattern in [
                    ('prctl-set-dumpable-EPERM', 'prctl:error=EPERM:when=1', b'', 79,
                     r'prctl\(PR_SET_DUMPABLE, SUID_DUMP_DISABLE\) = -1 EPERM .*INJECTED'),
                    ('prctl-get-dumpable-EPERM', 'prctl:error=EPERM:when=5', b'0\n999\n', 0,
                     r'prctl\(PR_GET_DUMPABLE\).* = -1 EPERM .*INJECTED'),
                    ('mlock-EPERM', 'mlock:error=EPERM:when=1', b'0\n999\n', 0,
                     r'mlock\(.* = -1 EPERM .*INJECTED'),
                ]:
                    out = build('secret-' + tag, status_source, ('--unsafe',))
                    trace = td / (tag + '.trace')
                    command = ['strace', '-qq', '-e', 'trace=prctl,mlock,madvise',
                               '-e', 'inject=' + injection, '-o', trace, out]
                    p = run(command)
                    log = trace.read_text()
                    assert (p.returncode, p.stdout) == (code, expected), (tag, p.returncode, p.stdout, p.stderr)
                    assert re.search(syscall_pattern, log), (tag, log)
                    assert log.count('(INJECTED)') == 1, (tag, log)
                    checks.append(dict(id=tag, run_command=['timeout', '-k', '2s', '15s', *map(str, command)],
                                       exit=p.returncode, stdout_sha256=hashlib.sha256(p.stdout).hexdigest(),
                                       expected_stdout_sha256=hashlib.sha256(expected).hexdigest(),
                                       source_sha256=built_artifacts['secret-' + tag]['source_sha256'],
                                       image_sha256=built_artifacts['secret-' + tag]['image_sha256'],
                                       executable_mode=built_artifacts['secret-' + tag]['executable_mode'],
                                       trace_sha256=hashlib.sha256(log.encode()).hexdigest(),
                                       injected_failure_count=log.count('(INJECTED)'), passed=True))
            # Snapshot errors must be reported, never success after a partial lock.
            if args.lane == 'x86':
                case('future-lock-failure', '''use secret
main:
    secret_lockdown()
    f: _sov_bump_alloc(32)
    j: _sov_bpf_ins(f,0,32,0,0,0)
    j: _sov_bpf_ins(f,j,21,0,1,149)
    j: _sov_bpf_ins(f,j,6,0,0,327681)
    j: _sov_bpf_ins(f,j,6,0,0,2147418112)
    prog: _sov_bump_alloc(16)
    poke_i64(prog,0,j)
    poke_i64(prog,8,f)
    _sov_prctl(22,2,prog,0,0)
    _sov_bump_alloc(65536)
    print 999
''', code=75, flags=('--unsafe',))
        elif args.section == 'ieee':
            values = ['0.0', '-0.0', '9.2e18', '9223372036854775808.0',
                      '18446744073709551615.0', '0.123456789012345678901234567890',
                      '1e309', '1e-400', '5e-324', '2.2250738585072014e-308',
                      '1.7976931348623157e308', '1e-324',
                      '2.4703282292062327e-324', '2.4703282292062328e-324',
                      '9007199254740993.0',
                      '1.00000000000000011102230246251565404236316680908203125',
                      '1.000000000000000111022302462515654042363166809082031250000001']
            half_sub=str(5**1075)
            half_sub='0.'+'0'*(1075-len(half_sub))+half_sub
            half_one='1.00000000000000011102230246251565404236316680908203125'
            midpoint=2**1024-2**970
            values += [half_sub, half_sub+'0'*1000+'1', half_one+'0'*1000+'1',
                       str(midpoint)+'.0',str(midpoint-1)+'.0',
                       '1e999999999999999','1e-999999999999999']
            rng = random.Random(4)
            values += [''.join(str(rng.randrange(10)) for _ in range(rng.randrange(1,100)))
                       + 'e' + str(rng.randrange(-400,310)) for _ in range(250)]
            source = 'main:\n' + ''.join('    print ' + v + '\n' for v in values)
            expected = b''.join((str(struct.unpack('<q', struct.pack('<d', float(v)))[0])+'\n').encode() for v in values)
            case('decimal-bit-exact-' + str(len(values)), source, expected)
            spec = importlib.util.spec_from_file_location('f64_reference', ROOT / 'tools/fast/f64.py')
            ref = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(ref)
            vals = ref.VALUES
            source = 'use f64\nmain:\n'
            expected = []
            for a in vals:
                for b in vals:
                    sa, sb = ref.as_signed(a), ref.as_signed(b)
                    source += f'    a: {sa}\n    b: {sb}\n'
                    for op in ref.OPS:
                        source += f'    print f64_{op}(a,b)\n'
                        expected.append(ref.py_op(op,a,b))
            image = build('binary64-matrix', source, ('--unsafe',))
            p = run([*prefix, image])
            assert p.returncode == 0 and not p.stderr, (p.returncode, p.stderr)
            got = list(map(int,p.stdout.split()))
            assert len(got) == len(expected)
            for actual, (kind, want) in zip(got,expected):
                assert ref.is_nan_bits(actual & ((1 << 64)-1)) if kind == 'nan' else actual == (want if kind == 'int' else ref.as_signed(want)), (actual,kind,want)
            checks.append(dict(id='binary64-matrix', operations=len(expected), passed=True))
            source='main:\n'
            expected=[]
            for a in vals:
                for b in vals:
                    source+=f'    a: bits_to_f64({ref.as_signed(a)})\n    b: bits_to_f64({ref.as_signed(b)})\n'
                    for op,symbol in [('add','+'),('sub','-'),('mul','*'),('div','/')]:
                        source+=f'    print f64_to_bits(a {symbol} b)\n'
                        expected.append(ref.py_op(op,a,b))
            image=build('native-binary64-matrix',source)
            p=run([*prefix,image])
            assert p.returncode==0 and not p.stderr,(p.returncode,p.stderr)
            got=list(map(int,p.stdout.split()))
            assert len(got)==len(expected)
            for actual,(kind,want) in zip(got,expected):
                assert ref.is_nan_bits(actual & ((1<<64)-1)) if kind=='nan' else actual==ref.as_signed(want),(actual,kind,want)
            checks.append(dict(id='native-binary64-matrix',operations=len(expected),passed=True))
            source = '''main:
    nan: bits_to_f64(9221120237041090561)
    one: 1.0
    zero: 0.0
    negzero: -0.0
    print nan = one
    print nan != one
    print nan < one
    print nan <= one
    print nan > one
    print nan >= one
    print zero = negzero
    return 0
'''
            case('native-unordered-setp', source, b'0\n1\n0\n0\n0\n0\n1\n')
        elif args.section == 'io':
            path = str(td / 'output')
            lock = str(td / 'lock')
            data = b'abc' * 10001
            (td / 'input').write_bytes(data)
            source = f'''use file
use lock
main:
    data: file_read_all("{td / 'input'}")
    print _sov_strlen(data)
    print file_write_all("{path}",data)
    print lock_drop("{lock}")
    print lock_take("{lock}")
    print lock_take("{lock}")
    print lock_drop("{lock}")
    print lock_drop("{lock}")
    print file_write_all("/dev/full", "failure")
    return 0
'''
            image = case('io-and-lock-ownership', source, b'30003\n1\n0\n1\n0\n1\n0\n0\n', flags=('--unsafe','--allow-fs'))
            assert (td/'output').read_bytes() == data
            assert (td/'output').stat().st_mode & 0o777 == 0o644
            checks[-1].update(data_file_mode=0o644,
                              data_file_sha256=hashlib.sha256((td/'output').read_bytes()).hexdigest(),
                              expected_data_file_sha256=hashlib.sha256(data).hexdigest())
            missing = td / 'does-not-exist'
            empty = td / 'empty'
            empty.write_bytes(b'')
            missing_source = f'''use file
main:
    print file_size("{missing}") < 0
    print file_size("{empty}") is 0
    missing_data: file_read_all("{missing}")
    print missing_data is 0
    empty_data: file_read_all("{empty}")
    print empty_data is 0
    print _sov_strlen(empty_data)
    return 0
'''
            missing_expected = b'1\n1\n1\n0\n0\n'
            case('missing-versus-empty-file', missing_source, missing_expected, flags=('--unsafe','--allow-fs'))
            checks[-1].update(source_sha256=hashlib.sha256(missing_source.encode()).hexdigest(),
                              expected_stdout_sha256=hashlib.sha256(missing_expected).hexdigest())
            case('negative-size-preserves-existing-output', f'use file\nmain:\n    print file_write_bytes("{path}","bad",0 - 1)\n', b'0\n', flags=('--unsafe','--allow-fs'))
            assert (td/'output').read_bytes() == data
            secret_path=td/'private'
            case('secret-output-and-shred', f'use file\nmain:\n    print file_write_secret_all("{secret_path}","private")\n    print file_shred("{path}")\n', b'1\n1\n', flags=('--unsafe','--allow-fs'))
            assert secret_path.stat().st_mode & 0o777 == 0o600
            assert secret_path.read_bytes() == b'private' and not (td/'output').exists()
            if args.lane=='x86':
                retry_source=f'use file\nmain:\n    data: file_read_all("{td / "input"}")\n    if _sov_strlen(data) is not 30003\n        return 90\n    if file_write_all("{path}",data) is 0\n        return 91\n    return 0\n'
                retry_image=build('retry-io', retry_source, ('--unsafe','--allow-fs'))
                trace=td/'eintr.trace'
                p=run(['strace','-qq','-e','trace=read,write',
                       '-e','inject=read:error=EINTR:when=1',
                       '-e','inject=write:error=EINTR:when=1','-o',trace,retry_image])
                assert (p.returncode,p.stdout)==(0,b''), p
                assert (td/'output').read_bytes()==data
                eintr_log=trace.read_text()
                assert eintr_log.count('(INJECTED)')==2
                checks.append(dict(id='read-write-EINTR-retry',
                                   run_command=['timeout','-k','2s','15s','strace','-qq','-e','trace=read,write',
                                                '-e','inject=read:error=EINTR:when=1',
                                                '-e','inject=write:error=EINTR:when=1','-o',str(trace),str(retry_image)],
                                   exit=p.returncode,stdout_sha256=hashlib.sha256(p.stdout).hexdigest(),
                                   expected_stdout_sha256=hashlib.sha256(b'').hexdigest(),
                                   source_sha256=built_artifacts['retry-io']['source_sha256'],
                                   image_sha256=built_artifacts['retry-io']['image_sha256'],
                                   executable_mode=built_artifacts['retry-io']['executable_mode'],
                                   trace_sha256=hashlib.sha256(eintr_log.encode()).hexdigest(),
                                   injected_eintr_count=eintr_log.count('(INJECTED)'),
                                   output_file_sha256=hashlib.sha256((td/'output').read_bytes()).hexdigest(),
                                   expected_file_sha256=hashlib.sha256(data).hexdigest(),passed=True))
                short_path=td/'short-output'
                short_write_source=f'use file\nmain:\n    data: _sov_heap_alloc(8192)\n    _sov_mem_set(data,65,8192)\n    print file_write_bytes("{short_path}",data,8192)\n    return 0\n'
                out=build('short-write', short_write_source, ('--unsafe','--allow-fs'))
                def file_size_limit():
                    resource.setrlimit(resource.RLIMIT_FSIZE,(4096,4096))
                    signal.signal(signal.SIGXFSZ,signal.SIG_IGN)
                trace=td/'short-write.trace'
                p=run(['strace','-qq','-e','trace=write','-o',trace,out],preexec_fn=file_size_limit)
                log=trace.read_text()
                assert (p.returncode,p.stdout)==(0,b'0\n'),p
                assert short_path.read_bytes()==b'A'*4096
                assert re.search(r'write\([^\n]+8192\) += 4096',log) and 'EFBIG' in log,log
                checks.append(dict(id='partial-write-then-EFBIG',
                                   run_command=['timeout','-k','2s','15s','strace','-qq','-e','trace=write',
                                                '-o',str(trace),str(out)],
                                   resource_limits={'RLIMIT_FSIZE_bytes':4096,'SIGXFSZ':'ignored'},
                                   exit=p.returncode,stdout_sha256=hashlib.sha256(p.stdout).hexdigest(),
                                   expected_stdout_sha256=hashlib.sha256(b'0\n').hexdigest(),
                                   source_sha256=built_artifacts['short-write']['source_sha256'],
                                   image_sha256=built_artifacts['short-write']['image_sha256'],
                                   executable_mode=built_artifacts['short-write']['executable_mode'],
                                   trace_sha256=hashlib.sha256(log.encode()).hexdigest(),
                                   output_file_size=len(short_path.read_bytes()),
                                   output_file_mode=short_path.stat().st_mode & 0o777,
                                   output_file_sha256=hashlib.sha256(short_path.read_bytes()).hexdigest(),
                                   expected_partial_file_sha256=hashlib.sha256(b'A'*4096).hexdigest(),passed=True))
                secret_short_path=td/'secret-short-output'
                secret_short_source=f'''use file
main:
    buffer: _sov_heap_alloc(8192)
    _sov_mem_set(buffer,83,8192)
    print file_write_secret_bytes("{secret_short_path}",buffer,8192)
    return 0
'''
                secret_short_image=build('secret-partial-write',secret_short_source,('--unsafe','--allow-fs'))
                secret_trace=td/'secret-short-write.trace'
                p=run(['strace','-qq','-e','trace=write','-o',secret_trace,secret_short_image],
                      preexec_fn=file_size_limit)
                secret_log=secret_trace.read_text()
                secret_bytes=secret_short_path.read_bytes()
                assert (p.returncode,p.stdout)==(0,b'0\n'),(p.returncode,p.stdout,p.stderr)
                assert secret_bytes==b'S'*4096
                assert secret_short_path.stat().st_mode & 0o777 == 0o600
                assert re.search(r'write\([^\n]+8192\) += 4096',secret_log) and 'EFBIG' in secret_log,secret_log
                checks.append(dict(id='secret-write-partial-then-EFBIG',
                                   run_command=['timeout','-k','2s','15s','strace','-qq','-e','trace=write',
                                                '-o',str(secret_trace),str(secret_short_image)],
                                   resource_limits={'RLIMIT_FSIZE_bytes':4096,'SIGXFSZ':'ignored'},
                                   exit=p.returncode,
                                   observed_stdout=p.stdout.decode('utf-8','replace'),
                                   stdout_sha256=hashlib.sha256(p.stdout).hexdigest(),
                                   expected_stdout_sha256=hashlib.sha256(b'0\n').hexdigest(),
                                   source_sha256=built_artifacts['secret-partial-write']['source_sha256'],
                                   image_sha256=built_artifacts['secret-partial-write']['image_sha256'],
                                   executable_mode=built_artifacts['secret-partial-write']['executable_mode'],
                                   trace_sha256=hashlib.sha256(secret_log.encode()).hexdigest(),
                                   output_file_mode=secret_short_path.stat().st_mode & 0o777,
                                   output_file_size=len(secret_bytes),
                                   output_file_sha256=hashlib.sha256(secret_bytes).hexdigest(),
                                   expected_partial_file_sha256=hashlib.sha256(b'S'*4096).hexdigest(),
                                   passed=True))
                shred_path=td/'shred-victim';shred_path.write_bytes(b'private')
                shred_source=f'use file\nmain:\n    print file_shred("{shred_path}")\n'
                out=build('shred-failure',shred_source,('--unsafe','--allow-fs'))
                trace=td/'shred-failure.trace'
                p=run(['strace','-qq','-e','trace=fsync','-e','inject=fsync:error=EIO:when=1','-o',trace,out])
                shred_log=trace.read_text()
                shred_bytes=shred_path.read_bytes() if shred_path.exists() else b''
                assert (p.returncode,p.stdout)==(0,b'0\n'),p
                assert shred_path.is_file() and shred_path.stat().st_size==7
                assert '(INJECTED)' in shred_log
                checks.append(dict(id='shred-fsync-failure-keeps-inode',
                                   run_command=['timeout','-k','2s','15s','strace','-qq','-e','trace=fsync',
                                                '-e','inject=fsync:error=EIO:when=1','-o',str(trace),str(out)],
                                   exit=p.returncode,stdout_sha256=hashlib.sha256(p.stdout).hexdigest(),
                                   expected_stdout_sha256=hashlib.sha256(b'0\n').hexdigest(),
                                   source_sha256=built_artifacts['shred-failure']['source_sha256'],
                                   image_sha256=built_artifacts['shred-failure']['image_sha256'],
                                   executable_mode=built_artifacts['shred-failure']['executable_mode'],
                                   trace_sha256=hashlib.sha256(shred_log.encode()).hexdigest(),
                                   injected_eio_count=shred_log.count('(INJECTED)'),
                                   path_preserved=shred_path.is_file(),output_file_size=len(shred_bytes),
                                   output_file_sha256=hashlib.sha256(shred_bytes).hexdigest(),passed=True))
            fifo = td / 'short-read.fifo'
            os.mkfifo(fifo, 0o600)
            short_read_source = f'''use file
main:
    value: file_read_all("{fifo}")
    print value
    return 0
'''
            short_read_image = build('read-short-stream', short_read_source, ('--unsafe','--allow-fs'))
            short_read_trace = td / 'short-read.trace'
            writer_errors = []
            def stream_two_short_reads():
                try:
                    with open(fifo, 'wb', buffering=0) as stream:
                        stream.write(b'abc')
                        deadline = time.monotonic() + 10
                        first_read_seen = False
                        while time.monotonic() < deadline:
                            try:
                                observed = short_read_trace.read_text()
                            except FileNotFoundError:
                                observed = ''
                            if re.search(r'read\(\d+, "abc", 8191\)\s+=\s+3', observed):
                                first_read_seen = True
                                break
                            time.sleep(0.001)
                        if not first_read_seen:
                            raise AssertionError('the first short FIFO read did not complete')
                        stream.write(b'def')
                except BaseException as exc:
                    writer_errors.append(repr(exc))
            writer = threading.Thread(target=stream_two_short_reads, daemon=True)
            writer.start()
            p = run(['strace','-qq','-e','trace=read','-o',short_read_trace,*prefix,short_read_image])
            writer.join(timeout=2)
            assert not writer.is_alive(), 'FIFO writer did not finish'
            assert not writer_errors, writer_errors
            assert (p.returncode,p.stdout,p.stderr)==(0,b'abcdef\n',b''), p
            trace_text = short_read_trace.read_text()
            assert re.search(r'read\(\d+, "abc", 8191\)\s+=\s+3', trace_text), trace_text
            assert re.search(r'read\(\d+, "def", 8188\)\s+=\s+3', trace_text), trace_text
            short_expected = b'abcdef\n'
            partial_reads = [line for line in trace_text.splitlines() if '"abc"' in line or '"def"' in line]
            checks.append(dict(id='read-short-stream-two-partial-reads',
                               run_command=['timeout','-k','2s','15s','strace','-qq','-e','trace=read',
                                            '-o',str(short_read_trace),*prefix,str(short_read_image)],
                               exit=p.returncode,
                               observed_stdout=p.stdout.decode('utf-8','replace'),
                               stdout_sha256=hashlib.sha256(p.stdout).hexdigest(),
                               expected_stdout_sha256=hashlib.sha256(short_expected).hexdigest(),
                               source_sha256=built_artifacts['read-short-stream']['source_sha256'],
                               image_sha256=built_artifacts['read-short-stream']['image_sha256'],
                               executable_mode=built_artifacts['read-short-stream']['executable_mode'],
                               trace_sha256=hashlib.sha256(trace_text.encode()).hexdigest(),
                               observed_partial_reads=partial_reads,passed=True))
            victim = td / 'victim'
            victim.write_text('safe')
            victim_hash=hashlib.sha256(victim.read_bytes()).hexdigest()
            (td/'link').symlink_to(victim)
            case('nofollow-output', f'use file\nmain:\n    print file_write_all("{td / "link"}","bad")\n', b'0\n', flags=('--unsafe','--allow-fs'))
            assert victim.read_text() == 'safe'
            checks[-1].update(victim_sha256=victim_hash,
                              expected_victim_sha256=hashlib.sha256(b'safe').hexdigest(),
                              victim_preserved=hashlib.sha256(victim.read_bytes()).hexdigest()==victim_hash)
            case('lock-copies-caller-owned-path', f"""use lock
main:
    p: _sov_heap_alloc(512)
    _sov_mem_copy(p,"{lock}",{len(lock) + 1})
    print lock_take(p)
    print lock_drop(p)
    print _sov_strlen(p)
    _sov_free(p)
    return 0
""", f'1\n1\n{len(lock)}\n'.encode(), flags=('--unsafe','--allow-fs'))
            case('wait-error-preserves-negative-syscall', '''use sys
main:
    status: sys_wait(0 - 1)
    print status < 0
    return 0
''', b'1\n', flags=('--unsafe',))
            case('fork-cannot-drop-parent-lock', f"""use lock
main:
    print lock_take("{lock}")
    pid: sys_fork()
    if pid < 0
        return 91
    if pid is 0
        sys_exit(lock_drop("{lock}"))
    print sys_wait(pid)
    print lock_drop("{lock}")
    return 0
""", b'1\n0\n1\n', flags=('--unsafe','--allow-fs'))
            case('rand-above-u32', '''use rand
main:
    i: 0
    as long as i < 64
        n: rand_below(1099511627776)
        if n < 0 or n >= 1099511627776
            return 9
        i: i + 1
    print 1
''', b'1\n', flags=('--unsafe',))
        elif args.section == 'contract':
            # Default safe-memory assertions: rejection or a deliberate checked
            # failure is required; a host segmentation fault is never a pass.
            probes = {
                'definite-initialization': 'main:\n    if 0\n        value: 7\n    print value\n',
                'raw-access-without-lexical-unsafe': 'main:\n    p: _sov_alloc(8)\n    poke_i64(p,0,42)\n    print peek_i64(p,0)\n',
                'checked-null-base': 'main:\n    print bounds_i64(0,0,1)\n',
                'checked-scale-wrap': 'use core/slice\nmain:\n    p: slice_new(8)\n    print bounds_i64(p,2305843009213693952,2305843009213693953)\n',
            }
            for name, source in probes.items():
                src,out=td/(name+'.sov'),td/name
                src.write_text(source)
                p=run([*prefix,cc,src,'-o',out])
                row=dict(id=name,compile_exit=p.returncode,
                         rejected=p.returncode!=0,contract_satisfied=p.returncode!=0)
                if p.returncode==0:
                    p=run([*prefix,out])
                    row.update(runtime_exit=p.returncode,stdout=p.stdout.decode(errors='replace'))
                    # A host SIGSEGV is not a deliberate checked-memory trap.
                    row['contract_satisfied'] = name.startswith('checked-') and p.returncode in (-4,-5,77,78,132,133)
                checks.append(row)
            case('initialized-both-arms', 'main:\n    if 1\n        x: 17\n    if not\n        x: 19\n    print x\n', b'17\n')
            case('initialized-parameter-and-loop', 'read x:\n    i: 0\n    as long as i < 4\n        x: x + i\n        i: i + 1\n    return x\nmain:\n    print read(10)\n', b'16\n')
            for tag, source in {
                'raw-wrapper': 'read p:\n    unsafe:\n        return peek_i64(p,0)\nmain:\n    print read(0)\n',
                'ffi': 'main:\n    cfunc(0)\n',
                'unsafe-cast': 'main:\n    value: as text 42\n    print value\n',
                'unsafe-address': 'main:\n    x: 1\n    p: addr_of x\n',
                'loop-may-not-run': 'main:\n    as long as 0\n        x: 5\n    print x\n',
                'text-kind-change': 'main:\n    p: "text"\n    p: 0\n    print p\n',
                'text-mixed-return': 'message x:\n    if x\n        return "text"\n    return 0\nmain:\n    print message(1)\n',
                'text-fallthrough': 'message x:\n    if x\n        return "text"\nmain:\n    print message(0)\n',
                'text-no-local-fallthrough': 'message:\n    if 0\n        return "text"\nmain:\n    print message()\n',
                'text-literal-arithmetic': 'message:\n    return "text" + 999999999\nmain:\n    print message()\n',
                'wipe-outside-unsafe': 'main:\n    wipe "text"\n',

            }.items():
                src,out=td/(tag+'.sov'),td/tag
                src.write_text(source)
                p=run([*prefix,cc,src,'-o',out])
                assert p.returncode==2 and not out.exists(), (tag,p.returncode,p.stderr)
                checks.append(dict(id=tag,rejected=True,contract_satisfied=True))
            case('text-all-paths-return', 'message x:\n    if x\n        return "yes"\n    if not\n        return "no"\nmain:\n    print message(0)\n', b'no\n')
            case('checked-slices-and-subrange', 'use core/slice\nmain:\n    p: slice_new(32)\n    i: 0\n    as long as i < 4\n        bounds_poke(p,i,4,i + 10)\n        i: i + 1\n    q: slice_sub(p,8,16)\n    print bounds_i64(q,0,2)\n    print bounds_i64(q,1,2)\n    print slice_len(q)\n    print slice_free(p)\n', b'11\n12\n16\n1\n')
            for tag, body in {
                'slice-use-after-free-and-reuse': '    alias: slice_sub(p,0,8)\n    slice_free(p)\n    q: slice_new(8)\n    print bounds_i64(alias,0,1)\n',
                'slice-double-free': '    slice_free(p)\n    slice_free(p)\n',
                'slice-invalid-handle': '    print bounds_i64(9223372036854775807,0,1)\n',
                'slice-overrun': '    print bounds_i64(p,1,2)\n',
                'slice-negative-index': '    print bounds_i64(p,0 - 1,1)\n',
                'slice-sub-overrun': '    q: slice_sub(p,1,8)\n',
            }.items():
                out=build(tag,'use core/slice\nmain:\n    p: slice_new(8)\n'+body)
                p=run([*prefix,out])
                assert p.returncode in (77,78,-4,-5,132,133), (tag,p.returncode,p.stdout,p.stderr)
                checks.append(dict(id=tag,exit=p.returncode,contract_satisfied=True))
            if args.lane=='x86':
                out=build('stdout-eintr', 'main:\n    print 42\n    return 0\n')
                trace=td/'stdout-eintr.trace'
                p=run(['strace','-qq','-e','trace=write',
                       '-e','inject=write:error=EINTR:when=1','-o',trace,out])
                checks.append(dict(id='buffered-stdout-EINTR',runtime_exit=p.returncode,
                                   stdout=p.stdout.decode(errors='replace'),
                                   contract_satisfied=(p.returncode,p.stdout)==(0,b'42\n')))
            src,out=td/'duplicate.sov',td/'duplicate'
            src.write_text('repeat:\n    return 1\nrepeat:\n    return 2\nmain:\n    print repeat()\n')
            p=run([*prefix,cc,src,'-o',out])
            assert p.returncode==2 and b'duplicate' in p.stderr and not out.exists(), p
            checks.append(dict(id='P0.10-duplicate-task',rejected=True,contract_satisfied=True))
        elif args.section == 'privacy':
            source = 'use arg\nmain:\n    unsafe:\n        print arg_count()\n        print arg_at(1)\n        return 0\n'
            image = build('argv', source)
            p = run([*prefix,image,'explicit'])
            assert (p.returncode,p.stdout) == (0,b'2\nexplicit\n'), p
            blob = image.read_bytes()
            for leak in [b'/proc/', b'/etc/', b'/root/', b'tools/fast/rt', b'library/', b'Elxan']:
                assert leak not in blob, leak
            other = td/'other';other.mkdir(mode=0o700)
            copied = other/'copy.sov';copied.write_text(source)
            second = td/'second'
            # Stage the tested compiler beside the runtime it was built against.
            # This keeps the foreign-CWD check independent of cwd-local libraries.
            runtime = td/'compiler-runtime';runtime.mkdir(mode=0o700)
            staged_cc = runtime/cc.name
            shutil.copy2(cc,staged_cc)
            (runtime/'library').symlink_to(ROOT/'library',target_is_directory=True)
            runtime_bits = runtime/'tools'/'fast'
            runtime_bits.mkdir(parents=True)
            rt_name = 'rt.sov' if args.lane == 'x86' else 'rt_arm64.sov'
            shutil.copy2(ROOT/'tools'/'fast'/rt_name,runtime_bits/rt_name)
            p = run([*prefix,staged_cc,copied,'-o',second],cwd=other)
            assert p.returncode == 0 and image.read_bytes() == second.read_bytes(), (p.returncode,p.stderr)
            assert image.stat().st_mode & 0o777 == 0o755
            checks.append(dict(id='argv-no-layout-leaks-deterministic',passed=True))
            if args.lane == 'x86':
                via_path=td/'path-image'
                env=dict(os.environ, PATH=str(runtime)+os.pathsep+os.defpath,
                         HOME='/nonexistent-agent4', SOURCE_DATE_EPOCH='7')
                p=run([staged_cc.name,copied,'-o',via_path],cwd=other,env=env)
                assert p.returncode==0 and via_path.read_bytes()==image.read_bytes(), (p.returncode,p.stderr)
                checks.append(dict(id='bare-PATH-foreign-CWD-AT_EXECFN',passed=True))

            if args.lane == 'x86':
                trace = td/'compile.trace'
                p = run(['strace','-qq','-e','trace=all','-o',trace,staged_cc,copied,'-o',second])
                log = trace.read_text()
                assert p.returncode == 0 and '/proc/' not in log and '/etc/' not in log, log[-2000:]
                allowed = {'execve','brk','arch_prctl','set_tid_address','set_robust_list',
                           'rseq','mmap','mprotect','munmap','mremap','madvise','open','openat',
                           'close','fstat','newfstatat','read','pread64','lseek','write','writev',
                           'fchmod','rename','unlink','prctl','seccomp','getrandom','exit','exit_group','stat','getpid'}
                calls = set(re.findall(r'^([a-z0-9_]+)\(',log,re.M))
                assert calls <= allowed, sorted(calls-allowed)
                # Atomic output naming uses only this process ID; same-inode
                # protection stats the two explicitly requested file paths.
                # Neither operation permits ambient host-file discovery.
                stat_paths=set(re.findall(r'^stat\("([^"]+)"',log,re.M))
                assert stat_paths <= {str(copied),str(second)}, sorted(stat_paths)
                pids=re.findall(r'^getpid\(\)\s*= (\d+)$',log,re.M)
                assert len(pids)<=1, pids
                if pids:
                    assert str(second)+'.sovtmp.'+pids[0] in log
                assert 'socket(' not in log and 'connect(' not in log
                assert 'O_NOFOLLOW' in log and '0700' in log and '0755' in log
                p = run(['strace','-qq','-e','trace=all','-o',trace,image,'explicit'])
                log = trace.read_text()
                assert p.returncode == 0
                assert not re.search(r'^(?:open|openat|readlink|readlinkat|socket|connect)\(',log,re.M), log
                checks.append(dict(id='compiler-and-runtime-syscall-allowlist',syscalls=sorted(calls),passed=True))
            # A hostile pre-existing temporary symlink may never modify target.
            victim = td/'victim';victim.write_text('safe')
            Path(str(second)+'.sovtmp').symlink_to(victim)
            p = run([*prefix,cc,copied,'-o',second])
            assert victim.read_text() == 'safe' and p.returncode == 0
            assert Path(str(second)+'.sovtmp').is_symlink()
            assert not list(td.glob('second.sovtmp.*'))
            p = run([*prefix,cc,copied,'-o',td/'absent'/'output'])
            assert p.returncode == 2 and not (td/'absent').exists()
            checks.append(dict(id='nofollow-atomic-and-failure-path',passed=True))
    inputs = ['tools/fast/runtime_contract.py',
              'tools/fast/rt.sov' if args.lane=='x86' else 'tools/fast/rt_arm64.sov',
              'tools/fast/native_core.sov' if args.lane=='x86' else 'tools/fast/native_core_arm64.sov',
              'library/crypto/secret.sov','library/io/file.sov',
              'library/os/sys_linux.sov','library/os/lock.sov']
    result = dict(lane=args.lane, section=args.section,
                  input_sha256={n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in inputs},
                  compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),
                  temporary_directory_mode=temporary_directory_mode,
                  checks=checks, passed=all(c.get('contract_satisfied',True) for c in checks),
                  audit_only=False,
                  limits='ARM is QEMU only. f16/f32 are checked library interchange-width APIs; native scalar lowering remains binary64. SIGKILL, hostile-kernel, external/unsafe copies and transient register erasure are outside the software cleanup guarantee.')
    if args.output:
        args.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result),flush=True)
    if not result["passed"]:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
