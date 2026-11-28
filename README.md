# Sovren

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

Sovren is a small self-hosting systems compiler and an early evaluation
release. The primary compiler runs on Linux x86-64 and Linux ARM64. The
repository also contains a packaged Windows x64 driver and legacy
cross-target artifacts.

## Try it

```sh
./sov build tests/hello.sov -o hello
./hello
./sov run tests/hello.sov
./sov check tests/hello.sov
```

```sov
main:
    print "hello from Sovren"
    return 0
```

The Linux `run` command uses a sealed memory file and returns the program's
exit status. Pass application arguments after `--`; empty arguments and
spaces are preserved. Linux x86-64 has a native run check. ARM64
`build` and execution with QEMU are verified separately from native `run`.

## Install from this checkout

Python 3.10+ is needed for the CLI and local installers.

- Linux: `./install.sh --prefix "$HOME/.local"`
- Windows PowerShell: `./install.ps1 -Prefix "$env:LOCALAPPDATA/Sovren"`

Both commands install `sov` and `sovren` under the prefix's `bin`.
The installers verify the local binaries and libraries with SHA-256 pins.
The Windows installer also accepts `-Python` to select an interpreter.

## Commands

| Command | Use |
| --- | --- |
| `sov build file.sov -o out` | Compile from source; picks the native host driver by default |
| `sov build file.sov --target linux-arm64 -o out` | Choose a driver explicitly |
| `sov run file.sov -- arg` | Compile and execute on the current host |
| `sov check file.sov` | Compile in a temporary directory and report diagnostics |
| `sov test file.sov` | Run a program and check its exit status |
| `sov fmt --check file.sov` | Check whitespace formatting without rewriting syntax |
| `sov doctor`, `sov lsp`, `sov targets` | Probe the default driver, start the language server, list driver names |

Directory tests select `test_*.sov` and `*_test.sov` programs. The
`upgrade` command honors `SOVREN_NO_UPDATE=1`; a remote update source is
still unconfigured. Parallel project linking is unfinished.

## Language and libraries

[SYNTAX.md](SYNTAX.md) is the canonical grammar. A program imports library
source with `use <module>`. The [library lockfile](sovren-libraries.lock)
pins source files for the local package. A digest pin is separate from a
claim that every module or advanced language feature passed validation.

## Verification

```sh
sh bootstrap.sh
python3 tools/fast/fast_verify.py --list
python3 tools/fast/fast_verify.py --only conformance,goose,atomics
```

Bootstrap requires x86-64 and QEMU ARM64 on the WSL validation host.
See [VERIFICATION.md](VERIFICATION.md) for compiler gates,
[FINAL_VERIFICATION_MATRIX.md](FINAL_VERIFICATION_MATRIX.md) for fresh target
results, and [TARGETS.md](TARGETS.md) for driver scope.

[THREAT_MODEL.md](THREAT_MODEL.md) describes the checked security boundary.
The library crypto and TLS code have not been independently audited.
Sovren is source-visible proprietary software under [LICENSE](LICENSE).
