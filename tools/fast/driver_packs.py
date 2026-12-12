#!/usr/bin/env python3
"""Inventory complete native compiler executables (historical module name).

Compiler startup reads neither this metadata nor any backend sidecar. SHA-256
is used only by build, release and verification tools for artifact provenance.
"""
from __future__ import annotations
import argparse, hashlib, json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
INDEX = ROOT / "compilers/drivers/index.json"
HOSTS = {"linux-x64":"compilers/linux/compiler", "linux-arm64":"compilers/linux/arm64/compiler.arm64", "win-x64":"compilers/windows/compiler.exe"}
CORE_SOURCES = {"linux-x64":"tools/fast/native_core.sov", "linux-arm64":"tools/fast/native_core_arm64.sov", "win-x64":"compilers/windows/compiler.sov"}
ALIASES = {"linux":["linux-x64","linux-x86_64"],"linux/arm64":["linux-arm64"],"windows":["windows-x64","win-x64"],"apple/macos":["macos-x64"],"apple/macos-arm64":["macos-arm64"],"webassembly/webassembly-system-interface":["wasm32","wasi"],**{"operating-systems/"+x:[x+"-x64"] for x in ("freebsd","openbsd","netbsd","dragonfly","illumos","sovrenos","redox","haiku")}}
def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def index(): return json.loads(INDEX.read_text())
def backend(host="linux-x64"): return ROOT / HOSTS[host]
def core_flags(host): return []
def tracked_inputs(host="linux-x64"): return [backend(host),ROOT/CORE_SOURCES[host],INDEX,ROOT/("tools/fast/rt_arm64.sov" if host=="linux-arm64" else "tools/fast/rt.sov")]
def verify_index():
    data=index()
    assert data["schema"]==2 and data["format"]=="standalone-native-v1"
    assert len({r["target"] for r in data["images"] if r["host"]=="linux-x64"})==39
    for row in data["images"]:
        path=ROOT/row["executable"]
        assert path.is_file() and not path.is_symlink(),row["executable"]
        assert path.stat().st_size==row["bytes"] and sha(path)==row["sha256"],row["executable"]
    assert not list((ROOT/"compilers").rglob("*.pack")),"backend sidecar remains installed"
    return data
def generate():
    raise SystemExit("Standalone compilers require no generated loader. Use tools/fast/rebuild.py.")
if __name__=="__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    data=verify_index()
    print(json.dumps(dict(format=data["format"],images=len(data["images"]),sidecars=0)))
