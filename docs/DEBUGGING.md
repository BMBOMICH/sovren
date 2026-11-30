# Debugging and final location maps

`sov build source.sov -g -o program` appends non-loadable DWARF v4 and a native
ELF symbol table. `sovren-dbg source.sov --interactive` starts GDB with source
lookup configured. The installed compiler emits `SOVDBG3`, a final-location
stream containing task ranges, optimized statement rows and local locations;
the wrapper validates it before writing DWARF. Task breakpoints, statement
stepping and optimized locals are qualified on ELF64 x86-64 with real GDB.

The DWARF writer accepts a `SOVDBG2` final-location stream so the compiler
producer can supply those facts without the writer guessing from source or
disassembly. Its first line is `SOVDBG2`; the remaining text is one JSON object:

```json
{"schema":2,"code_size":100,"tasks":[{"name":"main","offset":20,"size":60,"line":1,"frame_register":6,"statements":[{"offset":30,"line":2,"column":5}],"locals":[{"name":"value","type":"i64","line":2,"ranges":[{"start":40,"end":70,"location":{"kind":"register","value":12}}]}]}]}
```

Offsets are final byte offsets relative to the executable entry address,
after optimization, relaxation and code compaction. Statement offsets and
local live ranges must lie inside the named task. Registers use DWARF target
register numbers. `frame_offset` is a signed byte displacement from the supplied
DWARF frame register; `register` is a DWARF register number; `constant` is an
exact signed value. Locals may use `i64`, `u64`, `f64` or `address`. An empty
range list represents an optimized-out value. A parameter may set
`"parameter":true`. No location is invented for a missing value.

The writer emits line rows, types, formal/local DIEs and `.debug_loc` lists,
refuses invalid or overlapping live ranges, and preserves program headers.
Source names use relocatable paths with `@sovren` for compiler-supplied files;
the wrapper provides GDB path substitution. Two identical source trees in
different directories must yield identical debug images.

Run `python3 -B tools/verification/debugger.py --output receipt.json` on Linux
x64 with GNU binutils and GDB. It exercises a real statement-stepping/local
session against an independent assembler oracle and a separate real session
against the shipped compiler. Both the encoder and the compiler producer are
checked; the current receipt is 9/9. PE/CodeView, Mach-O/dSYM, WebAssembly
source maps and native foreign debugger sessions remain separate required
target qualifications.
