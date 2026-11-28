#!/usr/bin/env python3
"""Build fresh drivers on Linux; validate their full native guest receipts."""
from pathlib import Path
import json, os, subprocess, sys, time
from foreign_guest import payload, digest, checked, assess
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tests/gates'))
from driver_repair_gate import FIXTURES, inspect, contract

def main():
    mode,target=sys.argv[1:3];folder=ROOT/'guest-ci';folder.mkdir(exist_ok=True)
    if mode=='emit':
        source=ROOT/'compilers/operating-systems'/target/'compiler.sov'
        first,second=folder/'driver-a',folder/'driver-b'
        for out in (first,second):checked([ROOT/'compilers/linux/compiler',source,'-o',out],cwd=ROOT)
        if digest(first)!=digest(second):raise ValueError('driver rebuilds differ')
        payload(ROOT,target,first,source,folder,FIXTURES,'@ROOT@')
        facts={name:inspect(folder/('a-'+name),contract('operating-systems/'+target)) for name in FIXTURES}
        if not all(f['valid'] for f in facts.values()):raise ValueError(facts)
        manifest={'target':target,'driver_sha256':digest(first),'source_sha256':digest(source),'bootstrap_sha256':digest(ROOT/'compilers/linux/compiler'),'artifacts':facts}
        (folder/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
        (folder/'target.txt').write_text(target+'\n')
    elif mode=='check':
        manifest=json.loads((folder/'manifest.json').read_text());target=manifest['target']
        source=ROOT/'compilers/operating-systems'/target/'compiler.sov'
        if digest(source)!=manifest['source_sha256'] or digest(folder/'driver-a')!=manifest['driver_sha256']:raise ValueError('host inputs changed')
        kernel={'illumos':'SunOS','serenityos':'SerenityOS','dragonfly':'DragonFly','haiku':'Haiku','redox':'Redox','netbsd':'NetBSD','openbsd':'OpenBSD','freebsd':'FreeBSD'}[target]
        config={'kernel_contains':kernel,'provenance':{'ci_run_id':os.environ.get('GITHUB_RUN_ID','local-ci-probe'),'ci_sha':os.environ.get('GITHUB_SHA','local'),'fresh_source_build':True}}
        report=assess(ROOT,target,folder/'driver-a',source,folder,FIXTURES,folder/'results',config,time.time())
        (folder/'qualification.json').write_text(json.dumps(report,indent=2)+'\n')
        if not (report['output_correct'] and report['self_correct']):raise ValueError('native guest qualification failed')
    else:raise ValueError(mode)
if __name__=='__main__':main()
