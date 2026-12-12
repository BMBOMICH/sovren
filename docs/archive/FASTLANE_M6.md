# FASTLANE M6 — single-pass engine, progress log

Goal: `gen1 = fast_singlepass(compiler.sov)`, `gen2 = gen1(compiler.sov)`,
`gen3 = gen2(compiler.sov)`, `gen2 == gen3` byte-identical, 51/51 sweep, timing.

Status: **gen1 builds and runs; it no longer crashes at entry, but still
mis-compiles the front end.** Five engine bugs found and fixed this session —
all of them semantic deviations that would have poisoned any self-hosted build.

## Sweep (unchanged, no regressions)

```
runnable=22  MATCH=19  WRONG=3  FALLBACK=0
WRONG: abi_probe  fuzz_run  termkit-demo      <- one limitation: pointer-vs-text printing
```

## Bug 1 — `peek_i64` / `poke_i64` used *word* indices (biggest one)

The emitter scaled the index by 8 (`shl rcx,3`), i.e. `peek_i64(p, 8)` read byte
64. Real Sovren semantics are **byte offsets** — the runtime's own
`_sov_list_get lst i: ... peek_i64(lst, 16 + i * 8)` proves it.

Evidence (reference vs ours, before the fix):

```
                    ref                                ours
peek_i64(s, 8)  7307970440354950176   2314861454545215853   (== ref's byte-64 value)
peek_i64(s,16)  2334386829831401573   0
```

Fix: dropped the shift for `peek_i64`/`poke_i64` (and `peek_i32`/`poke_i32`).
`peek_ptr` **keeps** its `shl rcx,3` — it is genuinely word-indexed
(`peek_ptr(argv, 1)` = `argv[1]`); removing it broke `atoitest`/`kwtest`
(segfaults), restoring it fixed both.

## Bug 2 — prelude list API did not match the real runtime

`runtime.sov` uses `[0]=cap, [8]=len, [16 + i*8]=item` and
`_sov_list_add lst item` **returns the list** (possibly reallocated).
`tools/fast/prelude.sov` used `[0]=len,[1]=cap,[2]=ptr` and returned the new
*index* — and the closure universally writes `lst: _sov_list_add(lst, v)`.
Every list handle therefore degenerated into a small integer after the first
append. Rewritten to the real layout and real return values, and
`_sov_list_new` now takes zero parameters (as in `runtime.sov`); the engine's
missing-trailing-argument padding keeps the old call sites working.

Also removed a bootstrap trap: a `_sov_alloc` I added recursed infinitely with
`_sov_heap_alloc`; `_sov_alloc`/`_sov_atoi` are already native engine builtins.

## Bug 3 — hoisted locals were not zero-initialised

The reference treats a name assigned anywhere in a function as a function-local
and **zero-initialises it**, so a read before the first assignment yields 0:

```
q2 x:            p x:
    in_t: 0          if in_t is 1     # read before assignment -> 0
    return x             return 5
                     in_t: 1
                     return 7      # reference prints 7, not an error
```

Our engine hoisted the slot but left the stack garbage — that is exactly how
`in_t` became `5605360` inside `_sov_c0_parse`, which then rejected every line
of input. Fix: emit `mov qword [rbp-disp], 0` for each hoisted local in the
prologue.

## Bug 4 — nested blocks leaked `if not` / else-skip state

`if_pending`, `else_skip` and `have_else_skip` are single globals; a nested
block could overwrite the enclosing `if`'s else bookkeeping, so *both* arms of
an `if`/`if not` ran. `block()` now saves, clears and restores that state.

## Bug 5 — `FAST_PRELUDE` override never reachable (debug-harness bug)

The candidate loop was `for (c = 0; c < 3 && cands[c]; c++)`, so an unset
`FAST_PRELUDE` terminated the loop at the NULL entry and the prelude was
**silently not appended at all**. This made test results look flaky
(rc=0 vs rc=3 on identical input). Loop now skips NULL entries.

## Diagnostic tooling added

* `FAST_TRACE=1` — per-statement line trace woven into the generated program.
* `FAST_SAVE=path` — dump the spliced source stream the engine actually compiles
  (46,592 lines / 124 modules for `compiler.sov`); invaluable for checking what
  really got spliced.
* `FAST_SPLICE_DEBUG=1` — per-include resolution trace.

## Where gen1 stands

`/tmp/fsp2 compilers/linux/compiler.sov -o /tmp/gen1` → rc 0, 1.55 MB.
Running `gen1 <file>` now: reads and splices the input, builds a correct line
table (`lines_of_fast` verified byte-for-byte against the reference on the exact
83-byte padded source gen1 feeds it), then emits

```
Error: a statement inside a task must be indented
```

for every line and finally `Error: no task to run`, then SIGSEGVs.

Traced to the `c0_h_print(5)` handler — the message comes from the
**function-pointer error table** (`c0_tbl`), not from the Sovren parse loop
whose own copy of that message is unreachable in this build. Sovren itself has
no call-through-a-variable form (`Error: no such task h` from the reference), so
that dispatch is entered from planted native-blob code, which is the next thing
to bisect.

## Repo state

* Installed `compilers/linux/compiler` untouched: `a523116fbb13c01d…`.
* Pre-existing scratch modifications remain in `compilers/linux/compiler.sov`
  and `compilers/shared/cx86_p3.sov` (not from this session).
* Engine snapshots: `backup/fast_singlepass_M6_ok.c` (pre-session, 19/3),
  `backup/fast_singlepass_M6_r2.c` (this session, 19/3 + five semantic fixes).
* Throwaway `compilers/linux/_dbg.sov` deleted.
