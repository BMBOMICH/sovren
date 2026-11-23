# `library/nonportable/` — modules that cannot be imported by this compiler

Every one of the 222 modules in `library/*.sov` imports and compiles cleanly on
the host toolchain; `tests/gates/library_imports.sh` enforces that and fails if
the count drops below 200.  The files here are kept for reference but are
**not** part of the importable standard library, because each one needs
something the current single-mode compiler cannot give it.  Measured on
2026-11-21 with `compilers/linux/compiler`; every case below was reproduced.

| module | bytes | why it cannot be imported |
|---|---|---|
| `carm.sov`, `cx86.sov`, `ccore.sov`, `carm2.sov` | 54–128 | `include ../compilers/shared/*.sov` compatibility shims for the retirement of the old per-target compiler sources.  The target they chain to includes `compilers/shared/cx86_p1..p7.sov`, which is 500 KB of source with individual parts of 50–175 KB — far past the per-module window.  They are build *inputs* for a compiler, not library modules. |
| `bsd_cx86.sov`, `darwin_cx86.sov`, `menuet_cx86.sov`, `sovrenos_cx86.sov`, `windows_cx86.sov` | 54–59 | The same shims for the non-Linux targets (`include compilers/shared/<target>.sov`, 790 KB each). |
| `carm2_darwin.sov` | 541 591 | One generated 541 KB arm64-darwin backend dump; a single module cannot be that large. |
| `mmio.sov` | 194 | Calls `poke_raw8`/`peek_raw8`/`poke_raw64`/`peek_raw64` with the wrong arity (those tasks are `p o [v]`, the wrappers pass `addr v`), and no task of those names exists in `tools/fast/rt.sov` at all — raw MMIO is a per-OS runtime feature, not a host one. |
| `game.sov`, `ui.sov` | 5 680 / 5 923 | Both `use winx11`, and `library/winx11.sov` does not exist: the X11 backend was never written for this tree. |
| `x86run.sov`, `a64run.sov` | 4 921 / — | Both define `main`.  A module that owns the entry point cannot be imported next to a program that also defines `main` (now a hard duplicate-definition error, code 56). |
| `suite.sov` | 204 395 | The stdlib self-test driver.  It `use`s `testrun`, so it inherits that failure, and it has its own arity error (`code 38`). |
| `testrun.sov` | 9 537 | Initialises top-level names from calls (`tr_flat_names: list_new()`).  A top-level `name: expr` is a compile-time constant: only literals, previously-defined constants, unary minus and parenthesised constant expressions fold, so a call there is a syntax error.  This module has never compiled on this compiler. |

`discord.sov` is here for the same reason: importing it used to
die with `SIGFPE` inside the compiler's constant folder.  P0.10 turned that into
a positioned diagnostic — `division by zero in a constant expression` — because
its transitive closure contains a top-level constant that divides by a constant
defined later in the same expansion, which is still 0 when the folder runs.
That is a source-order bug in the module, not a compiler bug, and the folder now
fails closed instead of trapping.

Nothing here is referenced by a buildable artefact except the two Python helpers
that read `suite.sov` as text (`tools/p0_gate.py`, `tools/p0_reduce.py`), which
point at this directory.
