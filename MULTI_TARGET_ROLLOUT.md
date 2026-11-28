# Multi-target rollout

<!-- LIMITED-CLOSEOUT:BEGIN -->
## Final closeout scope — 2026-11-27

The final closeout reruns only `sh bootstrap.sh --x86-only` and the native
Windows package/`compiler.exe` hello PE check. The x86-64 three-generation
bootstrap, determinism and launcher checks passed. The native Windows check
covers archive creation, PowerShell installation, both aliases, compilation
and execution of hello; its matching report is `tools/fast/evidence/native-windows.json`.

**The complete `full_sweep.py` and slow QEMU ARM64 suites were not rerun for
this final closeout.** Earlier suite results retain their original input
identities and do not establish a complete pass after the final fixes.
Release qualification remains **UNVERIFIED**. See `VERIFICATION.md` for the
exact skipped scope. Earlier measurements below are historical.
<!-- LIMITED-CLOSEOUT:END -->

Fresh 2026-11-27 probe: 21 expected containers, 14 failed builds
and 4 format mismatches across 39 registry entries.

Linux x86-64 and Windows x64 executed the hello fixture on their tested OS.
Linux ARM64 executed it in QEMU user mode. Several Wasm modules validated
in Node; WASI execution did not match the fixture. Apple devices and the
other foreign OS loaders were not exercised. The failed emit rows reported
resource exhaustion under the stated 1 GiB cap; that does not establish
native failure on a differently configured host.

The native Windows x64 PE had DllCharacteristics 0x160 and was 24,576
bytes. The 2 KiB size target, direct Wasm rollout and native certification
of the rest of the fleet remain open.

Reproduce emit, load and execute probes with
`tools/fast/rollout_probe.py --output <path>`. The Windows native row also
requires the separately captured native evidence with matching driver
and fixture hashes. See [the matrix](FINAL_VERIFICATION_MATRIX.md).
