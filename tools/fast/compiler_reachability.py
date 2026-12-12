#!/usr/bin/env python3
"""Quoted names are data; live unresolved runtime calls reject, dead calls stay dead."""
import argparse
import hashlib
import json
from pathlib import Path
import resource
import subprocess
import tempfile
from fixture_source import unsafe_tasks

ROOT = Path(__file__).resolve().parents[2]
CC = ROOT / "compilers/linux/compiler"
CORE = ROOT / "tools/fast/native_core.sov"


def run(command):
    return subprocess.run(["timeout", "-k", "2s", "15s", *map(str, command)],
                          cwd=ROOT, capture_output=True, timeout=18)


def stamp_oracle(core, directory, compiler):
    from keyword_ids import function
    # Force an owner stamp to equal a real definition position. Sharing the
    # fields would silently omit the edge and invalidate forward body guards.
    from compiler_rows import support
    from compiler_native import longest_signature
    from gen_compiler_native import compile_kernels
    source = support(core) + "arena: 0\nDCE_HASH: 0\nDCE_IDS: 524288\nDCE_EDGE: 600000\nDCE_QUEUE: 800000\n"
    source += function(core, 'dce_add')
    source += """main:
  dummy: oracle_init()
  arena: syscall(9,0,1048576,3,34,0 - 1,0)
  if arena < 0
    return 3
  target: 3
  position: 42
  as long as target < 259
    poke_i32(arena,target * 32 + 28,position)
    count: dce_add(41,target,0)
    print count
    count: dce_add(41,target,count)
    print count
    count: dce_add(42,target,count)
    print count
    print peek_i32(arena,target * 32 + 28)
    print peek_i64(arena + DCE_EDGE,0)
    print peek_i64(arena + DCE_EDGE,8)
    print peek_i64(arena + DCE_EDGE,16)
    print peek_i64(arena + DCE_EDGE,24)
    target: target + 1
    position: position + 997
  return 0
"""
    src, image = directory/'stamp.sov', directory/'stamp'
    data, relocs = compile_kernels()['auto_dce_add']
    signature = longest_signature(data, relocs)
    expected = []
    for target in range(3, 259):
        position = 42 + (target - 3) * 997
        expected += [1, 1, 2, position, 41, target, 42, target]
    lanes = {}
    for lane in ('source', 'native'):
        src.write_text(source if lane == 'native' else source.replace('compile_src', 'probe_compile'))
        result = run([compiler, src, '-o', image, '--unsafe', '--allow-fs'])
        assert result.returncode == 0, result.stderr
        assert (signature in image.read_bytes()) == (lane == 'native'), ('DCE stamp selection', lane)
        result = run([image])
        assert result.returncode == 0 and list(map(int, result.stdout.split())) == expected, ('DCE body/stamp slabs', lane, result)
        lanes[lane] = dict(cases=256, stdout_sha256=hashlib.sha256(result.stdout).hexdigest())
    return dict(name='disjoint-body-and-owner-stamps', passed=True, cases=256, colliding_position=42, lanes=lanes)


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
            src.write_text(unsafe_tasks(source))
            p = run([a.compiler, src, "-o", out])
            assert p.returncode == 0, (name, p.returncode, p.stderr)
            result = run([out])
            assert (result.returncode, result.stdout) == (0, want), (name, result.returncode, result.stdout, want)
            rows.append(dict(name=name, passed=True, source_sha256=hashlib.sha256(source.encode()).hexdigest()))
        # Comments can contain arbitrary quotes and apparent calls.
        source = dead + "# ' \" _sov_absent_comment() dead()\nmain:\n    return 0 # \" dead()\n"
        src, out = t / "comments.sov", t / "comments"
        src.write_text(unsafe_tasks(source))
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
        src.write_text(unsafe_tasks(source))
        p = run([a.compiler, src, "-o", out])
        assert p.returncode == 0, ("edge-growth", p.returncode, p.stderr)
        result = run([out])
        assert (result.returncode, result.stdout) == (0, b"13\n"), ("edge-growth", result)
        rows.append(dict(name="edge-growth", passed=True, distinct_edges=9901,
                         source_sha256=hashlib.sha256(source.encode()).hexdigest()))
        for place, body in (("dead", "dead:\n    return _sov_actually_absent()\nmain:\n    return 0\n"),
                            ("live", "main:\n    return _sov_actually_absent()\n")):
            src, out = t / ("undefined-" + place + ".sov"), t / ("undefined-" + place)
            src.write_text(unsafe_tasks(body))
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
        rows.append(stamp_oracle(CORE.read_text(), t, a.compiler))
    result = dict(passed=True, cases=rows,
                  compiler_sha256=hashlib.sha256(a.compiler.read_bytes()).hexdigest(),
                  source_sha256=hashlib.sha256(CORE.read_bytes()).hexdigest())
    if a.output:
        a.output.write_text(json.dumps(result, indent=2) + "\n")
    print(len(rows), "reachability literal/comment and actual-undefined cases pass")


if __name__ == "__main__":
    main()
