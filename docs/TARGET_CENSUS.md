# Sovren target census - 2026-11-28

> Historical snapshot: use the [November 28 independent audit](audits/2026-11-28-independent-master-plan.md) for the refreshed measurements and their limits.

**Canonical R10 census: 39/39 expected containers emitted in each of three fresh pinned runs.** The census observed load and execution for 2/39 profiles: Linux x64 on this Linux kernel and Linux ARM64 through QEMU. Native target execution is recorded for Linux x64 only (1/39); WSL2 is the measured host boundary.

Source snapshot: `2c65e2ca85415710b0dfb5f6ac9c29b9052f0309`. Registry SHA-256: `e583f7a4f1ee0f9fd6b9d50eab38fce0643a79084443ef04a0dd0258a18680e8`. Local run ID: `local-r10-20261128-2c65e2ca8541`. This is the single dated target census replacing the old Agent 8 status and rollout tables.

Each process has a 15-second deadline and 1 GiB address-space ceiling; all three runs were pinned to CPU 2. Expected output is `42\n`. Recognizing a container is not full language, ABI, security, target loader or device certification. Node module creation failed under the census memory ceiling; the independent R16 results are separately scoped.

| Registry ID | Kind | Emit | Load observed | Execute observed | Native Verified | Bytes |
| --- | --- | --- | --- | --- | --- | ---: |
| android | native | yes | unverified | unverified | no | 10692 |
| android/shared-object | native | yes | unverified | unverified | no | 10692 |
| apple/arm64_32 | native | yes | unverified | unverified | no | 33140 |
| apple/arm64e | native | yes | unverified | unverified | no | 33140 |
| apple/ios | native | yes | unverified | unverified | no | 33140 |
| apple/ios-simulator | native | yes | unverified | unverified | no | 33140 |
| apple/macos | native | yes | unverified | unverified | no | 8372 |
| apple/macos-arm64 | native | yes | unverified | unverified | no | 33140 |
| apple/tvos | native | yes | unverified | unverified | no | 33140 |
| apple/tvos-simulator | native | yes | unverified | unverified | no | 33140 |
| apple/visionos | native | yes | unverified | unverified | no | 33140 |
| apple/visionos-simulator | native | yes | unverified | unverified | no | 33140 |
| apple/watchos | native | yes | unverified | unverified | no | 33140 |
| apple/watchos-simulator | native | yes | unverified | unverified | no | 33140 |
| linux/arm64 | native | yes | QEMU user mode | QEMU user mode | no | 10692 |
| linux/arm64-shared-object | native | yes | unverified | unverified | no | 10692 |
| linux | native | yes | Linux kernel | Linux kernel | yes (Linux kernel under WSL2) | 1400 |
| operating-systems/dragonfly | native | yes | unverified | unverified | no | 5016 |
| operating-systems/freebsd | native | yes | unverified | unverified | no | 5143 |
| operating-systems/haiku | native | yes | unverified | unverified | no | 2379 |
| operating-systems/illumos | native | yes | unverified | unverified | no | 1951 |
| operating-systems/menuetos | native | yes | unverified | unverified | no | 4600 |
| operating-systems/netbsd | native | yes | unverified | unverified | no | 5048 |
| operating-systems/openbsd | native | yes | unverified | unverified | no | 2098 |
| operating-systems/redox | native | yes | unverified | unverified | no | 2625 |
| operating-systems/serenityos | native | yes | unverified | unverified | no | 3770 |
| operating-systems/sovrenos | native | yes | unverified | unverified | no | 8208 |
| webassembly/browser | webassembly | yes | unverified | unverified | no | 13658 |
| webassembly/component-model | webassembly | yes | unverified | unverified | no | 63397 |
| webassembly/edge | webassembly | yes | unverified | unverified | no | 13658 |
| webassembly/emscripten | webassembly | yes | unverified | unverified | no | 13658 |
| webassembly/wasm32-single-instruction-multiple-data | webassembly | yes | unverified | unverified | no | 13658 |
| webassembly/wasm32-threads-atomics | webassembly | yes | unverified | unverified | no | 21659 |
| webassembly/wasm32-unknown-unknown | webassembly | yes | unverified | unverified | no | 13658 |
| webassembly/wasm64-memory64 | webassembly | yes | unverified | unverified | no | 13963 |
| webassembly/webassembly-system-interface | webassembly | yes | unverified | unverified | no | 17903 |
| webassembly/webassembly-text | webassembly | yes | unverified | unverified | no | 68232 |
| windows | native | yes | unverified | unverified | no | 2048 |
| windows/store | native | yes | unverified | unverified | no | 20480 |

The registry contains twelve Apple IDs, ten `operating-systems/*` IDs (including MenuetOS), ten Wasm IDs, and seven other IDs. `windows-arm64` is absent from the registry and is an additional CI profile; it is tracked separately in R21.

[Machine-readable result and all 39 driver/image hashes](../tools/fast/evidence/R10-2026-11-28.json). Raw measured samples: [run 1](../tools/fast/evidence/R10-2026-11-28/run-1.json), [run 2](../tools/fast/evidence/R10-2026-11-28/run-2.json), [run 3](../tools/fast/evidence/R10-2026-11-28/run-3.json).

No native execution is inferred from historical registry certification flags, queued CI, signature structure, successful emission, or a Linux trap-rewritten harness.

CI run `46158700271` for `6dc4fcb841706329f6491aec27cb9ac36cd87bae` was `queued` / `not completed` after 108 seconds. These are local census results, with no completed CI certification inferred.
