#!/usr/bin/env python3
"""Run a GCC-compiled value oracle against staged foreign and PE emitters."""
import argparse
import json
from pathlib import Path
import platform
import shutil
import sys

from driver_reproduction import ROOT, TARGETS, regular, run, sha


FIXTURES = ROOT / "tools/fast/fixtures"
CPU_RUNNER = ROOT / "tools/qualification/unicorn_foreign_probe.py"
FLAGS = ("-std=c11", "-O2", "-Wall", "-Wextra", "-Werror")


def execute(args, out, *, cwd=ROOT, seconds=15):
    command, process = run(args, root=cwd, seconds=seconds)
    stdout = out.with_suffix(".stdout")
    stderr = out.with_suffix(".stderr")
    stdout.write_bytes(process.stdout)
    stderr.write_bytes(process.stderr)
    return {"command": command, "rc": process.returncode,
            "stdout": str(stdout), "stdout_sha256": sha(stdout), "stdout_hex": process.stdout.hex(),
            "stderr": str(stderr), "stderr_sha256": sha(stderr), "stderr_hex": process.stderr.hex()}


def comparison(result, oracle):
    return all(result[key] == oracle[key] for key in ("rc", "stdout_hex", "stderr_hex"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidates", type=Path, required=True, help="reproduction artifact directory containing target/1/compiler")
    parser.add_argument("--artifacts", type=Path, required=True, help="new artifact directory (DrvFs for Windows interop)")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--target", action="append", choices=TARGETS)
    parser.add_argument("--runners", type=Path, help="JSON map: target to label and argv prefix (runs supplied image)")
    args = parser.parse_args()
    out = args.artifacts.resolve()
    out.mkdir(parents=True)
    expected = out / "oracle"
    cflags = (*FLAGS, "-fPIE", "-pie")
    cbuild = execute(["gcc", *cflags, FIXTURES / "driver_oracle.c", "-o", expected], out / "oracle-build")
    if cbuild["rc"] or not regular(expected):
        raise ValueError("independent native GCC oracle did not build")
    oracle = execute([expected], out / "oracle-run")
    if oracle["rc"] != 7 or len(bytes.fromhex(oracle["stdout_hex"]).splitlines()) != 18 or oracle["stderr_hex"]:
        raise ValueError("the independent C oracle did not produce its declared 18 results")
    target_list = args.target or TARGETS
    runner_spec = json.loads(args.runners.read_bytes()) if args.runners else {}
    if len(target_list) != len(set(target_list)):
        parser.error("duplicate requested targets")
    negative = out / "malformed.sov"
    negative.write_bytes(b"main:\n    print (1 +\n")
    rows = []
    for target in target_list:
        cc = args.candidates.resolve() / target / "1" / "compiler"
        if not regular(cc):
            rows.append({"target": target, "status": "FAIL", "error": f"missing staged compiler {cc}"})
            continue
        d = out / target
        d.mkdir()
        image = d / ("test.exe" if target == "windows" else "test")
        bad = d / "invalid-output"
        report = {"target": target, "compiler": str(cc), "compiler_sha256": sha(cc),
                  "compile": execute([cc, FIXTURES / "driver_oracle.sov", "-o", image], d / "build"),
                  "negative": execute([cc, negative, "-o", bad], d / "negative")}
        report["negative_passed"] = report["negative"]["rc"] == 2 and not bad.exists()
        if report["compile"]["rc"] or not regular(image) or not report["negative_passed"]:
            report.update(status="FAIL", error="compile output or malformed-input rejection failed")
            rows.append(report); continue
        report["image"] = str(image)
        report["image_sha256"] = sha(image)
        if target in runner_spec:
            runner = runner_spec[target]
            observed = execute([*runner["argv"], image], d / "run")
            report.update(scope=runner["label"], result=observed,
                          status="PASS" if comparison(observed, oracle) else "FAIL")
        elif target == "sovrenos":
            report.update(status="BLOCKED", error="supply a runner for this exact SXE and retain its pinned kernel receipt")
        elif target == "windows":
            gcc = shutil.which("x86_64-w64-mingw32-gcc")
            if not gcc or not str(out).startswith("/mnt/c/"):
                report.update(status="BLOCKED", error="requires mingw-w64 and Windows interop using DrvFs artifact paths")
            else:
                win_oracle = d / "c-oracle.exe"
                win_build = execute([gcc, *FLAGS, "-static", FIXTURES / "driver_oracle.c", "-o", win_oracle], d / "c-oracle-build")
                report["independent_build"] = win_build
                if win_build["rc"] or not regular(win_oracle):
                    report.update(status="FAIL", error="independent Windows C oracle did not build")
                else:
                    observed = execute([image], d / "run", cwd=d)
                    win_expected = execute([win_oracle], d / "c-oracle-run", cwd=d)
                    report.update(scope="Windows kernel through local WSL interop; no dedicated CI receipt",
                                  gcc_sha256=sha(gcc), independent_sha256=sha(win_oracle), independent_result=win_expected,
                                  result=observed, status="PASS" if comparison(observed, win_expected)
                                  and comparison(win_expected, oracle) else "FAIL")
        else:
            observed = execute([sys.executable, "-B", CPU_RUNNER, target, image], d / "run")
            report.update(scope="Unicorn x86-64 with modeled foreign syscall ABI; no target kernel",
                          result=observed, status="PASS" if comparison(observed, oracle) else "FAIL")
        rows.append(report)
    counts = {status: sum(r["status"] == status for r in rows) for status in ("PASS", "FAIL", "BLOCKED")}
    data = {"schema": 1, "kind": "independent-driver-oracle", "host": platform.platform(),
            "fixture_sha256": {name: sha(FIXTURES / name) for name in ("driver_oracle.c", "driver_oracle.sov")},
            "cpu_runner_sha256": sha(CPU_RUNNER), "cpu_abi_sha256": sha(ROOT / "tools/bsd_abi.json"),
            "gcc_sha256": sha(shutil.which("gcc")), "native_oracle": oracle, "native_oracle_sha256": sha(expected),
            "native_oracle_build": cbuild, "rows": rows, "counts": counts,
            "pass_all": bool(rows) and len(rows) == len(target_list) and counts["PASS"] == len(target_list),
            "full_native_qualification": False}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(data, indent=2) + "\n")
    print(json.dumps(counts))
    return 0 if data["pass_all"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
