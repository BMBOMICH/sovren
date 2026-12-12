#!/usr/bin/env python3
"""Run a minimal emit probe per registered target, serially and from scratch."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import resource
import shutil
import struct
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "tools/fast/fixtures/rollout_hello.sov"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def run(cmd, cwd):
    return subprocess.run(["timeout", "-k", "2s", "15s", *map(str, cmd)], cwd=cwd,
                          capture_output=True, timeout=18,
                          env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))


def elf_arch(data):
    if len(data) >= 20 and data.startswith(b"\x7fELF") and data[5] in (1, 2):
        return struct.unpack_from("<H" if data[5] == 1 else ">H", data, 18)[0]
    return None


def image_format(data):
    if elf_arch(data) is not None:
        return "ELF"
    if data.startswith(b"MZ"):
        return "PE"
    if data[:4] in (b"\xcf\xfa\xed\xfe", b"\xfe\xed\xfa\xcf", b"\xca\xfe\xba\xbe", b"\xce\xfa\xed\xfe"):
        return "Mach-O"
    if data.startswith(b"\0asm\x0d\0\1\0"):
        return "Wasm Component"
    if data.startswith(b"\0asm\1\0\0\0"):
        return "Wasm"
    if data.startswith(b"MENUET"):
        return "Menuet"
    if data.startswith(b"SXE"):
        return "SXE"
    if b"(module" in data[:1024] and b"\0" not in data[:1024]:
        return "WAT"
    return "other"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output", required=True, type=Path)
    ap.add_argument("--only", help="One exact registry target ID; no sampling")
    ap.add_argument("--windows-native", type=Path)
    ap.add_argument("--target", action="append", help="Probe only this exact registered target (repeatable)")
    ap.add_argument("--artifact-parent", type=Path, help="Directory for retaining original emitted images")
    a = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024**3, 1024**3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    entries = json.loads((ROOT / "compilers/registry.json").read_bytes())["entries"]
    if not entries or len({r["id"] for r in entries}) != len(entries):
        ap.error("empty target population or duplicate registry IDs")
    if a.only:
        entries = [e for e in entries if e["id"] == a.only]
        if not entries:
            ap.error("unknown target ID")
    if a.target:
        known = {e["id"] for e in entries}
        unknown = set(a.target) - known
        if unknown: ap.error("unknown targets: " + ", ".join(sorted(unknown)))
        entries = [e for e in entries if e["id"] in a.target]
    source_hash = sha(SOURCE.read_bytes())
    win = json.loads(a.windows_native.read_bytes()) if a.windows_native else None
    if win:
        assert win["driver"] in ("compilers/windows/compiler.exe", "compilers/windows/compiler")
        assert win["driver_sha256"] == sha((ROOT / win["driver"]).read_bytes())
        assert win["fixture_sha256"] == source_hash
        proof = next((r for r in win.get("rows", []) if r.get("fixture") == "hello"), win)
        assert proof["stdout"] == "42\n" and proof["rc"] == 0
    evidence = dict(host=list(os.uname()), fixture=str(SOURCE.relative_to(ROOT)),
                    fixture_sha256=source_hash, timeout_seconds=15, rows=[],
                    session_nonce=os.environ.get("SOVREN_VERIFICATION_SESSION"),
                    scope="Minimal format emission; native execution is a distinct qualification result")
    with tempfile.TemporaryDirectory(prefix="sov-rollout-") as td:
        d = Path(td)
        for name in ("compilers", "library", "tools"):
            (d / name).symlink_to(ROOT / name, target_is_directory=True)
        for e in entries:
            target = e["id"]
            rel = "compilers/linux/arm64/compiler.hosted" if target == "linux/arm64" and (ROOT / "compilers/linux/arm64/compiler.hosted").is_file() else ("compilers/linux/arm64/compiler.arm64" if target == "linux/arm64" else e.get("executable"))
            row = dict(id=target, driver=rel, emit="unverified", load="unverified",
                       execute="unverified", native_verified=False)
            evidence["rows"].append(row)
            why = ""
            driver = ROOT / rel if rel else None
            if not driver or not driver.is_file():
                why = "missing driver"
            else:
                blob = driver.read_bytes()
                row["driver_sha256"] = sha(blob)
                arch = elf_arch(blob)
                prefix = ["qemu-aarch64"] if arch == 183 else []
                if arch not in (62, 183) and not blob.startswith(b"#!"):
                    why = "driver is not executable on this Linux host"
                if prefix and not shutil.which(prefix[0]):
                    why = "qemu-aarch64 unavailable"
                if not why:
                    suffix = (".exe" if target.startswith("windows") else
                              ".wasm" if e["kind"] == "webassembly" else ".bin")
                    out = d / (f"hello-{len(evidence['rows']):02}" + suffix)
                    out.unlink(missing_ok=True)
                    try:
                        p = run([*prefix, driver, SOURCE, "-o", out], d)
                    except OSError as exc:
                        row["emit"] = "fail"
                        why = str(exc)
                    else:
                        row["compile_rc"] = p.returncode
                        if p.returncode != 0 or not out.is_file() or out.is_symlink():
                            row["emit"] = "fail"
                            detail = (p.stderr + p.stdout).decode(errors="replace").strip()[:220]
                            why = f"rc={p.returncode}; {detail or 'no image'}"
                        else:
                            data = out.read_bytes()
                            fmt = image_format(data)
                            expected = (("Wasm Component",) if target == "webassembly/component-model" else
                                        ("WAT",) if target == "webassembly/webassembly-text" else
                                        ("Wasm",) if e["kind"] == "webassembly" else
                                        ("PE",) if target.startswith("windows") else
                                        ("Mach-O",) if target.startswith("apple/") else
                                        ("SXE", "ELF") if target.endswith("/sovrenos") else
                                        ("Menuet",) if target.endswith("/menuetos") else ("ELF",))
                            row.update(format=fmt, image_bytes=len(data), image_sha256=sha(data))
                            if a.artifact_parent:
                                a.artifact_parent.mkdir(parents=True, exist_ok=True)
                                retained = a.artifact_parent / (target.replace("/", "-") + suffix)
                                with retained.open("xb") as artifact:
                                    if artifact.write(data) != len(data):
                                        raise OSError("short write retaining emitted image")
                                row["retained_image"] = str(retained)
                            row["emit"] = "yes" if fmt in expected else "wrong format"
                            if target in ("linux", "linux/arm64") and row["emit"] == "yes":
                                runner = [] if target == "linux" else ["qemu-aarch64"]
                                p = run([*runner, out], d)
                                if p.returncode == 0 and p.stdout == b"42\n":
                                    proof = "Linux kernel" if not runner else "QEMU user mode"
                                    row.update(load=proof, execute=proof, native_verified=not runner)
                                else:
                                    why = f"guest rc={p.returncode}, stdout={p.stdout[:100]!r}"
                                    row["execute"] = "fail"
                            elif fmt == "Wasm" and shutil.which("node"):
                                node = ["node", "--max-old-space-size=128"]
                                js = "new WebAssembly.Module(require('fs').readFileSync(process.argv[1]))"
                                p = run([*node, "-e", js, out], d)
                                if p.returncode == 0:
                                    row["load"] = "Node WebAssembly.Module"
                                    wasi = run([*node, ROOT / "tools/fast/run_wasi.mjs", out], d)
                                    if wasi.returncode == 0 and wasi.stdout == b"42\n":
                                        row["execute"] = "Node WASI"
                                    else:
                                        why = f"Node WASI rc={wasi.returncode}: {wasi.stderr.decode(errors='replace')[-170:]}"
                                else:
                                    why = f"Node module load rc={p.returncode}: {p.stderr.decode(errors='replace')[-170:]}"
            if target == "windows" and win:
                row["windows_native"] = win
                # Native evidence certifies the measured image hash, never an
                # unrelated image produced by a different driver.
                if proof["image_sha256"] == row.get("image_sha256"):
                    row.update(load="Windows loader", execute="Windows kernel", native_verified=True)
                else:
                    row["native_evidence_scope"] = "separate native-driver image; current emitted image hash differs"
            if why:
                row["detail"] = why
            print(f"{target:48} emit={row['emit']} load={row['load']} execute={row['execute']} "
                  f"{why[:65]}", flush=True)
    evidence["pass_all"] = bool(evidence["rows"]) and all(r["emit"] == "yes" for r in evidence["rows"])
    a.output.write_text(json.dumps(evidence, indent=2) + "\n")
    return 0 if evidence["pass_all"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
