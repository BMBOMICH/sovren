#!/usr/bin/env python3
"""Provenance-tracking flatten of a .sov kit's include-fragment spans.

Mirrors splice_inc (compilers/shared/cx86_p7.sov) line for line: iterative
passes (cap 64), include detection on the stripped line, indent prefix
re-applied to every spliced line, %N parameter substitution, and the
positive-pin drift check recorded as a diagnostic instead of a hard error.

Every output line carries provenance [file, 1-based line] so a parse error in
the compiler's --flat output can be traced to the fragment that produced it.

    python3 tools/repair/flatten_prov.py KIT.sov --flat OUT.sov --prov OUT.json
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))

INC_RE = re.compile(r'^(\s*)include\s+(\S+\.sov)\s*(.*)$')
PASS_CAP = 64
BYTE_CAP = 134217728

_cache = {}
_diagnostics = []


def block(path):
    if path not in _cache:
        with open(path, encoding='utf-8', errors='replace') as f:
            text = f.read()
        lines = text.split('\n')
        # the compiler's line splitter emits no trailing empty element for a
        # newline-terminated file
        if lines and lines[-1] == '' and text.endswith('\n'):
            lines.pop()
        _cache[path] = lines
    return _cache[path]


def psub(line, toks):
    out = []
    i, n = 0, len(line)
    while i < n:
        c = line[i]
        hit = False
        if c == '%' and i + 1 < n and line[i + 1].isdigit():
            k = int(line[i + 1])
            if k > 0:
                v = toks[k - 1] if k <= len(toks) else ''
                if v:
                    out.append(v)
                    i += 2
                    hit = True
        if not hit:
            out.append(c)
            i += 1
    return ''.join(out)


def parse_spec(rest):
    """rest after 'include <name>' -> (start, count, pars, pin, dgh)"""
    pars = []
    pin = None
    work = rest
    op = work.find('(')
    if op >= 0:
        cp = work.find(')', op)
        if cp >= 0:
            pars = [t for t in work[op + 1:cp].split(' ') if t.strip()]
            work = work[:op] + work[cp + 1:]
    nums = []
    for t in work.split():
        m = re.fullmatch(r'(#?)(-?\d+)', t)
        if m:
            v = int(m.group(2))
            if nums or m.group(1) or v < 0 or len(nums) < 2:
                nums.append(v)
    start = nums[0] if len(nums) >= 1 else 0
    count = nums[1] if len(nums) >= 2 else 0
    # pin: a third number (bare or #-prefixed) per splice_inc
    if len(nums) >= 3:
        pin = nums[2]
    return start, count, pars, pin


def resolve(name, base):
    for cand in (name, os.path.join(base, name), os.path.join(ROOT, 'library', name),
                 os.path.join(ROOT, name)):
        if os.path.isfile(cand):
            return cand
    return None


def flatten(path, base=None):
    if base is None:
        base = os.path.dirname(os.path.abspath(path))
    abspath = os.path.abspath(path)
    src = block(abspath)
    lst = [(ln, abspath, i + 1) for i, ln in enumerate(src)]
    for _pass in range(1, PASS_CAP + 1):
        acc = []
        changed = False
        total = 0
        for line, lfile, lno in lst:
            t = line.lstrip(' \t')
            m = INC_RE.match(t)
            if not m:
                acc.append((line, lfile, lno))
                continue
            name, rest = m.group(2), m.group(3)
            target = resolve(name, base)
            if target is None:
                acc.append((line, lfile, lno))
                continue
            changed = True
            start, count, pars, pin = parse_spec(rest)
            tabspath = os.path.abspath(target)
            sub = block(tabspath)
            indent = line[:len(line) - len(t)]
            lo = (start - 1) if start > 0 else 0
            hi = min(lo + count, len(sub)) if count > 0 else len(sub)
            for j in range(lo, hi):
                fj = sub[j]
                fs = fj.lstrip(' \t')
                if not fs:
                    acc.append(('', tabspath, j + 1))
                    continue
                if pars:
                    fj = psub(fj, pars)
                    fs = fj.lstrip(' \t')
                if indent:
                    fj = indent + fj
                acc.append((fj, tabspath, j + 1))
                total += len(fj)
                if total > BYTE_CAP:
                    raise RuntimeError('include expansion runaway at %s:%d' % (name, start))
            # pin diagnostic (drift evidence, not fatal here)
            if pin is not None and pin > 0 and count > 0:
                h = span_hash(sub, lo, hi)
                if h != pin:
                    _diagnostics.append({'ref': os.path.relpath(abspath, ROOT),
                                         'line': lno, 'name': name,
                                         'start': start, 'count': count,
                                         'want': pin, 'got': h})
        if not changed:
            break
        lst = acc
    else:
        raise RuntimeError('include nesting too deep (cycle?) in ' + path)
    return [l for l, _, _ in lst], [[f, n] for _, f, n in lst]


def span_hash(lines, lo, hi):
    """The compiler's inc_span_hash: h=7; per byte h = (h*16777619) ^ byte,
    with 64-bit wraparound, over the span's raw lines."""
    h = 7
    mask = (1 << 64) - 1
    for j in range(lo, hi):
        for b in lines[j].encode('utf-8', 'replace'):
            h = ((h * 16777619) & mask) ^ b
    if h >= (1 << 63):
        h -= (1 << 64)
    return h


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        return 2
    kit = a[0]
    flatp = provp = diagp = None
    if '--flat' in a:
        flatp = a[a.index('--flat') + 1]
    if '--prov' in a:
        provp = a[a.index('--prov') + 1]
    if '--diag' in a:
        diagp = a[a.index('--diag') + 1]
    lines, prov = flatten(kit)
    if flatp:
        with open(flatp, 'w', encoding='utf-8') as f:
            f.write('\n'.join(lines) + '\n')
    if provp:
        with open(provp, 'w', encoding='utf-8') as f:
            json.dump({'kit': kit, 'lines': prov}, f)
    if diagp:
        with open(diagp, 'w', encoding='utf-8') as f:
            json.dump(_diagnostics, f, indent=1)
    if not flatp and not provp:
        sys.stdout.write('\n'.join(lines) + '\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
