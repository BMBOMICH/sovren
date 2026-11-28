#!/usr/bin/env python3
"""Publish three exact-input, CPU-0-pinned foreign-kernel qualification runs."""
import argparse
import copy
import datetime
import hashlib
import json
import platform
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[2]
BASE = Path("tools/fast/evidence")
DATE = "2026-11-28"
TARGETS = ("freebsd", "openbsd", "netbsd", "dragonfly", "haiku", "redox", "illumos", "serenityos")
COUNTERS = ("drivers", "built", "reproducible", "correct_output", "correct_self", "repaired")


def sha(path):
    with Path(path).open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def write(path, value):
    Path(path).write_text(json.dumps(value, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True)
    args = parser.parse_args()
    work = args.work.resolve()
    invocation = read(work / "final-invocation.json")
    assert invocation["cpu_pin"] == [0]
    assert invocation["command"][:3] == ["taskset", "-c", "0"]
    assert len(invocation["completed_runs"]) == 3
    reports = [read(work / ("gate-final-" + str(n) + ".json")) for n in (1, 2, 3)]
    sys.path.insert(0, str(ROOT / "tests/gates"))
    from driver_repair_gate import FIXTURES, source_identity
    identity = source_identity(ROOT)
    for run, report in zip(invocation["completed_runs"], reports):
        assert run["exit_code"] == 0
        assert all(report[k] == 8 for k in COUNTERS)
        assert report["sources_unchanged_during_checks"]
        assert report["source_dependencies"] == identity
        assert report["bootstrap_sha256"] == sha(ROOT / "compilers/linux/compiler")
        assert {row["id"] for row in report["records"]} == {"operating-systems/" + t for t in TARGETS}
    folder = ROOT / BASE / ("R18-" + DATE)
    folder.mkdir(exist_ok=True)
    destination = ROOT / BASE / ("R18-" + DATE + ".json")
    historical = folder / "historical-pre-repair.json"
    if not historical.exists():
        shutil.copyfile(destination, historical)
    run_ids = []
    runs = []
    for n, (run, report) in enumerate(zip(invocation["completed_runs"], reports), 1):
        run_id = "local-r18-" + DATE.replace("-", "") + "-" + str(int(report["records"][0]["guest"]["started_unix"])) + "-" + str(n)
        run_ids.append(run_id)
        for extension in ("json", "log"):
            shutil.copyfile(work / ("gate-final-" + str(n) + "." + extension), folder / ("gate-" + str(n) + "." + extension))
        artifact = (BASE / folder.name / ("gate-" + str(n) + ".json")).as_posix()
        runs.append(dict(run=n, run_id=run_id, exit_code=run["exit_code"],
                         elapsed_seconds=run["elapsed_seconds"], counts={k: report[k] for k in COUNTERS},
                         artifact_path=artifact, sha256=sha(ROOT / artifact)))
    write(folder / "invocation.json", invocation)
    failures = []
    failed = work / "gate-storage-failed-2.json"
    if failed.exists():
        shutil.copyfile(failed, folder / "storage-exhaustion-attempt.json")
        shutil.copyfile(failed.with_suffix(".log"), folder / "storage-exhaustion-attempt.log")
        failures.append(dict(artifact_path=(BASE / folder.name / "storage-exhaustion-attempt.json").as_posix(),
                             cause="Redox diagnostic filesystem was 99% full; curl could not write the fresh payload. Not a qualifying run. Repeated using a fresh overlay of the identical pinned base."))
    targets = []
    registry = read(ROOT / "compilers/registry.json")
    by_id = {entry["id"]: entry for entry in registry["entries"]}
    for target in TARGETS:
        ident = "operating-systems/" + target
        samples = [next(row for row in report["records"] if row["id"] == ident) for report in reports]
        source = ROOT / samples[0]["source"]
        driver = source.with_name("compiler")
        assert all(row["source_sha256"] == sha(source) for row in samples)
        assert all(row["driver"]["sha256"] == sha(driver) for row in samples)
        assert all(row["guest"]["runtime_sha256"] == sha(source.with_name("rt.sov")) for row in samples)
        assert all(row["guest"]["output_correct"] and row["guest"]["self_correct"] and row["guest"]["fixed_point"] for row in samples)
        assert len({row["guest"]["generations"]["a"] for row in samples}) == 1
        assert all(len({next(f["a"]["sha256"] for f in row["guest"]["fixtures"] if f["case"] == name) for row in samples}) == 1 for name in FIXTURES)
        assert all(len(set(row["guest"]["generations"].values())) == 1 for row in samples)
        entry = by_id[ident]
        native = ROOT / entry["native_executable"]
        assert sha(native) == samples[0]["guest"]["generations"]["a"]
        receipt = work / "builds" / ("final-" + target + ".json")
        shutil.copyfile(receipt, folder / ("build-" + target + ".json"))
        targets.append(dict(id=ident, emit=True, load=True, execute=True, native_verified=True,
                            physical_hardware_verified=False, sample_count=3, run_ids=run_ids,
                            source_sha256=sha(source), runtime_sha256=sha(source.with_name("rt.sov")),
                            driver_sha256=sha(driver), native_executable=entry["native_executable"],
                            native_executable_sha256=sha(native), kernel=samples[0]["guest"]["kernel"],
                            proving_lane="qemu-full-system-" + target + "-x86_64-kvm",
                            fixtures={name:dict(source_sha256=hashlib.sha256(text.encode()).hexdigest(),
                                                 stdout=out, exit_code=rc) for name, (text, out, rc) in FIXTURES.items()},
                            fixture_image_sha256={f["case"]:f["a"]["sha256"] for f in samples[0]["guest"]["fixtures"]},
                            generations=[row["guest"]["generations"] for row in samples],
                            provenance=samples[0]["guest"]["provenance"]))
    cpu = next((line.split(":", 1)[1].strip() for line in Path("/proc/cpuinfo").read_text().splitlines() if line.startswith("model name")), "unknown")
    summary = dict(schema=2, item="R18", date=DATE, status="PASS_8_OF_8_TARGET_KERNELS",
                   source_base=invocation["source_base"], cpu_pin=[0], sample_count=3,
                   command=invocation["command"], compiler_sha256=reports[0]["bootstrap_sha256"],
                   source_dependencies=identity, counts=dict(drivers=8, built=8, reproducible=8,
                   emit=8, load=8, execute=8, native_verified=8, correct_output=8, correct_self=8, repaired=8),
                   host=dict(system=platform.system(), release=platform.release(), machine=platform.machine(), cpu_model=cpu),
                   qemu_version=invocation["qemu_version"], run_ids=run_ids, runs=runs, targets=targets,
                   registry_sha256=sha(ROOT / "compilers/registry.json"),
                   clean_elf="Every fixture and native compiler image passed readelf -l -W with empty stderr before real-kernel execution.",
                   scope="Four exact fixtures from A and again from native C, exact stdout/empty stderr/exit codes, returned input-image hashes, and byte-identical native compiler A=B=C on each real target kernel under full-system QEMU. CPU 0 pins the host gate; each VM has one vCPU.",
                   limitations=["Physical native hardware is not qualified.", "This gate does not certify complete language, ABI, security or thread parity.",
                                "Foreign runtimes use process-local TLS; native thread spawning and Linux BPF installation remain unsupported.",
                                "Redox native compiler jobs use absolute kernel paths; relative raw-syscall path resolution is not qualified."],
                   historical_evidence=(BASE / folder.name / historical.name).as_posix(), failed_attempts=failures,
                   ci=dict(status="not_dispatched", conclusion="not_completed"),
                   generated_at=datetime.datetime.now(datetime.timezone.utc).isoformat())
    files = ["tests/gates/driver_repair_gate.py", "tools/verification/foreign_guest.py",
             "tools/verification/guest_fixture.py", "tools/verification/guest_fixture.sh",
             "tools/verification/serenity_native_ci.py", "tools/verification/redox_native_ci.py", "tools/fast/build_foreign.py",
             "tools/fast/foreign_source_safety.py", "tools/verification/r18_evidence.py"]
    summary["verification_code_sha256"] = {path:sha(ROOT/path) for path in files}
    write(destination, summary)
    matrix_path = ROOT / BASE / ("R21-" + DATE + ".json")
    matrix = read(matrix_path)
    before = copy.deepcopy(matrix)
    replacements = {row["id"]: row for row in targets}
    for row in matrix["rows"]:
        if row["id"] not in replacements:
            continue
        proof = replacements[row["id"]]
        row.update(emit=True, load=True, execute=True, native_verified=True,
                   driver_sha256=proof["driver_sha256"], compiler_source_sha256=proof["source_sha256"],
                   source_sha256=proof["fixtures"]["call"]["source_sha256"],
                   image_sha256=proof["fixture_image_sha256"]["call"],
                   native_image_sha256=proof["native_executable_sha256"],
                   fixture="tests/gates/driver_repair_gate.py::FIXTURES.call",
                   proving_lane=proof["proving_lane"], run_id="; ".join(run_ids),
                   evidence=[destination.relative_to(ROOT).as_posix()]+[run["artifact_path"] for run in runs],
                   emit_run_id="; ".join(run_ids), load_run_id="; ".join(run_ids),
                   execute_run_id="; ".join(run_ids), native_run_id="; ".join(run_ids),
                   load_scope="Real target-kernel ELF loader under full-system QEMU: "+proof["kernel"],
                   execute_scope="Three fresh pinned runs; four exact A fixtures and four C fixtures per run",
                   native_scope="Native target-kernel/ABI compiler execution under QEMU, A=B=C in all three runs; physical hardware unverified",
                   limitation="Four-fixture and self-host qualification; full-language/ABI/security/thread parity is not certified",
                   emit_status="passed", load_status="passed", execute_status="passed", native_status="passed",
                   physical_hardware_verified=False, ci_run_id="not_dispatched", ci_status="not_dispatched", ci_conclusion="not_completed")
    assert len(matrix["rows"]) == 39
    for old, new in zip(before["rows"], matrix["rows"]):
        if old["id"] not in replacements:
            assert old == new, old["id"]
    matrix["counts"] = {key:sum(row[key] for row in matrix["rows"]) for key in ("emit","load","execute","native_verified")}
    assert matrix["counts"] == dict(emit=39, load=24, execute=15, native_verified=10)
    matrix["r18_update"] = dict(source_base=invocation["source_base"], run_ids=run_ids,
                                updated_ids=list(replacements), previous_counts=before["counts"],
                                scope="Only these eight rows were rerun. Other rows retain their original measured input snapshots.",
                                evidence=destination.relative_to(ROOT).as_posix())
    matrix.setdefault("historical_registry_sha256", matrix["registry_sha256"])
    matrix["registry_sha256"] = summary["registry_sha256"]
    matrix["generated_at"] = summary["generated_at"]
    matrix["r18_refresh_generator_sha256"] = sha(Path(__file__))
    for path in [destination.relative_to(ROOT).as_posix()]+[run["artifact_path"] for run in runs]:
        matrix["evidence_hashes"][path] = sha(ROOT/path)
    write(matrix_path, matrix)
    print(json.dumps(dict(status=summary["status"], runs=runs, matrix_counts=matrix["counts"]), indent=2))


if __name__ == "__main__":
    main()
