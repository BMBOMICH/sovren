# Explicit borrow research slice (L8)

The Linux x86-64 native compiler accepts one `borrowed:` region in a
parameterless task. This is optional source syntax, not a compiler mode or
a constraint on arenas, integer graphs, raw offsets, or existing programs.

```
main:
    borrowed:
        owner: array(u8, 2)
        owner[0]: u8(42)
        view: borrow_shared(owner)
        print view[0]
        borrow_end(view)
        writer: borrow_unique(owner)
        writer[1]: u8(7)
        borrow_end(writer)
        moved: borrow_move(owner)
        print moved[1]
    return 0
```

A native pre-codegen pass enforces at most 64 names per region and 512 regions
per compilation. Shared borrows allow concurrent reads and exclude writes and
moves. A unique borrow excludes every other access through the owner. Ending
a borrow invalidates that name. Moving invalidates the source name. Owners,
borrows and aliases cannot escape; all borrows must end before the region
closes. Reusing a binding, reborrowing, scalar aliases of handles, calls,
branches, loops, parameters, returns of handles and access outside the region
are compile-time errors. `--unsafe` cannot disable these rules for this slice.

The first slice deliberately accepts only new `array(u8, decimal_length)`
owners, literal-index byte reads/writes, `print` of those reads, and the four
borrow operations. The region must be the task's first code; only a literal
integer return may follow it. Byte operations retain ordinary runtime bounds
checks. Borrow/move expressions use the existing owned array representation;
reference-counted frame cleanup retains storage safely until task exit. The
compiler adds no runtime borrow table, source rewrite, network access or disk
cache. General control-flow lifetime inference and other targets remain future
research. The gate runs native images and 26 compile-time refusal cases.
