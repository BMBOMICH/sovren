#!/usr/bin/env python3
"""Render rollout and SHA-256 documents from explicit, fresh evidence."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATE = "2026-11-27"
EVIDENCE = ROOT / "tools/fast/evidence"
ROLLOUT = EVIDENCE / f"rollout-{DATE}.json"
CHECKS = EVIDENCE / f"final-fast-{DATE}.json"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write(name, lines, check):
    content = "\n".join(lines).rstrip() + "\n"
    path = ROOT / name
    if check:
        if not path.is_file() or path.read_text(encoding="utf-8") != content:
            raise SystemExit(f"{name}: out of date")
    else:
        path.write_text(content, encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    evidence = json.loads(ROLLOUT.read_bytes())
    fast = json.loads(CHECKS.read_bytes())
    registry = json.loads((ROOT / "compilers/registry.json").read_bytes())["entries"]
    rows = evidence["rows"]
    assert [x["id"] for x in rows] == [x["id"] for x in registry]
    for row in rows:
        if row.get("driver_sha256"):
            assert row["driver_sha256"] == sha((ROOT / row["driver"]).read_bytes()), row["id"]
        if "windows_native" in row:
            win = row["windows_native"]
            assert win["driver_sha256"] == sha((ROOT / win["driver"]).read_bytes())
    for path, digest in fast["compiler_sha256"].items():
        assert sha((ROOT / path).read_bytes()) == digest, path
    counts = Counter(r["emit"] for r in rows)
    failures = [c["id"] for c in fast["checks"] if not c["passed"]]
    matrix = [
        "# Final verification matrix", "",
        f"Scope: {DATE}, one fresh hello fixture per registered target on WSL2,",
        "plus a native Windows x64 package probe. The same fixture prints",
        "`42` and exits 0. This is an emission and launch audit, not a",
        "full-language or OS certification. A recognized header alone does not",
        "count as loading. Node module loading means WebAssembly validation and",
        "compilation; execution requires the exact stdout and exit status.", "",
        f"Fresh emission: **{counts['yes']}/{len(rows)}** expected containers, "
        f"**{counts['fail']}** failed builds, **{counts['wrong format']}** format mismatches.",
        f"Bounded fast sweep: **{fast['passed']}/{fast['total']}** checks passed.",
        ("Failed checks: " + ", ".join(f"`{x}`" for x in failures) + "." if failures
         else "No checks failed in this sweep."), "",
        f"Fixture SHA-256: `{evidence['fixture_sha256']}`.", "",
        "| Target | Can Emit | Can Load | Can Execute | Native Verified |",
        "| --- | --- | --- | --- | --- |",
    ]
    for row in rows:
        emit = row["emit"]
        if emit == "yes":
            emit = f"Yes ({row['format']})"
        elif emit == "fail":
            emit = "No (out of memory at 1 GiB)" if "out of memory" in row.get("detail", "") else (
                f"No (exit {row['compile_rc']})" if "compile_rc" in row else "Failed")
        elif emit == "wrong format":
            emit = f"No (unexpected {row['format']})"
        verified = "Yes (hello)" if row["native_verified"] else "Unverified"
        matrix.append(f"| `{row['id']}` | {emit} | {row['load']} | {row['execute']} | {verified} |")
    matrix += ["", f"Raw [fleet evidence](tools/fast/evidence/{ROLLOUT.name}),",
               f"[fast sweep](tools/fast/evidence/{CHECKS.name}), and",
               "[Windows package probe](tools/fast/evidence/rollout-windows-native.json)."]
    write("FINAL_VERIFICATION_MATRIX.md", matrix, args.check)

    write("TARGETS.md", [
        "# Targets", "",
        f"`compilers/registry.json` retains {len(rows)} target IDs. The target ID names the",
        "output format and ABI; the driver may be hosted on a different OS.",
        "Older registry certifications refer to historical artifact hashes.", "",
        "| Driver | Host used | Current scope |", "| --- | --- | --- |",
        "| Linux x86-64 | WSL2 Linux kernel | Self-host, native corpus, Goose, loader and CLI |",
        "| Linux ARM64 | QEMU Linux user mode | Self-host, native corpus under emulation, atomics, source loading |",
        "| Windows x64 | Windows | Packaged prebuilt driver; build and run hello |",
        "| Other retained targets | See the evidence | Native target OS execution remains unverified |", "",
        "Use `sov targets` for driver routing names. For fresh details, see",
        "[the final verification matrix](FINAL_VERIFICATION_MATRIX.md).",
    ], args.check)

    write("MULTI_TARGET_ROLLOUT.md", [
        "# Multi-target rollout", "",
        f"Fresh {DATE} probe: {counts['yes']} expected containers, {counts['fail']} failed builds",
        f"and {counts['wrong format']} format mismatches across {len(rows)} registry entries.", "",
        "Linux x86-64 and Windows x64 executed the hello fixture on their tested OS.",
        "Linux ARM64 executed it in QEMU user mode. Several Wasm modules validated",
        "in Node; WASI execution did not match the fixture. Apple devices and the",
        "other foreign OS loaders were not exercised. The failed emit rows reported",
        "resource exhaustion under the stated 1 GiB cap; that does not establish",
        "native failure on a differently configured host.", "",
        "The native Windows x64 PE had DllCharacteristics 0x160 and was 24,576",
        "bytes. The 2 KiB size target, direct Wasm rollout and native certification",
        "of the rest of the fleet remain open.", "",
        "Reproduce emit, load and execute probes with",
        "`tools/fast/rollout_probe.py --output <path>`. The Windows native row also",
        "requires the separately captured native evidence with matching driver",
        "and fixture hashes. See [the matrix](FINAL_VERIFICATION_MATRIX.md).",
    ], args.check)

    hashes = [
        "# Final SHA-256 manifest", "",
        f"Snapshot reflected in {DATE} verification. Compiler executables are",
        "hashed byte for byte. Text entries are normalized only for CRLF/LF",
        "checkout differences. Release installs also verify",
        "[release-files.json](release-files.json) and [sovren-libraries.lock](sovren-libraries.lock).",
        "", "| Path | Bytes | SHA-256 |", "| --- | ---: | --- |",
    ]
    paths = {e["executable"] for e in registry if e.get("executable")}
    paths.update({
        "compilers/linux/arm64/compiler.arm64", "compilers/windows/compiler.exe",
        "compilers/linux/compiler.old-cport", "tools/fast/native_core.sov",
        "tools/fast/native_core_arm64.sov", "tools/fast/rt.sov", "tools/fast/rt_arm64.sov",
        "bin/sov.py", "install.sh", "install.ps1", "release-files.json", "sovren-libraries.lock",
    })
    for path in sorted(paths):
        f = ROOT / path
        if not f.is_file():
            hashes.append(f"| `{path}` | — | Missing |")
            continue
        data = f.read_bytes()
        if f.suffix in (".sov", ".py", ".sh", ".ps1", ".json", ".lock"):
            data = data.replace(b"\r\n", b"\n")
        hashes.append(f"| `{path}` | {len(data)} | `{sha(data)}` |")
    write("FINAL_SHA256_MANIFEST.md", hashes, args.check)
    print(f"Rendered verification and hashes for {len(rows)} registered targets")


if __name__ == "__main__":
    main()
