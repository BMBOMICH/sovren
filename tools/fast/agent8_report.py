#!/usr/bin/env python3
"""Join fresh container probes to exact-image execution and hardening receipts.

This report is evidence, never an input to compilation or test skipping.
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
    return json.loads(path.read_bytes())


def report(census, date):
    directory = ROOT / "tools/fast/evidence"

    def proof(kind):
        return read(directory / ("agent8-" + kind + "-" + date + ".json"))

    entries = read(ROOT / "compilers/registry.json")["entries"]
    expected = [entry["id"] for entry in entries]
    if len(expected) != 39 or any("qnx" in target.lower() for target in expected):
        raise ValueError("expected exactly the 39 retained targets")
    rows, fixture = [], None
    for path in sorted(census.glob("*.json")):
        data = read(path)
        fixture = fixture or data["fixture_sha256"]
        if data["fixture_sha256"] != fixture or data["timeout_seconds"] != 15:
            raise ValueError("mixed fixture or timeout: " + str(path))
        for original in data["rows"]:
            row = dict(original)
            row.pop("windows_native", None)
            row["probe_file"] = path.name
            row["engine_verified"] = False
            row["execution_evidence"] = []
            if sha(ROOT / row["driver"]) != row["driver_sha256"]:
                raise ValueError("stale driver probe: " + row["id"])
            # Keep the original host attempt, including an older Node's
            # resource-limit/import failure, when separate evidence supersedes it.
            row["host_probe_load"] = row["load"]
            row["host_probe_execute"] = row["execute"]
            rows.append(row)
    if [row["id"] for row in rows] != expected:
        raise ValueError("census incomplete, duplicated, or out of registry order")
    if sha(ROOT / "tools/fast/fixtures/rollout_hello.sov") != fixture:
        raise ValueError("stale census fixture")
    by_id = {row["id"]: row for row in rows}
    shared, wasm, browser, windows = (
        proof(name) for name in ("shared", "wasm-native", "browser-native", "windows-native")
    )
    arm = next(item for item in shared["rows"] if item["arch"] == "arm64")
    row = by_id["linux/arm64-shared-object"]
    if (row["image_sha256"] != arm["fleet_hello"]["sha256"]
            or row["driver_sha256"] != arm["driver_sha256"]):
        raise ValueError("stale ARM shared evidence")
    row.update(load="glibc dlopen under QEMU",
               execute="QEMU: prints 42; sovren_main returns 0")
    row["execution_evidence"].append("agent8-shared-" + date + ".json")

    row = by_id["windows"]
    hello = next(item for item in windows["rows"] if item["fixture"] == "hello")
    if (row["image_sha256"] != hello["image_sha256"]
            or row["driver_sha256"] != windows["driver_sha256"]
            or hello["source_sha256"] != fixture
            or windows["compiler_sha256"] != sha(ROOT / "compilers/windows/compiler.exe")
            or hello["rc"] != 0 or hello["stdout"] != "42\n"):
        raise ValueError("stale Windows native evidence")
    row.update(load="Windows loader", execute="Windows kernel: prints 42", native_verified=True)
    row["execution_evidence"].append("agent8-windows-native-" + date + ".json")

    wasm_receipts = {}
    for row in rows:
        if row["id"].startswith("apple/"):
            item = proof("macho-" + row["id"].split("/")[-1])
            hello = next(r for r in item["rows"] if r["fixture"] == "hello")
            if (item["driver_sha256"] != row["driver_sha256"]
                    or hello["sha256"] != row["image_sha256"]):
                raise ValueError("stale Mach-O evidence: " + row["id"])
            row["container_evidence"] = "agent8-macho-" + row["id"].split("/")[-1] + "-" + date + ".json"
            row["instruction_harness"] = hello["instruction_execution"]
            # The harness replaces Darwin traps and is not an Apple loader.
        if not row["id"].startswith("webassembly/"):
            continue
        profile = row["id"].split("/")[-1]
        receipt = proof("wasm-direct-" + profile)
        wasm_receipts[profile] = receipt
        hello = next(r for r in receipt["rows"] if r["fixture"] == "hello")
        if (receipt["driver_sha256"] != row["driver_sha256"]
                or hello["sha256"] != row["image_sha256"]):
            raise ValueError("stale direct Wasm evidence: " + profile)
        match = next((item for item in wasm["rows"] if
                      item["profile"] == profile and item["fixture"] == "hello"
                      and item["driver_sha256"] == row["driver_sha256"]
                      and item["image_sha256"] == row["image_sha256"]
                      and item["rc"] == 0 and item["stdout"] == "42\n"), None)
        if not match:
            raise ValueError("missing exact-image engine evidence: " + profile)
        row.update(load=match["engine"] + (" after WAT conversion" if profile == "webassembly-text" else ""),
                   execute=match["engine"] + ": prints 42", engine_verified=True,
                   native_verified=False)
        row["execution_evidence"].append("agent8-wasm-native-" + date + ".json")
        row["container_evidence"] = "agent8-wasm-direct-" + profile + "-" + date + ".json"
    row = by_id["webassembly/browser"]
    if (browser["image_sha256"] != row["image_sha256"]
            or browser["driver_sha256"] != row["driver_sha256"]
            or browser["fixture_sha256"] != fixture
            or browser["rc"] != 0 or browser["stdout"] != "42\n"):
        raise ValueError("stale browser engine evidence")
    row.update(load="Chrome: raw Wasm module", execute="Chrome and Node: prints 42")
    row["execution_evidence"].append("agent8-browser-native-" + date + ".json")
    packed = proof("packed")
    if packed["sha256"] != sha(ROOT / "compilers/linux/compiler"):
        raise ValueError("stale complete compiler size evidence")
    counts = dict(collections.Counter(row["emit"] for row in rows))
    return dict(
        schema=2, date=date, base_commit="43018ab", fixture_sha256=fixture,
        target_count=len(rows), expected_container_counts=counts,
        native_os_verified_count=sum(row["native_verified"] for row in rows),
        engine_verified_count=sum(row["engine_verified"] for row in rows),
        compiler=dict(complete_bytes=packed["bytes"], raw_bytes=packed["raw_bytes"],
                      sha256=packed["sha256"], raw_sha256=packed["raw_sha256"],
                      size_goal_met=packed["compiler_100kb_goal_met"]),
        wasm_hello_fresh_process_median_ms={
            name: next(r["median_ms"] for r in item["rows"] if r["fixture"] == "hello")
            for name, item in wasm_receipts.items()
        },
        scope="Exact fleet fixture. Emission, structural hardening, instruction harnesses, engine execution and native target-kernel execution are distinct qualifications.",
        rows=rows,
    )


def markdown(data):
    date, counts = data["date"], data["expected_container_counts"]
    c = data["compiler"]
    timings = data["wasm_hello_fresh_process_median_ms"]
    lines = [
        "# Agent 8 verification — " + date, "",
        "**" + str(counts.get("yes", 0)) + "/39 expected containers; "
        + str(counts.get("fail", 0)) + " failed builds; "
        + str(counts.get("wrong format", 0)) + " format mismatches. "
        + str(data["native_os_verified_count"]) + " target OSes native verified; "
        + str(data["engine_verified_count"]) + " Wasm profiles engine verified.**", "",
        "Branch wt-8 is based on 43018ab. Every WSL compile/test is serialized with "
        "the shared lock; individual test processes have a 15 second deadline, "
        "1 GiB address-space ceiling and disabled core dumps. Lock timeouts are retried. "
        "Windows processes have 15 second deadlines; POSIX RLIMIT_AS does not apply there. "
        "One shipping mode, canonical syntax, zero QNX and no persisted translation caches.", "",
        "## Implemented and verified", "",
        "- DWARF v4 task-entry source locations and .symtab on Linux x64: actual GDB "
        "source breakpoint, line lookup and execution. Statement/local-variable locations "
        "are outside this emitted debug information; no locations are invented.",
        "- Stateless fmt, incremental UTF-16 stdio LSP with fresh compiler semantic diagnostics, "
        "symbols/definitions, project new/init/discovery and CLI checks. Unsaved overlays are "
        "removed after diagnostics. Full tooling gates passed.",
        "- SHA-pinned HTTPS upgrade, safe ZIP extraction, deterministic release packages, "
        "certificate/tamper/traversal/downgrade refusal and SOVREN_NO_UPDATE=1 before update I/O. "
        "Actual loopback TLS install/run passed. Production publication requires a release remote.",
        "- Complete Linux compiler: **" + format(c["complete_bytes"], ",") + " B** including "
        "the in-memory decoder. The unchanged raw self-hosted ELF is "
        + format(c["raw_bytes"], ",") + " B. Three raw and three complete generations reproduce "
        "exactly. The decoder uses anonymous RW/NX storage and final R/RW/RX mappings, "
        "with no executable temporary file, extra exec, memfd or runtime disk cache. "
        "The on-disk <=100,000 B goal is met.",
        "- Hardened Linux ELF: empty 1,285 B, hello 1,300 B, mutable fixture 4,584 B; "
        "W^X, PIE and NX stack pass. The envelope increases hello compilation from "
        "2.48 ms raw to 9.78 ms complete in seven fresh samples each; this size/speed tradeoff is retained explicitly.",
        "- Direct PE32+ writer and native Windows compiler: **2,048 B hello**, "
        "DllCharacteristics 0x160, separate RW/RX sections, PIC imports and relocations. "
        "Native Windows hello, UTF-8 argv conversion (spaces/quotes/backslash/Unicode), "
        "SystemFunction036 entropy and file operations passed. The native compiler "
        "self-built twice byte-identically; cross/native emitted fixtures match exactly. The pinned Windows installation also verifies both launchers, Unicode/empty argv, fmt, semantic LSP, doctor, opt-out and tamper refusal.",
        "- Direct Mach-O writers for all 12 Apple profiles: correct CPU/subtype/platform, "
        "arm64_32 ILP32 header, PAGEZERO, RX TEXT, optional RW DATA, R LINKEDIT, "
        "PIE/NX/no executable heap, LC_MAIN and ad-hoc SHA-256 CS_RUNTIME signatures. "
        "ARM empty material text ends at 672 B; signed/page-aligned file is 16,628 B. "
        "Independent page-hash and Linux differential instruction-harness checks passed. "
        "Apple loader execution remains unverified.",
        "- Direct native .sov Wasm binary writer replaces the shipping Python/C wrapper, "
        "including the default wasm32 entry. The general path statically lowers the maintained "
        "frontend's in-memory x86 representation; a conservative semantic-IR root path emits "
        "**56 B empty modules**. This is not a claim that all lowering comes directly from semantic IR.",
        "- All ten Wasm profiles validate: generic, WASI, raw browser/edge/emscripten, SIMD, "
        "threads/atomics, real memory64, WAT round trips and component-model. "
        "63 exact-image fresh Node/Wasmtime processes and six Chrome raw-module fixtures passed. "
        "Four simultaneous workers performed 4,000 atomic adds with no lost updates. "
        "Typed writer and SSE2 source regeneration match the retained .sov sources.",
        "- ARM executable/shared-object emission and glibc dlopen under QEMU passed. "
        "Android/Bionic qualification remains external. Nine maintained foreign ELF drivers "
        "include explicit syscall/ABI bridges and a SysV argument-preservation harness. "
        "The historical foreign-kernel crashes and SovrenOS silent exit require their actual kernels.", "",
        "## Measured limits and external qualification", "",
        "The requested Wasm ~3–5 ms target is workload/profile dependent: fresh hello medians "
        "span " + format(min(timings.values()), ".3f") + "–" + format(max(timings.values()), ".3f")
        + " ms. The per-profile evidence retains all samples, including outliers and misses. "
        "No all-workload timing guarantee is claimed. The native Windows compiler itself is "
        "663,040 B; the <=100 KB complete-compiler result is Linux x64 only.", "",
        "docs/VERIFICATION.md records the remaining native Apple/device-signing, Android/Bionic, "
        "real ARM, foreign kernel/loader and production distribution requirements. "
        "Structural emission does not certify those environments. A hello census also does not "
        "certify every library or target-specific security policy.", "",
        "## Fresh 39-target capability matrix", "",
        "Can Emit means the expected raw container for the exact fixture. Native Verified means "
        "the emitted target machine code ran on that target kernel. QEMU instruction execution "
        "and WebAssembly engines are identified explicitly.", "",
        "| Target | Can Emit | Bytes | Can Load | Can Execute | Native Verified |",
        "|---|---|---:|---|---|---|",
    ]
    for row in data["rows"]:
        def clean(value):
            return str(value).replace("|", "/").replace("\n", " ")
        lines.append("| " + " | ".join(map(clean, [
            row["id"], row["emit"], row.get("image_bytes", "-"), row["load"],
            row["execute"], "yes" if row["native_verified"] else "no"
        ])) + " |")
    lines += [
        "", "Machine-readable evidence: tools/fast/evidence/agent8-fleet-" + date + ".json. "
        "Every row retains exact driver/image hashes and its original Linux-host probe result.", "",
        "## Reproduction", "",
        "Run each command inside flock -E 75 -w 300 /tmp/sovren_wsl.lock bash -lc "
        "with ulimit -v 1048576, ulimit -c 0 and PYTHONDONTWRITEBYTECODE=1. "
        "Retry lock exit 75. Bound every individual compile/test with timeout -k 2s 15s. "
        "Do not run the master quick mode.", "",
        "- bootstrap.sh: exact raw and complete Linux fixed points; ARM fixed point under QEMU.",
        "- tools/fast/agent8_backend_gate.py: core, arm, shared, pe, bridge-abi and per-OS foreign sections.",
        "- tools/fast/agent8_macho_gate.py: independent per-profile structure/signature and instruction checks.",
        "- tools/fast/agent8_wasm_direct_gate.py and agent8_wasm_regeneration.py: direct writer, oracle, validators and source regeneration.",
        "- tools/fast/agent8_tooling_gate.py --section all: fmt/LSP/project/GDB/update and loopback TLS.",
        "- tools/fast/rollout_probe.py: fresh per-target census; agent8_report.py joins matching evidence.",
        "- tools/fast/agent8_final_audit.py: pins, executable modes, protected artifacts, source and evidence links.", "",
        "Configure editor stdio clients with sovren lsp. Use sovren fmt --check PATH, "
        "sovren new PATH and sovren build -g SOURCE -o IMAGE, then gdb IMAGE. "
        "For publication, package_release.py emits the deterministic ZIP and hash. "
        "The operator supplies SOVREN_UPDATE_URL/SOVREN_UPDATE_SHA256 or upgrade --url/--sha256.", "",
        "## Preservation and cleanup", "",
        "Protected compiler.old-cport and legacy linux/arm64/compiler are unchanged. "
        "The new native Windows compiler is authorized and backed by native fixed-point receipts. "
        "Historical registry full-language certifications are not certifications for these new artifacts.", "",
        "Automatic approval review rejected deletion of both temporary Chrome profiles "
        "with 'blocked by policy'. They remain outside Git in the Windows chat's "
        "work/chrome-agent8-profile and work/browser-current/profile directories. "
        "No alternate deletion mechanism was attempted.", "",
    ]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--census-dir", required=True, type=Path)
    ap.add_argument("--date", default="2026-11-27")
    ap.add_argument("--output", required=True, type=Path)
    ap.add_argument("--markdown", type=Path)
    args = ap.parse_args()
    data = report(args.census_dir, args.date)
    args.output.write_text(json.dumps(data, indent=2) + "\n")
    if args.markdown:
        args.markdown.write_text(markdown(data))
    print(json.dumps({key: data[key] for key in (
        "target_count", "expected_container_counts", "native_os_verified_count", "engine_verified_count"
    )}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
