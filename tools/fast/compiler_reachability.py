#!/usr/bin/env python3
"""Quoted names are data; live unresolved runtime calls reject, dead calls stay dead."""
import argparse
import hashlib
import json
from pathlib import Path
import resource
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
CC = ROOT / "compilers/linux/compiler"
CORE = ROOT / "tools/fast/native_core.sov"


def run(command):
    return subprocess.run(["timeout", "-k", "2s", "15s", *map(str, command)],
                          cwd=ROOT, capture_output=True, timeout=18)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--compiler", type=Path, default=CC)
    ap.add_argument("--output", type=Path)
    a = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    rows = []
    cases = [
        ("unknown-runtime-literal", '"_sov_absent_literal()"', b"_sov_absent_literal()\n"),
        ("dead-call-literal", '"dead()"', b"dead()\n"),
        ("address-literal", '"addr_of dead"', b"addr_of dead\n"),
        ("hash-in-literal", '"# _sov_absent_literal() dead()"', b"# _sov_absent_literal() dead()\n"),
        ("colon-in-literal", '"dead: _sov_absent_literal()"', b"dead: _sov_absent_literal()\n"),
        ("single-quoted", "'_sov_absent_literal() dead()'", b"_sov_absent_literal() dead()\n"),
        ("escaped-quote", '\"a \\\" _sov_absent_literal() dead()\"', b'a " _sov_absent_literal() dead()\n'),
    ]
    dead = "dead:\n    return absent_user_task()\n"
    with tempfile.TemporaryDirectory(prefix="sov-reachability-") as td:
        t = Path(td)
        for name, literal, want in cases:
            source = dead + "main:\n    print " + literal + "\n    return 0\n"
            src, out = t / (name + ".sov"), t / name
            src.write_text(source)
            p = run([a.compiler, src, "-o", out])
            assert p.returncode == 0, (name, p.returncode, p.stderr)
            result = run([out])
            assert (result.returncode, result.stdout) == (0, want), (name, result.returncode, result.stdout, want)
            rows.append(dict(name=name, passed=True, source_sha256=hashlib.sha256(source.encode()).hexdigest()))
        # Comments can contain arbitrary quotes and apparent calls.
        source = dead + "# ' \" _sov_absent_comment() dead()\nmain:\n    return 0 # \" dead()\n"
        src, out = t / "comments.sov", t / "comments"
        src.write_text(source)
        p = run([a.compiler, src, "-o", out])
        assert p.returncode == 0 and run([out]).returncode == 0, ("comments", p.stderr)
        rows.append(dict(name="comments", passed=True))
        # More than 8192 distinct owner/target pairs must retain a late edge.
        # Undefined ordinary calls in dead owners also detect a silent fallback.
        lines = ["required:\n    return 13"]
        lines += [f"common_{j}:\n    return {j}" for j in range(10)]
        for i in range(900):
            lines.append(f"padding_{i}:")
            lines += [f"    dummy: common_{j}()" for j in range(10)]
            lines.append("    return absent_user_task()")
        lines += ["main:", "    print required()", "    return 0"]
        source = "\n".join(lines) + "\n"
        src, out = t / "edge-growth.sov", t / "edge-growth"
        src.write_text(source)
        p = run([a.compiler, src, "-o", out])
        assert p.returncode == 0, ("edge-growth", p.returncode, p.stderr)
        result = run([out])
        assert (result.returncode, result.stdout) == (0, b"13\n"), ("edge-growth", result)
        rows.append(dict(name="edge-growth", passed=True, distinct_edges=9901,
                         source_sha256=hashlib.sha256(source.encode()).hexdigest()))
        for place, body in (("dead", "dead:\n    return _sov_actually_absent()\nmain:\n    return 0\n"),
                            ("live", "main:\n    return _sov_actually_absent()\n")):
            src, out = t / ("undefined-" + place + ".sov"), t / ("undefined-" + place)
            src.write_text(body)
            p = run([a.compiler, src, "-o", out])
            if place == "live":
                assert p.returncode == 2 and b"_sov_actually_absent" in p.stderr, (place, p.returncode, p.stderr)
                assert not out.exists()
            else:
                # Existing N08 contract poisons reachable callers; unused tasks
                # may contain an unresolved call and are never executed.
                assert p.returncode == 0, (place, p.returncode, p.stderr)
                result = run([out])
                assert (result.returncode, result.stdout, result.stderr) == (0, b"", b""), result
            rows.append(dict(name="actual-undefined-" + place, passed=True))
    result = dict(passed=True, cases=rows,
                  compiler_sha256=hashlib.sha256(a.compiler.read_bytes()).hexdigest(),
                  source_sha256=hashlib.sha256(CORE.read_bytes()).hexdigest())
    if a.output:
        a.output.write_text(json.dumps(result, indent=2) + "\n")
    print(len(rows), "reachability literal/comment and actual-undefined cases pass")


if __name__ == "__main__":
    main()
