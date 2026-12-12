#!/usr/bin/env python3
"""Verify x86 memory SIMD dispatch with emitted images and guard-page oracles.

Native Linux executes unmodified images. QEMU user mode covers CPU profiles
using a runtime-free fixture; it cannot install the full Linux seccomp filter.
One separately named test image substitutes an XCR0 result and poisons the
AVX2 leaf so a mistaken dispatch fails. These images are never installed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import shlex
import shutil
import signal
import subprocess
import tempfile

from compact_emitters import instruction_bytes

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
FIXTURE = HERE / "fixtures/simd_memory.sov"
SEED = ROOT / "compilers/linux/compiler"
REPRO = '''main:
    print simd_find("AAAAAAAAAZAAAAAAA",17,90)
    return 0
'''
CPUID = r'''#include <cpuid.h>
#include <stdio.h>
int main(void) {
    unsigned a = 0, b = 0, c = 0, d = 0, lo = 0, hi = 0, avx2 = 0;
    unsigned max = __get_cpuid_max(0, 0);
    __cpuid(1, a, b, c, d);
    unsigned xsave = (c >> 26) & 1, osxsave = (c >> 27) & 1, avx = (c >> 28) & 1;
    if (xsave && osxsave)
        __asm__ volatile(".byte 0x0f,0x01,0xd0" : "=a"(lo), "=d"(hi) : "c"(0));
    if (max >= 7) {
        __cpuid_count(7, 0, a, b, c, d);
        avx2 = (b >> 5) & 1;
    }
    printf("%u %u %u %u %llu\n", xsave, osxsave, avx, avx2,
           ((unsigned long long)hi << 32) | lo);
    return 0;
}
'''


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def expected_guard_output() -> bytes:
    # bytes.find is independent of Sovren, including the earliest-match
    # rule when the final 32 positions repeat the pattern's initial values.
    counts = []
    for mode in range(3):
        hits = 0
        total = 0
        for n in range(97):
            for off in range(64):
                seed = (n * 7 + off * 13 + mode * 19) & 255
                data = bytes((seed + (j & 63)) & 255 for j in range(n))
                for byte in range(256):
                    total += data.find(bytes((byte,)))
                    hits += 1
        counts.extend((hits, total))
    return ("\n".join(str(v) for v in counts) + "\n").encode()


def emitter(core, name):
    matches = re.findall(rf"(?ms)^{name}:\n(.*?)^  return 0$", core)
    require(len(matches) == 1, f"expected one {name} body")
    return instruction_bytes(matches[0])


def run_suite(out: Path, compiler: Path | None):
    tool_paths = {}
    for name in ("timeout", "qemu-x86_64", "gcc", "readelf"):
        path = shutil.which(name)
        require(path is not None, f"required tool {name} is unavailable")
        path = Path(path).resolve()
        tool_paths[name] = {"path": str(path), "sha256": digest(path)}
    receipt = {
        "schema": 1,
        "compiler": ({"kind": "explicit artifact", "path": str(compiler),
                      "sha256": digest(compiler)} if compiler else None),
        "uname": list(os.uname()),
        "tools": tool_paths,
        "inputs": {},
        "runs": [],
        "profile_features": {},
        "guard_cases_per_image": 3 * 97 * 64 * 256,
        "verdict": "INCOMPLETE",
    }

    def write_receipt():
        temp = out / ".receipt.tmp"
        temp.write_text(json.dumps(receipt, indent=2) + "\n")
        temp.replace(out / "receipt.json")

    def run(name, *argv, code=0, stdout=None):
        cmd = [str(v) for v in ("timeout", "-k", "2s", "15s", *argv)]
        record = {"name": name, "cwd": str(ROOT), "argv": cmd,
                  "command": shlex.join(cmd), "exit": None}
        receipt["runs"].append(record)
        write_receipt()
        process = subprocess.run(cmd, cwd=ROOT, capture_output=True, timeout=18)
        for stream in ("stdout", "stderr"):
            p = out / (name + "." + stream)
            p.write_bytes(getattr(process, stream))
            record[stream] = {"path": p.name, "sha256": digest(p)}
        record["exit"] = process.returncode
        write_receipt()
        expected_codes = (code,) if isinstance(code, int) else code
        require(process.returncode in expected_codes, f"{name}: exit {process.returncode}, wanted {expected_codes}")
        if stdout is not None:
            require(process.stdout == stdout, f"{name}: unexpected stdout {process.stdout[:256]!r}")
        return process.stdout

    def record_input(path):
        receipt["inputs"][str(path)] = digest(path)
        write_receipt()

    try:
        # Core and generated assembly hashes bind the expected instruction
        # spans below. Checking unique bytes makes a stale compiler fail.
        core = HERE / "native_core.sov"
        for path in (Path(__file__).resolve(), FIXTURE, core, HERE / "kernels_find.S",
                     HERE / "kernels_c3.S", HERE / "rt.sov"):
            record_input(path)
        for name in ("qemu-x86_64", "gcc", "readelf"):
            run(f"{name}-version", name, "--version")
        run("source-revision", "git", "rev-parse", "HEAD")
        if compiler is None:
            record_input(SEED)
            preceding = SEED
            for n in range(1, 4):
                image = out / f"compiler-gen{n}"
                run(f"maintained-compiler-gen{n}", preceding, core, "-o", image,
                    "--unsafe", "--allow-fs")
                preceding = image
            compiler = out / "compiler-gen2"
            require(compiler.read_bytes() == (out / "compiler-gen3").read_bytes(),
                    "maintained compiler generation two and three did not match")
            receipt["compiler"] = {"kind": "fresh maintained fixed point",
                                   "path": str(compiler), "sha256": digest(compiler)}
        seen = expected_guard_output()
        (out / "guard.oracle").write_bytes(seen)
        cpu_fixture = out / "cpuid.c"
        cpu_fixture.write_text(CPUID)
        record_input(cpu_fixture)
        cpu_image = out / "cpuid"
        run("cpuid-build", "gcc", "-std=c11", "-O2", "-Wall", "-Werror",
            "-static", cpu_fixture, "-o", cpu_image)
        profiles = {"qemu64": 0, "max": 1, "Haswell,-xsave": 0}
        for cpu, want in profiles.items():
            msg = run("features-" + cpu, "qemu-x86_64", "-cpu", cpu, cpu_image)
            fields = [int(v) for v in msg.split()]
            require(len(fields) == 5, f"{cpu}: feature probe must record all fields")
            xsave, osxsave, avx, avx2, xcr0 = fields
            usable = bool(xsave and osxsave and avx and avx2 and (xcr0 & 6) == 6)
            receipt["profile_features"][cpu] = dict(xsave=xsave, osxsave=osxsave,
                                                    avx=avx, avx2=avx2, xcr0=xcr0,
                                                    avx2_usable=usable)
            require(usable == want, f"{cpu}: AVX2 state {fields}, wanted usable={want}")
            if cpu == "qemu64":
                require(avx2 == 0, f"{cpu}: base profile must not advertise AVX2")
            if cpu == "Haswell,-xsave":
                require(avx2 == 1 and osxsave == 0, f"{cpu}: expected AVX2 hardware without OS state")
        repro = out / "byte_find.sov"
        repro.write_text(REPRO)
        record_input(repro)
        core_text = core.read_text()
        avx_probe = emitter(core_text, "emit_avx2_cap_kernel")
        find_leaf = emitter(core_text, "emit_find")
        require(bool(avx_probe and find_leaf), "zero length instruction span")
        for mode, flags in (("default", ()), ("no-simd", ("--no-simd",))):
            image = out / f"byte_find-{mode}"
            run(f"repro-build-{mode}", compiler, repro, "-o", image, "--unsafe", *flags)
            for cpu in profiles:
                run(f"repro-{mode}-{cpu}", "qemu-x86_64", "-cpu", cpu, image, stdout=b"9\n")
            headers = run(f"repro-layout-{mode}", "readelf", "-W", "-l", image)
            require(b"GNU_RELRO" in headers, f"{mode}: startup data has no RELRO header")
            raw = image.read_bytes()
            if mode == "default":
                require(raw.count(avx_probe) == raw.count(find_leaf) == 1,
                        "expected one exact assembled CPU probe and byte-find AVX2 leaf in emitted code")
                receipt["exact_instruction_spans"] = {
                    "avx2_probe_sha256": hashlib.sha256(avx_probe).hexdigest(),
                    "avx2_probe_file_offset": raw.index(avx_probe),
                    "avx2_find_sha256": hashlib.sha256(find_leaf).hexdigest(),
                    "avx2_find_file_offset": raw.index(find_leaf),
                }
            else:
                require(avx_probe not in raw and find_leaf not in raw,
                        "--no-simd embedded AVX2 find or dispatch")
            guarded = out / f"guard-{mode}"
            run(f"guard-build-{mode}", compiler, FIXTURE, "-o", guarded, "--unsafe", *flags)
            run(f"guard-exact-native-{mode}", guarded, stdout=seen)

        raw = (out / "byte_find-default").read_bytes()
        avx_opcode = bytes.fromhex("c4e27d78c0")   # vpbroadcastb ymm0,xmm0
        xcr0_read_and_mask = bytes.fromhex("0f01d083e006")
        require(find_leaf.count(avx_opcode) == avx_probe.count(xcr0_read_and_mask) == 1,
                "unexpected generated instruction shape for dispatch controls")
        poison_at = raw.index(find_leaf) + find_leaf.index(avx_opcode)
        xcr0_at = raw.index(avx_probe) + avx_probe.index(xcr0_read_and_mask)
        poison = raw[:poison_at] + b"\x0f\x0b" + raw[poison_at + 2:]  # ud2
        synthetic = (poison[:xcr0_at] + bytes.fromhex("b80200000090")        # mov eax,2; nop
                     + poison[xcr0_at + 6:])  # xcr0=3 masked by 6 leaves XMM only
        for name, data in (("poison-find-avx2", poison), ("poison-find-xcr0-xmm-only", synthetic)):
            control = out / name
            control.write_bytes(data)
            control.chmod(0o700)
        ill = (-signal.SIGILL, 128 + signal.SIGILL)
        run("control-poison-max", "qemu-x86_64", "-cpu", "max", out / "poison-find-avx2", code=ill, stdout=b"")
        for cpu in ("qemu64", "Haswell,-xsave"):
            run("control-poison-" + cpu, "qemu-x86_64", "-cpu", cpu,
                out / "poison-find-avx2", stdout=b"9\n")
        run("control-poison-xcr0-xmm-only", "qemu-x86_64", "-cpu", "max",
            out / "poison-find-xcr0-xmm-only", stdout=b"9\n")
        receipt["verdict"] = "PASS"
    except Exception as exc:
        receipt["verdict"] = "FAIL"
        receipt["error"] = str(exc)
        raise
    finally:
        write_receipt()
        rows = [f"{digest(path)}  {path.name}" for path in sorted(out.iterdir())
                if path.is_file() and path.name != "manifest.sha256"]
        (out / "manifest.sha256").write_text("\n".join(rows) + "\n")
    print(f"{receipt['guard_cases_per_image']:,} independent-oracle cases per image; "
          f"{len(receipt['runs'])} commands captured; {receipt['verdict']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", type=Path,
                        help="use an explicit artifact; default: derive the maintained source fixed point")
    parser.add_argument("--evidence-dir", type=Path)
    args = parser.parse_args()
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    _, hard = resource.getrlimit(resource.RLIMIT_AS)
    cap = 1 << 30 if hard == resource.RLIM_INFINITY else min(1 << 30, hard)
    resource.setrlimit(resource.RLIMIT_AS, (cap, cap))
    if args.evidence_dir:
        out = args.evidence_dir.resolve()
        out.mkdir(mode=0o700, parents=False, exist_ok=False)
        run_suite(out, args.compiler.resolve() if args.compiler else None)
    else:
        with tempfile.TemporaryDirectory(prefix="sov-simd-memory-") as directory:
            run_suite(Path(directory), args.compiler.resolve() if args.compiler else None)


if __name__ == "__main__":
    main()
