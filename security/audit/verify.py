#!/usr/bin/env python3
"""Reproduce the declared audit scope from pinned repository bytes."""
from __future__ import annotations
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "security/audit"

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def check_manifest():
    manifest = json.loads((BASE / "manifest.json").read_text())
    assert manifest["schema"] == 1 and manifest["algorithm"] == "sha256"
    assert manifest["files"], "empty audit inventory"
    for name, digest in manifest["files"].items():
        path = (ROOT / name).resolve()
        assert path.is_relative_to(ROOT.resolve()) and path.is_file(), name
        assert sha(path) == digest, ("input drift", name)
    # Snapshot identity is independently checked against current generators.
    sys.path.insert(0, str(ROOT / "tools/verification"))
    import security_frames as frames
    import security_cet as cet
    import security_desktop as desktop
    for n in [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 16, 64]:
        assert (BASE / f"corpus/frames-{n:02}.sov").read_text() == frames.fixture(n)
    assert (BASE / "corpus/frames-recursive-secrets.sov").read_text() == frames.SPECIAL
    for name, text in cet.CASES.items():
        assert (BASE / f"corpus/cet-{name}.sov").read_text() == text
    for name, text in desktop.CASES.items():
        assert (BASE / f"corpus/desktop-{name}.sov").read_text() == text
    assert (BASE / "corpus/arm64-runtime.sov").read_bytes() == (ROOT / "tests/gates/fixtures/security/arm64_runtime.sov").read_bytes()
    assert (BASE / "corpus/windows-entropy.sov").read_bytes() == (ROOT / "tools/fast/fixtures/windows_entropy.sov").read_bytes()
    index = json.loads((BASE / "corpus/index.json").read_text())
    assert {row["path"] for row in index["fixtures"]} == {
        str(path.relative_to(ROOT)) for path in (BASE / "corpus").glob("*.sov")
    }
    for row in index["fixtures"]:
        assert manifest["files"][row["path"]] == row["sha256"], ("corpus index drift", row["path"])
    return manifest

def bundle(path, manifest):
    names = sorted({*manifest["files"], "security/audit/manifest.json"})
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as file:
        with gzip.GzipFile(filename="", mode="wb", fileobj=file, mtime=0) as gz:
            with tarfile.open(fileobj=gz, mode="w") as archive:
                for name in names:
                    source = ROOT / name
                    info = tarfile.TarInfo("sovren-audit/" + name)
                    info.size = source.stat().st_size
                    info.mode = 0o755 if source.stat().st_mode & 0o111 else 0o644
                    info.mtime = 0
                    info.uid = info.gid = 0
                    info.uname = info.gname = ""
                    with source.open("rb") as data:
                        archive.addfile(info, data)
    return dict(path=str(path), sha256=sha(path), bytes=path.stat().st_size, files=len(names))

def jobs(profile, d):
    py = sys.executable
    if profile == "portable":
        return [
            ("frames", [py, "-B", "tools/verification/security_frames.py", "--output", d / "P3.json"]),
            ("inline-canary", [py, "-B", "tools/fast/inline_canary.py", "--output", d / "P3-inline.json"]),
            ("canary-entropy", [py, "-B", "tools/fast/canary_entropy.py", "--output", d / "P3-entropy.json"]),
            ("cet", [py, "-B", "tools/verification/security_cet.py", "--output", d / "P4.json"]),
            ("arm64-qemu", [py, "-B", "tools/verification/security_arm64.py", "--mode", "qemu", "--output", d / "P5.json"]),
            ("desktop", [py, "-B", "tools/verification/security_desktop.py", "--artifacts", d / "desktop-artifacts", "--output", d / "P6.json"]),
        ]
    if profile == "arm64-native":
        return [("arm64-native", [py, "-B", "tools/verification/security_arm64.py", "--mode", "native", "--output", d / "P5-native.json"])]
    if profile == "arm64-faults":
        return [(f"ARM-canary-faults-{i}", [py, "-B", "tools/fast/canary_entropy.py", "--fault-shard", f"{i}/4", "--output", d / f"P3-arm-faults-{i}.json"]) for i in range(1, 5)]
    if profile == "runtime":
        return [(f"runtime-{lane}-{section}", [py, "-B", "tools/fast/runtime_contract.py", "--lane", lane, "--section", section, "--output", d / f"runtime-{lane}-{section}.json"]) for lane in ("x86", "arm") for section in ("flow", "memory", "io", "privacy", "contract")]
    raise AssertionError(profile)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--profile", choices=["manifest", "portable", "runtime", "arm64-native", "arm64-faults"], default="portable")
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--bundle", type=Path)
    a = p.parse_args()
    a.output = a.output.resolve()
    a.output.parent.mkdir(parents=True, exist_ok=True)
    manifest = check_manifest()
    cpu = None
    if a.profile != "manifest":
        assert platform.system() == "Linux", "use the documented native desktop verifier on Windows/macOS"
        if a.profile != "arm64-native":
            assert platform.machine() == "x86_64", "portable profile requires x86-64 Linux + QEMU AArch64"
        from security_common import pin
        cpu = pin()
    result = dict(
        schema=1, item="P7", date="2026-11-28", profile=a.profile, passed=False,
        host=platform.platform(), cpu=cpu,
        source_commit=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        manifest_sha256=sha(BASE / "manifest.json"), checked_inputs=len(manifest["files"]),
        checks=[], scope_document="security/audit/SCOPE.md", independent_audit=False,
    )
    if a.bundle:
        result["bundle"] = bundle(a.bundle.resolve(), manifest)
    failed = None
    with tempfile.TemporaryDirectory(prefix="sovren-audit-", dir="/tmp" if os.name != "nt" else None) as td:
        d = Path(td)
        for name, command in ([] if a.profile == "manifest" else jobs(a.profile, d)):
            print(f"audit: {name}", flush=True)
            start = time.monotonic()
            try:
                proc = subprocess.run(
                    list(map(str, command)), cwd=ROOT, capture_output=True, timeout=600,
                    env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", TMPDIR=str(d)),
                )
            except subprocess.TimeoutExpired as exc:
                proc = subprocess.CompletedProcess(command, 124, exc.stdout or b"", (exc.stderr or b"") + b"\nAudit child exceeded 600-second timeout")
            result["checks"].append(dict(
                name=name, rc=proc.returncode, seconds=time.monotonic() - start,
                command=[str(x).replace(str(d), "<scratch>") for x in command],
                stdout=proc.stdout[-3000:].decode(errors="replace"),
                stderr=proc.stderr[-3000:].decode(errors="replace"),
            ))
            if proc.returncode:
                failed = name
                break
        receipts = a.output.with_suffix("")
        receipts.mkdir(exist_ok=True)
        for path in sorted(d.glob("*.json")):
            shutil.copyfile(path, receipts / path.name)
        if (d / "desktop-artifacts").exists():
            shutil.copytree(d / "desktop-artifacts", receipts / "desktop-artifacts", dirs_exist_ok=True)
        result["fresh_receipts"] = {
            str(path.relative_to(a.output.parent)): sha(path)
            for path in sorted(receipts.rglob("*")) if path.is_file()
        }
    if failed is not None:
        a.output.write_text(json.dumps(result, indent=2) + "\n")
        raise SystemExit(f"audit gate failed: {failed}; inspect {a.output}")
    assert check_manifest() == manifest, "inputs changed while verifying"
    result["passed"] = True
    a.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(dict(item="P7", passed=True, profile=a.profile, inputs=len(manifest["files"]), checks=len(result["checks"]))))

if __name__ == "__main__":
    main()
