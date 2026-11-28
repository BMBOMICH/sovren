# Compiler capability and completeness status

**Current snapshot:** `main` at `99a4b3ba83d3d5d892837a38a1c65d23ab965338` (2026-11-28). Matching-main CI run `46092054306` was queued when this document was refreshed.

This document reports capabilities established by evidence whose scope is visible in the repository. A backend directory, retained executable, registry certification field, or historical report does not prove current execution on that target.

## Latest completed CI observations

The observations in this table are from run `46089913636` on older commit `b85cdf5043ed0527b819ec3e03b811133a8845e2`. The compiler core changed afterward; these rows are not certification of current-main bytes.

## What current CI establishes

| Capability | Status | Evidence and limit |
|---|---|---|
| Windows x64 package install and PE hello | Verified smoke scope | CI run `46089913636`, `windows-package` job passed. This is not a full-language or full-fleet certification. |
| Linux ARM64 timing fixture | Verified timing scope | CI run `46089913636`, `hardware / arm64 (timing)` passed. |
| ARM64 BTI enforcement | Not verified | CI run `46089913636`, `hardware / arm64 (bti)` failed. |
| Native Linux ARM64 full fleet | Not verified | CI run `46089913636`, `native-fleet / linux (ubuntu-24.04-arm, linux-arm64)` failed. |
| Current complete language corpus across compilers | Not certified | The active CI does not provide a successful current all-backend language certification artifact. |
| Remaining OS and device backends | Not certified by this census | Emission, format checks, emulation, and historical evidence do not establish native execution. |

The matching-main workflow run `46092054306` was still queued at the time of this snapshot and is not evidence of a passing result. The local `tools/fast/fast_verify.py` invocation on the current integration line also reports failures (array-sum compile and self-host gate); those outcomes remain failures and are not waived by unrelated passing jobs.

## Inventory boundary

The registry contains 39 target IDs. `compilers/capabilities.json` defines a 17-feature language contract, but contract metadata is not itself proof that each target currently implements every feature. Existing historical reports can be consulted for their recorded inputs and dates; they must not be presented as certification of the current integrated artifacts without a matching commit and artifact hash.

Accordingly, this repository does not currently claim that 39 target compilers all implement the complete language, self-build reproducibly, or run natively on their named targets. No compilation or result cache was added. Translation parity remains unfinished. The compiler/runtime policy remains one mode, zero new flags, zero disk caches, zero telemetry/network in the compiler/runtime, and `MADV_NOHUGEPAGE = 15`.
