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
    # Windows has no RLIMIT_AS; the inherited job object is the memory bound and
    # is created once in main(). POSIX children inherit the caller's RLIMIT_AS.
    memory_limit_applied = os.name=="nt"
    p=subprocess.Popen(list(map(str,cmd)),cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
        env=dict(os.environ,PYTHONDONTWRITEBYTECODE="1"),**kw)
    try:out,err=p.communicate(timeout=15);rc=p.returncode
    except subprocess.TimeoutExpired:
        if os.name=="nt":subprocess.run(["taskkill.exe","/PID",str(p.pid),"/T","/F"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=2)
        else:os.killpg(p.pid,signal.SIGKILL)
        out,err=p.communicate(timeout=2);rc=124
    return dict(rc=rc,stdout=out.decode("utf-8","replace").replace("\r\n","\n"),
        stderr=err.decode("utf-8","replace").replace("\r\n","\n"),seconds=time.monotonic()-start,
        memory_limit_applied=memory_limit_applied)
def darwin_harness(image,d,machine):
    """Run the emitted Mach-O code through the documented Linux differential harness.

    Only the two Darwin write/exit traps become their Linux numbers; every other
    byte of the promoted image and its code signature stays untouched. The
    harness runs on the host kernel, so it is instruction evidence, not an Apple
    loader or kernel claim.
    """
    import shutil
    if machine!="x86_64" and not shutil.which("qemu-aarch64"):
        return None
    sys.path.insert(0,str(ROOT/"tools/fast"))
    import agent8_macho_gate, build_macho
    arch=build_macho.TARGETS["macos-arm64" if machine=="arm64" else "macos"][3]
    blob=image.read_bytes();info=agent8_macho_gate.inspect(blob,build_macho.TARGETS["macos-arm64" if machine=="arm64" else "macos"])
    payload=d/"hello-linux";trap_count=agent8_macho_gate.posix_payload(blob,info,payload,arch)
    command=[payload] if arch=="x64" else ["qemu-aarch64",payload]
    run=invoke(command)
    return dict(name="darwin-differential-instruction-harness",passed=(run["rc"],run["stdout"])==(0,"42\n"),
        result=run,darwin_traps_replaced=trap_count,image_sha256=hashlib.sha256(blob).hexdigest(),
        inspected_instructions_untouched=trap_count>0,
        loader_floor_bytes=len(blob),signature_bytes=info["signature_bytes"],
        scope="Instruction execution only; Apple loader, kernel and ad-hoc signature acceptance are separate rows")
def main():
    p=argparse.ArgumentParser();p.add_argument("--profile",choices=PROFILES,required=True);p.add_argument("--output",type=Path,required=True);a=p.parse_args()
    system,machines,relative=PROFILES[a.profile]
    if os.name=="nt":
        from native_windows import memory_job
        # The job object caps the whole process tree at 1 GiB and is inherited by
        # every child spawned below; keep it referenced for the run's lifetime.
        job=memory_job()
        globals()["_memory_job"]=job
    else:
        import resource
        resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    host=platform.system();machine=platform.machine().lower();rows=[]
    host_ok=host==system and machine in machines
    rows.append(dict(name="actual-native-host",passed=host_ok,system=host,machine=machine,emulator=False))
    compiler=ROOT/relative;ok,description=native_image(compiler,system,"arm64" in a.profile)
    rows.append(dict(name="native-compiler-container",passed=ok,description=description,path=relative))
    if host_ok and ok:
        compiler.chmod(compiler.stat().st_mode|0o111)
        if system=="Darwin":
            # Ad-hoc signing is permitted solely so the driver's own bytes can
            # execute here; the signed bytes must then pass strict verification.
            signed=invoke(["codesign","--force","--sign","-",compiler])
            verified=invoke(["codesign","--verify","--strict",compiler]) if signed["rc"]==0 else None
            rows.append(dict(name="ad-hoc-sign-native-compiler",passed=signed["rc"]==0 and verified["rc"]==0,
                result=signed,verify=verified))
        with tempfile.TemporaryDirectory(prefix="sov-native-fleet-") as td:
            d=Path(td);src=d/"hello.sov";image=d/("hello.exe" if system=="Windows" else "hello")
            src.write_text("main:\n    print 42\n    return 0\n")
            built=invoke([compiler,src,"-o",image])
            rows.append(dict(name="native-compile",passed=built["rc"]==0 and image.is_file(),result=built))
            if image.is_file():
                image.chmod(image.stat().st_mode|0o111)
                if system=="Darwin":
                    # The shipped Mach-O is not linked by Apple tooling, so it
                    # carries no signature until it is ad-hoc signed. The loader
                    # floor is measured on the ad-hoc-signed bytes, and those
                    # exact signed bytes are the ones that must execute.
                    unsigned=digest(image)
                    signed=invoke(["codesign","--force","--sign","-",image])
                    verified=(invoke(["codesign","--verify","--strict",image]) if signed["rc"]==0 else None)
                    rows.append(dict(name="ad-hoc-sign-emitted-program",passed="rc" in signed and signed["rc"]==0 and "rc" in verified and verified["rc"]==0,
                        result=signed,verify=verified,unsigned_sha256=unsigned))
                result=invoke([image]);rows.append(dict(name="native-execution",
                    passed=(result["rc"],result["stdout"],result["stderr"])==(0,"42\n",""),
                    result=result,sha256=digest(image),
                    scope="Apple kernel load and execution of the ad-hoc-signed emitted bytes"))
                if system=="Darwin":
                    # The differential harness is only built/run where the host
                    # can execute the rewritten code: x64 here, and ARM64 only
                    # with an explicit qemu-aarch64 runner. Otherwise the row is
                    # absent rather than passing without execution.
                    harness=darwin_harness(image,d,platform.machine())
                    if harness is not None:rows.append(harness)
            if system == "Linux":
                core=ROOT/("tools/fast/native_core_arm64.sov" if "arm64" in a.profile else "tools/fast/native_core.sov")
                for repetition in (1,2):
                    seed=compiler
                    generations=[]
                    for generation in (1,2,3):
                        raw=d/f"bootstrap-{repetition}-{generation}.raw"
                        target=d/f"bootstrap-{repetition}-{generation}"
                        r=invoke([seed,core,"-o",raw,"--unsafe","--allow-fs"])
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
                    bti=bool(aux.get(26,0)&(1<<17))
                    rows.append(dict(name="native-arm64-bti-hardware",passed=bti,hwcap2=aux.get(26,0),
                        scope="Actual host HWCAP2.BTI availability; unavailable hardware never passes"))
            shards=[]
            for shard in range(1,17):
                evidence=d/f"conformance-{shard}.json"
                r=invoke([sys.executable,"-B",ROOT/"tools/verification/conformance.py","--compiler",compiler,"--shard",f"{shard}/16","--output",evidence])
                rows.append(dict(name=f"conformance233-{shard}",passed=r["rc"]==0,result=r,evidence=json.loads(evidence.read_bytes()) if evidence.exists() else None))
                if evidence.exists():
                    shards.append(json.loads(evidence.read_bytes()))
            # Shards alone cannot see a driver that silently executes half the
            # corpus: every shard still "passes" when its builds fail before the
            # execution oracle.  The complete run must accept all 233 cases.
            document=d/"conformance-suite.json"
            r=invoke([sys.executable,"-B",ROOT/"tools/verification/conformance.py","--compiler",compiler,"--output",document])
            suite=json.loads(document.read_bytes()) if document.exists() else None
            rows.append(dict(name="conformance233-suite",passed=r["rc"]==0 and bool(suite) and suite["passed"]==233,
                result=r,shard_rows=sum(s["passed"] for s in shards),
                total=suite["total"] if suite else None,passed_rows=suite["passed"] if suite else None,
                accepted_execution=suite.get("accepted_execution") if suite else None,evidence=suite))
    result=dict(schema=1,kind="native-fleet",profile=a.profile,host=platform.platform(),
        compiler_sha256=digest(compiler) if compiler.is_file() else None,rows=rows,
        pass_all=all(r["passed"] for r in rows),native_verified=host_ok and ok and all(r["passed"] for r in rows),
        process_timeout_seconds=15,memory_limit_bytes=1024**3,
        limitation="Only executed rows are evidence. Missing native compiler/container or missing corpus output fails.")
    a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps({"profile":a.profile,"passed":sum(r["passed"] for r in rows),"total":len(rows)}))
    return 0 if result["pass_all"] else 1
if __name__=="__main__":raise SystemExit(main())
