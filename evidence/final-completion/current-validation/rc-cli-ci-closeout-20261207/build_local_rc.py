from pathlib import Path
import datetime, hashlib, json, os, platform, shutil, stat, subprocess, sys, tempfile, zipfile
root=Path("/tmp/sovren-rc-commit-a34e05e")
work=Path("/root/sovren-fast/work/completion-20261207/closeout")
out=work/"local-rc-a34e05e";out.mkdir(exist_ok=True)
build=out/"build";build.mkdir(exist_ok=True)
os.chdir(root)
head=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()
assert head=="a34e05e082c4666aee24b8af23fe05efa9fbfd43"
assert not subprocess.check_output(["git","status","--porcelain"])
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
report=dict(schema=1,commit=head,dirty=False,started_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),release_ready=False,published=False,builds=[],artifacts=[],commands=[],host=platform.platform(),affinity=sorted(os.sched_getaffinity(0)))
def save(): (out/"rc-build-report.json").write_text(json.dumps(report,indent=2)+"\n")
def run(argv):
 r=subprocess.run(list(map(str,argv)),cwd=root,capture_output=True,timeout=180)
 report["commands"].append(dict(argv=list(map(str,argv)),rc=r.returncode,stdout=r.stdout.decode(errors="replace"),stderr=r.stderr.decode(errors="replace")));save()
 if r.returncode:raise RuntimeError((argv,r.returncode,r.stdout[-1500:],r.stderr[-1500:]))
 return r
sys.path.insert(0,str(root/"tools/fast"))
import driver_packs as dp,build_macho,build_wasm_direct
# Build every supported packaged core through its maintained generator.
cores=dp.build(output=build/"cores")
for host,desc in cores.items():
 installed=root/dp.HOSTS[host];assert desc["sha256"]==sha(installed),(host,desc,sha(installed))
 report["builds"].append(dict(profile=host,kind="core",sha256=desc["sha256"],bytes=desc["bytes"],matches_promoted=True));save();print("CORE",host,"exact",flush=True)
for host,source,runner in [("linux-x64","tools/fast/native_core.sov",[]),("linux-arm64","tools/fast/native_core_arm64.sov",["qemu-aarch64"]),("win-x64","compilers/windows/compiler.sov",[])]:
 engine=dp.backend(host);image=build/(host+"-backend")
 compiler=root/"compilers/windows/compiler" if host=="win-x64" else engine
 run([*runner,compiler,root/source,"-o",image,"--unsafe","--allow-fs"])
 assert sha(image)==sha(engine),(host,sha(image),sha(engine))
 report["builds"].append(dict(profile=host,kind="backend",source=source,source_sha256=sha(root/source),sha256=sha(image),bytes=image.stat().st_size,matches_promoted=True));save();print("BACKEND",host,"exact",flush=True)
for target in ("macos","macos-arm64"):
 cross=build/(target+"-cross");native_source=build/(target+"-native.sov");native=build/(target+"-native")
 details=build_macho.build(target,cross,native_source_output=native_source)
 assert sha(cross)==sha(root/"compilers/apple"/target/"compiler")
 run([cross,native_source,"-o",native,"--unsafe","--allow-fs"])
 assert sha(native)==sha(root/"compilers/apple"/target/"compiler.macos"),(target,sha(native),sha(root/"compilers/apple"/target/"compiler.macos"))
 report["builds"].append(dict(profile=target,kind="native-backend",source_sha256=sha(native_source),sha256=sha(native),bytes=native.stat().st_size,matches_promoted=True,native_execution=False,signing="existing ad-hoc Mach-O code signature; no release identity"));save();print("APPLE",target,"exact",flush=True)
def verify_zip(path,expected=None):
 with zipfile.ZipFile(path) as z:
  assert z.testzip() is None
  members={i.filename:hashlib.sha256(z.read(i)).hexdigest() for i in z.infolist() if not i.is_dir()}
 if expected is not None:assert members==expected
 return members
def asset(path,kind,profiles,**extra):
 members=verify_zip(path)
 report["artifacts"].append(dict(file=path.name,bytes=path.stat().st_size,sha256=sha(path),kind=kind,profiles=profiles,member_count=len(members),members=members,**extra));save();print("ARCHIVE",path.name,path.stat().st_size,flush=True)
for profile in ("linux-x64","linux-arm64","windows-x64"):
 archive=out/("sovren-rc-"+profile+".zip");duplicate=build/(profile+"-repro.zip")
 for dest in (archive,duplicate):run([sys.executable,"-B","tools/release/archive.py","--profile",profile,"--output",dest])
 assert archive.read_bytes()==duplicate.read_bytes()
 asset(archive,"installer",[profile],same_host_deterministic=True)
# Raw native Apple bundles keep their actual target runtime and full library.
library={str(p.relative_to(root)):p.read_bytes() for p in (root/"library").rglob("*.sov")}
library.update({"library/stdlib.lock":(root/"library/stdlib.lock").read_bytes(),"library/registry.json":(root/"library/registry.json").read_bytes(),"LICENSE":(root/"LICENSE").read_bytes()})
def raw_archive(path,files):
 expected={}
 with zipfile.ZipFile(path,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
  for name,data in sorted(files.items()):
   info=zipfile.ZipInfo("sovren/"+name,(1980,1,1,0,0,0));info.create_system=3;info.compress_type=zipfile.ZIP_DEFLATED
   executable=name.endswith(("compiler.macos",".pack")) or name=="compilers/linux/compiler"
   info.external_attr=(stat.S_IFREG | (0o755 if executable else 0o644))<<16
   z.writestr(info,data);expected[info.filename]=hashlib.sha256(data).hexdigest()
 verify_zip(path,expected)
for target,profile in (("macos","macos-x64"),("macos-arm64","macos-arm64")):
 files=dict(library)
 for name in ("compiler.macos","rt.sov"):
  rel="compilers/apple/"+target+"/"+name;files[rel]=(root/rel).read_bytes()
 files["RC-SCOPE.txt"]=("Commit "+head+"\nRaw native compiler bundle; no unified CLI/installer support is claimed.\nRun from this directory: ./compilers/apple/"+target+"/compiler.macos input.sov -o output\nNative qualification is recorded separately in CI. Local execution was not available.\n").encode()
 archive=out/("sovren-rc-"+profile+"-compiler.zip");raw_archive(archive,files);asset(archive,"raw-native-compiler",[profile],installer_supported=False)
# Windows ARM64 currently uses the unchanged x64 compiler under OS emulation.
source=out/"sovren-rc-windows-x64.zip";archive=out/"sovren-rc-windows-arm64-x64-emulation.zip";shutil.copyfile(source,archive)
asset(archive,"x64-compatibility-installer",["windows-arm64"],native_arm64_compiler=False,requires="x64 Python and Windows x64 emulation; native ARM64 Python installer profile is unsupported")
files=dict(library)
files["compilers/linux/compiler"]=(root/"compilers/linux/compiler").read_bytes()
files["compilers/drivers/index.json"]=(root/"compilers/drivers/index.json").read_bytes()
files["tools/fast/rt.sov"]=(root/"tools/fast/rt.sov").read_bytes()
fixture=build/"hello.sov";fixture.write_text("main:\n    print 42\n    return 0\n")
wasm=[]
for profile in build_wasm_direct.PROFILES:
 target="webassembly/"+profile
 row=next(r for r in dp.index()["packs"] if r["target"]==target and r["host"]=="linux-x64")
 rel="compilers/drivers/"+row["file"];files[rel]=(root/rel).read_bytes()
 image=build/(profile+(".wat" if profile=="webassembly-text" else ".wasm"))
 run([root/"compilers/linux/compiler","--target",target,fixture,"-o",image])
 files["samples/"+image.name]=image.read_bytes();wasm.append(dict(profile=profile,sha256=sha(image),bytes=image.stat().st_size))
files["samples/hello.sov"]=fixture.read_bytes()
files["RC-SCOPE.txt"]=("Commit "+head+"\nLinux x64 hosted cross compilers for ten registered Wasm profiles.\nThis archive does not contain a native Wasm-hosted compiler or installer.\nExample from this directory: ./compilers/linux/compiler --target webassembly/webassembly-system-interface samples/hello.sov -o hello.wasm\n").encode()
archive=out/"sovren-rc-wasm-linux-x64-cross.zip";raw_archive(archive,files);asset(archive,"linux-x64-hosted-wasm-cross",list(build_wasm_direct.PROFILES),samples=wasm,installer_supported=False)
assert not subprocess.check_output(["git","status","--porcelain"]),"RC build changed tracked source"
report["dirty_after"]=False;report["artifact_builds_passed"]=True;report["finished_utc"]=datetime.datetime.now(datetime.timezone.utc).isoformat();save()
(out/"SHA256SUMS").write_text("".join(r["sha256"]+"  "+r["file"]+"\n" for r in report["artifacts"]))
print("RC PRODUCTION COMPLETE",len(report["builds"]),len(report["artifacts"]),flush=True)
