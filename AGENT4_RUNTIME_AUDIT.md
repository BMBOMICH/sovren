# Agent 4 runtime, secret, IEEE and privacy audit

Date: 2026-11-27. Worktree: `/root/wt_4`, branch `wt-4`, base `43018ab`.
Only this worktree was edited. This is a qualified hardening change, **not a
completed default safe-memory or universal secret-erasure certification**.
The failing contract findings below remain release blockers for that claim.

## Implemented changes

- Both compiler sources infer sticky secret flow through aliases, reassignment,
  compound expressions, user parameters, call chains and returns. Deferred
  assignments are included. Output, global publication, unknown/raw-memory/FFI
  calls, secret-dependent source branches/loops/matches/short circuits, and secret entry
  exit values are rejected. Inferred locals and parameters use the same locked
  and wiped frame slots as explicit declarations. Analysis is monotone and
  context insensitive; ambiguous private task spellings, excessive depth/table
  size or nonconvergence fail closed. This can reject otherwise valid programs.
- Explicit heap lockdown persists beyond its initial snapshot. Future bump
  growth, slabs and large mappings receive `MADV_DONTDUMP`, `MADV_WIPEONFORK`
  and `mlock` before publication. Compiler-declared secrets register their
  slots and arm cleanup before a protection failure can occur. A failed future
  bump protection exits 75; failed mapping publication takes the OOM exit.
  Explicit `secret_lockdown()` still returns 0 on failure; callers must handle that result.
- Returns retire active secret frame slots through the runtime wipe call.
  Normal program exit, `stop`, library `sys_exit`, secret termination and
  allocator errors converge on cleanup. Cleanup wipes active slots and live
  allocator spans, then unlocks and applies `MADV_DONTNEED` to heap mappings.
  The `0 0` observations are captured at the wipe barrier, before a returned
  stack frame can be reused. The x86 `stop` path also retains its emitted exit
  argument and relocates its buffered-output flush call correctly.
- `keep()` raises every enclosing owner mark. The mark stack grows beyond
  4,096 entries with checked `mremap`. Free validates exact allocator ownership
  before dereferencing a supplied pointer, including the emitted x86 fast
  free path; diagnostics no longer print the supplied address. Freed payloads
  and reclaimed arena ranges are wiped.
- Decimal literals use a bounded exact rational conversion with nearest-even
  binary64 rounding, 768 significant decimal digits plus sticky tail, subnormal
  handling and exponent saturation. Scratch is anonymous memory, allocated
  lazily; no disk cache or source rewrite is added.
- Compiler runtime/library discovery uses explicit `argv[0]` ancestry and a CWD
  fallback instead of `/proc/self/exe`. Output temporaries use 0700, exclusive
  nofollow creation, checked chmod to 0755 and atomic rename.
- File reads grow and continue until EOF; writes retry EINTR and advance after
  partial progress. Errors and failed close/fsync/truncate/unlink operations
  are reported. Invalid write sizes are rejected before truncation. Secret
  files use 0600. Shred is explicitly best effort for the current inode.
- Lock creation uses O_EXCL/O_NOFOLLOW. Retained descriptor, device/inode and PID
  identify the owner; a forked child cannot release its parent's lock. The path
  is explicitly copied, avoiding strcat's possible in-place return. Allocations
  occur before publishing the lock. A trusted parent directory is required.
- The shared syscall facade translates x86 open-flag constants to AArch64's
  different DIRECTORY/NOFOLLOW/DIRECT/LARGEFILE bits. The ARM compiler's own
  nofollow temporary open uses the actual AArch64 bits.

## Verification and evidence

`tools/fast/evidence/agent4/` contains the exact compiler hashes and results.
Both shipped compilers must equal fresh generations 1, 2 and 3; the bootstrap
log also records deterministic rebuilds and a launcher build.

| Area | Scope |
| --- | --- |
| Secret flow | 18 rejected escapes/control-flow cases per target; accepted interprocedural aliases/returns observe zeroed slots and an empty active registry |
| Memory | Nested keep, 6,000 marks, invalid/global/interior frees, zero-on-free, active stack plus heap clearing, and shared parent observations of wiping before child exits |
| Dynamic lockdown | x86 strace checks successful mlock, non-dumpable state, DONTDUMP/WIPEONFORK and unlock/DONTNEED; denied future mlock exits 75 |
| Span ownership | Existing secret-memory gate covers 520 registered mappings, large-map deletion, copied-key cleanup and denied registry growth |
| IEEE binary64 | 274 exact decimal cases, including long sticky tails and subnormal halfway boundaries; 1,805 library operations, 1,444 native arithmetic operations and unordered comparisons on both backends |
| Native unary floating operations | x86: 16,640 patterns, 19 expressions, four private verification builds; exact sign/payload checks and a rejected missing-XOR mutant |
| N14/N15/N16 | Range above 2^32, 30,003-byte file round trip, real partial-write/EFBIG and EINTR injection, nofollow outputs, secret permissions, shred/fsync failure and lock ownership |
| P0.10 | Duplicate task definitions are rejected without an output image |
| Privacy | Explicit argv; equal images across source paths and CWDs; no fixture strings containing runtime/host paths; no ambient proc/etc/network opens in x86 traces; output permission and failure checks |
| Landing pads | Existing entry gate checks actual resolved task entry addresses and ELF entry, including optimized runtime replacements and main/fallback/marked routes |

All WSL compile/test commands were run inside the shared
`flock -w 300 /tmp/sovren_wsl.lock bash -lc '...'`, with `ulimit -v 1048576`,
`ulimit -c 0`, `timeout -k 2s 15s` and Python bytecode caching disabled.
Only owned scratch directories are removed. No master-gate quick mode,
compiler mode switch, new surface grammar, persistent compiler cache, or edits
to another agent's worktree are part of this change.

A reproducible section invocation, from this worktree, is:

```sh
flock -w 300 /tmp/sovren_wsl.lock bash -lc '
  cd /root/wt_4
  ulimit -v 1048576; ulimit -c 0
  export PYTHONDONTWRITEBYTECODE=1
  timeout -k 2s 15s python3 -B tools/fast/runtime_contract.py \
    --lane x86 --section memory
'
```

Sections are `flow`, `memory`, `ieee`, `io`, `privacy`, and `contract`; lanes
are `x86` and `arm`. ARM uses QEMU. **The contract section exits 1 and records
`passed: false` while the findings below remain.** It is not a passing gate.
The existing `secret_memory.py`, `cfi_entries.py` and `sh bootstrap.sh` are
additional bounded checks. Refresh local release pins after any integration
that changes a library, runtime or shipped compiler.

## Actual hardware CFI qualification

The host is x86-64 WSL2, kernel `6.18.54.1-microsoft-standard-WSL2`.
`cfi_hardware.py` builds an IBT-marked probe, queries CPUID and shadow-stack
status, then makes an indirect call to an executable `ret` without ENDBR64.
CPUID reports IBT=0 and SHSTK=0; the indirect call returns normally.
**Actual hardware IBT enforcement was not observed.** Emitted ENDBR64/BTI
landing pads and GNU properties are not evidence that the host enforces CFI.
Native AArch64 BTI enforcement is unverified; QEMU user execution does not
qualify native BTI or the guest kernel's seccomp/mlock behavior.

## Remaining blockers and limits

1. **Definite initialization is incomplete.** A local declared only inside a
   false branch can still be read afterward; x86 can expose indeterminate
   machine data. ARM's observed zero is not a static guarantee.
2. **The default lexical-unsafe boundary is incomplete.** Raw peek/poke calls
   still compile outside `unsafe:`. Nullable library results and arbitrary
   pointer provenance/FFI escapes do not have a complete static type contract.
3. **Checked slice metadata is incomplete.** `bounds_i64(0,0,1)` reaches a host
   SIGSEGV. Index 2^61 with length 2^61+1 wraps its scale and can read element
   zero. The existing counted-loop proof does not prove allocation extent,
   non-nullness or liveness; those checks must also survive lowering/BCE.
4. **Buffered x86 stdout drops EINTR.** Injecting EINTR into its first write
   loses `print 42`. The corrected file helpers do not repair that separate
   compiler-emitted buffered writer.
5. N04/N05 and observed N06 ownership/rollovers are covered, but the bump arena
   remains a bounded 256 MiB reservation with explicit OOM. General checked
   use-after-free and allocation provenance are not complete.
6. Binary64 was audited in the two shipped backends. No native f16/f32 backend
   is qualified here; unsupported widths are not reported as passing.
7. Wiping is demonstrated for the tested runtime exits, returns, frees and
   allocator failures. SIGKILL, fatal hardware traps/signals, hostile kernels,
   arbitrary unsafe or concurrent code, all register/spill copies, executable constants,
   stack copies after fork, and external copies are not proven erased. Fault
   and timing side channels are not proven absent. Explicit
   manual cleanup is an exit facility, not an allocator reset for continued use.
8. Lock release still assumes a trusted directory: pathname replacement between
   identity check and unlink is not eliminated. Nofollow protects the final
   component, not hostile parent directories. Shred cannot erase SSD remaps,
   snapshots or other copies. Full path/flag/compiler-input and syscall fault
   injection coverage remains incomplete.
9. Absolute compiler invocation works from a foreign CWD. A bare PATH invocation
   without a useful argv[0] path may still need the CWD fallback. Trace/string
   evidence describes the fixtures and these hashes, not every possible source
   program or the entire host's environment activity.

The tests and this report deliberately preserve these failed findings. Do not
mark the complete master-plan safe-memory, all-width IEEE, universal erasure or
hardware CFI requirements complete from this commit.
