#!/usr/bin/env python3
"""Verify recorded full-language evidence against the installed compiler bytes.

This verifies evidence; it does not execute compilers or measure speed.
"""
import argparse,hashlib,json,sys
from pathlib import Path
from backend_support import ROOT,load,integrity,layout_integrity,source_snapshot,digest

def read(path):return json.loads(path.read_text(encoding='utf-8'))
def verify():
    entries=load();ledger=read(ROOT/'work/language/ledger.json')
    fixtures=read(ROOT/'tests/conformance/full_language_cases.json')
    contract=read(ROOT/'compilers/capabilities.json')
    assert len(entries)==len(ledger['targets'])==39, f"qualified lane reports: {len(ledger['targets'])}/39; the complete fleet ledger is required"
    assert len(fixtures)==233 and len({c['name'] for c in fixtures})==233
    assert ledger['implementation_sources_sha256']==source_snapshot(),'implementation sources changed since execution'
    assert ledger['fixture_sha256']==digest(ROOT/'tests/conformance/full_language_cases.json')
    for name,sha in ledger['maintenance_sources_sha256'].items():assert digest(ROOT/name)==sha,name
    assert not layout_integrity(),layout_integrity()
    byid={r['id']:r for r in ledger['targets']};assert set(byid)=={e['id'] for e in entries}
    for e in entries:
        assert not integrity(e,views=True),(e['id'],integrity(e,views=True))
        assert e['full_language_certified']
        row=byid[e['id']]
        assert row['passed'] and row['reproducible']
        assert row['compiler_sha256']==digest(ROOT/e['executable'])
        assert row['source_sha256']==digest(ROOT/e['source'])
        for name,sha in row['evidence_sha256'].items():assert digest(ROOT/name)==sha,name
        proof=read(ROOT/row['language_report'])
        assert proof['passed'] and proof['compiler_sha256']==row['compiler_sha256']
        assert proof['source_sha256']==row['source_sha256']
        cases={c['name']:c for c in proof['cases']}
        assert len(cases)==len(proof['cases'])==233
        assert set(cases)=={c['name'] for c in fixtures}
        for fixture in fixtures:
            c=cases[fixture['name']]
            assert c['passed'],(e['id'],fixture['name'])
            assert c['source_sha256']==hashlib.sha256(fixture['source'].encode()).hexdigest()
            if fixture.get('reject'):
                assert c['build_rc']!=0
            else:
                assert c['build_rc']==0 and c.get('output_sha256')
                expected=0 if e['id']=='operating-systems/menuetos' else fixture['rc']
                assert (c['rc'],c['stdout'],c['stderr'])==(expected,fixture['stdout'],''),(e['id'],fixture['name'])
        selfproof=read(ROOT/row['self_report'])
        assert selfproof['passed'] and selfproof['compiler_sha256']==row['compiler_sha256']
        assert selfproof['source_sha256']==row['source_sha256']
        assert len(selfproof['generations'])==4 and len(set(selfproof['generations']))==1
        profile=contract['profiles'][e['capability_profile']]
        for f in contract['required_full_language_features']:
            assert profile['features'][f]=='tested'
            assert all(cases[n]['passed'] for n in contract['feature_cases'][f])
        for companion in e.get('native_host_executables',[]):
            assert digest(ROOT/companion['path'])==companion['sha256']
    assert ledger['language_complete'] and ledger['translation_speed_work_paused']
    assert not ledger['sa_parity_claim'] and ledger['no_translation_result_cache']
    return dict(full_language_complete=True,backend_count=39,checks_per_backend=233,
                total_language_checks=9087,self_fixed_points=39,generations_per_fixed_point=4,
                translation_speed_work_paused=True,sa_parity_claim=False,
                scope='Existing documented Sovren language; OS and device execution boundaries are recorded per target.')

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
