#!/usr/bin/env python3
"""Run one legacy master check with strict PASS-only results and bounded children."""
import argparse
import importlib.util
from pathlib import Path
import tempfile
from types import SimpleNamespace
from common import ROOT, constrain, pins, report, run

# Each function is an independent fresh process. Known failures are fatal.
CHECKS={
 "security-crypto":("c_wave5_crypto",()),
 "security-tls-pkix":("c_wave5_tls_pkix",()),
 "security-seccomp":("c_p16_seccomp",()),
 "security-secret":("c_p17_secret",()),
 "security-argv-output":("c_p18_argv_output",()),
 "security-canary":("c_p14_canary",()),
 "security-dudect":("c_p13_dudect",()),
 "security-wx":("c_hardening",(False,)),
 "security-pie":("c_hardening",(True,)),
 "security-pe":("c_hardening_pe",()),
 "privacy":("c_privacy",()),
 "scale-8mb":("c_n34",()),
 "unresolved":("c_n08",()),
 "wipe":("c_n06",()),
 "strcat-rss":("c_n04",()),
 "checked-traps":("c_n10",()),
 "tco":("c_n40",()),
 "dynamic-ffi":("c_wave6_cli_ffi",()),
 "cross-fleet":("c_cross",()),
 "translation":("c_timing",()),
}
def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("--check",choices=sorted(CHECKS),required=True)
    ap.add_argument("--output",required=True,type=Path);a=ap.parse_args()
    constrain();before=pins()
    spec=importlib.util.spec_from_file_location("legacy_master",ROOT/"tools/fast/master_gate.py")
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    mod.ARGS=SimpleNamespace(quick=False,freeze=False,strict=True)
    def bounded(args,timeout=15,cwd=ROOT,env=None):
        result=run([*mod._emu_prefix(args[0]), *args],cwd=cwd,env=env)
        return result["rc"],result["stdout"],result["stderr"]
    mod.run=bounded
    name,args=CHECKS[a.check]
    with tempfile.TemporaryDirectory(prefix="sov-master-one-") as td:
        try:
            status,detail=getattr(mod,name)(Path(td),*args)
        except Exception as exc:
            status,detail="FAIL",f"{type(exc).__name__}: {exc}"
    rows=[dict(name=a.check,status=status,detail=detail,passed=status=="PASS")]
    print(status,a.check,detail,flush=True)
    return report("master-check",rows,a.output,before,check=a.check)
if __name__=="__main__":raise SystemExit(main())
