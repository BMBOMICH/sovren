# Native P5 value stage — wt-7

Scope: Linux x86-64 canonical core and runtime. All additions parse directly
and emit native code/IR within the existing single mode. No generated source,
translation cache, result cache, or extra optimization flag is introduced.

## Implemented in this stage

- Explicit fixed-width scalar constructors, physical array/field widths,
  checked integer narrowing, unsigned arithmetic/comparison/printing, f32
  rounding, and f64 conversions from signed/unsigned integers.
- Owned typed scalar arrays, checked byte slices with explicit unsafe backing
  provenance, typed scalar-field reference structs, and checked indexing.
- One-scalar-payload sum variants, arm-local bindings, owner-based exhaustive
  match, existing dense jump tables and sparse fallback, and primitive `?`
  for concrete Option/Result schemas.
- Typed native function references, copied scalar captures with heap-owned
  environments, typed invocation, repeat, forever, owned validated UTF-8.
- Rejection of typed forward-call retyping, secret output/publication through
  the new value paths, aggregate secret declarations, and private constructors.
- The earlier arithmetic-series optimization no longer builds source strings
  or reparses statements. It emits primitive operations directly.
- Defers compile their simple statement once into a native block and call it
  in LIFO order at exits. The inherited deferred-source reparse is removed,
  as are the noncanonical do/print-times forms.
- Buffered native output now participates in branch/call relocation, fixing
  displaced output calls after function layout relaxation. Native stop is an
  observable terminator and flushes through a registered relocation.

`SYNTAX.md` is the canonical grammar and records all bounds and restrictions.
The 512-task retained fixture now uses `corpus_fn_*` names because f32/f64 are
reserved scalar constructors; its call depth, arity and expected output remain
unchanged. The hello fixture uses canonical `repeat 3:` with the same
three output lines after removal of print-times syntax.

## Explicitly incomplete requested work

This commit is a value-system foundation, **not completion of Agent 7's full
assignment**. The following have no completion or performance claim:

- Bounded generic IR monomorphization, traits/interfaces, generic Option/Result.
- Nested aggregate payloads/fields, recursive ownership, aggregate captures,
  structural function signatures, general iterators, and a full lifetime model.
- Typed exceptions now pass the native effect gate described below.
- State-machine async and a measured linear scaling target through eight threads;
  clone/futex threads, scalar channels and per-thread arenas are now implemented.
- Scalar extern C ABI, .so linking and loader-enforced RELRO/NOW now pass
  the 20-case native FFI gate; variadic/aggregate C signatures remain excluded.
- ARM64 propagation or any other target rollout, float-to-integer conversion,
  whole-object secret locking/wiping, and complete control-flow return typing.
- Translation/execution speed promotion, a compiler-size target, or a fresh
  whole-repository release certification.

The ARM64 core and ARM64 shipped compiler are unchanged by this
x86-64 value stage. The existing runtime layout and compiler optimizations
outside the new opaque aggregate emitters retain their existing mechanisms.

## Fresh validation

Run every build/check inside:

```sh
flock -w 300 /tmp/sovren_wsl.lock bash -lc "cd /root/wt_7 && ulimit -v 1048576 && ulimit -c 0 && timeout -k 2s 15s python3 tools/fast/p5_values.py"
```

The value gate creates fresh source/images inside a TemporaryDirectory and
removes it afterward. Child processes have a four-second timeout in addition
to the enclosing fifteen-second timeout and inherited 1 GiB address-space cap.
`PYTHONDONTWRITEBYTECODE=1` is used for project Python checks.

Fresh checks on November 27, 2026 (local date), under the shared lock and
required memory/deadline limits:

- P5 native value gate: **175/175** positive, rejection, and runtime-trap cases.
- Retained native conformance: **58/58**. This is the retained native corpus,
  not the complete 233-case language population.
- Specialization and native match: **32/32**, including dense/sparse dispatch,
  arm-local defers, private modules, and invalid discriminants.
- Native generations: **g1 == g2 == g3**, then the verified image was promoted.
- `bootstrap.sh`: shipped x86-64 == g1 == g2 == g3, independent seed-build
  determinism, unchanged ARM64 fixed point under QEMU, and launcher build.
  ARM64 fixed-point success does not verify the new value syntax on ARM64.
- No-cache source tripwire: **50 unchanged reviewed constructs**, no persisted
  sidecar literals. No inventory exception or baseline re-freeze was needed.
- `fast_verify.py --only p5_values`: **1/1** registration check passed.
- `release_pins.py --check`: **477 library sources, 10 release files, 3 profiles**.
  Only the x86-64 compiler and x86-64 runtime release hashes changed.

Per-case audit reports are in `tools/fast/evidence/wt7-values.json`,
`wt7-native.json`, `wt7-specialize.json`, and `wt7-registration.json`.
They are validation outputs, never inputs used to skip compilation or execution.
The final shipped x86-64 compiler is 665,057 bytes. This stage makes no compiler
size or speed target claim.

| File | SHA-256 |
|---|---|
| `compilers/linux/compiler` | `0956bdbf3af678511237277335a8ab7922cd0885138d1a664aec302820c4085a` |
| `tools/fast/native_core.sov` | `e25a61d1a371a20801c9aafe5d407b3430e4f07a7fb63a7a8c282a13a1cd0c97` |
| `tools/fast/rt.sov` | `79c38bec74bbe113d659c35e680ac6030e8bc05a0da9a287a1f11ad1fb1a109e` |
| `tools/fast/p5_values.py` | `6dfa385198461ec20be07fd0c7881e14538c5196c211741653f41157b85add00` |

## Native effects and thread follow-up (November 27, 2026)

Native exceptions propagate through normal calls and returns, preserving the
shadow stack, lexical defers and scope unwind. Typed handlers and scalar
exceptions propagated from joined OS threads are supported. Deferred call
obligations reject potentially throwing direct and indirect calls.

The Linux x86-64 runtime now uses GS for allocator and exception state. Native
clone threads have guarded stacks, private allocator windows and kernel
CHILD_CLEARTID joins; the parent releases child stacks only after kernel exit.
Bounded typed scalar channels use atomics and futex backpressure. Workers
reject shared ordinary global-cell access and borrowed arena references.
Small thread descriptors and channels have process lifetime. These are
explicit bounds, not general shared ownership or async completion claims.

Fresh reports at this stage: `wt7-values.json` (175/175),
`wt7-effects.json` (25/25), `wt7-threads.json` (18/18),
`wt7-native.json` (58/58), and `wt7-specialize.json` (32/32).
Successive native self-host images compare byte-identically. The earlier
artifact hashes above identify the earlier value commit only; current hashes
are recorded in each report and in the release pins. This work does not
change ARM64 language support.

## Scalar C ABI follow-up

`wt7-ffi.json` records 20/20 fresh shared-library interop, rejection and actual
loader protection cases. The dynamic ELF emitter supplies RELRO/NOW and uses
native GOT calls; it does not invoke a host compiler for Sovren output.
The host C compiler is used only as an independent gate fixture. Current
release pins and evidence identify the promoted image. Generic IR/traits,
state-machine async, richer composites/lifetimes and measured scaling remain
open work after this stage.
