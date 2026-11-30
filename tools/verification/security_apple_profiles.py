#!/usr/bin/env python3
"""Inspect all current Apple profiles without modifying protected drivers.

This gate validates emitted layout and signature bytes. Apple SDK, codesign,
loader and device execution are deliberately separate qualification gates.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import tempfile

from security_common import ROOT, receipt, run, sha

sys.path.insert(0, str(ROOT / 'tools/fast'))
from build_macho import TARGETS, build
from agent8_macho_gate import inspect

CASES = {
    'empty': 'main:\n    return 0\n',
    'hello': 'main:\n    print 42\n    return 0\n',
    'mutable': 'value: 40\nmain:\n    value: value + 2\n    print value\n    return 0\n',
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    rows = []
    with tempfile.TemporaryDirectory(prefix='sovren-apple-security-') as temporary:
        directory = Path(temporary)
        for target, profile in TARGETS.items():
            driver = directory / 'compiler'
            built = build(target, driver)
            cases = []
            for name, source in CASES.items():
                src, image = directory / 'fixture.sov', directory / 'image'
                src.write_text(source)
                samples = []
                for sample in range(3):
                    run([driver, src, '-o', image])
                    proof = inspect(image.read_bytes(), profile)
                    samples.append(proof)
                assert len({p['sha256'] for p in samples}) == 1, (target, name)
                # A changed signed byte must fail the same signature inspector.
                corrupted = bytearray(image.read_bytes())
                corrupted[4096] ^= 1
                try:
                    inspect(bytes(corrupted), profile)
                except AssertionError:
                    pass
                else:
                    raise AssertionError(('accepted changed signed page', target, name))
                cases.append(dict(case=name, source_sha256=hashlib.sha256(source.encode()).hexdigest(),
                                  samples=samples, signature_mutant_rejected=True))
            rows.append(dict(target=target, driver=built, cases=cases, native_qualified=False))
    receipt('S03-all-Apple-profile-structure', rows, args.output,
            host_compiler_sha256=sha(ROOT / 'compilers/linux/compiler'),
            inputs_extra={name: sha(ROOT / name) for name in
                          ('tools/fast/build_macho.py', 'tools/fast/agent8_macho_gate.py',
                           'tools/fast/build_foreign.py', 'tools/fast/native_core.sov',
                           'tools/fast/native_core_arm64.sov')},
            limits=['All profiles are rebuilt locally; retained protected compiler artifacts are unchanged.',
                    'Ad-hoc CodeDirectory hashes and Mach-O inspection do not establish Apple loader, SDK or device execution.',
                    'The approximately 600-byte objective must be assessed from each named source/profile size separately.'])


if __name__ == '__main__':
    main()
