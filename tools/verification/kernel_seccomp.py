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
import struct
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
MODES = (("none", []), ("fs", ["--allow-fs"]), ("net", ["--allow-net"]),
         ("both", ["--allow-fs", "--allow-net"]))
NAMES = tuple(name+suffix for suffix in ('','-raw') for name,_ in MODES)

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def output_sha(text):
    return hashlib.sha256(text.encode()).hexdigest()

def build(d, arch, runner):
    from security_common import floor, file_at
    from security_image_probe import observer
    default = ROOT / ("compilers/linux/compiler" if arch == "x64" else "compilers/linux/arm64/compiler.arm64")
    cc = Path(os.environ.get('SOVREN_SECURITY_X64_COMPILER' if arch == 'x64' else 'SOVREN_SECURITY_ARM64_COMPILER', str(default))).resolve()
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
    wrapper_source_sha=sha(src)
    for name, flags in MODES:
        subprocess.run([*runner, cc, src, "-o", d/name, "--unsafe", *flags],check=True,cwd=ROOT,timeout=90)
    # Replace exactly one named task with an ABI-correct raw syscall shim.
    # The unchanged production image must equal the observer image first;
    # startup, BPF construction and installation are never patched.
    compile_raw=observer(d,arch,['raw_probe','main'])
    src.write_text(f'''raw_probe number a b c d e f:
    unsafe:
        result: syscall(number,a,b,c,d,e,f)
        return result
main:
    unsafe:
        print raw_probe({prctl},39,0,0,0,0,0)
        print raw_probe({prctl},21,0,0,0,0,0)
        print raw_probe({sock},2,1,0,0,0,0)
        print raw_probe({openat},0 - 100,"/dev/null",0,0,0,0)
        print raw_probe(9999,0,0,0,0,0,0)
        print raw_probe({prctl},38,0,0,0,0,0)
        return 0
''')
    raw_source_sha=sha(src)
    if arch=='x64':
        shim=bytes.fromhex('f30f1efa4889f84889f74889d64889ca4d89c24d89c84c8b4c24080f05c3')
    else:
        # The ARM64 backend's direct-call ABI places every explicit task
        # parameter in a 16-byte stack slot. The injected leaf must load the
        # syscall number and arguments from those slots before svc; x0/x1 are
        # reserved by the backend and are not the first two task arguments.
        shim=struct.pack('<10I',0xd503245f,0xf94003e8,0xf9400be0,0xf94013e1,
                         0xf9401be2,0xf94023e3,0xf9402be4,0xf94033e5,
                         0xd4000001,0xd65f03c0)
    mutations={}
    for name,flags in MODES:
        out=d/(name+'-raw');symbols=compile_raw(src,out,['--unsafe',*flags])
        original=out.read_bytes();info=floor(out);start=symbols['raw_probe']
        assert start>0 and symbols['main']>start+len(shim), 'raw shim exceeds named task'
        at=file_at(info,info['entry'])+start
        if arch=='arm64':
            # Fail closed if the compiler's task-entry/stack-slot ABI changes.
            # At entry, SP points to seven 16-byte argument slots. The saved
            # function prefix confirms the task begins with BTI and a frame.
            words=struct.unpack_from('<3I',original,at)
            assert words==(0xd503245f,0xa9bf7bfd,0x910003fd), ('unexpected ARM64 task prologue',words)
            body=original[at:at+128]
            loads=struct.pack('<7I',0xf9400ba0,0xf94013a0,0xf9401ba0,0xf94023a0,
                              0xf9402ba0,0xf94033a0,0xf9403ba0)
            assert all(body.find(loads[i:i+4])>=0 for i in range(0,len(loads),4)), 'task arguments no longer use expected stack slots'
        data=bytearray(original);data[at:at+len(shim)]=shim
        out.write_bytes(data);out.chmod(0o700)
        mutations[name]=dict(original_sha256=hashlib.sha256(original).hexdigest(),
            raw_image_sha256=sha(out),task_offset=start,file_offset=at,shim_hex=shim.hex(),
            task_entry_abi='SysV x64 register args' if arch=='x64' else 'seven 16-byte stack argument slots at task entry',
            observer_matches_production=True)
    return cc,mutations,dict(wrapper_source_sha256=wrapper_source_sha,raw_source_sha256=raw_source_sha,
                             wrapper_images={n:sha(d/n) for n,_ in MODES})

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
    for name in ("init", *NAMES):
        entries.append((name,stat.S_IFREG|0o755,(d/name).read_bytes(),0,0))
    rd=d/"initrd";rd.write_bytes(newc(entries))
    boot=kernel
    if kernel.read_bytes()[:2]==b"\x1f\x8b":
        boot=d/"Image";boot.write_bytes(gzip.decompress(kernel.read_bytes()))
    run=subprocess.run([qemu,"-machine","virt","-cpu","cortex-a57","-accel","tcg","-m","512","-smp","1",
        "-nographic","-no-reboot","-nic","none","-kernel",boot,"-initrd",rd,"-append",
        "console=ttyAMA0 rdinit=/init panic=-1 quiet"],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,timeout=90)
    serial=run.stdout.decode(errors="replace").replace("\r","")
    lines=serial.splitlines()
    if run.returncode or lines.count("SOVREN-GUEST-DONE")!=1:
        raise RuntimeError("ARM64 Linux guest failed: "+serial[-1500:])
    observed={}
    for name in NAMES:
        i=lines.index("SOVREN-CASE "+name)
        count=6 if name.endswith('-raw') else 4
        if lines[i+count+1]!="SOVREN-STATUS 0": raise RuntimeError(serial[-1800:])
        values=lines[i+1:i+count+1]
        if name.endswith('-raw'):
            values=[*values[:2],str(int(int(values[2])>=0)),str(int(int(values[3])>=0)),*values[4:]]
        observed[name]="\n".join(values)+"\n"
    qemu_path=Path(shutil.which(qemu))
    details=dict(qemu_path=str(qemu_path),qemu_sha256=sha(qemu_path),
        qemu_version=subprocess.run([qemu,'--version'],capture_output=True,text=True,check=True).stdout.splitlines()[0],
        kernel_name=kernel.name,kernel_sha256=sha(kernel),boot_kernel_sha256=sha(boot),
        init_source_sha256=sha(ROOT/'tools/verification/seccomp_guest_init.c'),init_image_sha256=sha(init),
        initrd_sha256=sha(rd),machine='virt',cpu='cortex-a57',accelerator='tcg',memory_mib=512,
        command_line='console=ttyAMA0 rdinit=/init panic=-1 quiet')
    return observed,serial,details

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
        d=Path(td);cc,mutations,program=build(d,arch,runner)
        if a.mode=="vm": observed,console,execution=guest(d,a.kernel,a.qemu)
        else:
            observed={name:subprocess.run([d/name],capture_output=True,text=True,check=True,timeout=10).stdout for name in NAMES}
            for name in NAMES:
                if name.endswith('-raw'):
                    values=observed[name].splitlines()
                    observed[name]='\n'.join([*values[:2],str(int(int(values[2])>=0)),str(int(int(values[3])>=0)),*values[4:]])+'\n'
            console=None
            execution=dict(system=platform.system(),machine=platform.machine(),release=platform.release(),
                kernel_name=None,kernel_sha256=None)
        expected={name:f"1\n2\n{int('--allow-net' in flags)}\n{int('--allow-fs' in flags)}\n" for name,flags in MODES}
        expected.update({name+'-raw':value+'-1\n-22\n' for name,value in list(expected.items())})
        compiler_rel=os.path.relpath(cc,ROOT)
        core_rel='tools/fast/native_core.sov' if arch=='x64' else 'tools/fast/native_core_arm64.sov'
        input_paths=[compiler_rel,core_rel,'tools/verification/kernel_seccomp.py',
                     'tools/verification/security_common.py','tools/verification/security_image_probe.py',
                     'tools/verification/seccomp_guest_init.c']
        sources={p:sha(ROOT/p) for p in input_paths if (ROOT/p).is_file()}
        expected_hashes={name:output_sha(value) for name,value in expected.items()}
        observed_hashes={name:output_sha(value) for name,value in observed.items()}
        result=dict(mode=a.mode,architecture=arch,compiler_path=compiler_rel,compiler_sha256=sha(cc),
            core_path=core_rel,core_sha256=sources.get(core_rel),sources=sources,program_sources=program,
            images={n:sha(d/n) for n in NAMES},raw_syscall_controls=mutations,execution=execution,
            expected_output_sha256=expected_hashes,observed_output_sha256=observed_hashes,
            observed=observed,expected=expected,kernel_sha256=sha(a.kernel) if a.mode=="vm" else None,
            host_kernel=platform.release(),serial=console,passed=observed==expected)
        a.output.parent.mkdir(parents=True,exist_ok=True)
        a.output.write_text(json.dumps(result,indent=2)+"\n")
        print(f"{arch} {a.mode}: {sum(observed[n]==v for n,v in expected.items())}/8")
        return 0 if result["passed"] else 1

if __name__=="__main__":
    raise SystemExit(main())
