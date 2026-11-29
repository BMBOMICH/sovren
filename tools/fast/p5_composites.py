#!/usr/bin/env python3
"""Fresh nested composite ownership and scope-publication cases."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import p5_values as v
v.CASES.clear();v.GATE_SOURCE=Path(__file__)
v.GATE_SCOPE='Linux x86-64 nested composites, typed owned captures and scoped publication'
case=v.case;body=v.main_body
PAIR='struct Pair:\n    value i64\n'
case('array-struct',PAIR+body('a: array(Pair,2,Pair(20))\na[1]: Pair(22)\nprint a[0].value + a[1].value'),'42\n')
case('array-array',body('a: array(array[u8],2,array(u8,1))\na[0][0]: u8(42)\nprint a[1][0]\nprint a.len'),'42\n2\n')
case('array-reference-init-required',PAIR+body('a: array(Pair,2)'),reject=True)
case('array-reference-init-type',PAIR+body('a: array(Pair,2,42)'),reject=True)
case('array-nested-bounds',body('a: array(array[u8],1,array(u8,1))\nprint a[0][1]'),trap=True)
case('nested-struct',PAIR+'struct Box:\n    pair Pair\n    bytes array[u8]\n'+body('b: Box(Pair(20),array(u8,1))\nb.bytes[0]: u8(22)\nprint b.pair.value + i64(b.bytes[0])'),'42\n')
case('nested-payload',PAIR+'enum Packet:\n    Data Pair\n    Empty\n'+body('p: Data(Pair(42))\nmatch p:\n    Data pair:\n        print pair.value\n    Empty:\n        print 0'),'42\n')
case('typed-nested-parameter','head a array[array[u8]]:\n    return a[0][0]\n'+body('a: array(array[u8],1,array(u8,1))\na[0][0]: u8(42)\nprint head(a)'),'42\n')
case('closure-owned-escape','head a array[u8]:\n    return a[0]\nmake:\n    a: array(u8,1)\n    a[0]: u8(42)\n    return closure(head,a)\n'+body('f: make()\nscoped\n    b: array(u8,4096)\nprint f()'),'42\n')
case('owned-scope-escape-rejected',body('scoped\n    a: array(u8,1)\nprint a[0]'),reject=True)
case('owned-scope-publication',PAIR+'struct Box:\n    pair Pair\n'+body('b: Box(Pair(1))\nscoped\n    p: Pair(42)\n    b.pair: p\nscoped\n    spare: array(u8,4096)\nprint b.pair.value'),'42\n')
case('owned-local-publication',body('a: array(u8,1)\nscoped\n    b: array(u8,1)\n    b[0]: u8(42)\n    a: b\nscoped\n    spare: array(u8,4096)\nprint a[0]'),'42\n')
case('owned-transitive-return',PAIR+'struct Box:\n    pair Pair\nmake:\n    scoped\n        p: Pair(42)\n        return Box(p)\n'+body('b: make()\nscoped\n    spare: array(u8,4096)\nprint b.pair.value'),'42\n')
case('owned-update-through-call',PAIR+'struct Box:\n    pair Pair\nchange b Box:\n    scoped\n        b.pair: Pair(42)\n    return 0\n'+body('b: Box(Pair(1))\nchange(b)\nscoped\n    spare: array(u8,4096)\nprint b.pair.value'),'42\n')
case('owned-closure-scope-rejected','head a array[u8]:\n    return a[0]\n'+body('scoped\n    a: array(u8,1)\n    f: closure(head,a)\nprint f()'),reject=True)
case('owned-array-empty',PAIR+body('a: array(Pair,0,Pair(42))\nprint a.len'),'0\n')
case('typed-missing-return','get x:\n    if x\n        return u8(42)\n'+body('print get(1)'),reject=True)
case('typed-return-both-arms','get x:\n    if x\n        return u8(42)\n    if not\n        return u8(41)\n'+body('print get(1)'),'42\n')
case('typed-return-after-if','get x:\n    if x\n        return u8(42)\n    return u8(41)\n'+body('print get(0)'),'41\n')
case('secret-existing-alias',body('a: array(u8,1)\nsecret b: a'),reject=True)
case('secret-copy-output',body('secret a: array(u8,1)\nb: a\nprint b[0]'),reject=True)
case('secret-field-output',PAIR+body('secret a: Pair(42)\nprint a.value'),reject=True)
case('secret-return','get:\n    secret a: array(u8,1)\n    return a\n'+body('a: get()'),reject=True)
case('secret-reassign',body('secret a: array(u8,1)\na: array(u8,2)'),reject=True)
case('secret-nested-alias',PAIR+'struct Box:\n    pair Pair\n'+body('p: Pair(42)\nsecret b: Box(p)'),reject=True)
case('secret-nested-fresh',PAIR+'struct Box:\n    pair Pair\n'+body('secret b: Box(Pair(42))\nprint 42'),'42\n')
WATCH='start: 0\nfinish: 0\nseal:\n    unsafe:\n        start: _sov_heap_base() + _sov_heap_len()\n        secret a: array(u8,32)\n        a[0]: u8(42)\n        finish: _sov_heap_base() + _sov_heap_len()\n        return 0\n'
case('secret-entire-allocation-wiped',WATCH+body('unsafe:\n    dummy: _sov_heap_base()\n    seal()\ni: start\ntotal: 0\nunsafe:\n    as long as i < finish\n        total: total + peek_byte(i,0)\n        i: i + 1\nprint total'),'0\n')
case('iterator-array',body('a: array(u8,2)\na[0]: u8(20)\na[1]: u8(22)\nit: iter(a)\ntotal: 0\nas long as it.more\n    total: total + i64(next(it))\nprint total\nprint it.more'),'42\n0\n')
case('iterator-exhaustion',body('it: iter(array(u8,0))\nx: next(it)'),rc=81)
case('iterator-exact-type','take it iter[u8]:\n    return next(it)\n'+body('it: iter(array(u8,1))\nprint take(it)'),'0\n')
case('iterator-escape','make:\n    a: array(u8,1)\n    a[0]: u8(42)\n    return iter(a)\n'+body('it: make()\nscoped\n    spare: array(u8,4096)\nprint next(it)'),'42\n')
case('iterator-composite',PAIR+body('it: iter(array(Pair,1,Pair(42)))\nprint next(it).value'),'42\n')
case('iterator-secret',body('secret a: array(u8,1)\nit: iter(a)'),reject=True)
case('secret-loop-all-wiped',WATCH.replace('    secret a: array(u8,32)\n    a[0]: u8(42)\n','    repeat 4:\n        secret a: array(u8,32)\n        a[0]: u8(42)\n')+body('unsafe:\n    dummy: _sov_heap_base()\n    seal()\ni: start\ntotal: 0\nunsafe:\n    as long as i < finish\n        total: total + peek_byte(i,0)\n        i: i + 1\nprint total'),'0\n')
v.PRIVATE_MODULE += 'read_hidden item Hidden:\n    return item.value\nprivate struct ModulePayload:\n    data array[u8]\n    weight f64\nmake_payload:\n    return ModulePayload(array(u8,2),f64(42))\nread_payload item ModulePayload:\n    return item.data\nweigh_payload item ModulePayload:\n    return item.weight\nsize_payload item ModulePayload:\n    return item.data.len\n'
case('imported-private-field-return','use WT7_MODULE\n'+body('print read_hidden(make_hidden())'),'42\n')
case('imported-owned-field-return','use WT7_MODULE\n'+body('data: read_payload(make_payload())\nprint data.len'),'2\n')
case('imported-float-field-return','use WT7_MODULE\n'+body('print weigh_payload(make_payload()) is f64(42)'),'1\n')
case('imported-field-chain-return','use WT7_MODULE\n'+body('print size_payload(make_payload())'),'2\n')

if __name__=='__main__':
 raise SystemExit(v.main())
