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
            target=d/name
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(osroot/name,target)
        patched=run(["patch","--batch","--fuzz=0","-p1","-i",FIXTURES/"local-kernel.patch"],cwd=d)
        assert patched["rc"]==0,patched
        # The compiler opens `library/<name>.sov` under its working
        # directory, and the local kernel imports khandle, kdriver, kirq,
        # kdisplay, ksurface, kusb, kblock, kio, kdefer, kdma, kacpi,
        # kiommu, kpci, sovsys_kernel_abi, kfont8 and sovservice_contracts.
        # Use the current project library tree for all sixteen kernel imports.
        # The archived compiler and its adjacent legacy runtime are separate,
        # pinned compatibility inputs, staged on ext4 with the kernel sources.
        # They do not restore the retired runtime at this repository's root.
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
        archived=d/"toolchain/compiler"
        compiled=run([archived,d/"kernel/integrated_kernel.sov","--kernel","-o",kernel],cwd=d)
        if compiled["rc"]!=0:
            return dict(id="native-sxe-application",passed=False,
                reason="pinned archived kernel build failed",
                archived_compiler_sha256=h(archived),compile=compiled,
                os_inputs=measured,scope=inventory["scope"],
                native_hardware_verified=False)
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
    ap=argparse.ArgumentParser();ap.add_argument("--os-root",type=Path,default=os.environ.get("SOVRENOS_ROOT"));ap.add_argument("--case",choices=("smoke","protected","extended-abi"),default="smoke");ap.add_argument("--output",type=Path);a=ap.parse_args()
    constrain();before=pins()
    try:
        if a.os_root:
            row=check(a.os_root,a.case)
        else:
            # CI and local verification consume the same bounded, individually
            # pinned compatibility inputs. Every kernel/application build is
            # fresh in an ext4 temporary directory.
            from ci_inputs import unpack_sovrenos
            inventory=json.loads((FIXTURES/"inputs.json").read_bytes())
            bundle=FIXTURES/inventory["bundle"]["path"]
            assert h(bundle)==inventory["bundle"]["sha256"],"SovrenOS fixture archive drift"
            with tempfile.TemporaryDirectory(prefix="sovrenos-inputs-") as td:
                osroot=Path(td)/"inputs"
                unpack_sovrenos(bundle,osroot)
                row=check(osroot,a.case)
            row["input_bundle_sha256"]=h(bundle)
    except Exception as e:row=dict(id="native-sxe-application",passed=False,error=repr(e))
    return report("sovrenos-local",[row],a.output,before)
if __name__=="__main__":raise SystemExit(main())
