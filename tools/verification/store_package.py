#!/usr/bin/env python3
"""Native SDK packaging and execution from the exact packaged layout."""
import argparse,hashlib,json,os,platform,shutil,struct,subprocess,tempfile,time,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def invoke(cmd,cwd=ROOT):
    started=time.monotonic_ns()
    p=subprocess.Popen(list(map(str,cmd)),cwd=cwd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
    try:out,err=p.communicate(timeout=120)
    except subprocess.TimeoutExpired:
        subprocess.run(["taskkill.exe","/PID",str(p.pid),"/T","/F"],capture_output=True,timeout=5)
        out,err=p.communicate();return dict(rc=124,stdout=out.decode(errors="replace")[-2000:],stderr=err.decode(errors="replace")[-2000:])
    return dict(rc=p.returncode,stdout_bytes=len(out),stderr_bytes=len(err),stdout_sha256=hashlib.sha256(out).hexdigest(),stderr_sha256=hashlib.sha256(err).hexdigest(),elapsed_ms=(time.monotonic_ns()-started)/1e6,stdout=out.decode(errors="replace")[-2000:],stderr=err.decode(errors="replace")[-2000:])
def hello_matches(built,executed):
    return bool(executed and built['rc']==0 and not built['stdout_bytes'] and not built['stderr_bytes']
        and executed['rc']==0 and not executed['stderr_bytes']
        and (executed['stdout_bytes'],executed['stdout_sha256']) in
            {(len(v),hashlib.sha256(v).hexdigest()) for v in (b'42\n', b'42\r\n')})

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True);p.add_argument("--package-dir",type=Path)
    a=p.parse_args()
    if os.name!="nt":p.error("run on native Windows with the Windows SDK")
    from native_windows import memory_job
    job=memory_job()
    rows=[]
    original=(ROOT/"compilers/windows/compiler.exe").read_bytes()
    original_pe=struct.unpack_from("<I",original,60)[0]
    original_flags=struct.unpack_from("<H",original,original_pe+94)[0]
    with tempfile.TemporaryDirectory(prefix="sov-store-") as td:
        d=Path(td);out=a.package_dir.resolve() if a.package_dir else d/"package"
        out.mkdir(parents=True,exist_ok=True);receipt=d/"sdk.json"
        ps=shutil.which("pwsh.exe") or shutil.which("powershell.exe")
        base=[ps,"-NoProfile","-ExecutionPolicy","Bypass","-File",ROOT/"tools/build-store-package.ps1",
            "-IdentityName","Sovren.CIVerification","-Publisher","CN=Sovren-CI",
            "-PublisherDisplayName","Sovren CI Verification","-Version","1.0.0.0"]
        result=invoke([*base,"-SourceExe",ROOT/"compilers/windows/compiler.exe",
            "-OutputDirectory",out,"-EvidencePath",receipt])
        sdk=json.loads(receipt.read_text(encoding="utf-8-sig")) if receipt.exists() else None
        rows.append(dict(name="makeappx-pack",passed=result["rc"]==0 and bool(sdk and sdk["packaging_verified"] and int(sdk["dll_characteristics"],16)==original_flags),result=result))
        package=out/"Sovren-1.0.0.0-x64.msix"
        if package.is_file():
            with zipfile.ZipFile(package) as z:
                names=["sovren.exe","compilers/windows/rt.sov","compilers/windows/runtime.sov",
                    "compilers/windows/windows_runtime_native.sov","library/file.sov"]
                parity=all(z.read(n)==(out/"layout"/n).read_bytes() for n in names) and not any(n.endswith('.pack') for n in z.namelist())
                layout=out/'layout'
                payload={p.relative_to(layout).as_posix():sha(p) for p in layout.rglob('*') if p.is_file()}
                archive=z.namelist()
                parity=(parity and len(archive)==len(set(archive)) and sha(layout/'sovren.exe')==sha(ROOT/'compilers/windows/compiler.exe')
                    and set(archive)-set(payload) <= {'AppxBlockMap.xml','[Content_Types].xml'}
                    and all(hashlib.sha256(z.read(n)).hexdigest()==digest for n,digest in payload.items()))
                manifest=z.read("AppxManifest.xml")
            rows.append(dict(name="packaged-input-byte-parity",payload=payload,passed=parity and b"@@" not in manifest and sha(package)==sdk["package_sha256"]))
            src=d/"hello.sov";src.write_text("main:\n    print 42\n    return 0\n")
            image=d/"hello.exe";layout=out/"layout"
            built=invoke([layout/"sovren.exe",src,"-o",image],cwd=layout)
            executed=invoke([image],cwd=layout) if built["rc"]==0 and image.is_file() else None
            rows.append(dict(name="packaged-layout-native-hello",passed=hello_matches(built,executed),build=built,execute=executed))
        bad=d/"without-dep.exe";data=bytearray((ROOT/"compilers/windows/compiler.exe").read_bytes())
        pe=struct.unpack_from("<I",data,60)[0];struct.pack_into("<H",data,pe+94,original_flags & ~0x100);bad.write_bytes(data)
        refused=invoke([*base,"-SourceExe",bad,"-OutputDirectory",d/"must-not-exist"])
        rows.append(dict(name="refuse-weakened-pe",passed=refused["rc"] not in (0,124) and "DllCharacteristics" in refused["stderr"] and not (d/"must-not-exist").exists(),result=refused,source_characteristics=hex(original_flags),mutant_characteristics=hex(original_flags & ~0x100)))
        inputs=["tools/build-store-package.ps1","tools/verification/store_package.py","compilers/windows/compiler.exe",
            "store/Package.appxmanifest.in","store/Assets/StoreLogo.png","store/Assets/Square150x150Logo.png","store/Assets/Square44x44Logo.png"]
        report=dict(schema=1,item="Z5-store",date=time.strftime("%Y-%m-%d",time.gmtime()),host=platform.platform(),
            command="python -B tools/verification/store_package.py --output store-package.json",
            input_sha256={n:sha(ROOT/n) for n in inputs},sdk=sdk,rows=rows,
            passed=len(rows)==4 and all(x["passed"] for x in rows),store_certification_verified=False,
            scope="Native Windows SDK MSIX creation, PE hardening refusal, payload-byte verification and native hello from packaged layout. Partner Center certification and package installation are not claimed.")
        a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(report,indent=2)+"\n")
        print(json.dumps(dict(passed=report["passed"],rows=[(x["name"],x["passed"]) for x in rows])))
    return 0 if report["passed"] else 1
if __name__=="__main__":raise SystemExit(main())
