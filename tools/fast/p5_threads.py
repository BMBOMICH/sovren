#!/usr/bin/env python3
"""Fresh native clone/futex, channel, and worker isolation cases."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import p5_values as v
v.CASES.clear()
v.GATE_SOURCE=Path(__file__)
v.GATE_SCOPE='Linux x86-64 clone/futex OS threads, typed scalar channels and worker isolation'
case=v.case
body=v.main_body
case('spawn-scalar','worker value:\n    return value + 1\n'+body('t: spawn(worker,41)\nprint join(t)'),'42\n')
case('spawn-zero-arg','worker:\n    return 42\n'+body('t: spawn(worker)\nprint join(t)'),'42\n')
case('spawn-six-args','worker a b c d e f:\n    return a + b + c + d + e + f\n'+body('t: spawn(worker,1,2,3,4,5,27)\nprint join(t)'),'42\n')
case('spawn-typed','worker value u8:\n    return value + u8(1)\n'+body('t: spawn(worker,u8(41))\nprint join(t)'),'42\n')
case('spawn-eight','worker value:\n    a: array(u8,4096)\n    a[0]: u8(value)\n    return i64(a[0])\n'+body('\n'.join(f't{i}: spawn(worker,{i})' for i in range(8))+'\nprint '+' + '.join(f'join(t{i})' for i in range(8))),'28\n')
case('chan-local',body('c: chan(u8,2)\nsend(c,u8(20))\nsend(c,u8(22))\nprint recv(c) + recv(c)'),'42\n')
case('chan-thread','worker c chan[i64] reply chan[i64]:\n    repeat 1000:\n        value: recv(c)\n        send(reply,value + 1)\n    return 0\n'+body('c: chan(i64,1)\nreply: chan(i64,1)\nt: spawn(worker,c,reply)\nrepeat 1000:\n    send(c,41)\n    print recv(reply)\nprint join(t)'), '42\n'*1000+'0\n')
case('spawn-secret','worker value:\n    return value\n'+body('secret x: 42\nt: spawn(worker,x)'),reject=True)
case('spawn-owned','worker value array[u8]:\n    return i64(value[0])\n'+body('a: array(u8,1)\nt: spawn(worker,a)'),reject=True)
case('spawn-global','g: 1\nworker:\n    g: g + 1\n    return g\n'+body('t: spawn(worker)\nprint join(t)'),reject=True)
case('spawn-global-wrapper','g: 1\nread:\n    return g\nworker:\n    return read()\n'+body('t: spawn(worker)\nprint join(t)'),reject=True)
case('spawn-type-mismatch','worker value u8:\n    return value\n'+body('t: spawn(worker,42)'),reject=True)
case('chan-mismatch',body('c: chan(u8,1)\nsend(c,42)'),reject=True)
case('chan-capacity',body('c: chan(i64,0)'),rc=80)
case('join-double','worker:\n    return 42\n'+body('t: spawn(worker)\nprint join(t)\nprint join(t)'),'42\n',rc=80)
case('join-type',body('print join(42)'),reject=True)
case('chan-float',body('c: chan(f32,1)\nsend(c,f32(1.5))\nprint recv(c) is f32(1.5)'),'1\n')
case('thread-exception','worker:\n    raise 42\n    return 0\n'+body('t: spawn(worker)\ntry\n    print join(t)\nexcept e\n    print e'),'42\n')

case('spawn-runtime-prefix-not-privilege','g: 42\n_sov_fake:\n    return g\nworker:\n    return _sov_fake()\n'+body('t: spawn(worker)\nprint join(t)'),reject=True)
case('thread-async-local','async child value:\n    yield\n    return value + 1\nworker value:\n    f: child(value)\n    return await(f)\n'+body('a: spawn(worker,19)\nb: spawn(worker,21)\nprint join(a) + join(b)'),'42\n')
case('thread-u64','worker value u64:\n    return value\n'+body('t: spawn(worker,u64(18446744073709551615))\nprint join(t)'),'18446744073709551615\n')
case('thread-f64','worker value f64:\n    return value + f64(1)\n'+body('t: spawn(worker,f64(41))\nprint join(t) is f64(42)'),'1\n')
case('chan-i8',body('c: chan(i8,1)\nsend(c,i8(-42))\nprint recv(c)'),'-42\n')


case('thread-secret-result','worker:\n    secret value: 42\n    return value\n'+body('t: spawn(worker)\nprint join(t)'),reject=True)

case('eight-live-MPMC-barrier','worker id ready chan[i64] release chan[i64] result chan[i64]:\n    send(ready,id)\n    value: recv(release)\n    repeat 100:\n        send(result,id + value)\n    return id\n'+body('ready: chan(i64,8)\nrelease: chan(i64,8)\nresult: chan(i64,3)\n'+'\n'.join(f't{i}: spawn(worker,{i},ready,release,result)' for i in range(8))+'\ntotal: 0\nrepeat 8:\n    total: total + recv(ready)\nprint total\nrepeat 8:\n    send(release,1)\ntotal: 0\nrepeat 800:\n    total: total + recv(result)\nprint total\nprint '+' + '.join(f'join(t{i})' for i in range(8))),'28\n3600\n28\n')

if __name__=='__main__':
    raise SystemExit(v.main())
