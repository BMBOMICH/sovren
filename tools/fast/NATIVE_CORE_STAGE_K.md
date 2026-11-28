# Stage K — the three cuts, measured. **Nothing promoted: Stage J stays the shipping binary.**

Stage K set out to close the remaining **1.394 ms** gap to `sa` (compiler min 3.814 /
med 3.996 vs `sa` 2.172 / 2.391) with three targeted cuts: skip the `NORM_AT` copy,
inline the hot emitter/lexer primitives, and give pure leaves caller-saved
slots. All three were built and measured against the Stage J binary on the
interleaved `posix_spawn` harness. **None of them is a promotable win**, and one
experiment produced a result that reframes the whole problem (§3).

Gates were never put at risk: every variant below reached a byte-identical
`gen1 == gen2 == gen3` fixed point and passed the smoke set (`print 42`, `lcg64`,
`wrapprobe`, `fpdot`, `security`) before timing.

## 1. K1 — `needs_norm()` skip of the `NORM_AT` copy: **neutral, reverted**

`normalise` copies the text to `NORM_AT` while rewriting exactly two things
outside quotes/comments: `;;` (→ newline + current indent) and `->` (→ newline +
indent + 4), then appends one newline. `needs_norm` is a 30-line single-pass
detector for exactly those two markers (quote/comment aware), so when it returns
0 the text can be compiled straight from `src`.

It is correct and it does what it says — but **the compiler's own source is not
already normalised**:

```
$ grep -c -- '->' tools/fast/native_core.sov     # 333
$ grep -c -- ';;' tools/fast/native_core.sov     #   2
```

333 inline `->` forms mean `needs_norm` returns 1 for the benchmark input, so
`normalise` runs anyway and the only delta is the extra scan:

| round | delta_med (J → K1) | minflt |
|---|---|---|
| 1 | −0.008 ms | 303 → 304 |
| 2 | −0.025 ms | 303 → 303 |

Both inside harness noise. Two secondary findings worth keeping:

* **A minor fault is worth ~1.5 µs here, so the predicted −19 faults ≈ −0.03 ms,
  not −0.41 ms.** Fault count is not the lever it was assumed to be.
* `normalise`'s 0.41 M ns is *compute* (per-byte peek/compare/poke), not paging.

K1 would pay off for a source with no `->`, which is why it is documented rather
than thrown away — but on this benchmark it is a no-op plus 1 KB of source.

## 2. K2 — inlining `w1`/`w4` at every call site: **−0.32 ms on a fixed input, +2.35 ms on the self-build**

The mechanical rewrite was done properly with a balanced-paren + comment-aware
script: 493 `w1(` and 52 `w4(` sites (including the three assignment forms
`sd:` / `jp1:` / `sk:`) expanded to

```
poke_byte(code, clen, band(<arg>, 255))
clen: clen + 1
```

The `w1`/`w4` definitions themselves were left intact. Fixed point
`gen1 == gen2 == gen3 == 256e87c85f8ee196`. Then two different measurements:

| measurement | result |
|---|---|
| **(a) same input** — both binaries compile the same 78 KB `native_core.sov` | **−0.316 / −0.096 ms** (minflt 302 → 303) |
| **(b) self-build** — each binary compiles *its own* source (78 KB vs 103 KB) | **+2.268 / +2.350 ms** (minflt 302 → 364) |
| control `/bin/true` vs `/bin/true` | −0.004 ms |

So the call overhead the item targets is real and worth ~0.1–0.3 ms — and the
inlining *destroys* it, because the rewrite grows the source by 33 % and **this
benchmark times the compiler compiling the compiler**. The compiled program's
size is part of the workload.

## 3. The finding that reframes Stage K: **self-build time is linear in our own source size, ≈ 0.09 ms/KB**

The two rows above pin the exchange rate down from both directions:

* +25,349 source bytes (78 → 103 KB) ⇒ **+2.31 ms** ⇒ **≈ 91 µs per KB**.
* Inlining saved 545 calls per emitted program ⇒ −0.32 ms on a fixed input.

Which means:

1. **Any optimisation that grows the source must save ≥ 91 µs per KB added.**
   A single inlined statement (~50 bytes) must therefore save ~4.5 µs — far more
   than a `w1` call costs (~3 ns). *Every blanket inlining strategy is
   structurally unprofitable here*, no matter how hot the callee.
2. It also means the inverse is a lever: **removing 1 KB of real source is worth
   ~0.09 ms.** Comments are cheap (they are dropped in `normalise`, so they cost
   only the read pass), but dead code and redundant helpers are not.
3. And it bounds the micro-optimisation path as a whole: closing 1.394 ms by
   inlining requires ~15 KB *less* source, or a ~35 % cut in per-byte compile
   cost. Neither is reachable with the call-overhead techniques in this stage.

## 4. K2′, the size-neutral variant: inlined `is_wordc` at its 4 hot sites — **inside noise**

To test whether the call-overhead win survives when the size tax is removed,
`is_wordc` was inlined by hand at `word_len`, `kw_is`, `fold_mem` and the
`primary` word path (its 4 hottest callers; `is_sp`'s four sites are all cold —
`expand`, `skip_at`, `rep_count`). Cost: **+881 bytes** (+1.1 %). Fixed point
`bb063567c9178b72`, smoke green.

| round | delta_med (J → K2′) |
|---|---|
| 1 | −0.103 ms |
| 2 | −0.073 ms |
| 3 | −0.112 ms |
| 4 | +0.119 ms |

Mean ≈ −0.04 ms, spread ±0.12 ms: **not resolvable**, and the +881 bytes already
cost ~0.08 ms by §3's exchange rate, so the true effect is ≈ 0. Reverted.

## 5. Item 3 — caller-saved frameless leaves: not built; the design constraint is now exact

Stage J §3 rejected frameless leaves because pinning emitted `mov %rax,%rbx`
against a nop'd `push %rbx`. The `r8–r11` variant fixes the clobber, but it has
a hard ordering constraint that J2 never hit:

* **The frame decision must be made in `open_task`, before the first slot is
  emitted.** J1 decides its nops in `close_task` (after `loc_hi` is known), which
  is fine for retro-fitting `push`/`pop` *pairs* — but choosing `r8..r11` for
  slots 0–3 changes every `ld_lod` / `st_lod` / `st_slot` / `fold_mem_emit`
  encoding *inside* the body. That must be fixed up front.
* So it needs a **pre-pass that proves "no call" before emitting anything**:
  a task is a no-callee leaf iff its body contains no `(` and no `print` (the
  only paren-free call form). Scanning the body to its next column-0 line is one
  linear pass over the source — cheap, but it lands on the benchmark's cost side
  (§3), and it can only *prove* leaves for paren-free bodies.
* Result: the eligible set is `is_wordc`, `is_sp` — precisely the two tasks K2′
  already inlined by hand, at zero size cost. Item 3's ceiling is **~0.1 ms**
  (8 push/pop + `sub rsp` per call × ~44 k calls), and the encoding table needed
  for slots 0–3 is:

```
mov rax,r8  4C 89 C0     mov r8,rax  49 89 C0     mov r8,rdi  49 89 F8
mov rax,r9  4C 89 C8     mov r9,rax  49 89 C1     mov r9,rdi  49 89 F9
mov rax,r10 4C 89 D0     mov r10,rax 49 89 C2     mov r10,rdi 49 89 FA
mov rax,r11 4C 89 D8     mov r11,rax 49 89 D3     mov r11,rdi 49 89 FB
```

with `st_slot`'s `i is 5 → r9` path excluded (a no-save task must also have
≤ 4 params) and `print_int`/`print_str` excluded (they use r9/r11). Note the
frame itself must **stay** (`sub rsp` + `leave; ret`): slots ≥ 4 and every
staged-operand `push` still need the allocation, and J2's red-zone reasoning was
unsound for exactly that reason.

## 6. Gates

The shipping state is unchanged — `tools/fast/native_core.sov` was restored
byte-for-byte and re-verified, so the Stage J gate results stand:

| gate | result |
|---|---|
| workloads vs `ref-stageF-e326dc40` | 82/82 `{identical 0, executed 61, refusal 18, address 3, bad 0}` |
| semantics | 15/15 |
| ingestion | 12 verified (`duplicate_include_refusal` known-stale) |
| limits | 4,095 / 4,096 / 131,073 |
| fixed point | `gen2 == gen3 == gen4` |
| self-rebuild | byte-identical |

Each Stage K variant additionally reached `gen1 == gen2 == gen3` before timing:
K1 `01f9b0835a4180ea`, K2 `256e87c85f8ee196`, K2′ `bb063567c9178b72`.

## 7. Timing

Interleaved `posix_spawn` A/B, self-build framing, 2–4 alternating rounds each,
`/bin/true` control −0.004 ms:

| variant | delta vs Stage J (med) | verdict |
|---|---|---|
| K1 `needs_norm` | −0.008 / −0.025 ms | neutral (input has 333 `->`) |
| K2 `w1`/`w4` inline, same input | **−0.316 / −0.096 ms** | call win is real |
| K2 `w1`/`w4` inline, self-build | **+2.268 / +2.350 ms** | rejected (source +33 %) |
| K2′ `is_wordc` at 4 hot sites | −0.04 ms (spread ±0.12) | inside noise |

## 8. Promoted artefacts — unchanged

| artefact | size | sha256 |
|---|---|---|
| `compilers/linux/compiler` | 67,319 B | `330fecd38fbe22ad59e3102fe83d574f3692518de847d943688deff7f372ec44` |
| `tools/fast/native_core.sov` | 77,910 B | `963fce799996be5718fdfb05535407ea2830c3524a43ccb9a3845e31f480fa88` |
| `compilers/linux/compiler.sov` | 75,093 B | `5db7ba5c…` |
| `tools/fast/rt.sov` | 4,808 B | `1b9cc999…` |
| `sovren-final-promoted.tar.gz` | 65,909 B | `258221073417e8a8169cae3de34ed632b073ae3e8746aa24980a2dcd770e7416` |

## 9. What would actually close the 1.394 ms

Ranked by expected value per unit of risk, given §3:

1. **Shrink the source by ~10–15 KB of real code** (0.9–1.4 ms by §3). The
   achievable version is not deleting features but factoring: the emitter has
   long runs of `mov_imm`/`w1`/`w4` sequences that repeat byte-for-byte per
   instruction class, and those runs can move into table-driven helpers that are
   *smaller* than the sequences they replace. This is the only single change with
   the right order of magnitude.
2. **Cut per-byte compile cost** (needs a profiler, not the phase split): 2.41 M ns
   for ~60 KB of normalised text is ~40 ns/byte, ~5× `sa`'s rate. The statement
   dispatcher already has first-byte guards, so the residue is in `expr_lvl`
   (40 k calls) and the identifier hash path (`loc_hash`/`loc_find`, ~3.9 k each).
3. **Fault count**: 300 vs `sa`'s 201 — worth ~0.15 ms at 1.5 µs/fault, not
   0.4 ms. Less attractive than previously assumed.
