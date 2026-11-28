#!/usr/bin/env python3
"""Attribute compiler passes using an ephemeral instrumented build and noopt control.

Instrumentation never enters the shipped source or executable. Its compiler
must emit the identical target image, including the build ID. Inclusive pass
times overlap (compile_src contains optimize_task); they must not be summed.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import statistics
import tempfile

from build_noopt import CORE, ROOT, SEED, build_control, measure, run

PASSES = ["load_file", "sov_mark", "native_init", "native_unpack",
          "native_reloc", "native_ref", "native_dependency", "native_spanok", "source_lines", "dce_scan", "compile_src", "cfg_dominators", "ir_verify",
          "optimize_task", "lir_x_features", "lir_x_cnst", "ips_run", "lir_x_sforward",
          "lir_x_bforward", "lir_x_cse", "lir_x_sr", "lir_x_bce", "lir_x_copies",
          "lir_x_deadstores", "lir_x_dce", "lir_x_unroll", "lir_x_licm",
          "lir_x_ivals", "lir_x_argscan", "lir_x_lprom", "lir_x_fvals",
          "lir_x_iprom", "lir_x_alloc", "lir_x_jhome", "lower_ir_x64",
          "emit_prelude", "write_image_fd", "bid_bytes", "flush_image",
          "emit_hex", "top_line", "stmt_at", "expr_lvl", "primary", "do_call",
          "load_name", "mov_imm", "ir_row", "dce_live_scan", "dce_live_words"]


def instrument(source, passes):
    wrappers = []
    for index, name in enumerate(passes):
        pattern = re.compile(r"^" + name + r"(?: ([^\n:]*))?:\n", re.M)
        matches = list(pattern.finditer(source))
        assert len(matches) == 1, name
        match = matches[0]
        args = (match.group(1) or "").split()
        header = name + (" " + " ".join(args) if args else "") + ":\n"
        replacement = "pt_body_" + header
        source = source[:match.start()] + replacement + source[match.end():]
        wrappers.append(header + "  pt_begin: pt_clock()\n"
                        "  pt_result: pt_body_" + name + "(" + ",".join(args) + ")\n"
                        "  dummy: pt_add(" + str(index) + ",pt_clock() - pt_begin)\n"
                        "  return pt_result\n")
    # Keep timers around actual native kernels too. In this private compiler,
    # redirect pt_body_NAME when it exists in the compilation's symbol table;
    # compiling the uninstrumented production core takes the ordinary target.
    # This affects only private instrumentation, never production source.
    for name in passes:
        target = "pt_body_" + name
        pat = re.compile(r'^( +)([A-Za-z_][A-Za-z_0-9]*): sym_find\("' + re.escape(name) + r'",[0-9]+\)$', re.M)
        def redirect(m):
            indent, var = m.group(1, 2)
            return (f'{indent}{var}: sym_find("{target}",{len(target)})\n'
                    f'{indent}if {var} < 1\n'
                    f'{indent}  {var}: sym_find("{name}",{len(name)})')
        source = pat.sub(redirect, source)
    # Compact native templates resolve their selected entry through one helper.
    # Keep callbacks at the original wrapper so nested pass time is measured.
    source = source.replace("native_entryid p n:\n  return sym_find(p,n)\n", """native_entryid p n:
  pt_name: arena + 41105000
  poke_i64(pt_name,0,6879640335339713648)
  pt_j: 0
  as long as pt_j < n
    poke_byte(pt_name,8 + pt_j,peek_byte(p,pt_j))
    pt_j: pt_j + 1
  pt_id: sym_find(pt_name,n + 8)
  if pt_id > 0
    return pt_id
  return sym_find(p,n)
""")
    # This gap is disjoint from all production arenas/tables, including DCE.
    helpers = """pt_clock:
  pt_buf: arena + 41104096
  pt_rc: syscall(228,4,pt_buf,0,0,0,0)
  if pt_rc is not 0
    syscall(60,91,0,0,0,0,0)
  return peek_i64(pt_buf,0) * 1000000000 + peek_i64(pt_buf,8)
pt_add pt_id pt_ns:
  pt_at: arena + 41100000 + pt_id * 16
  poke_i64(pt_at,0,peek_i64(pt_at,0) + pt_ns)
  poke_i64(pt_at,8,peek_i64(pt_at,8) + 1)
  return 0
pt_dump:
  pt_i: 0
"""
    helpers += "  as long as pt_i < " + str(len(passes)) + "\n"
    helpers += """    print pt_i
    print peek_i64(arena + 41100000,pt_i * 16 + 8)
    print peek_i64(arena + 41100000,pt_i * 16)
    pt_i: pt_i + 1
  return 0
"""
    start = source.index("main argc argv:\n")
    end = re.search(r"^[A-Za-z_][A-Za-z_0-9]*(?: [^\n:]*)?:\n", source[start + 16:], re.M)
    stop = start + 16 + end.start()
    body = source[start:stop]
    pos = body.rfind("  return 0\n")
    assert pos >= 0
    body = body[:pos] + "  dummy: pt_dump()\n" + body[pos:]
    source = source[:start] + body + source[stop:]
    return source + "\n" + "\n".join(wrappers) + helpers


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output", required=True, type=Path)
    ap.add_argument("--repeat", type=int, default=5, choices=range(1, 12))
    a = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    cpu = min(os.sched_getaffinity(0))
    os.sched_setaffinity(0, {cpu})
    source = CORE.read_text()
    # Wrapping an inlined dependency changes its source body. Measure those
    # helpers separately so the main pass build keeps its production drivers.
    from gen_compiler_algorithms import generate_with_dependencies
    from gen_compiler_native import compile_kernels
    from compiler_native import longest_signature
    _, dependencies = generate_with_dependencies()
    wrapped_helpers = set(PASSES) & set().union(*dependencies.values())
    groups = [[name for name in PASSES if name not in wrapped_helpers]]
    groups += [[name] for name in PASSES if name in wrapped_helpers]
    kernels = compile_kernels()
    with tempfile.TemporaryDirectory(prefix="sov-pass-cost-") as td:
        tmp = Path(td)
        src, spy = tmp / "instrumented.sov", tmp / "compiler.timing"
        stage, target = tmp / "compiler.timing-stage", tmp / "target"
        run([SEED, CORE, "-o", target, "--unsafe", "--allow-fs"])
        expected = target.read_bytes()
        samples = {name: [] for name in PASSES}
        counts = {}
        selections = []
        for group in groups:
            src.write_text(instrument(source, group))
            run([SEED, src, "-o", stage, "--unsafe", "--allow-fs"])
            run([stage, src, "-o", spy, "--unsafe", "--allow-fs"])
            native_names = [name for name in
                            ("dce_scan", "native_spanok", "do_call", "source_lines")
                            if name in group]
            for name in native_names:
                data, relocs = kernels["auto_" + name]
                assert longest_signature(data, relocs) in spy.read_bytes(), (
                    name, "timing build declined its production native driver")
            selections.append(dict(passes=group, native_drivers=native_names))
            for _ in range(a.repeat):
                result = run([spy, CORE, "-o", target, "--unsafe", "--allow-fs"])
                assert target.read_bytes() == expected, "instrumentation changed target bytes"
                values = list(map(int, result.stdout.split()))
                assert len(values) == len(group) * 3, result.stdout[-200:]
                for i, name in enumerate(group):
                    assert values[i * 3] == i
                    counts[name] = values[i * 3 + 1]
                    samples[name].append(values[i * 3 + 2])
        for name in ("lir_x_cnst", "lir_x_features", "lir_x_cse", "lir_x_copies",
                     "lir_x_dce", "lir_x_deadstores", "ir_row"):
            assert counts[name] > 0, (name, "native dispatch bypassed the timer")
        control = build_control(tmp)
        rows = {tag: measure([cc, CORE, "-o", target, "--unsafe", "--allow-fs"], a.repeat)
                for tag, cc in [("production", SEED), ("noopt", control)]}
        report = {"compiler_sha256": hashlib.sha256(SEED.read_bytes()).hexdigest(),
                  "source_sha256": hashlib.sha256(source.encode()).hexdigest(),
                  "pinned_cpu": cpu, "identical_target_bytes": True,
                  "timing": "inclusive CLOCK_MONOTONIC_RAW nanoseconds; nested rows overlap; ephemeral instrumentation",
                  "timing_groups": selections,
                  "passes": {name: {"calls": counts[name], "samples_ns": samples[name],
                                    "median_ms": statistics.median(samples[name]) / 1e6}
                             for name in PASSES},
                  "wall_time": rows,
                  "optimization_delta_ms": rows["production"]["median_ms"] - rows["noopt"]["median_ms"]}
    a.output.write_text(json.dumps(report, indent=2) + "\n")
    for name, row in sorted(report["passes"].items(), key=lambda item: -item[1]["median_ms"]):
        print(f"{name:<20} {row['median_ms']:8.3f} ms {row['calls']:5} calls")
    print("wall ms", {k: v["median_ms"] for k, v in rows.items()})


if __name__ == "__main__":
    main()
