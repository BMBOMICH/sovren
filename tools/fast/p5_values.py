#!/usr/bin/env python3
"""Native P5 value gate. Fresh inputs/images, bounded children, no disk caches.

Run from the repository under the shared WSL lock:
flock -w 300 /tmp/sovren_wsl.lock bash -lc \
  'ulimit -v 1048576; timeout -k 2s 15s python3 tools/fast/p5_values.py'
The temporary directory is removed on success or a reported failure.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
import shlex
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
CASES = []
GUEST_INPUTS = {}
GUEST_SYSTEM_INPUTS = {}
GATE_SOURCE = Path(__file__)
GATE_SCOPE = "Linux x86-64 P5 scalar and composite value cases"

def case(name, source, output='', *, reject=False, trap=False, rc=0):
    CASES.append((name, source, output.encode(), reject, trap, rc))

# Runtime error bytes are part of the oracle, including their current exact
# formatting. Extra output must never turn an otherwise valid trap green.
def expected_stderr(name, arm64=False):
    if arm64:
        overrides = {
            "array-negative": b"sovren: negative array length (0)\n",
            "array-huge": b"sovren: out of memory (9223372036854775807 bytes)\n",
            "slice-null": b"sovren: invalid slice pointer (0)\n",
            "slice-negative": b"sovren: negative slice length (0)\n",
            "slice-address-overflow": b"sovren: slice address overflow (1)\n",
        }
        if name in overrides:
            return overrides[name]
    messages = {
        'iterator-exhaustion': b'sovren: exhausted iterator (0)\n',
        'uncaught': b'sovren: uncaught exception\n',
        'array-negative': b'sovren: negative array length ()\n',
        'array-huge': b'sovren: out of memory ( bytes)\n',
        'slice-null': b'sovren: invalid slice pointer ()\n',
        'slice-negative': b'sovren: negative slice length ()\n',
        'slice-address-overflow': b'sovren: slice address overflow ()\n',
        'utf8-index-negative': b'sovren: UTF-8 index out of bounds (0)\n',
        'utf8-index-high': b'sovren: UTF-8 index out of bounds (2)\n',
    }
    if name in messages:
        return messages[name]
    if name.startswith('utf8-invalid-'):
        offset = 1 if name == 'utf8-invalid-7' else 0
        return f'sovren: invalid UTF-8 at byte ({offset})\n'.encode()
    return b''

def execution_matches(result, expected, rc, trap, trap_statuses, stderr=b''):
    status_ok = result.returncode in trap_statuses if trap else result.returncode == rc
    return status_ok and result.stdout == expected and result.stderr == stderr

def main_body(body):
    return 'main:\n' + ''.join('    ' + line + '\n' for line in body.splitlines())

for kind, lo, hi in [('u8',0,255), ('u16',0,65535), ('u32',0,4294967295),
                     ('u64',0,18446744073709551615), ('i8',-128,127),
                     ('i16',-32768,32767), ('i32',-2147483648,2147483647),
                     ('i64',-9223372036854775808,9223372036854775807)]:
    case(kind+'-range', main_body(f'print {kind}({lo})\nprint {kind}({hi})'), f'{lo}\n{hi}\n')
    case(kind+'-array', main_body(f'a: array({kind}, 3)\na[0]: {kind}({lo})\na[2]: {kind}({hi})\nprint a[0]\nprint a[1]\nprint a[2]\nprint a.len'), f'{lo}\n0\n{hi}\n3\n')
    if kind not in ('u64','i64'):
        case(kind+'-narrow-high', main_body(f'print {kind}({hi+1})'), trap=True)
        case(kind+'-narrow-low', main_body(f'print {kind}({lo-1})'), trap=True)
    if kind not in ('u64','i64'):
        case(kind+'-arithmetic-overflow', main_body(f'print {kind}({hi}) + {kind}(1)'), trap=True)

case('unsigned-high-arithmetic', main_body('a: u64(18446744073709551615)\nprint a / u64(10)\nprint a % u64(10)\nprint a > u64(1)\nprint a >= a\nprint a < u64(1)\nprint a is a\nprint a >> u64(63)'), '1844674407370955161\n5\n1\n1\n0\n1\n1\n')
for expr in ['u64(18446744073709551615) + u64(1)', 'u64(0) - u64(1)',
             'u64(9223372036854775808) * u64(2)', 'u64(1) / u64(0)',
             'i64(u64(18446744073709551615))', 'i8(u64(18446744073709551615))']:
    case('checked-'+str(len(CASES)), main_body('print '+expr), trap=True)
case('u64-literal-too-large', main_body('print u64(18446744073709551616)'), reject=True)
case('u64-to-double', main_body('print f64_to_bits(f64(u64(18446744073709551615)))'), '4895412794951729152\n')
for body in ['a: u8(1)\na: 1', 'a: 1\na: u8(1)', 'print u8(1) + 1',
             'print 1 + u8(1)', 'print u8(1) + i8(1)', 'print -u8(1)',
             'print u8("text")', 'a: array(u8,1)\na[0]: 1',
             'a: array(u8,1)\na.len: 2', 'a: array(u8,1)\nprint a.ptr',
             'print array(unknown,1)', 'a: array(u8,1)\nprint a[u8(0)]']:
    case('type-reject-'+str(len(CASES)), main_body(body), reject=True)
for index in ['-1','2','9223372036854775807']:
    case('array-read-bounds-'+index, main_body(f'a: array(i16,2)\nprint a[{index}]'), trap=True)
    case('array-write-bounds-'+index, main_body(f'a: array(i16,2)\na[{index}]: i16(1)'), trap=True)
case('array-empty', main_body('a: array(u8,0)\nprint a.len'), '0\n')
case('array-empty-index', main_body('a: array(u8,0)\nprint a[0]'), trap=True)
case('array-negative', main_body('a: array(u8,-1)'), rc=75)
case('array-huge', main_body('a: array(u64,9223372036854775807)'), rc=3)
case('array-index-once', 'index:\n    print 7\n    return 1\nmain:\n    a: array(u8,2)\n    a[index()]: u8(42)\n    print a[index()]\n', '7\n7\n42\n')
case('array-typed-call', 'head a array[u8]:\n    return a[0]\nmain:\n    a: array(u8,1)\n    a[0]: u8(42)\n    print head(a)\n', '42\n')
case('typed-return-forward-rejected', 'main:\n    print later()\nlater:\n    return u8(42)\n', reject=True)
case('typed-param-forward-rejected', 'main:\n    later(0)\nlater a array[u8]:\n    print a[0]\n', reject=True)
case('typed-arg-rejected', 'take n u8:\n    print n\nmain:\n    take(42)\n', reject=True)
case('typed-return-mismatch', 'bad n:\n    if n\n        return u8(1)\n    return 1\nmain:\n    print bad(1)\n', reject=True)

case('slice-basic', main_body('unsafe:\n    p: _sov_alloc(4)\n    s: slice(p,4)\ns[0]: u8(42)\ns[3]: u8(255)\nprint s[0]\nprint s[3]\nprint s.len'), '42\n255\n4\n')
case('slice-provenance-required', main_body('s: slice(0,0)'), reject=True)
case('slice-empty', main_body('unsafe:\n    s: slice(0,0)\nprint s.len'), '0\n')
case('slice-null', main_body('unsafe:\n    s: slice(0,1)'), rc=75)
case('slice-negative', main_body('unsafe:\n    s: slice(1,-1)'), rc=75)
case('slice-address-overflow', main_body('unsafe:\n    s: slice(9223372036854775807,1)'), rc=75)
case('slice-unsafe-still-bounds', main_body('unsafe:\n    p: _sov_alloc(1)\n    s: slice(p,1)\n    print s[1]'), trap=True)

STRUCT = 'struct Record:\n    tag u8\n    value i64\n    delta i16\n'
case('struct-layout', STRUCT + main_body('r: Record(u8(255),42,i16(-32768))\nprint r.tag\nprint r.value\nprint r.delta\nr.value: 99\nprint r.value'), '255\n42\n-32768\n99\n')
case('struct-typed-call', STRUCT + 'read r Record:\n    return r.value\n' + main_body('r: Record(u8(1),42,i16(2))\nprint read(r)'), '42\n')
for suffix,body in [('arity','r: Record(u8(1),42)'), ('field-type','r: Record(1,42,i16(2))'),
                    ('field-name','r: Record(u8(1),42,i16(2))\nprint r.absent'),
                    ('field-store','r: Record(u8(1),42,i16(2))\nr.tag: 1')]:
    case('struct-reject-'+suffix, STRUCT+main_body(body), reject=True)
case('struct-duplicate-field','struct Bad:\n    x i64\n    x u8\n'+main_body('p: Bad(1,u8(2))'),reject=True)
case('struct-unknown-type','struct Bad:\n    x Absent\n'+main_body('return 0'),reject=True)

for kind in ['f32','f64']:
    case(kind+'-arithmetic', main_body(f'a: array({kind},1)\na[0]: {kind}(1.5)\nx: a[0] + {kind}(2.25)\nprint x is {kind}(3.75)'), '1\n')
case('f32-rounding', main_body('a: f32(16777217)\nprint a is f32(16777216)\nprint (a + f32(1)) is a'), '1\n1\n')
case('float-width-mismatch', main_body('print f32(1) + f64(2)'), reject=True)

PACKET = 'enum Packet:\n    Empty\n    Data u8\n'
MATCH = 'show p Packet:\n    match p:\n        Empty:\n            print 0\n        Data value:\n            print value\n'
case('payload-match',PACKET+MATCH+main_body('show(Data(u8(42)))\nshow(Empty())'),'42\n0\n')
case('payload-missing-arm',PACKET+MATCH.replace('        Empty:\n            print 0\n','')+main_body('show(Data(u8(42)))'),reject=True)
case('payload-missing-binding',PACKET+MATCH.replace('Data value:','Data:')+main_body('show(Data(u8(42)))'),reject=True)
case('payload-wrong-type',PACKET+MATCH+main_body('show(Data(42))'),reject=True)
case('payload-binding-escape',PACKET+MATCH.replace('            print value','            print value\n    print value')+main_body('show(Data(u8(42)))'),reject=True)
case('payload-nullary-not-constant',PACKET+main_body('p: Empty'),reject=True)
case('payload-duplicate-arm',PACKET+MATCH.replace('        Empty:', '        Data other:')+main_body('show(Data(u8(42)))'),reject=True)
case('payload-catchall',PACKET+MATCH.replace('        Empty:', '        _:')+main_body('show(Empty())'),'0\n')
for name,good,bad,bad_value,bad_out in [('Option','Some','None','None()','0'),('Result','Ok','Err','Err(u8(7))','7')]:
    enum = f'enum {name}:\n    {good} i64\n    {bad}'+(' u8' if name=='Result' else '')+'\n'
    src = enum+f'get x:\n    if x\n        return {good}(20)\n    return {bad_value}\n'
    src += f'add x:\n    v: get(x)?\n    return {good}(v + 22)\n'
    src += f'show v {name}:\n    match v:\n        {good} value:\n            print value\n        {bad}'+(' code' if name=='Result' else '')+':\n            print '+('code' if name=='Result' else '0')+'\n'
    src += main_body('show(add(1))\nshow(add(0))')
    case(name+'-question',src,'42\n'+bad_out+'\n')
case('question-non-sum',main_body('a: 1?'),reject=True)
case('question-unrelated-sum',PACKET+'get:\n    p: Data(u8(1))?\n    return Data(p)\n'+main_body('get()'),reject=True)

case('repeat-count-once','count:\n    print 7\n    return 3\n'+main_body('i: 0\nrepeat count():\n    i: i + 1\nprint i'),'7\n3\n')
case('repeat-zero',main_body('repeat 0:\n    print 99\nprint 42'),'42\n')
case('repeat-negative',main_body('repeat -1:\n    print 99'),trap=True)
case('forever-leave',main_body('i: 0\nforever:\n    i: i + 1\n    if i is 3\n        leave\nprint i'),'3\n')
case('forever-stop',main_body('forever:\n    print 42\n    stop\nprint 99'),'42\n')
case('native-scev-literal',main_body('i: 0\nx: 0\nas long as i < 10\n    x: x + i\n    i: i + 1\nprint x'),'45\n')
case('native-scev-global','total: 0\n'+main_body('i: 1\nas long as i <= 10\n    total: total + i\n    i: i + 1\nprint total'),'55\n')

UTF = main_body('b: array(u8,3)\nb[0]: u8(65)\nb[1]: u8(195)\nb[2]: u8(169)\nt: utf8(b)\nb[0]: u8(66)\nprint t\nprint t.len\nprint t.chars\nprint t[0]\nprint t[1]')
case('utf8-owned-string',UTF,'A\u00e9\n3\n2\n65\n233\n')
case('utf8-empty',main_body('b: array(u8,0)\nt: utf8(b)\nprint t\nprint t.len\nprint t.chars'),'\n0\n0\n')
for i, values in enumerate([[192,128],[224,128,128],[237,160,128],[244,144,128,128],[245,128,128,128],[128],[195],[195,32]]):
    body=f'b: array(u8,{len(values)})\n'+''.join(f'b[{i}]: u8({v})\n' for i,v in enumerate(values))+'t: utf8(b)'
    case('utf8-invalid-'+str(i),main_body(body),rc=76)
case('utf8-index-negative',UTF.replace('print t[0]','print t[-1]'),rc=76)
case('utf8-index-high',UTF.replace('print t[0]','print t[2]'),rc=76)
case('utf8-immutable',UTF+'    t[0]: 1\n',reject=True)
case('utf8-kind-required',main_body('t: utf8(42)'),reject=True)

# Every UTF-8 width boundary, including U+0000, noncharacters, and U+10FFFF.
for i,scalar in enumerate([0,127,128,2047,2048,55295,57344,65535,65536,1114111]):
    encoded=chr(scalar).encode('utf-8')
    body=f'b: array(u8,{len(encoded)})\n'+''.join(f'b[{i}]: u8({value})\n' for i,value in enumerate(encoded))
    body+='t: utf8(b)\nprint t.len\nprint t.chars\nprint t[0]'
    case('utf8-scalar-boundary-'+str(i),main_body(body),f'{len(encoded)}\n1\n{scalar}\n')
for i,encoded in enumerate([[240],[240,159],[240,159,152],[240,128,128,128],[237,191,191],[244,144,128,128],[254],[255]]):
    body=f'b: array(u8,{len(encoded)})\n'+''.join(f'b[{i}]: u8({value})\n' for i,value in enumerate(encoded))+'t: utf8(b)'
    case('utf8-invalid-boundary-'+str(i),main_body(body),rc=76)


case('function-reference','plus x:\n    return x + 1\n'+main_body('f: fn(plus)\nprint f(41)'),'42\n')
case('function-reference-param','plus x:\n    return x + 1\napply f fn[plus] x:\n    return f(x)\n'+main_body('f: fn(plus)\nprint apply(f,41)'),'42\n')
case('function-reference-nesting','plus x:\n    return x + 1\n'+main_body('f: fn(plus)\nprint 1 + f(40)\nprint f(f(40))'),'42\n42\n')
case('closure-value-capture','add bias x:\n    return bias + x\n'+main_body('bias: 7\nf: closure(add,bias)\nbias: 99\nprint f(35)'),'42\n')
case('closure-escapes-frame','add bias x:\n    return bias + x\nmake bias:\n    return closure(add,bias)\n'+main_body('f: make(7)\nprint f(35)'),'42\n')
case('closure-register-budget','sum a b c d e f:\n    return a + b + c + d + e + f\n'+main_body('f: closure(sum,1,2,3,4,5)\nprint f(27)'),'42\n')
case('closure-all-captured','sum a b:\n    return a + b\n'+main_body('f: closure(sum,20,22)\nprint f()'),'42\n')
case('function-reference-arity','plus x:\n    return x + 1\n'+main_body('f: fn(plus)\nprint f()'),reject=True)
case('closure-type-reject','add a u8 b u8:\n    return a + b\n'+main_body('f: closure(add,7)'),reject=True)
case('closure-aggregate-capture','head a array[u8]:\n    return a[0]\n'+main_body('a: array(u8,1)\na[0]: u8(42)\nf: closure(head,a)\nprint f()'),'42\n')
case('secret-typed-output',main_body('secret a: 42\nprint u8(a)'),reject=True)
case('secret-copy-output',main_body('secret a: 42\nb: a\nprint b'),reject=True)
case('secret-closure-capture','add a b:\n    return a + b\n'+main_body('secret a: 42\nf: closure(add,a)'),reject=True)
case('secret-array-store',main_body('secret a: 42\nb: array(i64,1)\nb[0]: a'),reject=True)
case('secret-aggregate-fresh',main_body('secret a: array(u8,1)\na[0]: u8(42)\nprint 42'),'42\n')

case('reserved-constructor-slice','slice value:\n    return value\n'+main_body('print 1'),reject=True)
case('reserved-constructor-array','array value:\n    return value\n'+main_body('print 1'),reject=True)
case('reserved-constructor-utf8','utf8 value:\n    return value\n'+main_body('print 1'),reject=True)
case('reserved-constructor-iter','iter value:\n    return value\n'+main_body('print 1'),reject=True)
case('reserved-constructor-fn','fn value:\n    return value\n'+main_body('print 1'),reject=True)
case('reserved-constructor-chan','chan value:\n    return value\n'+main_body('print 1'),reject=True)
case('reserved-constructor-future','future value:\n    return value\n'+main_body('print 1'),reject=True)
case('ordinary-send-binding','send value:\n    return value + 1\n'+main_body('print send(41)'),'42\n')
case('ordinary-send-reference','inc value:\n    return value + 1\n'+main_body('send: fn(inc)\nprint send(41)'),'42\n')
case('reserved-type-task','f32 x:\n    return x\n'+main_body('print 1'),reject=True)
case('reserved-type-struct','struct u8:\n    x i64\n'+main_body('print 1'),reject=True)
case('aggregate-print-rejected',main_body('a: array(u8,1)\nprint a'),reject=True)
case('forever-inline-rejected',main_body('forever: print 1'),reject=True)

OPTION_NESTED = 'enum Option:\n    None\n    Some i64\nget x:\n    if x\n        return Some(20)\n    return None()\nshow v Option:\n    match v:\n        None:\n            print 0\n        Some value:\n            print value\n'
case('question-nested-operator',OPTION_NESTED+'calc x:\n    return Some(22 + get(x)?)\n'+main_body('show(calc(1))\nshow(calc(0))'),'42\n0\n')
case('question-nested-call',OPTION_NESTED+'add a b:\n    return a + b\ncalc x:\n    return Some(add(22,get(x)?))\n'+main_body('show(calc(1))\nshow(calc(0))'),'42\n0\n')
case('question-with-defer',OPTION_NESTED+'note:\n    print 7\ncalc x:\n    defer note()\n    return Some(22 + get(x)?)\n'+main_body('show(calc(1))\nshow(calc(0))'),'7\n42\n7\n0\n')
case('enum-duplicate-type','enum Same:\n    A\nenum Same:\n    B\n'+main_body('print 1'),reject=True)
case('enum-type-not-foreign-call','enum Plain:\n    First\n    Last\n'+main_body('unsafe:\n    value: Plain()'),reject=True)
case('sum-type-not-foreign-call',PACKET+main_body('unsafe:\n    value: Packet()'),reject=True)

case('struct-after-many-symbols',''.join(f'prior_{i}:\n    return 0\n' for i in range(1100))+STRUCT+main_body('r: Record(u8(1),42,i16(2))\nprint r.value'),'42\n')
case('function-field-rejected','plus x:\n    return x + 1\n'+main_body('f: fn(plus)\nprint f.absent'),reject=True)
case('closure-field-rejected','add a b:\n    return a + b\n'+main_body('f: closure(add,1)\nprint f.absent'),reject=True)
case('sum-field-rejected',PACKET+main_body('p: Data(u8(1))\nprint p.absent'),reject=True)
case('closure-escape-reuse','add bias x:\n    return bias + x\nmake bias:\n    return closure(add,bias)\n'+main_body('f: make(7)\na: array(u8,4096)\nrepeat 100:\n    spare: make(99)\nprint f(35)'),'42\n')
case('array-escape-reuse','make:\n    a: array(u8,3)\n    a[0]: u8(42)\n    return a\n'+main_body('a: make()\nb: array(u8,4096)\nb[0]: u8(99)\nprint a[0]'),'42\n')
case('question-indirect-call',OPTION_NESTED+'add a b:\n    return a + b\ncalc x:\n    f: fn(add)\n    return Some(f(22,get(x)?))\n'+main_body('show(calc(1))\nshow(calc(0))'),'42\n0\n')
case('question-capture-call',OPTION_NESTED+'add a b:\n    return a + b\ncalc x:\n    f: closure(add,22)\n    return Some(f(get(x)?))\n'+main_body('show(calc(1))\nshow(calc(0))'),'42\n0\n')

case('defer-latest-value','show x:\n    print x\n'+main_body('x: 1\ndefer show(x)\nx: 42'),'42\n')
case('defer-lifo',main_body('defer print 3\ndefer print 2\nprint 1'),'1\n2\n3\n')
case('defer-return-value','show x:\n    print x\ncalc x:\n    defer show(x)\n    return x + 1\n'+main_body('print calc(41)'),'41\n42\n')
case('defer-loop-leave',main_body('x: 0\nrepeat 3:\n    defer print x\n    x: x + 1\n    if x is 2\n        leave\nprint x'),'1\n2\n2\n')
case('defer-parent-assignment',main_body('x: 0\nif 1\n    defer x: 42\nprint x'),'42\n')
case('defer-new-local-rejected',main_body('defer x: 42'),reject=True)
case('defer-control-rejected',main_body('defer forever:'),reject=True)
case('defer-propagation-rejected',OPTION_NESTED+'calc:\n    defer get(0)?\n    return Some(42)\n'+main_body('show(calc())'),reject=True)
case('defer-late-secret-rejected',main_body('x: 1\ndefer print x\nsecret value: 42\nx: value'),reject=True)

case('do-alias-rejected',main_body('do:\n    leave'),reject=True)
case('print-repetition-alias-rejected',main_body('print "x" 3 times'),reject=True)
case('text-repetition-alias-rejected',main_body('x: "x"\nprint x 3 times'),reject=True)
case('print-trailing-tokens-rejected',main_body('print "x" unexpected'),reject=True)
case('parenthesized-literal-print',main_body('print ("hello") # comment'),'hello\n')
case('defer-question-literal',main_body('defer print "why?"'),'why?\n')

PRIVATE_MODULE = 'private struct Hidden:\n    value i64\nprivate enum HiddenSum:\n    SecretData i64\n    SecretEmpty\nprivate internal value:\n    return value + 1\nmake_hidden:\n    return Hidden(42)\nmake_hidden_sum:\n    return SecretData(42)\nexposed_fn:\n    return fn(internal)\n'
for name,body in [
    ('private-struct-constructor','v: Hidden(42)'),
    ('private-struct-field','v: make_hidden()\nprint v.value'),
    ('private-enum-constructor','v: SecretData(42)'),
    ('private-enum-pattern','v: make_hidden_sum()\nmatch v:\n    SecretData data:\n        print data\n    SecretEmpty:\n        print 0'),
    ('private-function-reference','f: fn(internal)')]:
    case(name,'use WT7_MODULE\n'+main_body(body),reject=True)
case('exported-function-capability','use WT7_MODULE\n'+main_body('f: exposed_fn()\nprint f(41)'),'42\n')


case('secret-function-reference','get_secret:\n    secret value: 42\n    return value\n'+main_body('f: fn(get_secret)\nprint f()'),reject=True)
case('array-iterator-type-domain',main_body('it: iter(array(u8,1))\na: array(iter[u8],1,it)\nprint a[0].more'),reject=True)
case('typed-float-parameter-conversion','add a f32 b f64:\n    return f64(a) + b\n'+main_body('print f64_to_bits(add(f32(20.5),f64(21.5)))'),'4631107791820423168\n')



def installation_root(compiler):
    return next((parent for parent in Path(compiler).resolve().parents
                 if (parent/'compilers/drivers/index.json').is_file()), ROOT)


def input_identity(compiler):
    """Bind the actual gate, implementation, library and driver inputs."""
    from source_dependencies import relative_includes
    files = {Path(compiler).resolve(), Path(__file__).resolve(), GATE_SOURCE.resolve(),
             ROOT/'docs/SYNTAX.md', ROOT/'compilers/drivers/index.json'}
    files.update((ROOT/'library').rglob('*.sov'))
    files.update(Path(path).resolve() for path in (*GUEST_INPUTS.values(), *GUEST_SYSTEM_INPUTS.values()))
    installed=installation_root(compiler)
    files.update((installed/'library').rglob('*.sov'))
    files.add(installed/'compilers/drivers/index.json')
    files.update((installed/'compilers/drivers').glob('*.pack'))
    for name in ('native_core.sov', 'native_core_arm64.sov', 'rt.sov', 'rt_arm64.sov'):
        source = ROOT/'tools/fast'/name
        files.add(source)
        files.update(dependency for _, dependency in relative_includes(source))
    return {str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path):
            hashlib.sha256(path.read_bytes()).hexdigest() for path in sorted(files)}


def stage_compiler(compiler, staging):
    """Copy a private installation; fresh fixture modules never mutate ROOT."""
    from source_dependencies import stage_relative_includes
    staging = Path(staging)
    installed=installation_root(compiler)
    relative = compiler.relative_to(installed) if compiler.is_relative_to(installed) else Path('compiler')
    target = staging/relative
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(compiler, target)
    shutil.copytree(installed/'library', staging/'library')
    (staging/'tools/fast').mkdir(parents=True)
    for name in ('rt.sov', 'rt_arm64.sov'):
        source = ROOT/'tools/fast'/name
        shutil.copy2(source, staging/'tools/fast'/name)
        stage_relative_includes(source, staging/'tools/fast')
    # A standalone native compiler needs runtime/library sources only.
    # It never reads the offline executable inventory during this compile.
    module = staging/'library/wt7_private_fixture.sov'
    if module.exists():
        raise ValueError('private fixture collides with an installed library module')
    module.write_text(PRIVATE_MODULE)
    return target, module.stem


def main():
    import resource
    signal.signal(signal.SIGTERM, lambda signum, frame: (_ for _ in ()).throw(SystemExit(124)))
    parser=argparse.ArgumentParser()
    parser.add_argument('--compiler',default='compilers/linux/compiler')
    parser.add_argument('--runner',default='')
    parser.add_argument('--compiler-runner',default='')
    parser.add_argument('--arm64-kernel',type=Path)
    parser.add_argument('--artifacts',type=Path)
    parser.add_argument('--shard',default='1/1')
    parser.add_argument('--case',action='append',dest='names')
    parser.add_argument('--output',type=Path)
    parser.add_argument('--timeout',type=float,default=4,help='Per compiler/target child deadline in seconds')
    args=parser.parse_args()
    if args.arm64_kernel and (args.runner or args.compiler_runner):
        parser.error('select --arm64-kernel or explicit process runners')
    if args.arm64_kernel and not (args.artifacts or args.output):
        parser.error('guest lane requires --artifacts or --output to retain raw evidence')
    if args.arm64_kernel and not float(args.timeout).is_integer():
        parser.error('guest child deadline must be a whole number of seconds')
    assert 0 < args.timeout <= 60, 'timeout must be in (0,60]'
    part,total=map(int,args.shard.split('/'))
    assert 1 <= part <= total
    inherited_memory_hard=resource.getrlimit(resource.RLIMIT_AS)[1]
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,inherited_memory_hard if args.arm64_kernel else 1024**3))
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    compiler=(ROOT/args.compiler).resolve()
    runner=shlex.split(args.runner)
    compiler_runner=shlex.split(args.compiler_runner)
    selected=[row for i,row in enumerate(CASES) if i % total == part-1 and (not args.names or row[0] in args.names)]
    if not selected or (args.names and set(args.names)-{row[0] for row in CASES}):
        parser.error('no selected cases or unknown --case name')
    failures=[]
    rows=[]
    env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1')
    import sys
    sys.path.insert(0,str(ROOT/'tools/verification'))
    from common import pins
    from sweep_receipts import NONCE_ENV
    sweep_before=pins()
    before=input_identity(compiler)
    original_compiler=compiler
    target_arm64 = compiler.read_bytes()[18:20] == bytes([183,0])
    with tempfile.TemporaryDirectory(prefix='sov-wt7-values-') as directory:
        tmp=Path(directory)
        compiler,module_name=stage_compiler(compiler,tmp/'installation')
        selected=[(name,source.replace('WT7_MODULE',module_name),expected,reject,trap,rc)
                  for name,source,expected,reject,trap,rc in selected]
        guest_rows=None
        native_evidence=None
        if not args.arm64_kernel and (args.artifacts or args.output):
            native_evidence=args.artifacts or args.output.with_suffix('.artifacts')
            native_evidence.mkdir(parents=True,exist_ok=False)
            shutil.copytree(tmp/'installation',native_evidence/'installation')
        if args.arm64_kernel:
            import sys
            sys.path.insert(0,str(ROOT/'tools/verification'))
            from arm64_cases import run_cases
            guest_artifacts=args.artifacts or args.output.with_suffix('.artifacts')
            guest_rows=run_cases(compiler=compiler,
                cases=[dict(name=row[0],source=row[1],execute=not row[3]) for row in selected],
                kernel=args.arm64_kernel,evidence=guest_artifacts,child_timeout=int(args.timeout),
                installation_root=tmp/'installation', extra_inputs=GUEST_INPUTS,
                system_inputs=GUEST_SYSTEM_INPUTS)
        for case_index,(name,source,expected,reject,trap,rc) in enumerate(selected):
            path=tmp/'case.sov'; binary=tmp/'case'
            path.write_text(source)
            binary.unlink(missing_ok=True)
            result=None
            build=None
            error=None
            try:
                if guest_rows is not None:
                    captured=guest_rows[case_index]
                    built=captured['build']
                    build=subprocess.CompletedProcess([],built['rc'],built['stdout'],built['stderr'])
                    if captured['image'] is not None:
                        binary.write_bytes(captured['image'])
                else:
                    build=subprocess.run([*compiler_runner,str(compiler),str(path),'-o',str(binary)],cwd=ROOT,env=env,capture_output=True,timeout=args.timeout)
                if reject:
                    ok=build.returncode==2 and b'error:' in build.stderr and not binary.exists()
                    result=build
                elif build.returncode:
                    ok=False; result=build
                else:
                    if guest_rows is not None:
                        ran=captured['execute']
                        result=subprocess.CompletedProcess([],ran['rc'],ran['stdout'],ran['stderr'])
                    else:
                        result=subprocess.run([*runner,str(binary)],cwd=ROOT,env=env,capture_output=True,timeout=args.timeout)
                    statuses = ((-signal.SIGILL,-signal.SIGABRT,-signal.SIGTRAP)
                                if runner or guest_rows is not None else (-signal.SIGILL,-signal.SIGABRT))
                    exact_stdout = b"A\xc3\xa9\n3\n2\n" if target_arm64 and name in ("utf8-index-negative", "utf8-index-high") else expected
                    ok=execution_matches(result,exact_stdout,rc,trap,statuses,expected_stderr(name,target_arm64))
            except (OSError,subprocess.TimeoutExpired) as failure:
                ok=False
                error=str(failure)
            if native_evidence is not None:
                prefix=native_evidence/f'{case_index:04}'
                prefix.with_suffix('.sov').write_bytes(source.encode())
                prefix.with_suffix('.expected-stdout').write_bytes(expected)
                prefix.with_suffix('.expected-stderr').write_bytes(expected_stderr(name,target_arm64))
                if binary.is_file():
                    shutil.copy2(binary,prefix.with_suffix('.image'))
                for label,process in (('build',build),('result',result)):
                    if process is not None:
                        for stream in ('stdout','stderr'):
                            prefix.with_suffix('.'+label+'.'+stream).write_bytes(getattr(process,stream))
            rows.append({'name':name,'source_sha256':hashlib.sha256(source.encode()).hexdigest(),
                         'expected_stdout_sha256':hashlib.sha256(b"A\xc3\xa9\n3\n2\n" if target_arm64 and name in ("utf8-index-negative","utf8-index-high") else expected).hexdigest(),
                         'expected_stderr_sha256':hashlib.sha256(expected_stderr(name,target_arm64)).hexdigest(),
                         'reject':reject,'trap':trap,'expected_rc':rc,'pass':bool(ok),
                         'actual_rc':result.returncode if result else None,
                         'stdout_sha256':hashlib.sha256(result.stdout).hexdigest() if result else None,
                         'error':error})
            if not ok:
                failures.append(name)
                print('FAIL',name, error or ('rc '+str(result.returncode)+' stdout '+repr(result.stdout[:250])+' stderr '+repr(result.stderr[:400])),flush=True)
    after=input_identity(original_compiler)
    input_drift=before!=after or sweep_before!=pins()
    if input_drift:
        failures.append('@input-drift')
        print('FAIL input identities changed during the gate',flush=True)
    if args.output:
        report={'schema':1,'input_sha256':sweep_before,'case_input_sha256':before,'input_drift':input_drift,'scope':GATE_SCOPE.replace('Linux x86-64','Linux ARM64 guest under full-system QEMU; no native hardware claim' if args.arm64_kernel else 'Linux ARM64 under QEMU user mode' if runner else 'Linux x86-64'),
                'runner':runner,'compiler_runner':compiler_runner,'child_timeout_seconds':args.timeout,
                'guest_artifacts':str(guest_artifacts) if args.arm64_kernel else None,
                'compiler_sha256':hashlib.sha256(original_compiler.read_bytes()).hexdigest(),
                'gate_sha256':hashlib.sha256(GATE_SOURCE.read_bytes()).hexdigest(),
                'implementation_sha256':{name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest()
                                         for name in (['tools/fast/native_core_arm64.sov','tools/fast/rt_arm64.sov'] if runner or args.arm64_kernel else ['tools/fast/native_core.sov','tools/fast/rt.sov'])+['docs/SYNTAX.md','tools/fast/p5_values.py']},
                'shard':args.shard,'pass_all':not failures,'cases':rows,
                'kind':GATE_SOURCE.stem,'session_nonce':os.environ.get(NONCE_ENV),
                'rows':[dict(row,passed=row['pass']) for row in rows],
                'total':len(rows),'passed':sum(row['pass'] for row in rows),
                'inventory_total':len(CASES),'selected_cases':[row[0] for row in selected],
                'artifacts':str(guest_artifacts) if args.arm64_kernel else str(native_evidence) if native_evidence else None}
        report['execution_scope']=report['scope']
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(json.dumps(report,indent=2)+'\n')
    print(f'P5 native values {len(selected)-len(failures)}/{len(selected)} (shard {part}/{total})',flush=True)
    return bool(failures)

if __name__=='__main__':
    raise SystemExit(main())
