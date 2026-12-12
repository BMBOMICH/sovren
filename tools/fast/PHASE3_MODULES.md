# Native module namespaces (Phase 3)

Scope: native Linux x86-64. ARM64 and other parsers are not updated by this work.

`mod peer` loads `peer.sov` beside the importing source file. The alias is local
to that file's owning module. `include` inherits its includer's owner. Imported
source remains source: names are resolved by the compiler's symbol table rather
than rewritten into a flattened spelling.

```sov
# peer.sov
private adjust x:
  return x + 1

pub answer:
  return adjust(41)
```

```sov
# main.sov
mod peer

main:
  print peer.answer()
  return 0
```

A file loaded through `mod` uses an owner namespace. Its declarations are
private by default; `pub` grants access through an importing alias. `private`
spells that default explicitly. Qualification may traverse multiple aliases:
`a.b.c.answer()` follows alias `a` in the caller, `b` in that module and `c`
in the next module, then resolves public declaration `answer` in the final
module. Intermediate aliases use their defining module's import environment;
private final declarations remain inaccessible to an outside caller. Path
traversal is iterative and has no fixed hop count.
Aliases derive from the final component of the directive's path, without an
optional `.sov` suffix.

Every imported declaration has an owner namespace. Legacy `use` additionally
exposes its public declarations without qualification, including public exports
from transitively used implementation modules. Names resolve in the current
owner first, then through that owner's `use` closure. A module imported through
`mod` contributes only qualified exports. Two unrelated modules can therefore
define the same helper without changing each other's internal calls.

An unqualified reference with two visible public providers is rejected and
identifies both source paths. Qualifying the reference selects the provider;
merely importing unrelated modules does not create a definition collision.
Locals and parameters shadow task spellings. An assignment to an existing
visible global cell still updates that cell; two visible cells with the same
spelling require qualification.

`use` also exposes a file-local alias for qualified access. Legacy facades may
forward one module or re-export several modules. Forwarding has growable cycle
tracking and supports a 256-file chain. Importing one file through both `use`
and `mod` is rejected because their public namespace rules differ.

The compiler indexes every declaration before reachability analysis. Duplicate
definitions in one owner, conflicting aliases, and an alias colliding with an
owner declaration are errors, including in unused code. Cross-owner private
access and unknown qualified names are also errors. An imported task named
`main` cannot replace the root's entry point. Duplicate diagnostics preserve
both provider paths; their line numbers currently index the expanded source.

Symbols keep 32-bit stable IDs when their hash buckets grow. Namespace scope is
part of the lookup key; alias text is copied into a growable anonymous region
before an imported source mmap is unmapped. Reachability nodes use stable symbol
IDs, growable adjacency records, and an iterative queue, with no graph-depth or
flood-round limit. The runtime tail keeps its legacy public owner.

`phase3_scale.py --case visibility,qualification,library` exercises qualified exports,
separate private names, inaccessible tasks and globals, missing and ambiguous
unqualified names, duplicate definitions, local shadowing, every public facade
individually and all facades together. Its report identifies the compiler and source hashes.
See [PHASE3_STATUS.md](PHASE3_STATUS.md) for verification status and remaining
limits; a passing visibility fixture does not certify the complete Phase 3
performance targets.
