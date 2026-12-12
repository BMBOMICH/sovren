#!/usr/bin/env python3
"""Bounded Linux grant and error matrix using only a sentinel and local sockets."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import platform
import shutil
import struct
import subprocess
import tempfile

from arm64_guest import _cap_child, digest, run_guest
from security_common import ROOT

HERE = Path(__file__).resolve()
SOURCE = ROOT / "tools/verification/fixtures/security/capability_probe.sov"
SHIM = SOURCE.with_suffix(".c")
STARTUP = {"x64": "tools/fast/rt.sov", "arm64": "tools/fast/rt_arm64.sov"}
FS, NET = "--allow-fs", "--allow-net"
GRANTS = dict(none=(), fs=(FS,), net=(NET,), both=(FS, NET))
# Inputs and expected effective runtime grants are declared together. The
# current-policy oracle is an observation contract, not release acceptance.
TRIALS = {
    "no-args": ((), ()),
    "fs": ((FS,), (FS,)),
    "net": ((NET,), (NET,)),
    "both": ((FS, NET), (FS, NET)),
    "reverse": ((NET, FS), (NET, FS)),
    "repeat": ((NET, NET), (NET,)),
    "output-alone": (("-o",), (FS,)),
    "output-with-value": (("-o", "local-test-name"), (FS,)),
    "near-misses": ((FS+"=", NET+"=1", "--allow-Net", "-O", "", FS+" "), ()),
    "separator": (("--",), ()),
    "post-separator-fs": (("--", FS), (FS,)),
    "post-separator-net": (("--", NET), (NET,)),
    "post-separator-both": (("--", FS, NET), (FS, NET)),
    "post-separator-output": (("--", "-o", "local-test-name"), (FS,)),
    "intermixed": (("normal-data", NET), (NET,)),
    "split": ((NET, "--", FS), (NET, FS)),
}
COMPILE_ERRORS = (FS+"=", NET+"=1", "--allow-Net", "-O", FS+" ", "--")
CONTROL_SECTIONS = ("base", "ffi", "thread")
ARM_INTERP = Path("/usr/aarch64-linux-gnu/lib/ld-linux-aarch64.so.1")
ARM_LIBC = ARM_INTERP.with_name("libc.so.6")
INSTALLED = {
    ROOT/"compilers/linux/compiler": ROOT/"compilers/linux/compiler",
    ROOT/"compilers/linux/arm64/compiler.arm64": ROOT/"compilers/linux/arm64/compiler.arm64",
}
INDEX = ROOT/"compilers/drivers/index.json"
SENTINEL = b"M"


def identity(path):
    return dict(path=str(path), sha256=digest(path.read_bytes()), bytes=path.stat().st_size)


def raw_run(argv, cwd, timeout=15, *, env=None):
    argv = list(map(str, argv))
    try:
        result = subprocess.run(argv, cwd=cwd, env=env, timeout=timeout, capture_output=True,
                                preexec_fn=lambda: _cap_child(1 << 30, 16 << 20))
        return dict(status="exit" if result.returncode >= 0 else "signal",
                    rc=result.returncode, stdout=result.stdout, stderr=result.stderr)
    except subprocess.TimeoutExpired as e:
        return dict(status="timeout", rc=124, stdout=e.stdout or b"", stderr=e.stderr or b"")
    except OSError as e:
        return dict(status="error", rc=125, stdout=b"", stderr=str(e).encode())


def save(out, label, argv, row, **extra):
    streams={}
    for kind in ("stdout", "stderr"):
        target=out/f"{label}.{kind}"
        target.write_bytes(row[kind])
        streams[kind]=identity(target)
    return dict(id=label, argv=list(map(str, argv)), status=row["status"], rc=row["rc"], **streams, **extra)


def good(row, stdout=b"", rc=0):
    return (row["status"], row["rc"], row["stdout"], row["stderr"]) == ("exit", rc, stdout, b"")


def image_ok(blob, arch):
    return (blob and len(blob)>=64 and blob[:6]==b"\x7fELF\x02\x01"
            and struct.unpack_from("<H",blob,18)[0]==(183 if arch=="arm64" else 62))


def fixture_files(out):
    base=SOURCE.read_text()
    prefix, main=base.rsplit("\nmain:",1)
    arg_report="""
m10_args:
    unsafe:
        count: _sov_argc()
        print count
        i: 1
        as long as i < count
            v: as text _sov_argv_get(i)
            print v
            i: i + 1
        return 0
"""
    variants={
        "base": prefix+arg_report+"\nmain:"+main.replace("print _sov_argc()", "m10_args()"),
        "ffi": arg_report+"""
extern "libm10_probe.so" m10_c_fs returns i64
extern "libm10_probe.so" m10_c_net returns i64
extern "libm10_probe.so" m10_c_policy returns i64

main:
    unsafe:
        print "M10-MAIN"
        print m10_c_fs()
        print m10_c_net()
        print m10_c_policy()
        m10_args()
        return 0
""",
        "thread": prefix+arg_report+"""
main:
    unsafe:
        a: spawn(m10_raw_fs)
        b: spawn(m10_raw_net)
        print "M10-MAIN"
        print join(a)
        print join(b)
        m10_args()
        return 0
""",
    }
    variants["absent"]=variants["base"].replace('"m10-sentinel"', '"m10-absent"')
    files={}
    for name,data in variants.items():
        p=out/(name+".sov")
        p.write_text(data)
        files[name]=p
    return files


def expected(kind, grants, args):
    fs=1 if FS in grants else -1
    net=1 if NET in grants else -1
    if kind=="absent" and fs==1:
        fs=-2 # ENOENT propagates to each API on an enabled fixture.
    calls=(fs, net, fs, net) if kind in ("base","absent") else (
        (fs, net, 12) if kind=="ffi" else (fs, net)) # no_new_privs=1, seccomp=2.
    return ("\n".join(map(str, ("M10-MAIN", *calls, len(args)+1, *args)))+"\n").encode()


def build_shim(out, scratch, arch, *, guest):
    cc=shutil.which("aarch64-linux-gnu-gcc" if guest else "cc")
    if cc is None:
        raise ValueError(arch+" C compiler unavailable")
    commands={
        "shim": [cc,"-O2","-Wall","-Wextra","-Werror","-shared","-fPIC",SHIM,"-o",scratch/"libm10_probe.so"],
        "outside-policy": [cc,"-O2","-Wall","-Wextra","-Werror","-DM10_STANDALONE",SHIM,"-o",scratch/"outside-policy"],
    }
    records={}
    for name,cmd in commands.items():
        row=raw_run(cmd,ROOT)
        records[name]=save(out,"build-"+name,cmd,row)
        if not good(row):
            raise ValueError(arch+" C control failed: "+str(out/f"build-{name}.stderr"))
        path=cmd[-1]
        shutil.copy2(path,out/path.name)
        records[name]["image"]=identity(out/path.name)
    return dict(commands=records, compiler=identity(Path(cc)))


def plan(files, compiler, arm, scratch):
    phases=[]
    exports=[]
    cpath="/job/compiler" if arm else str(compiler)
    def ref(name):
        return name if arm else str(scratch/name)
    def add(label,argv, **spec):
        phases.append((label,list(map(str,argv)),spec))
    interp=["/job/ld.so","--library-path","/job"] if arm else []
    add("outside-policy",[*interp, ("/job/outside-policy" if arm else scratch/"outside-policy")],
        kind="outside")
    for family in (*CONTROL_SECTIONS,"absent"):
        for profile,compile_grants in GRANTS.items():
            if family=="absent" and profile!="fs":
                continue
            name=f"{family}-{profile}"
            exports.append(name)
            add("compile-"+name,[cpath,(f"{family}.sov" if arm else files[family]),"--unsafe",
                                  *compile_grants,"-o",ref(name)],kind="build",export=name)
            for trial,(args,legacy_grants) in TRIALS.items():
                if family=="absent" and trial!="no-args":
                    continue
                if family in ("ffi","thread") and trial in ("reverse","repeat","separator","intermixed","split"):
                    continue
                invocation=["/job/"+name if arm else ref(name),*args]
                add(name+"-"+trial,[*interp,*invocation] if family=="ffi" else invocation,
                    kind=family, compile_grants=compile_grants, args=args, legacy_grants=legacy_grants)
    for i,flag in enumerate(COMPILE_ERRORS):
        image=f"invalid{i}"
        exports.append(image)
        add("compile-refuse-"+str(i),[cpath,("base.sov" if arm else files["base"]),"--unsafe",
                                      "-o",ref(image),flag],kind="reject",export=image,malformed=flag)
    return phases,exports


def native_startup_errors(out, scratch, env, positive, scope):
    tool=shutil.which("strace")
    if not tool or not (scratch/"base-none").is_file():
        return dict(passed=False, scope=scope, blocked="strace unavailable or missing executable")
    def trace(label, inject=None):
        log=out/(label+".trace")
        argv=[tool,"-qq","-o",log,"-e","trace=prctl"]
        if inject:
            argv.extend(("-e",inject))
        argv.append(scratch/"base-none")
        row=raw_run(argv,scratch,env=env)
        r=save(out,label,argv,row)
        data=log.read_text(errors="replace") if log.is_file() else ""
        if log.is_file():
            r["trace"]=identity(log)
        return row,r,data
    base,ref,events=trace("startup-unmodified")
    calls=[line for line in events.splitlines() if line.startswith("prctl(")]
    ref["passed"]=good(base,positive)
    rows=[ref]
    for tag,name,error in (("dumpability","PR_SET_DUMPABLE","EPERM"),
                           ("no-new-privs","PR_SET_NO_NEW_PRIVS","EPERM"),
                           ("install","PR_SET_SECCOMP","EINVAL")):
        number=[i for i,line in enumerate(calls,1) if line.startswith(f"prctl({name},")]
        if len(number)!=1:
            rows.append(dict(id=tag,passed=False,reason="positive trace does not identify one exact call"))
            continue
        row,rec,data=trace("startup-"+tag,f"inject=prctl:error={error}:when={number[0]}")
        rec["passed"]=(good(row,rc=79) and any(line.startswith(f"prctl({name},")
                       and "INJECTED" in line and error in line for line in data.splitlines()))
        rows.append(rec)
    return dict(passed=all(row["passed"] for row in rows), scope=scope,
                rows=rows, tracer=identity(Path(tool)))


def matrix(out, compiler, arch, files, kernel):
    out.mkdir()
    guest=arch=="arm64" and kernel is not None
    scope="ARM64 Linux guest on x86 QEMU TCG" if guest else "native Linux syscalls on "+platform.machine()
    report=dict(compiler=identity(compiler), runtime_source=identity(ROOT/STARTUP[arch]),scope=scope)
    if compiler in INSTALLED:
        report["installed_backend"]=identity(INSTALLED[compiler])
        report["compiler_image_index"]=identity(INDEX)
    with tempfile.TemporaryDirectory(prefix="sov-m10-"+arch+"-") as td:
        scratch=Path(td)
        report["c_controls"]=build_shim(out,scratch,arch,guest=guest)
        sentinel=scratch/"m10-sentinel"
        sentinel.write_bytes(SENTINEL)
        phases,exports=plan(files,compiler,guest,scratch)
        commands=[cmd for _,cmd,_ in phases]
        env={"PATH":os.defpath,"LC_ALL":"C","LD_LIBRARY_PATH":str(scratch)}
        if guest:
            library={str(p.relative_to(ROOT)):p for p in (ROOT/"library").rglob("*.sov")}
            inputs={
                **library, "compiler":compiler, STARTUP[arch]:ROOT/STARTUP[arch],
                "ld.so":ARM_INTERP, "libc.so.6":ARM_LIBC, "m10-sentinel":sentinel,
                "libm10_probe.so":scratch/"libm10_probe.so","outside-policy":scratch/"outside-policy",
                **{kind+".sov":p for kind,p in files.items()},
            }
            if compiler in INSTALLED:
                inputs.update({str(p.relative_to(ROOT)):p for p in (INDEX,INSTALLED[compiler])})
            rows,blobs=run_guest(kernel=kernel,inputs=inputs,commands=commands,exports=exports,
                                 evidence=out/"guest")
        else:
            rows=[raw_run(cmd, ROOT if name.startswith("compile-") else scratch,env=env)
                  for name,cmd,_ in phases]
            blobs=[(scratch/name).read_bytes() if (scratch/name).is_file() else None for name in exports]
            report["startup_errors"]=native_startup_errors(out,scratch,env,expected("base",(),()),scope)
        report["sentinel_sha256"]=digest(sentinel.read_bytes())
        report["sentinel_unchanged"]=sentinel.read_bytes()==SENTINEL and not (scratch/"m10-absent").exists()
        images=dict(zip(exports,blobs))
        checks=[]
        for (name,argv,spec),row in zip(phases,rows):
            kind=spec["kind"]
            rec=save(out,name,argv,row,**spec)
            if kind=="outside":
                observed=good(row,b"1\n1\n")
                rec.update(legacy=observed,baked=observed)
            elif kind in ("build","reject"):
                image=images[spec["export"]]
                if image is not None:
                    raw=out/(spec["export"]+".elf")
                    raw.write_bytes(image)
                    rec["image"]=identity(raw)
                if kind=="reject":
                    ok=row["status"]=="exit" and row["rc"]==2 and image is None and bool(row["stderr"]) and not row["stdout"]
                else:
                    ok=bool(image_ok(image,arch) and good(row))
                rec.update(legacy=ok,baked=ok)
            else:
                raw_args=spec["args"]
                want_legacy=expected(kind,set(spec["compile_grants"])|set(spec["legacy_grants"]),raw_args)
                want_baked=expected(kind,spec["compile_grants"],raw_args)
                rec.update(legacy=good(row,want_legacy),baked=good(row,want_baked),
                           expected_legacy_stdout=want_legacy.decode(), expected_baked_stdout=want_baked.decode())
            checks.append(rec)
        if len(checks)!=len(phases) or len(images)!=len(exports):
            raise ValueError("incomplete capability probe population")
        report["checks"]=checks
        ready=report["sentinel_unchanged"] and (guest or report["startup_errors"]["passed"])
        report["legacy_checks_passed"]=ready and all(r["legacy"] for r in checks)
        report["baked_argv_policy_passed"]=ready and all(r["baked"] for r in checks)
        return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--x64",type=Path,default=ROOT/"compilers/linux/compiler")
    p.add_argument("--arm64",type=Path,required=True)
    p.add_argument("--kernel",type=Path,help="Linux ARM64 boot image in paired host/guest mode")
    p.add_argument("--native-arm64",action="store_true",help="run the same matrix on an actual AArch64 Linux host")
    p.add_argument("--expect",choices=("legacy","baked"),required=True)
    p.add_argument("--evidence",type=Path,required=True)
    a=p.parse_args()
    machine=platform.machine()
    if platform.system()!="Linux" or (a.native_arm64 and machine not in ("aarch64", "arm64")):
        p.error("native ARM64 mode requires Linux AArch64")
    if not a.native_arm64 and (machine!="x86_64" or a.kernel is None):
        p.error("paired mode requires x86-64 Linux and an ARM64 Linux boot image")
    if a.native_arm64 and a.kernel is not None:
        p.error("native mode does not accept a guest kernel")
    root=a.evidence.resolve()
    root.mkdir(parents=True,exist_ok=False)
    x64=None if a.native_arm64 else a.x64.resolve(strict=True)
    arm=a.arm64.resolve(strict=True)
    kernel=a.kernel.resolve(strict=True) if a.kernel else None
    files=fixture_files(root)
    watched=[HERE,SOURCE,SHIM,arm,ROOT/STARTUP["arm64"],*(ROOT/"library").rglob("*.sov")]
    compilers=[arm]
    if not a.native_arm64:
        watched.extend((x64,kernel,ROOT/STARTUP["x64"]))
        compilers.append(x64)
    for compiler in compilers:
        if compiler in INSTALLED:
            watched.extend((INDEX, INSTALLED[compiler]))
    pins={str(f):digest(f.read_bytes()) for f in watched}
    receipt=dict(expect=a.expect,source_revision=subprocess.check_output(
        ["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(), worktree_diff_sha256=digest(
        subprocess.check_output(["git","diff","--binary","HEAD"],cwd=ROOT)),
        states={},inputs=pins, fixtures={k:identity(f) for k,f in files.items()},
        host=dict(system=platform.system(),architecture=platform.machine(),kernel=platform.release()),
        limits=["Paired x64/ARM64 mode runs the ARM lane in a Linux guest.",
                "The local file and unbound socket operations do not qualify any other capabilities.",
                "The selected legacy oracle can attest to the observation; it cannot accept the proposed argv boundary.",
                "A passing baked oracle would not alone qualify all advertised targets."],passed=False)
    try:
        if not a.native_arm64:
            receipt["states"]["x64"]=matrix(root/"x64",x64,"x64",files,kernel)
        receipt["states"]["arm64"]=matrix(root/"arm64",arm,"arm64",files,kernel)
        receipt["input_drift"]=any(digest(Path(f).read_bytes())!=h for f,h in pins.items())
        key="legacy_checks_passed" if a.expect=="legacy" else "baked_argv_policy_passed"
        receipt["passed"]=not receipt["input_drift"] and all(row[key] for row in receipt["states"].values())
    except (OSError,ValueError,AssertionError,subprocess.SubprocessError) as e:
        receipt["error"]=repr(e)
    finally:
        (root/"result.json").write_text(json.dumps(receipt,indent=2,sort_keys=True)+"\n")
    stats={arch:{model:sum(r[model] for r in d["checks"]) for model in ("legacy","baked")}
           for arch,d in receipt["states"].items()}
    print(json.dumps(dict(passed=receipt["passed"], checks=stats, error=receipt.get("error"))))
    return 0 if receipt["passed"] else 1


if __name__=="__main__":
    raise SystemExit(main())
