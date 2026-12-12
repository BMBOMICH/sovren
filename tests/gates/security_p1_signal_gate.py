#!/usr/bin/env python3
"""Check current fatal exit 78 and observable secret-page cleanup."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import tempfile
import time

ROOT=Path(__file__).resolve().parents[2]
SIGNALS=(signal.SIGSEGV,signal.SIGABRT,signal.SIGTERM,signal.SIGINT)
SOURCE='''use sys
main:
    secret value: 42
    unsafe:
        ts: _sov_heap_alloc(16)
        poke_i64(ts, 0, 30)
        poke_i64(ts, 8, 0)
        syscall(35, ts, 0, 0, 0, 0, 0)
    return 0
'''
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--compiler',type=Path,default=ROOT/'compilers/linux/compiler')
    ap.add_argument('--logs',type=Path,default=Path(os.environ.get('SOVREN_LOG_DIR','/var/tmp/sovren_audit/candidate/logs')))
    args=ap.parse_args();args.logs.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='fatal-current-') as td:
        d=Path(td);source=d/'fatal.sov';image=d/'fatal';source.write_text(SOURCE)
        build=subprocess.run([str(args.compiler),str(source),'-o',str(image)],cwd=ROOT,capture_output=True,timeout=60)
        (args.logs/'fatal-build.stdout').write_bytes(build.stdout)
        (args.logs/'fatal-build.stderr').write_bytes(build.stderr)
        if build.returncode or not image.is_file():
            print('fatal cleanup: build failed; see log files');return 1
        # Wiping the stack must not destroy the return path to process exit.
        intrinsic=bytes.fromhex('4889c731c0fcf3aab8e7000000bf4e0000000f050f0b')
        if intrinsic not in image.read_bytes():
            print('fatal cleanup: stack-independent exit intrinsic missing');return 1
        rows=[]
        for sig in SIGNALS:
            trace=args.logs/f'fatal-{int(sig)}.strace';trace.unlink(missing_ok=True)
            proc=subprocess.Popen(['strace','-f','-yy','-o',str(trace),str(image)],cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            deadline=time.monotonic()+5;pid=None
            while time.monotonic()<deadline and proc.poll() is None:
                raw=trace.read_text() if trace.exists() else ''
                m=re.search(r'^(\d+) +(?:clock_nanosleep|nanosleep)\(',raw,re.M)
                if m:pid=int(m[1]);break
                time.sleep(.02)
            if pid is None:
                proc.kill();out,err=proc.communicate();rows.append({'signal':int(sig),'passed':False,'reason':'fixture did not reach sleep'});continue
            os.kill(pid,sig)
            try:out,err=proc.communicate(timeout=10)
            except subprocess.TimeoutExpired:
                os.kill(pid,signal.SIGKILL);proc.kill();out,err=proc.communicate()
            (args.logs/f'fatal-{int(sig)}.stdout').write_bytes(out)
            (args.logs/f'fatal-{int(sig)}.stderr').write_bytes(err)
            raw=trace.read_text()
            cleanup='munlock(' in raw and 'madvise(' in raw and 'MADV_DONTNEED' in raw
            rows.append({'signal':int(sig),'exit':proc.returncode,'cleanup':cleanup,
                         'trace_sha256':hashlib.sha256(trace.read_bytes()).hexdigest(),
                         'passed':proc.returncode==78 and cleanup and not out and not err})
        doc={'compiler_sha256':hashlib.sha256(args.compiler.read_bytes()).hexdigest(),
             'image_sha256':hashlib.sha256(image.read_bytes()).hexdigest(),'rows':rows,
             'scope':'Linux x64 catchable fatal signals; syscall cleanup and intrinsic inspection, not universal erasure proof'}
        (args.logs/'fatal-results.json').write_text(json.dumps(doc,indent=2)+'\n')
        passed=sum(r['passed'] for r in rows)
        print(f'fatal cleanup: {passed}/{len(SIGNALS)} passed')
        return 0 if passed==len(SIGNALS) else 1
if __name__=='__main__':raise SystemExit(main())

