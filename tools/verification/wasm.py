#!/usr/bin/env python3
"""Fresh retained Wasm validation with strict per-artifact qualification."""
import argparse
import json
from pathlib import Path
import shutil
import sys
import tempfile
from common import ROOT,constrain,pins,report,run

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output",type=Path,required=True)
    args=ap.parse_args()
    constrain();before=pins();rows=[]
    validator=shutil.which("wasm-validate")
    rows.append(dict(name="available-validator",passed=bool(validator),executable=validator))
    if validator:
        with tempfile.TemporaryDirectory(prefix="sov-wasm-fresh-") as td:
            out=Path(td)/"audit.json"
            result=run([sys.executable,"-B","tools/fast/agent8_wasm_audit.py",
                        "--validator",validator,"--output",out])
            rows.append(dict(name="fresh-owner-audit",passed=result["rc"]==0 and out.is_file(),result=result))
            if out.is_file():
                data=json.loads(out.read_bytes())
                for item in data["rows"]:
                    validation=item.get("validation")
                    valid=isinstance(validation,dict) and validation.get("valid") is True
                    feature=item.get("feature")
                    rows.append(dict(name=item.get("id") or feature,passed=item.get("compile_rc")==0 and valid
                                     and (not feature or item.get("feature_instructions_present") is True),
                                     observed=item))
    return report("wasm-validation",rows,args.output,before,
                  scope="Fresh container validation and emitted feature inspection; no native foreign-host certification.")
if __name__=="__main__":raise SystemExit(main())
