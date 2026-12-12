#!/usr/bin/env python3
"""Rebuild maintained canonical target paths and expose outstanding source forks.

The gate deliberately fails while retained per-target compiler source forks
remain. Passing ABI/container probes do not certify a foreign OS loader.
"""
import argparse, hashlib, json, os, platform, re, struct, subprocess, tempfile, time
from pathlib import Path
import build_foreign, build_macho, build_windows_full
from compiler_sources import read_source, CORE
from pack_compiler import flat_receipt
ROOT=Path(__file__).resolve().parents[2]

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def tasks(text):
    headers=list(re.finditer(r"(?m)^([A-Za-z_]\w*)(?: [A-Za-z_0-9 ]+)?:\n",text))
    return {m[1]:text[m.start():headers[i+1].start() if i+1<len(headers) else len(text)].strip() for i,m in enumerate(headers)}

def run(args):
    p=subprocess.run(["timeout","-k","2s","15s",*map(str,args)],cwd=ROOT,capture_output=True)
    return dict(command=list(map(str,args)),returncode=p.returncode,
                stdout=p.stdout.decode(errors="replace")[-2000:],stderr=p.stderr.decode(errors="replace")[-2000:])

def container(path,target):
    b=path.read_bytes()
    if target=="windows":
        from compiler_size_gate import pe
        return pe(b)
    if target=="macos":
        assert b[:4]==bytes.fromhex("cffaedfe")
        assert struct.unpack_from("<I",b,4)[0]==0x1000007
        assert struct.unpack_from("<I",b,12)[0]==2
        return dict(format="Mach-O64",bytes=len(b),native_execution=False)
    assert b[:6]==b"\x7fELF\x02\x01" and struct.unpack_from("<H",b,18)[0]==62
    assert b[7]==build_foreign.OSABI[target]
    ph=struct.unpack_from("<Q",b,32)[0];stride,count=struct.unpack_from("<HH",b,54)
    nx=False
    for i in range(count):
        kind,flags=struct.unpack_from("<II",b,ph+i*stride)
        assert not (kind==1 and flags&3==3),"RWX load"
        if kind==0x6474e551:nx=flags==6
    assert nx and struct.unpack_from("<H",b,16)[0]==3
    return dict(format="ELF64",osabi=b[7],pie=True,wx=True,nx_stack=True,bytes=len(b),native_execution=False)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output",required=True,type=Path);a=ap.parse_args()
    cpu=min(os.sched_getaffinity(0));os.sched_setaffinity(0,{cpu})
    text=read_source();canonical=tasks(text)
    paths=sorted(p for p in (ROOT/"compilers").rglob("compiler.sov") if p.relative_to(ROOT).as_posix()!="compilers/linux/compiler.sov")
    rows=[]
    for p in paths:
        old=tasks(p.read_text());common=old.keys()&canonical.keys()
        rows.append(dict(path=str(p.relative_to(ROOT)),bytes=p.stat().st_size,sha256=sha(p),
                         task_count=len(old),shared_task_names=len(common),
                         identical_task_text=sum(old[k]==canonical[k] for k in common)))
    missing_adapters=["android", "windows-arm64"]
    arm_core=ROOT/"tools/fast/native_core_arm64.sov"
    result=dict(schema=1,item="Z6",date="2026-11-28",cpu_pin=cpu,host=platform.platform(),
                git_head=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT).decode().strip(),
                canonical_source=str(CORE.relative_to(ROOT)),canonical_sha256=sha(CORE),
                expanded_source_sha256=hashlib.sha256(text.encode()).hexdigest(),
                independent_arm_core=dict(path="tools/fast/native_core_arm64.sov",sha256=sha(arm_core)) if arm_core.exists() else None,
                missing_canonical_adapters=missing_adapters,
                command="python3 -B tools/fast/z6_gate.py --output tools/fast/evidence/Z6-2026-11-28.json",
                inputs={name:sha(ROOT/name) for name in ["tools/fast/compiler_sources.py","tools/fast/build_foreign.py","tools/fast/build_macho.py","tools/fast/build_windows_full.py","tools/fast/rt.sov","compilers/windows/rt.sov"]},
                retained_per_target_forks=rows,retained_fork_count=len(rows),rebuilds=[],
                full_consolidation=False,passed=False,status="FAILED",
                limitations=["Per-target source forks remain; their removal and caller migration are not complete.",
                             "ARM64 still has an independent architecture/frontend core. The experimental port_arm64 graft is not chain-qualified.",
                             "Foreign compiler processes execute on Linux; container checks do not qualify foreign kernel enforcement or native execution."])
    try:
        with tempfile.TemporaryDirectory(prefix="sov-z6-") as td:
            d=Path(td)
            for target in [*build_foreign.OSABI,"macos","windows"]:
                row=dict(target=target,passed=False);started=time.monotonic()
                try:
                    cc=d/(target+"-compiler")
                    if target=="windows":receipt=build_windows_full.build(cc)
                    elif target=="macos":receipt=build_macho.build(target,cc)
                    else:receipt=build_foreign.build(target,cc)
                    row.update(build=receipt,compiler_bytes=cc.stat().st_size,compiler_sha256=sha(cc),
                               host_hardening=flat_receipt(cc.read_bytes()),cases=[])
                    for name,source,success in [
                        ("hello","main:\n    print 42\n    return 0\n",True),
                        ("mutable","value: 40\nmain:\n    value: value + 2\n    print value\n    return 0\n",True),
                        ("refusal","main:\n    return nonexistent_task(42)\n",False)]:
                        src=d/(target+"-"+name+".sov");out=d/(target+"-"+name)
                        src.write_text(source);case=run([cc,src,"-o",out])
                        case["fixture"]=name
                        assert (case["returncode"]==0)==success,case
                        if success:
                            case["artifact_sha256"]=sha(out)
                            if target=="sovrenos":
                                b=out.read_bytes();assert b[:3]==b"SXE";case["container"]=dict(format="SXE",native_execution=False)
                            else:case["container"]=container(out,target)
                        row["cases"].append(case)
                    row["passed"]=True
                except Exception as error:row["error"]=str(error)[-4000:]
                row["seconds"]=time.monotonic()-started;result["rebuilds"].append(row)
                a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(result,indent=2)+"\n")
                print(target,"PASS" if row["passed"] else "FAIL "+row.get("error","")[-200:],flush=True)
    finally:
        result["maintained_rebuilds_passed"]=sum(r["passed"] for r in result["rebuilds"])
        result["maintained_rebuilds_total"]=len(result["rebuilds"])
        result["full_consolidation"]=not rows and not result["independent_arm_core"] and not missing_adapters
        result["passed"]=result["full_consolidation"] and all(r["passed"] for r in result["rebuilds"])
        result["status"]="VERIFIED" if result["passed"] else "FAILED"
        a.output.write_text(json.dumps(result,indent=2)+"\n")
    print("Z6 full consolidation",result["status"]+":",len(rows),"retained per-target compiler.sov files")
    return 0 if result["passed"] else 1

if __name__=="__main__":raise SystemExit(main())
