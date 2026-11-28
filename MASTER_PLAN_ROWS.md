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
