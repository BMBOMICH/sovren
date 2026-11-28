# Stage L — source-size compaction: 77,910 → 64,802 B (−16.8 %) ⇒ **−0.51 ms** self-build, minflt 302 → 293

Stage K established that self-build time is linear in the compiler's **own source
size** — ≈ 60–91 µs per KB, measured by *adding* 25 KB of real code. Stage L
tests the inverse direction: delete bytes from `native_core.sov` without losing
a feature, and see the time come off. It does, at **48–67 µs/KB** — the same
exchange rate, now measured going down.

**Promoted.** `gen1 == gen2 == gen3`, 82/82 workloads `bad 0`, 15/15 semantics,
4,095/4,096/131,073 locals, 12 ingestion VERIFIED, byte-identical self-rebuild.

| artefact | Stage J | Stage L |
|---|---|---|
| `tools/fast/native_core.sov` | 77,910 B | **64,802 B** (−13,108 B, −16.8 %) |
| `compilers/linux/compiler` | 67,319 B `330fecd3…` | **67,130 B `0488ab3b…`** |
| `compilers/linux/compiler.sov` | 75,093 B | **69,610 B `a3391550…`** |
| minor faults / run | 302–303 | **293–294** |
| self-build A/B vs Stage J | — | **−0.51 ms mean** (6/6 rounds negative) |

## 1. Where the bytes actually were

A survey first, because the answer was not where Stage K expected:

| pool | bytes | share |
|---|---|---|
| **leading indentation** (all multiples of 4) | 18,164 | 23 % |
| comments | 7,498 | 10 % |
| standalone `w1(...)` lines | 10,684 | 14 % |
| blank lines | 162 | — |

The largest task is `expand` at 6,654 B (8.5 %) — which the J3 fast path **never
calls** for a directive-free root, so it is pure parse cost on this benchmark.
Top 25 tasks = 41,155 B (53 %).

Adjacent `w1`/`w4` runs: 154 runs covering 542 lines (mean 3.5, max 21).

## 2. What was done

**(a) Flat multi-byte emitters — `w2`, `w3`, `w4b`, `w6b` (+892 B of helpers).**
Each is written flat (poke/clen pairs, no nesting) so a packed call is cheaper
than the calls it replaces, not just smaller. A comment- and paren-aware packer
collapsed 542 emit lines into 128 calls (+14 `w6b`, 88 `w3`, 38 `w2`, 66 lone
`w1`) — **−4,908 B**, and *fewer call frames* per emitted program at runtime.

**(b) Indentation step 4 → 2 spaces — −9,082 B.** The parser only ever uses
*relative* depth; the sole indent arithmetic in the tree is `normalise`'s `->`
continuation rule (`ind + 4`, line 802), which stays valid at any step size.
This is the single biggest cut and it is provably semantics-neutral: the
compiler built from the 2-space source is **byte-identical** to the one built
from the 4-space source (`0488ab3b39e9061d`), and a 2-space source compiles to
the same output bytes as Stage J on `rt.sov`, `array.sov`, `aes.sov`, `ascii.sov`.

**(c) Single-statement `if` bodies → `->` inline form — −107 B** (25 sites; the
source was already mostly using the inline form, so little was left).

Comments were **kept** — see §4.

## 3. Timing

Interleaved `posix_spawn`, self-build framing (each binary compiles *its own*
source: A 77,910 B, B 64,802 B), 6 alternating rounds:

| round | delta_med | minflt A → B |
|---|---|---|
| 1 | −0.661 ms | 302 → 294 |
| 2 | −0.561 ms | 302 → 293 |
| 3 | −0.367 ms | 303 → 293 |
| 4 | −0.622 ms | 302 → 294 |
| 5 | −0.163 ms | 302 → 293 |
| 6 | −0.662 ms | 303 → 293 |

**Mean −0.51 ms**, worst-case round still negative, control `/bin/true` −0.004 ms.
Faults −9: a 13 KB smaller source touches ~9 fewer pages (INPUT_AT + NORM_AT).

`sp.py`, this session, alternating (absolute ms — note `sa` itself measures
3.5–3.9 min here vs 2.17 in the session that produced the 1.394 ms figure, so
**only same-session deltas are comparable**, not cross-session absolutes):

| engine | min | median | minflt |
|---|---|---|---|
| `sa` | 3.521–3.856 | 3.694–4.144 | 201 |
| **Stage L** | **5.882–6.224** | **6.585–6.693** | **294** |
| Stage J | 6.547–6.858 | 7.082–7.317 | 302–303 |

## 4. Why comments were not deleted, despite being 10 % of the file

Comments are **~12× cheaper per byte** than code: they are stripped by
`normalise` before `lint`/`compile_src` ever see them, so they cost only the
read pass (~5 ns/B) rather than the ~60 µs/KB of code. Deleting all 7,498 B of
documentation would have hit the byte target and bought **≈0.04 ms** — a bad
trade. The byte target was therefore pursued through code and indentation only.

## 5. Gates

| gate | result |
|---|---|
| workloads vs `ref-stageF-e326dc40` | **82/82** `{identical 0, executed 61, refusal 18, address 3, bad 0}` |
| semantics | **15/15** |
| ingestion | **12 VERIFIED** (`duplicate_include_refusal`: stale oracle — the same `AssertionError` fires with the *Stage J* binary, pre-existing) |
| limits | 4,095 / 4,096 / 131,073 |
| fixed point | `gen1 == gen2 == gen3` = `0488ab3b39e9061d` |
| self-rebuild | byte-identical |

## 6. Where the remaining gap is

Stage L took the self-build from 77,910 → 64,802 B for −0.51 ms; the byte target
of 58–62 KB needs another 3–7 KB of **code**, and closing the whole `sa` gap
would need ~13 KB more (≈ −0.8 ms at 60 µs/KB). The measured facts bound the
routes:

* **Code bytes are the expensive ones** (60 µs/KB). Another 3–7 KB = −0.2…−0.4 ms,
  reachable by factoring `expand` (6.6 KB, biggest single task) and the 5 copies
  of the `dm0..dm3` pin test — but only if they *shrink* rather than add helper
  calls, since a new helper costs ~10 instructions per call site at runtime.
* **`pin(s)` must not become a helper**: it is called ~39 k times per self-build,
  so a call there would cost ~0.1 ms and cancel the byte win.
* **Arithmetic collapses are the only free lunch**: e.g. the 4-line
  `md: 195 … if s is 3 -> md: 198` chain is exactly `md: 195 + s`, smaller *and*
  branch-free. Remaining candidates of this shape are worth ~1–2 KB total.
* Faults are now 293 vs `sa`'s 201 — ~0.14 ms of headroom, matching the earlier
  revised estimate of 1.5 µs/fault.

## 7. Promoted artefacts

| artefact | size | sha256 |
|---|---|---|
| `compilers/linux/compiler` | 67,130 B | `0488ab3b39e9061d…` (full below) |
| `tools/fast/native_core.sov` | 64,802 B | `0d655d67af388129…` |
| `compilers/linux/compiler.sov` | 69,610 B | `a33915501830c790…` |
| `tools/fast/rt.sov` | 4,808 B | `1b9cc999c5b5758b…` |

Full hashes are recorded in the session report; the tarball is rebuilt with
`NATIVE_CORE_STAGE_K.md` and `NATIVE_CORE_STAGE_L.md` added.
