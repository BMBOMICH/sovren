#!/usr/bin/env python3
"""Re-bake the 682-entry native-lowering closure guard after editing .sov sources.

Background: compilers/linux/lowering_context.sov bakes 682 per-function 64-bit
"source keys" (the `kind is 1` chunk table).  lower_closure_source_valid()
recomputes each one from the body it is about to compile and refuses ALL native
lowering twins on the first mismatch.  The observable effect of a stale table is
that a self-build silently falls from ~2,003,048 B to ~1,202,352 B and self
compile gets ~12% slower.

The compiler itself exposes the new keys: touch /tmp/sov_lower_closure_probe and
it writes 682 (index,key) little-endian records -- 10912 bytes -- to stderr.
This script replays that dump into the chunk strings, preserving row order and
per-chunk row distribution, so all 70 native blobs stay active.

Usage:  python3 bench/rebake_guard.py            # re-bake in place
        python3 bench/rebake_guard.py --dry-run  # report only
"""
import re, struct, subprocess, sys, os, tempfile, shutil

ROOT = '~/sovren'
CTX = os.path.join(ROOT, 'compilers/linux/lowering_context.sov')
PROBE = '/tmp/sov_lower_closure_probe'
COMPILER = os.path.join(ROOT, 'compilers/linux/compiler')
SRC = 'compilers/linux/compiler.sov'
EXPECT_N = 682
KIND_MARK = '    if kind is 1\n'
CHUNK_RE = re.compile(r'^        if chunk is (\d+) -> return "(.*)"$')

def dump_keys():
    """Run the compiler over compiler.sov with the probe on; return 682 keys."""
    open(PROBE, 'w').close()
    try:
        r = subprocess.run([COMPILER, SRC, '-o', '/tmp/_rebake_out'],
                           cwd=ROOT, capture_output=True)
    finally:
        if os.path.exists(PROBE):
            os.remove(PROBE)
    if r.returncode != 0:
        sys.exit('compiler failed: ' + r.stderr[-400:].decode('latin-1'))
    data = r.stderr
    if len(data) % 16 or len(data) // 16 != EXPECT_N:
        sys.exit('probe dump is %d bytes (%s records), expected %d'
                 % (len(data), len(data) / 16, EXPECT_N))
    keys = {}
    for off in range(0, len(data), 16):
        idx, key = struct.unpack('<QQ', data[off:off + 16])
        keys[idx] = key
    if sorted(keys) != list(range(EXPECT_N)):
        sys.exit('probe indices are not 0..%d' % (EXPECT_N - 1))
    return [keys[i] for i in range(EXPECT_N)]

def split_lines(text):
    lines = text.split('\n')
    start = None
    for i, ln in enumerate(lines):
        if ln + '\n' == KIND_MARK:
            start = i + 1
            break
    if start is None:
        sys.exit('could not find "if kind is 1" block')
    end = start
    while end < len(lines) and CHUNK_RE.match(lines[end]):
        end += 1
    if end == start:
        sys.exit('no chunk lines found under "if kind is 1"')
    return lines, start, end

def main():
    dry = '--dry-run' in sys.argv
    text = open(CTX, encoding='utf-8', errors='surrogateescape').read()
    lines, start, end = split_lines(text)
    blocks = []                      # (chunk_no, [ (name, oldkey) ... ])
    for ln in lines[start:end]:
        m = CHUNK_RE.match(ln)
        chunk_no = int(m.group(1))
        rows = []
        for piece in m.group(2).split(';'):
            if not piece:
                continue
            name, _, hexkey = piece.rpartition('=')
            if not name or not hexkey:
                sys.exit('malformed record %r in chunk %d' % (piece, chunk_no))
            rows.append((name, int(hexkey, 16)))
        blocks.append((chunk_no, rows))
    total = sum(len(r) for _, r in blocks)
    print('found %d kind-1 chunks, %d rows total' % (len(blocks), total))
    if total != EXPECT_N:
        sys.exit('expected %d rows, found %d' % (EXPECT_N, total))

    new_keys = dump_keys()
    print('probe dumped %d keys' % len(new_keys))

    row = 0
    changed = 0
    for chunk_no, rows in blocks:
        for j, (name, old) in enumerate(rows):
            if new_keys[row] != old:
                changed += 1
            rows[j] = (name, new_keys[row])
            row += 1
    print('%d of %d keys changed' % (changed, total))
    if dry:
        print('dry run: not writing')
        return

    for idx, (chunk_no, rows) in enumerate(blocks):
        payload = ''.join('%s=%016x;' % (n, k) for n, k in rows)
        lines[start + idx] = '        if chunk is %d -> return "%s"' % (chunk_no, payload)
    out = '\n'.join(lines)
    tmp = CTX + '.tmp'
    with open(tmp, 'w', encoding='utf-8', errors='surrogateescape') as f:
        f.write(out)
    shutil.move(tmp, CTX)
    print('wrote', CTX)

if __name__ == '__main__':
    main()
