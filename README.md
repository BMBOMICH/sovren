# Sovren

Generated from one matching source receipt. **CANDIDATE — release qualification incomplete.**
Source commit: `905c979431a03fd62dd7c7309b657cc0d5f5fac6`.
Working tree at capture: modified candidate inputs.
Source/engine/package identity: `e0f0d4716a429bae99b5cfed5d238ec48f84ef9011cd467357a86f500363e330`.

A self-hosting systems compiler with pinned native backend packs and a unified CLI.

## Try this checkout

Requires Python 3.10+ and the matching packaged host compiler.

```sh
./sov build tests/hello.sov -o hello
./hello
./sov run tests/hello.sov
./sov check tests/hello.sov
```

## Install this checkout

```sh
./install.sh --prefix "$HOME/.local"
```

```powershell
./install.ps1 -Prefix "$env:LOCALAPPDATA/Sovren"
```

Both installers verify pinned payloads and create sov and sovren in the prefix bin directory. PowerShell accepts -Python for an explicit interpreter.
Standalone installers accept an explicit HTTPS archive URL and separately authenticated SHA-256. Public compiler-release assets remain gated on integrated acceptance; this candidate does not invent a release download.

## Commands

| Command | Behavior |
| --- | --- |
| sov build file.sov -o out | Build using the host OS/CPU; --target selects an explicit target |
| sov run file.sov -- arg | Compile and run on the host with application arguments |
| sov check file.sov | Compile to a private temporary output |
| sov test tests | Discover test_*.sov and *_test.sov and check assertions |
| sov fmt file.sov; sov fmt --check file.sov | Canonical formatting and idempotence check |
| sov doctor; sov lsp; sov targets | Host probe, stdio JSON-RPC and routing names |
| sov repl | One expression/statement per line; imports persist, values do not |
| sov upgrade --bundle archive.zip --sha256 DIGEST | Verify a pinned update; --check does not install |

SOVREN_NO_UPDATE=1 disables upgrade before disk/network access. Unknown and dangling options are refused.
Debug builds emit compiler-owned final-location DWARF. Optimized statement/local data is qualified on ELF64 x86-64; other target formats remain open (docs/DEBUGGING.md).

## Libraries

498 recursive source pins, 230 root modules (204 standard-library roots and 26 provider integrations), and 18 retained facades are different populations.
Import qualification, materialized public task bodies and actual API execution are separate evidence scopes.
The master plan names 13 historical OS facades without supplying their individual names. The current 18-file set must not be relabeled as that historical set; named membership remains an explicit open reconciliation.

Separate repository: https://github.com/BMBOMICH/sovren-libraries.git; pinned commit `44557eec564bf09c7df5e863e4fd46e748ff3dde`.
library/registry.json and library/stdlib.lock bind SHA-256, byte counts and Git blobs. This source publication is distinct from a compiler release.

Root module names: `aes`, `arena`, `arg`, `arm`, `arm64`, `array`, `ascii`, `assert`, `audio`, `auth`, `base32`, `base64`, `bench`, `bigint`, `binfile`, `bit32`, `bit64`, `bitset`, `block`, `bmp`, `bounds`, `browser`, `buf`, `calc`, `cap`, `case`, `cffi`, `chacha20`, `chachapoly`, `channel`, `chat`, `check`, `checked_integer`, `cmp`, `color`, `constant`, `constant_eval`, `convert`, `count`, `crc32`, `cshim`, `csv`, `cwpa`, `date`, `deque`, `dict`, `dir`, `dm`, `draw`, `driver_compat`, `dump`, `ed25519`, `encrypt`, `env`, `escape`, `f16`, `f32`, `f64`, `f64d`, `f64out`, `face`, `feed`, `file`, `fill`, `filter`, `fixed`, `flag`, `fmt`, `frac`, `fuzzlib`, `gcd`, `gcm`, `glob`, `hash`, `heap`, `hex`, `hkdf`, `hmac`, `http`, `httpd`, `image`, `ini`, `invite`, `ipaddr`, `json`, `jsonp`, `kacpi`, `kblock`, `kdefer`, `kdisplay`, `kdma`, `kdriver`, `key`, `kfont8`, `khandle`, `kio`, `kiommu`, `kirq`, `kpci`, `ksurface`, `ktest_a`, `ktest_b`, `ktest_c`, `ktest_d`, `ktest_e`, `ktest_f`, `ktest_g`, `ktest_h`, `ktest_i`, `ktest_j`, `ktest_k`, `ktest_l`, `ktest_m`, `ktest_n`, `ktiny`, `kusb`, `lev`, `like`, `line`, `list`, `lock`, `log`, `lz`, `lz2`, `lz4`, `map`, `match`, `math`, `matmul`, `matrix`, `md5`, `mem`, `msg`, `notify`, `num`, `os`, `p256`, `pass`, `path`, `pbkdf2`, `perm`, `pipe`, `poly1305`, `port`, `presence`, `prime`, `privtest`, `proc`, `profile`, `psub`, `queue`, `race`, `rand`, `range`, `rate`, `regex`, `report`, `roman`, `room`, `rsa`, `rt_baked`, `rt_baked_darwin`, `rt_baked_darwin32`, `rt_baked_menuet`, `rt_baked_sovrenos`, `run`, `sbuf`, `search`, `secret`, `seq`, `session`, `set`, `sha1`, `sha256`, `sha384`, `sha512`, `shell`, `simpletest`, `site`, `sock`, `sort`, `sovnet_abi`, `sovproc_abi`, `sovprocess_abi`, `sovservice_abi`, `sovservice_contracts`, `sovstorage_abi`, `sovsys_abi`, `sovsys_kernel_abi`, `sovsyslog_abi`, `sp`, `split`, `stamp`, `stats`, `store`, `string`, `struct`, `sys`, `sys_linux`, `telegram`, `term`, `termkit`, `test`, `time`, `tls`, `tls12`, `tls13`, `token`, `toml`, `tool`, `trie`, `trig`, `tsv`, `tui`, `uid`, `url`, `urlenc`, `user`, `utf`, `vault`, `vec`, `vec3`, `walk`, `wasm`, `web`, `x25519`, `x509`, `x86`, `x86os`, `zzprobe`.

| Gate | Passing controls | Current matching receipt |
| --- | --- | --- |
| arena-arm64-qemu | 1/1 | PASS |
| arena-x64 | 1/1 | PASS |
| debugger | 9/9 | PASS |
| developer-tools | 73/73 | PASS |
| developer-tools-windows | 73/73 | PASS |
| library-apis-arm64-qemu | 11/12 | OPEN / FAIL |
| library-apis-x64 | 12/12 | PASS |
| library-publication | 498/498 | PASS |
| library-roots | 248/248 | PASS |
| library-surface-x64 | 230/230 | PASS |
| lsp-modules | 24/24 | PASS |
| lsp-modules-windows | 24/24 | PASS |
| posix-installers | 19/19 | PASS |
| release-metadata | 33/33 | PASS |
| release-metadata-windows | 33/33 | PASS |
| tooling | 8/8 | PASS |
| upgrade-tls | 1/1 | PASS |

Receipt: [qualification.json](tools/fast/evidence/developer-tools-2026-11-30/qualification.json).
