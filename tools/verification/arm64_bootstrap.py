#!/usr/bin/env python3
"""Reproduce the complete standalone ARM64 compiler in a real Linux guest."""
import argparse,hashlib,json,tempfile
from pathlib import Path
from arm64_guest import run_guest
ROOT=Path(__file__).resolve().parents[2]
def sha(data):return hashlib.sha256(data).hexdigest()
def qualify(kernel,evidence):
    evidence.mkdir(parents=True,exist_ok=False)
    seed="compilers/linux/arm64/compiler.arm64";source="tools/fast/native_core_arm64.sov"
    inputs={name:ROOT/name for name in (seed,source,"tools/fast/rt_arm64.sov","library/sys.sov")}
    before={name:sha(path.read_bytes()) for name,path in inputs.items()}
    commands=[];requires=[];exports=[];previous=seed
    for generation in range(1,4):
        output="compiler"+str(generation)
        commands.append(["/job/"+previous,source,"-o",output,"--unsafe","--allow-fs"])
        requires.append(None if generation==1 else generation-2)
        exports.append(output);previous=output
    statuses,images=run_guest(kernel=kernel,inputs=inputs,commands=commands,exports=exports,evidence=evidence/"guest",requires=requires,command_timeout=30)
    results=[]
    for name,status,data in zip(exports,statuses,images):
        if data is not None:(evidence/name).write_bytes(data)
        for stream in ("stdout","stderr"):(evidence/(name+"."+stream)).write_bytes(status[stream])
        same=data is not None and data==inputs[seed].read_bytes()
        results.append(dict(name=name,component="compiler",status=status["status"],returncode=status["rc"],bytes=len(data) if data else None,sha256=sha(data) if data else None,seed_sha256=before[seed],raw_equal_shipped=same,passed=status==dict(status="exit",rc=0,stdout=b"",stderr=b"") and same))
    after={name:sha(path.read_bytes()) for name,path in inputs.items()}
    result=dict(schema=2,scope="Complete installed ARM64 compiler; full-system Linux guest; no native-hardware claim",input_sha256=before,input_drift=before!=after,rows=results,total=len(results),passed=sum(row["passed"] for row in results),pass_all=len(results)==3 and all(row["passed"] for row in results) and before==after)
    (evidence/"result.json").write_text(json.dumps(result,indent=2)+"\n")
    return result
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--kernel",required=True,type=Path);p.add_argument("--evidence",type=Path);a=p.parse_args()
    with tempfile.TemporaryDirectory(prefix="sov-arm64-bootstrap-") as td:result=qualify(a.kernel,a.evidence or Path(td)/"artifacts")
    print(json.dumps(result));return 0 if result["pass_all"] else 1
if __name__=="__main__":raise SystemExit(main())
