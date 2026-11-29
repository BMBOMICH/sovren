#!/usr/bin/env python3
"""Destructive ALU allocation: exact final reads, call banks and SSA overlap."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import signal
import subprocess
import tempfile

from intervals import TRACE, reference
from fixture_source import unsafe_tasks
from keyword_ids import function
from source_dependencies import stage_relative_includes

ROOT = Path('/root/sovren_fast') if Path(__file__).resolve().parent.name != 'fast' else Path(__file__).resolve().parents[2]
ALU = {11, 12, 13, 16, 17, 18, 22, 23, 24}
CALLS = {28, 41, 58, 59, 60}


def run(cmd):
    return subprocess.run(list(map(str, cmd)), cwd=ROOT, capture_output=True, timeout=4)


def trace_reference(data):
    nums = iter(map(int, data.split()))
    tasks = []
    task = None
    while (tag := next(nums, None)) is not None:
        if tag == 935:
            tid, first, end, top = [next(nums) for _ in range(4)]
            task = dict(id=tid, first=first, end=end, top=top, rows=[], args={}, values={}, homes={})
            tasks.append(task)
        elif tag == 936:
            task['rows'].append([next(nums) for _ in range(5)])
        elif tag == 937:
            row, value = next(nums), next(nums)
            task['args'].setdefault(row, []).append(value)
        elif tag == 938:
            value, definition, last, home = [next(nums) for _ in range(4)]
            task['values'][value] = (definition, last)
            task['homes'][value] = home
        else:
            raise AssertionError(('trace tag', tag))
    handoffs = 0
    operations = set()
    for task in tasks:
        reference(task)
        rows = {row[0]: row for row in task['rows']}
        by_home = {}
        for value, (definition, last) in task['values'].items():
            home = task['homes'][value]
            if home <= 0 or last <= definition or definition < task['first']:
                continue
            assert 1 <= home <= 14, ('invalid home', task['id'], value, home)
            if home <= 4 or home >= 10:
                assert not any(definition <= row < last and op in CALLS for row, op, *_ in task['rows']), ('caller-saved survives call', task['id'], value)
            by_home.setdefault(home, []).append((definition, last, value))
        for home, intervals in by_home.items():
            intervals.sort()
            for index, (definition, last, value) in enumerate(intervals):
                for other_definition, other_last, other in intervals[:index]:
                    if other_last < definition:
                        continue
                    row = rows[definition]
                    _, op, destination, left, right = row
                    assert other_last == definition and op in ALU and destination == value and other in (left, right), ('overlapping live intervals', task['id'], home, other, value, other_last, row)
                    handoffs += 1
                    operations.add(op)
    return dict(tasks=len(tasks), handoffs=handoffs, operations=sorted(operations))


def helper_probe(compiler, directory, core):
    source = '''arena: 0
IR_VMAX: 64
LIR_REGN: 14
IR_VLU_AT: 0
IR_VLOC_AT: 1024
IR_ROCC_AT: 2048
''' + function(core,'lir_x_reuse') + '''main:
    arena: _sov_alloc(4096)
    h: 0
    as long as h < 16
        poke_i32(arena + IR_VLOC_AT,4,h)
        need: 0
        as long as need < 15
            owner: 0 - 1
            as long as owner < 3
                if h > 0
                    if h <= 14
                        poke_i64(arena + IR_ROCC_AT,(h - 1) * 8,owner)
                last: 4
                as long as last < 7
                    poke_i32(arena + IR_VLU_AT,4,last + 1)
                    print lir_x_reuse(5,1,need)
                    last: last + 1
                owner: owner + 1
            need: need + 1
        h: h + 1
    print lir_x_reuse(5,0,0)
    print lir_x_reuse(5,(0 - 1),0)
    print lir_x_reuse(5,65,0)
'''
    src = directory/'reuse-probe.sov'; src.write_text(source)
    exe = directory/'reuse-probe'
    p = run([compiler, src, '-o', exe, '--unsafe'])
    assert p.returncode == 0, ('helper compile', p.returncode, p.stderr)
    p = run([exe]); assert p.returncode == 0, ('helper run', p.returncode, p.stderr)
    expected = [h-1 if 1 <= h <= 14 and h-1 >= need and owner == 1 and last == 5 else -1
                for h in range(16) for need in range(15) for owner in range(-1,3) for last in range(4,7)] + [-1]*3
    assert list(map(int, p.stdout.split())) == expected, 'helper accepted stale ownership, nonfinal reads or an invalid bank'
    return dict(cases=len(expected), passed=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--compiler', default='compilers/linux/compiler')
    ap.add_argument('--output')
    a = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024**3, 1024**3))
    resource.setrlimit(resource.RLIMIT_CORE, (0,0))
    compiler = ROOT/a.compiler
    core = (ROOT/'tools/fast/native_core.sov').read_text()
    rows = []
    with tempfile.TemporaryDirectory(prefix='sov-coalesce-', dir=os.environ.get('TMPDIR')) as td:
        t = Path(td)
        # Observe the ordinary value allocator before the independent IV-home pass.
        trace = TRACE[:TRACE.index('  lxt_s: 0\n')]
        trace = trace.replace('    print peek_i32(arena + IR_VLU_AT,lxt_v * 4) - 1\n',
                              '    print peek_i32(arena + IR_VLU_AT,lxt_v * 4) - 1\n    print peek_i32(arena + IR_VLOC_AT,lxt_v * 4)\n')
        anchor = '  # Coalesce hot induction slots only after ordinary values have homes.\n'
        assert core.count(anchor) == 1
        disabled = '  if lxt_two is 1\n'
        assert core.count(disabled) == 1
        compilers = {'normal': compiler}
        for lane, source in [('trace', core.replace(anchor, trace+anchor)),
                             ('SSA', core.replace('SSA_CHECK: 0', 'SSA_CHECK: 1', 1)),
                             ('off', core.replace(disabled, '  if lxt_two is 2\n'))]:
            src = t/(lane+'.sov'); src.write_text(source)
            stage_relative_includes(ROOT/'tools/fast/native_core.sov',t,source)
            out = t/lane
            p = run([compiler, src, '-o', out, '--unsafe', '--allow-fs'])
            assert p.returncode == 0, (lane, p.returncode, p.stderr[-400:])
            compilers[lane] = out

        def case(name, source, want=b'', trap=False, argv=()):
            src = t/(name+'.sov'); src.write_text(unsafe_tasks(source))
            images = {}; proof = None
            for lane, cc in compilers.items():
                out = t/(name+'.'+lane)
                p = run([cc, src, '-o', out]); assert p.returncode == 0, (name,lane,p.returncode,p.stderr[-400:])
                images[lane] = out.read_bytes()
                if lane == 'trace': proof = trace_reference(p.stdout)
                if lane not in ('normal', 'off'): continue
                p = run([out, *argv])
                if trap:
                    assert p.returncode in (-signal.SIGILL,-signal.SIGFPE), (name,lane,p.returncode,p.stdout)
                else:
                    assert p.returncode == 0 and p.stdout == want, (name,lane,p.returncode,p.stdout[:300],want[:300])
            assert images['normal'] == images['trace'] == images['SSA'], (name,'image mismatch')
            rows.append(dict(name=name,source_sha256=hashlib.sha256(source.encode()).hexdigest(),
                             image_sha256=hashlib.sha256(images['normal']).hexdigest(),
                             disabled_image_sha256=hashlib.sha256(images['off']).hexdigest(),proof=proof,passed=True))
            print('ok',name,proof['handoffs'],'checked handoffs',flush=True)

        head = 'f p:\n    a: peek_i64(p,0)\n    b: peek_i64(p,8)\n'
        tail = 'main:\n    p: _sov_alloc(16)\n    poke_i64(p,0,19)\n    poke_i64(p,8,7)\n    f(p)\n'
        expressions = ['bor(a,b)','bxor(a,b)','band(a,b)','a + b','a - b','a * b','wrap_add(a,b)','wrap_sub(a,b)','wrap_mul(a,b)']
        answers = [19|7,19^7,19&7,26,12,133,26,12,133]
        for op, expression, answer in zip(sorted(ALU), expressions, answers):
            case('alu-'+str(op),head+'    r: '+expression+'\n    print r\n'+tail,(str(answer)+'\n').encode())
        for use, answer in [('a',19),('b',7),('a + b',26)]:
            case('sub-live-'+use.replace(' + ','-'),head+'    r: a - b\n    print '+use+'\n    print r\n'+tail,f'{answer}\n12\n'.encode())
        pressure = ['f p:']+[f'    a{i}: peek_i64(p,{i*8})' for i in range(14)]
        pressure += ['    r: a0 - a1']+[f'    print a{i}' for i in range(14)]+['    print r','main:','    p: _sov_alloc(112)']
        pressure += [f'    poke_i64(p,{i*8},{i*17+3})' for i in range(14)]+['    f(p)']
        case('fourteen-live-values','\n'.join(pressure)+'\n',(''.join(f'{i*17+3}\n' for i in range(14))+'-17\n').encode())
        # Evict a low-density address value, then consume it through a
        # dynamic index. The address must be reloaded from its spill slot.
        # This fixture returned zero before the spilled-base lowering fix.
        pressure_base = ['f p index:', '    base: peek_i64(p,0)']
        pressure_base += [f'    a{i}: peek_i64(p,{(i+1)*8})' for i in range(10)]
        pressure_base += ['    sum: '+' + '.join(f'a{i}' for i in range(10)),
                          '    print sum', '    print peek_i64(base,index)',
                          'main:', '    p: _sov_alloc(88)',
                          '    base: _sov_alloc(32)',
                          '    poke_i64(base,16,314159)', '    poke_i64(p,0,base)']
        pressure_base += [f'    poke_i64(p,{(i+1)*8},{i+1})' for i in range(10)]
        pressure_base += ['    f(p,16)']
        case('evicted-address-dynamic-index', '\n'.join(pressure_base)+'\n', b'55\n314159\n')
        case('survive-call','touch p:\n    poke_i64(p,0,99)\n    return 0\nf p:\n    a: peek_i64(p,0)\n    b: peek_i64(p,8)\n    r: a - b\n    touch(p)\n    print r\n    print a\n    print peek_i64(p,0)\n'+tail,b'12\n19\n99\n')
        case('survive-literal-write',head+'    r: a - b\n    print "literal"\n    print r\n    print a\n'+tail,b'literal\n12\n19\n')
        nested='f n:\n    total: 0\n    i: 0\n    as long as i < 11\n        j: 0\n        as long as j < 7\n            total: total + n * 3 + i - j\n            j: j + 1\n        i: i + 1\n    return total\nmain argc argv:\n    print f(argc)\n'
        case('nested-invariant',nested,(str(sum(3+i-j for i in range(11) for j in range(7)))+'\n').encode())
        case('zero-loop',nested.replace('i < 11','i < 0'),b'0\n')
        case('seven-params','f a b c d e f g:\n    return a - b + c * d - e + f * g\nmain argc argv:\n    print f(argc,2,3,4,5,6,7)\n',b'48\n')
        case('heap-alias','main:\n    p: _sov_alloc(32)\n    poke_i64(p,0,19)\n    q: p + 8\n    poke_i64(q,0,7)\n    x: peek_i64(p,0)\n    y: peek_i64(q,0)\n    poke_i64(p,16,x - y)\n    print peek_i64(p,16)\n    print peek_i64(q,0)\n',b'12\n7\n')
        for op, expr, x, y in [(16,'a + b',9223372036854775807,1),(17,'a - b',-9223372036854775807,2),(18,'a * b',9223372036854775807,2)]:
            literal = str(x) if x >= 0 else '(0 - '+str(-x)+')'
            source = head+'    dead: '+expr+'\n    return 0\nmain:\n    p: _sov_alloc(16)\n    poke_i64(p,0,'+literal+')\n    poke_i64(p,8,'+str(y)+')\n    f(p)\n'
            case('checked-trap-'+str(op),source,trap=True)
        all_ops = set().union(*(set(row['proof']['operations']) for row in rows))
        assert ALU <= all_ops, ('unexercised handoffs',ALU-all_ops)
        probe = helper_probe(compiler,t,core)
    result = dict(compiler_sha256=hashlib.sha256(compiler.read_bytes()).hexdigest(),cases=rows,helper_probe=probe,passed=True)
    if a.output: (ROOT/a.output).write_text(json.dumps(result,indent=2)+'\n')
    print(f'{len(rows)}/{len(rows)} coalescing fixtures; {probe["cases"]} owner/lifetime/bank checks')


if __name__ == '__main__':
    main()
