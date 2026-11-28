# Stage F — 81/82 parity (`security` + `fpbattery` closed)

Date: 2026-11-14. Promoted: **81/82 workloads** (was 79/82). Seed
`4a2861c3…` untouched at `/tmp/compiler_seed_backup`.

## 1. `fpbattery` — call-site capacity bug, not a library collision

The Stage D diagnosis ("`use f64` + `use num` collide") was wrong. The two
libraries compile together fine; the real blocker was a **silent capacity cap in
`call_task`**: `if cf_n < 2000` dropped every call site beyond the 2000th, and
once the array filled the unresolved calls never got patched. `fpbattery.sov`
splices both libraries, whose internal calls share that budget, so its 1312
statements blew the cap (bisected to prefix 838).

Fix: relocated the three call-site arrays into free arena space and raised the
cap 4×:

| array | was | now |
|---|---|---|
| `CF_POS` | 16,881,664 (2048 slots) | 17,408,000 (8192) |
| `CF_ID` | 16,898,048 (2048) | 17,472,000 (8192) |
| `CF_ARGC` | 16,969,984 (2048) | 17,536,000 (8192) |
| cap test | `cf_n < 2000` | `cf_n < 8192` |

Result: fast compile rc 0 (was 2), and the run is **byte-identical to the seed**
for the whole printed prefix — both binaries then time out (rc 124) at the same
point, which is the seed's own behaviour and therefore the parity target.

## 2. `security` — the seed compiles only *reachable* tasks

Probing showed `heap_ptr`/`heap_end`/`rt_heap` are **not** builtins (the seed
refuses them standalone), yet `library/secret.sov` compiles: its dead tasks
(`secret_noswap`, `secret_harden`, `secret_die`) reference them. Three probes
settled it:

| probe | seed |
|---|---|
| uncalled task with an unknown name | **rc 0** |
| uncalled task calling another uncalled task with an unknown name | **rc 0** |
| *reachable* task with an unknown name | rc 2 |

So the oracle does **dead-code elimination and only resolves names in tasks
reachable from the entry point**. Implemented faithfully, with zero cost on the
normal path:

* `call_task` now also records the **caller** (`CF_FROM`, 17,600,000);
* unknown names no longer fail immediately: `store_name`, `load_name` and the
  unknown-callee branch of `resolve_calls` record the *containing task* as
  poisoned (`PSN`, 17,684,992) and emit a 0 placeholder (top-level code still
  fails at once, as before);
* after entry resolution, **only if something was poisoned**, `mark_reach()`
  floods the call graph from the entry task (`REACH` bitmap, 17,668,608) and any
  poisoned task that turns out reachable sets `bad: 47`.

`security.sov` now compiles and prints **`1 1 0 1 0 0`**, identical to the seed,
and the two probe cases still resolve exactly like the oracle (reachable →
rc 2, dead → rc 0). `heap_ptr`/`heap_end` never needed exposing: this was
reachability, not heap geometry.

## 3. `normalise` fusion — evaluated, **not landed** (with reason)

The fusion was analysed before writing it, and the premise does not hold. Every
write in `expand` is a **32-byte block copy** (four `poke_i64`), while
`normalise` is a per-byte state machine. Fusing it means routing every byte
through an `nput` transform, which in this compiler is a *real task call*
(`peek_byte`/`poke_byte` are inline builtins, user tasks are not) — so the
66 KB of block copies degrade to ~66 K function calls, far outweighing the one
input traversal the fusion removes. The Stage D estimate (−0.36 ms) came from
*skipping* normalise, not fusing it; the transform work itself is unavoidable.

What did land, safely: the destination base for the per-byte loop is hoisted
out of `normalise`/`pad_to` (`nrm`), removing a global load + add per byte.
Measured interleaved: **−0.03 ms** (neutral, as expected).

The real speed lever remains the parser call chain (~2.1 ms of ~3.5 ms), which
needs `nput`-style helpers *inlined* at each call site rather than fused.

## 4. Verification (all after promotion, `CONTROL=/tmp/compiler_seed_backup`)

| gate | result |
|---|---|
| `gen1 == gen2 == gen3` | **PASS** — 60,937 B, `e326dc400a6085fb…` |
| workloads (82) | **81/82** — `{'executed': 59, 'refusal': 18, 'address': 4, 'bad': 1}` (only `fuzz_run`) |
| semantics | **PASS 15/15** |
| ingestion | **11/12 + parity** (only the stale oracle-`rc`-assert on `duplicate_include_refusal`; both refuse) |
| large locals | **PASS** 131,073 |
| promoted self-build | byte-identical to the source in the workspace |
| disk | **69 MB** |

## 5. Timing — interleaved A/B, `/bin/true` control 1.09 ms median

| comparison | min | median | delta |
|---|---|---|---|
| previous promotion (`14feef37…`) | 3.51 | 3.88 | — |
| **this promotion** (`e326dc40…`) | 3.53 | 3.85 | **−0.03 ms** |
| `sa` (assembles 298 KB) | 1.99 | 2.44 | −1.54 ms vs compiler |

Minor faults/run: **388** (was 385; the reachability bitmap and poison list add
three pages, touched only on the poisoned path).

## 6. Promotion receipt

| artefact | size | SHA-256 |
|---|---|---|
| `compilers/linux/compiler` | 60,937 B | `e326dc400a6085fb2d5f6ea332fca2dd781a2187ebd599dc2d0169918d16f29c` |
| `compilers/linux/compiler.sov` | 74,964 B | `8a1c55e1250dad7b4043d5b1e22968b4853951b223d945f3aab99a9965fcdad1` |
| `tools/fast/native_core.sov` | 70,156 B | `ddde9e279c383fb726504c7375e4fe8364c25f8f9e7c6e3cd612d2cd87bcc53f` |
| `tools/fast/rt.sov` | 4,808 B | `1b9cc999c5b5758ba131655188d92231390b5b6d7e70950c09413c05b9667fc3` |
| seed (oracle, unmodified) | 320,304 B | `4a2861c3502b18a10a4dd44f2fa69701` |

Bundle: `/tmp/sovren-final-promoted.tar.gz` — `compilers/linux/compiler`,
`compilers/linux/compiler.sov`, `tools/fast/native_core.sov`,
`tools/fast/rt.sov`, `tools/fast/m7_workloads_local.py`,
`tools/fast/NATIVE_CORE_STAGE_E.md`, `tools/fast/NATIVE_CORE_STAGE_F.md`.

## 7. What is left

1. `fuzz_run` — random codegen-byte fuzzer; it prints `MISMATCH` on the seed
   itself, so parity is undefined until the oracle is fixed.
2. Speed: inline the parser leaf helpers (`eskip`, `loc_find`, `nput`) at their
   call sites — that is the ~2.1 ms, and it is the only lever with real upside.
3. Consider raising `cf_n` further only if a workload needs it; 8192 call sites
   covers `fpbattery` (≈3.4 K) with room to spare.
