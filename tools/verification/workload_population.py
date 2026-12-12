"""Qualify every retained root/exec source; preserve missing historical scope."""
import json
import platform
import shlex
from common import ROOT, run, sha


def qualify(compiler, runner, scratch):
    if platform.system() == "Linux" and platform.machine().lower() in ("x86_64", "amd64") and not runner:
        from source_population import qualify as classify
        retained = sorted(p.relative_to(ROOT).as_posix() for base in ("tests", "tests/exec")
                          for p in (ROOT / base).glob("*.sov"))
        return classify(compiler, runner, scratch, retained)
    sources = sorted((ROOT/'tests').glob('*.sov')) + sorted((ROOT/'tests/exec').glob('*.sov'))
    manifest = json.loads((ROOT/'tools/fast/targets/bench_manifest.json').read_bytes())
    oracles = {r['source']: r for r in manifest['rows'] if r.get('source') and r.get('stdout_sha256')}
    limits = {r['path']: r for r in json.loads((ROOT/'tools/verification/legacy_sources.json').read_bytes())['rows']}
    contracts={r['path']:r for r in json.loads((ROOT/'tools/verification/fixtures/source-population.json').read_bytes())['rows']}
    rows = []
    for source in sources:
        image = scratch / ('workload.exe' if platform.system() == 'Windows' else 'workload')
        image.unlink(missing_ok=True)
        rel = source.relative_to(ROOT).as_posix()
        contract=contracts[rel]
        command = [*shlex.split(runner), compiler, source, '-o', image, *contract['flags']]
        build = run(command)
        container = image.read_bytes()[:4].hex() if image.is_file() else None
        valid = build['rc'] == 0 and image.is_file()
        oracle = oracles.get(rel)
        source_digest = sha(source.read_bytes())
        oracle_matches_source = oracle is not None and (not oracle.get('source_sha256') or oracle['source_sha256'] == source_digest)
        signature = None
        execution = None
        if valid and oracle_matches_source:
            if platform.system() == 'Darwin':
                signature = run(['codesign', '--force', '--sign', '-', image])
                valid = signature['rc'] == 0
            execution = run([*shlex.split(runner), image, *oracle.get('args', [])]) if valid else None
            valid = bool(execution and execution['rc'] == oracle['expect_rc'] and
                         sha(execution['stdout'].encode()) == oracle['stdout_sha256'] and not execution['stderr'])
        elif valid and oracle:
            valid = False  # A changed source may not inherit an older oracle silently.
        row = dict(name=rel, source_sha256=source_digest, source_bytes=source.stat().st_size,
                   command=list(map(str, command)), build=build, container_prefix=container,
                   signature=signature, execute=execution, oracle=oracle,
                   scope='pinned output/exit oracle' if oracle else 'compile/container only; execution unverified',
                   passed=valid)
        if contract['classification']=='intentional-refusal':
            # Foreign bridges intentionally report code 42 for parser refusals;
            # the native x64 parser retains the more specific syntax diagnostic.
            diagnostics={contract['diagnostic'],'compile failed (code 42)'}
            valid=(source_digest==contract['source_sha256'] and build['rc']==2
                   and not image.exists() and not build['stdout']
                   and any(diagnostic in build['stderr'] for diagnostic in diagnostics))
            row.update(passed=valid,classification='intentional-refusal',contract=contract,
                       scope='Pinned retained legacy syntax refusal; historical execution is not qualified')
        if rel in limits:
            row['source_recovery_audit'] = limits[rel]
        valid=row['passed']
        rows.append(row)
        print(f"{len(rows)}/{len(sources)} {'PASS' if valid else 'FAIL'} {rel}", flush=True)
    metadata = dict(current_root_tests=sum(p.parent == ROOT/'tests' for p in sources),
                    current_exec_workloads=sum(p.parent == ROOT/'tests/exec' for p in sources),
                    current_combined_inventory=len(sources), historical_part1_count=82,
                    historical_root_test_count=131, historical_populations_verified=False,
                    inventory_sha256=sha('\n'.join(r['name']+':'+r['source_sha256'] for r in rows).encode()),
                    executions_with_oracle=sum(r['execute'] is not None for r in rows),
                    limitation='Retained sources are all attempted. The missing original 82/131 populations are not reconstructed or replaced; compile-only rows do not certify execution.')
    return rows, len(sources), metadata
