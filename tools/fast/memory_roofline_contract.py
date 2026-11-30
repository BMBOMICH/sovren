#!/usr/bin/env python3
"""Check absolute budget classification; optionally review saved observations.

This gate does not execute timing workloads or claim new performance results.
Original measurements stay unchanged in their original report.
"""
import argparse
import copy
import hashlib
import json
from pathlib import Path
from memory_roofline import evaluate_targets


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--review',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    cases=[]
    def check(name,kind,ns,want,*,size=8388608,operations=32,ratio=1.0):
        row=dict(name=kind,bytes_per_operation=size,operations=operations,
                 median_ms={'sov':ns/1000000},ratio=ratio,target_ratio=1.05)
        actual=evaluate_targets(row)
        observed={gate['id']:gate['target_met'] for gate in actual['absolute_gates']}
        expected_relative=ratio<=1.05
        passed=observed==want and actual['relative_target_met']==expected_relative and actual['target_met']==(expected_relative and all(want.values()))
        cases.append(dict(id=name,expected=want,observed=actual,passed=passed))
    for ns in [29999999,30000000,30000001]:
        check('copy-'+str(ns),'copy',ns,{'copy-original-8MiB-x32':ns<=30000000})
    for ns in [1999999,2000000,2000001,30000000,30000001]:
        check('set-'+str(ns),'set',ns,{'set-original-8MiB-x32':ns<=30000000,'set-later-8MiB-x32':ns<=2000000})
    check('64MiB-is-separate','copy',40000000,{},size=67108864,operations=1)
    check('single-operation-is-separate','copy',40000000,{},operations=1)
    check('relative-ratio-boundary','copy',1000000,{'copy-original-8MiB-x32':True},ratio=1.05)
    check('relative-ratio-failure','copy',1000000,{'copy-original-8MiB-x32':True},ratio=1.0500001)
    report=dict(schema=1,scope='Classifier controls only; no fresh benchmark execution',fresh_timing=False,
                gate_source_sha256=hashlib.sha256(Path(__file__).with_name('memory_roofline.py').read_bytes()).hexdigest(),
                cases=cases,total=len(cases),passed=sum(row['passed'] for row in cases))
    if args.review:
        original=json.loads(args.review.read_text());reviewed=copy.deepcopy(original)
        for row in reviewed['rows']:evaluate_targets(row)
        reviewed['relative_targets_met']=all(row['relative_target_met'] for row in reviewed['rows'])
        reviewed['targets_met']=all(row['target_met'] for row in reviewed['rows'])
        reviewed['required_benchmark_exit']=0 if reviewed['targets_met'] else 1
        report.update(review_input=str(args.review),review_input_sha256=hashlib.sha256(args.review.read_bytes()).hexdigest(),reviewed=reviewed)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,indent=2)+'\n')
    print(str(report['passed'])+'/'+str(report['total'])+' classifier controls')
    if args.review:print('Saved measurements reviewed; benchmark target:',reviewed['targets_met'],'required exit:',reviewed['required_benchmark_exit'])
    return 0 if report['passed']==report['total'] else 1


if __name__=='__main__':raise SystemExit(main())
