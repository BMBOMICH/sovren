#!/usr/bin/env python3
"""Check retained baked runtimes against their maintained target source.

The Wasm frontend owns the legacy runtime ABI and its linear-memory growth
policy. Its native compatibility payload differs only at that growth policy.
The current native compilers use tools/fast/rt*.sov directly.
"""
import base64
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LINEAR_GROWTH = (
    '    # Linear memory has a finite address space; grow by allocate/copy.\n'
    '    res: total\n'
)
NATIVE_GROWTH = '    res: res * 16\n'


def decode(path):
    chunks = re.findall(
        r'(?m)^\s*t: (?:_sov_strcat|join)\(t, "([A-Za-z0-9+/=]*)"\)',
        path.read_text())
    if not chunks:
        raise ValueError(f'{path.relative_to(ROOT)}: no payload chunks')
    return base64.b64decode(''.join(chunks), validate=True)


def main():
    facade = ROOT / 'library/rt_baked.sov'
    if facade.read_text().strip() != 'use core/rt_baked':
        raise ValueError('rt_baked facade no longer selects core/rt_baked')
    runtime = ROOT / 'compilers/webassembly/shared/runtime.sov'
    source = runtime.read_bytes()
    if decode(runtime.with_name('rt_baked.sov')) != source:
        raise ValueError('Wasm baked payload differs from its target runtime')
    text = source.decode()
    if text.count(LINEAR_GROWTH) != 1:
        raise ValueError('Wasm/native compatibility growth seam changed')
    compatibility = text.replace(LINEAR_GROWTH, NATIVE_GROWTH, 1).encode()
    if decode(ROOT / 'library/core/rt_baked.sov') != compatibility:
        raise ValueError('legacy native compatibility payload differs')
    print(f'rt_baked_sync: Wasm {len(source)} B and native compatibility '
          f'{len(compatibility)} B match their target source')


if __name__ == '__main__':
    main()
