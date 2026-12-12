#!/usr/bin/env python3
"""Execute every retained 233-case oracle from its committed fixture source.

Canonical policy makes removed syntax and retired CLI modes explicit rejection
cases, and applies individually documented canonical contract oracles.
Historical policy keeps the old acceptance oracle.
Both totals are reported; rejection is never counted as successful execution.
Explicit fixture migrations retain prior source bytes/hashes and exact oracles.
The compiler never rewrites a fixture into another grammar.
"""
import argparse
import json
import re
from pathlib import Path
import shlex
import signal
import platform
import tempfile
from common import ROOT, constrain, pins, report, run, sha

RETIRED = {"--syntax-reference", "--legacy-syntax", "--syntax-tree", "--no-dce", "--plain"}

def trap_statuses():
    """Process statuses that mean "the checked trap fired" on this host.

    Windows has no SIGTRAP, and a trapped image leaves as an NTSTATUS rather
    than a POSIX signal, so the exact status the kernel reports is accepted
    instead of a translated approximation.
    """
    statuses = set()
    for name in ("SIGILL", "SIGTRAP"):
        number = getattr(signal, name, None)
        if number is not None:
            statuses.add(-number)
            statuses.add(128 + number)
    if platform.system() == "Windows":
        statuses.update({0xC000001D, 0x80000003})
    return frozenset(statuses)

TRAP_STATUSES = trap_statuses()

def removed(source):
    quote = None
    escaped = False
    code = []
    for line in source.splitlines():
        clean = []
        for ch in line:
            if quote:
                if escaped:
                    escaped = False
                elif ch == "\\":
                    escaped = True
                elif ch == quote:
                    quote = None
                clean.append(" ")
            elif ch in "'\"":
                quote = ch
                clean.append(" ")
            elif ch == "#":
                break
            else:
                clean.append(ch)
        code.append("".join(clean))
    text = "\n".join(code)
    token = next((t for t in ("->", ";;", "use:", "&&", "||") if t in text), None)
    if token:
        return token
    for pattern, label in ((r"(?m)^\s*do\b", "do block alias"),
                           (r"(?m)^\s*repeat[^\n]*\btimes\b", "repeat times alias"),
                           (r"(?m)^\s*print[^\n]*\b[0-9]+\s+times\b", "print times alias"),
                           (r"[+*/%&|^\-]=|:=", "compound assignment alias")):
        if re.search(pattern, text):
            return label
    return None

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--compiler", type=Path, default=ROOT / "compilers/linux/compiler")
    ap.add_argument("--runner", default="")
    ap.add_argument("--arm64-kernel", type=Path, help="Explicit full-system Linux ARM64 case lane")
    ap.add_argument("--artifacts", type=Path, help="New directory for guest sources, images and raw streams")
    ap.add_argument("--policy", choices=("canonical", "historical"), default="canonical")
    ap.add_argument("--shard", default="1/1")
    ap.add_argument("--output", required=True, type=Path)
    a = ap.parse_args()
    if a.arm64_kernel and a.runner:
        ap.error("select either --arm64-kernel or --runner")
    constrain()
    corpus = ROOT / "tests/conformance/full_language_cases.json"
    cases = json.loads(corpus.read_bytes())
    if len(cases) != 233 or len({c["name"] for c in cases}) != 233:
        raise SystemExit("retained corpus must contain exactly 233 unique cases")
    part, total = map(int, a.shard.split("/"))
    if not 1 <= part <= total <= 233:
        ap.error("invalid PART/TOTAL shard")
    cases = cases[len(cases)*(part-1)//total:len(cases)*part//total]
    before = pins()
    rows = []
    with tempfile.TemporaryDirectory(prefix="sov-conformance233-") as td:
        scratch = Path(td)
        guest_rows = None
        guest_positions = []
        if a.arm64_kernel:
            from arm64_cases import run_cases
            batch = []
            for case in cases:
                legacy = case.get('legacy_input', {})
                old = None
                if legacy:
                    old = len(batch)
                    batch.append(dict(name=case['name'] + '-legacy', source=legacy.get('source', case['source']),
                                      flags=legacy.get('flags', case.get('flags', [])), execute=False))
                current = len(batch)
                flags = list(case.get('flags', []))
                if case['name'] == 'language/c14_platform.sov':
                    flags.append('--allow-fs')
                batch.append(dict(name=case['name'], source=case['source'], flags=flags, args=case.get('args', [])))
                guest_positions.append((old, current))
            guest_artifacts = a.artifacts or a.output.with_suffix('.artifacts')
            guest_rows = run_cases(compiler=a.compiler, cases=batch, kernel=a.arm64_kernel,
                                   evidence=guest_artifacts)

        def process(row):
            return dict(rc=row['rc'], stdout=row['stdout'].decode('utf-8', 'replace'),
                        stderr=row['stderr'].decode('utf-8', 'replace'), status=row['status'])

        for index, case in enumerate(cases):
            src = scratch / "input.sov"
            image = scratch / "program"
            legacy = case.get("legacy_input", {})
            original_source = legacy.get("source", case["source"])
            original_flags = legacy.get("flags", case.get("flags", []))
            original_check = None
            if legacy:
                src.write_text(original_source, encoding="utf-8")
                image.unlink(missing_ok=True)
                if guest_rows is not None:
                    old, _ = guest_positions[index]
                    captured = guest_rows[old]
                    if captured['image'] is not None:
                        image.write_bytes(captured['image'])
                    original_check = process(captured['build'])
                else:
                    original_check = run([*shlex.split(a.runner), a.compiler, src, "-o", image, *original_flags])
                msg = original_check["stderr"]
                diagnostic = ("unknown option" in msg if set(original_flags) & RETIRED else
                              "removed syntax" in msg if removed(original_source) in ("->", ";;", "use:") else
                              bool(re.search(r":\d+:\d+: error: ", msg)))
                original_check["verified_rejection"] = original_check["rc"] == 2 and diagnostic and not image.exists()
            src.write_bytes(case["source"].encode("utf-8"))
            image.unlink(missing_ok=True)
            flags = list(case.get("flags", []))
            # This corpus fixture performs explicitly requested file I/O.
            if case["name"] == "language/c14_platform.sov":
                flags.append("--allow-fs")
            command = [*shlex.split(a.runner), a.compiler, src, "-o", image, *flags]
            if guest_rows is not None:
                _, position = guest_positions[index]
                captured = guest_rows[position]
                build = process(captured['build'])
                if captured['image'] is not None:
                    image.write_bytes(captured['image'])
            else:
                build = run(command)
            signature = (run(["codesign", "--force", "--sign", "-", image])
                         if platform.system() == "Darwin" and build["rc"] == 0 and image.is_file() else None)
            if guest_rows is not None:
                execute = (process(captured['execute']) if build['rc'] == 0 and image.is_file() else None)
            else:
                execute = (run([*shlex.split(a.runner), image, *case.get("args", [])])
                           if build["rc"] == 0 and image.is_file() else None)
            token = removed(case["source"])
            retired = set(flags) & RETIRED
            reason = None
            if a.policy == "canonical":
                if retired:
                    reason = "retired CLI mode"
                elif token:
                    reason = "removed syntax " + repr(token)
            if reason:
                if retired:
                    diagnostic = "unknown option" in build["stderr"]
                elif token in ("->", ";;", "use:"):
                    diagnostic = "removed syntax" in build["stderr"]
                else:
                    diagnostic = bool(re.search(r":\d+:\d+: error: ", build["stderr"]))
                ok = build["rc"] == 2 and diagnostic and not image.exists()
                expectation = "reject"
            elif a.policy == "canonical" and case.get("canonical_oracle"):
                oracle = case["canonical_oracle"]
                reason = oracle["reason"]
                expectation = oracle["kind"]
                if expectation == "checked trap":
                    allowed = TRAP_STATUSES
                    ok = bool(execute and execute["rc"] in allowed and execute["stdout"] == "")
                elif expectation == "execute":
                    ok = bool(execute and (execute["rc"], execute["stdout"], execute["stderr"]) ==
                              (oracle["rc"], oracle["stdout"], oracle["stderr"]))
                else:
                    raise ValueError("unknown canonical oracle kind")
            elif case.get("reject"):
                ok = build["rc"] == 2 and bool(build["stderr"]) and not image.exists()
                expectation = "reject"
            elif case.get("stdout") == "trap\n" and case.get("rc") == 1:
                allowed = TRAP_STATUSES
                ok = bool(execute and execute["rc"] in allowed and execute["stdout"] == "")
                expectation = "checked trap"
            else:
                ok = bool(execute and (execute["rc"], execute["stdout"], execute["stderr"]) ==
                          (case["rc"], case["stdout"], ""))
                expectation = "execute"
            historical = bool(execute and (execute["rc"], execute["stdout"], execute["stderr"]) ==
                              (case.get("rc"), case.get("stdout"), ""))
            if case.get("reject"):
                historical = build["rc"] == 2 and bool(build["stderr"])
            if original_check is not None:
                historical = bool(case.get("reject") and original_check["verified_rejection"])
                if a.policy == "canonical":
                    ok = ok and original_check["verified_rejection"]
                else:
                    ok = historical
            rows.append(dict(name=case["name"], source_sha256=sha(src.read_bytes()),
                             legacy_control=original_check,
                             image_sha256=sha(image.read_bytes()) if execute else None,
                             expectation=expectation, policy_change=reason,
                             source_migration=case.get("source_migration"),
                             historical_oracle_agrees=historical, build=build, signature=signature, execute=execute,
                             passed=ok))
            if not ok:
                got = execute or build
                print(f"FAIL {case['name']}: {expectation}; rc={got['rc']} "
                      f"stdout={got['stdout'][:90]!r} stderr={got['stderr'][:120]!r}", flush=True)
    return report("conformance-233", rows, a.output, before, corpus_sha256=sha(corpus.read_bytes()),
                  compiler=str(a.compiler.relative_to(ROOT)) if a.compiler.is_relative_to(ROOT) else str(a.compiler),
                  compiler_sha256=sha(a.compiler.read_bytes()), runner=a.runner, policy=a.policy,
                  shard=a.shard, expected_corpus=233,
                  execution_scope=('AArch64 Linux guest kernel under full-system QEMU TCG; no native hardware claim'
                                   if a.arm64_kernel else 'Declared compiler and explicit runner on the recorded host'),
                  guest_artifacts=str(guest_artifacts) if a.arm64_kernel else None,
                  accepted_execution=sum(r["passed"] and r["expectation"] == "execute" for r in rows),
                  accepted_rejection=sum(r["passed"] and r["expectation"] == "reject" for r in rows),
                  accepted_trap=sum(r["passed"] and r["expectation"] == "checked trap" for r in rows))

if __name__ == "__main__":
    raise SystemExit(main())
