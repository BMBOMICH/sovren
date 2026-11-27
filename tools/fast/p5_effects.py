#!/usr/bin/env python3
"""Fresh native exception/effect cases. Execute bounded shards under WSL lock."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import p5_values as v
v.CASES.clear()
v.GATE_SOURCE=Path(__file__)
v.GATE_SCOPE='Linux x86-64 native exceptions and deferred cleanup effects'
case=v.case
body=v.main_body
case('no-raise','main:\n    try\n        print 1\n    except e\n        print 9\n    print 2\n','1\n2\n')
case('local-raise','main:\n    try\n        raise 42\n        print 9\n    except e\n        print e\n    print 2\n','42\n2\n')
case('cross-call','fail x:\n    raise x\n    return 0\nmain:\n    try\n        print 1 + fail(42)\n    except e\n        print e\n','42\n')
case('nested','main:\n    try\n        try\n            raise 1\n        except a\n            print a\n        raise 2\n    except b\n        print b\n    print 7\n','1\n2\n7\n')
case('typed','main:\n    try\n        raise u8(42)\n    except e u8\n        print e\n','42\n')
case('typed-forward','main:\n    try\n        try\n            raise u8(42)\n        except e i64\n            print 99\n    except b u8\n        print b\n','42\n')
case('defers','note x:\n    print x\nfail:\n    defer note(7)\n    raise 42\n    return 0\nmain:\n    try\n        defer note(8)\n        fail()\n    except e\n        print e\n','7\n8\n42\n')
case('uncaught','main:\n    raise 42\n',rc=79)
case('throwing-defer','fail:\n    raise 42\n    return 0\nmain:\n    defer fail()\n',reject=True)

case('ordinary-status','main:\n    try\n        print 1\n    except e\n        print 9\n    return 37\n','1\n',rc=37)
case('nested-call-arguments','fail:\n    raise 42\n    return 0\nadd a b c:\n    return a + b + c\nmain:\n    try\n        print add(1,fail(),3)\n    except e\n        print e\n','42\n')
case('closure-throw','fail bias x:\n    raise bias + x\n    return 0\nmain:\n    f: closure(fail,20)\n    try\n        print 1 + f(22)\n    except e\n        print e\n','42\n')
case('recursive-unwind','fail n:\n    if n is 0\n        raise 42\n    return 1 + fail(n - 1)\nmain:\n    try\n        print fail(100)\n    except e\n        print e\n','42\n')
case('rethrow-explicit','main:\n    try\n        try\n            raise 20\n        except e\n            raise e + 22\n    except outer\n        print outer\n','42\n')
case('catch-binding-scope','main:\n    try\n        raise 42\n    except e\n        print e\n    print e\n',reject=True)
case('try-without-except','main:\n    try\n        print 1\n',reject=True)
case('except-without-try','main:\n    except e\n        print e\n',reject=True)
case('secret-raise','main:\n    secret value: 42\n    raise value\n',reject=True)
case('typed-float','main:\n    try\n        raise f32(1.5)\n    except value f32\n        print value is f32(1.5)\n','1\n')
case('scoped-sum','enum Fault:\n    Broken i64\n    Empty\nfail:\n    scoped\n        raise Broken(42)\n    return 0\nmain:\n    try\n        fail()\n    except fault Fault\n        match fault:\n            Broken value:\n                print value\n            Empty:\n                print 0\n','42\n')
case('defer-indirect-throw','fail:\n    raise 42\n    return 0\nwrapper:\n    f: fn(fail)\n    return f()\nmain:\n    defer wrapper()\n',reject=True)
case('return-from-try','calc:\n    try\n        return 42\n    except e\n        return e\n    return 0\nmain:\n    print calc()\n','42\n')
case('leave-from-try',body('repeat 2:\n    try\n        leave\n    except e\n        print 9\nprint 42'),'42\n')
case('second-raise-after-catch',body('try\n    raise 1\nexcept a\n    print a\ntry\n    raise 42\nexcept b\n    print b'),'1\n42\n')
case('status-clear-after-catch','okay:\n    return 42\nmain:\n    try\n        raise 1\n    except e\n        print e\n    print okay()\n','1\n42\n')

if __name__=='__main__':
    raise SystemExit(v.main())
