# Sovren target census — 2026-11-28

**Canonical census.** This dated table replaces the former Agent 8 status and multi-target rollout reports.
It is anchored to live `main` commit `99a4b3ba83d3d5d892837a38a1c65d23ab965338` and records what is certified by matching evidence, not what a registry entry promises.

CI reference: matching-main run `46092054306` was queued when this census was refreshed. The most recent completed full-verification artifact is run `46089913636` for older commit `b85cdf5043ed0527b819ec3e03b811133a8845e2`; it reports 49/50 checks and an incomplete sweep, so it does not certify the current snapshot. The local fast gate reports failures.

| Target | Kind | Current certified status | Evidence boundary |
|---|---|---|---|
| `android` | native | Unverified | No matching current native OS/device execution evidence |
| `android/shared-object` | native | Unverified | No matching current native OS/device execution evidence |
| `apple/arm64_32` | native | Unverified | No matching current native OS/device execution evidence |
| `apple/arm64e` | native | Unverified | No matching current native OS/device execution evidence |
| `apple/ios` | native | Unverified | No matching current native OS/device execution evidence |
| `apple/ios-simulator` | native | Unverified | No matching current native OS/device execution evidence |
| `apple/macos` | native | Unverified | No matching current native OS/device execution evidence |
| `apple/macos-arm64` | native | Unverified | No matching current native OS/device execution evidence |
| `apple/tvos` | native | Unverified | No matching current native OS/device execution evidence |
| `apple/tvos-simulator` | native | Unverified | No matching current native OS/device execution evidence |
| `apple/visionos` | native | Unverified | No matching current native OS/device execution evidence |
| `apple/visionos-simulator` | native | Unverified | No matching current native OS/device execution evidence |
| `apple/watchos` | native | Unverified | No matching current native OS/device execution evidence |
| `apple/watchos-simulator` | native | Unverified | No matching current native OS/device execution evidence |
| `linux/arm64` | native | Timing lane passed; BTI/native execution unverified | Native ARM64 timing job; BTI job failed |
| `linux/arm64-shared-object` | native | Unverified | No matching current native OS/device execution evidence |
| `linux` | native | Not certified for this snapshot | Linux x86-64 host lane; fast fixed-point gate currently failing |
| `operating-systems/dragonfly` | native | Unverified | No matching current native OS/device execution evidence |
| `operating-systems/freebsd` | native | Unverified | No matching current native OS/device execution evidence |
| `operating-systems/haiku` | native | Unverified | No matching current native OS/device execution evidence |
| `operating-systems/illumos` | native | Unverified | No matching current native OS/device execution evidence |
| `operating-systems/menuetos` | native | Unverified | No matching current native OS/device execution evidence |
| `operating-systems/netbsd` | native | Unverified | No matching current native OS/device execution evidence |
| `operating-systems/openbsd` | native | Unverified | No matching current native OS/device execution evidence |
| `operating-systems/redox` | native | Unverified | No matching current native OS/device execution evidence |
| `operating-systems/serenityos` | native | Unverified | No matching current native OS/device execution evidence |
| `operating-systems/sovrenos` | native | Unverified | No matching current native OS/device execution evidence |
| `webassembly/browser` | webassembly | Retained artifact; current CI execution unverified | Wasm engine evidence is historical unless matched to this commit |
| `webassembly/component-model` | webassembly | Retained artifact; current CI execution unverified | Wasm engine evidence is historical unless matched to this commit |
| `webassembly/edge` | webassembly | Retained artifact; current CI execution unverified | Wasm engine evidence is historical unless matched to this commit |
| `webassembly/emscripten` | webassembly | Retained artifact; current CI execution unverified | Wasm engine evidence is historical unless matched to this commit |
| `webassembly/wasm32-single-instruction-multiple-data` | webassembly | Retained artifact; current CI execution unverified | Wasm engine evidence is historical unless matched to this commit |
| `webassembly/wasm32-threads-atomics` | webassembly | Retained artifact; current CI execution unverified | Wasm engine evidence is historical unless matched to this commit |
| `webassembly/wasm32-unknown-unknown` | webassembly | Retained artifact; current CI execution unverified | Wasm engine evidence is historical unless matched to this commit |
| `webassembly/wasm64-memory64` | webassembly | Retained artifact; current CI execution unverified | Wasm engine evidence is historical unless matched to this commit |
| `webassembly/webassembly-system-interface` | webassembly | Retained artifact; current CI execution unverified | Wasm engine evidence is historical unless matched to this commit |
| `webassembly/webassembly-text` | webassembly | Retained artifact; current CI execution unverified | Wasm engine evidence is historical unless matched to this commit |
| `windows` | native | Package hello smoke only | Windows package job in CI; complete language/native fleet unverified |
| `windows/store` | native | Unverified | No matching current native OS/device execution evidence |

A target directory or prebuilt driver is not native certification. QEMU and format checks are recorded as emulation/structure evidence and do not become native OS verification. The historical evidence files remain available for audit, but this census is the only current summary.
