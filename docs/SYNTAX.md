# Sovren canonical surface syntax (sugar-free)

This document is the single surface grammar. **There is no syntactic sugar.**
Every program is written in exactly the form the parser sees; no pass rewrites
shorthand into a plain form. The legacy forms `->`, `;;`, `use:` and the
earlier `emit:` / `<value>:` / `name = expr` shorthands are gone.

These three programs are rejected with positioned removed-syntax diagnostics:

<!-- docs-example: removed-arrow main.sov -->
```sov
main:
    if 1 -> print 42
```

<!-- docs-example: removed-separator main.sov -->
```sov
main:
    x: 0;; x: 1
```

<!-- docs-example: removed-use-block main.sov -->
```sov
use:
    core/slice
main:
    return 0
```

The verification scope of the shipped parsers is recorded in
[CURRENT_SCOPE.md](../CURRENT_SCOPE.md). The [example manifest](syntax_examples.json)
records executable examples, their declared target lanes and their expected
results. It does not replace the separate target capability inventory.
The [2026-11-27 closeout note](archive/SYNTAX_CLOSEOUT_2026-11-27.md) applies
to its own runs. See `tools/fast/P5_NATIVE_VALUES.md` for implementation bounds.

## Program arguments

A task can take its raw entry arguments as `main argc argv:`.
`use arg` provides `arg_count()` and `arg_at(i)`. Pass program arguments
with `sov run file.sov -- first second`. Index 0 names the entry source
or executable; the program arguments start at index 1.

## Lines, indentation, blocks

* One statement per line. A statement never continues on the same line after a
  header; the only separator is the newline.
* A block is a header line plus the following lines indented deeper than the
  header. The block ends at the first line whose indentation is not deeper.
* Indentation is spaces only (a leading tab is a diagnostic). Four spaces per
  level is the house style; any consistent deeper indent is accepted.
* Blank lines and `#` comment lines are preserved and do not close a block.
* `#` starts a comment at any point outside a string. `'...'` and `"..."` are
  strings; `\` escapes the next byte inside them. Comment text and string
  contents are never parsed as syntax.

## Header forms

| form | meaning |
|---|---|
| `task_name param param:` | task definition; parameter limits depend on the target, as described below |
| `if <expr>` | conditional block; `if not` is the else-branch of the nearest `if` |
| `as long as <expr>` | loop block, retested at the top |
| `enum Name:` | enum declaration with one variant per indented line, optionally carrying one typed payload |
| `struct Name:` | reference struct with one `field Type` per indented line |
| `repeat <expr>:` | evaluate a nonnegative i64 count once and execute the block that many times |
| `forever:` | unconditional loop; `leave` exits |
| `match <expr>:` | native dispatch with indented named arms and optional `_:` |
| `as long as 1` | loop forever (`leave` exits) |
| `scoped` | block whose arena cursor is restored on exit |
| `use <module>` | import `library/<module>.sov` (column 0 only) |
| `mod <module>` | native Linux x86-64 and Windows x64 import beside the current file (column 0 only) |
| `pub <declaration>` | native Linux x86-64 and Windows x64 export of a top-level task or global |
| `private <declaration>` | keep a top-level task or global inside its module |
| `include <path> [start count]` | textual include (column 0 only) |
| `name: <expr>` | declare or assign a local/global |
| `secret name: <expr>` | declare a task local that is locked, non-dumpable, wiped on exit, and forbidden in output |
| `name:` | task call used as a statement, or a label |

`use`, `mod` and `include` are file-scoped directives and must start in column 0.
They are not statements and cannot appear indented inside a task. The
native Linux x86-64 and Windows x64 module implementations are described
below; support in other parsers requires its own evidence.

The native Linux x86-64 compiler accepts more than seven task parameters and
uses growable parameter and argument storage. The first six integer arguments
use the System V registers; subsequent arguments use stack slots. Source
argument order is unchanged. Cases through 64 parameters are covered by the Phase 3 scale
harness. The compact IR still has representational limits, recorded in
[tools/fast/PHASE3_STATUS.md](../tools/fast/PHASE3_STATUS.md); this is not an unlimited
arity guarantee for every target.

<!-- docs-example: nine-parameters main.sov -->
```sov
sum9 a b c d e f g h i:
    return a + b + c + d + e + f + g + h + i

main:
    print sum9(1, 2, 3, 4, 5, 6, 7, 8, 9)
```

## Statements

| Form | Meaning |
|---|---|
| `print expr` | write the value followed by a newline |
| `return expr` | exit the current task with the value |
| `leave` | exit the current loop |
| `stop` | exit the process |
| `defer statement` | run the permitted statement when the scope exits |
| `wipe expr` | explicitly wipe memory through the permitted interface |
| `secret name: expr` | define a local with the secret flow restrictions |
| `unsafe:` | begin an indented block of unsafe operations |

`stop` flushes buffered output and exits the process with status zero.

`defer` accepts a call, print, wipe, expression, or assignment to an existing
binding. Its statement is compiled once into a native block and called in LIFO
order on scope exit, `leave`, `return`, and failure propagation. Local values
are read when the block executes. Deferred declarations, block headers,
control transfer, and `?` are rejected. No deferred source is reparsed.

The former `do:` loop spelling and `print value count times` repetition form
are rejected. Use the native `forever:` and `repeat count:` block constructs.

`unsafe:` is a block that disables the checked-arithmetic guards and the
pointer-class checks for the statements it contains.

## Default memory contract

The two Linux native compilers reject reads of locals that are not initialized
on every reachable predecessor. Assigning a different text/numeric kind to an
existing value, mixing text/numeric returns, or falling through a text-returning
task is an error.

Raw pointer loads/stores, address-taking, pointer/text casts, raw wiping,
syscalls and foreign calls require a lexical `unsafe:` block. This requirement
also follows calls through user/library wrappers. Existing library interfaces
that expose raw addresses carry that effect; callers must acknowledge it at
the call site. An unsafe block inside a wrapper does not make its raw pointer
interface safe for callers.

`use core/slice` supplies initialized storage through opaque integer handles:

<!-- docs-example: checked-slice main.sov -->
```sov
use core/slice
main:
    owner: slice_new(32)
    bounds_poke(owner, 0, 4, 42)
    view: slice_sub(owner, 0, 8)
    print bounds_i64(view, 0, 1)
    slice_free(owner)
```

Lengths passed to `bounds_i64`/`bounds_poke` count eight-byte elements;
byte variants count bytes. Every safe access checks the handle, owner lifetime,
allocation extent, index and scale. Releasing an owner invalidates all views,
including after allocation reuse. A view cannot release its owner's storage.
A deliberate invalid access exits 77. Inside unsafe code, legacy bounds
intrinsics retain their raw pointer ABI.

Secret flow is sticky through aliases, assignments, calls, parameters and
returns. Output, raw/foreign escapes, global publication, secret-dependent
control flow and secret entry exit status are rejected. Accepted secret locals
use protected frames and wiping epilogues. See [the historical runtime audit](archive/AGENT4_RUNTIME_AUDIT.md) for
the executed cleanup scope and hardware qualification.

## Expressions

| Kind | Grammar |
|---|---|
| Literal | Integer, decimal floating point, or quoted text |
| Name | Identifier or one module-qualified name |
| Call | Task or function value followed by a parenthesized argument list |
| Access | Indexed value or named field |
| Cast | `as text expr` or `as ptr expr` |
| Unary | `- expr` or `not expr` |
| Binary | Arithmetic, shifts, bitwise, comparison, `and`, `or` |

## Native match

An enum declaration and every match arm have their bodies on following lines:

<!-- docs-example: enum-match main.sov -->
```sov
enum Color:
    Red
    Green
    Blue

main:
    color: Green
    match color:
        Red:
            print 1
        Green:
            print 2
        Blue:
            print 3
```

The discriminant is evaluated once. An arm is a named enum variant or a named
signed 32-bit integer constant followed by `:`. `_:` is the optional catch-all;
it may appear anywhere, and specific arms take precedence. Arms never fall
through. `leave` inside an arm still exits the surrounding loop. Arm-local
defers run when the arm exits.

An enum match without `_:` must cover every variant exactly once. Duplicate
arms and variants belonging to another enum are errors. An integer match
requires `_:`. A corrupted enum value outside its declared variants traps
when there is no catch-all. Inline arm bodies are rejected.

The native x86-64 implementation grows arm and nesting storage as needed.
ARM64 currently accepts up to 64 arms and 16 nested matches.
Numeric spans of at most 256 values use a bounds-checked O(1) relative jump
table; wider spans use a compare chain. This grammar is parsed directly and
does not rewrite source text. ARM64 execution coverage is under QEMU; see
[VERIFICATION.md](VERIFICATION.md) for the hardware qualification limits.

## Casts

`as text v` and `as ptr v` are the reinterpret casts. They convert nothing: the
expression keeps its bits and the compiler changes how it types the value.
`as text` is how an allocated byte buffer becomes a NUL-terminated string value:

<!-- docs-example: text-cast main.sov -->
```sov
use mem
main:
    unsafe:
        p: mem_new(6)
        poke_byte(p, 0, 114)
        poke_byte(p, 1, 101)
        poke_byte(p, 2, 97)
        poke_byte(p, 3, 100)
        poke_byte(p, 4, 121)
        poke_byte(p, 5, 0)
        message: as text p
        address: as ptr message
        print as text address
        mem_free(p)
```

A declaration initialised from a text value (literal, `blank`, a text variable,
a text-returning task, or an `as text` cast) is a text value, and `print` on it
writes the bytes instead of the address. The compiler also carries the result
kind of the runtime's text helpers (`_sov_strcat`, `_sov_substring`,
`_sov_trim`), so a one-line wrapper of one of them is text as well. There is no
implicit conversion in either direction.

## Modules and includes

On native Linux x86-64 and Windows x64, `mod peer` loads `peer.sov` beside the importing file
and binds the file-local alias `peer`. A file loaded through `mod` has its own
namespace. Its declarations are private by default; `pub` exports a task or
global for qualified access. `private` makes the default explicit.

<!-- docs-example: module-import peer.sov -->
```sov
# peer.sov
private adjust value:
    return value + 1

pub answer:
    return adjust(41)
```

<!-- docs-example: module-import main.sov -->
```sov
# main.sov
mod peer

main:
    print peer.answer()
```

A qualified name contains one alias and one member: `peer.answer`. The alias
comes from the final path component, with an optional `.sov` suffix removed.
An unknown alias, missing member or access to another module's private member
is an error. Unrelated modules can use the same private name. Duplicate
definitions in one module, conflicting aliases and aliases colliding with
local declarations are errors, including in unused code. An imported `main`
does not replace the root entry point.

Legacy `use <module>` loads `library/<module>.sov`. Its declarations retain
their owner namespace, while public names remain available without qualification
through the importing file's `use` closure. Current-owner declarations resolve
first. An unqualified reference with several visible public providers is an
error that names both source paths; qualification selects one provider. Locals
and parameters can shadow task spellings. `private` names stay inside their
owner. Native Linux x86-64 permits qualified access through the `use` alias,
including facade re-exports. The same file cannot be imported through both
`use` and `mod`, whose public namespace rules differ.

`include <path>` is a textual splice: the included lines belong to the
*including* file's module, so a global constant declared by the includer is
visible in the included text and vice versa. That is why `library/os/sys.sov`
can declare `CAP_PROC` and `library/os/sys_linux.sov` can use it after
`include sys_linux.sov`. These directives and qualifiers are parsed directly;
no source-name rewriting is involved. See
[tools/fast/PHASE3_MODULES.md](../tools/fast/PHASE3_MODULES.md) for implementation
notes and [tools/fast/PHASE3_STATUS.md](../tools/fast/PHASE3_STATUS.md) for target and
verification limits.

## Binding and shadowing

Native Linux x86-64 uses one local binding namespace per task. Parameters are
local bindings and may shadow a global cell or task name. Duplicate parameter
names are errors. A bare value reference resolves the existing local or
parameter first, then the visible module declaration. Explicit task-call syntax
still selects the task declaration when a local has the same spelling.

For `name: expression` inside a task, an existing local or parameter is updated.
Otherwise, a visible global **cell** is updated; otherwise a new local binding is
created. A task declaration with that spelling does not prevent a local binding.
The right-hand expression of an update sees the previous value. Nested `if` and
loop bodies share the enclosing task's local bindings: assignment does not
introduce a second block binding. Initialize a value on every executed path
before reading it. Different task invocations, including recursion, have separate
local storage. A parameter that shadows a global does not update that global.
Module alias collisions and ambiguous imported globals remain errors.

`immutable name: expression` requires a fresh, unambiguous binding; it cannot
replace an existing local, parameter, or visible module declaration. Reassignment
of an immutable binding is an error. These rules preserve existing global-cell
updates without adding a second declaration syntax or implicit block shadowing.

## Capability flags

On Linux, the runtime installs a seccomp allow-list before `main`.
The default policy denies filesystem and network operations that require a
grant. The Linux opt-ins are explicit:

| flag | effect |
|---|---|
| `--allow-fs` | filesystem syscalls, plus `execve` (its child needs the loader) |
| `--allow-net` | socket syscalls |
| `--unsafe` | disable checked-arithmetic traps and pointer-class checks |

The two capability flags are recorded in the Linux image at build time.
The Linux runtime also accepts grants on the program's own command line
(`./prog --allow-fs`). `--unsafe` is a compiler option and a separate
source-level trust decision, not a runtime grant. See [THREAT_MODEL.md](THREAT_MODEL.md)
for the supported enforcement boundary.

Precedence, tightest first: unary; `* / %`; `+ -`; `<< >> >>>`; `&`; `^`; `|`;
comparisons (`= is != <= >= < >`); `and`; `or`. `and`/`or` short-circuit and
evaluate left to right. Parenthesize mixed arithmetic and conditions when
doing so makes the evaluation order clearer.

`=` is equality comparison. It is not an assignment expression;
`name: value` is the assignment form.

<!-- docs-example: equality-and-updates main.sov -->
```sov
main:
    value: 40
    if value = 40 and (6 & 3) is 2
        value: value + 2
    print value
```

## What the old forms map to

| removed | canonical replacement |
|---|---|
| `if c -> s` | `if c` / newline / indented `s` |
| `if c -> s1 ;; s2` | `if c` / indented `s1` / `s2` |
| `a ;; b` | `a` / newline / `b` |
| `use:` block | one `use <module>` line per module, column 0 |
| `emit:` / `emit4:` / `emit8:` | one `emit(n)` / `emit4(n)` / `emit8(n)` call per line |
| `<value>:` name group | one `name: <value>` line per name |
| `name = expr` | `name: expr` |

## Rules the compiler enforces

* No sugar tokens survive scanning: `->`, `;;` and `use:` are diagnosed at
  their exact line and column.
* `use`/`mod`/`include` must be at column 0; see the target limits under
  [Modules and includes](#modules-and-includes) for `mod`.
* A block header never carries a body on the same line.
* One statement per line; a second statement on a line is a syntax error.
* A `secret` local cannot be passed directly to `print`; the compiler reports
  the source position instead of emitting an output path.

## Native typed values (x86-64)

Every form in this section has its own parser/code-generation path. There is
one compiler mode. No form generates or reparses source text. `u8`, `u16`,
`u32`, `u64`, `i8`, `i16`, `i32`, `i64`, `f32`, and `f64` are reserved type
constructor names and cannot name a top-level task, global, struct, or variant.
The type constructors `slice`, `array`, `utf8`, `iter`, `fn`, `chan`, and
`future` share that reserved declaration namespace. Other callable primitives
use ordinary name resolution: a declared task, extern symbol, constructor or
local function value takes precedence over a primitive with the same name.
This permits exact foreign names such as C `send` without symbol aliases.

### Scalars and parameters

Decimal floating point literals include `1.5` and `125e-2`. In the native
example below, `bits_of_float` makes the result oracle the binary64 encoding
of 42.0.

<!-- docs-example: decimal-literals main.sov -->
```sov
main:
    value: 1.5 + 40.5
    print bits_of_float(value)
    print bits_of_float(125e-2)
```

`u8(255)`, `i16(-32768)`, `f32(1.5)`, and `f64(42)` are explicit checked
conversions. Narrow integer conversions trap outside the destination range.
Unsigned division, remainder, comparisons, right shift, and decimal printing
use unsigned operations, including the upper half of u64. Unsigned add,
subtract, and multiply trap on overflow. f32 storage occupies four bytes and
f32 operations round to binary32 precision. Floating values are carried as
binary64 register values between f32 operations. Float-to-integer conversion
through these constructors is currently rejected.

A task parameter may name its exact type after its name:

<!-- docs-example: typed-parameter main.sov -->
```sov
increment value u8:
    return value + u8(1)

main:
    print increment(u8(41))
```

An unannotated word parameter and integer literal have type i64. Assignment,
operators, typed arguments, and explicit return paths must agree on their
exact types. There are no implicit integer-width, signedness, aggregate, or
f32/f64 conversions. Return types are inferred from explicit returns. Define
a task producing or accepting non-i64 values before calling it: a forward
call cannot acquire a different type after code has been emitted. Forward
calls between legacy i64 tasks remain valid. A parsed CFG reachability check
rejects reachable fallthrough for a non-i64 result; explicit returns must agree.

### Arrays and slices

<!-- docs-example: typed-array main.sov -->
```sov
first values array[u8]:
    return values[0]

main:
    values: array(u8, 4)
    values[0]: u8(42)
    print first(values)
    print values.len
```

`array(Type, count)` allocates zero-initialized scalar elements with the
specified physical width. Reference elements require an exact third initializer:
`array(Pair, 2, Pair(42))`. It is evaluated once and shared by those elements.
Nested arrays use recursive annotations such as `array[array[u8]]` (depth 48).
Iterator cursors cannot be array elements. The count is an i64 expression evaluated once.
The descriptor and elements share one owned allocation. Arrays are reference
values; assigning the reference preserves the element type. `a[i]` and
`a[i]: value` check both lower and upper bounds before accessing storage,
including in an `unsafe:` block. `.len` is read-only. Array parameters use
`array[Type]`.

`slice(ptr, len)` creates a checked byte slice. Its raw pointer provenance and
backing-storage lifetime require an explicit `unsafe:` block; the constructor
still rejects negative lengths, nonempty null pointers, and address overflow.
The caller must keep the backing storage live. Slice parameters use `slice`.
Indices produce u8 values. `.ptr` on an array or slice requires `unsafe:` and
`.len` is read-only. There is no implicit conversion between an owned array
and a borrowed slice.

### Structs

<!-- docs-example: struct-fields main.sov -->
```sov
struct Record:
    tag u8
    value i64

main:
    record: Record(u8(1), 42)
    record.value: 99
    print record.value
```

Fields accept scalar and previously defined owned composite types. Fields use their declared physical
width and natural alignment. Constructors require one exactly typed argument
per field in declaration order, evaluated left to right. Structs are reference
values, with checked named field access. Unknown fields, duplicate fields,
wrong arity, and mismatched stores are errors. Nested aggregate fields are supported; recursively self-containing declarations
are rejected because field types must already be declared. A `private struct` constructor and its fields
remain inside the declaring module.

### Payload enums and primitive propagation

An enum with at least one payload has boxed sum values. A payload variant is
constructed with one exactly typed scalar or aggregate argument. A nullary variant of that
sum is constructed with empty parentheses. Plain enums without payloads retain
their existing named constant form. A payload arm binds one name:

<!-- docs-example: payload-match main.sov -->
```sov
enum Packet:
    Empty
    Data u8

show packet Packet:
    match packet:
        Empty:
            print 0
        Data value:
            print value

main:
    show(Data(u8(42)))
    show(Empty())
```

Payload bindings are visible only in their active arm, including nested
matches. Each binding must use a fresh local name. Exhaustiveness and duplicate
arm checks use the complete enum owner. Dense tags retain the native relative
jump table; sparse integer matches retain the comparison fallback. Invalid
tags trap. Limits are 15 enum owners, 64 variants/arms, and 16 nested matches.

The primitive postfix `?` recognizes these explicitly declared two-variant
schemas (each payload may be any supported scalar type). This example
exercises both success and propagation:

<!-- docs-example: option-propagation main.sov -->
```sov
enum Option:
    None
    Some i64

get present:
    if present is 0
        return None()
    return Some(20)

add present:
    value: get(present)?
    return Some(value + 22)

main:
    first: add(1)
    second: add(0)
    match first:
        None:
            print -1
        Some value:
            print value
    match second:
        None:
            print 0
        Some value2:
            print value2
```

For `Option`, `Some` carries a payload and `None` is nullary. For `Result`,
both `Ok` and `Err` carry payloads. `?` extracts the success payload or returns
the unchanged failure value through the containing task's epilogue, running
its defers. The containing task must return the same sum type. Invalid schemas,
unrelated sums, non-sums, and corrupted tags are rejected or trapped. These
are concrete sum declarations. Parameterized schemas use
`enum Option[T]:` or `enum Result[T,E]:` and explicitly typed constructors
`Some[u8](u8(42))`, `None[u8]()`, `Ok[u8,i64](u8(42))`, and
`Err[u8,i64](7)`. Instantiations remain distinct exact sum types and use the
same native match and propagation primitives.

### Function values and captures

<!-- docs-example: function-values main.sov -->
```sov
add bias value:
    return bias + value

make bias:
    return closure(add, bias)

main:
    direct: fn(add)
    print direct(20, 22)
    captured: make(7)
    print captured(35)
```

`fn(task)` creates a typed native function reference. `closure(task, values...)`
copies one to six exactly typed scalar or owned aggregate values into a heap-owned environment and binds that
prefix of the task's parameters. Remaining arguments are checked at invocation.
Captures survive the creating task's frame and subsequent changes to its
locals. Owned captures retain their graph; borrowed raw storage remains the responsibility
of its explicit unsafe creator. Secret captures are rejected. Targets must
already be defined and visible; indirect calls support at most six total
parameters. Concrete function-reference parameters use `fn[target]` and are
currently typed by target identity. These are native task function values,
not a certification of the C foreign ABI.

### UTF-8

`utf8(bytes)` takes an array of u8 or a byte slice, validates every sequence,
and copies the bytes into an owned immutable string. Overlong encodings,
truncation, stray continuation bytes, surrogate values, and scalars above
U+10FFFF fail with runtime exit 76. Mutating the original byte array cannot
invalidate the string. Printing the value writes its stored byte length,
including embedded NUL bytes, then a newline. `.len` is the byte count,
`.chars` is the scalar count, and `text[index]` returns the indexed Unicode
scalar as i64 with bounds checking. Scalar indexing is a linear scan. String
index assignment is rejected; `.ptr` requires explicit `unsafe:`.

### Safety scope

The existing `private`, lexical `unsafe:`, and scalar `secret` mechanisms remain
active. Secret-derived scalar copies and conversions cannot be printed, passed
to ordinary tasks, stored into new aggregate fields/elements, or captured.
`secret` aggregates require a fresh constructor graph with no existing owned
reference leaves. The entire allocation interval is locked and made non-dumpable.
A per-thread seal registry wipes every graph and its registry record at the
creating task's exit, including exceptions and repeated loop declarations.
Owned secret bindings cannot be reassigned, returned or published. Scalar field
updates remain exact; reference field replacement is rejected. These bounds
prevent public aliases from surviving classification. Legacy raw-pointer operations do not constitute a
borrow checker. This value stage does not certify a complete ownership or
information-flow system. See `tools/fast/P5_NATIVE_VALUES.md` for the implementation
bounds and validation scope.


### Native exceptions

<!-- docs-example: typed-exception main.sov -->
```sov
fail value:
    raise value
    return 0

main:
    try
        fail(42)
    except value
        print value
```

`try` and `except name [type]` occupy complete lines without a colon. The
handler defaults to i64; an explicit type catches exactly that type. An
unmatched typed exception propagates to the enclosing handler or caller.
The handler binding exists only in its handler. `raise expression` evaluates
once. Defers and explicit scoped arenas unwind through normal native function
returns; uncaught exceptions terminate the process with exit 79. A handler can
raise a new value explicitly. Secret-derived values cannot be raised. Deferred
statements must be nonthrowing; a conservative direct/indirect call graph
rejects calls that can raise, even if a callee catches its own exception.

### OS threads and typed channels (Linux x86-64 and Windows x64)

<!-- docs-example: thread-channel main.sov -->
```sov
worker request chan[i64] reply chan[i64]:
    send(reply, recv(request) + 1)
    return 0

main:
    request: chan(i64, 1)
    reply: chan(i64, 1)
    thread: spawn(worker, request, reply)
    send(request, 41)
    print recv(reply)
    print join(thread)
```

On Linux, `spawn(task, arguments...)` starts a clone/futex OS thread with a private
32 MiB arena and guarded 1 MiB stack. The target must already be declared and
has at most six parameters. Arguments are exact scalar copies or typed channel
handles; arena references and secrets cannot cross this boundary. A worker
returns a scalar. `join(handle)` waits for kernel thread exit, reclaims the
stack and child allocator mappings, and returns the typed result. Scalar
exceptions propagate at join. A handle may be joined once; copied handles
share that restriction and a repeat join terminates with exit 80.

On Windows x64, the same source contract uses `CreateThread`, a guarded
1 MiB kernel thread stack, a private 32 MiB arena, Win32 TLS slots, and
`WaitForSingleObject` for join. Windows keeps its GS/TEB intact. Worker state
is wiped before the thread returns; the join waits for kernel termination
and closes the thread handle. The source entry uses the existing CFG dispatch
slot, and the native bridge entry is included in the CFG target table.

`chan(type, capacity)` creates a bounded shared FIFO for an exact scalar type;
capacity is 1..1048576. `send(channel, value)` blocks until it publishes the
message and returns i64 1; `recv(channel)` blocks and returns a scalar of the
channel's element type. Lock-prefixed atomics and futex waits provide release
and acquire synchronization on Linux; Windows uses `WaitOnAddress` and
`WakeByAddressSingle`/`WakeByAddressAll` with the same atomic protocol.
Channels and small thread descriptors remain
owned by the process until exit. Worker call graphs cannot access mutable
ordinary global cells or return/raise borrowed aggregate values. Runtime
allocator cells are addressed through per-thread GS storage. Thread programs
use direct output syscalls rather than a shared print buffer. `thread_start`
and `tls_base` are implementation intrinsics requiring explicit `unsafe:`.
When user modules declare extern functions, spawn/join automatically use
registered libc pthread entries so each worker receives independent C FS/TLS
and libc thread state in addition to Sovren's private GS arena. The runtime
requests a guarded 1 MiB pthread stack and reclaims its GS record only after
pthread_join. Native-only programs use the direct clone/CHILD_CLEARTID/futex
entry. This selection adds no language mode or flag.


### Extern C ABI and dynamic shared libraries (Linux x86-64 and ARM64)

<!-- docs-example: extern-c main.sov -->
```sov
extern "libc.so.6" abs value i32 returns i32

main:
    unsafe:
        print abs(i32(-42))
```

`extern "library.so" name [parameter type]... returns type` is a top-level
native declaration with no body or trailing colon. A library is an ELF loader
name or path, and the symbol name is exactly the declared name. There are no
symbol aliases or implicit argument conversions. Up to six fixed scalar
parameters and one scalar result use the System V AMD64 C ABI on x86-64 or
AAPCS64 on ARM64, including separate integer/SIMD register allocation, C
signed/unsigned result extension, and binary32/binary64 argument/result
representations. ARM64 uses x0-x7 and v0-v7 for these classes within the same
six-parameter declaration bound. Calls require an explicit `unsafe:` scope and reject secret-derived arguments. C pointer
parameters/results use explicit unsafe machine-word addresses; this interface
does not infer lifetimes. Variadic calls and by-value aggregate C signatures
are not accepted by this bounded declaration grammar.

The compiler emits PT_INTERP, DT_NEEDED, a dynamic symbol/string/hash table,
GLOB_DAT relocations, and direct GOT calls. It does not generate source or
invoke a C compiler/linker to compile a Sovren program. The generated dynamic
image carries PT_GNU_RELRO covering its GOT and dynamic metadata, DT_BIND_NOW,
DF_BIND_NOW and DF_1_NOW. It preserves non-executable stack and separate W/X
loads. Unused extern declarations do not introduce a dynamic dependency.
Registered C-library worker entries automatically link the standard pthread
symbols from libc.so.6. Foreign and raw indirect calls anchor and align their
actual stack before a foreign call and restore it exactly afterward.
Use `cfn(task)` for callbacks on ARM64: raw native task addresses use Sovren's
stack argument convention. `addr_of task` also emits the adapter in an ARM64
program with extern declarations. On x86-64, matching native integer task
addresses may also be used as explicitly unsafe C callbacks. `cfn(task)` emits a native C ABI
adapter for an already defined task, including separate integer/SIMD argument
classes and f32/f64 results. It requires
an `unsafe:` scope. The returned explicit address has the declared task's fixed
scalar signature; a foreign caller must honor that signature and lifetime.

### Owned regions and iterators

Owned locals first declared inside `scoped` cannot be read outside that region.
Publishing a younger owned object into an older object or existing local keeps
the complete younger bump interval live. An owned return or closure environment
retains its earlier graph; this does not infer raw pointer lifetimes.

`iter(collection)` constructs an owned cursor over a typed array or UTF-8 string.
`.more` is a read-only i64 predicate; `next(cursor)` advances exactly once and
returns the exact element type (Unicode scalar i64 for UTF-8). Exhaustion exits
81. Iterator parameters use `iter[ElementType]`. Copies share one cursor. The
cursor retains its collection across calls and scopes, and cannot capture a
secret or cross an OS-thread boundary.


### Bounded generic IR and static traits (Linux x86-64)

`generic` parses a body once into typed expression IR. Instantiation substitutes
type nodes and emits a native body; it never edits or reparses source text.

<!-- docs-example: bounded-generics main.sov -->
```sov
trait Addable:
    add left Self right Self returns Self

add_u8 left u8 right u8:
    return left + right

impl Addable for u8:
    add add_u8

generic combine[T: Addable] left T right T:
    return T.add(left, right)

generic first[T] values array[T]:
    return values[0]

main:
    print combine[u8](u8(20), u8(22))
```

Each generic has one explicit type parameter, an optional trait bound, up to
six exactly typed value parameters, and a single `return expression` body.
Expressions support parameter reads, integer literals, explicit scalar/type
constructors, exact arithmetic/comparison, named fields, checked array reads,
trait methods, generic sum construction and primitive `?`. Type patterns
include nested arrays, iterators and generic sums. Different concrete types
produce different native specializations; repeated uses in one enclosing task
reuse its native specialization. Bounds are 256 specializations per compilation,
65,535 expression nodes, 4,096 type-pattern nodes and expression/type depth 48.

A trait declares up to eight methods using `Self` arguments and a `Self`
result. An `impl Trait for Type:` maps every method exactly once to an already
defined safe native task with the exact arity and types. All methods must be
present before use. Dispatch is static, with no dictionary, virtual call or
implicit conversion. There are at most 128 implementations. Private trait,
generic, type and implementation-target visibility follows module boundaries.
Exceptions from trait targets propagate before subsequent generic arithmetic.
Secret-producing trait targets, missing bounds, duplicate methods/implementations,
mismatched signatures and secret generic arguments are rejected.

### Native state-machine async (Linux x86-64)

<!-- docs-example: native-async main.sov -->
```sov
async consumer input chan[i64]:
    value: await(input)
    yield
    return value + 1

async producer output chan[i64]:
    send(output, 41)
    return 0

main:
    input: chan(i64, 1)
    result: consumer(input)
    producer_result: producer(input)
    print await(result)
    print await(producer_result)
```

Calling an `async` task creates an owned typed future. Each suspension records
a native continuation and snapshots its bounded local slots; resumption uses
that state, with no coroutine stack or source transformation. `yield` is a
complete statement. `await(future)` returns its exact task result or propagates
its typed exception. `poll(future)` makes one scheduler turn and reports i64
0/1 for pending/completed. Repeated awaits of a completed future return its
stored result without repeating side effects or defers.

Each OS thread has its own GS-owned ready list. Synchronous `await` drives the
list; inside an async task a pending future/channel read suspends only that
machine. `send` inside async suspends on a full channel, preserving its already
evaluated handle/value; ordinary synchronous sends retain futex backpressure.
Direct `await(channel)` returns the channel's exact scalar type. Defers run at
their ordinary lexical exits and completion, never on suspension.

Suspending `await` and `send` must be complete statements or the whole assigned
expression; pending arithmetic/argument temporaries are rejected. Async tasks
reject explicit `scoped` regions, `secret` locals/arguments, raw slice parameters,
and native function-reference conversion. Owned arguments/locals/results retain
their graphs. Futures cannot cross an OS-thread boundary; a worker can create
and await its own futures. Concrete future parameters use `future[task]`.
Bounds are 8,192 snapshot slots and 4,096 suspension sites per compilation.
The ready list and completed future storage have process lifetime.

### Full retained corpus contracts

`immutable name: expression` creates a local binding that cannot be assigned
again. Redeclaration is rejected before evaluating the replacement expression.
`>>>` is the unsigned right shift; `>>` preserves the sign bit. `iabs` traps
on the minimum signed 64-bit value, whose positive magnitude is not representable.
`bswap64` reverses the eight bytes of an integer.

Text return bits are inferred before emission, including chains of forward
calls returning text. Explicit typed non-i64 signatures still follow the
ordering rule above. A text reinterpretation never formats a number; printing
an address in the unmapped low page takes a checked trap before dereferencing.
This guard does not make arbitrary raw pointers safe.

Native ARM64 supports `try`, `raise`, and `except` with typed integer, f32,
and owned enum payloads using normal return propagation. It runs each frame's
deferred statements, scoped arena cleanup, and canary checks. A catch binding
ends with its handler's scope, and a deferred callee that may raise is rejected.
Uncaught exceptions on both ISAs exit with status 79 and the fixed diagnostic
`sovren: uncaught exception` on stderr. Exception payloads are not printed on
this path. ARM64 typed propagation, scoped payload lifetime, worker exception
isolation, strict UTF-8 scalar validation, and bounded C ABI calls/callbacks are
qualified under QEMU by `tools/fast/l12_arm64_parity.py`; see
[docs/ARM64_PARITY.md](ARM64_PARITY.md) for the exact scope. This does not
establish native ARM64 hardware or general C++/foreign exception unwinding.
The retained historical oracles remain recorded alongside these explicit
canonical contracts in the conformance evidence.
