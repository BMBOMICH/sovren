# Current scope certified by CI

**Source snapshot:** live `main` commit `99a4b3ba83d3d5d892837a38a1c65d23ab965338` (2026-11-28). The matching-main CI run is `46092054306`; it was queued when this scope was refreshed, so it provides no completed certification result yet.

The latest completed full-verification artifact is run `46089913636`, for older commit `b85cdf5043ed0527b819ec3e03b811133a8845e2`. It records 49 of 50 checks and `complete_sweep: false`; the workflow was cancelled. Its compiler hashes predate the current main compiler-core changes, so those results are historical context and are not current-main certification.

The exact current-main evidence claims in this repository are:

- The registry contains 39 target IDs. Registry presence and target-format emission do not prove native OS execution or complete language support.
- R18 local evidence on this snapshot records eight foreign driver rebuild failures and a SovrenOS scalar smoke pass only for its patched local kernel inputs. See `tools/fast/evidence/R18-2026-11-28.json` and `tools/fast/evidence/R18-sovrenos-smoke-2026-11-28.json`.
- CI run `46089913636` passed its Linux x86-64 host lane, Windows package/hello smoke, ARM64 timing, Android QEMU, Wasm Node, and DragonFly guest job. It failed ARM64 BTI, ARM64 native fleet, Windows native-fleet lanes, FreeBSD/OpenBSD/NetBSD, and Haiku. Redox/illumos/macOS execution and the complete sweep were cancelled; dedicated-core/CET and configured-image jobs were skipped. These results belong to the older commit named above.

No CI evidence currently certifies the complete language corpus across all targets, native execution across all 39 target IDs, complete cryptographic security, eight-physical-core scaling, CET/BTI enforcement, or a public update installation. The local full verification and master gate outcomes must be recorded separately from CI and must retain failures. Translation parity remains unfinished. The compiler/runtime has one mode, no added flags, no disk cache, no telemetry/network access, and retains `MADV_NOHUGEPAGE = 15`.

## R16 scope — 2026-11-28

A pinned Linux x86-64 WSL2 matrix gate ran three times for each of the ten
registered WebAssembly profiles. All ten emitted an image; nine loaded under
the selected validators/engines; none produced the expected successful
program execution; none are certified for a native target kernel or device.
The Component Model image did not load under the selected Wasmtime command.
This records measured capability gaps rather than claiming complete Wasm
execution parity. Full hashes, outputs, tool identities, per-profile medians,
local run IDs, and artifacts are in [the R16 matrix](tools/fast/evidence/R16-2026-11-28.json).
