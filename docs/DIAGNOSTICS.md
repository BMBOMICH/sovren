# Native compiler diagnostics

The Linux x86-64 compiler emits `file:line:column: error: message` on stderr
and exits 2 for source errors. Lines and UTF-8 byte columns start at 1.
An omitted closing parenthesis points at its insertion position. Unresolved
values and argument-count errors identify the offending name or call.
Canonical module ordering, alignment padding, and textual includes preserve
physical source paths and original offsets. Source expansion keeps a compact
span map; diagnostics reopen the original file only when resolving a location.
CLI/IO failures without a source token use the existing `sovren:` messages.
Internal resource failures can use the current statement as their fallback span.

`W001` diagnoses a statement lexically following an unconditional `return`
before the block dedents. It does not speculate about constant conditions or
branch reachability. Warnings use `file:line:column: warning: W001: ...` and do
not prevent image emission. `--no-warnings` suppresses them;
`--warnings-as-errors` promotes them and refuses to emit an image. If both
flags are present, the last flag wins. LSP semantic diagnostics preserve
warning severity even when compilation succeeds and convert byte columns to
UTF-16 positions for the open buffer. Included-file diagnostics retain their
source path in the message.

Run `taskset -c 0 python3 -B tools/fast/fast_verify.py --only diagnostics,r15_diagnostic`.
The focused gate checks exact positions in multiple error paths, module and
textual include origins, large aligned source spans, warning controls, and
Unicode LSP positions. This is a positioned diagnostic contract, not a claim
that every compiler error has an independently curated message or token range.
