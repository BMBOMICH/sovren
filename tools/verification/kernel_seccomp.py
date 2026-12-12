#!/usr/bin/env python3
"""Exercise the four capability combinations inside a real Linux kernel."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import stat
import resource
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
MODES = (("none", []), ("fs", ["--allow-fs"]), ("net", ["--allow-net"]),
         ("both", ["--allow-fs", "--allow-net"]))

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def build(d, arch, runner, kernel=None):
    cc = ROOT / ("compilers/linux/compiler" if arch == "x64" else "compilers/linux/arm64/compiler.arm64")
    prctl, sock, openat = (157, 41, 257) if arch == "x64" else (167, 198, 56)
    src = d / "caps.sov"
    src.write_text(f'''main:
    unsafe:
        p: syscall({prctl}, 39, 0, 0, 0, 0, 0)
        m: syscall({prctl}, 21, 0, 0, 0, 0, 0)
        s: syscall({sock}, 2, 1, 0, 0, 0, 0)
        f: syscall({openat}, 0 - 100, "/dev/null", 0, 0, 0, 0)
        print p
        print m
        print s >= 0
        print f >= 0
        return 0
''')
    proof = dict(scope="native compiler processes", rows=[])
    if runner:
        # The secured compiler installs kernel policy before main. Compile in
        # the real guest; qemu-user cannot implement that startup contract.
        from arm64_cases import run_cases
        cases = [dict(name=name, source=src.read_text(),
                      flags=["--unsafe", *flags], execute=False) for name, flags in MODES]
        records = run_cases(compiler=cc, cases=cases, kernel=kernel,
                            evidence=d/"compiler-guest", child_timeout=30)
        proof["scope"] = "full-system ARM64 Linux guest; uid 65534"
        proof["transport"] = json.loads((d/"compiler-guest/guest/runner.json").read_text())
        for (name, _), record in zip(MODES, records):
            build_status = record["build"]
            if build_status["rc"] != 0 or record["image"] is None:
                raise RuntimeError(f"{name}: guest compiler failed: {build_status!r}")
            (d/name).write_bytes(record["image"])
            (d/name).chmod(0o700)
            proof["rows"].append(dict(name=name, returncode=build_status["rc"],
                                     source_sha256=record["source_sha256"],
                                     image_sha256=sha(d/name)))
    else:
        for name, flags in MODES:
            command = [cc, src, "-o", d/name, "--unsafe", *flags]
            process = subprocess.run(command,check=True,cwd=ROOT,timeout=90,capture_output=True)
            proof["rows"].append(dict(name=name, argv=list(map(str, command)),
                                     returncode=process.returncode, image_sha256=sha(d/name)))
    return cc, proof

def newc(entries):
    out = bytearray()
    for ino, (name, mode, data, major, minor) in enumerate([*entries, ("TRAILER!!!",0,b"",0,0)],1):
        path = name.encode()+b"\0"
        fields = (ino,mode,0,0,1,0,len(data),0,0,major,minor,len(path),0)
        out.extend(b"070701"+b"".join(f"{n:08x}".encode() for n in fields)+path)
        out.extend(b"\0"*(-len(out)%4));out.extend(data);out.extend(b"\0"*(-len(out)%4))
    return gzip.compress(bytes(out),mtime=0)

def guest(d, kernel, qemu):
    init = d/"init"
    subprocess.run(["aarch64-linux-gnu-gcc","-Os","-static","-s",ROOT/"tools/verification/seccomp_guest_init.c","-o",init],check=True,timeout=60)
    entries=[("dev",stat.S_IFDIR|0o755,b"",0,0),("dev/console",stat.S_IFCHR|0o600,b"",5,1),
             ("dev/null",stat.S_IFCHR|0o666,b"",1,3)]
    for name in ("init", *(n for n,_ in MODES)):
        entries.append((name,stat.S_IFREG|0o755,(d/name).read_bytes(),0,0))
    rd=d/"initrd";rd.write_bytes(newc(entries))
    # QEMU TCG reserves its translation cache and guest mappings in the same
    # address space as the harness.  Keep a finite 2 GiB ceiling so the guest
    # can start under the 1 GiB RSS contract without turning the probe into an
    # unbounded process.
    soft, hard = resource.getrlimit(resource.RLIMIT_AS)
    ceiling = 2 * 1024 ** 3 if hard < 0 else min(2 * 1024 ** 3, hard)
    resource.setrlimit(resource.RLIMIT_AS, (ceiling, hard))
    boot=kernel
    if kernel.read_bytes()[:2]==b"\x1f\x8b":
        boot=d/"Image";boot.write_bytes(gzip.decompress(kernel.read_bytes()))
    run=subprocess.run([qemu,"-machine","virt","-cpu","cortex-a57","-accel","tcg","-m","256","-smp","1",
        "-nographic","-no-reboot","-nic","none","-kernel",boot,"-initrd",rd,"-append",
        "console=ttyAMA0 rdinit=/init panic=-1 quiet"],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,timeout=90)
    serial=run.stdout.decode(errors="replace").replace("\r","")
    lines=serial.splitlines()
    if run.returncode or lines.count("SOVREN-GUEST-DONE")!=1:
        raise RuntimeError("ARM64 Linux guest failed: "+serial[-1500:])
    observed={}
    for name,_ in MODES:
        i=lines.index("SOVREN-CASE "+name)
        if lines[i+5]!="SOVREN-STATUS 0": raise RuntimeError(serial[-1800:])
        observed[name]="\n".join(lines[i+1:i+5])+"\n"
    return observed,serial

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--mode",choices=["native","vm"],required=True)
    ap.add_argument("--kernel",type=Path,default=os.environ.get("SOVREN_ARM64_KERNEL"))
    ap.add_argument("--qemu",default=os.environ.get("QEMU_SYSTEM_AARCH64","qemu-system-aarch64"))
    ap.add_argument("--output",type=Path,required=True)
    a=ap.parse_args()
    if a.mode=="native":
        if platform.system()!="Linux" or platform.machine() not in ("aarch64","arm64","x86_64","amd64"):
            ap.error("native mode requires x86-64 or ARM64 Linux")
        arch="arm64" if platform.machine() in ("aarch64","arm64") else "x64"
        runner=[]
    else:
        if not a.kernel or not a.kernel.is_file() or not shutil.which(a.qemu):
            ap.error("full-system ARM64 QEMU and SOVREN_ARM64_KERNEL are required")
        arch="arm64";runner=[] if platform.machine() in ("aarch64","arm64") else ["qemu-aarch64"]
    with tempfile.TemporaryDirectory(prefix="kernel-seccomp-") as td:
        d=Path(td);cc,build_proof=build(d,arch,runner,a.kernel)
        if a.mode=="vm": observed,console=guest(d,a.kernel,a.qemu)
        else:
            observed={name:subprocess.run([d/name],capture_output=True,text=True,check=True,timeout=10).stdout for name,_ in MODES}
            console=None
        expected={name:f"1\n2\n{int('--allow-net' in flags)}\n{int('--allow-fs' in flags)}\n" for name,flags in MODES}
        result=dict(mode=a.mode,architecture=arch,compiler_sha256=sha(cc),build=build_proof,images={n:sha(d/n) for n,_ in MODES},
            observed=observed,expected=expected,kernel_sha256=sha(a.kernel) if a.mode=="vm" else None,
            host_kernel=platform.release(),serial=console,passed=observed==expected)
        a.output.parent.mkdir(parents=True,exist_ok=True)
        artifacts=a.output.parent/(a.output.stem+"-artifacts")
        if not str(artifacts.resolve()).startswith(("/tmp/","/var/tmp/")):
            raise ValueError("seccomp raw artifacts require native Linux /tmp or /var/tmp storage")
        shutil.copytree(d,artifacts)
        result["retained_artifacts"]=str(artifacts.resolve())
        result["artifact_files"]={str(path.relative_to(artifacts)):dict(bytes=path.stat().st_size,sha256=sha(path))
                                  for path in sorted(artifacts.rglob("*")) if path.is_file()}
        a.output.write_text(json.dumps(result,indent=2)+"\n")
        print(f"{arch} {a.mode}: {sum(observed[n]==v for n,v in expected.items())}/4")
        return 0 if result["passed"] else 1

if __name__=="__main__":
    raise SystemExit(main())
