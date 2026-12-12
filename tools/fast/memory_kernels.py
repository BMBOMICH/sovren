#!/usr/bin/env python3
"""Guard-page differential gate for the generated AVX2 set/copy kernels.

The assembly source is assembled by GNU as, linked to a bounded C harness,
and exercised directly. The exact function bytes are also compared with the
decimal instruction blobs embedded in native_core.sov, catching a stale
generated emitter before any result is reported. Copy cases are disjoint:
the runtime handles overlap before entering the forward-only SIMD kernel.

Every child is serial, has a 15-second timeout, and inherits a 1-GiB address
space limit. The harness uses protected pages on both sides of each buffer.
"""
from __future__ import annotations

import argparse
from compact_emitters import instruction_bytes
import hashlib
import json
import os
from pathlib import Path
import resource
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
ASM = ROOT / 'tools/fast/kernels_c3.S'
CORE = ROOT / 'tools/fast/native_core.sov'
THRESHOLD = 8 * 1024 * 1024

HARNESS = r'''#define _GNU_SOURCE
#include <errno.h>
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>

extern void *k_mset(void *, int, int64_t);
extern void *k_mcopy(void *, const void *, int64_t);

struct region { unsigned char *map, *data; size_t map_size, usable; };
static long page_size;
static unsigned long checks;

static size_t round_page(size_t n) {
    return (n + (size_t)page_size - 1) & ~((size_t)page_size - 1);
}

static struct region region_new(size_t need) {
    size_t usable = round_page(need ? need : 1);
    size_t total = usable + (size_t)page_size * 2;
    unsigned char *m = mmap(NULL, total, PROT_NONE,
                            MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (m == MAP_FAILED) { perror("mmap"); exit(90); }
    if (mprotect(m + page_size, usable, PROT_READ | PROT_WRITE) != 0) {
        perror("mprotect"); exit(91);
    }
    struct region r = {m, m + page_size, total, usable};
    return r;
}

static void region_drop(struct region r) {
    if (munmap(r.map, r.map_size) != 0) { perror("munmap"); exit(92); }
}

static void fail(const char *kind, size_t n, size_t a, size_t b,
                 size_t at, unsigned got, unsigned want) {
    fprintf(stderr, "%s n=%zu a=%zu b=%zu byte=%zu got=%u want=%u\n",
            kind, n, a, b, at, got, want);
    exit(1);
}

static void check_set(size_t n, size_t off, int end_at_guard) {
    const unsigned char fill = 0x5b, canary = 0xa7;
    struct region r = region_new(n + off + 96);
    memset(r.data, canary, r.usable);
    unsigned char *p = end_at_guard ? r.data + r.usable - n : r.data + 64 + off;
    if (n == 0 && end_at_guard) p = r.data + r.usable;
    void *ret = k_mset(p, fill, (int64_t)n);
    if (ret != p) fail("set return", n, off, end_at_guard, 0,
                       (unsigned)(uintptr_t)ret, (unsigned)(uintptr_t)p);
    for (size_t i = 0; i < r.usable; ++i) {
        unsigned want = ((unsigned char *)(uintptr_t)p <= r.data + i &&
                         r.data + i < (unsigned char *)(uintptr_t)p + n) ? fill : canary;
        if (r.data[i] != want) fail("set", n, off, end_at_guard, i, r.data[i], want);
    }
    ++checks;
    region_drop(r);
}

static void check_set_nonpositive(int64_t n) {
    unsigned char original[96];
    for (size_t i = 0; i < sizeof original; ++i) original[i] = (unsigned char)(i * 13 + 7);
    void *p = original + 17;
    if (k_mset(p, 0x33, n) != p) fail("set nonpositive return", (size_t)n, 0, 0, 0, 0, 0);
    for (size_t i = 0; i < sizeof original; ++i)
        if (original[i] != (unsigned char)(i * 13 + 7))
            fail("set nonpositive wrote", (size_t)n, 0, 0, i, original[i], (unsigned char)(i * 13 + 7));
    ++checks;
}

static unsigned pattern(size_t i) { return (unsigned)((i * 37 + 11) & 255); }

static void check_copy(size_t n, size_t src_off, size_t dst_off, int end_at_guard) {
    const unsigned char canary = 0xc3;
    struct region s = region_new(n + src_off + 96);
    struct region d = region_new(n + dst_off + 96);
    for (size_t i = 0; i < s.usable; ++i) s.data[i] = (unsigned char)pattern(i + src_off);
    memset(d.data, canary, d.usable);
    unsigned char *sp = end_at_guard ? s.data + s.usable - n : s.data + 64 + src_off;
    unsigned char *dp = end_at_guard ? d.data + d.usable - n : d.data + 64 + dst_off;
    if (n == 0 && end_at_guard) sp = s.data + s.usable, dp = d.data + d.usable;
    unsigned char *snapshot = malloc(n ? n : 1);
    if (!snapshot) { perror("malloc"); exit(93); }
    if (n) memcpy(snapshot, sp, n);
    void *ret = k_mcopy(dp, sp, (int64_t)n);
    if (ret != dp) fail("copy return", n, src_off, dst_off, 0,
                        (unsigned)(uintptr_t)ret, (unsigned)(uintptr_t)dp);
    for (size_t i = 0; i < n; ++i)
        if (dp[i] != snapshot[i]) fail("copy data", n, src_off, dst_off, i, dp[i], snapshot[i]);
    for (size_t i = 0; i < d.usable; ++i) {
        unsigned want = ((unsigned char *)(uintptr_t)dp <= d.data + i &&
                         d.data + i < (unsigned char *)(uintptr_t)dp + n)
                       ? snapshot[(size_t)(d.data + i - dp)] : canary;
        if (d.data[i] != want) fail("copy boundary", n, src_off, dst_off, i, d.data[i], want);
    }
    for (size_t i = 0; i < s.usable; ++i) {
        unsigned want = (unsigned char)pattern(i + src_off);
        if (s.data[i] != want) fail("copy changed source", n, src_off, dst_off, i, s.data[i], want);
    }
    free(snapshot);
    ++checks;
    region_drop(s); region_drop(d);
}

static void check_copy_nonpositive(int64_t n) {
    unsigned char s[96], d[96], old[96];
    for (size_t i = 0; i < sizeof s; ++i) s[i] = (unsigned char)(i * 9 + 3);
    memset(d, 0x61, sizeof d); memcpy(old, d, sizeof d);
    void *p = d + 19;
    if (k_mcopy(p, s + 7, n) != p) fail("copy nonpositive return", (size_t)n, 0, 0, 0, 0, 0);
    if (memcmp(d, old, sizeof d)) fail("copy nonpositive wrote", (size_t)n, 0, 0, 0, 0, 0);
    ++checks;
}

int main(void) {
    page_size = sysconf(_SC_PAGESIZE);
    if (page_size <= 0 || ((size_t)page_size & ((size_t)page_size - 1))) return 94;

    static const size_t lens[] = {0,1,2,7,15,31,32,33,63,64,65,95,96,97,
        127,128,129,159,160,255,256,257,383,384,385};
    static const size_t offsets[] = {0,1,7,15,31,32,63};
    for (size_t i = 0; i < sizeof lens / sizeof lens[0]; ++i) {
        for (size_t j = 0; j < sizeof offsets / sizeof offsets[0]; ++j) {
            check_set(lens[i], offsets[j], 0);
            check_copy(lens[i], offsets[(j + 1) % 7], offsets[j], 0);
        }
        if (lens[i] <= 385) check_set(lens[i], 0, 1), check_copy(lens[i], 0, 0, 1);
    }
    check_set_nonpositive(0); check_set_nonpositive(-1); check_set_nonpositive(INT64_MIN);
    check_copy_nonpositive(0); check_copy_nonpositive(-1); check_copy_nonpositive(INT64_MIN);

    /* Every tested vector/tail length ends exactly at a protected page. */
    for (size_t n = 1; n <= 257; ++n) {
        check_set(n, 0, 1);
        check_copy(n, 0, 0, 1);
    }

    /* Exercise ordinary page-resume vectors, aligned and misaligned pairs. */
    for (size_t n = (size_t)page_size - 65; n <= (size_t)page_size * 3 + 65; n += 997) {
        check_set(n, 29, 0);
        check_copy(n, 13, 29, 0);
    }

    /* Exercise the non-temporal threshold and all 128-byte unroll remainders. */
    static const int delta[] = {-129,-128,-127,-1,0,1,31,32,127,128,129,4097};
    for (size_t i = 0; i < sizeof delta / sizeof delta[0]; ++i) {
        size_t n = (size_t)((int64_t)8388608 + delta[i]);
        check_set(n, 0, 1);
        check_copy(n, 0, 0, 1); /* matching page offsets enable the NT path */
    }
    /* Retain the original 8 MiB controls and also exercise the actual
       1 MiB copy crossover, including misaligned prefixes and guarded ends. */
    for (size_t i = 0; i < sizeof delta / sizeof delta[0]; ++i) {
        size_t n = (size_t)((int64_t)1048576 + delta[i]);
        check_copy(n, 0, 0, 1);
        check_copy(n, 29, 29, 0);
        check_copy(n, 1, 29, 0);
    }
    check_set(8388608 + 257, 29, 0);
    check_copy(8388608 + 257, 29, 29, 0); /* aligned congruent NT prefix */
    check_copy(8388608 + 257, 1, 29, 0);  /* incongruent ordinary path */
    printf("memory kernels: %lu guard/canary cases passed\n", checks);
    return 0;
}
'''


def run(command: list[str | Path], *, cwd: Path = ROOT, timeout: int = 15) -> bytes:
    if shutil.which('timeout') is None:
        raise SystemExit('FAIL: GNU timeout is required for bounded child processes')
    full = ['timeout', '-k', '2s', f'{timeout}s', *map(str, command)]
    def limits():
        resource.setrlimit(resource.RLIMIT_AS, (1024**3, 1024**3))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    try:
        p = subprocess.run(full, cwd=cwd, capture_output=True, timeout=timeout + 3,
                           preexec_fn=limits)
    except subprocess.TimeoutExpired as e:
        raise SystemExit(f'FAIL: child timeout: {full[3:]}') from e
    if p.returncode:
        raise SystemExit(f'FAIL: child rc={p.returncode}: {full[3:]}\n'
                         f'{(p.stderr or p.stdout).decode(errors="replace")[-1800:]}')
    return p.stdout


def object_functions(obj: Path, blob_path: Path) -> dict[str, bytes]:
    syms = run(['nm', '-S', '--defined-only', obj]).decode().splitlines()
    found = {}
    for line in syms:
        fields = line.split()
        if len(fields) == 4 and fields[3] in {'k_mset', 'k_mcopy'}:
            found[fields[3]] = (int(fields[0], 16), int(fields[1], 16))
    assert set(found) == {'k_mset', 'k_mcopy'}, ('missing assembly symbols', found)
    run(['objcopy', '-O', 'binary', '--only-section=.text', obj, blob_path])
    blob = blob_path.read_bytes()
    return {name: blob[off:off + size] for name, (off, size) in found.items()}


def embedded_functions() -> dict[str, bytes]:
    core = CORE.read_text()
    spans = {
        'k_mset': ('emit_vset:\n', 'emit_copy:\n'),
        'k_mcopy': ('emit_copy:\n', 'emit_veq:\n'),
    }
    result = {}
    for name, (start, end) in spans.items():
        assert core.count(start) == core.count(end) == 1, (name, 'emitter anchor')
        body = core.split(start, 1)[1].split(end, 1)[0]
        data = instruction_bytes(body)
        assert data, (name, 'empty embedded emitter')
        result[name] = bytes(data)
    return result


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--output', help='write machine and result hashes as JSON')
    ap.add_argument('--source', default=str(ASM))
    args = ap.parse_args()
    if not ASM.is_file() or not CORE.is_file():
        raise SystemExit('FAIL: assembly source or native compiler source is missing')
    source = Path(args.source).resolve()
    with tempfile.TemporaryDirectory(prefix='sov-memory-kernels-') as td:
        tmp = Path(td)
        obj, binary = tmp / 'kernels.o', tmp / 'kernels.bin'
        cfile, exe = tmp / 'harness.c', tmp / 'harness'
        run(['as', '--64', '-o', obj, source])
        actual = object_functions(obj, binary)
        embedded = embedded_functions()
        for name in ('k_mset', 'k_mcopy'):
            if actual[name] != embedded[name]:
                raise SystemExit(f'FAIL: {name} embedded emitter is stale; regenerate native_core.sov')
        cfile.write_text(HARNESS)
        run(['gcc', '-O2', '-std=c11', '-Wall', '-Wextra', '-Werror',
             '-o', exe, cfile, obj])
        output = run([exe]).decode().strip()
        if not output.startswith('memory kernels: ') or not output.endswith(' cases passed'):
            raise SystemExit(f'FAIL: unexpected harness result: {output!r}')
        result = {
            'passed': True,
            'source': str(source.relative_to(ROOT)),
            'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
            'native_core_sha256': hashlib.sha256(CORE.read_bytes()).hexdigest(),
            'compiler_entrypoints': {name: {'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}
                                    for name, data in actual.items()},
            'embedded_bytes_equal': True,
            'harness': output,
            'guard_pages': 'leading/trailing PROT_NONE pages; small exhaustive tails, page edges, actual 1 MiB copy crossover, retained 8 MiB controls and 128-byte unroll boundaries',
            'copy_overlap': 'excluded by design; runtime checks overlap before calling the forward-only SIMD kernel',
            'child_limits': 'serial GNU timeout -k 2s 15s; RLIMIT_AS 1 GiB; RLIMIT_CORE 0',
        }
        if args.output:
            (ROOT / args.output).write_text(json.dumps(result, indent=2) + '\n')
        print(json.dumps(result, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
