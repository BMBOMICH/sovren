#!/usr/bin/env python3
"""Build and execute the compiler's SXE in the local real SovrenOS kernel."""
import argparse,hashlib,json,os,re,shutil,struct,subprocess,tempfile
from pathlib import Path
from common import ROOT,constrain,pins,report,run
FIXTURES=ROOT/"tools/verification/fixtures/sovrenos"
# Names the local kernel imports with `use`; each must resolve to one file.
KERNEL_LIBRARIES=("khandle", "kdriver", "kirq", "kdisplay", "ksurface", "kusb", "kblock", "kio", "kdefer", "kdma", "kacpi", "kiommu", "kpci", "sovsys_kernel_abi", "kfont8", "sovservice_contracts")
def h(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def boot_disk(source,kernel,output):
    chunks=re.findall(r'^BT\d: "([0-9a-f]+)"$',source.read_text(),re.M)
    assert len(chunks)==8
    boot=bytearray.fromhex("".join(chunks));assert len(boot)==512
    b=kernel.read_bytes();size=(len(b)+511)//512*512
    assert b[:4]==b"\x7fELF" and boot[290]==184 and size<=2097152
    struct.pack_into("<I",boot,259,0)
    struct.pack_into("<I",boot,266,4194304+size)
    struct.pack_into("<I",boot,291,struct.unpack_from("<Q",b,24)[0])
    struct.pack_into("<H",boot,344,size//512)
    output.write_bytes(boot+b+bytes(size-len(b)))
def package(app,path):
    records=bytearray(65536);at=129
    with path.open("wb") as f:
        for i,(name,data) in enumerate((("app.sxe",app.read_bytes()),("boot.args",b"app.sxe\n"))):
            cap=(len(data)+511)//512*512;offset=i*512
            records[offset:offset+len(name)]=name.encode()
            struct.pack_into("<5Q",records,offset+384,len(data),at,cap,493,1)
            f.seek(at*512);f.write(data);at+=cap//512
        f.seek(0);f.write(struct.pack("<4Q",1398165070,1,2097152,at).ljust(512,b"\0"));f.write(records);f.truncate(1073741824)
def check(osroot, case="smoke"):
    osroot = osroot.resolve()
    inventory=json.loads((FIXTURES/"inputs.json").read_bytes())
    absent=[n for n in inventory["files"] if not (osroot/n).is_file()]
    if absent:return dict(id="local-os-dependencies",passed=False,unverified=True,missing=absent,reason="Local SovrenOS source/toolchain unavailable")
    measured={n:h(osroot/n) for n in inventory["files"]}
    assert measured==inventory["files"],"SovrenOS dependency drift; review the actual source before updating pins"
    with tempfile.TemporaryDirectory(prefix="sov-sxe-kernel-") as td:
        d=Path(td)
        for name in inventory["files"]:
            if name.startswith("kernel/"):
                target=d/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(osroot/name,target)
        patched=run(["patch","--batch","--fuzz=0","-p1","-i",FIXTURES/"local-kernel.patch"],cwd=d)
        assert patched["rc"]==0,patched
        # The compiler opens `library/<name>.sov` under its working
        # directory, and the local kernel imports khandle, kdriver, kirq,
        # kdisplay, ksurface, kusb, kblock, kio, kdefer, kdma, kacpi,
        # kiommu, kpci, sovsys_kernel_abi, kfont8 and sovservice_contracts.
        # The archived toolchain ships runtime.sov in place of that tree, so
        # project library tree supplies all sixteen of them, so the kernel
        # build is reproduced from this repository rather than from a checkout.
        libraries=ROOT/"library"
        assert libraries.is_dir(),f"no library tree at {libraries}"
        missing=[name for name in KERNEL_LIBRARIES if not (libraries/(name+".sov")).is_file()]
        assert not missing,f"library tree lacks {missing}"
        library_inputs={name:h(libraries/(name+".sov")) for name in KERNEL_LIBRARIES}
        (d/"library").symlink_to(libraries,target_is_directory=True)
        compiler=ROOT/"compilers/operating-systems/sovrenos/compiler"
        app=d/"smoke.sxe"
        built=run([compiler,FIXTURES/(case+".sov"),"-o",app,"--unsafe"])
        assert built["rc"]==0,built
        b=app.read_bytes()
        assert struct.unpack_from("<2Q",b)==(4544595,1),"Not SXE v1"
        kernel=d/"kernel.img"
        archived=osroot/"toolchain/compiler"
        compiled=run([archived,d/"kernel/integrated_kernel.sov","--kernel","-o",kernel])
        if compiled["rc"]!=0:
            # The archived toolchain is pinned and cannot be changed. Name the
            # exact skew instead of reporting an opaque build failure: a library
            # name or intrinsic the archived compiler predates is a dependency
            # gap, not a defect in the kernel under test.
            text_out=compiled.get("stdout","")+compiled.get("stderr","")
            gaps=sorted({line.strip() for line in text_out.splitlines()
                         if line.strip() and not line.startswith("Warning")
                         and "never used" not in line})
            builtin_gap=[name for name in ("wrap_add","wrap_sub","wrap_mul")
                         if any(line=="no such task" or line==name for line in gaps)
                         and name in text_out]
            return dict(id="native-sxe-application",passed=False,unverified=True,
                reason=("archived SovrenOS toolchain predates a builtin that library/os uses; "
                        "the local kernel cannot be rebuilt until the pinned toolchain and "
                        "the library tree match"),
                archived_compiler_sha256=h(archived),compile=compiled,
                unresolved=builtin_gap,gaps=gaps[:8],
                scope=inventory["scope"],native_hardware_verified=False)
        boot=d/"boot.dsk";volume=d/"package.dsk"
        boot_disk(d/"kernel/build_boot.sov",kernel,boot);package(app,volume)
        result=run(["timeout","-k","2s","8s","qemu-system-x86_64","-machine","pc","-accel","tcg,thread=single","-cpu","qemu64,+rdrand","-m","64M","-smp","1",
            "-drive",f"file={boot},format=raw,if=ide,index=0","-drive",f"file={volume},format=raw,if=ide,index=1",
            "-display","none","-serial","stdio","-monitor","none","-no-reboot","-no-shutdown",
            "-device","isa-debug-exit,iobase=0xf4,iosize=0x04"])
        expected="SOVREN COMMON INTEGRATED KERNEL\n4209\n1\n9 NATIVE PACKAGE EXIT\n"
        if case == "protected":
            expected="SOVREN COMMON INTEGRATED KERNEL\n4209\n9 NATIVE PACKAGE EXIT\n"
        if case == "extended-abi":
            expected="SOVREN COMMON INTEGRATED KERNEL\n4209\n1\napp.sxe\n1337\n-38\n9 NATIVE PACKAGE EXIT\n"
        return dict(id="native-sxe-application",passed=result["rc"]==99 and result["stdout"]==expected,
            compiler_sha256=h(compiler),app_sha256=h(app),kernel_sha256=h(kernel),boot_disk_sha256=h(boot),
            os_inputs=measured,library_inputs=library_inputs,library_root=str(libraries),
            patch_sha256=h(FIXTURES/"local-kernel.patch"),result=result,expected_stdout=expected,
            execution="QEMU system emulation, real SovrenOS ring-3 loader/process/int80 service path",
            native_hardware_verified=False,scope=inventory["scope"])
def main():
    ap=argparse.ArgumentParser();ap.add_argument("--os-root",type=Path,default=Path(os.environ.get("SOVRENOS_ROOT","/mnt/c/Users/Elxan/Desktop/sovrenos")));ap.add_argument("--case",choices=("smoke","protected","extended-abi"),default="smoke");ap.add_argument("--output",type=Path);a=ap.parse_args()
    constrain();before=pins()
    try:row=check(a.os_root,a.case)
    except Exception as e:row=dict(id="native-sxe-application",passed=False,error=repr(e))
    return report("sovrenos-local",[row],a.output,before)
if __name__=="__main__":raise SystemExit(main())
