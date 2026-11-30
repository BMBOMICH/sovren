#!/usr/bin/env python3
"""Capture matching source/evidence identities and render current release docs.

Worker candidates remain candidates. Acceptance additionally requires a lead
receipt, a complete passing frozen sweep, no open criteria and no dirty input.
Historical reports are preserved in Git and in an explicit archive snapshot.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
DEFAULT = ROOT / "tools/fast/evidence/developer-tools-2026-11-30/qualification.json"
DERIVED = {"README.md", "CURRENT_SCOPE.md", "FINAL_VERIFICATION_MATRIX.md", "docs/TARGETS.md",
           "docs/MULTI_TARGET_ROLLOUT.md", "docs/THREAT_MODEL.md", "docs/RUNTIME_MODEL.md",
           "docs/MASTER_PLAN_ROWS.md", "docs/LIBRARY_INVENTORY.md", "docs/VERIFICATION.md"}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT).decode().strip()


def identity():
    sys.path.insert(0, str(ROOT / "tools/verification"))
    from common import pins
    inputs = pins()
    # Generated documentation is deliberately outside the executable input
    # identity. Package checks still hash its final bytes independently.
    for name in ("tools/release_report.py", "tools/package_release.py", "tools/final_manifest.py"):
        inputs[name] = sha((ROOT / name).read_bytes())
    return dict(sorted(inputs.items()))


def gate_summary(data, inputs):
    recorded = data.get("input_sha256", {})
    mismatch = {name: digest for name, digest in recorded.items()
                if (inputs.get(name) if name.startswith("@") else
                    sha((ROOT / name).read_bytes()) if (ROOT / name).is_file() else "MISSING") != digest}
    rows = data.get("rows", data.get("checks", []))
    passed = (bool(recorded) and bool(rows) and data.get("pass_all") is True
              and all(row.get("passed") is True for row in rows)
              and not mismatch and not data.get("input_drift", False))
    if data.get("kind") == "unauthenticated-public-library-publication":
        required = {"@library-tree", "library/registry.json", "library/stdlib.lock"}
        passed = (required.issubset(recorded) and not mismatch and not data.get("input_drift", False)
                  and data.get("http_status") == 200 and data.get("all_source_sha256_bytes_git_blob_records_equal") is True
                  and data.get("source") == json.loads((ROOT / "library/registry.json").read_bytes())["source"])
    complete = False
    if data.get("complete_sweep") is True:
        from full_sweep import plan
        complete = [row.get("id") for row in rows] == [check["id"] for check in plan()]
        passed = passed and complete
    total = len(rows)
    passing = sum(row.get("passed") is True for row in rows)
    if data.get("kind") == "unauthenticated-public-library-publication":
        total = data.get("files", 0)
        passed = passed and type(total) is int and total == len(json.loads((ROOT / "library/registry.json").read_bytes())["files"])
        passing = total if passed else 0
    return dict(passed=passed, passed_rows=passing,
                total_rows=total, source_mismatches=mismatch, complete_sweep=complete,
                tested_commit=data.get("commit"), scope=data.get("scope", data.get("execution_scope", data.get("kind"))))


def capture(specifications, destination):
    inputs, gates = identity(), {}
    for specification in specifications:
        name, separator, path = specification.partition("=")
        if not separator or not re.fullmatch(r"[a-z0-9-]+", name):
            raise ValueError("evidence must be NAME=PATH")
        source = Path(path)
        raw = source.read_bytes()
        data = json.loads(raw)
        if name in gates:
            raise ValueError("duplicate evidence name: " + name)
        local = destination.parent / (name + ".json")
        if local.resolve() == destination.resolve() or source.resolve() == destination.resolve():
            raise ValueError("evidence must not overwrite the qualification receipt")
        local.parent.mkdir(parents=True, exist_ok=True)
        if local.resolve() != source.resolve():
            local.write_bytes(raw)
        gates[name] = dict(receipt=local.relative_to(ROOT).as_posix(), sha256=sha(raw), **gate_summary(data, inputs))
    receipt = dict(schema=1, kind="worker-candidate", captured_utc=datetime.now(timezone.utc).isoformat(),
                   source_commit=git("rev-parse", "HEAD"), dirty_state=git("status", "--porcelain=v1"),
                   input_sha256=inputs, source_identity_sha256=sha(json.dumps(inputs, sort_keys=True).encode()),
                   gates=gates, release_accepted=False,
                   open_workstreams=["D01/D02 integrated L05/L08 prerequisite qualification",
                                     "D03 PE/CodeView, Mach-O/dSYM, WebAssembly and foreign target debug formats",
                                     "D02 native supported-host fleet", "D04 historical 13-facade membership and API execution",
                                     "Q02 combined frozen full sweep", "Q03 public compiler release assets after acceptance",
                                     "Q04 final integrated receipt and target matrix"])
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(receipt, sort_keys=True, indent=2) + "\n", encoding="utf-8", newline="\n")
    return receipt


def render(receipt, receipt_path, check):
    if receipt.get("schema") != 1 or receipt.get("input_sha256") != identity():
        raise ValueError("qualification receipt does not match current source/engine/package inputs")
    if receipt.get("source_identity_sha256") != sha(json.dumps(receipt["input_sha256"], sort_keys=True).encode()):
        raise ValueError("qualification source identity digest is invalid")
    for gate in receipt["gates"].values():
        path = (ROOT / gate["receipt"]).resolve()
        if not path.is_relative_to(ROOT):
            raise ValueError("qualification evidence must stay inside the repository")
        raw = path.read_bytes()
        if sha(raw) != gate["sha256"]:
            raise ValueError("qualification evidence changed: " + gate["receipt"])
        expected = gate_summary(json.loads(raw), receipt["input_sha256"])
        if any(gate.get(key) != value for key, value in expected.items()):
            raise ValueError("qualification evidence summary is stale: " + gate["receipt"])
    accepted = (receipt.get("kind") == "integrated-acceptance" and receipt.get("release_accepted") is True
                and not receipt.get("dirty_state") and not receipt.get("open_workstreams")
                and receipt.get("source_commit") == git("rev-parse", "HEAD")
                and not git("status", "--porcelain=v1", "--untracked-files=no")
                and bool(receipt["gates"]) and all(g["passed"] for g in receipt["gates"].values())
                and any(g["passed"] and g["complete_sweep"] for g in receipt["gates"].values()))
    if receipt.get("release_accepted") is True and not accepted:
        raise ValueError("integrated acceptance requires clean matching inputs, no open workstreams and a complete passing sweep")
    status = "INTEGRATED ACCEPTANCE" if accepted else "CANDIDATE — release qualification incomplete"
    reference = receipt_path.relative_to(ROOT).as_posix()
    heading = ["", "Generated from one matching source receipt. **" + status + ".**",
               "Source commit: `" + receipt["source_commit"] + "`.",
               "Working tree at capture: " + ("modified candidate inputs." if receipt.get("dirty_state") else "clean."),
               "Source/engine/package identity: `" + receipt["source_identity_sha256"] + "`.", ""]
    libraries = sorted((ROOT / "library").rglob("*.sov"))
    roots = sorted((ROOT / "library").glob("*.sov"))
    facades = sorted((ROOT / "library/nonportable").glob("*.sov"))
    sys.path.insert(0, str(ROOT / "tools/verification"))
    from library_classification import INTEGRATIONS
    providers = sum(p.stem in INTEGRATIONS for p in roots)
    source = json.loads((ROOT / "library/registry.json").read_bytes())["source"]
    gates = ["| Gate | Passing controls | Current matching receipt |", "| --- | --- | --- |"]
    gates += [f"| {name} | {g['passed_rows']}/{g['total_rows']} | {'PASS' if g['passed'] else 'OPEN / FAIL'} |"
              for name, g in sorted(receipt["gates"].items())]
    open_items = ["- " + item for item in receipt.get("open_workstreams", [])]
    release = json.loads((ROOT / "release-files.json").read_bytes())
    packs = json.loads((ROOT / "compilers/drivers/index.json").read_bytes())["packs"]
    footprint = ["| Profile | Loader bytes | Native backend bytes | Loader + backend bytes | Pinned installed payload bytes |",
                 "| --- | ---: | ---: | ---: | ---: |"]
    for profile, loader, host in (("linux-x64", "compilers/linux/compiler", "linux-x64"),
                                  ("linux-arm64", "compilers/linux/arm64/compiler.arm64", "linux-arm64"),
                                  ("windows-x64", "compilers/windows/compiler.exe", "win-x64")):
        filename = {"linux-x64": "sovren-backend-linux-x64.pack", "linux-arm64": "sovren-backend-arm64.pack",
                    "win-x64": "sovren-backend-win-x64.pack"}[host]
        native = next(row for row in packs if row["host"] == host and row["file"] == filename)
        a = (ROOT / loader).stat().st_size
        b = (ROOT / "compilers/drivers" / native["file"]).stat().st_size
        names = set(release["common"]) | set(release["profiles"][profile]) | {p.relative_to(ROOT).as_posix() for p in libraries}
        total = sum((ROOT / name).stat().st_size for name in names)
        footprint.append(f"| {profile} | {a} | {b} | {a+b} | {total} |")
    common = ["The loader is not the complete compiler: frontend, optimizer and emitter reside in executable backend packs.",
              "The complete-compiler <=100 KB obligation remains open; a small loader cannot satisfy it.",
              f"All {len(packs)} packs total {sum((ROOT/'compilers/drivers'/p['file']).stat().st_size for p in packs)} bytes.",
              "Installed payload totals include pinned libraries and profile inputs; archive metadata, documentation and launchers add bytes."]
    docs = {}
    docs["CURRENT_SCOPE.md"] = ["# Current verification scope", *heading, *gates, "", "## Compiler footprint", "", *footprint, "", *common,
        "", "## Open acceptance", "", *open_items, "",
        "Native Windows/POSIX installation fixtures, protocol sessions and loopback TLS checks have their own bounded receipts.",
        "They do not establish public compiler-release installation, a full cold sweep, native foreign kernels or physical hardware performance.",
        "Historical scores, R18 results, old ARM images and Wasm timings retain their original source/output identities.",
        "No result is promoted across changed engine hashes or from emulation to native execution."]
    docs["docs/VERIFICATION.md"] = ["# Verification receipts", *heading, *gates, "",
        "Each gate refers to fresh execution in its stated host and scope. A passing subset does not establish an integrated release.",
        "Input mismatches, failed controls and missing evidence remain open; previous PASS flags are rechecked against current source and package bytes.", "",
        *[f"- {name}: [{g['receipt']}](../{g['receipt']}); tested commit `{g.get('tested_commit') or 'not recorded'}`; scope: {g.get('scope') or 'see raw receipt'}."
          for name, g in sorted(receipt["gates"].items())], "", *open_items]
    docs["docs/THREAT_MODEL.md"] = ["# Threat model and verification boundary", *heading,
        "Untrusted inputs include source/imports, output paths, release archives, TLS peers and concurrent runtime inputs.",
        "Trusted components include the bootstrap compiler, kernel/loader, Python runtime and separately supplied archive digest.", "",
        "The compiler and installed backend packs are executable trusted code. Package SHA-256 and Git-blob identity prevent accidental/substituted inputs only when the trust anchor is authentic.",
        "Upgrade transport requires HTTPS with certificate validation, refuses credential-bearing URLs and downgrade redirects, and verifies the out-of-band archive SHA-256 before extraction.",
        "Installers reject traversal, archive symlinks, duplicate unsafe paths and member-pin mismatches. Managed alias replacement rolls back earlier changes if a later alias update fails.", "",
        "W^X/NX/PIE, bounds/trap behavior, secret cleanup, seccomp and cryptographic constant-time properties are separate checks. Metadata, landing pads and an empty security-manifest run cannot prove kernel/hardware enforcement.",
        "QEMU can establish emulated behavior; it cannot prove native ARM kernel policy, BTI/CET enforcement, physical timing or foreign OS loader behavior.",
        "Unsafe/FFI/native assembly, a compromised compiler/kernel, a malicious trust anchor and incomplete target qualification remain limits.",
        "No independent end-to-end security proof or universal target certification is claimed by this candidate.", "", *gates]
    docs["docs/RUNTIME_MODEL.md"] = ["# Current runtime and compiler model", *heading,
        "There is one automatic production compiler mode. Builds recompile from source; no persisted object, profile or result cache is permitted.",
        "The installed loader selects a pinned native backend pack. The backend implements the parser, optimizer and emitter; it is part of the complete compiler footprint.",
        "Linux x64 runtime source is tools/fast/rt.sov; the maintained ARM source is tools/fast/rt_arm64.sov. Windows and foreign targets have their own runtime/ABI paths.",
        "Memory is managed with allocator/arena operations and explicit scoped lifetime constructs. There is no default tracing garbage collector.",
        "Canonical defer/scoped/secret and unsafe constructs are documented in SYNTAX.md; old proposals for alternate region or optimization modes are historical.",
        "Secret wiping and lock/dumpability controls, allocation failure, free ownership, lifetime checks and concurrency require their specific runtime receipts.",
        "This document does not promote one target's memory or synchronization evidence to another target.", "", *footprint, "", *common]
    targets = json.loads((ROOT / "compilers/registry.json").read_bytes())["entries"]
    matrix = ["| Target | Can Emit | Can Load | Can Execute | Native Verified |", "| --- | --- | --- | --- | --- |"]
    # Only a lead-bound target receipt may populate current matrix columns.
    # Historical registry booleans are not current execution evidence.
    for target in targets:
        row = receipt.get("targets", {}).get(target["id"], {})
        matrix.append("| `" + target["id"] + "` | " + " | ".join(str(row.get(k, "Unverified in this receipt"))
                      for k in ("emit", "load", "execute", "native_verified")) + " |")
    docs["FINAL_VERIFICATION_MATRIX.md"] = ["# Current verification matrix", *heading,
        "Columns are independent. Emission, loading, execution, full-language certification and native/hardware proof are different claims.",
        "Unverified rows remain registered targets; no target or required threshold is retired by this table.", "", *matrix]
    docs["docs/MULTI_TARGET_ROLLOUT.md"] = ["# Current multi-target rollout", *heading, *matrix, "",
        "The final matrix requires Agent 09 target receipts bound to the same frozen inputs and Agent 10 complete-sweep evidence.",
        "Historical R18, Wasm, Windows hello and ARM QEMU reports remain historical. Their results cannot certify changed outputs."]
    docs["docs/TARGETS.md"] = ["# Registered targets", *heading,
        f"There are {len(targets)} registered target entries. Registration is not native certification.",
        "Candidate install profiles cover Linux x64, Linux ARM64 and Windows x64. Automatic routing recognizes host OS/CPU and missing native packages fail explicitly.",
        "Use sov targets for available routing names and sov build --target <target> for an explicit build. Cross-target execution requires the matching runner.", "", *matrix]
    docs["docs/MASTER_PLAN_ROWS.md"] = ["# Current master-plan evidence", *heading,
        "Target scores are goals, not measurements. PASS means only the exact controls and inputs in the named receipt.",
        "A correct output does not certify a speed budget. No timing from QEMU or unrelated hardware closes a physical-hardware threshold.",
        "The old R16/R18/Wasm/ARM tables and changed source/test/library populations remain historical, not current acceptance.", "", *gates, "", *open_items]
    inventory = [f"{len(libraries)} recursive source pins, {len(roots)} root modules ({len(roots)-providers} standard-library roots and {providers} provider integrations), and {len(facades)} retained facades are different populations.",
                 "Import qualification, materialized public task bodies and actual API execution are separate evidence scopes.",
                 "The master plan names 13 historical OS facades without supplying their individual names. The current 18-file set must not be relabeled as that historical set; named membership remains an explicit open reconciliation."]
    docs["docs/LIBRARY_INVENTORY.md"] = ["# Library inventory and historical populations", *heading, *inventory, "",
        "| Current retained facade | Classification |", "| --- | --- |",
        *[f"| `{p.name}` | Explicit non-stdlib/standalone/provider or retired compiler facade |" for p in facades], "",
        "suite is retained as a standalone legacy self-test program, testrun as its legacy harness, and mmio as a privileged per-OS raw-memory facade. They are not counted as qualified standard-library APIs.",
        "The retained suite is split into complete tasks in source files within 64 KiB. Its complete historical behavior and the original 13-facade mapping remain separate obligations; current import counts cannot close them."]
    facade_results = {}
    for gate in receipt["gates"].values():
        raw = json.loads((ROOT / gate["receipt"]).read_bytes())
        if gate["passed"] and raw.get("kind") == "library-qualification":
            facade_results.update((row["path"], row) for row in raw["rows"]
                                  if row.get("classification") == "non-stdlib facade")
    facade_table = ["| Retained source | Working-tree bytes | Current import control | Classification |",
                    "| --- | ---: | --- | --- |"]
    for path in facades:
        row = facade_results.get(path.relative_to(ROOT).as_posix(), {})
        outcome = ("Qualified" if row.get("qualified_import") else "Not qualified") if row else "Not present in receipt"
        reason = row.get("classification_reason") or "See the matching roots/facade receipt"
        facade_table.append(f"| `{path.name}` | {path.stat().st_size} | {outcome} | {reason} |")
    docs["library/nonportable/README.md"] = ["# Retained nonportable and legacy sources", *heading, *inventory, "",
        "These retained sources are outside the standard-library root population. A reviewed classification is not a successful import or API execution.",
        "The import column reports only the bounded control in the matching library-qualification receipt; it does not certify the source's complete behavior.", "",
        *facade_table, "",
        "suite.sov includes complete-task fragments within 64 KiB. Literal fixture extraction follows those includes; selected harness APIs and complete historical-suite execution are separate qualifications.",
        "Historical bytes, failure reasons and the old 222-root claim are preserved under docs/archive/pre-2026-11-30-release-reconciliation/library/nonportable/README.md."]
    docs["README.md"] = ["# Sovren", *heading, "A self-hosting systems compiler with pinned native backend packs and a unified CLI.", "",
        "## Try this checkout", "", "Requires Python 3.10+ and the matching packaged host compiler.", "", "```sh",
        "./sov build tests/hello.sov -o hello", "./hello", "./sov run tests/hello.sov", "./sov check tests/hello.sov", "```", "",
        "## Install this checkout", "", "```sh", './install.sh --prefix "$HOME/.local"', "```", "", "```powershell",
        './install.ps1 -Prefix "$env:LOCALAPPDATA/Sovren"', "```", "",
        "Both installers verify pinned payloads and create sov and sovren in the prefix bin directory. PowerShell accepts -Python for an explicit interpreter.",
        "Standalone installers accept an explicit HTTPS archive URL and separately authenticated SHA-256. Public compiler-release assets remain gated on integrated acceptance; this candidate does not invent a release download.", "",
        "## Commands", "", "| Command | Behavior |", "| --- | --- |",
        "| sov build file.sov -o out | Build using the host OS/CPU; --target selects an explicit target |",
        "| sov run file.sov -- arg | Compile and run on the host with application arguments |",
        "| sov check file.sov | Compile to a private temporary output |",
        "| sov test tests | Discover test_*.sov and *_test.sov and check assertions |",
        "| sov fmt file.sov; sov fmt --check file.sov | Canonical formatting and idempotence check |",
        "| sov doctor; sov lsp; sov targets | Host probe, stdio JSON-RPC and routing names |",
        "| sov repl | One expression/statement per line; imports persist, values do not |",
        "| sov upgrade --bundle archive.zip --sha256 DIGEST | Verify a pinned update; --check does not install |", "",
        "SOVREN_NO_UPDATE=1 disables upgrade before disk/network access. Unknown and dangling options are refused.",
        "Debug builds emit compiler-owned final-location DWARF. Optimized statement/local data is qualified on ELF64 x86-64; other target formats remain open (docs/DEBUGGING.md).", "",
        "## Libraries", "", *inventory, "", f"Separate repository: {source['repository']}; pinned commit `{source['commit']}`.",
        "library/registry.json and library/stdlib.lock bind SHA-256, byte counts and Git blobs. This source publication is distinct from a compiler release.", "",
        "Root module names: " + ", ".join("`" + p.stem + "`" for p in roots) + ".", "", *gates]
    for name, lines in docs.items():
        prefix = "../" * (len(Path(name).parts) - 1)
        lines += ["", "Receipt: [qualification.json](" + prefix + reference + ").", ""]
        content = "\n".join(lines)
        target = ROOT / name
        if check:
            if not target.is_file() or target.read_text(encoding="utf-8") != content:
                raise ValueError("generated documentation is stale: " + name)
        else:
            archive = ROOT / "docs/archive/pre-2026-11-30-release-reconciliation" / name
            if target.is_file() and not archive.exists():
                archive.parent.mkdir(parents=True, exist_ok=True)
                archive.write_bytes(target.read_bytes())
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8", newline="\n")
    syntax_path = ROOT / "docs/SYNTAX.md"
    original = syntax_path.read_bytes()
    begin, end = b"<!-- FINAL-EVIDENCE:BEGIN -->", b"<!-- FINAL-EVIDENCE:END -->"
    if original.count(begin) != 1 or original.count(end) != 1:
        raise ValueError("grammar must have one generated evidence block")
    block = "\n".join(["## Verification scope", *heading,
        "The authored grammar remains the language authority. Parser/refusal and full-language qualification require their matching execution receipts.",
        "Receipt: [qualification.json](../" + reference + ")."])
    content = re.sub(re.escape(begin) + rb".*?" + re.escape(end),
                     lambda _: begin + b"\n" + block.encode() + b"\n" + end, original, flags=re.S)
    if check:
        if content != original:
            raise ValueError("generated documentation is stale: docs/SYNTAX.md")
    else:
        archive = ROOT / "docs/archive/pre-2026-11-30-release-reconciliation/docs/SYNTAX.md"
        if not archive.exists():
            archive.parent.mkdir(parents=True, exist_ok=True)
            archive.write_bytes(original)
        syntax_path.write_bytes(content)
    print(f"{len(docs) + 1} documents match one receipt; status={status}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipt", type=Path, default=DEFAULT)
    parser.add_argument("--capture", action="store_true")
    parser.add_argument("--evidence", action="append", default=[])
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.capture and args.check:
        parser.error("--check is read-only; capture the receipt separately")
    if args.evidence and not args.capture:
        parser.error("--evidence requires --capture")
    path = args.receipt.resolve()
    if not path.is_relative_to(ROOT):
        parser.error("receipt must be inside the repository so documentation links remain portable")
    receipt = capture(args.evidence, path) if args.capture else json.loads(path.read_bytes())
    render(receipt, path, args.check)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, StopIteration) as error:
        raise SystemExit("qualification report: " + str(error))
