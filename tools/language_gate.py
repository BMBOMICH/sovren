#!/usr/bin/env python3
"""Verify recorded full-language evidence against the installed compiler bytes.

This verifies evidence; it does not execute compilers or measure speed.
"""
import argparse,hashlib,json,sys
from pathlib import Path
from backend_support import ROOT,load,integrity,layout_integrity,source_snapshot,digest

def read(path):return json.loads(path.read_text(encoding='utf-8'))
def verify():
    """Verify the committed 39-row fleet ledger (emit/load/execute per backend)."""
    from fleet_gate import verify as verify_fleet
    return verify_fleet()


def verify_linux():
    fixture_path=ROOT/'tests/conformance/full_language_cases.json'
    fixtures={c['name']:c for c in read(fixture_path)}
    ledger=read(ROOT/'work/language/ledger.json')
    assert ledger['scope']=='linux-execution-only' and len(fixtures)==233
    assert digest(fixture_path)==ledger['fixture_sha256']
    targets={'linux':('compilers/linux/compiler','native'),'linux/arm64':('compilers/linux/arm64/compiler.arm64','qemu-aarch64')}
    assert len(ledger['targets'])==len(targets) and {r['id'] for r in ledger['targets']}==set(targets)
    for row in ledger['targets']:
        path, runner=targets[row['id']]
        assert row['compiler']==path and row['runner']==runner and row['compiler_sha256']==digest(ROOT/path)
        assert len(row['cases'])==233 and {r['name'] for r in row['cases']}==set(fixtures)
        for case in row['cases']:
            fixture=fixtures[case['name']]; oracle=fixture.get('canonical_oracle',{})
            assert case['passed'] and case['source_sha256']==hashlib.sha256(fixture['source'].encode()).hexdigest()
            assert case['legacy_refusal'] is (True if fixture.get('legacy_input') else None)
            if fixture.get('reject'):
                assert case['expectation']=='reject' and case['build_rc']==2 and case['diagnostic']
                assert case['image_sha256'] is None and case['execution'] is None
                continue
            assert case['build_rc']==0 and len(case['image_sha256'])==64
            run=case['execution']
            if oracle.get('kind')=='checked trap' or (fixture['stdout'],fixture['rc'])==('trap\n',1):
                assert case['expectation']=='checked trap' and run['stdout']=='' and run['rc'] in (-4,-5,132,133)
            else:
                assert case['expectation']=='execute'
                assert (run['rc'],run['stdout'],run['stderr'])==(oracle.get('rc',fixture['rc']),oracle.get('stdout',fixture['stdout']),oracle.get('stderr',''))
    return dict(linux_language_complete=True, full_language_complete=False, qualified_linux_lanes=2, checks_per_lane=233,
                scope='Linux x86-64 and QEMU-user ARM64 only; global fleet certification requires all 39 targets.')

def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path);p.add_argument('--linux',action='store_true',help='verify the two scoped execution reports, without certifying the fleet');a=p.parse_args()
    try:report=verify_linux() if a.linux else verify()
    except (AssertionError,KeyError,ValueError,OSError) as error:
        report=dict(full_language_complete=False,error=str(error))
    if a.output:
        a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2));return 0 if (report.get('linux_language_complete') if a.linux else report['full_language_complete']) else 1
if __name__=='__main__':raise SystemExit(main())