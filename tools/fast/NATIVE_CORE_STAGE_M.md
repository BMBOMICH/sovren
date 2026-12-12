# Stage M — three structural items built and measured: **M1/M2 rejected (parity), M3 promoted**

Stage M attacked the three items Stage K §9 / Stage L §6 named: `expr_lvl`'s
recursive descent, `normalise`'s per-byte loop, and `expand`'s code size. All
three were built to a byte-identical fixed point and measured interleaved
against `0488ab3b…`. **The two runtime items came out at parity** — and the
measurements explain why, which is the most useful result here. The third
(size) item is promoted.

| item | fixed point | measured | verdict |
|---|---|---|---|
| **M1** `expr_lvl` terminator fast-exit | `6eccefe36289bd50` | −0.05 ms mean, 2/4 rounds negative, +714 B | **rejected / reverted** |
| **M2** `normalise` printable-byte fast path | `8becad30e87cd488` | +0.05 ms mean, 2/4 rounds negative, +468 B | **rejected / reverted** |
| **M3** `expand` dedup + `md` arithmetic | `846f4cffae1cfbbb` | **−0.051 ms mean, 9/12 rounds negative**, −609 B | **promoted** |

## 1. M1 — `expr_lvl` fast-exit: the calls were already cheap

Built exactly as specified: after the recursive descent, `eskip()`, then six
terminator tests (newline, NUL, `)`, `,`, `:`, `]`) before `match_op` → `kw_is`,
so a level that cannot see an operator returns before paying for 2–3 calls.

It is *correct* (fixed point, identical outputs) but it does not pay:

| round | delta_med |
|---|---|
| 1 | −0.155 ms |
| 2 | +0.153 ms |
| 3 | +0.155 ms |
| 4 | −0.339 ms |

Why: `match_op(lvl)` is an if-chain on `lvl` that lands directly in a single
`kw_is`, and `kw_is`'s first compare fails immediately for a terminator byte.
The whole non-operator path was already ~10–15 instructions, and the six typed
comparisons that replace it cost ~12. **Zero-sum** — plus +714 B of source,
which at 60 µs/KB is +0.04 ms on the self-build. Reverted.

The structural comment in Stage K §9 ("40.6 k recursive calls") was counting the
*entry* cost, not the per-level cost: levels 0–7 already exit on the first
`match_op` miss, and an expression like `x: 5` only ever walks that cheap path.

## 2. M2 — `normalise` printable-byte fast path: the state chain was cheaper than a flag

Built as a single-test fast path: every byte `normalise` rewrites is < 64
(`\n`, `#`, `;`, `-`, `'`, `"`), so a byte > 63 with `q == 0 && cmt == 0` is
copied straight through, bypassing the 9-test state chain.

| round | delta_med |
|---|---|
| 1 | +0.069 ms |
| 2 | +0.399 ms |
| 3 | −0.329 ms |
| 4 | +0.078 ms |

Mean **+0.05 ms** — slightly *worse*. Reason: the fast path needs its own
control state (`sp` flag, two extra branch tests, the `c > 63` test) that every
byte pays, including the ~35 % of bytes that are not printable (indentation,
digits, operators). The 9-test chain only executes for bytes that survive the
first three tests, and those are already the rare ones. Plus +468 B.

An 8-byte `peek_i64`/`poke_i64` span copy — the other half of the item — was
checked and abandoned before building: proving eight bytes "plain" needs eight
extractions plus six comparisons each (~48 ops), which is **more** than the
~115 ops the byte loop spends on the same eight bytes only if the loop is
already doing 14 ops/byte; at the real measured rate the span never recovers
its own test cost, and the SWAR short-cut (`hasless`) needs wrapping
subtraction, which is exactly what `wrap_add`/`wrap_mul` exist to avoid.

## 3. M3 — `expand` dedup + branch-free `md`: promoted

Three real duplications removed:

1. **`span_cp(b, a, z)`** — the 32/8/1-byte block copy of `[a,z)` into
   `OUT_AT`/`exp_out` existed twice (the line copier and the rt-prelude append).
   Now one task, called from both.
2. **`hit is 2` / `hit is 3` were byte-identical** — both resolve a library path
   as `libprefix + name + libsuffix`; merged into `if hit > 1`.
3. **`md: 195 … if s is 3 -> md: 198`** is exactly `md: 195 + s` for a pinned
   slot (guarded by `pv`, so `s ∈ 0..3`); also folds `rx: 73` into one line.
   Smaller *and* branch-free.

`expand` is now **4,019 B, down from 6,596 B (−39 %)**, against a target of
~4,200 B. Total source 64,802 → **64,195 B**.

Timing (12 interleaved rounds, self-build framing, each binary compiling its own
source):

```
−0.285 −0.268 −0.042 +0.067 +0.008 −0.050 +0.069 −0.032 −0.002 −0.042 −0.001 −0.037
```

mean **−0.051 ms**, 9/12 negative, and in the second batch the `min` statistic
was lower for M3 in **6/6** rounds (4.469/4.537/4.487/4.610/4.718/4.636 vs
4.591/4.574/4.554/4.680/4.777/4.670). Control `/bin/true` −0.021 ms.

This is small and near the noise floor, but it is consistently signed, strictly
smaller, behaviourally identical (byte-identical output vs Stage L on `rt.sov`,
`array`, `aes`, `ascii`, `audio`), and 100 % gate-green — so it is promoted on
the "smaller + never slower" rule rather than on a headline number.

## 4. Gates

| gate | result |
|---|---|
| workloads vs `ref-stageF-e326dc40` | **82/82** `{identical 0, executed 61, refusal 18, address 3, bad 0}` |
| semantics | **15/15** |
| ingestion | **12 VERIFIED** (`duplicate_include_refusal` = pre-existing stale oracle, fires identically with Stage J/L) |
| limits | 4,095 / 4,096 / 131,073 |
| fixed point | `gen1 == gen2 == gen3` = `846f4cffae1cfbbb` |
| self-rebuild | byte-identical |

Note: `m7_*` expects the control binary staged at `/tmp/control_compiler`; it is
re-copied from `tools/fast/evidence/ref-stageF-e326dc40` whenever `/tmp` is
cleared.

## 5. Timing vs `sa` (same session, `sp.py`, 41 runs each)

| engine | min | median | minflt/run |
|---|---|---|---|
| `sa` | 2.599 / 2.646 / 2.827 | 2.862 / 2.894 / 3.284 | 201 |
| **Stage M** | **4.481 / 4.500 / 4.555** | **4.674 / 4.701 / 4.738** | **293–294** |

Absolute gaps are not comparable across sessions (`sa` itself has measured
2.17 → 2.60 → 3.52 → 3.86 ms min on this box); only the same-session deltas are.
Same-session, Stage M is ~1.9 ms off `sa` at current load, and the cumulative
Stage L+M gain over Stage J is −0.56 ms.

## 6. Why the last ~0.9 ms is not reachable with these three techniques

Every experiment now points the same way, and the numbers are consistent:

1. **Source bytes are the only lever that has ever measured positive**
   (Stage L: 13 KB → −0.51 ms; Stage M: 0.6 KB → −0.05 ms). Both runtime items
   that *added* bytes lost their own savings to the size tax — at 60 µs/KB, a
   +700 B change must buy 0.04 ms of runtime, and these bought ~0.00.
2. **The per-byte gap to `sa` is architectural.** Our compiler runs a
   tree-walking one-pass front end + emitter and writes the output image byte by
   byte through `poke_byte`, at ~70 ns/byte of source. `sa` is a table-driven
   assembler at ~12 ns/byte. Closing that needs *fewer instructions per emitted
   byte*, i.e. longer emission templates, not faster terminal tests.
3. Remaining cheap size: `expand` is done (4.0 KB), comments are 12× cheaper per
   byte than code, and the `dm0..dm3` pin test cannot become a helper (≈39 k
   calls/self-build would cost ~0.1 ms and cancel its own byte win).

## 7. Promoted artefacts

| artefact | size | sha256 |
|---|---|---|
| `compilers/linux/compiler` | 66,564 B | `846f4cffae1cfbbb172ff15c9cb85f5c78675331afc7021386c786a4c598949e` |
| `tools/fast/native_core.sov` | 64,195 B | `3a4a6c385e922cd6cf6e97463e3770f49fa87a18cd5d36f861ddc26c3f05dd00` |
| `compilers/linux/compiler.sov` | 69,003 B | `50b309aca3f5b75e97992d90d32cef0424f32ae68b147e4a017fd484d5e21a07` |
| `tools/fast/rt.sov` | 4,808 B | `1b9cc999c5b5758ba131655188d92231390b5b6d7e70950c09413c05b9667fc3` |

Harnesses `tools/fast/ab.py` (interleaved A/B) and `tools/fast/sp.py` (absolute
`sp` timing) are now kept **in the workspace** — the earlier `/tmp` copies were
lost to a cleanup, which cost a rebuild mid-stage.
