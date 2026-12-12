#!/usr/bin/env python3
"""Independently derive the ten bridged Linux-hosted drivers; never install them."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shlex
import shutil
import struct
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]
INDEX = "compilers/drivers/index.json"
LOCK = "tools/fast/targets/bridge-toolchain-ubuntu-24.04.json"
SEED = "compilers/linux/compiler"
BACKEND = "compilers/linux/compiler"
TARGETS = ("dragonfly", "freebsd", "haiku", "illumos", "netbsd", "openbsd",
           "redox", "serenityos", "sovrenos", "windows")
PROGRAMS = ("gcc", "as", "ld", "nm", "readelf", "objcopy", "timeout", "python3")


def sha(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def run(args, *, root=ROOT, env=None, seconds=15):
    command = ["/usr/bin/timeout", "-k", "2s", f"{seconds}s", *map(str, args)]
    proc = subprocess.run(command, cwd=root, env=env, capture_output=True, timeout=seconds + 3)
    return command, proc


def tool_env(tmp):
    return {"PATH": "/usr/bin:/bin", "LC_ALL": "C", "LANG": "C", "TZ": "UTC",
            "TMPDIR": str(tmp), "PYTHONDONTWRITEBYTECODE": "1"}


def probe(args, env):
    command, p = run(args, env=env)
    if p.returncode:
        raise ValueError(f"tool probe failed: {command!r}, exit {p.returncode}: {p.stderr!r}")
    return p.stdout.decode("utf-8")


def toolchain(env):
    paths = {name: Path(shutil.which(name, path=env["PATH"])).resolve() for name in PROGRAMS}
    gcc = paths["gcc"]
    for key, program in (("cc1", "cc1"), ("gcc-as", "as")):
        child = probe([gcc, "-print-prog-name=" + program], env).strip()
        paths[key] = Path(child if Path(child).is_absolute() else shutil.which(child, path=env["PATH"])).resolve()
    deps = {}
    for path in sorted(set(paths.values())):
        _, p = run(["/usr/bin/ldd", path], env=env)
        if p.returncode:
            raise ValueError(f"cannot resolve dynamic dependencies of {path}: {p.stderr!r}")
        text = p.stdout.decode("utf-8")
        if "not found" in text:
            raise ValueError(f"missing tool dependency for {path}")
        deps.update({str(Path(name).resolve()): sha(name) for name in re.findall(r"(?:=>\s+|^\s*)(/\S+)\s+\(", text, re.M)})
    return {"schema": 1, "triplet": probe([gcc, "-dumpmachine"], env).strip(),
            "sysroot": probe([gcc, "-print-sysroot"], env).strip() or "/",
            "versions": {name: probe([paths[name], "--version"], env).splitlines()[0] for name in PROGRAMS},
            "programs": {name: {"path": str(path), "sha256": sha(path)} for name, path in paths.items()},
            "dynamic_dependencies": deps,
            "package_versions": probe(["/usr/bin/dpkg-query", "-W", "gcc-13-x86-64-linux-gnu",
              "binutils-x86-64-linux-gnu", "libc6", "libgcc-13-dev", "python3.12-minimal", "coreutils"], env).splitlines()}


def verify_toolchain(env):
    selected = toolchain(env)
    expected = json.loads((ROOT / LOCK).read_bytes())
    if selected != expected:
        changed = [name for name in sorted(set(selected) | set(expected)) if selected.get(name) != expected.get(name)]
        raise ValueError("bridge toolchain differs from pinned Ubuntu environment: " + ", ".join(changed))
    return selected


def regular(path):
    return path.is_file() and not path.is_symlink() and path.stat().st_size > 0


def require_host_image(path):
    if not regular(path):
        raise ValueError(f"missing, empty or nonregular driver output: {path}")
    with path.open("rb") as stream:
        header = stream.read(64)
    if len(header) != 64 or header[:6] != b"\x7fELF\x02\x01" or struct.unpack_from("<H", header, 18)[0] != 62:
        raise ValueError(f"expected an x86-64 Linux host image: {path}")


def selected_packs(targets):
    index = json.loads((ROOT / INDEX).read_bytes())
    ids = {name if name == "windows" else "operating-systems/" + name: name for name in targets}
    out = {}
    for row in index["images"]:
        name = ids.get(row["target"])
        if name and row["host"] == "linux-x64":
            if name in out:
                raise ValueError(f"duplicate compiler identity: {name}")
            path = ROOT / row["executable"]
            if not regular(path) or path.stat().st_size != row["bytes"] or sha(path) != row["sha256"]:
                raise ValueError(f"installed compiler differs from index: {path}")
            out[name] = (row, path)
    if set(out) != set(targets):
        raise ValueError("missing selected compiler identity")
    return out


def input_paths(targets, rows):
    fast = ROOT / "tools/fast"
    paths = {INDEX, BACKEND, SEED, LOCK, "tools/build_windows_port.py", "compilers/windows/rt.sov",
             "tools/native_bsd_entry.S", "tools/native_haiku_call.S", "tools/native_windows_entry.S",
             "tools/native_windows_runtime.c", "tools/abi/redox-0.5.4/native_constants.h",
             "tools/abi/serenityos/native_constants.h"}
    paths.update("tools/native_" + name + "_runtime.c" for name in targets if name != "windows")
    if "sovrenos" in targets:
        paths.add("tools/fast/kernels/canary_sovrenos.S")
    paths.update(p.relative_to(ROOT).as_posix() for p in fast.iterdir() if p.suffix in (".py", ".sov", ".inc", ".S"))
    for item, path in rows.values():
        paths.add(path.relative_to(ROOT).as_posix()); paths.add(item["source"])
        runtime = (ROOT / item["source"]).with_name("rt.sov")
        if runtime.is_file():
            paths.add(runtime.relative_to(ROOT).as_posix())
    paths.update(p.relative_to(ROOT).as_posix() for p in (ROOT / "library").rglob("*.sov"))
    return sorted(paths)


def preprocessor_inputs(paths, env):
    result = {}
    for path in paths:
        if not path.startswith(("tools/native_", "tools/fast/kernels/")) or not path.endswith((".c", ".S")):
            continue
        dependencies = probe(["gcc", "-M", "-ffreestanding", path], env).replace("\\\n", "")
        names = shlex.split(dependencies.split(":", 1)[1])
        if path not in names or any(name not in paths for name in names):
            raise ValueError(f"unpinned preprocessor dependency: {path}: {names!r}")
        result[path] = {name: sha(ROOT / name) for name in names}
    return result


def build_pair(target, row, installed, artifacts, env):
    compiler_seed = ROOT / BACKEND
    require_host_image(compiler_seed)
    attempts = []
    for repetition in (1, 2):
        out = artifacts / target / str(repetition)
        out.mkdir(parents=True)
        compiler, source = out / "compiler", out / "compiler.sov"
        builder = "tools/fast/build_windows_full.py" if target == "windows" else "tools/fast/build_foreign.py"
        arguments = [sys.executable, "-B", ROOT / builder]
        if target != "windows":
            arguments.append(target)
        trace = out / "execve.log"
        arguments.extend(["-o", compiler, "--source-output", source, "--compiler", compiler_seed])
        # Raw exec records also show GCC subprograms, flags and subprocess exits.
        traced = ["/usr/bin/strace", "-f", "-s", "4096", "-e", "trace=execve,exit_group", "-o", trace, *arguments]
        command, proc = run(traced, env=env, seconds=90)
        (out / "stdout").write_bytes(proc.stdout); (out / "stderr").write_bytes(proc.stderr)
        attempt = {"command": command, "rc": proc.returncode,
                   "stdout_sha256": sha(out / "stdout"), "stderr_sha256": sha(out / "stderr"),
                   "trace_sha256": sha(trace) if trace.is_file() else None,
                   "artifact_dir": str(out), "artifacts": {}}
        if not proc.returncode:
            require_host_image(compiler)
            expected = [compiler, source] + ([out / "rt.sov"] if target != "windows" else [])
            if not all(map(regular, expected)):
                raise ValueError(f"{target}: builder did not produce complete sources and compiler")
            attempt["artifacts"] = {path.name: {"bytes": path.stat().st_size, "sha256": sha(path)} for path in expected}
            attempt["builder"] = json.loads(proc.stdout)
            for field, file in [("compiler", "compiler"), ("source", "compiler.sov")] + (
                    [("runtime", "rt.sov")] if target != "windows" else []):
                if attempt["builder"][field + "_sha256"] != attempt["artifacts"][file]["sha256"]:
                    raise ValueError(f"{target}: builder receipt does not match {file}")
        attempts.append(attempt)
    repeated = bool(attempts[0]["artifacts"]) and attempts[0]["artifacts"] == attempts[1]["artifacts"]
    if repeated:
        one, two = (Path(attempt["artifact_dir"]) for attempt in attempts)
        repeated = all((one / name).read_bytes() == (two / name).read_bytes()
                       for name in attempts[0]["artifacts"])
    matches = repeated and (one / "compiler").read_bytes() == installed.read_bytes()
    source_matches = repeated and (one / "compiler.sov").read_bytes() == (ROOT / row["source"]).read_bytes()
    return {"target": target, "installed": installed.relative_to(ROOT).as_posix(), "installed_sha256": row["sha256"],
            "compiler_seed": str(compiler_seed), "compiler_seed_sha256": sha(compiler_seed),
            "source_retained": row["source"], "source_retained_sha256": sha(ROOT / row["source"]),
            "source_matches_retained": source_matches, "repeated_raw_identical": repeated,
            "matches_installed_raw": matches, "attempts": attempts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", action="append", choices=TARGETS)
    parser.add_argument("--artifacts", required=True, type=Path, help="new directory outside the source tree")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    targets = args.target or TARGETS
    if len(set(targets)) != len(targets):
        parser.error("duplicate requested targets")
    artifacts = args.artifacts.resolve()
    if artifacts.is_relative_to(ROOT):
        parser.error("artifacts must be outside the source tree")
    artifacts.mkdir(parents=True)
    tmp = artifacts / "tmp"
    tmp.mkdir(mode=0o700)
    env = tool_env(tmp)
    report = {"schema": 1, "kind": "bridged-driver-reproduction", "source_root": str(ROOT),
              "host": platform.platform(), "strace_sha256": sha("/usr/bin/strace"), "rows": [],
              "pass_all": False, "stable_candidates": False, "errors": []}
    try:
        report["toolchain"] = verify_toolchain(env)
        packs = selected_packs(targets)
        paths = input_paths(targets, packs)
        before = {name: sha(ROOT / name) for name in paths}
        report["input_sha256"] = before
        report["freestanding_preprocessor_inputs"] = preprocessor_inputs(paths, env)
        report["input_manifest_sha256"] = hashlib.sha256(json.dumps(before, sort_keys=True).encode()).hexdigest()
        report["revision"] = subprocess.run(["/usr/bin/git", "rev-parse", "HEAD"], cwd=ROOT,
                                             capture_output=True, text=True).stdout.strip() or None
        for target in targets:
            try:
                report["rows"].append(build_pair(target, *packs[target], artifacts, env))
            except (OSError, ValueError, subprocess.SubprocessError, KeyError) as error:
                report["errors"].append({"target": target, "error": str(error)})
        report["input_drift"] = before != {name: sha(ROOT / name) for name in paths}
        report["toolchain_drift"] = report["toolchain"] != toolchain(env)
        report["stable_candidates"] = (not report["errors"] and len(report["rows"]) == len(targets)
                                        and not report["input_drift"] and not report["toolchain_drift"]
                                        and all(r["repeated_raw_identical"] for r in report["rows"]))
        report["pass_all"] = report["stable_candidates"] and all(r["matches_installed_raw"] and r["source_matches_retained"]
                                                                  for r in report["rows"])
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        report["errors"].append({"error": str(error)})
    try:
        tmp.rmdir()
    except OSError as error:
        report["errors"].append({"error": f"temporary build directory was not cleaned: {error}"})
        report.update(stable_candidates=False, pass_all=False)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, sort_keys=True, indent=2) + "\n")
    print(json.dumps({"requested": len(targets), "rows": len(report["rows"]), "pass_all": report["pass_all"],
                      "stable_candidates": report["stable_candidates"], "errors": report["errors"]}))
    return 0 if report["pass_all"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
