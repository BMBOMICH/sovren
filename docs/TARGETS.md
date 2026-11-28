# Targets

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

`compilers/registry.json` retains 39 target IDs. The target ID names the
output format and ABI; the driver may be hosted on a different OS.
Older registry certifications refer to historical artifact hashes.

| Driver | Host used | Current scope |
| --- | --- | --- |
| Linux x86-64 | WSL2 Linux kernel | Self-host, native corpus, Goose, loader and CLI |
| Linux ARM64 | QEMU Linux user mode | Self-host, native corpus under emulation, atomics, source loading |
| Windows x64 | Windows | Packaged prebuilt driver; build and run hello |
| Other retained targets | See the evidence | Native target OS execution remains unverified |

Use `sov targets` for driver routing names. For fresh details, see
[the final verification matrix](../FINAL_VERIFICATION_MATRIX.md).
