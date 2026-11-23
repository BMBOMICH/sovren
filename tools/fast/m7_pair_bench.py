"""Paired cold-process self-build timing on a fresh Linux source snapshot.

No translated artifacts are reused.  File-system page caching is uncontrolled.
The loaded-input benchmark excludes file ingestion and output serialization.
"""
from pathlib import Path
import hashlib, json, os, statistics, subprocess, sys, time

D = Path('/tmp/m7')
ROOT = Path(__file__).resolve().parents[2]
PROJECT = D / 'linux-project'
SRC = 'compilers/linux/compiler.sov'

def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def main():
    baseline, candidate = map(Path, sys.argv[1:3])
    runs = int(sys.argv[3]) if len(sys.argv) > 3 else 21
    report = dict(baseline=sha(baseline), candidate=sha(candidate), runs=runs,
                  conditions='WSL2; Linux source snapshot; alternating fresh processes; OS page cache uncontrolled',
                  result_caching=False, samples={'baseline': [], 'candidate': []})
    outputs = {}
    for i in range(runs):
        order = ('baseline', 'candidate') if i % 2 == 0 else ('candidate', 'baseline')
        for lane in order:
            exe = baseline if lane == 'baseline' else candidate
            out = D / f'paired-{lane}-image'
            out.unlink(missing_ok=True)
            t = time.perf_counter_ns()
            p = subprocess.run([str(exe), SRC, '-o', str(out)], cwd=PROJECT,
                               capture_output=True, timeout=60)
            ms = (time.perf_counter_ns() - t) / 1e6
            assert p.returncode == 0, (lane, p.returncode, p.stderr)
            outputs[lane] = sha(out)
            report['samples'][lane].append(ms)
    assert outputs['baseline'] == outputs['candidate'], outputs
    report['image_sha256'] = outputs['candidate']
    report['summary'] = {k: dict(min_ms=min(v), median_ms=statistics.median(v))
                         for k, v in report['samples'].items()}
    report['median_change_percent'] = 100 * (report['summary']['candidate']['median_ms'] /
                                           report['summary']['baseline']['median_ms'] - 1)
    report['profiles'] = {}
    report['loaded_input'] = {}
    for lane, exe in [('baseline', baseline), ('candidate', candidate)]:
        p = subprocess.run([str(exe), SRC, '-o', str(D / 'phase-image')], cwd=PROJECT,
                           capture_output=True, env={**os.environ, 'FAST_PROFILE': '1'}, check=True)
        report['profiles'][lane] = p.stderr.decode()
        p = subprocess.run([str(exe), SRC, '-o', str(D / 'loaded-image'), '--bench', '21'],
                           cwd=PROJECT, capture_output=True, check=True)
        report['loaded_input'][lane] = p.stderr.decode()
    (D / 'paired-benchmark.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({k: report[k] for k in ['summary', 'median_change_percent', 'profiles', 'loaded_input']}, indent=2))

if __name__ == '__main__':
    main()
