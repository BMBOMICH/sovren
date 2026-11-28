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
