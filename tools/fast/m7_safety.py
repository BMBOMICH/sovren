"""Execute tracing and output-error checks; all scratch stays in /tmp/m7."""
from pathlib import Path
import json, os, subprocess

ROOT = Path(__file__).resolve().parents[2]
D = Path('/tmp/m7/safety')
D.mkdir(exist_ok=True)
FAST = '/tmp/fsp-m7'

def call(args, env=None):
    p = subprocess.run(list(map(str, args)), cwd=ROOT, env=env,
                       capture_output=True, timeout=20)
    return dict(rc=p.returncode, stdout=p.stdout.decode(), stderr=p.stderr.decode())

def main():
    src = D / 'trace.sov'
    src.write_text('pair a b:\n    print a\n    print b\n    return a + b\n'
                   'main:\n    pair(12345, 67890)\n    return 0\n')
    report = {}
    out = D / 'image'
    for mode, expected in [(None, '12345\n67890\n'),
                           ('1', '6\n2\n12345\n3\n67890\n4\n7\n'),
                           ('2', '5\n1\n12345\n67890\n')]:
        env = dict(os.environ)
        if mode is not None: env['FAST_TRACE'] = mode
        compiled = call([FAST, src, '-o', out], env)
        assert compiled['rc'] == 0, compiled
        executed = call([out])
        assert executed == dict(rc=0, stdout=expected, stderr=''), (mode, executed)
        report['trace_' + str(mode)] = executed
    for name, args in [('full_device', [FAST, src, '-o', '/dev/full']),
                       ('missing_directory', [FAST, src, '-o', D/'missing'/'image']),
                       ('zero_count', [FAST, src, '-o', out, '--bench', '0']),
                       ('negative_count', [FAST, src, '-o', out, '--bench', '-1'])]:
        report[name] = call(args)
        assert report[name]['rc'] == 2, (name, report[name])
    (D/'report.json').write_text(json.dumps(report, indent=2)+'\n')
    print('SAFETY 7/7', flush=True)

if __name__ == '__main__': main()
