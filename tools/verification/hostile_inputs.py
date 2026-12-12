#!/usr/bin/env python3
"""Bounded grammar and physical-input regression checks for a chosen x64 compiler."""
import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import platform
import random
import re
import resource
import shutil
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
MIB = 1 << 20
FILE_LIMIT = 32 * MIB
SEED = 534056298977
SIMPLE = b"main:\n    print 42\n"
SIZE_DIAGNOSTIC = b"source size exceeds the supported representation"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def lexical_number(value):
    return str(value) if value >= 0 else f"(0 - {-value})"


def signed_div(a, b):
    return (abs(a) // abs(b)) * (-1 if (a < 0) != (b < 0) else 1)


def expression(rng, depth, registers, edges):
    if not depth:
        name = rng.choice(tuple(registers))
        edges["variable"] += 1
        return name, registers[name]
    op = rng.choice(("+", "-", "*", "/", "%"))
    edges[op] += 1
    left, a = expression(rng, depth - 1, registers, edges)
    if op in ("/", "%"):
        b = rng.choice((-7, -3, -1, 1, 3, 7))
        right = lexical_number(b)
    else:
        right, b = expression(rng, depth - 1, registers, edges)
    evaluators = {"+": lambda: a + b, "-": lambda: a - b, "*": lambda: a * b,
                  "/": lambda: signed_div(a,b), "%": lambda: a - signed_div(a,b) * b}
    value = evaluators[op]()
    if not -(1 << 63) <= value < (1 << 63):
        raise ValueError("generator exceeded declared checked semantics")
    return f"({left} {op} {right})", value


def grammar_fixture(seed):
    rng = random.Random(seed)
    functions, calls, expected, edges = [], [], [], Counter()
    for i in range(96):
        registers = dict(zip("abc", (rng.randrange(-17, 18) for _ in range(3))))
        first, x = expression(rng, 1 + i % 3, registers, edges)
        second, y = expression(rng, 1 + (i + 1) % 3, registers, edges)
        name = f"evaluate_{i}"
        functions.append(f"{name} a b c:\n    if a < b\n        return {first}\n    return {second}\n")
        args = ", ".join(lexical_number(v) for v in registers.values())
        calls.append(f"    print {name}({args})\n")
        selected = registers["a"] < registers["b"]
        edges["comparison_true" if selected else "comparison_false"] += 1
        expected.append(x if selected else y)
    source = ("\n".join(functions) + "\nmain:\n" + "".join(calls)).encode()
    return source, "".join(f"{x}\n" for x in expected).encode(), dict(edges)


def sized(source, limit):
    unit = b"# " + b"x" * 1021 + b"\n"
    full, tail = divmod(limit - len(source), len(unit))
    return source + unit * full + (b"#" + b"x" * (tail - 1) if tail else b"")


def cases(seed):
    src, expected, grammar_edges = grammar_fixture(seed)
    yield "grammar", {"input.sov": src}, expected, "value", grammar_edges
    yield "utf8", {"input.sov": 'main:\n    print "é🙂"\n'.encode()}, "é🙂\n".encode(), "value", {}
    yield "missing-include", {"input.sov": b"include missing.sov\n" + SIMPLE}, b"error:", "reject", {}
    yield "self-cycle", {"input.sov": b"include input.sov\n" + SIMPLE}, b"code 40", "reject", {}
    yield "two-file-cycle", {"input.sov": b"include child.sov\n" + SIMPLE,
                             "child.sov": b"include input.sov\n"}, b"code 40", "reject", {}
    yield "include-depth256", {"input.sov": b"include f0.sov\n" + SIMPLE, **{
        f"f{i}.sov": (f"include f{i+1}.sov\n").encode() if i < 255 else b"# Leaf\n"
        for i in range(256)}}, b"42\n", "value", {"physical_include_nodes":256}
    for name, text in (("nul", b"    print \0" + b"42"), ("invalid-utf8", b"    print \xff"),
                       ("unbalanced-expression", b"    print (1 + 2"),
                       ("removed-arrow", b"    if 1 -> print 2")):
        yield name, {"input.sov": b"main:\n" + text + b"\n"}, b"error:", "reject", {}
    for label, delta in (("below", -1), ("at", 0), ("above", 1)):
        want = (SIZE_DIAGNOSTIC, "reject") if delta > 0 else (b"42\n", "value")
        yield "root-" + label, {"input.sov": sized(SIMPLE, FILE_LIMIT + delta)}, *want, {}
        yield "include-" + label, {"input.sov": b"include child.sov\n" + SIMPLE,
                                  "child.sov": sized(b"", FILE_LIMIT + delta)}, *want, {}
    yield "oversize-cannot-fallback", {"input.sov": b"include borrow_check.sov\n" + SIMPLE,
                                      "borrow_check.sov": sized(b"", FILE_LIMIT + 1)}, SIZE_DIAGNOSTIC, "reject", {}
    yield "aggregate", {"input.sov": b"include a.sov\ninclude b.sov\n" + SIMPLE,
                        "a.sov": sized(b"",17*MIB), "b.sov": sized(b"",17*MIB)}, b"42\n", "value", {}
    yield "startup-oom", {"input.sov": SIMPLE}, b"arena failed\n", "oom", {}


def process(argv, directory, label, memory=1024*MIB):
    def cap():
        resource.setrlimit(resource.RLIMIT_AS, (memory, memory))
        resource.setrlimit(resource.RLIMIT_CORE, (0,0))
    cmd = ["/usr/bin/timeout", "-k", "2s", "15s", *map(str, argv)]
    start = time.monotonic()
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, timeout=18, preexec_fn=cap)
    for suffix, data in (("stdout", p.stdout), ("stderr", p.stderr)):
        (directory/(label+"."+suffix)).write_bytes(data)
    return p, {"argv":cmd, "rc":p.returncode, "seconds": time.monotonic() - start,
               "stdout_sha256":sha(p.stdout), "stderr_sha256":sha(p.stderr),
               "memory_cap":memory, "timeout_seconds":15}


def exercise(cc, name, files, expected, check, details, do, scratch):
    do.mkdir()
    scratch.mkdir()
    inputs = {}
    for filename, source in files.items():
        (scratch/filename).write_bytes(source)
        raw = gzip.compress(source, compresslevel=3, mtime=0)
        saved = do/(filename+".gz")
        saved.write_bytes(raw)
        inputs[filename] = {"bytes":len(source),"sha256":sha(source),"gzip_sha256":sha(raw),"path":str(saved)}
    image = scratch/"program"
    old = b"existing output sentinel\n"
    if check == "oom":
        image.write_bytes(old)
        (do/"before.bin").write_bytes(old)
    p, built = process([cc, scratch/"input.sov", "-o", image], do, "compile",
                       64*MIB if check == "oom" else 1024*MIB)
    data = image.read_bytes() if image.is_file() else None
    result = {"case":name, "oracle":check, "expected_hex":expected.hex(),
              "inputs":inputs, "compile":built, "generated_cases":details}
    if data is not None:
        result["output_sha256"]=sha(data)
        shutil.copy2(image, do/"program")
    if check == "value":
        success = False
        if p.returncode == 0 and data:
            q, execution = process([image], do, "run")
            result["execution"] = execution
            success = q.returncode == 0 and q.stdout == expected and not q.stderr
    elif check == "reject":
        success = p.returncode == 2 and expected in p.stderr and not image.exists()
    elif check == "oom":
        success = p.returncode == 1 and p.stdout == expected and not p.stderr and data == old
    else:
        raise ValueError(check)
    result["passed"] = bool(success)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", required=True, type=Path)
    parser.add_argument("--artifacts", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--seed", default=SEED, type=int)
    a = parser.parse_args()
    cc = a.compiler.resolve(strict=True)
    if platform.machine() != "x86_64" or platform.system() != "Linux":
        parser.error("requires x86-64 Linux; other target lanes have separate obligations")
    digest = sha(cc.read_bytes())
    a.artifacts.mkdir(parents=True)
    rows=[]
    with tempfile.TemporaryDirectory(prefix="sov-m08-hostile-") as td:
        for name, files, expected, check, details in cases(a.seed):
            row = exercise(cc, name, files, expected, check, details, a.artifacts/name, Path(td)/name)
            rows.append(row)
            if not row["passed"]:
                print(f"FAIL {name}: compile exit {row['compile']['rc']}", flush=True)
    unchanged = sha(cc.read_bytes()) == digest
    report = {"schema":1,"kind":"native-hostile-input-frontier","compiler":str(cc),"compiler_sha256":digest,
              "host":platform.platform(),"seed":a.seed,
              "source_revision":subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
              "gate_sha256":sha(Path(__file__).read_bytes()),"unchanged_compiler":unchanged,"rows":rows,
              "counts":dict(Counter(r["oracle"] for r in rows)),
              "compiler_edge_and_branch_counts":"unmeasured; generator occurrence counts are not emitted-code coverage",
              "unchecked": ["other targets", "concurrent file mutation", "partial I/O/EINTR", "runtime arithmetic trap paths",
                            "FFI/unaligned loads", "module alias/lifetime", "worker publication and OOM after fork"],
              "pass_all":bool(rows) and all(r["passed"] for r in rows) and unchanged}
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps({"rows":len(rows),"passed":sum(r["passed"] for r in rows),"pass_all":report["pass_all"]}))
    return 0 if report["pass_all"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
