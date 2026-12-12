#!/usr/bin/env python3
"""Dense local-table growth, old bindings and generations on both ISAs."""
import argparse
import hashlib
import json
from pathlib import Path
import resource
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]


def run(command):
    return subprocess.run(["timeout", "-k", "2s", "15s", *map(str, command)],
                          cwd=ROOT, capture_output=True, timeout=18)


def fixture():
    sizes = [1, 31, 32, 33, 63, 64, 65, 127, 128, 129, 257]
    lines = []
    for task, count in enumerate(sizes):
        lines.append(f"grow_{task} seed:")
        names = [f"binding_{j}_long" if j % 2 else f"v{j}" for j in range(count)]
        for j, name in enumerate(names):
            lines.append(f"    {name}: wrap_add(seed,{j + 1})")
        # Revisit early bindings after every growth boundary.
        for j in range(0, count, 7):
            lines.append(f"    {names[j]}: wrap_add({names[j]},seed)")
        lines.append("    sum_local: 0")
        for name in reversed(names):
            lines.append(f"    sum_local: wrap_add(sum_local,{name})")
        lines.append("    return sum_local")
    lines.append("main argc argv:")
    for task in range(len(sizes)):
        lines.append(f"    print grow_{task}(argc)")
    lines.append("    return 0")
    return "\n".join(lines) + "\n", sizes


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--baseline", type=Path)
    ap.add_argument("--output", type=Path)
    a = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    source, sizes = fixture()
    lanes = [
        ("x86-64", [], ROOT / "compilers/linux/compiler"),
        ("arm64-qemu", ["qemu-aarch64"], ROOT / "compilers/linux/arm64/compiler.arm64"),
    ]
    if a.baseline:
        lanes.append(("x86-baseline", [], a.baseline.resolve()))
    rows = []
    with tempfile.TemporaryDirectory(prefix="sov-local-names-") as td:
        td = Path(td)
        src = td / "growth.sov"
        src.write_text(source)
        images = {}
        for name, prefix, cc in lanes:
            out = td / name
            p = run([*prefix, cc, src, "-o", out])
            assert p.returncode == 0, (name, p.returncode, p.stderr)
            images[name] = out.read_bytes()
            for extra in ([], ["one"], ["one", "two"]):
                p = run([*prefix, out, *extra])
                argc = 1 + len(extra)
                want = [count * (count + 1) // 2 +
                        argc * (count + (count + 6) // 7) for count in sizes]
                assert (p.returncode, p.stderr) == (0, b""), (name, p)
                assert list(map(int, p.stdout.split())) == want, (name, p.stdout, want)
            rows.append(dict(lane=name, passed=True,
                             compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),
                             image_sha256=hashlib.sha256(out.read_bytes()).hexdigest()))
            print("ok", name, len(sizes), "functions, three argv counts", flush=True)
        if a.baseline:
            assert images["x86-64"] == images["x86-baseline"], "table shape changed code"
    report = dict(passed=True, local_counts=sizes, lanes=rows)
    if a.output:
        a.output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
