"""Run every direct library import plus explicitly classified retained facades."""
import shlex
import platform
from common import ROOT, run, sha
from libraries import FACADE_REASONS
from library_classification import classification, INTEGRATIONS
from library_surface import public_surface


def qualify(compiler, runner, scratch):
    modules = sorted((ROOT/'library').glob('*.sov'))
    facades = sorted((ROOT/'library/nonportable').glob('*.sov'))
    files = modules + facades
    rows = []
    for source in files:
        facade = source.parent.name == 'nonportable'
        module = ('nonportable/' if facade else '') + source.stem
        program = scratch/'library-import.sov'
        program.write_text(f'use {module}\nmain:\n    print 1\n')
        image = scratch/('library-import.exe' if platform.system() == 'Windows' else 'library-import')
        image.unlink(missing_ok=True)
        command = [*shlex.split(runner), compiler, program, '-o', image]
        build = run(command)
        signature = None
        if build['rc'] == 0 and image.is_file() and platform.system() == 'Darwin':
            signature = run(['codesign', '--force', '--sign', '-', image])
        execution = (run([*shlex.split(runner), image]) if build['rc'] == 0 and image.is_file()
                     and (signature is None or signature['rc'] == 0) else None)
        imported = bool(execution and (execution['rc'], execution['stdout'], execution['stderr']) == (0, '1\n', ''))
        reason = FACADE_REASONS.get(source.stem) if facade else None
        if facade and not reason and ('carm' in source.stem or 'cx86' in source.stem or source.stem == 'ccore'):
            reason = 'retired compiler backend facade; not standard library'
        category = None
        if not facade:
            _, closure = public_surface(source)
            category = classification(source.stem, '\n'.join((ROOT/name).read_text() for name in closure))
        passed = bool(reason) if facade else imported and (category is None or category['valid'])
        rows.append(dict(name=source.relative_to(ROOT).as_posix(), source_sha256=sha(source.read_bytes()),
                         source_bytes=source.stat().st_size, probe_source_sha256=sha(program.read_bytes()),
                         command=list(map(str, command)), build=build, signature=signature, execute=execution,
                         qualified_import=imported, classification='non-stdlib facade' if facade else
                         category['category'] if category else 'standard library',
                         classification_reason=reason, provider_classification=category,
                         scope='classified retained facade; never an import pass' if facade else 'import, compile and exact smoke output; public API breadth unverified',
                         passed=passed))
        print(f"{len(rows)}/{len(files)} {'PASS' if passed else 'FAIL'} {module}", flush=True)
    return rows, len(files), dict(current_direct_modules=len(modules),
        current_standard_modules=sum(m.stem not in INTEGRATIONS for m in modules),
        current_provider_integrations=sum(m.stem in INTEGRATIONS for m in modules),
        retained_facades=len(facades), current_combined_inventory=len(files), historical_import_count=224,
        qualified_direct_imports=sum(r['qualified_import'] and r['classification'] != 'non-stdlib facade' for r in rows),
        classified_facades=sum(r['classification'] == 'non-stdlib facade' and r['passed'] for r in rows),
        limitation='Every current direct module is attempted. Facade classification is reported separately from import qualification. This smoke audit does not certify all public APIs or recreate the historical 224-module inventory.')
