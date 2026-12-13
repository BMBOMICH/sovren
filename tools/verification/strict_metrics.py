#!/usr/bin/env python3
"""Apply release acceptance thresholds to fresh, exact-workload measurements.

The measured child must produce a new report in this invocation's temporary
directory. Historical evidence and a successful measurement process alone
cannot qualify a performance target.
"""
import argparse
import json
import math
from pathlib import Path
import sys
import tempfile

from common import ROOT, constrain, pins, report, run, sha

INTEGER = ("lcg", "fnv", "fib", "tak", "bintrees18", "sortqs", "findscan",
           "dict100k", "divbench", "loopsum", "alloc", "strcat", "io")
PROFILES = tuple("integer-" + n for n in INTEGER) + (
    "canonical-matmul256", "canonical-math1000", "gemm", "stencil",
    "memory-8m", "memory-64m", "loop-fpdot", "loop-array_sum",
    "domain-inventory", "cfi-hardware")


def number(value, limit):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and 0 < value <= limit


def command(profile, target):
    base = [sys.executable, "-B", "tools/fast/"]
    def tool(name, *args):
        return [*base[:2], base[2] + name + ".py", *args, "--output", str(target)]
    if profile.startswith("integer-"):
        return tool("c3_audit", "--only", profile[8:], "--repeat", "3", "--baseline", "compilers/linux/compiler.old-cport")
    if profile.startswith("canonical-"):
        return tool("canonical_roofline", "--only", profile[10:], "--repeat", "3")
    if profile in ("gemm", "stencil"):
        return tool(profile + "_roofline", "--repeat", "3")
    if profile.startswith("memory-"):
        size, operations = (8388608, 32) if profile == "memory-8m" else (67108864, 1)
        return tool("memory_roofline", "--repeat", "3", "--bytes", str(size), "--operations", str(operations))
    if profile.startswith("loop-"):
        return tool("loop_bench", "--only", profile[5:], "--repeat", "3")
    if profile == "domain-inventory":
        raise ValueError("domain inventory requires same-sweep aggregation")
    if profile == "cfi-hardware":
        return tool("cfi_hardware")
    raise ValueError(profile)


def verdict(profile, data):
    rows = []
    def add(name, passed, **details):
        rows.append(dict(name=name, passed=bool(passed), **details))
    if profile == "cfi-hardware":
        emulated = data.get("emulated") or {}
        checks = emulated.get("checks") or []
        inventory = {(name, enabled) for name in ("ibt-valid", "ibt-missing-pad", "shstk-valid", "shstk-corrupt-return")
                     for enabled in (False, True)}
        qualified = (emulated.get("mode") == "emulated" and emulated.get("passed") is True
                     and emulated.get("emulated_ibt_enforced") is True
                     and emulated.get("emulated_shstk_enforced") is True
                     and len(checks) == 8
                     and {(row.get("name"), row.get("enforcement_enabled")) for row in checks} == inventory
                     and all(row.get("passed") is True for row in checks))
        # Architectural emulation is useful evidence, but cannot discharge a
        # profile explicitly requesting native hardware enforcement.
        native = (data.get("hardware_ibt_enforced") is True and
                  data.get("hardware_shstk_enforced") is True)
        add("native-CET-enforcement", native,
            observation=data, emulated_architecture_qualified=qualified,
            status="PASS" if native else "BLOCKED",
            scope="Native IBT and SHSTK enforcement are both required; emulated controls remain separate evidence")
        return rows
    add("current-compiler-identity", data.get("compiler_sha256") == sha((ROOT / "compilers/linux/compiler").read_bytes()))
    if profile.startswith("integer-"):
        name = profile[8:]
        measured = data.get("rows", [])
        add("exact-inventory", len(measured) == 1 and measured[0].get("name") == name)
        for row in measured:
            ratio = row.get("ratio")
            add(name + "-gcc-parity", row.get("byte_equal") is True and number(ratio, 1.0),
                ratio=ratio, ceiling=1.0, source_sha256=row.get("source_sha256"), twin_sha256=row.get("twin_sha256"))
            # An incompatible retained baseline is an explicit unavailable gate.
            # Its successful execution may never be inferred from file presence.
            old = row.get("old_cport_ratio")
            incompatible = (row.get("baseline_error") or {}).get("stage") == "incompatible"
            baseline_equal = row.get("baseline_byte_equal") is True
            baseline_measured = baseline_equal and isinstance(old, (int, float)) and not isinstance(old, bool) and math.isfinite(old) and old > 0
            baseline_passed = not incompatible and baseline_measured and number(old, 1.0)
            add(name + "-old-cport-no-regression", baseline_passed,
                ratio=old, ceiling=1.0, baseline_comparable=not incompatible,
                baseline_error=row.get("baseline_error"),
                status="PASS" if baseline_passed else "BLOCKED" if incompatible or not baseline_measured else "FAIL",
                reason="The retained baseline must compile and produce matching output before a measured no-regression claim is possible.")
    elif profile.startswith("canonical-"):
        name = profile[10:]
        measured = data.get("rows", [])
        limit = 1.2 if name == "math1000" else 1.0
        add("exact-inventory", len(measured) == 1 and measured[0].get("name") == name)
        for row in measured:
            add(name, row.get("byte_equal") is True and row.get("independent_reference") is True and number(row.get("kernel_ratio"), limit),
                ratio=row.get("kernel_ratio"), ceiling=limit, source_sha256=row.get("source_sha256"), twin_sha256=row.get("twin_sha256"))
    elif profile in ("gemm", "stencil"):
        ratios = data.get("ratios", {})
        reference = "gcc_blocked" if profile == "gemm" else "gcc_O3_native"
        add(profile, data.get("all_65536_cells_equal") is True and number(ratios.get(reference), 1.2 if profile == "gemm" else 1.0),
            ratios=ratios, reference=reference, ceiling=1.2 if profile == "gemm" else 1.0)
    elif profile.startswith("memory-"):
        measured = data.get("rows", [])
        add("exact-inventory", {r.get("name") for r in measured} == {"set", "copy"} and len(measured) == 2)
        for row in measured:
            add(row.get("name", "missing"), row.get("byte_equal") is True and number(row.get("ratio"), 1.0),
                ratio=row.get("ratio"), ceiling=1.0, bytes_per_operation=row.get("bytes_per_operation"), operations=row.get("operations"))
    elif profile.startswith("loop-"):
        name = profile[5:]
        ceiling = 1.2 if name == "fpdot" else 1.0
        add(name, data.get("workload") == name and bool(data.get("verified_stdout")) and number(data.get("ratio_median"), ceiling),
            ratio=data.get("ratio_median"), ceiling=ceiling, flags=data.get("sov_flags"), scope=data.get("scope"))
    elif profile == "domain-inventory":
        add("full-domain-qualification", data.get("complete") is True and data.get("open_rows") == [],
            open_rows=data.get("open_rows"), scope="supplementary workloads cannot replace missing canonical fixtures")
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=PROFILES, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--aggregate", type=Path, help="coordinator-owned same-sweep domain measurements")
    args = parser.parse_args()
    constrain()
    before = pins()
    rows = []
    if args.profile == "domain-inventory":
        from domains import aggregate
        try:
            if args.aggregate is None:
                raise ValueError("same-sweep domain measurements are required; historical reports cannot qualify")
            rows = aggregate(args.aggregate, before)
        except (ValueError, KeyError, TypeError, OSError) as error:
            rows = [dict(name="complete-fresh-domain-evidence", passed=False, error=str(error))]
        return report("strict-domain-inventory", rows, args.output, before,
                      policy="all exact fresh domain rows and original parity ceilings; no historical report reuse")
    if args.aggregate:
        parser.error("--aggregate is reserved for domain inventory")
    with tempfile.TemporaryDirectory(prefix="sov-strict-metrics-") as td:
        target = Path(td) / "measurement.json"
        cmd = command(args.profile, target)
        result = run(cmd)
        rows.append(dict(name="fresh-measurement-process", passed=result["rc"] == 0 and target.is_file(), result=result,
                         command=cmd))
        if target.is_file():
            try:
                data = json.loads(target.read_bytes())
                rows.extend(verdict(args.profile, data))
            except (OSError, ValueError, TypeError, KeyError) as error:
                rows.append(dict(name="valid-current-report", passed=False, reason=str(error)))
    return report("strict-" + args.profile, rows, args.output, before,
                  policy="fresh exact-workload measurement plus explicit release predicate; no performance waiver")


if __name__ == "__main__":
    raise SystemExit(main())
