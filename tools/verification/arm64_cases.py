"""Compile and execute explicit case batches in a disposable ARM64 Linux guest.

Every execution depends on its own successful compiler process. Raw sources,
images, process streams and transport identities remain in the evidence folder.
The caller retains the acceptance oracle and its original case population.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil

from arm64_guest import run_guest

ROOT = Path(__file__).resolve().parents[2]


def arm64_image(path):
    with Path(path).open('rb') as source:
        header = source.read(64)
    return (len(header) == 64 and header[:6] == b'\x7fELF\x02\x01'
            and int.from_bytes(header[18:20], 'little') == 183)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def run_cases(*, compiler, cases, kernel, evidence, child_timeout=15, installation_root=ROOT, extra_inputs=None, system_inputs=None):
    compiler, kernel, evidence, installation_root = map(Path, (compiler, kernel, evidence, installation_root))
    if not arm64_image(compiler):
        raise ValueError('ARM64 guest lane requires an AArch64 ELF compiler')
    if not cases or len(cases) > 2048 or type(child_timeout) is not int or not 1 <= child_timeout <= 120:
        raise ValueError('empty/oversize guest case batch or invalid child deadline')
    evidence.mkdir(parents=True, exist_ok=False)
    inputs = {'compiler': compiler,
              'tools/fast/rt_arm64.sov': installation_root / 'tools/fast/rt_arm64.sov',
                            'compilers/linux/arm64/compiler.arm64': installation_root / 'compilers/linux/arm64/compiler.arm64'}
    for path in sorted((installation_root / 'library').rglob('*.sov')):
        inputs[path.relative_to(installation_root).as_posix()] = path
    for name, path in (extra_inputs or {}).items():
        if name in inputs:
            raise ValueError('extra guest input collides with an installed file: ' + name)
        inputs[name] = Path(path)
    retained_system = {}
    for name, path in (system_inputs or {}).items():
        retained = evidence/'system-inputs'/name.lstrip('/')
        retained.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, retained)
        retained_system[name] = retained
    originals = {}
    for name, path in list(inputs.items()):
        retained = evidence / 'inputs' / name
        retained.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, retained)
        originals[name] = dict(path=str(path), sha256=digest(retained.read_bytes()))
        inputs[name] = retained
    (evidence / 'inputs.json').write_text(json.dumps(originals, indent=2) + '\n')
    commands, dependencies, positions, exports = [], [], [], []
    for index, case in enumerate(cases):
        source = evidence / f'input{index:04}.sov'
        raw = case['source']
        source.write_bytes(raw.encode('utf-8') if isinstance(raw, str) else raw)
        name = source.name
        image = f'output{index:04}'
        inputs[name] = source
        build = len(commands)
        commands.append(['/job/compiler', name, '-o', image, *case.get('flags', [])])
        dependencies.append(None)
        execute = None
        if case.get('execute', True):
            execute = len(commands)
            commands.append([*case.get('execute_prefix', []), '/job/' + image, *case.get('args', [])])
            dependencies.append(build)
        exports.append(image)
        positions.append((build, execute))
    records = []
    try:
        rows, artifacts = run_guest(kernel=kernel, inputs=inputs, commands=commands,
                                    exports=exports, requires=dependencies,
                                    evidence=evidence / 'guest', command_timeout=child_timeout,
                                    timeout=max(120, min(3600, len(commands) * child_timeout + 30)),
                                    system_inputs=retained_system)
        for index, ((build, execute), image) in enumerate(zip(positions, artifacts)):
            for position, kind in ((build, 'build'), (execute, 'execute')):
                if position is None:
                    continue
                for stream in ('stdout', 'stderr'):
                    (evidence / f'{index:04}-{kind}.{stream}').write_bytes(rows[position][stream])
            record = dict(name=cases[index].get('name', str(index)), build=rows[build],
                          execute=rows[execute] if execute is not None else None,
                          image=image, source_sha256=digest(inputs[f'input{index:04}.sov'].read_bytes()))
            if image is not None:
                (evidence / exports[index]).write_bytes(image)
            records.append(record)
        return records
    finally:
        def serial(row):
            return {key: ({k: (dict(bytes=len(v), sha256=digest(v)) if isinstance(v, bytes) else v)
                           for k, v in value.items()} if isinstance(value, dict) else
                          dict(bytes=len(value), sha256=digest(value)) if isinstance(value, bytes) else value)
                    for key, value in row.items()}
        result = dict(schema=1, scope='AArch64 Linux guest under full-system QEMU TCG; no native hardware claim',
                      compiler_sha256=digest(compiler.read_bytes()), kernel_sha256=digest(kernel.read_bytes()),
                      child_timeout_seconds=child_timeout, expected_cases=len(cases),
                      complete=len(records) == len(cases), rows=[serial(row) for row in records])
        (evidence / 'cases.json').write_text(json.dumps(result, indent=2) + '\n')
