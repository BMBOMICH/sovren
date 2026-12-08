#!/usr/bin/env python3
"""Report exact core, backend, pack and installed-profile byte inventories.

Compression here measures distribution size only. Production loads unchanged
native images and performs complete content verification before execution.
The accepted 100,000-byte packaging budget applies to each core executable.
"""
import hashlib
import json
import lzma
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/fast"))
from pack_compiler import normalize, restore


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
    packs = [identity(ROOT / "compilers/drivers" / row["file"])
             for row in sorted(index["packs"], key=lambda row: row["file"])]
    unique = {}
    for row in packs:
        unique.setdefault(row["sha256"], row)
    unique_rows = [unique[key] for key in sorted(unique)]
    unique_raw = b"".join((ROOT / row["path"]).read_bytes() for row in unique_rows)
    xz = lzma.compress(unique_raw, format=lzma.FORMAT_XZ, preset=6)
    assert lzma.decompress(xz) == unique_raw
    backend = ROOT / "compilers/drivers/sovren-backend-linux-x64.pack"
    packed, compression = normalize(backend.read_bytes(), None)
    filters = [dict(id=lzma.FILTER_X86),
               dict(id=lzma.FILTER_LZMA1, dict_size=8388608,
                    lc=compression["lzma_lc"], lp=0, pb=compression["lzma_pb"])]
    assert restore(lzma.decompress(packed[9:], format=lzma.FORMAT_RAW,
                                  filters=filters)) == backend.read_bytes()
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
        budget=dict(bytes=100000, scope="Each packaged core executable",
                    complete_backend_or_installation_within_budget=False),
        cores=cores, core_budget_met=all(row["bytes"] <= 100000 for row in cores),
        complete_linux_backend=identity(backend),
        linux_backend_lzma=dict(**compression, envelope_bytes=9,
            compressed_with_envelope_bytes=len(packed),
            scope="Reversible RIP and x86 filters followed by raw LZMA1; measurement only; not a shipped executable."),
        packs=dict(count=len(packs), total_bytes=sum(row["bytes"] for row in packs),
                   unique_count=len(unique), unique_bytes=len(unique_raw),
                   deduplicated_xz_bytes=len(xz), deduplicated_xz_sha256=hashlib.sha256(xz).hexdigest(),
                   xz_policy="Unique complete images sorted by SHA-256, concatenated once, XZ preset 6; no archive overhead; exact round-trip asserted.",
                   inventory=packs),
        installed_profiles=profiles,
        source_identity=identity(Path(__file__).resolve()),
        limitation="Measurements reflect current bytes, independently of stale pins. They do not certify provenance, correctness or final artifact qualification.")


if __name__ == "__main__":
    print(json.dumps(inventory(), indent=2))
