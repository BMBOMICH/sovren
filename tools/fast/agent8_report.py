#!/usr/bin/env python3
"""Combine fresh per-target probes and exact-image execution evidence.

This produces an audit report, never an input to compilation or test skipping.
Foreign OS execution and VM engine execution are deliberately separate fields.
"""
import argparse
import collections
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def report(census, date):
    directory = ROOT / "tools/fast/evidence"
    def proof(kind):
        return read(directory / ("agent8-" + kind + "-" + date + ".json"))
    entries = read(ROOT / "compilers/registry.json")["entries"]
    expected = [entry["id"] for entry in entries]
    if len(expected) != 39 or any("qnx" in target.lower() for target in expected):
        raise ValueError("expected the 39 retained targets with zero QNX")
    rows, fixture = [], None
    for path in sorted(census.glob("*.json")):
        data = read(path)
        if fixture is None:
            fixture = data["fixture_sha256"]
        if data["fixture_sha256"] != fixture or data["timeout_seconds"] != 15:
            raise ValueError("mixed fixture or timeout in " + str(path))
        for source in data["rows"]:
            row = dict(source)
            row.pop("windows_native", None)
            row["probe_file"] = path.name
            row["engine_verified"] = False
            row["execution_evidence"] = []
            if sha(ROOT / row["driver"]) != row["driver_sha256"]:
                raise ValueError("stale driver probe: " + row["id"])
            rows.append(row)
    if [row["id"] for row in rows] != expected:
        raise ValueError("census is incomplete, duplicated, or out of registry order")
    if sha(ROOT / "tools/fast/fixtures/rollout_hello.sov") != fixture:
        raise ValueError("stale census fixture")
    shared, wasm, browser, windows = (proof(name) for name in
                                    ("shared", "wasm-native", "browser-native", "windows-native"))
    by_id = {row["id"]: row for row in rows}
    arm = next(row for row in shared["rows"] if row["arch"] == "arm64")
    row = by_id["linux/arm64-shared-object"]
    if (row["image_sha256"] != arm["fleet_hello"]["sha256"]
            or row["driver_sha256"] != arm["driver_sha256"]):
        raise ValueError("stale ARM shared evidence")
    row.update(load="glibc dlopen under QEMU", execute="QEMU: prints 42; sovren_main returns 0")
    row["execution_evidence"].append("agent8-shared-" + date + ".json")
    # A Linux/glibc load does not certify Android/Bionic, even for identical bytes.
    row = by_id["windows"]
    hello = next(item for item in windows["rows"] if item["fixture"] == "hello")
    if (row["image_sha256"] != hello["image_sha256"]
            or row["driver_sha256"] != windows["driver_sha256"]
            or windows["fixture_sha256"] != fixture
            or hello["rc"] != 0 or hello["stdout"] != "42\n"):
        raise ValueError("stale Windows native evidence")
    row.update(load="Windows loader", execute="Windows kernel: prints 42", native_verified=True)
    row["execution_evidence"].append("agent8-windows-native-" + date + ".json")
    wasm_ids = {"webassembly/wasm32-single-instruction-multiple-data",
                "webassembly/wasm32-threads-atomics",
                "webassembly/wasm32-unknown-unknown",
                "webassembly/webassembly-system-interface"}
    for target in wasm_ids:
        row = by_id[target]
        match = next((item for item in wasm["rows"] if
                      item["image_sha256"] == row["image_sha256"]
                      and item["rc"] == 0 and item["stdout"] == "42\n"), None)
        if match:
            row.update(load="Windows Node WebAssembly engine",
                       execute="Node engine: prints 42", engine_verified=True,
                       native_verified=False)
            row["execution_evidence"].append("agent8-wasm-native-" + date + ".json")
    row = by_id["webassembly/browser"]
    if (browser["image_sha256"] != row["image_sha256"]
            or browser["driver_sha256"] != row["driver_sha256"]
            or browser["fixture_sha256"] != fixture
            or browser["rc"] != 0 or browser["stdout"].strip() != "42"):
        raise ValueError("stale browser evidence")
    row.update(load="Chrome HTML bundle", execute="Chrome engine: prints 42; guest exits 0",
               engine_verified=True, native_verified=False)
    row["execution_evidence"].append("agent8-browser-native-" + date + ".json")
    counts = dict(collections.Counter(row["emit"] for row in rows))
    return {"schema": 1, "date": date, "base_commit": "43018ab",
            "fixture_sha256": fixture, "target_count": len(rows),
            "expected_container_counts": counts,
            "native_os_verified_count": sum(row["native_verified"] for row in rows),
            "engine_verified_count": sum(row["engine_verified"] for row in rows),
            "scope": "Exact hello images only; Can Emit does not imply loader, ABI, full-language, security-policy, or native-OS certification",
            "rows": rows}


def markdown(data):
    date = data["date"]
    counts = data["expected_container_counts"]
    lines = [
        "# Agent 8 status - " + date,
        "",
        "**Partial implementation: " + str(counts.get("yes", 0)) + "/39 expected containers; "
        + str(counts.get("fail", 0)) + " failed builds; "
        + str(counts.get("wrong format", 0)) + " format mismatches. The requested 39/39 is not achieved.**",
        "",
        "Branch wt-8 is based on 43018ab. All compile/test activity uses the shared WSL flock; "
        "tests use a 15 second deadline, 1 GiB address-space limit and disabled core dumps. "
        "Windows native runs use a 15 second process deadline; POSIX RLIMIT_AS does not apply there. "
        "No QNX, alternate tiny mode, syntax additions, or persisted build caches were introduced.",
        "",
        "## Delivered and measured",
        "",
        "- Linux x64 DWARF v4 task-entry source locations and .symtab: real GDB breakpoint, line lookup and execution. "
        "Statement stepping and local-variable locations remain open; no invented optimized locations.",
        "- Stateless formatter, UTF-16 incremental stdio LSP, project new/init/discovery, CLI checks and no-overwrite behavior. "
        "The LSP provides lexical syntax diagnostics and navigation, not full compiler semantic diagnostics.",
        "- Pinned HTTPS upgrade distribution with safe ZIP extraction, hash validation, deterministic release ZIPs and SOVREN_NO_UPDATE=1 before update I/O. "
        "Mocked and real loopback TLS install/run passed, including certificate, tamper, traversal and downgrade refusal. "
        "No production endpoint or remote publication was supplied.",
        "- Linux compiler fixed point: 626,017 B. Hardened ELF empty 1,285 B, hello 1,300 B, mutable fixture 4,584 B. "
        "W^X, PIE and NX stack checks pass; the <=100 KB compiler goal remains open.",
        "- Direct Linux-hosted PE32+ cross writer: hello 2,048 B; DllCharacteristics 0x160; separate RW/RX; "
        "PIC imports, relocation directory and ADVAPI32!SystemFunction036 entropy. Fresh Windows hello/entropy runs are hash-linked. "
        "The native Windows compiler.exe is unchanged and still emits the historical 24,576 B hello. "
        "Windows argc/argv and full POSIX mapping semantics remain open; unsupported syscall services fail with ENOSYS.",
        "- Rehosted ARM64 and proper shared-object writers: QEMU Linux hello prints 42; ARM glibc dlopen loads the exact fleet image "
        "and executes its exported sovren_main. Android/Bionic native execution is unverified.",
        "- Nine foreign-OS drivers rebuilt against the maintained frontend and explicit syscall bridges. "
        "ELF/OSABI/W^X/PIE/NX checks and a Linux SysV argument-preservation harness pass. "
        "Target loaders, kernels and sandbox policies remain unverified; the historical foreign crashes are not declared solved.",
        "- Retained Wasm audit: 11 core payloads pass wasm-validate, including actual atomic and SIMD-runtime instructions. "
        "Windows Node executes WASI, generic, shared-memory, atomic-add and SIMD-runtime fixtures; Chrome executes the existing browser bundle. "
        "A simd_eq intrinsic source probe is rejected. Component v13 header recognition is Can Emit only.",
        "",
        "## Remaining requested work",
        "",
        "- Direct .sov Wasm32 emitter, <=200 B empty output and 3-5 ms compile target are not implemented. "
        "The Python/C wrapper remains.",
        "- Eleven Apple ARM drivers fail with rc 7/ENOMEM under the required 1 GiB cap. "
        "The retained x64 macOS writer emits a 1,021 B Mach-O but was not executed on Apple hardware. "
        "The new ~600 B hardened Mach-O writer and Apple hardening remain open.",
        "- Browser, edge and emscripten drivers still put HTML/JavaScript bundles in a requested .wasm output. "
        "Browser execution of its HTML bundle does not repair that output-format mismatch. "
        "The old component mismatch was a detector error; the v13 component container is now recognized, without a component-aware validation claim.",
        "- No native verification for Android, Apple, BSD or the other foreign kernels. "
        "No claim of complete language or security conformance follows from this hello census.",
        "",
        "## Fresh 39-target capability matrix",
        "",
        "Can Emit means the expected raw container for the exact fleet fixture. "
        "Native Verified means target OS machine code actually ran on its kernel. "
        "QEMU and WebAssembly engine executions are named explicitly and are not foreign-kernel native verification.",
        "",
        "| Target | Can Emit | Bytes | Can Load | Can Execute | Native Verified |",
        "|---|---|---:|---|---|---|",
    ]
    for row in data["rows"]:
        def clean(value):
            return str(value).replace("|", "/").replace("\n", " ")
        lines.append("| " + " | ".join(map(clean, [
            row["id"], row["emit"], row.get("image_bytes", "-"), row["load"],
            row["execute"], "yes" if row["native_verified"] else "no"])) + " |")
    lines += [
        "",
        "The full machine-readable report retains each driver/image hash, original probe detail, "
        "and evidence link: [agent8-fleet-" + date + ".json](tools/fast/evidence/agent8-fleet-" + date + ".json).",
        "",
        "## Reproduction",
        "",
        "Run every WSL compile/test inside the required lock and resource limits, for example:",
        "",
        "    flock -w 300 /tmp/sovren_wsl.lock bash -lc 'cd /root/wt_8 && ulimit -v 1048576 && ulimit -c 0 && export PYTHONDONTWRITEBYTECODE=1 && timeout -k 2s 15s python3 -B tools/fast/agent8_tooling_gate.py --section all --output /tmp/sov8-tooling.json'",
        "",
        "Backend gates are split into bounded core, arm, shared, pe, bridge-abi, and per-OS foreign sections in "
        "tools/fast/agent8_backend_gate.py. The explicit generators are build_foreign.py, rehost_arm64.py, "
        "build_shared.py and build_windows_direct.py; the last can export its complete derived source with --source-output.",
        "",
        "Use rollout_probe.py --target TARGET --output FILE once per registry target under the same guard; "
        "then agent8_report.py --census-dir DIRECTORY --output FILE --markdown AGENT8_STATUS.md. "
        "The report verifies every current driver hash and attaches execution proof only for matching images. "
        "agent8_wasm_audit.py requires an explicit installed --validator path and downloads nothing.",
        "",
        "For distribution, run tools/release_pins.py --check, then tools/package_release.py --output RELEASE.zip. "
        "Publish the ZIP through the operator's HTTPS distribution service and pin its printed SHA-256 using "
        "SOVREN_UPDATE_URL and SOVREN_UPDATE_SHA256, or supply upgrade --url/--sha256. "
        "No production URL is guessed or automatically contacted.",
        "",
        "For an editor, configure its stdio language client to run sovren lsp. "
        "Use sovren fmt --check PATH, sovren new PATH, and sovren build -g SOURCE -o IMAGE, then gdb IMAGE. "
        "Source debug currently supports Linux x64 only.",
        "",
        "## Evidence and preservation",
        "",
        "Evidence is under tools/fast/evidence/agent8-*-" + date + ".json. "
        "The locked compiler.old-cport and legacy linux/arm64/compiler hashes are unchanged. "
        "Registry per-entry full-language certification records remain historical and do not certify the new artifacts. "
        "Driver/image hash links are checked in the final audit, which also records the current source hashes.",
        "",
        "Automatic approval review rejected deletion of the temporary Chrome profile with the reason "
        "'blocked by policy'. It remains outside Git in this chat's Windows work/chrome-agent8-profile directory; "
        "no alternate deletion method was attempted after rejection.",
        "",
    ]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--census-dir", required=True, type=Path)
    ap.add_argument("--date", default="2026-11-27")
    ap.add_argument("--output", required=True, type=Path)
    ap.add_argument("--markdown", type=Path)
    a = ap.parse_args()
    data = report(a.census_dir, a.date)
    a.output.write_text(json.dumps(data, indent=2) + "\n")
    if a.markdown:
        a.markdown.write_text(markdown(data))
    print(json.dumps({key: data[key] for key in
                      ("target_count", "expected_container_counts", "native_os_verified_count", "engine_verified_count")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
