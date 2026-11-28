#!/usr/bin/env python3
"""UBSan/bounds on retained C expression helper, within the 1 GiB VM ceiling.

ASan's multi-terabyte shadow mapping does not fit that ceiling. This gate
does not claim to instrument the self-hosted machine-code compiler.
"""
import argparse
import os
from pathlib import Path
import tempfile
from common import ROOT, constrain, pins, report, run, sha
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output",required=True,type=Path)
    a=ap.parse_args()
    constrain();before=pins();rows=[]
    with tempfile.TemporaryDirectory(prefix="sov-ubsan-") as td:
        image=Path(td)/"fuzz"
        sources=["tools/p2_syntax_fuzz.c","tools/native_syntax.c"]
        command=["cc","-O1","-g","-fsanitize=undefined,bounds,object-size",
                 "-fno-sanitize-recover=all",*[ROOT/p for p in sources],"-o",image]
        build=run(command)
        rows.append(dict(name="instrumented-build",passed=build["rc"]==0,result=build))
        if build["rc"]==0:
            execution=run([image],env=dict(os.environ,UBSAN_OPTIONS="halt_on_error=1:print_stacktrace=1"))
            rows.append(dict(name="300000-fresh-inputs",
                             passed=execution["rc"]==0 and "PASS 300000 fresh buffers" in execution["stdout"]
                             and not execution["stderr"],result=execution))
    return report("ubsan-bounds",rows,a.output,before,
                  source_sha256={p:sha((ROOT/p).read_bytes()) for p in sources},
                  scope="retained C syntax helper; not the self-hosted compiler",
                  asan="not run: shadow-address reservation exceeds mandated 1 GiB VM cap")
if __name__=="__main__":raise SystemExit(main())
