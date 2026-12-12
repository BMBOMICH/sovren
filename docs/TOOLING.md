# Sovren source tooling

`sov fmt [path|-] [--check]` prints the zero-sugar language with four spaces
per indentation level, canonical token spacing and one final newline. It
preserves quoted contents and comments, normalizes CRLF, and does not rewrite
removed syntax. Invalid UTF-8, tabs in indentation, inconsistent dedents and
lexically invalid input are refused before that file is written. `--check`
returns 1 when formatting is needed and 2 for invalid input. Directory scans
skip symlinks and generated/cache directories.

`sov lsp` speaks Content-Length framed JSON-RPC on standard input/output.
It supports UTF-16 incremental edits, semantic diagnostics, formatting,
definitions, completion, document/workspace symbols, scoped references and
multi-file rename. Unopened workspace files are read for each request; open
buffers overlay disk content. Ambiguous symbols and colliding renames are
refused. The compiler and runtime retain their zero-network contract.

`sov test [path] [--json report.json] [--timeout seconds] [--target linux-arm64]`
recursively discovers `test_*.sov` and `*_test.sov`, or executes one explicit
source. Every fixture compiles in a fresh process and runs in a new temporary
working directory with private HOME/TMP. The default timeout is ten seconds
per phase; timed out POSIX process groups are killed and reaped. Output is
bounded and all temporary files are removed. Failures do not skip later tests.

An optional `name.test.json` beside `name.sov` describes schema 1 fixtures:
`args` (strings), `stdin` (text), `files` (relative path to text), `allow_fs`
(boolean, default false), `compile_exit` (default 0), and `assertions`.
Each assertion has `phase` (`compile` or default `run`), `stream` (`stdout`,
`stderr`, `exit`) and either `equals` or `contains`. Exit assertions use integer
`equals`. Runtime exit defaults to zero unless explicitly asserted. A nonzero
`compile_exit` fixture can assert compiler diagnostics without executing an
image. Reports retain expected and actual values and phase failures. Invalid
fixture schemas and escaping file paths return 2; failed tests return 1.
For in-program assertions from `use test/assert`, return `as_report()` from
`main` so accumulated failures propagate to the runner.

`sov upgrade --bundle ci.zip --sha256 <archive digest> [--check] --prefix <dir>`
verifies a local CI bundle without opening a network connection. Both local
bundles and HTTPS downloads enforce the archive SHA-256, release file pins,
registry SHA-256 from the lockfile, matching full Git source commits, matching
inventories and per-library SHA-256 pins before installation. Registry creation
compares every source with the pinned commit through Git's batch object reader.
The registry identifies the repository; a local/CI bundle does not imply a
published tag, GitHub Release, or signed public distribution.
