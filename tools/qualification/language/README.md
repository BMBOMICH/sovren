# Language qualification hosts

These are validation tools. Shipping WebAssembly compilers statically lower
every source program and use the host services in
`compilers/webassembly/shared/sovren-runtime.mjs` or standard WASI.
They do not interpret guest instructions at runtime.

The generic host models Linux service selectors; standard WASI and the
component host use Wasmtime. Browser/edge/Emscripten wrappers run with Node
and the shipping JavaScript services. OS models are qualification boundaries,
and are not claims of native platform or device certification.
