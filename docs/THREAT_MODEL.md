# Threat model — current evidence boundary

## Trust boundaries

Sovren accepts untrusted source text, imported source, output paths, release archives, network responses, and concurrent program inputs. The compiler, runtime, installer, and generated program are separate trust boundaries. The OS kernel, loader, local bootstrap compiler, Python host, and the separately supplied archive digest remain trusted components.

## Current controls and limits

| Boundary | Maintained source control | Remaining evidence requirement |
|---|---|---|
| Compiler input | Bounded source windows, positioned diagnostics, symbol/value limits, and lexical `unsafe` checks | General hostile input safety requires compiler and target specific negative tests. |
| Generated code | Linux has hardened ELF layouts; Windows and Apple have separate writers | Match the emitted image and target loader to each structural and enforcement result. |
| Runtime isolation | Explicit capability grants, bounded Linux runtime mappings, no executable disk cache | Kernel enforcement and failure propagation must be checked under each declared profile. See [ARM64 security verification](ARM64_SECURITY_VERIFICATION.md) for the ARM64 startup scope. |
| Secrets and cryptography | Fatal-signal cleanup paths, secret flow rejection for output, control, and escape, and scoped crypto checks | Arbitrary unsafe, external native and assembly code are outside the flow pass. End-to-end constant time and independent third-party review remain separate obligations. |
| Release/update package | Installer checks pinned hashes; upgrade checks the archive digest and HTTPS and rejects unsafe ZIP names | The archive digest remains an out-of-band trust anchor. Qualification requires the exact package and publisher trust path. |
| Control-flow enforcement | Landing pads and hardened image metadata | BTI, CET, IBT and other hardware enforcement require matching native hardware and loader/kernel receipts. |

## Historical CI observation

Run `46089913636` at `b85cdf5043ed0527b819ec3e03b811133a8845e2` was cancelled;
its full-sweep artifact records 49/50 checks with `complete_sweep: false`.
ARM64 BTI enforcement failed in that run and CET/IBT were skipped or
unverified. Run `46092054306` was queued when the earlier note was written.
R18 recorded foreign compiler rebuild failures in that audit series. These
reports are scoped to their original inputs. [CURRENT_SCOPE.md](../CURRENT_SCOPE.md)
and [VERIFICATION.md](VERIFICATION.md) identify applicable newer evidence.

A compromised compiler, kernel, installer trust root, or supplied archive digest can defeat the controls above. See [SECURITY.md](SECURITY.md), [CURRENT_SCOPE.md](../CURRENT_SCOPE.md), and [OPEN_FAILURES.md](../tools/verification/OPEN_FAILURES.md) for the current boundaries.


Windows secret protection uses VirtualLock, WER exclusions for every locked
region, and a process DACL denying new memory-inspection, injection, handle
duplication and DACL/owner replacement handles. Existing trusted process
handles and enabled SeDebugPrivilege are outside this boundary. These controls
do not make arbitrary privileged dumps equivalent to Linux non-dumpability.
Secret fault handlers execute on a protected alternate stack and erase the
interrupted context, ordinary live stack and final alternate stack before
ExitProcess. Worker TLS owns its cleanup state and retires its mappings.
