# Stage J — used-count callee-saves + rt-aware `expand` shortcut (−21 faults, gap to `sa` 1.54 → 1.39 ms)

Date: 2026-11-14. Promoted: **`330fecd38fbe22ad…`, 67,319 B**. Gates against
`tools/fast/evidence/ref-stageF-e326dc40`: **82/82 workloads** (`bad 0`,
`identical 0 / executed 61 / refusal 18 / address 3`), **15/15** semantics,
**12** ingestion cases, limits `4095 / 4096 / 131,073`, `gen2 == gen3 == gen4`,
and the promoted binary **reproduces itself byte-for-byte** from its own source.
Interleaved A/B vs Stage I `a4d9dd6f…`: **−0.06 … −0.15 ms** in 3/3 rounds,
**minor faults 321 → 300**, `sa` gap **1.541 → 1.394 ms**.

## 1. What landed

**(a) J1 — save/restore only the pinned registers a task actually uses.**
The prologue and `close_task` epilogue still *emit* all four `push`/`pop` pairs,
but `close_task` now knows `loc_hi` (the high-water mark of slot allocation for
that task) and nops the pairs that cannot be live:

```
if loc_hi < 4 -> nops(pp_14,2) ; nops(po_14,2)
if loc_hi < 3 -> nops(pp_13,2) ; nops(po_13,2)
if loc_hi < 2 -> nops(pp_12,2) ; nops(po_12,2)
if loc_hi < 1 -> nops(pp_bx,1) ; nops(po_bx,1)
```

Nop-patching (never re-emitting) is what makes this safe: **no code offset ever
moves**, so every call displacement, jump target and patch list stays valid.
`loc_hi` is tracked in `loc_new` (`if slot >= loc_hi -> loc_hi: slot + 1`).

**(b) J3 — compile straight out of `INPUT_AT` when the root has no directives.**
A new `has_dirs(p,n)` scans the root once; when no line (after spaces) starts
with `include`/`use`, `expand`'s output for that file is byte-identical to the
input, so the compiler skips the 75 KB copy into `EXP_AT` and its ~19 fresh
pages. The rt prelude is then appended **in place** by a new `append_rt`
(`INPUT_AT` has 8 MB of headroom):

```
if has_dirs(arena + INPUT_AT, slen) is 0
    src: arena + INPUT_AT
    slen: append_rt(arena + INPUT_AT, slen)
if not
    expand(...) ; src: arena + OUT_AT ; slen: exp_out
```

## 2. The trap that cost the most time: `expand` also appends the rt prelude

The first version of J3 skipped `expand` **entirely**. 78 of 82 workloads passed;
`lcg64`, `wrapprobe` and two others were refused (`bad 47`, "call to a name that
is never defined"). Dumping what the compiler hands to the parser explained it
in one shot:

| path | bytes fed to the parser |
|---|---|
| `expand` (reference) | **5,176** |
| J3 without `append_rt` | **205** |

`expand` ends with `if has_sov(OUT,exp_out) is 1 -> load_into(rtpath, fbuf_tab)` —
it appends `tools/fast/rt.sov`, which is what defines `wrap_add`, `wrap_mul` and
the `_sov_*` helpers. Those two tests are 205-byte programs that call `wrap_*`
builtins, so dropping the rt text left the calls unresolved. `append_rt`
reproduces the append exactly (including the trailing newline) and all four
workloads pass.

**Operational corollary (this bit is a landmine):** `rtpath` is
`"tools/fast/rt.sov"` and `libprefix` is `"library/"` — both **cwd-relative**.
Running the compiler from any directory other than the repo root makes it refuse
every program that needs the rt prelude (silent `rc 2`). Three separate "the
compiler is broken, layout lottery!" scares in this stage were all this: the
same binary, same input, `rc 0` from the repo root and `rc 2` from `/tmp`.

## 3. Item 2 (frameless leaf tasks) — built, diagnosed, rejected

Implemented as designed: nothing is emitted differently, `close_task` nops the
`sub rsp,imm32` **and** all four save/restore pairs for a task with
`has_call == 0 && has_push == 0 && frame_n <= 15`, leaving the slots in the leaf
red zone (`rbp == rsp`, nothing below it is touched) with `leave; ret` intact.

It failed on any non-trivial program, and the disassembly of a frameless
`is_wordc` shows why:

```
push %rbp
mov  %rsp,%rbp
nop nop nop nop nop nop nop      <- sub rsp,0x10 and push rbx/r12/r13/r14 are gone
mov  %rdi,%rax
mov  %rax,%rbx                   <- the parameter still lives in rbx!
```

A frameless task still stores its slots in the **pinned callee-saved registers**
(that is what pinning does), so removing the save silently hands the caller's
`rbx` to the callee. The two properties are mutually exclusive:

* keep the saves → it is not frameless (that is J1, which landed), or
* drop the saves → the task must keep its slots out of `rbx/r12/r13/r14`, which
  requires knowing that the task is frameless *before* the first slot access —
  i.e. a pre-pass over the body, not a post-pass patch.

Also worth recording: staged expression operands use `push`/`pop`, and with
`rsp == rbp` the first staging push lands exactly on slot 0 (`[rbp-8]`), so the
red zone is only usable for a body with no pushes at all — rare. Every push
emission now marks bit 1 of `hc` (`call_task`/`call_at` mark bit 0), so the
machinery is in place if a pre-pass is ever added.

## 4. One more seed landmine: the globals block is not free

`hp` was originally a 12th new global; adding it (or any single extra global,
even unused) made the resulting compiler refuse library-using programs with
`bad 42` ("cannot load file"). The values are now bit-packed into existing new
globals instead (`hc` bit 0 = has_call, bit 1 = has_push), and **no new global
was added beyond the eleven Stage I/J ones**. Adding a *task* or even a
*comment* is fine.

## 5. Gates

| gate | result |
|---|---|
| fixed point | `gen2 == gen3 == gen4 == 330fecd38fbe22ad…`, 67,319 B |
| self-rebuild | `compiler native_core.sov` == `compiler` ✓ |
| workloads (82) | `{identical 0, executed 61, refusal 18, address 3, bad 0}` |
| semantics (15) | 15/15 |
| ingestion | 12 verified; `duplicate_include_refusal` still the known stale oracle |
| limits | 4,095 ✓ 4,096 ✓ 131,073 ✓ |

## 6. Timing (interleaved `posix_spawn`, 41 alternating rounds, self-build)

| pair | A min/med | B min/med | Δ med | minflt A/B |
|---|---|---|---|---|
| Stage I → Stage J (1) | 6.716 / 6.971 | 6.606 / 6.820 | **−0.150 ms** | 321 / 301 |
| Stage I → Stage J (2) | 3.881 / 6.923 | 3.706 / 6.863 | **−0.060 ms** | 321 / 301 |
| Stage I → Stage J (3) | 6.722 / 6.994 | 6.604 / 6.918 | **−0.076 ms** | 321 / 301 |
| control `/bin/true` | 1.143 / 1.233 | 1.108 / 1.205 | −0.028 ms (noise) | 55 / 55 |
| `sa` → Stage J | 2.172 / 2.391 | 3.634 / 3.785 | +1.394 ms | 201 / **300** |

Absolute (`sp.py`, 51 runs): Stage I **min 3.851 / med 4.321**, 321 faults;
Stage J **min 3.814 / med 3.996**, **300 faults**; `sa` (self-assemble of
`sa.asm`) **min 2.657 / med 3.131**, 201 faults. The host was loaded throughout
(medians drift 3.4 ↔ 7.0 ms between minutes), so the paired Δ and the `min`
columns are the honest numbers; Δ favoured Stage J in **every** round.

The 21 saved minor faults match the prediction: ~19 from not writing a 75 KB
`EXP_AT` copy plus 2 from the shorter prologue path.

## 7. Promoted artefacts

| file | bytes | sha256 |
|---|---|---|
| `compilers/linux/compiler` | 67,319 | `330fecd38fbe22ad59e3102fe83d574f3692518de847d943688deff7f372ec44` |
| `tools/fast/native_core.sov` | 77,910 | `963fce799996be5718fdfb05535407ea2830c3524a43ccb9a3845e31f480fa88` |
| `compilers/linux/compiler.sov` (unchanged) | 75,093 | `5db7ba5c…` |
| `tools/fast/rt.sov` (unchanged) | 4,808 | `1b9cc999c5b5758ba131655188d92231390b5b6d7e70950c09413c05b9667fc3` |

Disk 68 MB. The binary grew 65,124 → 67,319 B (+3.4 %) for the in-place rt
append and the `has_dirs` scan; that cost is far below the 75 KB copy it
removes.
