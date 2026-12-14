#!/usr/bin/env python3
"""Fast verification sweep (Sub-batch 0).

Runs the targeted gates that must stay green on every change, each as a fresh
process, and prints one line per check with its wall time.  No disk cache is
consulted or written: every check recompiles from source.

The 6-minute master_gate.py --quick is deliberately NOT part of this sweep; the
contract is a targeted check per change (see docs/archive/04_MASTER_PLAN.md §1 rules).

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
    ('foreign_entropy_models', 'foreign entropy and exit models against GCC and seed faults',
     [PY, 'tests/gates/foreign_entropy_models.py'], 30),
    ('modular_rebuild_controls', 'modular whole-batch staging and rollback fault controls',
     [PY, 'tests/gates/modular_rebuild_safety.py'], 30),
    ('diagnostics', 'physical source spans and compiler/LSP warnings',
     [PY, 'tools/fast/l11_diagnostic_gate.py'], 30),
    ('shadowing', 'task binding and variable shadowing conformance',
     [PY, 'tools/fast/l10_shadow_gate.py'], 30),
    ('narrow_float', 'native f16/f32 hardware arithmetic and baseline CPU fallback',
     [PY, 'tools/fast/l9_float_gate.py'], 30),
    ('borrow_slice', 'native explicit borrow regions and compile-time rejections',
     [PY, 'tools/fast/l8_borrow_gate.py'], 30),
    ('tooling_registry', 'commit-pinned library registry and offline upgrade',
     [PY, 'tools/fast/agent8_tooling_gate.py', '--section', 'registry'], 60),
    ('tooling_test', 'structured assertions and isolated test fixtures',
     [PY, 'tools/fast/agent8_tooling_gate.py', '--section', 'test'], 30),
    ('tooling_fmt', 'canonical zero-sugar formatter',
     [PY, 'tools/fast/agent8_tooling_gate.py', '--section', 'fmt'], 30),
    ('tooling_lsp', 'project LSP index, rename and references',
     [PY, 'tools/fast/agent8_tooling_gate.py', '--section', 'lsp'], 30),
    ('e1_array_sum', 'array_sum AVX2/SSE2 reduction and correctness', [PY, 'tools/fast/array_sum_verify.py'], 120),
    ('selfhost', 'two-generation self-host fixed point (both ISAs) + launcher',
     [SH, 'bootstrap.sh'], 300),
    ('conformance', 'native semantic corpus (58 cases)',
     [PY, 'tests/conformance/native.py'], 120),
    ('r15_diagnostic', 'unclosed parenthesis is rejected at the insertion point',
     [PY, 'tools/fast/r15_diagnostic.py', '--output',
      '/tmp/sovren-r15-fast-verify.json'], 15),
    ('p5_values', 'checked scalar/composite values, payload match, propagation, captures and UTF-8',
     [PY, 'tools/fast/p5_values.py'], 15),
    ('p5_composites', 'nested owned graphs, sealed secrets, typed returns and iterators',
     [PY, 'tools/fast/p5_composites.py'], 15),
    ('p5_effects', 'native typed exceptions, cleanup, propagation and nonthrowing defers',
     [PY, 'tools/fast/p5_effects.py'], 15),
    ('p5_threads', 'clone/futex threads, bounded channels and worker isolation',
     [PY, 'tools/fast/p5_threads.py'], 15),
    ('p5_ffi', 'SysV scalar C ABI, dynamic linking and enforced RELRO/NOW',
     [PY, 'tools/fast/p5_ffi.py'], 15),
    ('p5_generics', 'bounded generic type IR and static trait obligations',
     [PY, 'tools/fast/p5_generics.py'], 15),
    ('p5_async', 'resumable native futures, typed await, backpressure and exceptions',
     [PY, 'tools/fast/p5_async.py'], 15),
    ('thread_tls_descriptor', 'clone TLS in retained descriptors, complete clearing and negative wipe controls',
     [PY, 'tools/fast/thread_tls_descriptor.py'], 120),
    ('p5_scaling', 'fresh 1/2/4/8-thread speedup and independent pthread control',
     [PY, 'tools/fast/p5_scaling.py', '--output',
      'tools/fast/evidence/wt7-scaling.json'], 15),
    ('language', '16-case full-language corpus (host-executable lanes)',
     [PY, 'tests/conformance/language_conformance.py'], 180),
    ('sugar', 'removed-syntax rejection with positioned diagnostics',
     [SH, 'tests/gates/sugar_reject.sh'], 60),
    ('containers', 'ELF64 / PE64 / Mach-O / Wasm32 container structure',
     [PY, 'tools/fast/verify_containers.py'], 60),
    ('goose', 'Goose-16 differential vs independent C twins',
     [PY, 'tools/fast/goose.py', '--verify-only'], 120),
    ('arm_backend_control', 'QEMU ARM64: dense/sparse match, enums and three-million-step tail calls',
     [PY, 'tools/fast/arm64_backend.py', '--section', 'control'], 15),
    ('arm_backend_optimizer', 'QEMU ARM64: inlining/specialization, SSA, call pressure and checked loops',
     [PY, 'tools/fast/arm64_backend.py', '--section', 'optimizer'], 15),
    ('arm_backend_float', 'QEMU ARM64: IEEE binary64, typed calls and exact f32 rounding',
     [PY, 'tools/fast/arm64_backend.py', '--section', 'float'], 15),
    ('arm_backend_values', 'QEMU ARM64: 50k statements, dynamic metadata and compact spill frames',
     [PY, 'tools/fast/arm64_backend.py', '--section', 'values'], 15),
    ('arm_backend_neon', 'QEMU ARM64: overlap-safe NEON memory, protected tails and reductions',
     [PY, 'tools/fast/arm64_backend.py', '--section', 'neon'], 15),
    ('arm_backend_crypto', 'QEMU ARM64: auxv hardware dispatch and SHA/AES/CRC byte oracles',
     [PY, 'tools/fast/arm64_backend.py', '--section', 'crypto'], 15),
    ('arm_backend_kernels', 'QEMU ARM64: assembled ARM64 kernels equal embedded words',
     [PY, 'tools/fast/arm64_backend.py', '--section', 'kernels'], 15),
    ('arm_backend_cfi', 'QEMU ARM64: resolved ARM64 entries and three entry selection routes',
     [PY, 'tools/fast/arm64_backend.py', '--section', 'cfi'], 15),
    ('arm_backend_sealed', 'QEMU ARM64: QEMU sealed-run boundary; native execveat remains untested',
     [PY, 'tools/fast/arm64_backend.py', '--section', 'sealed'], 15),
    ('arm_proof_passes', 'QEMU ARM64: actual GVN/CSE, LICM, forwarding, stores, ranges and scaled-address activation',
     [PY, 'tools/fast/arm64_optimization_proofs.py', '--section', 'passes'], 15),
    ('arm_proof_unroll_counts', 'QEMU ARM64: ordered x2/x4 unrolling at boundary trip counts and SSA byte equality',
     [PY, 'tools/fast/arm64_optimization_proofs.py', '--section', 'unroll-counts'], 15),
    ('arm_proof_unroll_effects', 'QEMU ARM64: unroll rejection guards, overlap, checked traps and shared-store ordering',
     [PY, 'tools/fast/arm64_optimization_proofs.py', '--section', 'unroll-effects'], 15),
    ('arm_proof_float_sign', 'QEMU ARM64: 16640 IEEE sign/payload inputs and 83200 exact results per compiler lane',
     [PY, 'tools/fast/arm64_optimization_proofs.py', '--section', 'float-sign'], 15),
    ('arm_proof_arena', 'QEMU ARM64: balanced wrapped deep tail calls, escaping returns and nested intrinsic operands',
     [PY, 'tools/fast/arm64_optimization_proofs.py', '--section', 'arena'], 15),
    ('arm_goose_1', 'QEMU ARM64 Goose shard 1/4 vs C twins',
     [PY, 'tools/fast/arm64_backend.py', '--section', 'goose', '--only', 'sum,push,strlist,records'], 15),
    ('arm_goose_2', 'QEMU ARM64 Goose shard 2/4 vs C twins',
     [PY, 'tools/fast/arm64_backend.py', '--section', 'goose', '--only', 'tree,interp,graph,words'], 15),
    ('arm_goose_3', 'QEMU ARM64 Goose shard 3/4 vs C twins',
     [PY, 'tools/fast/arm64_backend.py', '--section', 'goose', '--only', 'particles,sexp,lru,scene'], 15),
    ('arm_goose_4', 'QEMU ARM64 Goose shard 4/4 vs C twins',
     [PY, 'tools/fast/arm64_backend.py', '--section', 'goose', '--only', 'calc,bintrees,respond,blur'], 15),
    ('value_regions', 'growing value tables and interval-colored spill slots',
     [PY, 'tools/fast/value_regions.py'], 30),
    ('local_names', 'dense per-task name tables, rehashing and both-ISA generations',
     [PY, 'tools/fast/local_names.py'], 15),
    ('limits', 'locals/function/input/data ceilings + path independence',
     [PY, 'tools/fast/limits.py'], 120),
    ('docs_examples_linux', 'canonical documentation examples and positioned rejections on Linux x86-64',
     [PY, 'tools/verification/docs_examples.py', '--target', 'linux'], 30),
    ('simd_memory_maintained', 'fresh maintained x64 SIMD dispatch, guard pages and independent CPU state controls',
     [PY, 'tools/fast/simd_memory.py'], 30),
    ('text_find', 'bounded native and scalar text find versus bytes.find at guard pages',
     [PY, 'tools/fast/find_kernel.py'], 15),
    ('findkernelgen', 'text find assembly matches embedded bytes',
     [PY, 'tools/fast/gen_find_kernel.py'], 15),
    ('compiler_source_scan', 'bounded root and delimiter scans versus retained source state',
     [PY, 'tools/fast/compiler_source_scan.py'], 15),
    ('compiler_scanners', 'source and native scanners versus exact bytes at guard pages',
     [PY, 'tools/fast/compiler_scanners.py'], 15),
    ('compiler_feature_bits', 'source/native feature facts preserve required analyses at guarded EOF',
     [PY, 'tools/fast/compiler_feature_bits.py'], 15),
    ('compiler_source_lines', 'fused bounded line/sugar scan, full index/diagnostics and helper mutations',
     [PY, 'tools/fast/compiler_source_lines.py'], 15),
    ('compiler_parens', 'scalar/SSE2/AVX2 delimiter, feature and error state at guarded EOF',
     [PY, 'tools/fast/compiler_parens.py'], 120),
    ('compiler_graph', 'complete source/native graph state and line/quote dependency fallback',
     [PY, 'tools/fast/compiler_graph.py'], 15),
    ('compiler_template_storage', 'immutable template sharing, exact source guards and updated-seed bootstrap',
     [PY, 'tools/fast/compiler_template_storage.py'], 120),
    ('compiler_body_spans', 'exact body-span verdicts, collisions, EOF, reset and source fallback',
     [PY, 'tools/fast/compiler_body_spans.py'], 120),
    ('compiler_relocations', 'all packed relocation records, ordered callbacks and validation-only skips',
     [PY, 'tools/fast/compiler_relocations.py'], 120),
    ('compiler_metadata', 'interned name/body pool, exact descriptors and audited relocation references',
     [PY, 'tools/fast/compiler_metadata.py'], 120),
    ('compiler_pack', 'bounded native-template decompression, malformed inputs and source mutation',
     [PY, 'tools/fast/compiler_pack.py'], 120),
    ('compiler_source_marks', 'guarded runtime-reference marks, all bytes and source/native agreement',
     [PY, 'tools/fast/compiler_source_marks.py'], 120),
    ('compiler_quotes', 'bounded scalar/AVX2 quoted spans, escapes and exact EOF at guard pages',
     [PY, 'tools/fast/compiler_quotes.py'], 15),
    ('compiler_literal_bytes', 'guarded raw native instruction literals, source bytes and decoder mutations',
     [PY, 'tools/fast/compiler_literal_bytes.py'], 120),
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
     [PY, 'tools/fast/compiler_native.py'], 120),
    ('compiler_atomic', 'ordered inline atomic effects, wrapped counters and exact checked traps',
     [PY, 'tools/fast/compiler_atomic.py'], 120),
    ('parameter_homes', 'independent retained/native parameter homes, aliases and bounded slots',
     [PY, 'tools/fast/compiler_param_homes.py'], 120),
    ('compiler_inline_guards', 'inlined helpers retain exact body guards and edited-source fallback',
     [PY, 'tools/fast/compiler_inline_guards.py'], 120),
    ('compileralgorithmsgen', 'sequenced retained integer algorithm lowering matches implementation C',
     [PY, 'tools/fast/gen_compiler_algorithms.py'], 15),
    ('compilernativegen', 'audited ELF native pass templates and compact relocation metadata',
     [PY, 'tools/fast/gen_compiler_native.py'], 120),
    ('arena_worklist', 'allocation closure versus independent BFS, deep chains and full edge capacity',
     [PY, 'tools/fast/arena_worklist.py'], 15),
    ('compiler_reachability', 'quoted identifiers, comments, growing edges and live unresolved runtime calls',
     [PY, 'tools/fast/compiler_reachability.py'], 120),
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
    ('loop_invariants', 'wide literal motion, persistent homes, snapshots and 2304 shift bit oracles',
     [PY, 'tools/fast/loop_invariants.py'], 15),
    ('affine_wrap', 'wrapping affine chains, signed-input oracles, shared values and checked traps',
     [PY, 'tools/fast/agent2_affine.py'], 15),
    ('buf_append', 'exact buffer-body authorization, append/store order, guards and source fallback',
     [PY, 'tools/fast/agent2_buf_append.py'], 15),
    ('chacha8', 'eight independent ChaCha lanes, arbitrary states, overlap order and rejected mutants',
     [PY, 'tools/fast/agent2_chacha8.py'], 15),
    ('entry_path', 'effectful frameless paths, publication oracle, exact stores and traps',
     [PY, 'tools/fast/agent2_entry_path.py'], 15),
    ('entry_kernelgen', 'exact native entry publication bytes and global relocations',
     [PY, 'tools/fast/gen_entry_kernel.py', '--check'], 15),
    ('entry_leaf', 'frameless entry paths, exact arena authorization, ABI arguments and fault order',
     [PY, 'tools/fast/agent2_entry_leaf.py'], 15),
    ('dict_reindex', 'exact dictionary index rebuild, byte guards, duplicates and source fallback',
     [PY, 'tools/fast/agent2_dict_reindex.py'], 15),
    ('bce_strides', 'nonzero starts, positive checked strides, immutable runtime bounds and traps',
     [PY, 'tools/fast/agent2_bce_strides.py'], 15),
    ('record_specialization', 'nonescaping records, scalar fields, aliases, traps and SSA',
     [PY, 'tools/fast/agent2_specialization.py'], 15),
    ('strcat_copy', 'whole-byte concatenation, self/suffix/ahead aliases and 16-MiB doubles',
     [PY, 'tools/fast/agent2_strings.py'], 15),
    ('recursive_specialization', 'bounded pure recursion, memo keys, fallbacks, seven arguments and effects',
     [PY, 'tools/fast/agent2_recursive.py'], 15),
    ('readonly_call_motion', 'definitely entered read-only summarized calls, invariants, effects and traps',
     [PY, 'tools/fast/agent2_call_hoist.py'], 15),
    ('compact_frames', 'surviving physical locals, joins, spills, recursion and secret fallbacks',
     [PY, 'tools/fast/agent2_frame_compact.py'], 15),
    ('invariant_nested_loop', 'whole invariant inner loops, definite entry, traps, effects and CFG',
     [PY, 'tools/fast/agent2_loop_hoist.py'], 15),
    ('call_sites', 'nonoverlapping call tables, 8192/9000 calls and explicit capacity failure',
     [PY, 'tools/fast/agent2_call_sites.py'], 15),
    ('dead_branches', 'known branch specialization, physical tails, effects, traps and CFG',
     [PY, 'tools/fast/agent2_dead_branches.py'], 15),
    ('text_lifetime', 'single-use heap text, exact release, aliases and allocator observers',
     [PY, 'tools/fast/agent2_text_lifetime.py'], 15),
    ('small_runtime', 'page-guarded short text, checked wiping free and decimal/dictionary ABIs',
     [PY, 'tools/fast/agent2_small_runtime.py'], 15),
    ('dict_growth', 'half-load dictionary growth, existing updates and legacy layout in source/native lanes',
     [PY, 'tools/fast/dict_growth.py'], 120),
    ('small_runtime_gen', 'native short runtime bytes and symbolic relocations match source',
     [PY, 'tools/fast/gen_small_runtime.py'], 15),
    ('byte_count', 'byte predicate SSE2 prefixes, scalar tails, page guards and overflow',
     [PY, 'tools/fast/agent2_byte_count.py'], 15),
    ('fnv_uniform', 'guarded uniform-byte FNV composition, arbitrary input, tails and checked traps',
     [PY, 'tools/fast/agent2_fnv_uniform.py'], 15),
    ('lowering_barriers', 'hidden publication calls, live homes, cold overflow and tail labels',
     [PY, 'tools/fast/agent2_lowering_barriers.py'], 15),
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
    ('aes_parallel', 'parallel AES block ABIs, overlaps, guard pages and OpenSSL outputs',
     [PY, 'tools/fast/agent2_aes_parallel.py'], 15),
    ('aes_parallel_gen', 'parallel AES assembly matches embedded source bytes',
     [PY, 'tools/fast/gen_aes_parallel.py'], 15),
    ('aes_arm64', 'AES-128/192/256 portable and hardware known answers under QEMU',
     [PY, 'tools/fast/aes_portable.py', '--arm64'], 15),
    ('sha256_state', 'actual SHA schedule stack wipe, vector state and one-block/pair bounds',
     [PY, 'tools/fast/sha256_state.py'], 15),
    ('sha256', 'SHA-256 scalar/BMI2/SSSE3/AVX2/SHA-NI digests, capabilities and guards',
     [PY, 'tools/fast/sha256.py'], 15),
    ('sha_schedule', 'parallel message schedules, random states/K, aliases and page boundaries',
     [PY, 'tools/fast/agent2_sha_schedule.py'], 15),
    ('benchwait', 'blocking benchmark deadlines, binary pipes, child reaping and cwd',
     [PY, 'tools/fast/benchmark_wait.py'], 15),
    ('canonical', 'pinned 256-cubed matmul and 1000-step math versus gcc and references',
     [PY, 'tools/fast/canonical_roofline.py', '--verify-only'], 15),
    ('kernels', 'CRC-32 table, memset/memcpy throughput and correctness',
     [PY, 'tools/fast/kernels.py'], 300),
    ('memory_kernels', 'AVX2 set/copy emitters, page guards, boundaries and tails',
     [PY, 'tools/fast/memory_kernels.py'], 120),
    ('strlen_kernel', 'AVX2 strlen pages, every alignment and source/native/scalar emitter lanes',
     [PY, 'tools/fast/strlen_kernel.py'], 120),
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
    ('compiler_raw_tokens', 'raw-safety byte boundaries, guarded EOF, call closure and source/native agreement',
     [PY, 'tools/fast/compiler_raw_tokens.py'], 120),
    ('compiler_pure_bodies', 'production pure-body skips, callable/module shadows and raw/text effects',
     [PY, 'tools/fast/compiler_pure_bodies.py'], 120),
    ('compiler_code_reservation', 'native code slice, lazy release, two grows and independent Wasm mapping',
     [PY, 'tools/fast/compiler_code_reservation.py'], 120),
    ('sizes', 'image sizes, correctness, diagnostic latency and throughput',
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
    ('shift_immediates', 'constant and variable signed shifts; logical bshr uses op 21',
     [PY, 'tools/fast/shift_immediates.py'], 15),
    ('vector_values', 'vector SSA intervals, pressure spills, XMM aliases and CPU fallback',
     [PY, 'tools/fast/vector_values.py'], 120),
    ('unsigned_division', 'proved reciprocal error bounds and preserved signed i64 fallbacks',
     [PY, 'tools/fast/unsigned_division.py'], 120),
    ('register_banks', '14 x86 and 27 ARM64 physical homes, ABI call banks and spill costs',
     [PY, 'tools/fast/register_banks.py', '--output', '/tmp/sovren-register-banks.json'], 30),
    ('ircoalesce', 'last-read ALU homes, independent interval proof and call-safe banks',
     [PY, 'tools/fast/register_coalesce.py'], 15),
    ('irreloads', 'local reloads versus CFG reaching stores, joins, loops and aliases',
     [PY, 'tools/fast/block_forward.py'], 15),
    ('irjoins', 'mutable local homes, independent dominance, lifetimes and clobbers',
     [PY, 'tools/fast/join_homes.py'], 15),
    ('irstores', 'unread local stores, exact row compaction, aliases, secrets and traps',
     [PY, 'tools/fast/dead_stores.py'], 15),
    ('call_arguments', 'SysV parallel copies, all register permutations, duplicates, stack and tail calls',
     [PY, 'tools/fast/agent2_call_arguments.py'], 15),
    ('constant_addressing', 'constant memory encodings and independently disabled call-store coalescing',
     [PY, 'tools/fast/agent2_addressing.py'], 15),
    ('global_snapshots', 'global load generations, independent CSE map, calls and store barriers',
     [PY, 'tools/fast/agent2_global_snapshots.py'], 15),
    ('local_liveness', 'CFG liveness versus independent sets, aliases, secrets and checked producers',
     [PY, 'tools/fast/agent2_local_liveness.py'], 15),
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
    ('driver_source_generation', 'fresh loader source compilation for Linux x64/ARM64 and Windows without pin promotion',
     [PY, 'tools/fast/driver_source_generation.py'], 120),
    ('startup_filter', 'temporary seccomp pages, lazy heap and all capability combinations',
     [PY, 'tools/fast/startup_filter.py'], 15),
    ('secret_memory', 'live secret coverage, growing mapping registry and copied-key cleanup',
     [PY, 'tools/fast/secret_memory.py'], 15),
    ('memory', 'OOM exit 3, validated free, allocator churn + peak RSS',
     [PY, 'tools/fast/memory.py'], 180),
    ('escape', 'arena escape: published pointer survives, store-free task reclaims',
     [PY, 'tools/fast/escape.py'], 120),
    ('runtime_div_width', 'dynamic narrow division, signed/wide fallback and checked traps',
     [PY, 'tools/fast/agent2_div_width.py'], 15),
    ('store_only_frames', 'store-only stack locals retain rbp in parser fallback tasks',
     [PY, 'tools/fast/agent2_frame_stores.py'], 15),
    ('radix_decimal_dict', 'signed radix thresholds, decimal extremes and dictionary growth',
     [PY, 'tools/fast/agent2_collections.py'], 15),
    ('radix_decimal_dict_arm64', 'signed radix and dictionary regressions under QEMU',
     [PY, 'tools/fast/agent2_collections.py', '--arm64'], 15),
    ('regex', 'bounded Thompson regex semantics, ambiguity and rejection',
     [PY, 'tools/fast/agent2_regex.py', '--verify-only'], 15),
    ('lz4', 'standard LZ4 cross-decoding and malformed-block rejection',
     [PY, 'tools/fast/agent2_lz4.py', '--verify-only'], 15),
    ('tls_records', 'OpenSSL GCM record oracles, tampering and bounded RFC 5869 HKDF',
     [PY, 'tools/fast/agent2_tls_records.py'], 15),
    ('transport', 'verified local HTTP and TLS 1.2/1.3 full response bytes',
     [PY, 'tools/fast/agent2_transport.py', '--verify-only'], 15),
    ('thread_contention', '1/2/4/8 native pthread workers, ticket sums and distinct TIDs',
     [PY, 'tools/fast/agent2_contention.py', '--verify-only'], 15),
    ('collections', 'dict 100k keys, collections smoke, list_set contract',
     [PY, 'tools/fast/collections_gate.py'], 180),
    ('deadsyms', 'no unreachable task names a symbol the file does not define',
     [PY, 'tools/fast/dead_syms.py'], 60),
    ('nocache', 'no persisted-translation-cache constructs',
     [PY, 'tools/no_cache_policy.py'], 60),
]


# Each contract section is independently bounded. All probes build fresh
# images, and scratch is removed by the section's TemporaryDirectory.
for _lane,_compiler in [('x86','compilers/linux/compiler'),('arm','compilers/linux/arm64/compiler.arm64')]:
    for _section in ['flow','memory','ieee','io','privacy','contract']:
        CHECKS.append((f'runtime_{_lane}_{_section}',f'{_lane} runtime {_section} contract',
            [PY,'tools/fast/runtime_contract.py','--lane',_lane,'--section',_section],15))
    for _section in ['rollover','faults','widths']:
        CHECKS.append((f'runtime_{_lane}_{_section}',f'{_lane} deep {_section} contract',
            [PY,'tools/fast/agent4_deep.py','--lane',_lane,'--compiler',_compiler,'--section',_section],15))
    CHECKS.append((f'runtime_{_lane}_output',f'{_lane} output aliases, short writes and wiping exits',
        [PY,'tools/fast/agent4_output.py','--lane',_lane,'--compiler',_compiler],15))
CHECKS.append(('print_emitters','stdout assembly matches embedded bytes',
    [PY,'tools/fast/print_emitters.py'],15))
CHECKS.append(("path_independent", "ELF, PE, Mach-O and Wasm output bytes are path-independent",
    [PY, "tests/gates/path_independent.py"],180))
CHECKS.append(("x509_revocation", "bounded CRL/OCSP checks and platform trust-store discovery",
    [PY, "tests/gates/x509_revocation_gate.py"],15))

CHECKS.append(("web_deadlines", "monotonic HTTP and DNS timeout enforcement",
    [PY, "tools/verification/web.py", "--case", "deadlines"],15))


# The full L12 parity lane spans several independently bounded entries.
# --only arm64_parity selects this complete group without a longer deadline.
for _section,_parts in [('exceptions',2),('utf8',3),('ffi',3),('fixedpoint',1),('cli',1)]:
    for _part in range(1,_parts+1):
        CHECKS.append((f'arm64_parity_{_section}_{_part}',f'ARM64 parity {_section} {_part}/{_parts}',
            [PY,'tools/fast/l12_arm64_parity.py','--section',_section,'--shard',f'{_part}/{_parts}'],15))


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
    if 'arm64_parity' in wanted:
        wanted.remove('arm64_parity')
        wanted.update(c[0] for c in CHECKS if c[0].startswith('arm64_parity_'))
    unknown = wanted - {c[0] for c in CHECKS}
    if unknown:
        ap.error("unknown check(s): " + ", ".join(sorted(unknown)))
    selected = [c for c in CHECKS if c[0] in wanted]
    results = []
    with tempfile.TemporaryDirectory(prefix="sov-fast-check-") as td:
        for cid, desc, cmd, limit in selected:
            bound = limit
            if cid == "path_independent":
                pinned_cpu = str(min(os.sched_getaffinity(0)))
                cmd = ["taskset", "-c", pinned_cpu, *cmd,
                       "--evidence", str(Path(td) / "R20.json"),
                       "--artifact-parent", str(Path(td) / "R20-artifacts")]
            if cid == "docs_examples_linux":
                cmd = [*cmd, "--evidence-dir", str(Path(td) / "docs-examples")]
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
