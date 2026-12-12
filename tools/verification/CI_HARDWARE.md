# CI qualification on external hardware and guest operating systems

Latest completed detailed CI observations are from run `46089913636` on commit `b85cdf5043ed0527b819ec3e03b811133a8845e2`. They do not certify current-main artifacts. The matching-main run `46092054306` was queued when this table was refreshed.

| Check | Workflow and execution scope | Observed result in run 46089913636 |
|---|---|---|
| ARM64 native timing | verify-hardware.yml, ubuntu-24.04-arm | Passed |
| ARM64 guarded-page BTI | verify-hardware.yml, ubuntu-24.04-arm | Failed |
| ARM64 native bootstrap and conformance | verify-fleet.yml, ubuntu-24.04-arm | Failed |
| macOS x86-64 and ARM64 image execution | verify-fleet.yml | Cancelled; macOS image emission passed |
| FreeBSD, OpenBSD and NetBSD | verify-fleet.yml, booted VM kernels | Failed |
| DragonFly, Haiku, Redox and illumos | verify-guest-os.yml | DragonFly passed; Haiku failed; Redox and illumos cancelled |
| SerenityOS and SovrenOS | verify-guest-os.yml, configured guest inputs | Skipped because inputs were not configured |
| Eight physical cores and Intel CET | verify-hardware.yml, dedicated runners | Skipped; dedicated dispatch was not enabled |

The arm64 timing lane reports actual runner samples. The BTI check requires a valid landing pad to work and an unmarked indirect target on a guarded page to fault. The CET gate requires a real control-protection fault. CPU feature flags alone do not satisfy it.

The macOS execution jobs run exact emitted images after making ad hoc signed copies. A successful hello does not qualify the native compiler corpus. Guest VM results qualify only their named kernel and fixture. A failure of the current image under that kernel remains visible.

## Provision dispatch-only jobs

- **Physical cores:** Register an otherwise idle bare-metal x86-64 Linux runner with at least eight physical cores and label `8-core`; install the documented dependencies and start `tools/verification/register_runner.sh 8-core` from the checkout. Dispatch `sovren CI` on the default branch with `dedicated_hardware` enabled.
- **CET:** Register an Intel x86-64 Linux runner labelled `cet` with hardware and kernel userspace IBT enforcement, then use `tools/verification/register_runner.sh cet` and dispatch the dedicated-hardware workflow.
- **SerenityOS:** Set `SERENITY_CI_IMAGE_URL` and `SERENITY_CI_IMAGE_SHA256` to a BIOS-bootable x86-64 QCOW2 and checksum, then dispatch guest qualification with Serenity enabled.
- **SovrenOS:** Set `SOVRENOS_CI_INPUTS_URL` and `SOVRENOS_CI_INPUTS_SHA256` to the exact fixture archive and digest, then dispatch guest qualification with SovrenOS enabled.

The guest image jobs are skipped until the repository variables name configured images and checksums. An iOS simulator or device run is a separate qualification; macOS runs do not establish iOS support.

R8 scaling measurements use `tools/fast/p5_scaling.py --pin --output /tmp/eight-core-scaling.json`. Each count (1, 2, 4, 8) receives an explicit CPU mask, choosing distinct physical cores before sibling logical CPUs. Reports retain the command and affinity per sample group. A local result on four physical cores does not qualify the dedicated eight-core lane.
