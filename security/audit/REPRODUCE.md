# Reproduction

Use a clean checkout of the P7 commit under `/tmp` on x86-64 Linux, Python 3.11+
and these tools: gcc, binutils, gcc-aarch64-linux-gnu,
binutils-aarch64-linux-gnu, qemu-user, strace, util-linux, gzip and tar.
The verifier uses only the Python standard library. No packages or datasets
are fetched by the verification commands. The upstream dudect header is vendored
and pinned; ARM adaptation modifies only a temporary counter/header copy.

```sh
python3 -B security/audit/verify.py --profile manifest --output /tmp/audit-manifest.json
python3 -B security/audit/verify.py --profile portable --output /tmp/audit-portable.json --bundle /tmp/sovren-security-audit.tar.gz
python3 -B security/audit/verify.py --profile runtime --output /tmp/audit-runtime.json
python3 -B security/audit/verify.py --profile arm64-faults --output /tmp/audit-arm-faults.json
```

Portable runs P3 frames, x86 inline cookie encodings/faults, entropy seed checks,
P4 CET structure, P5 QEMU runtime/dudect and P6 cross inspection. Each gate
constructs fresh sources/images; no historical result controls its outcome.
Snapshots in corpus/ are checked against their source generators. Runtime
runs the already-maintained P1/P2 flow, memory, IO, privacy and contract sections
on both ISAs. ARM fault shards exercise the actual checker with every single-bit
cookie corruption. These longer profiles are explicit and fail on any error.
Output sibling directories preserve fresh receipts; portable also preserves
desktop-artifacts and its exact SHA manifest for transfer to native hosts.

The tar.gz option creates a deterministic archive of all manifest-listed inputs
plus the manifest. To reproduce standalone, extract it then initialize a local
Git repository and commit the extracted files with `git add -f .` followed by
`git commit` (receipts record HEAD). The full
source, runtime, libraries and shipped compiler binaries are included. Archives
are integrity inventories, not signed releases. Every run records new timing
samples, so receipts and statistical values are expected to differ.

On Linux AArch64 with hardware BTI and the native C compiler:

```sh
python3 -B security/audit/verify.py --profile arm64-native --output /tmp/audit-native-arm.json
```

On the dedicated Intel CET runner, use the checked-in CI commands:

```sh
python3 -B tools/verification/security_cet.py --output /tmp/cet-structure.json
python3 -B tools/verification/strict_metrics.py --profile cfi-hardware --output /tmp/cet-hardware.json
```

Transfer the portable run's desktop-artifacts directory without changing its
files. From this checkout on native Windows x64 (Python 3):

```powershell
python -B tools/verification/security_desktop.py --mode windows --artifacts C:\audit\desktop-artifacts --output C:\audit\P6-windows.json
```

On matching macOS, choose x86_64 or arm64. The gate verifies the original code
signature, CS_RUNTIME, SHA manifest and execution; it never re-signs artifacts.

```sh
python3 -B tools/verification/security_desktop.py --mode macos --arch arm64 --artifacts /tmp/desktop-artifacts --output /tmp/P6-macos.json
```

CI entrypoints: `security-audit`, `security-frames`, `security-cet`,
`security-arm64`, `linux-arm64`, `security-desktop` and
`security-desktop-native` in ci.yml/verify-fleet.yml; `cet` and native BTI
controls in verify-hardware.yml. Receipts say which mode actually ran. Queued
native work remains pending; rerun and attach successful exact-commit results
before claiming the related native property is qualified.

The manifest intentionally pins the complete tracked source and tool inventory,
plus the named historical security receipts. It excludes scratch work and
unrelated benchmark receipts. After reviewing changed dependencies, run
python3 -B security/audit/update_manifest.py and review the manifest diff.
Normal verification never refreshes or repairs hashes.

Failure receipts retain child exit codes, output tails and any completed child
receipts. A failed or timed-out gate is never promoted to a passing profile.
