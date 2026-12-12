#!/usr/bin/env python3
"""Fresh Emit/Load/Execute/Native Verified evidence for all ten Wasm IDs."""
import argparse
import json
import os
from pathlib import Path
import tempfile
from row_evidence import ROOT, command, digest, identity, save


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if hasattr(os, 'sched_setaffinity'):
        os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    result = identity('wasm-linux-x64')
    result.update(kind='R16-wasm-capabilities', rows=[], scope='Exact hello fixture and explicit SIMD/atomic probes; virtual ISA execution does not certify a native OS/device.')
    source = ROOT / 'tools/fast/fixtures/rollout_hello.sov'
    entries = [e for e in json.loads((ROOT / 'compilers/registry.json').read_bytes())['entries'] if e['id'].startswith('webassembly/')]
    result['gate_sha256'] = digest(__file__)
    result['runtime_sha256'] = digest(ROOT / 'tools/wasm/sovren-runtime.mjs')
    result['engine_probe_sha256'] = digest(ROOT / 'tools/verification/wasm_engine_probe.mjs')
    result['tools'] = {tool: command([tool, '--version']) for tool in ('node', 'wasm-tools', 'wasmtime', 'wasm-validate', 'wat2wasm')}
    with tempfile.TemporaryDirectory(prefix='sov-r16-') as temp:
        work = Path(temp)
        for entry in entries:
            profile = entry['id'].split('/')[-1]
            driver = ROOT / entry['executable']
            image = work / (profile + '.wasm')
            built = command([driver, source, '-o', image])
            row = dict(id=entry['id'], lane=result['lane'], run_id=result['run_id'],
                       compiler_sha256=digest(driver), source_sha256=digest(source),
                       emit=built['rc'] == 0 and image.is_file(), load=False, execute=False,
                       native_verified=False, native_reason='WebAssembly engine execution; no native target kernel/device certification', build=built)
            if row['emit']:
                row['image_sha256'] = digest(image)
                raw = image
                if profile == 'webassembly-text':
                    raw = work / 'converted.wasm'
                    row['convert'] = command(['wat2wasm', '--enable-all', image, '-o', raw])
                validator = (['wasm-tools', 'validate', raw] if profile == 'component-model' else ['wasm-validate', '--enable-all', raw])
                row['validation'] = command(validator)
                if row['validation']['rc'] == 0:
                    if profile == 'component-model':
                        # Wasmtime CLI instantiates this component before run.
                        engine = command(['wasmtime', 'run', '-O', 'memory-reservation=0', raw])
                        row['load'] = engine['rc'] == 0
                        row['execute'] = (engine['rc'], engine['stdout'], engine['stderr']) == (0, '42\n', '')
                        row['engine'] = engine
                    else:
                        engine = command(['node', '--no-warnings', ROOT / 'tools/verification/wasm_engine_probe.mjs', raw, work / 'stdout'])
                        try:
                            payload = json.loads(engine['stdout']) if engine['rc'] == 0 else {}
                        except json.JSONDecodeError:
                            payload = {}
                        row['load'] = payload.get('loaded') is True
                        row['execute'] = payload.get('executed') is True and (payload.get('rc'), payload.get('stdout'), payload.get('stderr')) == (0, '42\n', '')
                        row.update(engine=engine, observed=payload)
                row['payload_sha256'] = digest(raw) if raw.exists() else 'MISSING'
            row['passed'] = row['emit'] and row['load'] and row['execute']
            result['rows'].append(row)
            print(profile, row['emit'], row['load'], row['execute'], flush=True)
        result['features'] = []
        for profile, name, source_text, expected, marker in (
            ('wasm32-threads-atomics', 'atomic-add', 'main:\n    unsafe:\n        p: _sov_alloc(16)\n        poke_i64(p,0,40)\n        print atomic_add(p,2)\n        print peek_i64(p,0)\n    return 0\n', '40\n42\n', '.atomic.'),
            ('wasm32-single-instruction-multiple-data', 'simd-equality', 'main:\n    unsafe:\n        p: _sov_alloc(32)\n        i: 0\n        as long as i < 16\n            poke_byte(p,i,97 + i)\n            i: i + 1\n        poke_byte(p,16,0)\n        print simd_eq(as text p,"abcdefghijklmnop")\n        print simd_eq(as text p,"abcdefghijklmnoq")\n        print simd_eq("a","ab")\n        print simd_eq("","")\n', '1\n0\n0\n1\n', 'v128.'),
        ):
            fixture = work / (name + '.sov')
            fixture.write_text(source_text)
            image = work / (name + '.wasm')
            build = command([ROOT / 'compilers/webassembly' / profile / 'compiler', fixture, '-o', image])
            feature = dict(name=name, source=source_text, source_sha256=digest(fixture), build=build, passed=False)
            if build['rc'] == 0 and image.exists():
                disassembly = command(['wasm2wat', '--enable-all', image])
                engine = command(['node', '--no-warnings', ROOT / 'tools/verification/wasm_engine_probe.mjs', image, work / 'stdout'])
                try:
                    observed = json.loads(engine['stdout']) if engine['rc'] == 0 else {}
                except json.JSONDecodeError:
                    observed = {}
                feature.update(image_sha256=digest(image), instructions=marker in disassembly['stdout'], engine=engine,
                               passed=marker in disassembly['stdout'] and observed.get('loaded') is True and observed.get('executed') is True and (observed.get('rc'), observed.get('stdout'), observed.get('stderr')) == (0, expected, ''))
            result['features'].append(feature)
    result['all_profiles_execute'] = len(entries) == 10 and all(r['passed'] for r in result['rows']) and all(r['passed'] for r in result['features'])
    # This row certifies a complete capability matrix, including failures.
    # Successful inventory accounting never promotes unsuccessful execution.
    result['inventory_complete'] = len(entries) == 10 and len({r['id'] for r in result['rows']}) == 10 and all(
        all(isinstance(r[k], bool) for k in ('emit', 'load', 'execute', 'native_verified'))
        and r['compiler_sha256'] and r['source_sha256'] and r['lane'] and r['run_id'] for r in result['rows'])
    result['acceptance'] = 'Complete measured matrix; all_profiles_execute separately reports execution acceptance.'
    control = command(["node", ROOT / "tests/gates/wasm_guest_policy.mjs"])
    result["guest_policy"] = control
    result["passed"] = result["inventory_complete"] and result["all_profiles_execute"] and control["rc"] == 0
    result["acceptance"] = "All ten programs and the distinct atomic, SIMD and guest policy controls must pass."
    return save(args.output, result)


if __name__ == '__main__':
    raise SystemExit(main())
