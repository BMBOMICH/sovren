#!/usr/bin/env python3
"""Native resumable state machines, scheduler and typed await."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import p5_values as v
v.CASES.clear();v.GATE_SOURCE=Path(__file__)
v.GATE_SCOPE='Linux x86-64 native state-machine async futures and cooperative await'
case=v.case;body=v.main_body
case('async-immediate','async answer:\n    return 42\n'+body('f: answer()\nprint await(f)'),'42\n')
case('async-yield','async answer value:\n    x: value + 1\n    yield\n    return x\n'+body('f: answer(41)\nprint await(f)'),'42\n')
case('async-repeated-yield','async answer:\n    x: 0\n    repeat 42:\n        x: x + 1\n        yield\n    return x\n'+body('f: answer()\nprint await(f)'),'42\n')
case('async-typed','async answer value u8:\n    yield\n    return value + u8(1)\n'+body('f: answer(u8(41))\nprint await(f)'),'42\n')
case('async-defer-once','note:\n    print 7\nasync answer:\n    defer note()\n    yield\n    yield\n    return 42\n'+body('f: answer()\nprint await(f)'),'7\n42\n')
case('async-await-child','async child:\n    yield\n    return 20\nasync parent:\n    f: child()\n    value: await(f)\n    return value + 22\n'+body('f: parent()\nprint await(f)'),'42\n')
case('async-channel','async consumer c chan[i64]:\n    value: await(c)\n    return value + 1\nasync producer c chan[i64]:\n    yield\n    send(c,41)\n    return 0\n'+body('c: chan(i64,1)\nf: consumer(c)\np: producer(c)\nprint await(f)\nprint await(p)'),'42\n0\n')
case('async-owned','async child a array[u8]:\n    yield\n    return a[0]\n'+body('a: array(u8,1)\na[0]: u8(42)\nf: child(a)\nprint await(f)'),'42\n')
case('async-exception','async child:\n    yield\n    raise 42\n    return 0\n'+body('f: child()\ntry\n    print await(f)\nexcept e\n    print e'),'42\n')
case('async-poll','async child:\n    yield\n    return 42\n'+body('f: child()\nprint poll(f)\nprint poll(f)\nprint await(f)'),'0\n1\n42\n')
case('async-mismatch','async child value u8:\n    return value\n'+body('f: child(42)'),reject=True)
case('await-nonfuture',body('print await(42)'),reject=True)
case('async-borrow-rejected','async child value slice:\n    yield\n    return value[0]\n'+body('a: array(u8,1)\nunsafe:\n    f: child(slice(a.ptr,1))'),reject=True)
case('async-secret-capture','async child value:\n    return value\n'+body('secret x: 42\nf: child(x)'),reject=True)
case('async-native-ref','async child:\n    return 42\n'+body('f: fn(child)'),reject=True)
case('async-interleaved-locals','async child value:\n    x: value\n    repeat 3:\n        x: x + 1\n        yield\n    return x\n'+body('a: child(17)\nb: child(19)\nprint await(a) + await(b)'),'42\n')
case('async-loop-defers','async child:\n    repeat 3:\n        defer print 7\n        yield\n    return 42\n'+body('f: child()\nprint await(f)'),'7\n7\n7\n42\n')
case('async-caught-typed','async child:\n    try\n        yield\n        raise u8(42)\n    except value u8\n        yield\n        return value\n    return u8(0)\n'+body('f: child()\nprint await(f)'),'42\n')
case('async-child-exception','async child:\n    yield\n    raise 42\n    return 0\nasync parent:\n    f: child()\n    value: await(f)\n    return value + 1\n'+body('f: parent()\ntry\n    print await(f)\nexcept e\n    print e'),'42\n')
case('async-exception-defer','async child:\n    defer print 7\n    yield\n    raise 42\n    return 0\n'+body('f: child()\ntry\n    print await(f)\nexcept e\n    print e'),'7\n42\n')
case('async-float','async child value f32:\n    yield\n    return value + f32(1.0)\n'+body('f: child(f32(41.0))\nprint await(f) is f32(42.0)'),'1\n')
case('async-repeat-completed','async child:\n    yield\n    print 7\n    return 42\n'+body('f: child()\nprint await(f)\nprint await(f)\nprint poll(f)'),'7\n42\n42\n1\n')
case('async-owned-escape','async child:\n    a: array(u8,1)\n    a[0]: u8(42)\n    yield\n    return a\n'+body('f: child()\na: await(f)\nscoped\n    spare: array(u8,4096)\nprint a[0]'),'42\n')
case('async-defer-yield','async child:\n    defer yield\n    return 0\n'+body('f: child()'),reject=True)
case('async-scoped-rejected','async child:\n    scoped\n        yield\n    return 0\n'+body('f: child()'),reject=True)
case('async-secret-local-rejected','async child:\n    secret value: 42\n    yield\n    return value\n'+body('f: child()'),reject=True)
case('async-suspend-expression-rejected','async child:\n    return 42\nasync parent:\n    f: child()\n    return 1 + await(f)\n'+body('f: parent()'),reject=True)

case('async-channel-backpressure','async consumer c chan[i64]:\n    yield\n    a: await(c)\n    b: await(c)\n    return a + b\nasync producer c chan[i64]:\n    send(c,20)\n    send(c,22)\n    return 0\n'+body('c: chan(i64,1)\nf: consumer(c)\np: producer(c)\nprint await(f)\nprint await(p)'),'42\n0\n')
case('async-channel-loop','async consumer c chan[i64]:\n    total: 0\n    repeat 42:\n        value: await(c)\n        total: total + value\n    return total\nasync producer c chan[i64]:\n    repeat 42:\n        send(c,1)\n    return 0\n'+body('c: chan(i64,1)\nf: consumer(c)\np: producer(c)\nprint await(f)\nprint await(p)'),'42\n0\n')


case('async-secret-result-rejected','get_secret:\n    secret value: 42\n    return value\nasync child:\n    yield\n    return get_secret()\n'+body('f: child()'),reject=True)
case('async-secret-temporary-rejected','get_secret:\n    secret value: 42\n    return value\nasync child:\n    value: get_secret()\n    yield\n    return 0\n'+body('f: child()'),reject=True)

case('async-ordinary-typed-callee','head value array[u8]:\n    return value[0]\nasync child value array[u8]:\n    yield\n    return head(value)\n'+body('a: array(u8,1)\na[0]: u8(42)\nf: child(a)\nprint await(f)'), '42\n')
case('async-unreachable-typed-callee','head value array[u8]:\n    return value[0]\nasync child value array[u8]:\n    yield\n    return head(value)\n'+body('print 42'), '42\n')
v.PRIVATE_MODULE += 'imported_head value array[u8]:\n    return value[0]\nasync imported_child value array[u8]:\n    yield\n    return imported_head(value)\n'
case('async-imported-typed-callee','use WT7_MODULE\n'+body('a: array(u8,1)\na[0]: u8(42)\nf: imported_child(a)\nprint await(f)'), '42\n')
case('async-imported-unreachable-callee','use WT7_MODULE\n'+body('print 42'), '42\n')

if __name__=='__main__':
 raise SystemExit(v.main())
