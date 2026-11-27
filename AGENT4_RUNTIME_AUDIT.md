# Agent 4 runtime, secret, IEEE and privacy verification

Date: 2026-11-27. Worktree: /root/wt_4. Branch: wt-4.
The earlier audit findings from commit 6f837fc are historical. The current
implementation and fresh evidence below supersede its software blockers.

## Secret flow and owned-memory cleanup

Both compiler sources perform a conservative, monotone whole-program secret
analysis. Taint follows aliases, assignments, compound expressions, user
parameters, call chains, deferred assignments and returns. Output, global
publication, raw/unknown/foreign calls, secret-dependent source control flow,
and secret entry exit status are rejected. Ambiguous private task names,
capacity/depth exhaustion and nonconvergence fail closed.

Secret declarations and inferred secret parameters/locals protect their
complete final frame allocation before storing a secret initializer. This
includes compiler local homes and spill slots. All return routes share an
epilogue that wipes source slots, completes arena/canary checks, then wipes
the complete frame before restoring saved registers. Incoming stack argument
copies are cleared. Registrations at a shared base retain the largest extent;
a smaller slot release cannot retire a wider active frame. The runtime wipe is an effectful compiler barrier; the
reported word and byte are both zero at the barrier.

Explicit secret_lockdown activates dynamic protection, rather than freezing a
snapshot: later bump growth, slabs, large allocations and overflow blocks get
mlock, MADV_DONTDUMP and MADV_WIPEONFORK before publication. PR_SET_DUMPABLE=0
is checked on the native x86 kernel. Failure cannot publish an unprotected
allocation. A failed explicit snapshot reports failure; compiler-declared
protection fails through a wiping termination.

Returns, normal process exit, stop, sys_exit, allocator errors, checked traps
and catchable fatal signals have exercised wiping paths. Signal cleanup uses
a guarded, locked 64 KiB alternate stack, so stack exhaustion does not prevent
cleanup. A stack-independent compiler intrinsic wipes the alternate signal
frame before exit_group. Shared parent mappings independently observe wiping
before the child exits; they do not infer it from address-space destruction.

Free validates exact ownership before reading headers, wipes payloads and
retires mapping ownership before unmap. Shutdown wipes the active frame
registry and live owned heap spans, then munlock/MADV_DONTNEED on heap spans.
Manual final cleanup is a termination facility, not an allocator reset.

## Default safe-memory contract

A forward must analysis rejects uninitialized local reads and address-taking
before initialization, intersects predecessor states and does not allow loops
to invent initialization. Constant branch pruning uses the condition's actual
defining block. Text/scalar kind changes, mixed returns and text fallthroughs
are rejected, including zero-local tasks.

Raw loads/stores, addresses, casts, wiping, FFI and transitive raw wrappers
require lexical unsafe. Existing raw library/runtime interfaces explicitly
carry this effect. Their migration adds unsafe blocks to their actual source;
it adds no syntax rewriting, mode flag or hidden waiver. Portable scalar
intrinsics retain their existing safe meaning.

The new core/slice module exposes initialized, non-null storage through
monotone opaque handles. Access checks liveness, root ownership, allocation
extent, scale and index independently of loop bounds-check elimination.
Root tombstones invalidate every view after free, including payload reuse.
Descriptor-table growth does not retain stale descriptor addresses. Aliases,
invalid handles, range overflow, stale access and double/alias free take
deliberate checked failures, not host SIGSEGV.

keep raises every enclosing owner mark. The mark stack grows beyond 4,096
entries with checked mremap. Arena cursors include separately tracked overflow
mappings beyond the initial 256 MiB reservation; rewind releases overflow
blocks and wipes reclaimed bytes. The core/arena facade now delegates to the
same native ownership implementation.

## IEEE scope

Both backends use exact bounded decimal-to-binary64 nearest-even conversion:
768 significant digits plus sticky tail, exponent saturation, subnormals,
infinity and signed zero. Tests cover NaN unordered predicates/setp, literals
at and above 9.2e18, more than 18 fractional digits, halfway boundaries, library
and native arithmetic, and all-exponent unary sign/payload preservation.
A missing unary XOR-row mutant is rejected by the independent byte oracle.

core/f16 and core/f32 provide integer-bit-pattern interchange-width APIs:
exact widening, nearest-even narrowing, arithmetic, comparisons, sqrt and
sign operations. Each lane checks all 65,536 binary16 encodings, 65,536
binary32 samples, 1,536 arithmetic results and 1,457 conversion/comparison/
sqrt/sign results per narrow width. These are library APIs using binary64
computation, not new first-class scalar lowering or foreign ABI promises.

## Privacy, I/O and failure paths

Compiler discovery uses _start argc/argv and kernel AT_EXECFN. It traverses
only the environment pointer terminator to reach auxv; it does not read
environment string contents, proc, configuration or environment variables.
Absolute and bare PATH launches from a foreign CWD are tested. Images are
deterministic across source paths/CWDs and contain none of the audited runtime
or host path strings. Native x86 strace checks the fixture syscall allowlists
and absence of ambient proc/etc/network opens.

Compiler output uses owned exclusive O_NOFOLLOW sibling temporaries, mode
0700 before publication, checked chmod 0755 and atomic rename. Input inode
aliases, including hardlinks/symlinks, are refused. Existing unowned temporary
symlinks are preserved. Sixteen concurrent writers never publish a partial
image. Actual kernel short writev, EINTR, EIO, chmod, close and rename faults
are exercised on x86. Input reads retry EINTR, check truncation/close failures,
and close the ARM input descriptor.

File helpers loop short reads/writes and EINTR, report errors, enforce 0644
ordinary/0600 secret writes, use nofollow and reject invalid sizes before
truncation. Shred reports fsync/write failures. Lock creation uses O_EXCL,
retained descriptor/device/inode/PID ownership; a child cannot release its
parent's lock. ARM open flags are translated to the target ABI. N14 range
above 2^32, N15/N16 and P0.10 duplicate-definition rejection have executed
checks.

Direct, buffered and large stdout paths retry partial writes and EINTR.
Hard errors enter the wiping runtime exit. The new injector restores syscall
input registers after forcing a real short write. Its shared-memory oracle
checks successful and error exits on x86 and QEMU's translated ARM writes.
The large-literal regression also pins call relocation through branch
relaxation. Assembled stdout sources are byte-checked against both emitters.

## Fresh verification

tools/fast/evidence/agent4/final-* contains the current evidence; older
non-final files retain their historical compiler hashes and failed findings.
The manifest identifies exact source, runtime, library and compiler hashes.
Both shipped compilers equal fresh generations 1, 2 and 3. Both native
semantic corpora pass 58/58; ARM execution is under QEMU.

The six runtime sections are flow, memory, ieee, io, privacy and contract.
The three deep sections are rollover, faults and widths. The output-fault,
secret-memory, CFI entry, print-emitter, print-buffer, float-negation,
diagnostic, syntax, flag and no-cache checks are separate gates. The new
contract sections are registered in fast_verify.py with independent
15-second bounds. No master_gate quick mode was run.

Every compile/test invocation uses the shared WSL flock, retries lock timeouts,
inherits a 1 GiB address-space cap, disables core/bytecode caches and has a
timeout -k 2s 15s deadline. Scratch is private 0700 storage and is removed.
There is one compiler mode and no new compiler flags or disk cache.

## Environmental qualification and model limits

Actual CET enforcement is **unverified/unavailable on this host**. CPUID
reports IBT=0 and SHSTK=0 on x86-64 WSL2; a GNU-IBT-marked probe's indirect
call to executable RET without ENDBR64 returns normally. Emitted ENDBR64/BTI
and correct task/ELF target addresses pass their gate, but do not certify
hardware enforcement. Native ARM64 BTI/kernel mlock/seccomp qualification
requires a real ARM64 machine. QEMU is not that qualification. Native macOS
qualification similarly requires a machine not present here.

No userspace implementation can run cleanup after SIGKILL, machine power
loss or a hostile kernel, erase a remote/external copy, or guarantee erasure
of microarchitectural state. Executable literal bytes are immutable program
data, not wipeable runtime secrets. Arbitrary unsafe/foreign/concurrent code
is an explicit audit boundary; opaque safe slices and secret flow do not
grant such code a universal memory or erasure guarantee. These are limits
of the execution model, not passing hardware tests.

Nofollow protects final components; pathname lock ownership and unlink assume
a trusted parent directory. Shred cannot erase SSD remaps, snapshots or other
copies. No performance target is certified by this security verification;
previously missed translation/size targets remain missed until remeasured.
