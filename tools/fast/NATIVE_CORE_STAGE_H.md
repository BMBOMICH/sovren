# Stage H — dense local hash landed (−81 faults); register pinning audited, not landed

Date: 2026-11-14. Promoted: **`a73e9973…`, 61,120 B**, `82/82` workloads against
`tools/fast/evidence/ref-stageF-e326dc40` (**64 byte-identical images** + 18
matching refusals), `15/15` semantics, `131,073` locals, `gen1 == gen2 == gen3`,
disk 69 MB.

## 1. Root cause of the 4,095-locals failure (two bugs, not one)

The Stage G regression had **two** independent causes:

**(a) Probe-limit mismatch.** `loc_new` probes unbounded (`as long as 1 = 1`)
while `loc_find` gave up after **16 probes**. In open addressing the lookup is
only correct if it can walk as far as the insertion could have walked. At the
Stage F load (262,144 buckets, ~0.002) that never mattered; at any dense load it
does — and the failure probability per insert is roughly `load^16`, which at
load 0.25 is ~1 % ⇒ ~40 of 4,095 locals unfindable, each reported as an unknown
name (`bad 47`).

Isolated experimentally: forcing `lmsk = 4095` (load ≈ 1.0) fails *even with a
4,096-probe lookup bound*, because chains then exceed any bound — so **both** a
low load *and* a matching probe bound are required.

**(b) `id_hash` wrote outside its region.** The symbol hash masked to
1,048,575 buckets × 32 B = **33.5 MB**, while `SYMS_AT` is an 8 MB region that
ends at `INPUT_AT` (33,554,432). A symbol hashing past bucket 262,143 lands in
the source buffer. Now masked to 262,143 (8 MB) — same region, no behaviour
change, latent corruption gone.

## 2. The landed fix

* `lmsk` replaces the constant `262143` at all three sites (`loc_hash`, the
  `loc_find` probe, the `loc_new` probe);
* `lmsk` is derived once per compile from the source length:
  `next_pow2(slen/6)`, clamped to `[4096, 262144]`. At the typical 13 bytes per
  local this is a load of ~0.4, i.e. the table is 512 KB for the 70 KB self
  source instead of 8 MB;
* the lookup bound is raised 16 → **256 probes**, which is above any cluster
  this load can produce (`0.79^256 ≈ 10^-26` even at the worst ratio the sizing
  allows), and it is a *bounded* loop, so it cannot hang;
* `loc_find` still stops at the first generation-mismatched bucket, exactly like
  `loc_new`, so the two agree by construction.

**Rejected on purpose:** `slen/10` measured better (260 faults, −0.19 ms) but
allows a bucket count *below* the local count for a dense source (~5 B/local),
which makes `loc_new`'s unbounded loop spin forever. The user's standing rule is
no hangs, and 49 faults are not worth that risk.

## 3. Result

| metric | Stage F (ref) | **Stage H** |
|---|---|---|
| minor faults / run | 390 | **309** (−81) |
| self-build, min / median | 3.84 / 4.44 ms | **3.71 / 3.90 ms** |
| interleaved A/B (41 pairs) | — | −0.01 ms median, −0.05 ms min |
| binary | 60,937 B | 61,120 B |
| workloads | 82/82 | **82/82** (64 byte-identical images) |
| `sa` (same host, interleaved) | 2.10 / 2.21 ms, 201 faults | 3.66 / 3.78 ms vs `sa` ⇒ `sa` still ahead by 1.58 ms |

The 64 byte-identical output images are the point: this change touches only the
compiler's own bookkeeping, so every generated binary is bit-for-bit what Stage F
produced.

## 4. Register-resident locals — attempted, reverted (with the seam map)

Implemented and built: four pinned slots in `rbx, r12, r13, r14` (pushed in the
task prologue, popped before `leave`), register forms in `ld_lod`/`st_lod`.
Simple programs were correct, then heavier ones diverged and finally **segfaulted**.
Cause: `ld_lod`/`st_lod` are not the only emitters of frame slots. Four seams
were found and patched one by one:

| seam | what it emits |
|---|---|
| `fold_mem_emit` | the Stage C imm/disp8 folding: `cmp/add/sub/and/or/xor/imul rax, [rbp-d]` |
| `store_param` | task parameters written straight from the ABI registers to `[rbp-d]` |
| `addr_name` | `lea rax, [rbp-d]` for a local's address |
| (fourth, unfound) | still segfaults on loop-bearing tests after the three fixes |

Shipping that would mean guessing about a fourth emitter, so it was reverted —
the workspace binary is the H1 build, and `cmp` against the pre-revert binary
confirms it. The mechanism is otherwise sound and cheap: one prologue push pair
per pinned register, one epilogue pop set (there is exactly one epilogue per
task, at `close_task`, and `return` jumps into it), and two- to three-byte
`mov rax, REG` forms.

**Next attempt should start by making the seams impossible to miss**: grep for
every `w4(` that takes a slot offset, or better, route *all* frame-slot
emission through `ld_lod`/`st_lod`/`addr_name` first (a pure refactor, verifiable
by byte-identical output images), and only then introduce the pinning.

## 5. Verification (final binary, `CONTROL=ref-stageF-e326dc40`)

| gate | result |
|---|---|
| `gen1 == gen2 == gen3` | **PASS** — 61,120 B, `a73e9973ad42f06f…` |
| workloads (82) | **82/82** — `{identical: 64, refusal: 18, bad: 0}` |
| semantics | **15/15** |
| ingestion | **11/12 + parity** (only the stale oracle-`rc`-1 assert; both lanes refuse) |
| large locals | **PASS** 4,095 / 4,096 / **131,073** |
| self-build consistency | promoted binary rebuilds byte-identically from source |

## 6. Receipt

| artefact | size | SHA-256 |
|---|---|---|
| `compilers/linux/compiler` (**promoted**) | 61,120 B | `a73e9973ad42f06f28eaea4080c12aaa116e56bcae6c1ef5d6b68df05677a162` |
| `compilers/linux/compiler.sov` | 75,093 B | `5db7ba5c8637569ca988ee0283f3d57c0537b83120294b3fdd91148762ad84ae` |
| `tools/fast/native_core.sov` | 70,285 B | `39fab2e012483c86d603d7323e2c70bef12d07f60255f049f31a3d2e96edef4f` |
| `tools/fast/rt.sov` | 4,808 B | `1b9cc999c5b5758ba131655188d92231390b5b6d7e70950c09413c05b9667fc3` |
| reference (Stage F, frozen) | 60,937 B | `e326dc400a6085fb2d5f6ea332fca2dd781a2187ebd599dc2d0169918d16f29c` |

Bundles: `~/sovren/sovren-final-promoted.tar.gz` and
`/tmp/sovren-final-promoted.tar.gz` (identical).

## 7. Where the remaining time is

Still `compile_src` (~2.4 ms of ~3.8 ms) and it is still ~200 K leaf calls.
This stage proved the *fault* half is now mostly harvested: 309 faults remain,
of which ~78 are the irreducible process/ELF baseline and the rest are the
source/normalised/output buffers (3 × ~19 pages) plus code/data pages. The next
real lever is the register work in §4, and after that `normalise`+`expand`
(0.98 ms combined) via the block-copy fast path that Stage G measured as free
once the hash was fixed.
