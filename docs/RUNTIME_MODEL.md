# Runtime model

This page describes the maintained source. Consult
[CURRENT_SCOPE.md](../CURRENT_SCOPE.md) for evidence on specific artifacts
and [SYNTAX.md](SYNTAX.md) for the grammar. Native Linux runtime sources live
at `tools/fast/rt.sov` (x86-64) and `tools/fast/rt_arm64.sov` (ARM64).
Foreign writers select their own runtime and ABI.

## Heap, task marks and scoped arenas

The runtime uses a size class allocator and scoped arena marks. It does
not use a tracing collector. Public memory wrappers expose allocation and
release under their documented lifetime and pointer preconditions. Large
requests can own separate mappings. The runtime wipes reclaimed arena,
heap and stack storage in the paths defined by its [security policy](SECURITY.md);
the stronger secret-storage requirements have separate checks and limits.

Tasks with runtime arena instrumentation save a mark and retire temporary
storage on exit, subject to the retention rules in the language contract.
`scoped` creates an explicit mark. An owned return or publication may retain
storage beyond a task or block; a numeric raw address does not tell the compiler
that the target allocation must stay live. Never infer a borrow or object
lifetime from address equality. See [BORROW_SLICE.md](BORROW_SLICE.md) for
the bounded research checker.

`defer` is an indented block's executable statement with LIFO replay. It
executes when that scope exits normally, on `leave`, on `return`, and on
handled propagation paths. It observes the then-current local values. A
suspension by itself is not a scope exit.

<!-- docs-example: scoped-defer main.sov -->
```sov
main:
    scoped
        defer print 2
        print 1
    print 3
```

## Own state across concurrency boundaries

Each supported OS-thread backend has a private stack and allocator state.
Shared channels carry the exact supported scalar type. Worker results and
errors pass through `join`. A worker must not publish a reference to its
retired arena. Per-thread async futures keep typed state between suspension
points and may retain their owned captures; consult the target restrictions
and lifetime rules in [SYNTAX.md](SYNTAX.md#native-state-machine-async-linux-x86-64).
Scope cleanup and secret cleanup are checked separately.

## Historical measurements

The [November runtime note](archive/RUNTIME_MODEL_2026-11_HISTORY.md)
preserves the allocation census, the proposed `region:` and `defer ->`
spellings, and the 2026-11-16 resource-management result. Those spellings are
historical design sketches. They do not describe the canonical grammar,
current measurements, or present target qualification.
