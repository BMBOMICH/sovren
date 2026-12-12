# Canonical reproduction for the ten bridged compiler packs

The release recipe for the Windows PE emitter and the nine bridged ELF/SXE
emitters starts at tools/fast/native_core.sov. The target transforms and bridges
live in tools/fast/build_windows_full.py and tools/fast/build_foreign.py.
Generate in scratch and review the compiler and source together. Compiling the
baseline's saved per-target files or running the historical port task snapshots
does not regenerate the current source. The retired Windows native core is not
the Linux-hosted PE emitter.

The release comparison uses the indexed Linux x86-64 backend as the explicit
bootstrap compiler. Windows passes --unsafe; the nine foreign hosted compiles
do not. Retaining generated foreign source selects the canonical runtime path.
SovrenOS uses tools/fast/rt_sovrenos.sov; the other runtimes use their target path.

## Reproduce without installation

Run from each of two separate source paths on each qualifying host. Use new
artifact directories each time:

~~~sh
ulimit -v 1048576 -c 0
python3 -B tools/fast/driver_reproduction.py \
    --artifacts /var/tmp/sovren-driver-build-a \
    --output /var/tmp/sovren-driver-build-a.json
~~~

Use an independent x86-64 Linux host and the exact Ubuntu toolchain in
tools/fast/targets/bridge-toolchain-ubuntu-24.04.json. Match both the recorded
package versions and executable and shared library hashes. GCC's freestanding
preprocessor dependencies must resolve within the pinned source inputs.
The receipt records the GCC frontend, assembler, linker, sysroot, commands and
exit statuses. The strace output preserves the actual subprocess flags and
bootstrap compiler.

Reproduction requires two fresh successful builds per target, identical raw
compiler and source bytes, and matching indexed compiler and retained source
bytes. Compare across paths and hosts with cmp, including source and runtime
outputs. The gate exits 1 if even a stable candidate differs from the indexed
artifacts. A candidate installation must update the source, pack inventory,
host launchers, release pins and artifact evidence together. These builders and
gates only write candidates and receipts.

## Validate generated programs

The C oracle in tools/fast/fixtures/driver_oracle.c is independently compiled
by GCC (and by MinGW for Windows). Compare the exact process exit and raw stdout
and stderr for eighteen signed value cases. Each driver must also reject a
malformed program without writing an image.

~~~sh
python3 -B tools/fast/driver_independent_oracle.py \
    --candidates /var/tmp/sovren-driver-build-a \
    --artifacts /var/tmp/sovren-driver-oracle-a \
    --output /var/tmp/sovren-driver-oracle-a.json
~~~

The default Linux lanes model a foreign ABI. To run under a real kernel, pass
--runners with a JSON map from target name to an explicit argv prefix and scope
label. The program path is appended to the prefix. The runner must execute the
supplied image and return its raw streams and status. Retain the runner, kernel,
loaded image, transport and oracle identities independently. For SovrenOS use
tools/verification/sovrenos_oracle_runner.py --artifacts DIRECTORY. For the
local Windows mode use an artifact folder on /mnt/c and the installed MinGW
cross tools; the report identifies that execution through WSL interop. Neither
dispatch through the same pack nor agreement between compiler builds proves
independent correctness.

## Explain the baseline mismatches

At revision 6f5b65d43d3713f647492df4d6cc827e6890d869, the old retained source
failed to defer two reservation releases until code slice growth; a side table
could consume them first. The canonical source added the old is code condition
to the pending release guard. The saved per-target metadata constants also
predate that revision.

DragonFly, FreeBSD, Haiku, illumos, NetBSD, OpenBSD, Redox, SerenityOS and
SovrenOS reproduce raw from their unchanged saved source with the baseline Linux
seed. Regenerating the source changes the guard and helper metadata in all nine.
The Windows pack reproduces from its unchanged saved PE source only with the
PR #101 (ae35ca04) Linux launcher and backend and --unsafe. Neither --allow-fs
nor the newer seed recreates that pack. The saved Windows source diff contains
the same guard and metadata changes. These baseline explanations do not qualify
current-source artifacts or replace the target-native acceptance lanes.


## CPU model entropy boundary

The independent CPU model now distinguishes OpenBSD's zero-returning
getentropy syscall from a byte-count API and models Redox 0.5.4's `rand:`
scheme with a host entropy descriptor. Its Redox exit conversion decodes
the native wait-status argument before returning a process exit status.
These are explicit model semantics. They do not establish that an advertised
target kernel loads the artifact or enforces its policy.

The environment variable `SOVREN_MODEL_ENTROPY` selects `normal`, `error`,
`eof` or `partial` for deliberate model fault injection. In OpenBSD's
all-or-error getentropy API, every nonnormal choice represents an error.
In Redox's descriptor API, EOF and a three-byte read exercise distinct
short-seed failures. The startup seed must trap before application output.
The original failed model receipts are retained with their original identities.
