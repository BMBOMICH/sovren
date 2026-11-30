#!/usr/bin/env python3
"""Seeded native compiler arithmetic oracles and malformed-input smoke fuzzing."""
import argparse
import random
from pathlib import Path
import tempfile
from common import ROOT, constrain, pins, report, run, sha

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output", required=True, type=Path)
    ap.add_argument("--shard", default="1/1")
    ap.add_argument("--compiler", type=Path, default=ROOT/"compilers/linux/compiler",
                    help="self-hosted compiler binary to fuzz (default: checked-in x64 compiler)")
    ap.add_argument('--runner',nargs='+',default=[],help='explicit target runner, for example qemu-aarch64')
    a=ap.parse_args()
    cc=a.compiler if a.compiler.is_absolute() else ROOT/a.compiler
    cc=cc.resolve()
    if not cc.is_file(): ap.error(f"compiler does not exist: {cc}")
    constrain()
    before=pins()
    rng=random.Random(233240)
    cases=[]
    for i in range(96):
        x,y,z=[rng.randrange(-1000,1001) for _ in range(3)]
        op=rng.choice(("+","-","*"))
        value={"+":x+y,"-":x-y,"*":x*y}[op]+z
        source=f"calc a b c:\n    return (a {op} b) + c\nmain:\n    print calc({x}, {y}, {z})\n"
        cases.append((f"arithmetic-{i}",source,f"{value}\n"))
    for i,source in enumerate([
        "main:\n    print absent_symbol\n", "main:\n    print _sov_unresolved_runtime()\n",
        "main:\n    if 1 -> print 1\n", "main:\n    print 1 ;; print 2\n",
        "use:\n    string\nmain:\n    return 0\n",
        "main:\n    print (((1\n", "main:\n    print 1 +\n",
        "main:\n\tprint 1\n",
    ]):
        cases.append((f"rejection-{i}",source,None))
    part,total=map(int,a.shard.split("/"))
    if not 1<=part<=total<=len(cases):ap.error("invalid shard")
    cases=cases[len(cases)*(part-1)//total:len(cases)*part//total]
    rows=[]
    with tempfile.TemporaryDirectory(prefix="sov-fuzz-") as td:
        d=Path(td)
        for name,source,want in cases:
            src=d/"input.sov";src.write_text(source)
            out=d/"program";out.unlink(missing_ok=True)
            build=run([*a.runner,cc,src,"-o",out])
            execution=run([*a.runner,out]) if build["rc"]==0 and out.is_file() else None
            ok=(bool(execution and (execution["rc"],execution["stdout"],execution["stderr"])==(0,want,""))
                if want is not None else build["rc"]==2 and bool(build["stderr"]) and not out.exists())
            rows.append(dict(name=name,source_sha256=sha(source.encode()),build=build,
                             execute=execution,passed=ok))
            if not ok:print("FAIL",name,build,execution,flush=True)
    return report("seeded-native-fuzz",rows,a.output,before,seed=233240,shard=a.shard,
                  compiler=str(cc),compiler_sha256=sha(cc.read_bytes()),
                  runner=a.runner,
                  scope="96 independent arithmetic oracles and 8 malformed/removed-syntax inputs")
if __name__=="__main__":raise SystemExit(main())
