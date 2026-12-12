#!/usr/bin/env python3
"""Converge the macos kit's reconstructed global block against the compiler.

Reads the compiler's error stream; for every duplicate-name error removes the
name from the marked literal block, for every undeclared-name error adds it;
repeats until the error stream stops changing.  Edits only the block between
the GLOBAL-BLOCK markers.
"""
import re
import subprocess
import sys

ROOT = '/mnt/c~/sovren'
KIT = ROOT + '/compilers/apple/macos/compiler.sov'
CC = ROOT + '/compilers/linux/compiler'
MARK_A = '# == repaired global block (from the retained linux kit) =='
MARK_B = '# == end repaired global block =='


def errors():
    r = subprocess.run([CC, 'compilers/apple/macos/compiler.sov', '-o', '/tmp/mg.bin'],
                       cwd=ROOT, capture_output=True, timeout=900)
    out = (r.stderr + r.stdout).decode('utf-8', 'replace')
    lines = out.split('\n')
    dups, undecl = set(), set()
    i = 0
    while i < len(lines):
        l = lines[i]
        if l.startswith('Error: two with the same name') or l.startswith('Error: duplicate top-level definition'):
            name = lines[i + 1].strip() if i + 1 < len(lines) else ''
            if re.fullmatch(r'[A-Za-z_][A-Za-z_0-9]*', name):
                dups.add(name)
            i += 2
        elif l.startswith('Error: undeclared name'):
            name = lines[i + 1].strip() if i + 1 < len(lines) else ''
            if re.fullmatch(r'[A-Za-z_][A-Za-z_0-9]*', name):
                undecl.add(name)
            i += 2
        else:
            i += 1
    return dups, undecl, len(lines)


def main():
    for it in range(25):
        dups, undecl, nlines = errors()
        if not dups and not undecl:
            print('iteration', it, ': no name errors')
            return 0
        text = open(KIT, encoding='utf-8').read()
        m = re.search(re.escape(MARK_A) + '\n(.*?)' + re.escape(MARK_B), text, re.S)
        if not m:
            print('marker block missing')
            return 2
        block = [l for l in m.group(1).split('\n') if l.strip()]
        names = [re.match(r'^([A-Za-z_][A-Za-z_0-9]*):', l).group(1) for l in block
                 if re.match(r'^([A-Za-z_][A-Za-z_0-9]*):', l)]
        changed = False
        for d in sorted(dups):
            if d in names:
                block = [l for l in block if not l.startswith(d + ':')]
                changed = True
        for u in sorted(undecl):
            if u not in names:
                block.append(u + ': 0')
                changed = True
        if not changed:
            print('iteration', it, ': no block change possible; dups=%s undecl=%s'
                  % (sorted(dups)[:8], sorted(undecl)[:8]))
            return 1
        newblock = MARK_A + '\n' + '\n'.join(block) + '\n' + MARK_B
        text = text[:m.start()] + newblock + text[m.end():]
        open(KIT, 'w', encoding='utf-8').write(text)
        print('iteration', it, ': removed', len(dups & set(names)), 'added', len(undecl - set(names)))
    return 1


if __name__ == '__main__':
    sys.exit(main())
