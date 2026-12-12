#!/usr/bin/env python3
"""Run actual privacy gates concurrently and challenge their receipt provenance."""
import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tools/verification'))
from common import pins,report,sha
from sweep_receipts import NONCE_ENV,receipt_error

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compiler',type=Path,default=ROOT/'compilers/linux/compiler')
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    before=pins();rows=[]
    artifacts=args.output.with_suffix('.artifacts')
    artifacts.mkdir(parents=True,exist_ok=False)
    session='p5-isolation-'+sha(os.urandom(24))
    env=dict(os.environ,**{NONCE_ENV:session})
    jobs=[];drift=False;started=time.monotonic()
    watched={p.relative_to(ROOT).as_posix():sha(p.read_bytes()) for p in (ROOT/'library').rglob('*.sov')}
    specifications=[('values',['--case','private-struct-field','--case','exported-function-capability']),
                    ('generics',['--case','generic-private-field','--case','generic-private-bound','--case','generic-identity'])]
    try:
        for name, selected in specifications:
            result=artifacts/(name+'.json')
            command=[sys.executable,'-B',str(ROOT/'tools/fast'/('p5_'+name+'.py')),
                     '--compiler',str(args.compiler),*selected,'--output',str(result)]
            log=(artifacts/(name+'.log')).open('wb')
            jobs.append((name,result,command,log,subprocess.Popen(command,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)))
        while any(job[-1].poll() is None for job in jobs):
            current={p.relative_to(ROOT).as_posix():sha(p.read_bytes()) for p in (ROOT/'library').rglob('*.sov')}
            drift|=current!=watched
            if time.monotonic()-started>30:
                raise TimeoutError('concurrent P5 isolation controls exceeded 30 seconds')
            time.sleep(.025)
    finally:
        for name,result,command,log,process in jobs:
            if process.poll() is None:
                process.kill()
            process.wait();log.close()
    for name,result,command,log,process in jobs:
        payload=json.loads(result.read_bytes()) if result.is_file() else {}
        error=receipt_error(payload,dict(id='fast-p5_'+name,command=command),before,session,ROOT)
        rows.append(dict(name='actual-'+name,passed=process.returncode==0 and error is None,
                         command=command,exit_status=process.returncode,receipt_error=error))
        for mutation in ('stale-session','wrong-compiler','empty','known-failure','fabricated'):
            bad=deepcopy(payload)
            if mutation=='stale-session':bad['session_nonce']='old'
            elif mutation=='wrong-compiler':bad['compiler_sha256']='0'*64
            elif mutation=='empty':bad.update(rows=[],total=0,passed=0)
            elif mutation=='known-failure':bad['rows'][0]['passed']=False
            elif mutation=='fabricated':bad={'pass_all':True}
            # Use an explicit compiler pin even when a scratch candidate is selected.
            relative=Path(args.compiler)
            if relative.is_absolute() and relative.is_relative_to(ROOT):relative=relative.relative_to(ROOT)
            initial=dict(before,**{relative.as_posix():sha(args.compiler.read_bytes())})
            rejected=receipt_error(bad,dict(id='fast-p5_'+name,command=command),initial,session,ROOT)
            rows.append(dict(name=name+'-'+mutation,passed=rejected is not None,reason=rejected))
    rows.append(dict(name='library-inputs-never-mutated',passed=not drift and pins()==before))
    return report('p5-input-isolation',rows,args.output,before,
                  execution_scope='Real concurrent x64 compiler/privacy gates with repository input monitoring and forged receipt controls')

if __name__=='__main__':raise SystemExit(main())
