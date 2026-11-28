# CI qualification on external hardware and guest operating systems

Use the Actions tab in [BMBOMICH/sovren](https://github.com/BMBOMICH/sovren).
A checked-in workflow is a recipe; the workflow run, commit SHA, and fresh
artifact must agree before the verification record changes.

| Check | Workflow and execution scope | Status |
| --- | --- | --- |
| ARM64 native timing and guarded-page BTI | verify-hardware.yml, ubuntu-24.04-arm | pending CI run |
| ARM64 native bootstrap, conformance, dudect and sealed execveat | verify-fleet.yml, ubuntu-24.04-arm, no QEMU in the tested process | pending CI run |
| macOS x86-64 and ARM64 | ci.yml → verify-fleet.yml, `macos-13` and `macos-14`; native-kernel hello plus separate native-compiler lanes | pending CI run |
| FreeBSD, OpenBSD and NetBSD | verify-fleet.yml, actual booted BSD kernels in VM actions | pending CI run |
| DragonFly BSD, Haiku, Redox 0.9.0, and illumos | verify-guest-os.yml, freshly emitted hello in guest VM actions | pending CI run |
| SerenityOS | verify-guest-os.yml, QEMU system with pinned provisioned boot disk | pending CI run |
| SovrenOS | verify-guest-os.yml, QEMU system; scalar, protected-frame and extended ABI cases | pending CI run |
| Eight physical cores | ci.yml → verify-hardware.yml, dedicated bare-metal Linux runner labelled `8-core` | pending runner registration |
| Intel CET | ci.yml → verify-hardware.yml, dedicated Linux runner labelled `cet` with userspace IBT enforcement | pending runner registration |

The arm64 timing lane reports actual runner samples, not measurements for the
i3. Its BTI check requires the valid landing pad to work and the unmarked
indirect target on a guarded page to fault. The CET gate requires a real
control-protection fault. CPU feature flags alone do not satisfy it.

The macOS execution jobs run the exact images emitted on Linux after making
ad hoc signed copies. A successful hello does not qualify the native compiler
corpus. The VM results qualify execution on the named guest kernel for that
fixture, not physical hardware. In particular, Redox 0.9.0 is a distinct ABI
from the older redox_syscall version pinned in this tree. A failure of the
current image under that kernel must remain visible.

## Provision the dispatch-only jobs

- **Physical cores:** Register an otherwise idle bare-metal x86-64 Linux
  runner with at least eight physical cores and the label `8-core`. Give the process affinity on all eight cores
  and cgroup v2 quota of at least eight CPUs, or no quota. Install Python 3,
  GCC, GNU coreutils, util-linux and the GitHub CLI. Extract the official
  GitHub Actions runner into a dedicated unprivileged account's runner
  directory, authenticate `gh` for this repository, and start
  `GH_REPOSITORY=BMBOMICH/sovren RUNNER_ROOT=/path/to/actions-runner
  tools/verification/register_runner.sh 8-core` from the checkout. The helper
  obtains a short-lived registration token, registers an ephemeral runner, and
  starts it. Dispatch **sovren CI** on the default branch with
  `dedicated_hardware` enabled.
- **CET:** Register an Intel x86-64 Linux runner labelled `cet`, with
  CPU IBT and a kernel/loader that enforces userspace IBT for the CET-marked
  executable. Install Python 3, GCC, binutils, GNU coreutils, util-linux and
  the GitHub CLI. Using the same runner setup, start
  `GH_REPOSITORY=BMBOMICH/sovren RUNNER_ROOT=/path/to/actions-runner
  tools/verification/register_runner.sh cet` from the checkout. Dispatch
  **sovren CI** on the default branch with `dedicated_hardware` enabled.
  These self-hosted jobs do not execute pull requests.
- **SerenityOS:** Set repository variables `SERENITY_CI_IMAGE_URL` and
  `SERENITY_CI_IMAGE_SHA256`. Use a BIOS-bootable x86-64 QCOW2 without a
  backing file. Configure the guest's startup to mount the second IDE
  disk's read-only ext2 filesystem at `/mnt/sovren` and invoke
  `sh /mnt/sovren/RUN.SH` with stdout/stderr on COM1. The guest runner
  constructs that disk from the current compiler's output. QEMU has no
  guest network and writes to the boot disk are discarded. Dispatch
  **guest OS qualification** with `serenity` enabled.
- **SovrenOS:** Set `SOVRENOS_CI_INPUTS_URL` and
  `SOVRENOS_CI_INPUTS_SHA256` to an HTTPS archive and its checksum.
  The tar/tar.gz must contain exactly the ordinary files listed by
  `tools/verification/fixtures/sovrenos/inputs.json`, using the listed
  relative paths and no directory entries. The loader verifies the archive
  hash and each member hash before the gate builds the patched kernel
  and boots it. Dispatch **guest OS qualification** with `sovrenos` enabled.

The two archive jobs are skipped until the repository variables name the
configured images and checksums. Neither guest image nor a runner
registration is supplied by this checkout. An iOS simulator or device run
would be a separate qualification; macOS runs do not establish iOS support.
