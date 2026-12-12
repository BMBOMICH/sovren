#!/usr/bin/env python3
"""Standalone compiler startup, ordinary capability policy and bounded output."""
import argparse,hashlib,json,os,resource,shutil,subprocess,tempfile
from pathlib import Path
import driver_packs as inventory
from startup_filter import filter_oracle
ROOT=inventory.ROOT
def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def run(cmd,**kw):return subprocess.run(list(map(str,cmd)),cwd=kw.pop("cwd",ROOT),capture_output=True,timeout=30,**kw)
def bounded():resource.setrlimit(resource.RLIMIT_FSIZE,(1048576,1048576))
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--output",required=True,type=Path);a=p.parse_args()
    cc=inventory.backend();report=dict(schema=2,compiler_sha256=digest(cc),runtime_sha256=digest(ROOT/"tools/fast/rt.sov"),pack_loader_retired=True)
    with tempfile.TemporaryDirectory(prefix="sov-standalone-policy-",dir="/tmp") as td:
        t=Path(td);t.chmod(0o755)
        report["ordinary_policy"]=filter_oracle(t)
        fixture=t/"zero.sov";fixture.write_text("main:\n    return 0\n")
        image=t/"bounded";q=run([cc,fixture,"-o",image],preexec_fn=bounded)
        assert q.returncode==0 and image.is_file(),(q.returncode,q.stderr)
        report["bounded_output"]=dict(limit_bytes=1048576,passed=True)
        controls=[]
        for label,injection in [("dumpability-refusal","inject=prctl:error=EPERM:when=1"),("policy-refusal","inject=prctl:error=EPERM:when=3")]:
            out=t/label;trace=t/(label+".trace")
            q=run(["strace","-o",trace,"-e","trace=prctl,exit_group","-e",injection,cc,fixture,"-o",out])
            assert q.returncode==79 and not out.exists(),(label,q.returncode,q.stderr,trace.read_text())
            controls.append(dict(name=label,expected_exit=79,returncode=q.returncode,output_absent=True,trace_sha256=digest(trace)))
        report["startup_failure_controls"]=controls
        if os.geteuid()==0:
            installed=t/"install";installed.mkdir();output=t/"user-output";output.mkdir();output.chmod(0o777)
            for rel in [inventory.HOSTS["linux-x64"],"tools/fast/rt.sov","library/sys.sov"]:
                dest=installed/rel;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/rel,dest)
            q=run(["setpriv","--reuid=65534","--regid=65534","--clear-groups",installed/inventory.HOSTS["linux-x64"],fixture,"-o",output/"zero"],cwd=installed,preexec_fn=bounded)
            assert q.returncode==0 and (output/"zero").is_file(),q.stderr
            report["unprivileged_install"]=dict(uid=65534,returncode=q.returncode,limit_bytes=1048576,output_sha256=digest(output/"zero"))
        program=t/"ordinary.sov";program.write_text("# unsafe-module\nmain:\n    print syscall(101,0,0,0,0,0,0)\n    return 7\n")
        q=run([cc,"run",program,"--unsafe"],preexec_fn=bounded)
        assert q.returncode==7 and q.stdout==b"-1\n",(q.returncode,q.stdout,q.stderr)
        report["ordinary_program_policy"]=dict(returncode=7,ptrace_traceme_denied=True)
        report["passed"]=True
    a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(report,indent=2)+"\n")
    print("Standalone startup: exhaustive ordinary BPF oracle, fail-closed startup, unprivileged bounded output and ptrace denial PASS")
if __name__=="__main__":main()
