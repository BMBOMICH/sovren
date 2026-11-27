# Sovren canonical surface syntax (sugar-free)

This document is the single surface grammar. **There is no syntactic sugar.**
Every program is written in exactly the form the parser sees; no pass rewrites
shorthand into a plain form. The legacy forms `->`, `;;`, `use:` and the
earlier `emit:` / `<value>:` / `name = expr` shorthands are gone.

A removed form is a compile error, not a silent expansion:

```
$ sovren build old.sov
old.sov:2:10: error: removed syntax '->': indent the body on the next line
old.sov:2:9:  error: removed syntax ';;': write one statement per line
use.sov:1:4:  error: removed syntax 'use:': write one 'use <module>' line per module
```

The verification scope of the shipped parsers is recorded in
[CURRENT_SCOPE.md](CURRENT_SCOPE.md). The x86-64 value extensions below are exercised by `tools/fast/p5_values.py`.
Examples here do not certify generic, foreign ABI, or concurrency extensions.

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
| `task_name param param:` | task definition (up to 7 parameters) |
| `if <expr>` | conditional block; `if not` is the else-branch of the nearest `if` |
| `as long as <expr>` | loop block, retested at the top |
| `enum Name:` | enum declaration with one variant per indented line, optionally carrying one scalar payload |
| `struct Name:` | reference struct with one `field Type` per indented line |
| `repeat <expr>:` | evaluate a nonnegative i64 count once and execute the block that many times |
| `forever:` | unconditional loop; `leave` exits |
| `match <expr>:` | native dispatch with indented named arms and optional `_:` |
| `as long as 1` | loop forever (`leave` exits) |
| `scoped` | block whose arena cursor is restored on exit |
| `use <module>` | import `library/<module>.sov` (column 0 only) |
| `include <path> [start count]` | textual include (column 0 only) |
| `name: <expr>` | declare or assign a local/global |
| `secret name: <expr>` | declare a task local that is locked, non-dumpable, wiped on exit, and forbidden in output |
| `name:` | task call used as a statement, or a label |

`use` and `include` are file-scoped directives and must start in column 0.
They are not statements and cannot appear indented inside a task.

## Statements

```
print <expr>
return <expr>
leave
stop
defer <statement>
wipe <expr>
secret name: <expr>
unsafe:
    <statements>
```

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
use protected frames and wiping epilogues. See `AGENT4_RUNTIME_AUDIT.md` for
the executed cleanup scope and hardware qualification.

## Expressions

```
literal      123   -7   9223372036854775807   'text'   "text"
name         x, task_name
call         f(a, b), f()
index        values[i], record.field
raw memory   peek_byte(p, i), peek_i64(p, i * 8), bounds_i64(p, i, len)
cast         v as text, v as ptr        (reinterpret; the value is unchanged)
unary        - x, not x
binary       + - * / % & | ^ << >> >>> = is != <= >= < > and or
```

## Native match

An enum declaration and every match arm have their bodies on following lines:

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

The current x86-64 and ARM64 implementations accept up to 64 arms and 16 nested
matches.
Numeric spans of at most 256 values use a bounds-checked O(1) relative jump
table; wider spans use a compare chain. This grammar is parsed directly and
does not rewrite source text. ARM64 execution coverage is under QEMU; see
[VERIFICATION.md](VERIFICATION.md) for the hardware qualification limits.

## Casts

`v as text` and `v as ptr` are the only casts. They convert nothing: the
expression keeps its bits and the compiler changes how it types the value.
`as text` is how an allocated byte buffer becomes a NUL-terminated string value:

```
buf: _sov_alloc(4096)
got: sys_read(fd, buf, 4096)
poke_byte(buf, got, 0)
return as text buf
```

A declaration initialised from a text value (literal, `blank`, a text variable,
a text-returning task, or an `as text` cast) is a text value, and `print` on it
writes the bytes instead of the address. The compiler also carries the result
kind of the runtime's text helpers (`_sov_strcat`, `_sov_substring`,
`_sov_trim`), so a one-line wrapper of one of them is text as well. There is no
implicit conversion in either direction.

## Modules and includes

`use <module>` starts a module: its top-level names are visible to the importing
file and `private` names stay inside it. `include <path>` is a textual splice:
the included lines belong to the *including* file's module, so a global constant
declared by the includer is visible in the included text and vice versa. That is
why `library/os/sys.sov` can declare `CAP_PROC` and `library/os/sys_linux.sov`
can use it after `include sys_linux.sov`.

## Capability flags

A compiled program starts with no network and no filesystem access; the runtime
installs a seccomp allow-list before `main`. The opt-ins are explicit:

| flag | effect |
|---|---|
| `--allow-fs` | filesystem syscalls, plus `execve` (its child needs the loader) |
| `--allow-net` | socket syscalls |
| `--unsafe` | disable checked-arithmetic traps and pointer-class checks |

The flags are recorded in the image at build time and can also be granted on the
program's own command line (`./prog --allow-fs`).

Precedence, tightest first: unary; `* / %`; `+ -`; `<< >> >>>`; `&`; `^`; `|`;
comparisons (`= is != <= >= < >`); `and`; `or`. `and`/`or` short-circuit and
evaluate left to right. Parenthesise whenever the intent is not obvious — the
bitwise operators bind looser than comparisons, so write `(c & 1) is 1`.

There is no assignment expression and no `=` operator: `=` is comparison, and
`name: value` is the only assignment form.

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
* `use`/`include` must be at column 0.
* A block header never carries a body on the same line.
* One statement per line; a second statement on a line is a syntax error.
* A `secret` local cannot be passed directly to `print`; the compiler reports
  the source position instead of emitting an output path.

## Native typed values (x86-64)

Every form in this section has its own parser/code-generation path. There is
one compiler mode. No form generates or reparses source text. `u8`, `u16`,
`u32`, `u64`, `i8`, `i16`, `i32`, `i64`, `f32`, and `f64` are reserved type
constructor names and cannot name a top-level task, global, struct, or variant.

### Scalars and parameters

`u8(255)`, `i16(-32768)`, `f32(1.5)`, and `f64(42)` are explicit checked
conversions. Narrow integer conversions trap outside the destination range.
Unsigned division, remainder, comparisons, right shift, and decimal printing
use unsigned operations, including the upper half of u64. Unsigned add,
subtract, and multiply trap on overflow. f32 storage occupies four bytes and
f32 operations round to binary32 precision. Floating values are carried as
binary64 register values between f32 operations. Float-to-integer conversion
through these constructors is currently rejected.

A task parameter may name its exact type after its name:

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
calls between legacy i64 tasks remain valid. Falling through a typed task
is not a typed return guarantee; write an explicit return on every path.

### Arrays and slices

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
specified physical width. The count is an i64 expression evaluated once.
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

```sov
struct Record:
    tag u8
    value i64

main:
    record: Record(u8(1), 42)
    record.value: 99
    print record.value
```

Fields currently accept scalar types. Fields use their declared physical
width and natural alignment. Constructors require one exactly typed argument
per field in declaration order, evaluated left to right. Structs are reference
values, with checked named field access. Unknown fields, duplicate fields,
wrong arity, and mismatched stores are errors. Nested/recursive aggregate
fields are not implemented. A `private struct` constructor and its fields
remain inside the declaring module.

### Payload enums and primitive propagation

An enum with at least one payload has boxed sum values. A payload variant is
constructed with one exactly typed scalar argument. A nullary variant of that
sum is constructed with empty parentheses. Plain enums without payloads retain
their existing named constant form. A payload arm binds one name:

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
schemas (each payload may be any supported scalar type):

```sov
enum Option:
    None
    Some i64

get:
    return Some(20)

add:
    value: get()?
    return Some(value + 22)
```

For `Option`, `Some` carries a payload and `None` is nullary. For `Result`,
both `Ok` and `Err` carry payloads. `?` extracts the success payload or returns
the unchanged failure value through the containing task's epilogue, running
its defers. The containing task must return the same sum type. Invalid schemas,
unrelated sums, non-sums, and corrupted tags are rejected or trapped. These
are concrete sum declarations; generic `Option[T]`/`Result[T,E]` types remain
unimplemented.

### Function values and captures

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
copies one to six scalar values into a heap-owned environment and binds that
prefix of the task's parameters. Remaining arguments are checked at invocation.
Captures survive the creating task's frame and subsequent changes to its
locals. Aggregate/reference and secret captures are rejected. Targets must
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
`secret` aggregate declarations are rejected until whole-object locking and
wiping are implemented. Legacy raw-pointer operations do not constitute a
borrow checker. This value stage does not certify a complete ownership or
information-flow system. See `tools/fast/P5_NATIVE_VALUES.md` for the remaining
roadmap work and validation scope.


### Native exceptions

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

### OS threads and typed channels (Linux x86-64)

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

`spawn(task, arguments...)` starts a clone/futex OS thread with a private
32 MiB arena and guarded 1 MiB stack. The target must already be declared and
has at most six parameters. Arguments are exact scalar copies or typed channel
handles; arena references and secrets cannot cross this boundary. A worker
returns a scalar. `join(handle)` waits for kernel thread exit, reclaims the
stack and child allocator mappings, and returns the typed result. Scalar
exceptions propagate at join. A handle may be joined once; copied handles
share that restriction and a repeat join terminates with exit 80.

`chan(type, capacity)` creates a bounded shared FIFO for an exact scalar type;
capacity is 1..1048576. `send(channel, value)` blocks until it publishes the
message and returns i64 1; `recv(channel)` blocks and returns a scalar of the
channel's element type. Lock-prefixed atomics and futex waits provide release
and acquire synchronization. Channels and small thread descriptors remain
owned by the process until exit. Worker call graphs cannot access mutable
ordinary global cells or return/raise borrowed aggregate values. Runtime
allocator cells are addressed through per-thread GS storage. Thread programs
use direct output syscalls rather than a shared print buffer. `thread_start`
and `tls_base` are implementation intrinsics requiring explicit `unsafe:`.
No async completion or scaling target is claimed by these primitives alone.


### Extern C ABI and dynamic shared libraries (Linux x86-64)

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
parameters and one scalar result use the System V AMD64 C ABI, including
separate integer/XMM register allocation, C signed/unsigned result extension,
and binary32/binary64 argument/result representations. Calls require an
explicit `unsafe:` scope and reject secret-derived arguments. C pointer
parameters/results use explicit unsafe machine-word addresses; this interface
does not infer lifetimes. Variadic calls and by-value aggregate C signatures
are not accepted by this bounded declaration grammar.

The compiler emits PT_INTERP, DT_NEEDED, a dynamic symbol/string/hash table,
GLOB_DAT relocations, and direct GOT calls. It does not generate source or
invoke a C compiler/linker to compile a Sovren program. The generated dynamic
image carries PT_GNU_RELRO covering its GOT and dynamic metadata, DT_BIND_NOW,
DF_BIND_NOW and DF_1_NOW. It preserves non-executable stack and separate W/X
loads. Unused extern declarations do not introduce a dynamic dependency.
Native integer task addresses may be passed as explicitly unsafe matching C
callbacks. Native float task values use the native ABI and require an explicit
C-compatible adapter when crossing a callback boundary.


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

Native ARM64 supports untyped integer `try`, `raise`, and `except` using normal
return propagation. It runs each frame's deferred statements, scoped arena
cleanup, and canary checks. A catch binding ends with its handler's scope, and
a deferred callee that may raise is rejected. Uncaught exceptions on both ISAs
exit with status 79 and the fixed diagnostic `sovren: uncaught exception` on
stderr. Exception payloads are not printed on this path. ARM64 typed exception
payloads and native OS-thread exception isolation require separate qualification.
The retained historical oracles remain recorded alongside these explicit
canonical contracts in the conformance evidence.
