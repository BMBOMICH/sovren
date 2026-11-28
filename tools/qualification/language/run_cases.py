#!/usr/bin/env python3
"""Compile every selected fixture freshly and execute through explicit hosts."""
from pathlib import Path
import argparse,hashlib,json,os,platform,re,shutil,subprocess,sys,tempfile
ROOT=Path(__file__).resolve().parents[3]
HERE=Path(__file__).resolve().parent
def run(args,timeout=180):
    p=subprocess.run(list(map(str,args)),cwd=ROOT,capture_output=True,timeout=timeout)
    return p.returncode,p.stdout.decode(errors='replace').replace('\r\n','\n'),p.stderr.decode(errors='replace').replace('\r\n','\n')
def main():
    p=argparse.ArgumentParser();p.add_argument('target');p.add_argument('--case',action='append',default=[]);p.add_argument('--output',type=Path);a=p.parse_args()
    entries=json.loads((ROOT/'compilers/registry.json').read_text())['entries']
    entry=next(e for e in entries if e['id']==a.target)
    fixtures=json.loads((ROOT/'tests/conformance/full_language_cases.json').read_text())
    if a.case:fixtures=[c for c in fixtures if c['name'] in a.case];assert len(fixtures)==len(set(a.case)),'unknown case'
    if a.target=='operating-systems/sovrenos':raise SystemExit('SovrenOS requires its shipping-kernel QEMU qualification setup; see tools/qualification/README.md. No cases were skipped or certified.')
    compiler=ROOT/entry['executable'];runner=[];flags=[]
    if platform.system()=='Windows':
        assert a.target.startswith('windows'),'Use WSL for the Linux-hosted cross drivers'
        compiler=ROOT/entry['canonical_directory']/'compiler.exe'
    elif a.target in ('android','linux/arm64'):runner=['qemu-aarch64']
    elif a.target.endswith('shared-object'):runner=['qemu-aarch64','-L','/usr/aarch64-linux-gnu',ROOT/'work/repair/resume/shared/loader']
    elif a.target.startswith('apple/') and a.target!='apple/macos':runner=['qemu-aarch64',ROOT/'work/repair/resume/apple/darwin-qemu-loader']
    elif a.target=='apple/macos':runner=[ROOT/'work/repair/x86run']
    elif a.target=='operating-systems/menuetos':runner=[sys.executable,ROOT/'tools/qualification/menuetos_cpu_runner.py']
    elif a.target.startswith('operating-systems/'):runner=[sys.executable,ROOT/'tools/qualification/unicorn_foreign_probe.py',a.target.split('/')[-1]]
    rows=[];scratch_parent=None
    if a.target.startswith('windows') and platform.system()!='Windows':
        # Keep the authored helper script and executable on a local Windows
        # volume so Windows' remote-script policy does not treat WSL UNC
        # paths as downloaded scripts.
        tempwin=subprocess.check_output(['./Windows/System32/WindowsPowerShell/v1.0/powershell.exe','-NoProfile','-Command','[IO.Path]::GetTempPath()'],text=True).strip()
        scratch_parent=subprocess.check_output(['wslpath','-u',tempwin],text=True).strip()
    with tempfile.TemporaryDirectory(prefix='sovren-language-',dir=scratch_parent) as name:
        scratch=Path(name)
        if scratch_parent:shutil.copyfile(HERE/'run_windows_case.ps1',scratch/'run_windows_case.ps1')
        for i,c in enumerate(fixtures):
            source=scratch/f'{i}.sov';source.write_text(c['source'],encoding='utf-8',newline='\n')
            profile=entry.get('wasm_profile');ext='.mjs' if profile in [7,8] else '.html' if profile==6 else '.wat' if profile==5 else '.wasm' if profile is not None else '.exe' if a.target.startswith('windows') else '.image'
            image=scratch/(str(i)+ext)
            rc,out,err=run([compiler,source,'-o',image,*flags,*c['flags']])
            row=dict(name=c['name'],source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),build_rc=rc,passed=False)
            if c.get('reject'):row['passed']=rc!=0 and not image.exists()
            elif rc or not image.is_file():row.update(stdout=out,stderr=err)
            else:
                if profile is not None:execute=[sys.executable,HERE/'run_wasm_artifact.py',profile,image,*c['args']]
                elif a.target.startswith('windows') and platform.system()!='Windows':
                    imagewin=subprocess.check_output(['wslpath','-w',str(image)],text=True).strip()
                    scriptwin=subprocess.check_output(['wslpath','-w',str(scratch/'run_windows_case.ps1')],text=True).strip()
                    execute=['./Windows/System32/WindowsPowerShell/v1.0/powershell.exe','-NoProfile','-File',scriptwin,imagewin,json.dumps(c['args'])]
                else:execute=[*runner,image,*c['args']]
                rc,out,err=run(execute)
                if a.target=='apple/macos':
                    err=re.sub(r'^load rip \d+ os \d+\n','',err);err=re.sub(r'OUTLEN=\d+ WHY=1 CODE=\d+\n$','',err)
                expected=0 if a.target=='operating-systems/menuetos' else c['rc']
                row.update(rc=rc,stdout=out,stderr=err,output_sha256=hashlib.sha256(image.read_bytes()).hexdigest(),passed=(rc,out,err)==(expected,c['stdout'],''))
            rows.append(row)
            if not row['passed']:print('FAIL',json.dumps(row),flush=True)
    report=dict(id=a.target,passed=all(r['passed'] for r in rows),cases=rows,no_translation_result_cache=True)
    if a.output:a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(report,indent=2)+'\n')
    print(sum(r['passed'] for r in rows),'/',len(rows));return 0 if report['passed'] else 1
if __name__=='__main__':raise SystemExit(main())
