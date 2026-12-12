#!/usr/bin/env python3
"""Capture source-bound edge profiles and validate automatic compiler feedback."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import statistics
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/fast"))
MAGIC = b"SVPGO01\n"
HEADER = 96
ROW = 32
MAX_ROWS = 96


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def timed(command, *, cwd, env, data=None, timeout=60):
    start = time.perf_counter_ns()
    proc = subprocess.run(list(map(str, command)), cwd=cwd, env=env, input=data,
                          capture_output=True, timeout=timeout, check=False)
    return proc, time.perf_counter_ns() - start


def profile_tail(stderr: bytes, source_hash: bytes | None = None):
    at = stderr.rfind(MAGIC)
    if at < 0:
        raise ValueError("instrumented process did not emit a profile")
    data = stderr[at:]
    if len(data) < HEADER or data[:8] != MAGIC:
        raise ValueError("truncated profile header")
    version, source_bytes, count = (int.from_bytes(data[i:i + 8], "little")
                                    for i in (8, 16, 24))
    if version != 1 or count < 1 or count > MAX_ROWS or len(data) != HEADER + count * ROW:
        raise ValueError("invalid profile version, row count, or length")
    if (source_hash is not None and data[32:64] != source_hash) or source_bytes <= 0:
        raise ValueError("profile does not match source identity")
    if int.from_bytes(data[72:80], "little") != 1 or int.from_bytes(data[80:88], "little") != MAX_ROWS or int.from_bytes(data[88:96], "little") != 1:
        raise ValueError("profile compatibility fields do not match")
    return stderr[:at], data


def merge_profiles(profiles):
    first = bytearray(profiles[0])
    count = int.from_bytes(first[24:32], "little")
    for data in profiles:
        if data[:24] != first[:24] or data[32:96] != first[32:96]:
            raise ValueError("training profile provenance mismatch")
        if int.from_bytes(data[24:32], "little") != count or len(data) != HEADER + count * ROW:
            raise ValueError("training counter populations differ")
    previous = []
    for i in range(count):
        at = HEADER + i * ROW
        desc = (int.from_bytes(first[at:at + 8], "little"),
                int.from_bytes(first[at + 8:at + 16], "little"))
        if desc[0] < 1 or desc[1] != i:
            raise ValueError("invalid profile edge identity")
        fall = taken = 0
        for data in profiles:
            if data[at:at + 16] != first[at:at + 16]:
                raise ValueError("edge identity differs between training runs")
            fall += int.from_bytes(data[at + 16:at + 24], "little")
            taken += int.from_bytes(data[at + 24:at + 32], "little")
            if fall > 1_000_000_000_000 or taken > 1_000_000_000_000:
                raise ValueError("merged edge count exceeds profile budget")
        first[at + 16:at + 24] = fall.to_bytes(8, "little")
        first[at + 24:at + 32] = taken.to_bytes(8, "little")
        previous.append(dict(owner=desc[0], index=desc[1], fallthrough=fall, taken=taken))
    return bytes(first), previous


def compile_image(compiler, source, image, cwd, *, capture=False):
    env = dict(os.environ, TMPDIR="/tmp")
    if capture:
        env["SOVREN_PGO_CAPTURE"] = "1"
    else:
        env.pop("SOVREN_PGO_CAPTURE", None)
    timing = cwd / (image.name + ".time")
    command = ["/usr/bin/time", "-f", "%e %M", "-o", timing,
               compiler, source, "-o", image]
    proc, wall = timed(command, cwd=cwd, env=env)
    if proc.returncode or not image.is_file():
        raise RuntimeError(("compiler failed", proc.returncode, proc.stderr[-1000:]))
    elapsed, rss = timing.read_text().split()
    return proc, dict(wall_ns=wall, elapsed_seconds=float(elapsed), peak_rss_KiB=int(rss),
                       image_bytes=image.stat().st_size, image_sha256=sha(image.read_bytes()))


def process_tree_rss_kib(pid):
    pending, seen, total = [pid], set(), 0
    while pending:
        current = pending.pop()
        if current in seen:
            continue
        seen.add(current)
        try:
            for row in Path(f"/proc/{current}/status").read_text().splitlines():
                if row.startswith("VmRSS:"):
                    total += int(row.split()[1])
                    break
            children = Path(f"/proc/{current}/task/{current}/children").read_text().split()
            pending.extend(map(int, children))
        except (FileNotFoundError, ProcessLookupError, PermissionError, ValueError):
            continue
    return total


def compile_feedback_bounded(compiler, source, image, cwd, *, capture=False,
                             wall_limit_ms=250, rss_limit_kib=65536):
    env = dict(os.environ, TMPDIR="/tmp")
    if capture:
        env["SOVREN_PGO_CAPTURE"] = "1"
    else:
        env.pop("SOVREN_PGO_CAPTURE", None)
    timing = cwd / (image.name + ".time")
    command = [compiler, source, "-o", image]
    start = time.perf_counter_ns()
    proc = subprocess.Popen(list(map(str, command)), cwd=cwd, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            start_new_session=True)
    reason = ""
    stdout = stderr = b""
    deadline = start + wall_limit_ms * 1_000_000
    peak_rss = 0
    while True:
        rss = process_tree_rss_kib(proc.pid)
        peak_rss = max(peak_rss, rss)
        if rss > rss_limit_kib:
            reason = "process-tree RSS exceeded budget"
            os.killpg(proc.pid, signal.SIGKILL)
        remaining = deadline - time.perf_counter_ns()
        if remaining <= 0 and proc.poll() is None:
            reason = "compile wall time exceeded budget"
            os.killpg(proc.pid, signal.SIGKILL)
        try:
            stdout, stderr = proc.communicate(timeout=min(0.004, max(0.001, remaining / 1e9)))
            break
        except subprocess.TimeoutExpired:
            if reason:
                stdout, stderr = proc.communicate()
                break
    wall = time.perf_counter_ns() - start
    measured_rss = peak_rss
    elapsed = wall / 1_000_000_000
    if reason:
        image.unlink(missing_ok=True)
        return subprocess.CompletedProcess(command, proc.returncode, stdout, stderr), dict(
            wall_ns=wall, elapsed_seconds=elapsed, peak_rss_KiB=measured_rss,
            image_bytes=0, image_sha256="", budget_reason=reason, budgets_passed=False)
    if proc.returncode or not image.is_file():
        return subprocess.CompletedProcess(command, proc.returncode, stdout, stderr), dict(
            wall_ns=wall, elapsed_seconds=elapsed, peak_rss_KiB=measured_rss,
            image_bytes=0, image_sha256="", budget_reason="compiler failed", budgets_passed=False)
    return subprocess.CompletedProcess(command, proc.returncode, stdout, stderr), dict(
        wall_ns=wall, elapsed_seconds=elapsed, peak_rss_KiB=measured_rss,
        image_bytes=image.stat().st_size, image_sha256=sha(image.read_bytes()), budgets_passed=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--train-input", type=Path, action="append", default=[])
    parser.add_argument("--heldout-input", type=Path, action="append", default=[])
    parser.add_argument("--repeat", type=int, default=3)
    args = parser.parse_args()
    compiler, source = args.compiler.resolve(strict=True), args.source.resolve(strict=True)
    if not args.output.is_absolute() or not str(args.output).startswith(("/tmp/", "/var/tmp/")):
        parser.error("output must be under /tmp or /var/tmp")
    if args.repeat < 3 or not args.train_input or not args.heldout_input:
        parser.error("supply at least one training input, one held-out input, and repeat >= 3")
    training_ids = {sha(path.read_bytes()) for path in args.train_input}
    heldout_ids = {sha(path.read_bytes()) for path in args.heldout_input}
    if len(training_ids) != len(args.train_input) or len(heldout_ids) != len(args.heldout_input):
        parser.error("training and held-out inputs must each be unique")
    if training_ids & heldout_ids:
        parser.error("training inputs must be disjoint from held-out inputs")
    for path in [*args.train_input, *args.heldout_input]:
        if not path.is_file():
            parser.error("missing case input: " + str(path))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    report = dict(schema=1, item="M19", compiler_sha256=sha(compiler.read_bytes()),
                  source_sha256=sha(source.read_bytes()), trained=False, rows=[], passed=False,
                  budgets=dict(compile_wall_ms_max=250, compile_rss_KiB_max=65536,
                               code_growth_ratio_max=1.25, code_growth_allowance_bytes=4096),
                  method="source-bound 96-edge counter sidecar; profiles merged with saturating budget checks; held-out process output/exit parity")
    with tempfile.TemporaryDirectory(prefix="sov-pgo-", dir="/tmp") as td:
        temp = Path(td)
        staged = temp / source.name
        staged.write_bytes(source.read_bytes())
        from source_dependencies import stage_relative_includes
        stage_relative_includes(source, temp)
        source_hash = bytes.fromhex(report["source_sha256"])
        base_image = temp / "baseline"
        base_build, baseline = compile_feedback_bounded(compiler, staged, base_image, temp)
        if not baseline.get("budgets_passed"):
            raise RuntimeError("baseline compiler exceeded the enforced wall/RSS budget")
        instrumented = temp / "instrumented"
        capture_build, capture_meta = compile_feedback_bounded(compiler, staged, instrumented,
                                                                temp, capture=True)
        if not capture_meta.get("budgets_passed") or capture_meta["image_bytes"] > baseline["image_bytes"] * 1.25 + 4096:
            raise RuntimeError("baseline or instrumented compile exceeded a declared resource budget")
        profiles, training = [], []
        for index, path in enumerate(args.train_input):
            payload = path.read_bytes()
            base_run, _ = timed([base_image], cwd=temp, env=dict(os.environ, TMPDIR="/tmp"), data=payload)
            captured, _ = timed([instrumented], cwd=temp, env=dict(os.environ, TMPDIR="/tmp"), data=payload)
            ordinary_stderr, profile = profile_tail(captured.stderr)
            if (base_run.returncode, base_run.stdout, base_run.stderr) != (captured.returncode, captured.stdout, ordinary_stderr):
                raise RuntimeError("instrumentation changed training behavior")
            profiles.append(profile)
            training.append(dict(index=index, input_sha256=sha(payload), returncode=captured.returncode,
                                 stdout_sha256=sha(captured.stdout), stderr_sha256=sha(ordinary_stderr),
                                 profile_sha256=sha(profile)))
        merged, edges = merge_profiles(profiles)
        sidecar = Path(str(staged) + ".sovprof")
        sidecar.write_bytes(merged)
        feedback_image = temp / "feedback"
        profile_build, feedback = compile_feedback_bounded(compiler, staged, feedback_image, temp)
        growth_ok = (feedback.get("image_bytes", 0) <= baseline["image_bytes"] * 1.25 + 4096)
        if not feedback.get("budgets_passed") or not growth_ok:
            fallback_reason = feedback.get("budget_reason", "code growth exceeded budget")
            shutil.copy2(base_image, feedback_image)
            feedback = dict(**baseline, pgo_fallback=True, fallback_reason=fallback_reason,
                            budgets_passed=True)
        else:
            feedback["pgo_fallback"] = False
            feedback["budgets_passed"] = True
        stale_source = temp / "stale.sov"
        stale_source.write_bytes(staged.read_bytes() + b"\n# different source identity\n")
        stale_sidecar = Path(str(stale_source) + ".sovprof")
        stale_sidecar.write_bytes(merged)
        _, stale_profile_image = compile_image(compiler, stale_source, temp / "stale-profile", temp)
        stale_sidecar.unlink()
        _, stale_plain_image = compile_image(compiler, stale_source, temp / "stale-plain", temp)
        stale_profile_ignored = stale_profile_image["image_sha256"] == stale_plain_image["image_sha256"]
        corrupt_source = temp / "corrupt.sov"
        corrupt_source.write_bytes(staged.read_bytes())
        corrupt_sidecar = Path(str(corrupt_source) + ".sovprof")
        corrupted = bytearray(merged)
        corrupted[HEADER:HEADER + 8] = ((1 << 64) - 1).to_bytes(8, "little")
        corrupt_sidecar.write_bytes(corrupted)
        _, corrupt_profile_image = compile_image(compiler, corrupt_source, temp / "corrupt-profile", temp)
        corrupt_sidecar.unlink()
        _, corrupt_plain_image = compile_image(compiler, corrupt_source, temp / "corrupt-plain", temp)
        corrupt_profile_ignored = corrupt_profile_image["image_sha256"] == corrupt_plain_image["image_sha256"]
        if not stale_profile_ignored or not corrupt_profile_ignored:
            raise RuntimeError("stale or malformed profile did not fall back to the plain compiler path")
        symlink_source = temp / "symlink.sov"
        symlink_source.write_bytes(staged.read_bytes())
        symlink_sidecar = Path(str(symlink_source) + ".sovprof")
        symlink_sidecar.symlink_to(sidecar)
        _, symlink_profile_image = compile_image(compiler, symlink_source, temp / "symlink-profile", temp)
        symlink_sidecar.unlink()
        _, symlink_plain_image = compile_image(compiler, symlink_source, temp / "symlink-plain", temp)
        symlink_profile_ignored = symlink_profile_image["image_sha256"] == symlink_plain_image["image_sha256"]
        fifo_source = temp / "fifo.sov"
        fifo_source.write_bytes(staged.read_bytes())
        fifo_sidecar = Path(str(fifo_source) + ".sovprof")
        os.mkfifo(fifo_sidecar)
        _, fifo_profile_image = compile_image(compiler, fifo_source, temp / "fifo-profile", temp)
        fifo_sidecar.unlink()
        _, fifo_plain_image = compile_image(compiler, fifo_source, temp / "fifo-plain", temp)
        fifo_profile_ignored = fifo_profile_image["image_sha256"] == fifo_plain_image["image_sha256"]
        if not symlink_profile_ignored or not fifo_profile_ignored:
            raise RuntimeError("symlink or FIFO profile did not fall back to the plain compiler path")
        holdout = []
        good = True
        for index, path in enumerate(args.heldout_input):
            payload = path.read_bytes()
            pair = []
            for lane, image in (("baseline", base_image), ("feedback", temp / "feedback")):
                samples = []
                last = None
                for _ in range(args.repeat):
                    proc, wall = timed([image], cwd=temp, env=dict(os.environ, TMPDIR="/tmp"), data=payload)
                    value = (proc.returncode, proc.stdout, proc.stderr)
                    if last is not None and value != last:
                        raise RuntimeError("nondeterministic held-out result")
                    last = value
                    samples.append(wall)
                pair.append(dict(lane=lane, returncode=last[0], stdout_sha256=sha(last[1]),
                                 stderr_sha256=sha(last[2]), samples_ns=samples,
                                 median_ns=statistics.median(samples)))
            equal = pair[0]["returncode"] == pair[1]["returncode"] and pair[0]["stdout_sha256"] == pair[1]["stdout_sha256"] and pair[0]["stderr_sha256"] == pair[1]["stderr_sha256"]
            holdout.append(dict(input_sha256=sha(payload), rows=pair, exact_output_parity=equal))
            good &= equal
        report.update(trained=True, capture_build=capture_meta, baseline_build=baseline,
                      profile_feedback_build=feedback, merged_profile_sha256=sha(merged),
                      expanded_source_sha256=merged[32:64].hex(),
                      profile_rows=edges, training=training, heldout=holdout,
                      profile_path=str(sidecar), sidecar_source_bound=True,
                      pgo_fallback=feedback.get("pgo_fallback", False),
                      pgo_fallback_reason=feedback.get("fallback_reason"),
                      stale_profile_ignored=stale_profile_ignored,
                      malformed_profile_ignored=corrupt_profile_ignored,
                      symlink_profile_ignored=symlink_profile_ignored,
                      fifo_profile_ignored=fifo_profile_ignored,
                      budgets_passed=True, heldout_parity=good,
                      passed=good and len(edges) > 0)
        retained = args.output.with_name(args.output.stem + "-artifacts")
        if retained.exists():
            raise RuntimeError("refusing to overwrite existing PGO evidence: " + str(retained))
        shutil.copytree(temp, retained)
        report.update(retained_artifacts=str(retained),
                      profile_path=str(retained / (source.name + ".sovprof")),
                      baseline_image=str(retained / "baseline"),
                      instrumented_image=str(retained / "instrumented"),
                      feedback_image=str(retained / "feedback"),
                      retained_profile_sha256=sha((retained / (source.name + ".sovprof")).read_bytes()))
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(dict(passed=report["passed"], edges=len(report.get("profile_rows", [])),
                          feedback_build=report.get("profile_feedback_build"), report=str(args.output)), indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
