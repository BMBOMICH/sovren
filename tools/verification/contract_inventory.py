#!/usr/bin/env python3
"""Record source obligations and attach bounded historical evidence by raw identity."""
import argparse
from collections import Counter, defaultdict
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess


ROOT = Path(__file__).resolve().parents[2]
BASELINE = "6f5b65d43d3713f647492df4d6cc827e6890d869"
SOURCE_FILES = {"x64": "tools/fast/native_core.sov", "arm64": "tools/fast/native_core_arm64.sov"}
DOMAIN_PATTERNS = {
    "bounds_and_lengths": r"\b(len|length|size|count|span|bound|capacity|limit|offset|index|stride|null)\b",
    "arithmetic": r"(?<![<>=!])[+*/%]|(?<![-\w])-(?![-\w])|\b(band|bshr|bshl|overflow|wrap)\b",
    "ownership_and_lifetime": r"\b(defer|region|borrow|move|alloc|free|_sov_alloc|_sov_free|destroy|clone)\b",
    "failure_and_cleanup": r"\b(throw|rescue|trap|panic|exit|close|unlink|munmap|wipe|clear)\b|\breturn 0 -",
    "target_preconditions": r"\b(syscall|unsafe|extern|asm|ffi|arch|win32|linux|arm64|x86|allow_net|allow_fs)\b",
    "publication_and_threads": r"\b(atomic_\w+|thread_\w+|spawn|join|async|await|publish)\b",
}

# These are obligations, not conclusions from recognizing a keyword or task.
STAGES = (
    ("physical-input", "Open/read/map the complete physical source, reject oversized files and truncated input; close on each error.", ("source-population","scale-phase3-oom")),
    ("imports", "Resolve each include in its owning file; reject cycles and illegal paths, and preserve file/depth accounting.", ("fast-compiler_graph","scale-phase3")),
    ("lexing", "Bound every scanner load, reject malformed bytes, preserve token/physical-span correspondence.", ("fuzz","fast-compiler_graph","sanitizers")),
    ("binding", "Map declarations and shadowing to the correct owner and lifetime; reject ambiguity and duplicates.", ("fast-shadowing","fast-local_names")),
    ("typing", "Validate widths, coercions, type-pattern depth, recursive definitions, and invalid operations before emission.", ("fast-p5_values","fast-p5_generics","conformance233")),
    ("evaluation", "Preserve checked overflow, operand evaluation order, FP exceptions and constant-folding eligibility.", ("fuzz","fast-compiler_passes","fast-register_alu")),
    ("borrowing", "Carry alias, region and escape preconditions through calls, branches, exceptions and suspension.", ("fast-escape","fast-p5_effects")),
    ("ir-build", "Bound record/side-table indexes and ensure each live use has a typed definition.", ("fast-lowerir","fast-compiler_passes")),
    ("cfg", "Preserve edge targets, predecessor lists and dominance under loops, joins and unreachable blocks.", ("fast-cfg","fast-compiler_graph")),
    ("ssa", "Require dominance/type-compatible phi inputs, generation validity and safe fallback on capacity limits.", ("fast-ssa","fast-arm_backend_optimizer")),
    ("scalar-transforms", "Preserve live values/traps and side effects through folding, CSE, copies, DCE and forwarding.", ("fast-compiler_passes","fast-irreloads","fast-ircopies","fast-arm_proof_passes")),
    ("loop-transforms", "Check loop entry, trip arithmetic, alias effects, trapping tails, and fallback when bounds are unknown.", ("fast-loop_unroll","fast-loop_invariants","fast-invariant_nested_loop","fast-ranges")),
    ("inlining", "Check argument/return ABI, recursion/resource budgets, call clobbers, exceptional edges and observable order.", ("fast-body_inline","fast-arm_backend_optimizer")),
    ("allocation", "Maintain physical register/home uniqueness, spill bounds, lifetimes and checked frame sizes.", ("fast-register_alu","fast-store_only_frames","fast-lowerir")),
    ("vectorization", "Prove alias/alignment/tail memory safety and preserve flags, FP order and ISA/OS-state guards.", ("fast-loopvectors","fast-memory_kernels","fast-aes_parallel")),
    ("lowering", "Verify operand widths, instruction semantics, relocation range, code capacity and legal branch destinations.", ("fast-lowerir","fast-cfi_entries","fast-compiler_metadata")),
    ("runtime-abi", "Check syscall/FFI ABI, pointer extents, alignment, stack cleanup, capability status and fatal error propagation.", ("fast-p5_ffi","fast-runtime_contract","security-arm64")),
    ("lifecycle", "Reclaim or retain arenas, captures and task state exactly as required on normal, fault, cancellation and escape edges.", ("fast-p5_effects","fast-p5_async","fast-escape","public-arena")),
    ("workers", "Maintain worker snapshot ownership, bounded message/product sizes, publication order and complete reaping.", ("scale-phase3","fast-p5_threads","fast-p5_scaling")),
    ("output", "Produce complete bounded program images; fail closed on short/failed writes and do not classify stale bytes as new output.", ("scale-phase3-oom","fast-output_safety","backend-")),
    ("metadata", "Bind build IDs, diagnostics and container/loader metadata to exact content, scope and offsets.", ("debug-dwarf","fast-diag","fast-compiler_metadata")),
    ("platform", "Verify target writer, ABI, linking, artifact feature flags and loader/kernel rules independently.", ("backend-","native-fleet","security-desktop")),
)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def git_blob_rows(paths):
    payload = "".join(BASELINE + ":" + p + "\n" for p in paths).encode()
    result = subprocess.run(["git", "cat-file", "--batch"], cwd=ROOT, input=payload,
                            capture_output=True, check=True, timeout=15)
    stream = io.BytesIO(result.stdout)
    rows = {}
    for path in paths:
        header = stream.readline().split()
        if len(header) != 3 or header[1] != b"blob":
            raise ValueError(f"baseline does not contain {path}")
        blob, _, size = header
        data = stream.read(int(size))
        if stream.read(1) != b"\n":
            raise ValueError(f"Git framing failure at {path}")
        rows[path] = {"git_blob": blob.decode(), "sha256": sha(data), "bytes": len(data)}
    if stream.read(1):
        raise ValueError("unaccounted Git blob data")
    return rows


def surface(text):
    signals = {key: [] for key in DOMAIN_PATTERNS}
    patterns = {key: re.compile(value) for key, value in DOMAIN_PATTERNS.items()}
    bindings, imports, includes = [], [], []
    for line, raw in enumerate(text.splitlines(), 1):
        code = raw.split("#", 1)[0].rstrip()
        if not code.strip():
            continue
        if code.startswith(("use ", "include ")):
            kind, value = code.split(maxsplit=1)
            (includes if kind == "include" else imports).append({"line": line, "spelling": value})
        elif not code[0].isspace():
            head = re.fullmatch(r"(?:(pub|private)\s+)?([A-Za-z_][\w]*)([^:]*)\s*:", code)
            if head:
                bindings.append({"line": line, "qualifier": head[1], "name": head[2], "parameters_text": head[3].strip()})
        for key, rx in patterns.items():
            if rx.search(code):
                signals[key].append(line)
    return {
        "imports": imports, "includes": includes,
        "inputs": {"status": "UNVERIFIED", "column_zero_task_shapes": bindings},
        **{key: {"status": "UNVERIFIED", "syntactic_line_count": len(lines), "locations": lines[:12]}
           for key, lines in signals.items()},
    }


def owner(path, imports):
    rel = Path(path).relative_to("library")
    if len(rel.parts) > 1:
        area = rel.parts[0]
    else:
        qualified = [x["spelling"].split("/")[0] for x in imports if "/" in x["spelling"]]
        area = qualified[0] if qualified and len(set(qualified)) == 1 else "public-library"
    return "M08 library " + area + " contract workstream"


def historical_evidence(audit, baseline, current):
    joins = defaultdict(list)
    rows = audit["checks"]
    baseline_tree_source = "\\n".join(
        f"{path}:{baseline[path]['sha256']}" for path in sorted(baseline, key=Path))
    baseline_tree_hash = sha(baseline_tree_source.encode())
    relevant = {item["id"]: item for item in rows if item["id"].startswith(("libraries-", "library-public-surface-"))}
    for ident, item in relevant.items():
        e = item.get("evidence") or {}
        inputs = e.get("input_sha256", {})
        lane = e.get("lane", "x86")
        compiler = e.get("compiler_sha256") or inputs.get(
            "compilers/linux/compiler" if lane == "x86" else "compilers/linux/arm64/compiler.arm64")
        for row in e.get("rows", []):
            head = row.get("path") or row.get("name")
            if head not in baseline:
                raise ValueError(f"unexpected historical module: {head}")
            direct = ident.startswith("libraries-")
            closure = row.get("closure", [head])
            scope = ("import-and-sentinel execution or facade classification" if direct
                     else "materialized public bodies and closure; no public API execution")
            # A surface receipt's source_sha256 identifies generated fixture text,
            # while a direct import receipt's source_sha256 identifies the module.
            pin_ok = (row.get("source_sha256") == baseline[head]["sha256"] if direct
                      else inputs.get("@library-tree") == baseline_tree_hash)
            closure_ok = all(p in baseline and baseline[p]["sha256"] == current[p] for p in closure)
            label = ("HISTORICAL_SOURCE_MATCH" if pin_ok and closure_ok and baseline[head]["sha256"] == current[head]
                     else "HISTORICAL_SOURCE_DRIFT_OR_UNBOUND")
            for path in sorted(set([head] + closure)):
                if path not in baseline:
                    raise ValueError(f"historical closure contains unknown module: {path}")
                joins[path].append({
                    "gate": ident, "row": head, "compiler_sha256": compiler, "lane": lane,
                    "verification_inputs_sha256": inputs.get("@verification-sources"), "status": label,
                    "relationship": "root" if path == head else "transitive-closure-only",
                    "historical_passed": item.get("status") == "PASS" and row.get("passed") is True,
                    "scope": scope,
                })
    return joins


def compiler_inventory(audit):
    records, sources = [], {}
    for arch, path in SOURCE_FILES.items():
        raw = (ROOT / path).read_bytes()
        lines = raw.decode().splitlines()
        sections = [(i, line[3:].strip(" -")) for i, line in enumerate(lines, 1) if line.startswith("#--")]
        sources[path] = sha(raw)
        for n, (line, heading) in enumerate(sections):
            end = sections[n+1][0]-1 if n+1 < len(sections) else len(lines)
            records.append({
                "id": f"M08.section.{arch}.{n+1}", "target": arch, "title": heading,
                "owner": f"M08 {arch} compiler contract workstream", "source": path,
                "source_sha256": sources[path], "first_line": line, "last_line": end,
                "declared_task_shapes": [x["name"] for x in surface("\n".join(lines[line-1:end]))["inputs"]["column_zero_task_shapes"]],
                "status": "INVENTORIED", "semantic_status": "UNVERIFIED",
            })
    names = [item["id"] for item in audit["checks"]]
    stage_records = [{"id": "M08.compiler." + tag, "owner": "M08 compiler " + tag + " workstream",
                      "required_behavior": statement, "status": "UNVERIFIED",
                      "compiler_inputs": sources, "historical_checks": [name for name in names if any(
                          name == prefix or name.startswith(prefix + "-") or (prefix.endswith("-") and name.startswith(prefix)) for prefix in prefixes)]}
                     for tag, statement, prefixes in STAGES]
    return sources, records, stage_records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--original", required=True, type=Path, help="audit module ledger")
    parser.add_argument("--historical-sweep", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    original = json.loads(args.original.read_bytes())
    audit = json.loads(args.historical_sweep.read_bytes())
    if audit["git_commit"] != BASELINE or not audit["complete_sweep"] or audit["input_drift"]:
        parser.error("expected the complete no-drift baseline sweep")
    expected = {row["module"]:row for row in original["modules"]}
    discovered = {p.relative_to(ROOT).as_posix() for p in (ROOT / "library").rglob("*.sov") if p.is_file()}
    if len(expected) != len(original["modules"]) or len(expected) != original["total"] or discovered != set(expected):
        raise ValueError(f"library census differs: missing {sorted(set(expected)-discovered)}, extra {sorted(discovered-set(expected))}")
    baseline = git_blob_rows(sorted(expected))
    current = {path:sha((ROOT / path).read_bytes()) for path in expected}
    refs = historical_evidence(audit, baseline, current)
    modules = []
    for path, orig in sorted(expected.items()):
        facts = surface((ROOT / path).read_text(encoding="utf-8"))
        modules.append({
            "id": "M08.module:" + path, "source": path, "owner": owner(path, facts["imports"]),
            "obligations": orig["obligations"], "status": "UNVERIFIED",
            "syntax_inventory": facts, "historical_audit": orig,
            "baseline": baseline[path], "current_sha256": current[path],
            "staged_source_delta": baseline[path]["sha256"] != current[path],
            "historical_evidence": refs[path],
        })
    sources, sections, stage_rows = compiler_inventory(audit)
    registry = ROOT / "compilers/registry.json"
    targets = [{"id": "M08.target:" + row["id"], "owner": "M08 target backend " + row["id"],
                "status": "UNVERIFIED", "source_identity": row.get("source"), "executable": row.get("executable"),
                "registry_pack": row.get("driver_pack"), "required": ("Each target requires writer/ABI/"
                "loader failure and runtime cleanup evidence; registration is not validation.")}
               for row in json.loads(registry.read_bytes())["entries"]]
    document = {
        "schema": 1, "kind": "M08-contract-inventory", "baseline": BASELINE,
        "current_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "historical_audit_sha256": sha(args.original.read_bytes()), "historical_sweep_sha256": sha(args.historical_sweep.read_bytes()),
        "current_compiler_source_sha256": sources, "registry_sha256": sha(registry.read_bytes()),
        "module_rows": modules, "compiler_stages": stage_rows, "source_sections": sections, "target_rows": targets,
        "limits": {"syntax": "lexical indexing aids contract review; this is not a verified parser or a semantic proof",
                   "historical": "even matching source/closure rows identify original tools and fixtures only",
                   "branch_coverage": "not measured by this inventory"},
        "counts": {"modules":len(modules), "changed_modules":sum(m["staged_source_delta"] for m in modules),
                   "compiler_stages":len(stage_rows), "compiler_source_sections":len(sections), "target_backends":len(targets),
                   "evidence_relationships":dict(Counter(ref["status"] for m in modules for ref in m["historical_evidence"]))},
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(document, indent=2) + "\n")
    print(json.dumps(document["counts"]))


if __name__ == "__main__":
    main()
