#!/usr/bin/env python3
"""Check the physical source frontier with the exact ARM64 image in a Linux VM."""
import argparse
import gzip
import json
from pathlib import Path
import tempfile

from arm64_guest import run_guest
from hostile_inputs import FILE_LIMIT, MIB, ROOT, SIMPLE, sha, sized


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kernel", required=True, type=Path)
    parser.add_argument("--compiler", required=True, type=Path)
    parser.add_argument("--evidence", required=True, type=Path)
    a = parser.parse_args()
    evidence = a.evidence.resolve()
    evidence.mkdir(parents=True)
    candidates = [
        ("root-at", "at.sov", "value"),
        ("root-above", "above.sov", "size"),
        ("include-small", "include-small.sov", "value"),
        ("include-at", "include-at.sov", "value"),
        ("include-above", "include-above.sov", "size"),
        ("aggregate", "aggregate.sov", "value"),
    ]
    command_plan, exports = [], []
    for name, file, want in candidates:
        command_plan.append(["/job/compiler", file, "-o", name])
        if want=="value":
            command_plan.append(["/job/"+name])
        exports.append(name)
    sources = {
        "at.sov": sized(SIMPLE,FILE_LIMIT),
        "above.sov": sized(SIMPLE,FILE_LIMIT+1),
        "small.sov": sized(SIMPLE,MIB),
        "include-small.sov": b"include small.sov\n",
        "include-at.sov": b"include at.sov\n",
        "include-above.sov": b"include above.sov\n",
        "aggregate.sov": b"include one.sov\ninclude two.sov\n"+SIMPLE,
        "one.sov": sized(b"",16*MIB+1),
        "two.sov": sized(b"",16*MIB+1),
    }
    input_identities = {}
    with tempfile.TemporaryDirectory(prefix="m08-arm-inputs-") as temp:
        folder=Path(temp)
        files={"compiler":a.compiler.resolve(),
               "tools/fast/rt_arm64.sov":ROOT/"tools/fast/rt_arm64.sov", "library/sys.sov":ROOT/"library/sys.sov"}
        for name, data in sources.items():
            path=folder/name
            path.write_bytes(data)
            files[name]=path
            payload=gzip.compress(data,compresslevel=3,mtime=0)
            saved=evidence/(name+".gz")
            saved.write_bytes(payload)
            input_identities[name]=dict(bytes=len(data),sha256=sha(data),gzip_sha256=sha(payload))
        rows, binaries=run_guest(kernel=a.kernel.resolve(),inputs=files,commands=command_plan,
                                  exports=exports,evidence=evidence/"vm")
    records = []
    i=0
    for (name,file,want), binary in zip(candidates,binaries,strict=True):
        row=rows[i]
        i+=1
        if want=="value":
            execution=rows[i]
            i+=1
            passed=(row["rc"] == 0 and row["status"]=="exit" and bool(binary)
                    and execution==dict(rc=0,status="exit",stdout=b"42\n",stderr=b""))
        else:
            execution=None
            passed=(row["rc"]==2 and row["status"]=="exit" and binary is None
                    and b"input file exceeds 32 MiB limit" in row["stderr"])
        for phase,outcome in (("compile",row),("execute",execution)):
            if outcome is not None:
                for key in ("stdout","stderr"):
                    path=evidence/f"{name}-{phase}.{key}"
                    path.write_bytes(outcome.pop(key))
                    outcome[key+"_sha256"]=sha(path.read_bytes())
        if binary is not None:
            (evidence/(name+".bin")).write_bytes(binary)
        records.append(dict(case=name,source=file,compile=row,execute=execution,expected=want,passed=bool(passed),
                            artifact_sha256=sha(binary) if binary is not None else None))
    report=dict(schema=1,kind="arm64-hostile-input-frontier",scope="Linux AArch64 kernel under QEMU system emulation",
                compiler_sha256=sha(a.compiler.read_bytes()),kernel_sha256=sha(a.kernel.read_bytes()),
                inputs=input_identities,rows=records,passed=sum(r["passed"] for r in records),
                pass_all=bool(records) and all(r["passed"] for r in records))
    (evidence/"result.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps({k:report[k] for k in ("kind","passed","pass_all")}))
    return 0 if report["pass_all"] else 1


if __name__=="__main__":
    raise SystemExit(main())
