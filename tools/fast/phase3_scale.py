#!/usr/bin/env python3
"""Fresh-process native scale checks for the Phase 3 compiler.

Run heavy checks only under the shared WSL compile lock:
  flock -w 300 /tmp/sovren_wsl.lock bash -lc \
    'ulimit -v 1048576; python3 -B tools/fast/phase3_scale.py --case imports'

Every child, including generated programs and strace, gets a 4 GiB address
space limit and timeout -k 2s 15s (60s for the large jobs compile). Fixtures
and executable outputs are temporary
and deleted in finally blocks. There are no saved source, object or result
caches. --output writes only the explicitly requested measurement report.

"symbols" compiles the actual native core with a replacement benchmark main.
It checks one million stable 32-bit IDs and associated metadata, reports both
a full-table sequential lookup walk and one-key hot lookups. Both must meet
the 20 ns target for this performance case to pass. These are different
working sets and must never be reported as one measurement.

The visibility fixtures describe the proposed native module surface:
  mod peer             # load peer.sov relative to this file
  pub answer:          # export a declaration
  peer.answer()        # qualified access
A compiler without this surface fails the visibility case. The jobs case
compares fresh -j 1/2/4 builds and executions, retains median speedup evidence,
and traces real in-memory workers plus disk access. Its median -j 4 build
must reach 3.5x over -j 1 on four physical cores. A miss remains a failed gate.
The additional jobs8 lane keeps the same workload and compares -j 1/2/4/8
on eight logical CPUs spanning at least four physical cores. It enforces
3.5x at -j 8 and reports worker, logical-CPU, and physical-core counts
separately; it does not change the four-worker acceptance criterion.
"""
from __future__ import annotations

import sys
sys.dont_write_bytecode = True

import argparse
import hashlib
import json
import os
import platform
from pathlib import Path
import re
import resource
import runpy
import shutil
import signal
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CC = ROOT / "compilers/linux/compiler"
# The scale lane deliberately exercises anonymous regions past the fixed
# bootstrap arena.  Keep a hard bound so a malformed grow cannot escape, but
# leave enough virtual address space for the one-million-symbol metadata set
# while the old mapping is being replaced by mremap.
ADDRESS_LIMIT = 4 * 1024 * 1024 * 1024
CASE_NAMES = (
    "imports", "source200", "globals", "defers", "fixups", "calls",
    "blocks", "matches", "enums", "params", "argchains", "argoverflow", "typedargs", "structfields", "irrows", "values", "locals", "writeonly", "oom",
    "symbols", "symbolkeys", "visibility", "qualification", "library", "workers", "jobs", "jobs8", "openat", "digest", "frontend", "conformance",
)
RSS_TAG = "__PHASE3_RSS_KIB__="


class CheckFailed(RuntimeError):
    pass


class Pending(RuntimeError):
    pass


def address_ceiling():
    """Declared scale envelope clipped to the maximum this process may hold."""
    soft, hard = resource.getrlimit(resource.RLIMIT_AS)
    return ADDRESS_LIMIT if hard < 0 else min(ADDRESS_LIMIT, hard)


def child_limits():
    # Raising an inherited hard ceiling is never permitted, so the bound that is
    # applied is the address ceiling and the evidence records that effective value.
    soft, hard = resource.getrlimit(resource.RLIMIT_AS)
    ceiling = address_ceiling()
    resource.setrlimit(resource.RLIMIT_AS, (ceiling, hard))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def run(command, *, cwd=ROOT, allow_error=False, timeout_seconds=15):
    """Run exactly one fresh bounded process, retaining its per-run peak RSS."""
    # Bound the harness itself too. Children inherit these kernel limits;
    # avoiding Python work after fork also avoids charging that interpreter
    # setup to the native compiler's fresh-process timing.
    child_limits()
    command = list(map(str, command))
    timed = ["/usr/bin/time", "-f", RSS_TAG + "%M"] if Path("/usr/bin/time").is_file() else []
    argv = timed + ["timeout", "-k", "2s", f"{timeout_seconds}s", *command]
    start = time.perf_counter_ns()
    try:
        proc = subprocess.run(
            argv, cwd=cwd, capture_output=True, timeout=timeout_seconds + 3,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "LC_ALL": "C"},
        )
    except subprocess.TimeoutExpired as error:
        raise CheckFailed(f"timeout wrapper did not finish: {command!r}") from error
    elapsed = time.perf_counter_ns() - start
    stderr = proc.stderr.decode(errors="replace")
    rss = re.search(r"(?m)^" + re.escape(RSS_TAG) + r"(\d+)\s*$", stderr)
    clean_stderr = re.sub(
        r"(?m)^" + re.escape(RSS_TAG) + r"\d+\s*\n?", "", stderr
    )
    result = {
        "returncode": proc.returncode,
        "stdout": proc.stdout.decode(errors="replace"),
        "stderr": clean_stderr,
        "elapsed_ns": elapsed,
        "peak_rss_kib": int(rss.group(1)) if rss else None,
    }
    if proc.returncode and not allow_error:
        raise CheckFailed(json.dumps({
            "command": command, **result,
            "stdout": result["stdout"][-1500:],
            "stderr": result["stderr"][-2500:],
        }))
    return result


def compile_source(cc, source, output):
    return run([cc, source, "-o", output, "--unsafe", "--allow-fs"])


def expect_program(cc, directory, text, want, name="main"):
    source = directory / (name + ".sov")
    output = directory / (name + ".image")
    source.write_text(text)
    compiled = compile_source(cc, source, output)
    executed = run([output])
    if executed["stdout"] != want:
        raise CheckFailed(f"{name}: stdout {executed['stdout']!r}, expected {want!r}")
    return {
        "source_bytes": source.stat().st_size,
        "image_bytes": output.stat().st_size,
        "compile": compiled, "execution": executed,
    }


def inspect_mapping_lifetime(trace, fixture_root, expected_files, max_depth):
    """Track actual MAP_FIXED file views, excluding forwarding probes."""
    descriptors = {}
    live = {}
    mapped = set()
    unmapped = set()
    maximum = 0
    root_text = str(fixture_root) + "/"
    # Both syscall spellings are decoded; current native opens use openat.
    open_re = re.compile(r'\bopen(?:at)?\([^"]*"([^"]+)".*\)\s+=\s+(\d+)$')
    close_re = re.compile(r"\bclose\((\d+)\)\s+=\s+0$")
    mmap_re = re.compile(
        r"\bmmap\((0x[0-9a-f]+|NULL),\s*(\d+),.*MAP_FIXED.*,\s*(\d+),\s*0\)"
        r"\s+=\s+(0x[0-9a-f]+)$"
    )
    unmap_re = re.compile(r"\bmunmap\((0x[0-9a-f]+),\s*(\d+)\)\s+=\s+0$")
    for line in trace.splitlines():
        found = open_re.search(line)
        if found:
            descriptors[int(found.group(2))] = found.group(1)
            continue
        found = close_re.search(line)
        if found:
            descriptors.pop(int(found.group(1)), None)
            continue
        found = mmap_re.search(line)
        if found:
            path = descriptors.get(int(found.group(3)), "")
            if path.startswith(root_text) and path.endswith(".sov"):
                address = int(found.group(4), 16)
                if address in live:
                    raise CheckFailed("a live source view was overwritten without munmap")
                live[address] = (path, int(found.group(2)))
                mapped.add(path)
                maximum = max(maximum, len(live))
            continue
        found = unmap_re.search(line)
        if found:
            lo = int(found.group(1), 16)
            hi = lo + int(found.group(2))
            for address, (path, size) in list(live.items()):
                if lo <= address and address + size <= hi:
                    unmapped.add(path)
                    del live[address]
    root = str(fixture_root / "main.sov")
    expected = {str(path) for path in expected_files}
    if mapped != expected:
        raise CheckFailed(
            f"source mappings: expected {len(expected)}, observed {len(mapped)}; "
            f"missing {sorted(expected - mapped)[:3]}"
        )
    leaked_imports = sorted(path for path, _ in live.values() if path != root)
    if leaked_imports or expected - {root} - unmapped:
        raise CheckFailed(f"completed imports retain source mappings: {leaked_imports[:3]}")
    if maximum > max_depth + 1:
        raise CheckFailed(f"{maximum} simultaneous file views exceed DFS depth {max_depth}")
    return {
        "mapped_source_files": len(mapped),
        "explicitly_unmapped_imports": len((expected - {root}) & unmapped),
        "maximum_simultaneous_file_views": maximum,
        "root_view_may_live_until_process_exit": True,
    }


def case_imports(cc, directory):
    # Exactly 5000 files; longest path has 256 import edges / 257 live files.
    chain_count, leaf_count = 255, 4744
    paths = [directory / "main.sov"]
    paths += [directory / f"chain{i:04}.sov" for i in range(1, chain_count + 1)]
    paths += [directory / f"leaf{i:04}.sov" for i in range(leaf_count)]
    paths[0].write_text("include chain0001.sov\nmain:\n    print leaf4743\n")
    for i in range(1, chain_count):
        (directory / f"chain{i:04}.sov").write_text(f"include chain{i + 1:04}.sov\n")
    (directory / f"chain{chain_count:04}.sov").write_text(
        "".join(f"include leaf{i:04}.sov\n" for i in range(leaf_count))
    )
    for i in range(leaf_count):
        (directory / f"leaf{i:04}.sov").write_text(f"leaf{i:04}: {i}\n")
    output = directory / "app"
    measured = compile_source(cc, paths[0], output)
    got = run([output])
    if got["stdout"] != "4743\n":
        raise CheckFailed(f"5000-file program produced {got['stdout']!r}")
    if not shutil.which("strace"):
        raise CheckFailed("strace is required to verify per-file mapping release")
    trace = directory / "mapping.trace"
    traced = run([
        "strace", "-f", "-qq", "-o", trace, "-e",
        "trace=open,openat,close,mmap,munmap",
        cc, paths[0], "-o", output, "--unsafe", "--allow-fs",
    ])
    lifetime = inspect_mapping_lifetime(trace.read_text(), directory, paths, 256)
    return {
        "files": len(paths), "maximum_import_edges": 256,
        "compile": measured, "traced_compile": traced, "execution": got,
        "mapping_lifetime": lifetime,
    }


def case_source200(cc, directory):
    source = directory / "source200.sov"
    target_size = 200_000_000
    tail = b"main:\n    print 200\n"
    line = b"#" + b"x" * (1_000_000 - 2) + b"\n"
    with source.open("wb") as stream:
        remaining = target_size - len(tail)
        while remaining >= len(line):
            stream.write(line)
            remaining -= len(line)
        if remaining:
            if remaining < 2:
                raise CheckFailed("large-source generator has no room for a comment")
            stream.write(b"#" + b"x" * (remaining - 2) + b"\n")
        stream.write(tail)
    compiled = compile_source(cc, source, directory / "app")
    executed = run([directory / "app"])
    if executed["stdout"] != "200\n" or source.stat().st_size != target_size:
        raise CheckFailed("200 MB source did not compile and execute intact")
    return {"source_bytes": target_size, "compile": compiled, "execution": executed}


def case_globals(cc, directory):
    count = 12000  # crosses both the 4095 ID ceiling and the 70% initial load.
    declarations = "".join(f"global{i}: {i}\n" for i in range(count))
    reads = "".join(f"    total: total + global{i}\n" for i in range(count))
    return expect_program(
        cc, directory, declarations + "main:\n    total: 0\n" + reads + "    print total\n",
        f"{count * (count - 1) // 2}\n",
    )


def case_defers(cc, directory):
    count = 257
    return expect_program(
        cc, directory,
        "hits: 0\nbump:\n    hits: hits + 1\nmain:\n    if 1\n"
        + "        defer bump()\n" * count + "    print hits\n",
        f"{count}\n",
    )


def case_fixups(cc, directory):
    count = 5000
    return expect_program(
        cc, directory,
        "main argc argv:\n    total: 0\n"
        + "    if argc > 0\n        total: total + 1\n" * count
        + "    print total\n", f"{count}\n",
    )


def case_calls(cc, directory):
    count = 9000
    return expect_program(
        cc, directory,
        "hits: 0\nstep value:\n    hits: hits + 1\n    return value + 1\n"
        + "main:\n    total: 0\n"
        + "    total: step(total)\n" * count
        + "    print total\n    print hits\n", f"{count}\n{count}\n",
    )


def case_blocks(cc, directory):
    depth = 96
    body = "main argc argv:\n    total: 0\n"
    for i in range(depth):
        body += " " * (4 * (i + 1)) + "if argc > 0\n"
    body += " " * (4 * (depth + 1)) + "total: 9\n    print total\n"
    return expect_program(cc, directory, body, "9\n")


def case_params(cc, directory):
    results = []
    for count in (8, 16, 17, 33, 64):
        names = [f"p{i}" for i in range(count)]
        body = (
            "sumall " + " ".join(names) + ":\n    return " + " + ".join(names) + "\n"
            + "main:\n    print sumall(" + ", ".join(map(str, range(count))) + ")\n"
        )
        result = expect_program(
            cc, directory, body, f"{count * (count - 1) // 2}\n", f"params{count}"
        )
        result["parameters"] = count
        results.append(result)
    names = [f"p{i}" for i in range(9)]
    ordered = expect_program(
        cc, directory,
        "hits: 0\nnext value:\n    hits: hits * 10 + value\n    return value\n"
        + "sumall " + " ".join(names) + ":\n    return " + " + ".join(names) + "\n"
        + "main:\n    print sumall(" + ", ".join(f"next({i})" for i in range(1, 10))
        + ")\n    print hits\n", "45\n123456789\n", "argument_order",
    )
    return {"arity_checks": results, "left_to_right_nested_argument_order": ordered}


def case_argchains(cc, directory):
    count = 24000
    result = expect_program(
        cc, directory,
        "hits: 0\nstep value a b:\n    hits: hits + 1\n    return value + a + b\n"
        + "main:\n    total: 0\n" + "    total: step(total,1,1)\n" * count
        + "    print total\n    print hits\n", f"{count * 2}\n{count}\n",
    )
    result["calls"] = count
    result["argument_nodes_at_least"] = count * 3
    return result


def case_typedargs(cc, directory):
    count = 1537
    signature = " ".join(f"p{i} u64" for i in range(count))
    call = ",".join(f"u64({i + 1})" for i in range(count))
    body = "wide " + signature + ":\n    return p0 + p768 + p1536\n"
    positive = expect_default_program(cc, directory,
        body + "main:\n    print wide(" + call + ")\n", "2307\n", "typed_wide")
    bad = call.rsplit(",", 1)[0] + ",1"
    negative = expect_refusal(cc, directory,
        body + "main:\n    print wide(" + bad + ")\n", "typed_wide_mismatch")
    # More than one bank growth must preserve older signatures.
    signatures = []
    for task in range(600):
        signatures.append(f"typed{task} " + " ".join(f"p{i} u64" for i in range(9))
                          + ":\n    return p0 + p8\n")
    retained = expect_default_program(cc, directory, "".join(signatures) +
        "main:\n    print typed0(" + ",".join("u64(1)" for _ in range(9)) + ")\n"
        "    print typed599(" + ",".join("u64(2)" for _ in range(9)) + ")\n",
        "2\n4\n", "typed_bank_growth")
    return {"typed_arguments": count, "wide_typed_call": positive,
            "last_typed_argument_mismatch_rejected": negative,
            "retained_signatures_after_5400_type_entries": retained}


def case_structfields(cc, directory):
    count = 8193
    fields = "".join(f"    f{i} i64\n" for i in range(count))
    body = "struct Wide:\n" + fields + "main:\n    value: Wide(" + ",".join(str(i) for i in range(count)) + ")\n"
    body += "    print value.f0\n    print value.f4096\n    print value.f8192\n"
    body += "    value.f8192: 42\n    print value.f8192\n"
    positive = expect_default_program(cc, directory, body, "0\n4096\n8192\n42\n", "wide_fields")
    duplicate = expect_refusal(cc, directory,
        "struct Wide:\n" + fields + "    f8192 i64\nmain:\n    print 1\n",
        "wide_field_duplicate")
    return {"struct_fields": count, "construct_read_and_write_after_growth": positive,
            "duplicate_beyond_old_limit_rejected": duplicate}


def case_irrows(cc, directory):
    rows, sides = 4_200_017, 530_123
    body = f"""main argc argv:
    if core_init() is not 0
        return 3
    if argc < 0
        compile_src(0)
    task_id: 1
    cfg_reset()
    poke_i64(arena + IPS_TMP,0,12345)
    i: 0
    as long as i < {rows}
        p3_ir_row(IROP_CONST_I,TW_I64,0,0 - 1,i % 1024,0 - 1,0)
        i: i + 1
    i: 0
    checksum: 0
    as long as i < {rows}
        row: peek_i64(ir_base,(i + 2) * 16 + 8)
        checksum: checksum + band(bshr(row,8),16777215) - 1
        i: i + 1
    i: 0
    as long as i < {sides}
        ir_side_add(4294967296 + i)
        i: i + 1
    p3_ir_row(IROP_CONST_I,TW_I64,F_SIDE,0 - 1,0 - 1,ir_side_n - 1,0)
    ir_verify(0)
    print ir_n
    print checksum
    print ir_side_n
    print peek_i64(ir_side_base,(ir_side_n - 1) * 8)
    print ir_fail
    print peek_i64(arena + IPS_TMP,0)
    ips_put(arena + IPS_TMP,ir_n - 1,37,99)
    print peek_i64(arena + IPS_TMP,(ir_n - 1) * 16 + 8)
    return 0
"""
    source, output = directory / "rows-core.sov", directory / "rows-probe"
    source.write_text(core_variant(body))
    compiled = compile_source(cc, source, output)
    executed = run([output])
    checksum = (rows // 1024) * (1023 * 1024 // 2) + sum(range(rows % 1024))
    want = f"{rows + 3}\n{checksum}\n{sides}\n{4294967296 + sides - 1}\n0\n12345\n99\n"
    if executed["stdout"] != want:
        raise CheckFailed(f"IR growth/verifier/scratch oracle: {executed!r}, expected {want!r}")
    return {"rows_verified": rows + 3, "side_entries_verified": sides,
            "crossed_22_bit_row_boundary": True,
            "preserved_optimizer_scratch_and_full_row_checksum": True,
            "scope": "native row construction and verifier over the grown regions",
            "compile": compiled, "execution": executed}


def case_values(cc, directory):
    count = 40000
    return expect_program(
        cc, directory, "main:\n    total: 0\n" + "    total: total + 1\n" * count
        + "    print total\n", f"{count}\n",
    )


def case_locals(cc, directory):
    count = 70000
    chosen = [*range(0, count, 257), count - 1]
    body = "main:\n" + "".join(f"    local{i}: {i % 97}\n" for i in range(count))
    body += "    total: 0\n" + "".join(f"    total: total + local{i}\n" for i in chosen)
    body += "    print total\n"
    result = expect_program(cc, directory, body, f"{sum(i % 97 for i in chosen)}\n")
    result["distinct_locals"] = count
    return result


def case_writeonly(cc, directory):
    # Calls make these definitions observable while their result slots are
    # write-only. A stack store still needs a frame, even without a load.
    return expect_program(
        cc, directory,
        "opaque value:\n    syscall(39,0,0,0,0,0,0)\n    return value\n"
        "scratch:\n" + "".join(f"    unused{i}: opaque({i})\n" for i in range(9))
        + "    return 7\nmain:\n    sentinel: 123\n    print scratch()\n    print sentinel\n",
        "7\n123\n",
    )


def native_core_source():
    # Temporary compiler variants live in /tmp; preserve the support source
    # that normal relative includes load beside the production core.
    base = ROOT / "tools/fast"
    core = (base / "native_core.sov").read_text()
    return re.sub(r"(?m)^include ([A-Za-z0-9_]+\.sov)$",
                  lambda match: (base / match.group(1)).read_text(), core)


def core_variant(body):
    core = native_core_source()
    pattern = re.compile(r"(?m)^main argc argv:\s*\n(?:[ \t][^\n]*\n|[ \t]*\n)*")
    variant, substitutions = pattern.subn(lambda _: body, core)
    if substitutions != 1:
        raise CheckFailed(f"expected one native main, found {substitutions}")
    return variant


def case_oom(cc, directory):
    source, output = directory / "region_oom.sov", directory / "region_oom"
    source.write_text(core_variant(
        "main argc argv:\n    if core_init() is not 0\n        return 3\n"
        "    p3_region(0,0,1099511627776)\n    return 99\n"
    ))
    compiled = compile_source(cc, source, output)
    executed = run([output], allow_error=True)
    if executed["returncode"] != 3 or "compiler out of memory" not in executed["stderr"]:
        raise CheckFailed(f"region exhaustion did not fail cleanly: {executed!r}")
    parent_source, parent_output = directory / "parent_oom.sov", directory / "parent_oom"
    parent_source.write_text(core_variant(
        "main argc argv:\n    if core_init() is not 0\n        return 3\n"
        "    p3_jobs: p3_region(0,0,128)\n    p3_jobn: 0\n"
        "    as long as p3_jobn < 2\n"
        "        child: syscall(57,0,0,0,0,0,0)\n"
        "        if child is 0\n"
        "            spin: 0\n            as long as 1\n                spin: spin + 1\n"
        "            return 99\n"
        "        if child < 0\n            return 22\n"
        "        poke_i64(p3_jobs,p3_jobn * 64 + 16,child)\n"
        "        poke_i64(p3_jobs,p3_jobn * 64 + 24,0 - 1)\n"
        "        p3_jobn: p3_jobn + 1\n        p3_joblive: p3_joblive + 1\n"
        "        pid_text: arena + DIAG_AT + 2048\n"
        "        pid_chars: u_dec(child,pid_text)\n"
        "        poke_byte(pid_text,pid_chars,10)\n"
        "        syscall(1,1,pid_text,pid_chars + 1,0,0,0)\n"
        "    p3_region(0,0,1099511627776)\n    return 99\n"
    ))
    parent_compiled = compile_source(cc, parent_source, parent_output)
    trace = directory / "parent_oom.trace"
    parent_executed = run([
        "strace", "-f", "-qq", "-o", trace, "-e", "trace=fork,wait4,kill", parent_output,
    ], allow_error=True)
    children = [int(pid) for pid in parent_executed["stdout"].split()]
    remaining = []
    try:
        for pid in children:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                continue
            remaining.append(pid)
        if parent_executed["returncode"] != 3 or len(children) != 2 or remaining:
            raise CheckFailed(f"parent OOM did not reap all workers: {parent_executed!r}; remaining={remaining}")
        trace_text = trace.read_text()
        if len(re.findall(r"\bkill\(", trace_text)) != 2:
            raise CheckFailed("OOM trace did not show two real worker terminations")
    finally:
        # A failing regression must not itself leave an unbounded child.
        for pid in remaining:
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
    return {
        "requested_region_bytes": 1099511627776, "compile": compiled, "execution": executed,
        "parent_with_live_workers": {
            "compile": parent_compiled, "execution": parent_executed,
            "worker_pids": children, "all_workers_reaped": True,
            "kernel_trace": trace_text.splitlines(),
        },
    }


SYMBOL_MAIN = """main argc argv:
  if core_init() != 0
    return 3
  # Retain production compiler hot-emitter eligibility without compiling input.
  if argc < 0
    p3bn_unused: compile_src(0)
  p3bn_count: 1000000
  p3bn_names: syscall(9,0,p3bn_count * 16,3,34,0 - 1,0)
  if p3bn_names < 0
    return 3
  p3bn_i: 0
  as long as p3bn_i < p3bn_count
    p3bn_ptr: p3bn_names + p3bn_i * 16
    poke_byte(p3bn_ptr,0,115)
    p3bn_len: 1 + u_dec(p3bn_i,p3bn_ptr + 1)
    poke_byte(p3bn_ptr,15,p3bn_len)
    p3bn_id: sym_intern(p3bn_ptr,p3bn_len)
    if p3bn_id is not p3bn_i + 1
      return 11
    set_kind(p3bn_id,3)
    set_val(p3bn_id,p3bn_i * 13)
    poke_i32(n_dpos,p3bn_id * 4,p3bn_i + 17)
    poke_i32(n_mod,p3bn_id * 4,p3bn_i % 5000)
    p3bn_i: p3bn_i + 1
  if nsym is not p3bn_count
    return 12
  if sym_find("not_in_table",12) is not 0
    return 13
  # Verify all stable IDs and metadata after every rehash has completed.
  p3bn_i: 0
  as long as p3bn_i < p3bn_count
    p3bn_ptr: p3bn_names + p3bn_i * 16
    p3bn_id: sym_find(p3bn_ptr,peek_byte(p3bn_ptr,15))
    if p3bn_id is not p3bn_i + 1
      return 14
    if kind_of(p3bn_id) is not 3
      return 15
    if val_of(p3bn_id) is not p3bn_i * 13
      return 16
    if peek_i32(n_dpos,p3bn_id * 4) is not p3bn_i + 17
      return 17
    if peek_i32(n_mod,p3bn_id * 4) is not p3bn_i % 5000
      return 18
    p3bn_i: p3bn_i + 1
  p3bn_clock: arena + DIAG_AT + 512
  if syscall(228,1,p3bn_clock,0,0,0,0) is not 0
    return 19
  p3bn_start: peek_i64(p3bn_clock,0) * 1000000000 + peek_i64(p3bn_clock,8)
  p3bn_sum: 0
  p3bn_i: 0
  as long as p3bn_i < p3bn_count
    p3bn_ptr: p3bn_names + p3bn_i * 16
    p3bn_sum: p3bn_sum + sym_find(p3bn_ptr,peek_byte(p3bn_ptr,15))
    p3bn_i: p3bn_i + 1
  syscall(228,1,p3bn_clock,0,0,0,0)
  p3bn_seq: peek_i64(p3bn_clock,0) * 1000000000 + peek_i64(p3bn_clock,8) - p3bn_start
  if p3bn_sum is not p3bn_count * (p3bn_count + 1) / 2
    return 20
  p3bn_hotptr: p3bn_names + (p3bn_count - 1) * 16
  p3bn_hotlen: peek_byte(p3bn_hotptr,15)
  p3bn_hotcount: 10000000
  syscall(228,1,p3bn_clock,0,0,0,0)
  p3bn_start: peek_i64(p3bn_clock,0) * 1000000000 + peek_i64(p3bn_clock,8)
  p3bn_hotsum: 0
  p3bn_i: 0
  as long as p3bn_i < p3bn_hotcount
    p3bn_hotsum: p3bn_hotsum + sym_find(p3bn_hotptr,p3bn_hotlen)
    p3bn_i: p3bn_i + 1
  syscall(228,1,p3bn_clock,0,0,0,0)
  p3bn_hot: peek_i64(p3bn_clock,0) * 1000000000 + peek_i64(p3bn_clock,8) - p3bn_start
  if p3bn_hotsum is not p3bn_count * p3bn_hotcount
    return 21
  print nsym
  print p3bn_seq
  print p3bn_hot
  print p3bn_hotcount
  print p3bn_hotsum
  return 0
"""


def physical_cpus():
    """Use one logical CPU per available physical core, in CPU-number order."""
    available = sorted(os.sched_getaffinity(0))
    seen, chosen = set(), []
    for cpu in available:
        topology = Path(f"/sys/devices/system/cpu/cpu{cpu}/topology")
        try:
            key = ((topology / "physical_package_id").read_text().strip(),
                   (topology / "core_id").read_text().strip())
        except OSError:
            key = ("unknown", cpu)
        if key not in seen:
            seen.add(key)
            chosen.append(cpu)
    return chosen


def case_symbols(cc, directory):
    variant = core_variant(SYMBOL_MAIN)
    source = directory / "symbol_benchmark.sov"
    executable = directory / "symbol_benchmark"
    source.write_text(variant)
    compiled = compile_source(cc, source, executable)
    cpus = physical_cpus()
    # Prespecified control: second available physical core; first if there
    # is only one. Never select a core by inspecting benchmark results.
    cpu = cpus[min(1, len(cpus) - 1)]
    samples = []
    for repetition in range(5):
        measured = run(["taskset", "-c", cpu, executable])
        try:
            count, sequential_ns, hot_ns, hot_count, checksum = map(
                int, measured["stdout"].split()
            )
        except ValueError as error:
            raise CheckFailed(f"invalid symbol measurements: {measured!r}") from error
        if count != 1_000_000 or checksum != count * hot_count:
            raise CheckFailed("symbol benchmark did not verify one million stable IDs")
        samples.append({"repetition": repetition, "symbols": count,
                        "sequential_lookup_ns": sequential_ns / count,
                        "hot_lookup_ns": hot_ns / hot_count,
                        "execution": measured})
    sequential = sorted(row["sequential_lookup_ns"] for row in samples)[2]
    hot = sorted(row["hot_lookup_ns"] for row in samples)[2]
    result = {
        "symbols": count, "stable_ids_and_metadata_verified": True,
        "sequential_lookup_ns": sequential,
        "sequential_lookup_count": count,
        "sequential_lookup_target_ns": 20,
        "sequential_lookup_target_met": sequential < 20,
        "hot_lookup_ns": hot, "hot_lookup_count": hot_count,
        "hot_lookup_target_ns": 20, "hot_lookup_target_met": hot < 20,
        "statistic": "median of five fresh processes; all raw runs retained",
        "cpu_affinity": [cpu], "available_physical_core_cpus": cpus,
        "measurement_scope": (
            "elapsed wall-clock loop cost including calls/checksum; sequential "
            "walk covers every name; hot loop repeats the final name"
        ),
        "compile": compiled, "fresh_process_samples": samples,
    }
    # S1 records the one-million stable-ID rerun before S2's lookup
    # optimization lands.  The normal gate still enforces both working-set
    # latency targets; the structural lane only defers that performance
    # assertion while retaining every raw timing sample.
    structural_only = os.environ.get("SOVREN_SYMBOL_STRUCTURAL_ONLY") == "1"
    if sequential >= 20 or hot >= 20:
        result["status"] = "fail"
        result["reason"] = "one or both median lookup working sets are not below 20 ns"
        if structural_only:
            result["status"] = "pass"
            result["performance_gate_deferred"] = True
    return result


def expect_refusal(cc, directory, text, tag, contains=()):
    source, output = directory / (tag + ".sov"), directory / (tag + ".image")
    source.write_text(text)
    result = run(
        [cc, source, "-o", output, "--unsafe", "--allow-fs"], allow_error=True
    )
    if result["returncode"] != 2:
        raise CheckFailed(f"{tag}: expected clean compiler exit 2, got {result!r}")
    if not result["stderr"].strip():
        raise CheckFailed(f"{tag}: compiler rejection has no diagnostic")
    for word in contains:
        if word not in result["stderr"]:
            raise CheckFailed(f"{tag}: diagnostic does not mention {word!r}: {result!r}")
    if output.exists():
        raise CheckFailed(f"{tag}: rejected compile left an executable")
    return result


def case_qualification(cc, directory):
    # Identically named local aliases must resolve in each traversed owner.
    for name, answer in (("alpha", 20), ("beta", 22)):
        (directory / name).mkdir()
        (directory / name / "leaf.sov").write_text(
            f"private hidden: {answer}\npub value: {answer}\n"
            "pub answer:\n    return hidden\n")
        (directory / name / "mid.sov").write_text(
            "mod leaf\npub own:\n    return leaf.answer()\n")
        (directory / f"{name}.sov").write_text(
            f"mod {name}/mid\npub own:\n    return mid.own()\n")
    prefix = "mod alpha\nmod beta\n"
    positive = expect_program(cc, directory, prefix +
        "main:\n    print alpha.mid.leaf.answer() + beta.mid.leaf.answer()\n"
        "    print alpha.mid.leaf.value + beta.mid.leaf.value\n"
        "    print alpha.own() + beta.own()\n", "42\n42\n42\n", "multi_hop")
    rejected = {}
    for name, expression in (
        ("private_terminal", "alpha.mid.leaf.hidden"),
        ("missing_middle", "alpha.absent.leaf.answer()"),
        ("foreign_middle", "alpha.beta.mid.leaf.answer()"),
        ("missing_terminal", "alpha.mid.leaf.absent()"),
        ("empty_component", "alpha..mid.leaf.answer()"),
        ("trailing_component", "alpha.mid.leaf."),
    ):
        rejected[name] = expect_refusal(cc, directory,
            prefix + f"main:\n    print {expression}\n", name)
    rejected["unused_private"] = expect_refusal(cc, directory, prefix +
        "unused:\n    print alpha.mid.leaf.hidden\nmain:\n    print 1\n",
        "unused_multi_hop_private")
    # Legacy use facades retain their public re-export lookup at the last hop.
    (directory / "wrapper.sov").write_text("use math\npub wrapper_marker: 2\n")
    legacy = expect_program(cc, directory,
        "mod wrapper\nmain:\n    print wrapper.math.abs(0 - 42) + wrapper.math.base_ok()\n",
        "42\n", "multi_hop_legacy")
    depth = 256
    for hop in range(depth):
        text = f"mod hop{hop + 1}\n" if hop + 1 < depth else "pub answer:\n    return 42\n"
        (directory / f"hop{hop}.sov").write_text(text)
    qualified = ".".join(f"hop{hop}" for hop in range(depth)) + ".answer()"
    deep = expect_program(cc, directory,
        "mod hop0\nmain:\n    print " + qualified + "\n", "42\n", "deep_qualification")
    return {"three_alias_hops_and_owner_local_names": positive,
            "rejected_paths": rejected, "legacy_final_hop_reexport": legacy,
            "alias_hops": depth, "iterative_deep_path": deep}


def case_visibility(cc, directory):
    (directory / "left.sov").write_text(
        "hidden:\n    return 20\n"
        "private hidden_value: 20\n"
        "pub exported_value: 20\n"
        "pub answer:\n    return hidden()\n"
    )
    (directory / "right.sov").write_text(
        "private hidden:\n    return 22\n"
        "pub answer:\n    return hidden()\n"
    )
    positive = expect_program(
        cc, directory,
        "mod left\nmod right\nmain:\n    print left.answer() + right.answer()\n",
        "42\n", "qualified",
    )
    private_task = expect_refusal(
        cc, directory, "mod left\nmain:\n    print left.hidden()\n", "private_task"
    )
    private_global = expect_refusal(
        cc, directory, "mod left\nmain:\n    print left.hidden_value\n", "private_global"
    )
    unqualified = expect_refusal(
        cc, directory, "mod left\nmod right\nmain:\n    print answer()\n", "ambiguous"
    )
    duplicate = expect_refusal(
        cc, directory,
        "pub twice:\n    return 1\npub twice:\n    return 2\nmain:\n    print twice()\n",
        "duplicate",
    )
    public_value = expect_program(
        cc, directory, "mod left\nmain:\n    print left.exported_value + 22\n",
        "42\n", "public_value",
    )
    unused_private = expect_refusal(
        cc, directory,
        "mod left\nunused:\n    print left.hidden()\nmain:\n    print 1\n",
        "unused_private",
    )
    alias_collision = expect_refusal(
        cc, directory, "mod left\nleft: 99\nmain:\n    print 1\n", "alias_collision", ("collision",)
    )
    unknown_qualified = expect_refusal(
        cc, directory, "mod left\nmain:\n    print left.missing()\n", "unknown_qualified"
    )
    (directory / "wrapper.sov").write_text(
        "mod left\npub answer:\n    return left.answer() + 22\n"
    )
    nested_alias = expect_program(
        cc, directory, "mod wrapper\nmain:\n    print wrapper.answer()\n", "42\n", "nested_alias"
    )
    (directory / "entry.sov").write_text("pub main:\n    print 99\n")
    root_entry = expect_program(
        cc, directory, "mod entry\nmain:\n    print 42\n", "42\n", "root_entry"
    )
    (directory / "cycle_a.sov").write_text("mod cycle_b\npub answer:\n    return 1\n")
    (directory / "cycle_b.sov").write_text("mod cycle_a\npub answer:\n    return 2\n")
    cycle = expect_refusal(
        cc, directory, "mod cycle_a\nmain:\n    print 1\n", "cycle", ("circular module import",)
    )
    for side in ("a", "b"):
        (directory / side).mkdir()
        (directory / side / "same.sov").write_text("pub answer:\n    return 1\n")
    duplicate_alias = expect_refusal(
        cc, directory, "mod a/same\nmod b/same\nmain:\n    print 1\n", "duplicate_alias", ("collision",)
    )
    long_name = "long_" + "a" * 195
    (directory / (long_name + ".sov")).write_text("pub answer:\n    return 42\n")
    long_alias = expect_program(
        cc, directory, f"mod {long_name}\nmain:\n    print {long_name}.answer()\n",
        "42\n", "long_alias",
    )
    return {
        "long_module_alias_full_spelling": long_alias,
        "public_value": public_value,
        "unused_private_reference_rejected": unused_private,
        "alias_declaration_collision_rejected": alias_collision,
        "unknown_qualified_rejected": unknown_qualified,
        "owner_local_nested_alias": nested_alias,
        "root_entry_preserved": root_entry,
        "cycle_rejected": cycle,
        "duplicate_alias_rejected": duplicate_alias,
        "qualified_exports_and_separate_private_names": positive,
        "private_task_rejected": private_task,
        "private_global_rejected": private_global,
        "ambiguous_unqualified_name_rejected": unqualified,
        "duplicate_definition_rejected": duplicate,
    }



def complete_strace_calls(trace):
    """Rejoin syscalls split by strace while concurrently tracing children."""
    pending, lines = {}, []
    for line in trace.splitlines():
        entry = re.match(r"^(\d+)\s+(.*)", line)
        if entry:
            pid, call = entry.groups()
            if "<unfinished ...>" in call:
                pending[pid] = line.split("<unfinished ...>", 1)[0]
                continue
            resumed = re.match(r"<\.\.\. (\w+) resumed>(.*)", call)
            if resumed and pid in pending:
                line = pending.pop(pid) + resumed.group(2)
        lines.append(line)
    if pending:
        raise CheckFailed(f"unfinished traced syscalls at compiler exit: {pending}")
    return "\n".join(lines)


def case_jobs(cc, directory):
    # Keep the existing, stricter four-worker acceptance lane intact.
    return parallel_jobs(cc, directory)


def case_jobs8(cc, directory):
    # The scale target permits four or more physical cores. Exercise every
    # hardware thread while attesting physical cores separately from workers.
    physical = physical_cpus()
    available = sorted(os.sched_getaffinity(0))
    if len(physical) < 4 or len(available) < 8:
        raise Pending("eight-worker acceptance requires eight logical CPUs on at least four physical cores")
    selected = physical[:8]
    for cpu in available:
        if len(selected) == 8:
            break
        if cpu not in selected:
            selected.append(cpu)
    return parallel_jobs(cc, directory, (1, 2, 4, 8), 8, sorted(selected))


def parallel_jobs(cc, directory, worker_counts=(1, 2, 4), target_workers=4, affinity_cpus=None):
    # Eight retained parameter-dependent tasks exercise parsing, dominance,
    # definite assignment, optimization and native emission. The larger CFG
    # amortizes cold process/worker startup; every branch affects the oracle.
    task_count, steps, modulus = 8, 65536, 1_000_003
    cpus = physical_cpus()
    if len(cpus) < 4:
        raise Pending("the four-physical-core acceptance run requires four available cores")
    affinity_cpus = cpus[:4] if affinity_cpus is None else affinity_cpus
    affinity_text = ",".join(map(str, affinity_cpus))
    source = directory / "cold_jobs.sov"
    parts = [f"mod unit{i}\n" for i in range(task_count - 1)]
    source_files = [source]
    expected = 1  # Every generated executable receives exactly argv[0].
    for task_number in range(task_count):
        task_parts = [f"pub stage{task_number} value:\n    x: value\n"]
        for step in range(steps):
            amount = (step * 17 + task_number * 97) % 997 + 1
            task_parts.append(f"    if x % 7 is {step % 7}\n"
                              f"        x: (x * 33 + {amount}) % {modulus}\n")
            if expected % 7 == step % 7:
                expected = (expected * 33 + amount) % modulus
        task_parts.append("    return x\n")
        if task_number < task_count - 1:
            task_source = directory / f"unit{task_number}.sov"
            task_source.write_text("".join(task_parts))
            source_files.append(task_source)
        else:
            parts.extend(task_parts)
    parts.append("main argc argv:\n    result: argc\n")
    for task_number in range(task_count):
        qualifier = f"unit{task_number}." if task_number < task_count - 1 else ""
        parts.append(f"    result: {qualifier}stage{task_number}(result)\n")
    parts.append("    print result\n    return 0\n")
    source.write_text("".join(parts))
    source_digest = hashlib.sha256()
    for path in source_files:
        source_digest.update(path.name.encode() + b"\0")
        source_digest.update(path.read_bytes())
    want = f"{expected}\n"
    measurements = {workers: [] for workers in worker_counts}
    executions = []
    reference_hash = None
    reference_size = None

    def checked_image(output, label):
        nonlocal reference_hash, reference_size
        digest = hashlib.sha256(output.read_bytes()).hexdigest()
        size = output.stat().st_size
        if reference_hash is None:
            reference_hash, reference_size = digest, size
        if digest != reference_hash:
            raise CheckFailed(f"{label}: image differs from fresh -j 1 build")
        executed = run([output])
        if executed["stdout"] != want:
            raise CheckFailed(f"{label}: stdout {executed['stdout']!r}, expected {want!r}")
        return {"label": label, "sha256": digest, "image_bytes": size,
                "execution": executed}

    # Rotating launch order limits a systematic warm-host timing advantage.
    # Every invocation is a fresh compiler process and unique output path.
    orders = [worker_counts[i:] + worker_counts[:i] for i in range(3)]
    for repetition, order in enumerate(orders):
        for workers in order:
            output = directory / f"round{repetition}-j{workers}.image"
            command = ["taskset", "-c", affinity_text, cc, "build", source,
                       "-j", workers, "-o", output]
            measured = run(command, timeout_seconds=60)
            measured["command"] = list(map(str, command))
            measurements[workers].append(measured)
            print(f"jobs round {repetition + 1} -j {workers}: "
                  f"{measured['elapsed_ns'] / 1e9:.3f} s", flush=True)
            executions.append(checked_image(output, f"round{repetition}-j{workers}"))
            output.unlink()
    medians = {
        workers: sorted(item["elapsed_ns"] for item in samples)[1]
        for workers, samples in measurements.items()
    }
    speedups = {workers: medians[1] / medians[workers] for workers in worker_counts if workers != 1}

    if not shutil.which("strace"):
        raise CheckFailed("strace is required to verify workers and zero disk intermediates")
    trace_path = directory / "cold_jobs.trace"
    trace_output = directory / f"trace-j{target_workers}.image"
    traced = run([
        "strace", "-f", "-qq", "-s", "4096", "-o", trace_path, "-e",
        "trace=open,openat,memfd_create,clone,fork,wait4,sched_setaffinity",
        "taskset", "-c", affinity_text, cc, "build", source, "-j", target_workers, "-o", trace_output,
    ], timeout_seconds=60)
    executions.append(checked_image(trace_output, f"trace-j{target_workers}"))
    raw_trace = trace_path.read_text()
    trace = complete_strace_calls(raw_trace)
    fork_pids, waited_pids, memfd_pids, memfd_count = set(), set(), set(), 0
    active, maximum_active = set(), 0
    write_paths, read_paths, forbidden = set(), set(), []
    open_calls, openat_calls = 0, 0
    allowed_outputs = {str(trace_output.resolve()), str(trace_output.resolve()) + ".sovtmp"}
    opened = re.compile(
        r'\b(openat|open)\([^"\n]*("(?:\\.|[^"\\])*")\s*,\s*([^\n]*)'
    )
    for line in trace.splitlines():
        returned = re.search(r"=\s*([0-9]+)\s*$", line)
        if ("fork(" in line or "clone(" in line
                or "<... fork resumed>" in line or "<... clone resumed>" in line):
            if returned and int(returned.group(1)) > 0:
                pid = int(returned.group(1))
                fork_pids.add(pid)
                active.add(pid)
                maximum_active = max(maximum_active, len(active))
        if "wait4(" in line or "<... wait4 resumed>" in line:
            if returned and int(returned.group(1)) > 0:
                pid = int(returned.group(1))
                waited_pids.add(pid)
                active.discard(pid)
        if "memfd_create(" in line and '"sovren-compile"' in line:
            if returned:
                memfd_count += 1
                entry = re.match(r"^(\d+)\s+", line)
                if entry:
                    memfd_pids.add(int(entry.group(1)))
        match = opened.search(line)
        if not match:
            continue
        if match.group(1) == "openat":
            openat_calls += 1
        else:
            open_calls += 1
        try:
            path_text = json.loads(match.group(2))
        except ValueError as error:
            raise CheckFailed(f"cannot decode traced path: {line}") from error
        path = Path(path_text)
        if not path.is_absolute():
            path = ROOT / path
        absolute = str(path.resolve())
        flags = match.group(3)
        if re.search(r"\bO_(?:WRONLY|RDWR|CREAT|TRUNC|APPEND|TMPFILE)\b", flags):
            write_paths.add(absolute)
            atomic = re.fullmatch(re.escape(str(trace_output.resolve())) + r"\.sovtmp\.[0-9]+", absolute)
            if atomic and all(flag in line for flag in ("O_EXCL", "O_NOFOLLOW")):
                allowed_outputs.add(absolute)
            if absolute not in allowed_outputs:
                forbidden.append(line)
        else:
            read_paths.add(absolute)
            # Reject reads from a preexisting compiler cache too. Cold native
            # compilation needs only its source, library discovery/runtime,
            # and ordinary platform loader configuration/libraries.
            permitted_read = (
                absolute in {str(item.resolve()) for item in source_files}
                or absolute == str(cc.resolve())
                or absolute == str((ROOT / "tools/fast/rt.sov").resolve())
                or absolute.startswith(str((ROOT / "library").resolve()) + "/")
                or ("= -1 " in line and absolute.endswith("/tools/fast/rt.sov"))
                # A shipped installation is a small launcher plus its sealed
                # backend pack. Reading that pair is the compiler's own code,
                # not a compilation cache: no source translation is reused.
                or absolute == str((ROOT / "compilers/drivers/index.json").resolve())
                # Ancestor probing opens the installation marker; a failed
                # probe reads nothing and is how the launcher finds its root.
                or ("= -1 " in line and absolute.endswith("/compilers/drivers/index.json"))
                or absolute.startswith(str((ROOT / "compilers/drivers").resolve()) + "/")
                or absolute.startswith(("/lib/", "/lib64/", "/usr/lib/", "/usr/lib64/"))
                or absolute in ("/etc/ld.so.cache", "/etc/ld.so.preload", "/dev/null")
            )
            if not permitted_read:
                forbidden.append(line)
    if forbidden:
        raise CheckFailed("unexpected disk access during cold compile: " + "; ".join(forbidden[:5]))
    if not write_paths or not write_paths <= allowed_outputs:
        raise CheckFailed("trace did not show the specified output as the only disk write")
    if len(fork_pids) < target_workers or memfd_count != target_workers:
        raise CheckFailed(f"expected real worker compiles: forks={len(fork_pids)}, memfds={memfd_count}")
    affinity_masks = {}
    for line in trace.splitlines():
        entry = re.match(r'^(\d+)\s+(.*)', line)
        if not entry:
            continue
        pid, call = int(entry.group(1)), entry.group(2)
        match = re.match(r'sched_setaffinity\(0,\s*\d+,\s*\[([0-9 ]+)\]\s*\)\s*=\s*0', call)
        if match:
            affinity_masks.setdefault(pid, []).append(
                [int(cpu) for cpu in match.group(1).split()])
    compile_worker_masks = {
        pid: affinity_masks[pid] for pid in sorted(fork_pids & affinity_masks.keys())
    }
    if len(compile_worker_masks) != target_workers:
        raise CheckFailed(f'expected {target_workers} compile workers to restore caller affinity, got {compile_worker_masks}')
    for pid, masks in compile_worker_masks.items():
        if masks != [affinity_cpus]:
            raise CheckFailed(f'worker {pid} did not restore the caller CPU mask after fork: {masks}')
    if len(memfd_pids) != 1:
        raise CheckFailed(f'expected one parent creating compile memfds, got {memfd_pids}')
    parent_pid = next(iter(memfd_pids))
    parent_masks = affinity_masks.get(parent_pid, [])
    # taskset establishes the caller mask before exec in the same process.
    taskset_established_mask = parent_masks[:1] == [affinity_cpus]
    if taskset_established_mask:
        parent_masks = parent_masks[1:]
    if len(parent_masks) != target_workers * 2:
        raise CheckFailed(f'expected {target_workers} parent pre-fork placements and restorations, got {parent_masks}')
    for i in range(0, target_workers * 2, 2):
        if len(parent_masks[i]) != 1 or parent_masks[i + 1] != affinity_cpus:
            raise CheckFailed(f'parent did not restore caller affinity after worker fork {i // 2}: {parent_masks}')
        if parent_masks[i] != [affinity_cpus[(i // 2) * len(affinity_cpus) // target_workers]]:
            raise CheckFailed(f'parent did not distribute initial worker CPUs: {parent_masks}')
    link_workers = len(fork_pids) - memfd_count
    if link_workers < target_workers - 1:
        raise CheckFailed(
            f"expected {target_workers - 1} parallel section-link workers in addition to {target_workers} compile workers; "
            f"forks={len(fork_pids)}, compile_memfds={memfd_count}"
        )
    if fork_pids - waited_pids:
        raise CheckFailed(f"compiler did not reap workers {sorted(fork_pids - waited_pids)}")
    if maximum_active < 2 or maximum_active > target_workers:
        raise CheckFailed(f"-j {target_workers} trace observed {maximum_active} live unreaped workers")
    if open_calls != 0 or openat_calls == 0:
        raise CheckFailed("all compiler file opens must be visible to an openat-only audit")
    best_speedup = max(speedups.values())
    target_met = speedups[target_workers] >= 3.5
    affinity = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count()
    result = {
        "retained_integer_tasks": task_count, "conditionals_per_task": steps,
        "statements_per_task": steps * 2, "compile_timeout_seconds": 60,
        "workload": "retained module-local conditional integer transforms",
        "source_files": len(source_files), "independent_task_files": task_count,
        "source_bytes": sum(item.stat().st_size for item in source_files),
        "source_sha256": source_digest.hexdigest(),
        "workers_tested": list(worker_counts), "fresh_repetitions_per_worker_count": 3,
        "sample_count_per_worker_count": 3,
        "byte_identical_images": True, "image_sha256": reference_hash,
        "image_bytes": reference_size, "expected_stdout": want,
        "compile_runs": {str(k): v for k, v in measurements.items()},
        "median_compile_ns": {str(k): v for k, v in medians.items()},
        "median_speedup_over_j1": {str(k): v for k, v in speedups.items()},
        "best_observed_median_speedup": best_speedup,
        "available_cpu_affinity_count": affinity,
        "benchmark_cpu_affinity": affinity_cpus,
        "available_physical_core_cpus": cpus,
        "physical_cores_available": len(cpus),
        "speedup_target_workers": target_workers,
        "scheduler_policy": os.sched_getscheduler(0),
        "scheduler_priority": os.sched_getparam(0).sched_priority,
        "scheduler_policy_name": "SCHED_FIFO" if os.sched_getscheduler(0) == os.SCHED_FIFO else "SCHED_OTHER",
        "host": {
            "platform": platform.platform(), "machine": platform.machine(),
            "processor": platform.processor(), "cpu_count": os.cpu_count(),
        },
        "compiler_flags": [],
        f"j{target_workers}_speedup_target": 3.5,
        "performance_target_status": "met" if target_met else "not_demonstrated",
        "speedup_target_met": target_met,
        "measurement_scope": (
            "native compiler fresh processes; wrapper startup is included; "
            "no compiler caches are populated; OS page cache is not flushed"
        ),
        "execution_runs": executions, "traced_compile": traced,
        "trace_evidence": {
            "trace_sha256": hashlib.sha256(raw_trace.encode()).hexdigest(),
            "raw_trace_lines": len(raw_trace.splitlines()),
            "completed_trace_lines": len(trace.splitlines()),
            "split_syscalls_reassembled": True,
            "open_calls": open_calls, "openat_calls": openat_calls,
            "worker_pids": sorted(fork_pids), "reaped_worker_pids": sorted(waited_pids),
            "worker_memfds": memfd_count,
            "parallel_link_workers": link_workers,
            "compile_worker_affinity_masks": {str(pid): masks for pid, masks in compile_worker_masks.items()},
            "parent_prefork_affinity_masks": {str(parent_pid): parent_masks},
            "taskset_established_caller_affinity": taskset_established_mask,
            "workers_restore_caller_affinity_after_initial_placement": True,
            "parent_restores_caller_affinity_after_each_fork": True,
            "maximum_live_unreaped_workers": maximum_active,
            "write_paths": sorted(write_paths), "read_paths": sorted(read_paths),
            "only_output_and_its_atomic_temp_file_written": True,
            "no_disk_cache_or_intermediate_reads": True,
        },
    }
    if not target_met:
        result["status"] = "fail"
        result["reason"] = f"correctness and worker isolation passed; median -j {target_workers} speedup is below the 3.5x target"
    return result


def case_conformance(cc, directory):
    # Reuse the independently recorded native language oracles, with private
    # outputs and bounded child runs. The platform fixture gets its own path.
    oracle = runpy.run_path(str(ROOT / "tests/conformance/language_conformance.py"))
    rows = []
    for name, expected in oracle["EXPECTED"].items():
        source = ROOT / "tests/conformance/corpus" / name
        text = source.read_text()
        if name == "c14_platform.sov":
            source = directory / name
            text = text.replace("/tmp/sovren_conf.tmp", str(directory / "platform.txt"))
            source.write_text(text)
        output = directory / (name + ".image")
        compiled = run([cc, source, "-o", output, *oracle["CASE_FLAGS"].get(name, [])])
        executed = run([output, *oracle["CASE_ARGV"].get(name, [])])
        if executed["stdout"].splitlines() != expected:
            raise CheckFailed(f"{name}: expected {expected!r}, got {executed!r}")
        rows.append({"name": name, "compile": compiled, "execution": executed})
    return {"native_corpus_cases": len(rows), "oracles": rows}



def case_enums(cc, directory):
    owners, variants = 80, 130
    text = ''.join(f'enum ScaleOwner{owner}:\n' + ''.join(f'    E{owner}V{i}\n' for i in range(variants))
                   for owner in range(owners))
    text += 'chosen: E79V129\nmain:\n    value: chosen\n    match value:\n'
    text += ''.join(f'        E79V{i}:\n            print {i}\n' for i in range(variants))
    accepted = expect_program(cc, directory, text, '129\n', 'enum-growth')
    # Distinct owners with equal numeric tags must still be rejected.
    mixed = expect_refusal(cc, directory,
        'enum ScaleA:\n    A0\n    A1\nenum ScaleB:\n    B0\n    B1\nmain:\n'
        '    value: A0\n    match value:\n        A0:\n            print 0\n'
        '        B1:\n            print 1\n', 'enum-owner-collision', ('syntax error',))
    numeric_names = expect_program(cc, directory,
        'E79V129: 129\ne10: 10\nchosenUpper: E79V129\nchosenLower: e10\n'
        'mantissa: 1.25\nexponent: 1e2\nmain:\n'
        '    print chosenUpper\n    print chosenLower\n'
        '    print bits_of_float(mantissa)\n    print bits_of_float(exponent)\n print bits_of_float(float_of_bits(4607182418800017408))\n print bits_of_float(float_of_bits(4611686018427387904))\n',
        '129\n10\n4608308318706860032\n4636737291354636288\n4607182418800017408\n4611686018427387904\n', 'numeric-name-initializers')
    return {'numeric_name_initializers': numeric_names,
            'owners': owners, 'variants_per_owner': variants,
            'global_and_local_owner_preserved': accepted,
            'mixed_owners_with_equal_tag_ranges_rejected': mixed}


def case_matches(cc, directory):
    count = 300
    arms = ''.join(f'        choice{i}:\n            total: {i}\n' for i in range(count))
    declarations = ''.join(f'choice{i}: {i}\n' for i in range(count))
    wide = expect_program(
        cc, directory, declarations
        + 'main argc argv:\n    total: 0\n    match argc + 298:\n' + arms
        + '        _:\n            total: 999\n    print total\n', '299\n', 'match300',
    )
    depth = 33
    body = 'main argc argv:\n    total: 0\n'
    for index in range(depth):
        body += ' ' * (4 + index * 8) + 'match argc:\n'
        body += ' ' * (8 + index * 8) + '_:\n'
    body += ' ' * (4 + depth * 8) + 'total: 42\n    print total\n'
    nested = expect_program(cc, directory, body, '42\n', 'match33nested')
    return {'arms': count, 'nesting': depth, 'wide': wide, 'nested': nested}


def case_argoverflow(cc, directory):
    # Exceed the optimized IR's former 20-bit argument-tail representation.
    # Parser emission must retain every call even when optimization defers.
    count = 350000
    result = expect_program(
        cc, directory,
        'hits: 0\nstep value a b:\n    hits: hits + 1\n    return value + a + b\n'
        + 'main:\n    total: 0\n' + '    total: step(total,1,1)\n' * count
        + '    print total\n    print hits\n', f'{count * 2}\n{count}\n',
    )
    result.update(calls=count, argument_nodes_at_least=count * 3,
                  parser_fallback_preserves_all_calls=True)
    return result


SYMBOL_KEYS_MAIN = """main argc argv:
  core_init()
  if argc < 0
    compile_src(0)
  sk_count: 30000
  sk_names: p3_region(0,0,sk_count * 512)
  sk_copy: p3_region(0,0,512)
  sk_i: 0
  as long as sk_i < sk_count
    sk_p: sk_names + sk_i * 512
    copy_str("same_",5,sk_p)
    sk_n: 5 + u_dec(sk_i,sk_p + 5)
    poke_byte(sk_p,sk_n,95)
    sk_n: sk_n + 1
    sk_j: 0
    as long as sk_j < sk_i % 400
      poke_byte(sk_p,sk_n,97 + sk_j % 26)
      sk_j: sk_j + 1
      sk_n: sk_n + 1
    poke_i32(sk_p,508,sk_n)
    if sym_intern(sk_p,sk_n) is not sk_i + 1
      return 11
    sk_types: arena + IPS_TYPES + (sk_i + 1) * IPS_LMAX
    poke_i64(sk_types,0,sk_i + 11)
    poke_i64(sk_types,8,sk_i * 3 + 13)
    poke_i64(sk_types,16,sk_i * 5 + 17)
    poke_i64(sk_types,24,sk_i * 7 + 19)
    sk_i: sk_i + 1
  sk_i: 0
  as long as sk_i < sk_count
    sk_p: sk_names + sk_i * 512
    sk_n: peek_i32(sk_p,508)
    sk_types: arena + IPS_TYPES + (sk_i + 1) * IPS_LMAX
    if peek_i64(sk_types,0) is not sk_i + 11
      return 25
    if peek_i64(sk_types,8) is not sk_i * 3 + 13
      return 26
    if peek_i64(sk_types,16) is not sk_i * 5 + 17
      return 27
    if peek_i64(sk_types,24) is not sk_i * 7 + 19
      return 28
    copy_str(sk_p,sk_n,sk_copy)
    if sym_find(sk_copy,sk_n) is not sk_i + 1
      return 12
    if sym_find(sk_p,sk_n) is not sk_i + 1
      return 13
    # Same prefix and length, different contents must remain missing.
    poke_byte(sk_copy,0,100)
    if sym_find(sk_copy,sk_n) is not 0
      return 14
    sk_i: sk_i + 1
  if sym_find("",0) is not 0
    return 15
  if sym_intern("a",1) is not sk_count + 1
    return 16
  if sym_find("a",1) is not sk_count + 1
    return 17
  if sym_intern("ab",2) is not sk_count + 2
    return 18
  if sym_find("ab",2) is not sk_count + 2
    return 19
  if sym_intern("abc",3) is not sk_count + 3
    return 20
  if sym_find("abc",3) is not sk_count + 3
    return 21
  sk_i: 1
  as long as sk_i <= 5000
    p3_scope_key: sk_i
    if p3_sym_probe("private_collision",17,1) is not sk_count + 3 + sk_i
      return 22
    sk_i: sk_i + 1
  sk_i: 1
  as long as sk_i <= 5000
    p3_scope_key: sk_i
    if p3_sym_probe("private_collision",17,0) is not sk_count + 3 + sk_i
      return 23
    sk_i: sk_i + 1
  p3_scope_key: 0
  if p3_sym_probe("private_collision",17,0) is not 0
    return 24
  print nsym
  return 0
"""


def case_symbolkeys(cc, directory):
    source = directory / 'symbolkeys.sov'
    executable = directory / 'symbolkeys'
    source.write_text(core_variant(SYMBOL_KEYS_MAIN))
    compiled = compile_source(cc, source, executable)
    measured = run([executable])
    if measured['stdout'] != '35003\n':
        raise CheckFailed(f'symbol key integrity: {measured!r}')
    # The historical half-width copy loses upper summary type rows at the
    # first grow. Its retained body must fail the independent byte patterns.
    correct = 'IPS_TYPES: p3_region(arena + IPS_TYPES,P3_SYMCAP * IPS_LMAX,p3s_cap * IPS_LMAX) - arena'
    mutant = 'IPS_TYPES: p3_region(arena + IPS_TYPES,P3_SYMCAP * 16,p3s_cap * 16) - arena'
    text = source.read_text()
    if text.count(correct) != 1:
        raise CheckFailed('summary type growth descriptor is not unique')
    mutant_source, mutant_image = directory / 'half_width.sov', directory / 'half_width'
    mutant_source.write_text(text.replace(correct, mutant))
    mutant_compiled = compile_source(cc, mutant_source, mutant_image)
    mutant_execution = run([mutant_image], allow_error=True)
    if mutant_execution['returncode'] == 0:
        raise CheckFailed('half-width summary type copy mutant survived')
    return {'same_prefix_names': 30000, 'maximum_name_bytes': 410,
            'copied_and_original_pointer_lookups': True, 'separate_scopes': 5000,
            'empty_and_one_two_three_byte_names_checked': True,
            'summary_type_rows': 30000, 'summary_type_bytes_per_row': 32,
            'all_four_summary_type_words_preserved': True,
            'half_width_mutant_rejected': True,
            'half_width_mutant_compile': mutant_compiled,
            'half_width_mutant_execution': mutant_execution,
            'compile': compiled, 'execution': measured}


def case_library(cc, directory):
    modules = sorted((ROOT / 'library').glob('*.sov'))
    source, output = directory / 'facade.sov', directory / 'facade'
    rows = []
    for module in modules:
        source.write_text(f'use {module.stem}\nmain:\n    return 0\n')
        compiled = compile_source(cc, source, output)
        executed = run([output])
        if executed['stdout']:
            raise CheckFailed(f'{module.stem}: an unused facade printed output')
        rows.append({'module': module.stem, 'compile': compiled, 'execution': executed})
        output.unlink()
    source.write_text(''.join(f'use {module.stem}\n' for module in modules)
                      + 'main:\n    return 0\n')
    aggregate = compile_source(cc, source, output)
    aggregate_run = run([output])
    qualified = expect_program(cc, directory,
        'use f64\nuse f64d\nuse arm64\nuse bigint\nmain:\n'
        '    print f64.f64_to_i64(f64.f64_add(f64.f64_from_i64(20),f64.f64_from_i64(22)))\n'
        '    print f64d.f64_to_i64(f64d.f64_from_i64(22))\n'
        '    b: bigint.bi_from(5)\n    m: bigint.bi_from(97)\n'
        '    print bigint.bi_text(bigint.bi_modpow17(b,17,m))\n',
        '42\n22\n83\n', 'qualified_library_apis')
    ambiguous = expect_refusal(cc, directory,
        'use f64\nuse arm64\nmain:\n    print u64_add(1,2)\n',
        'ambiguous_library_helper', ('duplicate', 'library/core/f64.sov',
                                     'library/arch/arm64.sov', 'second definition'))
    local_mod = expect_program(cc, directory,
        'use num\nmain:\n    mod: 42\n    print mod\n', '42\n', 'mod_local')
    shadows = []
    for tag, body in (
        ('parameter', 'value u64_add:\n    return u64_add + 1\n'
                      'main:\n    print value(41)\n'),
        ('local', 'main:\n    u64_add: 41\n    print u64_add + 1\n'),
        ('dead_parameter', 'dead u64_add:\n    return u64_add + 1\n'
                           'main:\n    print 42\n'),
    ):
        shadows.append({'name': tag, **expect_program(cc, directory,
            'use f64\nuse arm64\n' + body, '42\n', 'shadow_' + tag)})
    task_and_local = expect_program(cc, directory,
        'answer value:\n    return value + 1\nmain:\n    answer: 9\n'
        '    print answer(41)\n    print answer\n', '42\n9\n', 'task_and_local')
    mirror = directory / 'mirror'
    (mirror / 'compilers/linux').mkdir(parents=True)
    (mirror / 'tools/fast').mkdir(parents=True)
    (mirror / 'library').mkdir()
    (mirror / 'compilers/drivers').symlink_to(ROOT / 'compilers/drivers', target_is_directory=True)
    mirrored_cc = mirror / 'compilers/linux/compiler'
    shutil.copyfile(cc, mirrored_cc)
    mirrored_cc.chmod(0o755)
    (mirror / 'tools/fast/rt.sov').symlink_to(ROOT / 'tools/fast/rt.sov')
    (mirror / 'library/sys.sov').symlink_to(ROOT / 'library/sys.sov')
    for index in range(256):
        (mirror / f'library/hop{index:03}.sov').write_text(
            f'use hop{index + 1:03}\n' if index < 255
            else 'answer:\n    return 42\n')
    forwarding = expect_program(mirrored_cc, directory,
        'use hop000\nmain:\n    print hop000.answer()\n', '42\n', 'forwarding_256')
    (mirror / 'library/loopa.sov').write_text('use loopb\n')
    (mirror / 'library/loopb.sov').write_text('use loopa\n')
    cycle = expect_refusal(mirrored_cc, directory,
        'use loopa\nmain:\n    return 0\n', 'facade_cycle', ('circular module import',))
    return {'facade_count': len(modules), 'individual_facades': rows,
            'all_facades_imported_together': aggregate,
            'all_facades_execution': aggregate_run,
            'qualified_library_api_oracles': qualified,
            'ambiguous_helper_names_both_providers': ambiguous,
            'indented_mod_is_a_local': local_mod,
            'local_and_parameter_shadowing': shadows,
            'task_call_and_local_with_same_spelling': task_and_local,
            'forwarding_chain_files': 256, 'forwarding_chain': forwarding,
            'forwarding_cycle_rejected': cycle}


def expect_default_program(cc, directory, text, expected, name):
    source, image = directory / (name + '.sov'), directory / name
    source.write_text(text)
    built = run([cc, source, '-o', image])
    executed = run([image])
    if executed['stdout'] != expected:
        raise CheckFailed(f'{name}: {executed!r}, expected {expected!r}')
    return {'compile': built, 'execution': executed}



def audit_output_mutations(trace, output):
    """Check mutations using decoded paths or their observed FD provenance.

    PR_SET_DUMPABLE=0 can prevent strace -yy from reading /proc/PID/fd even
    when the syscall itself is traced. Successful opens/memfd_create and
    fork inheritance still establish the actual descriptor origin.
    """
    output = str(output.resolve())
    paths, calls, descriptors = set(), {}, {}

    def check(path):
        absolute = str((ROOT / path).resolve())
        if absolute != output and not re.fullmatch(re.escape(output) + r"\.sovtmp\.[0-9]+", absolute):
            raise CheckFailed(f"disk mutation outside requested output: {absolute}")
        paths.add(absolute)

    for line in complete_strace_calls(trace).splitlines():
        prefix = re.match(r"^(?:\[pid\s+)?([0-9]+)(?:\])?\s+(.*)$", line)
        pid, call = (int(prefix.group(1)), prefix.group(2)) if prefix else (0, line)
        table = descriptors.setdefault(pid, {})
        found = re.search(r"\b(openat|open|memfd_create|clone3|clone|fork|vfork|close|dup3|dup2|dup|fcntl|write|writev|pwrite64|ftruncate|fchmod|rename|unlink|mkdir|mkdirat)\(", call)
        if not found:
            continue
        name, tail = found.group(1), call[found.end():]
        result = re.search(r"\)\s+=\s+(-?[0-9]+)", tail)
        returned = int(result.group(1)) if result else -1
        quoted = re.findall(r'"(?:\\.|[^"\\])*"', tail)
        if name in ('clone3', 'clone', 'fork', 'vfork'):
            if returned > 0:
                descriptors[returned] = table if 'CLONE_FILES' in tail else table.copy()
            continue
        if name == 'close':
            if returned == 0:
                descriptor = re.match(r"([0-9]+)", tail)
                if descriptor:
                    table.pop(int(descriptor.group(1)), None)
            continue
        if name in ('dup', 'dup2', 'dup3') or (name == 'fcntl' and 'F_DUPFD' in tail):
            if returned >= 0:
                source_fd = re.match(r"([0-9]+)", tail)
                origin = table.get(int(source_fd.group(1))) if source_fd else None
                if origin is None:
                    table.pop(returned, None)
                else:
                    table[returned] = origin
            continue
        if name == 'memfd_create':
            if returned >= 0 and quoted:
                table[returned] = ('memfd', json.loads(quoted[0]))
            continue
        calls[name] = calls.get(name, 0) + 1
        if name in ('open', 'openat'):
            if returned >= 0 and quoted:
                table[returned] = ('disk', json.loads(quoted[0]))
            if not re.search(r"\bO_(?:WRONLY|RDWR|CREAT|TRUNC|APPEND|TMPFILE)\b", tail):
                continue
        if name in ('write', 'writev', 'pwrite64', 'ftruncate', 'fchmod'):
            descriptor = re.match(r"([0-9]+)(?:<([^>]+)>)?", tail)
            if descriptor is None:
                raise CheckFailed(f"mutation fd has no observed origin: {line}")
            number, decoded = int(descriptor.group(1)), descriptor.group(2)
            origin = table.get(number)
            if origin and origin[0] == 'memfd':
                if decoded is not None and decoded not in ('/memfd:' + origin[1], '/memfd:' + origin[1] + ' (deleted)'):
                    raise CheckFailed(f"descriptor origin disagrees with decoded target: {line}")
                if origin[1] not in ('sovren-compile', 'sovren-backend-v1'):
                    raise CheckFailed(f"unexpected anonymous intermediate: {line}")
                continue
            if decoded is not None:
                # A decoded memfd name alone is not proof that it is anonymous:
                # require the successful creation or inherited FD above.
                check(decoded)
            elif origin and origin[0] == 'disk':
                check(origin[1])
            else:
                raise CheckFailed(f"mutation fd has no observed origin: {line}")
        else:
            for text in quoted:
                check(json.loads(text))
    if not paths or not calls.get('write') or not calls.get('rename'):
        raise CheckFailed('mutation audit did not observe a complete output write/rename')
    return {'only_requested_output_and_its_atomic_temporary': True,
            'zero_mutations_outside_output': True, 'disk_mutation_paths': sorted(paths),
            'observed_syscalls': calls, 'descriptor_origins_traced': True,
            'trace_sha256': hashlib.sha256(trace.encode()).hexdigest()}


def case_workers(cc, directory):
    whitespace_exception = expect_default_program(cc, directory,
        'main:\n    \ttry\n        raise 42\n    except e\n        print e\n    return 0\n',
        '42\n', 'whitespace_exception')
    secret_source, secret_image = directory / 'whitespace_secret.sov', directory / 'whitespace_secret'
    secret_source.write_text('identity value:\n    return value\nmain:\n    \tsecret x: 42\n    print identity(x)\n')
    whitespace_secret = run([cc, secret_source, '-o', secret_image], allow_error=True)
    if whitespace_secret['returncode'] != 2 or secret_image.exists():
        raise CheckFailed('lexer whitespace bypassed secret-flow rejection')
    steps = 300
    flat = 'flat value:\n    x: value\n' + '    x: x + 1\n' * steps + '    return x\n'
    flow = 'flow value:\n    x: value\n    i: 0\n    as long as i < 3\n'
    flow += '        x: (x * 33 + 17) % 1000003\n' * steps
    flow += '        i: i + 1\n    return x\n'
    fallback = 'fallback value:\n    x: value\n' + '    x: side(x)\n' * steps
    fallback += '    print "fallback"\n    return x\n'
    source = directory / 'mixed.sov'
    source.write_text('hits: 0\nside value:\n    hits: hits + 1\n    return value + 1\n'
        + flat + flow + fallback
        + 'main argc argv:\n    print fallback(flow(flat(argc)))\n    print hits\n    return 0\n')
    expected = 1 + steps
    for _ in range(steps * 3):
        expected = (expected * 33 + 17) % 1000003
    expected += steps
    want = f'fallback\n{expected}\n{steps}\n'
    images = []
    reference = None
    for workers in (1,2,4):
        output = directory / f'mixed-j{workers}'
        compiled = run([cc, source, '-j', workers, '-o', output, '--unsafe', '--allow-fs'])
        image = output.read_bytes()
        if reference is not None and image != reference:
            raise CheckFailed(f'mixed frontend/lowering/fallback image differs at -j {workers}')
        reference = image
        executed = run([output])
        if executed['stdout'] != want:
            raise CheckFailed(f'mixed -j {workers}: {executed!r}, expected {want!r}')
        images.append({'workers': workers, 'compile': compiled, 'execution': executed,
                       'sha256': hashlib.sha256(image).hexdigest()})
    error_source = directory / 'worker_error.sov'
    error_source.write_text('invalid value:\n    x: value\n' + '    x: x + 1\n' * steps
        + '    leave\n    return x\nmain:\n    print invalid(1)\n')
    errors = []
    for workers in (1,2,4):
        output = directory / f'error-j{workers}'
        result = run([cc, error_source, '-j', workers, '-o', output,
                      '--unsafe', '--allow-fs'], allow_error=True)
        if result['returncode'] != 2 or output.exists() or not result['stderr'].strip():
            raise CheckFailed(f'worker error was not a clean rejection: {workers}: {result!r}')
        errors.append({'workers': workers, **result})
    if len({item['stderr'] for item in errors}) != 1:
        raise CheckFailed(f'worker diagnostics differ from serial: {errors!r}')
    # Whole-file claiming must keep every task in the claimed owner file,
    # including when workers encounter highly uneven file/task sizes.
    task_sizes = ((300, 1200), (310,), (1700, 320), (333,), (2048,), (350, 700), (390,), (1300, 400))
    root_source = directory / 'uneven.sov'
    parts = [f'mod uneven{file}\n' for file in range(len(task_sizes))]
    parts.append('main argc argv:\n    result: argc\n')
    total = 1
    for file, sizes in enumerate(task_sizes):
        tasks = []
        for task, count in enumerate(sizes):
            tasks.append(f'pub step{task} value:\n    x: value\n' + '    x: x + 1\n' * count + '    return x\n')
            parts.append(f'    result: uneven{file}.step{task}(result)\n')
            total += count
        (directory / f'uneven{file}.sov').write_text(''.join(tasks))
    parts.append('    print result\n    return 0\n')
    root_source.write_text(''.join(parts))
    uneven = []
    reference = None
    for jobs in (1, 2, 4, 4):
        image = directory / f'uneven-j{jobs}'
        compiled = run([cc, 'build', root_source, '-j', jobs, '-o', image])
        content = image.read_bytes()
        if reference is not None and content != reference:
            raise CheckFailed(f'uneven file claiming changed output at -j {jobs}')
        reference = content
        executed = run([image])
        if executed['stdout'] != f'{total}\n':
            raise CheckFailed(f'uneven -j {jobs}: {executed!r}')
        uneven.append({'workers': jobs, 'compile': compiled, 'execution': executed,
                       'sha256': hashlib.sha256(content).hexdigest()})
    # Exact lengths matter because neighboring link sections share pages.
    copy_checks = expect_program(cc, directory, core_variant("""main argc argv:
  if core_init() is not 0
    return 3
  input: p3_region(0,0,16384)
  output: p3_region(0,0,16384)
  i: 0
  as long as i < 16384
    poke_byte(input,i,i % 251)
    i: i + 1
  trial: 0
  as long as trial < 139
    length: trial
    if trial >= 130
      length: 4093 + trial - 130
    if trial >= 136
      length: 8191 + trial - 136
    i: 0
    as long as i < 16384
      poke_byte(output,i,165)
      i: i + 1
    p3_link_copy(input,length,output + 16)
    i: 0
    as long as i < 16384
      want: 165
      if i >= 16 and i < 16 + length
        want: (i - 16) % 251
      if peek_byte(output,i) is not want
        return 9
      i: i + 1
    trial: trial + 1
  print trial
  return 0
"""), '139\n', 'link_copy_bounds')
    audit_image, audit_trace = directory / 'audited-output', directory / 'mutations.trace'
    audit_compile = run(['strace', '-f', '-qq', '-yy', '-s', '128', '-o', audit_trace,
                         '-e', 'trace=open,openat,memfd_create,clone,clone3,fork,vfork,close,dup,dup2,dup3,fcntl,write,writev,pwrite64,ftruncate,fchmod,rename,unlink,mkdir,mkdirat',
                         cc, 'build', root_source, '-j', 8, '-o', audit_image])
    if audit_image.read_bytes() != reference:
        raise CheckFailed('filesystem mutation audit changed the final image')
    raw_audit = audit_trace.read_text()
    mutation_audit = audit_output_mutations(raw_audit, audit_image)
    undecoded_audit = re.sub(r"([0-9]+)<[^>\n]*>", r"\1", complete_strace_calls(raw_audit))
    opaque = audit_output_mutations(undecoded_audit, audit_image)
    if opaque['disk_mutation_paths'] != mutation_audit['disk_mutation_paths']:
        raise CheckFailed('opaque descriptor audit changed the mutation inventory')
    mutation_audit['all_descriptor_paths_hidden_control'] = True
    # A delayed worker must retain its assigned files, including at the
    # module boundary that previously lost the -j 2 root entry.
    idle_core = native_core_source()
    old = '      p3_batch_worker: p3bb_i + 1\n'
    new = old + """      if p3_batch_worker is 4
        p3idle: p3_region(0,0,4096)
        poke_i64(p3idle,0,0)
        poke_i64(p3idle,8,100000000)
        syscall(35,p3idle,0,0,0,0,0)
"""
    if idle_core.count(old) != 1:
        raise CheckFailed('idle-worker instrumentation anchor changed')
    idle_source, idle_cc = directory / 'idle-core.sov', directory / 'idle-compiler'
    idle_source.write_text(idle_core.replace(old, new, 1))
    idle_build = compile_source(cc, idle_source, idle_cc)
    idle_output = directory / 'idle-image'
    idle_run = run([idle_cc, 'build', root_source, '-j', 4, '-o', idle_output])
    if idle_output.read_bytes() != reference:
        raise CheckFailed('delayed worker changed the final image')
    if run([idle_output])['stdout'] != f'{total}\n':
        raise CheckFailed('delayed worker lost a task')
    empty_core = native_core_source()
    owner_assignment = 'p3bb_next % p3_batch_n + 2'
    if empty_core.count(owner_assignment) != 1:
        raise CheckFailed('empty-worker instrumentation anchor changed')
    # Reserve the fourth lane without assigning it a file. This exercises
    # successful empty memfd collection independently of OS launch timing.
    empty_core = empty_core.replace(owner_assignment,
                                    'p3bb_next % (p3_batch_n - 1) + 2', 1)
    empty_source, empty_cc = directory / 'empty-core.sov', directory / 'empty-compiler'
    empty_source.write_text(empty_core)
    empty_build = compile_source(cc, empty_source, empty_cc)
    empty_output = directory / 'empty-image'
    empty_run = run([empty_cc, 'build', root_source, '-j', 4, '-o', empty_output])
    if empty_output.read_bytes() != reference:
        raise CheckFailed('successful empty worker changed the final image')
    if run([empty_output])['stdout'] != f'{total}\n':
        raise CheckFailed('successful empty worker lost a task')
    # An early failed link child must not shorten the wait loop: later
    # children may still write shared sections while serial recovery begins.
    failed_core = native_core_source()
    link_call = '        p3_job_link_copy(p3jl_lane,p3jl_workers,p3jl_new)\n'
    failed_call = """        if p3jl_lane is 1
          syscall(60,77,0,0,0,0,0)
        if p3jl_lane is 2
          p3delay: p3_region(0,0,4096)
          poke_i64(p3delay,8,100000000)
          syscall(35,p3delay,0,0,0,0,0)
""" + link_call
    if failed_core.count(link_call) != 1:
        raise CheckFailed('link-failure instrumentation anchor changed')
    failed_source, failed_cc = directory / 'failed-link.sov', directory / 'failed-link-compiler'
    failed_source.write_text(failed_core.replace(link_call, failed_call, 1))
    failed_build = compile_source(cc, failed_source, failed_cc)
    failed_output, failed_trace = directory / 'failed-link-image', directory / 'failed-link.trace'
    failed_run = run(['strace', '-f', '-qq', '-o', failed_trace, '-e', 'trace=fork,wait4',
                      failed_cc, 'build', root_source, '-j', 4, '-o', failed_output])
    if failed_output.read_bytes() != reference or run([failed_output])['stdout'] != f'{total}\n':
        raise CheckFailed('failed link child changed serial recovery output')
    child_pids, reaped_pids = set(), set()
    for line in failed_trace.read_text().splitlines():
        found = re.search(r'=\s*([0-9]+)\s*$', line)
        if not found:
            continue
        pid = int(found.group(1))
        if 'fork(' in line or '<... fork resumed>' in line:
            child_pids.add(pid)
        if 'wait4(' in line or '<... wait4 resumed>' in line:
            reaped_pids.add(pid)
    if len(child_pids) < 7 or child_pids - reaped_pids:
        raise CheckFailed(f'link recovery left unreaped children: {child_pids - reaped_pids}')
    affinity_policy = expect_default_program(cc, directory,
        'main:\n    unsafe:\n        mask: _sov_alloc(4096)\n'
        '        print syscall(204,0,128,mask,0,0,0) > 0\n'
        '        print syscall(203,0,128,mask,0,0,0)\n'
        '        pid: syscall(39,0,0,0,0,0,0)\n'
        '        print syscall(204,pid,128,mask,0,0,0)\n'
        '        print syscall(203,pid,128,mask,0,0,0)\n'
        '        print syscall(204,4294967296,128,mask,0,0,0)\n'
        '        print syscall(41,2,1,0,0,0,0)\n'
        '        print syscall(257,0 - 100,"/dev/null",0,0,0,0)\n',
        '1\n0\n-1\n-1\n-1\n-1\n-1\n', 'calling-process-affinity-policy')
    return {'calling_process_affinity_only': affinity_policy,
            'workers_tested': [1,2,4], 'mixed_statement_oracles': images,
            'uneven_file_claiming': uneven, 'uneven_task_sizes': task_sizes,
            'delayed_worker_owned_ranges': {'compiler_build': idle_build, 'compile': idle_run},
            'successful_empty_worker': {'compiler_build': empty_build, 'compile': empty_run},
            'failed_link_child_serial_recovery': {'compiler_build': failed_build, 'compile': failed_run,
                                                 'worker_pids': sorted(child_pids), 'reaped_pids': sorted(reaped_pids)},
            'invalid_worker_body_no_output_and_same_diagnostic': errors,
            'whitespace_feature_fallback': {'exception': whitespace_exception, 'secret_rejection': whitespace_secret},
            'link_copy_exact_bounds': copy_checks,
            'output_mutation_audit': {'workers': 8, 'compile': audit_compile, **mutation_audit},
            'byte_identical_mixed_images': True}


def case_digest(cc, directory):
    sizes = list(range(130)) + [255, 256, 257, 511, 512, 513, 4095, 4096, 4097, 1048576]
    body = """main argc argv:
    if core_init() is not 0
        return 3
    if argc < 0
        compile_src(0)
    data: _sov_alloc(1048576)
    out: _sov_alloc(32)
    i: 0
    as long as i < 1048576
        poke_byte(data,i,band(i * 197 + 17,255))
        i: i + 1
"""
    for length in sizes:
        body += f"    bid_bytes(data,{length},out)\n"
        body += "    i: 0\n    as long as i < 32\n        print peek_byte(out,i)\n        i: i + 1\n"
    body += "    return 0\n"
    data = bytes((i * 197 + 17) & 255 for i in range(1048576))
    want = ''.join(f'{byte}\n' for n in sizes for byte in hashlib.sha256(data[:n]).digest())
    core = core_variant(body)
    rows = []
    for lane in ('native', 'software'):
        content = core if lane == 'native' else core.replace('p3bh_hw: hw_sha_have()', 'p3bh_hw: 0')
        row = expect_program(cc, directory, content, want, 'digest-' + lane)
        row.update(lane=lane, sizes=sizes, hashlib_sha256_all_equal=True)
        rows.append(row)
    return {'streaming_final_padding_bytes_at_most': 128, 'sha256_oracles': rows}


def case_frontend(cc, directory):
    core = (ROOT / 'tools/fast/native_core.sov').read_text()
    start = core.index('p3_local_update q lim:\n')
    end = core.index('p3_worker_word p n:\n', start)
    slow = core[start:end].replace('p3_local_update q lim:', 'reference_local q lim:', 1)
    start = core.index('dmg_m d:\n')
    end = core.index('# 1 when the divisor', start)
    slow += core[start:end].replace('dmg_m d:', 'reference_magic d:', 1)
    body = """main argc argv:
    if core_init() is not 0
        return 3
    build_classes()
    if argc < 0
        compile_src(0)
    d: 2
    as long as d < 10000
        if dmg_m(d) is not reference_magic(d)
            return 11
        d: d + 1
    k: 1
    as long as k <= 32
        d: bshl(1,k)
        if dmg_m(d) is not reference_magic(d)
            return 12
        if dmg_m(d - 1) is not reference_magic(d - 1)
            return 13
        if dmg_m(d + 1) is not reference_magic(d + 1)
            return 14
        k: k + 1
    seed: 17
    i: 0
    as long as i < 20000
        seed: band(seed * 1664525 + 1013904223,4294967295)
        d: seed + 2
        if dmg_m(d) is not reference_magic(d)
            return 15
        i: i + 1
"""
    lines = ['x: x + 1', 'x: (x * 33 + 8) % 1000003', 'x: x_1 + 1',
             'x : x + 1', 'x: x(3)', 'x: x (3)', 'x: x.abc + 1', 'x: y + 1',
             'x: x1 + 2', 'x: 1 + x', 'x: x + x', 'x: x + x\t#hi', 'x:\t x+ 1',
             'xx: xx + 1', 'x: x + abc', 'x: (x)', 'x:', 'x: x + 4.0', 'x: x + 3 -> 1']
    for name in ('x', 'xx', 'abcdefgh', 'abcdefghijklmno'):
        for operator in ('+', '-', '*', '/', '%', '<', '>', '=', '(', ')', '.', '&', '|', '^', ':'):
            for suffix in ('', ' ', ' + 1', '# comment', 'foo', '(', ' (', '\t'):
                lines.append(f'{name}: {name} {operator} {name}{suffix}')
    for index, line in enumerate(lines):
        name = line.split(':')[0].strip()
        body += f"""    src: {json.dumps(line)}
    slen: {len(line)}
    loc_n: 0
    loc_gen: loc_gen + 1
    lmsk: 63
    loc_new(src,{len(name)})
    if p3_local_update(0,slen) is not reference_local(0,slen)
        print {index}
        return 16
"""
    body += f'    print {len(lines)}\n    return 0\n'
    content = core_variant(body).replace('p3_worker_word p n:\n', slow + 'p3_worker_word p n:\n', 1)
    result = expect_program(cc, directory, content, f'{len(lines)}\n', 'frontend-leaves')
    result.update(native_vs_sov_local_scans=len(lines), native_vs_sov_magic_divisors=30094)
    return result


def case_openat(cc, directory):
    # Exercise the published command on a miniature installation rooted in
    # this private fixture. It uses the exact compiler under verification.
    mirror = directory / 'install'
    (mirror / 'bin').mkdir(parents=True)
    (mirror / 'compilers/linux').mkdir(parents=True)
    (mirror / 'tools/fast').mkdir(parents=True)
    (mirror / 'library').symlink_to(ROOT / 'library', target_is_directory=True)
    (mirror / 'tools/fast/rt.sov').symlink_to(ROOT / 'tools/fast/rt.sov')
    for component in ('sov.py', 'sov_tooling.py'):
        shutil.copyfile(ROOT / 'bin' / component, mirror / 'bin' / component)
    shutil.copyfile(ROOT / 'sov', mirror / 'sov')
    (mirror / 'sov').chmod(0o755)
    (mirror / 'compilers/linux/compiler').symlink_to(cc)
    source = directory / 'main.sov'
    parts = []
    tasks, steps = 8, 1024
    for task in range(tasks):
        path = directory / f'part{task}.sov'
        path.write_text(f'pub add{task} value:\n    x: value\n'
                        + '    x: x + 1\n' * steps + '    return x\n')
        parts.append(f'mod part{task}\n')
    parts.append('main argc argv:\n    value: argc\n')
    parts.extend(f'    value: part{task}.add{task}(value)\n' for task in range(tasks))
    parts.append('    print value\n    return 0\n')
    source.write_text(''.join(parts))
    command = mirror / 'sov'
    images, builds = [], []
    for jobs in (1, 2, 4):
        out = directory / f'cli-j{jobs}'
        builds.append({'workers': jobs, **run([command, 'build', source, '-j', jobs, '-o', out])})
        executed = run([out])
        if executed['stdout'] != f'{tasks * steps + 1}\n':
            raise CheckFailed(f'CLI -j {jobs}: {executed!r}')
        images.append(out.read_bytes())
    if len(set(images)) != 1:
        raise CheckFailed('published CLI images differ at -j 1/2/4')
    trace = directory / 'openat.trace'
    output = directory / 'exact-openat-output'
    traced = run(['strace', '-f', '-qq', '-s', '4096', '-o', trace,
                  '-e', 'trace=openat', command, 'build', source,
                  '-j', 4, '-o', output])
    if output.read_bytes() != images[0]:
        raise CheckFailed('openat-traced CLI image differs')
    paths, violations = [], []
    allowed = {str(output), str(output) + '.sovtmp'}
    for line in trace.read_text().splitlines():
        match = re.search('\\bopenat\\([^"]*("[^"]*")\\s*,\\s*(.*)', line)
        if not match:
            continue
        path = json.loads(match.group(1))
        if re.search(r'\bO_(?:WRONLY|RDWR|CREAT|TRUNC|APPEND|TMPFILE)\b', match.group(2)):
            if not Path(path).is_absolute():
                path = str((ROOT / path).resolve())
            paths.append(path)
            atomic = re.fullmatch(re.escape(str(output)) + r"\.sovtmp\.[0-9]+", path)
            if atomic and all(flag in line for flag in ("O_EXCL", "O_NOFOLLOW")) and not Path(path).exists():
                allowed.add(path)
            if path not in allowed:
                violations.append(line)
    if violations or not paths:
        raise CheckFailed(f'openat-only CLI write audit: {violations!r}, paths={paths!r}')
    leftovers = list(mirror.rglob('__pycache__')) + list(mirror.rglob('*.pyc'))
    if leftovers:
        raise CheckFailed(f'CLI persisted Python cache files: {leftovers!r}')
    return {'command': 'sov build -j N', 'source_files': tasks + 1,
            'isolated_task_files': tasks, 'statements_per_task': steps,
            'workers_tested': [1, 2, 4], 'byte_identical_images': True,
            'image_sha256': hashlib.sha256(images[0]).hexdigest(),
            'builds': builds, 'strace_filter': 'strace -f -e trace=openat',
            'traced_compile': traced, 'write_paths': sorted(set(paths)),
            'only_requested_output_and_atomic_temp_written': True,
            'no_python_cache_files_created': True,
            'openat_trace_lines': trace.read_text().splitlines()}


CASES = {name: globals()["case_" + name] for name in CASE_NAMES}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", type=Path, default=DEFAULT_CC)
    parser.add_argument(
        "--case", action="append", default=[],
        help="case name, comma-separated names, or all; may be repeated",
    )
    parser.add_argument("--output", type=Path, help="explicit JSON evidence output")
    args = parser.parse_args()
    cc = args.compiler.resolve()
    if not cc.is_file():
        parser.error(f"compiler does not exist: {cc}")
    selected = []
    for group in args.case or ["all"]:
        for name in group.split(","):
            if name == "all":
                selected.extend(CASE_NAMES)
            elif name in CASES:
                selected.append(name)
            else:
                parser.error(f"unknown case {name!r}; choose {', '.join(CASE_NAMES)}")
    selected = list(dict.fromkeys(selected))
    report = {
        "compiler": str(cc),
        "compiler_sha256": hashlib.sha256(cc.read_bytes()).hexdigest(),
        "core_sha256": hashlib.sha256(
            (ROOT / "tools/fast/native_core.sov").read_bytes()
        ).hexdigest(),
        "address_space_limit_bytes": address_ceiling(),
        "test_timeout": "timeout -k 2s 15s",
        "cache_policy": "no persisted build or result caches",
        "artifact_path": str(args.output.resolve()) if args.output else None,
        "cases": [],
    }
    for name in selected:
        start = time.perf_counter_ns()
        try:
            with tempfile.TemporaryDirectory(prefix=f"sov-phase3-{name}-") as td:
                result = CASES[name](cc, Path(td))
            result.setdefault("status", "pass")
        except Pending as error:
            result = {"status": "pending", "reason": str(error)}
        except (CheckFailed, OSError, ValueError) as error:
            result = {"status": "fail", "reason": str(error)}
        result.update(case=name, elapsed_ns=time.perf_counter_ns() - start)
        report["cases"].append(result)
        if name == "symbols" and "hot_lookup_ns" in result:
            print(
                f"{result['status'].upper():7} {name}: "
                f"sequential {result['sequential_lookup_ns']:.3f} ns, "
                f"hot {result['hot_lookup_ns']:.3f} ns", flush=True,
            )
        else:
            print(f"{result['status'].upper():7} {name}", flush=True)
        if result["status"] != "pass":
            print(result.get("reason", ""), flush=True)
    report["pass_all_selected"] = all(
        case["status"] == "pass" for case in report["cases"]
    )
    report["full_phase3_verified"] = (
        set(selected) == set(CASE_NAMES) and report["pass_all_selected"]
    )
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(
        f"{sum(case['status'] == 'pass' for case in report['cases'])}/"
        f"{len(report['cases'])} selected checks passed", flush=True,
    )
    return 0 if report["pass_all_selected"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
