# Linux capability policy decision

The maintained Linux policy is to choose filesystem and network grants at build
time, or in a trusted launcher which selects the build profile before it forwards
any application arguments. Generated program argv and environment are data. They
cannot add permissions. An application's argument separator should be interpreted
by the application and should have no effect on runtime permissions.

The maintained x86-64 and ARM64 Linux runtimes now take grants only from
the built image. The generated loader runtime has the same argv policy.
Rebuilt compilers and dispatchers need an explicit filesystem grant in their
own build profile. Existing shipped images retain their recorded behavior
until a separately verified package integration replaces them.

## Scope and meaning

| Input | Retained baseline runtime | Maintained Linux runtime |
| --- | --- | --- |
| Decided compiler filesystem or network grant | Baked into program | Baked into program |
| Application argv, including tokens after its separator | Exact legacy tokens can add permissions | No authority |
| Compiler output option -o | Selects a build output. The same token in application argv can add a filesystem grant today. | Selects a build output only |
| Existing descriptors and inherited kernel restrictions | Part of trusted caller state | Part of trusted caller state |
| Runtime filter installation failure | Exit before running application code in the tested lanes | Same, including for explicitly granted profiles |

Filesystem and network grants expose selected syscall families. They do not
select a file allowlist or a specific peer. Loader actions and trusted native
libraries used during startup are outside the poststartup restriction.
Passing unsafe source checks does not itself grant a capability. A local
kernel can refuse an otherwise granted operation and the error must remain
visible. Foreign targets need their own loader and kernel qualification.
Neither a capability predicate in a library nor a cross compiler run proves
kernel sandbox support on those targets.

## Independent observations

A controlled host/guest probe builds all four combinations of baked grants.
It exercises runtime combinations in both orders, repeated and malformed
tokens, bare output tokens, input on either side of the separator, and
nonoption text. It compares exactly what the application receives. It also
rejects six malformed compiler invocations without producing an image.

The probes only read a dedicated scratch sentinel or create and close an
unbound local UNIX socket. No connection or endpoint is used. The C control
shows that the resources exist in the test environment. A separately
compiled C FFI helper checks the kernel's poststartup denial and permitted
access results alongside direct syscall and library wrapper cases. Spawned
workers exercise inherited grants. An absent scratch file returns ENOENT
when the call is otherwise permitted. On x64, a system-call tracer injects
dumpability, no_new_privs and seccomp-installation errors and checks that
startup terminates with status 79 before the first application marker.

The paired run matched the legacy oracle on 173 checks for each lane.
The proposed argv policy matched only 103 of 173 for each lane. The ARM64
lane is a real Linux kernel under QEMU system emulation. It does not establish
native ARM64, Apple, Windows, Wasm, or other platform acceptance.

A subsequent run against rebuilt x64 and ARM64 candidates passes all 173
baked-policy checks in each lane, including the FFI and spawned-worker cases.
The x64 startup-error controls also pass. The exact candidate identities and
raw stdout/stderr belong to the per-run receipt; these observations do not
change the separate package or native-target acceptance obligations.

## Build integration and regression requirements

1. Use baked bits as the only authorization input on maintained Linux
   generated startup paths. Keep application argv intact. Include the x64
   driver runtime generation path and the ARM64 runtime.
2. Keep compiler output selection separate. Build compilers which need output
   access with an explicit baked filesystem grant. Loader diagnostics,
   compile, run, bootstrap and package tests must distinguish this inherited
   compiler grant from application grants.
3. Shift tests that intentionally permit an operation to build an explicitly
   granted image. Keep negative runtime argv and alternate syntax cases. Check
   compiler options, required privileges and fail-closed installation
   separately. Never make removal of a grant cause fallback to an unsandboxed
   runner.
4. Require the baked-only oracle on the exact integrated artifacts plus native
   target qualification. The legacy oracle exists to retain the baseline
   observation. It cannot qualify the proposed policy.

## Reproduce

Run with new evidence directories. The first command is baseline observation.
Using --expect baked requires the maintained policy and retains the same
negative rows. Pass explicit rebuilt compiler paths to qualify current code.

    python3 -B tools/verification/capability_matrix.py --expect legacy --arm64 /absolute/path/to/arm64-compiler --kernel /absolute/path/to/arm64-kernel --evidence /tmp/legacy-capability-matrix

On a native Linux AArch64 runner with GCC, strace and permission to trace a
child, omit the kernel and use the exact candidate compiler:

    python3 -B tools/verification/capability_matrix.py --native-arm64 --expect baked --arm64 /absolute/path/to/arm64-compiler --evidence /tmp/native-capability-matrix

Run tools/verification/security_arm64_startup.py as a separate prerequisite
for the full native ARM64 sandbox allocation and startup error matrix.
