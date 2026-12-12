#!/usr/bin/env python3
"""Report complete standalone compiler and installed-profile byte inventories.

The kernel loads each compiler directly. Offline release hashes pin the full
images; no backend sidecar, startup pack verifier or compiler size cap remains.
"""
import hashlib
import json
import lzma
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/fast"))


def identity(path):
    raw = path.read_bytes()
    return dict(path=str(path.relative_to(ROOT)), bytes=len(raw),
                sha256=hashlib.sha256(raw).hexdigest())


def inventory():
    index = json.loads((ROOT / "compilers/drivers/index.json").read_text())
    release = json.loads((ROOT / "release-files.json").read_text())
    library = json.loads((ROOT / "library/stdlib.lock").read_text())
    cores = [identity(ROOT / name) for name in (
        "compilers/linux/compiler", "compilers/linux/arm64/compiler.arm64",
        "compilers/windows/compiler.exe")]
    images = [identity(ROOT / row["executable"])
              for row in sorted(index["images"], key=lambda row: row["executable"])]
    backend = ROOT / "compilers/linux/compiler"
    profiles = {}
    for name, paths in sorted(release["profiles"].items()):
        selected = sorted(set(paths) | set(release["common"]) | set(library["files"]))
        rows = [identity(ROOT / path) for path in selected]
        profiles[name] = dict(files=len(rows), payload_bytes=sum(row["bytes"] for row in rows),
            core_and_runtime_bytes=sum(row["bytes"] for row in rows if row["path"] in paths),
            library_source_bytes=sum(row["bytes"] for row in rows if row["path"] in library["files"]),
            inventory=rows,
            scope="Exact selected installer payload files; excludes filesystem allocation, generated launcher shims, installation metadata and Python interpreter.")
    return dict(schema=1, git_commit=subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        tracked_dirty=subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=no"],
                                             cwd=ROOT, text=True).splitlines(),
        packaging=dict(format="standalone-native-v1", startup_pack_sha256=False, compiler_size_cap=False),
        cores=cores, core_budget_met=None,
        complete_linux_backend=identity(backend),
        standalone_images=dict(count=len(images), total_bytes=sum(row["bytes"] for row in images), inventory=images),
        installed_profiles=profiles,
        source_identity=identity(Path(__file__).resolve()),
        limitation="Measurements reflect current bytes, independently of stale pins. They do not certify provenance, correctness or final artifact qualification.")


if __name__ == "__main__":
    print(json.dumps(inventory(), indent=2))
