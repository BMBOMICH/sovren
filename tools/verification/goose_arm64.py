#!/usr/bin/env python3
"""One exact Goose workload under QEMU versus its independent native C twin."""
import argparse
from pathlib import Path
import tempfile
from common import ROOT,constrain,pins,report,run,sha
from goose_twins import qualify as qualify_twins
NAMES=("sum","push","strlist","records","tree","interp","graph","words","particles",
       "sexp","lru","scene","calc","bintrees","respond","blur")
def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("--name",choices=NAMES,required=True)
    ap.add_argument("--output",required=True,type=Path);a=ap.parse_args()
    constrain();before=pins();source=ROOT/f"tests/goose/{a.name}.sov";twin=ROOT/f"tools/fast/twins/goose/{a.name}.c"
    rows=[]
    with tempfile.TemporaryDirectory(prefix="sov-goose-arm64-") as td:
        d=Path(td);image=d/"guest";native=d/"oracle"
        guest_build=run(["qemu-aarch64",ROOT/"compilers/linux/arm64/compiler.arm64",source,"-o",image])
        twin_build=run(["cc","-O2",twin,"-o",native])
        guest=run(["qemu-aarch64",image]) if guest_build["rc"]==0 and image.is_file() else None
        reference=run([native]) if twin_build["rc"]==0 and native.is_file() else None
        passed=bool(guest and reference and (guest["rc"],guest["stdout"],guest["stderr"])==
                    (reference["rc"],reference["stdout"],reference["stderr"]) and guest["rc"]==0)
        language_twins=qualify_twins(a.name,reference["stdout"]) if reference and reference["rc"]==0 else []
        passed=passed and len(language_twins)==2 and all(row['passed'] for row in language_twins)
        rows=[dict(name=a.name,passed=passed,guest_build=guest_build,twin_build=twin_build,
                   execute=guest,oracle=reference,language_twins=language_twins,
                   language_implementations=3)]
    return report("goose-arm64",rows,a.output,before,runner="qemu-aarch64",native_verified=False,
                  source_sha256=sha(source.read_bytes()),twin_sha256=sha(twin.read_bytes()))
if __name__=="__main__":raise SystemExit(main())
