"""Workload parity sweep without strace/work-dir dependencies.

Mirrors the assertions of m7_pure_workloads.py (byte-identical image, else
executed output/exit/stderr equality with varying-address-line tolerance) over
every source the repository actually ships: tests/*.sov + tests/exec/*.sov.
"""
from pathlib import Path
import hashlib, json, os, re, subprocess

ROOT = Path(__file__).resolve().parents[2]
D = Path('/tmp/m7/local-workloads'); D.mkdir(parents=True, exist_ok=True)
ENGINE = os.environ.get('FAST_ENGINE', '/tmp/nc_g2')
CONTROL = '/tmp/control_compiler'


def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()


def run(args, timeout=40):
    try:
        p = subprocess.run(list(map(str, args)), cwd=ROOT, capture_output=True,
                           stdin=subprocess.DEVNULL, timeout=timeout)
        return dict(rc=p.returncode, stdout=p.stdout.decode(errors='replace'),
                    stderr=p.stderr.decode(errors='replace'))
    except subprocess.TimeoutExpired:
        return dict(rc='timeout', stdout='', stderr='')


def main():
    sources = sorted((ROOT / 'tests').glob('*.sov')) + sorted((ROOT / 'tests/exec').glob('*.sov'))
    report = []
    counts = dict(identical=0, executed=0, refusal=0, address=0, bad=0)
    for src in sources:
        out = D / 'image'; ref = D / 'reference'
        out.unlink(missing_ok=True); ref.unlink(missing_ok=True)
        control = run([CONTROL, src, '-o', ref])
        candidate = run([ENGINE, src, '-o', out])
        row = dict(source=str(src.relative_to(ROOT)), control=control, candidate=candidate)
        if control['rc'] == 0 and ref.exists():
            if candidate['rc'] != 0 or not out.exists():
                row['proof'] = 'CANDIDATE FAILED'; counts['bad'] += 1
            elif sha(ref) == sha(out):
                row['proof'] = 'byte-identical image'; counts['identical'] += 1
            else:
                a, b = run([ref], 10), run([out], 10)
                if a == b:
                    row['proof'] = 'executed match'; counts['executed'] += 1
                else:
                    aa = a.get('stdout', '').splitlines()
                    bb = b.get('stdout', '').splitlines()
                    slots = [i for i, (x, y) in enumerate(zip(aa, bb)) if x != y]
                    ok = (len(aa) == len(bb) and a['rc'] == b['rc'] and slots
                          and a.get('stderr') == b.get('stderr')
                          and all(re.fullmatch(r'-?\d+', v) and abs(int(v)) > 4096
                                  for i in slots for v in (aa[i], bb[i])))
                    if ok:
                        row['proof'] = 'executed match, varying address lines'
                        counts['address'] += 1
                    else:
                        row['proof'] = 'BEHAVIOUR DIFF'; counts['bad'] += 1
                        print('DIFF', src.relative_to(ROOT), a, b, flush=True)
        else:
            same = candidate == control
            row['proof'] = 'identical refusal' if same else 'REFUSAL DIFF'
            counts['refusal' if same else 'bad'] += 1
            if not same:
                print('REFUSAL DIFF', src.relative_to(ROOT), control, candidate, flush=True)
        report.append(row)
        (D / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
        print('WORKLOAD', len(report), row['source'], row['proof'], flush=True)
    print('WORKLOAD RESULT', len(report), counts, flush=True)


if __name__ == '__main__':
    main()
