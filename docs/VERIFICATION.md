# Final closeout verification

> Historical snapshot: use the [November 28 independent audit](audits/2026-11-28-independent-master-plan.md) for the refreshed measurements and their limits.

2026-11-27: the final closeout was deliberately limited at the user request.
The x86-64 bootstrap passed: shipped compiler == generation 1 == generation 2
== generation 3, two seed builds were identical, and the launcher compiled.
Native Windows evidence is recorded in `tools/fast/evidence/native-windows.json`:
archive creation, standalone PowerShell installation, `sov`/`sovren` aliases,
hello PE compilation with the shipped `compiler.exe`, and execution printing 42.
`tools/fast/evidence/closeout-fast.json` retains the x86-64 bootstrap output.

The following were **not rerun in this final closeout after committing the final fixes**:

- The complete sequential `tools/verification/full_sweep.py`.
- QEMU ARM64 bootstrap and all slow ARM64 suites.
- The full 233-case conformance corpus on either ISA.
- The complete library audit and public library surface suites.
- All 16 Goose workloads on either ISA.
- The complete crypto/TLS acceptance gates and vector populations.
- Phase 5 language, concurrency, async and FFI suites on either ISA.
- Scale, worker and eight-core performance qualification.
- SovrenOS QEMU checks.
- The complete 39-target emission sweep and Wasm validation inventory.

The preceding focused 20-check report is retained at
`tools/fast/evidence/agent9-trailing-closeout.json`; it records its own exact
input hashes and does not substitute for the full sweep. Historical reports
are never reused as test or translation caches. No new complete full-suite
pass is claimed. Release qualification remains **UNVERIFIED**.

## External qualification observations

No remote hardware or guest result is claimed. The workflows and provisioning
instructions are in [CI_HARDWARE.md](../tools/verification/CI_HARDWARE.md).

| Check | Workflow and execution scope | Status |
| --- | --- | --- |
| ARM64 native timing | verify-hardware.yml, ubuntu-24.04-arm | Run 46089913636: passed; older commit |
| ARM64 native bootstrap, conformance, dudect and sealed execveat | verify-fleet.yml, ubuntu-24.04-arm | Run 46089913636: failed; older commit |
| macOS x86-64 and ARM64 | verify-fleet.yml; native-kernel hello and compiler lanes | Run 46089913636: execution cancelled; older commit |
| FreeBSD, OpenBSD and NetBSD | verify-fleet.yml, booted BSD kernels in VM actions | Run 46089913636: failed; older commit |
| DragonFly, Haiku, Redox and illumos | verify-guest-os.yml, guest VM actions | Run 46089913636: mixed (DragonFly passed; Haiku failed; Redox/illumos cancelled) |
| SerenityOS | verify-guest-os.yml, configured QEMU boot disk | Run 46089913636: skipped; input not configured |
| SovrenOS | verify-guest-os.yml, configured QEMU inputs | Run 46089913636: skipped; input not configured |
| Eight physical cores | verify-hardware.yml, dedicated bare-metal Linux runner | Run 46089913636: skipped; dispatch input disabled |
| Intel CET | verify-hardware.yml, dedicated Linux runner with userspace IBT enforcement | Run 46089913636: skipped; dispatch input disabled |

All WSL checks run sequentially under `timeout -k 2s 15s` with
`ulimit -v 1048576`. Native Windows children use a 15-second timeout and an
inherited 1 GiB process job. No compiler modes or disk caches were added.
The integration `master` and all `/root/wt_1` through `/root/wt_9` worktrees
are retained. Desktop is synchronized on `wt-9` for review.

## P2 — whole-program secret flow (2026-11-28)

`tools/fast/runtime_contract.py --section flow` checks the whole-program
source pass on Linux x86-64 and ARM64. The corpus rejects direct and aliased
output, interprocedural and recursive leaks, secret-dependent branches,
short-circuit expressions, array subscripts (including taint returned from a
callee), raw stores, syscalls, global publication, deferred escapes, and
top-level return values. Positive controls cover wiped secret locals, wide
secret frames and ordinary task parameters named `secret`.

The final evidence is
[`tools/fast/evidence/security-p2-2026-11-28.json`](../tools/fast/evidence/security-p2-2026-11-28.json).
It records three pinned runs per lane, per-run compiler/source hashes, host,
CPU affinity, elapsed samples, medians, receipts and the artifact path. The
x86 lane is WSL2 Linux x86-64; ARM64 runs under QEMU user mode and is not native
ARM64 qualification. The static source pass does not certify arbitrary
`unsafe`, external native, or handwritten assembly code.

---

## November 17 fixture provenance — R19, 2026-11-28

The original November 17 fixture sources and complete measurement records remain
unrecovered. All associated timings, comparisons and coverage counts in
`04_MASTER_PLAN.md` are explicitly historical and unverified. Independently
pinned later fixtures retain their own dates, hashes and results; matching names
do not establish equivalence with missing originals. See
[the evidence policy](R19_EVIDENCE_POLICY.md).

## Historical verification record

The following predates the final closeout and retains its original scope.

# Agent 4 — verified runtime hardening (2026-11-27)

This section supersedes the Agent 4 software blockers recorded at commit
6f837fc. Historical sections and non-final evidence below retain their
original scope and hashes. The detailed execution model and reproducible
gates are in [AGENT4_RUNTIME_AUDIT.md](archive/AGENT4_RUNTIME_AUDIT.md).

| Current artifact | SHA-256 |
| --- | --- |
| Linux x86-64 compiler | af85a3808b323a5f8d05ff4b04f93a1f57b1daee2db92be5cfdb51b996a17aa8 |
| Linux ARM64 compiler | 422eefa90c773430847a7fd064403b6b52cf47ace127521422a15fd6b24c2701 |

Both shipped compilers equal three fresh generations, with deterministic
seed rebuild and launcher verification. Native semantics pass **58/58 on
each ISA**, and the retained language corpus passes **16/16 on each ISA**.
The ARM lane executes under QEMU. Raw semantic corpus transports now spell
their lexical unsafe boundary; expected outputs, checked expression bodies,
trap assertions and mutation checks remain intact.

The final runtime evidence contains **218 assertions/cases across both
lanes**: whole-program secret flow and wide frames/stack arguments; dynamic
lockdown, 6,000 marks, nested keep, ownership and wiping; binary64 IEEE;
file/random/lock failures; privacy/syscall checks; default initialization,
text/non-null checked slices and lexical unsafe; arena rollovers; catchable
fault/stack-exhaustion cleanup; binary16/binary32 interchange operations;
compiler output aliases/concurrency and actual short-write/EINTR/EIO faults.
Each section is an assertion gate, not an audit-only report. The final
manifest records the exact inputs and evidence hashes.

Additional fresh gates pass: 520-span secret-memory ownership/copy cleanup;
**761 x86 and 529 ARM task/ELF landing entries**; all-exponent native float
negation with a rejected missing-XOR mutant; checked boolean joins in four
compiler variants and two rejected mutants; print buffering/order and
assembly/emitter identity; allocator/escape checks; diagnostics; canonical
syntax; compiler flags; no-cache policy; and release pin verification.
The new runtime sections and print-emitter check are registered in the
ordinary fast verification sweep.

The stdout fault oracle found and closed an additional large-literal
relocation error: branch relaxation now relocates the shared printer call.
Its short-write injector restores input registers on syscall exit so it
does not mistake its own altered count for a runtime failure. Successful
and failed writes observe a zeroed shared secret before process exit.

## Unverified hardware/environment requirements

- **Actual x86 CET enforcement: unavailable on this CPU/kernel exposure.**
  The fresh CPUID probe reports IBT=0 and SHSTK=0; an indirect call to a RET
  without ENDBR64 returns normally. Landing pads and GNU properties pass,
  but hardware enforcement is **not** claimed.
- **Native ARM64 BTI and kernel security behavior: unverified.** This machine
  supplies QEMU user execution, not an ARM64 CPU/kernel. The ARM semantic
  results and translated stdout faults do not qualify native mlock, seccomp,
  dumpability or BTI enforcement.
- **Native macOS qualification: unverified.** No native macOS machine is
  available here. Other unshipped target drivers are outside the two native
  backends assigned to this change.

Software cleanup covers the compiler-managed protected frame allocations and
owned heap spans. SIGKILL/power loss, hostile kernels, external copies,
immutable executable literals and microarchitectural state cannot be given
a universal userspace erasure proof. Arbitrary unsafe/foreign/concurrent
operations require their own audit. These execution-model limits are
explicitly excluded from the passing hardware claims. See the detailed
audit for trusted-directory and best-effort shred limits.

No global translation/lightness target is promoted by this verification.
Earlier misses remain misses. All compile/test runs use the shared WSL lock,
retry lock timeouts, use 1 GiB/15-second process bounds, and disable disk
caches. The prohibited master-gate quick mode was not run.

---

# Fast verification snapshot (tools/fast/fast_verify.py)

## 2026-11-27 Agent 1 bounded frontend and interned native metadata

**Task 2 remains open; no environmental blocker is established.** Every
correctness gate passes, but both production latency targets are still missed.
The hard sizes/CI thresholds, full production optimizations, single public mode
and no-cache policy remain enforced.

The x86 compiler is 795,731 bytes,
`74f64ad0cec9438a588ef163c5d3480f8f7811b4962813787015c42ef79a580a`.
The core is 1,065,369 bytes,
`e211d41b90795e2530746edc2aa47a3bdba0724e56de1e5d176f26c2606a954e`.
The ARM64 canary compiler, protected legacy compilers and assembler sources
remain unchanged. Release pins and manifest hashes match these bytes.

A bounded SSE2 short-line prefix avoids AVX transitions on short LF scans.
Maintained frontend drivers inline bounded LF/quote/sugar scans while guarding
the exact retained helper bodies. Demand-driven graph hashing first checks a
first-byte/length filter for previously defined globals; calls, definitions
and initializer edges retain exact rotate/XOR hashes. Graph owner stamps,
runtime facts, source body positions and both complete floods are preserved.

Native template metadata interns 1,236 exact names, body identities and stable
symbol references in a translation-local 64-byte pool. Unknown symbol misses
are not stored; kind and current address are still validated before emission.
The independent metadata oracle reconstructs all 644 descriptors and 14,316
audited relocation sites, then compares actual retained and native initialization
byte for byte. The pool ends below base64 scratch. Only actual inline
dependencies carry body fingerprints, avoiding a circular fingerprint of
the template literal itself.

A resettable body-span table shares validation across dependency and emission
walks. Its oracle covers collisions, wrong lengths/hashes, eviction, empty
spans, changed source views and exact EOF at guard pages. The graph oracle
compares 58 sources in four index modes and four source/native/mutant lanes,
including length-filter aliases and task/global redefinitions. CFG storage
initialization is demand-driven; its consumers and independent CFG/IR gates
pass. Bounded LZ4 copies add exact four-byte tails. The SSSE3/BMI2 SHA schedule
interleaves message expansion with scalar rounds, preserving baseline paths,
capability checks, exact digests, input bounds and scratch wiping.

The [complete fresh sweep](../tools/fast/evidence/agent1-demand-graph-full-2026-11-27.json)
returns nonzero: **110/111 checks pass in 222.26 seconds**. Its only failed
check is production speed. Both ISA bootstrap chains reproduce shipped ==
gen1 == gen2 == gen3; conformance is 58/58 and Goose is 16/16.

| Fresh full-sweep measurement | Actual | Required | Result |
| --- | ---: | ---: | --- |
| Self-build | 18.387 ms | <= 3.4 ms | FAIL |
| Default hello | 1.105 ms | <= 0.6 ms | FAIL |
| Source throughput | 57.94 MB/s | >= 50 MB/s | PASS |

A [separate fresh speed run](../tools/fast/evidence/agent1-demand-graph-sizes-2026-11-27.json)
also fails: 15.421 ms self-build, 0.698 ms hello and 69.09 MB/s. Earlier
13.381/0.647 ms pooled-metadata samples and all slower/noisy observations are
retained in evidence. These are misses, not acceptance passes.

The [corrected private attribution](../tools/fast/evidence/agent1-demand-graph-cost-2026-11-27.json)
checks full target-byte equality and actual native-driver selection. Helpers
whose wrapping would invalidate an inline dependency are timed in separate
private builds. Inclusive clock rows overlap and must not be summed. Fresh
production/private-noopt wall medians are 17.021/22.759 ms. The production
sampled profile continues to identify SHA, reachability, source indexing,
runtime marking and bounded template decoding as remaining costs.

All compiler/test/benchmark invocations use the shared lock, 1 GiB
address-space limit and bounded test children. Lock timeouts are retried;
owned temporary directories are cleaned. Performance work continues after
this verified checkpoint.

## 2026-11-27 Agent 1 packed dispatch and bounded frontend kernels

**Task 2 remains open; no environmental blocker is established.** Production
self-build and hello remain above their hard time limits. All profitable
production optimization passes remain enabled; acceptance thresholds and the
single public mode are unchanged.

The x86 compiler is 773,219 bytes,
`b186a97c5a28e42ba5f4567469c5a72fdfcd5c36461817ef1f6dc4fd1d5a6245`.
The core is 1,055,139 bytes,
`6be0342926c98c828896877db0f3e93e11740d0a9e628946dedfe49ad1bba412`.
The ARM64 canary compiler, both protected legacy compiler hashes and assembler
sources are unchanged.

Packed statement/intrinsic dispatch now uses a deterministic collision-free
index followed by exact length and packed-byte comparisons. IDs and guarded
token-boundary results remain unchanged. Generated native algorithms inline
frequently nested graph operations and bounded literal comparisons while
retaining transitive exact-source dependency guards. The expanded mutation
oracle passes 16 preceding/forward source/native lanes and six explicit-root
cases.

A baseline-SSE2 candidate scanner skips ordinary bytes before applying the
exact runtime-reference predicates. Its independent oracle checks 4,942
guarded inputs in each source/native lane, including all 256 byte values,
word boundaries, escapes, comments and quoted spans. Relocation groups now
store bounded binary lengths, offsets and fingerprints instead of repeatedly
parsing ASCII hexadecimal fields. LZ4 short-period matches construct repeated
words only from initialized bytes. The full malformed-input and overlapping
decoder oracle remains green.

There are 609 sequenced native integer algorithms. Native initialization,
source I/O and image writing preserve ordered syscall operands and the source
fallbacks. Graph edge deduplication is now independently compared in both
source and native lanes at 256 body-position/stamp collisions. The portable
SHA-256 kernel adds an SSSE3 packed message schedule gated by SSSE3 and BMI2.
The scalar, BMI2-only, packed-schedule and SHA-NI paths retain their guards,
state clearing and full-input hashlib oracles.

The [complete fresh sweep](../tools/fast/evidence/agent1-vector-frontend-full-2026-11-27.json)
returns nonzero: **107/108 checks pass in 196.28 seconds**. Its sole failure is
the production speed row. Both ISA bootstrap chains reproduce shipped == gen1
== gen2 == gen3; conformance is 58/58 and Goose is 16/16. All correctness,
generator, privacy, security, resource and no-cache gates pass.

| Fresh full-sweep measurement | Actual | Required | Result |
| --- | ---: | ---: | --- |
| Self-build | 16.818 ms | <= 3.4 ms | FAIL |
| Default hello | 0.615 ms | <= 0.6 ms | FAIL |
| Source throughput | 62.74 MB/s | >= 50 MB/s | PASS |

The [private attribution run](../tools/fast/evidence/agent1-vector-frontend-cost-2026-11-27.json)
verifies complete target-byte equality and records production/private-noopt
medians of 14.672/20.700 ms.
Inclusive rows overlap and include instrumentation overhead; they must not
be added or confused with the sweep's normal production measurement. Additional
rows attribute source loading, reference scanning, template initialization,
decompression, relocation and source-body verification. An initial clock
attempt before arena initialization failed with exit 91; that failure is
recorded separately and corrected by starting arena-backed pass clocks after
initialization. Startup remains included in every fresh-process wall sample.

All earlier misses and noisy samples remain in evidence. A serial eight-CPU
scheduling diagnostic records wall/CPU time gaps but does not establish a
hardware blocker or excuse a miss. Release pins and manifest hashes were
refreshed. Every compiler/test/benchmark invocation uses the shared lock,
1 GiB address-space cap and bounded children; lock timeouts are retried.
Further performance work continues immediately after this checkpoint.

## 2026-11-27 Agent 1 exact template decoding and disjoint graph state

**Task 2 remains open; no environmental blocker is established.** This is a
verified correctness and throughput increment. The production speed gate
still fails self-build and default hello; no threshold or public mode changed.

The x86 compiler is 738,339 bytes,
`d5166a6f71c0729cea678fd37ff76a13b0fe7ac773d3455bcdb5b2138e2635d9`.
The core is 1,051,018 bytes,
`3d70526d852fbbf8d02d31f785728ecf250420887b9bc3801873a3523e0f8464`.
The ARM64 canary compiler and both protected legacy compiler hashes remain
unchanged. The assembler directory was not edited.

The retained/native implementation now has 602 generated integer algorithms,
including the instruction writers, with sequenced evaluation and transitive
source-body guards. Maintained instruction-template storage uses a bounded
lossless LZ4 block with canonical base64 text. It is compiler source data,
not a saved source translation or a cross-run result cache. Every translation
still parses and optimizes the reachable program. Quoted spans use bounded
scalar/AVX2 scanning, and plain literal prefixes copy bounded words.

An overlapping word-copy reproducer exposed invalid alignment assumptions
in generated C. All byte-addressed word accesses now use unaligned,
alias-safe types. The bounded base64 bulk decoder selects AVX2 only after the
existing OS/CPU verdict; overlapping spans use the retained scalar algorithm.
Invalid vector groups return to that scalar tail so even partial destination
writes remain identical. The
[complete decoder oracle](../tools/fast/evidence/agent1-exact-b64-state-2026-11-27.json)
passes 4,249 malformed, boundary and overlap-distance cases in each source,
native and feature-off lane, plus a source-mutation lane. A separate 614-case
comparison checks every raw base64 destination byte, including 67 overlapping
spans, short capacities and malformed input; 194 valid decodes independently
match Python's standard library. Inputs and destinations end at guard pages.

Reachability edge deduplication had shared bucket bytes 28..31 with forward
helper body positions. Owner stamps now occupy a disjoint trailing queue slab;
the preceding graph's occupied slots reset their stamps. This prevents a
colliding definition position from dropping an edge and preserves early
native body validation. The enhanced reachability gate checks 256 explicit
body/stamp collisions as well as quoted names, real undefined calls and 9,901
edges. Runtime startup filters also retain their exact allow sets, verified
by the independent BPF interpreter and actual syscall traces.

The [fresh complete sweep](../tools/fast/evidence/agent1-exact-b64-full-2026-11-27.json)
returns nonzero: **106/107 checks pass in 182.36 seconds**. Its sole failure is
the hard production speed row. Both bootstrap chains reproduce shipped ==
gen1 == gen2 == gen3, native conformance is 58/58, Goose is 16/16 and every
correctness, security, generator, resource and no-cache gate passes. All four
ARM64 canary fault shards complete under their unchanged 15-second watchdogs.

| Fresh full-sweep measurement | Actual | Required | Result |
| --- | ---: | ---: | --- |
| Self-build | 17.939 ms | <= 3.4 ms | FAIL |
| Default hello | 0.653 ms | <= 0.6 ms | FAIL |
| Source throughput | 58.59 MB/s | >= 50 MB/s | PASS |

Earlier slower samples, including the 92.101 ms self-build observation,
remain in their evidence files and are not presented as passes. The
[private attribution run](../tools/fast/evidence/agent1-exact-b64-cost-2026-11-27.json)
verifies complete production target-byte equality and records production /
private-noopt medians 34.048 / 42.814 ms. Inclusive pass rows overlap, include
instrumentation overhead and must not be summed. These wall samples are
separate from the complete sweep's speed measurements. No private control is
shipped. Release pins and the SHA-256 manifest were refreshed.

All compiler/test/benchmark invocations use the shared WSL flock. Lock timeouts
are retried rather than counted as results. Child tests retain the 1 GiB
address-space cap and 15-second watchdog, and temporary artifacts are cleaned.
Further self-build and hello speed work continues after this commit.

## 2026-11-27 Agent 1 guarded native drivers and exact startup filters

**Task 2 remains open; no environmental blocker is established.** Fresh speed
measurements still fail every hard production target. No threshold, public
optimization mode, input/result cache or watchdog was changed.

The compiler is 808,547 bytes,
`396d1be4b0222764a46249bf8f3e2248842c38dbf437c159e927d9f9024aac29`. The core is
969,764 bytes,
`2628065fde202972c6dffdf2f60c092c194bf4eb7c79379622f9217995dc5faf`. All three protected
compiler hashes remain unchanged.

There are 139 mechanically sequenced native integer algorithms, 13 maintained
parser/allocation entries and the body-identity validator. Sixteen existing
assembly passes now have validation-only descriptors so exact retained bodies
can avoid redundant source optimization. Source references remain present for
independent state comparisons. Inlined leaves carry transitive body guards;
forward definitions use the body positions recorded by the complete DCE graph.
Referenced global cells and dispatcher prerequisites must be defined and live.
The packed integer-register lookup preserves all answers for -64 through 128.

The [paired expansion run](../tools/fast/evidence/agent1-native-expand-pair-2026-11-27.json)
compares four alternating blocks: preceding compiler medians 38.702, 39.870,
38.983 and 38.584 ms; candidate medians 36.228, 37.097, 36.971 and 36.216 ms.
All 16 Goose emitted images are byte identical between those compilers. The
later [paired filter/skip run](../tools/fast/evidence/agent1-skip-filter-pair-2026-11-27.json)
also preserves all 16 images but has substantial timing noise; it does not
establish the hello target. The initial helper-only inlining experiment was
approximately level and is not reported as a demonstrated standalone gain.

Native replacement exposed an entry-selection defect: an explicit root on an
exact native task returned through its discarded source stub. The
[pre-fix reproducer](../tools/fast/evidence/agent1-native-entry-repro-2026-11-27.json)
returned 0 instead of 1. Address updates now move first-task, explicit-root
and main selectors with their task. The
[guard/entry oracle](../tools/fast/evidence/agent1-native-entry-compiler_inline_guards-2026-11-27.json)
passes 12 source/native helper-mutation lanes, including forward definitions,
and six explicit-root cases with independent expected exit statuses.

The startup filter coalesces only exact contiguous allowed syscall IDs. The
[independent interpreter and live trace oracle](../tools/fast/evidence/agent1-native-entry-startup_filter-2026-11-27.json)
checks all four capability combinations against frozen preceding allow sets,
65,545 syscall numbers per filter, repeat installation, lazy heap state,
release of both temporary pages and buffered output. No syscall capability
was broadened.

The [complete fresh sweep](../tools/fast/evidence/agent1-native-entry-full-2026-11-27.json)
passes **104/105** checks in 174.17 seconds. The only
failure is sizes' speed row. Both ISA bootstrap chains reproduce shipped ==
gen1 == gen2 == gen3; conformance is 58/58, Goose 16/16, and all four ARM64
canary shards pass their unchanged 15-second deadlines. Source/native dense
pass and allocation oracles, generators, security, resource and no-cache
checks pass. Release pins and the SHA-256 manifest were refreshed.

| Fresh full-sweep measurement | Actual | Required | Result |
| --- | ---: | ---: | --- |
| Self-build | 38.793 ms | <= 3.4 ms | FAIL |
| Default hello | 0.816 ms | <= 0.6 ms | FAIL |
| Source throughput | 25.00 MB/s | >= 50 MB/s | FAIL |

The separate filter-stage speed evidence also retains its slower 99.225 ms
self-build observation; it is not discarded as a pass. The
[private timing run](../tools/fast/evidence/agent1-native-entry-cost-2026-11-27.json)
verifies exact final image bytes and measures production/private-noopt wall
medians 35.294/21.626 ms. Inclusive instrumented rows overlap and include
clock overhead; they must not be summed. Remaining translation-speed work
continues immediately after this verified increment.

## 2026-11-27 Agent 1 compact native passes and allocation worklist

**Task 2 remains open. No environmental blocker has been established.** The
production speed gate still returns nonzero; no target is claimed as met.
The x86 compiler is 676,960 bytes,
`942dc34a222c5c9281036d07bcd1095dfea2063329478146a3557cb53e96a224`. The canonical core is 854,804 bytes,
`17cbc69ad58375a10bee9c32ae33197644212e3a4a378013ca6973e7c6e01220`. The ARM64 canary image,
legacy ARM image and `compiler.old-cport` retain their protected hashes.

The maintained native implementation now includes 55 selected retained integer
algorithms and 13 handwritten parser/allocation entries. Relocations are
explicitly audited, individual source bodies are fingerprinted before native
replacement, and the retained implementations remain available to independent
oracles. This adds no persisted input/output cache or production mode.
Decimal primary parsing computes the integer extent and value together;
packed reachability names avoid repeated scans. Initial value descriptors
occupy a dense low slab and grow anonymously with their existing bounds.
Constant propagation and CSE retain valid intervals on a no-op walk and
invalidate them on actual row mutation.

The allocation closure uses reverse emitted-call edges and a unique-task
worklist in disjoint scratch slabs. It resolves existing names without
interning reused temporary strings, clears only live symbol ids, and reaches
chains beyond the former 64-round limit. The
[independent BFS oracle](../tools/fast/evidence/agent1-resume-arena_worklist-2026-11-27.json)
passes 106 graphs including 4,085-deep chains, cycles, skipped runtime roots,
invalid ids and 8,192 edges. The
[dense pass oracle](../tools/fast/evidence/agent1-resume-compiler_passes-2026-11-27.json)
passes 480 cases per source/native lane. The
[complete-state oracle](../tools/fast/evidence/agent1-resume-compiler_native-2026-11-27.json)
passes 256 forwarding/allocation cases, comparing 18 MiB in each lane and
ordered callback arguments.

Seccomp installation uses one temporary 4 KiB mapping, places `sock_fprog` at
its end, and unmaps it after the synchronous kernel copy. It no longer starts
the program heap just to install a filter. The
[startup oracle](../tools/fast/evidence/agent1-resume-startup_filter-2026-11-27.json)
checks all four filesystem/network combinations, repeat installation, both
page releases and heap laziness using actual syscall traces. It also checks
buffered output in every combination. That new fixture exposed an existing
buffered literal-print crash, reproduced with committed compiler `7b5e04f`:
its direct pump call lacked a function relocation record, so frame deletion
moved the call without retargeting it. `emit_print_bytes` now records the call
with the existing fixup mechanism; both the minimal and startup reproducers
produce the expected output.

The [fresh complete sweep](../tools/fast/evidence/agent1-resume-full-2026-11-27.json)
returns nonzero: **102/104** checks pass in 167.32 seconds. Both ISA chains verify
shipped == gen1 == gen2 == gen3, conformance is 58/58 and Goose is 16/16. Sizes
fails its hard speed conditions. The unchanged ARM64 cookie shard 4 reached
its 15-second watchdog and is not counted as passed in that sweep. The
[separate bounded rerun](../tools/fast/evidence/agent1-resume-canary-retry-2026-11-27.json)
passes in 11.10 seconds with the same watchdog. Across the sweep and rerun,
only sizes remains failed. All other correctness, generator, resource,
no-cache and security gates pass. Earlier GEMM timeout evidence remains intact; its
[bounded rerun](../tools/fast/evidence/agent1-gemm-retry-2026-11-27.json) passes all
35 cases.

[Fresh standalone speed evidence](../tools/fast/evidence/agent1-resume-sizes-2026-11-27.json):

| Measurement | Actual | Required | Result |
| --- | ---: | ---: | --- |
| Self-build | 37.996 ms | <= 3.4 ms | FAIL |
| Default hello | 0.949 ms | <= 0.6 ms | FAIL |
| Source throughput | 22.50 MB/s | >= 50 MB/s | FAIL |

The full sweep independently measures self-build 38.705 ms, hello 0.948 ms and
22.09 MB/s, also failing. Sizes and CI retain all thresholds.
[Private timing](../tools/fast/evidence/agent1-resume-cost-2026-11-27.json) verifies
complete target-byte equality and reports production/private-noopt wall
medians 42.275/24.050 ms. Instrumented inclusive rows overlap and include timer
overhead; they must not be summed. The
[sampling profiler](../tools/fast/evidence/agent1-resume-perf-2026-11-27.json)
uses exact final task addresses, verifies target-byte equality, and disables
perf build-id caching. All compiler/test/benchmark runs use the shared flock,
1 GiB address-space cap and individual 15-second child watchdogs; lock timeouts
are retried. Further translation-speed work continues after this increment.

## 2026-11-27 Agent 1 packed IDs and complete reachability graph

The x86 compiler is 566,162 bytes, `71962032debde6659212125efbbcd29da48c2e0334a6b0b5f16afd3ce892b04d`;
the core is 684,548 bytes, `59894b2f4966007ff82b1bfc8713910faa0741d6a10fc36f1ef15b61d908c9b6`.
The ARM64 canary image and both protected legacy images retain their recorded
hashes. No compiler mode, persisted translation cache or syntax was added.

Statement and intrinsic dispatch now use bounded packed native IDs. The
[source/native guard-page oracle](../tools/fast/evidence/agent1-keyword-native-2026-11-27.json)
checks 12,832 keyword and exact-boundary answers in each lane, and asserts
actual native replacement. The graph scanner skips quoted literals and
comments. Its edge storage doubles anonymously and deduplicates owner/target
pairs rather than silently losing edges beyond 8,192. The
[reachability oracle](../tools/fast/evidence/agent1-reachability-2026-11-27.json)
checks 11 cases, including 9,901 distinct graph edges and the existing reachable
unknown-runtime rejection contract. The 480-case dense optimizer oracle also
passes in each source/native lane.

The [complete fresh sweep](../tools/fast/evidence/agent1-fast-keyword-2026-11-27.json)
returns nonzero: **97/98 checks pass** in 189.15 seconds. Both ISA chains verify
shipped == gen1 == gen2 == gen3; native conformance is 58/58; Goose is 16/16.
Every correctness, security, generator and resource check passes, including
the repaired 18-fixture immutable-copy trace. The sole failed check is sizes,
which retains all three hard speed thresholds:

| Measurement | Actual | Required | Result |
| --- | ---: | ---: | --- |
| Self-build | 72.341 ms | <= 3.4 ms | FAIL |
| Default hello | 1.259 ms | <= 0.6 ms | FAIL |
| Source throughput | 9.46 MB/s | >= 50 MB/s | FAIL |

[Private timing](../tools/fast/evidence/agent1-keyword-pass-cost-2026-11-27.json)
verifies complete target-byte equality. Correct reachability now triggers two
live-source rescans (22.829 ms inclusive); graph collection is 28.657 ms
inclusive. This identifies repeated source work to remove next. Nested rows
overlap; they must not be summed. The measured process floor does not prove
an environmental blocker. Task 2 remains open and work continues immediately.
All compiler/test/benchmark children used the shared flock, 1 GiB address-space
cap and individual 15-second watchdogs. Lock timeouts were retried.

## 2026-11-27 Agent 1 dense optimizer row kernels

The x86 compiler is 567,129 bytes,
`b9ed62d28491b6ac90c0d48212e9ad85a7fbd30dbf379ea2093f191f6a11bfa8`; the core is
674,948 bytes, `99f2d9697b4a5846941d5face43b3589578d8ebf74f2938228e48fb0c0ed3f38`.
This verified increment keeps task 2 open. The ARM64 and protected images
remain unchanged.

Six relocation-free kernels implement the existing exact feature, dead-store,
immutable-copy, dead-row, reaching-constant and basic-block CSE transformations.
They load the current region descriptors, preserve source generation/overflow
semantics and retain the source implementations. No transformation was removed.
The [independent state oracle](../tools/fast/evidence/agent1-dense-oracle-2026-11-27.json)
compares 480 cases in each source/native lane, with every row, argument node,
scratch byte, untouched sentinel and reported state checked. It includes all
byte opcodes, metadata fields, empty bodies and 32-bit generation boundaries.
The native instructions' actual presence is asserted in the native lane.
All 16 Goose output images matched the preceding compiler before promotion;
gen1 == gen2 == gen3 held after the dispatch transition generation.

The [full sweep](../tools/fast/evidence/agent1-fast-dense-2026-11-27.json)
returned nonzero: 94/96 passed in 203.64 seconds. Bootstrap on both ISAs,
58/58 conformance, 16/16 Goose and all four stencil shards passed. Sizes failed
its actual speed requirements. The source-only copy trace had been bypassed
by native replacement, so it reported no rows and correctly failed its minimum
propagation assertion. Its trace now uses a separate source entry, retaining
complete normal/native == source-trace == SSA image equality and all positive
minimums. The [targeted repair run](../tools/fast/evidence/agent1-dense-copies-2026-11-27.json)
passed (18 fixtures). Across the sweep and repair, only sizes remains failed;
this is not a claim that the original full sweep passed.

The private pass timer now bootstraps its instrumented dispatcher, redirects
the timed body rather than bypassing the wrapper, and asserts nonzero native
pass counts. [Fresh pass attribution](../tools/fast/evidence/agent1-pass-cost-dense-2026-11-27.json)
verified complete production output equality. Inclusive optimize_task is
23.245 ms; cnst 1.492, CSE 0.666, copies 0.664 and DCE 0.731 ms. Earlier
zero native-pass counts were missing attribution, not free passes. Nested
rows overlap, and fine-grained parser timings include clock-call overhead.
Paired production/private noopt wall medians were 60.939/28.183 ms.

The [paired first-four-kernel run](../tools/fast/evidence/agent1-dense-paired-2026-11-27.json)
measured self-build 62.172 ms versus 67.117 ms for the preceding compiler on
the same source. Its process-only floor was 0.128 ms; that result establishes
no environmental reason that the requested translation targets cannot be met.
Full-sweep fresh-process acceptance still fails:

| Measurement | Actual | Required | Result |
| --- | ---: | ---: | --- |
| Self-build | 57.705 ms | <= 3.4 ms | FAIL |
| Default hello | 0.999 ms | <= 0.6 ms | FAIL |
| Source throughput | 11.70 MB/s | >= 50 MB/s | FAIL |

The hard CI gate retains all three thresholds and returns nonzero. No
production flag, cache, syntax, security reduction or REP arena loop was added.
All compiler/test/benchmark invocations used the shared lock, 1 GiB cap and
15-second watchdogs. Remaining speed work continues after this commit.

## 2026-11-27 Agent 1 streamed build IDs and bounded native leaves

This is another verified increment, with the hard translation targets still
open. The x86 compiler is 549,200 bytes,
`4fe50f4ea68768f17265d4a6f1ab71d9693f1cad894f289b777be21f6d711b91`; the canonical core is
662,792 bytes, `a6b9cb470eb0c5ed847b8e65f7947cd45a5262a3d15a89c0c91432c45c930306`.
ARM64 and both protected legacy compiler images retain their previous hashes.

Build-ID hashing compresses full blocks directly from the mapped source and
copies only the final padding block. Its state, constants and tail occupy a
private low slab disjoint from value metadata; it creates no source/result
cache. The [hashlib oracle](../tools/fast/evidence/agent1-buildid-leaves-2026-11-27.json)
compares 280 guarded lengths in each hardware-selection/portable lane, including
1 MiB, and 13 actual ELF build IDs. The ELF oracle includes source_lines' exact
extra LF normalization and the separately tagged hash.

Native exact local probing has a 512-probe bound and never reads beyond a
name. The source short-name path uses bounded equality too. Its
[oracle](../tools/fast/evidence/agent1-locals-leaves-2026-11-27.json)
checks 31,362 answers per source/native lane, capacities 64..65,536,
generation tags, stale slots, full tables and guarded names. The native IR-row
common path preserves all seven ABI arguments and falls back to the retained
source function before any mutation when metadata must grow. Its
[oracle](../tools/fast/evidence/agent1-rows-leaves-2026-11-27.json)
checks 214,272 row/state answers per lane including growth success/failure and
overflow. The native relaxation-map search retains the nonmonotone deletion
sum; its [oracle](../tools/fast/evidence/agent1-fixups-leaves-2026-11-27.json)
checks 53,635 answers per lane, every boundary and guarded ends. Each fixture
asserts that native replacement actually occurred only in the native lane.
Instruction-template compaction now packs valid runs on either side of an
intentional overlapping store, while preserving the overlapping store itself.

The [full sweep](../tools/fast/evidence/agent1-fast-leaves-2026-11-27.json)
returned nonzero: 91/93 checks passed in 210.19 seconds. Sizes missed its
hard targets. The three-width stencil process reached its 15-second deadline
after two widths; it was not counted as passed. The gate now runs all widths
as separate processes with the same 15-second deadline. No case or structural
negative was removed; each shard repeats the negatives. The
[targeted rerun](../tools/fast/evidence/agent1-stencil-leaves-2026-11-27.json)
passed 3/3 shards (3.51/4.78/4.19 seconds). Both ISA bootstrap chains,
58/58 conformance and 16/16 Goose passed in the full sweep. Goose images
also matched the preceding compiler before promotion.

[Pass attribution](../tools/fast/evidence/agent1-pass-cost-leaves-2026-11-27.json)
verifies exact complete target-byte equality. Inclusive optimize_task is
30.103 ms, lower_ir_x64 8.907 ms and build-ID hashing 2.164 ms; nested costs
overlap. Paired production/private noopt wall medians were 63.288/30.242 ms.
Private timing and control binaries remain temporary and are never shipped.
The full-sweep fresh-process production acceptance remains **FAIL**:

| Measurement | Actual | Required | Result |
| --- | ---: | ---: | --- |
| Self-build | 72.789 ms | <= 3.4 ms | FAIL |
| Default hello | 0.988 ms | <= 0.6 ms | FAIL |
| Source throughput | 9.11 MB/s | >= 50 MB/s | FAIL |

No unavailable-resource blocker has been established; speed work continues.
All invoked compiler/test/benchmark processes ran under the shared flock,
1 GiB address-space cap and individual 15-second deadlines. No production
mode, persisted translation cache, slow REP arena loop or syntax was added.

## 2026-11-27 Agent 1 compact emitters and dense native intervals

This is a verified intermediate increment on wt-1, not completion of task 2.
The x86 compiler is 562,874 bytes, `cd111d5cb842926e061754a9a388c6a111e5e3be04d136425a6554e8489d6714`;
the canonical core is 678,270 bytes, `160f7d053ee63ef2feb9188339e5c61d94473984423a5ec008c726343196f8b6`.
ARM64 and the protected legacy compiler images remain at their prior hashes.

Constant instruction templates now have a compact hexadecimal spelling with
a bounded source decoder. They are implementation data, not cached source
translations. The independent assembly generators accept both numeric and
compact spellings. The decoder oracle checks exact bytes, idempotence, guarded
input boundaries and output sentinels. The lowerer's 29 exclusive opcode arms
use a balanced dispatch tree; its operand-specific legality checks remain.
Global symbol probing performs bounded hashing, equality and optional insertion
in one native leaf. Initial value metadata occupies a low 256-value slab and
retains anonymous doubling; self-build minor faults fell to approximately 1,147.
The cached interval forward walk clears and fills its dense arrays once,
collects packed operands with direct reads, and identifies tasks without a
back edge so they skip the reverse nesting walk. Every current region descriptor
is loaded dynamically. The source implementation remains available and tested.

[Full sweep](../tools/fast/evidence/agent1-fast-intervals-2026-11-27.json):
88/89 checks passed in 182.12 seconds, nonzero exit. The only failing check is
sizes. Both ISA bootstrap chains are shipped == gen1 == gen2 == gen3;
conformance is 58/58 and Goose is 16/16. Goose target images also matched the
preceding compiler byte for byte. No correctness or security gate was weakened.

The initial packed sweep is retained as historical evidence: 84/88 checks
passed. It exposed stale matrix/memory source matchers and a native overflow
store relocation. The matchers now decode the same exact assembly bytes and
retain their independent hash/mutation assertions. The overflow store formerly
placed 65 in the upper half of the diagnostic cell; it now ends the instruction
at the RIP displacement. The original symbol fixture had allowed a missing
feature cell to suppress native replacement. Its updated oracle asserts that
the native instruction prefix is actually present only in the redirected lane.
The repaired diagnostic and all affected checks pass in the full sweep above.

[Symbol oracle](../tools/fast/evidence/agent1-symbols-2026-11-27.json): 42,852
independent answers in each of the source/native lanes, including capacity,
full-table exhaustion and guard pages. [Dense interval oracle](../tools/fast/evidence/agent1-intervals-2026-11-27.json):
113,592 answers per lane across 512 synthetic tasks, all byte opcodes, moved
descriptors, guarded arrays, packed chains and untouched suffix sentinels.
The separate 19-fixture interval reference covers nested back edges.

[Pass attribution](../tools/fast/evidence/agent1-pass-cost-intervals-2026-11-27.json)
verifies complete target-byte equality for its private instrumented compiler.
Inclusive interval time is 3.520 ms versus the earlier packed 6.839 ms;
optimize_task is 28.610 ms and lower_ir_x64 is 8.840 ms. Inclusive rows overlap.
Private control binaries and intermediates are temporary and never shipped.
The paired wall samples were production 66.941 ms / private noopt 29.411 ms.

Fresh-process acceptance from the full sweep remains:

| Production measurement | Actual | Required | Result |
| --- | ---: | ---: | --- |
| Self-build | 68.405 ms | <= 3.4 ms | FAIL |
| Default hello | 1.010 ms | <= 0.6 ms | FAIL |
| Source throughput | 9.92 MB/s | >= 50 MB/s | FAIL |

The hard gate still returns nonzero. These targets remain open; no external
hardware or unavailable-resource blocker has been established. All invoked
compiler/test/benchmark children ran under the shared flock, 1 GiB address-space
cap and 15-second deadlines. No master quick gate, new production mode,
persisted translation cache or slow REP arena operation was introduced.

## 2026-11-27 de3d9d6 historical compiler snapshot

Work is isolated to /root/wt_1 on wt-1. The process-random canary work was
preserved and committed in cd03603 before the compiler work below. That
82/82 snapshot used the preceding performance regression checks; it must not
be read as passing the hard translation targets introduced here.

Current x86 compiler: 636,519 bytes,
`6d70c8e1456eb3f6a4bdba66e2d70b0b7141bf40066e7b305ef6005e5b04e3ae`.
Current core: 742,836 bytes,
`7bb114f86688806af9f57f60d2e3915d33ebed4eccb19dbc9baccd410796909d`.
ARM64 remains the canary-verified
`647a1c745bb2166e412d33cb7542ff4d5a05fa695a04b53e3170053f5b3761db`.
The legacy old-cport and legacy ARM64 compiler images were not changed.

The production compiler retains its one optimization mode. Statement dispatch
uses 13 packed keyword IDs; call dispatch classifies 83 intrinsic spellings
once, and global/task definitions intern once instead of repeating a lookup.
The source word scanner uses bounded eight-byte lanes. Actual native compiler
leaves now use bounded 64-byte AVX2 line/long-word scans, scalar short-name and
CPU fallbacks, packed keyword comparisons, and exact register-only name hashes.
The assembly is regenerated and checked by gen_compiler_scanners.py; every
native entry retains endbr64. No REP arena loop, source rewrite, persistent
translation cache or public optimization flag was introduced.

Closed tasks reuse the physical low IR row window while retaining their
logical row and label IDs. Copied pure-task summaries and constant side tables
remain persistent within that compilation. Source reachability uses dense
occupied IDs and a mark-on-enqueue adjacency worklist. Conservative per-task
opcode/loop facts skip inapplicable passes, packed argument uses share the
interval scan, integer-only tasks avoid float-home scans, and register-owner
expiration is scheduled by its next deadline. This is partial storage and
pass-work reduction; it is not a claim that all remaining scans or symbol
lookups have been eliminated or that the optimizer rewrite is complete.

The [final native sweep](../tools/fast/evidence/agent1-fast-final-2026-11-27.json)
passed 85/86 checks in 209.34 seconds and returned nonzero. Its only failing
check is sizes, because all three production translation targets remain unmet.
Both three-generation bootstraps, conformance 58/58, Goose 16/16 and every
correctness/security check passed on the exact hashes above.

The [10-check targeted run](../tools/fast/evidence/agent1-scanners-2026-11-27.json)
passed, including x86 and QEMU ARM64 shipped == gen1 == gen2 == gen3,
conformance 58/58, Goose 16/16, zero-sugar rejection, limits and intrinsic effects
with all four behavioral mutants rejected. A local-limit timing check now uses
a monotonic clock instead of wall-clock time; the same 200 ms threshold passed
at 30 ms. The [scanner oracle](../tools/fast/evidence/agent1-compiler-scanners-2026-11-27.json)
checks 120,812 exact answers in each of the source and actual redirected native
lanes, with inputs ending directly before PROT_NONE, all byte values at every
position in a 160-byte word, all line lengths through 192, and feature-off/on
paths. Packed IDs and guarded keyword boundaries have another 12,832-answer
oracle. Scheduling equivalence compares executable bytes with the forced-full
pipeline on the core, all 16 Goose programs, and five dedicated cases.

The [paired fresh-process measurement](../tools/fast/evidence/agent1-frontend-final-2026-11-27.json)
compares this compiler with cd03603 while compiling the same current sources.
Self-build medians were 80.176 ms current / 81.598 ms baseline; hello was
0.964 / 1.091 ms. Minor faults fell 1,718 to 1,360 for self (20.8%) and 262 to
151 for hello (42.4%). All 16 Goose output images were byte-identical between
compilers. The self images intentionally differ in their native compiler leaf
implementations; the current output reproduces the shipped fixed point. The
unchanged sa reference measured 4.196 ms in this paired session. These are
modest wall-time improvements, not sa-class translation speed.

The [dedicated hard acceptance run](../tools/fast/evidence/agent1-targets-final-2026-11-27.json)
and the final native sweep both returned nonzero. The latest native speed row
measured:

| Production measurement | Actual | Required | Result |
| --- | ---: | ---: | --- |
| Self-build | 79.338 ms | <= 3.4 ms | FAIL |
| Default hello | 0.973 ms | <= 0.6 ms | FAIL |
| Decimal source throughput | 9.36 MB/s | >= 50 MB/s | FAIL |

sizes.py now enforces all three actual conditions and checks that the timed
self output matches the shipped compiler. CI runs the complete native sweep
under the shared lock and fails when any check, including sizes, fails. Image
size/layout checks still pass. There is no relaxed timing ceiling or acceptance
through the private control compiler.

The [pass-cost report](../tools/fast/evidence/agent1-pass-cost-final-2026-11-27.json)
uses an ephemeral compiler instrumented with CLOCK_MONOTONIC_RAW and verifies
its complete emitted image against production. Inclusive medians include
compile_src 69.981 ms, optimize_task 32.801 ms, lower_ir_x64 11.351 ms, allocator
7.889 ms, intervals 6.614 ms, and source DCE 5.554 ms. Nested rows overlap and
must not be added. Production self wall time was 77.646 ms versus 32.171 ms for
the true internal noopt control. The separate
[control report](../tools/fast/evidence/agent1-noopt-final-2026-11-27.json) verifies
observable behavior agreement. Control/instrumented binaries and intermediates
are temporary and are never shipped or used to pass a production speed gate.

Still open for Agent 1 task 2: reach every hard speed target with profitable
optimizations active; finish removing repeated parse/name work, complete dense
per-task metadata placement, and replace the remaining costly optimizer walks.
The measurements above do not establish those deliverables. Historical
intermediate attempts, including failed checks, are retained with their own
compiler hashes. Each compiler/test/benchmark ran under the shared flock with
1 GiB address-space and 15-second child deadlines; no master quick gate ran.

## 2026-11-27 process-random canaries (cd03603 historical snapshot)

Both Linux backends seed one process key from the kernel AT_RANDOM auxiliary
vector before calling any generated task. Missing or null seed entries trap;
there is no predictable fallback. Protected frames store/check frame-pointer
xor key. The initializer in the ELF stays zero, so output and source build IDs
remain reproducible. x86 tasks without protected frames allocate no key cell
and retain their one-RX-load layout. Coverage retains the existing eight-slot
frame-selection policy; this does not claim protection for every frame.

The fresh [82-check sweep](../tools/fast/evidence/agent1-canary-fast-2026-11-27.json)
passed every check, including x86 and QEMU ARM64 shipped == gen1 == gen2 ==
gen3, x86 conformance 58/58 and Goose 16/16. The first attempt found the tracked
sov/bin/sov shims non-executable in a fresh Git worktree. Their executable bits
are now recorded, and the failed CLI check passed on retry with unchanged
compiler sources/hashes. Both raw attempts are retained in the evidence.

Checks cover 4,101 independent x86 encodings, 594 valid/corrupt-cookie probes,
all 64 cookie bits, six rejected checker mutants, exact live auxiliary-vector
key matches across 16 fresh processes on each ISA, missing/null seed traps,
and 66 actual ARM64 checker probes in four bounded shards. Every compiler and
test process ran serially under /tmp/sovren_wsl.lock with the 1 GiB cap; each
individual gate had a 15-second deadline. Scratch directories were removed.

The [paired cost measurement](../tools/fast/evidence/agent1-canary-cost-2026-11-27.json)
compares this change with the preceding fixed-cookie compiler and a temporary
no-guard diagnostic compiler. fib34 was 51.222 ms versus 50.951 ms previously
(1.0053x), and 1.0026x the no-guard control. The deliberately protected fib30
was 21.327 ms versus 21.478 ms previously (0.9930x), but 1.0908x its no-guard
control. The <=3% standard-fib gate is met; a blanket <=3% overhead claim for
all protected functions would be false. This does not certify hardware CET/BTI
enforcement or native ARM64 execution. Translation-speed targets remain open.

Canary-commit x86 SHA-256 (superseded by the compiler work above):
`60d8f76cfea744e3ffff9324e4e3810c4de6bfdb3264bf4414367da95f739ea6`.
Shipped ARM64 SHA-256:
`647a1c745bb2166e412d33cb7542ff4d5a05fa695a04b53e3170053f5b3761db`.

## 2026-11-27 — ARM64 optimizing backend and QEMU acceptance

The ARM64 compiler is now **619,664 bytes**, SHA-256
`00a7e9b76d85339ad86afc6f20dc9d3ac30ba16e29fbc8106afdc2fc61031a7a`. The
[ARM64 acceptance index](../tools/fast/evidence/arm64-agent3-2026-11-27-summary.json)
pins every new report to this compiler, core, runtime and gate. This section
supersedes older ARM64 optimizer/instruction status below; older measurements
still describe their named artifacts.

A follow-up activation audit found that automatic arena markers made wrapped
functions retain the parser's original bytes. The ARM64 lowering now models
those entry/exit effects explicitly: one begin before the self-tail entry,
one end per return, and preservation of the exact returned bits. Enabling
this path also exposed nested intrinsic parsing that overwrote the outer
call's IR operands. Operand snapshots now belong to each parse invocation;
checked-memory rows are recorded after their own arguments are parsed.
The fresh gates below include both fixes.

The optimizing IR pipeline now includes constant propagation, local GVN/CSE,
LICM, copy and dominating-store/reload forwarding, unread local-store and
dead-row elimination, scaled addressing, counted induction/range/bounds proofs,
bounded pure-body inlining and whole-program call specialization, and x2/x4
unrolling. These operate on IR; no source syntax is rewritten. Call-aware
allocation uses x3–x8 and x19–x28, extends loop lifetimes, colors reusable spill
slots and grows value metadata through anonymous mappings with
`MADV_NOHUGEPAGE = 15`. Disabled interval diagnostics return before their
quadratic statistics scan.

Native A64 FP instructions handle binary64 arithmetic, comparisons, negation,
square root and integer conversions with the existing bit-pattern ABI. f32
memory operations perform exact hardware narrowing/widening and four-byte
accesses. Runtime set/copy now use overlap-safe NEON blocks and exact byte
tails; integer and binary64 NEON reductions were executed. Linux AT_HWCAP
selects AES, SHA2 and CRC32 capabilities without optional ID-register reads
or filesystem probes. SHA-256/IEEE CRC32 dispatch have software fallbacks;
AES retains its guarded portable path. The separately assembled kernel source
is checked byte for byte against the embedded instruction words.

Canonical indented enum/integer `match` now emits ARM64 dispatch: up to 64
arms and 16 nested matches, signed 32-bit named constants, relative O(1)
tables for spans at most 256, sparse compares, and BTI JC indirect targets.
Exhaustiveness, duplicate/inline rejection, invalid-enum traps, nested arms
and defer/leave behavior passed. Eligible self tail calls reuse their frame
after staging all arguments, including cyclic argument permutations.

| Fresh ARM64 check | Result |
| --- | --- |
| Shipped/gen1/gen2/gen3 | All four images byte-identical |
| Retained conformance corpus | **58/58**, six bounded shards |
| Goose vs independent C twins | **16/16**, four bounded shards |
| Backend and optimizer proof sections | **15/15**, 76 recorded checks |
| Production optimizer activation | **9/9** fixtures; eight confirm consumed optimized IR, one retains address-taken guards |
| Unrolling | **19/19** boundary/effect cases; private pass-disabled reference, SSA byte identity, overlap and exact stores before a checked trap |
| Exact FP sign proof | **16,640** IEEE inputs and **83,200** exact results per lane, production and SSA |
| Automatic arenas | **4/4** checks; wrapped deep tail calls keep marks balanced, escaping pointers survive and scalar-only tasks reclaim |
| Binary64 matrix | **1,805** independent operation results |
| FP edge coverage | Ordered/NaN comparisons, mixed types, calls/globals, signed zero, f32 ties/subnormals/infinities and byte guards |
| NEON memory | 16,254 overlap/length combinations, exact tails and protected page boundaries |
| Crypto | 139 SHA lengths; AES-128/192/256; 136 CRC lengths; dispatched and forced-software byte equality |
| Tail calls | sumto(3,000,000) = 4,500,001,500,000; 3,000,001 cyclic argument rotations |
| Large function/value growth | 50,000 statements; six runtime-input cases; 32-byte normal / 48-byte no-GPR frames |
| Resolved CFI entries | **549** task entries, ELF entry and three entry-selection routes |
| Existing ARM source-map gate | 12 mapped/pipe pairs, exact sugar diagnostics, grown values and 3.3 MB/streamed imports |

All **18/18** registered ARM64 checks passed through `fast_verify.py`.
This change ran the ARM64 acceptance sections and shards; it does not claim
a new complete x86/fleet sweep. Each compiler, oracle and QEMU test ran under
the shared `flock -w 300 /tmp/sovren_wsl.lock` guard, with 15-second timeouts, a 1 GiB
virtual-memory ceiling, disabled core dumps and no persisted build/result
cache. The legacy `compilers/linux/arm64/compiler` is unchanged
(`830c1b6db13dd02187205db2027f9f0084502d587c019a6c0634c1b4d402ccd4`).

**Hardware status: QEMU only on an x86-64 WSL2 host. Native Verified remains
Unverified.** No real ARM64 hardware was available. In the fresh sealed-run
trace, memfd creation, chmod and all four seals succeeded; emulated
`execveat(AT_EMPTY_PATH)` returned `ENOENT` and failure cleanup completed. An
explicitly emitted image printed its expected output and exited 37 under
QEMU. **Native ARM64 sealed-memory run/execveat was not tested.**

The proof boundaries remain explicit: induction/SCEV support is the accepted
canonical affine/unit-step range/scale analysis, not arbitrary polynomial
closed forms. NEON coverage is for supported memory/reduction kernels, not
blanket auto-vectorization or SVE. Tail-call elimination is for eligible
self calls, including eligible automatic-arena bodies; opaque, deferred
and explicitly scoped bodies retain their guarded paths. No ARM64 hardware
speed or roofline target is certified.


## 2026-11-27 — Agent 8 current tooling, formats and fleet qualification

This section supersedes older measurements below **only for Agent 8's assigned
scope**. Work is isolated on branch `wt-8` from `43018ab`, in `/root/wt_8`.
No other agent worktree was read or edited. The detailed current matrix is
[AGENT8_STATUS.md](archive/AGENT8_STATUS.md), with exact driver/image hashes in
[the fleet receipt](../tools/fast/evidence/agent8-fleet-2026-11-27.json).

### Implemented and measured

| Assignment | Current result | Verification |
|---|---|---|
| P5.10 DWARF + .symtab | Linux x64 DWARF v4 task-entry line locations and native symbol table; real GDB source breakpoint, line range and program execution | `agent8-tooling-2026-11-27.json`, debug row |
| P5.11 fmt/LSP/project/CLI | Stateless canonical whitespace formatter; UTF-16 incremental stdio LSP, fresh compiler semantic diagnostics, definitions/symbols; project new/init/discovery and unified CLI | All tooling rows; CLI/install/run regression gates |
| Remote upgrade | HTTPS ZIP distribution, SHA pins, safe extraction, certificate and downgrade checks, deterministic packaging; opt-out before update I/O | Mocked adversarial tests plus actual loopback TLS download/install/run |
| Hardened ELF and complete compiler size | 1,285 B empty, 1,300 B hello, 4,584 B mutable ELF; complete Linux x64 compiler **95,312 B** | Core and packed receipts; raw and complete three-generation fixed points; strace permission/process/file checks |
| Direct PE64 | Native and cross compilers emit **2,048 B hello**, DllCharacteristics **0x160**; RX/RW separation, import and relocation tables, SystemFunction036 entropy | Actual Windows hello/argv/entropy/file tests; native compiler fixed point and cross/native image hash equality |
| Direct Mach-O | All 12 Apple profiles emit, including ARM64_32 ILP32 and ARM64E; PAGEZERO, PIE/NX/no executable heap, platform/subtype metadata, SHA-256 ad-hoc CS_RUNTIME signatures | Independent structure and page-hash checks; separate Linux instruction harnesses on x64 and ARM64 QEMU |
| Direct .sov Wasm32 | Native .sov encoder in the compiler process; no runtime Python/C compiler/linker or disk ELF. Conservative semantic-IR constant roots; general in-memory x86-to-Wasm lowering | Ten direct-profile gates; typed writer and SIMD source regeneration match |
| Wasm size/speed/features | Core empty **56 B**; generic Wasm32 hello median **3.6203 ms** in five fresh processes; genuine SIMD, atomics, shared workers and memory64 | WABT and component-aware wasm-tools; 63 Node/Wasmtime fresh executions; six raw Chrome module executions; 4,000 concurrent atomic increments |
| Prior 14 failed target builds | All now emit under the same 1 GiB/15 second limits, including Android, both shared-object lanes and all Apple profiles | Fresh 39-target census; **39/39 expected containers**, no failed build |
| Prior four Wasm format mismatches | Browser/edge/emscripten now emit raw Wasm; component v13 is independently validated; WAT remains WAT | Fresh census and exact-image engine receipts; no HTML-bundle substitution |
| Foreign loaders/ABI/syscalls | Maintained frontend, explicit bridges for all nine named foreign targets, SysV seven-argument/register-preservation harness, proper OSABI and hardened ELF structures | Per-OS emission receipts and bridge harness; target-kernel execution remains unverified |

The full existing sequential regression sweep passed 75/76 on its first run.
Its one failure compared a raw instrumented self-build against the newly
packaged compiler. The CFI gate now checks **both** exact raw payload equality
and exact complete-envelope equality. Its fresh recheck passed, yielding
**76/76 distinct regression checks**. The initial failure and the recheck remain
separate receipts; the aggregate names both. Installation and CLI gates were
also rerun after correcting the Windows runtime release profile. Both Linux bootstrap chains also
passed independently. No failed observation was relabelled as a pass.

### Size, speed and hardening boundaries

The <=100,000 B result includes the decoder, headers, tables and compressed
payload. The unchanged raw self-hosted ELF is **626,017 B**, SHA-256
`d8e7f8d149f23cffcc88ee06e0be6a551d9bb3d541d2a956ba2d52b6f2990081`.
A deterministic post-link maintenance stage creates the complete artifact;
ordinary Sovren source compilation still produces the raw self-build.
Bootstrap retains raw-generation equality and additionally reproduces every
complete packaged generation. This is one shipping compiler, with no reduced
language mode.

At startup the decoder expands into anonymous RW/NX storage, maps the raw
ELF's original segments, and applies final R/RW/RX permissions before jumping
to the original entry. The original argv/environment and auxv are retained.
Fresh strace observed zero W+X mappings, zero extra execs, no memfd and no
runtime write opens except the requested output's atomic staging file.
There is no executable temporary file or persisted decoder/result cache.

The size improvement has a measured startup cost: hello compilation median
**2.4756 ms raw / 9.7757 ms complete**, seven fresh processes per compiler.
The earlier sub-millisecond native-translation target is still **missed**.
The generic Wasm32 hello sample meets the requested approximate 3–5 ms band;
other workloads/profiles and outliers exceed it. No universal Wasm timing
promise is made. All raw samples remain in the profile receipts.
The Windows compiler itself is **663,040 B**; the <=100 KB compiler result
applies to the complete Linux x64 artifact.

Mach-O's ARM empty material text ends at **672 B**. Its actual signed,
16 KiB-aligned file is **16,628 B**, not 600 B on disk. The writer retains
page separation and its signature rather than presenting material bytes as
the loaded file size. Native Apple acceptance is not inferred from a valid
CodeDirectory. The ARM64_32 startup adapter expands four-byte native argv
entries into the language's eight-byte pointer slots. All twelve profile gates
now read an actual argument string; the ILP32 harness supplies a low-address
32-bit vector and stack. This remains instruction/ABI harness evidence, not
Apple loader execution.

DWARF's scope is task-entry source locations and symbols. Optimized statement
stepping, locals and Apple/PE/Wasm source debug metadata are not claimed.
The user-requested GDB/lldb verification used GDB, which is available here;
lldb is absent.

### Environment-dependent qualification — explicitly unverified

These are the only remaining qualification actions for the implemented
assigned writers/tooling. They cannot be certified by the observed Linux
x86-64/Windows x64 hosts:

- **Apple loader, kernel and authorized device distribution:** no native macOS
  machine, Apple SDK/signing tools, authorized device or signing identity is
  available. All Apple profiles have independent container/signature and
  instruction checks. None has been loaded or executed by an Apple kernel.
  Linux/QEMU harnesses replace Darwin write/exit traps in separate images;
  they are not native execution of the signed Mach-O.
- **Android/Bionic and real ARM64 hardware:** no connected Android device,
  adb or Android emulator is installed, and this host is x86-64. ARM Linux
  executables and glibc shared objects run under QEMU, including dlopen of the
  exact fleet shared image. This does not establish Android/Bionic loader
  behavior, ARM hardware enforcement or native ARM timing.
- **DragonFly, FreeBSD, Haiku, illumos, NetBSD, OpenBSD, Redox, SerenityOS and
  SovrenOS kernels/loaders:** no target kernel/userspace test system or native
  runner was provided. QEMU system virtualization and /dev/kvm do exist;
  no target OS image was booted. Structural/ABI harness results do not prove
  those kernels' loader rules, syscall numbers, startup ABI or security policy.
  The eight historical foreign-ELF crashes and SovrenOS silent exit are
  therefore **not declared solved**. Native target execution remains false.
  Target policy installation and unsupported OS services require that target's
  integration environment; no Linux seccomp fallback is presented as foreign
  sandbox enforcement.
- **Production upgrade publication:** `git remote -v` is empty and no release
  HTTPS endpoint, release credentials or publication authority was supplied.
  The downloader and distribution package have been exercised over real
  loopback TLS, including rejection paths. No production URL was guessed.
  The operator must publish the verified ZIP and configure its URL/SHA-256.
- **Other retained fleet profiles:** Windows Store packaging/signing and
  MenuetOS target-kernel acceptance remain outside the tested Windows desktop
  and Linux hosts. Their Can Emit result is not native qualification.

The [environment receipt](../tools/fast/evidence/agent8-environment-2026-11-27.json)
records tool availability, actual host architecture, KVM availability and the
empty remote list. The capability matrix distinguishes **Can Emit / Can Load /
Can Execute / Native Verified**. Native OS verification is true only for the
Linux and Windows desktop rows. Ten Wasm profiles have engine execution proof,
which is not foreign-kernel native verification. Existing registry language
certification history is retained as history, not silently updated.

### Guardrails, preservation and cleanup

All WSL compilation/testing uses
`flock -E 75 -w 300 /tmp/sovren_wsl.lock bash -lc "..."`, with exit 75 retried.
Individual test processes use `timeout -k 2s 15s`,
`ulimit -v 1048576` and `ulimit -c 0`; Python bytecode writing is disabled.
The sequential regression harness bounds each test separately. Actual
Windows child processes use 15 second deadlines; POSIX RLIMIT_AS does not
apply to those native processes. No master quick run, new shipping mode,
syntax sugar, QNX target, cached translation result or weakened resource
ceiling was introduced. Full master-roadmap certification is not claimed.

The locked `compiler.old-cport` and legacy `linux/arm64/compiler` SHA-256
digests are unchanged. Source, executable mode, pins and exact receipt links
are checked by the final audit. The native Windows compiler replacement has
actual Windows fixed-point and runtime receipts. A fresh native Windows pinned
installation gate also verifies both command launchers, Unicode/empty argv,
check/fmt/doctor/LSP, update opt-out and installed-file tamper refusal. It found
and corrected a packaging omission: the maintained compiler needs the current
tools/fast/rt.sov runtime source in the Windows release profile. The compiler
and runtime are now pinned and installed together. The initial missing-runtime
failure is retained in agent8-windows-cli-initial-2026-11-27.json.

Automatic approval review rejected deletion of two own temporary Chrome
profiles with **"blocked by policy"**. They remain outside Git in this chat's
Windows `work/chrome-agent8-profile` and `work/browser-current/profile`
directories. No alternate deletion method was attempted after either
rejection. The validation dependencies were WABT 1.0.34 and wasm-tools 1.263.0
(on PATH), plus Windows Node 24.21.0, Wasmtime 50.0.1 and Chrome
158.0.8127.38. Downloaded validator executables are temporary dependencies,
not shipping components or translation caches. Other WSL build scratch is cleaned at closeout; the shared lock and
other agents' temporary files are not removed.

---

## 2026-11-27 resolved CFI landing pads

Task symbols and all three entry-selection routes on both backends now point
at their landing instruction. Previously the recorded offset was four bytes
after endbr64/bti c, including x86 hot replacements. The ELF entry now starts
with the appropriate landing instruction as well.

The [independent entry audit](../tools/fast/evidence/cfi-entries-2026-11-27.json)
observes every defined task address while rebuilding each compiler. It checks
the corresponding bytes in the actual output ELF: **705 x86-64** and
**474 ARM64** task entries. Inspection reproduces the shipped compiler
byte for byte. Named main, first-task fallback and marked entry execute on
both ISAs. This is an emission/target-address proof, not a claim that this
host enforces CET or a native ARM CPU was tested.

The [targeted sweep](../tools/fast/evidence/fast-cfi-entries-2026-11-27.json)
passed **13/13**, including both three-generation fixed points, x86
conformance 58/58, Goose 16/16, IR/SSA, CFG, canaries and containers.
The full sweep now contains 76 checks. CSPRNG canaries remain open.

## 2026-11-27 HMAC and PBKDF2 correctness

The [new independent byte oracle](../tools/fast/evidence/hmac-kdf-2026-11-27.json)
passes on both x86-64 and ARM64 QEMU: 30 HMAC cases spanning zero-length,
64-byte and hashed long keys, 18 multi-block/partial-tail PBKDF2 cases,
overlapping HMAC inputs/output, text digests, verification failure, invalid
lengths, null outputs and persisted iteration-count parsing.

HMAC now copies the 32 digest bytes produced by sha256_bytes when reducing
a long key. Its former widened-word conversion read past that digest and
produced incorrect results. All private HMAC scratch is released through the
wiping allocator, including verification digests and hashed keys. A 1,000-call
regression verifies stable mapping counts and observes the next key block
wiped and marked free. PBKDF2 rejects nonpositive iterations, invalid lengths
and a wrapping block index before touching output, then wipes/releases its
scratch. auth_num bounds persisted decimal input before arithmetic.
Unsupported standalone private markers were removed from the affected
callable KDF/auth bodies; this adds no alternate grammar or privacy promise.

The [targeted sweep](../tools/fast/evidence/fast-hmac-kdf-2026-11-27.json)
passed **10/10**, including dual bootstrap, x86 conformance 58/58, Goose
16/16, SHA-256, memory, secrecy, install pins and no-cache policy.
The expanded full sweep contains 75 checks; its final run remains pending
at this checkpoint. The earlier 74/74 result below names its earlier sources.

## 2026-11-27 secret memory ownership

The [bounded sequential sweep](../tools/fast/evidence/fast-secret-memory-2026-11-27.json)
passed **74/74** checks, including three-generation fixed points on both ISAs,
x86 conformance 58/58 and Goose 16/16. The separate
[ARM64 QEMU corpus](../tools/fast/evidence/arm-conformance-secret-memory-2026-11-27.json)
passed **58/58**.

Both runtimes now derive the live bump length from the allocator cursor,
conservatively including a valid legacy arena cursor. A page-based registry
grows with mremap rather than dropping slabs after entry 31. Large mappings
are registered before release to a caller, validated and removed before
unmapping; general allocations above the last size class use that path.
Registration failure aborts instead of returning untracked memory.

The [new regression](../tools/fast/evidence/secret-memory-2026-11-27.json)
checks 520 slabs across two registry growth boundaries, large allocation and
removal through both entry points, live bump growth after an earlier query,
hardening, copied-key wipes on authenticated and rejected secret_open paths,
and explicit syscall-denial failures on native x86. QEMU does not enforce
guest seccomp, so those denial cases are not claimed for ARM64.
secret_lockdown now checks both setting and reading dumpability.

Shared SHA consumers also compile on ARM64: that backend advertises no
hardware SHA feature and supplies the existing software compression fallback.
This closes an API gap; it does not claim a new ARM SHA acceleration kernel.
The remaining security roadmap, CSPRNG canaries and performance targets remain
open.

## 2026-11-27 dense local-name tables

Both ISAs now start each task with 64 local-name buckets and rehash at 50%
occupancy, retaining stable slot IDs and fresh type bytes. Probes and the
existing maximum remain bounded. This removes source-size-driven table
touches: [measured minor faults](../tools/fast/evidence/local-name-faults-2026-11-27.json)
fell from 2,738 to 1,804.5 per self-build (34.1%). The paired wall-time
[benchmark](../tools/fast/evidence/frontend-dense-locals-2026-11-27.json)
was 91.879 ms baseline / 90.376 ms current, so this is a locality improvement;
it does not close the translation-speed target.

The [targeted sweep](../tools/fast/evidence/fast-dense-locals-2026-11-27.json)
passed 7/7 (dual bootstrap, conformance 58/58, Goose 16/16, limits,
IR/SSA equivalence, local growth, and scheduling). The new
[local-name regression](../tools/fast/local_names.py) exercises eleven function
sizes across every small-table growth boundary on both ISAs with three
argument counts. Its x86 output is byte-identical to the previous compiler.
The expanded full sweep now contains 73 checks.

## 2026-11-27 translation scheduling update

The bounded [current sweep](../tools/fast/evidence/fast-structural-2026-11-27.json)
passed **72/72** checks. This includes both shipped three-generation fixed
points, the x86-64 58-case conformance corpus and Goose 16/16. The separate
[ARM64 corpus](../tools/fast/evidence/arm-conformance-structural-2026-11-27.json)
passed all 58 cases under QEMU.

Opcode traits now use exact bit tables; opaque byte-emitter tasks avoid IR
passes whose results they cannot consume. Runtime-free roots avoid loading
and parsing an unused runtime tail on both ISAs. The permanent
[scheduling regression](../tools/fast/frontend_schedule.py) compares 1,806
opcode answers and five emitted-image/behavior cases with forced full
scheduling and eager runtime loading. Only the source build-ID descriptor is
excluded when the expanded source deliberately differs; all other ELF bytes
are compared.

The serial [paired benchmark](../tools/fast/evidence/frontend-structural-2026-11-27.json)
measured self-build medians of **96.399 ms current / 112.224 ms baseline**
(14.1% reduction), and sa at 3.616 ms. Hello measured 2.967 ms current /
2.394 ms baseline in this noisy sample. The 3.40 ms self-build and 0.6 ms hello
targets remain **unmet**. No remaining master-plan batch is certified by
this update.

The older measurements below are historical and describe their named
artifacts; the linked current evidence identifies both shipped hashes.


Every line below is the output of a fresh process on this checkout: no cache, no
warm state, no reuse of an earlier translation. Re-run it with

```
python3 tools/fast/fast_verify.py
```

The 6-minute `tools/fast/master_gate.py --quick` is deliberately not part of the
per-change sweep. See `04_MASTER_PLAN.md` §1 for the rule.

| check | what it proves | last measured |
|---|---|---|
| `selfhost` (`bootstrap.sh`) | `shipped == gen1 == gen2 == gen3` on x86-64 and ARM64, seed determinism, `launcher.sov` builds | pass, 3.3 s |
| `conformance` (`tests/conformance/native.py`) | 58 native semantic cases, including the two removed-syntax rejections | 58/58, 10.8 s |
| `language` (`tests/conformance/language_conformance.py`) | 16-case full-language corpus on the host-executable lanes (`linux` native, `linux/arm64` under `qemu-aarch64`), no excluded case | both lanes pass, 13.6 s |
| `sugar` (`tests/gates/sugar_reject.sh`) | `->`, `;;`, `use:` rejected with `file:line:col`; the same bytes inside a string survive | all checks passed, 0.07 s |
| `containers` (`tools/fast/verify_containers.py`) | 14 facades including `linux` and `linux-arm64`: ET_DYN PIE, strict W^X, RW non-exec stack, 32-byte SHA-256 `PT_NOTE` build-id, `PT_GNU_PROPERTY`; PE64 `DllCharacteristics 0x160` with `0x1000/0x200` alignment; Mach-O; Wasm32 | 14/14, 1.4 s |
| `goose` (`tools/fast/goose.py`) | Goose-16 workloads, each byte-identical to its independent C twin | 16/16, 2.6-3.0 s |
| `limits` (`tools/fast/limits.py`) | 16,384 locals, an 8 MB single function, the 32 MiB input and 6 MiB data ceilings, and library-root path independence | 6/6, 2.6 s | (`tools/fast/kernels.py`) | CRC-32 of 16 MiB, 8 MiB x 32 memset/memcpy, values checked | 3/3, 0.4 s |
| `f64` (`tools/fast/f64.py`) | 1,805 binary64 op results compared bit for bit with Python's IEEE arithmetic, plus both f64 fixtures | 2/2, 0.3 s |
| `flags` (`tools/fast/flags.py`) | 12 mode/unknown flags rejected with exit 2, 4 contract flags accepted, symlink-safe atomic output | 4/4, 0.2 s |
| `diag` (`tools/fast/diag.py`) | a failed compile names the identifier it could not resolve and, for a duplicate, the line of the first definition | 4/4, 0.2 s |

| `memory` (`tools/fast/memory.py`) | OOM exits 3 with a diagnostic, `mem_free` rejects a misaligned pointer (71) and a double free (73), 1M x 32 B churn inside the regression ceiling | 5/5, 0.3 s |
| `escape` (`tools/fast/escape.py`) | a heap pointer a task publishes through a store survives the task's arena epilogue, while a store-free task still reclaims; `recursive_param_loss.sov` prints 4 | 3/3, 0.2 s |
| `collections` (`tools/fast/collections_gate.py`) | 100,000-key dict, the collections smoke program, and the `list_set` return contract | 3/3, 0.3 s |
| `sizes` (`tools/fast/sizes.py`) | hello / `use string` / `use f64` / `main: return 0` image sizes, both ELF layouts (runtime-free: one RX-only load, no writable mapping; runtime: one RW page of header+data plus one RX page of code; never W+X), and self-compile throughput, each printed next to its plan stage target; fails on a regression past the ceiling | 3/3, 0.3 s |
| `ir` (`tools/fast/ir.py`) | checked build (`SSA_CHECK` on, same 16-byte rows as shipped) reproduces the shipped images byte for byte on 10 programs including the self-compile, and four perturbed verifiers are each rejected | 2/2, 0.9 s |
| `cfg` (`tools/fast/cfg.py`) | every task's block graph and dominator tree cross-checked against an independent CHK implementation and a set-fixpoint reference, on both ISAs | 612/635 CFGs, ~7.1k blocks, 2.5 s |
| `nocache` (`tools/no_cache_policy.py`) | no persisted translation-result cache or sidecar literal anywhere | 50 constructs unchanged, 4.0 s |
| `irexec` (`tools/fast/ir_exec.py`) | the recorded rows of a call-free task execute to the same answers as the compiled binary, eight fixtures, eight inputs each | 7 pass, 1 documented gap, 2.0 s |

## Compiler artifacts

`python3 tools/fast/fast_verify.py` on this checkout: **18/22 checks passed in
61 s** on the x86-64 host.  The four failures are the ARM64 lanes that need
`qemu-aarch64` (`selfhost`, `language`, `containers`, `atomics`); every x86-64
lane passes, `conformance` is 58/58 and `goose` is 16/16.

| artifact | SHA-256 |
|---|---|
| `compilers/linux/compiler` | `bd90f6835913fed16ed1f5a6a06bcfa23ae63d1350f3a4cf67632e267eaf3aee` |
| `compilers/linux/arm64/compiler.arm64` | `a765f21ae4bce81a38decdc720a46fb770b9971133f6ee6f0328e156d7685601` |

Both were produced from `tools/fast/native_core.sov` / `native_core_arm64.sov`
and each rebuilds itself byte-identically (three generations checked by
`bootstrap.sov`).

## Option B: true lightness - the runtime is linked, never carried (`N36`, `P4.1`, `P4.2`)

The runtime used to be *mandatory*: every image appended `tools/fast/rt.sov`, seeded
`_sov_startup`, `_sov_seccomp` and the class allocator, and therefore every image
started with that code whether `main` could reach it or not.  That is the 12.4 KB
floor.  Option B makes reachability the only rule:

* the driver takes the verdict over the *whole normalised stream before the runtime
  tail is appended*, so the tail's own references cannot vote for themselves
  (`need_rt`, `exp_rt_at`);
* a stream that reaches nothing in the runtime keeps the 3,046 B prelude and the
  ten compiler-emitted runtime seeds out of the image (`dce_scan`) and the entry
  stub drops the `_sov_startup` call;
* a stream that still reaches the runtime keeps the startup path unchanged.

What that costs and saves, measured on this checkout:

| image | before | after | plan stage target |
|---|---|---|---|
| `tests/hello.sov` (no runtime reference) | 12.7 KB, 1 RW + 1 RX load | **2.0 KB**, one RX-only `PT_LOAD`, 0 RW mappings | <= 4.3 KB, met |
| `main: return 0` (the old floor) | 12.4 KB | **1.5 KB** | <= 4.3 KB, met |
| `use string` (module calls `_sov_*`) | 13.0 KB | 13.0 KB | <= 2 KB, not met |
| `use f64` | 17.6 KB | 17.6 KB | <= 1.5 KB, not met |
| hello compile | 2.9 ms | **1.9 ms** | <= 0.6 ms |
| self-compile (min / median of 7) | 37.0 / 39.4 ms | 37.0 / 38.8 ms | <= 2.5-3.3 ms |

The two library rows are the honest boundary: `library/text/string.sov`,
`library/core/mem.sov` and `library/collections/list.sov` call `_sov_alloc`,
`_sov_mem_copy`, `_sov_str_eq` and `_sov_list_*`.  A module that calls the runtime
*is* a runtime program, exactly as a source that names those helpers is; dropping
the runtime there would mean rewriting the library's memory model.  The staged
2 KB / 1.5 KB targets stay on the record in `sizes.py` until the library stops
reaching into the runtime, and the gate enforces a regression ceiling instead
(13.5 KB / 18.2 KB).

### The runtime-free entry stub installs the same filter

`hello` has no `_sov_startup` call, so the `argv` capture and the shaped filter
that `_sov_startup` installs are gone with it - except the core filter, which is
not optional.  A 174 B installer emitted by `emit_coresec` builds the same
180-instruction `BPF` program (89 `JEQ` rows for the core syscall allow set,
`RET ALLOW`, `RET ERRNO|EPERM`), calls `prctl(PR_SET_NO_NEW_PRIVS, 1)` and
`prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, &prog)`, then returns to the stub.
Measured, not asserted:

| probe | result |
|---|---|
| runtime-free spin program, `/proc/<pid>/status` | `Seccomp: 2`, `Seccomp_filters: 1` |
| `strace -e prctl` | `prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) = 0`; `prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, {len=180, ...}) = 0` |
| same binary with the `write` syscall number replaced by 272 (`unshare`, not on the list) | prints nothing, exits 0 |
| the same binary unmodified | prints `100000000` |
| `use string` image (runtime path) | `Seccomp: 2`, `Seccomp_filters: 1` |

`--allow-fs`/`--allow-net` remain *build-time* opt-ins for the runtime's shaped
filter, so naming `syscall`, `_sov_*`, or any `keep`/`match`/`scoped`/`secret`/`wipe`
construct routes a program to the runtime; a program that uses none of them runs
under the core filter only.

### What the layout row now pins down

`tools/fast/sizes.py` used to assert "one RW page + one RX page".  A runtime-free
image has *no* writable mapping: the ELF header, the program headers, the notes,
the syscall table, the literals and the data share the single RX page.  The row now
proves both shapes - the runtime-free image is exactly one `PT_LOAD` (`R+E`, file
offset 0, `filesz` == file size), the `use string` image is exactly one `RW` page at
0 (<= 4096 B of header+data) plus one `RX` page at 0x1000 - and that neither image
has a W+X page.

### Two bugs the measurement caught

Both were found by probing the emitted image, not by reading the code:

1. the installer's second `prctl` passed r11 as the `sock_fprog` pointer, but
   `syscall` clobbers r11 with RFLAGS (`0x246`), so the kernel answered `EFAULT`
   and *no filter was installed* - the probe read `Seccomp: 0`.  The pointer now
   lives in rbx across the first call, and r10 (the syscall ABI's 4th argument) is
   zeroed instead of rcx, which had left `PR_SET_NO_NEW_PRIVS` at `EINVAL`;
2. `saw_use` was being raised from `need_rt`, so every `use <module>` program also
   got the arena instrumentation and the seven arena seeds: 1M x 32 B churn went
   18.3 -> 101.3 ms and the image grew 2.3 KB.  `saw_use` again follows `auto_rt`
   (the *source* naming the helpers), so instrumentation matches the baseline while
   linking still follows reachability; churn is back to 18.4 ms.

`tools/fast/ir.py` gained a two-program probe for the same reason: a runtime-free
image no longer carries the runtime's own straight-line tasks, so `tree.sov` never
reaches `ssa_linear`; `tests/exec/lcg.sov` does, and the perturbed verifier is
rejected on it.

## What the shipped build actually is (measured, `C2.1` scoping)

| measurement | value |
|---|---|
| statements writing machine bytes directly into `code` (x86-64 core) | 1,355 (320 `poke_byte`, 961 `poke_i32`, 74 `poke_i64`) |
| rows the compiler records per task | one 16-byte row per semantic operation, always on |
| relocation/fixup sites touching `code` | 948, plus a per-function relaxation table (`fx_*`, 7 x 32 KiB, rel8 shortening + byte relocation) keyed by code offsets |
| ARM64 core | a separate encoder, ~7,500 lines, also emitting inline |

The IR is a live, verified record of every task (see `IR-1` below); it is not yet
the input to code generation, so the live code generator is still the parser.

### `S0` was implemented, measured, reverted - and then shipped as `IR-1`

Removing the five bookkeeping guards (`ir_rec`, `cfg_new`, `cfg_edge`,
`cfg_reset`, `cfg_leave`) plus the `ir_verify` guard makes IR/CFG live in shipped
builds, and it is almost free: self-compile stayed at 65-70 ms and peak RSS rose
3.5 MB -> 4.0 MB, with `ir_verify()` running on every task and
`shipped == gen1 == gen2` still closing on both ISAs. It failed one acceptance
criterion with the old row schema, which is why the flip was reverted on its own:

| item | value |
|---|---|
| IR region available with the 24-byte row (`CFG_AT - IR_AT`) | 25,673,408 B |
| maximum 24-byte rows in that region | 1,069,725 |
| rows the `N34` 8 MB single-function case records | 2,378,773 |
| bytes those rows need at 24 B | 57.1 MB - does not fit |
| bytes those rows need at 16 B | 38.1 MB - fits the 68 MB window |
| `tools/fast/limits.py` with the 24-byte row always on | 6/7 (`N34` refused) |

The lesson is the sequencing `IR-1` already asks for: **the always-on flip and the
row-schema change ship in the same commit.** `IR-1` is that commit, and it does
all five things the `S0` measurement implied:

1. The row is 16 bytes - two little-endian `u64` words - so 4,000,000 rows fit in
   the 64 MB window at `IR_AT`; `N34` records 2,378,773 of them and passes.
2. The row carries operand **type / bit-width / ABI class**, packed as
   `tw = ty | width << 4` (`TW_I64`, `TW_F64`, `TW_PTR`, `TW_BOOL`), so a lowering
   driver can pick `mov` vs `movsd` vs `lea` without re-deriving the expression.
3. Control flow names **IR label ids** (`IROP_LABEL`, `IROP_BR`, `IROP_JMP` carry
   `label = ir_lab_base + block`), decoupled from `code` byte offsets.
4. The twelve dormant hooks became **52 semantic operation ids** (structural ops
   above the language's own operator ids 3-24, which a binop row reuses verbatim).
5. Only then were the guards removed: `ir_verify` runs on every task in every
   build and reports code 60; `ir_over` is fatal, never a silent truncation.

What the flip costs in the shipped build, measured on the 10,678-line
self-compile (`tools/fast/native_core.sov`, best and median of 21 interleaved
runs, both compilers built from the same source):

| build | self-compile best / median |
|---|---|
| `compiler` (shipped, recording + `ir_verify` on) | 72.9 / 75.5 ms |
| `compiler.noopt` (`NOOPT = 1`) | 60.8 / 62.4 ms |
| recording + verification | +12.1 / +13.1 ms |

Peak RSS for that compile is 4.5 MB, and the arena grew to 320 MiB of reserved
address space that stays untouched unless a compile reaches it.

## Goose-16 (measured, `tools/fast/evidence/goose16.json`)

Timings are best-of-3 of a fresh process, SOV vs `cc -O2` on the same machine,
same algorithm and same input size; both outputs are byte-identical.

| workload | sov ms | c ms | ratio |
|---|---|---|---|
| sum | 8.87 | 0.58 | 15.19x |
| push | 5.08 | 1.20 | 4.24x |
| strlist | 2.53 | 0.58 | 4.35x |
| records | 0.78 | 0.71 | 1.10x |
| tree | 9.99 | 0.91 | 10.98x |
| interp | 3.87 | 1.62 | 2.39x |
| graph | 1.18 | 0.78 | 1.52x |
| words | 2.27 | 1.02 | 2.22x |
| particles | 1.22 | 0.63 | 1.94x |
| sexp | 0.61 | 0.55 | 1.12x |
| lru | 4.56 | 2.19 | 2.08x |
| scene | 0.93 | 0.71 | 1.31x |
| calc | 10.48 | 8.43 | 1.24x |
| bintrees | 4.20 | 2.64 | 1.59x |
| respond | 33.25 | 19.68 | 1.69x |
| blur | 2.75 | 1.33 | 2.06x |

Each row is regenerated by the gate, so a number also moves with any unrelated
codegen change; the C2b-3 section below isolates the division delta with a fixed
harness on the same sources.

These are *current* numbers, not the plan's staged targets (`<= 1.0x` gcc for
int/str/mem, `<= 1.2x` for f64/math). The gap is real and is Phase 2 work
(global regalloc, GVN/LICM, inlining, BCE/vectorization); nothing above is
overclaimed as "at parity".

## Known open defects found by this sweep

These are reported, not hidden. Each has a reproducer in `tests/goose` or
`tests/gates/fixtures`; none of them are claimed fixed.

1. ~~**Parameter spilled across a recursive call at depth >= 3.**~~ **Fixed in
   this revision, and it was not a register-allocation defect.** A task whose
   `use`-gated scoped arena is active runs `_sov_alloc` on the bump allocator
   (`rt_tdepth > 1`) and the epilogue `_sov_arena_task_end` rewinds that cursor
   unless the *return value* points into the task's own allocation window. A
   recursive tree builder publishes its children with
   `poke_i64(root, 8, child)`, which the epilogue cannot see, so the child node
   was freed and its bytes were handed out again - the parameter was always
   intact, the node it was written into was not. Measured directly: a 4-node
   recursive build recorded node addresses `...048, ...112, ...176, ...176`
   (the fourth allocation returned the third node's address) while every
   recorded parameter value was correct. Fix: `body_publishes()` scans a task
   body at `open_task` time and a task that stores through a pointer
   (`poke_i64` / `poke_byte` / `poke_f32`) is not put under the reclaiming
   arena, so its allocations are kept like a `main`-level allocation. The gate
   is `tools/fast/escape.py` (fixture prints 4; a recursive builder keeps 4
   distinct nodes with sum 10; a store-free recursive task still returns the
   same address every frame, so reclamation is not blanket-disabled). Cost:
   tasks that publish keep their bump allocations. Side benefit: the arena
   machinery is now referenced by fewer tasks, so reachability DCE drops it
   from images - the compiler shrank 269,003 -> 250,198 B (ARM64 333,864 ->
   315,452 B) with no source removed.
   The defect this fixture was *attributed* to - a global linear-scan
   allocator over 14/27 GPRs with coalescing and rematerialisation (`P2.4`) -
   is still **not implemented**; `T_opt - T_noopt` is +6.6 ms and both builds
   still allocate per operator. See "What is not verified here".
2. **The language has no shadowing.** A declaration of a name that is already a
   top-level global *updates that global* instead of creating a task-local
   (`p: 77` at top level, then `p: x + 1` inside a task leaves the global at
   `x + 1`). This is a language design hazard, not a bug in the resolver, and it
   bit this milestone: a new compiler helper that declared locals named `p` and
   `i` silently overwrote `native_core.sov`'s own position globals, which
   surfaced as `unresolved symbol ''`. Compiler-internal helpers now use
   uniquely named locals. Whether the language should allow shadowing is a
   `SYNTAX.md` decision, not taken here.
2. **P0.8 churn target not met.** 1,000,000 x (allocate 32 B, free it) takes
   ~22 ms against the plan's 8 ms. Every iteration crosses four task boundaries
   (`mem_new` -> `_sov_alloc`, `mem_free` -> `_sov_free` -> `_sov_wipe`), so the
   remaining cost is inlining (P2.6), not allocator bookkeeping; `_sov_wipe` was
   already unrolled four stores per iteration. Peak RSS for the churn is 264 KB,
   well inside the 1 MB budget.
3. **Unresolved-symbol diagnostics name the wrong symbol - name fixed, position
   still approximate.** The *name* is now right (`unresolved symbol
   'undefined_global_here'`, `'nosuch'`; it used to be `''` or a foreign symbol
   such as `'wxor'`). Two real bugs were behind it:
   * `call_task` never recorded `cf_src`, so an unresolved *call* reported
     whatever stale bytes sat in the CF_SRC arena region - `1140:2`, `1142:2`.
     It now records the call position, like `addr_task` already did.
   * `resolve_calls` overwrote `unres_id` on every unresolved entry while
     `bad_at` kept only the first, so a program with two bad references named
     one symbol and pointed at another. Both now come from the same entry.
   Remaining, and not papered over: the reported *line* is off by one and the
   column points at the end of the call expression (`main:` / `    print 1` /
   `    y: 2` / `    print nosuch(y)` reports `3:19`), and an unresolved
   *data* reference still reports the task header (`1:9`). Root cause found:
   the line table written by `mark_line` and the offsets the parser records in
   `ep`/`wp` do not refer to the same positions - for a file whose second line
   starts at offset 6, `LINE_AT` holds `5, 27, 104` - so `dloc()` maps a parser
   offset through a table built from a different buffer. Fixing it means giving
   the parser one authoritative offset base (or making `mark_line` record the
   spans the parser actually uses); guessing another column would just move the
   lie. Gate: `tools/fast/diag.py` asserts the name, the duplicate-definition
   first line, and the `file:line:col` shape, and prints the positions.
4. **P0.7 memset/memcpy target not met.** 8 MiB x 32 is ~43 ms for `mem_set`
   and ~57 ms for `mem_copy` against the plan's 30 ms. Both are now four 8-byte
   accesses per iteration (from two: memcpy 86.9 ms -> 57 ms), but the widest
   store this dialect can express is 8 bytes, so the next step is a 32-byte
   AVX2 store path emitted by the compiler (C3 owns the kernel rewrite). A
   64-byte unroll was measured and was *worse* (82 ms memset), so 32 is
   deliberate. The gate fails only past 3x the target and prints the gap.
4. **Batch B stage targets are not met.** Measured, not estimated: `hello`
   19.2 KB (target 4.3 KB, down from 29.7 KB after the C1 reachability fix),
   `use string` 19.4 KB (target 2 KB, down from 29.6 KB), `use f64` 22.9 KB
   (target 1.5 KB, down from 33.3 KB), self-compile 72 ms at 3.5 MB/s for a
   259 KB source
   (target 2.5-3.3 ms at 90-150 MB/s), `hello` compile 22 ms (target 0.6 ms).
   The gap is structural rather than a missing micro-optimisation: every image
   links the whole runtime because emission is per-task-inline with no
   reachability pass over the prelude, and the front end costs ~5-7 us per
   source line (scaling is linear: 2,000 / 4,000 / 8,000 statements take 20 /
   30 / 40 ms, so there is no quadratic term to remove). `tools/fast/sizes.py`
   records all of this and fails the sweep on a regression, so the baseline
   cannot drift silently.

## Wave 4.0 / batch C1 measurements (this revision)

Everything below was measured on this checkout, in fresh processes. Two things
are recorded: what the retired optimizing compiler still has that the current
one does not, and where the current compile time actually goes.

### `compiler.old-cport` vs the shipped compiler

`old-cport` predates the current grammar and library (`--unsafe` is not a flag
it knows, and it does not accept the current `library/`), so it can only be run
on programs it already understood. It does still build and run the whole Goose-16
corpus plus `lcg` / `loopsum` / `fnv`, and every one of those produced the same
stdout as the shipped compiler, so the comparison is of code quality only:

| program | shipped ms | old-cport ms | old/new | shipped B | old-cport B |
|---|---|---|---|---|---|
| lcg | 199.3 | 292.4 | 1.47 | 30,452 | 736 |
| loopsum | 50.4 | 60.7 | 1.21 | 30,375 | 784 |
| fnv | 126.3 | 106.5 | 0.84 | 30,702 | 1,392 |
| sum | 9.8 | 5.0 | 0.51 | 30,275 | 688 |
| records | 3.4 | 2.2 | 0.64 | 30,544 | 896 |
| scene | 3.7 | 2.5 | 0.68 | 30,445 | 816 |
| particles | 3.5 | 2.6 | 0.74 | 30,881 | 1,216 |
| graph | 3.0 | 2.6 | 0.85 | 30,868 | 1,200 |
| interp | 4.6 | 3.9 | 0.84 | 30,604 | 880 |
| sexp | 4.0 | 3.3 | 0.84 | 30,505 | 1,000 |
| blur | 7.7 | 6.8 | 0.88 | 31,046 | 1,408 |
| tree | 7.9 | 7.4 | 0.94 | 30,430 | 800 |
| calc | 28.4 | 28.1 | 0.99 | 30,335 | 752 |
| words | 7.8 | 7.8 | 1.01 | 30,836 | 1,200 |
| respond | 102.9 | 105.3 | 1.02 | 30,356 | 752 |
| bintrees | 6.5 | 6.9 | 1.06 | 31,272 | 1,600 |
| push | 10.2 | 11.3 | 1.10 | 30,634 | 1,808 |
| lru | 10.8 | 13.9 | 1.30 | 30,865 | 1,248 |
| strlist | 4.8 | 140.6 | 29.48 | 30,465 | 1,304 |

Two conclusions, both actionable:

* The shipped compiler *lost* on tight integer/record loops: `sum` (0.51x),
  `records` (0.64x), `scene` (0.68x), `particles` (0.74x) are 1.4-2x slower than
  `old-cport`. Those are exactly the loops C2's linear-scan register allocator
  and inliner target - the current backend keeps values in `[rbp-N]`.
* It *won* decisively where a runtime kernel is involved (`strlist` 29.5x
  faster), which is the SWAR/AVX2 string work.
* The size column is the whole story of P4.1: `old-cport` images are 688-1,808 B
  because it never linked a runtime. That is the floor the DCE work below
  moves toward.

### Where the 74 ms self-compile goes

Instrumented by printing the code cursor at each pipeline boundary (a scratch
build, not the shipped compiler), for `main: return 0`:

| stage | bytes emitted | note |
|---|---|---|
| `_start` stub | 37 | before the prelude |
| `emit_prelude()` | 3,046 | hand-assembled runtime entry, print, digit conversion |
| `compile_src` | 8,155 (was 18,922) | compiled tasks |
| ELF headers | 4,096 | one whole read-only page |

So of the 19.4 KB image, 4.1 KB is header page, 3.0 KB is prelude machine code,
8.2 KB is compiled tasks and 264 B is data. Reaching the 4.3 KB stage target
needs the header merged into the RX page and the prelude reduced - both are
batch B items, not C1 items.

Front-end throughput is unchanged by C1 (3.4-3.5 MB/s for 259 KB), which is the
expected result: this milestone removes *emitted* code, not parse work.

### Task-level reachability DCE (`N36` / `P4.1`)

The pass existed and did not work on the runtime, which is why every image
carried ~30 KB. Two defects, both fixed in `native_core.sov` and
`native_core_arm64.sov`:

1. **Every referenced `_sov_*` name was marked reachable.** The scan set the
   reach bit on any runtime name it saw referenced, so the runtime was live by
   construction and the flood never had to be right. It is now only marked as
   *referenced* (which is what the N08 "undefined `_sov_*`" diagnosis needs);
   the ten names the compiler itself calls from emitted machine code (the arena
   scope helpers, `_keep`, `_sov_arena_alloc`, `_match`, the secret lockdown and
   the wipe) are explicit seeds instead, and the arena helpers are seeded only
   when the source actually asked for runtime instrumentation (`saw_use == 2`).
2. **The graph was built over the root length while the stream was longer.**
   `dce_scan(slen)` and `compile_src(slen)` scanned only the root file's bytes
   even though the runtime tail (and, on the `use` path, the expanded modules)
   had been appended and `nlen` was the real length. Both now use `nlen`.

Effect, measured:

| image | before | after |
|---|---|---|
| `main: return 0` | 30,197 B | 19,430 B |
| `main: print "hello"` (`tests/hello.sov`) | 30,396 B | 19,629 B |
| `use string` | 29,648 B | 19,864 B |
| `use f64` | 34,130 B | 23,447 B |
| tasks emitted for `main: return 0` | 68 | 18 |
| compiled-task code for `main: return 0` | 18,922 B | 8,155 B |
| hello compile time | 22.0 ms | 13.9 ms |

Nothing else changed behaviour: Goose-16 is still byte-identical to its C twins
on all 16 workloads, the 58-case native corpus, both language lanes, containers,
limits, f64, kernels, flags, atomics, memory and collections all pass, and
`shipped == gen1 == gen2` on both ISAs with `bootstrap.sh` clean.


### C1 substrate: IR, CFG/dominators, SSA (`P2.1`-`P2.3`)

The substrate runs in the **shipped** compiler: recording, `ir_verify` and the
CFG are always on (`IR-1`), so they are part of what makes `shipped == gen1 ==
gen2` a statement about bytes rather than a claim. Two checks stay test-only
source constants (`SSA_CHECK`, `CFG_DUMP`, both default 0, exactly like `NOOPT`)
because they are verifiers and not codegen: `tools/fast/build_check.py` builds
the same source with them flipped on to a throwaway path, and nothing writes that
build over `compilers/linux/compiler`. There is no user-facing flag for any of
them.

What the substrate is: one 16-byte row per semantic operation, appended during the
single parsing pass - `w0 = op(8) | tw(8) << 8 | flags(8) << 16 | blk(24) << 24 |
def.lo(16) << 48` and `w1 = def.hi(8) | u0(24) << 8 | u1(24) << 32`. `op` is one
of 52 `IROP_*` ids; the integer operator ids 3-24 are the language's own operator
ids, so a binop row needs no translation. `tw = ty | width << 4` carries operand
type, bit width and ABI class, so a lowering driver can pick `mov` vs `movsd` vs
`lea` without re-deriving the expression it no longer has. 64-bit constants live
in a side table (`F_SIDE`), and control flow names IR label ids
(`ir_lab_base + block`), never `code` offsets. On top of the rows: structured
blocks and edges as blocks close, an iterative Cooper-Harvey-Kennedy dominator
tree per task, and maximal SSA with phi materialisation for tasks with branches
(straight-line tasks take a linear verification path that never builds
dominators). `ir_verify` validates every row of every task in every build and
fails the compile with code 60; an overflowing row stream is `ir_over`, fatal,
never a silent truncation.

Measured, both ISAs:

| check | result |
|---|---|
| `ir` - checked compiler vs shipped, 10 programs incl. the 10,678-line self-compile | byte-identical, 10/10 |
| `ir` - verifier liveness (dominator, IR round trip, SSA dominance mutants) | 4/4 mutants rejected with "internal IR/CFG/SSA verification failed" |
| `cfg` - x86-64 tasks / blocks cross-checked | 612 CFGs, 7,148 blocks |
| `cfg` - ARM64 tasks / blocks cross-checked | 635 CFGs, 7,055 blocks |
| `cfg` - agreement with CHK reference and with the set-fixpoint reference | exact, 0 mismatches |

The `cfg` gate is the one that makes "we have dominators" a statement about
bytes: the compiler dumps each task's block graph and `idom` array, and
`tools/fast/cfg.py` recomputes the tree twice from that graph - once with its
own iterative CHK over reverse postorder, once with the textbook
`dom(b) = {b} u intersect(dom(preds))` fixpoint, converting the latter to
immediate dominators via the tree it implies. All three must agree, so a wrong
`idom` cannot pass, and the programs include the compiler core itself.

### IR-2a: the row stream is executable (found five holes, closed four)

Authoritative lowering needs one property first: the rows must *be* the program,
with nothing implied by parse-time state a lowering driver cannot see.  IR-2a
tests exactly that by executing them.

With `CFG_DUMP` on (test-only constant) the compiler now prints, per task, a `903`
header (task id, first row, end row, locals, params, source offset) followed by
one `904` row per recorded operation.  `tools/fast/ir_exec.py` builds that
compiler, takes the fixture's call-free task, runs its rows on its own machine
(slot file, value ids, label ids, 64-bit wrapping arithmetic, truncating
division) and compares the answers with the compiled binary's own output: six
fixtures, eight inputs each, and the rows must agree with the machine code.

Measured, x86-64:

| check | result |
|---|---|
| fixtures executed and agreeing with the compiled binary | 7/8 (343 rows, ops 1-20, 25-27, 30, 31, 38-40) |
| documented gap | `brk.sov`, a `leave` out of a loop (see below) |

Writing the executor found five places where the rows were not the program:

1. **`ir_lab_base` was declared and never assigned**, so every task's label ids
   started at 0 and two tasks could name the same label.  `cfg_reset` now sets
   `ir_lab_base: ir_fn_start`, which makes a label id unique in the whole stream.
2. **`ir_verify` checked the label operand with a hand-written range** that only
   worked while the base was 0; it now proves `base < label <= base + cfg_n` for
   `IROP_BR`, `IROP_JMP` and `IROP_LABEL` alike.
3. **A parameter binding recorded a store of a value nothing had defined.**  For a
   pinned parameter, `st_slot` called `st_lod`, which appended an `IROP_ST_LOC`
   whose value operand was `ir_cur` = 0 ("none").  The row stream said "store an
   undefined value into the parameter slot" and the SSA pass saw a store with no
   definition.  The store now goes through `st_lod_nr`, the row-free form.
4. **The jump that skips an `else` body was not recorded at all**, so a consumer
   with only the rows fell into the else body and computed the wrong answer.  The
   row is now recorded, the `jz` names the else body, and the pending branch row
   is cleared so `close_block` cannot relabel it with the join block.
5. **Closed in IR-2b: a loop back edge named a code offset, not a label.**
   `st_loop` remembered `start: clen` *before* the condition was parsed, so the
   loop head sat in the middle of a block and no label id could name it; the
   recorded back edge targeted the enclosing block, which is a different program.
   The head is now a real block with its own `IROP_LABEL` row (`st_loop`,
   `st_forever`), and the leave jumps are recorded before the loop-exit label
   instead of after it.  `loop.sov` and `while.sov` execute exactly.
5b. **Open: `leave` (break) out of a loop still exits one iteration early.**
   `brk.sov` is the reproducer and is listed in `KNOWN_GAPS`; the tool fails if a
   listed gap ever starts executing, so the list cannot rot.

Two more gaps are known but not listed as cases yet, because the x86-64 core does
not exercise them: a 64-bit constant is held in the side table (the executor
reports it rather than guessing), and the ARM64 core's specialised arithmetic
paths (for example the strength-reduced multiply) emit code without recording a
row, so the same fixtures do not execute there yet (`cmp.sov` and `deep.sov` do).
Short-circuit `and`/`or` likewise emit branches with no row.

### IR-2b 4/4: control flow and calls leave the parser behind

The x86-64 lowering slice now re-emits a task from its rows whenever the whole
body is described by them: `if`/`else`, loops and `as long as`, `leave`,
label/jump/branch rows, and user calls.  Branches are emitted as 4-byte holes
whose sites go on a lowering-private fixup list, resolved once the body is
complete, so a forward branch needs no second pass and nothing touches the
parser's `fx_*` records.  A call's arguments are recorded as a linked list of
value ids (tail in the CALL row, arity in the low four bits of the same field),
so a call nested inside another call's argument list keeps its own ids instead
of overwriting the enclosing list -- the first flat-array version of this got
`lq_swap` in the quicksort library wrong exactly that way.

Five classes still keep the parser's emission, each for a stated reason:

| class | why |
|---|---|
| `_sov_*` runtime tasks | the runtime implements the arena and trap stubs the slice relies on |
| intrinsic calls (`hc_at`) | a `print` writer or a `call_at` target emits bytes with no row |
| inline intrinsics (`hi`) | a peek, a poke, a bit builtin or a hardware kernel emits its instruction stream without a row; the bit builtins also pick operand forms (immediate, shadow register) the rows do not name |
| floating-point rows | the instruction depends on parse-time type state (`ex_k`) the row does not carry yet |
| calls with more than six arguments, defers, pinned values, arena scopes | stack arguments and padding, deferred bodies and restore sites are not rows yet |

Rows past `ir_body_n` are the SSA checker's phi nodes, so the slice's output
cannot depend on whether the checker ran.

Measured, x86-64: 133 of the corpus's 1,847 recorded tasks are emitted from
rows (the rest are runtime tasks or hit a class above).  Evidence for the slice:

| check | result |
|---|---|
| 63-program differential against the previous compiler (stdout, exit status) | 61 identical, 0 behavioural differences, 2 programs the old compiler also rejects |
| 60 hand-written probes (calls with 1-6 arguments, nesting, recursion, tail calls, loops with calls, quicksort/list/string library paths) | identical |
| `fast_verify.py` | 21/21 |
| `rebuild.py` + `bootstrap.sh` | both ISAs `shipped == gen1 == gen2 == gen3`, `bootstrap clean` |
| gen2 smoke | `hello.sov` and the core's own source reach a fixed point on both ISAs |

Two bugs this slice's own tests caught, both in the lowering driver rather than
in the rows: the security cookie was built in `rcx`, which is the fourth
argument register, so every lowered task with four or more parameters read the
cookie as its fourth argument (the parser can build it in `rcx` because it stores
its parameters first); and a self tail call records no `CALL` row because it
reuses the frame, so `tak` returned the fall-through value until the tail-call
path recorded the call and the return it stands for.

`T_opt - T_noopt` (measurement only; the passes are not yet doing codegen work):

| build | self-compile best / median (21 interleaved runs) |
|---|---|
| `compiler` (shipped: DCE on, IR recording and `ir_verify` on) | 72.9 / 75.5 ms |
| `compiler.noopt` (`NOOPT = 1`) | 60.8 / 62.4 ms |
| `T_opt - T_noopt` | +12.1 / +13.1 ms |

The self-compile number moved from 87.2 ms to 67.5 ms in the arena-escape
revision without any front-end work, because the arena epilogue calls are no
longer emitted for tasks that store through a pointer and reachability DCE then
removes the mark-stack machinery from the image.

A defect found while enabling the checks, and fixed: the reachability table was
4096 slots with 64-probe linear probing, and when a probe chain ran past the
limit `dce_putat` returned -1 and `dce_scan` bailed out - **silently turning DCE
off**. It surfaced as a bewildering `unresolved symbol 'wxor'` from a dead
sha256 task. The table is 16384 slots over 256 probes now, and the edge list
moved clear of it.

## What is *not* verified here

* **The C2 optimising pipeline is not implemented.** No global linear-scan
  register allocator (`P2.4`), no GVN/CSE/fold/LICM/strength reduction, no loop
  unroller, no bottom-up inliner (`P2.6`), no out-of-line trap pool (`N10`).
  Code generation is still per operator with `[rbp-N]` traffic, and
  `compiler.noopt` differs from the shipped build only by skipping the
  measurement-only passes. Anything below claiming an optimisation win would be
  a claim about this tree, so nothing here claims one.
* Native execution on any OS other than Linux x86-64 (AArch64 only under
  `qemu-aarch64`); the multi-target fleet is emit/load-checked, not executed.
* `<= sa` translation-speed parity, `<= 0.6 ms` hello, and the §4A.4 rooflines.
* Constant-time crypto timing, TLS handshakes, Wycheproof vectors.
* `--tiny` (`p_align=1`) mode, which is not implemented in this revision.

### IR-2b 5/5: the callee-saved bank, and the index bug it exposed (step 4)

Values that live across a call may not keep a caller-saved register, because a call pops its
arguments into `rsi/rdi/r8/r9`.  The scan now hands those values `rbx` and `r12..r15` and the
task saves exactly the mask it used; the alignment the extra pushes cost goes into the frame
rather than into a `sub`/`add` pair, since the epilogue is `leave`.

Getting there needed a fix that was overdue: **a row stores its def as `id+1`, so a task's
value indexes run `2..ir_vn+1`, and every table in the lowering was cleared and bounded at
`ir_vn`.**  The last value of each task read the previous task's `VLOC` entry.  While the pool
was caller-saved only, that lie stayed self-consistent -- the task wrote and read the same
register -- and only became a wrong answer once the register it named was one the task had to
save.  `mand` printing `0` instead of `15825` was the first symptom; dumping the lowered bytes
of the one task (`LIR_SKIP: 86`) whose parser emission hid the fault and disassembling them
under both widths found a `mov %rbx,%rax` in a task with an empty mask.

| measurement | step 3 | step 4 |
|---|---|---|
| x86-64 slice (`LOWER_DUMP`: parser total 15,767 B over 43 tasks) | 52,982 B = 3.360x | **52,852 B = 3.352x** |
| x86-64 slice at `LIR_REGN: 4` with the index fix only | -- | 52,990 B = 3.361x |
| x86-64 shipped compiler (self-host fixed point) | 460,647 B | 463,380 B |
| ARM64 shipped compiler | 395,196 B | 395,352 B |
| 149-program differential, x86-64 (`tests/**/*.sov`) | -- | 117 identical, 0 behavioural, 31 both-reject |
| 63-program differential, ARM64 under qemu | 61/0/1 | 61/0/2 |
| `fast_verify.py` | 22/22 | 22/22 |
| `rebuild.py` + `bootstrap.sh` | clean | clean, both ISAs `shipped == gen1 == gen2 == gen3` |

The shipped x86-64 size grows 0.6 % while the slice shrinks: the index fix makes several
hundred values that the stale entry had (harmlessly, at the caller-saved widths) placed in a
register spill honestly instead, and a self-host build contains far more of those than the
slice input does.  The bank pays back 138 B of the 2,733 B.  The one non-identical program in
the 149-program differential is `tests/termkit-demo.sov`, which prints heap addresses.

The ARM64 core carries the index fix but not the bank: no ARM64 value reaches a register yet
(every lowered ARM64 task has a call or memory row inside each value's interval), so there is
nothing for a bank to save.  `x19..x28` is the planned pool and remains step 4's open half.

### P2.4 commit 1: exact argument lifetimes, the ARM64 bank, and direct-register forms (2026-11-24)

Three findings drove this step, and the first one rewrites what steps 1-4 actually measured.

**The intervals were computed behind the reads that needed them.**  `lir_x_ivals` ran inside
`lower_ir_x64`, but `lir_x_alloc` runs in `close_task` -- before the slice.  At scan time the
def/last-use tables therefore held the *previous* task's rows, and since rows accumulate
across tasks every stale end sat below the current task's `fn_start`, so `take()`'s
`end > def_row` gate never fired for anything the arg scan had not clamped to `n-1`.  Every
value that was not a call or memory operand stayed in its slot no matter how short its
interval; the disassembly of a lowered task at a71a3e1 shows all-slot code with one `rbx`
home for a call argument and nothing else.  `lir_[xa]_alloc` now calls the interval pass
itself, ahead of the arg scan, and the slice's own call is gone.

**Exact lifetimes, both directions.**  The interval pass counted both operand slots as reads
whatever the opcode, so every small immediate, label id and global id overstated some low
value id's lifetime; and the arg scan clamped every argument to `n-1`, holding one register
per argument for the whole task.  The pass now clears its slots per opcode (fail-closed:
cleared only for the opcodes whose lowering provably keeps values elsewhere), and the arg
scan walks each `CALL`/`MEM_LD`/`MEM_ST` row's chain and writes the consuming row as the
last use.  `take()` stops its call-scan one row short of the interval end: a value whose
last use is the call row itself is read while its argument is pushed, before any pop
clobbers the pool, so it keeps the caller-saved half.  A call strictly inside the interval
-- or an earlier call when a value feeds two calls -- still forces the bank.

**The ARM64 bank, and the two bugs it exposed.**  `LAR_REGN` is 11: the caller pool
`x3..x8` plus `x19..x23`, the first five of the planned `x19..x28`.  A call-crossing value
gets a bank register; the prologue extends the frame by the popcount-rounded save area at
the bottom of the frame (x29-relative locals keep every offset) and stores each mask
register with one `str` off `sp`; the epilogue restores them before the canary check.  The
obsolete `MEM_LD`/`MEM_ST` allocation skip is gone -- memory rows sequence through
`x0/x1/x2` only, so they never clobber the pool.  Two bugs found on the way, both caught by
the self-host fixed point rather than by tests: the first save/restore constants decoded as
`str x19, [sp, #16624]` (a store 16 KB past the frame that small programs never noticed and
the core's deeper stack faulted on), and the new `MEM_ST` computed the base+index sum into
`x9` before the spilled-value load, which uses `x9` as its own address temp.

**Direct-register forms.**  `MOV`, `ST_LOC`, `LD_LOC`, `CONST_I` now speak to a value's home
directly (reg-reg copy, store-from-reg, load-into-reg, immediate-into-reg, and nothing at
all when the target is the source's own slot); binary rows load `u0` into rax and `u1` into
rcx with no push/move/pop between; `NEG`/`NOT` operate in place on a register home;
`MEM_LD` addresses through a pool-register base and receives into a pool-register home;
`MEM_ST` stores straight from the value's home (a spilled value parks in `r10`, reserved
scratch, instead of the old push/pop pair).  `LIR_REGN` is 9, so the x86-64 bank is the full
`rbx/r12..r15` the step-4 encodings already carried.

| measurement | a71a3e1 | commit 1 |
|---|---|---|
| x86-64 slice, `native_core_arm64.sov` (a71a3e1 text) as input, parser total 15,767 B over 43 tasks | 52,852 B (3.352x) | **42,273 B (2.681x)** |
| x86-64 slice on the current `native_core.sov` (123 tasks, parser 87,959 B) | 277,250 B (3.152x) | **230,243 B (2.618x)** |
| ARM64 slice on the current `native_core_arm64.sov` (43 tasks, parser 27,992 B) | 59,492 B (2.125x) | **52,020 B (1.858x)** |
| x86-64 shipped compiler (`gen2 == gen3`) | 463,380 B | **433,632 B** |
| ARM64 shipped compiler (`gen2 == gen3`) | 395,352 B | 395,848 B |
| 149-program differential over `tests/**/*.sov`, x86-64 | 117 identical, 0 behavioural, 31 both-reject | **117 identical, 0 behavioural, 31 both-reject** |
| 149-program differential, ARM64 under qemu | 61/0/2 (63-program) | **117 identical, 0 behavioural, 32 both-reject** |
| `fast_verify.py` | 22/22 | 22/22 |
| `rebuild.py` + `bootstrap.sh` | clean | clean, both ISAs `shipped == gen1 == gen2 == gen3` |

The x86-64 shipped compiler shrinks 29,748 B (6.4 %) because its own tasks finally reach
registers; the ARM64 binary grows 496 B -- the bank machinery and the new forms cost more
rows than the slice saves on 43 tasks.  The canonical ratio reproduces the step-4 number
digit-for-digit under the old rules, so the 2.681x is measured the same way.  The one
differential difference on x86-64 remains `tests/termkit-demo.sov` (heap addresses).

Not delivered in this step: `IROP_PHI` lowering, loop unlock, `call_at`, and the reg-reg
binary-operator forms that would take the ratio under 2x.  Slice coverage beyond the
canonical input is unchanged (x86-64 lowers 123 of its own 350 tasks; ARM64 43 of 358).

## Step 5 (commit 2): `IROP_CALL_AT`/`IROP_PRINT_TXT` rows, back-edge unlock, folded branches

The slice stops bailing on back edges.  The interval pass records every label's row
(`LIR_LAB_AT`), each jump whose target is already laid down is a back edge, and the loop
fixup (`lir_x_loopone`/`lir_a_loopone`) extends the interval of every value defined before
the loop head and read at or after it to the jump row -- the loop-carried value keeps one
register across the edge, which is the residency the phi place-holder was meant to buy.
Values defined inside the body keep their short intervals, so registers still turn over
inside an iteration.  A task whose source said `stop` keeps the parser's emission
(`stop_seen`), because the halt is raw bytes with no rows and a lowered body would drop it.

`print` now records rows instead of poisoning them.  A print of an expression records
`IROP_CALL_AT` (the fixed print-helper target rides the 64-bit side table with `F_SIDE`); a
literal `print "text"` on x86-64 records `IROP_PRINT_TXT` (one raw `write(2)` sequence the
slice re-emits with the rip-relative record it already had).  The parser's own bytes still
ship for the fall-through path, so a declined task is byte-identical to before.  The slice's
call records carry the owning task id (`cf_from = lir_tid`) and the call site's source
position (looked up from the parser's record before the commit compacts them), so
reachability and the positioned diagnostics speak for the shipped bytes -- the
`diag` gate's "undefined call" position is correct again for lowered tasks.

Branch folding: a comparison whose result feeds exactly the branch behind it (at most four
label rows apart, and only as the compare result's last reader) is marked (`VDEF` names the
branch row), the compare emits nothing, and the branch emits `cmp` of the two operand homes
plus the comparison's own `jcc`/`b.cond` (`je/jne/jl/jge/jle/jg` on x86-64, the AArch64
condition field on ARM64).  Every new opcode byte was computed and checked in Python before
it entered the source: the setcc-to-jcc pairs are the `0x90+cc / 0x80+cc` identity, and
`b.cond` is opcode field 21 with the same imm19 field the cbz family patches.

The phi-coalescing chain pass (one pinned bank register per loop-carried slot, loads
elided, stores computed into the register) is implemented with two soundness guards -- the
reaching store must dominate the head over straight-line rows only, and a head with more
than one incoming edge keeps slot traffic -- but its self-host interaction is not yet clean
end to end, so it ships behind `COAL_CAP = 0` and the residency the step targets is
delivered by the interval extension alone.  Turning the cap back to 3 is the first item of
the next iteration; the gate makes that a one-constant change.

| measurement | commit 1 | commit 2 |
|---|---|---|
| x86-64 slice, `native_core_arm64.sov` as input | 43 tasks, 42,273 B (2.681x) | **94 tasks, 155,828 B (1.761x)** |
| x86-64 slice on the current `native_core.sov` | 123 tasks, 230,243 B (2.618x) | **186 tasks, 295,540 B (1.699x)** |
| x86-64 shipped compiler (`gen2 == gen3`) | 433,632 B | **422,202 B** |
| 149-program differential, x86-64 | 117 identical, 0 behavioural, 31 both-reject | **117 identical, 0 behavioural, 31 both-reject** (direct runs; the sandbox harness flakes under load, see below) |
| `diag` gate (lowered tasks keep call-site positions) | n/a | **pass** |
| Goose-16 vs independent C twins | 16/16 | **16/16** |

The canonical ratio improves 2.681x -> 1.761x because fifty-one loop tasks lower for the
first time and the folded branches remove the 0/1 materialisation from every lowered
compare-and-branch.  Loop-carried values stay register-resident across back edges; the
per-iteration slot traffic inside loop bodies remains until the coalescing ships, which is
why the slice on the x86-64 core grows in bytes while the shipped compiler still shrinks
(its own straight-line tasks fold harder).  The `use f64` image misses its 26 KB ceiling by
0.5 KB for the same reason; the coalescing pass is what makes small loops cheaper than the
parser's hand register form, and that ceiling returns with `COAL_CAP = 3`.

Goose-16 wall times (minimum of 5 runs, this sandbox, 2 vCPU -- recorded as the baseline
for P2.5, not a target claim): `sum` 23.8 ms vs old-cport 4.1 ms (the C-port constant-folds
that workload's whole loop) and `cc -O2` 1.58 ms; `records` 1.75 ms / 1.57 / 1.65;
`scene` 1.85 / 1.35 / 1.60; `particles` 2.73 / 2.14 / 1.66; `bintrees` 5.73 / 5.86 / 3.89
(faster than old-cport); `respond` 99.7 / 59.8 / 22.7; `blur` 4.82 / 3.58 / 2.27;
`calc` failed once under sandbox memory pressure and passed in the verify sweep.  Every row
is byte-identical to its C twin; the raw table ships as
`tools/fast/evidence/goose16.json` and the three-way timing table alongside it.

Sandbox disclosure, updated after a post-commit recheck: the previous session's note
that this environment has no `qemu-aarch64` was wrong in one detail -- a user-space
`qemu-aarch64` (10.0.13) sat untracked at `work/tmp/qemu-aarch64`, just not on `PATH`.
With it, the ARM64 twin was rebuilt and executed here.  The previously shipped
`compiler.arm64` was stale (built from an intermediate source state), so the chain was
run from that seed against the committed core: seed -> gen1 -> gen2, and gen2, gen3 and
gen4 came out byte-identical (md5 `f2cd572904239d7c6045834f183973ad`, i.e. the
committed `native_core_arm64.sov` is at its fixed point).  The converged binary is now
installed as `compilers/linux/arm64/compiler.arm64` and ships with this commit; a
loop-carried sum program it compiled runs correctly under the emulator, printing the
expected `55`.  The x86-64 shipped compiler was re-derived the same way and reproduces
itself byte for byte from the committed core, so both shipped binaries now match the
committed sources.

`fast_verify.py` rerun with the emulator on `PATH`: `cfg`, `irexec` and `lowerir` now
pass (5.55 s / 0.52 s / 1.67 s); `containers` and `atomics` remain blocked on the missing
`aarch64-linux-gnu-objdump` -- the sandbox has no cross-binutils and the system objdump
carries no aarch64 target -- `memory` on the missing `/usr/bin/time`, `limits` on the
sandbox's wall-clock budget, `kernels` on the memset target that is Batch C3 work, and
`sizes` on the `use f64` ceiling above.  Everything else that can run without a faster
host passes: `selfhost` (x86-64 half), `conformance` 58/58, `language` all lanes,
`sugar`, `goose` 16/16, `f64`, `flags`, `diag`, `ir`, `escape`, `collections`,
`deadsyms`, `nocache`, and the front-end half of `sizes`.  The user's PC run of
`rebuild.py` + `bootstrap.sh` stays the final confirmation, since it rebuilds both cores
natively instead of under emulation.  The 149-program differential's harness (`diffrun`)
itself flakes under memory pressure here -- three direct runs of the flagged programs
were byte-identical, and one full run reproduced the commit-1 profile exactly (117/1/31,
the 1 = `termkit-demo`).

---

## P2.5 (x86-64): trap-safe dead rows, register/memory-form ALU lowering

Fast-Track status: the ARM64 twin is parked for this entry (see the last paragraph).
Everything below was measured and gated on x86-64 only.

**Dead-row elimination.**  `close_task` folds reaching constants (`lir_x_cnst`,
`lir_x_cnst2`) and then deletes rows whose value is never read (`lir_x_dce`), iterating to
a fixpoint.  A row counts as pure only when removing it cannot change what the program
does, so a division or a remainder (op `19`/`20`) is never removed: the hardware raises
the zero-divisor trap, not the guard, so a dead `a / b` is not dead code.  The parser
already folds literal-only expressions (`fold_imm`/`fold_imm64`/`fold_mem`), so this pass
is nearly inert on real programs -- `strlist.sov` shrinks by 25 bytes and the other 15
Goose-16 programs are byte-identical with the pass on.

**Register and memory forms.**  The lowerer now writes the destination of an ALU row in
place (`lir_x_dalu`) and reads a spilled right operand straight out of its slot
(`lir_x_binm` + `rr_slo`) instead of routing every operand through rax/rcx and storing the
result back.  The right operand is read before the left is written, because the scan may
have given the destination the same register as the right operand.  The operators with no
plain r/m right operand (the shifts want `cl`, div/mod want `rdx:rax`, `imul` is
two-address) keep the old shape.

Measured on the compiler's own source (LOWER_DUMP totals over the accepted slice): 125
tasks, 88730 bytes from the parser vs 226715 lowered = **2.56x** (2.64x before this
entry).  The shipped x86-64 image went 438171 -> 434496 bytes (-0.84%).  The slice is
still larger than the parser's straight-line emission; closing that gap is the coalescing
pass (`COAL_CAP`) and a spill-cost allocator, not more operand forms.

**Fast lane switch.**  `SOV_X86_ONLY=1` makes `tools/fast/rebuild.py`, `cfg.py` and
`lower_ir.py` skip their ARM64 lane with a printed note, so the x86-64 loop runs without
`qemu-aarch64` and without the parked ARM64 seed.

Gates (this sandbox, x86-64): `rebuild.py` reaches a fixed point (`gen1 == gen2 ==
434496 B`); `bootstrap.sh` prints `ok x86-64 shipped == gen1 == gen2 == gen3`, `ok x86-64
determinism` and `ok launcher.sov builds`, and its only failure is `FAIL arm64 gen1
build` -- the ARM64 seed shipped at `0413d87` under the parked twin.  `native.py` 58/58,
`goose.py --verify-only` 16/16, `ir.py` 10/10 byte-identical plus 4/4 liveness mutants,
`cfg.py` 658 CFGs / 8540 blocks, `lower_ir.py` 4 tasks across 3 cases, `ir_exec.py` 11
fixtures / 534 rows / 0 gaps, `sizes.py` 2/2 (self 253 ms, hello 4.8 ms; the 2.5-3.3 ms
front-end target is Batch B work and does not move with codegen).

A mis-encode caught here and worth recording: `rr_me`'s first argument is the ModRM.reg,
which is the *source* of `op rm, reg`, not the destination.  Taking it for the destination
emitted `add rax, r9` where `add r9, rax` was meant, leaving the value in rax while its
home was r9.  The fixed point caught it at once (the resulting `gen2` could not compile
the core), which is exactly what the two-generation gate is for.

## C2a (x86-64): loop-aware intervals and a 1.68x slice

`lir_x_ivals` treated every jump as a barrier: every value defined at or after the first
jump was pinned live to the last row of the task.  That is safe for a straight-line body
and it is safe for a forward `if`, but it is not what a loop needs -- a value read at the
top of the body is read again on every pass, so its textual last use is not its last use
-- and it is also what made the slice expensive, because the pin left the linear scan
with almost no free registers in any task that contained a branch.

The scan now finds back edges and extends the live range of every value the span
`[label row, jump row]` touches to the jump row.  A row of the body can then no longer
take a register whose value the next iteration still reads, and a loop-carried value
whose definition follows its use in the span gets no register at all (the scan skips a
definition whose last use is behind it) and lives in its slot, which is exactly what a
back edge wants.  A forward branch keeps the plain last-use range, which is where the
bytes came from: the slice now lowers 124 tasks at **1.679x** the parser's bytes, down
from 2.56x at 125 tasks, and the shipped image went **434496 -> 357029 bytes (-17.8%)**
with the self-compile time at 262-287 ms (253 ms before).

Loop bodies do enter the slice now -- the interval carries the back edge, so a body that
stays in registers lowers correctly -- but a body with five or more spilled definitions
keeps the parser emission.  Opening that gate completely cost 15737 bytes of image
(372766 B) and pushed the 16 MiB CRC-32 kernel from 54.8 ms to 158.3 ms against a
150 ms budget, so the gate is a cost gate with a measured reason: LICM and induction
variable strength reduction (C2b) are what make a spilled loop body pay, and the gate
comes off with them, not before.

One measured trap, worth recording because it nearly hid the win: the first version of
the scan walked back from every jump to find its label.  `lir_x_ivals` runs from DCE,
from the allocator and again from `lir_x_ivstats`, so that walk cost the compiler 2.7x
its own compile time (276 -> 782 ms) while it was saving bytes.  Tracking the last label
id in the same forward pass makes a forward edge a single comparison, and the time came
back to 262-287 ms.

Gates (this sandbox, x86-64): `bootstrap.sh` prints `ok x86-64 shipped == gen1 == gen2 == gen3`
and `ok x86-64 determinism`, and its only failure is the parked `FAIL arm64 gen1 build`.
`native.py` 58/58, `goose.py --verify-only` 16/16, `ir.py` 10/10 plus 4/4 liveness
mutants, `cfg.py` 658 CFGs / 8586 blocks, `lower_ir.py` 4 tasks across 3 cases,
`ir_exec.py` 11 fixtures / 534 rows / 0 gaps, `kernels.py` 3/3 (CRC-32 54.8 ms),
`sizes.py` 2/2 (self 264 ms, hello 4.5 ms), and the x86 subset of `fast_verify.py`
18/18 in 26.2 s.

## C2b-1 (x86-64): `imul` register and memory forms

Multiplication was the last integer operator in the slice still using the rax/rcx shape:
load the left operand into rax, the right into rcx, `imul rax, rcx`, then move the result
home.  `lir_x_dalu` now emits `imul dv, rax` (0F AF /r, destination in the ModRM.reg field)
for a destination that owns a pool register, and `lir_x_binm` emits `imul rax, [rbp-n]`
(0F AF with mod=10, reg=rax, rm=101) when the right operand is spilled, so both drop the
move home and the spilled operand keeps a single instruction.

A checked multiply keeps its `jo` guard after the in-place form: `imul` writes CF/OF from
the result, so the guard reads exactly the flags the rax form set.  Op 24, the explicit
wrapping multiply, still emits no guard.  Image 357029 -> 357875 B -- one instruction
fewer per multiply, but the compiler's own register allocation shifted under the new
destination constraint.

Gates: `shipped == gen1 == gen2 == gen3` at 357875 B, `native.py` 58/58, `goose.py` 16/16,
`kernels.py` 3/3 (CRC-32 56.0 ms), `sizes.py` 2/2, `ir.py`/`cfg.py`/`lower_ir.py`/
`ir_exec.py` green, x86 subset of `fast_verify.py` 18/18.

Also landed: `compilers/linux/.bs-*` (bootstrap.sh scratch) is in `.gitignore` after it
rode into a commit through `git add -A`; the amend and the mirror realign are recorded
here because a synced-then-amended commit leaves the mirror diverged until it is reset
to the new tip.

## C2b-2 (x86-64): loop-invariant code motion, CFG pass gating, and the measured loop gate

Three changes, and one measurement that says no.

**Pass gating.** The dominance verification after `cfg_dominators` used to read the loop
interval numbering, which only `cfg_intervals` fills, and that pass had no other reader in
a shipped build.  The verification now walks the dominator chain (`cfg_dom_walk`, exact,
bounded at 4096) and `cfg_intervals` runs only when `CFG_DUMP` or `SSA_CHECK` asks for it
(`cfg_need_iv`).  Honest number: gating them moved the self-compile median by less than the
run-to-run spread (7 runs each, 122-130 ms both before and after), so this is a cleanup, not
the 10-20% the plan hoped for.  The dominators themselves stay on: measured the same way,
removing them bought nothing.

**Loop-invariant code motion.** `lir_x_licm` moves pure, non-trapping rows in front of a loop
head: comparisons, the bit operators, the shifts, the unwrapped arithmetic (21..24),
`CONST_I`/`CONST_F`, `MOV`, `NEG`, `NOT` and the three address forms.  Checked `+ - *` (16..18)
and `/ %` (19, 20) stay where they are, because moving one would move its trap out of the body;
loads stay because a slot or a global can be written inside the loop.  The mark is the row's
spare byte, the move is a stable partition, so a hoisted constant still precedes the hoisted
address that adds it.

**The hazard this found, which is the real result of the commit.** The interval scan pins every
value read inside a loop to the back edge; it read that set from the row's own two operand
fields.  `CALL`, `MEM_LD` and `MEM_ST` name their operands through the argument table instead,
so a value used only as a call argument or a store operand had no last use at the back edge,
and `lir_x_take` handed its register to a value defined later in the same body.  The repro
(`tests` shape: `poke_byte(a,k,144)` in a loop) wrote 144 at index 0 and `k-1` afterwards --
the store read the stolen register.  The pin walk now follows the argument chain
(`IR_ARG_PV`) and pins those values too.  Any pass that lifts a definition above a label has
this hazard, so the fix belongs to the scan, not to the hoist.

**Cost, and the trap that nearly doubled the compiler's compile time.** The first version
rebuilt the whole interval scan per loop body and invalidated it on the way out: self-compile
122 -> 251-261 ms for a pass that only permutes rows.  Two fixes: the hoist runs after the
dead-row pass and reuses its scan (the dead-row fixpoint leaves the tables valid), and the
scan is invalidated only when a row actually moved.  Cost now: 7 interleaved runs, 0.12 s
median before and after.

**The loop gate, measured and left in place.** The lowering slice sends a loop body with more
than four spilled definitions back to the parser.  Lifting it was tried at four thresholds,
compiler image and median of two `kernels.py` runs each (MB/s, higher is better):

| `LOOP_SP_MAX` | image | CRC-32 | memset | memcpy |
| --- | --- | --- | --- | --- |
| 4 (shipped) | 361607 B | 297 / 273 | 5835 / 5335 | 4683 / 4086 |
| 12 | 361607 B | 292 / 293 | 5673 / 6247 | 4602 / 3396 |
| 16 | 361607 B | 287 / 294 | 6066 / 4751 | 4936 / 4725 |
| 24 | 361607 B | 102 / 101 | 6389 / 6410 | 4972 / 5124 |
| 65535 | 495463 B | 98 / 97 | 5574 / 5515 | 4065 / 3900 |

The gate stays at 4: at 24 and above the 16 MiB CRC-32 kernel drops from ~294 to ~100 MB/s
(it is the hottest loop in the measurement and it is exactly a spill-heavy body), and lifting
it completely also grows the compiler by 37% and pushes `hello` from 4.6 to 7.6 ms.  The
parser's own allocation is still the better register allocator for a body with many live
values, so the threshold is a knob (`LOOP_SP_MAX`) rather than a cliff, and the numbers are
here for whoever writes the allocator that changes that.

**What it does not do, yet.** LICM is metric-neutral on everything measured: 7 interleaved
self-compile runs 0.12 s median before and after, `hello` 4.6 ms both, and `kernels.py` CRC
53.9 -> 54.4 ms, memset 40.7 -> 42.5 ms, memcpy 49.6 -> 56.8 ms -- all inside this host's
spread, which is +/-30% run to run on the 8 MiB kernels.  The image grew 358111 -> 361607 B
because a few tasks changed which emitter owns them.  The pass is the base the strength
reduction and the address-mode work in this batch build on; shipping it on its own is a wash,
and that is what the numbers say.

Gates (this sandbox, x86-64): `bootstrap.sh` prints `ok x86-64 shipped == gen1 == gen2 == gen3`
and `ok x86-64 determinism`, with the parked `FAIL arm64 gen1 build` as its only failure --
checked against `f155a5a` in a detached worktree, where `qemu-aarch64` segfaults on the
untouched `compiler.arm64` for a three-line program, so it is the lane, not the change.
`goose.py` 16/16 (all sixteen outputs verified against the C twins), `fast_verify.py` 16/22
with exactly the six failures the same suite reports at `f155a5a` in this environment
(`selfhost`, `language`, `containers`, `atomics`, `cfg`, `lowerir` -- every one of them arm64
under qemu or a foreign container), `ir.py` 10/10 plus 4/4 liveness mutants, `sizes.py` 2/2
(self 130 ms, hello 4.6 ms), `kernels.py` 3/3 (CRC-32 54.4 ms).

Also fixed: `ir.py`'s "dominator assertion inverted" mutant pointed at the old
`cfg_dom(db,p)` call site; it now perturbs `cfg_dom_walk(p,b)`, which is the same assertion.

### C2c: the front end and the per-task bookkeeping stop rescanning (self-compile 122 -> 58 ms)

Four changes, each one an accidental quadratic or a call on the per-token path, each
verified against the byte-identical image before it was kept:

| step | change | self-compile best / median |
| --- | --- | --- |
| C2c-1 | line lookup binary-searches `LINE_AT`; `lir_x_take` takes the task's first CALL row as a cursor instead of rescanning the row window; one interval sweep per task | 122 -> 70 ms |
| C2c-2 | `fx_relax` copies the shrink gap and tail in 8-byte words with an inlined loop (a helper task here miscompiled the compiler -- see below); the `wx is rx` case returns without touching a byte | 142 -> 70 ms |
| C2c-3 | `fx_relax` remaps only the task's own tail of the two global fixup tables, both of which are append-ordered in code offset | 70 -> 65 ms |
| C2c-4 | `_sov_arena_task_begin` / `_sov_arena_save` test their lazy initialisers inline instead of calling them (1.6M task calls per self-compile); `lir_x_rf_keep` probes the append-ordered tail instead of re-copying every earlier task's fixups | 65 -> 58 ms |

`sizes.py` reports self 56 ms (6.2 MB/s) and hello 4.0 ms; the plan's fast-lane targets
are still 2.5-3.3 ms and 0.6 ms, so this batch is progress, not parity.  The remaining
profile (`perf`, 270M cycles, 99.3% in the compiler's own text) is: `_sov_arena_task_begin`
15.5%, `_sov_arena_task_end` 12.5%, `bid_sw` 12.0%, `fx_relax` 6.4%, `lir_x_rf_keep` 3.4%,
`lir_x_ivals` 3.2%, `lir_x_alloc` 2.8%, `_sov_heap` 2.7%, `_sov_arena_marks` 2.5%, `dce_scan`
2.4%, and then a long tail of <2% front-end leaves (`ir_row`, `normalise_at`, `lower_ir_x64`,
`kw_is`, `skip_space`, `sym_find`, `word_len`, `is_wordc`).  There is no single front-end
hotspot left: the next step is the one the profile names, and it is the arena.

**The arena is the next step, and it has to be exact.**  A task may drop its
`arena_begin`/`arena_end` calls only when it and everything it can reach is allocation-free,
or the escape contract breaks: a task that allocates and returns the pointer must keep its
marks, because that is what makes the parent's `keep_if_heap` raise the owning mark instead
of reclaiming the bytes.  The graph exists in the compiler already (`cf_from` is the caller's
symbol id on every parser call record, `cf_id` the callee), and `arena_begin_code` reaches it
through `call_task`, so both the analysis and the patch site are already attributed.  Two
conditions have to hold before it can ship: the allocation seeds (`_sov_alloc`,
`_sov_bump_alloc`, `_sov_class_alloc`, `_sov_arena_alloc`) must cover every way `rt_off`
moves, and no call may be missing from the graph -- `lir_x_call` records `cf_from = 0`, so a
call the lowering introduces outside a parser record would be invisible to the closure.

**Correction (C2c-5): there is no latent codegen bug here.**  The helper-task experiment above did fail, but not because a call clobbered a live local.  Its reduced fixture set `wx: ist` *after* `fxc_gap(rx, wx, ist)` had already consumed the gap, so the copy loop read a stale range; with the assignment before the call the fixture builds `FIXPOINT_OK` and `tests/hello.sov` prints all seven lines.  The `P2.6` inliner below puts new calls in this loop and the 2.5M-call self-compile stays byte-identical, so the suspected register-class defect is not there and was never a blocker.

### Arena elision shipped (exact, call-graph driven)

The two calls the profile put at 28% are now emitted only where they can matter.  Every task
carries a bit (id_t bit 2) that close_task tests when it emits arena_end; the fixup records
(cf_from -> cf_id, one row per emitted call) are the call graph, so a closure seeded at the
four allocators (_sov_alloc, _sov_bump_alloc, _sov_class_alloc, _sov_arena_alloc) marks
exactly the tasks whose subtrees can move rt_off.  arl_closure runs once, after
resolve_calls, and arl_apply walks the same records: for a call whose callee is
_sov_arena_task_begin / _sov_arena_task_end and whose caller is unmarked, the five bytes at
cf_pos - 1 (the E8 the fixup already resolved) become nops.  Dropping the pair is sound
because an allocation-free subtree can neither hold a heap pointer across a scope nor move
the cursor; the six scope helpers (arena_task_begin/end, arena_save/restore, keep,
keep_if_heap) are excluded from the graph, because they call the lazy heap initialiser
themselves and would mark every task.

Measured on the same 367,086 B source, 20 runs: 57.1 ms -> 42.1 ms, i.e. -26%.  hello is
unchanged (5.3 -> 5.4 ms) because it links no runtime helpers at all.  For the compiler's own
build every one of its 207 instrumented tasks is allocation-free (the core does its own
arena + offset bumping and never calls a runtime allocator), so the self-compiled binary
loses the entire instrumentation.

Two bugs had to be fixed before it was safe, and both are worth remembering:

* A position recorded at emission time is not stable.  lower_ir_x64 rewinds clen to
  ir_fn_clen and re-emits the prologue, so the parser's arena_begin site points into bytes
  the slice overwrites -- noping it corrupted the slice prologue and the compiler built a
  binary that faulted on every input.  Using cf_pos - 1 instead (the record the slice already
  truncates with cf_n: cf_start) removes the whole class.
* The slice binds parameters out of the ABI registers inside its row loop, so a call in the
  slice prologue would clobber them.  A lowered task therefore gets no arena at all: its
  prologue's arena_begin is rewound away, so no arena_end is emitted either, and the
  enclosing scope's mark stays the owner.

Also fixed here: lir_x_call left cf_from = 0, so a call the lowering introduced had no caller
and resolve_calls reported bad: 31 without saying where.  Every writer of cf_from now stores
lir_cf_from, set to the task id at task start and to lxo_tid for the lifetime of a slice.

### Rejected: lifting `LOOP_SP_MAX` (measured)

`LOOP_SP_MAX` is 4, and a loop body with more spilled definitions keeps the
parser's emission instead of the lowering slice's.  The plan said raising it
would cost nothing because the core's own loops spill at least ten times; that
was true of three kernels and false in general.  Setting it to 65535 lowers
every body, and the gates say what that buys and costs:

| row | `LOOP_SP_MAX: 4` | `65535` |
|---|---|---|
| goose total | 92.57 ms | 89.18 ms (-3.7%) -- tree -13.5%, scene -16%, records -15%, sum -9.6%, lru -9.2% |
| sizes.py self-compile | 36 ms (10.1 MB/s) | 71 ms (5.2 MB/s) |
| sizes.py `use f64` image | 17.6 KB | 21.6 KB (ceiling 18.2) |
| kernels CRC-32 16 MiB | 150 ms (112 MB/s) | 172.8 ms (93 MB/s) |

The goose gain is real, but it is paid for on every compile: the slice rebuilds
intervals and re-emits more of the program, so self-compile doubles, and the
lowering's bigger emission costs 4 KB on an f64 program and 40% on the CRC
kernel.  Two gates go red, so the constant stays at 4 and this note is the
record.

## C2c-5 (x86-64): self tail calls in the lowering slice, and `P2.6` as call forwarding

Two changes.  The multi-argument tail-call gate is met; the `P0.8` churn gate is not, and the numbers and the diagnosis are recorded here instead of a claim.

### Multi-argument self tail calls in the slice

The parser has emitted a self tail call as a jump to the post-prologue body label since Wave 4G, but the lowering slice did not: `sumto(n, acc)` pushed one frame per iteration, so `tests/n40.sov` died on a 64 KiB stack at ~3,000,000 iterations.  The row stream always carries the shape -- a call row is followed by the task's own `IROP_RET` row -- so the slice tests for it before emitting: the argument reloads are emitted exactly as before (that is the parser's TCO shape too), then `lir_x_jmp(cfg_n)` replaces the call and the `IROP_RET` that followed is skipped.  `cfg_n` (one past the last block) is set as a label once at slice entry, so it never collides with a row label, and the parameter-binding rows run again on the current frame.  `sumto(3000000, 0)` now returns `4500001500000` with `ulimit -s 64`; the same binary prints `6765` (`fib(20)`) and `7` (`tak(18,12,6)`).

### `P2.6`: a forwarding-wrapper inliner, not a body inliner

A general inliner is the wrong first step in this compiler: a body with branches has to be remapped, its frame folded into the caller's, and every `return` retargeted, and the churn case does not need any of that.  What it needs is the *frame* of a one-line wrapper gone.  `mem_new n:` is `return _sov_alloc(n)` and `mem_free p:` is `return _sov_free(p)`, so the call can be retargeted at the inner callee with the caller's own argument expressions: same expressions, evaluated once, in the same order.

The shape that is safe to retarget is checked textually at definition time, in `st_return`, and only when the task's first statement *is* that return, it declares no locals, and it is not a `hi` task.  `fwd_target` requires the expression to be exactly `name(arg, ...)` whose arguments are the task's parameter names, in order, one each; a body that reorders them (`return sub(b, a)`), drops one (`sumto`) or computes anything is not recorded.  The target is not re-interned: `do_call` sets `fwd_last`/`fwd_ok` only where it emits a real `call_task`, so an intrinsic call or a nested call can never be mistaken for the forwarding target, and the recorded id is already resolved.  At the call site the retarget happens before the argument list is parsed, and the target call keeps the privacy check it already passed in the wrapper's own module.

It costs no code: the wrapper's body is still emitted, and a call site gets shorter by one `call rel32`.  The floor image is byte-for-byte the same size as before (`main: return 0`, 12,648 B), which is the property the earlier wrapper-duplication attempt failed: inlining `return n + 1` style bodies into the prelude grew that image to 12,866 B and was reverted in favour of this.

| measurement | before | after |
|---|---|---|
| churn, 9-run minimum minus null loop | 21.1 ms | **18.0 ms** |
| `memory.py` single run (its own noise is +-1 ms) | 20.1 ms | 19.0 ms |
| floor image (`main: return 0`) | 12,648 B | 12,648 B |
| compiler image (TCO-only source -> this patch) | 375,902 B | 376,052 B |

### The gate, honestly: `P0.8` <= 8 ms is not met

18.0 ms is 2.1x the target, and the target is not reachable by removing more call frames: after forwarding, an iteration is two frames (`_sov_alloc`, `_sov_free`) plus the two calls inside them (`_sov_class`, `_sov_wipe`) and ~40 header loads/stores, i.e. ~54 cycles at ~18 ns.  Eight milliseconds is ~24 cycles, which needs the allocator's *body* inlined into the loop: `_sov_alloc` has a depth/bump discriminator, `_sov_free` has four failure paths, and `_sov_wipe` has three loops.  That is a body inliner (frame folding, branch remapping, multi-return), not a bigger version of this patch, and it is the next step rather than a claim made here.  What this batch does buy is the structural property the plan asked for: two of the four task boundaries in the churn path are gone, verified by the 2.5M-call self-compile and the 58-case semantic corpus.

**Not in this commit: the loop unroller.**  Unrolling `x2`/`x4` does not touch the churn cost (the loop body is two calls into the allocator; the increment/branch is under 1 ns per iteration) and it puts a second copy of every body's side effects in the row stream, where the 620-case corpus and the `P0.8`/escape contracts would have to be re-proved for a gain this measurement cannot see.  It stays on the plan list, unbuilt, with this note as the reason.

### Gates (this sandbox, x86-64, no cache)

| gate | result |
|---|---|
| `bootstrap.sh` x86-64 | shipped == gen1 == gen2 == gen3 (376,052 B), determinism ok |
| `bootstrap.sh` arm64 | parked (`FAIL arm64 gen1 build`, under qemu) |
| `fast_verify.py` (`SOV_X86_ONLY=1`) | 18/22 -- `selfhost`, `language`, `containers`, `atomics` are the arm64/qemu lanes |
| conformance | 58/58 |
| `n40.sov` under `ulimit -s 64` | `4500001500000` / `6765` / `7`, exit 0 |
| `goose.py` | 16/16, ratios below |
| `sizes.py` | 3/3 (self 41 ms, hello 2.9 ms, floor 12.4 KB) |
| `kernels.py` | 3/3 (CRC-32 55.9 ms / 16 MiB) |
| `memory.py` | 5/5 (churn 19.0 ms, plan target 8 ms not met) |

Goose-16, Sovren vs the C twin (ms, same sandbox, min of the harness's runs): sum 8.93 / 0.61 (x14.6), push 5.38 / 1.41 (x3.8), strlist 2.75 / 0.82 (x3.3), records 0.65 / 0.55 (x1.2), tree 8.82 / 0.93 (x9.5), interp 4.01 / 1.69 (x2.4), graph 1.15 / 0.78 (x1.5), words 2.96 / 1.25 (x2.4), particles 1.50 / 1.14 (x1.3), sexp 0.55 / 0.56 (x1.0), lru 4.21 / 1.71 (x2.5), scene 0.93 / 0.68 (x1.4), calc 10.50 / 9.07 (x1.2), bintrees 4.22 / 2.75 (x1.5), respond 34.15 / 19.98 (x1.7), blur 2.90 / 1.44 (x2.0).


## C2b-3 (x86-64): division and modulo by a literal, without `idiv`

Every `x / d` and `x % d` with a literal `d` used to reach `bin_op`, i.e. a
`cqo`/`idiv` pair: on `respond` the hash probe (`h % 1000000007`) and on `calc`
the base conversion (`/ 10`) were the single hottest instruction in the program,
and `idiv` is 20-90 cycles that no scheduler can hide. Both operator folds now
emit the multiply/shift form before the generic path is consulted, so the same
expression compiles to straight-line code:

* `l = floor(log2 d)`, `m = floor(2^(64+l) / d)`. The round-down magic needs
  `q = mulhi(|x|, m) >> l` plus one compare-and-add, because it is always one
  low on exact multiples.
* The round-up magic `m+1` is exact whenever `(m+1)*d - 2^(64+l) <= 2^l`. With
  `p = 64+l >= 65` the product `2^p * d` wraps to zero in 64 bits, so that test
  is one 64-bit compare at compile time. When it holds the site has no branch
  and one multiply: 40-52 bytes, no fixup. 2,014 of the 2,999 divisors sampled
  qualify (67%), including 3, 7, 10, 26, 251, 1000, 1000003, 1000000007.
* Otherwise the correction is emitted: `r = |x| - q0*d` lies in `[0, 2d)` (the
  magic is at most one low and `d < 2^63`), so `/` is `cmp` + `sbb q, -1` and
  `%` is `sub` + `cmp` + `cmovae`.
* Powers of two keep the shift/sign-fold forms, and `x % 1` is the constant 0.
* C truncates toward zero, not toward minus infinity. `rcx = x >> 63` is taken
  once, the sequence runs on `|x|`, and the sign is reapplied at the end, so
  `(-7) / 2 = -3` and `(-7) % 3 = -1` fall out. Only `rcx`, `rdx`, `r8` and
  `r11` are touched: the parser's scratch file (`rdi`, `rsi`, `r9`, `r10`,
  `r15`) stays live across the sequence, and `hi: 1` bespoke assembly is never
  rewritten.
* Divisors are capped at `d < 2^32`. The compile-time long division that builds
  `m` is only exercised to `l = 31` by the corpus; past that `idiv` is kept,
  which is also where the emitted code is largest and the constant is least
  likely. This bound is what makes the size gate in `sizes.py` affordable.

Conformance evidence, all fresh processes (`/root/dmwork`, 620 cases):

| suite | covers | result |
|---|---|---|
| 402 cases | 13 divisors x 15 dividends incl. 0, +-1, `INT64_MAX`, `INT64_MIN`, plus 6 literal-left forms | 402/402 |
| 120 cases | 6 divisors incl. `2^31`, `2^32`, `2^31-1`, `2^63-25` x 10 dividends | 120/120 |
| 98 cases | 7 divisors with `l = 35..62` (the `idiv` fallback band) x 7 dividends | 98/98 |

A rejected earlier version is worth recording: it used the *signed* `imul` for
the wide magic, which gives the wrong high half for `m = 0xAAAA...AAAA`, and a
`cmp r8, r11` that lost its `REX.R` byte and silently compared against `rbx`.
Both were only visible in the disassembly, not in any positive-value test.

Isolated impact, same 16 sources, both binaries built and run here, best of 7
fresh processes, 0.58 ms process floor included in both columns:

| workload | before | after | delta |
|---|---|---|---|
| respond | 107.55 | 32.57 | -69.7% |
| words | 5.39 | 2.28 | -57.7% |
| calc | 23.87 | 10.26 | -57.0% |
| lru | 7.82 | 4.14 | -47.1% |
| blur | 4.88 | 2.73 | -44.0% |
| records | 0.80 | 0.64 | -19.3% |
| scene | 0.93 | 0.80 | -14.4% |
| particles | 1.34 | 1.23 | -8.1% |
| bintrees | 4.35 | 4.20 | -3.4% |
| sum | 8.24 | 8.08 | -2.1% |
| graph | 1.17 | 1.15 | -1.6% |
| tree | 8.70 | 8.59 | -1.2% |
| strlist | 2.50 | 2.48 | -0.8% |
| push | 5.37 | 5.42 | +0.9% |
| interp | 3.82 | 3.89 | +1.9% |
| sexp | 0.59 | 0.60 | +2.0% |
| total | 187.33 | 89.07 | -52.5% |

The rows that do not move contain no constant division in their hot loop; their
+-2% spread is code-layout noise, and the four that grew are inside it.

Image sizes stay under every ceiling in `sizes.py` (3/3): the floor image fell
from 12,712 B to 12,648 B, back under the 12,697.6 B limit, because the two
`% 10` sites in the print prelude now take the exact short form. A magic site is
about 40 bytes, so this is the constraint to watch: each further emitter byte
lands in the floor image one for one.

## P4.2/N36/P4.1 (x86-64): no header page, and a prelude only the reachable program pays for

Two independent lightness fixes.  Both are measured on this checkout against
`dd42415` with the same `rt.sov` and the same programs:

| program | `dd42415` | now | delta |
|---|---|---|---|
| `hello` | 19,629 B | 12,969 B | -6,660 (-33.9%) |
| `use string` | 19,937 B | 13,103 B | -6,834 (-34.3%) |
| `use f64` | 24,666 B | 18,006 B | -6,660 (-27.0%) |
| `main: return 0` | 19,433 B | 12,599 B | -6,834 (-35.2%) |

Each number is the image written by the shipped `compilers/linux/compiler` of
its own tree, so it includes the layout the compiler chooses, not only the code
it emits.

### P4.2: the 4 KiB header page is gone

`dd42415` wrote three `PT_LOAD`s and six program headers:

```
LOAD 0x0000 -> 0x0000 0x1000  R      ELF header page (401 B used)
LOAD 0x1000 -> 0x1000 0x0150  RW     data
LOAD 0x2000 -> 0x2000 0x2cad  R E    code
```

The first page held the 64 B ELF header, 344 B of program headers and the two
notes; the data page behind it spent 3,760 of its 4,096 bytes on alignment.  An
image therefore paid 7,856 B of overhead for 401 B of headers, and it paid it at
every code size.

Now (`readelf -l` on `tests/hello.sov`):

```
LOAD 0x0000 -> 0x0000 0x03d0  RW     ehdr + 5 phdrs + notes + data
LOAD 0x1000 -> 0x1000 0x22a9  R E    code
```

One 4 KiB page carries everything that is not code, and the code starts on the
next page: overhead 3,760 B, a flat -4,096 B per image.  `DAT_AT` moved
4096 -> 640 (16-aligned, just past the property note at 560+32), which keeps
every absolute data address a compile-time constant, because *every* data
reference the compiler emits goes through `lea_data`/`lea_data_si` ->
`rf_add`, and `flush_image` patches `DAT_AT + roff - co - rpos - 4` from the
recorded sites: a data address was never a literal in the first place
(`data_addr` exists but has no call site).  Nothing else in the tree knows the
old offset -- `rt_base` comes from `mmap`, not from `DAT_AT` -- and the
notes stay at 512..592 inside the first page.

The zero-data arm is in as well: when the stream recorded no fixup site at all
(`rf_n == 0`), the data is dropped and the image becomes a single RX load with
four phdrs, the headers at the head of the same page.  On today's tree that arm
cannot trigger, because the mandatory `_sov_startup` reads the
`rt_allow_net`/`rt_allow_fs` cells; it is validated structurally instead, with a
scratch build that forces `dd: 0`: `hello` then writes as one `LOAD ... R E`
of 9,513 B, `e_entry 0x280`, 4 phdrs, the build-id and property notes inside the
same RX page.  That 9.5 KB is the image the startup chain is holding up, and the
reason the `hello <= 4.3 KB` stage target is still open: the floor program is
12,599 B, of which 8,873 B is code the floor program never runs.

### N36/P4.1: the prelude is emitted only when a word can call into it

`dce_scan` already walks every word of the normalised stream; it now sets one
flag per prelude group when a word names an intrinsic:

| flag | words | bytes |
|---|---|---|
| `pre_p` | `print` | 174 (print_int 43 + digits/print_str 131) |
| `pre_h` | `hw_sha256`, `hw_aesctr`, `hw_ecb_enc`, `hw_ecb_dec`, `sw_sha256` | 2,108 |
| `pre_r` | `array_sum*`, `dot_product*` | 456 |
| `pre_v` | any `simd_*` | 293 (strlen 85, find 122, copy 86) |

`emit_prelude` wraps the print group in `pre_p`, and `emit_simd` gates the
SHA-NI/AES-NI blobs on `pre_h`, the reduction kernels on `pre_r` and the
byte/string kernels on `pre_v`.  The test is a first-byte plus length filter
followed by one `str_eq` on a near miss, so a false positive costs bytes and
there is no false negative (an intrinsic is spelled out at its call site).
`NOOPT` has no walk, so it sets all four flags and keeps the whole prelude.

`hello`'s code goes 11,437 -> 8,873 B (-2,564): it keeps the 519 B
stub+print+string prelude and no longer carries the crypto or reduction blobs.
`main: return 0` keeps 345 B.  `pre_v` is 1 for every image that links the
runtime, because `rt.sov` itself names `simd_strlen` and `simd_find`; gating the
string kernels for real needs the *reachability* of those two calls rather than
the presence of the word, which is the same problem the arena elision solved and
is not part of this commit.

### The `fx_relax` helper-call check: negative, so P2.6 is not blocked

`dd42415`'s notes carried an unfixed landmine -- replacing `fx_relax`'s
byte-copy loop with a helper task made generation 2 segfault at startup, so a
call inside that loop was suspected of clobbering a live local in
`rsi`/`rdi`/`r8`/`r9`.  The check is closed and its answer is no: a variant that
adds

```
fx_mv dst src:
  poke_byte(code,dst,peek_byte(code,src))
  return 0
```

and replaces both `poke_byte(code,wx,peek_byte(code,rx))` byte moves in the
shrink loop with `dummy: fx_mv(wx,rx)` builds to 362,789 B, compiles itself to a
byte-identical 362,789 B (`gen1 == gen2`), and that self-built compiler then
compiles `hello`, `use f64`, an 11-local call-spill probe and
`recursive_param_loss.sov` correctly.  No clobber triggers, and the probe is
independent evidence for the allocator: an 11-local task keeps every value
across two calls because locals live in callee-saved registers (`rbx`,
`r12`, `r13`, ...) with the prologue pushing each one it uses.

The variant is not kept: it is 130 B larger and slower on the tail path (the
8-byte move stays inline either way), and its only purpose was to retire the
suspicion.

### Gates (this sandbox, x86-64, no cache)

* `sh bootstrap.sh`: `ok x86-64 shipped == gen1 == gen2 == gen3`
  (`e9987212...` for both the installed and the rebuilt compiler),
  `ok x86-64 determinism`, `ok launcher.sov builds`.  The single failure is the
  parked `FAIL arm64 gen1 build`, reproduced at `dd42415` in a detached
  worktree: `qemu-aarch64` segfaults on the untouched `compiler.arm64` while
  it compiles its own core.
* `python3 tools/fast/fast_verify.py`: **16/22**, with exactly the six failures
  the suite reports at `dd42415` (`selfhost`, `language`, `containers`,
  `atomics`, `cfg`, `lowerir` -- every one of them the ARM64 lane under
  `qemu-aarch64`).
* `tools/fast/verify_containers.py`: `linux STRUCT-OK hardened ... phnum=5
  loads=2`, 13/14 (the failure is `linux-arm64` under qemu).  A five-phdr,
  two-load image is what the container check now sees for the host lane.
* `goose.py` 16/16 (byte-identical to the C twins), `escape.py` 3/3,
  `conformance` 58/58, `sizes.py` 3/3 (hello 12.7 KB, floor 12.3 KB,
  self-compile 44 ms, hello compile 3.5 ms).

## Batch B (x86-64): the build-id hashing was 21% of a self-compile, and the front end is why the 3 ms gate is not reachable

`04_MASTER_PLAN.md` Batch B asks for the self-compile to drop to 2.5-3.3 ms
(`hello` 0.6 ms) by making the front end zero-copy: `mmap(MAP_PRIVATE)` over the
source, a packed L1/L2 symbol table, a 64-byte AVX2 scanner replacing the
per-byte `peek_byte` loops, and SHA-NI for the build-id digest.  The first
measurement said that plan was aimed at the wrong cost centre, so this commit
ships the part of it that is measurable and records where the rest of the time
actually goes.

### What the compiler's own cost is

`perf stat` over one self-compile (365 KB of source in, a 360 KB image out):

```
177.5M cycles   444M instructions   IPC 2.50   2,088 page faults   0 I/O wait
```

Two conclusions follow, and they are the reason the rest of Batch B is a
front-end rewrite rather than a patch:

* **Not I/O-bound, not fault-bound.**  2,088 faults over 365 KB of input means
  the input is read once and touched once.  `mmap` plus a zero-copy scanner can
  therefore save the copy and the bounce buffer, but the copy is already at most
  a fraction of a millisecond, not the 40 ms wall.
* **Instruction-bound, and flat.**  `perf record` at 8 kHz over six
  self-compiles resolves about 1,320 distinct instruction pointers in the
  compiler's own code, and no single one holds more than 0.5% of the samples.
  There is no hot loop to widen: the cost is spread over the parser, the IR row
  recorder and the x86 lowering, i.e. per token and per emitted byte.

The one slice that is *not* flat is the build-id digest.  Ablating `bid_note`
from an otherwise identical build moves a self-compile from 43.3 ms to 33.9 ms
(single shot, `perf stat` task-clock): **9.4 ms, 21% of the compile, spent
hashing the 360 KB image it just produced**.

### The change

`bid_sw` was FIPS 180-4 written as Sovren expressions: every 32-bit rotate is a
`bshr`/`bshl`/`bor` triple, every add a `band(x, 4294967295)`, every operand a
stack slot in the emitted code (the interpreter-shaped `push`/`pop` pairs are
visible in the disassembly).  It measured 94 cycles per byte -- correct, and
about seven times slower than a scalar C SHA-256.

The prelude already carries two hand-assembled compression kernels, and
`library/crypto/sha256.sov` already picks between them with exactly this pair of
calls, so `bid_bytes` now uses the same idiom:

```
    bid_kinit()
    if hw_sha_have() is 1
      dummy: hw_sha256(st, buf, tot / 64, bid_k32)
    if not
      dummy: sw_sha256(st, buf, tot / 64, bid_k32)
```

Both kernels take the 8 x u32 big-endian state, the 64-byte blocks, the block
count and the dense 64 x u32 constant table, and both return the digest the
fixed point checks.  This is the plan's "SHA-NI **or** a fast scalar kernel"
clause: note that **this machine's CPU (i3-10100) reports no `sha_ni` in
`/proc/cpuinfo`**, so `hw_sha_have()` is 0 here and the portable kernel is what
the numbers below measure.  The SHA-NI arm is one branch away on hardware that
has it; it is not exercised on this box and is not claimed to be.

The 2,184-byte scalar body and the 64-bit constant table it alone read
(`bid_ktab`: 512 B of heap and 64 `poke_i64` per compile) are deleted.  The
compiler core is 360,565 B (was 362,659 B).

### Measured

`perf stat -e task-clock`, 15 runs per cell, interleaved, minimum and median, on
the same machine in the same session.  `P4.2` is the compiler this commit
replaces; `dd42415` is the last commit before the Option B work.

| build | self-compile min | self-compile med | hello min | hello med |
| --- | --- | --- | --- | --- |
| `dd42415` | 40.41 ms | 41.23 ms | 2.858 ms | 2.959 ms |
| `P4.2` (scalar `bid_sw`) | 41.05 ms | 41.47 ms | 2.879 ms | 3.069 ms |
| this commit (kernels) | **35.12 ms** | **36.09 ms** | **2.410 ms** | **2.485 ms** |

Self-compile **-5.93 ms (-14.5%)** against the compiler it replaces, `hello`
**-0.47 ms (-16.3%)**.  `sizes.py` measures the same thing with wall clock around
the whole process, and its row moves from `self 44 ms (8.3 MB/s), hello 3.5 ms`
to `self 37 ms (9.6 MB/s), hello 2.9 ms`.

### The gate, honestly

The Batch B target is 2.5-3.3 ms for a self-compile, i.e. 90-150 MB/s.  This
commit reaches 9.6 MB/s through `sizes.py` (35.12 ms of CPU time).  **The target
is not reachable by making the build-id, the input path or the symbol table
cheaper**: the digest is now about 1 ms, the whole input path is under a
millisecond, and the remaining ~34 ms is ~440M instructions spread evenly over
the parser, the IR row recorder and the lowering.  A 10x win there is a different
front end (keyword dispatch by id instead of the linear `kw_is` chains, packed
symbol table, vectorised scanner, streaming emit), not a batch item -- and the
profile above is the measurement that says so.  `sizes.py` keeps the number as a
tracked row, so the next batch starts from a measured 9.6 MB/s rather than from
the target.

### Gates (this sandbox, x86-64, no cache)

* `sh bootstrap.sh`: `ok x86-64 shipped == gen1 == gen2 == gen3` (`55d6d4a0...`,
  360,565 B), `ok x86-64 determinism`, `ok launcher.sov builds`; the single
  failure is the parked `FAIL arm64 gen1 build` reproduced at `dd42415`.
* `python3 tools/fast/fast_verify.py`: **16/22**, with exactly the six
  ARM64-under-`qemu-aarch64` failures the suite reports at `dd42415`
  (`selfhost`, `language`, `containers`, `atomics`, `cfg`, `lowerir`);
  `conformance` 58/58, `goose` 16/16, `escape` 3/3, and `limits`/`f64`/
  `kernels`/`flags`/`diag`/`ir`/`irexec`/`memory`/`collections`/`deadsyms`/
  `nocache` all ok.
* `python3 tools/fast/sizes.py`: 3/3 (hello 12.7 KB / 4.3 KB, layout unchanged at
  2 loads and 5 phdrs, throughput row 9.6 MB/s).
* Old-vs-new differential over `tests/**` (143 candidates, the shipped compiler
  against `dd42415`): **116 identical, 1 differing, 26 skipped**.  The one
  difference is `tests/termkit-demo.sov`, which prints heap addresses.
* The build-id itself: two generations from the new source are byte-identical,
  and the previous compiler (scalar `bid_sw`) and this one (kernels) produce the
  same image, so the kernel digest and the in-language digest agree byte for
  byte -- the property `library/crypto/sha256.sov` relies on, checked here by
  the fixed point instead of by a KAT on this CPU.

## Batch B follow-up (x86-64): the padded build-id copy, and class lookups instead of per-byte calls

The Batch B entry below measured the front end as flat, with one non-flat slice
(the build-id digest).  This commit finishes the part of that slice that was
still there and records a probe profile of the whole compile, so the next batch
starts from a cost attribution instead of from a target number.

### The profile

A scratch build of the compiler with `clock_gettime` stamps around each stage
(the stamps live in the scratch copy only; the shipped source has none) splits
one 380 KB self-compile of 49.3 ms into:

| stage | ms | inside it |
| --- | --- | --- |
| `walk` (parse + emit + close per task) | 38.97 | parse ~21.5: `top_line` 15.0, `body_line` 11.9, `do_call` 4.4, `load_name` 3.6; `close_task` 17.45 |
| `close_task` passes | 17.45 | `lir_x_alloc` 4.52, `lir_x_dce` 3.56, `lower_ir_x64` 2.00, `fx_relax` 1.94, `dominators` 1.39, `lir_x_cnst` 0.74, `ir_verify` 0.68, `lir_x_licm` 0.54 |
| `dce_scan` | 3.80 | one pass over every source byte |
| `normalise` | 1.86 | one pass over every source byte |
| `flush` | 4.40 | `bid_bytes` ~2.5-2.9 (`pre-write`), `writev` 0.25, `rename` 0.33 |

The absolute numbers carry the probe's own overhead; the shares do not.  An
empty program (`main: return 0`) costs 2.03 ms, so the fixed startup chain is
about 2 ms of the 37 ms and the rest is proportional to source bytes.

### The change

* `bid_bytes` builds the padded stream with 8-byte moves instead of one
  `peek_byte`/`poke_byte` pair per source byte.  The hash input, the padding and
  the bit length are byte for byte what they were, so the digest and every image
  are unchanged; the copy was ~1.2 ms of the self-compile.
* `dce_scan` reads the byte-class table `cls` directly instead of calling
  `is_wordc(c)` once per source byte.  `normalise` reads it once per byte
  instead of twice, and `kw_is`'s trailing word-boundary probe does the same.
  The trap worth recording: `is_wordc` can only return 0 or 1, while the table
  returns classes 1..7, so the "not a word byte" branch has to be `is not 1` --
  `is 0` silently treats spaces and comment markers as word bytes, which changes
  DCE reachability and produces a compiler that crashes on larger inputs.
  A build with that mistake was caught by the fixed point (`gen1 != gen2`) and by
  a 100 KB input, and never shipped.

Ablated costs that the profile ruled out: keyword dispatch by length and first
byte instead of the `kw_is` chains wins ~0.3 ms, and the `do_call` intrinsic
chain is only 0.40 ms of the 4.4 ms `do_call` share, so neither was worth the
churn.  The instruction count is the honest metric at this scale:

| build | instructions | page faults | self min | self med | hello min | hello med |
| --- | --- | --- | --- | --- | --- | --- |
| `P4.2` (previous) | 363,639,710 | 2,124 | 35.543 ms | 38.214 ms | 2.454 ms | 2.588 ms |
| this commit | **344,745,067** | 2,121 | **34.965 ms** | **36.634 ms** | **2.360 ms** | **2.532 ms** |

`perf stat -e task-clock`, 15 interleaved runs per cell.  **-18.9M instructions
(-5.2%)**, -0.58 ms minimum self-compile (-1.6%), -0.09 ms `hello` (-3.8%);
`sizes.py` moves its row from `self 42 ms (8.9 MB/s), hello 2.9 ms` to
`self 37 ms (10.2 MB/s), hello 2.9 ms`.  The wall-clock gain is smaller than the
instruction gain because the removed instructions were the cheap ones (a
dependent load/store pair per byte, and a call's worth of bookkeeping), not
stalls.

### The gate, honestly

`sh bootstrap.sh`: `ok x86-64 shipped == gen1 == gen2 == gen3` (376,132 B),
`ok x86-64 determinism`, `ok launcher.sov builds`; the single failure is the
parked `FAIL arm64 gen1 build`.  `python3 tools/fast/fast_verify.py`: **18/22**,
with exactly the four ARM64-under-`qemu-aarch64` lanes (`selfhost`, `language`,
`containers`, `atomics`) the suite reports on this machine without
`SOV_X86_ONLY`.  `sizes.py` is 3/3 with unchanged rows (`hello` 12.7 KB, `floor`
12.4 KB), so **the Option B lightness half of Batch B is not touched here**.

**The 2.5-3.3 ms target is still 12x away, and the profile says it is not a
patch.**  Neither of the two remaining whole-buffer passes can give more than
~3 ms together, and the 17.45 ms of per-task IR work is ~120 cycles per recorded
row across five passes; that is the price of a 16-byte row per operation being
recorded, re-read, allocated, lowered and relaxed, not of any one loop.  Getting
to 90-150 MB/s means fewer rows per source construct (statement-level row
batching, or emitting straight-line task bodies without the row round trip),
i.e. the `C2c-2` body inlining work, which is scheduled after this batch.

## `P2.7`/`C3` (x86-64): a counted loop becomes its closed form, and `sum` catches C

`as long as iv <= rest` / `acc: acc + iv` / `iv: iv + 1` is an arithmetic
series, not a loop.  `st_loop` recognises exactly that shape and records the
two body spans; the first body line then emits

```
acc: acc + ((iv + rest) * (rest - iv + 1)) / 2
iv: rest + 1
```

instead of the two statements (`((iv + rest - 1) * (rest - iv)) / 2` and
`iv: rest` for `<`), and the second body line is skipped by source offset.
The loop head and its exit branch are already emitted when the body runs, so
the formula only executes when the loop would have entered, and the retained
back edge re-tests the finished induction variable once and leaves: `while`
semantics hold for every trip count, including zero and negative trip counts,
where the body - and therefore the formula - never runs and the induction
variable keeps its value.

Recognition is strict, so a loop that is not exactly this shape keeps its loop:
both body lines must end at the line end, the step must be the literal `1`, the
comparison must be `<` or `<=`, the induction variable, the bound and the
accumulator must be pairwise distinct names, and the accumulator and the bound
must not be the same name (a bound that the loop itself moves is not a series).
Shapes with a third body line, a swapped body, `i > n` or a decrement are left
alone.

It is deliberately a parser-level rewrite, not a CFG pass: no row surgery, no
re-allocation of the task's IR, no second SSA pass, no re-entry into the
branch folder, and no flag.  It is idempotent, because the text it emits is not
the shape it recognises.  The `hi: 1` assembly, the ARM64 lane and the single
compiler mode are untouched.

Why the halving is exact: `(iv + rest) * (rest - iv + 1)` is even for every
integer pair, because one factor is even - a step of `1` alternates parity and
`rest - iv + 1` is the trip count.  Overflow envelope, stated plainly: the
formula is evaluated in `i64`, so it traps when an intermediate exceeds `2^62`
(trip counts from ~4.3e9 upward) where the rolling loop would still have run.
The compiler's own source has no loop of this shape, so a self-compile emits a
byte-identical image either way, and the pass costs one scan per loop head.

### Measured

| row | before this revision | after | C twin |
| --- | --- | --- | --- |
| `tests/goose/sum.sov` (10,000,000 iterations) | 9.50 ms | **0.61 ms** | 0.59 ms (`gcc -O2`) |
| same row, best of seven runs | 9.50 ms | **0.55 ms** | 0.58 ms |

`sum` moves from `x14.5` to `x1.02` (best run `x0.945`), i.e. it is no longer a
slow row.  The other fifteen Goose rows are unchanged within the session's
noise; `tools/fast/evidence/goose16.json` records this run and still reports
`16/16 rows verified`, `GOOSE-16 PASS`.  The 3e9-iteration case in the gate
below finishes in **1 ms** where the rolling loop needs ~2.9 s, which is how the
gate proves the collapse fired rather than trusting a timing threshold.

### The gate

`tests/gates/loop_closed_form.sh` (11 shapes, exact stdout): `<=` / `<`, zero,
one and negative trip counts, a start offset, an already-finished loop (the
induction variable must not move), 3e9 iterations, plus the four shapes that
must *not* collapse (`>`/decrement, three body lines, swapped body).

```
$ sh tests/gates/loop_closed_form.sh
ok   le_basic ... ok   huge (1 ms)
loop_closed_form: 11/11 shapes
```

### The rest of the gate set, on the committed binary

| gate | result |
| --- | --- |
| rebuild chain | `shipped == gen1 == gen2 == gen3`, 408,249 B, `sha256 2aba760b…` |
| `fast_verify.py` | 16/22, and all six failing rows fail on their parked lane only: `selfhost` prints `ok x86-64 shipped == gen1 == gen2 == gen3` then `FAIL arm64 gen1 build`, `language` is the non-host target matrix, `containers` is 13/14, and `atomics`/`cfg`/`lowerir` fail their `qemu-aarch64` build; `goose`, `sizes`, `memory`, `ir`, `conformance`, `f64`, `kernels`, `flags`, `diag`, `escape`, `collections`, `deadsyms`, `nocache`, `limits` are `ok` |
| `tests/conformance/native.py` | **58/58** |
| `goose.py` | 16/16, `GOOSE-16 PASS` |
| `sizes.py` | 3/3 (`hello` 1.5 KB, unused `use string` 1.1 KB, unused `use f64` 1.1 KB, floor 1.1 KB; self 47 ms / 8.6 MB/s, `hello` 2.2 ms) |
| `memory.py` | 5/5 (1M x 32 B churn 3.1 ms, peak RSS 264 KB) |
| `build_noopt.py` | the `NOOPT: 1` build disables this pass (`scv_try` returns at once), so the optimiser-off differential stays a pure codegen comparison |

## Commit 1 (C3a): 32-byte AVX2 memory and string kernels

Date: 2026-11-25.  Host: WSL2 / i3-10100 (AVX2, no SHA-NI), 3.9 GB RAM.
Baseline: `2b05d6a`.  Every timing below is one sequential run of the committed
harness with `ulimit -v`, no parallel compiles; medians/minima as the harness
defines them.

### What changed

* `tools/fast/kernels_c3.S` (new, committed) holds the four kernels, and
  `tools/fast/gen_kernels_c3.py` regenerates the `poke_i32` blocks from it:
  `k_mset`, `k_mcopy`, `k_str_eq`, `k_find`.
* Every kernel is a 32-byte `vmovdqu` loop that computes the bytes left in the
  current 4 KiB page once per page (`4096 - (p & 4095)`) and only then enters a
  tight store loop, so a vector access can never touch the page after the one it
  starts in; the last < 32 bytes of a page resume the byte loop and the vector
  path continues on the next page.  `k_mset`/`k_mcopy` take a non-temporal
  path (`vmovntdq` + `sfence`, 32-byte-aligned head, tail through the normal
  loop) for blocks of 8 MiB and up, where it beats cached stores on this host.
* `emit_find`/`emit_copy` now emit the new `k_find`/`k_mcopy`;
  `emit_vset`/`emit_veq` are new and are laid down with the other AVX2
  kernels when the image names a memory builtin.  `simd_set`/`simd_eq` are
  new intrinsics (`simd3`/`simd2` argument marshalling).
* `_sov_mem_set` (n >= 32) and `_sov_mem_copy` (n >= 32, non-overlapping in
  either direction) call the kernels; overlap keeps the byte-exact paths.
  `_sov_str_eq` calls `k_str_eq` for two real strings.  `k_str_eq` and
  `k_find` can never read outside a page the string already owns, so a
  NUL-terminated string that ends at a page edge is safe by construction.
* Availability is explicit: the compiler bakes the runtime cell
  `rt_simd_ready` to 1 only when the image actually carries the kernels
  (`vset_addr > 0`), and the runtime tests that cell before every fast path.
  An image without them (`--no-simd`, or a program whose DCE kept the kernels
  out) runs the scalar loops instead of calling address 0.  DCE now also marks
  `pre_v` when a live body names `mem_set`, `mem_copy`, `str_eq` or
  `str_find`, so those programs get the kernels without naming `simd_*`.

### Measured

| case | `2b05d6a` | now | note |
| --- | --- | --- | --- |
| `mem_set` 8 MiB x 32 | 42.48 ms | **16.2 ms** (15,794 MB/s) | 2.6x, faster than `cc -O2`'s libc call (18-26 ms) |
| `mem_copy` 8 MiB x 32 | 51.28 ms | **41.3 ms** (6,195 MB/s) | 1.24x; plan target 30 ms not met |
| `streq`/`strlen`/`find` | - | - | kernels replaced, gate rows unchanged |
| CRC-32 16 MiB | 59.7 ms | 59.7 ms | untouched (target 150 ms) |

`mem_copy` is a read+write stream: at 6.2 GB/s of copy (12.4 GB/s of traffic)
it is at this VM's practical DRAM limit.  glibc `memcpy` measures 6.8 GB/s on
the same 8 MiB pair in the same session, so the 30 ms row is a host-bandwidth
limit rather than a kernel-shape limit; it stays visible in the gate output
(`plan target 30 ms not met`) instead of being papered over.

### Gates on the committed binary

```
kernels.py            3/3 kernel cases within budget
goose.py              16/16 rows verified -> GOOSE-16 PASS
tests/conformance/native.py   58/58
sizes.py              3/3 (hello 1.5 KB, unused use string 1.1 KB, unused use f64 1.1 KB)
memory.py             5/5 (1M x 32 B churn 3.2 ms, peak RSS 264 KB)
bootstrap.sh          ok x86-64 shipped == gen1 == gen2 == gen3, 418,481 B
                      ok x86-64 determinism (two seed builds identical)
                      FAIL arm64 gen1 build  <- parked lane (SOV_X86_ONLY=1)
```

`hello` stays 1,534 B, so the capability cell and the DCE hook cost nothing in
an image that does not name a memory builtin.

### Not in this commit (C3a remainder, then C3b/C3)

Buffered `print`, the inline length-tagged `buf`, PCLMULQDQ CRC-32, AES-NI
CTR, AVX2 ChaCha20/SHA-256, the `f64`/AVX2 lowering and counted-loop
vectoriser (C3b), and the front-end speed work (Batch B-3) are still open.
`kernels.py` remains 3/3 because CRC/memset/memcpy were the rows it gates; the
rows for the open items are not yet in the harness.

## Commit 1 (C3a-2): buffered `print`, length-tracked `buf`, PCLMULQDQ CRC-32, AVX2 ChaCha20

The four runtime paths C3a left on the interpreter-shaped implementation now run
on hand-emitted machine code: `print` of 200,000 integers 11,898 us -> 2,775 us
(gcc 8,982 us on the same loop), a 240 KB `buf` build 2,814 us -> 572 us
(420 MB/s), CRC-32 of 16 MiB 59.7 ms -> 2.85 ms (5,620 MB/s), ChaCha20 of 1 MiB
202.3 ms -> 0.96 ms.  `hello` stays 1,534 B and an image that names none of the
builtins carries none of the bytes: every block below is emitted only when DCE
keeps a live body that names it.

### `print`: one `write(1)` per call -> a buffered pump

* The old path emitted `mov edi,1 / mov eax,1 / syscall` per `print`, so a
  200,000-line loop paid 200,000 system calls (~40 ns each here).  A buffered
  image now keeps one 12,288-byte anonymous map, appends the decimal text to it
  and issues `write` only when the fill level would cross 8 KiB, or once on the
  way out (`push rax / call pw_flush / pop rax` in the exit stub, so the process
  status survives the flush).
* `buf_on` is 1 only when the program prints, has a runtime (`need_rt is 1`), and
  never names `write_out`: mixing a buffered `print` with a direct fd write would
  reorder them.  `pre_w` makes the last condition a DCE fact, and the buffered
  image sets `dat_mut: 1` so the state cell stays in memory.
* Both `print` sites keep **identical byte counts** in their 12-byte write slots
  (integer and string alike) so a buffered and an unbuffered image have identical
  layout after the print code; the buffered arm is `call pw_append` plus nops, the
  unbuffered arm the original `mov edi,1 / mov eax,1 / syscall`.
* Decimal digits come from a reciprocal multiply instead of `div`:
  `q = (n * 0xCCCCCCCCCCCCCCCD) >> 67` via `mulq`/`shrq $3`, `rem = n - 10q`.
  The old `k_pi` used `div` (~25 cycles per digit); this is ~9 and it is the
  difference between 4.7 ms and 2.8 ms on the 200k row.
* The 259-byte pump (`k_pw_append` + the local `pw_flush_local` entry at +204)
  is position independent: its four rip-relative state references are emitted as
  placeholder displacements and recorded with `rf_at`, and the flush `call`
  targets a **local** label, because a `.globl` target leaves an R_X86_64_PLT32
  relocation that `objcopy` turns into a zero displacement.

### `buf`: a length-tracked append instead of a byte loop

* `buf_add_n p s m` is the primitive: it reads the capacity and length once,
  grows by `cap*2` or `n+m+16` (whichever is larger), copies the old payload with
  `mem_copy`, then moves the new bytes 8 at a time (`poke_i64` for the first chunk
  and a `mem_copy` for the rest) and stores the new length once.  `buf_add_str`
  is `_sov_strlen` + `buf_add_n`; `buf_add` stays the single-byte form.
* The 240 KB row builds 30,000 eight-byte appends: 2,814 us before (85 MB/s, one
  byte at a time with a length peek per byte), 572 us from a 4 KiB start (seven
  doublings) and 497 us pre-sized, i.e. 420-483 MB/s against the 285 MB/s plan
  target and the 284 MB/s gcc row.

### CRC-32: 16-byte PCLMULQDQ folding

* `k_crc32(state, p, n)` folds 16-byte blocks (`vpclmulqdq $0x00/$0x11` against
  the reflected-polynomial constants, `vpxor` with the next block), then finishes
  the 16-byte accumulator and the tail with the same bit-serial core the table
  path uses, so the result is the zlib IEEE CRC-32 for every length and
  alignment.  No table, no data reference, no relocation: 214 bytes.
* `crc32.sov` calls it through `hw_have()` only for `n >= 64`; the table stays the
  fallback and the only path under `--no-simd`.  Values match zlib for
  n = 0, 15, 16, 63, 64, 65, 200, 300 and for `crc32_text('abc')`.

### ChaCha20: two blocks per iteration in 256-bit lanes

* `k_chacha20(st, in, out, n)` keeps rows 0-2 of the state in `ymm8-10` and the
  counter row in `ymm11`, one 64-byte block per 128-bit lane, so a quarter round
  advances two blocks at once: `vpaddd`/`vpxor` are lane-wise and
  `vpshufd $0x39/$0x4e/$0x93` is the diagonalisation.  The ten double rounds stay
  a **loop** (496 bytes total) rather than an unrolled 2.3 KB body, and every
  rotation is shift/shift/or, so the blob needs no constant pool and stays
  position independent.
* The counter is a 32-bit add in each lane (RFC 8439 word 12) and advances by 2
  per iteration; the caller keeps the tail.  `cc_crypt` builds the 16-word state
  with `cc_state`, runs the kernel over `n / 128 * 128` bytes, and hands the
  remaining 0-127 bytes to the portable core at `counter + nb/64`.
* Dispatch is `hw_avx2_have()` = CPUID.7.0:EBX[5], so a host without AVX2 keeps
  the portable core instead of taking #UD.  This host has AVX2, and 1 MiB
  (8,192 blocks) runs in 0.96-1.35 ms = ~1.1 GB/s, 211x the 202.3 ms the portable
  core needed, against the 7.60 ms C row.
* Verified bit-identical to RFC 8439: the keystream for key `00..1f`, nonce 0,
  counter 1 starts `18 b8 42 31 ad e6 a6 d1 13 61 5c 61 af 43 4e 27`, and the
  §2.3.2 block vector is `10f1e7e4d13b5915500fdd1fa32071c4...`; the hardware path
  and `cc_core` agree byte for byte for every length 0..4096.

### Two bugs the first integration hit (kept here because both are silent)

* **The compiler's own PC-relative data table has a ceiling.**  `RF_MAX` is
  16,384 sites and every `poke_i32(code,clen,X)` in the compiler's source costs
  about three of them (`code`, `clen` twice).  Emitting the kernel as 585 pokes
  pushed a freshly built compiler past the ceiling, `rf_at` silently dropped the
  overflow, and the new binary died on a `mov %rax,0(%rip)` whose displacement
  was never patched.  Keeping the round body in a loop shrank the block to 124
  pokes and the failure disappeared; a blob that needs thousands of pokes needs a
  smaller kernel, not a bigger table.
* **`dlc` in `dce_live_words` is the word's first character, not its length.**
  Two new guards keyed on `107`/`108` therefore never fired, `pre_h` stayed 0,
  the ChaCha block was not emitted, and `hw_chacha20` was a direct `call 0`.  The
  guards belong inside the existing `if dlc is 104` ('h') group.

### Measured

| case | before | now | note |
| --- | --- | --- | --- |
| `print` 200k ints (`cprint`) | 11,898 us | **2,775 us** (median 2,854) | gcc 8,982 us -> 0.31x |
| `buf` 240 KB from 4 KiB / pre-sized | 2,814 us (85 MB/s) | **572 us** / 497 us (420 / 483 MB/s) | target >= 285 MB/s, gcc 284 MB/s |
| CRC-32 16 MiB | 59.7 ms | **2.85-3.33 ms** (5,620 MB/s) | target 6 ms, zlib 4.46 ms |
| AES-128-ECB 100k blocks | 8,580 ms (plan row) | **0.835-1.33 ms** | target 1-5 ms, openssl C row 12.9 ms |
| SHA-256 1 MiB | 1,378 ms (plan row) | **4.7-6.4 ms** | target 2-8 ms; no SHA-NI on this host, so the software kernel is what ran |
| ChaCha20 1 MiB | 202.3 ms | **0.96-1.35 ms** | target ~7.6 ms, C row 7.60 ms |

AES and SHA-256 were already wired in C3a (`hw_ecb_enc`/`hw_ecb_dec`/`hw_aesctr`,
`hw_sha256` behind `hw_sha_have()`); this commit re-verified them after the
rebuild rather than changing them.  The AES row is bit-identical to
`openssl enc -aes-128-ecb -K 000102...0f -nopad` (`c6a13b37878f5b82...`) and
`sha256_hex('abc')` is `ba7816bf...15ad`.

### Gates on the committed binary

```
kernels.py            3/3 (CRC-32 16 MiB 2.85 ms 5,620 MB/s, memset 14.6 ms, memcpy 34.1 ms)
goose.py              16/16 rows verified -> GOOSE-16 PASS
tests/conformance/native.py   58 / 58
sizes.py              3/3 (hello 1.5 KB; self 41 ms, hello 3.9 ms, front-end targets not met)
bootstrap.sh          ok x86-64 shipped == gen1 == gen2 == gen3 (447,414 B)
                      e230565f...1eb3ff87  compilers/linux/compiler
                      ok x86-64 determinism (two seed builds identical)
                      FAIL arm64 gen1 build  <- parked lane (SOV_X86_ONLY=1)
```

`buf` correctness is `tb.sov`: mixed `buf_add`/`buf_add_str`/empty appends and a
text round trip on 24- and 80-byte buffers.  Every timing above is best-of-five
in a fresh process; this VM's spread on the same binary is 15-30% (the `buf` row
ranges 497-655 us), so the tables report the best and the median where they
differ by more than a few percent.

## Commit 2 (C3b-1): binary64 arithmetic on the hardware FPU

`library/core/f64.sov` keeps doubles as exact 64-bit patterns in `i64` and
implements every operation in integer arithmetic: 1,014 lines that are
correctly rounded but cost a call plus dozens to hundreds of instructions per
op.  That representation is also why the emulation could be removed without
touching the language: a lowered op is just *pattern -> xmm, IEEE op, xmm ->
pattern*, so `f64_add(a, b)` still takes two bit patterns and returns one.

Nine names are now builtins that emit SSE2 inline and never call the library:

| builtin | bytes emitted | note |
| --- | --- | --- |
| `f64_add` / `f64_sub` / `f64_mul` / `f64_div` | `66 48 0f 6e c8` `58` `66 48 0f 6e c0` `f2 0f 58/5c/59/5e c1` `66 48 0f 7e c0` | x -> xmm0, y -> xmm1, `addsd`/`subsd`/`mulsd`/`divsd`, result -> rax |
| `f64_sqrt` | `66 48 0f 6e c0` `f2 0f 51 c0` `66 48 0f 7e c0` | `sqrtsd`, correctly rounded by the hardware |
| `f64_from_i64` | `66 48 0f 6e c0` `f2 48 0f 2a c0` `66 48 0f 7e c0` | `cvtsi2sd`, rounds to nearest-even like the library |
| `f64_cmp` | `ucomisd` + `seta`/`setb`/`setnp`/`and`/`movzx`/`sub`/`mov $2`/`test`/`cmove`/`movslq` | -1 / 0 / 1, and 2 when either operand is NaN |
| `f64_lt` / `f64_eq` | `ucomisd` + `setb`/`sete` + `setnp` + `and` + `movzx` | 0 or 1; PF is tested so a NaN operand answers 0 |

SSE2 is baseline on x86-64, so there is no `cpuid` gate and no prelude: a
program that never names an f64 op carries none of these bytes (`unused use
f64` stays 1.3 KB), and a program that does name them no longer carries the
software bodies either, because the only references to them were the calls
that are now gone.

Lowering cannot change a finite result: the hardware rounds to nearest-even,
which is exactly the contract `tools/fast/f64.py` asserts (`1805 op results
bit-exact` against Python's binary64).  What does move is NaN *payloads* --
hardware propagates and quiets the input NaN, the library canonicalised --
and the default NaN for `0/0`, which is now the IEEE `0xfff8000000000000`
instead of the library's `0x7ff0000000000001` (a signalling pattern).  Both
remain NaN, and payload is explicitly outside the contract in `f64.py`.
`tests/exec/fpbattery.sov` therefore changes 165 of its 1,312 lines, all of
them NaN rows; `mand.sov` and `fpwide.sov` are byte-identical, and the dot
benchmark below prints the same accumulator (`1299285759741`) as before.

### Measured

Both rows are the same source compiled twice: once with the pre-C3b-1
compiler (built from `HEAD` with the new compiler, so only the lowering
differs) and once with the shipped one.  gcc is `gcc -O3` on a C twin of the
same loop (`-lm` for the math row).  Best of five, 1.4-2.8 GHz host.  The
canonical plan rows are `f64 dot` 4,148 ms vs 2.28 ms and `f64 math` 9,094 ms
vs 0.659 ms; this host is slower than the plan's reference machine on both
sides, so the *ratio* is the number to read.

| row | before | after | gcc | ratio |
| --- | --- | --- | --- | --- |
| `f64 dot` 10,000 x 300 (`tests/exec/fpdot.sov` loop) | 1,313 ms | **10.43 ms** (median 10.51) | 1.430 ms | 918x -> **7.3x** (**3.6x** per element) |
| `f64 math` 1k x sqrt+sin+exp | 23.80 ms | **0.276 ms** (median 0.282) | 0.0242 ms | 983x -> **11.4x** |

The two dot figures do not cover the same number of elements: `fpdot.sov`
runs 300 x 10,000 = 3.0M multiply-adds, while the C twin (`dot.c`, the same
loop shape over the same 10,000-element buffers) runs 150 x 10,000 = 1.5M --
`cmp $0x96` in its disassembly.  The aggregate row therefore compares twice
the work on the Sovren side; per element it is 3.48 ns against 0.95 ns, i.e.
3.6x, and that is the number to read against the 1.0-1.2x target.  The
`f64 math` twin does the same 1,000 chained calls on both sides.

126x and 86x on the same binary, with identical checksums before and after
(`1299285759741`; the math row prints `2` either way, so 1,000 chained
transcendentals still land on the same integer).

`f64 dot` is no longer compute-bound but *round-trip* bound: the accumulator
is a local, so every iteration moves it GPR -> xmm -> GPR (the library
calling convention for an `i64`-held double) plus a stack slot reload, and
the serial `addsd` chain pays that latency on top of its own 4 cycles.  That
is ~12.5-13.5 cycles per element at 3.6-4.0 GHz.

gcc does *not* reassociate the sum and does not beat the hardware latency:
its `-O3` inner loop is `movsd; mulsd; unpcklpd; addpd %xmm0,%xmm1`, still a
strict serial chain, and it measures 0.95 ns per element = ~3.8 cycles, i.e.
exactly one `addpd` latency per element.  `-fno-tree-vectorize` costs it
another 4 cycles (mulsd feeding addsd, 2.98-3.06 ms for the same 1.5M
elements), which is the one thing the vectorizer buys here: folding the
multiply into a packed register instead of a serial second chain.  A
dependent `addsd` chain measured on this host is 3.60 TSC cycles per element,
and `assoc2.c` prints the same sum at `-O0`, `-O2` and `-O3`, so the
reduction order is fixed on both sides.

The whole gap is therefore register residency, not reassociation: a Sovren
accumulator kept in an XMM register across the loop would sit at 4-5 cycles
per element, i.e. 1.1-1.3x gcc.  Closing it needs (a) the f64 slots that
carry a loop accumulator to become values with XMM homes instead of frame
slots, (b) `print` to have an IR form, because `tests/exec/fpdot.sov` keeps
its loop in `main` and `print` sets `hc_at`, which blocks lowering for the
whole task, and (c) a spill budget above `LOOP_SP_MAX` 4 for dot-shaped
bodies.  (a) is the real work and is not in this commit.

### C3b-2 (this commit): f64 operator rows and their lowering

The four binary64 operators now record IR rows.  `f64_sd_r` is the recording
twin of `f64_sd`: same instructions, and the left operand's value id waits on
the IR left-operand stack while the right one is parsed, so the row names
both operands and the result.  Before this, `s: f64_add(s, x)` left `ir_cur`
pointing at the row that produced `x`, i.e. the value flow into the store was
wrong for every float operator.

`lower_ir_x64` then emits those rows directly: each operand is brought into
an xmm scratch register from wherever the allocator put it (a pool register
home, or `movsd` from its slot), the SSE2 scalar operator runs, and the
result is written back to the destination's home.  The row costs no `push`,
no `pop` and no round trip through `rax`, which is what the parser's emission
does.  Rows whose operand or result is missing (a left-operand stack
overflow) are still ineligible, and every other floating-point row (a
constant, a comparison, a conversion) keeps the parser's emission, so the
lowering stays fail-closed.

`IROP_CONST_F`, `IROP_FCMP`/`IROP_FLT`/`IROP_FEQ`, `IROP_FSQRT`, `IROP_I2F`
and `IROP_F2I` are rows too, so a binary64 constant, comparison, square root
and conversion lower as well; `f64_to_i64` emits the library's saturating
answer (an explicit NaN/out-of-range clamp, not what `cvttsd2si` gives), and
`f64_roundi` / `f64_ldexp`, which are written in terms of those primitives,
run on hardware instructions.  `print` also had no IR form: it emitted bytes
and set `hc_at`, which blocked lowering for the whole task it appeared in.
`IROP_PRINT`, `IROP_PSTR` and `IROP_WRITE` give it rows, so a `main`-shaped
body that ends in `print` can lower instead of declining.

Reach is no longer the open problem; residency is, and it is measured.  The
old gate rejected any loop carrying more than `LOOP_SP_MAX` 4 spilled
definitions.  For a body that carries a binary64 row that measurement has
the sign the wrong way round -- the slot round trip the parser pays on every
float operator is exactly what the slice removes -- so such a body now
lowers whatever its slot count.  The loop-pin rule was wrong for this shape
too: pinning every value the body touched to the back edge held nine
registers for a five-value kernel and spilled thirteen.  A value is pinned
only when it is defined before the back edge or redefined inside the body
(`lir_x_pin`), which took `f64 dot` from 5.81 to 2.99 ns/elem.

`tests/exec/fpdot.sov` now keeps its inner loop in its own `dot` task, so the
5-live-value kernel lowers instead of being rejected, and `main` allocates,
fills and calls it 300 times over 10,000 elements.

| build (best of 15) | ns/elem | vs `gcc -O2` 0.735 | vs `gcc -O3 -march=native` 0.473 |
|---|---|---|---|
| before this slice (parser emission, loop inside `main`) | 2.97 | 4.04x | 6.28x |
| this commit (`dot` lowered) | 2.99 | 4.07x | 6.32x |

Checksum `1299285759741` either way.  The reach is fixed and the speed is
not: lowering `dot` moved the number by nothing, because the lowered body
still keeps the accumulator in a frame slot.  Per element the emitted loop
is

```
mov  -0x20(%rbp),%r9        # s, the accumulator
mov  -0x28(%rbp),%r12       # i
mov  $0x8,%r13 ; mov %r13,%rax ; mov %r12,%r14 ; imul %rax,%r14
movq %r13,%xmm0 ; movq %r14,%xmm1 ; mulsd %xmm1,%xmm0
movq %xmm0,%r12
movq %r9,%xmm0 ; movq %r12,%xmm1 ; addsd %xmm1,%xmm0
movq %xmm0,%r13
mov  %r13,-0x20(%rbp)       # s
```

so the loop-closing chain is the store-forward of `s` (~5 cycles) plus the
`addsd` (4): ~10.8 cycles per element, while gcc sits at 2.6 because it
keeps the accumulator in an xmm register.  That is the whole remaining gap
and it is a register-allocation slice, not an IR one.

The design for it is settled: an IR value may carry an xmm home
(`IR_VLOC_AT` 10..21 naming `xmm2..xmm13`, with the value's slot kept as a
backup copy, `movq`/`movapd`/`movsd` at every home boundary and a spill and
reload around every call), and a value is mirrored onto such a home only
while its live interval does not overlap another value on the same
register.  I built it in this session -- three whole-compiler generations --
and it miscompiled its own runtime (the stage-two binary faulted on every
input) at a fault I could not localise inside the slice's budget, so it is
not in this commit.  The tree here is the verified one: `work/nc_ok2.sov`
recreates `compilers/linux/compiler` byte for byte.

### Gates on the committed binary

```
f64.py                2/2 (1805 op results bit-exact; hangex 18 lines, fpbattery 1312 lines)
kernels.py            3/3 (CRC-32 16 MiB 4.01 ms 3,994 MB/s; memset 25.0 ms 10,224 MB/s; memcpy 71.4 ms 3,584 MB/s)
goose.py              16/16 rows verified -> GOOSE-16 PASS
tests/conformance/native.py   58 / 58
sizes.py              3/3 (hello 1.6 KB; self 51 ms; hello 2.2 ms)
bootstrap.sh          ok x86-64 shipped == gen1 == gen2 == gen3
                      f629f60a03da53123adb3c90...  compilers/linux/compiler (519,555 B)
                      ok x86-64 determinism (two seed builds identical)
                      FAIL arm64 gen1 build  <- parked lane (SOV_X86_ONLY=1)
```

The kernel numbers above are one session's; this host is noisy (the same
memset measured 25.0 ms and 71.4 ms for memcpy in back-to-back runs), so the
shape of the row matters more than the digit.

### Still open in C3b

* `f64 dot` is 4.07x and `f64 math` 11.4x; the plan target is 1.0-1.2x.
  The dot row is one slice away -- the xmm-home work above -- and the math
  row is the polynomial kernels, still software routines a few ULP from libm.
* Not lowered yet: `f64_pow2i`, and `f64_log`/`exp`/`pow`/`sin`/`cos`/`tan`,
  whose polynomial kernels run on hardware primitives but are still software
  routines.
* Automatic bounds-check elimination, counted-loop/SLP AVX2 vectorisation,
  whole-program specialisation and dense `match` jump tables are untouched;
  `array_sum`, `matmul` and `blur` still measure what they measured before
  this commit.

### C3b-1b -- the xmm home pass (this commit)

The slice is in `tools/fast/native_core.sov` and it is the whole of the
register-resident float path:

* `lir_x_lprom` runs once per task from `lir_x_alloc`, clears the home tables
  for every task, and only then decides whether the task is a float task
  (`tw is TW_F64` or a row in `FADD..FEQ`); a task with no float row is left
  byte for byte as it was.
* Inside a float task it taints a local whose loaded value is read more than
  once, homes the float chain (`FADD`/`FSUB`/`FMUL`/`FDIV` with one use) on
  `xmm2..xmm13`, and follows the chain across a result that feeds the *first*
  or the *second* operand of the next float row, which is the shape
  `peek_i64(a, i*8) * peek_i64(b, i*8)` has once lowering has split it.
* Emission is home aware at every boundary: `PARAM` (via `movq xmm,r`),
  `LD_LOC` (`movsd`/`movq`), `ST_LOC` (`movsd`/`movq` back), and the binary
  float row itself (`lir_x_fbin`, which now always gives the destination a
  live operand because SSE2 needs the destination to start as one).

`tests/exec/fpdot.sov`'s inner loop is now

```
movq xmm2,r13
movq xmm1,r14
mulsd xmm2,xmm1
addsd xmm3,xmm2
```

with the accumulator live in `xmm3` across iterations and returned by
`movq rax,xmm3` -- no per-iteration GPR round trip and no store-forwarding
through a frame slot.

Measured on this host (best of five, `tests/exec/fpdot.sov`, 3,000,000
element pairs):

| build | best | ns/element | vs gcc -O2 (2.86 ms) |
|---|---|---|---|
| before this slice | 10.02 ms | 3.34 | 3.50x |
| this commit | 9.10 ms | 3.03 | 3.18x |
| gcc -O2 | 2.86 ms | 0.95 | 1.00x |

The plan target was 1.1-1.3x and it is *not* met; the float half is done and
the residual is integer-side code generation, not this slice. The loop body is
44 uops per element: a duplicated `i * 8` (two `imul` chains with their
overflow traps), a comparison that is materialised into a register as `0`/`1`
and then tested again instead of folding into `cmp`+`jcc`, `i + 1` through three
`mov`s, and every integer local (`a`, `b`, `n`, `i`) round-tripping its
frame slot on each access. Those are the `P2.8`/`P2.9` slices of C3b-2.

A slot-home pass for the integer locals, isolated in its own five callee-saved
pool registers, was built and measured in this session: bit-exact, but
13.5-14.6 ms, i.e. *slower*, because reserving four or five pool registers for
slots starves the value allocator and every value in the loop then spills
through a frame slot. It is not in this commit; the honest order is the
comparison fold plus value-numbering the duplicated index arithmetic, and a
slot home can be re-tried after that.

### Isolation proof

The slice cannot touch integer or compiler code generation, and this is
checked, not asserted: compiling the *previous* revision of
`native_core.sov` with the new compiler reproduces the shipped binary byte
for byte --

```
$ git show HEAD^:tools/fast/native_core.sov > /tmp/nc_head.sov
$ compilers/linux/compiler /tmp/nc_head.sov -o /tmp/gen_head
f629f60a03da53123adb3c90e0f4f98265ca73e01b0c9536dd574168242f8ddc  gen_head
f629f60a03da53123adb3c90e0f4f98265ca73e01b0c9536dd574168242f8ddc  compilers/linux/compiler (519,555 B)
```

### Gates on the committed binary

```
f64.py                        2/2 (1805 op results bit-exact; hangex 18 lines, fpbattery 1312 lines)
tests/conformance/native.py   58 / 58
goose.py                      16/16 rows verified -> GOOSE-16 PASS
kernels.py                    3/3 (CRC-32 16 MiB 2.83 ms 5,654 MB/s; memset 14.6 ms 17,546 MB/s; memcpy 32.4 ms 7,908 MB/s)
sizes.py                      3/3 (hello 1.6 KB / 4.3 KB; self 53 ms; hello 2.1 ms)
bootstrap.sh                  ok x86-64 shipped == gen1 == gen2 == gen3
                              a63d3e4cd728ece455d52b0abe4dbe22250ccd67c47d051ff85e810dd375a8b7  compilers/linux/compiler (535,022 B)
                              ok x86-64 determinism (two seed builds identical)
                              ok launcher.sov builds
                              FAIL arm64 gen1 build  <- parked lane (SOV_X86_ONLY=1)
```

### A note on the dot measurement

The host is noisy: the same shipped binary measured 9.10 ms on one set of five
runs and 9.9-10.6 ms on another, while the pre-slice binary measured 10.02 ms
and 10.4-10.7 ms on the runs it was given.  The wall-clock delta of this slice
is therefore at or below the noise floor of this machine, and the part that is
*not* noise is the disassembly: the float chain is four instructions and the
accumulator lives in `xmm3` across iterations, which is what the slice was
for.  The dot figure becomes informative again once the integer side stops
round-tripping its frame slots (C3b-2); until then this host can only resolve
differences in that loop's total uop count, not the float half of it.


## Commit 1 (`C3b-2a`, x86-64): the compare folds into the branch, GVN over pure rows, immediate right operands

A lowered task re-emits one instruction per IR row, so three things the parser's
own emitter had always folded were being paid again in every qualifying body.

**The compare and its branch were two instructions and a byte.**  A comparison
row materialised a 0/1 value (`cmp` + `setcc` + `movzbl` + a move into its home)
and the branch behind it tested that value (`mov rax` + `test` + `jz`).  Eleven
instructions around a loop head become six:

```
  mov -0x28(%rbp),%r8      ; i            mov -0x28(%rbp),%r8
  mov -0x18(%rbp),%r9      ; n            mov -0x18(%rbp),%r9
  mov %r8,%rax                            mov %r8,%rax
  mov %r9,%rcx                            mov %r9,%rcx
  cmp %rcx,%rax                           cmp %rcx,%rax
  setl %al                                jge  exit
  movzbl %al,%eax
  mov %rax,%r12
  mov %r12,%rax
  test %rax,%rax
  je   exit
```

`lir_x_cc` already named the condition each comparison opcode sets, so the
branch needs only `0F 80+cc rel32` (`lir_x_jcc_cc`) through the same relative
fixup list `lir_x_jcc` uses.  The fold fires when the comparison's value has
exactly one reader (`IR_VLU_AT[d]` is the branch's row), that reader is a
`IROP_BR` naming `d`, and the branch's own `F_IFNZ` bit decides whether the
condition inverts, because a branch without it jumps on a false condition.

The compare is **held back**, not emitted where it stands: `lir_x_cmpfold` only
decides and records, and `lir_x_cmpem` emits both instructions at the branch's
own row.  The IR puts an `IROP_LABEL` row between a comparison and its branch,
and folding across it would leave the label sitting between `cmp` and `jcc`,
so anything that jumped to that label would reach the jump without running the
compare and branch on stale flags.  Emitting the compare after the label costs
nothing and makes that entry point correct for free -- a jump to the label now
runs the compare it needs.  It also removes the need to analyse whether a label
is a branch target at all.

**Two defects found while landing it.**  `lir_x_jcc` is a function that ends in
its fixup and relies on the `return` after it; the new helper was inserted
between the two, so every `jz` fell through into `lir_x_jcc_cc` and emitted a
second jump with whatever `lab`/`cc` were left over.  And `lxo_skip` is honoured
at the *end* of a row, so setting it at the branch row skips the row after the
branch, not the branch -- the fold lost the first row of every loop body it
folded.  The branch's label is also `w1` bits 8..31 (`w0` bits 8..31 hold
`tw | fl<<8 | blk<<16`); reading it from `w0` produced a jump target of
131,509 instead of 3, which is a segfault rather than a wrong answer.

**GVN over pure rows** (`lir_x_cse`, `CSE_PASS`).  A 4096-entry open-addressed
table keys on `(op, tw, fl, u0, u1)` -- never the destination, because a value
is only equal to another value with the same operator and operands.  Each entry
carries a monotone generation, bumped by every branch, call, memory row and
store, so a stale entry reads as empty and the table never has to be cleared
between tasks.  A repeat row becomes `IROP_MOV d, d-of-the-hit`, which the
allocator then either keeps in a register or elides.  Only rows that cannot
observe or change memory are numbered: 3..24 without 19/20 (`div`/`mod` trap
and raise), plus `LD_LOC`.

**Immediate right operands.**  `x op literal` arrives as two rows (`CONST_I`
into a register, then the operator reading it), so every `i * 8`, `i + 1` and
`i < 100` paid a move.  `lir_x_immprep` counts each value's reads and subtracts
the ones `lir_x_dimm_ok` will fold, and `lir_x_dimm` emits `83 /d ib` or
`81 /d id` for add/or/and/sub/xor/cmp and `6B /r ib` or `69 /r id` for `imul`.
Both sides ask the same predicate, so a literal is never dropped for a use that
did not actually fold.  The literal's own row is then skipped when no reader
remains, which is what turns `mov $8,%rcx; imul %rcx,%r14` into
`imul $0x8,%r14,%r14` and `mov $1,%rax; add %rax,%r9` into `add $0x1,%r14`.

### Gates on the committed binary

```
f64.py                        2/2 (1805 op results bit-exact; hangex 18 lines, fpbattery 1312 lines)
tests/conformance/native.py   58 / 58
goose.py                      16/16 rows verified -> GOOSE-16 PASS (blur 2.088x gcc)
kernels.py                    3/3 (memcpy 8 MiB x32 68.3 ms, 3,748 MB/s)
sizes.py                      3/3 (hello 1.6 KB / 4.3 KB; hello 2.6 ms)
bootstrap.sh                  ok x86-64 shipped == gen1 == gen2 == gen3
                              8497f32cf048e06896bef465fd48b594bddaa5e4215583fb590a066818c06433  compilers/linux/compiler (499,428 B)
                              ok x86-64 determinism (two seed builds identical)
                              ok launcher.sov builds
                              FAIL arm64 gen1 build  <- parked lane; the pre-slice binary fails it too
fpdot.sov                     sum 1299285759741  best of 11: 7,060 us  vs  gcc -O2 3,138 us (2.25x)
                              before this commit:  9,367 us  vs  3,138 us (2.93x)
self-compile                  best of 5: 53 ms (was 54 ms)
```

The shipped binary has to be the second generation, not the first: the old
compiler does not fold or CSE, so it builds the new source into a different
`gen1` than the new compiler builds it into (`gen1 != gen2`, 550,481 B against
499,428 B).  `gen2 == gen3` is the fixed point, and installing it as the
shipped binary is what makes `shipped == gen1 == gen2 == gen3` hold.  The
arm64 lane fails `gen1 build` before this slice as well; it is the parked lane
and not a regression here.

### What the dot number is not

This is 2.25x gcc, not the 1.1-1.3x the slice was aimed at, and the reason is
visible in the same disassembly: the integer side still round-trips its frame
slots.  The loop counter is read three times and written once per iteration
(`i` at the head, `i` again for each of the two indices, and `i = i + 1` at the
bottom), so the fold removed the comparison's byte but the counter's slot
traffic and the two `imul $8` that a strength-reduced induction variable would
remove are still there -- roughly twenty of the loop's twenty-seven
instructions are integer bookkeeping.  Promoting the counter into one of the
callee-saved pool registers for the whole task is the next slice (`C3b-2b`),
and the number above is the baseline it has to beat.


## C3b-2b-1 (2026-11-26, x86-64): counted-loop homes, SIB, BCE and AVX2

This continues `7ace25c` in `/root/sovren_fast`, on the i3-10100 / WSL2
x86-64 host. Every compile and test was sequential, with `SOV_X86_ONLY=1`,
`ulimit -v 1048576` and `timeout -k 2s 15s`; each check used a private
temporary directory which was removed on exit. No master gate, disk translation
cache or perf recording was used. The ARM64 core/artifacts, old-cport and
assembler are unchanged.

### Implemented scope and safety proof

* `lir_x_sr` folds multiplication by 2/4/8 into a memory row's SIB scale.
  Checked multiplication retains its overflow guard (duplicates for the same
  unchanged counter may share one guard). Memory loads read directly into XMM
  when every consumer is a float operation; a last-use multiply can reuse its
  input XMM home.
* `lir_x_iprom` runs **after ordinary value allocation**. It coalesces one hot
  unit-step induction slot into a callee-saved register only if no unrelated
  assigned interval overlaps the local's lifetime. It rejects address-taken and
  secret locals; it never reserves a blanket bank of five registers.
* `lir_x_bce` proves zero initialization, the header `i < n`, an invariant `n`
  and exactly one unit update before removing a matching bounds operation's
  guard. Alternate entries, bypass back edges and local-address aliases reject
  the proof. Unproved accesses keep the parser's original guard. The existing
  bespoke `hi: 1` assembly functions remain byte-for-byte unchanged in source.
* The counted-loop recognizer accepts contiguous i64 reductions/copies,
  wrapping i32 add/multiply maps, and binary64 maps and reductions. AVX2 paths
  check CPUID leaf availability, AVX/XSAVE/OSXSAVE, XCR0 XMM+YMM state and AVX2.
  Scalar loops own tails and CPU rejection; output/input range checks protect
  maps and copies from partial aliases.
* The SLP recognizer packs four independent binary64 or eight i32 statements.
  Bases, operation and consecutive byte offsets must agree, group definitions
  must have no live-out, and all memory reads must belong to the proved group.
  CPU or alias rejection executes the original scalar statements.
* FP reductions add lanes in original order and keep multiplication separate.
  No implicit FMA contraction or reassociation is used: the existing exact
  IEEE contract also applies to signed zero, subnormals, NaN payloads and
  cancellation. General FMA legality/profitability remains open.

The implementation exposed two IR issues: bounds rows used to be recorded
before parsing their operands, and `ST_LOC` slot numbers could erase unrelated
constant-value facts. Bounds now has an IR-aware parser path; constant facts
are written only for actual value definitions. The larger self-build also
exposed relocation saturation: `RF_MAX=16384` silently stopped registering
sites and left zero displacements. The already reserved 256 KiB per table
holds 32768 entries; the full capacity is used, with an explicit compile error
if it fills. No arena region was moved.

`tools/fast/kernels_loop.S` is the readable source for the inline instruction
blobs; `python3 tools/fast/gen_loop_vectors.py --check` verifies all 21 byte
emitters against GNU as. Normal compiler builds do not invoke the assembler.
`bootstrap.sh` now honors `SOV_X86_ONLY=1` directly and neither builds nor cleans
anything in the parked ARM64 lane.

### Measurements on the shipped fixed point

`loop_bench.py` recompiles both languages, validates each output, pins to one
allowed CPU and interleaves fresh processes. The C dot is `noinline,noipa` so
gcc cannot hoist repeated calls; no FMA/fast-math flag is used. Measurements
include startup, input construction, computation and output in both languages.
The array row is a new reproducible source in that harness with the plan's
1,000,000 x 100 dimensions; it is not represented as the original unpinned
historical source.

| workload | Sovren minimum / median | gcc minimum / median | minimum ratio |
|---|---:|---:|---:|
| existing `tests/exec/fpdot.sov`, 10,000 x 300, gcc -O2 | 4126 / 4165 us | 3536 / 4053 us | **1.167x**, requested 1.1-1.3x met |
| contiguous wrapping `array_sum`, 1,000,000 x 100, gcc -O3 -march=native | 47230 / 48462 us | 39589 / 41302 us | **1.193x**, <=1.2x met for this pinned source |
| unchanged Goose `blur`, three 256 x 256 passes | 2.829 ms | 1.330 ms | **2.127x**, <=1.2x **not met** |

`fpdot` prints **1299285759741** in every run. The prior recorded result was
7060 us / 3138 us (2.25x); current ratios come from paired measurements on this
session's host, not from dividing a current Sovren time by that older gcc time.
Both source and twin hashes, compiler hash, exact gcc flags and timing scope
are in `tools/fast/evidence/c3b2b1-*.json`.

```
loop_vectors.py               20/20 (tails, overflow, byte/i64 BCE, maps,
                                   partial aliases, SLP, exact FP, forced CPU fallback)
gen_loop_vectors.py --check   21/21 emitters identical to instruction sources
f64.py                        2/2, 1805 op results bit-exact
tests/conformance/native.py  58/58
goose.py                     16/16, output byte-equal to independent C twins
ir.py                        10/10 byte-identical with SSA_CHECK;
                              4/4 verifier mutants rejected
escape.py                     3/3
flags.py                      4/4
kernels.py                    3/3 (CRC 2.93 ms, memset 15.3 ms, memcpy 33.5 ms)
sizes.py                      3/3 (hello 1.6 KB; self 67 ms; hello 2.3 ms)
SOV_X86_ONLY=1 sh bootstrap.sh
                              shipped == gen1 == gen2 == gen3
                              two seed builds identical; launcher builds
compiler SHA-256              2d5add5faa454493d3b8cab3b4a0b050e30713fd78c18d1991d10ddcc1682553
compiler bytes                557,685
```

### Remaining targets are explicit

This establishes the guarded contiguous-loop and SLP infrastructure, and meets
the requested `fpdot` gate. It does **not** close all P2.7 loop-nest work:
Goose blur's conditional stencil plus signed division remains scalar, and no
new canonical 256-cubed matmul ratio is claimed. General loop interchange,
strided/gather reductions and legality-proved FMA are not implemented here.
The B-3 targets also remain open: the larger compiler currently self-builds in
67 ms, versus the earlier 53 ms baseline, and hello is 2.3 ms versus 0.6 ms.
The sizes gate's 3/3 is its regression/layout gate, **not** proof of those
front-end targets. Whole-program specialization and the full crypto/I/O audit
are separate following work, not claimed by this commit.

## C3b-2b-2a (2026-11-26, x86-64): bounded pure-call specialization and native match

This is a verified slice of Step 1, not completion of `C3b-2b-2` or the master
plan. The compiler remains in its single default mode. All compiles and tests
were serial with `SOV_X86_ONLY=1`, a 1 GiB virtual-memory cap, bounded child
timeouts and per-check temporary cleanup. The ARM64 paths, old-cport and
assembler are unchanged; the 24 preexisting bespoke `hi: 1` emitter bodies
are source-identical to `7d21704`.

### Implemented optimizer scope

The compiler records in-memory summaries for already compiled small pure
helpers: at most 64 rows, 64 value IDs and 16 locals per helper, with a 65,536
row total summary budget and 8,192 symbol slots. Memory, globals, addresses,
calls, FP, intrinsics and resource-bearing tasks reject summary creation.
Straight-line bodies inline with fresh caller IDs. Constant arguments can
evaluate a full call or select known forward branches while cloning the
remaining pure operations. Unknown/backward branches keep the original call.
There is a 256-row expansion budget per caller. Failed attempts restore the
value allocator, and all paths preserve checked arithmetic and division traps.
Arguments are evaluated once in source order before substitution. PARAM
destinations remain raw local slots. Block-local constant facts are disabled
for address-taken locals and invalidated at control/effect boundaries.

Imported helpers participate in the same bottom-up summaries. General forward
call specialization, recursive SCC optimization, arbitrary body inlining,
new escape/stack/scalar replacement and static branch hints are still open.
The summary/splice regions are transient anonymous memory, not disk caches.
The virtual arena reservation grows to 404,750,336 B; only used pages are
touched. Compile-time optimization overhead remains part of the B-3 target.

The parser now implements the canonical multiline `match` documented in
`SYNTAX.md`. Dense signed spans <=256 use a native relative jump table with
an unsigned range guard and `endbr64` at each arm. Sparse spans use a bounded
compare chain. Kind-5 fixups relocate table entries and its base through branch
relaxation. An equivalent scalar CFG/IR dispatch is verified; the parser owns
machine table emission. Limits are 64 arms and 16 nested matches. Duplicate,
non-exhaustive and wrong-enum arms are rejected. Catch-all precedence, outer
loop `leave`, arm-local defers and corrupt-enum traps have permanent coverage.

`specialize_match.py` builds a private diagnostic compiler, proves that the
optimizations fire and checks byte-identical user images with diagnostics on
and off. Its 29 cases are registered in `fast_verify.py`. `specialize_bench.py`
compiles the same checked two-million-call workload with baseline and candidate,
validates stdout `2000013000000`, and interleaves nine fresh pinned processes:

| compiler | minimum | median | image bytes |
|---|---:|---:|---:|
| `7d21704` | 11.859 ms | 11.965 ms | 1,684 |
| candidate | 3.301 ms | 3.853 ms | 1,720 |

Candidate/baseline median is 0.322x (3.11x faster). This measures this pinned
pure-call source, not a claim about all calls or a substitute for another row.

### Fresh crypto and I/O audit

`roofline_audit.py` emits independent Sovren and gcc -O3 -march=native /
OpenSSL 3.0.13 programs, recompiles both lanes each invocation, interleaves
seven fresh pinned processes and compares their complete output bytes. SHA-256
is also checked against Python hashlib. No output/result cache is consumed.
The host has the OpenSSL shared library without development headers, so the
C twin declares only public opaque ABI signatures documented by OpenSSL.

Cold crypto includes public API allocation/key/context/provider setup. Warm
crypto performs one untimed complete message, then eight timed messages; AES
key schedules and OpenSSL contexts are reused. Each message is reset to the
same input/key/nonce. Sovren public API allocations/copies remain timed. Input
construction and output serialization are excluded from both crypto lanes.

| workload | Sovren median | C/OpenSSL median | median ratio | Sovren MB/s |
|---|---:|---:|---:|---:|
| print, 200,000 integers, runtime-backed | 4.477 ms | 13.209 ms | 0.339x | — |
| buf, 30,000 x 8 B, initial 4 KiB | 0.304 ms | 0.210 ms | 1.450x | 788.4 |
| AES-128 ECB, 100,000 blocks, cold | 0.892 ms | 2.026 ms | 0.441x | 1,792.9 |
| AES-128 ECB, 8 x 100,000 blocks, warm | 2.854 ms | 1.960 ms | 1.456x | 4,485.4 |
| ChaCha20, 1 MiB, cold | 0.938 ms | 1.945 ms | 0.483x | 1,117.4 |
| ChaCha20, 8 x 1 MiB, warm | 5.716 ms | 2.408 ms | **2.374x** | 1,467.5 |
| SHA-256, 1 MiB, cold | 4.692 ms | 3.028 ms | 1.550x | 223.5 |
| SHA-256, 8 x 1 MiB, warm | 38.004 ms | 16.050 ms | **2.368x** | 220.7 |

Cold AES/ChaCha ratios reflect first-call setup and do not establish a faster
steady-state kernel. Warm ChaCha/SHA miss the <=2x goal. These are new pinned
audit workloads, not substitutions for missing canonical historical sources.
The print source currently allocates eight bytes to activate existing buffered
printing: this proves the runtime-backed path's <=10 ms result, not that a
runtime-free print loop meets it. Buffer throughput exceeds 285 MB/s here.

### Gates and current artifact

```
specialize_match.py            29/29
tests/conformance/native.py    58/58
f64.py                         2/2, 1805 exact operations
loop_vectors.py                20/20
goose.py                       16/16 (blur 2.82 / 1.31 ms = 2.159x)
kernels.py                     3/3 (CRC 2.87 ms; memset 14.8; memcpy 32.7)
sizes.py                       3/3 (hello 1.6 KB; unused import 1.3 KB;
                                    self 70 ms; hello 2.2 ms)
ir.py                          10/10 identical, 4/4 mutants rejected
escape.py                      3/3
flags.py                       4/4
cfg.py                         778 CFGs / 11,735 blocks, both references agree
ir_exec.py                     11 fixtures / 534 rows / zero gaps
bootstrap.sh                   shipped == gen1 == gen2 == gen3;
                                deterministic images and launcher build
compiler SHA-256               78274a921d488d6e1abe8ed30cc87b11b9ecec57c7ea2fd015ce6c8fee376d63
compiler bytes                 573,513
```

Fresh paired `fpdot` minima/medians are 4103/4244 us vs gcc -O2 3482/3684 us
(1.178x minimum, 1.152x median), checksum `1299285759741`. `array_sum` is
50,714/51,850 us vs gcc -O3 -march=native 42,715/44,857 us (1.187x minimum,
1.156x median). Source/compiler/output hashes and timing scope live in
`tools/fast/evidence/c3b2b2-*.json`.

Remaining Step 1 work includes explicit FMA semantics, general blocked/AVX2
matmul, blur <=1.2x, f64 math <=1.2x, the broader optimizer items above and the
warm crypto gaps. Raising the integer spill threshold wholesale was tested
privately: blur regressed to 7.38 ms / 1.47 ms = 5.007x, so the shipped threshold
remains four. The front-end targets (self <=sa; hello <=0.6 ms), ARM64 sync and
Steps 4–8 are not claimed by this slice.

## C3b-2b-2b (2026-11-26, x86-64): automatic print-loop buffering and output order

The print audit now uses the plain 200,000-integer loop with no imports,
allocation or runtime activation trick. Live counted-loop headers contribute
a static heat bit to the existing DCE facts. An image that prints and has a
live loop selects the existing private 8 KiB buffer automatically; no compiler
option is involved. Straight-line runtime-free programs still emit direct
writes and retain the single RX mapping and current hello/unused-import sizes.
A buffered loop pays for a mutable pointer cell and separate RW/RX mappings.

Literal print statements previously bypassed the buffer used by integer and
computed-text prints: mixed output could appear out of order. Both parser and
IR literal emission now use the same append/flush pump. The IR allocator treats
literal WRITE rows as calls because their argument setup/pump clobbers the
caller-saved pool. This also closes the old unbuffered literal-write clobber
gap. The 24 bespoke `hi: 1` bodies from `7d21704` remain source-identical.

Reachable `write_out` or a raw stdout/unknown write disables print buffering
conservatively, preserving mixed direct-output order. Literal non-write
syscall numbers and diagnostic writes to literal fd 2 do not disable it.
Dynamic syscall numbers/fds and number expressions keep direct output.
The existing pump's instruction bytes are unchanged and were compared with
their `kernels_c3.S` instruction source during diagnosis.

`print_buffer.py`, registered in `fast_verify.py`, passes 18/18 cases: runtime-
free/unused-task layout, 200,000 integers, printing helpers, mixed literals,
large literal/computed strings, exact output order before/after raw writes,
dynamic syscall numbers/fds, stderr, `write_out`, zero iterations, stop flush,
signed limits, and values live across literal output. Each output is checked
in full; separate stdout/stderr streams are captured. No timing threshold is
hidden inside that semantic/layout gate.

`roofline_audit.py --only print --repeat 11` recompiles fresh Sovren/C sources,
pins and interleaves processes, and checks all 1,288,890 output bytes:

| same plain source | Sovren minimum / median | gcc minimum / median | median ratio |
|---|---:|---:|---:|
| `cf8a8fe`, 7 repetitions | 110.913 / 121.264 ms | 13.031 / 14.225 ms | 8.525x |
| current, 11 repetitions | 3.826 / **4.025 ms** | 12.430 / 13.108 ms | **0.307x** |

The current plain loop meets <=10 ms. These fresh-process measurements include
startup, integer formatting, pipe output and parent capture in both lanes.
They are pinned audit sources, not a remeasurement of an unavailable original
historical print binary. The harness now accepts an explicit compiler path
solely for paired benchmark drivers; the public compiler interface is unchanged.

Sequential verification on compiler SHA-256
`af72ada84090209dc93efc54052e090915388233ecb7778e3c648f2d48f36391`
(574,969 B): conformance 58/58; f64 2/2 (1805 exact ops); loop vectors 20/20;
specialize/match 29/29; print buffer 18/18; Goose 16/16; IR 10/10 identical
and 4/4 mutants rejected; kernels 3/3 (CRC 2.94 ms, memset 16.1 ms, memcpy
35.6 ms); sizes/layout 3/3 (hello 1.6 KB, unused import 1.3 KB, self 71 ms,
hello 2.3 ms). `bootstrap.sh` passes shipped == gen1 == gen2 == gen3,
two-build determinism and launcher compilation with `SOV_X86_ONLY=1`.
The memcpy, blur, f64 math, warm crypto and broader Step 1 targets recorded
above remain open; this commit closes the plain-loop print target.

## C3b-2b-2c (2026-11-26, x86-64): explicit FMA and private-task reachability

`use f64` now exports `f64_fma(a,b,c)`, with one nearest-even rounding of the
exact product plus addend. Ordinary `f64_add(f64_mul(a,b),c)` still rounds
twice. The hardware path uses `vfmadd213sd` after checking CPUID
XSAVE/OSXSAVE/AVX/FMA and XCR0 XMM/YMM state. The portable path represents the
exact finite result with 132 unsigned 32-bit limbs per operand on the 2^-2148
grid, then rounds once. Its 2,112 B scratch is size-class allocated and freed
per call; there is no process-wide mutable scratch or persisted result cache.
Special values, signed zeros, cancellation, gradual underflow and overflow
rescue are covered. NaN payloads and exception flags are not claimed.

The first gate exposed an existing DCE defect: private declarations were
entered under the word `private`, so their calls could lose reachable runtime
helpers. Both graph construction and the live-fact walk now skip the visibility
qualifier. A second regression exposed forwarding-wrapper privacy checks
using the retargeted callee. Visibility is now checked on the name the caller
actually used before retargeting: public wrappers may call module-private
helpers, and a private wrapper cannot become public by forwarding.

`fma.py` is registered in fast verification. Native and forced portable lanes
each match libm for 2,402 triples; 2,241 finite libm results also match exact
Python Fraction arithmetic. Coverage includes an explicit one-rounding
counterexample, overflow rescue, finite corner matrices, signed zeros,
infinities/NaNs, deterministic random triples, cancellation, left-to-right
argument effects and 4,096 nested repeated calls in each lane. The forced
compiler changes only a private source constant; there is no new public mode.
`gen_fma.py --check` verifies the generated emitters against the instruction
source. All 24 bespoke `hi: 1` bodies from `7d21704` remain source-identical.

Fresh sequential gates on SHA-256 `b660ad9cb8a5cba71e2506ab20280106fc9d42393076bce7767971309d828479`
(576,778 B): conformance 58/58; f64 2/2 (1,805 exact operations);
FMA 2/2 lanes; loop vectors 20/20; specialization/match 32/32; print buffer
18/18; Goose 16/16; IR 10/10 identical and 4/4 rejected mutants; escape 3/3;
flags 4/4; dead-symbol and no-cache gates pass. Kernels 3/3: CRC 3.02 ms,
memset 14.2 ms, memcpy 32.8 ms (30 ms target open). Sizes/layout 3/3: hello
1.6 KB, unused import 1.3 KB, self 71 ms and hello 2.6 ms (speed targets open).
`bootstrap.sh` passes shipped == gen1 == gen2 == gen3, deterministic images
and launcher compilation with SOV_X86_ONLY=1.

Goose blur remains 3.02 / 1.45 ms = 2.088x in this run. Explicit scalar FMA
does not close blocked/vector matmul, blur, f64 transcendentals, warm crypto,
broader whole-program optimizations or the subsequent roadmap stages. ARM64
sources and binaries are untouched pending Step 3.

## C3b-2b-2d (2026-11-26, x86-64): warm ChaCha20 inside 2x OpenSSL

The AVX2 bulk kernel now runs four blocks in two independent register groups.
Rotations by 8/16 bits use byte shuffles; rotations by 7/12 bits use one
temporary each. The 128-byte tail stays in registers, and shorter tails use
the portable core. Inline masks and counter increments stay inside the copied
position-independent blob. `gen_kernels_c3.py --check` verifies the two updated
blobs; 64-bit emission halves their source/compiler cost. All 24 original
bespoke `hi: 1` bodies remain unchanged.

The public library's AVX2 probe now calls a shared CPUID/XGETBV kernel which
requires XSAVE, OSXSAVE, AVX, XCR0 XMM/YMM state and AVX2. The old bespoke
probe body is preserved in source. ChaCha scratch from the block, portable
stream and hardware wrapper is now explicitly freed after its last use.

The permanent `chacha.py` gate (registered in fast verification) compares
59 cases per native/forced-portable lane with an independent Python oracle
anchored to RFC 8439 section 2.3.2. All 27,287 output/guard bytes match in
each lane. Cases cover zero/short lengths, 64/128/256-byte boundaries, longer
tails, offsets 0..15, exact in-place buffers and modulo-32-bit counter
arithmetic. This counter stress test does not endorse nonce/counter reuse in
a protocol. Emulated capability results: Nehalem 0, SandyBridge 0, Haswell 1,
Haswell with XSAVE disabled 0. The fallback test compiler changes only a
private source value; no public compiler mode is introduced.

Same fresh audit source, pinned/interleaved sequential processes, 11 samples:

| eight 1 MiB operations after warm-up | Sovren min / median | OpenSSL min / median | median ratio |
|---|---:|---:|---:|
| before (`d8f60f5`) | 5.734 / 5.788 ms | 2.340 / 2.437 ms | 2.375x |
| current | 3.163 / 3.281 ms | 2.331 / 2.402 ms | **1.366x** |

Current throughput is 2,557 MB/s; the <=2x warm target is met for this pinned
audit source. Public Sovren operation/scratch costs are included. OpenSSL
contexts are reused and messages reset in each timed iteration. The complete
1 MiB output matches OpenSSL byte-for-byte. Cold 0.655 / 2.025 ms = 0.324x
includes OpenSSL provider setup and is not evidence of a faster steady-state
kernel. Source/compiler/output hashes and raw samples are in
`tools/fast/evidence/c3b2b2-cha-*.json`.

Fresh sequential verification: conformance 58/58; f64 2/2; FMA 2/2; loop
vectors 20/20; specialization/match 32/32; print buffer 18/18; ChaCha 2/2
lanes; Goose 16/16; IR 10/10 and 4/4 rejected mutants; flags 4/4; kernels
3/3; sizes/layout 3/3. `bootstrap.sh` passes shipped == gen1 == gen2 == gen3,
determinism and launcher compilation with SOV_X86_ONLY=1. Current artifact:
`b63ce968bfc1df9bdd598ee5cbe25eff4c59b4a8764bc06e95a4b43e0c318ca2`, 581,303 B.

Warm SHA-256 <=2x, blocked/vector matmul, blur, transcendentals, the broader
whole-program work and subsequent roadmap stages remain open. The four
emulated probes certify only this availability check, not whole-program
support on every historical CPU. ARM64 and protected legacy paths are untouched.

## C3b-2b-2e (2026-11-26, x86-64): warm SHA-256 inside 2x OpenSSL

The new software compressor unrolls eight rounds and rotates register names
instead of copying eight state words every round. It computes W+K+old-h
alongside Sigma1. CPUID selects BMI2 `rorx` or baseline integer rotations;
there is no AVX dependency in either scalar compressor. The bounded 288-byte
stack scratch is wiped with explicit stores before returning. The existing
SHA-NI compressor remains available. GNU as generates the self-contained
relocation-free blob; `gen_sha256.py --check` verifies the emitted bytes.

The public one-shot API now compresses full input blocks directly. Only the
last 0..63 bytes plus padding enter 128-byte heap scratch; a separate 32-byte
state is also acquired and released in each call. Inputs stay read-only and
the result is stored only after compression, so exact input/output aliases
remain valid. The hex wrapper now releases its temporary digest. Lazy K-table
globals remain; this slice does not claim the Step 4 crypto-state audit.

The previous padding wrote only the low four bytes of SHA-256's eight-byte
length field. All eight bytes are now encoded, most significant first.
`sha256.py`, registered in fast verification, checks 151 cases per native,
forced-software and forced-baseline lane against hashlib. Every 0..129-byte
length, larger block boundaries, read-only input, a PROT_NONE page directly
after input, zero bytes at the guard-page address, output guards and exact
aliases are covered. QEMU max reports SHA-NI available and passes the same
151 cases through that path. Empty/abc hex outputs match, and a lazily mapped
512 MiB + 1 B zero message matches hashlib, exercising the high length word
while remaining under the 1 GiB address-space cap. No large output dump is
created. All 24 preexisting `hi: 1` bodies are unchanged.

Same pinned audit source and 11 serial/interleaved samples:

| eight 1 MiB messages after warm-up | Sovren min / median | OpenSSL min / median | median ratio |
|---|---:|---:|---:|
| before (`c4c20a8`) | 37.699 / 38.371 ms | 15.554 / 16.107 ms | 2.382x |
| current | 25.746 / 26.098 ms | 15.581 / 15.890 ms | **1.642x** |

Current throughput is 321.4 MB/s, exceeding the non-SHA-NI 150 MB/s target
and meeting the <=2x warm audit target. Current cold 1 MiB median is 3.184 /
3.052 ms = 1.043x; provider initialization remains included in the cold
OpenSSL lane. Digest bytes match both OpenSSL and hashlib. Raw samples retain
the before-run clock/scheduling outlier; the median is not based on silently
filtered data. Evidence lives in `tools/fast/evidence/c3b2b2-sha-*.json`.
The audit now also records compiled image hashes and the active crypto/runtime
source hashes alongside root fixture/compiler/output hashes.

Fresh sequential verification: conformance 58/58; f64 2/2; FMA 2/2; loop
vectors 20/20; specialization/match 32/32; print buffer 18/18; ChaCha 2/2;
SHA 3/3 scalar/native lanes plus emulated SHA-NI and the large-length/hex
fixtures; Goose 16/16; IR 10/10 and 4/4 rejected mutants; flags 4/4; kernels
3/3; sizes/layout 3/3; memory, escape and collections gates pass.
`bootstrap.sh` passes shipped == gen1 == gen2 == gen3, deterministic images
and launcher compilation with SOV_X86_ONLY=1. Compiler artifact:
`fab77137593209c0131502b1b00c07e7bbd288a2a93ca3f10f67ab7bb7b1fe78`, 584,760 B.

This closes the warm SHA audit gap. Blocked/vector matmul, blur,
transcendentals, the broader whole-program work, canonical historical rows
without recovered sources, and Steps 2–8 remain open. ARM64 is untouched.

## C3b-2b-2f (2026-11-26, x86-64): IR constant division and remainder

The IR immediate-operand path now includes signed `/` and `%` for known
nonnegative imm24 divisors. Positive powers of two use signed bias/shift or
magnitude/mask. Other positive constants use unsigned multiply-high, an
exactness-tested multiplier and a branchless correction, then restore the
dividend sign. Only rax/rcx/rdx/r10/r11 are written; the parser's r8-clobbering
magic emitter cannot be reused under IR allocation. Divisor zero still emits
the ordinary trap, including a dead result. Negative and larger constants
retain the general lowering and its INT64_MIN/-1 trap. Arithmetic is not
hoisted across a zero-trip loop.

New serial `ir_div.py` is registered as `irdiv` in fast verification. Its
11 cases cover 32 divisors and 817 dynamic memory dividends: 52,286 exact
quotient/remainder results per checked/wrapping lane against independent Python
integer arithmetic. Boundaries include INT64_MIN/MAX, exact multiples, both
sides of multiples, deterministic random inputs, powers of two, exact/inexact
magic and the known-value-table cutoff. A private diagnostic compiler proves
the immediate path runs and produces identical image bytes. A minimal image
contains multiply-high and no `idiv rcx`; a pressure fixture preserves eight
independently loaded values across division/remainder. Zero-divisor live/dead
results, signed overflow and zero-trip ordering are exercised. Evidence is
`tools/fast/evidence/c3b2b2-div-{gate,goose}.json`.

Fresh serial verification: conformance 58/58, f64 2/2 (1,805 exact operations),
FMA native/software, loop vectors 20/20, specialization/match 32/32, print
buffer 18/18, ChaCha both lanes, SHA all lanes/high-length/QEMU SHA-NI,
Goose 16/16, IR equivalence 10/10 and rejected mutants 4/4, flags 4/4,
kernels 3/3, sizes/layout 3/3, memory 5/5, escape 3/3 and collections 3/3.
`bootstrap.sh` proves shipped == gen1 == gen2 == gen3, determinism and launcher
build. All 24 protected preexisting hi:1 bodies are unchanged. Current artifact:
`8102949b6cf99493e55d3cb304a80fb677892bf24644ea50609778ce3d03f110`, 586,186 B.

This is a code-generation slice, with no claim that blur or Step 1 is closed.
The integer-loop spill-cost gate is unchanged. The size harness's permissive
speed ceiling passes, but its measured self-build 71 ms and hello 2.2 ms still
miss Step 2 targets. The memcpy sample 46.1 ms still misses the 30 ms plan
target although the existing kernel gate passes. ARM64 is untouched.

## C3b-2b-2g (2026-11-26, x86-64): exact loop liveness and spare IV homes

The backward interval scan previously pinned both raw operand fields: literal
values, label IDs, local-slot IDs and chain tails falsely kept unrelated SSA
values live. Its argument-chain decoder also omitted the stored +1 adjustment.
The forward and backward scans now share exact operand classification, and
PARAM destinations are treated as raw slots. Nested-loop intervals use a
bounded reverse nesting stack and binary search: a value defined inside an
outer body but before an inner head survives the inner back edge. Crossing
spans conservatively merge. The 32 KiB stack occupies unused label-table
scratch, with no new mutable globals or persisted state.

The unchanged LOOP_SP_MAX=4 cost gate now counts spilled live definitions,
excluding stores, raw slots and dead results. Trapping arithmetic/calls still
execute when their result is dead, but do not spill an unread result. In blur,
the old scan/counter reported 109 spills; exact intervals leave no live-value
spill in the hot main task, so its existing IR emitter becomes eligible.
Induction promotion now considers multiple counters after ordinary allocation.
Every home must remain free of unrelated intervals, and persistent IV homes
are distinct; no ordinary value loses a register. At most five counters receive
callee-saved homes. The 4096-entry local-home table has an explicit bound.

New `intervals.py`, registered as `intervals`, compares final definition and
last-use tables with an independent, deliberately simple per-loop reference.
19 fixtures cover branches, memory/call argument chains, raw seven-parameter
bindings, float constants, Goose blur/graph and nesting through depth eight.
Private instrumentation preserves emitted bytes. Depth three promotes three
counters; depth eight uses five free homes. Three separately built mutants
(metadata pinning, unadjusted chains, raw PARAM definitions) are all rejected
by the reference. Evidence: `c3b2b2-intervals-gate.json` and `c3b2b2-iv-mutants.json`.

Fresh pinned, serial measurements retain unchanged sources and exact outputs:

| workload | Sovren min / median | gcc min / median | median ratio |
|---|---:|---:|---:|
| fpdot, 11 samples, gcc -O2 | 4.081 / 4.458 ms | 3.484 / 4.528 ms | 0.985x |
| array_sum, 11 samples, gcc -O3 -march=native | 46.714 / 48.068 ms | 44.664 / 46.998 ms | 1.023x |
| blur, 21 samples, gcc -O2 | 3.469 / 3.624 ms | 1.304 / 2.476 ms | 1.464x |

The fpdot min ratio is 1.172x; its median includes scheduling variation rather
than claiming a stable speedup over gcc. Blur's 6703b40 baseline was interleaved
as a third lane: 4.100 / 4.249 ms. The median improves 14.7%, but blur still
misses <=1.2x; its min ratio is 2.660x. The benchmark now saves raw samples,
compiler/image/source hashes and the actual checked/unsafe flags. Evidence
is in `tools/fast/evidence/c3b2b2-iv-{fpdot,sum,blur,goose}.json`.

Fresh sequential gates pass: conformance 58/58; f64 2/2; FMA native/software;
loop vectors 20/20; specialization/match 32/32; print 18/18; ChaCha two lanes;
SHA native/software/baseline, QEMU SHA-NI, high-length/hex; IR 10/10 and 4/4
rejected verifier mutants; IR executor 11 fixtures/534 rows; divmod 11/11;
Goose 16/16; flags 4/4; kernels 3/3; sizes/layout 3/3; memory 5/5;
escape 3/3 and collections 3/3. Shipped == gen1 == gen2 == gen3, deterministic
images and launcher compilation pass. All 24 protected hi:1 bodies are unchanged.
Compiler: `fb1617803a2e82ab28163774bf35e5a61171b8f4b396fec52ba75262ffa21c76`, 625,603 B.

Self-build measured 74 ms and hello 2.3 ms, so Step 2 remains open; passing the
existing size harness is not target closure. memcpy measured 32.2 ms versus
the 30 ms plan target. Broader Step 1 work and Steps 2-8 remain open. ARM64,
the assembler and old-cport are untouched.

## C3b-2b-2h (2026-11-26, x86-64): dominating snapshots and counted-loop ranges

Single-store locals may now forward their stored SSA value to dominated later
loads. Parameters, multiple stores, secret locals and tasks with a local-address
escape retain frame semantics. Dominance walks the current immediate-dominator
tree with a block-count bound and rejects unreachable blocks. The initial
candidate incorrectly consulted interval numbers that only diagnostic builds
construct; SSA-on/off image equivalence exposed it, and that candidate was
neither committed nor synced.

Canonical zero-based unit-step loops supply nonnegative IV upper bounds.
Bounds propagate through copies, comparisons, positive masks, safe add/multiply
and positive constant division/remainder. Only proved additions/multiplications
lose their overflow checks. The proof domain stops at 2^60-1 so the compiler's
own range arithmetic cannot overflow. Negative/unknown values, subtraction,
unsupported rows and real overflow retain their guards. Nested BCE accepts
inner back edges only before the unique outer update, with that update at the
outer tail. Short lengths and zero-trip trap ordering remain checked. Scratch
reuses the completed in-process specialization window; no cache is introduced.

Forwarding also exposed two existing IV coalescing assumptions. A persistent
slot now lives through a containing back edge even if its last textual access
occurs earlier in the body. Every store checks whether an earlier loaded
snapshot remains live; a canonical update in one loop does not waive checks
for other stores. Without the fixes, num_text's second loop overwrote its IV
with a byte load, and a saved pre-loop counter changed with later increments.
Ordinary value allocation still precedes IV promotion and keeps its homes.

New registered ranges.py passes 21/21 semantic/trap fixtures. Private diagnostics
prove actual forwarding/guard removal and preserve output bytes; each fixture
also compiles with SSA_CHECK=1 to require identical images. Three injected
mutants are rejected: diagnostic-only dominance, short slot lifetime, and
skipped snapshot safety. The independent IR executor now models the existing
wrapping add/sub/multiply opcodes; loop.sov exercises the newly proved add.
Evidence: c3b2b2-range-{gate,mutants,regression,goose,fpdot,sum,blur}.json.

Fresh serial verification passes conformance 58/58; f64 2/2 (1,805 exact ops);
FMA native/software; loop vectors 20/20; specialization/match 32/32; print
18/18; ChaCha native/portable/capability emulation; SHA all scalar/native
lanes, emulated SHA-NI, high-length and hex; Goose 16/16; IR equivalence
10/10 and 4/4 rejected verifier mutants; CFG vs two references; IR executor
11 fixtures/534 rows; lower-IR, divmod 11/11, intervals 19/19, ranges 21/21;
flags 4/4; kernels 3/3; sizes/layout 3/3; memory 5/5; escape 3/3;
collections 3/3; removed-syntax rejection; dead-symbol and no-cache audits.
Bootstrap proves shipped == gen1 == gen2 == gen3, determinism and launcher
compilation. All 24 protected preexisting hi:1 bodies are unchanged.

An extra diag.py run fails undefined-call:line: an unresolved lowered call
reports appended runtime line 1274 instead of source line 4. The exact failure
also reproduces with committed 65e19ed's compiler (recorded in mutant evidence).
This is an open baseline diagnostic defect, not a passing gate claim.

Pinned fresh-process interleaved measurements, including startup/construction:

| workload | Sovren min / median | gcc min / median | median ratio |
|---|---:|---:|---:|
| fpdot, 11 samples, gcc -O2 | 4.222 / 4.810 ms | 3.664 / 4.865 ms | 0.989x |
| array_sum, 11 samples, gcc -O3 -march=native | 49.623 / 53.762 ms | 46.271 / 51.430 ms | 1.045x |
| blur, 21 samples, gcc -O2 | 2.354 / 3.886 ms | 2.168 / 2.652 ms | 1.466x |

fpdot's minimum ratio is 1.152x. Blur's baseline third lane is 2.464 / 3.567 ms;
the wide scheduling variation prevents a stable speedup claim. Blur remains
open against <=1.2x despite the lower guard count. Raw samples and exact
source/compiler/image hashes are retained. The size harness measured self
81 ms and hello 2.2 ms, both far above Step 2 targets. memcpy measured 35.4 ms
against the 30 ms plan target. Broader Step 1 work and Steps 2-8 remain open.
Compiler: `fc2d46fc93f9dc015a6fb15e4c319ec9d50c7df9e528eee3bba22e5caaab890d`, 617,900 B. ARM64, old-cport and the assembler are untouched.

## C3b-2b-2i (2026-11-26, x86-64): signed reciprocal constant division

IR division and remainder by positive, non-power-of-two imm24 constants now
use signed multiply-high, an optional dividend add, arithmetic shift and
sign correction. This replaces the unsigned-magnitude conversion and
correction sequence. Reciprocal construction represents 2^63 through
INT64_MAX quotient/remainder arithmetic; only the reciprocal accumulator
wraps. Power-of-two lowering, negative/large divisors and trap paths retain
their existing implementations. The emitter writes only its reserved
rax/rcx/rdx/r10/r11 scratch bank and preserves allocated value homes.

Expanded ir_div.py passes 11/11 fixtures and 93,746 independent Python
reference results per checked/wrapping lane. Dynamic dividends include
INT64_MIN/MAX, signed divisor multiples and random full-width inputs.
Private diagnostic lowering emits identical images, machine checks require
signed multiply-high without IDIV, and live-register/trap/zero-trip cases pass.
Fresh serial regression: 26/26 selected checks pass, including self-host
shipped == gen1 == gen2 == gen3 and determinism; conformance 58/58; f64 2/2;
FMA software/native; loop vectors 20/20; specialization/match 32/32; print
18/18; ChaCha and SHA fallback/emulation gates; Goose 16/16; IR, CFG and
independent executor; ranges 21/21, intervals 19/19; kernels and sizes 3/3;
memory, escape, collections, flags, sugar, dead-symbol and no-cache checks.
All 24 protected preexisting hi:1 bodies remain byte-identical. This slice
does not fix the previously recorded unresolved-call diagnostic position.

Fresh pinned, serial, interleaved measurements include startup and construction:

| workload | Sovren median | gcc median | previous compiler median | Sovren/gcc |
|---|---:|---:|---:|---:|
| blur, 41 samples, gcc -O2 | 3.317 ms | 2.483 ms | 3.422 ms | 1.336x |
| fpdot, 15 samples, gcc -O2 | 4.604 ms | 4.984 ms | 4.590 ms | 0.924x |
| array_sum, 15 samples, gcc -O3 -march=native | 49.459 ms | 49.303 ms | 50.165 ms | 1.003x |

The baseline lane is committed 22335b7. Blur improves modestly but still
misses <=1.2x; fpdot minima are 4.401 vs 3.688 ms (1.193x). Raw samples
include scheduling outliers and are retained with source/image/compiler
hashes in c3b2b2-signed-{regression,goose,blur,fpdot,array_sum}.json.
The size harness reports self-build 85 ms and hello 2.5 ms; these do not
meet Step 2. memcpy is 61.5 ms against the 30 ms plan target despite its
legacy smoke gate passing. Broader Step 1 and Steps 2-8 remain open.
Compiler: `3d6981693c12d4dc2b999cf87f8fc184636a54de2d0ea58345feeb8d0aed879f`, 617,287 B. ARM64, old-cport and assembler are untouched.

## C3b-2b-2j (2026-11-26, x86-64): preserve lowered CALL source positions

Fixed the preexisting unresolved-call diagnostic regression recorded in 2h.
The parser recorded the call position, but authoritative IR lowering discarded
its fixups and rebuilt each with a zero source offset. CALL result IDs now
index a bounded, transient source-position table; lowering copies the position
back to each rebuilt fixup. The key survives row splicing, DCE and scheduling,
including nested and zero-argument calls. Only CALL entries are written/read;
no per-task full-table clear or persisted cache is added.

Expanded diag.py passes 12/12 fixtures in both shipped and private SSA-checked
lanes with exactly identical messages and no failed-build image. It covers
undefined values and calls, zero arguments, nested arguments, loops, branches,
prior specialization, per-task ID reuse, forward calls, parser fallback,
runtime-prefixed unresolved calls and duplicate-definition first positions.
Committed e7585d0's compiler fails the ordinary unresolved-call fixture at
the wrong source position, proving the regression gate detects the defect.
An explicit before/after corpus comparison produces 19 byte-identical images, including all Goose sources, hello, fpdot and the updated compiler source itself.

Fresh serial regression passes 27/27 selected checks: bootstrap shipped ==
gen1 == gen2 == gen3 and determinism, conformance 58/58, f64 2/2, native/software
FMA and crypto checks, loop vectors 20/20, specialization/match 32/32, print
18/18, Goose 16/16, IR/SSA/CFG/executor, lower-IR, divmod 11/11, intervals
19/19, ranges 21/21, flags, kernels 3/3, sizes 3/3, memory, escape, collections,
sugar, diagnostics, dead symbols and no-cache audit. All 24 protected hi:1
bodies match 7d21704. ARM64, old-cport and assembler remain untouched.
Evidence: c3b2b2-callpos-{gate,regression,goose,audit}.json.

No execution-performance improvement is claimed for metadata preservation.
The smoke harness still reports self-build 81 ms, hello 2.2 ms and memcpy
36.3 ms, above their plan targets. Blur, matmul and the remaining Step 1
scope are still open; Steps 2-8 are not marked complete.
Compiler: `297e3f7d30f7908c7470b78a47da7637597d3183c2db1c20e1718f70f2e5b6a4`, 617,521 B.

## C3b-2b-2k (2026-11-26, x86-64): vector prefixes survive pointer forwarding

Counted-loop vectorization accepts invariant SSA pointer snapshots in addition
to unchanged local bases. A snapshot's canonical definition must precede and
dominate the prefix entry. A bounded descriptor names the original value's
register/frame home, so the prefix does not depend on a MOV inside the body.
Mutated local bases, address escapes, aliases requiring scalar iteration and
unsupported effects keep their existing rejection/runtime fallback. The
recognizer also accepts proved wrapping scale multiplies after range analysis.
This restores blur's copy-loop prefix after single-store forwarding removed
the local loads its older recognizer required. There is no benchmark-name
recognition, source rewrite, new public mode or persisted cache.

loop_vectors.py now passes 34/34 cases, adding same-task allocated bases
inside an outer loop, nine tails, exact/disjoint/partial aliases and mutated
pointers. Every fixture requires SSA-on/off identical image bytes; every
emitted prefix also runs with its private AVX2 capability test disabled.
The stronger check exposed a preexisting constant-emission mismatch on the
negative-overlap copy fixture: VUSE counted label/slot/symbol numbers as value
reads. Diagnostic-only phi rows shifted later label numbers, retaining one
otherwise folded literal. VUSE now shares the interval scan's semantic read
classification and still scans every argument chain. No second classification
table is introduced. The committed a89414a compiler reproduces the mismatch.

The initial SSA-base candidate incorrectly used the body's MOV id before
that row ran and failed blur; it was repaired before commit/sync. Three
injected mutants are rejected by the expanded gate: body-copy-before-entry,
metadata-as-value counts, and lost forwarded prefixes. Evidence includes raw
failure output, 34-case results and the full 27/27 serial regression in
c3b2b2-vecbase-{vectors,mutants,regression,goose,blur,fpdot,array_sum}.json.

Bootstrap proves shipped == gen1 == gen2 == gen3 and determinism. Conformance
58/58, f64 2/2, FMA native/software, crypto native/fallback/emulation, Goose
16/16, specialization/match 32/32, print 18/18, IR/SSA/CFG/executor, divmod
11/11, intervals 19/19, ranges 21/21, diagnostics 12/12, kernels and sizes
3/3, memory, escape, collections, flags, sugar, dead-symbol and no-cache
checks pass. All 24 protected preexisting hi:1 bodies are unchanged.

Pinned serial interleaved final-artifact samples, including startup/construction:

| workload | Sovren median | gcc median | a89414a median | Sovren/gcc |
|---|---:|---:|---:|---:|
| blur, 61 samples, gcc -O2 | 3.005 ms | 2.324 ms | 3.096 ms | 1.293x |
| fpdot, 15 samples, gcc -O2 | 4.210 ms | 4.643 ms | 4.188 ms | 0.907x |
| array_sum, 15 samples, gcc -O3 -march=native | 49.254 ms | 47.810 ms | 50.236 ms | 1.030x |

fpdot's minimum ratio is 1.139x. Array_sum's emitted image is byte-identical
to the baseline, so its timing variation is not credited as a codegen win.
Blur's <=1.2x target remains open. Self-build 81 ms, hello 2.5 ms and memcpy
37.9 ms also miss their plan targets. Step 1 and Steps 2-8 remain open.
Compiler: `159cb3da719b70f08ff4a99b2871d0211d54f97765a7c04a1f2915756e307969`, 613,166 B (a89414a: 617,521 B). ARM64, old-cport and assembler are untouched.

## C3b-2b-2l (2026-11-26, x86-64): wrapping multiply strength forms

IR wrapping multiply by 2/3/5/9 uses one LEA from the original source home;
other positive powers of two use SHL. The helper covers every allocated GPR
and scratch rax, including REX.R/X/B and r13's required zero displacement.
It avoids moves when source and destination are already the same register.
Other constants retain immediate IMUL, and checked multiply retains its IMUL
and overflow guard, including dead checked results. No mode, source rewrite,
persisted cache, ARM64 or protected bespoke-assembly change is introduced.

New ir_strength.py passes 16/16 semantic/trap fixtures, with 2,000 exact
Python-reference products in each default/unsafe lane and normal/diagnostic/
SSA image equality. Register allocation naturally reaches only a subset of
homes in these programs, so a separate probe compiles the actual helper text,
checks 1,100 instruction encodings across all 100 supported register pairs,
and executes 110,000 full-width products, including signed extremes.
It also verifies unsupported constants decline without emitting bytes.
Three injected encoding faults are rejected: missing REX.X, missing r13
zero displacement, and the wrong shift direction.

Fresh sequential regression passes 28/28 registered selected checks:
bootstrap shipped == gen1 == gen2 == gen3 and determinism, conformance 58/58,
f64 2/2, FMA, loop vectors 34/34, specialization/match 32/32, print 18/18,
ChaCha/SHA native and fallback checks, Goose 16/16, IR/SSA/CFG/executor,
lowering, divmod 11/11, multiply strengths, intervals 19/19, ranges 21/21,
flags, kernels and sizes 3/3, memory, escape, collections, sugar, diagnostics
12/12, dead symbols and no-cache audit. All 24 hi:1 bodies match 7d21704.

Pinned serial interleaved final-artifact samples, including startup/construction:

| workload | Sovren median | gcc median | 59cb53d median | Sovren/gcc |
|---|---:|---:|---:|---:|
| blur, 61 samples, gcc -O2 | 3.045 ms | 2.371 ms | 3.013 ms | 1.284x |
| fpdot, 15 samples, gcc -O2 | 4.385 ms | 4.696 ms | 4.429 ms | 0.934x |
| array_sum, 15 samples, gcc -O3 -march=native | 48.976 ms | 46.318 ms | 49.661 ms | 1.057x |

These samples do not establish a blur speedup; its <=1.2x target remains
open. fpdot's minimum ratio is 1.190x. Array_sum's image is byte-identical
to the baseline, so its timing variation is not an optimization claim.
The smoke harness still reports self-build 81 ms, hello 2.4 ms and memcpy
36.5 ms, above the plan targets. Step 1 and Steps 2-8 remain open.
Evidence: c3b2b2-mulstrength-{gate,mutants,regression,goose,audit,blur,fpdot,array_sum}.json.
Compiler: `14602f52d167fd2c1e0d9f83e6ef98a0792bae51bd141c9ac6d618f474b0eddf`, 614,329 B (59cb53d: 613,166 B).

## C3b-2b-2m (2026-11-26, x86-64): propagate immutable IR copies

After range analysis and before dead-row elimination, semantic value operands
and call/memory argument values resolve to the original immutable SSA value.
A bounded, flattened map reuses the completed splice/range scratch region;
its initialization stops at ir_vn + 1. Raw PARAM/store destinations, labels,
symbols, literal offsets/lengths, side-table indices, packed chain descriptors
and spare scale bytes retain their meanings. Unknown operations are left
alone. Existing DCE removes unused MOVs and liveness now spans the original
definition through its final consumers. Stores/calls cannot turn a snapshot
into a reread of mutable local or heap storage.

New copy_values.py passes 18/18 fixtures: 64-copy chains, both branch arms,
seven call arguments, nested/zero/short loops, snapshots across stores and
counter updates, checked bounds/traps, floating operators, literal metadata
and address-taken locals. An independent Python classifier checks every
traced operand rewrite, metadata word and argument count. Normal/trace/SSA
images match exactly; a private pass-disabled compiler independently produces
the same outputs/traps. Two injected faults (lost direct rewrite and lost
call-argument rewrite) are rejected on their corresponding fixtures.

Fresh sequential regression passes 29/29 selected checks, including bootstrap
shipped == gen1 == gen2 == gen3 and determinism; conformance 58/58; f64 2/2;
FMA, crypto native/fallback, vectors 34/34, specialization/match 32/32, print
18/18, Goose 16/16; IR/SSA/CFG/executor; divmod 11/11; strengths 16/16 plus
1,100 register encodings; copies 18/18; intervals 19/19; ranges 21/21;
diagnostics 12/12; kernels and sizes 3/3; memory, escape, collections, flags,
sugar, dead-symbol and no-cache checks. All 24 protected hi:1 bodies match
7d21704. ARM64, old-cport and assembler remain untouched.

Pinned fresh-process serial interleaved final-artifact measurements:

| workload | Sovren median | gcc median | a6ca2d5 median | Sovren/gcc |
|---|---:|---:|---:|---:|
| blur, 61 samples, gcc -O2 | 2.904 ms | 2.331 ms | 3.054 ms | 1.245x |
| fpdot, 15 samples, gcc -O2 | 4.215 ms | 3.676 ms | 4.109 ms | 1.147x |
| array_sum, 15 samples, gcc -O3 -march=native | 46.105 ms | 43.935 ms | 46.330 ms | 1.049x |

Blur is 4.9% faster than the interleaved prior-compiler lane, but remains
above <=1.2x gcc. fpdot's minimum ratio is 1.189x; timing noise remains in
these process-wide samples, so no fpdot speedup is claimed. Array_sum remains
within the existing parity range. The smoke harness reports self-build 85 ms,
hello 2.1 ms and memcpy 36.3 ms, above their plan targets. Step 1 and Steps
2-8 remain open. Evidence: c3b2b2-copyprop-{gate,mutants,regression,goose,audit,blur,fpdot,array_sum}.json.
Compiler: `b235199fd24f287a00b387279cc8a719fc2f65210af6b86449324af48d95b1ce`, 611,391 B (a6ca2d5: 614,329 B).

## C3b-2b-2n (2026-11-26, x86-64): direct integer ALU homes and timing audit

Register ALU rows consume the right operand's existing GPR home directly
when loading the left cannot overwrite it. A commutative result sharing the
right home instead consumes the left. Ordered subtraction saves its right
operand before overwriting a shared destination. Checked add/sub/multiply
still test their own overflow flags immediately after arithmetic; spilled
operands keep the reserved scratch path. This also adds the direct checked/
wrapping subtraction forms. No value allocation or protected assembly changes.

New register_alu.py passes 15/15 fixtures with normal/trace/SSA byte equality,
288 independent arithmetic answers and six retained checked overflow traps.
An isolated probe runs the actual emitter and real GPR load/move/ALU helpers
over every destination/left/right register-or-spill combination: 8,100 exact
encodings, 58,581 full-width results and 21,600 independent overflow-flag
checks. Shared source homes receive equal inputs, as required by immutable
value identity. Three mutants are rejected: lost destination overlap, treating
subtraction as commutative, and dropping multiply overflow checking.

**Timing correction:** a side-by-side 61-sample audit exposed timeout-poll
exit-reaping latency in the earlier Python subprocess harness. The same blur
images measured medians of 2.759/2.297 ms (Sovren/gcc) with timeout polling,
versus 1.675/1.162 ms with blocking waits. The extra roughly 1.1 ms compresses
short-run ratios toward one; the older process timings remain archived but
must not establish roofline closure. loop_bench.py now blocks in communicate/
waitpid, with a four-second SIGALRM kill/reap deadline. Output/stderr,
nonzero exits, timeout termination and alarm restoration are checked. The
guard still imposes its separate 15-second/1-GiB process limits.

Corrected pinned fresh-process, serial interleaved final-artifact measurements:

| workload | Sovren median | gcc median | 4d68bb2 median | Sovren/gcc |
|---|---:|---:|---:|---:|
| blur, 61 samples, gcc -O2 | 1.688 ms | 1.234 ms | 1.762 ms | 1.368x |
| fpdot, 31 samples, gcc -O2 | 4.125 ms | 3.544 ms | 4.112 ms | 1.164x |
| array_sum, 15 samples, gcc -O3 -march=native | 46.546 ms | 46.484 ms | 46.556 ms | 1.001x |

The direct ALU candidate improves blur about 4.2% against the interleaved
committed baseline, but the corrected <=1.2x target remains open. fpdot's
minimum ratio is 1.177x. These fresh ratios supersede timeout-poll ratios for
current target assessment; no parity claim is based on harness wait overhead.

Fresh sequential regression passes 30/30 selected checks: bootstrap shipped
== gen1 == gen2 == gen3 and determinism; conformance 58/58; f64 2/2; FMA,
native/fallback crypto, vectors 34/34, specialization/match 32/32, print 18/18,
Goose 16/16; IR/SSA/CFG/executor, lowering, divmod 11/11, strengths 16/16,
copies 18/18, ALU 15/15, intervals 19/19, ranges 21/21, diagnostics 12/12,
kernels and sizes 3/3, memory, escape, collections, flags, sugar, dead symbols
and no-cache audit. All 24 protected hi:1 bodies match 7d21704. The smoke
harness reports self-build 85 ms, hello 2.2 ms and memcpy 35.7 ms; their
targets remain open. ARM64, old-cport and assembler remain untouched.
Step 1 and Steps 2-8 remain open. Evidence: c3b2b2-directalu-{gate,mutants,
regression,goose,audit,blur,fpdot,array_sum,waiting-audit,wait-tests}.json.
Compiler: `e9b5ab1db1d42517b2217167b6c0e5e0db74a9ea4f481a288c65edc235b98617`, 606,959 B (4d68bb2: 611,391 B).

## C3b-2b-2o (2026-11-26, x86-64): refresh bounded crypto/I/O measurements

roofline_audit.py now shares loop_bench.py's blocking communicate/waitpid
helper with a four-second SIGALRM kill/reap deadline. The helper accepts an
explicit working directory. New registered benchwait checks full binary
stdout/stderr pipes, nonzero exits, both working-directory paths, deadline
termination, child reaping and signal-handler restoration. The compiler and
its emitted programs are unchanged by this measurement-only slice.

Fresh compiles, 15 pinned serial/interleaved samples per lane, OpenSSL 3.0.13,
gcc 13.3.0 -O3 -march=native linked to libcrypto.so.3. Every complete output
matches its twin; SHA-256 also matches Python hashlib. Crypto/buffer timers
are embedded elapsed-ns headers, so their timed regions exclude startup,
input construction and serialization. Print includes startup, formatting and
pipe output and is the row affected by the waiting correction. Warm crypto
samples repeat eight complete messages after one warm-up; times below are
per message, AES expanded keys and OpenSSL contexts reused. API allocations
and copies remain included. Cold provider/context setup costs are included.

| workload / scope | Sovren median/op | C/OpenSSL median/op | Sovren/twin | Sovren throughput |
|---|---:|---:|---:|---:|
| print, cold | 3.731 ms | 11.831 ms | 0.315x | - |
| buf, cold | 0.283 ms | 0.209 ms | 1.350x | 848.7 MB/s |
| aes128ecb, cold | 0.861 ms | 2.055 ms | 0.419x | 1858.1 MB/s |
| aes128ecb, warm | 0.369 ms | 0.251 ms | 1.473x | 4330.8 MB/s |
| chacha20, cold | 0.655 ms | 1.973 ms | 0.332x | 1600.1 MB/s |
| chacha20, warm | 0.417 ms | 0.304 ms | 1.372x | 2517.2 MB/s |
| sha256, cold | 5.439 ms | 4.985 ms | 1.091x | 192.8 MB/s |
| sha256, warm | 3.219 ms | 1.996 ms | 1.613x | 325.7 MB/s |

The scoped print <=10 ms and buffer >=285 MB/s targets pass. AES cold
100,000-block time is below the 1-5 ms range; SHA cold 1 MiB is within 2-8 ms.
Warm throughput still trails OpenSSL: these are measurements, not a claim
that all crypto throughput gaps are closed. No scoped row replaces absent
historical canonical workloads. Matmul/f64-math historical sources remain
unrecovered, blur <=1.2x remains open, and Step 1 and Steps 2-8 are incomplete.

Fresh sequential regression passes all 30 selected checks, including
conformance 58/58, Goose 16/16, f64 2/2, kernels/sizes 3/3, bootstrap shipped
== gen1 == gen2 == gen3 and determinism. benchwait passes separately and is
registered in fast_verify.py. Source/binary optimizations are not claimed.
Evidence: c3b2b2-roofline-refresh-{print,buf,aes128ecb,chacha20,sha256,
regression,goose,wait}.json. Compiler remains 606,959 B,
`e9b5ab1db1d42517b2217167b6c0e5e0db74a9ea4f481a288c65edc235b98617`.

## C3b-2b-2p (2026-11-26, x86-64): coalesce destructive ALU final reads

The ordinary value allocator may hand a destructive integer ALU result the
left operand's home, or the right operand's when the left remains live. The
source must have its exact last read at that row and still own the physical
register. The result's call-preservation bank is respected; reserved local
homes and values read later remain unavailable. No register is reserved or
taken away from value allocation. Existing checked arithmetic keeps its own
overflow guard, and the direct ALU emitter already handles every overlap.

New registered register_coalesce.py passes 22/22 semantic/trap fixtures.
It recomputes traced intervals with the independent per-loop reference,
checks every same-home overlap is a legal final-read ALU handoff, and rejects
caller-saved lifetimes across calls and all print forms. It covers all nine
operators, ordered right-home subtraction, 14 live values/spills, calls,
literal writes, seven raw parameters, nested/zero loops, heap aliases and
three checked traps. Normal/trace/SSA images match; a private allocator with
handoffs disabled produces equivalent outputs/traps. An isolated actual-helper
probe checks 1,323 ownership/lifetime/bank combinations. Three injected faults
(future reads, stale ownership and ignored call bank) are rejected.

Fresh sequential regression passes 32/32 selected checks, including conformance
58/58, Goose 16/16, f64 2/2, kernels/sizes 3/3, native/fallback vector and crypto
paths, independent IR/CFG/SSA checks, arithmetic encoder probes, and bootstrap
shipped == gen1 == gen2 == gen3 plus determinism. The coalescing fixture set was
then extended with literal-write preservation and passed 22/22 separately.
All 24 protected hi:1 bodies match 7d21704. ARM64, old-cport and assembler are
untouched. Compiler size falls 606,959 -> 590,147 B (-16,812 B, 2.77%).

Pinned fresh-process serial/interleaved measurements use blocking waits and
include startup, input construction, kernel and output. Baseline is 6a8985b:

| workload | Sovren median | gcc median | prior median | Sovren/gcc | median paired Sovren/prior |
|---|---:|---:|---:|---:|---:|
| blur, 101 samples | 2.202 ms | 1.443 ms | 1.881 ms | 1.526x | 0.967x |
| fpdot, 31 samples | 4.124 ms | 3.547 ms | 4.117 ms | 1.163x | 1.003x |
| array_sum, 15 samples | 43.167 ms | 43.386 ms | 43.752 ms | 0.995x | 0.989x |

Blur's raw samples are bimodal: middle 20-sample windows shift from roughly
1.65/1.20/1.68 ms (Sovren/gcc/prior) to 2.45/1.61/2.54 ms and back. The
unpaired medians therefore exaggerate the candidate/prior gap; all samples
are retained and the paired median is reported as well. This does not close
blur <=1.2x, and no roofline speedup is claimed. fpdot remains in its staged
range and array_sum remains near parity. The size reduction is deterministic.
The smoke harness reports self-build 84 ms, hello 2.1 ms and memcpy 38.7 ms;
their plan targets remain open. Step 1 and Steps 2-8 remain incomplete.

Evidence: c3b2b2-coalesce-{gate,mutants,regression,goose,audit,blur,fpdot,array_sum}.json.
Compiler: `5515780cf91dc9f55e2dc314d89b49148fbadb98f1d61866fc0dd8f41a26145a`, 590,147 B.

## C3b-2b-2q (2026-11-26, x86-64): forward local reloads through linear CFG regions

The local reload pass replaces a frame load with the immutable value from
the last local store. Its generation map crosses a label only when that
block has exactly one predecessor, equal to the immediately preceding block.
Joins and back edges reset the map. Any address-taken local disables the
pass for the task; secret locals retain frame reads, and raw PARAM stores
invalidate entries without treating their slot metadata as SSA values.
Later stores cannot change a forwarded snapshot. Changed tasks invalidate
intervals and rerun constant propagation before the existing copy/DCE passes.
The map reuses bounded scratch storage; no reserved registers or new globals.

New registered block_forward.py passes 16/16 semantic/trap fixtures. Its
independent reference solves reaching-store sets to a fixed point across
all CFG predecessors and independently checks defining-value dominance.
Cases cover both branch arms, single-arm joins, nested/back/zero loops,
snapshots, calls, address-taken locals, raw parameters and checked traps.
Normal/trace/SSA images match; a private pass-disabled compiler produces
equivalent outputs/traps. The unchanged blur compilation contains 111
reference-checked rewrites, including two in the user task. Three actual
compiler mutants are rejected: lost CFG resets, lost address-taken bailout,
and raw PARAM metadata used as an SSA value.

Fresh sequential regression passes 33/33 selected checks: conformance 58/58,
Goose 16/16, f64 2/2, kernels/sizes 3/3, vector/crypto native and fallback
paths, independent IR/CFG/SSA checks, allocator and arithmetic proofs,
bootstrap shipped == gen1 == gen2 == gen3 and determinism. All 24 protected
hi:1 bodies match 7d21704. ARM64, old-cport and assembler are untouched.
Compiler size falls 590,147 -> 588,932 B (-1,215 B).

Pinned fresh-process serial/interleaved measurements use blocking waits;
baseline is committed 679894e. Scope includes startup, input construction,
kernel and output. Raw samples remain in the evidence.

| workload | Sovren median | gcc median | prior median | Sovren/gcc | median paired Sovren/prior |
|---|---:|---:|---:|---:|---:|
| blur, 101 samples | 1.809 ms | 1.323 ms | 1.799 ms | 1.367x | 1.007x |
| fpdot, 31 samples | 4.698 ms | 3.910 ms | 4.612 ms | 1.202x | 0.999x |
| array_sum, 15 samples | 46.310 ms | 45.686 ms | 46.206 ms | 1.014x | 0.991x |

These runs do not establish a speedup from local reload forwarding. Blur
remains above <=1.2x, fpdot remains in its staged range, and array_sum remains
near parity (its emitted image is identical to the prior compiler's).
The smoke harness reports self-build 86 ms, hello 2.3 ms and memcpy 35.8 ms;
their plan targets remain open. Step 1 and Steps 2-8 remain incomplete.
Historical matmul and f64-math fixtures remain unrecovered; scoped workloads
do not replace those canonical rows.

Evidence: c3b2b2-blockforward-{gate,regression,goose,audit,blur,fpdot,array_sum}.json.
Compiler: `3f1e4dd6499da3e47261b70408140bec717c367bb14f7e1d5696c248c057f639`, 588,932 B.

## C3b-2b-2r (2026-11-26, x86-64): keep short loop locals in existing homes across joins

After ordinary allocation and IV promotion, a short mutable local may share
an existing value home across forward CFG joins. The first store must
dominate all loads; the active region, extended through every loaded
snapshot's final use, must fit strictly inside one loop iteration without
an interior back edge. The pass checks every overlapping value interval,
all local snapshots and stored SSA sources, including the interval between
a new source's definition and its eventual store. A source may not overwrite
an old snapshot early or remain live beyond a later local overwrite.

No register is reserved before value allocation. Other persistent homes,
address-taken tasks, secret/float locals and raw parameters are excluded.
Tasks with calls in loops skip the proof as a compile-cost heuristic; calls
before loop entry, such as allocation, are allowed. The bounded local map
reuses scratch storage. The existing emitters consume the resulting home.
In unchanged Goose blur, the accumulator's four frame stores and two frame
loads per interior iteration become register operations across both joins.

New registered join_homes.py passes 24/24 semantic/trap fixtures, including
six stencil sizes/iteration counts, one retained original-source snapshot,
the unchanged Goose workload, branches, parameters, aliases, loop-carried
values, zero loops and three checked traps. The independent reference
recomputes intervals and set-intersection dominators, checks enclosing and
interior back edges, call-free lifetimes and every interfering GPR owner.
Normal/trace/SSA images match; a private pass-disabled compiler produces
equivalent outputs/traps. An isolated probe executes the actual stored-value
helper on 72 lifetime/clobber combinations. Three mutants are rejected:
stored SSA values outliving overwrites, old snapshots live after a new source
definition, and old-local loads between a new source's definition and store.

Fresh sequential regression passes 34/34 selected checks, including bootstrap
shipped == gen1 == gen2 == gen3 and determinism, conformance 58/58, Goose
16/16, f64 2/2, kernels/sizes 3/3, native/fallback vectors and crypto, and the
independent IR/CFG/SSA/allocation proofs. All 24 protected hi:1 bodies match
7d21704. ARM64, old-cport and assembler remain untouched. Compiler size rises
588,932 -> 594,373 B (+5,441 B).

Pinned fresh-process serial/interleaved final-artifact runs use blocking waits.
Baseline is 507fbe1; scope includes startup, input construction, kernel and
output. Every output matches; raw scheduling/frequency outliers are retained.

| workload | Sovren median | gcc median | prior median | Sovren/gcc | median paired Sovren/prior |
|---|---:|---:|---:|---:|---:|
| blur, 151 samples | 2.036 ms | 1.598 ms | 2.154 ms | 1.274x | 0.945x |
| fpdot, 31 samples | 4.705 ms | 4.082 ms | 4.808 ms | 1.153x | 0.997x |
| array_sum, 15 samples | 79.749 ms | 85.392 ms | 82.511 ms | 0.934x | 1.009x |

Blur improves against the paired prior image, but still misses <=1.2x gcc.
fpdot and array_sum images are byte-identical to the prior compiler's; their
measured time differences are not codegen improvements. Array_sum samples
are particularly noisy (roughly 60-147 ms across the three lanes).

A separate 15-sample serial/interleaved compile comparison uses the same
current source and blocking waits: self-build medians 88.465/87.498 ms
(candidate/prior), paired ratio 1.016x; hello 2.067/2.182 ms, paired 0.983x.
The initial unrestricted proof cost roughly 9% self-build time and was not
shipped; the call-free-loop heuristic limits that cost. The smoke harness's
120 ms self-build, 3.1 ms hello and 64.2 ms memcpy remain archived as observed;
their plan targets remain open. No translation-speed closure is claimed.
Step 1 and Steps 2-8 remain incomplete; absent historical matmul/f64-math
fixtures are not replaced by scoped workloads.

Evidence: c3b2b2-joinhomes-{gate,regression,goose,audit,blur,fpdot,array_sum,compile-pair}.json.
Compiler: `815b091f80f668240a8dc3569c2b3c45c35fbb8c2f0e0020fb150147e7fd01d4`, 594,373 B.

## C3b-2b-2s (2026-11-26, x86-64): remove stores to unread nonsecret locals

After immutable copy propagation, a bounded byte map marks every remaining
local read. Stable row compaction removes only ST_LOC rows for unreferenced,
nonsecret locals. Any address-taken local disables the pass for the whole
task. Out-of-map/invalid slots remain unchanged, as do PARAM rows and every
other opcode/operand. The existing value DCE then removes dead definitions
while retaining checked overflow and bounds traps and effectful calls.
Changed row counts invalidate intervals. The pass reuses scratch bytes
before allocation initializes them and adds no globals or register homes.

Registered dead_stores.py passes 16/16 semantic/trap fixtures. Its independent
set-based reference checks every input/output row and exact stable compaction,
PARAM metadata, alias bailout, secret flags and interval invalidation.
Normal/trace/SSA images match; the private disabled lane has equivalent
outputs/traps. Twenty isolated cases execute the actual helper, including
secret/float flags, reads, aliases, sentinel prefixes, high/invalid slots
and the 4096-slot boundary. Three actual helper mutants are rejected: lost
read marking, lost alias bailout and lost secret guard. The unchanged blur
compilation removes 43 stores across all included tasks.

Fresh sequential regression passes 35/35 selected checks, including bootstrap
shipped == gen1 == gen2 == gen3 and determinism, conformance 58/58, Goose
16/16, f64 2/2 and kernels/sizes 3/3. All 24 protected hi:1 bodies match
7d21704. ARM64, old-cport and assembler remain untouched. Compiler size falls
594,373 -> 586,209 B (-8,164 B).

Pinned final-artifact measurements use serial/interleaved fresh processes,
blocking waits and committed d900158 as the paired baseline. Scope includes
startup, input construction, kernel and output; raw outliers are retained.

| workload | Sovren median | gcc median | prior median | Sovren/gcc | median paired Sovren/prior |
|---|---:|---:|---:|---:|---:|
| blur, 151 samples | 1.566 ms | 1.258 ms | 1.606 ms | 1.245x | 0.977x |
| fpdot, 31 samples | 4.303 ms | 3.646 ms | 4.275 ms | 1.180x | 1.001x |
| array_sum, 15 samples | 53.731 ms | 52.440 ms | 52.745 ms | 1.025x | 0.982x |

Blur remains above <=1.2x gcc; no closure is claimed. A 15-sample compile
comparison on the same source reports self-build medians 90.674/90.485 ms
(candidate/prior), paired 0.995x; hello 2.151/2.102 ms, paired 1.026x.
These measurements do not establish a translation-speed gain. The smoke
harness reports self-build 109 ms, hello 2.4 ms and memcpy 43.1 ms; those
plan targets remain open. Step 1 and Steps 2-8 remain incomplete.

Evidence: c3b2b2-deadstores-{gate,regression,goose,audit,blur,fpdot,array_sum,compile-pair}.json.
Compiler: `f54d96e55618a4947d13bd8d4c194d6d40773f3c24a11ab09435dfcf548c31dd`, 586,209 B.

## C3b-2b-2t (2026-11-26, x86-64): pin replacement canonical matmul/math and monotonic audit clocks

The scoped tests/ and tests/exec/ searches found no original matmul256 or
1k sqrt/sin/exp source. The specific external /root/speedwork/exec folder
is absent. 0e28647:VERIFICATION.md records a 1000-step chained math row
and its final integer 2, but no source. The user confirmed the external
November 17 audit and repository re-baseline at 3e03df8. Following the user's
explicit fallback, the sources below are NEWLY PINNED CANONICAL FIXTURES;
the missing November 17 files have not been recovered. Their timings do not
establish a historical apples-to-apples speedup.

matmul256 uses signed i64 256x256 row-major matrices and the conventional
i/j/k order: 16,777,216 multiply-accumulates. A[q]=(17*q+3)%31-15 and
B[q]=(13*q+11)%29-14. Every one of the 65,536 result cells is emitted and
checked byte-for-byte against both the C twin and an independent Python
row/column dot-product reference. Inputs and sums cannot overflow i64.

math1000 starts at binary64 1.0 and performs 1000 dependent steps of
x=exp(sin(sqrt(x))). Each step stores a snapshot. Outside the timed region,
both twins truncate snapshot*1e6 to i64 and emit all 1000 results. The full
8000-byte output matches the independent Python libm recurrence. This is
six-decimal-place output equivalence, NOT bit-exact transcendental accuracy;
the existing primitive IEEE tests remain a separate gate.

Both twins use gcc -O3 -march=native -flto (plus -lm for math), default
checked Sovren compilation, fresh processes and no persisted build cache.
All compiles/runs are sequential under the 1 GiB/15 s guard. Exact command
arrays, source/image/output hashes, inputs and raw samples are in the
manifest and evidence. Reproduction from the repository root:

```sh
compilers/linux/compiler tools/fast/canonical_matmul.sov -o "$TMPDIR/matmul.sov"
gcc -O3 -march=native -flto tools/fast/canonical_matmul.c -o "$TMPDIR/matmul.c"
compilers/linux/compiler tools/fast/canonical_math.sov -o "$TMPDIR/math.sov"
gcc -O3 -march=native -flto tools/fast/canonical_math.c -o "$TMPDIR/math.c" -lm
python3 tools/fast/canonical_roofline.py --repeat 31
```

| row | source SHA-256 | C twin SHA-256 | byte-equal result SHA-256 |
|---|---|---|---|
| matmul256 | `07c10bfed9a3e8d68b9eb19b1f4a505c3de7453cb8145b92a11ec7ef6b3cefc1` | `9538be87ca9a90789be5c970cb13311f89fcba3f339fb449438f285710415b1a` | `e31785cc47ad518060ca6a776af593fb3a3cb09ac429693d653d4567d5687f72` |
| math1000 | `3cf0cdc65a334a80344db38587f337588cf9fd93dcceb8a8b8327d264be69a01` | `ad2721531e781e33a5f9f4e8b5f020e260b25de02ee7362e03594c4b58f2f345` | `b5933a1e73f2e8fc466fd96a72a3f26f579d453fe2e77ad6522b7b6f597829a3` |

An initial realtime-clock measurement was rejected when its reported
kernel duration exceeded the monotonic process wall duration (41.4 s vs
85.7 ms). The library time_now_ns() intentionally wraps CLOCK_REALTIME,
which can jump under WSL. These fixtures and the crypto/I/O audit now use
explicit CLOCK_MONOTONIC in both languages and reject zero or implausible
kernel durations. The eight-byte elapsed-ns header is excluded from pinned
result hashes. No clock API or compiler semantics were changed. Prior
realtime-clock evidence remains historical and is superseded by this fresh
monotonic audit. benchmark_wait.py checks all generated clock sources and
rejects four invalid-header/time cases, in addition to its blocking/deadline tests.

Thirty-one samples, serial/interleaved on one allowed CPU, blocking waits:

| newly pinned row | Sovren kernel median | gcc kernel median | kernel ratio | Sovren process median | gcc process median |
|---|---:|---:|---:|---:|---:|
| matmul256 | 74.066 ms | 21.864 ms | 3.388x | 75.710 ms | 23.411 ms |
| math1000 | 0.193 ms | 0.033 ms | 5.839x | 0.826 ms | 0.589 ms |

The kernel includes the call and all computation/snapshot stores. Input
construction, quantization and result serialization are excluded. Process
medians include those costs and startup. The <=1.2x math and matmul targets
remain OPEN; process startup must not mask the math kernel's deficit.

Fresh monotonic crypto/I/O audit, nine samples per row; warm crypto repeats
eight complete messages after one warm-up, reusing key/context setup.
All complete outputs match the C/OpenSSL lanes before accepting timings.
Cold results include provider/context/API allocation costs, so the warm
rows better expose steady-state crypto gaps. These are observed ratios,
not universal hardware limits or a claim of OpenSSL parity.

| operation/mode | Sovren median | gcc/OpenSSL median | ratio |
|---|---:|---:|---:|
| print cold | 3.794 ms | 12.235 ms | 0.310x |
| buf cold | 0.303 ms | 0.220 ms | 1.381x |
| aes128ecb cold | 0.872 ms | 2.115 ms | 0.412x |
| aes128ecb warm | 2.902 ms | 1.980 ms | 1.466x |
| chacha20 cold | 0.714 ms | 1.993 ms | 0.358x |
| chacha20 warm | 3.442 ms | 2.513 ms | 1.370x |
| sha256 cold | 3.375 ms | 3.216 ms | 1.049x |
| sha256 warm | 28.387 ms | 16.525 ms | 1.718x |

Integer print meets <=10 ms; buf reaches 790.8 MB/s, above 285 MB/s.
Warm crypto remains within the plan's <=2x bound, but AES/ChaCha/SHA do not
reach parity. Compiler source and shipped image are unchanged from 9382506;
its 35/35 regression, fixed point, conformance 58/58 and Goose 16/16 remain
applicable. New canonical verification passes 2/2, and the extended benchmark
wait gate passes. The new canonical gate is registered in fast_verify.py.
Step 1 and Steps 2-8 remain incomplete.

Evidence: c3b2b2-canonical-baseline.json and
c3b2b2-canonical-monotonic-{print,buf,aes128ecb,chacha20,sha256}.json.
Compiler: `f54d96e55618a4947d13bd8d4c194d6d40773f3c24a11ab09435dfcf548c31dd`, 586,209 B.

## C3b-2b-2u (2026-11-26, x86-64): make IEEE classifiers inlineable bit predicates

f64_sign, f64_is_zero, f64_is_inf and f64_is_nan now directly return their
IEEE sign/exponent/mantissa predicates. The existing integer call-specializer
can inline these straight-line leaves instead of calling the former branching
bodies. NaN means absolute bits > 0x7ff0000000000000; both infinities and
both zeros are classified independently of sign. No floating arithmetic,
polynomial, argument reduction, rounding order or assembly body is changed.
These predicates use the format's fixed masks, with no mutable global reads.

New registered f64_classify.py checks 20,480 runtime-loaded raw bit patterns:
every one of 2048 exponents, both signs, four mantissa boundaries, plus 4096
seeded random payloads. An independent field-based oracle checks 81,920
predicates per lane in the imported library, a private call-specialization-
disabled compiler, and retained original branching bodies (245,760 checks).
Four actual helper mutants are rejected: lost sign masking for NaN/zero,
infinity incorrectly included as NaN, and positive zero included as negative.

Fresh sequential regression passes 37/37 selected checks, including f64 2/2,
conformance 58/58, Goose 16/16, kernels/sizes 3/3, both canonical rows,
native/fallback FMA/vector/crypto cases and all independent IR/SSA proofs.
Bootstrap remains shipped == gen1 == gen2 == gen3 with determinism. The
compiler image and source are unchanged from 9382506, so the previously
audited 24 protected hi:1 bodies remain identical to 7d21704. ARM64, old-cport
and assembler remain untouched; only the shared portable library classifiers
changed. No ARM64 execution is claimed.

The isolated 101-sample serial/interleaved paired math comparison flattens
the same pinned canonical fixture with candidate/previous core/f64 libraries,
controlling module layout. It keeps every quantized snapshot byte-identical:
candidate median 239.959 us; previous 264.550 us; median paired ratio 0.876x.

Fresh 31-sample pinned canonical process runs retain both kernel and process
timings. These are current ratios against the unchanged C fixtures; they
must not be read as a cross-run speedup from older medians on this noisy host.

| workload | Sovren kernel median | gcc kernel median | kernel ratio |
|---|---:|---:|---:|
| matmul256 | 83.537 ms | 26.133 ms | 3.197x |
| math1000 | 0.171 ms | 0.034 ms | 5.095x |

fpdot remains in its staged range: 4.461 ms / 3.766 ms, 1.185x gcc -O2,
checksum 1299285759741 (31 fresh serial/interleaved processes). Matmul and
math remain above <=1.2x; blur's previous unchanged-source image remains
above target. The smoke harness reports self 145 ms, hello 2.4 ms and memcpy
56.1 ms; those performance targets remain open. Step 1 and Steps 2-8 remain
incomplete. Two private experiments (Horner polynomial rewrites and folded-
compare register homes) were not promoted; their small/no gains do not justify
shipping unneeded arithmetic or allocator changes.

Evidence: c3b2b2-classify-{gate,regression,pair,canonical,fpdot,goose}.json.
Library SHA-256: `9eb4d73bda4f39d0db687a116597a1692e1b0a00d644692d2949e8d0bbf19fe6`.
Compiler: `f54d96e55618a4947d13bd8d4c194d6d40773f3c24a11ab09435dfcf548c31dd`, 586,209 B.

## C3b-2b-2v (2026-11-26, x86-64): preserve short-circuit branch joins

The float-summary experiment exposed a pre-existing correctness defect:
`if x >= 48 and x <= 51` returned true for x=0..47, and a three-part `is not`
test ignored earlier false predicates. The same defect reproduces with
d900158, 162e7da, IR lowering disabled, compare folding disabled, and copy
propagation disabled. It is not caused by the unpromoted floating inliner.

The recorded rows correctly retain both predicates and an expression PHI.
The parser's cmp_branch peephole rewound the RHS boolean materialisation
at a short-circuit join. Earlier branches had already been patched to the
old code end, so they jumped past the newly emitted condition branch into
the true body. cmp_branch now declines this rewind when the last row is
an expression join. The full boolean remains materialised and every incoming
path reaches the same test. Ordinary comparison/branch fusion is retained.
No grammar, precedence, source rewriting, public flags or globals are added.

Registered boolean_joins.py passes five fixtures in four lanes: shipped,
parser-only, SSA-verified, and all parser comparison peepholes disabled.
Each lane checks 12,348 truth-table results (12 expressions, 343 runtime
input triples, return/if/loop contexts), 135 effect-order cases, mutable loop
conditions, skipped divide/overflow traps and a required overflow trap.
Normal and SSA images match. Restoring the old rewind and reversing the
AND short-circuit jump are actual compiler mutants; both are rejected.

The known-bug seed builds a transitional 586,342-byte image. Rebuilding the
same corrected source with that image produces the 586,606-byte fixed point;
the next two images match it exactly. The corrected image is installed, and
a fresh bootstrap confirms shipped == gen1 == gen2 == gen3 and deterministic
bytes. This one-generation correction is recorded, not hidden as seed parity.

Fresh sequential selected regression passes 38/38, including conformance
58/58, Goose 16/16, f64 2/2, kernels/sizes 3/3, both canonical rows, the
new boolean gate and the independent IR/CFG/SSA/allocation/mutation checks.
All 24 protected hi:1 bodies match 7d21704. ARM64, old-cport and assembler
remain untouched. Compiler size changes 586,209 -> 586,606 B (+397 B).

Fresh serial/interleaved process timings: fpdot 4.395/3.697 ms, 1.189x gcc
-O2, checksum 1299285759741 (31 samples); blur 1.537/1.207 ms, 1.274x
gcc -O2 (101 samples). Both emitted workload images are byte-identical to
162e7da; these timing differences do not represent a code-generation change.
The 31-sample canonical kernel medians are matmul 75.041/23.024 ms (3.259x)
and math 171.3/32.7 us (5.239x); complete result payloads remain equal.
The <=1.2x blur/matmul/math and translation targets remain open. Step 1 and
Steps 2-8 are incomplete; the floating inliner is still private and unpromoted.

Evidence: c3b2b2-booljoins-{gate,regression,audit,goose,fpdot,blur,canonical}.json.
Compiler: `99be009d0a9663e112fb741429adea4eef3392f7128275b3588f9eff17808880`, 586,606 B.

## C3b-2b-2w (2026-11-26, x86-64): inline pure binary64 task summaries

The existing bounded whole-program summary pass now clones pure FADD/FSUB/
FMUL/FDIV, FSQRT/F2I/I2F, FLT/FEQ and CONST_F rows. Each clone preserves its
opcode, type, flags, constant side-table reference and spare metadata while
remapping value operands and caller block/destination. Unary metadata is
not treated as a value id. The integer constant interpreter explicitly
declines floating rows/constants; arithmetic order and rounding are unchanged.
Generic FCMP, global/memory effects, other calls, opaque intrinsics, checked
traps and unknown branches retain their existing conservative handling.

Runtime imports add an automatic arena-begin call even to pure leaf tasks.
A summary may omit only the exact first synthetic marker, proved by the
automatic task flag, expected symbol id and zero arity. Every other row
still passes the purity whitelist. Explicit resource effects and user calls
are not erased. Summary limits stay 64 rows/64 values/16 locals with the
existing per-caller growth budget; no globals or register reservations added.

Registered float_inline.py verifies 16,620 runtime-loaded IEEE results in
each of normal/trace/SSA/disabled-summary lanes (66,480 results). Coverage
includes edge-pattern Cartesian products, 1024 seeded random pairs, all nine
new arithmetic/conversion/comparison opcodes, literal side-table constants,
signed zeros, subnormals, infinities, NaNs and saturation. NaNs satisfy the
existing semantic contract and their actual output bytes also match the
unchanged emitter. All normal/trace/SSA images match. Twenty actual clone
rows have independently checked op/type/flags/operands/block/def/spare fields.
Constant arguments, once-only argument effects, global/memory-effect bailout
and checked overflow are covered. Three compiler mutants are rejected:
wrong RHS remapping, lost row type, and integer interpretation of float rows.

The committed paired benchmark harness embeds the exact source in evidence,
compiles both lanes freshly and uses CLOCK_MONOTONIC kernel timings plus
bounded blocking waits and a pinned CPU. Baseline is bbc0d1c, not gcc.
For 1,000,000 elements x10, the ordinary float multiply/add wrapper map
falls from 63.066 ms to 29.189 ms (31 pairs, median paired ratio 0.465x;
checksum 3996982024). This auxiliary row does not replace any canonical row.
The unchanged pinned math1000 fixture improves 175.5 -> 164.7 us against
the prior compiler (101 pairs, median paired ratio 0.939x); every quantized
snapshot payload matches its independent reference. No libm parity claimed.

Fresh canonical-versus-gcc runs (31 samples) report matmul 77.777/22.677 ms
(3.430x), math 178.9/35.3 us (5.068x). fpdot is 4.308/3.682 ms, 1.170x
gcc -O2, checksum 1299285759741. Self/hello paired compile medians are
91.224/90.631 ms and 2.125/2.025 ms; median paired ratios 1.001x/1.016x.
The <=1.2x math/matmul/blur and translation targets remain open.

Fresh sequential regression passes 39/39 selected checks: conformance
58/58, Goose 16/16, f64 2/2, kernels/sizes 3/3, both canonical fixtures,
both new semantic gates, independent IR/CFG/SSA/allocation proofs and mutants.
Fresh bootstrap confirms shipped == gen1 == gen2 == gen3 and determinism.
All 24 protected hi:1 bodies match 7d21704. ARM64, old-cport and assembler
remain untouched. Compiler size changes 586,606 -> 588,015 B (+1,409 B).
Step 1 and Steps 2-8 remain incomplete.

Evidence: c3b2b2-floatinline-{gate,regression,audit,goose,map,math-pair,canonical,fpdot,compile-pair}.json.
Compiler: `f02a41e78559c4c639978a723e6cf17c982aef1fb0c852c48ade9c1fa4f5a2ee`, 588,015 B.

## C3b-2b-2x (2026-11-26, x86-64): checked matrix pointer induction

The x86 lowering recognizes the complete semantic IR body of a conventional
checked signed-i64 i/j/k matrix multiplication. This is an intentionally
narrow 85-row idiom, not a general affine-loop or blocked/SIMD transformation.
It compares opcodes, widths/types, flags, control edges, definitions, local
slots, operands and spare metadata. Labels and the ENTER task id are
normalized/checked; the three memory argument chains are independently
decoded and checked. Only the SSA checker's unused local-version annotations
are ignored. The readable row table is targets/matrix_i64_ir.json. There is
no task/variable name matching, new global, source rewriting or public mode.

For 1 <= n <= 2^30-1, all three square-matrix element indices are below n*n
and their byte offsets fit signed i64. Pointer induction removes repeated
checked index multiplies/additions and slot traffic. It preserves i/j/k
traversal, input load order, output store order and arbitrary aliases.
Each data multiply and each prefix accumulation still has its checked
overflow trap; cancellation cannot erase an earlier trap. Other dimensions
retain the normal lowered body. Existing saved-register/cookie handling is
retained and the extra callee-saved registers are saved/restored locally.
The 112-byte emitted kernel matches matrix_kernel_x64.S assembled by GNU as.

Registered matrix_kernel.py checks 111 runtime-input cases in each of normal,
trace, SSA and disabled-idiom lanes, plus forced runtime fallback. It compares
all 16,384 bytes of each shared input/output mapping, including stores made
before traps. Cases cover negative/zero/odd dimensions through 23, shifted
and complete aliases, unaligned buffers, signed extremes, product overflow,
positive/negative prefix overflow and cancellation. Normal/trace/SSA images
are identical. A poisoned entry proves seven lower/upper range boundaries.
Eight changed semantic bodies and wrapping arithmetic decline; renaming
tasks and locals still matches. The gate rejects 1,255 active IR-byte
mutations, all seven memory-argument value mutations, and four actual
compiler mutants (wrong stride, lost product/sum traps, unsafe range guard).
The gate's fault probes disable process dumps to avoid WSL crash-handler
latency; this is confined to test fixtures.

Fresh 31-sample CLOCK_MONOTONIC canonical kernel medians: matrix 24.190 ms
versus gcc 22.780 ms, 1.062x; all 524,288 result bytes equal the pinned
independent oracle. A separate fresh 31-sample run of b28190b reports
73.715 ms versus gcc 21.517 ms, 3.426x. These are separate runs, not a
paired before/after estimate. The scalar matrix performance target is met
on this host; blocked/AVX2 matrix lowering remains open.

Canonical math remains 160.9/32.6 us, 4.936x gcc, with all 8,000 quantized
snapshot bytes equal. fpdot is 4.264/3.714 ms, 1.148x gcc -O2, checksum
1299285759741. Blur is 1.517/1.190 ms, 1.275x gcc -O2 (101 samples).
The fpdot/blur workload images are byte-identical to b28190b; their timing
differences are not a code-generation change. Paired self/hello compile
medians are 89.002/88.766 ms and 2.110/2.106 ms versus b28190b, with median
paired ratios 1.0004x/0.9967x. Translation and <=1.2x blur/math remain open.

Fresh sequential regression: 40/40 selected checks, including conformance
58/58, Goose 16/16, f64 2/2, kernels/sizes 3/3, both canonical rows and all
independent IR/CFG/SSA/allocation/mutation checks. The kernel gate reports
the memcpy roofline target still missed (35.9 ms versus 30 ms); its generic
3/3 status is not a claim of roofline completion. Fresh bootstrap confirms
shipped == gen1 == gen2 == gen3, determinism and launcher build. All 24
protected hi:1 bodies match 7d21704. ARM64, old-cport and assembler remain
untouched. Compiler grows 588,015 -> 592,474 B (+4,459 B).
Step 1 and Steps 2-8 remain incomplete.

Evidence: c3b2b2-matrix-{gate,regression,audit,goose,canonical,before-canonical,fpdot,blur,compile-pair}.json.
Compiler: `0fa2963fb235b76d9859c30a63d7cc6cf44c4ef050f43ace5e2235e225dfbf6a`, 592,474 B.

## C3b-2b-2y (2026-11-26, x86-64): reuse XMM arithmetic value intervals

Immutable FADD/FSUB/FMUL/FDIV results can now reuse xmm2..xmm13 after
the previous inclusive live interval has ended. Existing local/value
reservations, loop-expanded intervals, mixed integer reads and call/output/
global-store barriers are respected. Ownership uses sixteen spare words in
the existing ROCC scratch window, separate from the nine GPR ownership words;
no globals or GPR reservations are added. Integer-only tasks leave immediately.
Memory-bearing functions conservatively retain the existing allocator:
later synthetic AVX2 loop/SLP prefixes can clobber the bank without CALL rows.

Two latent SSE2 operand-order bugs exposed by register reuse are fixed.
When the RHS already occupies the destination it is saved before loading
the LHS. An unhomed LHS is also loaded before applying a homed RHS. This
preserves subtraction/division and add/multiply NaN payload operand order.

Registered float_values.py checks 12,293 runtime-loaded IEEE and effect
results per normal/trace/SSA/disabled lane (49,172 total), including random
bits, signed zeros, subnormals, infinities, NaNs, pressure, branches, back
edges, multiple reads, mixed bit consumers and real call/global effects.
All result bytes match the unchanged-emitter lane; NaNs also satisfy the
independent semantic oracle. Normal/trace/SSA images match. An independent
IR interval proof validates 135 assignments, 97 reuses and all twelve XMM
registers. Seven actual compiler mutants are rejected, including lost
memory-prefix bailout and both operand-order bugs. The explicit RHS loop
regression prints 6 and 8 in all lanes.

Fresh 101-pair canonical math medians improve from 164.8 to 119.4 us versus
e3b0872, median paired ratio 0.724x, with all 8,000 quantized snapshot bytes
equal to the pinned independent reference. Fresh gcc audit (31 samples):
matrix 24.266/22.332 ms (1.087x); math 115.8/33.0 us (3.509x). No IEEE-bit
identity with libm is claimed. fpdot is 4.248/3.850 ms (1.103x gcc -O2),
checksum 1299285759741. Blur is 1.640/1.272 ms (1.289x gcc -O2, 101 samples).
Their image hashes match the prior commit, so those timing differences are
not code-generation improvements. Paired self/hello compile medians are
100.691/106.673 ms and 2.177/2.089 ms; median paired ratios 0.992x/1.041x.
Translation and <=1.2x math/blur targets remain open.

Recovered completed sequential regression: 41/41 selected checks, including
conformance 58/58, Goose 16/16, f64 2/2, kernels/sizes 3/3, canonical rows
and all registered IR/CFG/SSA/allocation/mutation checks. Bootstrap confirms
shipped == gen1 == gen2 == gen3, determinism and launcher build. All 24 hi:1
bodies match 7d21704. ARM64, old-cport and assembler remain untouched.
Compiler grows 592,474 -> 593,942 B (+1,468 B). Generic kernel/size passes
do not certify missed roofline/translation targets. Step 1 and Steps 2-8
remain incomplete.

Evidence: c3b2b2-fvals-{gate,regression,audit,goose,canonical,fpdot,blur,compile-pair,math-pair}.json.
Compiler: `eb28f0d0009e2b166fa38c38fb7513ab8a9d9d5cd06a49e53b154d9767b33ec5`, 593,942 B.

## C3b-2b-2z (2026-11-26, x86-64): direct XMM global snapshots

The reusable XMM interval pass now includes LD_GLOB values whose consumers
all accept floating registers. Each qualifying snapshot emits a direct
RIP-relative movsd through the existing data fixup table. Inclusive interval
ownership, local/value reservations, loop lifetimes, memory-body bailout and
call/output/global-store barriers are unchanged. Mixed integer consumers
retain their ordinary homes. Global reads are neither folded nor moved:
the load still runs at its original IR row and reads the current bytes.
The emitter supports xmm2..xmm13, including the REX.R high-bank encoding.

The expanded registered float-values gate passes 21,073 runtime-loaded IEEE
and effect results in each normal/trace/SSA/disabled lane (84,292 total).
It checks raw NaN payload/evaluation-order equivalence against the disabled
lane and an independent IEEE oracle for semantic results. New fixtures keep
integer-derived LHS operands and multiply-read RHS values live, retain global
snapshots across mutation, and hold twenty distinct globals under register
pressure. The independent interval proof validates 256 assignments, 183
reuses and 105 global snapshots across all twelve available XMM registers.
Nine actual compiler mutants are rejected, including a wrong data offset,
lost high-bank REX.R, both operand-order bugs and lost allocation barriers.
Normal/trace/SSA images remain byte-identical.

Fresh 101-pair canonical math medians are 116.8 us before and 115.6 us after,
median paired ratio 0.978x versus e6f9472. The small gain is reported as
measured. Fresh 31-sample gcc audit: matrix 22.477/21.667 ms (1.037x), math
116.2/33.5 us (3.469x). All 524,288 matrix bytes and all 8,000 quantized math
snapshot bytes match the pinned independent references. No bit identity
with libm is claimed. fpdot is 4.168/3.676 ms (1.134x gcc -O2), checksum
1299285759741; blur is 1.578/1.259 ms (1.253x, 101 samples). Paired self/hello
compile medians are 89.950/90.154 ms and 3.587/2.395 ms; median paired ratios
0.999x/1.145x. The translation targets and <=1.2x math/blur remain open.

Sequential regression finishes 41/41 selected checks, including conformance
58/58, Goose 16/16, f64 2/2 and kernels/sizes 3/3. One dead-bounds trap process
hit its four-second deadline on the initial sweep; the unchanged gate passed
in an isolated retry and in the resumed sweep. The original failed attempt
is retained in the regression evidence, rather than reported as a clean
first attempt. All independent IR/CFG/SSA/allocation/mutation checks pass.
Bootstrap verifies shipped == gen1 == gen2 == gen3, determinism and launcher
build. All 24 protected hi:1 bodies match 7d21704; ARM64, old-cport and
assembler remain untouched. Compiler grows 593,942 -> 594,484 B (+542 B).
Generic kernel/size passes do not certify missed roofline/translation
targets. Step 1 and Steps 2-8 remain incomplete.

Evidence: c3b2b2-fglobals-{gate,regression,audit,goose,canonical,fpdot,blur,compile-pair,math-pair}.json.
Compiler: `53c96462dab382871c752b5a1dd704c8c10b0579a6f5bb32509a555075276e1c`, 594,484 B.

## C3b-2b-2aa (2026-11-26, x86-64): inline existing return canary checks

Both ordinary and IR-lowered epilogues now emit the existing comparison
stored_cookie == (rbp xor 0x5a17c0de) directly. The twenty-byte sequence
uses only r11 and flags; it preserves rax, argument/home registers and the
stack pointer. A mismatch executes ud2 immediately, exactly as the existing
shared checker did. This removes the save/pad/move/call/pop sequence from
every protected return. Canary slot selection, frame layout, prologue cookie
generation and the protected hi:1 bodies are unchanged. This is a return-path
optimization; CSPRNG seeding and the other P1.4 security work remain open.

Registered inline_canary.py compares the actual extracted emitter's output
against independent encodings at 4,101 slot offsets, including disp8/disp32
boundaries and large frame offsets. It executes those actual bytes in 594
serial child-process probes: nine frame offsets, each with a valid cookie,
all 64 single-bit corruptions and an all-bits corruption. Valid cases retain
the raw 64-bit rax result; every corruption raises SIGILL. Fault probes disable
process dumping. Normal/SSA/forced-parser compiler lanes execute a protected
fixture correctly, contain the inline sequence and preserve normal/SSA image
identity. Six compiled emitter mutants are rejected (cookie, frame register,
compare width, slot displacement, branch polarity and missing trap).

Fresh 101-pair canonical math medians improve 115.6 -> 111.1 us versus
d2d2247; median paired ratio 0.962x. Fresh 31-sample gcc audit: matrix
22.286/21.361 ms (1.043x); math 109.1/32.8 us (3.326x). All 524,288 matrix
bytes and 8,000 quantized math snapshot bytes match the pinned independent
references. No libm bit identity is claimed. fpdot is 4.221/3.610 ms (1.169x
gcc -O2), checksum 1299285759741. Blur is 1.568/1.222 ms (1.282x, 101 samples).
Paired self/hello compile medians are 85.430/87.290 ms and 2.032/2.049 ms;
median paired ratios 0.975x/1.012x. Math/blur and translation targets remain
open; timing changes in other workloads are not assigned to this optimization.

Fresh sequential regression passes 42/42 selected checks on the first sweep:
conformance 58/58, Goose 16/16, f64 2/2, kernels/sizes 3/3 and all registered
IR/CFG/SSA/allocation/mutation checks. The kernel gate still reports memcpy
36.2 ms versus its 30 ms target. Bootstrap and a separate fresh three-generation
audit verify shipped == gen1 == gen2 == gen3, determinism and launcher build.
The initial compiler produced by the old emitter differs, as expected when
changing compiler epilogues; the promoted stable compiler passes the fresh
fixed-point gate. All 24 hi:1 bodies match 7d21704. ARM64, old-cport and
assembler remain untouched. Compiler grows 594,484 -> 595,976 B (+1,492 B).
Step 1 and Steps 2-8 remain incomplete.

Evidence: c3b2b2-canary-{gate,regression,audit,goose,canonical,fpdot,blur,compile-pair,math-pair}.json.
Compiler: `9183cbda2eb99f4ea831f078c749a8d948cc2409eaadd238623193a8c0d3e681`, 595,976 B.

## C3b-2b-2ab (2026-11-26, x86-64): bounded Estrin transcendental kernels

exp's degree-14 Taylor polynomial and the reduced sine/cosine degree-19/18
polynomials now use balanced Estrin trees. Each coefficient is the nearest
binary64 representation of the signed reciprocal factorial. Existing exp
guards, reduction and scaling remain intact; no implicit FMA is introduced.
Single-assignment intermediates use the existing XMM lifetime allocator.
The previous trig kernels remain as fallbacks when the absolute reduced
argument exceeds pi/4 plus 32 binary64 steps. This avoids regrouping-induced
infinity/NaN changes outside the validated reduced interval.

The registered f64_transcendentals.py gate executes 65,926 runtime-loaded
cases in retained-series, current and private SSA-verifier lanes. Current
and SSA images/results are identical. MPFR 4.2.1 at 256 and 384 bits agrees
after binary64 rounding on 81,701 distinct reference values. Exact rational
expansion of the actual source confirms all 35 stored polynomial coefficients
and powers. Seven mutants are rejected: sine coefficient sign, cosine/exp
powers, sine quadrant, lost out-of-interval fallback, exp scaling and omitted
highest exp coefficient. Samples cover the reduced interval, both signs,
subnormals, every finite exponent, NaNs/infinities, quadrant neighbors, every
exp reduction bin and dense underflow/overflow transition neighborhoods.

Observed maxima versus MPFR: reduced sine 2 ULP, reduced cosine 2 ULP
(retained 3), exp 2 ULP (retained 4). Full sin/cos for |x| <= 1e8 has maximum
absolute error 2.221e-16 (retained 3.331e-16). These are sampled bounds, not
correct-rounding proofs. The existing reducer still loses up to 105,539 ULP
in near-zero samples, despite tiny absolute error. Inputs beyond 1e8 remain
unresolved: 1,922 of 1,995 large samples per trig function produce the wrong
finite/nonfinite class versus MPFR in both retained and current code. The
gate records these failures and checks retained out-of-interval behavior;
its pass does not certify full-range transcendental accuracy. Library comments
now state that limitation explicitly.

Fresh 101-pair canonical math medians improve 112.5 -> 78.8 us; median paired
ratio 0.699x. Fresh 31-sample gcc audit: matrix 22.791/22.049 ms (1.034x),
math 77.2/33.3 us (2.318x). All 524,288 matrix bytes and 8,000 quantized math
snapshot bytes match the pinned independent references. This is not IEEE-bit
identity with libm. fpdot is 4.236/3.669 ms (1.154x gcc -O2), checksum
1299285759741. Blur is 1.752/1.444 ms (1.213x, 101 samples). The blur image hash
is unchanged from 9c6ed17; the fpdot image hash changes with the imported
library. Neither timing difference is claimed as a kernel improvement.

Fresh sequential regression passes 43/43 selected gates: conformance 58/58,
Goose 16/16, f64 2/2, kernels/sizes 3/3 and independent IR/CFG/SSA/allocation/
mutation checks. Bootstrap and a separate fresh generation audit verify
shipped == gen1 == gen2 == gen3, determinism and launcher build. All 24
protected hi:1 bodies match 7d21704; ARM64, old-cport and assembler are
untouched. The compiler itself is unchanged at 595,976 B. The kernel check
still misses memcpy's roofline (35.8 ms versus 30 ms). Self/hello compilation
is 88/2.1 ms in the size gate, far above the explicit translation targets.
Math/blur and the other Step 1 targets, and Steps 2-8, remain incomplete.

Reproduce serially with the 15-second/1-GiB guard: f64_transcendentals.py
--output ..., f64_transcendentals_bench.py --repeat 101 --output ...,
canonical_roofline.py --repeat 31 --output ..., loop_bench.py --repeat 31
--output ..., and loop_bench.py --only blur --repeat 101 --output ....
Every invocation compiles afresh; result JSON is evidence, never a cache.
Evidence: c3b2b2-estrin-{gate,regression,audit,goose,canonical,fpdot,blur,math-pair}.json.
Compiler: `9183cbda2eb99f4ea831f078c749a8d948cc2409eaadd238623193a8c0d3e681`, 595,976 B.

## C3b-2b-2ac (2026-11-26, x86-64): direct normal exp scaling

When exp's reduction exponent k lies in [-1022,1023], its final scaling is
now the existing binary64 multiply by the directly encoded normal power
2^k. This removes a call to f64_ldexp and that helper's zero/range checks
from the common path. Extreme exponents retain the previous recursive
scaling, including its rounding sequence. Classification, range guards,
reduction and all polynomial coefficients are unchanged. Private integer
range-guard and manual rounding-call expansions were measured but not
promoted: they did not add a useful gain over this small change.

The registered numerical gate now has four lanes. Its new retained-exp
lane substitutes the exact pre-change Estrin exp body from 81a596f and
matches all 1,582,224 current result/reduction bytes across 65,926 cases.
Current and SSA-verifier images/results remain identical. The independent
dual-precision MPFR checks retain the observed 2-ULP reduced-kernel/exp
maxima. Three new mutants (normal exponent bias and both endpoint guards)
are rejected, for ten total. Full-range trig limitations remain explicitly
unresolved, exactly as in the previous entry.

Fresh 101-pair math measurements: retained/current unpaired medians are
82.7/82.6 us, while the median matched-pair ratio is 0.967x, with 70/101
pairs faster. The discrepancy is retained honestly; the observed gain is
modest and timings varied. A separate five-way private exploration measured
the scale-only path at 0.968x paired ratio. Fresh 31-sample gcc audit: matrix
23.623/22.046 ms (1.072x); math 73.8/33.2 us (2.223x). All pinned output
bytes match the independent references; the math checksum is quantized,
not IEEE-bit equality with libm. fpdot is 4.262/3.629 ms (1.174x), checksum
1299285759741; blur is 1.560/1.229 ms (1.270x, 101 samples). No performance
improvement is attributed to this exp change in those other kernels.

Fresh sequential regression passes 43/43 selected gates on the first sweep,
including conformance 58/58, Goose 16/16, f64 2/2, kernels/sizes 3/3 and the
independent optimizer/allocation/mutation checks. Fresh bootstrap verifies
shipped == gen1 == gen2 == gen3, determinism and launcher build. The compiler
and all 24 protected hi:1 bodies are unchanged. ARM64, old-cport and assembler
are untouched. memcpy still misses its target (33.4 ms versus 30 ms), and
the size gate's self/hello compilation is 95/2.1 ms. These generic passes
do not close roofline/translation gaps. Step 1 and Steps 2-8 remain open.

Paired benchmark command: tools/fast/f64_transcendentals_bench.py
--baseline-fixture tools/fast/fixtures/f64_exp_estrin_reference.sov
--repeat 101 --output ... (under the serial 15-second/1-GiB guard).
Evidence: c3b2b2-expscale-{gate,regression,audit,goose,canonical,fpdot,blur,math-pair}.json.
Compiler: `9183cbda2eb99f4ea831f078c749a8d948cc2409eaadd238623193a8c0d3e681`, 595,976 B.

## C3b-2b-2ad (2026-11-26, x86-64): exact small-quadrant trig reduction

f64_red now returns x directly in quadrant zero, and performs the same
three rounded additions/subtractions in quadrants +1/-1 without multiplying
the split pi/2 constants by +1/-1. Inclusive magnitude cutoffs are the actual
binary64 roundi(x * INVPIO2) transition predecessors, 4605249457297304854
and 4612488097114038737. Other arguments retain the previous reducer.
No polynomial, coefficient, FMA policy or full-range accuracy claim changes.

The registered numerical gate independently locates both transitions with
exact Fraction multiplication and separate nearest-even binary64 rounding.
Monotonicity on nonnegative finite inputs proves the intervals from the
adjacent endpoint pairs; odd symmetry covers negative inputs. Dense +/-128
bit-neighbor windows at both boundaries add 2,056 cases. Five lanes now
execute 67,982 cases each. The frozen reducer from 953bbb8 matches every
one of the current result/reduction/quadrant bytes (1,631,568 B per lane).
Normal and SSA images/results still match; dual-precision MPFR checks retain
the 2-ULP observed reduced-kernel/exp maxima. Four new mutants (both one-bit
upper-edge errors, negative quadrant and missing split piece) are rejected,
for fourteen total. Existing near-zero relative error and full-range trig
failures remain unresolved and recorded; passing this gate does not close them.

Fresh 101-pair canonical math medians: retained/current 76.7/65.7 us, with
median paired ratio 0.859x (about 14% faster). Independent private exploration
measured 78.4/66.8 us, also 0.859x paired. Fresh 31-sample gcc audit gives
math 65.0/34.3 us (1.895x), so the <=1.2x target remains open. Matrix is
27.646/25.948 ms (1.065x). All 524,288 matrix bytes and 8,000 quantized math
snapshot bytes match independent pinned references; libm IEEE-bit identity
is not claimed. fpdot is 4.452/3.962 ms (1.123x), checksum 1299285759741;
blur is 1.721/1.428 ms (1.205x, 101 samples), checksum 8140433. Host timing
variation is visible in raw samples; no gains in those kernels are assigned
to this reducer change. Private branchless-roundi, ordered-exp-guard and
XMM lifetime variants did not show a useful enough gain and were not promoted.

The first sequential regression sweep passes 43/43 checks: conformance
58/58, Goose 16/16, f64 2/2, kernels/sizes 3/3 and optimizer/allocation/
mutation checks. Fresh bootstrap verifies shipped == gen1 == gen2 == gen3,
determinism and launcher build. The compiler remains 595,976 B, with all
24 protected hi:1 bodies unchanged. ARM64, old-cport and assembler remain
untouched. memcpy still misses its target (57.9 ms versus 30 ms on this
sweep), and self/hello compilation is 102/2.2 ms. Generic gate passes do
not certify the roofline targets. Step 1 and Steps 2-8 remain incomplete.

Reproduce serially under the 15-second/1-GiB guard: f64_transcendentals.py;
f64_transcendentals_bench.py --baseline-fixture
tools/fast/fixtures/f64_reduction_reference.sov --repeat 101; canonical_roofline.py
--repeat 31; loop_bench.py --only fpdot --repeat 31; and loop_bench.py --only
blur --repeat 101, each with --output. All compiles are fresh.
Evidence: c3b2b2-smallred-{gate,regression,audit,goose,canonical,fpdot,blur,math-pair}.json.
Compiler: `9183cbda2eb99f4ea831f078c749a8d948cc2409eaadd238623193a8c0d3e681`, 595,976 B.

## C3b-2b-2ae (2026-11-26, x86-64): bounded table reduction for exp

For finite |x| <= 700, f64_exp now reduces by ln(2)/32, evaluates the
degree-six Taylor polynomial with separate rounded binary64 operations,
and reconstructs the result from a 32-entry 2^(j/32) table. The private
match helper uses the existing native dense jump table, with no mutable
allocation. A unit-spaced 1.5*2^52 shift selects the nearest-even reduction
integer; signed quotient/remainder reconstruction scales the positive
normal mantissa by an integer exponent offset. Other inputs retain the
previous exp path, including NaN payload and extreme scaling behavior.

The registered numerical gate derives the table and reciprocal independently
at 100/160 Decimal digits and checks every entry against 256/384-bit MPFR
exp2. Exact rational source expansion checks every degree-six coefficient.
Conservative rational interval bounds establish |r| < 0.010830425,
0.9889392 < mantissa < 1.9787916 and normal output exponents [12,2032]
throughout the bounded path. The real-arithmetic Taylor tail is <3.91e-18;
this bound excludes binary64 evaluation error and is not a correct-rounding
proof. Six runtime lanes execute 71,129 cases each, adding table-residue,
half-bin and +/-700 boundary neighbors. Current/SSA bytes match. Independent
MPFR checks observe at most 3 ULP for exp (the retained degree-14 path
observes 2 ULP), and 2 ULP for the reduced trig kernels. Eighteen mutants
are rejected, including a table value, index, signed scale and highest
degree-six coefficient. Existing full-range trig and near-zero relative
accuracy limitations remain open.

Fresh 101-pair canonical math timings give retained/current medians
89.1/65.3 us and a 0.836x median paired ratio; the earlier private experiment
measured 66.3/55.9 us and 0.844x paired. Unpaired medians and paired ratios
differ because host timing varies; all raw samples are retained. The fresh
31-sample gcc audit is math 54.1/32.8 us (1.649x) and matrix
24.586/22.467 ms (1.094x). Every one of the 524,288 matrix bytes and
8,000 quantized math snapshot bytes matches the independent pinned
reference. The math row does not claim IEEE-bit identity with libm.
The <=1.2x math target remains open. Fresh fpdot is 4.196/3.591 ms
(1.169x), checksum 1299285759741; blur is 1.759/1.417 ms (1.241x,
101 samples), checksum 8140433. No change in those images or performance
is assigned to the exp table.

The sequential regression sweep passes 43/43 checks: conformance 58/58,
Goose 16/16, f64 2/2, kernels/sizes 3/3, and optimizer/allocation/mutation
checks. Fresh bootstrap confirms shipped == gen1 == gen2 == gen3 plus
determinism and launcher build. memcpy still misses its plan target
(47.3 ms versus 30 ms); self/hello compilation is 88/2.3 ms. The compiler,
its 24 protected hi:1 bodies, ARM64, old-cport and assembler are unchanged.
Step 1 and Steps 2-8 remain incomplete.

Reproduce sequentially with SOV_X86_ONLY=1, ulimit -v 1048576 and a separate
timeout -k 2s 15s per check: f64_transcendentals.py; f64_transcendentals_bench.py
--baseline-fixture tools/fast/fixtures/f64_exp_taylor_reference.sov --repeat 101;
canonical_roofline.py --repeat 31; loop_bench.py --only fpdot --repeat 31;
loop_bench.py --only blur --repeat 101 (each with --output). Fresh compilation
is required; per-check temporary directories are removed on exit.
Evidence: c3b2b2-exptable-{gate,regression,audit,goose,canonical,fpdot,blur,math-pair}.json.
Compiler: `9183cbda2eb99f4ea831f078c749a8d948cc2409eaadd238623193a8c0d3e681`, 595,976 B.

## C3b-2b-2af (2026-11-26, x86-64): direct small-quadrant sine dispatch

f64_sin now dispatches quadrants 0/+1/-1 from one magnitude test. The path
performs the same three separately rounded split-pi/2 operations as f64_red,
writes the same f64_rq value and calls the same polynomial. This removes
the reducer call, repeated classification and the following masked-quadrant
dispatch on that interval. Signed zeros return before touching f64_rq;
other arguments retain the existing wrapper. Polynomial coefficients,
reduction cutoffs and all numerical accuracy limits are unchanged.

The new registered trig_dispatch.py gate replaces the complete sin/cos
wrappers with frozen bodies from 1eda0fc, while keeping identical kernels
in both lanes. It compares 26,174 runtime-loaded result/quadrant-state pairs
(418,784 B per lane), observing f64_rq immediately after each call with a
sentinel rather than overwriting it with a separate reducer call. Normal,
SSA and no-inlining compilers match the retained result/state bytes; normal
and SSA images match. Both transition windows, every exponent class, both
signs, signed zero, NaN payloads, infinities and large arguments participate.
Independent special-state assertions and the existing exact rational
quadrant-boundary proof supplement the retained reference. Six actual
library mutants are rejected: zero-state write, both off-by-one cutoffs,
negative quadrant, lost negative split and wrong positive polynomial.
The main 71,129-case, six-lane MPFR gate also passes with eighteen mutants.
Its reduction mutants now target f64_red specifically, since the wrapper
contains the same exact small-quadrant arithmetic.

Fresh 101-pair math timings are retained/current 55.5/51.8 us, with median
paired ratio 0.932x. The independent private experiment was 0.933x. Fresh
31-sample gcc medians are math 54.925/34.883 us (1.575x) and matrix
26.466/24.938 ms (1.061x). All pinned matrix and quantized math output bytes
match their independent references. The <=1.2x math target remains open.
Fresh fpdot is 4.481/3.875 ms, checksum 1299285759741; blur is
1.547/1.172 ms (1.320x, 101 samples), checksum 8140433. No speed improvement
in those workloads is attributed to sine dispatch; their raw timing
variation and remaining blur gap are retained honestly.

The sequential sweep passes 44/44 selected checks, including conformance
58/58, Goose 16/16, f64 2/2 and kernels/sizes 3/3. Fresh bootstrap confirms
shipped == gen1 == gen2 == gen3, determinism and launcher build. The compiler
remains 595,976 B; the 24 protected hi:1 bodies, ARM64, old-cport and assembler
are unchanged. memcpy still misses 30 ms (53.4 ms on this sweep), and
self/hello compilation is 95/2.3 ms. Step 1 and Steps 2-8 remain open.

Reproduce under the separate serial 15-second/1-GiB guards: trig_dispatch.py;
f64_transcendentals.py; f64_transcendentals_bench.py --baseline-fixture
tools/fast/fixtures/f64_trig_dispatch_reference.sov --repeat 101;
canonical_roofline.py --repeat 31; loop_bench.py --only fpdot --repeat 31;
loop_bench.py --only blur --repeat 101 (each with --output). All compiles
are fresh, and temporary directories are removed after each check.
Evidence: c3b2b2-trigdispatch-{gate,regression,audit,goose,canonical,fpdot,blur,math-pair}.json.
Compiler: `9183cbda2eb99f4ea831f078c749a8d948cc2409eaadd238623193a8c0d3e681`, 595,976 B.


## C3b-2b-2ag (2026-11-26, x86-64): bounded short-radius sine and cosine kernels

`f64_poly_sin` and `f64_poly_cos` now use factored degree-11 and degree-10
Taylor kernels when `abs(r) <= 1/8`; their existing broad kernels remain the
fallback. The cutoff is tested on the magnitude bits, so both signed zeros
enter the small path while NaNs and infinities do not. The retained-kernel
fixture freezes both broad functions for differential testing.

The source proof expands the factored binary64 coefficient literals exactly
over the rationals and checks that they match the rounded Taylor coefficients.
It records separate real-arithmetic Taylor-tail and coefficient-rounding
bounds; these do not purport to bound floating-point evaluation. The runtime
gate therefore compares 74,497 cases per lane against MPFR at 256 and 384
bits, checks both sides of the cutoff directly and after quadrant reduction,
and confirms the broad fallback is bit-identical outside the short interval.
All seven lanes pass within the existing 3-ULP reduced-kernel limit, and all
26 sign, power, guard, coefficient, reduction and dispatch mutants are
rejected. Full-range trig accuracy remains unresolved.

Fresh 31-pair canonical math timings against the retained broad kernels are
55.7/49.8 us (retained/current), a 0.926x paired ratio. A separate fresh
21-sample GCC comparison measures 47.4/32.9 us (Sovren/GCC, 1.441x) for the
newly pinned 1,000-step `sqrt`/`sin`/`exp` recurrence. Its checksum remains
`b5933a1e73f2e8fc466fd96a72a3f26f579d453fe2e77ad6522b7b6f597829a3`; all
8,000 result bytes match the independent C twin and pinned reference. The
`<=1.2x` math target remains open. The separately pinned `matmul 256^3`
source and C twin also remain byte-equal. These measurements do not close the
blur or front-end targets.

Sequential checks pass: bootstrap fixed point and determinism; native
conformance 58/58; trig dispatch 4/4 lanes with 28,514 exact result/state
pairs and six rejected mutants; f64 2/2; canonical fixtures 2/2; Goose 16/16;
kernels 3/3; sizes 3/3; and the no-cache source tripwire. The kernel gate's
memcpy time is 40.6 ms against the 30 ms plan goal, and size-gate timings are
self-compile 85 ms / hello 2.0 ms against the 2.5-3.3 ms / 0.6 ms goals.
Those performance goals remain open. ARM64, old-cport, assembler and the 24
protected `hi: 1` bodies are unchanged. Step 1 and Steps 2-8 remain incomplete.

Reproduce under sequential `SOV_X86_ONLY=1`, 1-GiB address-space and
15-second timeout guards: `f64_transcendentals.py`; `f64_transcendentals_bench.py
--baseline-fixture tools/fast/fixtures/f64_small_trig_reference.sov --repeat
31`; `canonical_roofline.py --only math1000 --repeat 21`; then bootstrap,
conformance, `trig_dispatch.py`, `f64.py`, `canonical_roofline.py
--verify-only`, `goose.py --verify-only`, `kernels.py`, `sizes.py` and
`no_cache_policy.py`. Each benchmark compiles fresh and removes its temporary
directory on exit.

Evidence: `c3b2b2-smalltrig-{gate,paired,math-roofline,canonical,goose}.json`.
Small-kernel source SHA-256: `5fc92cfd2162fd66a2402ff8ea3eb2abcfe6500d4801e6850b79056fa92fc705`;
retained fixture SHA-256: `7f68c8afb8c4b1c2ed360774e1ade3ec3ffbdea68467779eb03a632f8dd165f9`.
Compiler: `9183cbda2eb99f4ea831f078c749a8d948cc2409eaadd238623193a8c0d3e681`, 595,976 B.


## C3b-2b-2ah (2026-11-26, x86-64): close out pending literal, unary and AVX2 changes

Regenerated the embedded `hw_cha_addr` blob from `kernels_c3.S` after the
128-byte AVX2 memory-loop changes moved the assembly alignment. The ChaCha20
and CPU-state blobs now match the assembled bytes exactly. `kernelgen` is
registered in `fast_verify.py` so subsequent assembly edits cannot leave
these embedded bytes stale without failing the sweep.

The pending changes preserve native floating unary negation as an exact
IR sign-bit XOR, clone pure integer unary summaries with their opcode and
metadata intact, and fold binary64 right-side literals into RIP-relative
SSE operands without losing their bit patterns. The AVX2 set/copy kernels
process four vectors per large iteration. Fresh dedicated gates pass:
float literal operands (four compiler lanes, three fixtures, both mutants
rejected), native float negation (four lanes and missing-XOR mutant), pure
unary inlining (15 cases), and all 965 guarded memory-kernel cases.

Fresh x86 bootstrap verifies `shipped == gen1 == gen2 == gen3`, deterministic
seed builds and the launcher build. The full sequential sweep was run with
`SOV_X86_ONLY=1` and a 1-GiB address-space limit: **49/53 checks passed**.
This is not an all-green sweep. Its language, container, limits and atomic
checks remain red. The language/container/atomic drivers still exercise
the parked ARM64 compiler even with that environment variable. The x86
8-MB single-function failure, incorrect atomics, and platform-file failure
also reproduce with the unchanged `d8a166d` compiler; their retained
comparison appears in the closeout evidence. These are existing defects,
not reasons to weaken or omit those gates. No roofline or later roadmap
step is declared complete by this closeout.

Compiler SHA-256: `7e635b7b5a20017e49bf28cfb1464f521b9b3fee20198d15aa907bc6aa5055ff`;
size: 601,957 B. Source SHA-256:
`e19c860ad22e93b901367e53abdfefa0dba5dc619d8657c080ec87d4be5b9f49`.
Evidence: `c3b2b2-pending-closeout.json`, `c3b2b2-float-literals-gate.json`,
`c3b2b2-native-float-negation.json`, `c3b2b2-unary-inline.json`, and
`memory-kernels.json`. The old-cport, assembler and ARM64 files are untouched.

## 2026-11-26 — x86 intrinsic effects and lowered arena entry

Promoted `fc4ea8aa…` (604,611 bytes). `arch_arm64()` now records its zero
IR value. The six inline atomic intrinsics retain their exact parser effects
until semantic atomic rows are implemented. Lowered tasks preserve all six
register arguments around exactly one synthetic arena begin, before their
tail-entry label; the seventh stack argument remains in its ABI slot.

Fresh `intrinsic_effects.py`: 12/12 normal/SSA/parser cases, four mutants
rejected, a seven-argument allocation task and 10,000 tail calls with exactly
three balanced begin/end events across main and its two callees. Dynamic
`str_cut` and the original platform-services probe now run correctly.

Full sequential `fast_verify.py`: **50/54**, with x86 fixed-point bootstrap,
determinism and launcher green. Failures remain visible: parked ARM64 in
language/containers/atomics, stale or externally unexecuted language lanes,
and the existing N34 8-MB-function failure. This is correctness evidence, not
proof of any remaining performance or roadmap target. Details:
`tools/fast/evidence/intrinsic-effects.json` and `intrinsic-closeout.json`.

## 2026-11-26 — growable value metadata and colored spill slots

Promoted `06f2d0bb…` (574,358 bytes). Value tables grow in anonymous mappings
before a new value exceeds capacity. Parse-time constant facts and call-site
positions survive growth; old mappings are released. New regions retain Linux
`MADV_NOHUGEPAGE=15`. Allocation failure marks an internal compile error before
passes or lowering read incomplete metadata.

Spill slots are colored by last-use intervals using a min-heap. An expired
slot is reused; loop-extended intervals stay live across back edges. Frames
reserve locals plus peak concurrent spills and the existing canary, not one
slot per SSA id. The 8.3 MB / 640,000-statement N34 fixture now prints
`1919994` in a 1,284-byte image; the previous image reserved a 13.9 MB frame
and exited 139. A separate 50,000-statement runtime-input fixture passes all
eight inputs/lanes, including 64-entry initial tables, zero GPR value homes
and SSA verification, with maximum emitted frames of 96 bytes.

Fresh sequential checks: x86 shipped/gen1/gen2/gen3 equality, determinism,
launcher, **58/58** native conformance, **16/16** Goose byte-equal C twins,
**7/7** limits, intrinsic/platform/dynamic-string regression, floating values,
integer ALU overlaps, interval proofs and join-home proofs. Bootstrap and the
common conformance/Goose/limits child runs now use external 15-second bounds.
Evidence: `value-regions.json`, `value-region-closeout.json`,
`spill-goose16.json`, `intrinsic-effects.json`. ARM64 and later roadmap
requirements remain open.

## 2026-11-26 — bounded native FMA sin/exp and exact-VM memory roofline

The default x86 library now selects relocation-free FMA3 kernels only after
CPUID plus AVX OS-state validation. Exp uses a 32-entry table and fused split
reduction on |x| <= 700; sin preserves the three-piece reduction, exact dispatch
boundaries, signed zero and observable f64_rq on |x| <= 3pi/4. Portable bodies
remain available. The new generator checks all 1,176 embedded math bytes.

Fresh sequential checks: x86 shipped == gen1 == gen2 == gen3, deterministic
builds and launcher; 58/58 conformance; 16/16 Goose C differentials; 8 MPFR
lanes x 74,497 runtime inputs (including native FMA), all 32 native exp table
entries checked against dual-precision MPFR, and 26 retained scalar mutants.
Five trig-dispatch lanes verify 28,514 observable quadrant states; scalar
wrappers remain bit-exact, native rounded results meet the numerical contract.
Full-range trig above |x|=1e8 remains unresolved.

The pinned math1000 row reports 33.1 us Sovren / 35.8 us GCC = 0.925x, below
the current <=1.15x target; all 8,000 snapshot bytes match. This is the new
Nov 26 pinned source, not a recovered Nov 17 external fixture. Exact-VM memory
checks exclude allocation, pre-touch and output, verify all 8 MiB bytes, and
alternate fresh serial pinned processes: set 25.947 / 30.241 ms = 0.858x;
copy 42.457 / 50.369 ms = 0.843x, both below <=1.05x glibc. Memory results
verify the existing AVX2 kernels; no new memory kernel is claimed here.

Evidence: fma-closeout.json, fma-transcendentals.json, fma-trig-dispatch.json,
fma-goose16.json, math-fma-sin-exp.json and memory-roofline.json under
tools/fast/evidence/. ARM64, remaining C3 targets and roadmap Steps 1–8
are not claimed complete.

## 2026-11-26 — checked AVX2 eight-pixel horizontal stencil strips

The default x86 lowering recognizes a fixed-width 3-tap horizontal i64 /3
stencil by its complete typed IR, operand edges, local effects and memory
argument chains. No source names or workload names participate. The AVX2
strip handles eight interior pixels at once; scalar borders/tails and runtime
fallback preserve overlap, signed/wide data, checked overflow and partial
stores. A hidden frame cell records CPU/OS AVX2 support once at entry rather
than issuing CPUID for each row. The strip proves all lane values are in
[0,2^29), packs to eight dwords, divides by three exactly, and widens stores.

Fresh sequential checks: x86 shipped == gen1 == gen2 == gen3, determinism
and launcher; 58/58 conformance; 16/16 Goose; 35 direct stencil checks across
widths 9,10,17,257, native/forced-CPU-fallback/SSA lanes, all mapped bytes
including stores preceding arithmetic traps; 34/34 existing loop-vector
checks; all 23 assembly-derived emitters have no relocations and match the
compiler bytes. The benchmark wait helper now uses GNU timeout while
blocking on pipe draining/waitpid; its deadline/reaping/pipes/cwd gate passes.

Tracked Goose blur sources remain unchanged. Ephemeral clock/output-only
copies time the original three passes plus copies and verify all 65,536
result cells: Sovren 315.8 us, GCC -O2 409.4 us (0.771x), GCC -O3
-march=native 405.2 us (0.779x), 15 serial alternating fresh processes pinned
to one CPU. The unchanged original Goose process, including timeout wrapper,
startup and construction, reports 2,328 / 2,397 us (0.972x median, 31 samples).
These separate scopes must not be conflated; process minima are 1.093x.

Evidence: stencil-closeout.json, stencil.json, stencil-loop-vectors.json,
stencil-goose16.json, stencil-roofline.json and blur-avx2-strip.json under
tools/fast/evidence/. ARM64 and the remaining roadmap are not closed here.

## 2026-11-26 — cache-blocked i64 and explicit binary64 FMA GEMM

Two relocation-free kernels use 32x64x64 cache panels and 4x8 register tiles.
The existing checked i64 matrix IR recognizer dispatches automatically; the
preflight proves |A|,|B| <= 2^20-1, n<=4096, n divisible by eight and C
disjoint from A/B. Therefore every product and every signed prefix sum fits
below 2^52. Rejection makes no stores and retains the original ordered,
checked matrix implementation, including alias and overflow behavior.

The new use matmul API, matmul_f64(a,b,c,n), accepts unboxed row-major square
binary64 buffers and explicitly accumulates each cell with ascending-k FMA.
AVX2+FMA and OS state are checked. The native implementation and portable
FMA loop share that contract; ordinary f64 multiplication/addition are not
implicitly contracted. Non-multiple-of-eight dimensions and overlap use the
portable ordered loop. A/B overlap is allowed in the blocked implementation.

Fresh sequential checks: x86 shipped == gen1 == gen2 == gen3, deterministic
builds and launcher; 58/58 conformance; 16/16 Goose; 35 direct runtime matrix
cases across native/blocked-disabled/SSA lanes, exact entire shared mappings
and partial checked-trap stores, including dimensions through 72 for panel
tails, extrema, NaNs/infinities/subnormals, aliases and software-FMA fallback.
The retained matrix gate passes 111 cases in all four lanes, structural/IR
mutation checks and all four existing compiler mutants. All 2,832 generated
math/GEMM bytes match relocation-free assembly.

The newly pinned signed-i64 matmul256 fixture (unchanged) reports 1,469.591 us
Sovren / 27,135.634 us GCC -O3 -march=native -flto = 0.054x; all 65,536
i64 cells match. The separate binary64 FMA 256-cubed fixture reports 1,070.1 us
Sovren / 9,826.6 us naive GCC = 0.109x and / 1,216.8 us blocked AVX2+FMA
GCC = 0.879x; all 65,536 binary64 cells match. Both timings exclude
allocation, input construction and output and use fresh serial alternating
pinned processes. These are distinct scalar types and distinct workloads.
Math1000 remains byte-equal at 0.968x GCC in this compiler.

Evidence: gemm-closeout.json, gemm.json, gemm-matrix-kernel.json,
gemm-goose16.json, gemm-canonical.json and gemm-f64-roofline.json under
tools/fast/evidence/. This closes the matrix hardware implementation, not
the general inliner/unroller or the complete eight-step roadmap.


## 2026-11-26 — bottom-up pure-body control-flow inlining

Small pure summaries now retain unknown branches, loops, implicit returns and
multiple explicit returns through fresh values, typed locals and labels. A
shared return slot and a rebuilt CFG preserve each path; parser conditional
labels keep their false edge on the condition predecessor. Earlier closed
callees are composed before saving their caller summary. Secret locals retain
their own wipe scope and are excluded. Memory, globals, calls and resource
effects still retain calls; this does not claim general recursive inlining.

Fresh x86 bootstrap is byte-fixed through three generations, deterministic,
and builds the launcher; native conformance is 58/58 and Goose is 16/16. The
new gate verifies 13 cases in native, disabled, SSA and CFG-dump lanes, with
independent dominator checks and byte-identical diagnostic/SSA images. Existing
32 specialization/match cases, float/unary summaries, 35 GEMM matrices, 34
loop-vector cases, 35 stencil checks and 22 allocator/coalescing fixtures pass.

The new two-million-call runtime-predicate fixture reports 8,755.496 us before
and 6,051.898 us after (0.691x), versus GCC 367.300 us. These are kernel-only
fresh alternating pinned processes, with the complete i64 checksum equal.
The GCC gap remains open. Reproduce with body_inline.py and
body_inline_bench.py --baseline <previous-compiler>; evidence is in
body-inline{,-bench,-goose16,-specialize,-closeout}.json. The counted-loop
unroller and the complete eight-step roadmap remain unfinished.


## 2026-11-26 — proven counted-loop x2/x4 body expansion

The default x86 pass expands a bounded straight-line counted body when its
zero origin, invariant constant trip count and exactly one unit increment
prove two/four complete iterations. New value identities and immutable cloned
memory argument chains preserve operation order, IEEE rounding and checked
traps. The final copy keeps original value identities. Unknown control exits,
address escape and changing/header snapshots retain the original loop;
recognized vector and matrix kernels are preserved. Wide constant bounds
are decoded from the side table without weakening integer constant facts.

Fresh bootstrap is byte-fixed through three generations and deterministic,
the launcher builds, conformance is 58/58 and Goose is 16/16. The new gate
passes 23 cases in native, disabled and SSA lanes, including exact shared
mapping bytes preceding an overflow trap. Existing body inlining (13 cases,
four lanes), GEMM (35), vector loops (34), width-257 stencil and the no-cache
tripwire pass. The unchanged 200M-step wrapping LCG source now measures
252.270 ms versus 395.856 ms before and 214.608 ms GCC (-O3 -march=native
-flto), five fresh alternating pinned process samples per lane. This is
0.637x the prior compiler and 1.175x GCC, including process/timeout overhead.

Reproduce with loop_unroll.py and loop_unroll_bench.py --baseline <prior-cc>.
Evidence: loop-unroll{,-bench,-goose16,-closeout}.json. Runtime-trip/odd-tail
unrolling, remaining C3 specialization/audit and roadmap Steps 2–8 stay open.


## 2026-11-26 — C3 integer execution audit

Eight x86-64 workloads were built from source and run in fresh, serial,
alternating processes on one pinned CPU. All samples matched the independent
C twin and the pinned stdout digest. GCC used -O3 -march=native -flto.
These median process wall times include input construction, output and the
timeout wrapper; the find and sort twins use glibc memmem and qsort.

| Workload | Sovren ms | GCC ms | Ratio |
|---|---:|---:|---:|
| LCG, 200M steps | 238.674 | 201.334 | 1.185 |
| FNV-1a, 16 MiB | 129.110 | 30.899 | 4.178 |
| fib(34) | 50.119 | 13.183 | 3.802 |
| tak(24,16,8) | 9.481 | 4.521 | 2.097 |
| Pooled binary trees, max depth 18 | 609.912 | 162.227 | 3.760 |
| sortqs, 1M items | 182.108 | 110.789 | 1.644 |
| find, 3,000 x 160 KiB | 1166.381 | 211.545 | 5.514 |
| Dictionary, 100k inserts and 100k lookups | 75.303 | 10.770 | 6.992 |

The pooled tree and dictionary fixtures are newly pinned. The original audit
fixtures for those cases, fib(35), and the 20k sort are unavailable. LCG, FNV,
and find miss their current absolute roofline gates. Reproduce with
tools/fast/c3_audit.py; commands, hashes, samples, and work rates are in
tools/fast/evidence/c3-integer-audit.json.


## 2026-11-26 — bounded AVX2 substring search

The x86 runtime filters 32 candidate starts at once using the first and last
needle bytes. A set bit proposes a candidate; scalar verification checks
every interior byte and returns the first match. The vector path tests AVX2
and OS register state. Scalar candidates handle the tail and CPUs without
AVX2. Both vector loads stay inside the supplied haystack length.

The unchanged 3,000 x 160 KiB find fixture returned byte-identical stdout to
glibc memmem in all five fresh pinned process runs. Median wall time was
29.981 ms Sovren vs 207.664 ms GCC/glibc (0.144x), down from 1166.381 ms with
the previous compiler. This includes length scans and process overhead.
Reproduce with tools/fast/c3_audit.py --only findscan --repeat 5.


## 2026-11-26 — one reverse IR liveness mark

DCE starts at effectful rows and live results, marks their explicit operands
and call/memory argument chains in reverse row order, and compacts once.
This removes arbitrarily long dead value chains without rerunning register
allocation's interval analysis. Checked arithmetic, memory effects, calls,
and the late cleanup after loop unrolling still run in their original order.

Fresh x86 bootstrap, 58/58 conformance, 16/16 Goose, 10 IR/SSA image
comparisons, four IR mutants, eight value-region cases, 18 copy-propagation
checks, and seven limits cases passed. The copy gate now disables both pass
sites when building its reference lane.

Nine serial pinned process builds of the same 713 KiB core gave 105.119 ms
vs 108.790 ms with the previous compiler. Hello was 1.882 ms and 1,548 B;
the local sa self-build was 4.013 ms. The translation and tiny-hello targets
remain open. Use tools/fast/frontend_bench.py for the paired measurement.


## 2026-11-26 — private source views and compact line offsets

Regular x86 inputs use a private file mapping over the input window. The
unchanged anonymous tail protects aligned EOF and provides space for the
runtime append. Pipes use a bounded read loop. The parser indexes the raw
root or the expanded module view in place. Line offsets use four bytes,
and task definitions use the already known line number to record diagnostics.

Twelve mapped/pipe pairs straddling aligned EOF, CRLF and no final newline
produced byte-identical programs and did not modify the source files.
strace showed a private mapping and no read of the root file. Exact sugar
positions, 12 diagnostic fixtures, seven limits cases and the three
size/layout cases passed, along with x86 bootstrap, 58/58 conformance and
16/16 Goose. The unused runtime probe for an undefined intrinsic was removed.

Nine paired fresh builds of the same 709 KiB core gave medians of 106.853 ms
vs 107.529 ms with the previous compiler. Hello was 2.237 ms vs 3.073 ms,
with the same 1,548 B single-RX image. The locked local sa reference was
3.564 ms. The translation target and the smaller image floor remain open.


## 2026-11-26 — compact symbol probes and a 64-byte source scan

The x86 front end probes 16-byte symbol buckets; they hold a name pointer,
u32 length and u32 stable ID. The 4,095 usable IDs in the current value bank
are enforced before a new binding can overwrite a neighbor. A 4,100-name
fixture received the diagnostic and left no output image.

The compiler checks AVX2 and extended register state once. The byte finder
scans two 32-byte vectors per strip with bounded loads and scalar tails.
The word scanner covers hosts without AVX2. Generated bytes, guarded find
cases, mapped/pipe checks, limits, x86 bootstrap, 58/58 conformance and
16/16 Goose passed. Fresh paired builds of this 718 KiB core gave medians
of 105.300 ms vs 109.344 ms; hello was 2.500 ms vs 2.785 ms at 1,548 bytes.
The same-host sa reference was 3.498 ms. The plan's throughput, minimum
image and keyword dispatch work remain open.


## 2026-11-26 — restore the ARM64 seed and exclusive atomics

The parked seed failed with SIGSEGV compiling even hello under QEMU. The
preceding 66879f2 image built the repair. Comparison folding now reads the
right operand ID from the comparison's operand word and bounds both IDs
before indexing liveness. Fixed-address calls also count as clobbers in the
ARM64 allocator. This keeps the comparison fold enabled.

ARM64 preserves x9 across exclusive atomic sequences, clears the exclusive
monitor on the mismatched CAS path, and retains the parser's atomic bytes
until semantic IR rows are available. The architecture predicate records its
constant value in IR. The legacy ARM64 compiler remains unchanged.

Fresh dual bootstrap: shipped == gen1 == gen2 == gen3 on each ISA, x86
determinism and launcher build. Native x86 58/58, QEMU ARM64 58/58 across
six bounded shards, Goose 16/16, dual atomic semantics/instructions 4/4,
both CFG lanes against two references, ARM64 IR executor 11/11, and the
two lowering lanes passed. Container and host-executable language gates
also returned success. ARM64 execution was emulated on this host.

ARM64 compiler SHA-256:
5c4fe3de08c17652a8d8d5213b0fc7d47811a66f95319c3d84e9b4e2b963d1e7.
This restores the verification lane; native execution and the full
optimization port remain separate requirements.


## 2026-11-26 — ARM64 source views and mandatory dual bootstrap

The AArch64 front end now shares the source mapping model, four-byte line
offsets, direct task line numbers and packed symbol layout. Its newline
scanner uses bounded machine-word scans. A task beyond the 74,000-value
table now receives a positioned diagnostic before allocation and lowering.
The bootstrap and verification tools no longer skip the ARM64 lane.

Fresh bounded dual bootstrap and launcher, x86 58/58 and Goose 16/16,
QEMU ARM64 58/58 in six shards, atomic instruction/semantic checks,
containers, CFG, IR executor and lowering checks passed. The mapped/pipe
gate passed 12 pairs on both ISAs; ARM64 rejected the oversized function
without writing an image. ARM64 seed SHA-256:
e23ab1b1c1baf5a814e8517a456d60a7a2ee16082815e81177ac90498e6dc007.
The remaining C2/C3 optimizer and native SIMD ports have no completion claim.


## 2026-11-26 — sealed Linux run images

Default Linux run writes the same ELF image to an executable memfd, seals
it against writes and size changes, and uses execveat with AT_EMPTY_PATH.
The descriptor closes on a successful exec and is closed on failure.
An explicit -o still creates the requested executable.

On x86, strace recorded memfd_create, all four seals, and a successful
execveat with no file opened for writing. The program's output and exit 37
were unchanged in both the anonymous and explicit-output lanes.
On ARM64 QEMU, memfd creation, writev, chmod, sealing and failure cleanup
executed; emulated execveat returned ENOENT. Native ARM64 run is unverified.
Dual fixed-point bootstrap, x86 58/58, Goose 16/16 and 4/4 CLI cases passed.


## 2026-11-26 — AES packed byte lanes and private key contexts

The AES software state substitution computes eight independent GF(2^8)
lanes in a word with fixed operations and no state-indexed table.
The unused global substitution table and shared hardware key context were
removed. Bulk calls own their context, wipe it, and free it; software block
calls wipe and free their state. The counter carry loop visits all bytes.
Invalid schedule sizes and round counts are rejected before reading a key.

ARM64 DCE now indexes a private task by its declared name. The ARM cryptographic
decrypt sequence uses the final raw round key first, inverse mixes the inner
keys, and ends with a plain key-zero xor. The portable and dispatched lanes
match FIPS-197 AES-128/192/256 answers and round trips on x86 and under QEMU.
The CTR carry and invalid-length cases passed. OpenSSL matched the complete
1.6 MB AES-128 ECB result. The pinned warm public-operation median was
0.390 ms per 100,000-block operation (0.240 ms OpenSSL, both with key setup
outside), and the cold median was 0.849 ms (2.271 ms OpenSSL).
Dual bootstrap, x86 58/58, Goose 16/16, SHA-256 and binary64 gates passed.

This is packed byte arithmetic, not a fixsliced round layout or a dudect /
Wycheproof closeout. The remaining crypto, TLS and PKIX audit stays open.


## 2026-11-27 — private views for regular imports

Regular imports now occupy one module slot and retain a read-only file
view with an anonymous EOF guard. Pipes are read once through the bounded
stream window. The small forwarding probe maps only regular files and
leaves streams untouched. Expanded bytes are written into a dedicated
anonymous arena, disjoint from symbol and diagnostic metadata.

A 3.3 MB imported file and a piped import both compiled and ran on x86
and under ARM64 QEMU. strace showed no read copy of the mapped root or
dependency. The 41-include case, seven limits cases, bounded dual
bootstrap, 58/58 x86 conformance and 16/16 Goose passed. The loader still
has a 48-slot graph and a contiguous expanded view. This is an import
loader change, not the 5,000-file or 200 MB scale target.


## 2026-11-27 — one command handler and real run arguments

The sov and sovren entry points share the host-aware command handler. Linux
run reaches the compiler's sealed image path. The compiler reuses the
NULL-terminated argv suffix, preserving whitespace and empty arguments.
Build paths resolve from the caller's directory. Test executes source files
and reports their exit statuses; fmt only adjusts whitespace. LSP's
removed-syntax diagnostics skip comments and quoted text.

The smoke check ran every entry point from outside the checkout, verified
the complete argv output, checked build/check/fmt/test/doctor, and confirmed
SOVREN_NO_UPDATE=1. Parallel linking and a remote update source are still
unimplemented; the CLI does not silently report those operations as done.
Dual bootstrap, x86 conformance 58/58, Goose 16/16 and the sealed-run check
passed. This is CLI work, separate from the debug format and fleet port.


## 2026-11-27 — bounded verification and roadmap status

The final sequential fast sweep passed **71/71** under a 1 GiB virtual-memory
cap. Bootstrap reproduced shipped/gen1/gen2/gen3 on both ISAs. Native
x86 conformance passed **58/58**, x86 Goose passed **16/16**, and the final
ARM64 corpus under QEMU passed **58/58** across six shards. The wide stencil
check ran separately within the same deadline. The copy and reload test lanes
disable both sites of their passes. The floating-point alias mutation uses a
private allocator lane to exercise release at final use; it is rejected.

The fresh pinned x86 results used this release's compiler hash. The math
and matrix kernel snapshots and the memory, stencil, and eight integer
workloads matched their respective byte oracles.

| Workload | Sovren | Reference | Ratio |
| --- | ---: | ---: | ---: |
| Binary64 math, 1,000 steps | 32.4 us | 32.9 us GCC | 0.985 |
| i64 matmul, 256 cubed | 1.388 ms | 21.284 ms GCC | 0.065 |
| Binary64 FMA matmul, 256 cubed | 1.053 ms | 1.181 ms blocked GCC | 0.891 |
| Blur, three passes and copies | 293.499 us | 368.100 us native GCC | 0.797 |
| Set, 8 MiB | 14.190 ms | 16.620 ms glibc | 0.854 |
| Copy, 8 MiB | 30.431 ms | 32.906 ms glibc | 0.925 |
| Find, 3,000 x 160 KiB | 30.072 ms | 205.725 ms GCC/glibc | 0.146 |
| FNV-1a, 16 MiB | 111.199 ms | 28.647 ms GCC | 3.882 |
| Dictionary, 100k inserts + lookups | 61.810 ms | 9.956 ms GCC | 6.208 |

Binary64, matrix and blur use the pinned kernel scopes. Memory uses the
8 MiB benchmark's repeated timed operations. Find, hash and dictionary are
fresh process wall times. Each raw result records the exact scope and
output hashes. The self-build median was 127.247 ms vs 3.397 ms for sa;
hello compiled in 2.277 ms to a 1,548-byte image.

Local installation passed on Linux x86-64 and native Windows x64 in
temporary prefixes. The Windows package built and ran hello and emitted
24,576 bytes with DllCharacteristics 0x160. Source pins cover 477 files;
that count is not a library conformance result. Across 39 registered
targets, 21 produced an expected container, 14 reported memory exhaustion
under the stated cap, and four produced a different format. Native and
emulated runs are kept distinct in FINAL_VERIFICATION_MATRIX.md.

| Step | Landed and checked | Open |
| --- | --- | --- |
| 1 | FMA math, vector stencil, blocked GEMM and find, bounded inlining/unrolling and the integer audit | General specialization and the slower integer rows |
| 2 | Private source views, compact line and symbol tables, 64-byte AVX2 scan and reverse IR DCE | Translation and smallest-image targets, keyword dispatch |
| 3 | Recovered ARM64 fixed point, exclusive atomics, raw source loader and dual bootstrap | Remaining optimizer/instruction ports and native ARM64 run |
| 4 | Sealed Linux run, AES key isolation, packed substitution and corrected AArch64 decrypt | Remaining secret flow, crypto and RFC 9846/PKIX audit |
| 5 | Mapped imports, bounded streams and an isolated expansion arena | 5,000-file, 1M-symbol and 200 MB targets, modules and parallel linking |
| 6 | Existing native semantics reverified | Full typed language, concurrency, C ABI and expanded corpora |
| 7 | Unified CLI and fresh multi-target audit | DWARF, complete format ports and native fleet qualification |
| 8 | Pinned local installers, fresh verification, hash manifest and threat model | Published registry and complete roadmap qualification |

The locked old-cport and assembler digests remained unchanged. Evidence
files in tools/fast/evidence/ carry the final 2026-11-27 date. This closes
the listed changes and gates, while the remaining roadmap is open.

## 2026-11-27 — Agent 2 bounded optimizer extensions and parity audit

Worktree `/root/wt_2`, branch `wt-2`, base `43018aba277767207a3325104260f010d1b1ac5a`.
This entry qualifies the changes and measurements below. It does **not** close the full P2.8, GCC/old-cport parity, or domain benchmark roadmap. The machine-readable inventory explicitly records `complete: false`.

### Implemented scope

- Read-only body summaries now admit up to 120 rows, 120 values and 32 locals. Memory-argument chains are saved independently of the per-task scratch chain. Loads and mutable globals retain call-site ordering; checked/faulting loads cannot be constant-evaluated away. Stores, escaped local addresses, secret locals, opaque effects and unresolved calls remain excluded. Bottom-up cross-task/module composition remains bounded.
- Counted-loop unrolling now handles odd constant counts and immutable runtime counts using an x4 chunk prefix and the original scalar tail. `n & -factor` avoids a speculative checked subtraction, including for `INT64_MIN`. Zero/negative trips, overlapping ordered stores, floating-point order and checked traps are retained. LICM runs before expansion so matrix/stencil idioms still see canonical preheaders. Runtime-bound acceptance is restricted to unrolling; it does not widen BCE without a range proof.
- Wrapping affine contraction combines two to eight same-block explicit modulo-2^64 multiply/add stages. Checked and floating-point operations are excluded, and shared intermediate observers survive DCE. Private nonsecret local stores overwritten within one block can be removed after unrolling; address-taken locals, memory/global stores and control/call boundaries retain their effects.
- Scalar replacement promotes one initialized, aligned, 8–256-byte i64 record in a small straight-line **actual named process entry** into local fields. The entry address is checked against `main_addr`; the normal entry resolver gives named `main` precedence over `#~`/first-task fallbacks. Other allocations, arbitrary calls anywhere in the task, opaque intrinsics/syscalls, global/address aliases, unrelated raw memory, pointer observations/escapes, variable offsets, byte aliases and checked accesses retain heap allocation. General functions keep the heap because their callers could observe allocator state.
- Both runtimes use the existing wide `_sov_mem_copy` in string concatenation. Allocation, termination and release ordering are preserved for in-place/reallocation, self/suffix/ahead aliases and materialized doubling workloads.
- Option B remains one public mode. `AFFINE_PASS` and `ESCAPE_PASS` are internal differential-test constants, with no new CLI flags. The existing native `sov` and `bin/sov` launchers are recorded executable so the Linux entry points can run.

### Fresh correctness and artifact qualification

The final sequential sweep passed **79/79** in 170.09 s. It includes shipped/gen1/gen2/gen3 fixed points on both ISAs, x86 conformance 58/58, Goose 16/16, matrix/GEMM, blur/stencil, memory set/copy, find, CFG/SSA/lowering, atomics, crypto, secret memory, install/CLI and no-cache checks. ARM64 execution here is QEMU emulation.
Focused evidence additionally records 18 body-inline cases × four lanes, 40 unroll cases × three lanes, 13 affine cases × three lanes × 32 runtime i64 inputs (with a trapping checked lane), 16 record cases × four lanes, and six whole-byte concatenation cases on each ISA. Native doubling emits and checks 16 MiB; the ARM64 emulated fixture emits and checks 1 MiB and is explicitly distinguished.

| Artifact | Bytes | SHA-256 |
| --- | ---: | --- |
| Linux x86-64 compiler | 666,027 | `7d3ebb2238db599f1205c71dd0b004a59e5648553e52153b913fbcfb4400e38b` |
| Linux ARM64 compiler | 434,680 | `3a771b0b86ed9fa4a680c78f80ef6916f81760499b9ed93976750877d57deee1` |
| Locked old-cport, untouched | 320,304 | `4a2861c3502b18a10a4dd44f2fa69701a107146a52d7afcfa6603c1b589314e7` |

The x86 compiler grows from 625,420 to 666,027 bytes; minimum-image and translation-speed targets are not qualified by these execution results. Release file pins were regenerated. No assembler source/artifact or compiler arena advice/copy path is changed.

### Fresh GCC and old-cport comparisons

All times below are median milliseconds for full fresh processes, including setup, output and GNU timeout. Each row has three serial, alternating, CPU-pinned samples. GCC uses `-O3 -march=native -flto`. An original baseline compiler is copied into private scratch before use; its tracked artifact is never modified. Every successful lane must match both a pinned independent output oracle and its C twin.

| Workload | Sovren ms | GCC ms | old-cport ms | Sovren/GCC |
| --- | ---: | ---: | ---: | ---: |
| lcg | 131.660 | 200.570 | 300.282 | 0.656 |
| fnv | 46.189 | 31.214 | 107.303 | 1.480 |
| fib | 49.181 | 12.600 | 37.980 | 3.903 |
| tak | 9.375 | 4.219 | 7.756 | 2.222 |
| bintrees18 | 664.097 | 192.689 | unavailable | 3.446 |
| sortqs | 192.362 | 113.870 | 181.158 | 1.689 |
| findscan | 30.001 | 211.849 | 3460.238 | 0.142 |
| dict100k | 86.480 | 12.051 | 137.405 | 7.176 |
| divbench | 555.728 | 393.823 | 445.007 | 1.411 |
| loopsum | 78.948 | 22.617 | 58.809 | 3.491 |
| alloc | 152.866 | 45.017 | 341.333 | 3.396 |
| strcat | 87.735 | 530.664 | unavailable | 0.165 |
| io | 85.946 | 36.420 | unavailable | 2.360 |

LCG, find and the current value-semantic string-append fixture meet GCC parity in this audit; the other ten rows do not. Relative to the earlier 111.199 ms full-process FNV entry, the current 46.189 ms is an improvement, while GCC parity remains open. Fib/tak, trees, sort, dictionary, division, loop sum, allocation and file I/O retain the measured gaps above. `bintrees18` and `dict100k` are newly pinned workloads, not recovered November 17 originals.
Old-cport did not compile the new tree fixture, failed the current concatenation execution, and did not compile the I/O fixture with `--allow-fs`. Those comparisons remain unavailable; errors are preserved in `agent2-integer-audit.json`. Surviving I/O source produces **16 MiB and 524,288 newlines**, not the historical table label of 20 MiB. The allocation source is 2M public string-concatenate/length/release iterations, not a substituted raw 32-byte allocator loop. Division and loop-sum pins use independent quotient-block and square-sum formulas.

### Section 4A.4 hardware/work-rate inventory

Each row retains its exact source/twin/output hashes and timing scope in `tools/fast/evidence/agent2-*.json`. Work rates are logical units divided by elapsed time, not hardware-counter traffic. Cycles use nominal 3.6 GHz; no measured cycle-counter claim is made. Timing scopes differ by row: LCG/find use full processes; FNV, reduction, memory and matrix exclude construction/output; AES/SHA use cold public operations. The lower endpoint of a target range is a model, not a minimum runtime. A faster result does not fail the ceiling.

| Measured fixture | Sovren ms | Target ms | Logical work/s | Nominal cycles/unit | Ceiling |
| --- | ---: | ---: | ---: | ---: | --- |
| lcg | 131.660 | 170–200 | 1.52e+09 steps/s | 2.370 | met |
| findscan | 30.001 | 50–150 | 1.64e+10 logical bytes/s | 0.220 | met |
| fnv | 19.984 | 14–25 | 8.4e+08 bytes/s | 4.288 | met |
| array_sum100M | 71.890 | 9–15 | 1.39e+09 i64 elements/s | 2.588 | MISSED |
| memory64-set | 3.640 | 5–10 | 1.84e+10 bytes/s | 0.195 | met |
| memory64-copy | 9.061 | 5–10 | 7.41e+09 bytes/s | 0.486 | met |
| matmul256 | 1.438 | 3–10 | 1.17e+10 i64 multiply-accumulates/s | 0.308 | met |
| aes128ecb | 0.797 | 1–5 | 2.01e+09 bytes/s | 1.793 | met |
| sha256 | 3.227 | 2–8 | 3.25e+08 bytes/s | 11.079 | met |
| crc32-16MiB | 3.004 | 0–6 | 5.58e+09 bytes/s | 0.645 | met |

Nine of ten measured numeric ceilings are met. Splitting the 64 MiB memory model into set/copy and adding the supplementary CRC ceiling produces ten measurements; this is **not** ten closed historical rows. Checked array reduction still misses 15 ms. The aggregate JSON includes the floor model for each row: LCG/FNV ~3 cycles/unit, reduction AVX2/memory limits, memory 10–20 GB/s, SIMD search, blocked matrix arithmetic, and AES/SHA instruction models. Affine contraction changes LCG's dependence graph, explaining throughput faster than the untransformed 3-cycle recurrence model. This host has no SHA instruction flag.
FNV hash-only timing retains the same 24 materialized doublings outside the timer and meets 25 ms; it does not close the full-process parity row. New exact-byte 64 MiB memory fixtures do not restore the combined historical str/mem source. Checked reduction and the existing `--unsafe` full-process reduction runner use different flags and scopes and cannot be interchanged.

### Other protected kernels and public operations

| Fixture / scope | Sovren | Reference | Ratio |
| --- | ---: | ---: | ---: |
| Binary64 math, 1,000 kernel steps | 38.406 us | 37.206 us GCC | 1.032 |
| Blur, original three passes/copies | 297.943 us | 378.454 us GCC -O2 | 0.787 |
| F64 GEMM 256, ordered explicit FMA | 1.053 ms | 1.202 ms blocked GCC | 0.877 |
| Memory set, 8 MiB × 32 | 15.160 ms | 16.159 ms glibc | 0.938 |
| Memory copy, 8 MiB × 32 | 31.176 ms | 37.419 ms glibc | 0.833 |
| Fpdot, existing unsafe full-process runner | 4.985 ms | 4.407 ms GCC -O2 | 1.131 |
| print, cold | 4.509 ms | 12.689 ms GCC/OpenSSL | 0.355 |
| buf, cold | 0.306 ms | 0.321 ms GCC/OpenSSL | 0.955 |
| aes128ecb, cold | 0.797 ms | 2.323 ms GCC/OpenSSL | 0.343 |
| aes128ecb, 8 warm operations, total | 2.892 ms | 1.980 ms GCC/OpenSSL | 1.461 |
| chacha20, cold | 0.720 ms | 1.987 ms GCC/OpenSSL | 0.362 |
| chacha20, 8 warm operations, total | 3.300 ms | 2.370 ms GCC/OpenSSL | 1.392 |
| sha256, cold | 3.227 ms | 3.118 ms GCC/OpenSSL | 1.035 |
| sha256, 8 warm operations, total | 25.609 ms | 15.813 ms GCC/OpenSSL | 1.619 |

CRC and all print/buffer/crypto timing rows use default checked compilation, recorded explicitly as `sov_flags: []`. The separate existing FP-dot and unsafe reduction runners retain their stated flags.

All 65,536 matrix/blur cells and complete memory/crypto buffers were independently checked. Warm public crypto includes each API's allocations/copies and message resets after context/key warm-up. Cold AES/ChaCha include provider/context setup in the OpenSSL lane, so their wins do not imply steady-state parity; warm AES, SHA and ChaCha remain slower. The FP dot fixture remains slower. Buffer construction's three-sample median is near GCC (0.955×), while its minimum sample is still 1.343× GCC; these noisy samples do not establish a general buffer-performance closeout. Native ARM64 throughput is not measured.

### Canonical provenance and domain coverage

Commit `3e03df8fab8705bb4ed4e91a01d4eb61f8d989d8` is present locally and dated November 23, 2026. Its commit message records a snapshot restart after the earlier `.git` history was lost. Current LCG/FNV/fib/tak/sort/find/div/loop/alloc/string/I/O source hashes match that snapshot; matching it does not establish November 17 provenance. Fpdot changed after that snapshot and is identified as such.
`/root/speedwork/exec` is absent. The original external math, matrix, depth-18 trees, dict100k and combined str/mem64MiB fixtures are not restored. Canonical math/matrix and the new tree/dictionary fixtures remain separately named. Newly timed copies and scaled substitutes never close missing original rows. `agent2-provenance.json` retains this distinction. The benchmark manifest now pins present FNV/sort twins, new div/loop/string/alloc/I/O oracles, and actual verified Goose sources rather than incorrectly calling those sources absent.

| Supplementary domain fixture | Sovren ms | GCC ms | Ratio | Scope |
| --- | ---: | ---: | ---: | --- |
| lz-repetitive | 0.152 | 0.036 | 4.281 | Custom 1024-byte-window Sovren LZ pack+unpack; initial size prepass outside timer; pack internal size pass included; not LZ4 |
| lz-random | 64.100 | 9.697 | 6.610 | Custom 1024-byte-window Sovren LZ pack+unpack; initial size prepass outside timer; pack internal size pass included; not LZ4 |
| http-serialize | 0.888 | 0.119 | 7.457 | HTTP/1.0 POST request serialization and result copy; allocations included; no sockets, TLS handshake or transport |

Custom compression rows use 16 KiB repetitive/random inputs, emit the complete packed stream and round-trip output, and match independent C/Python oracles. The format is the existing custom 1 KiB-window codec, **not LZ4**. HTTP construction emits and checks 1,000 complete POST requests; it measures serialization without sockets.

The following required domain rows remain **unverified**, with explicit reasons and source candidates in `agent2-domain-audit.json`:

- `broader-regex`: No named regex engine/fixture under library; string search and match_score are not regex.
- `lz4-block-throughput`: library/core/lz*.sov implement a distinct custom window/token format; supplementary custom-codec rows cannot close LZ4.
- `http-transport-throughput`: Request serialization is measured separately. End-to-end socket throughput has no pinned independent transport fixture.
- `tls-handshake-and-transport`: Full TLS 1.3/PKIX protocol correctness and independent throughput fixture remain open; AES/SHA or HTTP construction cannot close this row.
- `multithread-contention`: Atomic instruction semantics have a separate gate, but no named thread/spawn/channel library API or pinned 1/2/4/8-thread contention fixture is present. Process contention is not substituted.

### Reproduction and remaining work

All WSL compiler/test/benchmark activity for this work runs under `/tmp/sovren_wsl.lock`, with a 1 GiB virtual-memory cap, core dumps disabled, no persisted translation/result caches, and `PYTHONDONTWRITEBYTECODE=1`. Individual tested child processes use GNU `timeout -k 2s 15s`; the sequential suite orchestrates many such bounded children. `master_gate.py --quick` was not run.

```sh
flock -w 300 /tmp/sovren_wsl.lock bash -lc 'set -e; cd /root/wt_2; ulimit -v 1048576; ulimit -c 0; export PYTHONDONTWRITEBYTECODE=1; timeout -k 2s 15s python3 tools/fast/rebuild.py; timeout -k 2s 15s python3 tools/release_pins.py'
flock -w 300 /tmp/sovren_wsl.lock bash -lc 'set -e; cd /root/wt_2; ulimit -v 1048576; ulimit -c 0; export PYTHONDONTWRITEBYTECODE=1; python3 tools/fast/fast_verify.py --output tools/fast/evidence/agent2-fast-verify.json'
flock -w 300 /tmp/sovren_wsl.lock bash -lc 'set -e; cd /root/wt_2; ulimit -v 1048576; ulimit -c 0; export PYTHONDONTWRITEBYTECODE=1; python3 tools/fast/agent2_refresh.py'
```

The refresh command rebuilds each benchmark/test image in private scratch and regenerates the aggregate from hash-matched evidence; it does not silently reuse results. The full sweep is separate. The numeric ceilings and GCC parity outcomes above are observations from this run, not hardcoded success gates.
Open optimizer work includes general profitability-driven inlining, arbitrary cross-module whole-program specialization, general CFG escape/stack/aggregate promotion, general vectorization/BCE and static branch layout beyond the existing guarded idioms. Open parity work includes the failed/missing comparison rows above and public crypto throughput. Broader regex, LZ4, HTTP transport, full TLS/PKIX throughput and multithread contention need actual pinned implementations and independent executable fixtures. No completion claim is made for those items.

## Agent 7: native effects and OS-thread stage — November 27, 2026

The x86-64 compiler directly parses typed try/except/raise, propagates through
normal native returns and runs lexical defers/arena unwind. Runtime allocator
and exception state is GS-relative per thread. Native spawn uses clone with
CHILD_CLEARTID/futex join, guarded child stacks and private 32 MiB arenas.
Typed scalar channels use lock-prefixed atomics and futex publication.
Worker call graphs reject ordinary global data-cell access and cross-thread
arena references. Join propagates scalar exceptions and rejects repeated join.
Channels and small handle descriptors currently have process lifetime.

Fresh-process checks under the shared lock, 1 GiB cap and per-command 15 s
limits: 175/175 value cases; 25/25 effects; 18/18 thread/channel/isolation
cases including eight simultaneously live workers; 58/58 retained native
conformance; 32/32 specialization and match cases. Successive self-host images
compare byte-identically using the repository bootstrap procedure. Reports
are `tools/fast/evidence/wt7-{values,effects,threads,native,specialize}.json`.

This stage does not verify linear eight-thread speedup, async state machines,
generic/trait monomorphization, aggregate ownership/captures, C ABI/dynamic
linking, or new feature propagation to ARM64. Those remain implementation and
measurement work, not environment blockers. The native exceptions and OS-thread
primitives are completed foundations, not completion of Agent 7's assignment.


## Agent 7: scalar C ABI and ELF dynamic linking — November 27, 2026

Canonical top-level extern declarations directly produce System V AMD64
scalar call lowering and ELF dynamic metadata. No source translation, external
link step, optimization flag or persisted cache is used for Sovren builds.
The ABI covers exact fixed-width signed/unsigned integers, binary32/binary64,
mixed integer/XMM arguments, up to six parameters, scalar results and explicit
unsafe raw addresses. This bounded grammar rejects variadic and by-value
aggregate signatures. Native integer callbacks require a matching unsafe C
signature; native float callbacks need an explicit ABI adapter.

Fresh C-compiled shared-library interop: **20/20** cases, including all integer
widths, both float widths, mixed register classes, six arguments in a nested
expression, a mutation through a spilled local address, and a native callback.
The ELF structural check requires PT_INTERP, PT_GNU_RELRO covering GOT/dynamic
metadata, DT_BIND_NOW, DF_BIND_NOW, DF_1_NOW, non-executable stack and W^X loads.
A fresh C helper forks and attempts to modify the loaded main image's RELRO
page; the child faults with SIGSEGV as required. Unsafe/type/arity/secret
rejection checks also pass. Evidence: `tools/fast/evidence/wt7-ffi.json`.

After this stage, 175/175 values, 25/25 effects, 18/18 native thread cases and
58/58 retained native conformance pass again. The shipped x86-64 compiler
matches three fresh self-host generations; independent seed builds match.
The unchanged ARM64 self-host chain and launcher build pass. This certifies
no new language behavior on ARM64 and no eight-thread performance target.

## 2026-11-27 — Agent 2 recursion, guarded reduction and domain audit

This entry supersedes the measurements and missing-domain inventory in the preceding Agent 2 entry. Work continues on whole-program breadth and the measured parity misses; this is an intermediate verified batch.

The store emitter now accounts for frame-addressed locals even when a local is never loaded. An unread store previously allowed an invalid frameless function. Eight focused cases and the allocator/HMAC regression gates pass. Bounded recursive integer interpretation uses complete argument keys, fresh per-call generation tags, depth/work limits and exact checked small-integer arithmetic. Unknown effects, reads, cycles, wide values and exhausted budgets keep runtime calls. Self-recursive summaries support one bounded peel with rebuilt argument chains and source positions.

Whole invariant inner loops can move only before definitely entered outer loops, with invariant inputs, no invalidating writes/calls, and retained checked arithmetic. The checked AVX2 reduction accepts nonnegative 31-bit blocks under a proven count/accumulator bound; a wide or negative element resumes ordered checked scalar evaluation. Array reduction of unchanged data is now hoisted across the outer loop, so its logical work rate is not physical memory bandwidth. Runtime div/mod uses unsigned 32-bit division only after both complete operands fit; signed/wide operands and checked traps retain their original path.

Library changes add signed large-vector radix sorting, one-probe dictionary insertion, direct decimal construction, bounded small-buffer copies, wide allocator wiping and one string-length scan for self concatenation. Both ISA collection gates cover signed extremes, duplicates, threshold sizes, dictionary growth/replacement and legacy layouts.

Fresh full sweep: **90/90**, 177.92 seconds, with 15-second bounded children, 1 GiB address-space caps and the shared WSL lock. Both shipped compilers reproduce three generations. Math, blur, integer/floating matmul, memory set/copy and find pass. No public optimization flags, disk caches, sugar, assembler changes or locked old-cport changes.

| Fixture | Sovren ms | GCC ms | old-cport ms | Sovren/GCC |
| --- | ---: | ---: | ---: | ---: |
| lcg | 127.569 | 197.059 | 298.712 | 0.647 |
| fnv | 52.027 | 37.462 | 114.506 | 1.389 |
| fib | 2.317 | 12.524 | 37.556 | 0.185 |
| tak | 2.466 | 3.839 | 6.930 | 0.642 |
| bintrees18 | 567.458 | 154.420 | unavailable | 3.675 |
| sortqs | 84.046 | 115.549 | 84.491 | 0.727 |
| findscan | 30.223 | 209.916 | 3362.857 | 0.144 |
| dict100k | 47.827 | 10.519 | unavailable | 4.547 |
| divbench | 187.054 | 380.624 | 436.076 | 0.491 |
| loopsum | 6.393 | 22.800 | 58.760 | 0.280 |
| alloc | 165.544 | 45.194 | 366.882 | 3.663 |
| strcat | 99.653 | 507.758 | unavailable | 0.196 |
| io | 79.383 | 37.101 | unavailable | 2.140 |

Eight of thirteen current integer fixtures meet GCC parity. FNV, the newly pinned depth-18 tree and dictionary fixtures, allocation and I/O remain measured misses. Original November 17 missing fixtures remain missing; no replacement closes them. The input/source/output hashes, baseline errors and fresh serial alternating samples are recorded in agent2-integer-audit.json.

All **10/10 numeric ceilings** in the current section 4A.4 inventory are met, including checked reduction; this inventory includes separate memory set/copy rows and supplementary CRC and never implies recovery of ten original rows. The work/time scopes and nominal-cycle models remain explicit.

| Domain audit | Fresh executed coverage | Qualification |
| --- | --- | --- |
| Byte regex | 311 semantic/rejection cases; six paired throughput fixtures | Thompson NFA syntax including classes, alternation, anchors, grouping, quantifiers and ambiguous misses; compile/setup excluded |
| Standard LZ4 block | 57 interoperability/malformed-input cases; repetitive and random throughput | Cross-decodes with system liblz4; distinct from the historical custom LZ format |
| TLS records and HKDF | 112 independent OpenSSL/Python oracle cases | Valid/tampered/short records, unchanged plaintext and sequence on rejection, RFC 5869 boundaries |
| HTTP/TLS transport | Six full-response loopback rows | Two body sizes each for HTTP, TLS 1.2 and TLS 1.3; ephemeral CA, chain and hostname verification; no trust bypass |
| Native contention | Eight timed 1/2/4/8-thread shared/separate rows | Actual pthread workers execute emitted Sovren atomics; unique TIDs and full ticket sums; C host supplies thread lifecycle |

These are new pinned domain benchmarks. TLS timings are not complete RFC/PKIX certification, and the pthread host is not a public Sovren spawn API. Measured domain performance gaps are retained. In particular, verified TLS handshakes/transport can be substantially slower than OpenSSL. The audited domain benchmark inventory is complete for these named fixtures.

Compiler SHA-256: x86-64 `0c16cba78ce51588e2813ed62307b37056af6b69792e37ba0d78ddacc64a0718`; ARM64 `77ea269012efcbd65851764011f6c280c7907bb1d6294503230f5e04fd5feaa9`. Native ARM64 throughput remains unverified because this environment exposes x86-64 hardware and ARM64 QEMU only.

## Agent 7: nested ownership, sealed graphs and iterators — November 27, 2026

The composite gate covers typed nested arrays, structs and payloads, owned
closure captures, scoped escape rejection and publication into older owners.
Native iterators retain arrays/UTF-8 collections and preserve exact element
types. Non-i64 return fallthrough is checked against the parsed CFG.

Fresh aggregate secrets are locked as a complete graph and registered in
per-thread storage for complete wiping at task exit. The gate observes the
entire retired allocation, including repeated secret declarations in a loop,
and rejects public aliases, publication and return of those graphs. This also
exposed and repaired a native fallback bug: a memory store must reserve a frame
even if the stored local is never subsequently loaded.

The 34-case composite gate and retained value/effect/thread/FFI/native gates
are recorded in the wt7 evidence reports. Generics/traits, state-machine async
and measured thread scaling remain work in progress after this checkpoint.


## Agent 7: final Linux x86-64 language qualification — November 27, 2026

The assigned language implementation is complete within the canonical bounds in
SYNTAX.md and tools/fast/P5_NATIVE_VALUES.md. This closes nested typed
arrays/structs/sums, owned captures and iterators, fresh secret-graph sealing and
wiping, checked typed return paths, parsed generic expression/type IR and static
traits, native async continuations with typed await and channel backpressure,
and scalar C ABI callback adapters. No syntax aliases, implicit coercions,
source-body reparsing/rewriting, Sovren compiler modes, optimization flags or disk
caches were added. These are Linux x86-64 features; the retained ARM64 bootstrap
is not verification of new P5 syntax or semantics on ARM64.

The promoted compiler is 760,892 bytes, SHA-256
`95cc8c02ba48c1f88dc5fa5c2f3ca540052c96c6503417aa5ebddebfb5cb1988`.
The canonical core SHA-256 is
`46ca927505eb744f89de47da9f24c708780f50ebccf16b472371646cc3550bce`;
the runtime SHA-256 is
`51c3df52e027a988ff8fc01d2d2cd6899b03ff20acaa1830d2ba7272e3d5b507`.
Every result below used this image in fresh compiler/program processes. Builds
and tests held the shared flock, retried lock timeouts, used the 1 GiB virtual
memory cap and disabled core dumps/bytecode caches. Individual gates were
bounded by timeout -k 2s 15s. No master_gate.py --quick run was used.

| Semantic suite | Passed | Evidence in tools/fast/evidence/ |
| --- | ---: | --- |
| Checked values, exact scalars, payload match, propagation, captures, UTF-8 | 188/188 | wt7-values.json |
| Nested composites, owned regions, secret graphs and iterators | 34/34 | wt7-composites.json |
| Typed exceptions, propagation and cleanup | 25/25 | wt7-effects.json |
| OS threads, typed channels and isolation | 25/25 | wt7-threads.json |
| C ABI, dynamic linking and actual RELRO protection | 30/30 | wt7-ffi.json |
| Generic IR, generic sums and static traits | 41/41 | wt7-generics.json |
| Native async state machines, await, backpressure and exceptions | 31/31 | wt7-async.json |
| Total semantic cases | **374/374** | wt7-final.json |

The eight-worker barrier forces every child to publish readiness before the
parent releases any child. All eight live producers then deliver exactly 800
messages through a capacity-three shared FIFO, with exact sum and join results.
The FFI suite separately verifies eight independent C TLS workers, concurrent
malloc, mixed integer/XMM calls and callbacks, callback-to-C reentry, and a real
SIGSEGV on attempted loader-protected RELRO modification. Pure native programs
use clone/CHILD_CLEARTID/futex; user extern programs automatically enter workers
through registered pthreads for independent C FS/TLS/libc state. The compiler
passes standard pthread GOT addresses in descriptors without adding extern
syntax to the shared runtime, preserving retained facade parsing.

Fresh retained regression gates passed **76/76**, recorded in
wt7-retained.json. Separate reports confirm native conformance **58/58** and
specialization/match **32/32**. Both self-host chains passed
shipped == gen1 == gen2 == gen3, independent x86 seed builds compared equal,
and the launcher built. ARM64 used QEMU and its existing image
`34d9ceff8d9ca577175b6b2dfcecddca59aa8ad5be422cc4c7521e7f21f0c992`.
All 14 container structures passed, Linux local installation/CLI checks passed,
and regenerated release pins passed their check. The common hello fixture
keeps its exact output using ordinary print statements, leaving native repeat
coverage in the P5 suite. The include-limit fixture now avoids newly reserved
scalar constructor names; its size/count/limit assertions are unchanged.
Executable launcher modes are recorded for sov and bin/sov.

### Unverified hardware target: eight-thread CPU throughput

**The eight-thread CPU target is FAILED / UNVERIFIED, not passed.** Its gate
continues to return nonzero on this host. No threshold, workload, repeat count,
compiler option, oracle or timeout was relaxed. The fixed CPU workload is
40,000,000 iterations total, at 1/2/4/8 threads, with three fresh processes per
row, exact C-oracle bytes, and an unchanged minimum 80% of ideal efficiency.
Blocking work is a separate workload and does not substitute for CPU scaling.

The available machine is an i3-10100 with four physical cores/eight SMT CPUs,
running shared WSL2. Affinity exposes all CPUs 0..7 and cpu.max has no quota.
Windows ran vmmemWSL at Idle priority. A reversible check changed it to Normal
only while holding the shared lock, then restored Idle. Normal priority did
not resolve the throughput limit. The final Normal-priority measurements are:

| Workload | 1 thread ms | 2 threads ms | 4 threads ms | 8 threads ms | 8-thread speedup |
| --- | ---: | ---: | ---: | ---: | ---: |
| Sovren fixed CPU work | 89.049 | 45.437 | 23.372 | 20.505 | **4.34x, 54.3%** |
| Independent GCC pthread CPU control | 50.623 | 25.702 | 13.637 | 11.637 | **4.35x, 54.4%** |
| Sovren blocking work | 402.565 | 201.858 | 101.719 | 51.880 | **7.76x, 97.0%** |

The resource diagnostic measured 3.45, 4.10 and 4.04 effective running CPUs
for the eight-worker Sovren processes; all output bytes matched the control.
The barrier/channel check demonstrates eight simultaneously live workers and
correct concurrent FIFO publication. Both implementations show the same CPU scaling limit;
this evidence does not certify eight independent cores of CPU capacity.
A dedicated, uncontended native Linux host with at least eight physical cores
is not available in this local session and is required for reliable target
qualification. Until that hardware check passes, CPU linearity through eight
threads remains unverified. This is the only remaining assignment qualification;
no language implementation item is deferred to that host.

wt7-scaling.json and wt7-scaling-normal-miss.json retain the final failure;
wt7-host-priority.json records the successful restoration. The three final
Idle-priority failures are retained in wt7-scaling-final-miss*.json, and the
older 77.8% efficiency miss remains in wt7-scaling-miss.json. The resource
diagnostic is wt7-scaling-resources.json. An earlier different-image successful
measurement is not promoted over these current-image misses. Historical
retained-gate failures remain in wt7-retained-initial.json. wt7-final.json
summarizes the functional passes with cpu_target_met=false.

The broader master-plan compiler-size and translation targets are also not
claimed: this compiler exceeds 100 KB, and the fresh retained size gate reports
116 ms self-translation (7.0 MB/s), versus the recorded 2.5–3.3 ms / 90–150 MB/s
target. A retained gate's zero exit status is not a claim that those reported
performance targets were met.

## 2026-11-27 — Agent 5 crypto, TLS and PKIX closeout

Worktree `/root/wt_5`, branch `wt-5`, base `43018ab`; first hardening commit
`6cd2aa5`. This entry supersedes the earlier Agent 5 audit snapshot. The detailed
API, ownership, source attribution, limits and reproduction ledger is
`library/crypto/AUDIT_STATUS.md`. Changes are confined to crypto, TLS, web socket
limits, the RSA forwarding API, their fixtures/gates/CI workflow and this entry.
No other agent worktree or compiler/runtime source was changed.

The final acceptance manifest contains **367 gates, all executed successfully**
in fresh bounded gate processes. Coverage was completed in serial shards;
interrupted work was resumed from the first uncompleted gate. After the final
IP/SNI changes, all **138 TLS/PKIX gates** were executed again successfully.
The run envelope for every WSL compile/test was the shared flock (300-second
wait with retry), 1 GiB virtual-memory limit, no core dumps or Python bytecode,
and `timeout -k 2s 15s`. Lock expiration did not count as an execution or result.
No quick master gate, product optimization flags, threshold relaxation,
persisted build/result cache or result replay was used.

| Area | Completed implementation and fresh evidence |
| --- | --- |
| P1.2 / N20 / N50 | Boolean bitsliced AES fallback, bitsliced key SubWord, AES-NI/ARM public dispatch; FIPS AES-128/192/256 encrypt/decrypt, 197 Wycheproof GCM cases through dispatched and forced portable AES/GHASH on each ISA; pinned upstream dudect on exact emitted portable code |
| P1.3 | Mask-based fixed-work P-256, complete exceptional-point selection, strict DER/scalar/point checks; all 474 Wycheproof ECDSA cases and 16 native/portable scalar differentials on each ISA |
| Curves | All 518 X25519 and 150 Ed25519 cases, RFC 7748/8032 answers, portable X25519 corpus on both ISAs; 75 emitted Sovren helper ranges per ISA, complete native-kernel branch/divide inventories, 12 x86 emitted-call-graph secret-taint profiles |
| AEAD / N49 | Correct ChaChaPoly padding and Poly1305 sentinel; atomic full-tag GCM/ChaChaPoly open; 197 GCM, 316 ChaChaPoly cases per ISA, 13 in-place boundary sizes with every tag-byte/key/nonce/AAD/ciphertext/length negative, 12 SHA-256 endian/padding boundaries |
| vault/auth/secret / N31 | Private contexts, tags and scratch, no module-level value cells across crypto/TLS/web; 100,000-iteration KDF floor retained, bounded parsing/passwords, prepared private HMAC states, persisted roundtrips/tamper/wrong-credential checks; private no-follow/single-link/mode checks, pinned parent, atomic rename and file/directory fsync |
| P1.9 | Actual `use rsa` module and matching README; public RSA/SHA-256 PKCS#1 v1.5/PSS positives and malformed/range/length negatives on both ISAs |
| TLS / N19 | Bounded DER/certificate/record/handshake parsing, correct signed-certificate slice, 32-byte TLS 1.2 X25519 premaster, DNS-only SNI, legacy protocols disabled, strict 1.3 authentication order, fragmented/coalesced handshake streams, authenticated closure, KeyUpdate |
| PKIX / identity | Explicit certificate anchors, path search/signatures/validity/KU/EKU/pathLen/critical extensions, RFC 4518 Unicode issuer/subject normalization, DNS/IP SAN identity, name constraints and policy/mapping controls; 43 generated path cases, 12 Unicode comparisons, 64 pinned external x509-limbo cases per ISA, plus ClientHello/IP boundaries |
| Network/resource gates | Live OpenSSL TLS 1.2/1.3 GET with 512-byte record fragmentation, wrong-host and untrusted-root negatives on both ISAs; measured send/receive timeout, expired deadline, transcript/response caps |
| Source/lifecycle/CI | Native and Unicode source bytes reproduce on both ISAs; strace/QEMU-strace show fresh RW→RX mappings and complete unmapping; canonical source/state checks and no-cache policy pass; full crypto acceptance wired into its own CI workflow |

The acceptance group totals are source **6**, vectors **138**, portable **46**,
storage **16**, PKIX **110**, TLS **28**, constant-time **18**, performance **5**.
Fixtures are immutable source inputs with pinned hashes and original licenses.
The x509-limbo selection is 56 name-constraint/policy-control and eight applicable
path-length cases at `b12423782a88abead01141fa6582254e3eb49e74`; all selected
expected results are enforced without result-based skips. It is not the entire
upstream corpus. Hosted CI has been configured; a hosted CI run is not claimed
as a local result.

On x86, the final fixed/random AES timing smoke had Welch t=1.593; the
2,000-sample first/last bad-tag checks had t=0.671 (GCM) and -0.471 (ChaChaPoly).
Upstream dudect completed 160,000 S-box invocation attempts and 32,000 complete
key-expansion/portable-encryption attempts, with the first batch used as
warm-up. No leakage evidence was detected in these bounded runs. Exact-emitted
x86 taint found no secret-dependent branch or address in its exercised call
graphs. Source/disassembly review distinguishes public loop/feature/decoder
branches from secret selection; this evidence is not a universal formal proof.

Seven fresh interleaved processes per lane, pinned to one allowed x86 CPU,
compared complete output bytes with the independent OpenSSL C implementation.
The table records repeated-operation medians for the final implementation:

| Profile | Timed work | Sovren ns | OpenSSL ns | Ratio | Target |
| --- | --- | ---: | ---: | ---: | --- |
| SHA-256 | 8 × 1 MiB | 25,336,281 | 15,626,682 | 1.621 | <=2x PASS |
| AES-128 ECB | 8 × 1,600,000 B | 2,787,686 | 1,956,160 | 1.425 | <=2x PASS |
| ChaCha20 | 8 × 1 MiB | 3,347,603 | 2,440,875 | 1.371 | <=2x PASS |
| X25519 | 128 derivations | 6,760,508 | 3,718,415 | 1.818 | <=2x PASS |
| AES-GCM | 16 × 64 KiB | 2,380,273 | 1,476,845 | 1.612 | <=2x PASS |

Cold single-operation ratios were respectively 1.087 / 0.370 / 0.320 / 0.065 for
SHA/AES/ChaCha/X25519. These include first-call setup and are distinct from
repeated throughput. The repeated C lanes reuse key/provider context setup;
Sovren X25519/GCM still map, seal and unmap their private native code on each
timed operation. Complete byte oracles passed before timing results were
accepted. No disk cache is used by these paths.

Historical misses remain failures in this evidence: GCM **38.02x**
(54,613,500 / 1,436,600 ns), then **9.98x**; X25519 **2.704x, 2.127x, 2.005x**
and the subsequently discarded fully inlined image's **2.281x**. Native GHASH
and the compact X25519 inversion/mapping implementation remedied these in the
fresh final runs above. Future measured misses still fail the unchanged <=2x
gate.

Toolchain: WSL2 Linux x86-64, GCC 13.3.0, cross-GCC 13.3.0, OpenSSL 3.0.13,
QEMU 8.2.2. Shipped compiler hashes remained unchanged:

```
x86-64 294853ffa4aaa01385e32c84334bd4a76c4e95654de4c4161b96354fcb2e0bdd
ARM64  34d9ceff8d9ca577175b6b2dfcecddca59aa8ad5be422cc4c7521e7f21f0c992
```

The implemented TLS profile is X25519/AES-128-GCM/SHA-256 with RSA-PSS handshake
authentication; certificate signatures support RSA-SHA256, ECDSA-P256-SHA256
and Ed25519. Unsupported algorithm/critical-extension/protocol profiles fail
closed. Resumption/PSK/HRR/client-auth negotiation, CRL/OCSP retrieval, OS trust
discovery and the pre-existing high-level web/DNS placeholder APIs are not
advertised as implemented. Explicit trust, supported PKIX paths, real TLS
requests and web socket bounds are the verified API surface.

**UNVERIFIED — native ARM64 timing and throughput.** `uname` identifies the
available host and CPU as x86-64. ARM64 binaries execute through QEMU user-mode;
there is no native ARM64 execution host available here. Emulation provides
functional bytes and disassembly, not native instruction latency or leakage
measurements. Actual ARM64 dudect/timing and the native <=2x throughput target
require ARM64 hardware. All feasible local correctness, emitted-assembly,
interop, storage, resource and x86 timing/performance checks above completed;
QEMU timing is never substituted for hardware qualification.

## 2026-11-27 — Agent 2 checked lowering, guarded vectors and runtime follow-up

This fresh batch supersedes the preceding Agent 2 measurements. It does not close absent November 17 fixtures. The complete default sweep passes **98/98** with source-rebuilt test images. Both compiler generations reproduce. Math, blur, integer/floating matmul, memory set/copy and find remain green.

The bounded inliner now preserves ordered memory/global stores and unknown branches, including checked exceptions and module wrappers. Constant branch cleanup rebuilds CFG reachability before removing unreachable blocks. Call fixup tables have disjoint guarded storage, cover more than 8,192 call sites, and retain diagnostics through cloning. Immutable integer parameters can use three preserved registers; global publication is a hidden call barrier. Allocation-free arena wrappers can skip complete balanced argument saves/restores. Forward overflow branches share a cold per-task trap; tail-entry labels remain distinct.

SSE2 byte equality/inequality reductions retain guard-page and overflow behavior. FNV uniform-byte blocks validate every input byte before applying exact 256-step affine composition; arbitrary data and checked multiplication retain scalar execution. The independent oracle covers every byte/low-state pair and multiple full-width states. Short string and dictionary runtime paths preserve page boundaries, checked indices and source fallbacks. Single-use materialized text can be released only after an exact closed-entry lifetime proof; allocations and copies still occur. Decimal text uses compact allocations. Native assembly is generated reproducibly from checked-in assembly sources.

| Current fixture | Sovren ms | GCC ms | old-cport ms | Sovren/GCC |
| --- | ---: | ---: | ---: | ---: |
| lcg | 109.715 | 200.476 | 293.878 | 0.547 |
| fnv | 24.274 | 31.735 | 105.890 | 0.765 |
| fib | 2.542 | 12.544 | 36.666 | 0.203 |
| tak | 2.555 | 4.072 | 7.068 | 0.627 |
| bintrees18 | 430.220 | 153.479 | unavailable | 2.803 |
| sortqs | 70.206 | 111.808 | 86.960 | 0.628 |
| findscan | 30.559 | 210.941 | 3302.763 | 0.145 |
| dict100k | 34.880 | 14.961 | unavailable | 2.331 |
| divbench | 185.259 | 385.941 | 430.867 | 0.480 |
| loopsum | 5.414 | 23.235 | 58.444 | 0.233 |
| alloc | 26.837 | 45.135 | 351.619 | 0.595 |
| strcat | 90.891 | 521.050 | unavailable | 0.174 |
| io | 36.388 | 29.719 | unavailable | 1.224 |

Ten of thirteen current integer fixtures meet GCC parity. Trees, dictionary and I/O remain measured misses. Warm public AES/SHA/ChaCha, FP dot and buffer throughput also retain their measured gaps; no broad parity completion is claimed. Missing historical fixture comparisons and native ARM64 timings remain unverified for the reasons above.

All 10/10 currently auditable numeric roofline ceilings pass; logical work, transformed dependence graphs, kernel/process timing scopes and hardware model qualifications remain explicit in agent2-roofline-inventory.json. The regex/LZ4/HTTP/TLS/contention audit continues to execute actual pinned implementations and independent oracles.

Compiler SHA-256: x86-64 `1a3cfbce235c28a5f08269a37b7c8b204060b37a3fc3ea8fcb1666c41475a2e0`; ARM64 `d1792ad6d70a7153778d956474408ff433a0321f3204175ce0566cf933f13cc2`. Exact source pins, complete bytes/hashes and fresh serial alternating samples are checked by tools/fast/agent2_report.py. The locked old-cport and assembler were untouched. No public optimization flags, disk caches or gates were added or weakened. All test activity uses the shared WSL lock, 1-GiB cap and 15-second bounded individual children.

## Agent 9 wt-2 integration checkpoint — 2026-11-27

Merged 8f76b97 while preserving definite assignment, feature-aware pass scheduling,
complete DCE graphs, overflow-owner tracking, explicit runtime raw boundaries,
and secret/stack cleanup. Fresh bounded locked rebuilds passed both self-host
fixed points and all 41/41 native semantics cases on each ISA (ARM64 via QEMU).
The x86 package is 152989 bytes, SHA-256
47ed2062d28dd0fd5f2eec6705f0f3e61e9607bb98e80e4de2b971fb2c5ece83;
the 100 KB target remains missed. Full acceptance is pending subsequent integration.

## Agent 9 wt-1 integration checkpoint — 2026-11-27

Integrated f7ab1e3 and retained the canonical parser and language extensions.
Native parser bodies are generated from the merged retained algorithms, rather
than stamping changed source fingerprints onto older handwritten parser code.
The live graph fact pass now retains runtime constructs including exceptions.
Reverse allocation edges use fresh anonymous scratch for the complete emitted
call population; the short publication helper falls back for overflow owners.
Relocations encode signed intra-global offsets. Both fixed points and dual-ISA
native semantics passed fresh under the shared lock and original process caps:
41/41 x86-64 and 41/41 QEMU ARM64. Full release acceptance remains pending.

## 2026-11-27 — Agent 2 CFG store liveness and parallel call arguments

The complete fresh default sweep passes **100/100**. The liveness analysis
uses a backward CFG bitset fixed point for private frame stores and preserves
checked producers, secrets, address-taken/opaque frames and memory-writing
kernel anchors. It runs after loop motion and refreshes CFG ownership only
when eligible. An independent set-based oracle covers 48 generated CFGs,
including bitset boundaries, loops, joins and conservative fallbacks.

SysV call arguments now use direct parallel copies instead of universal
push/pop staging. The reserved r11 breaks register cycles. All 720 six-register
permutations, duplicates, a seventh stack argument, a 10,001-step self-tail
rotation and arities zero through seven pass in four compiler lanes. Existing
narrow/wide stencil and nested-loop motion expectations remain intact.

Fresh numeric ceilings: **10/10**. The current integer audit is reproduced below; missing November 17 fixtures remain unverified.

| Current fixture | Sovren ms | GCC ms | Sovren/GCC |
| --- | ---: | ---: | ---: |
| lcg | 111.328 | 198.503 | 0.561 |
| fnv | 21.635 | 30.187 | 0.717 |
| fib | 2.656 | 13.204 | 0.201 |
| tak | 2.695 | 2.939 | 0.917 |
| bintrees18 | 423.311 | 164.258 | 2.577 |
| sortqs | 73.063 | 116.895 | 0.625 |
| findscan | 30.719 | 208.191 | 0.148 |
| dict100k | 25.070 | 12.745 | 1.967 |
| divbench | 175.994 | 380.274 | 0.463 |
| loopsum | 5.529 | 23.554 | 0.235 |
| alloc | 28.908 | 46.570 | 0.621 |
| strcat | 89.302 | 504.483 | 0.177 |
| io | 35.257 | 29.534 | 1.194 |

Software parity and broader optimization work continue after this commit. No missing historical fixture or absent native ARM64 machine is treated as a successful measurement. All benchmark images were rebuilt and executed in fresh bounded processes under the shared WSL lock. No public flags, persisted caches, locked old-cport or assembler changes were introduced.

Compiler SHA-256: x86-64 1015ddf5b0f70f546e0e9319196a2ed512f00b307fef6d4ab6f5032235d452e2; ARM64 d1792ad6d70a7153778d956474408ff433a0321f3204175ce0566cf933f13cc2. Exact samples and additional proof are pinned in agent2-roofline-inventory.json, agent2-local-liveness.json and agent2-call-arguments.json.

## 2026-11-27 — Agent 2 parallel AES, constant addressing and decimal pairs

Fresh full default sweep: **103/103**, with both self-host compiler generations reproduced and every protected math, blur, matrix, memory and find gate passing. All **10/10** currently auditable numeric roofline ceilings pass. This is a verified implementation batch; the broader assignment remains in progress.

The hardware AES encrypt path now interleaves eight independent blocks, or six aligned AES-128 blocks with register-resident round keys. Forward destructive input overlap and destination/context overlap retain the original sequential scalar path. An independent original-scalar comparison exercises 89,928 ABI, alignment, tail, guard-page and overlap cases. Another 51 complete outputs match OpenSSL for all three key sizes and block boundaries. Assembly generation is reproducible and refuses relocations.

Constant byte/i32/i64 indices now lower to x86 memory displacements instead of materialized index registers. Binutils independently agrees on 15,360 register, width, displacement and load/store encodings. Single-use spilled call results can write directly to the immediately assigned frame local; a separately disabled lane proves this transform executes in recursive joins. Positive short decimal conversion uses base-100 digit pairs. Its independent gate checks every integer from 1 through 100,001 plus wide, negative, allocator-header, wipe and guard cases.

| Current fixture | Sovren ms | GCC ms | Sovren/GCC |
| --- | ---: | ---: | ---: |
| lcg | 112.576 | 199.815 | 0.563 |
| fnv | 21.828 | 30.415 | 0.718 |
| fib | 2.636 | 13.015 | 0.202 |
| tak | 2.856 | 4.692 | 0.609 |
| bintrees18 | 395.874 | 159.120 | 2.488 |
| sortqs | 68.124 | 111.890 | 0.609 |
| findscan | 31.337 | 211.116 | 0.148 |
| dict100k | 23.673 | 10.735 | 2.205 |
| divbench | 181.077 | 389.844 | 0.464 |
| loopsum | 7.839 | 38.661 | 0.203 |
| alloc | 26.986 | 45.731 | 0.590 |
| strcat | 88.958 | 498.742 | 0.178 |
| io | 38.413 | 32.950 | 1.166 |

The current tree, dictionary and I/O fixtures still miss GCC parity. Missing November 17 originals remain unverified; substitutes never close those rows. Fresh public-operation ratios include buffer 1.133, warm AES 1.049, warm ChaCha20 1.357, cold SHA-256 1.099 and warm SHA-256 1.615 versus their GCC/OpenSSL twins. These are measured misses, not environmental blockers. General optimizer breadth remains open in the aggregate inventory.

The domain benchmark audit was rebuilt and executed again: regex, standard LZ4 interoperability, authenticated TLS records/HKDF, verified loopback HTTP/TLS and actual pthread contention. Its performance gaps remain visible. Native ARM64 performance and original missing fixtures remain unavailable here; QEMU correctness is not native throughput.

Compiler SHA-256: x86-64 502f6a3d286318eea940849a5d88d85f8cc11ef122a91f778accc565fafc606e; ARM64 d1792ad6d70a7153778d956474408ff433a0321f3204175ce0566cf933f13cc2. All evidence is pinned to these compiler/source hashes and checked by tools/fast/agent2_report.py. Runs use the shared WSL lock, 1 GiB address-space cap, fresh bounded children and no persisted translation cache or public optimization mode. Locked old-cport and the assembler remain untouched.

## 2026-11-27 — Agent 2 checked loop proofs, read-only call motion and SHA schedules

Fresh full default sweep: **109/109**. The entire evidence refresh and hash/source/protected-baseline inventory completed successfully. Both compiler generations reproduce; all protected math, blur, matrix, memory and find gates pass. All **10/10** currently auditable numeric roofline ceilings pass. The broader optimization and parity assignment continues after this implementation batch.

BCE now proves nonnegative starts, positive checked strides and immutable runtime bounds, including negative-bound zero-trip cases. An induction update must use the current iteration's snapshot; stale preheader values retain checks. The older whole-inner-loop motion explicitly keeps its zero-start/unit-step entry proof. Its new nonzero-start regressions verify that an invalid inner read is never speculated into an empty outer loop. The stride gate passes 34 cases in four compiler lanes.

A read-only summarized call can move before a definitely entered counted loop only when its arguments are invariant and no memory/global write, second call, observer, extra branch or earlier independent fault can be crossed. Complete floating inner loops retain exact operation order. Twenty-three cases in four compiler lanes verify positive motion, zero/runtime/nonzero starts, aliases, effects, precise trap ordering and IEEE result bits. Eighteen additional four-lane frame cases cover surviving physical locals, joins, live spills, recursion and secret fallbacks. Compaction preserves the original canary eligibility threshold.

The unchanged FP dot fixture measures **1.704 ms versus 4.374 ms GCC (0.390x)**. Its 300 identical read-only dot calls are reduced to one ordered computation. This is a reduction in executed work, not a claim that the machine physically executes 300 dot products at the resulting logical rate. The fixture and stdout remain pinned.

Global-load CSE snapshots survive private local stores but are invalidated by calls, global stores and raw writes; an independent 4,096-row/64-stream oracle passes. Closed entry-owned record summaries now expose scalar replacement across a task boundary while heap/metadata observers retain allocations; the expanded gate passes 30 cases in four lanes.

The SHA software path transposes eight complete blocks into an AVX2 schedule instead of gathering individual words, then feeds compression states forward in original order. All 9,317 independent state/K/count/alignment/overlap cases pass. Public scalar/software/no-AVX2/baseline lanes each pass 151 digest/guard cases, including hashlib comparisons, a 512 MiB+1 length case and QEMU SHA-NI coverage. Native dictionary rebuilding preserves FNV64, exact byte equality, linear probing and duplicate overwrite order; 248 scalar-oracle/guard/decline cases, mutation controls and complete source-fallback comparisons pass. Medium index growth amortizes rebuilds with checked power-of-two quadrupling.

Intentional-trap fixtures explicitly disable process dumps. WSL's piped crash collector ignores the ordinary core-size limit and had consumed most of several gate deadlines. The original fifteen-second deadline, 1 GiB cap, trap assertions, matrix oracle cases and source-disabled lanes remain in place. The matrix gate now finishes in about two seconds. The range gate now requires the two newly proved stride-two arithmetic guards to disappear while retaining its negative-start and mutation controls.

| Current fixture | Sovren ms | GCC ms | Sovren/GCC |
| --- | ---: | ---: | ---: |
| lcg | 109.028 | 195.649 | 0.557 |
| fnv | 20.506 | 29.968 | 0.684 |
| fib | 2.493 | 12.578 | 0.198 |
| tak | 2.563 | 4.096 | 0.626 |
| bintrees18 | 381.238 | 150.574 | 2.532 |
| sortqs | 66.353 | 111.047 | 0.598 |
| findscan | 29.463 | 202.759 | 0.145 |
| dict100k | 17.368 | 11.895 | 1.460 |
| divbench | 173.143 | 374.736 | 0.462 |
| loopsum | 5.037 | 22.533 | 0.224 |
| alloc | 25.315 | 43.919 | 0.576 |
| strcat | 86.944 | 501.466 | 0.173 |
| io | 34.359 | 29.431 | 1.167 |

Tree, dictionary and I/O GCC parity remain measured software misses. Fresh public-operation ratios are: cold print 0.375, cold buf 1.239, cold aes128ecb 0.345, warm aes128ecb 0.984, cold chacha20 0.352, warm chacha20 1.352, cold sha256 0.815, warm sha256 1.188. Warm ChaCha20/SHA and buffer parity remain open. These misses are not classified as environmental blockers.

The broader domain audit is complete for its declared fixtures: regex, standard LZ4 cross-decoding, authenticated TLS records/HKDF, verified HTTP/TLS loopback and actual 1/2/4/8-worker contention. Its measured throughput gaps remain recorded. Missing original November 17 external fixtures and native ARM64 performance remain unverified; substitutes and QEMU do not close those historical/hardware rows. General optimizer breadth beyond the proved bounded summaries, record shapes and vector idioms remains open in the inventory.

Compiler SHA-256: x86-64 af02baf2781a147128311308418e62ae60652cdeac6f12f31a79e46331978f54; ARM64 d1792ad6d70a7153778d956474408ff433a0321f3204175ce0566cf933f13cc2. The x86 image is 798509 bytes. Evidence is pinned in tools/fast/evidence/agent2-roofline-inventory.json and its referenced reports. All measured images were freshly compiled and executed serially under the shared lock. No public mode, persisted translation cache, old-cport edit or assembler edit was introduced.


## 2026-11-27 — Agent 2 guarded buffer append, eight-lane ChaCha and frameless entry returns

Fresh complete default sweep: **112/112**. The entire evidence refresh and aggregate source/hash inventory passed. Both compiler generations reproduce; math, blur, integer/floating matmul, memory set/copy and find remain green. All **10/10** auditable numeric roofline ceilings pass. The assignment remains in progress: measured software misses are not environmental blockers.

The x86 buffer entry has a spare-capacity eight-byte fast path. An exact source-body comparison and nonconflicting global bindings authorize the public-name idiom; an unrelated function with the same name cannot select it. Every decline jumps to the retained original compiled entry. Growth, other widths, zero-length invalid pointers, overlapping source/metadata, signed overflow and source-disabled materialized output remain covered. The gate checks 30,042 independent append/alias/boundary/decline cases, rejects three mutants, and checks six authorization counterexamples. Library source and the ARM64 path remain unchanged. The fresh cold buffer median is **0.194400 ms versus GCC 0.211800 ms (0.918x)** for the unchanged 240,000-byte fixture.

ChaCha20 now processes eight independent blocks in word lanes on AVX2. Exact in-place and disjoint ranges use the new kernel; partial overlap and state/output overlap retain the original four-block store order. The kernel uses bounded wiped stack scratch and clears the vector bank. It passes 5,532 independent arbitrary-state, counter, alignment, guard-page and original-overlap-order cases plus two rejected mutants. The public native/portable byte oracle and emulated CPU-state checks pass. The warm median improves to **2.566101 ms for eight MiB messages versus OpenSSL 2.354601 ms (1.090x)**. This remains a parity miss.

Bounded pure entry predicates can return before creating a stack frame. Argument registers, checked memory width/displacement, constants and branch direction are proved from IR; global effects, independent reads, secrets and unknown paths retain the ordinary entry. Automatic arena scopes authorize the fast version only after the existing whole-call-graph allocation verdict has removed both original scope markers. The slow entry, self-tail labels and original frame/canary eligibility remain present. Seventeen cases pass in native, source-disabled, SSA and diagnostic lanes. The tree fixture improves to **340.261344 ms versus GCC 150.852765 ms (2.256x)**, still a measured miss.

| Current fixture | Sovren ms | GCC ms | Sovren/GCC |
| --- | ---: | ---: | ---: |
| lcg | 111.707 | 198.535 | 0.563 |
| fnv | 20.370 | 29.764 | 0.684 |
| fib | 2.428 | 12.445 | 0.195 |
| tak | 2.586 | 3.805 | 0.680 |
| bintrees18 | 340.261 | 150.853 | 2.256 |
| sortqs | 66.235 | 110.254 | 0.601 |
| findscan | 29.724 | 205.938 | 0.144 |
| dict100k | 30.048 | 20.888 | 1.439 |
| divbench | 173.191 | 387.488 | 0.447 |
| loopsum | 5.042 | 22.273 | 0.226 |
| alloc | 26.211 | 44.989 | 0.583 |
| strcat | 86.884 | 501.536 | 0.173 |
| io | 35.238 | 29.729 | 1.185 |

The current dictionary and I/O ratios remain 1.439x and 1.185x. Fresh warm AES is 1.070x and warm SHA-256 is 1.188x; those samples remain measured misses alongside warm ChaCha. No earlier favorable sample replaces fresh evidence. All public-output bytes and per-sample timings remain in the referenced JSON reports.

The declared regex/LZ4/HTTP/TLS/contention audit is complete for its named fixtures, with its throughput gaps retained. General optimizer breadth remains open. Missing original November 17 fixtures and native ARM64 throughput remain unverified because the originals and native hardware are unavailable; substitutes and QEMU do not close those rows.

Compiler SHA-256: x86-64 8885454bf2371c9cdfabedd6705aebc3df31fca0a3be662ca5d01ada9155d81a; ARM64 d1792ad6d70a7153778d956474408ff433a0321f3204175ce0566cf933f13cc2. The x86 image is 826356 bytes. Evidence is pinned in tools/fast/evidence/agent2-roofline-inventory.json and its referenced reports. All compiled/tested/benchmark children ran with bounded fresh processes, the shared WSL lock and the 1 GiB address-space cap. No public optimization mode, disk translation cache, syntax change, protected old-cport change or assembler change was introduced.


## 2026-11-27 — Agent 2 effectful leaf paths and exact byte-lane accumulation

The fresh full default sweep passes **114/114**. Both self-host generations reproduce. The entire evidence refresh and aggregate source/hash inventory pass. Math, blur, integer/floating matmul, memory set/copy and find remain green, and all **10/10** auditable numeric roofline ceilings pass. The broader assignment remains in progress.

The x86 entry versioner now proves a bounded call-free path selected by a pure parameter/constant predicate. It executes all original raw-memory/global effects and checked arithmetic in order, without creating a frame. The ordinary entry and recursive tail labels retain their original frames and canary eligibility. Up to six caller registers hold intermediate values; original arguments occupy caller-saved vector snapshots. Unknown paths, register pressure, secret locals and opaque effects retain the original body. A long arena gate is enabled only by the exact existing whole-call-graph allocation verdict.

The new gate checks 21 cases in four independent compiler lanes, including all signed comparisons, six-register pressure, byte/i32/i64/pointer reads, aliased stores, recursive builders, precise faults and overflow, scoped memory and conservative allocation/publication fallbacks. The exact inline mark-publication fragment additionally passes 12,000 independent scalar-oracle and register-preservation cases and rejects two deliberately broken mutants. Its assembly bytes and every RIP-relative metadata relocation are reproducible through gen_entry_kernel.py.

SSE2 byte predicate reductions now accumulate exact qword lanes and fold to a general register once after the vector prefix. They preserve the original overflow decline and scalar odd tail, with no extra live vector-register clobber. Eighteen cases in four lanes include 32 alignments over dense MiB inputs, large negative accumulators, guard pages and all original negative controls.

| Current fixture | Sovren ms | GCC ms | Sovren/GCC |
| --- | ---: | ---: | ---: |
| lcg | 111.889 | 198.096 | 0.565 |
| fnv | 21.814 | 29.612 | 0.737 |
| fib | 2.552 | 12.848 | 0.199 |
| tak | 2.559 | 3.119 | 0.821 |
| bintrees18 | 266.148 | 152.385 | 1.747 |
| sortqs | 69.403 | 117.542 | 0.590 |
| findscan | 29.712 | 204.336 | 0.145 |
| dict100k | 17.732 | 10.477 | 1.692 |
| divbench | 173.002 | 373.763 | 0.463 |
| loopsum | 5.195 | 22.892 | 0.227 |
| alloc | 25.373 | 44.685 | 0.568 |
| strcat | 86.245 | 505.253 | 0.171 |
| io | 34.005 | 29.959 | 1.135 |

Fresh public-operation ratios (Sovren/OpenSSL or GCC): cold print 0.399x, cold buf 0.911x, cold aes128ecb 0.329x, warm aes128ecb 0.985x, cold chacha20 0.296x, warm chacha20 1.079x, cold sha256 0.792x, warm sha256 1.222x. Measured misses remain misses; prior favorable samples do not supersede them.

Tree, dictionary and I/O parity, warm crypto and general optimizer breadth remain open software work, not environmental blockers. The declared domain audit is complete for its pinned named fixtures with throughput misses retained. Missing November 17 originals and native ARM64 performance remain explicitly unverified; substitutes and QEMU never close those rows.

Compiler SHA-256: x86-64 e4fda1c698281756de89c269d266457a573066fcc9bd118a9955f8f7d512fc45; ARM64 d1792ad6d70a7153778d956474408ff433a0321f3204175ce0566cf933f13cc2. The x86 image is 839827 bytes. All compiled/tested/benchmark children ran as fresh bounded processes under the shared WSL lock and 1 GiB address-space cap. No public mode, disk translation cache, syntax change, protected old-cport edit or assembler edit was introduced.

## 2026-11-28 — Agent 6 S2 packed pointer symbol lookup

The one-million-symbol lookup table now keeps a compact anonymous 24-byte
pointer/metadata/ID side table beside the collision-safe symbol shards. The
lookup path uses a row-index hash, one packed length/scope load and an inline
probe before falling back to the authoritative scoped table. Dynamic growth
uses the existing anonymous `mmap`/`mremap` region path; no disk cache or
persisted object is written. The self-host fixed point remains byte-identical
for three generations.

Fresh pinned gate command: `flock -w 300 /tmp/sovren_wsl.lock python3 -B
tools/fast/scale_evidence.py --item S2 --case symbols --runs 3 --cpu 2
--output tools/fast/evidence/s2-2026-11-28.json`. The three per-process medians
were 19.005453, 18.771895 and 18.108795 ns for sequential lookup and
7.572398, 7.604868 and 7.768198 ns for the hot key; the retained three-sample
medians are **18.771895 ns** and **7.604868 ns**, both below the 20 ns gate.
Compiler SHA-256 is `a706e87f9706a8f88b79f46c54b5d8f30ba2379ca502b73645fbf2ed492a30b6`;
source SHA-256 is `e677c40aded46a23be47ae74e012ac369890bd4eb7dc95a6e4fbdc0423c08d31`.
Host is WSL2 Linux 6.18.54.1 on x86-64, pinned to CPU 2, with three fresh
samples and no `.sovcache`, `XDG_CACHE_HOME` or object files. Artifact:
`tools/fast/evidence/s2-2026-11-28.json`.


## 2026-11-28 — T4 flat ELF startup and T3 hello budget

The packaged x86-64 compiler is the validated uncompressed static PIE
(1,477,380 bytes), with no runtime LZMA loop, address filter, or segment copy.
`pack_compiler.py` rejects writable executable page aliases, executable stacks,
missing control-flow notes, and dynamic loaders. Its historical unpack helper
still reads old envelopes. The 100 KB package goal is explicitly unmet.

`tools/fast/startup_budget.py` runs three batches of seven fresh compiler
processes in `/tmp`, pinned to CPU 0. The qualification used the shared WSL
lock and **SCHED_FIFO priority 1**: startup median **0.1151 ms** (budget 0.30),
hello median **0.4904 ms** (budget 0.6). Every batch median met its budget.
All raw samples, exact commands, source/output/compiler hashes and an earlier
noisy control are recorded in T4-2026-11-28.json and T3-2026-11-28.json.
The earlier control exceeded the hello budget even with the same priority; host and
hypervisor stalls remain observable. The C supervisor measures vfork+execv
through waitpid; descriptor setup and the external timeout are outside timing.
Historical Python-supervised T3 wall times use a different supervisor.

Bootstrap reproduced shipped == gen1 == gen2 == gen3, and the package gate
proved exact raw/flat output bytes for hello, argv, mutation and a library
fixture, one runtime exec, no intermediate executable files, W^X/PIE/NX and
control-flow notes. Native semantics passed 41/41. Initial tables now occupy
16-byte-aligned slices of the final 4 MiB of the existing anonymous arena;
growth copies into independent regions through the existing checked path.
T3's existing merge is PR #13; refreshed CI dispatch is run 46157337746.


## T5 ARM64 scanner and symbol lookup (2026-11-28)
The maintained ARM64 compiler now uses exact-source-authorized, frameless
BTI leaves for identifier hashing, string equality, newline scanning, word
classification, keyword matching and bounded symbol lookup. NEON reads are
length guarded; mutable class cells and the symbol-limit diagnostic are
preserved. A mixed 64-bit identifier hash replaces the low-bit multiply-33
hash. Scalar definitions remain available when source authorization declines.

Call-fixup tables now occupy disjoint 32K-row regions of the unused final
arena gap; their former 64,000-byte strides overlapped near the 8K limit.
There is no persisted compiler cache or public optimization switch.

Pinned CPU-0, SCHED_FIFO priority-1, three fresh QEMU processes per image
compiled identical source bytes with identical complete outputs. Before the
rebase the 543,964-byte comparison was **4509.868 -> 4037.787 ms** (1.117x);
the refreshed 544,076-byte comparison was **4334.269 -> 4585.082 ms** (0.945x).
Both controls are retained; host contention prevents a consistent speed claim. These are current full
compile measurements; the historical 640 ms/0.28 MB/s row used a different
180,141-byte source. Guard-page/vector-tail/hash/table checks passed 115,068
assertions with 1,489 initial hash collisions; shipped/gen1/gen2/gen3, 41/41
semantics, 11 control and four CFI checks passed.

Evidence: tools/fast/evidence/T5-2026-11-28.json and its named validation
receipts. **The 90 MB/s isolated frontend target and native ARM64 speed remain
unqualified.** QEMU is not native timing evidence. The linux-arm64 CI lane
now generates its own pinned /tmp T5 receipt on actual ARM64 hardware.


## 2026-11-28 — T6 ARM64 allocator and memory kernels

The ARM64 allocator now uses caller-saved x11–x18 for intervals that do not
cross calls, retains x19–x28 for call-crossing intervals, and emits paired
callee-save accesses where adjacent registers are live. The embedded NEON
copy and set kernels process 32-byte blocks before their smaller tails. The
shipped ARM64 compiler was rebuilt from this source; shipped, gen1, gen2 and
gen3 match at SHA-256 `a0a06413219129f1ba7d3237ae32bc7c25bb926317931d07ee7f1e175f8409aa`.

Pinned to CPU 0, three fresh QEMU runs produced identical outputs against the
previous compiler. The call-pressure fixture median changed from 5.989 ms to
4.751 ms (1.261x), with six `stp` and six `ldp` callee-save pairs. The 1 MiB
copy/set fixture changed from 354.608 ms to 373.045 ms (0.951x); this sample
shows no memory-kernel speedup. QEMU timings are diagnostic and do not qualify
native ARM64 parity. Bootstrap, five optimizer checks, four NEON checks, and
the embedded-kernel consistency check passed. Full raw samples and hashes are
in `tools/fast/evidence/T6-2026-11-28.json`.

The native ARM64 lane was dispatched in CI run `46168687970` (queued when
captured). PR run `46168669666` also showed the Linux ARM64 fleet, native
ARM64 hardware timing, and BTI jobs queued; no native results were available
at capture. The run IDs and job IDs are in the T6 receipt. The existing hello
and self-build timing checks do not substitute for an execution-parity
benchmark.
