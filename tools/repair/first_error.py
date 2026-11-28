#!/usr/bin/env python3
"""First-error context for a kit: compile, decode err_line into the assembled
--flat text, and print the surrounding lines plus the matched origin search.

    python3 tools/repair/first_error.py KIT [--all] [--ctx N]
"""
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
CC = os.path.join(ROOT, 'compilers', 'linux', 'compiler')


def main():
    kit = sys.argv[1]
    show_all = '--all' in sys.argv
    ctx = 6
    if '--ctx' in sys.argv:
        ctx = int(sys.argv[sys.argv.index('--ctx') + 1])
    r = subprocess.run([CC, kit, '-o', '/tmp/fe.bin'], cwd=ROOT,
                       capture_output=True, timeout=900)
    out = (r.stderr + r.stdout).decode('utf-8', 'replace')
    if os.path.exists('/tmp/fe.bin'):
        os.unlink('/tmp/fe.bin')
        print('BUILDS OK')
        return 0
    lines = out.split('\n')
    flat = None
    rf = subprocess.run([CC, kit, '--flat', '-o', '/tmp/fe_flat.sov'], cwd=ROOT,
                        capture_output=True, timeout=900)
    if os.path.exists('/tmp/fe_flat.sov'):
        with open('/tmp/fe_flat.sov', encoding='utf-8', errors='replace') as f:
            flat = f.read().split('\n')
        os.unlink('/tmp/fe_flat.sov')
    errs = []
    i = 0
    while i < len(lines):
        if lines[i].startswith('Error:'):
            stmt = lines[i + 1] if i + 1 < len(lines) else ''
            ln = None
            j = i + 2
            if j < len(lines) and re.fullmatch(r'-?\d+', lines[j].strip()):
                ln = int(lines[j].strip())
                j += 1
            errs.append((lines[i], stmt, ln))
            i = j
        else:
            i += 1
    print('errors:', len(errs))
    shown = errs if show_all else errs[:1]
    for msg, stmt, ln in shown:
        # err_line can lag the statement; locate the statement itself near ln
        pos = None
        if flat:
            cands = [i for i, l in enumerate(flat)
                     if l.strip() == stmt.strip()]
            near = [i for i in cands if ln and abs(i - (ln - 1)) <= 400]
            pos = (near[0] if near else (cands[0] if len(cands) == 1 else None))
            if pos is None and ln:
                pos = ln - 1
        print('==', msg, '|', stmt[:90], '| flat_line', ln, '| stmt_at',
              (pos + 1) if pos is not None else '?')
        if flat and pos is not None:
            lo = max(0, pos - ctx)
            hi = min(len(flat), pos + ctx + 1)
            for k in range(lo, hi):
                mark = '>>' if k == pos else '  '
                print('%s %5d %s' % (mark, k + 1, flat[k][:100]))
    if not show_all and len(errs) > 1:
        print('... %d more errors' % (len(errs) - 1))
    return 1


if __name__ == '__main__':
    sys.exit(main())
