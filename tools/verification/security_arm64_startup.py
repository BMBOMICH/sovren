#!/usr/bin/env python3
"""Verify ARM64 fail-closed startup on hardware or in a real guest kernel."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import platform
import re
import shutil
import signal
import subprocess
import sys

from arm64_guest import _cap_child, run_guest
from security_arm64 import inspect
from security_common import ROOT

RT = ROOT / "tools/fast/rt_arm64.sov"
EMITTER = ROOT / "tools/fast/native_core_arm64.sov"
LIB_ENTRY = ROOT / "library/sys.sov"
FIXTURE = ROOT / "tools/verification/fixtures/security/arm64_startup_failure.sov"
TRACER = Path(__file__).with_name("arm64_startup_trace.c")
DEFAULT_CORE = ROOT / "compilers/linux/arm64/compiler.arm64"
MAIN_STDOUT = b"SOVREN-M01-MAIN\n1\n2\n-1\n"
DUMPABILITY = ("dumpability", 0, 0)
TLS_MAP = ("tls-map", "positive", 0)
POLICY_MAP = ("policy-map", "positive", 0)
NNP = ("no-new-privs", 0, 0)
INSTALL = ("policy-install", 0, 0)
CLEANUP = ("policy-unmap", 0, 0)
DENIED = ("forbidden", -1, 0)
EXIT79 = ("exit-group-arg", 79, 0)
CASES = {
    "none": ([DUMPABILITY, TLS_MAP, POLICY_MAP, NNP, INSTALL, CLEANUP, DENIED], "exit", 0, 0),
    "dumpability": ([("dumpability", -1, 1), EXIT79], "exit", 79, 1),
    "tls-map": ([DUMPABILITY, ("tls-map", -12, 12), ("exit-group-arg", 78, 0)], "exit", 78, 1),
    "policy-map": ([DUMPABILITY, TLS_MAP, ("policy-map", -12, 12), EXIT79], "exit", 79, 1),
    "no-new-privs": ([DUMPABILITY, TLS_MAP, POLICY_MAP, ("no-new-privs", -1, 1),
                      CLEANUP, EXIT79], "exit", 79, 1),
    "policy-install": ([DUMPABILITY, TLS_MAP, POLICY_MAP, NNP, ("policy-install", -22, 22),
                        CLEANUP, EXIT79], "exit", 79, 1),
    "policy-unmap": ([DUMPABILITY, TLS_MAP, POLICY_MAP, NNP, INSTALL, ("policy-unmap", -22, 22),
                      EXIT79], "exit", 79, 1),
    "blocked-exit": ([DUMPABILITY, TLS_MAP, POLICY_MAP, NNP, ("policy-install", -22, 22),
                     CLEANUP, EXIT79, ("exit-group", -1, 1)], "signal", signal.SIGTRAP, 2),
}


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def record(out: Path, label: str, command: list[str], row: dict) -> dict:
    streams = {}
    for name in ("stdout", "stderr"):
        path = out / f"{label}.{name}"
        path.write_bytes(row[name])
        streams[name] = dict(file=path.name, bytes=path.stat().st_size, sha256=sha(path))
    return dict(argv=command, status=row["status"], rc=row["rc"], **streams)


def host(command: list[str], timeout: int = 15) -> dict:
    try:
        result = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=timeout,
                                preexec_fn=lambda: _cap_child(1 << 30, 16 << 20))
        return dict(status="exit" if result.returncode >= 0 else "signal",
                    rc=result.returncode, stdout=result.stdout, stderr=result.stderr)
    except subprocess.TimeoutExpired as e:
        return dict(status="timeout", rc=124, stdout=e.stdout or b"", stderr=e.stderr or b"")


def clean(row: dict, stdout: bytes = b"") -> bool:
    return (row["status"], row["rc"], row["stdout"], row["stderr"]) == ("exit", 0, stdout, b"")


def trace_check(name: str, row: dict) -> dict:
    expected, kind, code, injections = CASES[name]
    stderr = row["stderr"].decode("utf-8", errors="replace")
    lines = stderr.splitlines()
    valid = row["rc"] == 0 and row["status"] == "exit"
    expected_stdout = MAIN_STDOUT if name == "none" else b""
    valid &= row["stdout"] == expected_stdout
    valid &= len(lines) == len(expected) + 1
    actual = []
    for lineno, (stage, result, injected) in enumerate(expected):
        line = lines[lineno] if lineno < len(lines) else ""
        if stage == "exit-group-arg":
            valid &= line == f"m01trace exit-group arg {result}"
            actual.append(line)
            continue
        match = re.fullmatch(r"m01trace ([a-z-]+) result (-?[0-9]+) injected ([0-9]+)", line)
        if not match:
            valid = False
            actual.append(line)
            continue
        stage_seen, raw, errno = match[1], int(match[2]), int(match[3])
        valid &= ((stage_seen, errno) == (stage, injected) and
                  (raw > 0 if result == "positive" else raw == result))
        actual.append([stage_seen, raw, errno])
    child_result = lines[-1] if lines else ""
    valid &= child_result == f"m01result {kind} {code} injected {injections}"
    return dict(passed=valid, expected_trace=expected, seen=actual, child_result=child_result,
                expected_termination=dict(kind=kind, status=code, injections=injections),
                main_reached=b"SOVREN-M01-MAIN" in row["stdout"])


def qualify(mode: str, compiler: Path, out: Path, kernel: Path | None) -> dict:
    out.mkdir(parents=True, exist_ok=False)
    compiler = compiler.resolve(strict=True)
    native = mode == "native"
    harness_cc = shutil.which("cc" if native else "aarch64-linux-gnu-gcc")
    if not harness_cc:
        raise ValueError("required C compiler not found")
    consulted = [RT, EMITTER, LIB_ENTRY, FIXTURE, TRACER, compiler]
    pins = {str(p): sha(p) for p in consulted}
    checks = {}
    report = dict(
        schema=1, mode=mode, native_kernel_qualified=False, passed=False,
        source_revision=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT).decode().strip(),
        diff_sha256=hashlib.sha256(subprocess.check_output(
            ["git", "diff", "--binary", "HEAD", "--"], cwd=ROOT)).hexdigest(),
        host=dict(system=platform.system(), architecture=platform.machine(), kernel=platform.release()),
        source_inputs=pins, harness_compiler_sha256=sha(Path(harness_cc)),
        execution_context=("native AArch64 Linux as supplied by the runner" if native else
                           "AArch64 Linux guest on QEMU TCG; not native hardware"),
        checks=checks,
    )
    tracer = out / "tracer"
    image = out / "fixture"
    raw_report = out / "result.json"
    tracer_build = [harness_cc, "-Os", "-static", "-s", "-Wall", "-Wextra", "-Werror",
                    str(TRACER), "-o", str(tracer)]
    try:
        built = host(tracer_build, timeout=30)
        checks["build_tracer"] = dict(record(out, "build-tracer", tracer_build, built),
                                      passed=clean(built) and tracer.is_file())
        if not checks["build_tracer"]["passed"]:
            return report
        report["tracer_sha256"] = sha(tracer)
        labels = ["compile", "successful_untraced", *CASES]
        if native:
            commands = [[str(compiler), str(FIXTURE), "-o", str(image)], [str(image)],
                        *[[str(tracer), name, str(image)] for name in CASES]]
            rows = [host(commands[0])]
            if clean(rows[0]) and image.is_file():
                rows.extend(map(host, commands[1:]))
        else:
            inputs = {str(p.relative_to(ROOT)): p for p in (RT, LIB_ENTRY, FIXTURE)}
            inputs["tracer"] = tracer
            compiler_name = "compiler"
            if compiler == DEFAULT_CORE:
                compiler_name = str(DEFAULT_CORE.relative_to(ROOT))
            inputs[compiler_name] = compiler
            job_fixture = str(FIXTURE.relative_to(ROOT))
            commands = [[f"/job/{compiler_name}", job_fixture, "-o", "fixture"], ["/job/fixture"],
                        *[["/job/tracer", name, "/job/fixture"] for name in CASES]]
            rows, artifacts = run_guest(kernel=kernel, inputs=inputs, commands=commands,
                                        exports=["fixture"], evidence=out / "guest")
            if artifacts[0] is not None:
                image.write_bytes(artifacts[0])
                image.chmod(0o755)
            report["guest_runner_sha256"] = sha(out / "guest/runner.json")
        for name, command, row in zip(labels, commands, rows):
            checks[name] = record(out, name, command, row)
        checks["compile"]["passed"] = clean(rows[0]) and image.is_file() and image.stat().st_size > 0
        if not checks["compile"]["passed"]:
            return report
        report["image"] = inspect(image)
        checks["successful_untraced"]["passed"] = clean(rows[1], MAIN_STDOUT)
        for name, row in zip(CASES, rows[2:]):
            checks[name].update(trace_check(name, row))
        report["input_drift"] = any(sha(Path(path)) != expected for path, expected in pins.items())
        report["passed"] = (not report["input_drift"] and len(rows) == len(labels)
                            and all(row["passed"] for row in checks.values()))
        report["native_kernel_qualified"] = native and report["passed"]
        return report
    except (OSError, ValueError, AssertionError, subprocess.SubprocessError) as e:
        report["error"] = repr(e)
        return report
    finally:
        raw_report.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mode", choices=["native", "guest"], required=True)
    p.add_argument("--compiler", type=Path, default=DEFAULT_CORE,
                   help="exact standalone AArch64 compiler executable to validate")
    p.add_argument("--kernel", type=Path, help="boot image required with --mode guest")
    p.add_argument("--evidence", type=Path, required=True)
    a = p.parse_args()
    if a.mode == "native" and (platform.system() != "Linux" or platform.machine() not in ("aarch64", "arm64")):
        p.error("native mode requires Linux AArch64")
    if a.mode == "guest" and (a.kernel is None or not a.kernel.is_file()):
        p.error("guest mode requires an explicit Linux AArch64 boot image")
    result = qualify(a.mode, a.compiler, a.evidence.resolve(), a.kernel)
    checks = result["checks"]
    print(json.dumps(dict(passed=result["passed"], mode=a.mode,
                          passing_checks=sum(bool(r.get("passed")) for r in checks.values()),
                          observed_checks=len(checks), report=str(a.evidence / "result.json"))))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
