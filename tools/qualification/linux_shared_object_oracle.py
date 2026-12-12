#!/usr/bin/env python3
"""Compare the actual Sovren shared-object entry with an independent C oracle."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys

from target_formats import ROOT, elf, identity, need, proc

sys.path.insert(0, str(ROOT / "tools/verification"))
from arm64_guest import run_guest

SOV = """combine a b:
    return a * b + 17

main:
    value: combine({a}, {b})
    print value
    return value
"""
SIMD = """main:
    unsafe:
        value: simd_find("AAAAAAAAAZAAAAAAA", 17, 90)
        print value
        return value
"""
C = rb'''#define _GNU_SOURCE
#include <dlfcn.h>
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int main(int argc, char **argv)
{
    int64_t result;
#ifdef REFERENCE
    static const char sample[] = "AAAAAAAAAZAAAAAAA";
    if (argc == 2 && !strcmp(argv[1], "--find"))
        result = (int64_t)(strchr(sample, 'Z') - sample);
    else if (argc == 3)
        result = strtoll(argv[1], NULL, 10) * strtoll(argv[2], NULL, 10) + 17;
    else return 120;
    printf("%" PRId64 "\n", result);
#else
    if (argc != 3) return 120;
    void *h = dlopen(argv[2], RTLD_NOW | RTLD_LOCAL);
    if (!h) { fprintf(stderr, "dlopen refused: %s\n", dlerror()); return 121; }
    int negative = !strcmp(argv[1], "--missing-symbol");
    dlerror();
    void *address = dlsym(h, negative ? "main" : "sovren_main");
    const char *e = dlerror();
    if (negative) {
        if (address || !e) return 124;
        fprintf(stderr, "dlsym refused: %s\n", e);
        return dlclose(h) ? 125 : 122;
    }
    if (!address || e) { fprintf(stderr, "missing sovren_main: %s\n", e ? e : "null"); return 123; }
    int64_t (*entry)(void) = NULL;
    _Static_assert(sizeof(entry) == sizeof(address), "POSIX function pointer representation");
    memcpy(&entry, &address, sizeof entry);
    result = entry();
    if (dlclose(h)) return 125;
#endif
    printf("return=%" PRId64 "\n", result);
    return 0;
}
'''
PAIRS = ((0, 1), (2, 3), (-8, 9), (7, -11), (-100, -5), (9000000007, 3), (900000000, 8000000000))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--arch", choices=("x86_64", "aarch64"), required=True)
    p.add_argument("--compiler", type=Path, required=True, help="Linux-hosted shared object emitter")
    p.add_argument("--kernel", type=Path, help="required for AArch64 system QEMU")
    p.add_argument("--evidence", type=Path, required=True)
    a = p.parse_args()
    arm = a.arch == "aarch64"
    need(not arm or a.kernel is not None, "AArch64 requires a guest Linux kernel")
    d = a.evidence.resolve()
    d.mkdir(mode=0o700, exist_ok=False)
    compiler = a.compiler.resolve()
    cc = shutil.which("aarch64-linux-gnu-gcc" if arm else "gcc")
    readelf = shutil.which("readelf")
    need(cc and readelf, "independent GCC and readelf required")
    cs, invalid = d / "probe.c", d / "invalid.bin"
    cs.write_bytes(C)
    invalid.write_bytes(b"independent invalid ELF control\n")
    loader, oracle = d / "loader", d / "oracle"
    meta = {"status": "INCOMPLETE", "compiler": identity(compiler), "toolchain": identity(cc),
            "kernel": identity(a.kernel) if arm else None,
            "scope": ("glibc/AAPCS64 in full-system Linux ARM64 QEMU; no native ARM64 hardware"
                      if arm else "native x86-64 hardware and WSL2 Linux kernel/glibc"),
            "inputs": {p.name: identity(p) for p in (cs, invalid)}, "builds": {}, "pairs": []}
    try:
        meta["builds"]["version"] = proc(d, "cc-version", [cc, "--version"])
        flags = [cc, "-O2", "-Wall", "-Wextra", "-Werror"]
        if arm:
            flags += ["-static"]
        for name, opts, path in (("loader", ["-ldl"], loader), ("oracle", ["-DREFERENCE"], oracle)):
            meta["builds"][name] = proc(d, name + "-build", [*flags, cs, "-o", path, *opts])
            need(meta["builds"][name]["rc"] == 0 and path.is_file() and path.stat().st_size, f"{name} build failed")
        meta["artifacts"] = {p.name: identity(p) for p in (loader, oracle)}
        staged = {f.name: f for f in (loader, oracle, invalid)}
        root = "/job" if arm else str(d)
        specs = [(f"scalar-{i}", SOV.format(a=x, b=y), [str(x), str(y)], [])
                 for i, (x, y) in enumerate(PAIRS)]
        if not arm:
            specs += [("simd-default", SIMD, ["--find"], []), ("simd-no-simd", SIMD, ["--find"], ["--no-simd"])]
        commands, artifact_rows = [], []
        for name, text, args, opts in specs:
            src, output = d / (name + ".sov"), d / (name + ".so")
            src.write_text(text)
            meta["inputs"][src.name] = identity(src)
            build = proc(d, name + "-build", [compiler, src, "-o", output, *opts])
            meta["builds"][name] = build
            need(build["rc"] == 0 and output.is_file() and output.stat().st_size, f"{name} did not build")
            inspection = proc(d, name + "-readelf", [readelf, "-W", "-D", "-h", "-l", "-d", "-s", output])
            need(inspection["rc"] == 0 and b"sovren_main" in Path(inspection["stdout"]["path"]).read_bytes(),
                 f"missing expected dynamic export in {name}")
            layout = elf(output.read_bytes(), f"linux/{'arm64' if arm else 'x64'}-shared-object")
            artifact_rows.append(dict(name=name, image=identity(output), layout=layout, readelf=inspection))
            staged[output.name] = output
            commands.extend(([f"{root}/oracle", *args],
                             [f"{root}/loader", "--normal", f"{root}/{output.name}"]))
        base_image = f"{root}/{specs[0][0]}.so"
        negatives = [
            ("bad-object", [f"{root}/loader", "--normal", f"{root}/invalid.bin"], 121, b"dlopen refused:"),
            ("wrong-export", [f"{root}/loader", "--missing-symbol", base_image], 122, b"dlsym refused:"),
        ]
        commands += [n[1] for n in negatives]
        meta["images"] = artifact_rows
        if arm:
            runs, _ = run_guest(kernel=a.kernel, inputs=staged, commands=commands,
                                exports=[], evidence=d / "guest")
            saved_runs = []
            for i, (reply, command) in enumerate(zip(runs, commands, strict=True)):
                saved = dict(argv=command, rc=reply["rc"], status=reply["status"])
                for stream in ("stdout", "stderr"):
                    f = d / f"run-{i:02}.{stream}"
                    f.write_bytes(reply[stream])
                    saved[stream] = identity(f)
                saved_runs.append(saved)
        else:
            saved_runs = [proc(d, f"run-{i:02}", cmd) for i, cmd in enumerate(commands)]
        def stream(row, kind):
            return Path(row[kind]["path"]).read_bytes()
        for i, (name, *_rest) in enumerate(specs):
            left, right = saved_runs[i*2:i*2+2]
            matches = (left["rc"] == right["rc"] == 0 and
                       stream(left, "stdout") == stream(right, "stdout") and
                       b"return=" in stream(left, "stdout") and
                       not stream(left, "stderr") and not stream(right, "stderr"))
            meta["pairs"].append(dict(name=name, reference=left, candidate=right, matches=matches))
        meta["negative"] = []
        for i, (name, _, rc, prefix) in enumerate(negatives, len(specs)*2):
            y = saved_runs[i]
            rejected = y["rc"] == rc and not stream(y, "stdout") and stream(y, "stderr").startswith(prefix)
            meta["negative"].append(dict(name=name, result=y, rejected=rejected))
        if not arm:
            # QEMU exercises the real C loader against the exact default and
            # no-SIMD objects without executing a generated one-shot _start.
            meta["isa_controls"] = []
            for profile in ("qemu64", "max"):
                for lane in ("simd-default", "simd-no-simd"):
                    r = proc(d, lane + "-" + profile,
                             ["qemu-x86_64", "-cpu", profile, loader, "--normal", d / (lane + ".so")])
                    ok = r["rc"] == 0 and stream(r, "stdout") == b"9\nreturn=9\n"
                    meta["isa_controls"].append(dict(profile=profile, case=lane, result=r, passes=ok))
        meta["status"] = ("PASS" if all(r["matches"] for r in meta["pairs"])
                          and all(r["rejected"] for r in meta["negative"])
                          and all(r["passes"] for r in meta.get("isa_controls", [])) else "FAIL")
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        meta.update(status="BLOCKED_OR_INCOMPLETE", error=str(exc))
    finally:
        (d / "receipt.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(f'{sum(p["matches"] for p in meta["pairs"])}/{len(meta["pairs"])} {a.arch} C ABI outcomes; {meta["status"]}')
    return 0 if meta["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
