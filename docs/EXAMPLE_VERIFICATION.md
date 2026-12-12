# Verify the canonical syntax examples

The example gate reads the Sovren fences directly from
[SYNTAX.md](SYNTAX.md) and [RUNTIME_MODEL.md](RUNTIME_MODEL.md).
[The manifest](syntax_examples.json) names each case, target, and independent
expected output or diagnostic. Examples with more than one source file, such
as the module example, share one case identity. Grammar tables are notation;
old snippets and dated results are kept in the linked history pages.

Run from the repository root. Each evidence directory must be new.

```sh
python3 -B tools/verification/docs_examples.py --inventory
python3 -B tools/verification/docs_examples.py --target linux --evidence-dir /tmp/sov-docs-linux
python3 -B tools/fast/fast_verify.py --only docs_examples_linux
```

The Windows lane must run its PE images using the native Windows loader.
From WSL, give the gate an existing writable directory on the Windows drive.
The default compiler resolves the Windows pack through the shipped dispatch.

```sh
python3 -B tools/verification/docs_examples.py --target windows --windows-scratch /mnt/c/path/to/scratch --evidence-dir /tmp/sov-docs-windows
```

The ARM64 lane requires a Linux AArch64 kernel for the full-system guest.
See [ARM64 security verification](ARM64_SECURITY_VERIFICATION.md) for the guest
kernel and compiler requirements. The FFI fixture invokes the guest glibc
loader explicitly, using the AArch64 libc from `--arm64-sysroot`. This is
guest-kernel and FFI evidence. It does not qualify a native ARM64 device or
the installed `PT_INTERP` lookup.

```sh
python3 -B tools/verification/docs_examples.py --target linux/arm64 --arm64-kernel /path/to/kernel --compiler /path/to/Sovren-ARM64-backend --evidence-dir /tmp/sov-docs-arm64
```

Each target receipt records the whole discovered denominator and the rows
actually run. A positive case needs a valid image for the selected target,
normal exit and exact output. A rejection needs the matching positioned
compiler diagnostic and no emitted image. It does not pass on timeout, launch
failure, or wrong format. An unselected target row remains separate.
