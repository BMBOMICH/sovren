#!/usr/bin/env python3
"""Native counted/unconditional block contracts, with unchanged source on both ISAs."""
import argparse
from pathlib import Path
import signal
import tempfile
from common import ROOT,constrain,pins,report,run,sha

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lane",choices=("x86","arm64"),required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args();constrain();before=pins()
    cases=[
        ("count-once","count:\n    print 7\n    return 3\nmain:\n    i: 0\n    repeat count():\n        i: i + 1\n    print i\n","7\n3\n"),
        ("zero","main:\n    repeat 0:\n        print 99\n    print 42\n","42\n"),
        ("nested-leave","main:\n    total: 0\n    repeat 3:\n        forever:\n            total: total + 2\n            leave\n    print total\n","6\n"),
        ("return","answer:\n    repeat 3:\n        return 42\n    return 99\nmain:\n    print answer()\n","42\n"),
        ("stop","main:\n    forever:\n        print 42\n        stop\n    print 99\n","42\n"),
        ("defer","main:\n    i: 0\n    repeat 3:\n        defer print i\n        i: i + 1\n    print i\n","1\n2\n3\n3\n"),
        ("hidden-local-rehash","main:\n    total: 0\n    repeat 3:\n"+''.join(f"        loop_value_{i}: {i}\n" for i in range(96))+
         "        total: total + loop_value_95\n    repeat 2:\n        total: total + 1\n    print total\n","287\n"),
        ("negative","main:\n    repeat -1:\n        print 99\n","trap"),
        ("repeat-inline","main:\n    repeat 3: print 1\n","reject"),
        ("forever-inline","main:\n    forever: print 1\n","reject"),
        ("retired-repeat","main:\n    repeat 3 times\n        print 1\n","reject"),
        ("retired-do","main:\n    do:\n        leave\n","reject"),
        ("retired-print-times","main:\n    print 1 3 times\n","reject"),
        ("text-count","main:\n    repeat 'x':\n        print 1\n","reject"),
        ("float-count","main:\n    repeat 1.5:\n        print 1\n","reject"),
    ]
    import platform
    runner=[] if args.lane=="x86" or platform.machine().lower() in ("aarch64","arm64") else ["qemu-aarch64"]
    compiler=ROOT/("compilers/linux/compiler" if args.lane=="x86" else "compilers/linux/arm64/compiler.arm64")
    rows=[]
    with tempfile.TemporaryDirectory(prefix="sov-native-loops-") as td:
        source=Path(td)/"case.sov";image=Path(td)/"case"
        for name,text,expected in cases:
            source.write_text(text);image.unlink(missing_ok=True)
            build=run([*runner,compiler,source,"-o",image]);execution=None
            if expected=="reject":
                passed=build["rc"]==2 and bool(build["stderr"]) and not image.exists()
            else:
                execution=run([*runner,image]) if build["rc"]==0 and image.is_file() else None
                if expected=="trap":
                    passed=bool(execution and execution["rc"] in
                        (-signal.SIGTRAP,-signal.SIGILL,128+signal.SIGTRAP,128+signal.SIGILL) and not execution["stdout"])
                else:
                    passed=bool(execution and (execution["rc"],execution["stdout"],execution["stderr"])==(0,expected,""))
            rows.append(dict(name=name,passed=passed,expected=expected,source_sha256=sha(text.encode()),
                             build=build,execute=execution))
    return report("native-loops",rows,args.output,before,lane=args.lane,runner=runner)
if __name__=="__main__":raise SystemExit(main())
