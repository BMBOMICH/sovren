#!/usr/bin/env python3
"""Discover and execute the current Sovren documentation examples.

Cross-compilation, guest execution, and native loader results are distinct.
Use --inventory for the complete matrix; a target run does not certify the
other target rows. Each run writes its raw inputs, outputs, images, and hashes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
PLAN = ROOT / "docs/syntax_examples.json"
DOCS = {
    "docs/SYNTAX.md", "docs/LANGUAGE_CONTRACT.md", "docs/RUNTIME_MODEL.md",
    "docs/SECURITY.md", "docs/THREAT_MODEL.md",
}
TARGETS = {"linux", "linux/arm64", "windows"}
MARKER = re.compile(r"<!-- docs-example: ([a-z][a-z0-9-]*) ([a-z][a-z0-9_-]*\.sov) -->")
FENCE = re.compile(r"^\s*([`~]{3,})(.*)$")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def need(ok, message):
    if not ok:
        raise ValueError(message)


def discover():
    plan = json.loads(PLAN.read_bytes())
    need(plan["schema"] == 1, "unknown example manifest schema")
    docs = plan["documents"]
    need(len(docs) == len(DOCS) and set(docs) == DOCS, "active document coverage drift")
    need(set(plan["targets"]) == TARGETS, "target lane declarations changed")
    found = {}
    documents = {}
    for doc in docs:
        path = ROOT / doc
        raw = path.read_bytes()
        lines = raw.decode("utf-8").splitlines(keepends=True)
        documents[doc] = sha(raw)
        i = 0
        while i < len(lines):
            href = f"{doc}:{i + 1}"
            marker = MARKER.fullmatch(lines[i].strip())
            if marker is None:
                need(not FENCE.match(lines[i]) and "<!-- docs-example:" not in lines[i],
                     f"unclassified fence or malformed example marker at {href}")
                i += 1
                continue
            case, filename = marker.groups()
            i += 1
            need(i < len(lines), f"missing code at {href}")
            fence = FENCE.match(lines[i])
            need(fence is not None and fence[2].strip() == "sov" and fence[1].startswith("`"),
                 f"expected a Sovren fence immediately after {href}")
            start = i + 1
            i = start
            while i < len(lines) and lines[i].strip() != fence[1]:
                i += 1
            need(i < len(lines) and start < i, f"empty or unfinished fence at {href}")
            src = "".join(lines[start:i]).encode("utf-8")
            files = found.setdefault(case, {})
            need(filename not in files, f"duplicate fixture {case}/{filename} at {href}")
            files[filename] = {"doc": doc, "source_line": start + 1, "sha256": sha(src), "bytes": src}
            i += 1
    need(bool(found) and set(found) == set(plan["cases"]),
         f"case inventory disagrees: missing={sorted(plan['cases'].keys() - found.keys())}; "
         f"extra={sorted(found.keys() - plan['cases'].keys())}")
    for name, spec in plan["cases"].items():
        scopes = spec["targets"]
        need(bool(scopes) and len(set(scopes)) == len(scopes) and set(scopes) <= TARGETS,
             f"empty, duplicated, or unknown targets for {name}")
        need(spec["entry"] in found[name], f"entry missing for {name}")
        mode = spec["mode"]
        need((mode == "run" and spec["exit"] in range(256) and "stdout" in spec)
             or (mode == "reject" and spec["exit"] in range(1, 124) and spec.get("diagnostic")),
             f"empty or invalid oracle for {name}")
    return plan, found, documents


def image_matches(raw, target):
    if target == "windows":
        if len(raw) < 64 or raw[:2] != b"MZ":
            return False
        pe = int.from_bytes(raw[0x3c:0x40], "little")
        return raw[pe:pe + 6] == b"PE\0\0\x64\x86"
    mach = 183 if target == "linux/arm64" else 62
    return raw.startswith(b"\x7fELF\x02\x01") and int.from_bytes(raw[18:20], "little") == mach


def identified(path):
    raw = path.read_bytes()
    return {"path": str(path), "sha256": sha(raw), "bytes": len(raw)}


def save_run(folder, kind, cmd, rc, stdout, stderr, status=None):
    def save(stream, data):
        p = folder / (kind + "." + stream)
        p.write_bytes(data)
        return {"file": p.name, "sha256": sha(data), "bytes": len(data)}
    return dict(argv=list(map(str, cmd)), rc=rc, stdout=save("stdout", stdout), stderr=save("stderr", stderr),
                status=status or ("timeout" if rc == 124 else "signal" if rc < 0 else "exit"))


def local_run(folder, kind, *args):
    cmd = [str(a) for a in ("timeout", "-k", "2s", "15s", *args)]
    try:
        proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, timeout=18)
        return save_run(folder, kind, cmd, proc.returncode, proc.stdout, proc.stderr)
    except subprocess.TimeoutExpired as ex:
        return save_run(folder, kind, cmd, 124, ex.stdout or b"", ex.stderr or b"", "timeout")
    except OSError as ex:
        return save_run(folder, kind, cmd, 125, b"", str(ex).encode(), "unavailable")


def raw_stream(folder, row, kind):
    return (folder / row[kind]["file"]).read_bytes()


def evaluate(folder, spec, entry):
    build = entry["compile"]
    image = entry.get("artifact")
    if spec["mode"] == "reject":
        err = raw_stream(folder, build, "stderr")
        wanted = spec["diagnostic"].encode("utf-8")
        positioned = re.search(rb"\.sov:[1-9][0-9]*:[1-9][0-9]*: error:", err)
        return (build["rc"] == spec["exit"] and build["status"] == "exit"
                and wanted in err and positioned is not None and image is None)
    if build["rc"] != 0 or build["status"] != "exit" or image is None or not image["format_matches"]:
        return False
    run = entry["run"]
    return (run["rc"] == spec["exit"] and run["status"] == "exit"
            and raw_stream(folder, run, "stdout") == spec["stdout"].encode("utf-8")
            and raw_stream(folder, run, "stderr") == b"")


def safe_relative(path, repo=ROOT):
    return path.relative_to(repo).as_posix()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", action="store_true")
    parser.add_argument("--target", choices=sorted(TARGETS), default="linux")
    parser.add_argument("--compiler", type=Path,
                        help="override with a single-target compiler artifact")
    parser.add_argument("--evidence-dir", type=Path)
    parser.add_argument("--arm64-kernel", type=Path)
    parser.add_argument("--arm64-sysroot", type=Path, default=Path("/usr/aarch64-linux-gnu/lib"))
    parser.add_argument("--windows-scratch", type=Path,
                        help="existing directory visible to the native Windows loader")
    args = parser.parse_args()
    plan, found, doc_pins = discover()
    inventory = [
        dict(id=case, target=t, expectation=plan["cases"][case],
             sources={k: {p: v for p, v in f.items() if p != "bytes"} for k, f in found[case].items()})
        for case, spec in plan["cases"].items() for t in spec["targets"]]
    if args.inventory:
        print(json.dumps({"documents": doc_pins, "fences": sum(map(len, found.values())),
                          "logical_cases": len(found), "target_rows": inventory}, indent=2))
        return 0
    if not args.evidence_dir:
        parser.error("--evidence-dir required for a target run")
    out = args.evidence_dir.resolve()
    out.mkdir(parents=False, exist_ok=False)
    target = args.target
    target_rows = [r for r in inventory if r["target"] == target]
    need(target_rows, f"no example rows for {target}")
    other = [dict(r, status="NOT_RUN_THIS_TARGET_RUN") for r in inventory if r["target"] != target]
    cap = 1 << 30
    _, old = resource.getrlimit(resource.RLIMIT_AS)
    cap = cap if old == resource.RLIM_INFINITY else min(old, cap)
    # The guest runner caps its VM process and inside-guest children separately.
    # A 1 GiB host hard limit would prevent QEMU from allocating guest RAM.
    if target != "linux/arm64":
        resource.setrlimit(resource.RLIMIT_AS, (cap, cap))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    receipt = {"schema": 1, "host": list(os.uname()), "target": target,
               "environment": plan["targets"][target], "documents": doc_pins,
               "plan": identified(PLAN), "harness": identified(Path(__file__).resolve()),
               "discovered_fences": sum(map(len, found.values())), "logical_cases": len(found),
               "target_inventory_rows": len(inventory), "selected_rows": len(target_rows),
               "source_revision": subprocess.check_output(["git", "rev-parse", "HEAD"],
                                                           cwd=ROOT, text=True).strip(),
               "working_diff_sha256": sha(subprocess.check_output(["git", "diff", "HEAD", "--binary"], cwd=ROOT)),
               "not_run_in_this_target_receipt": other, "rows": []}
    pack_dir = ROOT / "compilers/drivers"
    build_prefix = []
    if args.compiler:
        compiler = args.compiler.resolve()
    elif target == "linux/arm64":
        compiler = ROOT / "compilers/linux/arm64/compiler.arm64"
    else:
        compiler = ROOT / "compilers/linux/compiler"
        if target == "windows":
            build_prefix = ["--target", "windows"]
            index = pack_dir / "index.json"
            rows = [x for x in json.loads(index.read_text())["images"]
                    if x["target"] == "windows" and x["host"] == "linux-x64"]
            need(len(rows) == 1, "missing unique Windows cross compiler")
            receipt["dispatch_compiler"] = identified(ROOT / rows[0]["executable"])
            receipt["compiler_image_index"] = identified(index)
    try:
        receipt["compiler"] = identified(compiler)
        for case in target_rows:
            name = case["id"]
            folder = out / name
            folder.mkdir()
            for filename, record in found[name].items():
                (folder / filename).write_bytes(record["bytes"])
            receipt["rows"].append(dict(case, status="OPEN"))

        if target == "linux/arm64":
            need(args.arm64_kernel is not None, "ARM64 requires --arm64-kernel for a real guest kernel")
            from arm64_guest import run_guest
            inputs = {"compiler": compiler, "tools/fast/rt_arm64.sov": ROOT / "tools/fast/rt_arm64.sov"}
            inputs.update({safe_relative(p): p for p in (ROOT / "library").rglob("*.sov")})
            commands, exports = [], []
            for row in receipt["rows"]:
                name, spec = row["id"], row["expectation"]
                inputs.update({f"src/{name}/{f}": out / name / f for f in found[name]})
                image = f"image-{name}"
                exports.append(image)
                commands.append(["/job/compiler", f"/job/src/{name}/{spec['entry']}", "-o", f"/job/{image}"])
                if spec["mode"] == "run":
                    if name == "extern-c":
                        sysroot = args.arm64_sysroot.resolve()
                        inputs["loader"] = sysroot / "ld-linux-aarch64.so.1"
                        inputs["sysroot/libc.so.6"] = sysroot / "libc.so.6"
                        argv = ["/job/loader", "--inhibit-cache", "--library-path", "/job/sysroot", f"/job/{image}"]
                        row["loader_scope"] = "explicit guest loader and pinned guest libc; native PT_INTERP untested"
                    else:
                        argv = [f"/job/{image}"]
                    commands.append(argv)
            results, artifacts = run_guest(kernel=args.arm64_kernel, inputs=inputs,
                                           commands=commands, exports=exports, evidence=out / "guest")
            i = 0
            for row, raw in zip(receipt["rows"], artifacts, strict=True):
                folder = out / row["id"]
                kinds = ("compile", "run") if row["expectation"]["mode"] == "run" else ("compile",)
                for kind in kinds:
                    result = results[i]
                    row[kind] = save_run(folder, kind, commands[i], result["rc"],
                                         result["stdout"], result["stderr"], result["status"])
                    i += 1
                if raw is not None:
                    image = folder / "program"
                    image.write_bytes(raw)
                    row["artifact"] = dict(identified(image), format_matches=image_matches(raw, target))
            need(i == len(results), "unused ARM64 guest result")
        else:
            windows = target == "windows"
            if windows:
                need(args.windows_scratch is not None, "native Windows lane requires --windows-scratch")
                receipt["windows_host"] = local_run(out, "windows-version", "cmd.exe", "/d", "/c", "ver")
                need(receipt["windows_host"]["rc"] == 0, "native Windows command unavailable")
            with tempfile.TemporaryDirectory(prefix="sov-docs-win-" if windows else "sov-docs-",
                                             dir=args.windows_scratch if windows else None) as td:
                for row in receipt["rows"]:
                    folder = out / row["id"]
                    spec = row["expectation"]
                    build = Path(td) / row["id"]
                    build.mkdir()
                    for filename in found[row["id"]]:
                        shutil.copyfile(folder / filename, build / filename)
                    image = build / ("program.exe" if windows else "program")
                    row["compile"] = local_run(folder, "compile", compiler, *build_prefix,
                                              build / spec["entry"], "-o", image)
                    if image.exists():
                        raw = image.read_bytes()
                        saved = folder / image.name
                        saved.write_bytes(raw)
                        row["artifact"] = dict(identified(saved), format_matches=image_matches(raw, target))
                        if (spec["mode"] == "run" and row["compile"]["rc"] == 0
                                and row["artifact"]["format_matches"]):
                            row["run"] = local_run(folder, "run", image)
        for row in receipt["rows"]:
            ok = evaluate(out / row["id"], row["expectation"], row)
            row["status"] = "PASS" if ok else "FAIL"
        receipt["pass"] = sum(row["status"] == "PASS" for row in receipt["rows"])
        receipt["status"] = "PASS" if receipt["pass"] == len(target_rows) else "FAIL"
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as ex:
        receipt["error"] = str(ex)
        receipt["status"] = "BLOCKED_OR_INCOMPLETE"
    finally:
        (out / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
        (out / "manifest.sha256").write_text("".join(
            f"{sha(p.read_bytes())}  {safe_relative(p, out)}\n" for p in sorted(out.rglob("*"))
            if p.is_file() and p.name != "manifest.sha256"))
    print(f"{target}: {receipt.get('pass', 0)}/{len(target_rows)} verified; "
          f"{len(inventory)} total declared case/target rows; {receipt['status']}")
    return 0 if receipt["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
