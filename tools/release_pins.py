#!/usr/bin/env python3
"""Generate local SHA-256 pins from tracked source and packaged drivers."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
PROFILES = {
    "linux-x64": ["compilers/linux/compiler", "tools/fast/rt.sov"],
    "linux-arm64": ["compilers/linux/arm64/compiler.arm64", "tools/fast/rt_arm64.sov"],
    "windows-x64": ["compilers/windows/compiler.exe", "compilers/windows/runtime.sov",
                    "compilers/windows/rt.sov", "compilers/windows/windows_runtime_native.sov",
                    "tools/fast/rt.sov"],
}
# Packs are explicit release inputs, not downloaded or regenerated at runtime.
PACK_INDEX = json.loads((ROOT / "compilers/drivers/index.json").read_text())
for _profile, _host in (("linux-x64", "linux-x64"), ("linux-arm64", "linux-arm64"), ("windows-x64", "win-x64")):
    PROFILES[_profile] += ["compilers/drivers/" + row["file"] for row in PACK_INDEX["packs"] if row["host"] == _host]
PROFILES["linux-x64"] += ["compilers/linux/arm64/compiler.hosted", "tools/fast/rt_arm64.sov", "tools/fast/core_driver_runtime.sov"]
for _path in sorted((ROOT / "compilers").rglob("rt.sov")):
    if "drivers" not in _path.parts:
        _rel = _path.relative_to(ROOT).as_posix()
        if _rel not in PROFILES["linux-x64"]:
            PROFILES["linux-x64"].append(_rel)
COMMON = ["compilers/drivers/index.json", "bin/sov.py", "bin/sov_tooling.py", "bin/sov_debug.py", "bin/sov_install.py", "library/stdlib.lock", "library/registry.json"]


def native_public_sources(names):
    sources = sorted({name for name in names if name.startswith("library/native/")
                      and Path(name).suffix in {".c", ".h"}})
    if "library/native/sovren_webgpu.c" in sources and "library/native/sovren_webgpu.h" not in sources:
        raise ValueError("the WebGPU adapter source requires its public sovren_webgpu.h header")
    return sources


COMMON += native_public_sources(subprocess.check_output(
    ["git", "ls-files", "-z", "--", "library/native"], cwd=ROOT).decode().split("\0"))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(doc):
    return (json.dumps(doc, sort_keys=True, indent=2) + "\n").encode()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    paths = subprocess.check_output(["git", "ls-files", "-z", "--", "library"], cwd=ROOT)
    modules = sorted(n for n in paths.decode("utf-8").split("\0") if n.endswith(".sov"))
    registry = json.loads((ROOT / "library/registry.json").read_bytes())
    if set(registry["files"]) != set(modules):
        raise SystemExit("library registry inventory is stale")
    for name in modules:
        current = digest((ROOT / name).read_bytes().replace(b"\r\n", b"\n"))
        if current != registry["files"][name]["sha256"]:
            raise SystemExit(f"library registry content is stale: {name}")
    library = encode({"schema": 1, "algorithm": "sha256", "text_eol": "lf",
                      "source": registry["source"],
                      "registry_sha256": digest((ROOT / "library/registry.json").read_bytes()),
                      "files": {n: digest((ROOT / n).read_bytes().replace(b"\r\n", b"\n"))
                                for n in modules}})
    files = {}
    for n in sorted(set(COMMON) | {n for profile in PROFILES.values() for n in profile}):
        text = n.endswith((".py", ".sov", ".lock", ".json", ".c", ".h"))
        data = library if n == "library/stdlib.lock" else (ROOT / n).read_bytes()
        files[n] = dict(sha256=digest(data.replace(b"\r\n", b"\n") if text else data),
                        text_lf=text)
    release = encode({"schema": 1, "algorithm": "sha256", "common": COMMON,
                      "profiles": PROFILES, "files": files})
    for name, data in (("library/stdlib.lock", library), ("release-files.json", release)):
        path = ROOT / name
        if args.check:
            if not path.is_file() or path.read_bytes().replace(b"\r\n", b"\n") != data:
                raise SystemExit(f"{name}: pins are stale")
        else:
            path.write_bytes(data)
    print(f"{len(modules)} library source pins; {len(files)} release files; {len(PROFILES)} profiles")


if __name__ == "__main__":
    main()
