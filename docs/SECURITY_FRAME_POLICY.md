# Source task stack frame policy

P3, 2026-11-28: the maintained Linux x86-64 and AArch64 source-task emitters
reserve and check a process-random canary for every materialized frame, including
zero through seven source locals. Parser and optimized lowering share this
floor. A cookie is tied to the frame pointer and checked before frame teardown.
The x86 frame removal pass cannot remove a frame containing the cookie.

An optimized entry path that returns before allocating a frame may omit its
cookie. The static disassembly gate requires a frame-free source task to have
no calls, push/pop storage or changes to the stack pointer. A framed task must
contain a cookie store and its matching comparison (x86), or a frame-relative
cookie and a call to the actual shared checker (AArch64). No threshold based on
the number of locals is permitted. Small frames, 16/64 locals, recursion, seven
arguments and secret cleanup execute in both parser and optimized modes.

Reproduce from a checkout in /tmp:

```sh
python3 -B tools/verification/security_frames.py --output /tmp/P3.json
taskset -c 3 sh bootstrap.sh
taskset -c 3 python3 -B tools/fast/canary_entropy.py --output /tmp/entropy.json
taskset -c 3 python3 -B tools/fast/inline_canary.py --output /tmp/inline.json
```

The gate performs three fresh runs pinned to an available CPU. Input compiler,
source and output hashes are retained in P3-2026-11-28.json. The independent
inline-checker gate checks all cookie bits, wide offsets and six deliberate
encoding mutations; the entropy gate checks AT_RANDOM identity and fail-closed
missing/null seed handling on both architectures. Bootstrap verifies the
shipped compilers against three self-hosted generations.

This source-task policy does not certify the C packing envelope or handwritten
ABI, vector, native-pass and platform bridge kernels. Those are separately
maintained assembly/C implementations and remain in the audit scope. ARM64
execution on the development host is QEMU user mode; it does not establish
hardware BTI enforcement.
