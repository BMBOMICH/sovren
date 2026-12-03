# Final completion evidence

Recorded clean-commit master: **56 PASS / 1 FAIL / 0 UNVERIFIED** in **201.06 s**
on `agent/full-completion`, revision
`cdb59c5a020e7b6e3e88e66eb44f940c14385924`, provenance `dirty=[]`.
The single failure is **E4**: **30.478 ms** against the absolute 30 ms copy
ceiling, with all **540,818** page-boundary and forward-overlap cases passing.
No failing row is waived or relabeled. This is **not** a release qualification.

Exact command:

```sh
mkdir -p /dev/shm/sov-mg
TMPDIR=/dev/shm/sov-mg taskset -c 0-7 python3 -B tools/fast/master_gate.py \
--json evidence/final-completion/master-final.json
```

Run from the ext4 checkout `/root/sov-verify`; the same tree is the Windows
worktree at the same revision. The deterministic builder is
`python3 -B tools/final_manifest.py --check`; source, native, registry and lock
identities are in `manifest.json` and `tool-versions.json`.

## Recorded master rows

- `lock`: 60 artifacts match the pinned lock.
- `fixed-point`: core AND backend shipped == gen1 == gen2 == gen3 on x86-64 and
  ARM64 QEMU; 39 target packs, CLI and sealed-execution negative controls.
- `driver-runtime`: ordinary policy retained; four exhaustive loader-policy
  oracles; unprivileged 1 MiB launch and refusal/exit controls.
- `conformance`: x86-64 58/58 and ARM64 58/58 under QEMU; corpus plus five
  Wave 2 modules.
- `retained-corpus`: 82/82 pinned image/stdout workloads, 7 retained legacy
  refusals; locals 4095/4096/131073 compiled and executed.
- `language-fleet`: 39-target certificate inventory; 41 packs, 39/39 dispatch.
- `no-cache-policy`: 51 reviewed constructs unchanged; no sidecar cache.
- `compiler.noopt`: agrees on behaviour; fnv 104,595 B -> 43,719 B; T_noopt
  68.17 ms vs T_opt 55.28 ms self-compile.
- `T1`: 34.048 MB/s (54.108 ms), above the 30 MB/s floor.
- `E1`: 4.189 ms, below the 5.15 ms ceiling, 4,240 integer-range cases.
- `E4`: 30.478 ms, above 30 ms; guarded correctness cases all pass.

## Post-commit verification repeat

A clean full master repeated on `7df0d83` (whose tree differs from `cdb59c5`
only in documentation and evidence) reproduced **56 PASS / 1 FAIL / 0
UNVERIFIED** in **197.6 s**: E1 3.944 ms, T1 33.829 MB/s (54.458 ms), E4
31.030 ms, everything else PASS. Receipts: `master-head.json` and
`master-head.log`.

## E4 measurement history

E4 is the 8 MiB x32 copy lane at a host memory-bandwidth limit. Standalone runs
passed at **29.878/29.886 ms**; four fresh clean-commit full runs measured
**30.478, 30.736 and 31.082 ms** (and an earlier accepted master repeat at
36.716 ms). A 1 KiB-block AVX2 variant was assembled, emitted, rebuilt through
both self-host chains, and measured: **8.954 ms on the 64 MiB x1 lane**
(down from 9.863 ms) but **30.30-30.98 ms on the 8 MiB x32 lane**. It did not
move the failing lane, so it was reverted; no delivered byte or lock identity
changed. The shipped tree is the measured `cdb59c5` compiler. No failing row is
waived.

Three earlier master receipts remain as historical evidence:
`master-accepted.json/.log` (211.11 s, 56/1, E4 36.716 ms),
`master-repeat-canary-e4.json` and `master-repeat-e1-e4.json` (both 55/2).
`master-99be9d6.json/.log` and the `fast-verify-*.log` files retain the
earlier driver-split qualifications. The old accepted 56/1 manifest named
`d2a043b`; the current receipt is the later clean `cdb59c5` run.

## Standalone runs (code-identical revision c5ba112)

- `t1-*.json`: three of three pass, 30.556-32.765 MB/s (56.037-60.088 ms).
- `e1-array-sum-*.json`: three standalone failures, 5.768-6.029 ms. The
  recorded master passes at 4.189 ms; E1 is load-sensitive.
- `e4-copy-*.json`: one of five passed at 29.878 ms; the other four are
  32.023-37.123 ms. All guarded cases pass.
- `e1-unsigned-division-*.json`: 3/3 mathematical proof runs, 656,570 range
  cases and 4,240 execution cases each.

## Build changes recorded

Seven generators write `.text` to a temporary file before reading it; the host
`objcopy -O binary --only-section=.text ... /dev/stdout` path returns zero
bytes. Driver packs, ARM64 core/backend, corpus pins, language ledger, release
roles and the timing lock were regenerated deterministically. The root legacy
`runtime.sov` was removed; production runtime is `tools/fast/rt.sov`, used by
snapshot and no-cache review. Full backend chains remain exact for x86-64 and
ARM64.

## Scope caveats

Twenty fast optimizer-marker checks remain red and are not counted here. The
complete cold sweep was **not** run to completion, so `complete_sweep` and
`pass_all` are false; the historical baseline remains 1,548 PASS / 155 FAIL of
1,703 attempted. ARM64 execution is QEMU emulation, not native throughput.
Hash identity is not independent security certification. No tag, release,
signing, attestation or publication was performed.
