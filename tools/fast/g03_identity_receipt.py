#!/usr/bin/env python3
"""Bind current target claims to exact input/engine/output identities."""
from __future__ import annotations
import argparse, hashlib, json, os, platform, subprocess, tempfile, time
from pathlib import Path

def sha(p: Path) -> str:
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1<<20),b''): h.update(b)
    return h.hexdigest()

def file_row(root:Path, rel:str):
    p=root/rel
    return {'path':rel,'exists':p.is_file(),'bytes':p.stat().st_size if p.is_file() else 0,'sha256':sha(p) if p.is_file() else ''}

def main()->int:
    ap=argparse.ArgumentParser(); ap.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[2]); ap.add_argument('--output',type=Path,required=True); ap.add_argument('--compiler',default='compilers/linux/compiler'); ap.add_argument('--source',default='tests/hello.sov'); ap.add_argument('--commit',default='0927bb69ec921fa5b136d0df00059204d7be5787'); a=ap.parse_args(); root=a.root.resolve()
    artifacts=[file_row(root,'compilers/linux/compiler.old-cport'),file_row(root,'sovren-assembler/sa'),file_row(root,'compilers/linux/arm64/compiler'),file_row(root,'tools/fast/native_core.sov'),file_row(root,'tools/fast/rt.sov'),file_row(root,'compilers/drivers/index.json'),file_row(root,a.compiler),file_row(root,a.source)]
    expected={'compilers/linux/compiler.old-cport':'4a2861c3502b18a10a4dd44f2fa69701a107146a52d7afcfa6603c1b589314e7','sovren-assembler/sa':'e9092efb1bb03839416c9bfa798be70bd5a32dd45dc2061106d77b8fa53a7f86'}
    baseline_ok=all(next((x['sha256'] for x in artifacts if x['path']==k),None)==v for k,v in expected.items())
    retired=json.loads((root/'compilers/registry.json').read_text()).get('retired_artifacts',{}).get('compilers/linux/arm64/compiler',{})
    with tempfile.TemporaryDirectory(prefix='sovren-g03-') as td:
        out=Path(td)/'hello'; cmd=[str(root/a.compiler),str(root/a.source),'-o',str(out)]; started=time.monotonic(); p=subprocess.run(cmd,cwd=root,capture_output=True,timeout=180); elapsed=time.monotonic()-started
        output={'path':str(out),'exists':out.is_file(),'bytes':out.stat().st_size if out.is_file() else 0,'sha256':sha(out) if out.is_file() else '','stdout_sha256':hashlib.sha256(p.stdout).hexdigest(),'stderr_sha256':hashlib.sha256(p.stderr).hexdigest(),'returncode':p.returncode,'elapsed_s':elapsed}
    report={'schema':1,'commit':a.commit,'runner':{'system':platform.system(),'release':platform.release(),'machine':platform.machine(),'processor':platform.processor(),'kernel':platform.uname().release},'inputs':artifacts,'expected_locked_hashes':expected,'locked_hashes_ok':baseline_ok,'arm64_retirement':retired,'output':output,'claim_scope':'only the exact source/compiler/runner/output tuple above','passed':baseline_ok and output['returncode']==0 and output['exists']}
    a.output.parent.mkdir(parents=True,exist_ok=True); a.output.write_text(json.dumps(report,indent=2)+'\n'); print(json.dumps(report,indent=2)); return 0 if report['passed'] else 1
if __name__=='__main__': raise SystemExit(main())
