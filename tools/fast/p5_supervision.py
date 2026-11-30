#!/usr/bin/env python3
"""Cooperative async supervision protocol, cancellation and child cleanup.

Children publish once as their final action and the owner awaits every child
future after the supervisor. This does not forcibly cancel OS threads, add new
syntax, or certify general structured task lifetime enforcement.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import p5_values as v
v.CASES.clear()
v.GATE_SOURCE = Path(__file__)
v.GATE_SCOPE = 'Linux x86-64 cooperative async supervision protocol, cancellation and child-future cleanup'
case, body = v.case, v.main_body
USE = 'use concurrency/task_scope\n'
WORKER = '''async child scope TaskScope index i64 value i64:
    defer print 7
    yield
    result: value
    if task_cancelled(task_scope_token(scope))
        result: -1
    task_scope_publish(scope,index,result,0)
    return 0
'''
def source(code, worker=WORKER):
    return USE + worker + body(code)
SETUP = 'scope: task_scope(2)\nfirst: child(scope,0,20)\nsecond: child(scope,1,22)\n'
WAIT = 'supervisor: task_scope_wait(scope)\nprint await(supervisor)\nprint await(first) + await(second)\n'
case('scope-success', source(SETUP + WAIT + 'print task_scope_result(scope,0) + task_scope_result(scope,1)'), '7\n7\n0\n0\n42\n')
case('scope-empty', USE + body('scope: task_scope(0)\nsupervisor: task_scope_wait(scope)\nprint await(supervisor)'), '0\n')
case('scope-pre-cancelled', source(SETUP + 'task_scope_cancel(scope)\n' + WAIT + 'print task_scope_result(scope,0)\nprint task_scope_result(scope,1)'), '7\n7\n0\n0\n-1\n-1\n')
case('scope-cancel-idempotent', USE + body('scope: task_scope(0)\nprint task_cancelled(task_scope_token(scope))\ntask_scope_cancel(scope)\ntask_scope_cancel(scope)\nprint task_cancelled(task_scope_token(scope))'), '0\n1\n')
case('scope-double-wait', source(SETUP + WAIT + 'try\n    again: task_scope_wait(scope)\n    print await(again)\nexcept e\n    print e'), '7\n7\n0\n0\n1202\n')
case('scope-pending-result', USE + body('scope: task_scope(1)\ntry\n    print task_scope_result(scope,0)\nexcept e\n    print e'), '1203\n')
for name, expression in [('negative-size','task_scope(-1)'), ('large-size','task_scope(1048577)'), ('bad-token','task_cancelled(array(u8,2))')]:
    case('scope-'+name, USE + body('try\n    item: '+expression+'\nexcept e\n    print e'), '1201\n')
case('scope-result-bounds', USE + body('scope: task_scope(0)\nprint task_scope_result(scope,0)'), trap=True)
case('scope-duplicate-publication', USE + body('scope: task_scope(1)\ntask_scope_publish(scope,0,42,0)\ntry\n    task_scope_publish(scope,0,99,0)\nexcept e\n    print e\nprint task_scope_result(scope,0)'), '1204\n42\n')
FAIL = '''async child scope TaskScope index i64 value i64:
    defer print 7
    try
        if index is 0
            yield
            raise value
        repeat 100:
            yield
            if task_cancelled(task_scope_token(scope))
                task_scope_publish(scope,index,-1,0)
                return 0
        task_scope_publish(scope,index,value,0)
    except fault i64
        task_scope_publish(scope,index,fault,1)
    return 0
'''
FAILED = SETUP + 'supervisor: task_scope_wait(scope)\ntry\n    print await(supervisor)\nexcept e\n    print e\nprint await(first) + await(second)\n'
case('scope-failure-cancels-and-drains', source(FAILED + 'print task_scope_result(scope,1)\nprint task_cancelled(task_scope_token(scope))', FAIL), '7\n7\n20\n0\n-1\n1\n')
case('scope-failed-result-rethrows', source(FAILED + 'try\n    print task_scope_result(scope,0)\nexcept again\n    print again', FAIL), '7\n7\n20\n0\n20\n')
case('scope-zero-error-is-failure', source(FAILED.replace('child(scope,0,20)','child(scope,0,0)') + 'print task_cancelled(task_scope_token(scope))', FAIL), '7\n7\n0\n0\n1\n')
case('scope-result-lifetime', source(SETUP + WAIT + 'scoped\n    spare: array(u8,4096)\nprint task_scope_result(scope,0) + task_scope_result(scope,1)'), '7\n7\n0\n0\n42\n')
case('scope-exact-result-type', USE + body('scope: task_scope(1)\ntask_scope_publish(scope,0,u8(42),0)'), reject=True)
case('scope-secret-result-refused', USE + body('scope: task_scope(1)\nsecret value: 42\ntask_scope_publish(scope,0,value,0)'), reject=True)
case('scope-not-cross-thread', USE + 'worker scope TaskScope:\n    return 0\n' + body('scope: task_scope(1)\nt: spawn(worker,scope)'), reject=True)

if __name__ == '__main__':
    raise SystemExit(v.main())
