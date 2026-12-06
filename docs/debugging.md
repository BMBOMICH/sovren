# Linux source debugging

Build a Linux x64 ELF with `python3 bin/sov.py build app.sov -g -o app`,
then open `app` in GDB. The output contains DWARF v4 task, parameter, local,
and statement records in non-allocated ELF sections. The existing program
headers and code/data bytes are preserved when the debug sections are added.

The explicit debug build uses serial parser emission, including when `-j` is
specified. It disables optimizing rewrites and gives source locals stable RBP
stack homes. Statement addresses and initialization ranges come from compiler
emission and are remapped after final branch relaxation. A local has no claimed
location before its first store, or after the frame's `leave` instruction.

GDB supports statement `next`/`step`, backtraces, parameter values, signed and
unsigned integer locals, and floating locals. Narrow integer locals use the low
bytes of their word home. Narrow floating values retain the compiler's rounded
binary64 word representation. Aggregate/opaque values are exposed as machine
words; structured aggregate expansion is not provided. Ambiguous source task
spellings are omitted rather than assigned a guessed source file.

The generated executable retains its nondumpable privacy setting. The debugger
needs host ptrace permission to inspect it. CI grants `CAP_SYS_PTRACE` to its
GDB executable, as it does for the syscall tracer.

The internal `--debug-symbols` mode remains the optimized SOVDBG1 symbol stream.
The existing `-g` flag selects full debug builds and the versioned SOVDBG2
location stream, which is consumed in memory without a metadata sidecar.
No additional debug CLI flag is required.

Run `python3 tools/verification/dwarf.py --output /tmp/dwarf.json` to verify
GDB values and stepping across straight-line statements, relaxed branches,
stack arguments, integer widths, and imported floating helpers. The check also
verifies symbol-only compatibility and preservation of program headers and
allocated bytes. It is included as `debug-dwarf-v4` in the cold sweep inventory.
