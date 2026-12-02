# Final completion evidence

Accepted clean-commit master: **56 PASS / 1 FAIL / 0 UNVERIFIED** in 211.11 s
on `agent/full-completion`, revision
`d2a043bb842231b2bc56ef8df640f7610bcd10cf`, provenance `dirty=[]`.
Only **E4** fails: 36.716 ms against the absolute 30 ms copy ceiling, with all
540,818 page-boundary and forward-overlap cases passing. No failing row is
waived or relabeled. This is **not** a release qualification.

Exact command:

```sh
TMPDIR=/dev/shm taskset -c 0-7 python3 -B tools/fast/master_gate.py \
  --json evidence/final-completion/master-accepted.json
```

The deterministic builder is `tools/final_manifest.py --check`; source, native,
registry and lock identities are in `manifest.json` and `tool-versions.json`.

## Accepted master rows

- `conformance`: x86-64 58/58 and ARM64 58/58 under QEMU; corpus plus five Wave 2 modules.
- `retained-corpus`: 82/82 pinned image/stdout workloads, 7 retained legacy refusals.
- `language-fleet`: 39-target certificate inventory.
- `no-cache-policy`: 51 reviewed constructs unchanged; no sidecar cache.
- `T1`: 33.913 MB/s (54.140 ms), above the 30 MB/s floor.
- `E1`: 5.093 ms, below the 5.15 ms ceiling, 4,240 integer-range cases.
- `E4`: 36.716 ms, above 30 ms; guarded correctness cases all pass.

Two later clean-commit repeats are retained in `master-repeat-canary-e4.json`
and `master-repeat-e1-e4.json`; both are 55/2. They show the four-core WSL
host timing and an intermittent ARM64 QEMU canary trap, not a code delta.

## Standalone runs (code-identical revision c5ba112)

- `t1-*.json`: three of three pass, 30.556-32.765 MB/s (56.037-60.088 ms).
- `e1-array-sum-*.json`: three standalone failures, 5.768-6.029 ms. The accepted
  master run passes at 5.093 ms; E1 is load-sensitive.
- `e4-copy-*.json`: one of five passes at 29.878 ms; the other four are
  32.023-37.123 ms. All guarded cases pass.
- `e1-unsigned-division-*.json`: 3/3 mathematical proof runs, 656,570 range cases
  and 4,240 execution cases each.

## Build changes recorded

Seven generators now write `.text` to a temporary file before reading it; the
host `objcopy -O binary --only-section=.text ... /dev/stdout` path returns zero
bytes. Driver packs, arm64 core/backend, corpus pins, language ledger, release
roles and the timing lock were regenerated deterministically. The root legacy
`runtime.sov` was removed; production runtime is `tools/fast/rt.sov`, used by
snapshot and no-cache review. Full backend chains remain exact for x86-64 and
ARM64.

## Scope caveats

Twenty fast optimizer-marker checks remain red and are not counted here. The
complete cold sweep was **not** run to completion, so `complete_sweep` and
`pass_all` are false. ARM64 execution is QEMU emulation, not a native throughput
claim. Hash identity is not independent security certification. No tag, release,
signing, attestation or publication was performed.
