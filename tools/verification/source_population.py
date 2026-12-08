#!/usr/bin/env python3
"""Compile and classify the complete retained tests/**/*.sov population."""
from __future__ import annotations
import argparse
import collections
import json
from pathlib import Path
import shlex
import tempfile
from common import ROOT, constrain, pins, report, run, sha

MANIFEST = ROOT / "tools/verification/fixtures/source-population.json"


def inventory():
    return sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / "tests").rglob("*.sov"))



def fuzzer_controls(compiler, runner, scratch):
    source = scratch / "fuzzer-controls.sov"
    source.write_text(r"""use fuzzlib
main:
    unsafe:
        print fz_try("main:\n    print 42\n",42)
        print fz_try("main:\n    this is invalid ?!?\n",42)
        print fz_try("main:\n    return 7\n",42)
        print fz_try("main:\n    print 1\n",42)
        print fz_try("main:\n    print \"garbage\"\n",0)
        print fz_try("main:\n    return 0\n",0)
        print fz_try("main:\n    print \"0x\"\n",0)
        print fz_try("main:\n    x: 9223372036854775807\n    print x + 1\n",42)
        print fz_command("exit 0")
        print fz_command("exit 7")
        print fz_command("kill -TERM $$")
""")
    image = scratch / "fuzzer-controls"
    command = [*shlex.split(runner), compiler, source, "-o", image, "--allow-fs"]
    build = run(command)
    execute = run([*shlex.split(runner), image], cwd=scratch) if build["rc"] == 0 else None
    expected = [1, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0]
    decisions = [int(line) for line in execute["stdout"].splitlines() if line in ("0", "1")] if execute else []
    passed = bool(execute and execute["rc"] == 0 and decisions == expected and not execute["stderr"]
                  and execute["stdout"].splitlines().count("MISMATCH") == 4)
    return dict(command=list(map(str, command)), source_sha256=sha(source.read_bytes()),
                build=build, execute=execute, expected_decisions=expected, decisions=decisions, passed=passed,
                scope="Fresh success, stale image/output, compiler refusal, child exit/signal, wrong/empty/nonnumeric output, and checked trap")


def qualify(compiler, runner, scratch, selected=None):
    manifest = json.loads(MANIFEST.read_bytes())
    expected = {r["path"]: r for r in manifest["rows"]}
    current = inventory()
    if len(expected) != len(manifest["rows"]) or sorted(expected) != current:
        raise ValueError("source population changed; explicitly review its inventory and contracts")
    names = current if selected is None else list(selected)
    rows = []
    launcher = scratch / "sovren"
    # The retained fuzzer invokes ./sovren. Its child uses this same compiler
    # and a fresh process for every generated source.
    launcher.write_text("#!/bin/sh\nexec " + shlex.join([*shlex.split(runner), str(compiler)]) + ' "$@"\n')
    launcher.chmod(0o755)
    for index, name in enumerate(names):
        contract = expected[name]
        source = ROOT / name
        digest = sha(source.read_bytes())
        source_ok = digest == contract["source_sha256"]
        image = scratch / "source-image"
        image.unlink(missing_ok=True)
        harness = None
        prefix_ok = True
        if contract.get("prefix_files") or contract.get("suffix"):
            parts = []
            for relative in contract.get("prefix_files", []):
                dependency = ROOT / relative
                prefix_ok = prefix_ok and sha(dependency.read_bytes()) == contract["prefix_sha256"][relative]
                parts.append(dependency.read_text() + "\n")
            parts.extend([source.read_text(), contract.get("suffix", "")])
            harness = scratch / "source-harness.sov"
            harness.write_text("".join(parts))
        command = [*shlex.split(runner), compiler, harness or source, "-o", image, *contract["flags"]]
        build = run(command)
        execution = None
        classification = "unexpected-failure"
        valid = source_ok and prefix_ok
        if build["rc"] == 124:
            classification = "timeout"
            valid = False
        elif contract["classification"] == "intentional-refusal":
            valid = valid and build["rc"] == 2 and not image.exists() and not build["stdout"] and (
                contract["diagnostic"] in build["stderr"])
            if valid:
                classification = "intentional-refusal"
        elif build["rc"] == 0 and image.is_file():
            execution = run([*shlex.split(runner), image], cwd=scratch)
            codes = contract["expect_rc"]
            if not isinstance(codes, list):
                codes = [codes]
            valid = valid and execution["rc"] in codes and (
                execution["stdout"] == contract["stdout"] and execution["stderr"] == contract["stderr"])
            if execution["rc"] == 124:
                classification = "timeout"
                valid = False
            elif valid:
                classification = "pass"
        else:
            valid = False
        controls = None
        if name == "tests/fuzz_run.sov" and valid:
            controls = fuzzer_controls(compiler, runner, scratch)
            valid = valid and controls["passed"]
            if not valid:
                classification = "unexpected-failure"
        row = dict(name=name, source_sha256=digest, source_pinned=source_ok,
                   classification=classification, expected_classification=contract["classification"],
                   contract=contract, command=list(map(str, command)), build=build,
                   harness_sha256=sha(harness.read_bytes()) if harness else None,
                   image_sha256=sha(image.read_bytes()) if image.is_file() else None,
                   execute=execution, fuzzer_controls=controls, passed=valid)
        rows.append(row)
        print(f"{index + 1}/{len(names)} {classification.upper()} {name}", flush=True)
    counts = dict(collections.Counter(r["classification"] for r in rows))
    metadata = dict(current_combined_inventory=len(names), full_current_inventory=len(current),
                    current_root_tests=sum(Path(n).parent.as_posix() == "tests" for n in names),
                    current_exec_workloads=sum(Path(n).parent.as_posix() == "tests/exec" for n in names),
                    classification_counts=counts, executions_with_oracle=sum(r["execute"] is not None for r in rows),
                    manifest_sha256=sha(MANIFEST.read_bytes()),
                    historical_root_test_count=131, historical_population_reconstructed=False,
                    historical_audit="tools/verification/legacy_sources.json",
                    scope="Fresh compile plus output/exit/signal contract, or pinned intentional refusal; no historical execution claim.")
    return rows, len(names), metadata


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--compiler", type=Path, default=ROOT / "compilers/linux/compiler")
    ap.add_argument("--runner", default="")
    ap.add_argument("--shard")
    ap.add_argument("--output", type=Path)
    a = ap.parse_args()
    constrain()
    before = pins()
    selected = inventory()
    if a.shard:
        part, count = map(int, a.shard.split("/"))
        if not 1 <= part <= count:
            ap.error("invalid shard")
        selected = selected[part - 1::count]
    with tempfile.TemporaryDirectory(prefix="sov-source-population-") as td:
        rows, _, metadata = qualify(a.compiler.resolve(), a.runner, Path(td), selected)
    return report("source-population", rows, a.output, before, population_metadata=metadata)


if __name__ == "__main__":
    raise SystemExit(main())
