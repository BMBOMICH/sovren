#!/usr/bin/env python3
"""Fresh domain differentials and aggregation restricted to this invocation."""
import argparse
import json
import math
from pathlib import Path
import statistics
import sys
import tempfile

from common import ROOT, constrain, pins, report, run, sha

TOOLS = {
    "regex": "agent2_regex.py",
    "lz4": "agent2_lz4.py",
    "transport": "agent2_transport.py",
    "contention": "agent2_contention.py",
}
REGEX = {"literal-suffix", "class-suffix", "alternation", "quantifiers",
         "ambiguous-miss", "class-miss"}
TRANSPORT = {(name, size) for name in ("http-loopback", "tls12-loopback", "tls13-loopback")
             for size in (64, 1048576)}
CONTENTION = {(n, shared) for n in (1, 2, 4, 8) for shared in (False, True)}

def inventory():
    return ["domain-measure-" + name for name in TOOLS]

def finite_positive(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value > 0

def validate(name, payload, compiler_hash):
    rows = []
    def add(label, passed, **details):
        rows.append(dict(name=label, passed=bool(passed), **details))
    add(name + "-compiler-identity", payload.get("compiler_sha256") == compiler_hash)
    add(name + "-independent-oracles", payload.get("passed") is True)
    measured = payload.get("rows", [])
    if name == "regex":
        complete = len(measured) == 6 and {r.get("name") for r in measured} == REGEX
    elif name == "lz4":
        complete = len(measured) == 2 and {r.get("name") for r in measured} == {"lz4-repetitive", "lz4-random"}
    elif name == "transport":
        complete = len(measured) == 6 and {(r.get("name"), r.get("body_bytes")) for r in measured} == TRANSPORT
    else:
        complete = len(measured) == 8 and {(r.get("threads"), r.get("shared")) for r in measured} == CONTENTION
    add(name + "-exact-inventory", complete, observed_rows=len(measured))
    add(name + "-source-identity", all(isinstance(payload.get(k), str) and len(payload[k]) == 64
                                      for k in ("source_sha256", "twin_sha256" if name != "contention" else "host_source_sha256")))
    for index, row in enumerate(measured):
        label = row.get("name", str(row.get("threads")) + ("-shared" if row.get("shared") else "-separate"))
        if name == "transport":
            label += "-" + str(row.get("body_bytes"))
        samples = row.get("samples_ns", {})
        ok = all(len(samples.get(lane, [])) >= 3 and all(finite_positive(v) for v in samples[lane])
                 for lane in ("sov", "gcc"))
        if name in ("regex", "lz4"):
            ok = ok and row.get("byte_equal") is True
        elif name == "transport":
            ok = ok and row.get("status") == "verified" and all(
                a.get("byte_equal") is True and a.get("returncode") == 0 for a in row.get("attempts", []))
        else:
            ok = ok and row.get("status") == "verified" and row.get("unique_ticket_sum_verified") is True
        add(name + "-" + label + "-fresh-paired-oracle", ok,
            samples_per_lane={lane: len(samples.get(lane, [])) for lane in ("sov", "gcc")})
        ceiling = 2.0 if name == "transport" and row.get("name", "").startswith("tls") else 1.0
        ratio = statistics.median(samples["sov"]) / statistics.median(samples["gcc"]) if ok else None
        add(name + "-" + label + "-parity", ratio is not None and ratio <= ceiling,
            ratio=ratio, ceiling=ceiling, source_sha256=payload.get("source_sha256"))
    return rows

def aggregate(path, before):
    import os
    from sweep_receipts import NONCE_ENV, require_current_samples
    session = os.environ.get(NONCE_ENV)
    current = json.loads(path.read_bytes())
    checks = require_current_samples(current, before, session)
    if set(checks) != set(inventory()):
        raise ValueError("every current domain measurement is required")
    rows = []
    compiler_hash = sha((ROOT / "compilers/linux/compiler").read_bytes())
    for name in TOOLS:
        check = checks["domain-measure-" + name]
        payload = check.get("evidence") or {}
        rows.append(dict(name=name + "-measurement-process",
                         passed=check.get("passed") is True and check.get("rc") == 0
                             and payload.get("input_sha256") == before and payload.get("session_nonce") == session
                             and payload.get("input_drift") is False and payload.get("pass_all") is True))
        rows.extend(validate(name, payload.get("measurement") or {}, compiler_hash))
    return rows

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=TOOLS)
    parser.add_argument("--aggregate", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if bool(args.case) == bool(args.aggregate):
        parser.error("choose one case or same-sweep aggregation")
    constrain()
    before = pins()
    if args.aggregate:
        try:
            rows = aggregate(args.aggregate, before)
        except (ValueError, KeyError, TypeError, OSError) as error:
            rows = [dict(name="complete-fresh-domain-evidence", passed=False, error=str(error))]
        return report("domain-acceptance", rows, args.output, before,
                      scope="exact fresh C/POSIX/OpenSSL/liblz4 differentials; no historical report reuse")
    with tempfile.TemporaryDirectory(prefix="sov-domain-measure-") as td:
        target = Path(td) / "measurement.json"
        command = [sys.executable, "-B", ROOT / "tools/verification/bounded_python.py",
                   ROOT / "tools/fast" / TOOLS[args.case],
                   "--repeat", "3", "--output", target]
        result = run(command)
        payload = {}
        if target.is_file():
            payload = json.loads(target.read_bytes())
        rows = [dict(name="fresh-" + args.case + "-process",
                     passed=result["rc"] == 0 and payload.get("passed") is True,
                     result=result, command=list(map(str, command)))]
    return report("domain-measurement", rows, args.output, before, measurement=payload,
                  scope="this process generated every retained sample; earlier reports are never read")

if __name__ == "__main__":
    raise SystemExit(main())
