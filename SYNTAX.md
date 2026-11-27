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
[CURRENT_SCOPE.md](CURRENT_SCOPE.md). Examples here do not certify unshipped
generic, foreign ABI, or concurrency extensions.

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
| `enum Name:` | enum declaration with one variant per indented line |
| `match <expr>:` | native dispatch with indented named arms and optional `_:` |
| `as long as 1` | loop forever (`leave` exits) |
| `scoped` | block whose arena cursor is restored on exit |
| `use <module>` | import `library/<module>.sov` (column 0 only) |
| `mod <module>` | native Linux x86-64 import beside the current file (column 0 only) |
| `pub <declaration>` | native Linux x86-64 export of a top-level task or global |
| `private <declaration>` | keep a top-level task or global inside its module |
| `include <path> [start count]` | textual include (column 0 only) |
| `name: <expr>` | declare or assign a local/global |
| `secret name: <expr>` | declare a task local that is locked, non-dumpable, wiped on exit, and forbidden in output |
| `name:` | task call used as a statement, or a label |

`use`, `mod` and `include` are file-scoped directives and must start in column 0.
They are not statements and cannot appear indented inside a task. `mod` and
`pub` are implemented by the native Linux x86-64 compiler; they do not certify
support in the ARM64 or other parsers.

The native Linux x86-64 compiler accepts more than seven task parameters and
uses growable parameter and argument storage. The first six integer arguments
use the System V registers; subsequent arguments use stack slots. Source
argument order is unchanged. Cases through 64 parameters are covered by the Phase 3 scale
harness. The compact IR still has representational limits, recorded in
[tools/fast/PHASE3_STATUS.md](tools/fast/PHASE3_STATUS.md); this is not an unlimited
arity guarantee for every target.

```sov
sum9 a b c d e f g h i:
    return a + b + c + d + e + f + g + h + i

main:
    print sum9(1, 2, 3, 4, 5, 6, 7, 8, 9)
```

## Statements

```
print <expr>
return <expr>
leave
defer <statement>
wipe <expr>
secret name: <expr>
unsafe:
    <statements>
```

`unsafe:` is a block that disables the checked-arithmetic guards and the
pointer-class checks for the statements it contains.

## Expressions

```
literal      123   -7   9223372036854775807   'text'   "text"
name         x, task_name, peer.answer  (qualified names: native Linux x86-64)
call         f(a, b), f(), peer.answer()
index/offset peek_byte(p, i), peek_i64(p, i * 8), bounds_i64(p, i, len)
cast         v as text, v as ptr        (reinterpret; the value is unchanged)
unary        - x, not x
binary       + - * / % & | ^ << >> = is != <= >= < > and or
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

The native x86-64 implementation grows arm and nesting storage as needed;
the scale suite covers 300 arms and 33 nested matches. Numeric spans of at most
256 values use a bounds-checked O(1) relative jump table; wider spans use a
compare chain. This grammar is parsed directly and
does not rewrite source text. ARM64 implementation is pending the sync stage.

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

On native Linux x86-64, `mod peer` loads `peer.sov` beside the importing file
and binds the file-local alias `peer`. A file loaded through `mod` has its own
namespace. Its declarations are private by default; `pub` exports a task or
global for qualified access. `private` makes the default explicit.

```sov
# peer.sov
private adjust value:
    return value + 1

pub answer:
    return adjust(41)
```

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
[tools/fast/PHASE3_MODULES.md](tools/fast/PHASE3_MODULES.md) for implementation
notes and [tools/fast/PHASE3_STATUS.md](tools/fast/PHASE3_STATUS.md) for target and
verification limits.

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

Precedence, tightest first: unary; `* / %`; `+ -`; `<< >>`; `&`; `^`; `|`;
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
* `use`/`mod`/`include` must be at column 0; `mod` requires native Linux x86-64.
* A block header never carries a body on the same line.
* One statement per line; a second statement on a line is a syntax error.
* A `secret` local cannot be passed directly to `print`; the compiler reports
  the source position instead of emitting an output path.
