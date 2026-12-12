"""Exactly sixteen Goose workloads against independent fresh C twin processes."""
import os
import platform
import shlex
import shutil
import statistics
from pathlib import Path
from case_batch import native_arm64, text_process
from common import ROOT, run, sha
from goose_arm64 import NAMES
from goose_twins import qualify as qualify_twins


def qualify(compiler, runner, scratch, *, kernel=None):
    reference_cc = os.environ.get('CC')
    cc = shlex.split(reference_cc) if reference_cc else [shutil.which('cc') or shutil.which('gcc') or shutil.which('clang') or 'cc']
    rows = []
    guest = None
    kernel = kernel or os.environ.get('SOVREN_ARM64_KERNEL')
    header=Path(compiler).read_bytes()[:20]
    is_arm64=len(header)==20 and header[:4]==b'\x7fELF' and int.from_bytes(header[18:20],'little')==183
    if is_arm64 and not native_arm64() and kernel:
        from arm64_cases import run_cases
        cases = [dict(name=name+'-'+str(index),source=(ROOT/f'tests/goose/{name}.sov').read_text())
                 for name in NAMES for index in range(3)]
        guest = run_cases(compiler=compiler,cases=cases,kernel=Path(kernel),
                          evidence=scratch/'arm64-cases',child_timeout=30)
    for name in NAMES:
        source = ROOT/f'tests/goose/{name}.sov'
        twin = ROOT/f'tools/fast/twins/goose/{name}.c'
        image = scratch/(name+('.exe' if platform.system() == 'Windows' else ''))
        reference = scratch/(name+'-reference'+('.exe' if platform.system() == 'Windows' else ''))
        build_command = [*shlex.split(runner), compiler, source, '-o', image]
        twin_command = [*cc, '-O2', twin, '-o', reference]
        position = len(rows) * 3
        if guest is None:
            build = run(build_command)
        else:
            builds = [text_process(record['build']) for record in guest[position:position+3]]
            build = dict(builds[0], repeated_builds=builds,
                         scope='three successful full-system guest compiler processes required')
            build['rc'] = next((part['rc'] for part in builds if part['rc']),0)
            if build['rc'] == 0 and all(record['image'] is not None for record in guest[position:position+3]):
                image.write_bytes(guest[position]['image'])
            else:
                build['rc'] = build['rc'] or 125
        twin_build = run(twin_command)
        signature = None
        if build['rc'] == 0 and image.is_file() and platform.system() == 'Darwin':
            signature = run(['codesign', '--force', '--sign', '-', image])
        samples = []
        if build['rc'] == 0 and twin_build['rc'] == 0 and image.is_file() and reference.is_file() and (signature is None or signature['rc'] == 0):
            for index in range(3):
                actual = (run([*shlex.split(runner), image]) if guest is None else
                          text_process(guest[position+index]['execute']))
                if actual is None:
                    actual = dict(rc=125,stdout='',stderr='execution skipped after a failed guest compiler')
                oracle = run([reference])
                samples.append(dict(index=index, execute=actual, oracle=oracle,
                    passed=(actual['rc'],actual['stdout'],actual['stderr']) == (0,oracle['stdout'],'') and oracle['rc'] == 0 and not oracle['stderr']))
        passed = len(samples) == 3 and all(r['passed'] for r in samples)
        language_twins = qualify_twins(name, samples[0]['oracle']['stdout'], repetitions=3) if passed else []
        passed = passed and len(language_twins)==2 and all(twin['passed'] for twin in language_twins)
        row = dict(name=name, source=source.relative_to(ROOT).as_posix(), source_sha256=sha(source.read_bytes()),
            source_bytes=source.stat().st_size, twin=twin.relative_to(ROOT).as_posix(), twin_sha256=sha(twin.read_bytes()),
            compiler_command=list(map(str, build_command)), twin_command=list(map(str, twin_command)),
            build=build, twin_build=twin_build, signature=signature, samples=samples,
            language_twins=language_twins, passed=passed,
            scope='Three independent executions per implementation; exact output/exit comparison. QEMU timings remain emulation measurements.')
        if passed:
            row.update(stdout_sha256=sha(samples[0]['execute']['stdout'].encode()),
                sov_median_ms=(1000*statistics.median(r['execute']['seconds'] for r in samples) if guest is None else None),
                reference_median_ms=1000*statistics.median(r['oracle']['seconds'] for r in samples))
        rows.append(row)
        print(f"{len(rows)}/16 {'PASS' if passed else 'FAIL'} {name}", flush=True)
    return rows, 16, dict(current_combined_inventory=16, language_implementations=48,
        goose48_passed=all(row['passed'] for row in rows), samples_per_implementation=3,
        reference_host=platform.platform(), reference_compiler=cc,
        limitation='QEMU ARM64 execution is not native hardware qualification or native throughput parity; C twins run on the actual host ISA. No result/build cache is reused.')
