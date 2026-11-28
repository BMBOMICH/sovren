#!/usr/bin/env python3
"""Check current Agent 8 artifact/evidence links without compiling or caching."""
import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import subprocess
import pack_compiler

ROOT = Path(__file__).resolve().parents[2]
DATE = "2026-11-27"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(args):
    result = subprocess.run(["timeout", "-k", "2s", "15s", *map(str, args)],
                            cwd=ROOT, capture_output=True,
                            env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"), timeout=18)
    if result.returncode:
        raise ValueError((args, result.returncode, result.stdout.decode(errors="replace"),
                          result.stderr.decode(errors="replace")))
    return result.stdout.decode()


def audit():
    files = set(run(["git", "diff", "43018ab", "--name-only"]).splitlines())
    files.update(run(["git", "ls-files", "--others", "--exclude-standard"]).splitlines())
    sources = {}
    for name in sorted(files):
        path = ROOT / name
        if name.startswith("work/"):
            continue
        if path.is_file() and path.suffix in (".py", ".sov", ".S", ".c", ".h", ".mjs", ".sh"):
            if path.suffix == ".py":
                ast.parse(path.read_bytes(), filename=name)
            sources[name] = sha(path)
    protected = {
        "compilers/linux/compiler.old-cport": "4a2861c3502b18a10a4dd44f2fa69701a107146a52d7afcfa6603c1b589314e7",
        "compilers/linux/arm64/compiler": "830c1b6db13dd02187205db2027f9f0084502d587c019a6c0634c1b4d402ccd4",
    }
    for name, digest in protected.items():
        if sha(ROOT / name) != digest or run(["git", "diff", "43018ab", "--", name]):
            raise ValueError("protected artifact changed: " + name)
    directory = ROOT / "tools/fast/evidence"
    def proof(kind):
        return json.loads((directory / ("agent8-" + kind + "-" + DATE + ".json")).read_bytes())
    fleet = proof("fleet")
    if fleet["target_count"] != 39 or fleet["expected_container_counts"] != {"yes": 39}:
        raise ValueError("incomplete fleet")
    rows = {row["id"]: row for row in fleet["rows"]}
    if any("qnx" in target.lower() for target in rows):
        raise ValueError("QNX in fleet")
    compiler = sha(ROOT / "compilers/linux/compiler")
    if compiler != proof("core")["compiler_sha256"] or compiler != proof("tooling")["compiler_sha256"]:
        raise ValueError("stale core/tooling evidence")
    packed = proof("packed")
    if (compiler != packed["sha256"] or packed["bytes"] > 100000
            or packed["bytes"] != (ROOT / "compilers/linux/compiler").stat().st_size
            or hashlib.sha256(pack_compiler.unpack(ROOT / "compilers/linux/compiler")).hexdigest() != packed["raw_sha256"]
            or packed["raw_sha256"] != proof("core")["raw_compiler_sha256"]
            or not packed["fixed_point"] or packed["runtime_wx_violations"]
            or packed["extra_runtime_execs"]):
        raise ValueError("complete compiler/raw payload receipt mismatch")
    for target in ("dragonfly", "freebsd", "haiku", "illumos", "netbsd",
                   "openbsd", "redox", "serenityos", "sovrenos"):
        item, row = proof("foreign-" + target), rows["operating-systems/" + target]
        if (item["compiler_sha256"] != row["driver_sha256"]
                or item["image"]["sha256"] != row["image_sha256"]
                or row["native_verified"]):
            raise ValueError("foreign artifact/evidence mismatch: " + target)
    direct = {}
    for target, row in rows.items():
        if target.startswith("apple/"):
            item = proof("macho-" + target.split("/")[-1])
            if item["driver_sha256"] != row["driver_sha256"] or row["native_verified"]:
                raise ValueError("stale or overclaimed Apple receipt: " + target)
            hello = next(r for r in item["rows"] if r["fixture"] == "hello")
            if hello["sha256"] != row["image_sha256"]:
                raise ValueError("Apple image mismatch: " + target)
            if not all(r["pie"] and r["wx"] and r["nx_stack"] and r["ad_hoc_runtime_signature"] for r in item["rows"]):
                raise ValueError("Apple hardening failure: " + target)
        if target.startswith("webassembly/"):
            profile = target.split("/")[-1]
            item = proof("wasm-direct-" + profile)
            if item["driver_sha256"] != row["driver_sha256"] or row["native_verified"]:
                raise ValueError("stale or overclaimed Wasm receipt: " + target)
            for case in item["rows"]:
                if not case["valid"]:
                    raise ValueError("invalid Wasm receipt")
                direct[profile, case["fixture"]] = (item["driver_sha256"], case["sha256"], case["expected_stdout"])
    if sha(ROOT / "compilers/webassembly/wasm32-part1/compiler") != sha(ROOT / "compilers/webassembly/webassembly-system-interface/compiler"):
        raise ValueError("default Wasm entry is not the direct native WASI driver")
    engine_rows = proof("wasm-native")["rows"]
    if {(r["profile"], r["fixture"]) for r in engine_rows} != set(direct) or len(engine_rows) != len(direct):
        raise ValueError("incomplete or duplicated Wasm engine evidence")
    for item in engine_rows:
        if (direct.get((item["profile"], item["fixture"])) !=
                (item["driver_sha256"], item["image_sha256"], item["stdout"])
                or item["rc"] != 0 or item["native_verified"]):
            raise ValueError("unlinked Wasm engine evidence")
    browser = proof("browser-native")
    if (browser["runtime_sha256"] != sha(ROOT / "tools/wasm/sovren-runtime.mjs")
            or browser["driver_sha256"] != rows["webassembly/browser"]["driver_sha256"]):
        raise ValueError("stale browser runtime/driver evidence")
    for item in browser["rows"]:
        expected = direct.get(("browser", item["fixture"]))
        if not expected or (item["image_sha256"], item["stdout"]) != expected[1:] or item["rc"]:
            raise ValueError("unlinked Chrome raw-module evidence")
    regen = proof("wasm-regeneration")
    if regen["writer_sha256"] != sha(ROOT / "tools/fast/wasm_writer.sov"):
        raise ValueError("stale generated .sov writer")
    pe, windows = proof("pe"), proof("windows-native")
    if pe["compiler_sha256"] != sha(ROOT / "compilers/windows/compiler"):
        raise ValueError("stale PE driver")
    if (windows["compiler_sha256"] != sha(ROOT / "compilers/windows/compiler.exe")
            or pe["native_compiler_sha256"] != windows["compiler_sha256"]
            or not windows["fixed_point"]
            or any(r["image_sha256"] != windows["compiler_sha256"] or r["rc"] for r in windows["generations"])):
        raise ValueError("unlinked native Windows compiler fixed point")
    for item in windows["rows"]:
        if item["image_sha256"] != pe["images"][item["fixture"]]["sha256"] or item["rc"] != 0:
            raise ValueError("unlinked PE native evidence")
    entropy = next(r for r in windows["rows"] if r["fixture"] == "entropy")
    if entropy["source_sha256"] != sha(ROOT / "tools/fast/fixtures/windows_entropy.sov"):
        raise ValueError("stale entropy fixture")
    windows_cli = proof("windows-cli")
    if (not windows_cli["passed"] or windows_cli["compiler_sha256"] != windows["compiler_sha256"]
            or windows_cli["release_manifest_sha256"] != sha(ROOT / "release-files.json")):
        raise ValueError("stale native Windows installation/CLI evidence")
    if any(not row["passed"] for row in proof("tooling")["rows"]):
        raise ValueError("failed tooling evidence")
    regression = proof("regression")
    if regression["passed"] != regression["total"] or regression["compiler_sha256"]["compilers/linux/compiler"] != compiler:
        raise ValueError("failed or stale regression sweep")
    pins = run(["python3", "-B", "tools/release_pins.py", "--check"]).strip()
    cache = run(["python3", "-B", "tools/no_cache_policy.py"]).strip()
    run(["git", "diff", "--check"])
    run(["git", "diff", "--cached", "--check"])
    for row in fleet["rows"]:
        if sha(ROOT / row["driver"]) != row["driver_sha256"]:
            raise ValueError("stale fleet driver: " + row["id"])
    modes = ["sov", "bin/sov", "bin/sov.py", "compilers/linux/arm64/compiler.hosted",
             "compilers/webassembly/wasm32-part1/compiler"]
    modes += [row["driver"] for row in fleet["rows"] if row["id"].startswith("webassembly/")]
    for name in modes:
        mode = run(["git", "ls-files", "--stage", "--", name]).split()[0]
        if mode != "100755" or not os.access(ROOT / name, os.X_OK):
            raise ValueError("nonexecutable entry: " + name)
    evidence = {}
    for path in sorted(directory.glob("agent8-*" + DATE + ".json")):
        if path.name == "agent8-final-audit-" + DATE + ".json":
            continue
        json.loads(path.read_bytes())
        evidence[path.name] = sha(path)
    return {"schema": 1, "date": DATE, "passed": True, "source_sha256": sources,
            "protected_sha256": protected, "evidence_sha256": evidence,
            "release_pins": pins, "no_cache_policy": cache,
            "target_count": len(rows), "staged_executable_modes": modes,
            "scope": "Current source parse, mode, pin, protected-artifact and evidence-link checks; no additional foreign-kernel or full-language certification"}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output", required=True, type=Path)
    args = ap.parse_args()
    data = audit()
    args.output.write_text(json.dumps(data, indent=2) + "\n")
    print("final audit: passed; 39 target records; current hashes, pins, modes and no-cache policy")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
