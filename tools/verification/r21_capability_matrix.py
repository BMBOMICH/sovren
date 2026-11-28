#!/usr/bin/env python3
"""Join exact-image measured capabilities for every registered target."""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]
BASE = "tools/fast/evidence/"
DATE = "2026-11-28"
FIELDS = ("emit", "load", "execute", "native_verified")

def read(relative):
    return json.loads((ROOT / relative).read_bytes())

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--markdown", type=Path, required=True)
    args = parser.parse_args()
    paths = {name: BASE + name + "-" + DATE + ".json" for name in ("R10", "R12", "R16", "R17")}
    census, lanes, wasm, apple = (read(paths[name]) for name in ("R10", "R12", "R16", "R17"))
    windows_path = BASE + "R21-" + DATE + "/windows-probes.json"
    shared_path = BASE + "R21-" + DATE + "/shared-probes.json"
    ci_path = BASE + "R21-" + DATE + "/ci-observed.json"
    windows, shared, ci = read(windows_path), read(shared_path), read(ci_path)
    entries = read("compilers/registry.json")["entries"]
    ids = [entry["id"] for entry in entries]
    assert len(ids) == 39 and len(set(ids)) == 39
    assert ids == [row["id"] for row in census["rows"]]
    assert census["registry_sha256"] == sha(ROOT / "compilers/registry.json")
    by_id = {row["id"]: row for row in census["rows"]}
    delta = {}
    for i in range(1, 4):
        path = BASE + "R21-" + DATE + "/delta-" + str(i) + ".json"
        if (ROOT / path).exists():
            for row in read(path)["rows"]:
                delta.setdefault(row["id"], []).append((path, row))
    wasm_rows = {row["id"]: row for row in wasm["rows"]}
    apple_rows = {row["id"]: row for row in apple["rows"]}
    shared_rows = {row["id"]: row for row in shared["rows"]}
    windows_rows = {row["id"]: row for row in windows["rows"]}
    assert wasm["runtime_sha256"] == sha(ROOT / "tools/wasm/sovren-runtime.mjs")
    assert wasm["engine_probe_sha256"] == sha(ROOT / "tools/verification/wasm_engine_probe.mjs")
    rows = []
    for entry in entries:
        original = by_id[entry["id"]]
        measure = original
        emit_path, emit_run = paths["R10"], census["run_id"]
        if entry["id"] in delta:
            samples = delta[entry["id"]]
            assert len(samples) == 3
            assert len({row.get("image_sha256") for _, row in samples}) == 1
            assert all(row["emit"] == "yes" for _, row in samples)
            measure = samples[0][1]
            emit_path = samples[0][0]
            emit_run = windows["run_id"] + "-delta"
        assert measure["driver_sha256"] == sha(ROOT / measure["driver"]), "driver changed: " + entry["id"]
        load = measure["load"] not in ("unverified", "fail", "no")
        execute = measure["execute"] not in ("unverified", "fail", "no")
        row = dict(id=entry["id"], registered=True, driver=measure["driver"],
                   driver_sha256=measure["driver_sha256"], image_sha256=measure.get("image_sha256", "NO_IMAGE"),
                   source_sha256=census["fixture_sha256"], emit=measure["emit"] == "yes",
                   load=load, execute=execute, native_verified=measure["native_verified"],
                   proving_lane=original["proven_lane"], run_id=emit_run,
                   evidence=[emit_path], emit_run_id=emit_run, load_run_id=emit_run,
                   execute_run_id=emit_run, native_run_id=emit_run,
                   load_scope=measure["load"], execute_scope=measure["execute"],
                   native_scope="Measured Linux x64 kernel and ISA under WSL2" if measure["native_verified"] else "Native target OS/device qualification absent",
                   limitation="Exact hello smoke only; full language/ABI/security support is not certified",
                   emit_status="passed" if measure["emit"] == "yes" else "failed",
                   load_status="passed" if load else "not_verified",
                   execute_status="passed" if execute else "not_run")
        if entry["id"] in wasm_rows:
            proof = wasm_rows[entry["id"]]
            assert proof["compiler_sha256"] == row["driver_sha256"]
            assert proof["source_sha256"] == row["source_sha256"]
            assert proof["artifacts"]["emitted_sha256"] == row["image_sha256"]
            artifact = ROOT / proof["artifacts"]["emitted_artifact_path"]
            assert sha(artifact) == row["image_sha256"]
            row.update(load=proof["capabilities"]["load"], execute=proof["capabilities"]["execute"],
                       native_verified=False, proving_lane=proof["proving_lane"],
                       run_id="; ".join(proof["run_ids"]), load_run_id="; ".join(proof["run_ids"]),
                       execute_run_id="; ".join(proof["run_ids"]), native_run_id="; ".join(proof["run_ids"]),
                       load_scope="Wasm engine module instantiation" if proof["capabilities"]["load"] else "Component Model instantiation failed in selected Wasmtime command",
                       execute_scope="Expected 42 output not achieved in the selected engines",
                       native_scope="Wasm engine execution does not establish native target kernel/device qualification",
                       load_status="passed" if proof["capabilities"]["load"] else "failed",
                       execute_status="failed", limitation="R16 measured execution gaps retained; no gate rerun or success inferred")
            row["evidence"].append(paths["R16"])
        if entry["id"] in apple_rows:
            proof = apple_rows[entry["id"]]
            report = read(proof["samples"][0]["artifact_path"])
            hello = next(f for f in report["fixtures"] if f["fixture"] == "hello")
            assert hello["image_sha256"] == row["image_sha256"]
            assert sha(ROOT / hello["artifact_path"]) == row["image_sha256"]
            row.update(custom_signature_hashes_verified=hello["custom_signature_hashes_verified"],
                       apple_codesign_executed=False, apple_loader_load=False, apple_os_execute=False,
                       load_scope="No Apple loader executed", execute_scope="No Apple OS executed",
                       native_scope="No Apple OS, device or simulator execution",
                       limitation="R17 verifies exact hello image structure/signature hashes; its source-derived driver differs from the installed census driver. A rewritten Linux harness is not an Apple loader.")
            row["evidence"].append(paths["R17"])
        if entry["id"] == "android":
            path = BASE + "R12-" + DATE + "/android-qemu.json"
            proof = read(path)
            assert proof["compiler_sha256"] == row["driver_sha256"] and proof["source_sha256"] == row["source_sha256"]
            assert len(proof["execution"]) == 3 and all(p["image_sha256"] == row["image_sha256"] for p in proof["execution"])
            good = proof["passed"] and all(p["returncode"] == 0 and p["stdout"] == "42\n" for p in proof["execution"])
            row.update(load=good, execute=good, native_verified=False,
                       proving_lane="linux-x64-wsl2-qemu-arm64", run_id=lanes["rows"][0]["local_run_id"],
                       load_run_id=lanes["rows"][0]["local_run_id"], execute_run_id=lanes["rows"][0]["local_run_id"],
                       load_scope="QEMU ARM64 user-mode ELF load with Linux host sysroot",
                       execute_scope="Three exact-image QEMU runs print 42",
                       native_scope="No Android/Bionic loader, Android device, or native ARM64 hardware qualification",
                       load_status="passed" if good else "failed", execute_status="passed" if good else "failed")
            row["evidence"].append(path)
        if entry["id"] in shared_rows:
            proof = shared_rows[entry["id"]]
            assert proof["driver_sha256"] == row["driver_sha256"] and proof["source_sha256"] == row["source_sha256"]
            assert all(p["image_sha256"] == row["image_sha256"] for p in proof["samples"])
            row.update(load=proof["load"], execute=proof["execute"], native_verified=False,
                       proving_lane="linux-x64-wsl2-qemu-arm64-glibc-dlopen", run_id=shared["run_id"],
                       load_run_id=shared["run_id"], execute_run_id=shared["run_id"], native_run_id=shared["run_id"],
                       load_scope="glibc dlopen/dlsym under qemu-aarch64 with Linux ARM64 sysroot",
                       execute_scope="Three exact-image shared-library calls print 42 and return 0",
                       native_scope="No native ARM64 hardware; Android/Bionic loader/device remains unverified" if entry["id"].startswith("android") else "Linux ARM64 ABI exercised under QEMU; no native ARM64 hardware",
                       load_status="passed" if proof["load"] else "failed",
                       execute_status="passed" if proof["execute"] else "failed")
            row["evidence"].append(shared_path)
        if entry["id"] in windows_rows:
            proof = windows_rows[entry["id"]]
            assert proof["driver_sha256"] == row["driver_sha256"] and proof["fixture_sha256"] == row["source_sha256"]
            assert all(p["image_sha256"] == row["image_sha256"] for p in proof["samples"])
            row.update(load=proof["load"], execute=proof["execute"], native_verified=proof["native_verified"],
                       proving_lane="windows-amd64-native-PE-smoke", run_id=windows["run_id"],
                       load_run_id=windows["run_id"], execute_run_id=windows["run_id"], native_run_id=windows["run_id"],
                       load_scope="Native Windows AMD64 PE loader",
                       execute_scope="Three fresh native Windows executions print 42",
                       native_scope=proof["native_reason"],
                       load_status="passed" if proof["load"] else "failed",
                       execute_status="passed" if proof["execute"] else "failed")
            if entry["id"] == "windows/store":
                row["limitation"]="Desktop Windows execution only; Store package/sandbox and Store policy are unverified"
            row["evidence"].append(windows_path)
        if entry["id"].startswith("operating-systems/"):
            row["load_scope"]="No matching target kernel/loader execution in this snapshot"
            row["execute_scope"]="No matching target OS execution in this snapshot"
            row["limitation"]="Emission only; queued/skipped CI and historical guest runs do not certify this snapshot"
        row["native_status"] = "passed" if row["native_verified"] else "not_verified"
        row["ci_run_id"] = str(ci["id"])
        row["ci_status"] = ci["status"]
        row["ci_conclusion"] = ci.get("conclusion") or "not_completed"
        # These strings refer to observed evidence, never merely configured CI.
        for key in (*FIELDS,):
            assert isinstance(row[key], bool), (entry["id"], key)
        for key in ("proving_lane", "run_id", "emit_run_id", "load_run_id", "execute_run_id", "native_run_id",
                    "load_scope", "execute_scope", "native_scope", "limitation"):
            assert isinstance(row[key], str) and row[key].strip(), (entry["id"], key)
        assert row["evidence"] and all((ROOT / path).is_file() for path in row["evidence"])
        rows.append(row)
    arm = windows_rows["windows-arm64"]
    supplemental = dict(id="windows-arm64", registered=False, driver=arm["driver"],
                        driver_sha256=arm["driver_sha256"], image_sha256="NO_IMAGE",
                        source_sha256=arm["fixture_sha256"], **{k:arm[k] for k in FIELDS},
                        proving_lane="linux-x64-wsl2-public-CLI-build-attempt",
                        run_id=windows["run_id"], emit_run_id=windows["run_id"], load_run_id=windows["run_id"],
                        execute_run_id=windows["run_id"], native_run_id=windows["run_id"],
                        load_scope="Not reached: public CLI build failed",
                        execute_scope="Not reached: no image produced by the CLI",
                        native_scope="No Windows ARM64 host execution",
                        limitation="The retained driver is mode 100644; all three public CLI attempts fail with PermissionError. It is not a registry ID.",
                        emit_status="failed", load_status="not_run", execute_status="not_run", native_status="not_verified",
                        ci_run_id=str(ci["id"]), ci_status=ci["status"], ci_conclusion=ci.get("conclusion") or "not_completed",
                        evidence=[windows_path])
    assert [row["id"] for row in rows] == ids
    assert sum(row["id"].startswith("apple/") for row in rows) == 12
    assert sum(row["id"].startswith("operating-systems/") for row in rows) == 10
    assert sum(row["id"].startswith("webassembly/") for row in rows) == 10
    all_evidence = set(path for row in rows + [supplemental] for path in row["evidence"])
    counts = {key:sum(row[key] for row in rows) for key in FIELDS}
    result = dict(schema=2,item="R21",date=DATE,status="COMPLETE_39_ID_MATRIX_WITH_MEASURED_GAPS",
                  source_commit=windows["source_commit"],generated_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                  registry_sha256=sha(ROOT / "compilers/registry.json"),registry_target_count=39,
                  requested_aliases={"windows-arm64":"supplemental/windows-arm64","windows-store":"windows/store",
                     "android":"android","android-shared-object":"android/shared-object",
                     "linux-arm64-shared-object":"linux/arm64-shared-object"},
                  counts=counts,matrix_complete=True,blank_capability_cells=0,rows=rows,supplemental_rows=[supplemental],
                  inventory_note="The actual registry has 39 IDs including 10 OS IDs and MenuetOS. Windows ARM64 is an extra CLI/CI profile and is recorded separately; no registry row is dropped.",
                  scope="Boolean capability means the named operation was actually observed in the stated proving lane. Linux/QEMU, Wasm engines and desktop Windows Store-profile PE smoke retain explicit environment boundaries. Native Verified requires the target kernel/ISA/profile context; full language, ABI, security, Store sandbox and Android/Bionic device qualification are separate.",
                  ci=ci,ci_scope="No pending, queued, skipped or failed CI run is counted as successful execution.",
                  evidence_hashes={path:sha(ROOT/path) for path in sorted(all_evidence)},
                  generator_sha256=sha(Path(__file__)))
    args.output.write_text(json.dumps(result,indent=2)+"\n")
    def cell(value):
        return str(value).replace("|","/").replace("\n"," ")
    lines=["## R21 complete registry capability matrix - "+DATE,"",
           "The table contains every one of the 39 registry IDs, with zero blank capability, proving-lane or run-ID cells. Source snapshot: `"+result["source_commit"]+"`. Exact driver, fixture and image hashes must match before earlier measured evidence is reused.","",
           "Load/Execute yes means the operation occurred in the stated environment. QEMU results use Linux user mode/glibc; they do not certify native ARM64 hardware or Android/Bionic. Store-profile PE execution is desktop Windows smoke, with Store sandbox qualification unverified. Native Verified is limited to the named kernel/ISA/profile context.","",
           "| Registry ID | Emit | Load | Execute | Native Verified | Proving lane | Run ID |",
           "| --- | --- | --- | --- | --- | --- | --- |"]
    for row in rows:
        def capability(key):
            if not row[key]:
                return "no ("+row["native_status" if key=="native_verified" else key+"_status"]+")"
            if key in ("load","execute") and "qemu" in row["proving_lane"]:
                return "yes (QEMU/Linux)"
            if key in ("load","execute") and row["id"].startswith("webassembly/"):
                return "yes (Wasm engine)"
            if key in ("load","execute") and row["id"]=="windows/store":
                return "yes (desktop Windows)"
            return "yes"
        values=[row["id"],*[capability(key) for key in FIELDS],row["proving_lane"],row["run_id"]]
        lines.append("| "+" | ".join(cell(v) for v in values)+" |")
    lines += ["","Totals across registry IDs: emit "+str(counts["emit"])+"/39; load "+str(counts["load"])+"/39; execute "+str(counts["execute"])+"/39; native verified "+str(counts["native_verified"])+"/39. These counts retain the environment boundaries above.","",
              "Supplemental requested profile (outside the 39-ID registry):","",
              "| Profile | Emit | Load | Execute | Native Verified | Proving lane | Run ID |",
              "| --- | --- | --- | --- | --- | --- | --- |",
              "| windows-arm64 | no (CLI PermissionError) | no (not reached) | no (not reached) | no | "+supplemental["proving_lane"]+" | "+supplemental["run_id"]+" |","",
              "The registry has ten OS IDs, including MenuetOS. All ten are present above. The extra Windows ARM64 row records three actual CLI failures caused by its retained non-executable driver; no Windows ARM64 host success is inferred.","",
              "[Full R21 evidence, per-operation run IDs, environment scopes and input/image hashes]("+BASE+"R21-"+DATE+".json). CI run `"+str(ci["id"])+"` is recorded as `"+ci["status"]+"` / `"+str(ci.get("conclusion") or "not_completed")+"`; it supplies no completed CI certification.",""]
    args.markdown.write_text("\n".join(lines))
    print(json.dumps(dict(counts=counts,registry_rows=len(rows),supplemental_rows=1,blank_capability_cells=0)))

if __name__=="__main__":
    main()
