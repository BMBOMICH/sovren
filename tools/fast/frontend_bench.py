#!/usr/bin/env python3
"""Serial fresh-process hello/self builds and an optional locked sa reference."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import statistics
import struct
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
CC = ROOT / "compilers/linux/compiler"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()



def executable_sha(path):
    """Keep every executable/data/header byte except the source build-ID value.

    The lazy runtime loader deliberately changes the expanded-source identity
    of runtime-free roots. A raw-image hash still appears in the report; this
    second hash proves no other bytes changed between hello compiler lanes.
    """
    data = bytearray(path.read_bytes())
    if data[:5] != b"\x7fELF\x02":
        raise SystemExit("expected an ELF64 compiler output")
    phoff = struct.unpack_from("<Q", data, 32)[0]
    stride, count = struct.unpack_from("<HH", data, 54)
    seen = set()
    for i in range(count):
        h = phoff + i * stride
        if struct.unpack_from("<I", data, h)[0] != 4:
            continue
        pos = struct.unpack_from("<Q", data, h + 8)[0]
        end = pos + struct.unpack_from("<Q", data, h + 32)[0]
        while pos + 12 <= end:
            namesz, descsz, kind = struct.unpack_from("<III", data, pos)
            name = pos + 12
            desc = name + ((namesz + 3) & ~3)
            stop = desc + ((descsz + 3) & ~3)
            if stop > end:
                raise SystemExit("invalid ELF note bounds")
            if kind == 3 and data[name:name + namesz] == b"GNU\0":
                if descsz != 32:
                    raise SystemExit("unexpected source build-ID width")
                seen.add(desc)
                data[desc:desc + descsz] = b"\0" * descsz
            pos = stop
    if len(seen) != 1:
        raise SystemExit("expected one source build ID")
    return hashlib.sha256(data).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--baseline", type=Path)
    p.add_argument("--sa-dir", type=Path)
    p.add_argument("--repeat", type=int, default=9, choices=range(1, 24))
    p.add_argument("--output", type=Path)
    a = p.parse_args()
    cpu = min(os.sched_getaffinity(0))
    os.sched_setaffinity(0, {cpu})
    variants = {"current": CC}
    if a.baseline:
        variants["baseline"] = a.baseline.resolve()
    report = {
        "host": list(os.uname()), "pinned_cpu": cpu,
        "timing": "serial alternating child-process wall time, warm OS cache, no result cache",
        "compiler_sha256": {k: sha(v) for k, v in variants.items()}, "rows": {},
    }

    def measure(commands, out):
        samples = {k: [] for k in commands}
        hashes, sizes, executable_hashes = {}, {}, {}
        for i in range(a.repeat):
            for lane in list(commands)[::(-1 if i % 2 else 1)]:
                out.unlink(missing_ok=True)
                t0 = time.perf_counter_ns()
                subprocess.run(list(map(str, commands[lane])), cwd=ROOT, capture_output=True,
                               check=True, timeout=14)
                samples[lane].append(time.perf_counter_ns() - t0)
                h = sha(out)
                if lane in hashes and hashes[lane] != h:
                    raise SystemExit(f"{lane}: inconsistent compiler output")
                hashes[lane], sizes[lane] = h, out.stat().st_size
                if lane in variants and out.read_bytes()[:5] == b"\x7fELF\x02":
                    executable_hashes[lane] = executable_sha(out)
        return dict(samples_ns=samples,
                    median_ms={k: statistics.median(v) / 1e6 for k, v in samples.items()},
                    output_sha256=hashes, output_bytes=sizes,
                    image_without_build_id_sha256=executable_hashes)

    with tempfile.TemporaryDirectory(prefix="sov-frontend-") as td:
        out = Path(td) / "image"
        for name, source, flags in (
            ("hello", ROOT / "tests/hello.sov", []),
            ("self", ROOT / "tools/fast/native_core.sov", ["--unsafe", "--allow-fs"]),
        ):
            commands = {k: [cc, source, "-o", out, *flags] for k, cc in variants.items()}
            row = measure(commands, out)
            row.update(source=str(source.relative_to(ROOT)), source_bytes=source.stat().st_size,
                       source_sha256=sha(source), flags=flags)
            if name == "self" and row["output_sha256"]["current"] != sha(CC):
                raise SystemExit("candidate does not reproduce the shipped image")
            if name == "hello" and len(set(row["image_without_build_id_sha256"].values())) != 1:
                raise SystemExit("hello image changed beyond its source build ID")
            report["rows"][name] = row
        if a.sa_dir:
            sa, asm = (Path(td) / name for name in ("sa", "sa.asm"))
            shutil.copy2(a.sa_dir / "sa", sa)
            shutil.copy2(a.sa_dir / "sa.asm", asm)
            row = measure({"sa": [sa, asm, out]}, out)
            row.update(assembler_sha256=sha(sa), source_sha256=sha(asm),
                       source_bytes=asm.stat().st_size)
            report["rows"]["sa_self"] = row
    for name, row in report["rows"].items():
        print(name, row["median_ms"], row["output_bytes"])
    if a.output:
        a.output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
