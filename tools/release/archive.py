#!/usr/bin/env python3
"""Create a deterministic release ZIP from current SHA-256 package pins."""
import argparse,hashlib,json,stat,sys,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/"bin"))
from sov_install import checked
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--output",required=True,type=Path)
    p.add_argument("--profile",choices=("linux-x64","linux-arm64","windows-x64"),required=True);a=p.parse_args()
    release=json.loads((ROOT/"release-files.json").read_bytes())
    lock=json.loads(checked(ROOT,"library/stdlib.lock",release["files"]["library/stdlib.lock"]))
    files={n:release["files"][n] for n in [*release["common"],*release["profiles"][a.profile]]}
    files.update({n:{"sha256":h,"text_lf":True} for n,h in lock["files"].items()})
    data={n:checked(ROOT,n,spec) for n,spec in files.items()}
    for n in ["tools/install_local.py","release-files.json","install.sh","install.ps1","LICENSE","README.md","docs/TARGETS.md","FINAL_VERIFICATION_MATRIX.md","docs/THREAT_MODEL.md"]:
        data[n]=(ROOT/n).read_bytes()
    a.output.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(a.output,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
        for name,content in sorted(data.items()):
            info=zipfile.ZipInfo("sovren/"+name,(1980,1,1,0,0,0));info.create_system=3
            executable=name.endswith(".sh") or name=="bin/sov.py" or (name in files and not files[name]["text_lf"])
            info.external_attr=(stat.S_IFREG|(0o755 if executable else 0o644))<<16
            info.compress_type=zipfile.ZIP_DEFLATED;z.writestr(info,content,compresslevel=1)
    print(hashlib.sha256(a.output.read_bytes()).hexdigest(),a.output.name)
if __name__=="__main__":main()
