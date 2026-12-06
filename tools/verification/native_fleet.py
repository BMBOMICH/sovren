#!/usr/bin/env python3
"""Run native-host probes; wrong-ISA cross-drivers never qualify as native."""
import argparse,hashlib,json,os,platform,signal,subprocess,sys,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
PROFILES={
 "linux-x64":("Linux",("x86_64","amd64"),"compilers/linux/compiler"),
 "linux-arm64":("Linux",("aarch64","arm64"),"compilers/linux/arm64/compiler.arm64"),
 "windows-x64":("Windows",("amd64","x86_64"),"compilers/windows/compiler.exe"),
 "windows-arm64":("Windows",("arm64","aarch64"),"compilers/windows/arm64/compiler.exe"),
 "macos-x64":("Darwin",("x86_64","amd64"),"compilers/apple/macos/compiler.macos"),
 "macos-arm64":("Darwin",("arm64","aarch64"),"compilers/apple/macos-arm64/compiler.macos"),
 "freebsd-x64":("FreeBSD",("amd64","x86_64"),"compilers/operating-systems/freebsd/compiler.freebsd"),
 "openbsd-x64":("OpenBSD",("amd64","x86_64"),"compilers/operating-systems/openbsd/compiler.openbsd"),
 "netbsd-x64":("NetBSD",("amd64","x86_64"),"compilers/operating-systems/netbsd/compiler.netbsd"),
}
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def native_image(path,system,arm):
    if not path.is_file():return False,"native compiler is absent"
    b=path.read_bytes()
    if system=="Windows":
        if b[:2]!=b"MZ" or len(b)<64:return False,"native compiler is not PE"
        at=int.from_bytes(b[60:64],"little");machine=int.from_bytes(b[at+4:at+6],"little")
        return machine==(0xaa64 if arm else 0x8664),f"PE machine {machine:#x}"
    if system=="Darwin":
        if b[:4]!=b"\xcf\xfa\xed\xfe":return False,"native compiler is not Mach-O"
        cpu=int.from_bytes(b[4:8],"little")
        return cpu==(0x100000c if arm else 0x1000007),f"Mach-O CPU {cpu:#x}"
    if b[:4]!=b"\x7fELF" or len(b)<20:return False,"native compiler is not ELF"
    machine=int.from_bytes(b[18:20],"little");good=machine==(183 if arm else 62)
    osabi={"FreeBSD":9,"OpenBSD":12,"NetBSD":2}.get(system)
    if osabi is not None:good=good and b[7]==osabi
    return good,f"ELF machine {machine}, OSABI {b[7]}"
def invoke(cmd):
    start=time.monotonic();kw={} if os.name=="nt" else {"start_new_session":True}
    p=subprocess.Popen(list(map(str,cmd)),cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
        env=dict(os.environ,PYTHONDONTWRITEBYTECODE="1"),**kw)
    try:out,err=p.communicate(timeout=15);rc=p.returncode
    except subprocess.TimeoutExpired:
        if os.name=="nt":subprocess.run(["taskkill.exe","/PID",str(p.pid),"/T","/F"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=2)
        else:os.killpg(p.pid,signal.SIGKILL)
        out,err=p.communicate(timeout=2);rc=124
    return dict(rc=rc,stdout=out.decode("utf-8","replace").replace("\r\n","\n"),
        stderr=err.decode("utf-8","replace").replace("\r\n","\n"),seconds=time.monotonic()-start)
def main():
    p=argparse.ArgumentParser();p.add_argument("--profile",choices=PROFILES,required=True);p.add_argument("--output",type=Path,required=True);a=p.parse_args()
    system,machines,relative=PROFILES[a.profile]
    limit_applied=False
    if os.name=="nt":
        from native_windows import memory_job
        job=memory_job()
    else:
        import resource
        import math
        if hasattr(resource,"RLIMIT_AS"):
            try:
                soft,hard=resource.getrlimit(resource.RLIMIT_AS)
                want=1024**3
                if hard!=resource.RLIM_INFINITY: want=min(want,hard)
                if soft==resource.RLIM_INFINITY or soft>want: resource.setrlimit(resource.RLIMIT_AS,(want,hard))
                limit_applied=True
            except (ValueError,OSError):
                limit_applied=False
        try: resource.setrlimit(resource.RLIMIT_CORE,(0,0))
        except (ValueError,OSError): pass
    host=platform.system();machine=platform.machine().lower();rows=[]
    host_ok=host==system and machine in machines
    rows.append(dict(name="actual-native-host",passed=host_ok,system=host,machine=machine,emulator=False))
    compiler=ROOT/relative;ok,description=native_image(compiler,system,"arm64" in a.profile)
    emulated=False
    if not ok and a.profile=="windows-arm64":
        fallback=ROOT/"compilers/windows/compiler.exe";fok,fdesc=native_image(fallback,"Windows",False)
        if fok:
            compiler=fallback;ok=True;emulated=True;description=fdesc+" (x64 PE under Windows ARM64 emulation)"
    rows.append(dict(name="native-compiler-container",passed=ok,description=description,path=str(compiler.relative_to(ROOT)),emulated=emulated))
    if host_ok and ok:
        compiler.chmod(compiler.stat().st_mode|0o111)
        if system=="Darwin":
            signed=invoke(["codesign","--verify","--strict",compiler])
            rows.append(dict(name="verify-original-native-compiler-signature",passed=signed["rc"]==0,result=signed))
        with tempfile.TemporaryDirectory(prefix="sov-native-fleet-") as td:
            d=Path(td);src=d/"hello.sov";image=d/("hello.exe" if system=="Windows" else "hello")
            src.write_text("main:\n    print 42\n    return 0\n")
            built=invoke([compiler,src,"-o",image])
            rows.append(dict(name="native-compile",passed=built["rc"]==0 and image.is_file(),result=built))
            if system=="Darwin" and built["rc"]!=0:
                import shutil
                debugger=shutil.which("lldb")
                if debugger:
                    rows[-1]["crash_diagnostics"]=invoke([debugger,"--batch",
                        "-o","run","-k","thread backtrace","-k","register read",
                        "-k","disassemble --pc --count 12","--",compiler,src,"-o",image])
            if image.is_file():
                image.chmod(image.stat().st_mode|0o111)
                if system=="Darwin":
                    signed=invoke(["codesign","--verify","--strict",image])
                    rows.append(dict(name="verify-original-native-program-signature",passed=signed["rc"]==0,result=signed))
                result=invoke([image]);rows.append(dict(name="native-execution",passed=(result["rc"],result["stdout"],result["stderr"])==(0,"42\n",""),result=result,sha256=digest(image)))
            if system == "Linux":
                core=ROOT/("tools/fast/core_driver_arm64.sov" if "arm64" in a.profile else "tools/fast/core_driver.sov")
                for repetition in (1,2):
                    seed=compiler
                    generations=[]
                    for generation in (1,2,3):
                        raw=d/f"bootstrap-{repetition}-{generation}.raw"
                        target=d/f"bootstrap-{repetition}-{generation}"
                        r=invoke([seed,core,"-o",raw,"--unsafe","--allow-fs",*([] if "arm64" in a.profile else ["--driver-core"])])
                        good=r["rc"]==0 and raw.is_file()
                        if good and "arm64" not in a.profile:
                            packed=invoke([sys.executable,"-B",ROOT/"tools/fast/pack_compiler.py",raw,"-o",target])
                            good=packed["rc"]==0 and target.is_file()
                        elif good:
                            target.write_bytes(raw.read_bytes())
                        if good:
                            target.chmod(target.stat().st_mode|0o111)
                            generations.append(digest(target));seed=target
                        rows.append(dict(name=f"native-bootstrap-{repetition}-{generation}",passed=good,result=r))
                        if not good:break
                    rows.append(dict(name=f"native-fixed-point-{repetition}",
                        passed=len(generations)==3 and len(set([digest(compiler),*generations]))==1,
                        shipped=digest(compiler),generations=generations))
                lane="arm64" if "arm64" in a.profile else "x86"
                for gate in ("native_loops","native_semantics"):
                    evidence=d/(gate+".json")
                    r=invoke([sys.executable,"-B",ROOT/"tools/verification"/(gate+".py"),"--lane",lane,"--output",evidence])
                    rows.append(dict(name=gate,passed=r["rc"]==0,result=r,
                        evidence=json.loads(evidence.read_bytes()) if evidence.exists() else None))
                # Direct memfd execution is required on the actual native ISA.
                r=invoke([compiler,"run",src])
                rows.append(dict(name="native-sealed-memfd-execveat",passed=(r["rc"],r["stdout"],r["stderr"])==(0,"42\n",""),result=r))
                if lane=="arm64":
                    from dudect import inventory
                    import statistics,math
                    groups={cipher:[[],[]] for cipher in ("p256","aes")}
                    for sample_lane,cipher,index in inventory():
                        if sample_lane!=lane:continue
                        evidence=d/f"timing-{cipher}-{index}.json"
                        r=invoke([sys.executable,"-B",ROOT/"tools/verification/dudect.py","--lane",lane,"--cipher",cipher,"--index",index,"--output",evidence])
                        payload=json.loads(evidence.read_bytes()) if evidence.exists() else {}
                        good=r["rc"]==0 and payload.get("native_arm64") is True and payload.get("runner")==[]
                        rows.append(dict(name=f"native-dudect-{cipher}-{index}",passed=good,result=r,evidence=payload))
                        if good:
                            for cls,cycles in payload["samples"]:groups[cipher][cls].append(cycles)
                    for cipher,values in groups.items():
                        needed=6 if cipher=="p256" else 1000
                        good=min(map(len,values))>=needed
                        value=None
                        if good:
                            means=list(map(statistics.mean,values));variances=list(map(statistics.variance,values))
                            denominator=math.sqrt(sum(v/len(g) for v,g in zip(variances,values)))
                            value=(means[0]-means[1])/denominator if denominator else (0 if means[0]==means[1] else math.inf)
                            good=math.isfinite(value) and abs(value)<=4.5
                        rows.append(dict(name="native-welch-"+cipher,passed=good,welch_t=value if value is None or math.isfinite(value) else str(value),
                            samples_per_class=list(map(len,values)),threshold=4.5,scope="Same invocation samples; screening is not a constant-time proof"))
                    aux={}
                    data=Path("/proc/self/auxv").read_bytes()
                    import struct
                    for kind,value in struct.iter_unpack("QQ",data):
                        if kind==0:break
                        aux[kind]=value
                    # Execute the guarded-page positive and negative controls.
                    # arm64_host uses the actual ISA, or QEMU -cpu max when this
                    # runner exposes no BTI, with that scope in its receipt.
                    evidence=d/"bti-enforcement.json"
                    r=invoke([sys.executable,"-B",ROOT/"tools/verification/arm64_host.py",
                              "--case","bti","--output",evidence])
                    proof=json.loads(evidence.read_bytes()) if evidence.exists() else {}
                    controls=[row for row in proof.get("rows",[]) if row.get("name")=="guarded-page-BTI-enforcement"]
                    bti=r["rc"]==0 and len(controls)==1 and controls[0].get("passed") is True
                    emulated_bti=bool(controls and controls[0].get("emulated"))
                    rows.append(dict(name="native-arm64-bti-hardware",passed=bti,hwcap2=aux.get(26,0),
                        execution="emulated" if emulated_bti else "native",result=r,evidence=proof,
                        scope="Executed guarded-page BTI positive and negative controls"))
            for shard in range(1,17):
                evidence=d/f"conformance-{shard}.json"
                r=invoke([sys.executable,"-B",ROOT/"tools/verification/conformance.py","--compiler",compiler,"--shard",f"{shard}/16","--output",evidence])
                rows.append(dict(name=f"conformance233-{shard}",passed=r["rc"]==0,result=r,evidence=json.loads(evidence.read_bytes()) if evidence.exists() else None))
    result=dict(schema=1,kind="native-fleet",profile=a.profile,host=platform.platform(),
        compiler_sha256=digest(compiler) if compiler.is_file() else None,rows=rows,
        pass_all=all(r["passed"] for r in rows),native_verified=host_ok and ok and all(r["passed"] for r in rows),
        process_timeout_seconds=15,memory_limit_bytes=1024**3,memory_limit_applied=limit_applied,
        limitation="Only executed rows are evidence. Missing native compiler/container or missing corpus output fails.")
    a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(result,indent=2)+"\n")
    for row in rows:
        if not row["passed"]:
            # Put the actual failure before provenance; job logs truncate long
            # JSON lines and previously lost every BSD conformance diagnosis.
            concise={k:v for k,v in row.items() if k!="evidence"}
            proof=row.get("evidence") or {}
            concise["failed_cases"]=[{k:v for k,v in item.items() if k not in ("input_sha256","source_migration")}
                for item in proof.get("rows",[]) if not item.get("passed",True)]
            print("FAILED "+json.dumps(concise,sort_keys=True))
    print(json.dumps({"profile":a.profile,"passed":sum(r["passed"] for r in rows),"total":len(rows),"emulated":emulated}))
    return 0 if result["pass_all"] else 1
if __name__=="__main__":raise SystemExit(main())
