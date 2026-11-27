#!/usr/bin/env python3
"""Fast verification sweep (Sub-batch 0).

Runs the targeted gates that must stay green on every change, each as a fresh
process, and prints one line per check with its wall time.  No disk cache is
consulted or written: every check recompiles from source.

The 6-minute master_gate.py --quick is deliberately NOT part of this sweep; the
contract is a targeted check per change (see 04_MASTER_PLAN.md §1 rules).

Usage:
  tools/fast/fast_verify.py            # all checks
  tools/fast/fast_verify.py --list
  tools/fast/fast_verify.py --only selfhost,conformance
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PY = sys.executable or 'python3'
SH = 'sh'
# (id, description, command, timeout_seconds)
CHECKS = [
    ('selfhost', 'two-generation self-host fixed point (both ISAs) + launcher',
     [SH, 'bootstrap.sh'], 300),
    ('conformance', 'native semantic corpus (58 cases)',
     [PY, 'tests/conformance/native.py'], 120),
    ('language', '16-case full-language corpus (host-executable lanes)',
     [PY, 'tests/conformance/language_conformance.py'], 180),
    ('sugar', 'removed-syntax rejection with positioned diagnostics',
     [SH, 'tests/gates/sugar_reject.sh'], 60),
    ('containers', 'ELF64 / PE64 / Mach-O / Wasm32 container structure',
     [PY, 'tools/fast/verify_containers.py'], 60),
    ('goose', 'Goose-16 differential vs independent C twins',
     [PY, 'tools/fast/goose.py', '--verify-only'], 120),
    ('value_regions', 'growing value tables and interval-colored spill slots',
     [PY, 'tools/fast/value_regions.py'], 30),
    ('local_names', 'dense per-task name tables, rehashing and both-ISA generations',
     [PY, 'tools/fast/local_names.py'], 15),
    ('limits', 'locals/function/input/data ceilings + path independence',
     [PY, 'tools/fast/limits.py'], 120),
    ('text_find', 'bounded native and scalar text find versus bytes.find at guard pages',
     [PY, 'tools/fast/find_kernel.py'], 15),
    ('findkernelgen', 'text find assembly matches embedded bytes',
     [PY, 'tools/fast/gen_find_kernel.py'], 15),
    ('compiler_scanners', 'source and native scanners versus exact bytes at guard pages',
     [PY, 'tools/fast/compiler_scanners.py'], 15),
    ('compiler_source_lines', 'fused bounded line/sugar scan, full index/diagnostics and helper mutations',
     [PY, 'tools/fast/compiler_source_lines.py'], 15),
    ('compiler_graph', 'complete source/native graph state and line/quote dependency fallback',
     [PY, 'tools/fast/compiler_graph.py'], 15),
    ('compiler_body_spans', 'exact body-span verdicts, collisions, EOF, reset and source fallback',
     [PY, 'tools/fast/compiler_body_spans.py'], 15),
    ('compiler_metadata', 'interned name/body pool, exact descriptors and audited relocation references',
     [PY, 'tools/fast/compiler_metadata.py'], 15),
    ('compiler_pack', 'bounded native-template decompression, malformed inputs and source mutation',
     [PY, 'tools/fast/compiler_pack.py'], 15),
    ('compiler_source_marks', 'guarded runtime-reference marks, all bytes and source/native agreement',
     [PY, 'tools/fast/compiler_source_marks.py'], 15),
    ('compiler_quotes', 'bounded scalar/AVX2 quoted spans, escapes and exact EOF at guard pages',
     [PY, 'tools/fast/compiler_quotes.py'], 15),
    ('compiler_literal_bytes', 'guarded raw native instruction literals, source bytes and decoder mutations',
     [PY, 'tools/fast/compiler_literal_bytes.py'], 15),
    ('compiler_emitters', 'instruction-template byte oracle and bounded decoder with guard pages',
     [PY, 'tools/fast/compiler_emitters.py'], 15),
    ('compiler_symbols', 'exact source/native symbol interning, collisions, capacity and guard pages',
     [PY, 'tools/fast/compiler_symbols.py'], 15),
    ('compiler_rows', 'packed native/source rows, overflow, growth fallback and seven-argument ABI',
     [PY, 'tools/fast/compiler_rows.py'], 15),
    ('compiler_fixups', 'native/source relaxed offsets versus deletion sums at guarded boundaries',
     [PY, 'tools/fast/compiler_fixups.py'], 15),
    ('compiler_locals', 'exact native/source local lookup, generations, capacity, probe bound and guards',
     [PY, 'tools/fast/compiler_locals.py'], 15),
    ('compiler_buildid', 'full-source build IDs against hashlib with guarded tails and actual ELF notes',
     [PY, 'tools/fast/compiler_buildid.py'], 15),
    ('compiler_intervals', 'dense native/source interval arrays, packed uses, moving descriptors and guards',
     [PY, 'tools/fast/compiler_intervals.py'], 15),
    ('compiler_passes', 'exact native/source constant, CSE, copy, dead-row, store and feature state',
     [PY, 'tools/fast/compiler_passes.py'], 15),
    ('compiler_numbers', 'bounded decimal value/extent readers against independent wrapping oracle',
     [PY, 'tools/fast/compiler_numbers.py'], 15),
    ('compiler_native', 'full source/native forwarding and allocation state with ordered callbacks',
     [PY, 'tools/fast/compiler_native.py'], 15),
    ('compiler_inline_guards', 'inlined helpers retain exact body guards and edited-source fallback',
     [PY, 'tools/fast/compiler_inline_guards.py'], 15),
    ('compileralgorithmsgen', 'sequenced retained integer algorithm lowering matches implementation C',
     [PY, 'tools/fast/gen_compiler_algorithms.py'], 15),
    ('compilernativegen', 'audited ELF native pass templates and compact relocation metadata',
     [PY, 'tools/fast/gen_compiler_native.py'], 15),
    ('arena_worklist', 'allocation closure versus independent BFS, deep chains and full edge capacity',
     [PY, 'tools/fast/arena_worklist.py'], 15),
    ('compiler_reachability', 'quoted identifiers, comments, growing edges and live unresolved runtime calls',
     [PY, 'tools/fast/compiler_reachability.py'], 15),
    ('compiler_keywords_inline', 'inlined C packed IDs, independent identities and exact-span guard pages',
     [PY, 'tools/fast/compiler_keywords_inline.py'], 15),
    ('compilerkeywordgen', 'canonical packed statement/intrinsic keyword assembly',
     [PY, 'tools/fast/gen_compiler_keywords.py'], 15),
    ('compilerscannergen', 'bounded compiler scanner assembly matches embedded bytes',
     [PY, 'tools/fast/gen_compiler_scanners.py'], 15),
    ('f64', 'IEEE-754 binary64 differential KAT (1805 op results)',
     [PY, 'tools/fast/f64.py'], 180),
    ('cfi_entries', 'resolved task and ELF entry landing pads on both ISAs',
     [PY, 'tools/fast/cfi_entries.py'], 15),
    ('canary_seedgen', 'AT_RANDOM seed assembly matches both embedded emitters',
     [PY, 'tools/fast/gen_canary_seed.py'], 15),
    ('canary_entropy', 'exact live AT_RANDOM keys and missing/null seed traps on both ISAs',
     [PY, 'tools/fast/canary_entropy.py'], 15),
    ('canary_arm_1', 'ARM64 actual checker cookie-bit shard 1/4',
     [PY, 'tools/fast/canary_entropy.py', '--fault-shard', '1/4'], 15),
    ('canary_arm_2', 'ARM64 actual checker cookie-bit shard 2/4',
     [PY, 'tools/fast/canary_entropy.py', '--fault-shard', '2/4'], 15),
    ('canary_arm_3', 'ARM64 actual checker cookie-bit shard 3/4',
     [PY, 'tools/fast/canary_entropy.py', '--fault-shard', '3/4'], 15),
    ('canary_arm_4', 'ARM64 actual checker cookie-bit shard 4/4',
     [PY, 'tools/fast/canary_entropy.py', '--fault-shard', '4/4'], 15),
    ('canary', 'inline return checks, every cookie bit, frame offsets and both emitters',
     [PY, 'tools/fast/inline_canary.py'], 15),
    ('booljoins', 'short-circuit truth tables, branch joins, effects and checked traps',
     [PY, 'tools/fast/boolean_joins.py'], 15),
    ('matrixi64', 'checked matrix pointer induction, aliases, traps, guards and IR mutants',
     [PY, 'tools/fast/matrix_kernel.py'], 15),
    ('gemm', 'blocked checked i64 and explicit FMA matrices versus ordered oracles',
     [PY, 'tools/fast/gemm.py'], 15),
    ('floatvals', 'XMM/global snapshots, pressure, clobbers and IEEE operand order',
     [PY, 'tools/fast/float_values.py'], 15),
    ('float_literals', 'exact FP right-literal SSE operands, relocations and mutants',
     [PY, 'tools/fast/float_literals.py'], 120),
    ('float_negation', 'native FP unary sign bits, authoritative IR and missing-row mutant',
     [PY, 'tools/fast/native_float_negation.py'], 120),
    ('unary_inline', 'pure unary summary cloning, effects, traps and IR metadata',
     [PY, 'tools/fast/unary_inline.py'], 120),
    ('floatinline', 'pure floating summaries, exact clone metadata, IEEE results and effects',
     [PY, 'tools/fast/float_inline.py'], 15),
    ('f64trans', 'exp/sin/cos vs dual-precision MPFR, retained series and mutants',
     [PY, 'tools/fast/f64_transcendentals.py'], 15),
    ('trigdispatch', 'exact trig wrappers, observable quadrant state, SSA and no-inline lanes',
     [PY, 'tools/fast/trig_dispatch.py'], 15),
    ('f64class', 'all-exponent IEEE classifiers, raw stdin, no-inline lane and mutants',
     [PY, 'tools/fast/f64_classify.py'], 15),
    ('fma', 'explicit fused binary64, exact fallback and independent rational oracle',
     [PY, 'tools/fast/fma.py'], 15),
    ('loopvectors', 'counted-loop/SLP semantics, tails, aliases and CPU fallback',
     [PY, 'tools/fast/loop_vectors.py'], 15),
    ('stencil', 'nine-pixel stencil, tails, overlap and CPU fallback',
     [PY, 'tools/fast/stencil.py', '--widths', '9'], 15),
    ('stencil_10', 'ten-pixel checked stencil strips, tails, overlap and CPU fallback',
     [PY, 'tools/fast/stencil.py', '--widths', '10'], 15),
    ('stencil_17', 'seventeen-pixel checked stencil strips, tails, overlap and CPU fallback',
     [PY, 'tools/fast/stencil.py', '--widths', '17'], 15),
    ('stencil_wide', 'wide stencil strips and checked tail stores under the same deadline',
     [PY, 'tools/fast/stencil.py', '--widths', '257'], 15),
    ('loop_unroll', 'counted x2/x4 loops, ordered memory, checked traps and SSA',
     [PY, 'tools/fast/loop_unroll.py'], 15),
    ('body_inline', 'pure-body CFG clones, unknown branches, loops, effects and SSA',
     [PY, 'tools/fast/body_inline.py'], 15),
    ('specialize', 'pure-call constants/inlining and native dense match tables',
     [PY, 'tools/fast/specialize_match.py'], 15),
    ('printbuffer', 'automatic loop buffering, literal prints and direct-output order',
     [PY, 'tools/fast/print_buffer.py'], 15),
    ('kernelgen', 'assembled ChaCha20 and CPU-state bytes match embedded emitters',
     [PY, 'tools/fast/gen_kernels_c3.py', '--check'], 15),
    ('mathkernelgen', 'relocation-free FMA math bytes match their assembly source',
     [PY, 'tools/fast/gen_math_kernels.py'], 15),
    ('chacha', 'ChaCha20 AVX2/portable tails, unaligned/in-place buffers and CPU state',
     [PY, 'tools/fast/chacha.py'], 15),
    ('aes_portable', 'AES-128/192/256 portable and hardware known answers on x86',
     [PY, 'tools/fast/aes_portable.py'], 15),
    ('aes_arm64', 'AES-128/192/256 portable and hardware known answers under QEMU',
     [PY, 'tools/fast/aes_portable.py', '--arm64'], 15),
    ('sha256_state', 'actual SHA schedule stack wipe, vector state and one-block/pair bounds',
     [PY, 'tools/fast/sha256_state.py'], 15),
    ('sha256', 'SHA-256 scalar/BMI2/SSSE3/AVX2/SHA-NI digests, capabilities and guards',
     [PY, 'tools/fast/sha256.py'], 15),
    ('benchwait', 'blocking benchmark deadlines, binary pipes, child reaping and cwd',
     [PY, 'tools/fast/benchmark_wait.py'], 15),
    ('canonical', 'pinned 256-cubed matmul and 1000-step math versus gcc and references',
     [PY, 'tools/fast/canonical_roofline.py', '--verify-only'], 15),
    ('kernels', 'CRC-32 table, memset/memcpy throughput and correctness',
     [PY, 'tools/fast/kernels.py'], 300),
    ('memory_kernels', 'AVX2 set/copy emitters, page guards, boundaries and tails',
     [PY, 'tools/fast/memory_kernels.py'], 120),
    ('install_local', 'isolated package install, both names and integrity refusal',
     [PY, 'tools/fast/install_check.py'], 15),
    ('cli_frontdoor', 'unified CLI, literal argv, external working directory and formatter',
     [PY, 'tools/fast/cli_frontdoor.py'], 15),
    ('run_memfd', 'sealed in-memory execution and explicit -o persistence',
     [PY, 'tools/fast/run_memfd.py'], 15),
    ('flags', 'single compiler mode, atomic output, exit codes',
     [PY, 'tools/fast/flags.py'], 120),
    ('diag', 'a failed compile names the identifier and the first definition line',
     [PY, 'tools/fast/diag.py'], 60),
    ('keyword_ids', 'packed keyword IDs and exact boundaries at guard pages',
     [PY, 'tools/fast/keyword_ids.py'], 15),
    ('source_map', 'private source mapping, aligned EOF, pipes and raw diagnostics',
     [PY, 'tools/fast/source_map.py'], 15),
    ('source_map_arm64', 'ARM64 root/import mappings, streams and capacity diagnostics',
     [PY, 'tools/fast/source_map.py', '--arm64'], 15),
    ('noopt_control', 'ephemeral parser/IR control and production behavior agreement',
     [PY, 'tools/fast/build_noopt.py'], 15),
    ('sizes', 'image sizes and hard 3.4ms/0.6ms/50MBps production targets',
     [PY, 'tools/fast/sizes.py'], 200),
    ('intrinsic_effects', 'x86 intrinsic results, entry ABI and balanced arena tail calls',
     [PY, 'tools/fast/intrinsic_effects.py'], 120),
    ('atomics', 'lock xadd/xchg/cmpxchg and ldaxr/stlxr, semantics on both ISAs',
     [PY, 'tools/fast/atomics.py'], 180),
    ('ir', '16-byte IR row verifier, SSA proof and liveness mutants',
     [PY, 'tools/fast/ir.py'], 300),
    ('cfg', 'per-task CFG and dominator tree vs two independent references',
     [PY, 'tools/fast/cfg.py'], 300),
    ('irexec', 'the recorded rows execute to the compiled program (independent IR executor)',
     [PY, 'tools/fast/ir_exec.py'], 180),
    ('irexec_arm64', 'ARM64 IR executor compares the rows and generated binaries',
     [PY, 'tools/fast/ir_exec.py', '--arm64'], 15),
    ('lowerir', 'verified straight-line tasks are emitted authoritatively from IR rows',
     [PY, 'tools/fast/lower_ir.py'], 180),
    ('irdiv', 'signed constant div/mod, traps and IR scratch-register preservation',
     [PY, 'tools/fast/ir_div.py'], 15),
    ('irstrength', 'wrapping multiply strengths, register encodings and checked overflow',
     [PY, 'tools/fast/ir_strength.py'], 15),
    ('iralu', 'direct integer ALU homes, every overlap, spills and overflow flags',
     [PY, 'tools/fast/register_alu.py'], 15),
    ('ircoalesce', 'last-read ALU homes, independent interval proof and call-safe banks',
     [PY, 'tools/fast/register_coalesce.py'], 15),
    ('irreloads', 'local reloads versus CFG reaching stores, joins, loops and aliases',
     [PY, 'tools/fast/block_forward.py'], 15),
    ('irjoins', 'mutable local homes, independent dominance, lifetimes and clobbers',
     [PY, 'tools/fast/join_homes.py'], 15),
    ('irstores', 'unread local stores, exact row compaction, aliases, secrets and traps',
     [PY, 'tools/fast/dead_stores.py'], 15),
    ('ircopies', 'immutable value copies, metadata, calls and loop snapshots',
     [PY, 'tools/fast/copy_values.py'], 15),
    ('ir_schedule', 'exact opcode traits, opaque-task scheduling and lazy runtime identity',
     [PY, 'tools/fast/frontend_schedule.py'], 15),
    ('intervals', 'exact value reads, nested-loop intervals and free IV homes',
     [PY, 'tools/fast/intervals.py'], 15),
    ('ranges', 'dominating single-store forwarding, loop ranges and checked-image equivalence',
     [PY, 'tools/fast/ranges.py'], 15),
    ('hmac_kdf', 'HMAC/PBKDF2 byte oracles, aliasing, cleanup and iteration bounds on both ISAs',
     [PY, 'tools/fast/hmac_kdf.py'], 15),
    ('startup_filter', 'temporary seccomp pages, lazy heap and all capability combinations',
     [PY, 'tools/fast/startup_filter.py'], 15),
    ('secret_memory', 'live secret coverage, growing mapping registry and copied-key cleanup',
     [PY, 'tools/fast/secret_memory.py'], 15),
    ('memory', 'OOM exit 3, validated free, allocator churn + peak RSS',
     [PY, 'tools/fast/memory.py'], 180),
    ('escape', 'arena escape: published pointer survives, store-free task reclaims',
     [PY, 'tools/fast/escape.py'], 120),
    ('collections', 'dict 100k keys, collections smoke, list_set contract',
     [PY, 'tools/fast/collections_gate.py'], 180),
    ('deadsyms', 'no unreachable task names a symbol the file does not define',
     [PY, 'tools/fast/dead_syms.py'], 60),
    ('nocache', 'no persisted-translation-cache constructs',
     [PY, 'tools/no_cache_policy.py'], 60),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', default='')
    ap.add_argument('--list', action='store_true')
    ap.add_argument('--output', type=Path, help='Optional JSON evidence')
    a = ap.parse_args()
    if a.list:
        for cid, desc, _, _ in CHECKS:
            print(f'{cid:<12} {desc}')
        return 0
    wanted = set(a.only.split(',')) if a.only else {c[0] for c in CHECKS}
    unknown = wanted - {c[0] for c in CHECKS}
    if unknown:
        ap.error("unknown check(s): " + ", ".join(sorted(unknown)))
    selected = [c for c in CHECKS if c[0] in wanted]
    results = []
    with tempfile.TemporaryDirectory(prefix="sov-fast-check-") as td:
        for cid, desc, cmd, limit in selected:
            bound = min(limit, 15)
            if cid in ("conformance", "language", "goose"):
                cmd = [*cmd, "--output", str(Path(td) / (cid + ".json"))]
            t0 = time.monotonic()
            try:
                r = subprocess.run(["timeout", "-k", "2s", f"{bound}s", *cmd],
                                   cwd=ROOT, capture_output=True, timeout=bound + 3,
                                   env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", TMPDIR=td))
                rc = r.returncode
                tail = (r.stdout + r.stderr).decode(errors="replace").replace(td, "<scratch>")
            except FileNotFoundError as exc:
                rc, tail = 127, str(exc)
            except subprocess.TimeoutExpired:
                rc, tail = 124, f"timeout after {bound}s"
            dt = time.monotonic() - t0
            ok = rc == 0
            lines = tail.strip().splitlines()[-12:]
            results.append(dict(id=cid, rc=rc, passed=ok, seconds=round(dt, 4),
                                timeout_seconds=bound, tail=lines))
            print(f'{"ok  " if ok else "FAIL"} {cid:<12} {dt:7.2f}s  {desc}', flush=True)
            if not ok:
                for line in lines:
                    print(f'     | {line}', flush=True)
    passed = sum(r["passed"] for r in results)
    total = sum(r["seconds"] for r in results)
    print(f'\n{passed}/{len(results)} checks passed in {total:.2f}s')
    if a.output:
        compiler_paths = ("compilers/linux/compiler", "compilers/linux/arm64/compiler.arm64")
        evidence = dict(host=list(os.uname()), passed=passed, total=len(results),
                        compiler_sha256={p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest()
                                         for p in compiler_paths}, checks=results)
        a.output.write_text(json.dumps(evidence, indent=2) + "\n")
    return 0 if passed == len(results) else 1


if __name__ == '__main__':
    raise SystemExit(main())
