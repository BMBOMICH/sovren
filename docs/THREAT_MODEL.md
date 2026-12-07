# Threat model — current evidence boundary

## Trust boundaries

Sovren accepts untrusted source text, imported source, output paths, release archives, network responses, and concurrent program inputs. The compiler, runtime, installer, and generated program are separate trust boundaries. The OS kernel, loader, local bootstrap compiler, Python host, and the separately supplied archive digest remain trusted components.

## Current controls and limits

| Boundary | Current control evidenced in source or prior scoped probes | Remaining limit |
|---|---|---|
| Compiler input | Bounded source windows, positioned diagnostics, symbol/value limits, and current lexical `unsafe` checks | R18 found foreign compiler-driver rebuild failures; general hostile-source safety is not certified by a complete current-main CI sweep |
| Generated code | Linux images have hardened ELF layout paths; Windows and Apple writers are retained | Current CI has not completed matching-main validation of every platform; native ARM64 BTI enforcement failed in run `46089913636` on older commit |
| Runtime isolation | Capability grants are explicit; Linux runtime paths use bounded mappings and no executable disk cache | Unsafe code, granted capabilities, compromised kernel, and arbitrary memory corruption remain outside complete proof |
| Secrets and cryptography | P1 fatal-signal cleanup and register erasure; P2 whole-program secret-flow rejection for output, branches, array indices and unsupported escapes; scoped crypto checks | The source pass does not cover arbitrary unsafe, external native or handwritten assembly code. ARM64 flow evidence uses QEMU; no independent audit or end-to-end constant-time proof is claimed |
| Release/update package | Installer verifies pinned member hashes; upgrade verifies archive SHA-256, rejects unsafe ZIP paths, and requires HTTPS | Archive digest is an out-of-band trust anchor; no signed publisher metadata or published release was tested here |
| Control-flow enforcement | Landing pads and hardened image metadata exist | Native BTI failed; CET and hardware IBT enforcement were skipped/unverified |

## CI evidence boundary

Run `46089913636` completed on older commit `b85cdf5043ed0527b819ec3e03b811133a8845e2`; it was cancelled overall, and its full-sweep artifact reports 49/50 checks with `complete_sweep: false`. Matching-main run `46092054306` was queued when this document was refreshed. No claim in the historical run is silently promoted to current-main artifacts.

A compromised compiler, kernel, installer trust root, or supplied archive digest can defeat the controls above. See [SECURITY.md](SECURITY.md), [CURRENT_SCOPE.md](../CURRENT_SCOPE.md), and [OPEN_FAILURES.md](../tools/verification/OPEN_FAILURES.md) for the current boundaries.


Windows secret protection uses VirtualLock, WER exclusions for every locked
region, and a process DACL denying new memory-inspection, injection, handle
duplication and DACL/owner replacement handles. Existing trusted process
handles and enabled SeDebugPrivilege are outside this boundary. These controls
do not make arbitrary privileged dumps equivalent to Linux non-dumpability.
Secret fault handlers execute on a protected alternate stack and erase the
interrupted context, ordinary live stack and final alternate stack before
ExitProcess. Worker TLS owns its cleanup state and retires its mappings.
