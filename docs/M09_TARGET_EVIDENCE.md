# Target image, loader, and ABI evidence

The qualification tools keep the original 39 registered targets and six
discovery categories visible. Structure, successful loading, continued
execution, and hardware enforcement are separate observations. The format
fixture does not qualify the full 233-case language corpus or any native
target's ABI.

## Reproduce the format stage

Use the original `target-validation-plan.json`, the private M05 pack overlay
and untouched release packs from the baseline checkout. The overlay index
pins both changed and unchanged packs. An unchanged pack is used only if
its bytes match that index. These are unpromoted inputs.

```sh
python3 -B tools/qualification/target_formats.py \
  --target-plan "$ORIGINAL_TARGET_PLAN" --pack-preview "$M05_PREVIEW" \
  --linux-backend "$LINUX_MAINTAINED_CANDIDATE" --evidence "$NEW_FORMAT_DIR"
```

The ELF, Mach-O and PE paths invoke GNU readelf or LLVM tools. Wasm images
use wasm-tools validation; the WAT lane preserves the original text and
the external assembler's binary as separate artifacts. The Mach-O check
recomputes the embedded SHA-256 CodeDirectory page hashes. That is not
Apple signature authority, entitlements validation or native execution.
MenuetOS and SovrenOS currently get header observations only in this
test. They remain incomplete and make the format command return nonzero.

## Reproduce the loader and ABI stage

```sh
python3 -B tools/fast/p5_ffi.py --compiler "$LINUX_MAINTAINED_CANDIDATE" --output "$FFI_JSON"
python3 -B tools/fast/build_shared.py --arch x64 -o "$X64_SHARED_EMITTER"
python3 -B tools/fast/build_shared.py --arch arm64 -o "$ARM64_SHARED_EMITTER"
python3 -B tools/qualification/linux_shared_object_oracle.py \
  --arch x86_64 --compiler "$X64_SHARED_EMITTER" --evidence "$NEW_X64_DIR"
python3 -B tools/qualification/linux_shared_object_oracle.py \
  --arch aarch64 --compiler "$ARM64_SHARED_EMITTER" \
  --kernel "$AARCH64_GUEST_KERNEL" --evidence "$NEW_ARM64_DIR"
```

The C loader calls the documented `int64_t sovren_main(void)` entry. GCC
compiles the independent reference. The suites compare exact signed
64-bit returns and process output, including results larger than a
32-bit value. Both loaders must reject an invalid image and the missing
legacy `main` symbol. The x64 suite also exercises the emitted SIMD
and `--no-simd` objects through the loader on baseline and AVX2 QEMU
profiles. A dynamic loader does not enter the generated `_start`, so the
shared x64 writer uses a CPU and OS capability check at the call boundary.

To repeat the ARM64 C loader probe on actual target hardware, copy the
unchanged shared object, `probe.c` and source/receipt hashes to the target.
Compile the same harness with that host's GCC and use the recorded
input values. For the first fixture:

```sh
gcc -O2 -Wall -Wextra -Werror probe.c -o loader -ldl
gcc -O2 -Wall -Wextra -Werror -DREFERENCE probe.c -o oracle
./oracle 0 1 > expected.txt
./loader --normal "$PWD/scalar-0.so" > actual.txt
cmp expected.txt actual.txt
```

For final Linux ARM64 acceptance, add native startup failure, seccomp and
BTI kernel results from the native lanes in `verify-hardware.yml`. On
CET-capable x86-64, run `tools/verification/strict_metrics.py --profile
cfi-hardware` with the exact emitted artifact. GNU properties and QEMU
success do not replace these checks.

For Apple, use the matching OS, SDK and architecture lanes in
`verify-fleet.yml` and the unchanged signed artifacts from the exact source.
Run actual signature validation, loader execution, and denial controls.
The macOS lane does not qualify iOS, watchOS, tvOS, visionOS or simulator
targets. Run the native Windows and Store package lanes on actual Windows.
For Unix-derived and other guest targets, use the pinned runner/kernel and
commands in `verify-guest-os.yml`; modeled system calls do not establish a
target kernel result.

## Join evidence

Use `tools/qualification/target_evidence.py` with the original target plan,
M00 support inventory, format and loader receipts, and the separate M05
and M06 receipts. The join verifies raw artifacts and keeps each fixture's
compiler hash, environment and validation stage. It does not certify the
final integrated source, second host, or untested hardware.
