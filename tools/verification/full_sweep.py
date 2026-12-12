#!/usr/bin/env python3
"""Sequential, locked, cold release verification. No quick mode or result reuse."""
from __future__ import annotations
import argparse
import ast
import datetime
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import secrets
import shlex
import subprocess
import sys
import tempfile
import time
from common import ROOT,pins,sha
from runner_boundary import host as runner_host, disposition
from sweep_receipts import NONCE_ENV, complete, read_receipt, receipt_error

PY=sys.executable
def plan():
    checks=[]
    def add(name,cmd,**meta):checks.append(dict(id=name,command=list(map(str,cmd)),**meta))
    # Twice, independently, including both architecture chains each time.
    add("bootstrap-1",["sh","bootstrap.sh"])
    add("bootstrap-2",["sh","bootstrap.sh"])
    add("environment-inventory",[PY,"tools/verification/environment.py"],json_output=True)
    add("verification-coordinator",[PY,"tools/verification/coordinator.py"],json_output=True)
    add("rebuild-promotion-negative-controls",[PY,"tests/gates/rebuild_fleet_safety.py"])
    add("modular-rebuild-negative-controls",[PY,"tests/gates/modular_rebuild_safety.py"])
    add("p5-input-isolation",[PY,"tests/gates/p5_input_isolation.py"],json_output=True)
    add("foreign-entropy-model-controls",[PY,"tests/gates/foreign_entropy_models.py"])
    arm_kernel=os.environ.get('SOVREN_ARM64_KERNEL', str(ROOT/'tools/verification/arm64-kernel/Image'))
    add("arm64-guest-failure-controls",[PY,"tests/gates/arm64_guest_controls.py","--kernel",arm_kernel],json_output=True)
    for lane,compiler,runner,parts in [
        ("x86","compilers/linux/compiler","",16),
        ("arm64","compilers/linux/arm64/compiler.arm64","qemu-aarch64",16)]:
        for part in range(1,parts+1):
            mode=["--arm64-kernel",arm_kernel] if lane=='arm64' else ["--runner",runner]
            add(f"conformance233-{lane}-{part:02}",
                [PY,"tools/verification/conformance.py","--compiler",ROOT/compiler,
                 *mode,"--shard",f"{part}/{parts}"],json_output=True,guest_cases=lane=='arm64')
    library_count=len(list((ROOT/"library").glob("*.sov")))+len(list((ROOT/"library/nonportable").glob("*.sov")))
    for part in range(1,library_count+1):
        add(f"libraries-{part:03}",[PY,"tools/verification/libraries.py","--shard",f"{part}/{library_count}"],json_output=True)
    for lane in ("x86","arm64"):
        for part in range(1,17):
            add(f"library-public-surface-{lane}-{part:02}",
                [PY,"tools/verification/library_surface.py","--lane",lane,"--shard",f"{part}/16"],json_output=True)
        add("public-arena-"+lane,[PY,"tools/verification/arena_api.py","--lane",lane],json_output=True)
        kernel_args=["--arm64-kernel",arm_kernel] if lane=="arm64" else []
        add("public-library-regressions-"+lane,[PY,"tools/verification/library_regressions.py","--lane",lane,*kernel_args],json_output=True)
    # One 82-row corpus, sharded only to stay inside the per-check watchdog.
    # Each shard proves deterministic images/stdout or a matching refusal.
    for part in range(1,9):
        add(f"corpus-82-{part:02}",
            [PY,"tools/verification/corpus82.py","--check","--shard",f"{part}/8"],json_output=True)
    for part in range(1, 17):
        add(f"source-population-{part:02}",
            [PY, "tools/verification/source_population.py", "--shard", f"{part}/16"],
            json_output=True)
    for part in range(1,5):
        add(f"fuzz-{part}",[PY,"tools/verification/fuzz.py","--shard",f"{part}/4"],json_output=True)
    for name in ("hello-compile","self-compile","startup","fib","lcg","tak"):
        add("performance-"+name,[PY,"tools/verification/performance.py","--case",name],json_output=True)
    add("debug-dwarf-v4",[PY,"tools/verification/dwarf.py"],json_output=True)
    add("hardware-counter",[PY,"tools/verification/hardware_counter.py","--arm64-kernel",arm_kernel],json_output=True,case_artifacts=True)
    add("sanitizers",[PY,"tools/verification/sanitizers.py"],json_output=True)
    for case in ("parser","transport","https"):
        add("web-"+case,[PY,"tools/verification/web.py","--case",case],json_output=True)
    add("release-installers",[PY,"tools/verification/installers.py"],json_output=True)
    add("workflow-policy",[PY,"tools/verification/workflow_policy.py"],json_output=True)
    add("release-policy",[PY,"tools/verification/policy.py"],json_output=True)
    # Importing defines the inventory without invoking main() or running tests.
    spec=importlib.util.spec_from_file_location("fast_inventory",ROOT/"tools/fast/fast_verify.py")
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    for cid,desc,cmd,_ in mod.CHECKS:
        if cid in {"selfhost","goose","conformance"}:continue
        if cid in {"p5_values","p5_composites","p5_effects","p5_threads","p5_ffi","p5_generics","p5_async"}:
            for shard in range(1,9):
                add(f"fast-{cid}-{shard}",[*cmd,"--shard",f"{shard}/8"],description=desc,json_output=True,case_artifacts=True)
        elif cid == "compiler_graph":
            for shard in range(1,5):
                add(f"fast-{cid}-{shard}",[*cmd,"--shard",f"{shard}/4"],description=desc)
        elif cid == "path_independent":
            add("fast-"+cid,cmd,description=desc,json_output=True,
                json_argument="--evidence",artifact_parent=True)
        elif cid == "p5_scaling":
            # Preserve every sample and threshold in coordinator-owned evidence.
            # A previous side report may never stand in for the current run.
            current = list(cmd)
            if "--output" in current:
                position = current.index("--output")
                del current[position:position + 2]
            add("fast-"+cid,current,description=desc,json_output=True)
        else:
            add("fast-"+cid,cmd,description=desc)
    # The same P5 contracts must execute on the maintained ARM64 emitter.
    for gate in ("values","composites","generics","effects","threads","async","ffi"):
        for shard in range(1,9):
            command=[PY,"tools/fast/p5_"+gate+".py","--compiler",ROOT/"compilers/linux/arm64/compiler.arm64",
                     "--arm64-kernel",arm_kernel,"--shard",f"{shard}/8"]
            if gate=="ffi":
                command=["env","CC=aarch64-linux-gnu-gcc",*command]
            add(f"p5-arm64-{gate}-{shard}",command,guest_cases=True,json_output=True)
    for name in ("sum","push","strlist","records","tree","interp","graph","words",
                 "particles","sexp","lru","scene","calc","bintrees","respond","blur"):
        add("goose-"+name,[PY,"tools/fast/goose.py","--only",name,"--verify-only"],json_output=True)
    for name in ("sum","push","strlist","records","tree","interp","graph","words",
                 "particles","sexp","lru","scene","calc","bintrees","respond","blur"):
        add("goose-arm64-"+name,[PY,"tools/verification/goose_arm64.py","--name",name],json_output=True)
    from dudect import inventory, check_id
    for lane, cipher, index in inventory():
        add(check_id(lane, cipher, index), [PY, "tools/verification/dudect.py",
            "--lane", lane, "--cipher", cipher, "--index", index], json_output=True)
    add("security-dudect-statistics", [PY, "tools/verification/dudect.py"],
        json_output=True, aggregate_timing=True)
    from tls_pkix import CASES
    for lane in ("x86", "arm64"):
        for case in CASES:
            add(f"security-tls-{lane}-{case}",
                [PY, "tools/verification/tls_pkix.py", "--lane", lane, "--case", case],
                json_output=True)
    # Every owner gate runs on the integrated compiler, never old audit JSON.
    for lane in ("x86", "arm"):
        for section in ("flow", "memory", "ieee", "io", "privacy", "contract"):
            add(f"security-runtime-{lane}-{section}",
                [PY, "tools/fast/runtime_contract.py", "--lane", lane, "--section", section],
                json_output=True)
    for lane in ("x86","arm64"):
        add("native-loops-"+lane,[PY,"tools/verification/native_loops.py","--lane",lane,*(["--arm64-kernel",arm_kernel] if lane=="arm64" else [])],json_output=True,case_artifacts=True)
        add("native-semantics-"+lane,[PY,"tools/verification/native_semantics.py","--lane",lane,*(["--arm64-kernel",arm_kernel] if lane=="arm64" else [])],json_output=True,case_artifacts=True)
        for part in range(1,5):
            add(f"crypto-{lane}-p256-math-{part}",[PY,"tools/verification/p256_math.py",
                "--lane",lane,"--shard",f"{part}/4"],json_output=True)
    add("regex-dfa-differential",[PY,"tests/gates/regex_dfa_gate.py"])
    add("lz4-bounds-differential",[PY,"tests/gates/lz4_bounds_gate.py"])
    add("public-montgomery-differential",[PY,"tests/gates/montgomery_public_gate.py"])
    from domains import TOOLS
    for domain in TOOLS:
        add("domain-measure-" + domain, [PY, "tools/verification/domains.py", "--case", domain],
            json_output=True)
    from strict_metrics import PROFILES
    for profile in PROFILES:
        add("acceptance-" + profile,
            [PY, "tools/verification/strict_metrics.py", "--profile", profile], json_output=True,
            aggregate_domains=profile == "domain-inventory")
    for lane in ("x86", "arm64"):
        for idx in range(5):
            add(f"pkix-aki-{lane}-{idx}", [PY, "tests/gates/pkix_limbo_gate.py", "--corpus", "aki",
                "--start", idx, "--count", 1, *(["--arm64"] if lane=="arm64" else [])])
    for profile in ("hmac-raw", "poly1305"):
        add("emitted-taint-"+profile, [PY, "tests/gates/crypto_taint_gate.py", profile])
    vector_root=ROOT/"tests/gates/fixtures/crypto"
    populations={}
    for profile, filename in (("gcm","aes_gcm_test.json"), ("chacha","chacha20_poly1305_test.json"),
                              ("x25519","x25519_test.json"), ("ed25519","ed25519_test.json"),
                              ("p256vectors","ecdsa_secp256r1_sha256_test.json")):
        groups=json.loads((vector_root/filename).read_bytes())["testGroups"]
        if profile in ("gcm","chacha"):
            populations[profile]=sum(len(g["tests"]) for g in groups
                if g["ivSize"]==96 and g["tagSize"]==128 and (profile=="gcm" or g["keySize"]==256))
        else:
            populations[profile]=sum(len(g["tests"]) for g in groups)
    for lane in ("x86","arm64"):
        arm=["--arm64"] if lane=="arm64" else []
        for profile,total in populations.items():
            # Expensive curve cases remain separate bounded processes under QEMU.
            count=4 if arm and profile=="ed25519" else 16
            for start in range(0,total,count):
                add(f"crypto-{lane}-{profile}-{start:04}",
                    [PY,"tests/gates/crypto_tls_gate.py",profile,*arm,
                     "--start",start,"--count",min(count,total-start)],
                    vector_count=min(count,total-start), vector_population=total)
        for profile in ("aes","sha","p256","rsa","handshake","integration","vaultfile","authfile",
                        "aeadtiming","tls12","tls","timing","assembly","state"):
            add(f"crypto-{lane}-{profile}",[PY,"tests/gates/crypto_tls_gate.py",profile,*arm])
    for profile in ("interop","dudect","dudectfull","throughput"):
        add("crypto-native-"+profile,[PY,"tests/gates/crypto_tls_gate.py",profile])
    crypto_spec=importlib.util.spec_from_file_location("crypto_acceptance_inventory",ROOT/"tests/gates/crypto_acceptance_gate.py")
    crypto_mod=importlib.util.module_from_spec(crypto_spec);crypto_spec.loader.exec_module(crypto_mod)
    for group,jobs in crypto_mod.jobs().items():
        for index,job in enumerate(jobs,1):
            add(f"crypto-closeout-{group}-{index:03}",[PY,ROOT/"tests/gates"/job[0],*job[1:]])
    for section in ("lsp","fmt","project","debug","upgrade","upgrade_tls"):
        add("tooling-"+section,[PY,"tools/fast/agent8_tooling_gate.py","--section",section],json_output=True)
    for section in ("core","arm","shared","pe","bridge-abi"):
        add("backend-"+section,[PY,"tools/fast/agent8_backend_gate.py","--section",section,"--verify-only"],json_output=True)
    for target in ("dragonfly","freebsd","haiku","illumos","netbsd","openbsd","redox","serenityos","sovrenos"):
        add("backend-"+target,[PY,"tools/fast/agent8_backend_gate.py","--section","foreign",
            "--target",target,"--verify-only"],json_output=True)
    add("backend-wasm",[PY,"tools/verification/wasm.py"],json_output=True)
    for case in ("smoke","protected","extended-abi"):
        add("sovrenos-local-"+case,[PY,"tools/verification/sovrenos.py","--case",case],json_output=True)
    scale=ROOT/"tools/fast/phase3_scale.py"
    if scale.is_file():
        # The owner inventory is a literal tuple; parsing does not execute it.
        tree=ast.parse(scale.read_text())
        choices=None
        for node in tree.body:
            if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="CASE_NAMES" for t in node.targets):
                choices=ast.literal_eval(node.value)
        for node in ast.walk(tree):
            if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=="add_argument":
                if any(isinstance(x,ast.Constant) and x.value=="--case" for x in node.args):
                    for keyword in node.keywords:
                        if keyword.arg=="choices":
                            try: choices=ast.literal_eval(keyword.value)
                            except (ValueError,TypeError): pass
        if choices is None:
            raise SystemExit("Phase 3 inventory must be an explicit literal tuple")
        for case in choices:
            add("scale-phase3-"+case,[PY,str(scale),"--case",case],json_output=True)
    # Explicitly avoid the legacy full master entry point and quick mode.
    spec=importlib.util.spec_from_file_location("master_inventory",ROOT/"tools/verification/master_check.py")
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    for name in mod.CHECKS:
        add(name,[PY,"tools/verification/master_check.py","--check",name],json_output=True)
    add("autores",[PY,"tools/fast/autores_gate.py"])
    add("output-failure-paths",[PY,"tests/conformance/output_safety.py"],json_output=True)
    add("output-failure-paths-arm64",[PY,"tests/conformance/output_safety.py","--native",ROOT/"compilers/linux/arm64/compiler.arm64","--runner","qemu-aarch64"],json_output=True)
    add("release-pins",[PY,"tools/release_pins.py","--check"])
    add("registry-pins",[PY,"tools/release/registry.py","--check"])
    add("compiler-registry-pins",[PY,"tools/registry_refresh.py","--check"])
    entries=json.loads((ROOT/"compilers/registry.json").read_bytes())["entries"]
    if len(entries)!=39 or len({e["id"] for e in entries})!=len(entries):
        raise ValueError("registry discovery must contain all 39 retained targets")
    for entry in entries:
        add("fleet-"+entry["id"],[PY,"tools/fast/rollout_probe.py","--only",entry["id"]],
            json_output=True,fleet=True)
    add("scale-phase3-inventory",[PY,"-c",
        "from pathlib import Path; raise SystemExit(0 if Path('tools/fast/phase3_scale.py').is_file() else 1)"])
    return checks

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--list",action="store_true")
    ap.add_argument("--only",help="comma-separated exact check IDs for iteration")
    ap.add_argument("--output",type=Path,default=ROOT/"tools/fast/evidence/final-suite.json")
    ap.add_argument("--raw-dir",type=Path,help="new directory for original stdout, stderr and child receipts")
    a=ap.parse_args()
    checks=plan();all_ids=[c["id"] for c in checks]
    if not all_ids or len(set(all_ids))!=len(all_ids):raise SystemExit("empty sweep population or duplicate check ID")
    if a.list:
        for c in checks:print(c["id"])
        return 0
    wanted=set(a.only.split(",")) if a.only is not None else set(all_ids)
    unknown=wanted-set(all_ids)
    if unknown:ap.error("unknown checks: "+",".join(sorted(unknown)))
    checks=[c for c in checks if c["id"] in wanted]
    if not checks:ap.error("nothing to run")
    if a.raw_dir:
        a.raw_dir.mkdir(parents=True, exist_ok=False)
    initial=pins();rows=[];runner=runner_host()
    initial_commit=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()
    started=datetime.datetime.now(datetime.timezone.utc).isoformat()
    current_session=secrets.token_hex(24)
    run_env=dict(os.environ, **{NONCE_ENV: current_session})
    with tempfile.TemporaryDirectory(prefix="sov-final-suite-") as td:
        d=Path(td)
        for i,check in enumerate(checks):
            evidence=d/"result.json";evidence.unlink(missing_ok=True)
            command=check["command"][:]
            # The owner may retain executable probes until its result is read.
            # Keep them inside this check's already-bounded scratch directory.
            scratch=d/"scratch";scratch.mkdir(exist_ok=True)
            if check.get("artifact_parent"):
                command.extend(["--artifact-parent", str(scratch)])
            elif check.get("fleet") and a.raw_dir:
                command.extend(["--artifact-parent", str((a.raw_dir/f"{i+1:04}-fleet-image").resolve())])
            if check.get("aggregate_timing"):
                samples=d/"current-timing-samples.json"
                samples.write_text(json.dumps(dict(same_sweep=True, input_sha256=initial,
                    session_nonce=current_session,
                    checks={r["id"]:r for r in rows if r["id"].startswith("security-dudect-")})))
                command.extend(["--aggregate", str(samples)])
            if check.get("aggregate_domains"):
                current = d/"current-domain-samples.json"
                current.write_text(json.dumps(dict(same_sweep=True, input_sha256=initial,
                    session_nonce=current_session,
                    checks={r["id"]:r for r in rows if r["id"].startswith("domain-measure-")})))
                command.extend(["--aggregate", str(current)])
            if check.get("guest_cases") or check.get("case_artifacts"):
                retained=(a.raw_dir/f"{i+1:04}-guest-cases").resolve() if a.raw_dir else scratch/'guest-cases'
                command.extend(["--artifacts",str(retained)])
            if check["id"] == "arm64-guest-failure-controls":
                retained=(a.raw_dir/f"{i+1:04}-guest-controls").resolve() if a.raw_dir else scratch/'guest-controls'
                command.extend(["--artifacts",str(retained)])
            if check.get("json_output"):
                command.extend([check.get("json_argument", "--output"), str(evidence)])
            # Legacy owner gates may create scoped fixture modules outside TMPDIR.
            # Unwind their finally blocks on the standard watchdog's SIGTERM.
            if command[0] == PY and len(command) > 1 and command[1].endswith(".py"):
                command = [PY, "-B", "tools/verification/bounded_python.py", *command[1:]]
            # Unique per-check TMPDIR permits whole subtree cleanup even on timeout.
            shell=("ulimit -Sv 1048576; ulimit -c 0; export PYTHONDONTWRITEBYTECODE=1; "
                   f"export TMPDIR={shlex.quote(str(scratch))}; "
                   "timeout -k 2s 300s "+shlex.join(command))
            t0=time.monotonic()
            lock_retries=0
            stdout=b"";stderr=b""
            child=["flock","-E","200","-w","300","/tmp/sovren_wsl.lock","bash","-lc",shell]
            while True:
                try:
                    # Exit 200 is reserved for a lock conflict; the test never ran.
                    p=subprocess.run(child,cwd=ROOT,env=run_env,capture_output=True,timeout=610)
                    if p.returncode==200:
                        lock_retries+=1
                        if lock_retries < 3:
                            print(f"WAIT {check['id']}: lock timed out; retry {lock_retries}/3",flush=True)
                            continue
                    rc=p.returncode
                    stdout,stderr=p.stdout,p.stderr
                    log=(stdout+stderr).decode(errors="replace").replace(td,"<scratch>")
                except (OSError,subprocess.TimeoutExpired) as exc:
                    rc=125;log=str(exc)
                    stdout=getattr(exc,"stdout",None) or b""
                    stderr=getattr(exc,"stderr",None) or str(exc).encode()
                break
            payload=None
            invalid_receipt=None
            raw_receipt=None
            if check.get("json_output"):
                payload,invalid_receipt,raw_receipt=read_receipt(evidence)
                if invalid_receipt is None:
                    invalid_receipt=receipt_error(payload,check,initial,current_session,ROOT)
            passed=rc==0 and invalid_receipt is None
            measured_passed=passed
            status,reason=disposition(check["id"],payload,measured_passed,runner)
            if rc == 200:
                status,reason="BLOCKED","Verification lock unavailable after three bounded waits; check did not execute"
            elif rc==0 and invalid_receipt is not None:
                status,reason="FAIL",invalid_receipt
            elif rc<0 or rc in (124,125,126,127,137,143):
                status,reason="FAIL","Verification child did not complete successfully"
            passed=status == "PASS"
            row=dict(id=check["id"],passed=passed,status=status,boundary_note=reason,
                     measurement_passed=measured_passed,rc=rc,seconds=round(time.monotonic()-t0,4),
                     command=check["command"],executed_argv=child,tail=log.splitlines()[-16:],lock_retries=lock_retries)
            if invalid_receipt is not None:
                row["invalid_receipt"]=invalid_receipt
            if a.raw_dir:
                prefix=a.raw_dir/f"{i+1:04}"
                blobs={"stdout":stdout,"stderr":stderr}
                if raw_receipt is not None:
                    blobs["json"]=raw_receipt
                row["raw"]={}
                for suffix, data in blobs.items():
                    output=prefix.with_suffix("."+suffix)
                    output.write_bytes(data)
                    row["raw"][suffix]=dict(path=output.name,sha256=sha(data),bytes=len(data))
            row.update({key:check[key] for key in ("vector_count","vector_population") if key in check})
            if payload is not None:
                # Evidence is retained as audit output only; never an input to a test.
                row["evidence"]=payload
            rows.append(row)
            print(f"{i+1}/{len(checks)} {status} {check['id']} {row['seconds']:.2f}s",flush=True)
            if reason:print("  "+reason,flush=True)
            if not passed:
                for line in row["tail"][-3:]:print("  "+line,flush=True)
            import shutil
            shutil.rmtree(scratch)
            input_error=None
            try:
                final=pins()
            except (OSError,ValueError,KeyError,TypeError) as exc:
                # A concurrent merge may temporarily make a manifest unreadable.
                # Retain only checks that actually ran; no missing check is scored.
                final=None
                input_error=f"{type(exc).__name__}: {exc}"
            drift=final!=initial
            finished=complete(all_ids,rows,drift) and a.only is None
            doc=dict(schema=1,started_utc=started,input_sha256=initial,input_drift=drift,
                     session_nonce=current_session,complete_sweep=finished,required_checks=all_ids,
                     selected_checks=[c["id"] for c in checks],
                     passed=sum(r["passed"] for r in rows),total=len(rows),checks=rows,
                     runner=runner,status_counts={s:sum(r["status"]==s for r in rows) for s in ("PASS","FAIL","BLOCKED","UNVERIFIED")},
                     pass_all=finished and all(r["passed"] for r in rows),
                     guardrails=dict(lock="/tmp/sovren_wsl.lock",lock_wait_seconds=300,max_lock_attempts=3,
                                     timeout_seconds=300,kill_grace_seconds=2,vm_kib=1048576,
                                     result_cache=False,python_sigterm_cleanup=True),git_commit=initial_commit)
            if drift:
                doc["aborted_reason"]=input_error or "verification inputs changed during the sweep"
            if len(rows)%25==0 or len(rows)==len(checks) or drift:
                a.output.parent.mkdir(parents=True,exist_ok=True)
                writing=a.output.with_name(a.output.name+".writing")
                writing.write_text(json.dumps(doc,indent=2,sort_keys=True)+"\n")
                writing.replace(a.output)
            if drift:
                print("STOP: inputs changed; evidence is incomplete; restart from stable inputs.",flush=True)
                break
    print(f"{doc['passed']}/{doc['total']} checks passed; complete={doc['complete_sweep']}; drift={doc['input_drift']}")
    if doc["pass_all"]:
        return 0
    if a.only is not None and not doc["input_drift"] and all(r["passed"] for r in rows):
        print("Focused run completed; release acceptance is still incomplete.",flush=True)
        return 2
    return 1
if __name__=="__main__":raise SystemExit(main())
