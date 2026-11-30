# Current runtime and compiler model

Generated from one matching source receipt. **CANDIDATE — release qualification incomplete.**
Source commit: `c9155c06659c9bc253ef3cd52da0d0074a63659d`.
Working tree at capture: modified candidate inputs.
Source/engine/package identity: `a4528eab79250a886d5093294fbba80d0eefaf78ad002031e494d2acac6add31`.

There is one automatic production compiler mode. Builds recompile from source; no persisted object, profile or result cache is permitted.
The installed loader selects a pinned native backend pack. The backend implements the parser, optimizer and emitter; it is part of the complete compiler footprint.
Linux x64 runtime source is tools/fast/rt.sov; the maintained ARM source is tools/fast/rt_arm64.sov. Windows and foreign targets have their own runtime/ABI paths.
Memory is managed with allocator/arena operations and explicit scoped lifetime constructs. There is no default tracing garbage collector.
Canonical defer/scoped/secret and unsafe constructs are documented in SYNTAX.md; old proposals for alternate region or optimization modes are historical.
Secret wiping and lock/dumpability controls, allocation failure, free ownership, lifetime checks and concurrency require their specific runtime receipts.
This document does not promote one target's memory or synchronization evidence to another target.

| Profile | Loader bytes | Native backend bytes | Loader + backend bytes | Pinned installed payload bytes |
| --- | ---: | ---: | ---: | ---: |
| linux-x64 | 87434 | 1565460 | 1652894 | 52890821 |
| linux-arm64 | 99216 | 942236 | 1041452 | 4901913 |
| windows-x64 | 76288 | 1266688 | 1342976 | 5352509 |

The loader is not the complete compiler: frontend, optimizer and emitter reside in executable backend packs.
The complete-compiler <=100 KB obligation remains open; a small loader cannot satisfy it.
All 41 packs total 49593870 bytes.
Installed payload totals include pinned libraries and profile inputs; archive metadata, documentation and launchers add bytes.

Receipt: [qualification.json](../tools/fast/evidence/developer-tools-2026-11-30/qualification.json).
