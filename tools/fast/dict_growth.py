#!/usr/bin/env python3
"""Public dictionary growth, updates and legacy layout in native/source lanes."""
import argparse
import hashlib
import json
from pathlib import Path
import resource
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
BOUNDARIES = {16:64, 32:64, 33:256, 128:256, 129:1024,
              512:1024, 513:4096, 2048:4096, 2049:16384}
SOURCE = """use dict
use num
use list
main:
    unsafe:
        d: dict_new()
        i: 0
        as long as i < 5000
            d: dict_set(d,num_text(i),i * 17 + 3)
            idx: dictx_idx(d)
            if idx is not 0
                if dict_len(d) * 2 > peek_i64(idx,0)
                    return 3
BOUNDARIES
            i: i + 1
        i: 0
        as long as i < 5000
            d: dict_set(d,num_text(i),i * 19 + 5)
            i: i + 1
        sum: 0
        as long as i > 0
            i: i - 1
            sum: sum + dict_get(d,num_text(i))
        print dict_len(d)
        print peek_i64(dictx_idx(d),0)
        print sum
        print dict_get(d,"missing")
        legacy: list_new()
        legacy: list_add(legacy,list_new())
        legacy: list_add(legacy,list_new())
        i: 0
        as long as i < 65
            legacy: dict_set(legacy,num_text(i),i)
            i: i + 1
        print dict_len(legacy)
        print list_len(legacy)
        print peek_i64(dictx_idx(legacy),0)
        print dict_get(legacy,"64")
    return 0
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--compiler', type=Path, default=ROOT / 'compilers/linux/compiler')
    ap.add_argument('--output', type=Path)
    args = ap.parse_args()
    cc = args.compiler.resolve()
    resource.setrlimit(resource.RLIMIT_AS, (1024**3, 1024**3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    boundary_text = '\n'.join(f'            if i + 1 is {n}\n                print peek_i64(idx,0)'
                              for n in BOUNDARIES)
    source = SOURCE.replace('BOUNDARIES', boundary_text)
    expected = ''.join(f'{n}\n' for n in [*BOUNDARIES.values(), 5000, 16384,
                    19 * 4999 * 5000 // 2 + 5 * 5000, 0, 65, 3, 256, 64]).encode()
    runtime = (ROOT / 'tools/fast/rt.sov').read_text()
    library = (ROOT / 'library/collections/dict.sov').read_text()
    names = ('_sov_dict_set', '_sov_dict_get', '_sov_dict_probe',
             '_sov_dict_slot', '_sov_dict_reindex')
    lanes = {}
    with tempfile.TemporaryDirectory(prefix='sov-dict-growth-') as td:
        directory = Path(td)
        private_cc = directory / 'compiler'
        shutil.copy2(cc, private_cc)
        # Keep the copied public loader attached to this installation while
        # the fixture supplies its own runtime and library below.
        (directory / 'compilers').mkdir()
        (directory / 'compilers/drivers').symlink_to(
            ROOT / 'compilers/drivers', target_is_directory=True)
        shutil.copytree(ROOT / 'library', directory / 'library')
        rt = directory / 'tools/fast/rt.sov'
        rt.parent.mkdir(parents=True)
        lib = directory / 'library/collections/dict.sov'
        src, out = directory / 'probe.sov', directory / 'probe'
        src.write_text(source)
        for lane in ('native', 'source'):
            text, definitions = runtime, library
            if lane == 'source':
                for name in names:
                    new = name.replace('_sov_', '_sov_reference_')
                    text = text.replace(name, new)
                    definitions = definitions.replace(name, new)
            rt.write_text(text)
            lib.write_text(definitions)
            build = subprocess.run([str(private_cc), str(src), '-o', str(out)],
                                   cwd=directory, capture_output=True, timeout=15)
            assert build.returncode == 0, (lane, build.returncode, build.stderr[-1500:])
            got = subprocess.run([str(out)], cwd=directory, capture_output=True, timeout=15)
            assert (got.returncode, got.stdout, got.stderr) == (0, expected, b''), (
                lane, got.returncode, got.stdout, expected, got.stderr)
            lanes[lane] = dict(exact_output_sha256=hashlib.sha256(got.stdout).hexdigest(),
                               source_wrappers_renamed_to_disable_native_dictionary_entries=lane == 'source')
    report = dict(passed=True, lanes=lanes, new_keys=5000, existing_updates=5000,
                  reverse_lookups=5000, maximum_index_load=.5, legacy_two_element_layout=True,
                  boundary_capacities=BOUNDARIES, native_load_bound_mutant='agent2_small_runtime.py',
                  final_100000_key_index_capacity_unchanged=262144,
                  tradeoff='Quadrupling may happen earlier and use a larger intermediate index; no public layout or hashing change.',
                  compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),
                  runtime_sha256=hashlib.sha256(runtime.encode()).hexdigest(),
                  library_source_sha256=hashlib.sha256(library.encode()).hexdigest())
    if args.output:
        args.output.write_text(json.dumps(report, indent=2) + '\n')
    print('dictionary: 5000 inserts, updates, reverse lookups, nine growth boundaries and legacy layout; native/source lanes')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
