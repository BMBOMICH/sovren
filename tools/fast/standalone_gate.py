#!/usr/bin/env python3
"""Qualify complete compiler images and direct target execution."""
import argparse,hashlib,json,os,platform,re,resource,shutil,subprocess,sys,tempfile
from pathlib import Path
import driver_packs as inventory
ROOT=inventory.ROOT
def run(args,cwd=ROOT,timeout=120):
    p=subprocess.run(list(map(str,args)),cwd=cwd,capture_output=True,timeout=timeout)
    assert p.returncode==0,(list(map(str,args)),p.returncode,p.stdout[-1000:],p.stderr[-3000:])
    return p
def qualify(output,with_bootstrap=True):
    data=inventory.verify_index();compiler=inventory.backend()
    report=dict(schema=2,format=data["format"],compiler_sha256=inventory.sha(compiler),installed_backend_sidecars=0,startup_pack_hash=False,targets=39)
    output=Path(output);output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="sov-standalone-gate-") as td:
        t=Path(td);fixed=[]
        if with_bootstrap:
            previous=compiler;gens=[]
            for i in range(1,4):
                image=t/("x64-gen"+str(i));run([previous,ROOT/"tools/fast/native_core.sov","-o",image,"--unsafe","--allow-fs"])
                assert image.read_bytes()==compiler.read_bytes(),("x64 fixed point",i)
                gens.append(inventory.sha(image));previous=image
            fixed.append(dict(host="linux-x64",compiler_bytes=compiler.stat().st_size,generation_sha256=gens,raw_equal_shipped=True))
            sys.path.insert(0,str(ROOT/"tools/verification"));from arm64_bootstrap import qualify as arm64
            proof=arm64(Path(os.environ.get("SOVREN_ARM64_KERNEL","/root/sovren-arm64-test-kernel")),output.parent/(output.stem+"-arm64"))
            assert proof["pass_all"],proof
            fixed.append(dict(host="linux-arm64",proof=proof,raw_equal_shipped=True))
        report["fixed_point"]=fixed
        fixture=t/"quoted source ü.sov";fixture.write_text("main:\n    print 42\n    return 0\n")
        targets=[]
        for row in data["images"]:
            if row["host"]!="linux-x64":continue
            d=t/("target-"+str(len(targets)));d.mkdir()
            # A newly created output from the exact target compiler is the dispatch oracle.
            expected=d/"expected";actual=d/"actual"
            direct=ROOT/("compilers/linux/arm64/compiler.hosted" if row["target"]=="linux/arm64" else row["executable"])
            run([direct,fixture,"-o",expected,"--unsafe"])
            run([compiler,"--target",row["target"],fixture,"-o",actual,"--unsafe"])
            assert actual.is_file() and not actual.is_symlink() and actual.read_bytes()==expected.read_bytes(),row["target"]
            targets.append(dict(target=row["target"],executable=str(direct.relative_to(ROOT)),compiler_sha256=inventory.sha(direct),output_sha256=inventory.sha(actual),output_bytes=actual.stat().st_size,scope="Direct dispatch parity; target execution certification is separate"))
        report["target_dispatch"]=targets
        assert len(targets)==39
        trace=t/"trace";image=t/"hello"
        run(["strace","-f","-o",trace,"-e","trace=execve,execveat,memfd_create,openat,mprotect,mmap",compiler,fixture,"-o",image])
        text=trace.read_text()
        assert ".pack" not in text and "execveat(" not in text and "memfd_create(" not in text
        assert text.count("execve(")==1,text
        assert "PROT_WRITE|PROT_EXEC" not in text
        report["direct_startup"]=dict(exec_calls=1,backend_sidecar_reads=0,wx_violations=0,trace_sha256=inventory.sha(trace))
        # Packaging changes do not change the bounded output policy.
        def limit():resource.setrlimit(resource.RLIMIT_FSIZE,(1048576,1048576))
        p=subprocess.run([str(compiler),str(fixture),"-o",str(t/"bounded")],cwd=ROOT,capture_output=True,preexec_fn=limit)
        assert p.returncode==0 and (t/"bounded").is_file(),p.stderr
        report["bounded_file_size"]=dict(limit_bytes=1048576,passed=True)
        arm=inventory.backend("linux-arm64");armout=t/"arm-refusal"
        p=subprocess.run(["qemu-aarch64","-strace",str(arm),str(fixture),"-o",str(armout),"--unsafe","--allow-fs"],cwd=t,capture_output=True,timeout=30)
        assert p.returncode==79 and not armout.exists(),(p.returncode,p.stderr[-2000:])
        report["arm64_qemu_user_policy"]=dict(passed=True,expected_exit=79,scope="Guest seccomp cannot install in qemu-user; production image refuses before compilation")
    report["compiler_images"]={host:dict(path=rel,bytes=(ROOT/rel).stat().st_size,sha256=inventory.sha(ROOT/rel)) for host,rel in inventory.HOSTS.items()}
    report["passed"]=True;output.write_text(json.dumps(report,indent=2)+"\n");return report
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--output",required=True,type=Path);a=p.parse_args();report=qualify(a.output);print(json.dumps({k:report[k] for k in ("passed","targets","installed_backend_sidecars","compiler_images")}))
if __name__=="__main__":main()
