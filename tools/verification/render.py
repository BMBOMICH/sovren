#!/usr/bin/env python3
"""Generate final release documents exclusively from matching executable evidence."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import subprocess
from common import ROOT,pins,sha

BEGIN="<!-- FINAL-EVIDENCE:BEGIN -->"
END="<!-- FINAL-EVIDENCE:END -->"
def output(path,text,check,append=False):
    path=ROOT/path
    template=ROOT/"tools/release/templates"/(path.name+".in")
    raw=template.read_text()
    if raw.count("{{document}}")!=1:
        raise SystemExit(f"invalid document template: {template.name}")
    text=raw.replace("{{document}}",text.rstrip())
    if append:
        current=path.read_text() if path.is_file() else "# "+path.stem.replace("_"," ").title()+"\n"
        if BEGIN in current:
            if END not in current:raise SystemExit(f"unterminated generated block: {path.name}")
            current=re.sub(re.escape(BEGIN)+r".*?"+re.escape(END),lambda _:BEGIN+"\n"+text.rstrip()+"\n"+END,
                           current,flags=re.S)
        else:current=current.rstrip()+"\n\n"+BEGIN+"\n"+text.rstrip()+"\n"+END+"\n"
        text=current
    text=text.rstrip()+"\n"
    if check:
        if not path.is_file() or path.read_text()!=text:raise SystemExit(f"{path.name}: generated content is stale")
    else:path.write_text(text)

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("--evidence",required=True,type=Path)
    ap.add_argument("--check",action="store_true");ap.add_argument("--allow-partial",action="store_true")
    ap.add_argument("--windows-evidence", type=Path, help="optional independent native Windows probe")
    a=ap.parse_args();doc=json.loads(a.evidence.read_bytes())
    if doc["input_sha256"]!=pins() or doc["input_drift"]:raise SystemExit("evidence does not match current inputs")
    if not doc["complete_sweep"] and not a.allow_partial:raise SystemExit("final documents require the complete sweep")
    from full_sweep import plan
    expected=[c["id"] for c in plan()]
    observed=[r["id"] for r in doc["checks"]]
    if doc["complete_sweep"] and observed!=expected:
        if not a.allow_partial:raise SystemExit("evidence check inventory is stale or incomplete")
        doc["complete_sweep"]=False
        doc["pass_all"]=False
    native = None
    if a.windows_evidence is None:
        candidate=ROOT/"tools/fast/evidence/native-windows.json"
        if candidate.is_file():
            a.windows_evidence=candidate
    if a.windows_evidence:
        from native_windows import input_pins
        native = json.loads(a.windows_evidence.read_bytes())
        if native.get("kind") != "native-windows" or native.get("input_drift") or native.get("input_sha256") != input_pins(ROOT):
            raise SystemExit("native Windows evidence does not match current package inputs")
    rows=doc["checks"];failed=[r["id"] for r in rows if not r["passed"]]
    summary=f"Observed gates: **{doc['passed']}/{doc['total']} passed**."
    scope=(("This is a complete sweep distributed across isolated CI runners." if doc.get("distributed_sweep") else
            "This is a complete sequential sweep.") if doc["complete_sweep"] else
           "This is partial preparation evidence and does not qualify a release.")
    observation=next(((row.get("evidence") or {}).get("observation", {})
                      for row in rows if row["id"] == "environment-inventory"), {})
    native_targets = [target for row in rows if row["id"].startswith("fleet-")
                      for target in (row.get("evidence") or {}).get("rows", [])]
    external_complete = (observation.get("native_linux_arm64") is True
                         and observation.get("native_macos") is True
                         and observation.get("library_release_repository_configured") is True
                         and native is not None and native.get("pass_all") is True
                         and bool(native_targets)
                         and all(target.get("native_verified") for target in native_targets))
    measured_pass = doc.get("pass_all") and (native is None or native.get("pass_all"))
    overall = ("PASS" if external_complete else "UNVERIFIED") if measured_pass else "FAIL"
    details=[summary,"",scope,f"Release qualification: **{overall}**.","",
             "All compile and execution probes use fresh processes, a 15-second",
             "timeout with 2-second kill grace, the shared flock, and a 1 GiB VM cap.",
             "Evidence is audit output; it is never reused as a translation cache.","",
             "| Gate | Result |","| --- | --- |"]
    grouped=[]
    for label,prefix in (("x86-64 retained conformance","conformance233-x86-"),
                         ("ARM64 retained conformance under QEMU","conformance233-arm64-"),
                         ("Library imports and explicit facade classifications","libraries-"),
                         ("Retained workloads (compile or pinned oracle as recorded)","workloads-"),
                         ("Goose native C differentials","goose-"),
                         ("Goose ARM64 QEMU C differentials","goose-arm64-")):
        members=[r for r in rows if r["id"].startswith(prefix) and
                 not (prefix=="goose-" and r["id"].startswith("goose-arm64-"))]
        if members:
            if prefix.startswith("conformance") or prefix in {"libraries-","workloads-"}:
                executed=[x for r in members for x in (r.get("evidence") or {}).get("rows",[])]
                grouped.append(f"{label}: {sum(bool(x.get('passed')) for x in executed)}/{len(executed)} recorded cases; "
                               f"{sum(not r['passed'] for r in members)} failed or unavailable check processes.")
            else:grouped.append(f"{label}: {sum(r['passed'] for r in members)}/{len(members)} exact workloads.")
    for lane in ("x86","arm64"):
        members=[r for r in rows if r["id"].startswith("crypto-"+lane+"-") and "vector_count" in r]
        if members:
            grouped.append(f"{lane} supported crypto vector population: "
                f"{sum(r['vector_count'] for r in members if r['passed'])}/{sum(r['vector_count'] for r in members)} "
                "cases in successful bounded slices. AEAD scope is 96-bit nonces and 128-bit tags.")
    if grouped:details[7:7]=grouped+[""]
    details.extend(f"| {r['id']} | {'PASS' if r['passed'] else 'FAIL'} |" for r in rows)
    if native:
        details += ["", "## Native Windows package probe", "",
                    native["scope"] + ".", "",
                    "This is PE hello and installer coverage; it does not certify the complete language.",
                    "", "| Native Windows fixture | Result |", "| --- | --- |"]
        details.extend(f"| {r['name']} | {'PASS' if r['passed'] else 'FAIL'} |" for r in native["rows"])
        # The report retains the tested archive digest. Embedding that digest
        # inside an archive member would create a non-converging self-hash.
        details += ["", "The independent native Windows report retains the tested archive SHA-256."]
    output("FINAL_VERIFICATION_MATRIX.md","# Final verification matrix\n\n"+"\n".join(details),a.check)
    fleet=[]
    for r in rows:
        if r["id"].startswith("fleet-"):
            fleet.extend((r.get("evidence") or {}).get("rows",[]))
    target=["# Targets","","Only the execution evidence below establishes current target status.",
            "A recognized format does not establish loading or execution.",
            "QEMU results are emulated and never count as native hardware verification.","",
            "The jobs in .github/workflows/verify-fleet.yml are ready for native CI execution.",
            "Their configuration is not a completed CI run. macOS/iOS, foreign BSD kernels,",
            "native ARM64 hardware and eight-core scaling require separate matching evidence.","",
            "| Target | Emitted | Loaded | Executed | Native OS verified |",
            "| --- | --- | --- | --- | --- |"]
    for r in fleet:
        target.append(f"| {r['id']} | {r['emit']} | {r['load']} | {r['execute']} | "
                      f"{'Yes' if r['native_verified'] else 'Unverified'} |")
    if native:
        pe = next((r for r in native["rows"] if r["name"] == "native-PE-execute"), {})
        status = "yes" if pe.get("passed") else "no"
        target.append(f"| windows-x64 package hello (limited smoke scope) | {status} | {status} | {status} | "
                      + ("Yes, hello smoke only" if status == "yes" else "Unverified") + " |")
    if not fleet:target.append("| No fleet probes in this evidence | Unverified | Unverified | Unverified | Unverified |")
    output("TARGETS.md","\n".join(target),a.check)
    counts=Counter(r["emit"] for r in fleet)
    rollout=["# Multi-target rollout","",f"{len(fleet)} target probes recorded; {counts['yes']} expected containers emitted.",
             "",summary,"","Native certification requires execution on the named OS and hardware.",
             "Current ARM64 probes use QEMU user mode. Unexecuted targets remain unverified.",
             "The native fleet workflow at .github/workflows/verify-fleet.yml is CI-ready;",
             "no remote native CI execution is inferred from its presence.",
             "macOS/iOS, foreign BSD kernels and adequate eight-core hardware remain external requirements.",
             "Retained legacy artifacts are not promoted by their presence in the registry.",
             "Use FINAL_VERIFICATION_MATRIX.md for every gate result and TARGETS.md for loader scope."]
    output("MULTI_TARGET_ROLLOUT.md","\n".join(rollout),a.check)
    registry=json.loads((ROOT/"compilers/registry.json").read_bytes())
    artifacts={e["executable"] for e in registry["entries"] if e.get("executable")}
    artifacts.update({"compilers/linux/arm64/compiler.arm64","compilers/windows/compiler.exe",
        "compilers/linux/compiler.old-cport","tools/fast/native_core.sov","tools/fast/native_core_arm64.sov",
        "tools/fast/rt.sov","tools/fast/rt_arm64.sov","install.sh","install.ps1","bin/sov.py",
        "sovren-libraries.lock","sovren-libraries/registry.json","release-files.json"})
    hashes=["# Final SHA-256 manifest","","All hashes below are over exact bytes, with no line-ending normalization.",
            "Identity alone is not verification; consult FINAL_VERIFICATION_MATRIX.md.","",
            "| Path | Bytes | SHA-256 |","| --- | ---: | --- |"]
    for path in sorted(artifacts):
        f=ROOT/path
        if f.is_file():
            raw=f.read_bytes();hashes.append(f"| {path} | {len(raw)} | {sha(raw)} |")
        else:hashes.append(f"| {path} | Missing | Unverified |")
    output("FINAL_SHA256_MANIFEST.md","\n".join(hashes),a.check)
    block="\n".join(["## Current generated verification",summary,"",scope,
        f"Release qualification: **{overall}**.",
        "Open or failed gates: "+(", ".join(failed) if failed else "none in the recorded sweep")+".",
        "The complete check inventory and exact artifact identities are recorded in",
        "FINAL_VERIFICATION_MATRIX.md and FINAL_SHA256_MANIFEST.md.",
        "Prior measurements in this document are historical and do not certify current bytes."])
    observation=next(((r.get("evidence") or {}).get("observation",{})
                      for r in rows if r["id"]=="environment-inventory"),{})
    blockers=[]
    if not observation.get("native_linux_arm64"):
        blockers.append("Native ARM64 hardware: this sweep used QEMU user mode, which cannot certify native timings, BTI enforcement, or ARM host execution.")
    if not observation.get("native_macos"):
        blockers.append("Native macOS/iOS/Apple hardware and foreign BSD kernels: this Linux host cannot certify their loaders, kernels, or devices.")
    blockers.append("Native CI readiness: .github/workflows/verify-fleet.yml configures Linux, Windows, macOS and BSD jobs. No completed remote CI run is included in this local sweep.")
    if not observation.get("library_release_repository_configured"):
        blockers.append("Remote release publication: the commit-pinned library registry has no configured repository/release endpoint. No remote publication or publisher signature is claimed.")
    cfi = next(((case.get("observation") or {})
                for row in rows if row["id"] == "acceptance-cfi-hardware"
                for case in (row.get("evidence") or {}).get("rows", [])
                if case.get("name") == "hardware-IBT-enforcement"), {})
    probe = cfi.get("probe", {})
    if cfi and not cfi.get("hardware_ibt_enforced"):
        blockers.append("Native x86 control-flow enforcement: the fresh CPUID probe recorded "
                        f"IBT={probe.get('cpu_ibt', 'unavailable')}, "
                        f"SHSTK={probe.get('cpu_shstk', 'unavailable')}; "
                        f"the non-landing indirect call returned={probe.get('non_landing_indirect_call_returned', 0)}. "
                        "Hardware enforcement remains unverified and the strict gate remains FAIL.")
    scaling = next((row.get("evidence") or {} for row in rows
                    if row["id"] == "fast-p5_scaling"), {})
    if (scaling.get("correctness_pass") is True and scaling.get("cpu_target_met") is False
            and scaling.get("reference_cpu_target_met") is False):
        measured = {(row["kind"], row["threads"]): row for row in scaling.get("rows", [])}
        sov = measured.get(("cpu", 8), {})
        reference = measured.get(("c_reference", 8), {})
        blockers.append("Eight-thread compute scaling: exact results were checked, but the fresh Sovren "
                        f"speedup was {sov.get('speedup', 'unavailable')}x and the independent pthread control "
                        f"was {reference.get('speedup', 'unavailable')}x. Both missed the unchanged 80% linear "
                        "threshold on the recorded topology. Hardware qualification requires an adequate "
                        "host; the observed performance miss remains FAIL.")
    missing_sources=[case["name"] for row in rows if row["id"].startswith("workloads-")
                     for case in (row.get("evidence") or {}).get("rows",[])
                     if case.get("source_limit",{}).get("qualification")=="UNVERIFIED"]
    if missing_sources:
        blockers.append("Historical canonical workload sources: "+", ".join(missing_sources)+
                        ". Exact original fragment maps/provider sources are unavailable in retained archives/history. "
                        "Recovery identities are recorded in tools/verification/legacy_sources.json. "
                        "Their observed compile failures remain FAIL and their historical behavior remains unverified.")
    verification=["# Verification","",summary,"",scope,
        f"Release qualification: **{overall}**.","",
        "Evidence: tools/fast/evidence/final-suite.json. Exact compiler, runtime, library, fixture,",
        "verification-source and driver hashes must match before this generator accepts a report.",
        "Every listed test was invoked in a fresh bounded process. Lock acquisition timeouts are retried",
        "without producing a test result. No prior result is reused as a translation or qualification cache.",
        "","## Recorded scope","",*grouped,"",
        "## Environmental limits",""]
    verification.extend("- "+text for text in blockers)
    ci = (ROOT / "tools/verification/CI_HARDWARE.md").read_text()
    ci_table = ci[ci.index("| Check |"):].split("\n\n", 1)[0]
    verification += ["", "## External qualification: pending CI run", "", ci_table,
        "", "See tools/verification/CI_HARDWARE.md for runner and guest input prerequisites."]
    if native:
        verification += ["",f"Native Windows package smoke: {sum(r['passed'] for r in native['rows'])}/{len(native['rows'])} fixtures passed.",
            "This establishes standalone installation, both aliases and PE hello only."]
    else:
        verification += ["","Native Windows package evidence is absent and remains unverified."]
    verification += ["","## Measured failures and target misses","",
        "Software defects, incomplete language features and missed thresholds remain FAIL.",
        "The environmental limits above do not waive those failures.",
        "FINAL_VERIFICATION_MATRIX.md lists the complete gate inventory; the JSON evidence retains",
        "the actual outputs, return codes, scope and input identities.",""]
    verification.extend("- "+name for name in failed)
    if not failed:verification.append("No measured check failures in this exact sweep.")
    verification += ["","Historical measurements remain in Git history and owner-specific evidence files.",
        "They do not certify the current artifacts. This report was generated solely from matching final inputs."]
    output("VERIFICATION.md","\n".join(verification),a.check)
    output("README.md",block,a.check,append=True)
    security=[r for r in rows if r["id"].startswith("security-") or r["id"] in {"privacy","output-failure-paths"}]
    threat=["## Current measured security boundary",
            "The compiler, runtime, installer and library are separate trust boundaries.",
            "Untrusted inputs include source text, imported source, package archives, output paths,",
            "network peers, and concurrent callers. The kernel, process loader, pinned bootstrap",
            "binaries, Python host and configured release-digest channel remain trusted.",
            "",
            "Checks below establish only their concrete fixture coverage. They do not constitute",
            "an independent crypto audit, a constant-time proof, or complete TLS/PKIX certification.",
            "No remote release publication is claimed while the registry repository is unconfigured.",
            "The Windows runtime uses process-local state and preserves Windows GS/TEB.",
            "Native Windows threads and a Linux BPF sandbox are unavailable on that target.",
            "Installer archive hashes require an independently trusted digest; HTTPS alone is not",
            "a publisher signature. ASan was not executed under the 1 GiB virtual-memory limit.",
            "", "| Security gate | Observed result |","| --- | --- |"]
    threat.extend(f"| {r['id']} | {'PASS' if r['passed'] else 'FAIL'} |" for r in security)
    if not security:threat.append("| None in this evidence | Unverified |")
    threat[0]="# Threat model"
    threat[1:1]=["",summary,"",scope,""]
    output("THREAT_MODEL.md","\n".join(threat),a.check)
    syntax=["## Verification scope",summary,"",
            "The grammar above remains the language authority. The 233-case retained",
            "corpus retains explicit migration records and exact independent oracles;",
            "the canonical policy reports retired mode",
            "flags and removed syntax as explicit negative tests. Those rejection cases",
            "are counted separately from accepted execution and checked runtime traps.",
            "Unsupported native constructs remain failures; no source rewriting is used.",
            "See tools/verification/conformance.py and FINAL_VERIFICATION_MATRIX.md."]
    output("SYNTAX.md","\n".join(syntax),a.check,append=True)
    print(f"Generated eight documents from {len(rows)} matching evidence rows; release={overall}")
if __name__=="__main__":main()
