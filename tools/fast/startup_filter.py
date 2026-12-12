#!/usr/bin/env python3
"""Temporary seccomp storage, lazy heap and unchanged capability decisions."""
import argparse
import hashlib
import json
from pathlib import Path
import resource
import struct
from keyword_ids import function
import tempfile
from build_noopt import run, ROOT, SEED
from fixture_source import unsafe_tasks

SOURCE='''_sov_probe:
    print _sov_seccomp()
    path: "/dev/null"
    fd: syscall(2,path,0,0,0,0,0)
    print fd >= 0
    if fd >= 0
        dummy: syscall(3,fd,0,0,0,0,0)
    sock: syscall(41,2,1,0,0,0,0)
    print sock >= 0
    if sock >= 0
        dummy: syscall(3,sock,0,0,0,0,0)
    dummy: syscall(1,1,"ready\\n",6,0,0,0)
    print _sov_alloc(16) is not 0
    return 0
'''

# Freeze the preceding exact sets independently of the compacted emitter.
CORE_ALLOW = frozenset([0, 1, 3, 5, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 22, 23, 24, 25, 26, 27, 28, 32, 33, 35, 36, 38, 39, 56, 57, 58, 60, 61, 62, 63, 72, 73, 74, 75, 77, 91, 93, 96, 97, 98, 99, 102, 104, 107, 108, 110, 111, 112, 131, 149, 150, 157, 158, 186, 200, 202, 218, 228, 229, 230, 231, 232, 233, 234, 270, 271, 273, 281, 283, 286, 289, 290, 291, 292, 293, 302, 317, 318, 319, 334, 435, 436])
FS_ALLOW = frozenset([2, 4, 6, 21, 59, 76, 77, 78, 79, 80, 81, 82, 83, 84, 85, 86, 87, 88, 89, 90, 92, 94, 95, 257, 258, 259, 260, 261, 262, 263, 264, 265, 266, 267, 268, 269, 316, 322, 332, 437])
NET_ALLOW = frozenset([7, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 288, 299, 307])

def bpf_result(program, number, pid=0, arch=0xc000003e):
    accumulator, index, pc, scratch = 0, 0, 0, [0] * 16
    for _ in range(len(program) + 1):
        code, jt, jf, k = program[pc]
        if code == 32:
            values={0:number & 0xffffffff,4:arch,16:pid & 0xffffffff,20:(pid >> 32) & 0xffffffff}
            assert k in values,k
            accumulator = values[k]
        elif code == 0:
            accumulator = k
        elif code == 2:
            scratch[k] = accumulator
        elif code == 96:
            accumulator = scratch[k]
        elif code == 84:
            accumulator &= k
        elif code == 116:
            accumulator >>= k
        elif code == 124:
            assert 0 <= index < 32
            accumulator >>= index
        elif code == 7:
            index = accumulator
        elif code == 5:
            pc += k
        elif code in (21, 37, 53):
            take = accumulator == k if code == 21 else accumulator > k if code == 37 else accumulator >= k
            pc += jt if take else jf
        elif code == 6:
            return k
        else:
            raise AssertionError(('unsupported BPF instruction', code))
        pc += 1
        assert 0 <= pc < len(program)
    raise AssertionError('filter did not terminate')

def filter_oracle(t):
    runtime=(ROOT/'tools/fast/rt.sov').read_text()
    text='rt_allow_net: 0\nrt_allow_fs: 0\n'
    text+=''.join(function(runtime,n) for n in ('_sov_bpf_ins','_sov_bpf_allow','_sov_bpf_range','_sov_bpf_mask','_sov_seccomp'))
    text=text.replace('_sov_seccomp','filter_build').replace('_sov_','filter_')
    text+="""
filter_prctl op a b c d:
    if op is 22
        length: peek_i64(b,0)
        data: peek_i64(b,8)
        dummy: syscall(1,1,b,8,0,0,0)
        dummy: syscall(1,1,data,length * 8,0,0,0)
    return 0
main:
    fs: 0
    as long as fs < 2
        net: 0
        as long as net < 2
            rt_allow_fs: fs
            rt_allow_net: net
            if filter_build() is not 0
                return 3
            net: net + 1
        fs: fs + 1
    return 0
"""
    src,image=t/'filter.sov',t/'filter';src.write_text(text.replace('rt_allow_','filter_allow_'))
    run([SEED,src,'-o',image,'--unsafe'])
    raw=run([image]).stdout;at=0;rows=[]
    numbers=[*range(65536),0x3fffffff,0x40000000,0x40000001,0x400001b5,0x7fffffff,0x80000000,0xfffffffe,0xffffffff]
    for fs in (False,True):
        for net in (False,True):
            count=struct.unpack_from('<Q',raw,at)[0];at+=8
            program=list(struct.iter_unpack('<HBBI',raw[at:at+count*8]));at+=count*8
            allowed=CORE_ALLOW | {203,204} | (FS_ALLOW if fs else frozenset()) | (NET_ALLOW if net else frozenset())
            for number in numbers:
                assert bpf_result(program,number)==(0x7fff0000 if number in allowed else 0x50001),(fs,net,number)
            for number in (203,204):
                for pid in (1,127,0xffffffff,0x100000000,0x100000001,0xffffffffffffffff):
                    assert bpf_result(program,number,pid=pid)==0x50001,(number,pid)
            for number in numbers:
                assert bpf_result(program,number,arch=0x40000003)==0x50001,number
                assert bpf_result(program,number,arch=0xc00000b7)==0x50001,number
            rows.append(dict(filesystem=fs,network=net,instructions=count,checked_syscall_numbers=len(numbers),allowed_ids=sorted(allowed),affinity_only_pid_zero=True,wrong_architectures_denied=True))
    assert at==len(raw)
    return rows

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--output',type=Path);a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    rows=[]
    with tempfile.TemporaryDirectory(prefix='sov-start-filter-') as td:
        t=Path(td);filters=filter_oracle(t);src=t/'probe.sov';src.write_text(unsafe_tasks(SOURCE))
        for fs,net in [(0,0),(1,0),(0,1),(1,1)]:
            image=t/f'{fs}-{net}'
            flags=(['--allow-fs'] if fs else [])+(['--allow-net'] if net else [])
            run([SEED,src,'-o',image,*flags])
            buffered=t/'buffered.sov'
            buffered.write_text(unsafe_tasks(SOURCE.replace('    dummy: syscall(1,1,\"ready\\n\",6,0,0,0)\n','    print \"ready\"\n')))
            buffered_image=t/'buffered'
            run([SEED,buffered,'-o',buffered_image,*flags])
            assert run([buffered_image]).stdout==f'0\n{fs}\n{net}\nready\n1\n'.encode()
            trace=t/'trace'
            actual=run(['strace','-qq','-e','trace=mmap,munmap,prctl,write','-o',trace,image]).stdout
            assert actual==f'0\n{fs}\n{net}\nready\n1\n'.encode(),(fs,net,actual)
            log=trace.read_text()
            # The live TLS page precedes two temporary filter pages. Heap
            # initialization happens only after the lazy-state observations.
            import re
            pages=re.findall(r'mmap\(NULL, 4096, PROT_READ\|PROT_WRITE, MAP_PRIVATE\|MAP_ANONYMOUS, -1, 0\)\s+= (0x[0-9a-f]+)',log)
            assert len(pages)>=3,log
            before=log.split('ready',1)[0]
            sizes=[int(n) for n in re.findall(r'mmap\(NULL, ([0-9]+),',before)]
            assert sizes==[4096,4096,4096],before
            for page in pages[1:3]:assert f'munmap({page}, 4096)' in log,log
            assert f'munmap({pages[0]}, 4096)' not in log,log
            assert log.count('PR_SET_SECCOMP, SECCOMP_MODE_FILTER')==2,log
            rows.append(dict(filesystem=bool(fs),network=bool(net),heap_lazy_before_program_allocation=True,repeat_install_passed=True,buffered_print_relocation_passed=True,temporary_pages_unmapped=2,live_thread_local_page=1))
    report=dict(passed=True,compiler_sha256=hashlib.sha256(SEED.read_bytes()).hexdigest(),runtime_sha256=hashlib.sha256((ROOT/'tools/fast/rt.sov').read_bytes()).hexdigest(),checks=rows,filter_oracle=filters)
    if a.output:a.output.write_text(json.dumps(report,indent=2)+'\n')
    print('4 exact BPF allow sets over 65,545 syscall numbers each; two installs, lazy heap and temporary-page cleanup')

if __name__=='__main__':main()
