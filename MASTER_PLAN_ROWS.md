# Master plan row evidence — 2026-11-28

R16 reports a complete capability inventory, not universal execution. Each row records the three local pinned runs and the generated image bytes. None of these rows represents a successful GitHub Actions run or native target certification.

| WebAssembly profile | Emit | Load | Execute | Native Verified | Median build (s) | Proven on | Evidence |
| --- | --- | --- | --- | --- | ---: | --- | --- |
| `webassembly/browser` | yes | yes | no | no | 0.064083 | `wasm-linux-x64` | [profile artifact](tools/fast/evidence/R16-2026-11-28/artifacts/browser.wasm) / `local-20261128T015432.749621Z-b8f208f4caca`, `local-20261128T015524.170931Z-b8f208f4caca`, `local-20261128T015528.778371Z-b8f208f4caca` |
| `webassembly/component-model` | yes | no | no | no | 0.086253 | `wasm-linux-x64` | [profile artifact](tools/fast/evidence/R16-2026-11-28/artifacts/component-model.wasm) / `local-20261128T015432.749621Z-b8f208f4caca`, `local-20261128T015524.170931Z-b8f208f4caca`, `local-20261128T015528.778371Z-b8f208f4caca` |
| `webassembly/edge` | yes | yes | no | no | 0.081741 | `wasm-linux-x64` | [profile artifact](tools/fast/evidence/R16-2026-11-28/artifacts/edge.wasm) / `local-20261128T015432.749621Z-b8f208f4caca`, `local-20261128T015524.170931Z-b8f208f4caca`, `local-20261128T015528.778371Z-b8f208f4caca` |
| `webassembly/emscripten` | yes | yes | no | no | 0.085052 | `wasm-linux-x64` | [profile artifact](tools/fast/evidence/R16-2026-11-28/artifacts/emscripten.wasm) / `local-20261128T015432.749621Z-b8f208f4caca`, `local-20261128T015524.170931Z-b8f208f4caca`, `local-20261128T015528.778371Z-b8f208f4caca` |
| `webassembly/wasm32-single-instruction-multiple-data` | yes | yes | no | no | 0.066509 | `wasm-linux-x64` | [profile artifact](tools/fast/evidence/R16-2026-11-28/artifacts/wasm32-single-instruction-multiple-data.wasm) / `local-20261128T015432.749621Z-b8f208f4caca`, `local-20261128T015524.170931Z-b8f208f4caca`, `local-20261128T015528.778371Z-b8f208f4caca` |
| `webassembly/wasm32-threads-atomics` | yes | yes | no | no | 0.066106 | `wasm-linux-x64` | [profile artifact](tools/fast/evidence/R16-2026-11-28/artifacts/wasm32-threads-atomics.wasm) / `local-20261128T015432.749621Z-b8f208f4caca`, `local-20261128T015524.170931Z-b8f208f4caca`, `local-20261128T015528.778371Z-b8f208f4caca` |
| `webassembly/wasm32-unknown-unknown` | yes | yes | no | no | 0.076822 | `wasm-linux-x64` | [profile artifact](tools/fast/evidence/R16-2026-11-28/artifacts/wasm32-unknown-unknown.wasm) / `local-20261128T015432.749621Z-b8f208f4caca`, `local-20261128T015524.170931Z-b8f208f4caca`, `local-20261128T015528.778371Z-b8f208f4caca` |
| `webassembly/wasm64-memory64` | yes | yes | no | no | 0.053687 | `wasm-linux-x64` | [profile artifact](tools/fast/evidence/R16-2026-11-28/artifacts/wasm64-memory64.wasm) / `local-20261128T015432.749621Z-b8f208f4caca`, `local-20261128T015524.170931Z-b8f208f4caca`, `local-20261128T015528.778371Z-b8f208f4caca` |
| `webassembly/webassembly-system-interface` | yes | yes | no | no | 0.071333 | `wasm-linux-x64` | [profile artifact](tools/fast/evidence/R16-2026-11-28/artifacts/webassembly-system-interface.wasm) / `local-20261128T015432.749621Z-b8f208f4caca`, `local-20261128T015524.170931Z-b8f208f4caca`, `local-20261128T015528.778371Z-b8f208f4caca` |
| `webassembly/webassembly-text` | yes | yes | no | no | 0.083795 | `wasm-linux-x64` | [profile artifact](tools/fast/evidence/R16-2026-11-28/artifacts/webassembly-text.wat) / `local-20261128T015432.749621Z-b8f208f4caca`, `local-20261128T015524.170931Z-b8f208f4caca`, `local-20261128T015528.778371Z-b8f208f4caca` |

Totals: emit 10/10, load 9/10, execute 0/10, native verified 0/10. `all_profiles_execute` is `false`.

The three reports are local run identifiers, not GitHub Actions run IDs. Expected `42\n` execution failed in all ten probes (exit code 79 for nine profiles); the Component Model probe did not load. See the per-run JSON and tool output for exact errors and commands.

## R17 Apple profile inventory - 2026-11-28

Three pinned runs per profile; all four fixtures must emit and pass custom signature-page hashes before either profile count is yes. Apple OS columns require Apple evidence.

| Apple registry ID | Emit | Custom signature hashes | Apple codesign executed | Apple loader load | Apple OS execute | Native Verified | Linux harness | Median gate (s) |
| --- | --- | --- | --- | --- | --- | --- | --- | ---: |
| apple/arm64_32 | yes | yes | no | no | no | no | fail | 3.944184 |
| apple/arm64e | yes | yes | no | no | no | no | fail | 4.638038 |
| apple/ios | yes | yes | no | no | no | no | fail | 3.402255 |
| apple/ios-simulator | yes | yes | no | no | no | no | fail | 4.524342 |
| apple/macos | yes | yes | no | no | no | no | pass | 1.378017 |
| apple/macos-arm64 | yes | yes | no | no | no | no | fail | 3.207571 |
| apple/tvos | yes | yes | no | no | no | no | fail | 3.149861 |
| apple/tvos-simulator | yes | yes | no | no | no | no | fail | 3.165055 |
| apple/visionos | yes | yes | no | no | no | no | fail | 2.656669 |
| apple/visionos-simulator | yes | yes | no | no | no | no | fail | 3.251146 |
| apple/watchos | yes | yes | no | no | no | no | fail | 4.058901 |
| apple/watchos-simulator | yes | yes | no | no | no | no | fail | 2.461287 |

Totals: emit 12/12; custom signature hashes verified 12/12; Apple codesign executed 0/12; Apple loader load 0/12; Apple OS execute 0/12; native verified 0/12. Linux differential harness 1/12. See [R17 dated evidence](tools/fast/evidence/R17-2026-11-28.json) for local run ID, fixture artifacts, commands, hashes and failures.

## R12 requested lane inventory - 2026-11-28

| Lane | CI run ID | Job status at observation | Pinned local evidence scope |
| --- | --- | --- | --- |
| linux-arm64 | 46158267136 | queued:not_completed | qemu-aarch64 user-mode hello prints 42; native ARM64 hardware remains unverified |
| macos-x64 | 46158267136 | queued:not_completed | Mach-O emitted on Linux; no Apple loader or kernel executed locally |
| macos-arm64 | 46158267136 | queued:not_completed | Mach-O emitted on Linux; no Apple loader or kernel executed locally |
| freebsd | 46158267136 | queued:not_completed | Foreign container emission only; no matching guest kernel executed locally |
| openbsd | 46158267136 | queued:not_completed | Foreign container emission only; no matching guest kernel executed locally |
| netbsd | 46158267136 | queued:not_completed | Foreign container emission only; no matching guest kernel executed locally |
| dragonfly | 46158267136 | queued:not_completed | Foreign container emission only; no matching guest kernel executed locally |
| haiku | 46158267136 | queued:not_completed | Foreign container emission only; no matching guest kernel executed locally |
| redox | 46158267136 | queued:not_completed | Foreign container emission only; no matching guest kernel executed locally |
| illumos | 46158267136 | queued:not_completed | Foreign container emission only; no matching guest kernel executed locally |
| serenityos | 46158267136 | completed:skipped | Configured-image lane skipped: image URL/SHA256 repository variables are absent |
| sovrenos | 46158267136 | completed:skipped | Configured-input lane skipped: input URL/SHA256 repository variables are absent; historical patched R18 smoke is separate evidence |
| android | 46158267136 | queued:not_completed | Three fresh QEMU ARM64 executions print 42 with host sysroot; no Android/Bionic device certification |
| 8-core | 46158278233 | queued:not_completed | Local host exposes four distinct cores; no registered 8-core self-hosted runner |
| cet | 46158278233 | queued:not_completed | Local strict hardware gate fails; no registered CET self-hosted runner |

[Full run log and evidence hashes](tools/fast/evidence/R12-2026-11-28.json). Queued/skipped lanes do not certify native execution.
