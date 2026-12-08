#!/usr/bin/env python3
"""Clone-worker descriptor TLS isolation, complete clearing and wipe mutants."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import resource
import shutil
import subprocess
import tempfile
from keyword_ids import function

ROOT = Path(__file__).resolve().parents[2]
SOURCE = """worker value:
    a: array(u8,32768)
    a[0]: u8(42)
    unsafe:
        tls: _sov_tls_base()
        poke_i64(tls,248,1357911 + value)
    return i64(a[0]) + value
main:
    one: spawn(worker,0)
    two: spawn(worker,1)
    print join(one) + join(two)
    unsafe:
        i: 0
        as long as i < 256
            if peek_byte(one,256 + i) is not 0 or peek_byte(two,256 + i) is not 0
                return 3
            i: i + 1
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
    runtime = (ROOT / 'tools/fast/rt.sov').read_text()
    core = (ROOT / 'tools/fast/native_core.sov').read_text()
    fields = [int(n) for n in re.findall(r'\boffset:\s*(\d+)', function(core, 'ex_tls_decl'))]
    for operation in re.findall(r'(?:peek|poke)_i64\(tls,\s*([^,)]+)', runtime):
        assert operation.isdecimal(), ('review dynamic TLS field before extending the descriptor', operation)
        fields.append(int(operation))
    assert max(fields) + 8 <= 256, ('TLS layout exceeds reserved record', max(fields))
    entry = function(runtime, '_sov_entry')
    assert 'tls: d + 256' in entry
    assert 'dummy: _sov_wipe(tls, 256)' in entry
    rows = []
    with tempfile.TemporaryDirectory(prefix='sov-thread-tls-') as td:
        directory = Path(td)
        private_cc = directory / 'compiler'
        shutil.copy2(cc, private_cc)
        # Keep the copied public loader attached to this installation while
        # the fixture supplies its own runtime and library below.
        (directory / 'compilers').mkdir()
        (directory / 'compilers/drivers').symlink_to(
            ROOT / 'compilers/drivers', target_is_directory=True)
        (directory / 'library').symlink_to(ROOT / 'library', target_is_directory=True)
        rt = directory / 'tools/fast/rt.sov'
        rt.parent.mkdir(parents=True)
        src, image = directory / 'probe.sov', directory / 'probe'
        src.write_text(SOURCE)
        for lane in ('production', 'missing-wipe', 'short-wipe'):
            text = runtime
            if lane != 'production':
                replacement = 'dummy: 0' if lane == 'missing-wipe' else 'dummy: _sov_wipe(tls, 248)'
                mutant = entry.replace('dummy: _sov_wipe(tls, 256)', replacement, 1)
                assert mutant != entry
                text = text.replace(entry, mutant, 1)
            rt.write_text(text)
            built = subprocess.run([str(private_cc), str(src), '-o', str(image)],
                                   cwd=directory, capture_output=True, timeout=15)
            assert built.returncode == 0, (lane, built.returncode, built.stderr[-1500:])
            got = subprocess.run([str(image)], cwd=directory, capture_output=True, timeout=5)
            expected = 0 if lane == 'production' else 3
            assert (got.returncode, got.stdout, got.stderr) == (expected, b'85\n', b''), (
                lane, got.returncode, got.stdout, got.stderr)
            rows.append(dict(lane=lane, returncode=got.returncode, exact_output='85\n',
                             expected_returncode=expected))
    report = dict(passed=True, cases=rows, descriptor_tls_offset=256,
                  descriptor_tls_bytes=256, highest_assigned_tls_byte=max(fields) + 7,
                  concurrent_workers=2, allocator_cleanup=True,
                  last_tls_word_poisoned=True, every_tls_byte_checked_after_join=True,
                  compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),
                  runtime_sha256=hashlib.sha256(runtime.encode()).hexdigest())
    if args.output:
        args.output.write_text(json.dumps(report, indent=2) + '\n')
    print('descriptor TLS: concurrent allocator isolation, all 256 bytes cleared, both wipe mutants rejected')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
