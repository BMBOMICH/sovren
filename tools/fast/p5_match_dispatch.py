#!/usr/bin/env python3
"""Independently decode and execute dense/sparse native match dispatch.

The target prints task addresses and blocks on a one-byte input while this gate
reads its actual ELF mapping. This resolves PIE without compiler debug counters.
ARM C-ABI address thunks are decoded to their native task targets. Use QEMU -B 0
for the ARM lane so guest virtual addresses match the inspected file mappings.
Every selector is called indirectly with an argc-derived value, preventing
constant-call specialization from replacing the dispatch being qualified.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import resource
import shlex
import struct
import subprocess
import tempfile
import time

import capstone
from capstone import Cs, CS_ARCH_ARM64, CS_ARCH_X86, CS_MODE_ARM, CS_MODE_64

ROOT = Path(__file__).resolve().parents[2]
MIN, MAX = -(2**63), 2**63 - 1


def digest(data):
    return hashlib.sha256(data).hexdigest()


class Elf:
    def __init__(self, data):
        self.data = data
        self.machine = struct.unpack_from('<H', data, 18)[0]
        offset = struct.unpack_from('<Q', data, 32)[0]
        size, count = struct.unpack_from('<HH', data, 54)
        self.loads = [struct.unpack_from('<IIQQQQQQ', data, offset + i * size)
                      for i in range(count)]
        self.loads = [p for p in self.loads if p[0] == 1]
        self.cs = Cs(CS_ARCH_ARM64, CS_MODE_ARM) if self.machine == 183 else Cs(CS_ARCH_X86, CS_MODE_64)
        self.cs.detail = True

    def read(self, address, size):
        for _, flags, offset, virtual, _, length, _, _ in self.loads:
            if virtual <= address and address + size <= virtual + length:
                assert flags & 1, 'task/table address is outside an executable ELF LOAD'
                return self.data[offset + address - virtual:offset + address - virtual + size]
        raise AssertionError('task/table address is outside file-backed ELF LOADs')

    def native(self, address):
        if self.machine != 183:
            return address
        # With an extern declaration, ARM addr_of produces the documented
        # scalar C-ABI adapter. Follow its one native-task BL before its RET.
        for instruction in self.cs.disasm(self.read(address, 256), address):
            if instruction.mnemonic == 'bl':
                return instruction.operands[0].imm
            if instruction.mnemonic == 'ret':
                break
        raise AssertionError('ARM C-ABI thunk has no native task call')


def running_mapping(command, image):
    process = subprocess.Popen(command, cwd=ROOT, stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    mappings = []
    try:
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            try:
                mappings = [line for line in Path(f'/proc/{process.pid}/maps').read_text().splitlines()
                            if line.endswith(str(image))]
            except FileNotFoundError:
                break
            if mappings or process.poll() is not None:
                break
            time.sleep(.005)
        stdout, stderr = process.communicate(b'x', timeout=30)
        return dict(command=command, exit=process.returncode, stdout=stdout.decode(errors='replace'),
                    stderr=stderr.decode(errors='replace'), mappings=mappings)
    finally:
        if process.poll() is None:
            process.kill()
            process.communicate()


def instruction_row(instruction):
    return dict(address=instruction.address, bytes=instruction.bytes.hex(),
                mnemonic=instruction.mnemonic, operands=instruction.op_str)


def inspect(elf, start, end, keys, dense):
    assert start < end, 'native task ordering changed; refuse ambiguous function bounds'
    code = elf.read(start, end - start)
    instructions = list(elf.cs.disasm(code, start))
    span, low = max(keys) - min(keys) + 1, min(keys)
    if not dense:
        indirect = [i for i in instructions if i.mnemonic in ('br', 'blr') or
                    (i.mnemonic == 'jmp' and i.operands[0].type == capstone.CS_OP_REG)]
        assert not indirect, 'sparse dispatch unexpectedly contains an indirect branch'
        equal = [i for i in instructions if i.mnemonic in ('je', 'b.eq')]
        assert len(equal) >= len(keys), 'sparse equality comparison fallback missing'
        return dict(kind='comparison fallback', task_start=start, task_end=end,
                    equality_branches=len(equal), instructions=[instruction_row(i) for i in instructions])
    name = 'br' if elf.machine == 183 else 'jmp'
    jumps = [(n, i) for n, i in enumerate(instructions)
             if i.mnemonic == name and i.operands[0].type == capstone.CS_OP_REG]
    assert jumps, 'dense dispatch has no native indirect branch'
    n, jump = jumps[0]
    prefix = instructions[:n + 1]
    if elf.machine == 62:
        sequence = prefix[-7:]
        assert [i.mnemonic for i in sequence] == ['cmp', 'ja', 'lea', 'lea', 'movsxd', 'add', 'jmp']
        compare, guard, base, index, load, add, jump = sequence
        assert compare.op_str == 'rax, ' + (hex(span - 1) if span - 1 > 9 else str(span - 1))
        assert base.operands[1].type == capstone.CS_OP_MEM
        assert base.reg_name(base.operands[1].mem.base) == 'rip'
        table = base.address + base.size + base.operands[1].mem.disp
        assert index.op_str == 'rdx, [rdx + rax*4 + 4]'
        assert load.op_str == 'rcx, dword ptr [rdx - 4]'
        assert add.op_str == 'rdx, rcx' and jump.op_str == 'rdx'
        if low:
            normalize = prefix[-8]
            assert normalize.mnemonic == 'sub' and normalize.operands[0].reg == compare.operands[0].reg
            assert normalize.operands[1].imm == low
        target = lambda index, entry: table + index * 4 + 4 + entry
    else:
        sequence = prefix[-6:]
        assert [i.mnemonic for i in sequence] == ['cmp', 'b.hi', 'adr', 'ldrsw', 'add', 'br']
        compare, guard, base, load, add, jump = sequence
        assert compare.operands[1].imm == span - 1 and compare.op_str.startswith('x0,')
        assert load.op_str == 'x10, [x9, x0, lsl #2]'
        assert add.op_str == 'x9, x9, x10' and jump.op_str == 'x9'
        table = base.operands[1].imm
        target = lambda index, entry: table + entry
    assert table == jump.address + jump.size, 'table does not follow indexed native dispatch'
    entries = struct.unpack('<' + str(span) + 'i', elf.read(table, span * 4))
    targets = [target(index, entry) for index, entry in enumerate(entries)]
    default = guard.operands[-1].imm
    assert table + span * 4 <= end
    assert all(table + span * 4 <= address < end for address in [default, *targets])
    assert len(set(targets)) == len(keys) + (span != len(keys)), 'table entries do not distinguish all arms/holes'
    assert sum(i.mnemonic == 'cmp' for i in prefix) == 1, 'dense selector contains a comparison chain'
    return dict(kind='bounded indexed relative jump table', task_start=start, task_end=end,
                span=span, low=low, table_address=table, default_target=default,
                signed_entries=list(entries), entry_targets=targets,
                target_landing_bytes={str(address): elf.read(address, 4).hex() for address in set(targets)},
                dispatch_instructions=[instruction_row(i) for i in prefix],
                selector_comparisons=1, indexed_loads=1, indirect_branches=1)


def source_for(keys, values):
    definitions = ''.join(f'Key{i}: {key}\n' for i, key in enumerate(keys))
    source = 'extern "libc.so.6" read fd i32 buffer i64 count u64 returns i64\n' + definitions
    source += 'choose value:\n    match value:\n'
    source += ''.join(f'        Key{i}:\n            return {(i + 1) * 17 + 5}\n' for i in range(len(keys)))
    source += '        _:\n            return 99999\nboundary:\n    return 42\nmain argc argv:\n'
    source += '    unsafe:\n        print addr_of choose\n        print addr_of boundary\n    dispatch: fn(choose)\n'
    for value in values:
        expression = f'(argc - 1) + {value}' if value >= 0 else f'(argc - 1) - {-value - 1} - 1'
        source += f'    print dispatch({expression})\n'
    source += '    token: array(u8,1)\n    unsafe:\n        read(i32(0),token.ptr,u64(1))\n'
    lookup = {key: (i + 1) * 17 + 5 for i, key in enumerate(keys)}
    return source, [lookup.get(value, 99999) for value in values]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compiler', required=True, type=Path)
    parser.add_argument('--compiler-runner', default='')
    parser.add_argument('--runner', default='')
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024**3, 1024**3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    compiler = args.compiler.resolve()
    compiler_runner, runner = shlex.split(args.compiler_runner), shlex.split(args.runner)
    rows = []
    report = dict(schema=1, platform=platform.platform(), compiler_sha256=digest(compiler.read_bytes()),
                  scope='native x64 or ARM64 user-QEMU functional/machine-structure proof; no performance or fleet claim',
                  compiler_runner=compiler_runner, runner=runner, capstone_version=capstone.__version__,
                  gate_sha256=digest(Path(__file__).read_bytes()), rows=rows)
    fixtures = [
        ('dense-signed-hole', [-3, -2, 0, 1], [-4, -3, -2, -1, 0, 1, 2, MIN, MAX], True),
        ('dense-256', list(range(256)), [-1, *range(256), 256, MIN, MAX], True),
        ('sparse-span-257', [0, 128, 256], [-1, 0, 1, 127, 128, 129, 255, 256, 257, MIN, MAX], False),
        ('sparse-520', list(range(0, 1040, 2)), [-1, *range(1040), 1040, MIN, MAX], False),
        ('sparse-signed-extremes', [-2147483648, -1000, 0, 2147483647],
         [-2147483649, -2147483648, -2147483647, -1000, -1, 0, 1, 2147483646, 2147483647, 2147483648, MIN, MAX], False),
        ('dense-low-int32', list(range(-2147483648, -2147483644)),
         [MIN, -2147483649, -2147483648, -2147483647, -2147483646, -2147483645, -2147483644, MAX], True),
        ('dense-high-int32', list(range(2147483644, 2147483648)),
         [MIN, 2147483643, 2147483644, 2147483645, 2147483646, 2147483647, 2147483648, MAX], True),
    ]
    with tempfile.TemporaryDirectory(prefix='sov-match-machine-') as directory:
        root = Path(directory)
        for name, keys, values, dense in fixtures:
            source, expected = source_for(keys, values)
            path, image = root / (name + '.sov'), root / name
            path.write_text(source)
            row = dict(name=name, source_sha256=digest(path.read_bytes()), keys=keys, selectors=values,
                       expected_values=expected, passed=False)
            try:
                command = [*compiler_runner, str(compiler), str(path), '-o', str(image)]
                build = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=30)
                row['build'] = dict(command=command, exit=build.returncode, stderr=build.stderr.decode(errors='replace'))
                assert build.returncode == 0 and image.exists(), 'fixture compilation failed'
                data = image.read_bytes()
                row['image_sha256'] = digest(data)
                elf = Elf(data)
                execute = running_mapping([*runner, str(image)], image)
                row['execute'] = execute
                assert execute['exit'] == 0, 'fixture did not execute normally'
                output = list(map(int, execute['stdout'].splitlines()))
                assert output[2:] == expected, 'selector output mismatch'
                first_load = next(p for p in elf.loads if p[2] == 0)
                mapping = next(line for line in execute['mappings'] if int(line.split()[2], 16) == 0)
                bias = int(mapping.split('-')[0], 16) - (first_load[3] & ~4095)
                start, end = [elf.native(address - bias) for address in output[:2]]
                row['load_bias'] = bias
                row['machine_proof'] = inspect(elf, start, end, keys, dense)
                row['passed'] = True
            except (AssertionError, OSError, ValueError, StopIteration, subprocess.TimeoutExpired) as error:
                row['error'] = str(error) or type(error).__name__
            rows.append(row)
            print(('PASS ' if row['passed'] else 'FAIL ') + name + (' ' + row['error'] if 'error' in row else ''), flush=True)
        for name, selector in [
            ('parenthesized-text', '((value))'), ('text-literal', '"abc"'),
            ('parenthesized-literal', '(("abc"))'), ('parenthesized-float', '((1.5))'),
        ]:
            path, image = root / (name + '.sov'), root / name
            source = ('Key: 1\nmain:\n    value: "abc"\n    match ' + selector +
                      ':\n        Key:\n            print 1\n        _:\n            print 99\n')
            path.write_text(source)
            command = [*compiler_runner, str(compiler), str(path), '-o', str(image)]
            child = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=30)
            passed = child.returncode == 2 and b'error:' in child.stderr and not image.exists()
            rows.append(dict(name='refuse-' + name, source_sha256=digest(path.read_bytes()),
                             command=command, exit=child.returncode,
                             stderr=child.stderr.decode(errors='replace'), passed=passed))
            print(('PASS ' if passed else 'FAIL ') + 'refuse-' + name, flush=True)
        for name, declarations, initializer in [
            ('f32', '', 'f32(1)'), ('f64', '', 'f64(1)'), ('float-literal', '', '1.5'),
            ('text', '', '"abc"'), ('blank', '', 'blank'),
            ('text-call', 'word:\n    return "abc"\n', 'word()'),
            ('array', '', 'array(i64,1)'), ('struct', 'struct Item:\n    value i64\n', 'Item(1)'),
            ('function', 'answer:\n    return 1\n', 'fn(answer)'),
            ('iterator', '', 'iter(array(i64,1))'),
        ]:
            source = 'Key: 1\n' + declarations + 'main:\n    value: ' + initializer + '\n    match value:\n        Key:\n            print 1\n        _:\n            print 99\n'
            path, image = root / (name + '.sov'), root / name
            path.write_text(source)
            command = [*compiler_runner, str(compiler), str(path), '-o', str(image)]
            child = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=30)
            passed = child.returncode == 2 and b'error:' in child.stderr and not image.exists()
            row = dict(name='refuse-' + name, source_sha256=digest(path.read_bytes()), command=command,
                       exit=child.returncode, stderr=child.stderr.decode(errors='replace'), passed=passed)
            rows.append(row)
            print(('PASS ' if passed else 'FAIL ') + row['name'], flush=True)
    report['pass_all'] = all(row['passed'] for row in rows)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + '\n')
    return 0 if report['pass_all'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
