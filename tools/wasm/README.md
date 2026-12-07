# Static WebAssembly runtime

The maintained frontend produces an in-memory native image. The typed writer
statically lowers its instructions into Wasm. Generated programs do not decode
native instructions at runtime.

Every guest scalar, vector, stack, REP and atomic memory operation calls the
private Wasm memory guard before accessing linear memory. Addresses retain
their full 64 bits until validation, including in memory32 profiles. The guard
checks every crossed 4 KiB page against a permission map. Executable ELF loads
are guest read-only. Dynamic executable mappings are refused; native code bytes
in linear memory are never executed.

The permission map occupies 0x5000000..0x5400000, one byte per page for a
16 GiB virtual ceiling. Its initial data segment covers the first 128 MiB;
remaining entries start at zero. The dispatch table and execution contexts
also have no guest mapping. Trusted runtime services update permissions for
anonymous mappings, mprotect and rounded munmap ranges. Host calls that read
or write guest buffers apply the same permissions. A trusted embedder can
inspect Wasm memory; the model protects guest execution from modifying the
runtime's private regions, not an embedder from itself.

Node and standard WASI services provide cooperative guest threads, per-context
TLS, futex waits/wakes and clone completion IDs. Clearing a completion ID wakes
joins only after the child finishes its guest instructions. This is engine
execution, with no claim of native OS threads. The shared-memory profile also
contains genuine Wasm atomics; the separate worker gate checks concurrent
updates in four engine workers.

build_wasm_helpers.py regenerates helper bytes from WAT, including memory64
bodies. translate_wasm.py regenerates the pure Sovren writer from the typed C
oracle. wasm_language.py executes the same 116 maintained module, generic,
thread and semantic cases in each of ten profiles. The component command
adapter exposes success/error, so nonzero guest statuses map to process status
1 there. wasm_memory.py independently supplies native instruction fixtures
for permitted accesses and protection faults across all ten profiles.
