# Sovren

**v0.1.0 — early public alpha.** Sovren is a small, self-hosting systems
language and compiler. The current tree ships native Linux compilers for
x86-64 and ARM64, a standard library, and a reproducible master gate. This is
an early release for developers who want to evaluate the language, run the
tests, and report what breaks.

> Sovren is not production-ready and its cryptography has not been
> independently audited. Treat the alpha as an evaluation release.

## What works today

- A self-hosting compiler for Linux x86-64 and Linux ARM64.
- Static PIE (`ET_DYN`) executables with W^X segments and a non-executable
  stack.
- Checked integer arithmetic, bounds checks, and explicit `unsafe` blocks.
- Whole-program dead-code elimination, tail-call reuse, and direct `.sov`
  compilation without manifests or project files.
- A C FFI with System V AMD64 and AAPCS64 calling conventions.
- First-party libraries for strings, files, memory, hashing, AES, ChaCha20,
  Poly1305, X25519, RSA, RSA-PSS, ECDSA P-256, Ed25519, TLS 1.3 record
  parsing, and PKIX chain validation.
- Reproducible fixed points: the shipped compiler rebuilds itself to the
  same bytes.

Only Linux x86-64 and Linux ARM64 are validated in this alpha. The older
cross-target material in the repository is historical and is not part of the
v0.1.0 public support claim.

## Build and run

From the repository root:

```sh
./sov --version
./sov build tests/hello.sov -o hello
./hello
./sov run tests/hello.sov
./sov check tests/hello.sov
```

`build` writes an executable, `run` compiles to a private temporary
directory and forwards the program's exit status, and `check` performs the
full parse/type/exhaustiveness/reachability pass without promising a runnable
artifact.

A minimal program is:

```sov
main:
    print "hello from Sovren"
    return 0
```

Compile it with `./sov build hello.sov -o hello`.

### Tests

A test file may be a normal program, a file named `*_test.sov` /
`test_*.sov`, or a file containing `test_*` tasks:

```sov
test_addition:
    return 0
```

```sh
./sov test tests/hello.sov
```

`test` prints per-test results and a final `tests: N passed, M failed` line.
It exits `0` only when every discovered test passes. Point it at a directory
when that directory contains tests intended to run in the current environment;
the historical kernel fixtures are not all runnable on a normal Linux host.

### Verification sweep

Every change must leave the targeted sweep green. It runs each gate as a fresh
process with no disk cache and prints one line per check with its wall time:

```sh
python3 tools/fast/fast_verify.py            # selfhost, conformance, sugar, containers, goose, nocache
python3 tools/fast/fast_verify.py --list     # show the checks
sh bootstrap.sh                              # two-generation self-host gate on both ISAs
python3 tools/fast/goose.py                  # Goose-16 differential vs independent C twins
```

The measured table and the open defects the sweep currently reports are in
[VERIFICATION.md](VERIFICATION.md).

## CLI

```text
sov build <file.sov> [-o out] [--target t] [--unsafe] [--no-simd]
sov run   <file.sov> [-- <args...>]
sov check <file.sov>
sov test  <file_or_dir>
sov --help
sov --version
```

- `-o` selects the output path for `build`.
- `--target arm64` selects the ARM64 compiler on an ARM64 host.
- `--unsafe` disables compile-time checked arithmetic for the build.
- `--no-simd` keeps the portable byte-loop kernels instead of AVX2 kernels.
- `sov check` exits `0` for a valid program and `2` with a
  `file:line:column: error:` diagnostic for an invalid one.

## C FFI

FFI programs load a shared object and call its C ABI directly:

```sov
use cffi

main:
    h: c_open("/lib/x86_64-linux-gnu/libc.so.6")
    if h is 0
        return 1
    strlen: c_find(h, "strlen")
    print c_call1(strlen, "hello from C")
    return 0
```

The equivalent ARM64 libc path is
`/usr/aarch64-linux-gnu/lib/libc.so.6`. Use `cfunc(pointer, args...)` for the
low-level call; `c_call0` through `c_call6` are convenience wrappers.
Unresolved libraries and symbols fail closed, and `CAP_FS` is enforced before
the loader opens a file.

## Standard library

The `library/` directory contains the source for the supported modules,
including:

- `string`, `mem`, `file`, `sys`, `arg`, `num`
- `sha256`, `sha512`, `sha384`, `hmac`, `aes`, `chachapoly`, `x25519`
- `bigint`, `p256`, `ed25519`, `x509`, `tls`
- `cffi` and `cshim` for the C ABI

Libraries are plain `.sov` source. There is no package manager, lock file, or
manifest. Add `use <name>` and compile directly.

`rsa` is intentionally absent: the previous inventory named a module that was
not present, and this tree has no verified constant-time RSA implementation.

## Security

Sovren binaries use W^X page permissions, ET_DYN PIE layout, a non-executable
stack, automatic zeroing of reclaimed memory, `mlock` and
`PR_SET_DUMPABLE=0` hardening, and `CAP_*` capability checks. The compiler
fails closed on unresolved runtime helpers and invalid memory operations.

The built-in cryptography and TLS 1.3/PKIX implementation have **not** been
independently audited. Do not use this alpha to protect production secrets,
long-lived keys, or safety-critical systems. See [`SECURITY.md`](SECURITY.md)
for reporting guidance and the exact security boundary.

## License and notices

Sovren is source-visible proprietary software under [`LICENSE`](LICENSE).
Programs you write in Sovren remain yours as described by that license.
Third-party material, including public-domain font data and RFC/NIST test
vectors, is recorded in [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).

## Status

The current master gate result is recorded in the repository and is expected
to be reproduced with:

```sh
python3 tools/fast/master_gate.py --quick
```

A passing gate proves only the behavior covered by that gate. It is not a
general production-readiness, hardware-certification, or security-audit
claim.
