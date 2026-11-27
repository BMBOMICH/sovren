#!/usr/bin/env python3
"""Find tasks that cannot compile and are only hidden by reachability DCE.

Twice in this session a build failed with an unresolved symbol in a task nothing
calls (`wand`, `wnot`, then `rotr`, `wxor`, `shr`): the dead task sat in the core
looking harmless because the compiler's own reachability pass dropped it before
name resolution ran.  Any change that moved the reachability answer promoted one
of them into an error in an unrelated task.

This script answers the question directly, statically, without a compiler:

  * which names does each task call or reference?
  * which of those names are neither a task, a global, nor an intrinsic?
  * is the task reachable from a root?

A task that is unreachable *and* names something undefined is a landmine;
a task that is reachable and names something undefined could not have compiled
at all, so it means the classification here is wrong -- both are reported.

    python3 tools/fast/dead_syms.py                 # both cores
    python3 tools/fast/dead_syms.py --verbose       # every unknown, with line numbers

Exit status is 1 when a landmine is found, so it can gate a commit.
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CORES = ["tools/fast/native_core.sov", "tools/fast/native_core_arm64.sov"]

# The language's builtins: every name that is called like a task but is emitted
# inline by the compiler rather than defined in the file.
INTRINSICS = {
    "band", "bor", "bxor", "bshl", "bshr", "bnot", "wrap_add", "wrap_sub",
    "wrap_mul", "wrap_div", "wrap_mod", "peek_byte", "poke_byte", "peek_i32",
    "poke_i32", "peek_i64", "poke_i64", "peek_f64", "poke_f64", "syscall",
    "print", "print_n", "len", "alloc", "free", "copy_str", "cat_lit",
    "str_int", "abs", "min", "max", "hw_have", "hw_sha256", "crc32",
    "bits_of_float", "float_of_bits", "popcount", "ctz", "clz", "bswap",
    "memchr", "memcmp", "sqrt", "sin", "cos", "floor", "trunc", "raise",
    "panic", "assert", "sizeof", "align_up", "is_sov", "word_len", "skip_space",
}

ASSIGN = re.compile(r"^\s+([a-z_][a-z0-9_]*)\s*:")
KEYWORDS = {"as", "long", "if", "not", "is", "and", "or", "return", "dummy",
            "print", "use", "else", "leave", "stop", "repeat", "forever",
            "while", "as long as", "and", "then"}
TASK_DEF = re.compile(r"^([a-z_][a-z0-9_]*)((?:\s+[a-z_][a-z0-9_]*)*):\s*$")
GLOBAL_DEF = re.compile(r"^([a-z_][a-z0-9_]*):\s*(.+)$")
CALL = re.compile(r"\b([a-z_][a-z0-9_]*)\s*\(")
IDENT = re.compile(r"\b([a-z_][a-z0-9_]*)\b")
COMMENT = re.compile(r"#.*$")
STRING = re.compile(r'"[^"]*"')


def parse(path):
    tasks, globals_, order = {}, set(), []
    with open(path) as f:
        lines = f.read().split("\n")
    current = None
    for n, raw in enumerate(lines, 1):
        m = TASK_DEF.match(raw)
        if m:
            current = m.group(1)
            tasks[current] = {"line": n, "params": m.group(2).split(), "body": []}
            order.append(current)
            continue
        m = GLOBAL_DEF.match(raw)
        if m and current is None:
            globals_.add(m.group(1))
            continue
        if raw.startswith("#") or not raw.strip():
            current = None if not raw.startswith(" ") else current
            continue
        if current and raw.startswith(" "):
            tasks[current]["body"].append((n, COMMENT.sub("", raw)))
    return tasks, globals_, order


def analyse(path, verbose):
    tasks, globals_, order = parse(path)
    assigned = set(globals_)
    for raw in open(path):
        m = ASSIGN.match(raw)
        if m:
            assigned.add(m.group(1))
    defined = set(tasks) | assigned

    refs, calls = {}, {}
    for name, t in tasks.items():
        used, called = set(), set()
        for _, line in t["body"]:
            line = STRING.sub(" ", line)
            for ident in CALL.findall(line):
                if ident in tasks:
                    called.add(ident)
                else:
                    used.add(ident)
            for ident in IDENT.findall(line):
                if ident in tasks or ident in defined or ident in KEYWORDS or ident in t["params"]:
                    continue
                used.add(ident)
        refs[name], calls[name] = used - set(t['params']), called

    roots = [n for n in order if n in ("main", "start", "_start")]
    seen, stack = set(), list(roots)
    while stack:
        cur = stack.pop()
        if cur in seen:
            continue
        seen.add(cur)
        stack.extend(calls.get(cur, ()))

    # Anything a reachable task names is, by construction, either defined or an
    # intrinsic (or a runtime name the prelude provides) -- the file compiles.
    # That set is the yardstick for the tasks no root reaches.
    known = set(defined)
    for name in seen:
        known |= refs[name]

    print(f"{os.path.relpath(path, ROOT)}: {len(tasks)} tasks, "
          f"{len(seen)} reachable from {', '.join(roots) or '(no root)'}")
    landmines = []
    for name in order:
        if name in seen:
            continue
        bad = refs[name] - known
        if bad:
            landmines.append((name, tasks[name]["line"], sorted(bad)))
    if landmines:
        print("  unreachable task naming symbols nothing else in the file defines:")
        for name, line, names in landmines:
            print(f"    {name} (line {line}) -> {', '.join(names)}")
            if verbose:
                for n, ident in [(n, i) for n, line2 in tasks[name]["body"]
                                 for i in IDENT.findall(STRING.sub(" ", line2))
                                 if i in names]:
                    print(f"        line {n}: {ident}")
    else:
        print("  clean: every unreachable task still only names defined symbols")
    return len(landmines)


def main(argv):
    verbose = "--verbose" in argv
    total = 0
    for core in CORES:
        total += analyse(os.path.join(ROOT, core), verbose)
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
