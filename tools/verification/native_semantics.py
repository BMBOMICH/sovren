#!/usr/bin/env python3
"""Fresh dual-ISA regression cases for the full retained language contract."""
import argparse
from pathlib import Path
import signal
import tempfile
from common import ROOT, constrain, pins, report, run, sha
from case_batch import arguments, run_batch, native_arm64

def unsafe_body(text):
    return body("unsafe:\n" + "".join("    " + line + "\n" for line in text.splitlines()))

def body(text):
    return "main:\n" + "".join("    " + line + "\n" for line in text.splitlines())

CASES = []
def case(name, source, stdout="", *, reject=False, trap=False, rc=0, stderr=""):
    CASES.append(dict(name=name,source=source,stdout=stdout,reject=reject,trap=trap,rc=rc,stderr=stderr))

case("primitive-precedence",body("print 5 & 3 | 8 ^ 1\nprint 0 - 16 >>> 60\nprint 255 & 15 << 2\nprint 1 + 2 * 3 & 255"),"9\n15\n60\n7\n")
case("unsigned-shift-call","shift a b:\n    return a >>> b\n"+body("print shift(0 - 16,60)\nprint shift(0 - 1,63)"),"15\n1\n")
case("bit-count-composition",
     "trail x:\n    return 3 + ctz(x) / 8\n"
     "lead x:\n    return clz(x) * 2 + 1\n"
     "population x:\n    return 7 + popcount(x) * 3\n" +
     body("print trail(128)\nprint trail(256)\nprint lead(1)\n"
          "print lead(0)\nprint population(255)\nprint population(0)\n"
          "print 2 + ctz(0)\nprint 2 + clz(0)"),
     "3\n4\n127\n129\n31\n7\n66\n66\n")
case("absolute-and-swap",body("print iabs(0 - 7)\nprint iabs(7)\nprint bswap64(1)"),"7\n7\n72057594037927936\n")
case("absolute-overflow",body("x: 0 - 9223372036854775807 - 1\nprint iabs(x)"),trap=True)
case("absolute-float-reject",body("print iabs(1.5)"),reject=True)
case("swap-float-reject",body("print bswap64(1.5)"),reject=True)
case("absolute-text-reject",body('print iabs("hello")'),reject=True)
case("swap-text-reject",body('print bswap64("hello")'),reject=True)
case("absolute-unsafe-overflow",body("unsafe:\n    x: 0 - 9223372036854775807 - 1\n    print iabs(x)"),trap=True)
case("immutable-holds",body("immutable answer: 42\nprint answer\nprint answer"),"42\n42\n")
case("immutable-write",body("immutable answer: 42\nanswer: 9\nprint answer"),reject=True)
case("immutable-repeat-declaration",body("immutable answer: 42\nimmutable answer: 9"),reject=True)
case("forward-text",body("print greeting()")+"greeting:\n    return \"hello\"\n","hello\n")
case("forward-text-chain",body("print first()")+"first:\n    return second()\nsecond:\n    return \"hello\"\n","hello\n")
case("text-reinterpretation",unsafe_body('x: "hello"\nprint as text x'),"hello\n")
case("low-text-trap",unsafe_body("x: 65\nprint as text x"),trap=True)
case("low-text-return-trap","cast x:\n    unsafe:\n        return as text x\n"+unsafe_body("print cast(7)"),trap=True)
case("call-pointer","double n:\n    return n * 2\n"+unsafe_body("print cfunc(addr_of double,21,0,0,0,0,0)"),"42\n")
case("forward-address-root", "unused:\n    return 0\n"+unsafe_body("pointer: addr_of later\nprint cfunc(pointer,21,0,0,0,0,0)")+"later n:\n    return n * 2\n", "42\n")
case("forward-address-parentheses", "unused:\n    return 0\n"+unsafe_body("print cfunc(addr_of later,21,0,0,0,0,0)")+"later n:\n    return n * 2\n", "42\n")
case("exception-cross-call","fail x:\n    raise x\n    return 0\n"+body("try\n    print 1 + fail(42)\nexcept e\n    print e"),"42\n")
case("exception-arguments","fail:\n    raise 42\n    return 0\nadd a b c:\n    return a + b + c\n"+body("try\n    print add(1,fail(),3)\nexcept e\n    print e"),"42\n")
case("exception-recursive","fail n:\n    if n is 0\n        raise 42\n    return 1 + fail(n - 1)\n"+body("try\n    print fail(100)\nexcept e\n    print e"),"42\n")
case("exception-defer","note x:\n    print x\nfail:\n    defer note(7)\n    raise 42\n    return 0\n"+body("try\n    defer note(8)\n    fail()\nexcept e\n    print e"),"7\n8\n42\n")
case("exception-rethrow",body("try\n    try\n        raise 20\n    except e\n        raise e + 22\nexcept outer\n    print outer"),"42\n")
case("exception-second-catch",body("try\n    raise 1\nexcept a\n    print a\ntry\n    raise 42\nexcept b\n    print b"),"1\n42\n")
case("exception-normal-status",body("try\n    print 1\nexcept e\n    print 9\nreturn 37"),"1\n",rc=37)
case("exception-uncaught",body("raise 42"),rc=79,stderr="sovren: uncaught exception\n")
case("exception-return","answer:\n    try\n        return 42\n    except e\n        return e\n    return 0\n"+body("print answer()"),"42\n")
case("exception-loop-leave",body("repeat 2:\n    try\n        leave\n    except e\n        print 9\nprint 42"),"42\n")
case("exception-binding-scope",body("try\n    raise 42\nexcept e\n    print e\nprint e"),reject=True)
case("exception-missing-handler",body("try\n    print 1"),reject=True)
case("exception-missing-try",body("except e\n    print e"),reject=True)
case("exception-secret",body("secret value: 42\nraise value"),reject=True)
case("exception-deferred-throw","fail:\n    raise 42\n    return 0\n"+body("defer fail()"),reject=True)
case("retired-repeat",body("repeat 3 times\n    print 1"),reject=True)
case("retired-do",body("do forever\n    leave"),reject=True)
case("retired-print-repeat",body('print "x" 2 times'),reject=True)
case("retired-print-text-repeat",body('x: "x"\nprint x 2 times'),reject=True)
case("print-trailing-token",body('print "x" unexpected'),reject=True)
case("print-comment-and-parens",body('print ("hello") # 2 times\nprint "times"'),"hello\ntimes\n")

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lane",choices=("x86","arm64"),required=True)
    parser.add_argument("--output",type=Path,required=True)
    arguments(parser)
    args=parser.parse_args();constrain();before=pins()
    compiler=ROOT/("compilers/linux/compiler" if args.lane=="x86" else "compilers/linux/arm64/compiler.arm64")
    artifacts=args.artifacts or args.output.with_suffix('.artifacts')
    observations=run_batch(compiler=compiler,cases=[dict(case,execute=not case['reject']) for case in CASES],
                           lane=args.lane,kernel=args.arm64_kernel,evidence=artifacts)
    rows=[]
    runner=['Linux-ARM64-guest'] if args.lane=='arm64' and not native_arm64() else []
    for expected,captured in zip(CASES,observations):
        build,execution=captured['build'],captured['execute']
        if expected["reject"]:
            passed=build["rc"]==2 and "error:" in build["stderr"] and captured['image'] is None
        else:
            if expected["trap"]:
                passed=bool(execution and execution["rc"] in
                    (-signal.SIGILL,-signal.SIGTRAP,128+signal.SIGILL,128+signal.SIGTRAP)
                    and not execution["stdout"])
            else:
                passed=bool(execution and (execution["rc"],execution["stdout"],execution["stderr"]) ==
                            (expected["rc"],expected["stdout"],expected["stderr"]))
        rows.append(dict(name=expected["name"],passed=passed,expected={k:v for k,v in expected.items() if k!="source"},
                         source_sha256=sha(expected["source"].encode()),build=build,execute=execution))
    return report("native-semantics",rows,args.output,before,lane=args.lane,runner=runner,artifacts=str(artifacts),
                  execution_scope='Linux ARM64 guest under QEMU TCG; no native hardware claim' if runner else 'Native Linux '+args.lane)

if __name__=="__main__":raise SystemExit(main())
