#!/usr/bin/env python3
"""Challenge guest process status, dependencies, artifact framing and cleanup."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tools/verification'))
from arm64_guest import _captured, _plan, _statuses, run_guest
from common import pins, report

C=r'''
#define _DEFAULT_SOURCE
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <time.h>
static int copy(const char *path) {
    int in=open("/proc/self/exe",O_RDONLY), out=open(path,O_WRONLY|O_CREAT|O_EXCL,0755);
    char buf[4096]; ssize_t n;
    if(in<0 || out<0) return 91;
    while((n=read(in,buf,sizeof buf))>0)
        if(write(out,buf,(size_t)n)!=n) return 92;
    return n || close(in) || close(out) ? 93 : 0;
}
int main(int argc,char **argv) {
    if(argc<2) return 94;
    if(!strcmp(argv[1],"copy")) {
        if(argc!=4 || copy(argv[2])) return 95;
        return atoi(argv[3]);
    }
    if(!strcmp(argv[1],"marker")) { puts("EXECUTED"); return 0; }
    if(!strcmp(argv[1],"signal")) { raise(SIGTERM); return 96; }
    if(!strcmp(argv[1],"hang")) {
        int fd=open("partial",O_WRONLY|O_CREAT|O_EXCL,0644);
        if(fd<0 || write(fd,"partial",7)!=7 || close(fd)) return 97;
        sleep(3); return 0;
    }
    if(!strcmp(argv[1],"tmp")) {
        int fd=open("/tmp/independent-io",O_WRONLY|O_CREAT|O_EXCL,0600);
        if(fd<0 || write(fd,"ok",2)!=2 || close(fd)) return 101;
        char bytes[2]; fd=open("/tmp/independent-io",O_RDONLY);
        if(fd<0 || read(fd,bytes,2)!=2 || memcmp(bytes,"ok",2) || close(fd)) return 102;
        return unlink("/tmp/independent-io") ? 103 : 0;
    }
    if(!strcmp(argv[1],"clock")) {
        struct timespec wall;
        if(clock_gettime(CLOCK_REALTIME,&wall)) return 109;
        printf("%lld\n",(long long)wall.tv_sec);
        return 0;
    }
    if(!strcmp(argv[1],"79")) return 79;
    if(!strcmp(argv[1],"leak")) {
        pid_t pid=fork(); if(pid<0) return 98;
        if(!pid) { usleep(150000); int fd=open("leaked",O_WRONLY|O_CREAT|O_EXCL,0644);
                   if(fd>=0) { if(write(fd,"leak",4)!=4) _exit(100); close(fd); } _exit(0); }
        return 0;
    }
    if(!strcmp(argv[1],"detached-leak")) {
        int ready[2]; if(pipe(ready)) return 104;
        pid_t pid=fork(); if(pid<0) return 105;
        if(!pid) {
            close(ready[0]);
            if(setsid()<0 || write(ready[1],"r",1)!=1) _exit(106);
            close(ready[1]); usleep(150000);
            int fd=open("detached",O_WRONLY|O_CREAT|O_EXCL,0644);
            if(fd>=0) { if(write(fd,"leak",4)!=4) _exit(107); close(fd); }
            _exit(0);
        }
        close(ready[1]); char byte;
        int ok=read(ready[0],&byte,1)==1; close(ready[0]);
        return ok ? 0 : 108;
    }
    if(!strcmp(argv[1],"pause")) { usleep(400000); return 0; }
    return 99;
}
'''

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--kernel',type=Path,default=os.environ.get('SOVREN_ARM64_KERNEL'))
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--artifacts',type=Path)
    a=p.parse_args()
    if not a.kernel or not a.kernel.is_file(): p.error('an explicit ARM64 Linux kernel is required')
    artifacts=a.artifacts or a.output.with_suffix('.artifacts')
    artifacts.mkdir(parents=True,exist_ok=False)
    before=pins()
    rows=[]
    def record(name,good,**detail):
        rows.append(dict(case=name,passed=bool(good),**detail))
        if not good: print('FAIL',name,detail,flush=True)
    def rejects(name,fn):
        try: fn()
        except (ValueError,IndexError): record(name,True)
        else: record(name,False)
    source=artifacts/'probe.c'; image=artifacts/'probe'
    source.write_text(C)
    command=['aarch64-linux-gnu-gcc','-O2','-static','-Wall','-Wextra','-Werror',str(source),'-o',str(image)]
    cc=subprocess.run(command,capture_output=True,timeout=30)
    (artifacts/'build.stdout').write_bytes(cc.stdout); (artifacts/'build.stderr').write_bytes(cc.stderr)
    record('independent-C-probe-build',cc.returncode==0,command=command,rc=cc.returncode)
    if cc.returncode==0:
        commands=[['/job/probe','copy','bad','41'], ['/job/bad','marker'],
                  ['/job/probe','copy','good','0'], ['/job/good','marker'],
                  ['/job/probe','signal'], ['/job/probe','marker'],
                  ['/job/probe','hang'], ['/job/probe','marker'],
                  ['/job/probe','79'], ['/job/probe','marker'],
                  ['/job/probe','leak'], ['/job/probe','pause'], ['/job/probe','tmp'],
                  ['/job/probe','detached-leak'], ['/job/probe','pause'], ['/job/probe','clock']]
        requires=[None,0,None,2,None,4,None,6,None,8,None,None,None,None,None,None]
        observed,exports=run_guest(kernel=a.kernel,inputs={'probe':image},commands=commands,
            exports=['bad','good','partial','leaked','detached'],requires=requires,
            evidence=artifacts/'guest',command_timeout=1.0)
        expected=[('exit',41,b''),('skipped',125,b''),('exit',0,b''),('exit',0,b'EXECUTED\n'),
                  ('signal',-15,b''),('skipped',125,b''),('timeout',124,b''),('skipped',125,b''),
                  ('exit',79,b''),('skipped',125,b''),('exit',0,b''),('exit',0,b''),('exit',0,b''),('exit',0,b''),('exit',0,b'')]
        clock = json.loads((artifacts/'guest/runner.json').read_text())['realtime_clock']
        origin = clock['host_snapshot_ns'] // 1000000000
        value = int(observed[-1]['stdout'].strip()) if observed[-1]['stdout'].strip().isdigit() else -1
        record('real-time-clock-follows-recorded-host-snapshot',
               observed[-1]['rc']==0 and observed[-1]['stderr']==b'' and origin <= value <= origin+120,
               host_snapshot_seconds=origin, guest_seconds=value)
        expected.append(('exit',0,observed[-1]['stdout']))
        for index,(row,want) in enumerate(zip(observed,expected)):
            for stream in ('stdout','stderr'):
                (artifacts/f'{index:02}.{stream}').write_bytes(row[stream])
            record('process-'+str(index), (row['status'],row['rc'],row['stdout'])==want and row['stderr']==b'',
                   status=row['status'],rc=row['rc'])
        record('failed-compiler-output-preserved',exports[0]==image.read_bytes())
        record('successful-compiler-output-preserved',exports[1]==image.read_bytes())
        record('timeout-partial-output-preserved',exports[2]==b'partial')
        record('orphan-child-killed',exports[3] is None)
        record('detached-orphan-child-killed',exports[4] is None)
    for name in ('lib/x', '/lib/../captures/stdout', '/captures/stdout', '/lib//evil', '/job/x'):
        rejects('system-path-'+name, lambda name=name:run_guest(
            kernel=a.kernel,inputs={'probe':image},commands=[['/job/probe','marker']],exports=[],
            evidence=artifacts/('bad-system-'+str(len(rows))),system_inputs={name:image}))
    for deadline in (1, 15, 120):
        record('integral-timeout-'+str(deadline),
               _plan([['/job/a']], [], float(deadline)) == _plan([['/job/a']], [], deadline))
    for name, deadline in (('fraction', 1.5), ('bool', True), ('nan', float('nan')),
                           ('infinity', float('inf')), ('zero', 0), ('over-limit', 121),
                           ('string', '15')):
        rejects('timeout-'+name, lambda deadline=deadline:_plan([['/job/a']], [], deadline))
    rejects('empty-plan',lambda:_plan([],[],15))
    rejects('dependency-self-cycle',lambda:_plan([['/job/a']],[],15,[0]))
    rejects('dependency-forward-edge',lambda:_plan([['/job/a'],['/job/b']],[],15,[1,None]))
    rejects('dependency-population-drift',lambda:_plan([['/job/a']],[],15,[]))
    rejects('dependency-bool-rejected',lambda:_plan([['/job/a'],['/job/b']],[],15,[None,False]))
    rejects('missing-completion',lambda:_statuses(b'SOVREN-VM RESULT 0 exit 0\n',1))
    rejects('fabricated-skip',lambda:_statuses(b'SOVREN-VM RESULT 0 skipped 125\nSOVREN-VM DONE 8\n',1))
    rejects('failed-dependency-executed',lambda:_statuses(
        b'SOVREN-VM RESULT 0 exit 1\nSOVREN-VM RESULT 1 exit 0\nSOVREN-VM DONE 8\n',2,[None,0]))
    rejects('duplicate-status',lambda:_statuses(
        b'SOVREN-VM RESULT 0 exit 0\nSOVREN-VM RESULT 0 exit 0\nSOVREN-VM DONE 8\n',1))
    rejects('truncated-artifact',lambda:_captured(b'\x01',[],1))
    rejects('invalid-artifact-completion',lambda:_captured(b'BROKEN',[],0))
    result=dict(schema=1,scope='Independent static C fault probe in ARM64 Linux guest; transport and status controls',
                rows=rows,total=len(rows),passed=sum(row['passed'] for row in rows),
                pass_all=bool(rows) and all(row['passed'] for row in rows),artifacts=str(artifacts))
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(result,indent=2)+'\n')
    print(f"ARM64 guest controls: {result['passed']}/{result['total']}")
    return report('arm64-guest-controls',rows,a.output,before,
                  execution_scope=result['scope'],artifacts=str(artifacts))

if __name__=='__main__': raise SystemExit(main())
