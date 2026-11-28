#!/usr/bin/env python3
"""Report why the IR lowering slice declines a task, per ISA.

The slice (`lower_ir_x64` / `lower_ir_arm64`) bails out of a task at a handful of
`return 0` sites: a hand-written body, a `_sov_*` runtime primitive, a loop, a
row kind it cannot emit yet.  Which site fired, and how often, is the map of the
remaining work -- but the compiler that reports it has to be built from a core
whose slice prints on the way out, and that instrumented core is a throwaway.

This script does the instrumentation mechanically: it finds the slice function,
inserts one numbered `print` and one `print task_id` before every `return 0`
inside it, builds that core with the shipped compiler, compiles the real core
with it, and prints a table of site -> count -> the condition that guards it.
The instrumented core is written under /tmp and never enters the tree.

    python3 tools/fast/lower_cover.py            # x86-64
    python3 tools/fast/lower_cover.py arm64      # ARM64 (through qemu-aarch64)

Codes are `940 + n` for the n-th bail site in source order, so a site that sorts
first in the source sorts first in the table.
"""
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BASE = 940

TARGETS = {
    "x86": ("tools/fast/native_core.sov", "lower_ir_x64:", "close_task:",
            "compilers/linux/compiler", []),
    "arm64": ("tools/fast/native_core_arm64.sov", "lower_ir_arm64:", "close_task:",
              "compilers/linux/arm64/compiler.arm64", ["qemu-aarch64"]),
}


def instrument(text, fn, end):
    """Return (instrumented text, {code: condition text})."""
    lines = text.split("\n")
    start = lines.index(fn)
    stop = lines.index(end, start)
    out = lines[:start]
    why = {}
    n = 0
    for i in range(start, stop):
        line = lines[i]
        if line.strip() == "return 0":
            n += 1
            indent = line[: len(line) - len(line.lstrip())]
            code = BASE + n
            # the guard is the nearest enclosing `if` above the return, at a
            # shallower indent; that is what the reader needs to see.
            guard = "?"
            for j in range(i - 1, start, -1):
                prev = lines[j]
                stripped = prev.strip()
                if not stripped:
                    continue
                pind = len(prev) - len(prev.lstrip())
                if stripped.startswith("if ") and pind < len(indent):
                    guard = stripped
                    break
            why[code] = guard
            out.append(f"{indent}print {code}")
            out.append(f"{indent}print task_id")
        out.append(line)
    return "\n".join(out + lines[stop:]), why


def main(argv):
    which = argv[1] if len(argv) > 1 else "x86"
    src, fn, end, compiler, runner = TARGETS[which]
    srcpath = os.path.join(ROOT, src)
    text = open(srcpath).read()

    inst, why = instrument(text, fn, end)
    tmp = tempfile.mkdtemp(prefix=f"sov-cover-{which}-")
    probe = os.path.join(tmp, "probe.sov")
    probe_bin = os.path.join(tmp, "probe")
    out_bin = os.path.join(tmp, "out")
    with open(probe, "w") as f:
        f.write(inst)

    run = lambda args: subprocess.run(runner + [os.path.join(ROOT, args[0])] + args[1:],
                                      cwd=ROOT, capture_output=True, text=True)

    built = run([compiler, probe, "-o", probe_bin, "--unsafe"])
    if built.returncode != 0:
        print("FAIL: could not build the instrumented core")
        print((built.stdout + built.stderr)[-400:])
        return 1
    os.chmod(probe_bin, 0o755)

    got = subprocess.run(runner + [probe_bin, src, "-o", out_bin, "--unsafe"],
                         cwd=ROOT, capture_output=True, text=True)
    if got.returncode != 0:
        print("FAIL: the instrumented core could not compile itself")
        print((got.stdout + got.stderr)[-400:])
        return 1

    counts = {}
    words = got.stdout.split()
    for i in range(0, len(words) - 1, 2):
        code, tid = int(words[i]), int(words[i + 1])
        counts.setdefault(code, []).append(tid)

    total = sum(len(v) for v in counts.values())
    declined = len(counts)
    print(f"{which}: {total} task(s) declined by the slice at {declined} distinct site(s)")
    print()
    width = max((len(why.get(c, "")) for c in counts), default=0)
    for code in sorted(counts):
        ids = counts[code]
        print(f"  {len(ids):4d}  {why.get(code, '?').ljust(width)}   e.g. task {ids[0]}")
    print()
    print("Rows that do lower are counted by LOWER_DUMP; this table is the rest.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
