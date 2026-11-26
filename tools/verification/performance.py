#!/usr/bin/env python3
"""Fresh process-launch timing and exact-workload C differential performance gates."""
import argparse
import os
from pathlib import Path
import tempfile
from common import ROOT,constrain,pins,report,run,sha
LAUNCHER=r"""
#define _POSIX_C_SOURCE 200809L
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
static long long ns(void){struct timespec t;if(clock_gettime(CLOCK_MONOTONIC,&t))exit(2);return (long long)t.tv_sec*1000000000+t.tv_nsec;}
static int compare(const void*a,const void*b){long long x=*(const long long*)a,y=*(const long long*)b;return(x>y)-(x<y);}
int main(int argc,char**argv){
 if(argc<3)return 2;int n=atoi(argv[1]);if(n<1||n>31)return 2;long long samples[31];
 for(int i=0;i<n;i++){long long start=ns();pid_t p=fork();if(p<0)return 2;
  if(p==0){int fd=open("/dev/null",O_WRONLY);if(fd<0||dup2(fd,1)<0||dup2(fd,2)<0)_exit(126);close(fd);execv(argv[2],argv+2);_exit(127);}
  int st;if(waitpid(p,&st,0)<0||!WIFEXITED(st)||WEXITSTATUS(st))return 1;samples[i]=ns()-start;}
 qsort(samples,n,sizeof(samples[0]),compare);printf("%lld %lld\n",samples[n/2],samples[0]);return 0;}
"""
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--case",choices=("hello-compile","self-compile","startup","fib","lcg","tak"),required=True)
    ap.add_argument("--output",required=True,type=Path);a=ap.parse_args()
    constrain();before=pins();cpu=min(os.sched_getaffinity(0));os.sched_setaffinity(0,{cpu});rows=[]
    cc=ROOT/"compilers/linux/compiler"
    with tempfile.TemporaryDirectory(prefix="sov-perf-") as td:
        d=Path(td);c=d/"launch.c";c.write_text(LAUNCHER);launcher=d/"launch"
        build=run(["cc","-O2",c,"-o",launcher])
        if build["rc"]!=0:
            return report("performance", [dict(name="launcher",passed=False,result=build)],a.output,before)
        image=d/"program";source=ROOT/"tests/hello.sov";cmd=None;threshold=None;reference=None
        if a.case in {"hello-compile","self-compile"}:
            source=ROOT/("tools/fast/native_core.sov" if a.case=="self-compile" else "tests/hello.sov")
            cmd=[cc,source,"-o",image]
            if a.case=="self-compile":cmd.extend(["--unsafe","--allow-fs"])
            proof=run(cmd);threshold=30.0 if a.case=="self-compile" else 0.6
        elif a.case=="startup":
            source=d/"empty.sov";source.write_text("main:\n    return 0\n")
            proof=run([cc,source,"-o",image]);cmd=[image];threshold=0.30
        else:
            source=ROOT/f"tests/exec/{a.case}.sov";twin=ROOT/f"tools/fast/twins/{a.case}.c";native=d/"twin"
            proof=run([cc,source,"-o",image]);twin_build=run(["cc","-O3",twin,"-o",native])
            guest=run([image]) if proof["rc"]==0 and image.is_file() else None
            reference=run([native]) if twin_build["rc"]==0 and native.is_file() else None
            agrees=bool(guest and reference and (guest["rc"],guest["stdout"],guest["stderr"])==
                        (reference["rc"],reference["stdout"],reference["stderr"]) and guest["rc"]==0)
            rows.append(dict(name=a.case+"-differential",passed=agrees,build=proof,
                             twin_build=twin_build,execute=guest,oracle=reference))
            cmd=[image];threshold=1.0
        if proof["rc"]!=0 or not image.is_file():
            rows.append(dict(name=a.case,passed=False,result=proof))
        elif a.case in {"fib","lcg","tak"} and not rows[-1]["passed"]:
            pass
        else:
            measured=run([launcher,"7",*cmd])
            row=dict(name=a.case,passed=False,result=measured,threshold=threshold)
            if measured["rc"]==0:
                median,minimum=map(int,measured["stdout"].split());row.update(median_ns=median,min_ns=minimum)
                if a.case=="self-compile":
                    value=source.stat().st_size*1000/median;row.update(value=value,unit="MB/s",passed=value>=threshold)
                    assembler=ROOT/"sovren-assembler/sa";asm_source=ROOT/"sovren-assembler/sa.asm"
                    parity=dict(name="self-compile-assembler-parity",passed=False)
                    if assembler.is_file() and asm_source.is_file():
                        asm_command=[assembler,asm_source,d/"assembler-output"]
                        asm_proof=run(asm_command)
                        control=run([launcher,"7",*asm_command]) if asm_proof["rc"]==0 else asm_proof
                        parity.update(result=control,reference_source_sha256=sha(asm_source.read_bytes()),
                                      reference_command=list(map(str,asm_command)))
                        if control["rc"]==0:
                            asm_ns=int(control["stdout"].split()[0]);ratio=median/asm_ns
                            parity.update(value=ratio,unit="Sovren/assembler self-build",threshold=1.0,passed=ratio<=1.0)
                    rows.append(parity)
                elif reference is not None:
                    control=run([launcher,"7",native]);row["control"]=control
                    if control["rc"]==0:
                        control_ns=int(control["stdout"].split()[0]);ratio=median/control_ns
                        row.update(value=ratio,unit="Sovren/gcc-O3",passed=ratio<=threshold)
                else:
                    value=median/1e6;row.update(value=value,unit="ms",passed=value<=threshold)
            rows.append(row)
        source_hash=sha(source.read_bytes())
    return report("performance-"+a.case,rows,a.output,before,pinned_cpu=cpu,samples=7,
                  source_sha256=source_hash,
                  scope="x86-64 Linux; fresh child per sample; OS page cache is not flushed")
if __name__=="__main__":raise SystemExit(main())
