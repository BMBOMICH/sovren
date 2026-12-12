# Native P5 implementation and verification — wt-7

Scope: Linux x86-64 canonical core and runtime. SYNTAX.md is the authority.
All new constructs parse directly and emit native code or parsed IR in the
single compiler mode. No aliases, generated source, source-text transformation,
optimization flags, translation caches or result caches are introduced.

## Implemented assignment

| Assignment | Implementation | Fresh gate |
| --- | --- | --- |
| P5.1 checked slices | Explicit unsafe backing provenance; unconditional lower/upper index checks | p5_values.py |
| P5.2 exact scalar types | u8/u16/u32/u64, i8/i16/i32/i64, f32/f64; physical widths and checked arithmetic | p5_values.py |
| P5.3/P5.4 typed composites | Nested structs/arrays, exact stores and scoped graph retention | p5_values.py, p5_composites.py |
| Payload enums and match | Arm-local payloads, exhaustiveness, dense jump tables and sparse fallback | p5_values.py, specialize_match.py |
| P5.6 Option/Result | Concrete/generic sums, primitive question propagation and native cleanup | p5_values.py, p5_generics.py |
| P5.8 generics/traits | Parse-once expression/type IR, bounded exact monomorphization and static trait dispatch | p5_generics.py |
| Captures/function values | Typed native references and owned scalar/composite environments surviving the creating frame | p5_values.py, p5_composites.py |
| Iterators | Owned array/UTF-8 cursors, exact results and checked exhaustion | p5_composites.py |
| P5.13 UTF-8 | Validated immutable strings, byte/scalar lengths, scalar indexing and printing | p5_values.py |
| Exceptions/control flow | Typed try/except/raise, native unwind, lexical defers, repeat, forever/stop | p5_values.py, p5_effects.py |
| Safety/visibility | Exact types, private module checks, unsafe pointer boundaries, secret graph sealing/wiping | All semantic gates |
| P5.9/N23 OS concurrency | clone/futex threads, guarded stacks, GS thread-local arenas, typed scalar FIFO channels | p5_threads.py |
| State-machine async | Native continuation/local snapshots, typed await/poll, full-channel suspension and exception completion | p5_async.py |
| Eight-thread scaling | Fixed work at 1/2/4/8 threads, fresh images/processes and a C pthread control | p5_scaling.py |
| N30 C ABI/FFI | Scalar SysV calls/callback adapters, .so linking and loader-enforced RELRO/NOW | p5_ffi.py |

## Ownership and safety

Owned references retain earlier allocation graphs. Publication into older
owners preserves younger bump intervals. Scoped names cannot escape their
regions; owned returns and captures retain their graph. Unsafe slice creators
vouch for backing storage lifetime.

Fresh secret graphs have no existing reference leaves. Complete allocations
are locked, excluded from dumps and registered in per-thread storage. Task
completion, including exceptions, wipes all registered graphs and records.
Secret results cannot become function/closure/thread capabilities, and secrets
cannot enter generic arguments, channels or async snapshots. Runtime-looking
source names grant no worker privilege to access ordinary global cells.

Workers copy exact scalars/channel handles and never borrow another thread's
arena or frame. Each has a private 32 MiB arena and guarded 1 MiB stack.
CHILD_CLEARTID/futex join precedes stack unmapping. Programs with user extern
declarations automatically use registered pthread entries for independent C
TLS/libc state; pthread_join precedes GS-record reclamation. The compiler
registers the six standard pthread ABI signatures directly and passes their GOT
addresses in worker descriptors. Shared runtime source needs no extern syntax,
so retained facade parsers can still load it. Foreign calls anchor and align
their actual stack, including native register saves. Worker call graphs reject
ordinary mutable globals. Channels, small joined-handle descriptors and futures
have process lifetime; transient worker arena mappings and stacks are reclaimed.

## Checked language bounds

Generics have one explicit type parameter, up to six value parameters and a
single return expression. Type patterns include nested arrays, iterators and
generic sums. Traits have up to eight Self-typed methods; there are at most 256
specializations and 128 implementations. Parsed nodes are substituted directly;
instantiation does not reparse a source body.

Sum types have at most 15 concrete owners, 64 variants/arms and 16 nested
matches. Async snapshots have at most 8,192 slots and 4,096 suspension sites.
Suspension has no pending expression temporaries. Async rejects explicit scoped
regions, raw slice parameters and secrets. Channels hold 1..1,048,576 scalar
messages. Iterator cursors cannot be array elements.

Extern C declarations accept up to six fixed scalar arguments and a scalar
result. Explicit unsafe addresses represent pointers. cfn(task) emits a native
integer/XMM callback adapter whose exact signature must be honored. Variadic
and by-value aggregate C declarations are outside this grammar.

## L2 scale qualification (2026-11-28)

The pinned 200 MiB source-input gate passed three fresh samples. The production
Linux compiler executable matches its registry hash, but the registry's source
hash does not match `compilers/android/compiler.sov`, and rebuilding that source
fails on a duplicate top-level `in_path` definition. Therefore no generic,
trait, async, or module-qualification bound
was increased. The existing values above remain the qualified limits until the
compiler artifact and source are brought back into agreement. Evidence:
[`tools/fast/evidence/L2-2026-11-28.json`](evidence/L2-2026-11-28.json).

ARM64 feature propagation, other target rollouts, float-to-integer conversion,
a compiler-size promotion and whole-release performance qualification are not
claimed by this Linux x86-64 implementation.

## Verification

All seven semantic suites pass 374/374 cases on the promoted x86-64 image.
The eight-thread CPU scaling qualification remains FAILED / UNVERIFIED on the
available four-core/eight-SMT-CPU shared WSL2 host; its unchanged gate returns
nonzero. The final run measured 4.34x CPU speedup (independent C control 4.35x),
while the separate blocking workload reached 7.76x. A temporary Normal VM
priority did not remove the limit and the original Idle priority was restored.
A dedicated native Linux host with at least eight physical cores is unavailable
in this session and is needed for reliable target qualification. This does not
claim all assignment targets passed. See VERIFICATION.md and wt7-final.json.


Run every build/test under flock -w 300 /tmp/sovren_wsl.lock bash -lc,
retrying a lock timeout. Inside the lock set ulimit -v 1048576, ulimit -c 0
and PYTHONDONTWRITEBYTECODE=1; wrap every child gate in timeout -k 2s 15s.
The p5_*.py scripts accept --output evidence.json. Each builds fresh fixtures
and images in a temporary directory and removes them afterward. Child deadlines
supplement the enclosing deadline. No master_gate.py --quick run is used.

Reports in tools/fast/evidence/wt7-*.json identify the compiler/source hashes,
per-case outcomes and raw scaling measurements. They are outputs, never inputs
used to skip work. The scaling gate returns nonzero on a missed Sovren target;
CPU and blocking results remain separate. Its threshold is 80% efficiency
against ideal linear scaling, using three fresh processes per measured row.
The independent C pthread control checks all CPU result bytes.

bootstrap.sh verifies shipped x86-64 == gen1 == gen2 == gen3, independent
seed-build determinism, the retained ARM64 fixed point under QEMU and launcher
compilation. QEMU bootstrap certifies no new P5 syntax on ARM64. Release pins
identify the promoted image/runtime. VERIFICATION.md records the current fresh
results; historical entries describe their original commits.
