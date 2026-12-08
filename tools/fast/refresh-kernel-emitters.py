#!/usr/bin/env python3
"""Refresh the maintained C3 kernel blocks embedded in native_core.sov."""
import argparse
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]


def refreshed():
    generated = subprocess.check_output(
        [sys.executable, str(ROOT / 'tools/fast/gen_kernels_c3.py')],
        cwd=ROOT, text=True)
    headers = list(re.finditer(r'(?m)^([A-Za-z_][A-Za-z0-9_]*):\n', generated))
    blocks = {
        match.group(1): generated[match.start():headers[i+1].start()
                                 if i+1 < len(headers) else len(generated)].strip() + '\n'
        for i, match in enumerate(headers)
    }
    core = (ROOT / 'tools/fast/native_core.sov').read_text()
    for name in ('emit_strlen', 'emit_vset', 'emit_copy', 'emit_veq'):
        pattern = re.compile(rf'(?ms)^{name}:\n.*?(?=^[A-Za-z_][A-Za-z0-9_]*(?: [^\n:]*)?:\n|\Z)')
        assert len(list(pattern.finditer(core))) == 1, name
        core = pattern.sub(lambda _: blocks[name] + '\n', core, count=1)
    start = core.index('emit_hw:\n')
    end = core.index('\nemit_reduce:', start)
    hw = core[start:end]

    def body(name):
        lines = blocks[name].strip().splitlines()
        assert lines[0] == name + ':' and lines[-1] == '  return 0', name
        return '\n'.join(lines[1:-1]) + '\n'

    chacha = hw.index('  hw_cha_addr: clen\n')
    avx = hw.index('  hw_avx_cap_addr: clen\n', chacha)
    hw = hw[:chacha] + body('emit_cha') + hw[avx:]
    avx = hw.index('  hw_avx_cap_addr: clen\n')
    hw = hw[:avx] + body('emit_avx2_cap_kernel') + '  return 0\n'
    return core[:start] + hw + core[end:]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    path = ROOT / 'tools/fast/native_core.sov'
    updated = refreshed()
    if args.check:
        if path.read_text() != updated:
            raise SystemExit('C3 kernel emitters are stale; run tools/fast/refresh-kernel-emitters.py')
        print('7/7 maintained C3 kernel emitters match their assembly')
    else:
        path.write_text(updated)
        print('refreshed strlen, set, copy, equality, ChaCha20 and CPU-state emitters; find is owned by the text-find generator')


if __name__ == '__main__':
    main()
