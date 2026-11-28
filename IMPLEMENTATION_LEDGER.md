# Retained compiler implementation ledger

## Live release evidence — 2026-11-28

This ledger is anchored to live `main` commit
`4a53edbeb533dde1afc05d52d193d21f64a92475` (R20 merged). The current CI
runs are **46089913636** (main snapshot) and **46090634641** (D1 dispatch).
They provide successful Windows package and ARM64 timing evidence, while the
ARM64 BTI, native-fleet ARM/Windows and macOS execution lanes fail or are
unavailable. A local `fast_verify.py` run reports a self-host fixed-point
mismatch, so artifact identity is not treated as a release qualification.

| Artifact | Bytes | SHA-256 |
|---|---:|---|
| `compilers/linux/compiler` | 480622 | `44420a3f7d129624883d05d3d1d0959df57fa3af0d758536c4c2b610689cb097` |
| `compilers/linux/compiler.sov` | 480622 | `6715a91f83e567e898c156fd4a573542a10f028fd5ec4216d0c55c9e5ab43bfa` |
| `compilers/linux/arm64/compiler.arm64` | 944600 | `b29a3b8964536e8d86f62eaa9ef8d34ed1f36b5922a2551af3f64df23cbd7a68` |
| `compilers/windows/compiler.exe` | 1085440 | `b3a2ac8ef47c3bdf40c3f8ec70633fbacfbb9891f8fff83e0797c18e0a4d90d0` |
| `tools/fast/native_core.sov` | 1544188 | `fd285894d395e0ef998bbc8484a887bf949d0891634ee2d201077959399c3c5e` |
| `tools/fast/native_core_arm64.sov` | 543574 | `68687038b5dd9e583a329680ed5abffd182e22e08ddf2e09209e75beee479b67` |
| `tools/fast/rt.sov` | 84888 | `e696c67dfbb4b39089e2a17cae1f7917f14bda5182134833972400103088d24a` |
| `tools/fast/rt_arm64.sov` | 87573 | `67c0b42682aee9cd8861f41c636042dd140e1e03123b50ce7f0631f2a5a82b7d` |
| `bin/sov.py` | 14893 | `2887b20140f11049eb759a1798319195baac7a34d29df68f1ce4f3f760bbba46` |
| `release-files.json` | 2737 | `9f0e1034dec08a1b8b706951a0a1cbad8194900fb7b1cb51176e013cfb71845c` |
| `sovren-libraries.lock` | 48146 | `e7cc8807537101aaac174db905234898e80c2cbd71d8a8d118427b0121fd8542` |
| `sovren-libraries/registry.json` | 100420 | `0f31cd964aee9eca0f344abeffe0fc88995951d01b0e4729f237b6badb453a8a` |

The historical sections below retain their original dates and measurements;
this block is the authority for current commit, run, and artifact identity.


30 native compiler entries and all 10 WebAssembly variants are retained. Firmware, GPU/shader, RTOS, ancient evaluator, standalone IR and other transpiler targets are removed. WebAssembly browser/text variants are the explicit exception.

Only the Linux x86-64 native compiler has a built binary in the supplied project; the other 29 native binaries are absent. Ten WebAssembly driver binaries exist. The supplied binaries require Linux x86-64 as their compiler host. A target name does not establish a compiler that runs on that OS.

Full-language validation, fresh self-compilation and SA translation parity remain unfinished. No compiler cache was added. See CURRENT_SCOPE.md and compilers/registry.json.

## Fast verification (2026-11-22)

The per-change sweep is `python3 tools/fast/fast_verify.py` (see VERIFICATION.md
for the measured table). It is the gate that must stay green; the 6-minute
`master_gate.py --quick` is not run per change. `python3 tools/fast/rebuild.py`
rebuilds both shipped compilers in lockstep and installs the second generation;
`sh bootstrap.sh` then proves the `shipped == gen1 == gen2 == gen3` fixed point.

### Sub-batch 1 (Phase 0A/0B, partial)

* P0.1 and N34 are green and now gated: 16,384 locals compile in ~70 ms and a
  single 8.3 MB function (640,000 statements, 7.2 MB of text) compiles and
  prints the right answer. `tools/fast/limits.py` asserts both, and fails if the
  locals compile exceeds the 200 ms budget.
* P0.5: the documented ceilings now fire where they should. The old expansion
  test aborted at 4 MiB with the unnamed `compile failed (code 46)`, so a 6.2 MB
  literal looked like an internal failure instead of a data-section error.
  Expansion is bounded by `NORM_CAP` (30 MiB, inside the 32 MiB window); the
  32 MiB input and 6 MiB data ceilings report `file:line:col` and exit 2.
* N26/P0.13: a compiler copied outside the tree used to adopt a *wrong* root
  whenever a stale `/tools/fast/rt.sov` existed on the host: the exe-relative
  probe only checked the runtime file, `/library/` was adopted, every include
  expanded to nothing, and the only symptom was a bogus removed-syntax error far
  from the cause. The probe now requires both the runtime and
  `library/sys.sov`; the CWD fallback is verified too, and when neither root has
  the library the compiler says so and exits 2.
* `flush_image` NUL-terminates its temp name and removes only its own stale
  `<out>.sovtmp` before retrying, so a previously failed run cannot block the
  next build of the same output name forever.
* P0.2/P0.3/P0.8: `library/core/mem.sov` gained `mem_free`, the runtime's
  validated release (the checks existed but nothing outside rt.sov could reach
  them).  OOM exits 3 with a diagnostic, a double free exits 73, a misaligned
  free exits 71, and a null free is a no-op - all asserted by
  `tools/fast/memory.py`, which also reports 1M x 32 B churn (~22 ms, peak RSS
  264 KB).  The plan's 8 ms target is *not* met: each iteration crosses four
  task boundaries, so the rest is inlining work (P2.6), not allocator work.
  `_sov_wipe` was unrolled to four stores per iteration.
* `tests/gates/fixtures/f64_hang.sov` was a red reproducer in sub-batch 1 and
  is green now (P0.4, below): the f64 hang was a `f64_top(0)` loop, and the
  remaining binary64 defects were subnormal normalisation plus rounding that
  was decided after the operands had already been truncated.

Landed in this revision:

* `bootstrap.sov` is clean again: `shipped == gen1 == gen2 == gen3` on x86-64 and
  ARM64, seed determinism, `launcher.sov` builds. Root causes: the DCE header
  test accepted only ASCII space, so a CRLF checkout made every library
  definition invisible to DCE and its callers dropped; and `include` gave the
  included file a new module id, so a global constant declared by the includer
  (CAP_PROC) vanished in the included text.
* N08: unresolved call targets now report `unresolved symbol 'name'` at the call
  site's `file:line:col`.
* N13/N40: text values print as bytes (`as text` casts, and the result kind of
  `_sov_strcat` / `_sov_substring` / `_sov_trim`).
* P1.6/N27: `--allow-fs` / `--allow-net` are real compile-time grants baked into
  the image; the seccomp filter no longer resets them; `execve` sits with the
  filesystem opt-in because the filter is inherited across exec.
* Sub-batch 0 assets: `tools/fast/fast_verify.py`, `bootstrap.sh`,
  `tools/fast/goose.py` + the Goose-16 corpus and its 16 independent C twins,
  `tools/fast/build_noopt.py` (test-only `compiler.noopt`), a canonical corpus
  map in `tools/fast/targets/bench_manifest.json`, and `VERIFICATION.md`.
* `tools/fast/goose.py` writes `tools/fast/evidence/goose16.json`.

Open defects found by the sweep and *not* fixed are listed in VERIFICATION.md
(parameter lost across a deep recursive call; the P0.8 churn and P0.7 kernel
targets, both measured and reported short rather than hidden).

### Sub-batch 2 (batch A of the master plan)

* P0.4/M2: binary64 is bit-exact.  `tools/fast/f64.py` compares 1,805 add/sub/
  mul/div/cmp results against Python's IEEE arithmetic, bit for bit, and both
  fixtures finish.  Four library defects were fixed (a `f64_top(0)` infinite
  loop, subnormal normalisation, a sticky-bit window that invented a 2^-1
  contribution, and rounding that scaled before rounding), and the real cause
  of the `fpbattery` segfault was a compiler ceiling: the x86-64 emitter's
  per-function fixup arena held 496 records, and past that every call in the
  function stayed unpatched (a jump into unmapped memory).  It is 4,096 now and
  overflow is a positioned error instead of silent corruption.
* P0.6: CRC-32 is table-driven and processes 16 MiB in ~60 ms against the
  150 ms target, value checked against zlib.
* P0.7: `mem_set`/`mem_copy` do four 8-byte accesses per iteration instead of
  two (memcpy 86.9 -> ~57 ms, memset 52.7 -> ~43 ms for 8 MiB x 32).  The 30 ms
  target is *not* met: the widest store this dialect can express is 8 bytes, so
  it needs a 32-byte store kernel emitted by the compiler (C3).  A 64-byte
  unroll measured *worse* (82 ms memset).
* N02/P0.14 and N39: `verify_containers.py` now asserts the whole contract on
  all 14 facades, including the two host lanes it never looked at: ET_DYN PIE,
  strict W^X (no load both writable and executable), RW non-exec stack, a
  `PT_NOTE` GNU build-id of exactly 32 bytes, `PT_GNU_PROPERTY`; PE64
  `DllCharacteristics 0x160` with `0x1000`/`0x200` alignment.
* N09/N27/N28/N44: `tools/fast/flags.py` proves twelve mode/unknown flags are
  rejected with exit 2 and no output, four contract flags are accepted, and the
  output path is written through an `O_EXCL|O_NOFOLLOW` sibling temp then
  renamed - a symlink at the destination is replaced and its target is never
  touched, a failed compile leaves no file, no temp is left behind.
* ARM64 platform syscalls: `library/os/sys_linux.sov` is one source for both
  ABIs.  It branches on `arch_arm64()`, a builtin each emitter folds to a
  constant, and carries AArch64 numbers *and* the at-family arity changes
  (openat 56, mkdirat 34, unlinkat 35 with AT_REMOVEDIR, renameat 38, pipe2 59,
  dup3 24, clone 220, ppoll 73, execve 221, wait4 260, ...).  The second half of
  the bug was in `rt_arm64.sov`: its `_sov_startup` still reset
  `rt_allow_net`/`rt_allow_fs` to 0 after the compiler baked them in, wiping
  every grant (the x86-64 runtime dropped those lines in P1.6).  The
  `linux/arm64` lane now runs every case and `CASE_SKIP` is empty.
* P0.9: the 24-file / 64 KiB include ceilings are gone (a 48-slot pool of
  64 KiB pages, multi-slot modules).  Pinned: 41 files, 155,237 bytes, one
  150 KB module of 6,000 statements, compiles and runs.

| Target | Kind | Source | Driver binary | Availability |
|---|---|---|---|---|
| android | native | [compilers/android/compiler.sov](compilers/android/compiler.sov) | missing | stale-cache-lineage |
| android/shared-object | native | [compilers/android/shared-object/compiler.sov](compilers/android/shared-object/compiler.sov) | missing | stale-cache-lineage |
| apple/arm64_32 | native | [compilers/apple/arm64_32/compiler.sov](compilers/apple/arm64_32/compiler.sov) | missing | experimental |
| apple/arm64e | native | [compilers/apple/arm64e/compiler.sov](compilers/apple/arm64e/compiler.sov) | missing | experimental |
| apple/ios | native | [compilers/apple/ios/compiler.sov](compilers/apple/ios/compiler.sov) | missing | experimental |
| apple/ios-simulator | native | [compilers/apple/ios-simulator/compiler.sov](compilers/apple/ios-simulator/compiler.sov) | missing | experimental |
| apple/macos | native | [compilers/apple/macos/compiler.sov](compilers/apple/macos/compiler.sov) | present | native-output-and-self-qualified |
| apple/macos-arm64 | native | [compilers/apple/macos-arm64/compiler.sov](compilers/apple/macos-arm64/compiler.sov) | missing | experimental |
| apple/tvos | native | [compilers/apple/tvos/compiler.sov](compilers/apple/tvos/compiler.sov) | missing | experimental |
| apple/tvos-simulator | native | [compilers/apple/tvos-simulator/compiler.sov](compilers/apple/tvos-simulator/compiler.sov) | missing | experimental |
| apple/visionos | native | [compilers/apple/visionos/compiler.sov](compilers/apple/visionos/compiler.sov) | missing | experimental |
| apple/visionos-simulator | native | [compilers/apple/visionos-simulator/compiler.sov](compilers/apple/visionos-simulator/compiler.sov) | missing | experimental |
| apple/watchos | native | [compilers/apple/watchos/compiler.sov](compilers/apple/watchos/compiler.sov) | missing | experimental |
| apple/watchos-simulator | native | [compilers/apple/watchos-simulator/compiler.sov](compilers/apple/watchos-simulator/compiler.sov) | missing | experimental |
| linux/arm64 | native | [compilers/linux/arm64/compiler.sov](compilers/linux/arm64/compiler.sov) | missing | stale-cache-lineage |
| linux/arm64-shared-object | native | [compilers/linux/arm64-shared-object/compiler.sov](compilers/linux/arm64-shared-object/compiler.sov) | missing | stale-cache-lineage |
| linux | native | [compilers/linux/compiler.sov](compilers/linux/compiler.sov) | present | native-output-and-self-qualified |
| operating-systems/dragonfly | native | [compilers/operating-systems/dragonfly/compiler.sov](compilers/operating-systems/dragonfly/compiler.sov) | present | native-output-and-self-qualified |
| operating-systems/freebsd | native | [compilers/operating-systems/freebsd/compiler.sov](compilers/operating-systems/freebsd/compiler.sov) | present | native-output-and-self-qualified |
| operating-systems/haiku | native | [compilers/operating-systems/haiku/compiler.sov](compilers/operating-systems/haiku/compiler.sov) | present | native-output-and-self-qualified |
| operating-systems/illumos | native | [compilers/operating-systems/illumos/compiler.sov](compilers/operating-systems/illumos/compiler.sov) | present | native-output-and-self-qualified |
| operating-systems/menuetos | native | [compilers/operating-systems/menuetos/compiler.sov](compilers/operating-systems/menuetos/compiler.sov) | missing | reproducible-build |
| operating-systems/netbsd | native | [compilers/operating-systems/netbsd/compiler.sov](compilers/operating-systems/netbsd/compiler.sov) | present | native-output-and-self-qualified |
| operating-systems/openbsd | native | [compilers/operating-systems/openbsd/compiler.sov](compilers/operating-systems/openbsd/compiler.sov) | present | native-output-and-self-qualified |
| operating-systems/redox | native | [compilers/operating-systems/redox/compiler.sov](compilers/operating-systems/redox/compiler.sov) | present | reproducible-build |
| operating-systems/serenityos | native | [compilers/operating-systems/serenityos/compiler.sov](compilers/operating-systems/serenityos/compiler.sov) | present | native-output-and-self-qualified |
| operating-systems/sovrenos | native | [compilers/operating-systems/sovrenos/compiler.sov](compilers/operating-systems/sovrenos/compiler.sov) | present | native-output-and-self-qualified |
| webassembly/browser | transpiler | [compilers/webassembly/browser/compiler.sov](compilers/webassembly/browser/compiler.sov) | missing | native-output-qualified |
| webassembly/component-model | partial | [compilers/webassembly/component-model/compiler.sov](compilers/webassembly/component-model/compiler.sov) | missing | native-output-qualified |
| webassembly/edge | transpiler | [compilers/webassembly/edge/compiler.sov](compilers/webassembly/edge/compiler.sov) | missing | native-output-qualified |
| webassembly/emscripten | transpiler | [compilers/webassembly/emscripten/compiler.sov](compilers/webassembly/emscripten/compiler.sov) | missing | native-output-qualified |
| webassembly/wasm32-single-instruction-multiple-data | partial | [compilers/webassembly/wasm32-single-instruction-multiple-data/compiler.sov](compilers/webassembly/wasm32-single-instruction-multiple-data/compiler.sov) | missing | native-output-qualified |
| webassembly/wasm32-threads-atomics | partial | [compilers/webassembly/wasm32-threads-atomics/compiler.sov](compilers/webassembly/wasm32-threads-atomics/compiler.sov) | missing | native-output-qualified |
| webassembly/wasm32-unknown-unknown | partial | [compilers/webassembly/wasm32-unknown-unknown/compiler.sov](compilers/webassembly/wasm32-unknown-unknown/compiler.sov) | missing | native-output-qualified |
| webassembly/wasm64-memory64 | partial | [compilers/webassembly/wasm64-memory64/compiler.sov](compilers/webassembly/wasm64-memory64/compiler.sov) | missing | native-output-qualified |
| webassembly/webassembly-system-interface | partial | [compilers/webassembly/webassembly-system-interface/compiler.sov](compilers/webassembly/webassembly-system-interface/compiler.sov) | missing | native-output-qualified |
| webassembly/webassembly-text | transpiler | [compilers/webassembly/webassembly-text/compiler.sov](compilers/webassembly/webassembly-text/compiler.sov) | missing | native-output-qualified |
| windows | native | [compilers/windows/compiler.sov](compilers/windows/compiler.sov) | present | reproducible-build |
| windows/store | native | [compilers/windows/store/compiler.sov](compilers/windows/store/compiler.sov) | missing | reproducible-build |

Earlier target-space inventories and obsolete compiler snapshots are recoverable from the Desktop backups. Current sources retain internal machine-code emission and parsing structures needed to compile source.

The launcher source contains only retained target routes. Its existing Linux executable requires a later rebuild to reflect the source cleanup; no Linux compiler was executed during this cleanup.
