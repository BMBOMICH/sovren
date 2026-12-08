#!/usr/bin/env python3
"""Observe native x86 IBT and qualify CET under explicit CPU emulation.

The native observation is retained even when the host has no CET support.
The permitted fallback checks architectural IBT and SHSTK faults in Bochs,
with matching enforcement-disabled controls. Native and emulated evidence
remain distinct.
"""
import argparse
import json
import os
from pathlib import Path
import platform
import resource
import subprocess
import tempfile

SOURCE = r'''
#define _GNU_SOURCE
#include <cpuid.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <sys/syscall.h>
#include <unistd.h>
#include <signal.h>
static void fault(int sig, siginfo_t *info, void *ctx) {
    (void)ctx;
    ssize_t written;
    if (info->si_code == 10) written=write(1,"control_protection_fault=1\n",27);
    else written=write(1,"control_protection_fault=0\n",27);
    (void)written;
    _exit(128 + sig);
}
int main(void) {
    unsigned a,b,c,d;
    if (!__get_cpuid_count(7,0,&a,&b,&c,&d)) return 90;
    printf("cpu_ibt=%u\ncpu_shstk=%u\n",(d>>20)&1,(c>>7)&1);
    unsigned long status=0;
    long rc=syscall(SYS_arch_prctl,0x5005,&status);
    printf("shstk_status_rc=%ld\nshstk_status=%lu\n",rc,status);
    struct sigaction sa={0};sa.sa_sigaction=fault;sa.sa_flags=SA_SIGINFO;
    sigemptyset(&sa.sa_mask);
    if (sigaction(SIGSEGV,&sa,0)) return 91;
    unsigned char *p=mmap(0,4096,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
    if (p==MAP_FAILED) return 92;
    p[0]=0xc3; /* ret: deliberately NO endbr64 */
    if (mprotect(p,4096,PROT_READ|PROT_EXEC)) return 93;
    fflush(stdout);
    /* Explicit asm prevents a compiler-inserted NOTRACK prefix. */
    __asm__ volatile("call *%0" :: "r"(p) : "memory");
    puts("non_landing_indirect_call_returned=1");
    return munmap(p,4096)!=0;
}
'''


def run(cmd):
    return subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],
                          capture_output=True,timeout=18)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--output',type=Path)
    args=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3))
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    if platform.machine() != 'x86_64':
        result=dict(hardware_ibt_enforced=False,qualification='not an x86-64 host')
    else:
        with tempfile.TemporaryDirectory(prefix='sov-cfi-host-',dir=os.environ.get('TMPDIR')) as td:
            td=Path(td);src=td/'probe.c';out=td/'probe'
            src.write_text(SOURCE)
            p=run(['gcc','-O2','-Wall','-Wextra','-Werror','-fcf-protection=branch',
                   '-Wl,-z,ibt',src,'-o',out])
            assert p.returncode==0,p.stderr
            p=run([out])
            values={k:int(v) for k,v in (line.split('=',1) for line in p.stdout.decode().splitlines())}
            assert p.returncode in (0,139), (p.returncode,p.stdout,p.stderr)
            enforced=values.get('cpu_ibt')==1 and values.get('control_protection_fault')==1
            result=dict(host_arch=platform.machine(),kernel=platform.release(),probe=values,
                        probe_exit=p.returncode,hardware_ibt_enforced=enforced,
                        qualification=('control-protection fault on an indirect call to a non-pad target'
                                       if enforced else 'landing pads only; actual hardware IBT enforcement not observed'),
                        arm64='qualified separately by tools/verification/arm64_host.py')
    from cfi_emulated import qualify
    emulated = qualify()
    result.update(mode="emulated" if emulated["passed"] else "native",
                  emulated=emulated,
                  passed=result.get("hardware_ibt_enforced") is True or emulated["passed"])
    # Architectural emulation is useful, but it never certifies native CET.
    result['native_passed']=result.get('hardware_ibt_enforced') is True
    result['native_status']=('VERIFIED' if result['native_passed'] else
        'BLOCKED' if result.get('probe',{}).get('cpu_ibt') == 0 else 'UNVERIFIED')
    result['native_runner_note']='Requires CET-capable CPU and native kernel enforcement; emulated observations remain separate'
    if args.output:args.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result),flush=True)
    return 0 if result['passed'] else 1


if __name__=='__main__':raise SystemExit(main())
