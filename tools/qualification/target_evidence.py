#!/usr/bin/env python3
"""Join scoped format and ABI evidence without promoting it to native qualification."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from target_formats import ROOT, identity, need

DISCOVERY = {
    "RISC-V": "Choose RV64 ISA/profile and supported OS ABI; obtain a pinned RISC-V compiler/sysroot and board for native execution.",
    "i386/x32": "Choose one ABI and word model explicitly, then verify kernel loader, C calling convention and bounds on that host.",
    "bare metal/firmware": "Select a board and boot protocol, memory map and toolchain; retain on-device UART and fault receipts.",
    "GPU/shader": "Select an actual device, shader API, driver and feature/limit matrix; use an independently compiled reference shader.",
    "RTOS": "Select an RTOS, board, scheduler and timing contract, then measure device behavior and WCET under that contract.",
    "big endian and other ISAs": "Choose platform endian, alignment and ABI; run independent C/container oracles and native loader controls.",
}


def read(p):
    return json.loads(p.read_bytes())


def verify(raw, expected_sha=None):
    path = Path(raw["path"] if isinstance(raw, dict) else raw)
    measured = identity(path)
    wanted = raw["sha256"] if isinstance(raw, dict) else expected_sha
    need(measured["sha256"] == wanted, f"raw artifact drift: {path}")
    if isinstance(raw, dict) and "bytes" in raw:
        need(measured["bytes"] == raw["bytes"], f"raw byte count drift: {path}")
    return measured


def replay(target):
    if target == "linux":
        return "On x86-64 Linux with real CET support, rebuild the exact release image; run tools/fast/p5_ffi.py and tools/verification/strict_metrics.py --profile cfi-hardware --output intel-cet.json. Capture enforced IBT and SHSTK faults, not only properties."
    if target.startswith("linux/arm64"):
        return "On native AArch64 Linux build and hash the final compiler and image; run tools/verification/security_arm64.py --mode native --output P5-native.json plus ARM64 startup and kernel_seccomp native lanes. For .so use linux_shared_object_oracle.py with a native loader and independent AAPCS64 corpus."
    if target.startswith("apple/"):
        return "Build exact target bytes and emit archive hashes. On matching macOS/device/simulator run original signature validation, load the unchanged Mach-O, compare actual outputs and refusal behavior. See verify-fleet.yml Z4/macos_guest/apple_language commands for macOS, then repeat on the named platform SDK, architecture and device."
    if target.startswith("windows"):
        return "Use the final PE and Windows installer on a Windows x64 runner with DEP/CFG enabled; run native_fleet.py --profile windows-x64 and native security suites with exact image hashes. Store additionally requires a correctly signed package on an installed Store/sandbox policy lane."
    if target.startswith("android"):
        return "Install the exact image or JNI shared library on a matching Android ARM64 device with Bionic; test native loader/ABI and denials against an independently NDK-built oracle."
    if target.startswith("webassembly/"):
        return "Run output unchanged in the declared engine and host API with explicit runtime version/features. For WAT retain exact text plus external assembly identity, then execute; for components, memory64, SIMD or threads verify proposal-specific features actually execute."
    if target == "operating-systems/sovrenos":
        return "Use the exact loader and kernel image from the recorded SovrenOS baseline; rerun tools/verification/sovrenos_oracle_runner.py and configured guest checks, then native hardware with W^X, syscall and fault probes."
    return "Use the named target's kernel, loader and platform C toolchain. Execute 233-case corpus and format/ABI/refusal/loader/fault controls on exact image. Keep CPU-only and real kernel evidence separate; .github/workflows/verify-guest-os.yml records existing guest prerequisites."


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for flag in ("target-plan", "initial-support", "formats", "m05-oracle", "m06-matrix", "output"):
        p.add_argument("--" + flag, type=Path, required=True)
    p.add_argument("--x64-ffi", type=Path)
    p.add_argument("--shared-x64", type=Path)
    p.add_argument("--shared-arm64", type=Path)
    p.add_argument("--resource-inventory", type=Path)
    a = p.parse_args()
    plan, baseline, fm = read(a.target_plan), read(a.initial_support), read(a.formats)
    scopes = {x["id"]: x for x in plan["registered_targets"]}
    formats = {x["target"]: x for x in fm["rows"]}
    initial = {x["id"]: x for x in baseline}
    need(len(scopes) == len(formats) == plan["registered_count"] == 39
         and len(fm["rows"]) == 39 and scopes.keys() == formats.keys(), "registered matrix denominator drift")
    additional = plan["additional_discovery_obligations"]
    need(len(additional) == 6 and len(initial) == 45 and set(additional) == DISCOVERY.keys(),
         "discovery denominator drift")
    need(identity(a.target_plan)["sha256"] == fm["target_plan"]["sha256"], "format receipt used another target plan")
    required = ROOT / "compilers/capabilities.json"
    features = read(required)
    required_cells = features["required_full_language_features"]
    need(len(required_cells) == len(set(required_cells)) and required_cells, "empty or duplicate feature contract")
    m05 = read(a.m05_oracle)
    docs = read(a.m06_matrix)
    ffi = read(a.x64_ffi) if a.x64_ffi else None
    shared = {}
    for target, path in (("linux", a.shared_x64), ("linux/arm64-shared-object", a.shared_arm64)):
        if not path or not path.is_file():
            continue
        data = read(path)
        images = [verify(x["image"]) for x in data.get("images", [])]
        shared[target] = dict(receipt=identity(path), compiler=data.get("compiler"), scope=data["scope"],
                              status=data["status"], images=images,
                              c_pairs=sum(r["matches"] for r in data.get("pairs", [])),
                              negative=sum(r["rejected"] for r in data.get("negative", [])))
    observations = []
    for target, spec in scopes.items():
        row = formats[target]
        entry = initial["target:" + target]
        stages = {s: {"status": "OPEN"} for s in spec["validation_stages"]}
        stage = stages["source review"]
        if row.get("advertised_compiler_source"):
            stage.update(status="ADVERTISED_SOURCE_IDENTITY_ONLY", artifact=row["advertised_compiler_source"])
        chosen = row.get("compiler")
        intended = row.get("selected_index_pack")
        stages["toolchain provenance"] = dict(status="OBSERVED_ARTIFACTS_DERIVATION_OPEN",
                                              selected_compiler=chosen, index_pin=intended,
                                              toolchain_receipt=identity(a.formats))
        current_format = row.get("format")
        if current_format:
            artifact = verify(current_format["artifact"])
            build = row["build"]
            need(build["rc"] == 0 and artifact["bytes"] > 0, "image attached to a failed or empty build")
            verify(build["stdout"])
            verify(build["stderr"])
            stages["build/image"] = dict(status="OBSERVED_FIXTURE", build=build, artifact=artifact)
            stage = stages["format/ABI"]
            stage.update(status=row["status"], kind=current_format["kind"], image=artifact,
                         structure=current_format.get("predicates"), limitation="format predicates for this fixture; complete ABI open")
            inspected = current_format.get("external_inspection")
            if inspected:
                verify(inspected["stdout"])
                verify(inspected["stderr"])
                need(not current_format["passes_format_subset"] or inspected["rc"] == 0,
                     "failing format tool reported as pass")
                stage["external_inspection"] = inspected
            if current_format.get("wat_derived_artifact"):
                stage["wat_derived_artifact"] = verify(current_format["wat_derived_artifact"])
        else:
            stages["build/image"] = dict(status=row["status"], failure=row.get("failure"))
        runtime = row.get("execution")
        if runtime and runtime["passes"]:
            verify(runtime["stdout"])
            verify(runtime["stderr"])
            stages["native OS/hardware"] = dict(status="LOCAL_HOST_FIXTURE_ONLY", execution=runtime,
                                                scope="native x86-64 CPU with WSL2 Linux kernel; CET hardware untested")
        old_id = target.removeprefix("operating-systems/")
        notes = []
        for proof in m05["rows"]:
            if proof["target"] != old_id:
                continue
            # This is a different fixture; same-compiler evidence is never a
            # hash match to the format image above.
            same = bool(chosen and proof["compiler_sha256"] == chosen["sha256"])
            image = verify(proof["image"], proof["image_sha256"]) if proof.get("image") else None
            result = proof.get("result")
            if result:
                for stream in ("stdout", "stderr"):
                    verify(result[stream], result[stream + "_sha256"])
            notes.append(dict(source="M05", scope=proof["scope"], same_compiler=same, status=proof["status"],
                              reference=identity(a.m05_oracle), distinct_fixture=True,
                              image=image, compiler_sha256=proof["compiler_sha256"]))
        if target in docs.get("target_lanes", {}):
            lane = docs["target_lanes"][target]
            notes.append(dict(source="M06", scope=lane["environment"], distinct_fixture=True,
                              same_compiler=bool(chosen and lane["compiler"]["sha256"] == chosen["sha256"]),
                              passing_fixture_rows=lane["pass"], compiler_sha256=lane["compiler"]["sha256"],
                              reference=identity(a.m06_matrix)))
        if ffi and target == "linux":
            need(ffi["pass_all"] and len(ffi["cases"]) > 0, "x64 FFI suite failed or empty")
            stages["link/loader"] = dict(status="NATIVE_WSL2_C_ABI_SUBSET",
                                         scope=ffi["scope"], independent_gcc_cases=len(ffi["cases"]),
                                         same_compiler=(ffi["compiler_sha256"] == chosen["sha256"]),
                                         receipt=identity(a.x64_ffi))
            stages["security/privacy"] = dict(status="NATIVE_RELRO_FIXTURE_ONLY",
                                              receipt=identity(a.x64_ffi))
        if target in shared:
            s = shared[target]
            if s["status"] == "PASS":
                stages["link/loader"]["shared_object_probe"] = s
                if target == "linux/arm64-shared-object":
                    stages["emulator/guest"] = dict(status="GUEST_C_ABI_SUBSET", note=s)
                stages["failure paths"]["shared_object_refusals"] = dict(
                    count=s["negative"], scope="invalid artifact and nonexistent export",
                    evidence=s["receipt"])
            else:
                stages["link/loader"]["failed_shared_object_probe"] = s
        observations.append(dict(target=target, plan_row=spec, parent_obligations=["M00", "M09", "M30"],
                                 baseline_status=entry["acceptance_status"], required_stages=stages,
                                 independent_prior_scopes=notes,
                                 feature_cells=[dict(feature=f, source_cases=features["feature_cases"][f],
                                                     status="COMPLETE_FEATURE_QUALIFICATION_OPEN")
                                                for f in required_cells],
                                 final_acceptance=False, remaining_reproduction=replay(target)))
    discovery = []
    for name in additional:
        inherited = initial["target:" + name]
        discovery.append(dict(category=name, registration=inherited["registration"],
                              status="DISCOVERY_OPEN", exact_plan=inherited["required_behavior_and_acceptance"],
                              remaining_reproduction=DISCOVERY[name]))
    report = {"id": "M09", "plan": identity(a.target_plan), "m00_support": identity(a.initial_support),
              "format_receipt": identity(a.formats), "resource_observations": identity(a.resource_inventory) if a.resource_inventory else None,
              "feature_contract": identity(required), "registered_target_count": len(observations),
              "feature_cells": len(observations) * len(required_cells), "discovery_categories": discovery,
              "format_counts": fm["counts"], "complete_native_target_qualification": False,
              "status": "PARTIAL_EVIDENCE", "open_dependencies": ["M01 native", "M05 second host and native", "M07 final release gates"],
              "targets": observations,
              "retained_scope": "Per-fixture and hash-specific only. Distinct loader, guest, native and format rows do not substitute for each other. The Windows and native-target rows require final-source release receipts."}
    a.output.write_text(json.dumps(report, indent=2) + "\n")
    print(f'{len(observations)} registered targets, {len(discovery)} discoveries, {report["feature_cells"]} visible feature cells; {report["status"]}')


if __name__ == "__main__":
    main()
