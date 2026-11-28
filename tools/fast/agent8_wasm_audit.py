#!/usr/bin/env python3
"""Validate the current direct .sov Wasm containers and feature instructions.

Run under the shared flock and the required resource limits. The validator is
an explicit executable input; this tool never downloads or caches a dependency.
"""
from pathlib import Path
import argparse
import base64
import hashlib
import json
import os
import re
import resource
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
def sha(data): return hashlib.sha256(data).hexdigest()
def run(args):
    return subprocess.run(["timeout", "-k", "2s", "15s", *map(str, args)],
                          cwd=ROOT, capture_output=True, timeout=18,
                          env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
def validate(validator, path):
    p = run([validator, "--enable-all", path])
    return {"rc": p.returncode, "valid": p.returncode == 0,
            "detail": p.stderr.decode(errors="replace")[-500:]}

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--validator", required=True, type=Path)
    ap.add_argument("--output", required=True, type=Path)
    ap.add_argument("--export-dir", type=Path, help="Export measured core payloads for a separate native-host execution probe")
    args = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024**3, 1024**3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    entries = json.loads((ROOT / "compilers/registry.json").read_bytes())["entries"]
    rows = []
    with tempfile.TemporaryDirectory(prefix="sov8-wasm-audit-") as td:
        d = Path(td)
        for e in entries:
            if not e["id"].startswith("webassembly/"): continue
            driver = ROOT / e["executable"]
            output = d / "image"
            output.unlink(missing_ok=True)
            p = run([driver, ROOT / "tools/fast/fixtures/rollout_hello.sov", "-o", output])
            row = {"id": e["id"], "driver_sha256": sha(driver.read_bytes()),
                   "compile_rc": p.returncode, "native_verified": False,
                   "direct_sov_emitter": True}
            rows.append(row)
            if p.returncode or not output.is_file():
                row["detail"] = (p.stdout + p.stderr).decode(errors="replace")[-500:]
                continue
            raw = output.read_bytes()
            row.update(image_bytes=len(raw), image_sha256=sha(raw))
            if raw.startswith(b"\0asm\x0d\0\x01\0"):
                component_validator = shutil.which("wasm-tools")
                assert component_validator, "component-aware wasm-tools required on PATH"
                p = run([component_validator, "validate", output])
                assert p.returncode == 0, p.stderr
                row.update(container="Wasm Component", validation={"rc": 0, "valid": True,
                           "validator": "wasm-tools 1.263.0"})
                continue
            if raw.startswith(b"\0asm\x01\0\0\0"):
                row["container"] = "Wasm core"
                payload = raw
            elif b"atob(" in raw:
                match = re.search(rb'atob\("([A-Za-z0-9+/=]+)"\)', raw)
                if not match: raise ValueError("bundle has no unambiguous Wasm payload")
                payload = base64.b64decode(match[1], validate=True)
                row["container"] = "HTML bundle" if raw.startswith(b"<!doctype") else "JavaScript bundle"
            elif b"(module" in raw[:1024]:
                row["container"] = "WAT"
                convert = run([args.validator.with_name("wat2wasm"), "--enable-all", output, "-o", d / "payload.wasm"])
                row["text_to_binary_rc"] = convert.returncode
                if convert.returncode:
                    row["detail"] = convert.stderr.decode(errors="replace")[-500:]
                    continue
                payload = (d / "payload.wasm").read_bytes()
            else:
                row.update(container="unknown", validation="unverified")
                continue
            binary = d / "payload.wasm"
            binary.write_bytes(payload)
            if args.export_dir:
                args.export_dir.mkdir(parents=True, exist_ok=True)
                (args.export_dir / (e["id"].split("/")[-1] + ".wasm")).write_bytes(payload)
            row.update(payload_bytes=len(payload), payload_sha256=sha(payload),
                       validation=validate(args.validator, binary))
            assert row["validation"]["valid"], row
            dis = run([args.validator.with_name("wasm2wat"), "--enable-all", binary])
            if dis.returncode == 0:
                row["simd_instructions_present"] = b"v128." in dis.stdout or b"i8x16." in dis.stdout
                row["atomic_instructions_present"] = b".atomic." in dis.stdout
        # Exercise actual source operations instead of mistaking target names
        # for proof that their instruction families were generated.
        for feature, target, source in (
            ("atomics", "wasm32-threads-atomics",
             "main:\n    p: _sov_alloc(16)\n    poke_i64(p,0,40)\n    print atomic_add(p,2)\n    print peek_i64(p,0)\n    return 0\n"),
            ("simd_intrinsic", "wasm32-single-instruction-multiple-data",
             "main:\n    print simd_eq('abcdefghijklmnop','abcdefghijklmnop')\n    return 0\n"),
            ("simd_runtime", "wasm32-single-instruction-multiple-data",
             "main:\n    print _sov_str_eq('abcdefghijklmnop','abcdefghijklmnop')\n    return 0\n"),
        ):
            src, out = d / (feature + ".sov"), d / (feature + ".wasm")
            src.write_text(source)
            driver = ROOT / "compilers/webassembly" / target / "compiler"
            p = run([driver, src, "-o", out, "--unsafe"])
            row = {"feature": feature, "compile_rc": p.returncode,
                   "source": source, "source_sha256": sha(source.encode()),
                   "native_verified": False, "execution": "unverified"}
            rows.append(row)
            if p.returncode == 0 and out.is_file():
                if args.export_dir:
                    args.export_dir.mkdir(parents=True, exist_ok=True)
                    (args.export_dir / (feature + ".wasm")).write_bytes(out.read_bytes())
                row.update(image_bytes=out.stat().st_size, image_sha256=sha(out.read_bytes()),
                           validation=validate(args.validator, out))
                dis = run([args.validator.with_name("wasm2wat"), "--enable-all", out])
                marker = b".atomic." if feature == "atomics" else b"v128."
                row["feature_instructions_present"] = dis.returncode == 0 and marker in dis.stdout
            else:
                row["detail"] = (p.stdout + p.stderr).decode(errors="replace")[-1000:]
    result = {"schema": 1, "date": "2026-11-27",
              "validator_version": run([args.validator, "--version"]).stdout.decode().strip(),
              "validator_sha256": sha(args.validator.read_bytes()),
              "scope": "Direct .sov writer container/feature validation; engine execution is recorded separately",
              "rows": rows}
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({"rows": len(rows), "validator": result["validator_version"],
                      "core_payloads_valid": sum(isinstance(r.get("validation"), dict) and r["validation"]["valid"] for r in rows)}))

if __name__ == "__main__": main()
