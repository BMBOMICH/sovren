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
COMMON = ["bin/sov.py", "bin/sov_tooling.py", "bin/sov_debug.py", "bin/sov_install.py", "sovren-libraries.lock", "sovren-libraries/registry.json"]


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
    registry = json.loads((ROOT / "sovren-libraries/registry.json").read_bytes())
    if set(registry["files"]) != set(modules):
        raise SystemExit("library registry inventory is stale")
    for name in modules:
        current = digest((ROOT / name).read_bytes().replace(b"\r\n", b"\n"))
        if current != registry["files"][name]["sha256"]:
            raise SystemExit(f"library registry content is stale: {name}")
    library = encode({"schema": 1, "algorithm": "sha256", "text_eol": "lf",
                      "source": registry["source"],
                      "registry_sha256": digest((ROOT / "sovren-libraries/registry.json").read_bytes()),
                      "files": {n: digest((ROOT / n).read_bytes().replace(b"\r\n", b"\n"))
                                for n in modules}})
    files = {}
    for n in sorted(set(COMMON) | {n for profile in PROFILES.values() for n in profile}):
        text = n.endswith((".py", ".sov", ".lock", ".json"))
        data = library if n == "sovren-libraries.lock" else (ROOT / n).read_bytes()
        files[n] = dict(sha256=digest(data.replace(b"\r\n", b"\n") if text else data),
                        text_lf=text)
    release = encode({"schema": 1, "algorithm": "sha256", "common": COMMON,
                      "profiles": PROFILES, "files": files})
    for name, data in (("sovren-libraries.lock", library), ("release-files.json", release)):
        path = ROOT / name
        if args.check:
            if not path.is_file() or path.read_bytes().replace(b"\r\n", b"\n") != data:
                raise SystemExit(f"{name}: pins are stale")
        else:
            path.write_bytes(data)
    print(f"{len(modules)} library source pins; {len(files)} release files; {len(PROFILES)} profiles")


if __name__ == "__main__":
    main()
