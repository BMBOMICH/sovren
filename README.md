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

## Standard library

The top-level modules shipped in `library/` are inventoried here; nested platform and test modules remain under their directory paths.

- `aes`
- `arena`
- `arg`
- `arm`
- `arm64`
- `array`
- `ascii`
- `assert`
- `audio`
- `auth`
- `base32`
- `base64`
- `bench`
- `bigint`
- `binfile`
- `bit32`
- `bit64`
- `bitset`
- `block`
- `bmp`
- `bounds`
- `browser`
- `buf`
- `calc`
- `cap`
- `case`
- `cffi`
- `chacha20`
- `chachapoly`
- `channel`
- `chat`
- `check`
- `checked_integer`
- `cmp`
- `color`
- `constant`
- `constant_eval`
- `convert`
- `count`
- `crc32`
- `cshim`
- `csv`
- `cwpa`
- `date`
- `deque`
- `dict`
- `dir`
- `dm`
- `draw`
- `driver_compat`
- `dump`
- `ed25519`
- `encrypt`
- `env`
- `escape`
- `f16`
- `f32`
- `f64`
- `f64d`
- `f64out`
- `face`
- `feed`
- `file`
- `fill`
- `filter`
- `fixed`
- `flag`
- `fmt`
- `frac`
- `fuzzlib`
- `gcd`
- `gcm`
- `glob`
- `hash`
- `heap`
- `hex`
- `hkdf`
- `hmac`
- `http`
- `httpd`
- `image`
- `ini`
- `invite`
- `ipaddr`
- `json`
- `jsonp`
- `kacpi`
- `kblock`
- `kdefer`
- `kdisplay`
- `kdma`
- `kdriver`
- `key`
- `kfont8`
- `khandle`
- `kio`
- `kiommu`
- `kirq`
- `kpci`
- `ksurface`
- `ktest_a`
- `ktest_b`
- `ktest_c`
- `ktest_d`
- `ktest_e`
- `ktest_f`
- `ktest_g`
- `ktest_h`
- `ktest_i`
- `ktest_j`
- `ktest_k`
- `ktest_l`
- `ktest_m`
- `ktest_n`
- `ktiny`
- `kusb`
- `lev`
- `like`
- `line`
- `list`
- `lock`
- `log`
- `lz`
- `lz2`
- `lz4`
- `map`
- `match`
- `math`
- `matmul`
- `matrix`
- `md5`
- `mem`
- `msg`
- `notify`
- `num`
- `os`
- `p256`
- `pass`
- `path`
- `pbkdf2`
- `perm`
- `pipe`
- `poly1305`
- `port`
- `presence`
- `prime`
- `privtest`
- `proc`
- `profile`
- `psub`
- `queue`
- `race`
- `rand`
- `range`
- `rate`
- `regex`
- `report`
- `roman`
- `room`
- `rsa`
- `rt_baked`
- `rt_baked_darwin`
- `rt_baked_darwin32`
- `rt_baked_menuet`
- `rt_baked_sovrenos`
- `run`
- `sbuf`
- `search`
- `secret`
- `seq`
- `session`
- `set`
- `sha1`
- `sha256`
- `sha384`
- `sha512`
- `shell`
- `simpletest`
- `site`
- `sock`
- `sort`
- `sovnet_abi`
- `sovproc_abi`
- `sovprocess_abi`
- `sovservice_abi`
- `sovservice_contracts`
- `sovstorage_abi`
- `sovsys_abi`
- `sovsys_kernel_abi`
- `sovsyslog_abi`
- `sp`
- `split`
- `stamp`
- `stats`
- `store`
- `string`
- `struct`
- `sys`
- `sys_linux`
- `telegram`
- `term`
- `termkit`
- `test`
- `time`
- `tls`
- `tls12`
- `tls13`
- `token`
- `toml`
- `tool`
- `trie`
- `trig`
- `tsv`
- `tui`
- `uid`
- `url`
- `urlenc`
- `user`
- `utf`
- `vault`
- `vec`
- `vec3`
- `walk`
- `wasm`
- `web`
- `x25519`
- `x509`
- `x86`
- `x86os`
- `zzprobe`

`rsa` is a forwarding module for the documented crypto profile. There is no verified constant-time RSA implementation claim; private RSA use remains outside the release qualification boundary.

## Security

Security claims are limited to the concrete gates and fixtures recorded in [THREAT_MODEL.md](THREAT_MODEL.md).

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
