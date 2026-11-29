# Compiler packaging

The installed native executables are self-hosted modular core drivers. Their
100,000-byte budget applies to each core, not to the complete installation.
The CLI and target dispatcher load a pinned, read-only native compiler engine
from `compilers/drivers/`. The engines contain the full frontend, optimizers,
emitters, OS templates and original runners. They are explicit release inputs,
not stored translations of user sources. No C compiler or linker runs during
normal compilation.

`tools/fast/driver_packs.py` generates deterministic host driver sources from the
maintained Sovren loader and the versioned pack index. Both the core and full
backend retain separate exact three-generation bootstrap proofs. The Linux x64
core dispatches all 39 retained output-target packs; native ARM64 and Windows
cores load their matching native engines. This host inventory does not certify
execution on all foreign kernels.

Linux validates the exact length and SHA-256 under a read lease, then executes
the same open descriptor. Where a lease is unavailable, it copies to a sealed
anonymous memfd, hashes that immutable snapshot and executes its descriptor.
If the caller also has a file-size limit smaller than the engine, the x64
loader forks a child that uses TRACEME and stops at the kernel exec trap. The
parent hashes the same descriptor again while executable write-denial holds
the inode, then detaches. A parent-death signal and EXITKILL protect the child
until validation completes. File-size limits are never raised. The loader-only
runtime permits only TRACEME, SETOPTIONS and DETACH; the backend installs the
ordinary runtime policy before processing source. Rebuilding this x64 loader
requires the maintenance flag `--driver-core --unsafe --allow-fs`. Normal
compilation and backend bootstrap use the ordinary runtime and default passes.
There are no persisted extraction files. Windows retains a read-only handle
that denies writes and replacement while validating and running the PE engine
through `CreateProcessW`. Missing, truncated, modified or wrong-host packs fail
closed. Discovery uses executable ancestry, or the current installation root
for scratch bootstrap drivers; it does not consult PATH or an environment
configuration. Help and version remain available without packs.

`pack_compiler.py` remains an identity Flat-ELF maintenance transform that
validates load permissions, page aliases, NX, PIE and control-flow notes. It
is applied independently to a core or engine; it does not bundle engine bytes
inside the size-limited core. Historical LZMA/BCJ sources and `UPSTREAM.json`
remain for provenance and legacy unpacking only.
