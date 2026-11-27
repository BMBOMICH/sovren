#!/usr/bin/env python3
"""Check release-coordinator accounting with simulated process and pin events.

These are scheduler/accounting fixtures, not compiler execution or performance
claims. Child results are explicitly simulated to exercise abort/retry paths.
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch
from common import ROOT,constrain,pins,report,run
import full_sweep as sweep

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',required=True,type=Path)
    args=parser.parse_args()
    constrain();before=pins();rows=[]
    for event in ('malformed-input','changed-input','lock-conflict'):
        with tempfile.TemporaryDirectory(prefix='sov-coordinator-contract-') as td:
            output=Path(td)/'report.json';calls=[0]
            def snapshot():
                calls[0]+=1
                if calls[0]==1 or event=='lock-conflict':return {'binary':'before'}
                if event=='malformed-input':raise ValueError('transient manifest conflict')
                return {'binary':'after'}
            checks=[{'id':'executed','command':['simulated-child']}]
            if event!='lock-conflict':checks.append({'id':'never-ran','command':['not-invoked']})
            ok=subprocess.CompletedProcess(['simulated-child'],0,stdout=b'',stderr=b'')
            conflict=subprocess.CompletedProcess(['flock'],200,stdout=b'',stderr=b'')
            results=[conflict,ok] if event=='lock-conflict' else [ok]
            with patch.object(sweep,'plan',return_value=checks),patch.object(sweep,'pins',side_effect=snapshot),patch.object(sweep.subprocess,'run',side_effect=results) as invoked,patch.object(sweep.subprocess,'check_output',return_value='0'*40),patch.object(sys,'argv',['full_sweep.py','--output',str(output)]):
                code=sweep.main()
                attempts=invoked.call_count
            evidence=json.loads(output.read_bytes())
            good=evidence['total']==evidence['passed']==1 and [r['id'] for r in evidence['checks']]==['executed']
            if event=='lock-conflict':
                good=good and code==0 and attempts==2 and evidence['checks'][0]['lock_retries']==1 and evidence['pass_all'] and evidence['complete_sweep'] and not evidence['input_drift']
            else:
                good=good and code==1 and attempts==1 and not evidence['pass_all'] and not evidence['complete_sweep'] and evidence['input_drift'] and bool(evidence['aborted_reason']) and evidence['required_checks']==['executed','never-ran']
            good=good and not output.with_name(output.name+'.writing').exists()
            rows.append(dict(name=event,passed=good,simulated_process_attempts=attempts,executed_checks=evidence['total'],lock_retries=evidence['checks'][0]['lock_retries']))
    # This real child cancels itself; it checks cleanup behavior without a
    # long timeout or an unbounded background process.
    with tempfile.TemporaryDirectory(prefix="sov-python-cancel-") as td:
        d=Path(td);marker=d/"owned-module";unreachable=d/"after-cancel"
        source=d/"cancel.py"
        source.write_text("import os, signal\nfrom pathlib import Path\n"
            + "try:\n    Path(" + repr(str(marker)) + ").write_text('owned')\n"
            + "    os.kill(os.getpid(), signal.SIGTERM)\n"
            + "finally:\n    Path(" + repr(str(marker)) + ").unlink(missing_ok=True)\n"
            + "Path(" + repr(str(unreachable)) + ").write_text('unexpected')\n")
        result=run([sys.executable,"-B",ROOT/"tools/verification/bounded_python.py",source])
        rows.append(dict(name="python-cancellation-cleans-owned-module",
                         passed=result["rc"]==124 and not marker.exists() and not unreachable.exists(),
                         result=result))
    return report('verification-coordinator-accounting',rows,args.output,before,
                  scope='simulated scheduler accounting and real Python cancellation cleanup; no compiler or runtime qualification')
if __name__=='__main__':raise SystemExit(main())
