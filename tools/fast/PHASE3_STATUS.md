# Phase 3 implementation and verification status

Scope: native Linux x86-64, reviewed November 27, 2026. ARM64 and the other
backends are untouched. This is an implementation and measurement snapshot;
final regeneration, fixed-layout comparison and the complete scale rerun are
still pending. It does not claim that every Phase 3 acceptance target is met.

## Implemented architecture

**Source loading and imports.** Regular source files have separate guarded
`mmap` views. The import walker keeps active DFS frames and unmaps an imported
file after consuming it. File metadata, dependency edges, ordering state and
expanded-source storage grow in anonymous memory. Canonical module ordering
preserves deterministic source order. Imported file views therefore track live
import depth; the canonical expanded source and compiler metadata remain live,
so total process RSS is not a claim about file views alone.

**Symbols and namespaces.** The global name table uses open addressing, grows
at 70% load and probes until a match or empty bucket, without a probe-count cap.
IDs remain stable 32-bit values when buckets move. Symbol metadata grows with
the ID bank. Module ownership is part of name resolution: native `mod` targets
use their own default-private namespace, `pub` grants qualified access, and
legacy `use` retains its public flat namespace. Aliases own copies of their
text before source views are unmapped. A lexical declaration index detects
collisions before dead code elimination; reachability uses stable symbol IDs,
growable adjacency storage and an iterative queue.

**Anonymous regions.** Checked region growth uses anonymous `mmap` and
`mremap(MREMAP_MAYMOVE)`. Initial arena slices are copied rather than remapped
as independent mappings. Code, data, line tables, IR rows and value metadata,
CFG storage, call/data relocations, parser fixups, task parameters, argument
chains and nesting, defers, block state and local-name storage have growable
regions. Allocation failure reports compiler out-of-memory and terminates;
the growable storage paths do not silently discard entries. The internal
`FIXED_LAYOUT` switch keeps the original initial placement available for
bootstrap comparison; it is not another user-facing compilation mode.

**Cold parallel builds.** `sov build -j N` selects a positive worker count;
the default is one. The parent parses source and publishes task summaries in
source order. Eligible expensive tasks fork isolated snapshots for remaining
optimization and machine-code lowering. Workers send code and relocation
records through memory files created with `memfd_create`; they do not write
object files or a build cache. The parent retains serial fallback spans, packs
worker results, rebases affected code and relocation sites, reaps workers and
performs one final link. The frontend and summary prefix remain serial.

Workers currently handle sufficiently large integer tasks (at least 256 IR
rows) with supported emission. Opaque emitters, floating-point tasks, active
arena/defer state and secret locals remain synchronous. A worker changing the
symbol count or literal-data length is rejected. `-j N` therefore does not
promise that every task runs in a worker, or that every program speeds up.

## Evidence before the final rerun

The scale harness is `tools/fast/phase3_scale.py`. Reports identify compiler
and core-source hashes. Earlier successful cases below span intermediate
builds; they are not a substitute for a complete run against the final binary.

| Check | Observed result | Status |
|---|---|---|
| Import scale | 5,000 files; 256 import edges; 257 simultaneous file views; all 4,999 completed import views explicitly unmapped | Passed on an intermediate build; final rerun pending |
| Large source | Exactly 200,000,000 source bytes compiled and executed | Passed on an intermediate build; final rerun pending |
| Dynamic task tables | Cases crossed prior limits with 12,000 globals, 257 defers, 5,000 fixup branches, 9,000 calls, 96 nested blocks, 33 parameters and 40,000 repeated value updates | Individual cases passed during development; complete final rerun pending |
| Module visibility | Qualified public calls and separate private names work; private task/global access, missing unqualified exports and duplicate definitions are rejected | Passed; final rerun pending |
| Symbol integrity | One million stable IDs and associated kind/value/source/module metadata verified after growth | Passed; final rerun pending |
| Full-table symbol lookup | Latest sequential walk: about 53.34 ns per lookup | **Misses the <20 ns target** |
| Hot symbol lookup | Latest repeated single-key loop: about 12.95 ns per lookup | Meets <20 ns for that hot working set only |
| Cold `-j 2` | Median 43.43 ms versus 66.58 ms at `-j 1`: 1.53x | Initial result; final rerun pending |
| Cold `-j 4` | Median 43.24 ms versus 66.58 ms at `-j 1`: 1.54x | Initial result; final rerun pending |
| Parallel result identity | Three fresh builds each at `-j 1`, `-j 2`, `-j 4`, plus one traced `-j 4` build produced identical images and expected output | Passed on the measured intermediate build; final rerun pending |
| Worker/disk trace | Real worker PIDs, memory files and child reaping observed; compiler write-capable opens restricted to the requested output and its atomic `.sovtmp` path | Passed on the measured intermediate build; final rerun pending |
| Bootstrap identity | Required `shipped == gen1 == gen2 == gen3`, including fixed-layout comparison | Final verification pending |

The parallel fixture retains eight parameter-dependent integer tasks with
1,536 updates each. Timings use three rotated fresh-process repetitions for
each worker count on a host with eight CPUs in its affinity mask. Reported
medians include the timeout/timing wrapper startup. OS page cache is not
flushed. These measurements demonstrate that fixture's behavior on that host,
not a general speedup guarantee.

The symbol timings include loop, call and checksum cost. A full-table walk and
a repeated hot-key lookup are different working sets: the hot result does not
satisfy the unmet million-symbol full-table latency target. The latest symbol
fast-path revision is awaiting measurement.

## Scale rerun S1 (2026-11-28)

The complete 5,000-file / 1,000,000-symbol / 200,000,000-byte source rerun
uses a bounded 4 GiB address-space envelope. This is required while a large
anonymous region is grown: the old mapping remains live until `mremap` has
returned the replacement. The compiler still uses anonymous mappings, keeps
`MADV_NOHUGEPAGE = 15`, and writes no cache or intermediate object.

Three fresh CPU-pinned samples passed the import mapping lifetime check, exact
200 MB source check, and stable one-million-ID metadata verification. The S1
report is [s1-2026-11-28.json](evidence/s1-2026-11-28.json); it records the
command, compiler/source hashes, host, CPU pin, medians, and artifact path.
The full-table latency assertion is deferred to S2, which measures the lookup
implementation separately.

## Remaining limits and acceptance work

Growable allocation removes storage ceilings; it does not widen every packed
representation. The 16-byte IR uses 24-bit value/block/operand fields, with
reserved sentinel encodings. Call argument chains pack a 20-bit head index;
the full argument count is stored separately. Stable symbol-table IDs are
32-bit, but references placed in compact IR still have to fit that IR's
operand representation. These limits remain explicit implementation bounds.
Optimization eligibility and diagnostic/analysis formats have their own
bounds and do not amount to unlimited compilation capacity.

Native `mod`/`pub`, expanded arity and cold workers are Linux x86-64 features
in this work. Module qualification currently has one alias and one member;
there is no arbitrary dotted re-export chain. The worker pipeline deliberately
leaves several task classes serial. No ARM64 parity or all-target syntax claim
is made here.

Final acceptance still needs a complete run of the scale harness against the
final regenerated binary, fixed-layout/self-hosting byte comparisons, the
parallel trace and speedup rerun, and the symbol lookup rerun. The <20 ns
full-table symbol lookup target remains open unless a later report measures
it below that threshold.

Heavy WSL verification must use the shared
`flock -w 300 /tmp/sovren_wsl.lock` compile lock. The harness runs compiler and
program processes with a 1 GiB address-space limit and
`timeout -k 2s 15s`, tests only worker counts 1, 2 and 4, disables Python bytecode
writes, and removes generated fixtures through temporary-directory cleanup.
No compiler source, object or result caches are used.

## Main-integrator repair evidence, November 27, 2026

Fresh-process focused runs in agent9-resume21.json and agent9-resume22.json
verify long qualified aliases, mixed worker bodies, idle workers, calling-process
affinity policy, all four complete graph shards, exact native metadata, scoped
symbol growth, source-line state, row growth, and openat-only output. These are
focused reports, not a final release sweep. The x86 compiler reaches a raw
generation fixed point and passes ten IR/SSA equivalence cases plus four
verifier mutation controls. The measured 3.5x jobs target remains FAILED.
The packed compiler is over 100 KB; that footprint target remains FAILED.
Native ARM64 and other host claims require their own final evidence.

## Multi-hop qualification S4 (2026-11-28)

Qualified paths follow aliases in each successive module without changing the
caller's owner. Final public/private checks and legacy facade re-exports remain
in force. Traversal is iterative; the pinned acceptance run covers 256 aliases,
owner-local alias reuse, tasks and globals, malformed and missing path segments,
and private references in unused code. Visibility, facade/library and native
conformance checks passed. The regenerated compiler reaches a byte-identical
self-hosting fixed point. Evidence: [S4-2026-11-28.json](evidence/S4-2026-11-28.json).

## Remaining dynamic regions S5 (2026-11-28)

IR splices reserve their output before taking row pointers. Row storage and
optimizer scratch grow together, side constants grow through a checked region,
and loop proofs retain full 32-bit row positions beyond the old 22-bit packing.
Struct field metadata grows from 128 entries. Per-function type descriptors
reference a growable bank instead of eight fixed argument slots; every native
argument is type checked, including stack arguments. Allocation failures keep
the existing compiler out-of-memory path. Packed row operands retain their
24-bit representation limit and fail before truncating a side-table index.

Pinned /tmp stress checks passed for 4,200,020 IR rows, 530,123 side constants,
8,193 struct fields and 1,537 typed arguments. The verifier, full row checksum,
preserved scratch data, constructor field reads/writes, high argument mismatch
and old signatures after type-bank growth all passed. Existing native argument,
value, module, library and conformance checks also passed. Gen1 and gen2 are
byte-identical. Evidence: [S5-2026-11-28.json](evidence/S5-2026-11-28.json).
