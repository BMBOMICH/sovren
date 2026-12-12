"""Focused oracle comparisons for fast-engine runtime and language boundaries."""
from pathlib import Path
import json, os, subprocess

ROOT = Path(__file__).resolve().parents[2]
D = Path('/tmp/m7/semantics')
D.mkdir(exist_ok=True)

CASES = {
    'bare_call': 'hello:\n    print "called"\nmain:\n    hello\n',
    'bare_expr': 'answer:\n    return 42\nmain:\n    print answer\n',
    'text_local': 'main:\n    s: "hello"\n    print s\n',
    'text_global': 's: "hello"\nmain:\n    print s\n',
    'text_return': 'hello:\n    return "hello"\nmain:\n    print hello()\n',
    'missing_args': 'f a b:\n    print a\n    print b\nmain:\n    f(8)\n',
    'args7': 'f a b c d e g h:\n    print a\n    print b\n    print c\n    print d\n    print e\n    print g\n    print h\nmain:\n    f(1,2,3,4,5,6,7)\n',
    'args8': 'f a b c d e g h i:\n    print a\n    print h\n    print i\nmain:\n    f(1,2,3,4,5,6,7,8)\n',
    'blank': 'main:\n    s: blank\n    print s is 0\n',
    'comparison_values': 'main:\n    a: 8\n    print a is 8\n    print a is not 9\n    print (a < 9) and (a > 2)\n    print 2 + 3 is 5\n    print 4 <= 3\n    print 4 >= 3\n',
    'comparison_argument': 'identity a:\n    return a\nmain:\n    value: 4 is 4\n    print identity(value)\n    print identity(4 != 4)\n',
    'reassignment': 'main:\n    s: 0\n    s: s + 1\n    print s\n',
    'float': 'main:\n    print 1.5\n',
    'no_main': 'value:\n    return 7\n',
    'initial_self_reference': 'main:\n    badn: badn + 1\n    print badn\n',
}

def run(args):
    try:
        p = subprocess.run(list(map(str, args)), cwd=ROOT, capture_output=True, timeout=20)
        return dict(rc=p.returncode, stdout=p.stdout.decode(errors='replace'), stderr=p.stderr.decode(errors='replace'))
    except subprocess.TimeoutExpired:
        return dict(rc='timeout')

def main():
    report = []
    for name, source in CASES.items():
        src = D / f'{name}.sov'
        src.write_text(source)
        row = dict(name=name)
        for lane, exe in [('control','/tmp/control_compiler'), ('fast',os.environ.get('FAST_ENGINE','/tmp/fsp-m7'))]:
            out = D / f'{lane}-image'
            out.unlink(missing_ok=True)
            result = run([exe, src, '-o', out])
            row[lane] = dict(compile=result)
            if result['rc'] == 0 and out.exists():
                row[lane]['run'] = run([out])
        row['same_behavior'] = (row['control'].get('run') is not None and
                                row['control'].get('run') == row['fast'].get('run'))
        row['same_refusal'] = (row['control']['compile']['rc'] not in (0, 'timeout') and
                               row['control']['compile'] == row['fast']['compile'])
        row['fallback'] = row['fast']['compile']['rc'] == 3
        report.append(row)
        print(name, 'match' if row['same_behavior'] else 'refusal match' if row['same_refusal'] else 'fallback' if row['fallback'] else 'WRONG', flush=True)
    (D / 'report.json').write_text(json.dumps(report,indent=2)+'\n')
    wrong = [row['name'] for row in report if row['fast']['compile']['rc'] == 0 and not row['same_behavior']]
    assert not wrong, wrong

if __name__ == '__main__':
    main()
