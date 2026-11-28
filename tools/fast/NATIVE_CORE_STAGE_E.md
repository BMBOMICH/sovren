# Stage E — 79/82 parity, `wipe` statement, root-entry rule

Date: 2026-11-14. Promoted: **79/82 workloads** (was 77/82), speed neutral.
Seed `4a2861c3…` preserved at `/tmp/compiler_seed_backup`; Stage C checkpoint
still at `/tmp/sovren-stageC-2.8ms.tar.gz`.

## 1. Root-file entry rule (`x86ins`, `x86raw` → **79/82**)

The seed's entry rule turned out to be subtler than "first task of the main
file": the ingestion oracle showed a case where an **`include`d** file's task is
entered (exit code 41 = the included `answer` task), while `use`d **library**
bodies are *deferred* behind the root file. Implemented accordingly:

* the expander records when a `use` splice has happened (`saw_use`), and once
  that is true it emits a 3-byte marker `#~` before the root file's first
  task-looking line (`name ...:`/`name:` at column 0 — a global `X: 5` is
  correctly rejected because its `:` is followed by a value and not preceded by
  a space);
* the parser turns the marker into `entry_next`, so `open_task` records
  `root_entry`;
* at the end: `main` wins, else `root_entry`, else the old `first_task`.

Verified: `x86ins` and `x86raw` now run to exit 0 exactly like the seed
(previously 247 = EBADF from entering `file_open_read`), the `use bit64 +
entry:` case prints `42` as the seed does, `include`-first-task still matches,
and `start:`-only files (hello2) are unchanged.

## 2. `wipe <expr>` statement (partial — `security` still blocked)

Probing showed `wipe` is a **statement** the seed accepts (`wipe s` inside a
task, rc 0), and that the seed refuses any *later* use of the wiped variable.
Implemented `st_wipe`: it evaluates the operand and emits a zeroing loop

```
xor ecx, ecx ; cmp byte [rax+rcx], 0 ; je done ; mov byte [rax+rcx], 0 ;
inc rcx ; jmp cmp ; done:
```

`library/secret.sov` then advanced past `secret_wipe` and stopped at
`secret_noswap`, which reads the seed's **runtime-internal globals `heap_ptr`
and `heap_end`** — allocator state a prelude-based core does not expose. That is
a different class of work (exposing the seed's heap layout), so `security`
remains at `rc 2`. `fpbattery` remains diagnosed-but-unfixed (see Stage D §3);
`fuzz_run` remains out of scope (it prints `MISMATCH` on the seed itself).

## 3. Verification (all re-run after promotion, `CONTROL=/tmp/compiler_seed_backup`)

| gate | result |
|---|---|
| `gen1 == gen2 == gen3` | **PASS** — 59,381 B, `14feef3706f40084…`, both `cmp` pairs clean |
| workloads (82) | **79/82** — `{'executed': 57, 'refusal': 18, 'address': 4, 'bad': 3}` |
| semantics | **PASS 15/15** |
| ingestion | **11/12 + parity** (only the stale `oracle['rc']==1` assert on `duplicate_include_refusal`; the previously failing `root_entry` variant now matches) |
| large locals | **PASS** 131,073 |
| disk | **69 MB** |

Remaining 3: `security` (seed heap globals), `fpbattery` (un-isolated blocker,
seed itself times out), `fuzz_run` (codegen-byte fuzzer).

## 4. Timing — interleaved A/B (host is loaded; `/bin/true` control = 1.12 ms
median vs 0.92 ms at Stage C, i.e. ~20 % slower machine)

| comparison | min | median | delta |
|---|---|---|---|
| promoted before this stage (`53ac39ac…`) | 3.34 | 3.96 | — |
| **promoted now** (`14feef37…`) | 3.60 | 4.01 | **+0.05 ms (neutral)** |
| `sa` (assembles 298 KB) | 2.30 | 2.74 | −1.44 ms vs compiler |

Minor page faults/run: **375** (was 365 — the marker scan and `wipe` codegen add
a few pages). No speed work landed this stage: the `normalise` fusion attempts
still fail to compile inside the budget, and the `has_sov` dispatch measured
neutral in Stage D. Promotion was therefore made on **parity (+2 workloads)**,
not on speed — on a quiet host the Stage C figure of 2.864/2.995 ms remains the
reference for this binary family (identical hot paths plus one extra scan).

## 5. Promotion receipt

| artefact | size | SHA-256 (first 32 hex) |
|---|---|---|
| `compilers/linux/compiler` (**promoted**) | 59,381 B | `14feef3706f40084b56ec814c55fc168` |
| `compilers/linux/compiler.sov` | 73,076 B | — |
| `tools/fast/native_core.sov` | 68,268 B | `06ac33dbfc6e041d84f94fc459bec222` |
| `tools/fast/rt.sov` | 4,808 B | `1b9cc999c5b5758ba131655188d92231` |
| `/tmp/compiler_seed_backup` (oracle) | 320,304 B | `4a2861c3502b18a10a4dd44f2fa69701` |
| `/tmp/sovren-stageC-2.8ms.tar.gz` (checkpoint) | 47,152 B | — |
| `/tmp/sovren-final-promoted.tar.gz` (this stage) | 48,320 B | — |

The promoted binary self-builds byte-identically to the source in the workspace
(`cmp` verified), and all gates above were run with it as `FAST_ENGINE`.

## 6. Next steps

1. **`security`**: expose `heap_ptr`/`heap_end` (the seed's allocator head
   globals) in the prelude, then `secret_noswap` and the rest of `secret.sov`
   should compile → 80/82.
2. **`fpbattery`**: bisect `use f64` + `use num` with the prefix-block bisector;
   remember the seed's own run times out (rc 124), so the expected behaviour
   includes that timeout.
3. **Speed**: fuse `normalise` into `expand` (−0.36 ms, −17 faults) — needs the
   re-indent done as a careful manual edit rather than a scripted transform.
