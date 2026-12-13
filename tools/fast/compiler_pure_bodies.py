#!/usr/bin/env python3
"""Exercise production DCE pure-body skips, raw effects and text-result scans.

The probes retain the real file loader, declaration graph, module context,
text/raw analysis and code generator. Private tracing is inserted only between
existing analysis passes; no production flags or measurement paths are added.
"""
import argparse
import hashlib
import json
from pathlib import Path
import resource
import shutil
import subprocess
import tempfile

from compiler_descriptor import body_pattern
from source_dependencies import stage_relative_includes

ROOT = Path(__file__).resolve().parents[2]


def cases():
    # Each entry asserts the DCE opaque bit, the actual skip result and the
    # later text-result bit. Execution has an independent scalar/text oracle.
    binary = {
        'bor': 7, 'band': 2, 'bxor': 5, 'bshl': 48, 'bshr': 0,
        'bsar': 0, 'wrap_add': 9, 'wrap_sub': 3, 'wrap_mul': 18,
    }
    unary = {
        'bnot': -7, 'bswap64': 432345564227567616, 'clz': 61,
        'ctz': 1, 'lzcnt': 61, 'tzcnt': 1, 'popcnt': 2,
        'popcount': 2, 'iabs': 6,
    }
    rows = []
    def add(name, body, *, opaque=1, text=0, out=None, reject=False, before='', after='', unsafe_main=False):
        source = (before + 'probe a b:\n' + ''.join('  ' + line + '\n' for line in body.splitlines())
                  + after + 'main:\n  print probe(6,3)\n  return 0\n')
        if unsafe_main:
            source = source.replace('main:\n  print probe(6,3)', 'main:\n  unsafe:\n    print probe(6,3)')
        rows.append(dict(name=name, source=source, opaque=opaque, text=text,
                         stdout=out, reject=reject))
    for name, answer in binary.items():
        add(name, 'return ' + name + '(a,b)', opaque=0, out=f'{answer}\n')
    for name, answer in unary.items():
        add(name, 'return ' + name + '(a)', opaque=int(name in ('lzcnt', 'tzcnt')), out=f'{answer}\n', reject=name in ('lzcnt', 'tzcnt'))
    add('nested-scalars', 'x: wrap_add(a,4)\nreturn band(x,b)', opaque=0, out='2\n')
    add('local-update', 'x: a\nas long as x < 8\n  x: x + 1\nreturn bxor(x,b)',
        opaque=0, out='11\n')
    add('line-comment', 'return bxor(a,b) # syscall() "text" unsafe', opaque=0, out='5\n')
    add('nested-raw', 'return bxor(a,peek_i64(0,0))', reject=True)
    add('nested-syscall', 'return band(syscall(39,0,0,0,0,0,0),b)', reject=True)
    add('nested-address', 'return bxor(a,addr_of probe)', reject=True)
    add('raw-cast', 'return as text bxor(a,b)', text=1, reject=True)
    add('local-string', 's: "not pure"\nreturn bxor(a,b)', out='5\n')
    add('quoted-string-return', 'return "quoted"', text=1, out='quoted\n')
    add('forward-text-call', 'return later(a)', text=1, out='forward\n',
        after='later a:\n  return "forward"\n')
    # Reverse-ordered return chains require repeated full-source walks in the
    # independent baseline. They also exercise queue capacity and convergence.
    for count in (1, 31, 257):
        tail = ''.join(f'text_hop_{i} x:\n  return text_hop_{i+1}(x)\n'
                       for i in range(count))
        tail += f'text_hop_{count} x:\n  return "chain"\n'
        add(f'forward-text-chain-{count}', 'return text_hop_0(a)',
            text=1, out='chain\n', after=tail)
    add('text-cycle-seeded', 'return text_cycle(a)', text=1, out='cycle\n',
        after='text_cycle x:\n  if x > 0\n    return "cycle"\n  return probe(6,3)\n')
    add('scalar-cycle-unseeded', 'return scalar_cycle(a)', out='42\n',
        after='scalar_cycle x:\n  if x > 0\n    return 42\n  return probe(6,3)\n')
    add('text-duplicate-return-edges',
        'if a < 0\n  return later(a)\nreturn later(b)', text=1, out='repeated\n',
        after='later x:\n  return "repeated"\n')
    add('global-scalar', 'return bxor(shared,b)', out='6\n', before='shared: 5\n')
    add('ordinary-call', 'return ordinary(a,b)', out='9\n',
        after='ordinary a b:\n  return a + b\n')
    add('transitive-raw', 'return bxor(a,later(b))', reject=True,
        after='later b:\n  return syscall(39,0,0,0,0,0,0)\n')
    add('cyclic-raw', 'return bxor(a,later(b))', reject=True,
        after='later b:\n  if b < 0\n    return probe(b,0)\n  return syscall(39,0,0,0,0,0,0)\n')
    # Declaration resolution precedes builtin classification. The conservative
    # scanner must keep this body opaque even for an exact builtin spelling.
    for name, answer in binary.items():
        if name.startswith('wrap_'):
            # A raw syscall would pull in the runtime's own wrap definitions,
            # which correctly fails duplicate-declaration checks before DCE.
            add('declared-shadow-' + name, 'return ' + name + '(a,b)', out=f'{answer}\n',
                after=name + ' a b:\n  return a + b\n')
        else:
            add('declared-shadow-' + name, 'return ' + name + '(a,b)', reject=True,
                after=name + ' a b:\n  return syscall(39,0,0,0,0,0,0)\n')
    # Statement keywords remain ordinary names in operand/call positions.
    # A leading keyword must not conceal a same-spelled callee or its effects.
    for keyword in ('if', 'return', 'leave'):
        add('statement-keyword-callee-' + keyword,
            'value: ' + keyword + '(a)\nif value > 0\n  return value\nreturn b',
            out='7\n', after=keyword + ' value:\n  return value + 1\n')
    add('statement-keyword-text-return', 'return return(a)', text=1, out='keyword\n',
        after='return value:\n  return "keyword"\n')
    add('statement-keyword-raw-condition', 'if leave(a) > 0\n  return a\nreturn b',
        reject=True, after='leave value:\n  return syscall(39,0,0,0,0,0,0)\n')
    add('bare-builtin-is-not-keyword', 'x: bxor\nreturn a + b', out='9\n')
    add('local-callable-shadow', 'bxor: fn(sum_pair)\nreturn bxor(a,b)', out='9\n',
        before='sum_pair a b:\n  return a + b\n')
    add('local-capture-shadow', 'bxor: closure(add_three,1)\nreturn bxor(a,b)', out='10\n',
        before='add_three prefix a b:\n  return prefix + a + b\n')
    add('qualified-shadow', 'return peer.bxor(a,b)', out='9\n', before='mod peer\n')
    rows[-1]['files'] = {'peer.sov': 'pub bxor a b:\n  return a + b\n'}
    add('qualified-nested-raw', 'return peer.bxor(a,peek_i64(0,0))', reject=True,
        before='mod peer\n')
    rows[-1]['files'] = {'peer.sov': 'pub bxor a b:\n  return a + b\n'}
    # A lexical unsafe block remains an effect even when its body contains
    # only constants. Exercise the real module loader and effect closure.
    add('unsafe-scalar-body', 'unsafe:\n  return 42', reject=True)
    add('unsafe-parameter-shadow', 'unsafe:\n  return 42', reject=True)
    rows[-1]['source'] = rows[-1]['source'].replace('probe a b:', 'probe unsafe b:')
    add('unsafe-token-prefix-local', 'unsafe_suffix: a\nreturn unsafe_suffix',
        opaque=0, out='6\n')
    raw_leaf = 'pub pid value:\n  unsafe:\n    return 42\n'
    safe_leaf = 'pub pid value:\n  return 42\n'
    for mode in ('mod', 'use'):
        call = 'peer.pid(a)' if mode == 'mod' else 'pid(a)'
        for authorized in (False, True):
            add(mode + '-public-raw-' + str(authorized),
                ('unsafe:\n  ' if authorized else '') + 'return ' + call,
                reject=not authorized, out='42\n' if authorized else None, unsafe_main=authorized,
                before=mode + ' peer\n')
            rows[-1]['files'] = {'peer.sov': raw_leaf}
        add(mode + '-public-safe', 'return ' + call, out='42\n',
            before=mode + ' peer\n')
        rows[-1]['files'] = {'peer.sov': safe_leaf}
    # The public owner and the qualified transitive edge must join, including
    # an alias chain and a legacy use facade that re-exports another module.
    for authorized in (False, True):
        for kind in ('transitive', 'alias-chain', 'facade'):
            if kind == 'transitive':
                peer = 'mod leaf\npub hop value:\n  unsafe:\n    return leaf.pid(value)\n'
                call = 'peer.hop(a)'
            elif kind == 'alias-chain':
                peer = 'mod leaf\npub harmless value:\n  return value\n'
                call = 'peer.leaf.pid(a)'
            else:
                peer = 'use leaf\npub facade_marker: 1\n'
                call = 'peer.leaf.pid(a)'
            add('qualified-' + kind + '-' + str(authorized),
                ('unsafe:\n  ' if authorized else '') + 'return ' + call,
                reject=not authorized, out='42\n' if authorized else None, unsafe_main=authorized,
                before='mod peer\n')
            rows[-1]['files'] = {'peer.sov': peer, 'leaf.sov': raw_leaf}
    add('qualified-raw-in-scalar-condition',
        'if peer.pid(a) > 0\n  return a\nreturn b', reject=True,
        before='mod peer\n')
    rows[-1]['files'] = {'peer.sov': raw_leaf}
    for name in ('wrap_add', 'wrap_sub', 'wrap_mul'):
        add('qualified-checked-name-raw-' + name,
            'return peer.' + name + '(a,b)', reject=True, before='mod peer\n')
        rows[-1]['files'] = {'peer.sov': 'pub ' + name + ' a b:\n  unsafe:\n    return 42\n'}
        add('qualified-checked-name-safe-' + name,
            'return peer.' + name + '(a,b)', out='42\n', before='mod peer\n')
        rows[-1]['files'] = {'peer.sov': 'pub ' + name + ' a b:\n  return 42\n'}
    add('qualified-safe-in-scalar-condition',
        'if peer.pid(a) > 0\n  return a\nreturn b', out='6\n',
        before='mod peer\n')
    rows[-1]['files'] = {'peer.sov': safe_leaf}
    add('same-export-spelling-different-effects', 'return peer.pid(a)', out='42\n',
        before='mod peer\nmod other\n')
    rows[-1]['files'] = {'peer.sov': safe_leaf, 'other.sov': raw_leaf}
    add('private-transitive-raw', 'return peer.pid(a)', reject=True, before='mod peer\n')
    rows[-1]['files'] = {'peer.sov': 'pub pid value:\n  unsafe:\n    return hidden(value)\nprivate hidden value:\n  unsafe:\n    return 42\n'}
    # These outcomes inspect whether the production reference walk retains
    # the full effect scan. Ordinary call edges alone do not introduce raw
    # effects; lexical unsafe blocks and transitive raw seeds always do.
    absent = {'bor', 'nested-scalars', 'local-update',
              'ordinary-call', 'scalar-cycle-unseeded'}
    present = {'nested-raw', 'nested-syscall', 'nested-address', 'raw-cast',
               'transitive-raw', 'unsafe-scalar-body', 'unsafe-parameter-shadow',
               'qualified-raw-in-scalar-condition', 'private-transitive-raw'}
    for row in rows:
        if row['name'] in absent | present:
            row['raw_scan_pending'] = int(row['name'] in present)
    return rows


def trace_source(core):
    # Probe immediately after DCE and after the real text prescan. Preserve
    # intervening production passes (including pgo_prepare) in their order.
    before = '  dummy: dce_scan(nlen)\n'
    after = '''  dummy: dce_scan(nlen)
  pv_id: sym_find("probe",5)
  print band(psc,8)
  print bshr(band(peek_i64(arena + DCE_HASH,pv_id * 32 + 16),1048576),20)
  pv_q: peek_i64(p3_symnames,pv_id * 16) - src
  print p3_pure_end(pv_q,line_end(pv_q,nlen)) > 0
'''
    text = '  dummy: text_prescan(nlen)\n'
    assert core.count(before) == 1 and core.count(text) == 1
    result = core.replace(before, after, 1)
    return result.replace(text, text + '''  print band(peek_byte(id_t,pv_id),1)
  print p3_raw_pending
''', 1)


def run(command):
    return subprocess.run([str(x) for x in command], cwd=ROOT,
                          capture_output=True, timeout=30)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--compiler', type=Path, default=ROOT / 'compilers/linux/compiler')
    ap.add_argument('--baseline', type=Path)
    ap.add_argument('--output', type=Path)
    a = ap.parse_args()
    # Private layouts need the native engine, whose exact body guards are tested.
    from driver_packs import backend
    if a.compiler.resolve() == (ROOT / 'compilers/linux/compiler').resolve():
        a.compiler = backend()
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    core_path = ROOT / 'tools/fast/native_core.sov'
    core = core_path.read_text()
    rows = cases()
    results = []
    with tempfile.TemporaryDirectory(prefix='sov-pure-bodies-') as tmp:
        tmp = Path(tmp)
        # A complete private source/runtime layout lets use fixtures resolve
        # from library/ without touching the repository's library tree.
        (tmp / 'tools/fast').mkdir(parents=True)
        (tmp / 'library').mkdir()
        shutil.copy2(ROOT / 'tools/fast/rt.sov', tmp / 'tools/fast/rt.sov')
        shutil.copy2(ROOT / 'library/sys.sov', tmp / 'library/sys.sov')
        shutil.copy2(a.compiler.resolve(), tmp / 'production')
        compilers = {'production': tmp / 'production'}
        selection_names = ('p3_mod_refs', 'raw_analyze', 'raw_node')
        patterns = {name: body_pattern(core, name) for name in selection_names}
        for lane in ('native-trace', 'source-trace', 'lexical-trace'):
            source = trace_source(core)
            if lane in ('source-trace', 'lexical-trace'):
                for name in ('p3_mod_refs', 'p3_worker_word', 'p3_pure_end',
                             'raw_analyze', 'raw_node', 'raw_required', 'raw_check'):
                    source = source.replace(name, 'reference_' + name)
            if lane == 'lexical-trace':
                # Exercise the retained complete text walk independently of
                # the return facts collected during reference analysis.
                source = source.replace('  dummy: text_prescan(nlen)\n',
                    '  p3_text_ready: 0\n  dummy: text_prescan(nlen)\n', 1)
            source_path, image = tmp / (lane + '.sov'), tmp / lane
            source_path.write_text(source)
            stage_relative_includes(core_path, tmp, source)
            built = run([a.compiler.resolve(), source_path, '-o', image, '--unsafe', '--allow-fs'])
            assert built.returncode == 0, (lane, built.returncode, built.stderr[-2000:])
            counts = {name: len(list(pattern.finditer(image.read_bytes())))
                      for name, pattern in patterns.items()}
            assert counts == {name: int(lane == 'native-trace') for name in selection_names}, (lane, 'complete body selection', counts)
            compilers[lane] = image
        if a.baseline:
            shutil.copy2(a.baseline.resolve(), tmp / 'baseline')
            compilers['baseline'] = tmp / 'baseline'
        for row in rows:
            src = tmp / 'input.sov'
            src.write_text(row['source'])
            for name, text in row.get('files', {}).items():
                (tmp / name).write_text(text)
                (tmp / 'library' / name).write_text(text)
            outcomes = {}
            images = {}
            for lane, compiler in compilers.items():
                image = tmp / (lane + '-out')
                image.unlink(missing_ok=True)
                result = run([compiler, src, '-o', image])
                trace = b''
                if lane.endswith('-trace'):
                    expected = (8, row['opaque'], 1 - row['opaque'], row['text'])
                    values = tuple(map(int, result.stdout.split()))
                    assert len(values) == 5 and values[:4] == expected and values[4] in (0, 1), (
                        row['name'], lane, result.returncode, result.stdout, expected, result.stderr[-1000:])
                    if 'raw_scan_pending' in row:
                        assert values[4] == row['raw_scan_pending'], (row['name'], lane, values)
                    trace = result.stdout
                else:
                    assert not result.stdout, (row['name'], lane, result.stdout)
                if row['reject']:
                    assert result.returncode == 2 and not image.exists(), (
                        row['name'], lane, result.returncode, result.stderr[-1000:])
                    assert b'error:' in result.stderr
                else:
                    assert result.returncode == 0 and image.exists(), (
                        row['name'], lane, result.returncode, result.stderr[-1000:])
                    executed = run([image])
                    assert (executed.returncode, executed.stdout, executed.stderr) == (
                        0, row['stdout'].encode(), b''), (row['name'], lane, executed)
                    images[lane] = hashlib.sha256(image.read_bytes()).hexdigest()
                outcomes[lane] = dict(returncode=result.returncode,
                                     source_sha256=hashlib.sha256(row['source'].encode()).hexdigest(),
                                     trace=trace.decode().splitlines())
            assert len(set(images.values())) <= 1, (row['name'], 'target images differ', images)
            results.append(dict(name=row['name'], outcomes=outcomes, image_sha256=images))
    report = dict(passed=True, cases=len(rows), compiler_sha256=hashlib.sha256(a.compiler.read_bytes()).hexdigest(),
                  source_sha256=hashlib.sha256(core.encode()).hexdigest(), rows=results,
                  policy='Real analysis pipeline in production/native-trace/source-trace lanes; independent outcomes and byte-identical emitted targets')
    if a.output:
        a.output.write_text(json.dumps(report, indent=2) + '\n')
    print(len(rows), 'full-compiler pure-body/raw/text cases in', len(compilers), 'lanes')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
