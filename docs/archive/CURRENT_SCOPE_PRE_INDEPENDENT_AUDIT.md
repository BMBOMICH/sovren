# Current scope certified by CI

**Base snapshot:** live `main` commit `a6a9d4c5da7dcb88ddc4749549fb50e65084a11c` (2026-11-28). This branch adds the P2 flow fix and evidence; its GitHub Actions result is recorded separately.

The latest completed full-verification artifact is run `46089913636`, for older commit `b85cdf5043ed0527b819ec3e03b811133a8845e2`. It records 49 of 50 checks and `complete_sweep: false`; the workflow was cancelled. Its compiler hashes predate the current main compiler-core changes, so those results are historical context and are not current-main certification.

The exact current-main evidence claims in this repository are:

- The registry contains 39 target IDs. Registry presence and target-format emission do not prove native OS execution or complete language support.
- R18 repairs all eight foreign drivers and qualifies clean ELF load, exact execution and native compiler A=B=C under their real kernels in full-system QEMU. Three complete `taskset -c 0` runs each passed 8/8 builds, reproducibility, output and self-host checks. See `tools/fast/evidence/R18-2026-11-28.json`. SovrenOS retains its separate historical patched-input scalar smoke in `tools/fast/evidence/R18-sovrenos-smoke-2026-11-28.json`.
- CI run `46089913636` passed its Linux x86-64 host lane, Windows package/hello smoke, ARM64 timing, Android QEMU, Wasm Node, and DragonFly guest job. It failed ARM64 BTI, ARM64 native fleet, Windows native-fleet lanes, FreeBSD/OpenBSD/NetBSD, and Haiku. Redox/illumos/macOS execution and the complete sweep were cancelled; dedicated-core/CET and configured-image jobs were skipped. These results belong to the older commit named above.
- P2 local evidence in `tools/fast/evidence/security-p2-2026-11-28.json` records three pinned runs for x86-64 and three for ARM64 under QEMU. It is not native ARM64 qualification.

No CI evidence currently certifies the complete language corpus across all targets, native execution across all 39 target IDs, complete cryptographic security, eight-physical-core scaling, CET/BTI enforcement, or a public update installation. The local full verification and master gate outcomes must be recorded separately from CI and must retain failures. Translation parity remains unfinished. The compiler/runtime has one mode, no added flags, no disk cache, no telemetry/network access, and retains `MADV_NOHUGEPAGE = 15`.

## R18 real foreign-kernel repair - 2026-11-28

All eight targets (FreeBSD, OpenBSD, NetBSD, DragonFly, Haiku, Redox, illumos and SerenityOS) now build clean ELF binaries and execute four exact fixtures, then compile and execute native compiler generations A, B and C with identical bytes. Three complete CPU-0-pinned gate runs each passed 8/8 builds, reproducibility, output and native self-host checks. Full gate reports, exact kernels, image digests, QEMU/CPU commands, driver/source/runtime hashes and the excluded Redox disk-exhaustion attempt are retained in [R18 evidence](../../tools/fast/evidence/R18-2026-11-28.json).

The repair uses explicit lexical unsafe boundaries, the maintained compiler core, target syscall/argument/TLS handling, valid target ELF layouts and notes, and Haiku ABI dynamic metadata. Redox uses a static executable and target-native private-mapping and wait-status semantics. Qualification is under real kernels in full-system QEMU; physical hardware and complete language/ABI/security/thread parity are not claimed. CI observations are recorded separately from these completed local runs. The Redox and SerenityOS CI adapters also passed locally from fresh digest-pinned images; those local checks are not GitHub Actions successes.

R18 workflow observations at `2026-11-28T18:25:48.687288+00:00`: `ci.yml` run `46175684500` was `queued` / `not_completed`; `verify-guest-os.yml` run `46175687207` was `queued` / `not_completed`. Both dispatches target code commit `4540a6e9bda9a2dc56de4798ee7df98b2a6dc441`; these statuses add no CI passing claim.

## R16 scope — 2026-11-28

A pinned Linux x86-64 WSL2 matrix gate ran three times for each of the ten
registered WebAssembly profiles. All ten emitted an image; nine loaded under
the selected validators/engines; none produced the expected successful
program execution; none are certified for a native target kernel or device.
The Component Model image did not load under the selected Wasmtime command.
This records measured capability gaps rather than claiming complete Wasm
execution parity. Full hashes, outputs, tool identities, per-profile medians,
local run IDs, and artifacts are in [the R16 matrix](../../tools/fast/evidence/R16-2026-11-28.json).

## C2 scope — 2026-11-28

`tools/verification/x509_revocation.py` verifies caller-supplied CRLs and
single-response OCSP evidence, rejects issuer/responder mismatches, applies
bounded HTTP retrieval, and discovers system roots through Linux certificates,
macOS Keychain, or Windows CryptoAPI. Missing or unverifiable evidence remains
unknown/invalid and is not accepted in hard-fail mode. This helper does not
perform full certificate path validation; the caller supplies a certificate and
its already selected issuer. The gate exercises platform adapters with mocked
OS APIs and records three pinned Linux runs in
`tools/fast/evidence/C2-2026-11-28.json`.

## Debug information scope — 2026-11-28

The `sov build -g` gate currently verifies Linux x86-64 ELF output, DWARF v4
task-entry locations, a GDB source breakpoint, deterministic output, and
unchanged executable protections. It does not yet provide statement-by-
statement stepping or local-variable locations. PE, Mach-O, and Wasm debug
sections are not emitted. These gaps remain open; passing the task-entry gate
is not full debugger qualification. The current gate is
`tools/fast/agent8_tooling_gate.py --section debug`, with the L3 repair evidence
in `tools/fast/evidence/L3-2026-11-28.json`.

## R17 scope - 2026-11-28

All twelve registry Apple IDs were refreshed on the pinned Linux x86-64 WSL2 host, three runs per profile and four fixtures per run. The exact profile counts are: emit **12/12**, custom signature hashes verified **12/12**, Apple codesign executed **0/12**, Apple loader load **0/12**, Apple OS execute **0/12**, native verified **0/12**. The trap-rewritten Linux differential harness passes for macOS x64 only (**1/12**); the eleven ARM64 profiles retain their observed QEMU failures. These harness results do not qualify Apple loading or execution.

The argv fixture now places its raw pointer access inside lexical `unsafe`. No shipping compiler was replaced. Generated image bytes, input/driver hashes, all 36 measured runs, medians and diagnostics are retained in [R17 evidence](../../tools/fast/evidence/R17-2026-11-28.json). Source snapshot: `56171d62c05eb60e1d80c6aa8bc716fb28de47c4`.

R17 branch CI run `46158201378` for `82133425e11423cb8b2a9ed0aa2c3ee0e3cf31a9` was observed as `queued` / `not completed` after 77 seconds. It supplies no Apple execution certification.

## R12 CI lane run log - 2026-11-28

Fifteen requested lanes are recorded in [R12 evidence](../../tools/fast/evidence/R12-2026-11-28.json). The CI run is `46158267136`; dedicated hardware was separately dispatched on main as `46158278233`. Both were queued beyond 60 seconds. The two image-dependent guest lanes are skipped because repository image/input variables are absent. There are zero registered self-hosted runners.

Local pinned Linux ARM64 and Android QEMU hello executions passed. This establishes instruction execution under QEMU, not native ARM64 hardware or Android/Bionic certification. The local core topology has four distinct cores, and the CET enforcement gate failed. All local commands, compiler/input hashes, outputs, run IDs, and CI job IDs/statuses are retained.

## R21 complete capability inventory - 2026-11-28

The complete 39-ID registry matrix has zero blank capability, proving-lane or run-ID cells. Its base inventory snapshot is `67f302ed2355a47e324e5ac704339c0364945b9d`; the R18 repair refreshes only the eight foreign ELF rows against source base `a6d49b1c4b6177d7a71c575577abdf236c0a6ec1` and their exact driver/runtime/image hashes. Counts are emit **39/39**, load **24/39**, execute **15/39**, native verified **10/39**. The eight new native results execute under real target kernels in full-system QEMU, including native A=B=C; they do not establish physical native hardware qualification. Other rows retain their prior measured snapshots and stated Wasm, Linux/QEMU or Windows scopes. Full-language, ABI, security and device certification remain separate.

All twelve Apple profiles, all ten registered foreign OS profiles (including MenuetOS), all ten Wasm profiles, Windows Store, Android, Android shared-object and Linux ARM64 shared-object are populated. Desktop execution of the Store-profile PE does not establish Store sandbox policy; QEMU/Linux and glibc execution do not establish Android/Bionic or native ARM64 hardware qualification. The registry excludes Windows ARM64; its supplemental row records all three public CLI build failures caused by a non-executable retained driver.

The matrix is in [MASTER_PLAN_ROWS.md](../MASTER_PLAN_ROWS.md), with [full R21 evidence](../../tools/fast/evidence/R21-2026-11-28.json). CI run `46158935856` was pending after 250 seconds, so it supplies no completed certification. The pinned local evidence supports the authorized admin merge. Later input changes require fresh matching evidence.

## C3 scope — 2026-11-28

The HTTP/DNS implementation uses connected UDP queries, bounded DNS decoding,
nonblocking TCP connection establishment, and bounded response parsing. The
obsolete constant-return `web_find_helper` API was removed. Plain HTTP transfers
now share a five-second CLOCK_MONOTONIC deadline across partial writes/reads,
with poll and MSG_DONTWAIT; slow peers cannot reset that deadline. DNS queries
have a one-second socket timeout and TCP connection establishment is bounded by
two seconds. HTTPS uses the existing authenticated TLS 1.3 provider and requires
caller-supplied trust anchors. IPv6, DNSSEC and redirects are outside this API.
Three pinned runs from `/tmp/sovren-agent8-c3` passed all four gates (12/12):
HTTP/DNS parser cases, loopback transport, authenticated HTTPS and fail-closed
closure, and stalled/slow-drip timeout cases. `tools/fast/evidence/C3-2026-11-28.json`
retains the earlier fixture timeout failure and final complete passing samples.

## C4 scope — 2026-11-28

All 64 checked-in x509-limbo cases and all 55 PKIX edge vectors passed on
x86-64 and ARM64 under QEMU in three pinned samples from
`/tmp/sovren-agent8-c4` (330/330 bounded gate executions). Each edge profile
now compiles its independent validation tasks together, keeping the original
case assertions while fitting the 15-second gate limit. Evidence and exact
input hashes are in `tools/fast/evidence/C4-2026-11-28.json`.

This certifies Sovren's supported RSA/ECDSA/Ed25519 WebPKI profile against
the selected corpus and edge suite. It does not certify the full 9,807-case
upstream corpus, which also includes conflicting RFC 5280/WebPKI expectations
and ML-DSA cases. ARM64 execution here uses QEMU. These samples apply to their
recorded compiler/library hashes; subsequent integrated inputs are measured
separately by R6.

## C5 scope — 2026-11-28

Three CPU-pinned QEMU samples passed all six emitted ARM64 operation screens
and their deliberate leakage controls (21/21 checks). Operations cover AES-128
key expansion/encryption, ChaCha20, Poly1305, SHA-256, X25519 with a public base
point, and Ed25519 public-key derivation. Raw Welch and centered second-moment
tests use |t| < 4.5, 2,048 measurements per algorithm/sample, and lossless
duration/class traces. The native `linux-arm64` CI lane requests 32,768
measurements per algorithm and uploads all results, including failures.

`tools/fast/evidence/C5-2026-11-28.json` records the three local samples and
native CI dispatch `46161075376`. That dispatch was queued without an assigned
runner when recorded, so this evidence supplies no native ARM64 qualification.
The emulator uses CLOCK_MONOTONIC nanoseconds because this host's emulated
CNTVCT readings were occasionally nonmonotonic. Native probes use a serialized
DSB/ISB/CNTVCT reader in a private W^X page; its units are timer ticks, not core
cycles. Bounded timing screens do not prove constant-time behavior.

## L12 Linux ARM64 parity — 2026-11-28

The same exception, UTF-8, and bounded C ABI contracts now run on x86-64 and
AArch64 under QEMU through `tools/fast/l12_arm64_parity.py`. The lane includes
three identical ARM64 self-host generations and `sov build/test --target
linux-arm64`. See [ARM64 parity scope](../ARM64_PARITY.md) and
`tools/fast/evidence/L12-2026-11-28.json`. This qualifies only the stated
contracts under emulation; native ARM64 hardware and full-release
qualification remain separate.

## R6 crypto/TLS sweep — 2026-11-28

A complete fresh run from `/tmp/sovren-agent8-r6`, pinned to CPU 0,
passed **367/367 gates**: 6 source/memory, 138 vector, 46 portable arithmetic,
16 storage/KDF, 110 PKIX, 28 TLS, 18 assembly/taint/timing, and 5 performance
checks. Every gate has a 15-second process deadline and a 1 GiB address-space
limit. ARM64 executions in this local sweep use `qemu-aarch64`.

The first full attempt exposed secret-dependent checked-overflow branches in
portable P-256 Montgomery carry arithmetic. Explicit wrapping additions and
subtraction remove those branches. The unchanged portable point and exponent
taint checks pass in the subsequent complete sweep. The evidence retains the
first failure diagnostics and input hashes alongside every clean-run result.

`tools/fast/evidence/R6-2026-11-28.json` records the measured commit,
compiler/source hashes, exact commands, outputs, and group counts. PKIX coverage
remains the 64 checked-in Limbo cases and 55 edge vectors per ISA for Sovren's
supported RSA/ECDSA/Ed25519 WebPKI profile, as specified under C4.

CI workflow dispatch `46171896434` at `aa5d8cebbbb53e38dcbc62e8e3af5e622086aba7` was observed as
`queued` with conclusion `not completed` when
the evidence was written. It includes the full crypto/TLS sweep and the native
`linux-arm64` timing lane. Incomplete CI jobs provide no CI pass or native ARM64
qualification. These bounded measurements do not prove constant-time behavior.
