#!/usr/bin/env python3
"""Temporary seccomp storage, lazy heap and unchanged capability decisions."""
import argparse
import hashlib
import json
from pathlib import Path
import resource
import tempfile
from build_noopt import run, ROOT, SEED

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

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--output',type=Path);a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    rows=[]
    with tempfile.TemporaryDirectory(prefix='sov-start-filter-') as td:
        t=Path(td);src=t/'probe.sov';src.write_text(SOURCE)
        for fs,net in [(0,0),(1,0),(0,1),(1,1)]:
            image=t/f'{fs}-{net}'
            flags=(['--allow-fs'] if fs else [])+(['--allow-net'] if net else [])
            run([SEED,src,'-o',image,*flags])
            buffered=t/'buffered.sov'
            buffered.write_text(SOURCE.replace('    dummy: syscall(1,1,\"ready\\n\",6,0,0,0)\n','    print \"ready\"\n'))
            buffered_image=t/'buffered'
            run([SEED,buffered,'-o',buffered_image,*flags])
            assert run([buffered_image]).stdout==f'0\n{fs}\n{net}\nready\n1\n'.encode()
            trace=t/'trace'
            actual=run(['strace','-qq','-e','trace=mmap,munmap,prctl,write','-o',trace,image]).stdout
            assert actual==f'0\n{fs}\n{net}\nready\n1\n'.encode(),(fs,net,actual)
            log=trace.read_text()
            # Two successful installs each own one temporary page. Heap
            # initialization happens only after the lazy-state observations.
            import re
            pages=re.findall(r'mmap\(NULL, 4096, PROT_READ\|PROT_WRITE, MAP_PRIVATE\|MAP_ANONYMOUS, -1, 0\)\s+= (0x[0-9a-f]+)',log)
            assert len(pages)>=2,log
            before=log.split('ready',1)[0]
            sizes=[int(n) for n in re.findall(r'mmap\(NULL, ([0-9]+),',before)]
            assert sizes==[4096,4096],before
            for page in pages[:2]:assert f'munmap({page}, 4096)' in log,log
            assert log.count('PR_SET_SECCOMP, SECCOMP_MODE_FILTER')==2,log
            rows.append(dict(filesystem=bool(fs),network=bool(net),heap_lazy_before_program_allocation=True,repeat_install_passed=True,buffered_print_relocation_passed=True,temporary_pages_unmapped=2))
    report=dict(passed=True,compiler_sha256=hashlib.sha256(SEED.read_bytes()).hexdigest(),runtime_sha256=hashlib.sha256((ROOT/'tools/fast/rt.sov').read_bytes()).hexdigest(),checks=rows)
    if a.output:a.output.write_text(json.dumps(report,indent=2)+'\n')
    print('4 capability combinations; two copied filters, lazy heap and temporary-page cleanup each')

if __name__=='__main__':main()
