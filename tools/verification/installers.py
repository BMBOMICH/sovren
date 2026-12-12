#!/usr/bin/env python3
"""Cold release-package, alias, reproducibility and hostile-archive checks."""
import argparse
import importlib.util
import os
from pathlib import Path
import tempfile
import zipfile
from common import ROOT,constrain,pins,report,run,sha
def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("--output",required=True,type=Path);a=ap.parse_args()
    constrain();before=pins();rows=[]
    payload=(ROOT/"tools/release/install.py").read_text()
    for name in ("install.sh","install.ps1"):
        rows.append(dict(name=name+"-embedded-payload",passed=payload in (ROOT/name).read_text()))
    spec=importlib.util.spec_from_file_location("remote_installer",ROOT/"tools/release/install.py")
    helper=importlib.util.module_from_spec(spec);spec.loader.exec_module(helper)
    with tempfile.TemporaryDirectory(prefix="sov-installer-test-") as td:
        d=Path(td);archives=[]
        for i in range(2):
            archive=d/f"release{i}.zip"
            result=run(["python3","-B","tools/release/archive.py","--profile","linux-x64","--output",archive])
            rows.append(dict(name=f"archive-{i}",passed=result["rc"]==0,result=result))
            if result["rc"]==0:archives.append(archive)
        if len(archives)==2:
            rows.append(dict(name="archive-determinism",passed=archives[0].read_bytes()==archives[1].read_bytes()))
            digest=sha(archives[0].read_bytes());prefix=d/"prefix"
            standalone=d/"install.sh";standalone.write_bytes((ROOT/"install.sh").read_bytes())
            result=run(["sh",standalone,"--archive",archives[0],"--sha256",digest,"--prefix",prefix])
            rows.append(dict(name="pinned-archive-install",passed=result["rc"]==0,result=result))
            result=run(["sh",standalone,"--archive",archives[0],"--sha256",digest,
                        "--prefix",d/"root-cwd-prefix"],cwd=Path("/"))
            rows.append(dict(name="standalone-root-cwd",passed=result["rc"]==0,result=result))
            result=run(["sh",standalone,"--archive",archives[0],"--sha256",digest,
                        "--prefix",d/"explicit-archive-prefix"],cwd=Path("/"),
                       env=dict(os.environ,SOVREN_RELEASE_URL="http://invalid.example/no-network"))
            rows.append(dict(name="explicit-archive-overrides-environment-url",passed=result["rc"]==0,result=result))
            result=run(["sh",standalone],cwd=Path("/"),
                       env={k:v for k,v in os.environ.items() if k!="SOVREN_RELEASE_URL"})
            rows.append(dict(name="standalone-missing-source-diagnostic",passed=result["rc"]==2
                             and "supply --url" in result["stderr"] and "Traceback" not in result["stderr"],result=result))
            for name in ("sov","sovren"):
                result=run([prefix/"bin"/name,"check",ROOT/"tests/hello.sov"],cwd=d)
                rows.append(dict(name=name+"-external-cwd",passed=result["rc"]==0,result=result))
            result=run(["sh",standalone,"--archive",archives[0],"--sha256","0"*64,"--prefix",d/"bad-prefix"])
            rows.append(dict(name="bad-digest-refused",passed=result["rc"]==2 and not (d/"bad-prefix").exists(),result=result))
        if len(archives)==2:
            altered=d/"tampered.zip"
            with zipfile.ZipFile(archives[0]) as original,zipfile.ZipFile(altered,"w") as changed:
                for info in original.infolist():
                    content=original.read(info)
                    if info.filename=="sovren/compilers/linux/compiler":content+=b"corruption"
                    changed.writestr(info,content)
            result=run(["sh",standalone,"--archive",altered,"--sha256",sha(altered.read_bytes()),"--prefix",d/"tampered"])
            rows.append(dict(name="inner-pin-tampering-refused",passed=result["rc"]==2 and
                             not (d/"tampered/bin/sov").exists(),result=result))
        for i,path in enumerate(("sovren/../../escape","/absolute","sovren/a/../escape","sovren/a\\escape","sovren/C:escape")):
            bad=d/f"malicious{i}.zip"
            with zipfile.ZipFile(bad,"w") as z:z.writestr(path,b"untrusted")
            try:helper.extract(bad,d/f"extract{i}");rejected=False
            except ValueError:rejected=True
            rows.append(dict(name=f"archive-traversal-{i}",passed=rejected))
        bad=d/"symlink.zip";entry=zipfile.ZipInfo("sovren/link");entry.create_system=3;entry.external_attr=0o120777<<16
        with zipfile.ZipFile(bad,"w") as z:z.writestr(entry,b"../../escape")
        try:helper.extract(bad,d/"symlink");rejected=False
        except ValueError:rejected=True
        rows.append(dict(name="archive-symlink-refused",passed=rejected))
    return report("release-installers",rows,a.output,before,
                  scope="Linux x64; Windows PowerShell syntax and native installation need a separate Windows probe")
if __name__=="__main__":raise SystemExit(main())
