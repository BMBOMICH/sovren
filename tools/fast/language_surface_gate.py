#!/usr/bin/env python3
"""Positioned removed-syntax controls through direct and transitive imports.

This finite gate does not certify the complete canonical-grammar contract.
Fixtures, imported modules and images are fresh and removed on every exit.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compiler', default='compilers/linux/compiler')
    parser.add_argument('--compiler-runner', default='')
    parser.add_argument('--runner', default='')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    compiler = (ROOT / args.compiler).resolve()
    prefix = shlex.split(args.compiler_runner)
    runner = shlex.split(args.runner)
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
    forms = [
        ('arrow', 'unused:\n    if 1 -> print 7\n', "removed syntax '->'", 2, 10),
        ('separator', 'unused:\n    x: 0;; x: 1\n', "removed syntax ';;'", 2, 9),
        ('use-block', 'use:\n    num\n', "removed syntax 'use:'", 1, 4),
    ]
    rows = []
    with tempfile.TemporaryDirectory(prefix='sov-surface-') as temp, \
            tempfile.TemporaryDirectory(prefix='sov_surface_', dir=ROOT/'library') as mods:
        directory = Path(temp)
        modules = Path(mods)
        for name, body, message, line, column in forms:
            for depth in (0, 1, 2):
                leaf = modules / 'leaf.sov'
                leaf.write_text(body)
                middle = modules / 'middle.sov'
                middle.write_text(f'use {modules.name}/leaf\n')
                source = body + 'main:\n    return 0\n'
                if depth:
                    target = 'leaf' if depth == 1 else 'middle'
                    source = f'use {modules.name}/{target}\nmain:\n    return 0\n'
                path, image = directory/'input.sov', directory/'image'
                path.write_text(source)
                image.unlink(missing_ok=True)
                command = [*prefix, str(compiler), str(path), '-o', str(image)]
                proc = subprocess.run(command, cwd=ROOT, env=env,
                                      capture_output=True, timeout=30)
                stderr = proc.stderr.decode(errors='replace')
                filename = 'input.sov' if depth == 0 else 'leaf.sov'
                position = rf'{re.escape(filename)}:{line}:{column}: error:'
                passed = (proc.returncode == 2 and message in stderr
                          and re.search(position, stderr) is not None
                          and not image.exists())
                rows.append(dict(name=f'{name}-import-depth-{depth}', command=command,
                                 source_sha256=hashlib.sha256(source.encode()).hexdigest(),
                                 imported_source_sha256=hashlib.sha256(body.encode()).hexdigest(),
                                 expected_position=f'{filename}:{line}:{column}',
                                 expected_exit=2, actual_exit=proc.returncode,
                                 stderr=stderr, output_created=image.exists(), passed=passed))
        literal = 'a -> b ;; c use:'
        (modules/'literal.sov').write_text(
            '# -> ;; use: are comment bytes\nsurface_literal:\n    print "'+literal+'"\n')
        source = f'use {modules.name}/literal\nmain:\n    surface_literal()\n'
        path, image = directory/'literal.sov', directory/'literal'
        path.write_text(source)
        command = [*prefix, str(compiler), str(path), '-o', str(image)]
        build = subprocess.run(command, cwd=ROOT, env=env, capture_output=True, timeout=30)
        run = None
        if build.returncode == 0:
            run = subprocess.run([*runner, str(image)], cwd=ROOT, env=env,
                                 capture_output=True, timeout=30)
        expected = (literal+'\n').encode()
        rows.append(dict(name='imported-literal-and-comment', command=command,
                         source_sha256=hashlib.sha256(source.encode()).hexdigest(),
                         build_exit=build.returncode, stderr=build.stderr.decode(errors='replace'),
                         actual_exit=run.returncode if run is not None else None,
                         expected_stdout_sha256=hashlib.sha256(expected).hexdigest(),
                         actual_stdout_sha256=hashlib.sha256(run.stdout).hexdigest() if run is not None else None,
                         passed=run is not None and run.returncode == 0 and run.stdout == expected))
    report = dict(schema=1, scope='removed syntax and literal preservation only',
                  compiler_sha256=hashlib.sha256(compiler.read_bytes()).hexdigest(),
                  gate_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                  compiler_runner=prefix, runner=runner, rows=rows,
                  passed=all(row['passed'] for row in rows))
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2)+'\n')
    for row in rows:
        print('PASS' if row['passed'] else 'FAIL', row['name'],
              '' if row['passed'] else row.get('stderr', ''), flush=True)
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
