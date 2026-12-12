#!/usr/bin/env python3
"""Build and measure an ephemeral parser/IR/codegen control; never shipped."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import resource
import sys
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
SEED = ROOT / "compilers/linux/compiler"
CORE = ROOT / "tools/fast/native_core.sov"


def run(command, *, check=True, **kwargs):
    result = subprocess.run(["timeout", "-k", "2s", "15s", *map(str, command)],
                            cwd=ROOT, capture_output=True, timeout=18, **kwargs)
    if check and result.returncode:
        raise RuntimeError((list(map(str, command)), result.returncode,
                            result.stderr.decode(errors="replace")[-1500:]))
    return result


def build_control(directory, source=None):
    source = CORE.read_text() if source is None else source
    assert source.count("NOOPT: 0\n") == 1
    for name in ("optimize_task", "lower_ir_x64"):
        # Older cores carried the noopt guard in both entry points.  Newer
        # cores keep it only on lowering; add the private control guard here so
        # the measurement remains valid without changing the shipped source.
        if name + ":\n  if NOOPT is 1\n    return 0\n" not in source:
            marker = name + ":\n"
            assert source.count(marker) == 1
            source = source.replace(marker, marker + "  if NOOPT is 1\n    return 0\n", 1)
    src, out = directory / "native_core.noopt.sov", directory / "compiler.noopt"
    src.write_text(source.replace("NOOPT: 0\n", "NOOPT: 1\n", 1))
    run([SEED, src, "-o", out, "--unsafe", "--allow-fs"])
    return out


def measure(command, repeat=7):
    result = run([sys.executable, ROOT / 'tools/fast/translation_measure.py',
                  '--runs', str(repeat), '--', *command])
    return json.loads(result.stdout)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("-o", "--output", type=Path, help="export path; written only with --keep")
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--program", type=Path, default=ROOT / "tests/hello.sov")
    ap.add_argument("--report", type=Path)
    a = ap.parse_args()
    if a.keep and not a.output:
        ap.error("--keep requires an explicit output path")
    resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    with tempfile.TemporaryDirectory(prefix="sov-noopt-") as td:
        tmp = Path(td)
        control = build_control(tmp)
        results = []
        for tag, cc in (("production", SEED), ("noopt", control)):
            out = tmp / (tag + ".program")
            run([cc, a.program.resolve(), "-o", out])
            result = run([out], check=False)
            results.append((result.returncode, result.stdout, result.stderr))
        assert results[0] == results[1], "control changes observable behavior"
        rows = {}
        for tag, cc in (("production", SEED), ("noopt", control)):
            rows[tag] = measure([cc, CORE, "-o", tmp / (tag + ".self"),
                                 "--unsafe", "--allow-fs"])
        report = {"compiler_sha256": hashlib.sha256(SEED.read_bytes()).hexdigest(),
                  "source_sha256": hashlib.sha256(CORE.read_bytes()).hexdigest(),
                  "control_sha256": hashlib.sha256(control.read_bytes()).hexdigest(),
                  "program": str(a.program), "behavior_equal": True,
                  "scope": "fresh process spawn-to-reap wall time; external 15s watchdog; CPU pinned; no persisted cache",
                  "rows": rows,
                  "optimization_delta_ms": rows["production"]["median_ms"] - rows["noopt"]["median_ms"]}
        if a.output and a.keep:
            a.output.write_bytes(control.read_bytes())
            a.output.chmod(0o700)
        if a.report:
            a.report.write_text(json.dumps(report, indent=2) + "\n")
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
