#!/usr/bin/env python3
"""Attribute compiler passes using an ephemeral instrumented build and noopt control.

Instrumentation never enters the shipped source or executable. Its compiler
must emit the identical target image, including the build ID. Inclusive pass
times overlap (compile_src contains optimize_task); they must not be summed.
"""
import argparse
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import statistics
import tempfile
import subprocess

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
          "load_name", "mov_imm", "p3_ir_row", "dce_live_scan", "dce_live_words"]

# x86-64 profiles the growable packed-row append task. The ARM64 emitter
# still has its own ir_row; this profiler does not build that architecture.
RETIRED = {"ir_row": {"replacement": "p3_ir_row", "target": "x86_64",
                      "scope": "Timed calls to the packed IR row append task. "
                               "The private wrapper can decline callers that inline the production body."}}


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
    ap.add_argument("--stage", action="append", choices=PASSES,
                    help="run a bounded attribution pilot; repeat to select multiple stages")
    ap.add_argument("--artifacts", type=Path, help="new directory for raw sources, commands and images")
    ap.add_argument("--fixed-point-reference", action="store_true",
                    help="stage pilot only: compare against the stable uninstrumented maintained compiler")
    a = ap.parse_args()
    if a.fixed_point_reference and not a.stage:
        ap.error("--fixed-point-reference requires an explicit bounded --stage pilot")
    selected = a.stage or PASSES
    if len(selected) != len(set(selected)):
        ap.error("duplicate --stage")
    resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    cpu = min(os.sched_getaffinity(0))
    os.sched_setaffinity(0, {cpu})
    source = CORE.read_text()
    # Wrapping an inlined dependency changes its source body. Measure those
    # helpers separately so the main pass build keeps its production drivers.
    from gen_compiler_algorithms import generate_with_dependencies
    from compiler_native import longest_signature
    _, dependencies = generate_with_dependencies()
    wrapped_helpers = set(selected) & set().union(*dependencies.values())
    groups = [group for group in [[name for name in selected if name not in wrapped_helpers],
                                  *[[name] for name in selected if name in wrapped_helpers]] if group]
    required_native = ("dce_scan", "native_spanok", "do_call", "source_lines")
    kernels = {}
    if set(required_native) & set(selected):
        from gen_compiler_native import compile_kernels
        kernels = compile_kernels()
    def sha(data):
        return hashlib.sha256(data).hexdigest()
    with ExitStack() as stack:
        if a.artifacts:
            tmp = a.artifacts.resolve()
            tmp.mkdir(mode=0o700)
        else:
            tmp = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="sov-pass-cost-")))

        def execute(log, command):
            cmd = [str(value) for value in command]
            args = ["timeout", "-k", "2s", "15s", *cmd]
            try:
                result = run(cmd, check=False)
                rc, stdout, stderr = result.returncode, result.stdout, result.stderr
            except subprocess.TimeoutExpired as exc:
                rc, stdout, stderr = 124, exc.stdout or b"", exc.stderr or b""
            log.with_suffix(".stdout").write_bytes(stdout)
            log.with_suffix(".stderr").write_bytes(stderr)
            log.with_suffix(".json").write_text(json.dumps(dict(argv=args, cwd=str(ROOT), rc=rc,
                stdout_sha256=sha(stdout), stderr_sha256=sha(stderr)), indent=2) + "\n")
            if rc:
                raise RuntimeError(f"{cmd[0]} exited {rc}: {stderr.decode(errors='replace')[-1500:]}")
            return stdout

        target = tmp / "target"
        execute(tmp / "reference", [SEED, CORE, "-o", target, "--unsafe", "--allow-fs"])
        installed_output = target.read_bytes()
        if not installed_output:
            raise RuntimeError("empty control compiler output")
        expected = installed_output
        (tmp / "installed-output.image").write_bytes(installed_output)
        if a.fixed_point_reference:
            gen2, gen3 = tmp / "plain-gen2", tmp / "plain-gen3"
            execute(tmp / "gen2-build", [target, CORE, "-o", gen2, "--unsafe", "--allow-fs"])
            execute(tmp / "gen3-build", [gen2, CORE, "-o", gen3, "--unsafe", "--allow-fs"])
            expected = gen2.read_bytes()
            if not expected or expected != gen3.read_bytes():
                raise RuntimeError("uninstrumented maintained generations are not a byte-identical fixed point")
        (tmp / "reference.image").write_bytes(expected)
        (tmp / "profiled-source.sov").write_text(source)
        samples = {name: [] for name in selected}
        calls = {name: [] for name in selected}
        selections = []
        for index, group in enumerate(groups):
            folder = tmp / f"group-{index:02}"
            folder.mkdir()
            src, spy = folder / "instrumented.sov", folder / "compiler.timing"
            stage = folder / "compiler.timing-stage"
            src.write_text(instrument(source, group))
            execute(folder / "stage-build", [SEED, src, "-o", stage, "--unsafe", "--allow-fs"])
            execute(folder / "spy-build", [stage, src, "-o", spy, "--unsafe", "--allow-fs"])
            native_names = [name for name in required_native if name in group]
            for name in native_names:
                data, relocs = kernels["auto_" + name]
                assert longest_signature(data, relocs) in spy.read_bytes(), (
                    name, "timing build declined its production native driver")
            selections.append(dict(passes=group, native_drivers=native_names,
                                   instrumented_source_sha256=sha(src.read_bytes()),
                                   instrumented_compiler_sha256=sha(spy.read_bytes())))
            for n in range(a.repeat):
                target.unlink(missing_ok=True)
                stdout = execute(folder / f"sample-{n:02}", [spy, CORE, "-o", target, "--unsafe", "--allow-fs"])
                actual = target.read_bytes()
                (folder / f"sample-{n:02}.image").write_bytes(actual)
                if actual != expected:
                    raise RuntimeError("instrumentation changed target bytes: "
                                       f"expected {len(expected)} B {sha(expected)}; "
                                       f"received {len(actual)} B {sha(actual)}")
                values = list(map(int, stdout.split()))
                assert len(values) == len(group) * 3, stdout[-200:]
                for i, name in enumerate(group):
                    assert values[i * 3] == i
                    calls[name].append(values[i * 3 + 1])
                    samples[name].append(values[i * 3 + 2])
        required = {"lir_x_cnst", "lir_x_features", "lir_x_cse", "lir_x_copies",
                    "lir_x_dce", "lir_x_deadstores", "p3_ir_row"}
        for name in required & set(selected):
            assert all(count > 0 for count in calls[name]), (name, "native dispatch bypassed the timer")
        rows = {}
        if not a.stage:
            control = build_control(tmp)
            rows = {tag: measure([cc, CORE, "-o", target, "--unsafe", "--allow-fs"], a.repeat)
                    for tag, cc in [("production", SEED), ("noopt", control)]}
        report = {"compiler_sha256": hashlib.sha256(SEED.read_bytes()).hexdigest(),
                  "source_sha256": hashlib.sha256(source.encode()).hexdigest(),
                  "pinned_cpu": cpu, "identical_target_bytes": True,
                  "reference_image_sha256": sha(expected), "complete_stage_matrix": not a.stage,
                  "reference_kind": ("stable-maintained-gen2-and-gen3" if a.fixed_point_reference
                                     else "installed-seed-output"),
                  "installed_output_sha256": sha(installed_output),
                  "reference_equals_installed_output": expected == installed_output,
                  "timing": "inclusive CLOCK_MONOTONIC_RAW nanoseconds; nested rows overlap; ephemeral instrumentation",
                  "timing_groups": selections,
                  "retired_stage_tasks": RETIRED,
                  "passes": {name: {"calls": calls[name][-1], "calls_samples": calls[name],
                                    "samples_ns": samples[name],
                                    "median_ms": statistics.median(samples[name]) / 1e6}
                             for name in selected},
                  "wall_time": rows,
                  "optimization_delta_ms": (rows["production"]["median_ms"] - rows["noopt"]["median_ms"]
                                            if rows else None)}
    a.output.write_text(json.dumps(report, indent=2) + "\n")
    for name, row in sorted(report["passes"].items(), key=lambda item: -item[1]["median_ms"]):
        print(f"{name:<20} {row['median_ms']:8.3f} ms {row['calls']:5} calls")
    print("wall ms", {k: v["median_ms"] for k, v in rows.items()})


if __name__ == "__main__":
    main()
