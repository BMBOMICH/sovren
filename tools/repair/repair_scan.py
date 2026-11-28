#!/usr/bin/env python3
"""Map a kit's parse errors onto fragment provenance.

Pipeline: compile the kit with the retained linux compiler, capture the
(error, statement, err_line) triples, decode err_line into the assembled
--flat text (err_line - 1 is the 1-based flat line), then attribute each
error to a source file+line: the kit's own expansion (provenance from
flatten_prov) or the region before it (runtime / pulled chunks).
"""
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import flatten_prov  # noqa: E402

CC = os.path.join(ROOT, 'compilers', 'linux', 'compiler')


def compile_errors(kit):
    r = subprocess.run([CC, kit, '-o', '/tmp/repair_scan.bin'],
                       cwd=ROOT, capture_output=True, timeout=600)
    out = (r.stderr + r.stdout).decode('utf-8', 'replace')
    if os.path.exists('/tmp/repair_scan.bin'):
        os.unlink('/tmp/repair_scan.bin')
        return []
    lines = out.split('\n')
    errs = []
    i = 0
    while i < len(lines):
        if lines[i].startswith('Error:'):
            stmt = lines[i + 1] if i + 1 < len(lines) else ''
            ln = None
            if i + 2 < len(lines) and re.fullmatch(r'-?\d+', lines[i + 2].strip()):
                ln = int(lines[i + 2].strip())
                i += 3
            else:
                i += 2
            errs.append({'error': lines[i - 3 if False else 0] if False else None})
            errs[-1] = {'error': None}
            errs[-1] = {'msg': None}
            errs[-1] = {'text': stmt, 'flat_line': (ln - 1) if ln else None,
                        'msg_line': None}
            errs[-1]['msg_line'] = None
        i += 1
    # rebuild with msg captured properly
    errs = []
    i = 0
    while i < len(lines):
        if lines[i].startswith('Error:'):
            msg = lines[i]
            stmt = lines[i + 1] if i + 1 < len(lines) else ''
            ln = None
            j = i + 2
            if j < len(lines) and re.fullmatch(r'-?\d+', lines[j].strip()):
                ln = int(lines[j].strip())
                j += 1
            errs.append({'msg': msg, 'text': stmt,
                         'flat_line': (ln - 1) if ln else None})
            i = j
        else:
            i += 1
    return errs


def flat_of_compiler(kit):
    r = subprocess.run([CC, kit, '--flat', '-o', '/tmp/repair_scan_flat.sov'],
                       cwd=ROOT, capture_output=True, timeout=600)
    if r.returncode != 0:
        return None
    with open('/tmp/repair_scan_flat.sov', encoding='utf-8', errors='replace') as f:
        return f.read().split('\n')


def main():
    kit = sys.argv[1]
    outp = sys.argv[2] if len(sys.argv) > 2 else None
    errs = compile_errors(kit)
    cflat = flat_of_compiler(kit)
    # kit expansion (own includes only)
    kflat, kprov = flatten_prov.flatten(os.path.join(ROOT, kit))
    report = {'kit': kit, 'errors': len(errs), 'items': []}
    if cflat:
        # locate kit-expansion start inside the assembled flat
        off = None
        if kflat:
            needle = kflat[0]
            for i in range(len(cflat) - len(kflat) + 1):
                if cflat[i:i + min(400, len(kflat))] == kflat[:min(400, len(kflat))]:
                    off = i
                    break
        report['kit_offset_in_flat'] = off
        clusters = {}
        for e in errs:
            fl = e['flat_line']
            item = dict(e)
            if fl and cflat and 1 <= fl <= len(cflat):
                item['flat_text'] = cflat[fl - 1][:100]
            prov = None
            if off is not None and fl and (fl - 1 - off) >= 0 and (fl - 1 - off) < len(kprov):
                pf, pl = kprov[fl - 1 - off]
                prov = [os.path.relpath(pf, ROOT), pl]
                try:
                    src_lines = open(pf, encoding='utf-8', errors='replace').read().split('\n')
                    item['src_text'] = src_lines[pl - 1][:100]
                except OSError:
                    pass
            item['prov'] = prov
            key = (tuple(prov) if prov else ('?',), e['msg'])
            clusters.setdefault(key, []).append(fl)
            report['items'].append(item)
        report['clusters'] = [
            {'file': k[0][0] if k[0] != ('?',) else '?', 'line': k[0][1] if k[0] != ('?',) else None,
             'msg': k[1], 'count': len(v), 'flat_lines': v[:12]}
            for k, v in sorted(clusters.items(), key=lambda kv: -len(kv[1]))]
    if outp:
        with open(outp, 'w', encoding='utf-8') as f:
            json.dump(report, f, indent=1)
    print('errors:', report['errors'], 'kit_offset:', report.get('kit_offset_in_flat'))
    for c in report.get('clusters', [])[:25]:
        print('%-58s %-46s x%d' % (str(c['file']) + ':' + str(c['line']), c['msg'][:46], c['count']))
    return 0


if __name__ == '__main__':
    sys.exit(main())
