#!/usr/bin/env python3
"""Explicitly refresh the audit inventory after reviewing source changes."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "security/audit"
HISTORICAL = (
    "p1-2026-11-28.json", "security-p2-2026-11-28.json",
    "P3-2026-11-28.json", "P4-2026-11-28.json", "P5-2026-11-28.json",
    "P6-2026-11-28.json", "P6-windows-2026-11-28.json",
    "C5-2026-11-28.json",
)

def inventory():
    tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
    names = {p for p in tracked if p and not p.startswith(("work/", "tools/fast/evidence/"))}
    names.update(str(p.relative_to(ROOT)) for p in BASE.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    names.update("tools/fast/evidence/" + name for name in HISTORICAL)
    names.discard("security/audit/manifest.json")
    names.discard("tools/fast/evidence/P7-2026-11-28.json")
    # A Windows receipt can be clean in Git while its CRLF checkout bytes
    # differ from the LF blob CI receives. Refuse to pin that transient form.
    paths = "\n".join(sorted(names)) + "\n"
    filtered = subprocess.check_output(
        ["git", "hash-object", "--stdin-paths"], cwd=ROOT, input=paths.encode(),
    ).splitlines()
    raw = subprocess.check_output(
        ["git", "hash-object", "--no-filters", "--stdin-paths"], cwd=ROOT, input=paths.encode(),
    ).splitlines()
    if len(filtered) != len(names) or len(raw) != len(names):
        raise ValueError("Incomplete Git checkout-byte inventory")
    drift = [name for name, actual, canonical in zip(sorted(names), raw, filtered)
             if actual != canonical]
    if drift:
        raise ValueError("Noncanonical checkout bytes; normalize line endings before "
                         "refreshing the audit manifest: " + ", ".join(drift))
    files = {}
    for name in sorted(names):
        path = ROOT / name
        if not path.is_file():
            raise ValueError(f"Missing declared input: {name}")
        files[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return dict(
        schema=1, algorithm="sha256", date="2026-11-28",
        purpose="Complete tracked source and tool inventory, corpus and historical security receipts; excludes scratch work, unrelated historical evidence, self-hash and generated P7 receipts",
        files=files,
    )

def main():
    manifest = inventory()
    (BASE / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    print(json.dumps(dict(files=len(manifest["files"]), bytes=sum((ROOT / name).stat().st_size for name in manifest["files"]))))

if __name__ == "__main__":
    main()
