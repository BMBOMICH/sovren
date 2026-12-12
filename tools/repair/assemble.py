#!/usr/bin/env python3
"""Assemble the exact text the linux compiler parses for a kit, with provenance.

Replicates main()'s pipeline up to the parse input:

  1. splice_inc over the kit text (iterative include-span expansion,
     indent prefix, %N substitution, pin checks recorded as diagnostics)
  2. one '# pad line ...' line prepended
  3. pull_uses BFS over `use` lines (whole-module pulls, alias renaming
     for `use name:` binding blocks), chunks prepended in BFS order
  4. tools/fast/rt.sov text + the _sov_thread_exit tail prepended (need=1)

Provenance: every output line maps to [file, 1-based line].  Renames and
blanking do not move lines, so err_line-1 from a failed compile indexes
directly into the assembled text.

    python3 tools/repair/assemble.py KIT.sov --flat OUT.sov --prov OUT.json
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import flatten_prov as fp  # noqa: E402  (block cache, psub, span_hash)

USE_RE = re.compile(r'^(\s*)use\s+([^:\s]+)(:?)\s*(.*)$')
USE_BIND_RE = re.compile(r'^\s*([A-Za-z_][A-Za-z_0-9]*)(?:\s+as\s+([A-Za-z_][A-Za-z_0-9]*))?\s*$')


def splice_with_prov(path):
    """fp.flatten but tracking provenance; returns (lines, prov)."""
    return fp.flatten(path)


def topdefs(lines):
    out = []
    for ln in lines:
        if not ln or ln[0] in ' \t#':
            continue
        m = re.match(r'^([A-Za-z_][A-Za-z_0-9]*)\s*(\([^)]*\))?\s*:', ln)
        if m:
            out.append(m.group(1))
    return out


def ren_word(text, old, new):
    out = []
    i, n = 0, len(text)
    ol = len(old)
    q = 0
    wordch = lambda b: (b == 95 or 48 <= b <= 57 or 65 <= b <= 90 or 97 <= b <= 122)
    while i < n:
        b = text[i]
        d = 0
        if q == 1:
            out.append(b)
            if b == '"':
                q = 0
            d = 1
        if q == 2:
            out.append(b)
            if b == '`':
                q = 0
            d = 1
        if not d and b == '"':
            q = 1
            out.append(b)
            i += 1
            d = 1
        if not d and b == '`':
            q = 2
            out.append(b)
            i += 1
            d = 1
        if not d:
            pb = text[i - 1] if i > 0 else ' '
            if not wordch(ord(pb)):
                if text.startswith(old, i):
                    ab = text[i + ol] if i + ol < n else ' '
                    if not wordch(ord(ab)):
                        out.append(new)
                        i += ol
                        d = 1
        if not d:
            out.append(b)
            i += 1
    return ''.join(out)


def alias_chunk(lines, alias):
    names = topdefs(lines)
    text = '\n'.join(lines)
    for nm in names:
        text = ren_word(text, nm, alias + '__' + nm)
    return text.split('\n')


def pull_uses(lines_with_prov, base_map):
    """One BFS round: collect (chunk_lines, chunk_prov, chunk_key) in order."""
    seen = set()
    out = []
    for line, lf, ln in lines_with_prov:
        t = line.lstrip(' \t')
        m = USE_RE.match(t)
        if not m:
            continue
        name, colon, rest = m.group(2), m.group(3), m.group(4)
        if colon:
            # binding block: each indented line below is `mod as alias`
            idx = lines_with_prov.index((line, lf, ln))
            j = idx + 1
            while j < len(lines_with_prov):
                l2, f2, n2 = lines_with_prov[j]
                if not l2.strip():
                    j += 1
                    continue
                ind2 = len(l2) - len(l2.lstrip(' \t'))
                ind0 = len(line) - len(line.lstrip(' \t'))
                if ind2 <= ind0:
                    break
                bm = USE_BIND_RE.match(l2.strip())
                if not bm:
                    break
                bname = bm.group(1)
                balias = bm.group(2) or ''
                key = (bname, balias)
                if key not in seen:
                    seen.add(key)
                    out.append(pull_module(bname, balias, f2, n2))
                j += 1
        else:
            sp = rest.find(' as ')
            alias = rest[sp + 4:].strip() if sp >= 0 else ''
            nm = rest[:sp].strip() if sp >= 0 else rest.strip()
            if nm:
                name = nm
            key = (name, alias)
            if key not in seen:
                seen.add(key)
                out.append(pull_module(name, alias, lf, ln))
    return out


def pull_module(name, alias, from_file, from_line):
    path = None
    for cand in (os.path.join(ROOT, 'library', name + '.sov'),):
        if os.path.isfile(cand):
            path = cand
            break
    if path is None:
        return None
    lines, prov = splice_with_prov(path)
    if alias:
        lines2 = alias_chunk(lines, alias)
        prov2 = list(prov)  # renames do not move lines
    else:
        lines2, prov2 = lines, prov
    return {'name': name, 'alias': alias, 'from': [from_file, from_line],
            'lines': lines2, 'prov': prov2}


def assemble(kit, need=True):
    abspath = os.path.abspath(kit) if os.path.isabs(kit) else os.path.join(ROOT, kit)
    klines, kprov = splice_with_prov(abspath)
    pad = '# pad line keeps the user first line off the last chunk line'
    src = [(pad, abspath, 0)] + list(zip(klines, [p[0] for p in kprov], [p[1] for p in kprov]))
    src = [(l, f, n) for (l, f, n) in src]

    # BFS chunk rounds (matches main(): pu_first, then rounds over chunks)
    rounds = []
    current = src
    seen_any = True
    all_chunks = []
    round_seen = set()
    while True:
        chunks = pull_uses(current, None)
        fresh = []
        for c in chunks:
            if c is None:
                continue
            key = (c['name'], c['alias'])
            if key in round_seen:
                continue
            round_seen.add(key)
            fresh.append(c)
            all_chunks.append(c)
        if not fresh:
            break
        nxt = []
        for c in fresh:
            nxt.extend(zip(c['lines'], [p[0] for p in c['prov']], [p[1] for p in c['prov']]))
        current = nxt
    # take_use dedupes by (name,alias) globally via used_libs; simulate: drop
    # repeats anywhere in the sequence
    seen = set()
    chunks_ordered = []
    for c in all_chunks:
        key = (c['name'], c['alias'])
        if key in seen:
            continue
        seen.add(key)
        chunks_ordered.append(c)

    out, oprov = [], []
    if need:
        rtp = os.path.join(ROOT, 'tools', 'fast', 'rt.sov')
        with open(rtp, encoding='utf-8', errors='replace') as f:
            rt = f.read().split('\n')  # raw split: trailing newline -> one empty element
        for i, l in enumerate(rt):
            out.append(l)
            oprov.append([rtp, i + 1])
        out.append('')  # rt_splice_all's own newline after rt
        oprov.append(['rt-tail', 0])
        out.append('_sov_thread_exit:')
        oprov.append(['rt-tail', 0])
        out.append('    syscall(60, 0, 0, 0, 0, 0, 0)')
        oprov.append(['rt-tail', 0])
        out.append('    return 0 - 1')
        oprov.append(['rt-tail', 0])
    for c in chunks_ordered:
        for l, p in zip(c['lines'], c['prov']):
            out.append(l)
            oprov.append([p[0], p[1]])
    for l, f, n in src:
        out.append(l)
        oprov.append([f, n])
    return out, oprov


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        return 2
    kit = a[0]
    flatp = provp = None
    if '--flat' in a:
        flatp = a[a.index('--flat') + 1]
    if '--prov' in a:
        provp = a[a.index('--prov') + 1]
    lines, prov = assemble(kit)
    if flatp:
        with open(flatp, 'w', encoding='utf-8') as f:
            f.write('\n'.join(lines) + '\n')
    if provp:
        with open(provp, 'w', encoding='utf-8') as f:
            json.dump({'kit': kit, 'lines': [[os.path.relpath(f, ROOT), n] for f, n in prov]}, f)
    if not flatp and not provp:
        sys.stdout.write('\n'.join(lines) + '\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
