#!/usr/bin/env python3
"""Fresh TCC/Sovren builds of matching defined arithmetic, with raw samples."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import platform
import re
import shutil
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"tools/verification"))
from common import constrain,pins,report
from perf_measure import Measure,SEED,correct,file_id,orders,paired,sha,summary,tool
from performance import BACKEND, CORE, HELLO_OUT, RUNS, build, sample_compile

SEEDS=(0,67,65535)
NAMES=("s","m","l")
HISTORICAL=dict(
    first_case="small output contracts differ",
    medium_and_large="Sovren traps on checked signed overflow; historical TCC signed wrap/shift differs",
    comparable=False, comparison_score=None,
    original_files=["s.c","s.sov","m.c","m.sov","l.c","l.sov"],
    original_benchmark_revision="6f5b65d43d3713f647492df4d6cc827e6890d869",
    zig=dict(version="0.17.1",failed_builds=7,timing_score=None,
             citation="2026-12-09 audit REPRODUCE.md and evidence/20261209_clean_audit/live-core-timings/result.json"))


def fixture(name,d):
    c_old=ROOT/f"tests/tccbench/{name}.c"
    sov_old=c_old.with_suffix(".sov")
    read_calls=re.compile(r"^\s*s(?:\s*\+=|\s*:\s*s\s*\+)\s*(?:bench_fn|f)(\d+)\(s,\s*(\d+)\)",re.M)
    calls=[tuple(map(int,p)) for p in read_calls.findall(c_old.read_text())]
    n=re.findall(r"^static long (?:bench_fn|f)(\d+)\(",c_old.read_text(),re.M)
    count=len(n)
    if (not calls or calls!=[tuple(map(int,p)) for p in read_calls.findall(sov_old.read_text())]
            or list(map(int,n))!=list(range(count))
            or any(not 0<=k<count or not 1<=b<=4096 for k,b in calls)):
        raise ValueError(f"retained fixture inventory changed: {name}")
    # Keep the exact historical function IDs and call graph/addends. Reduce
    # state to [0,65535] after each accepted step; every operation then fits
    # signed 64 bits in both languages, including the subtraction branch.
    c=["#include <stdio.h>"]
    sov=[]
    for k in range(count):
        c.append(f"""static long long f{k}(long long a,long long b) {{
  long long x=a*b+{k}, y=x^(a*8);
  if (y>{7*k}) y=y-b; else y=y+a;
  return y+x/4;
}}""")
        sov.append(f"""bench_fn{k} a b:
    x: a * b + {k}
    y: bxor(x, a * 8)
    if y > {7*k}
        y: y - b
    if not
        y: y + a
    return y + x / 4""")
    c.append("static long long score(long long s) {")
    sov.extend(("score initial:", "    s: initial"))
    for k,b in calls:
        c.append(f"  s=(s+f{k}(s,{b}))&65535;")
        sov.append(f"    s: band(s + bench_fn{k}(s, {b}), 65535)")
    c.extend(("  return s;\n}","int main(void) {"))
    sov.extend(("    return s","main:"))
    for seed in SEEDS:
        c.append(f'  printf("%lld\\n",score({seed}));')
        sov.append(f"    print score({seed})")
    c.append("  return 0;\n}")
    sov.append("    return 0")
    c_source=d/(name+".c")
    s_source=d/(name+".sov")
    c_source.write_text("\n".join(c)+"\n")
    s_source.write_text("\n".join(sov)+"\n")

    def expected(s):
        for k,b in calls:
            x=s*b+k
            y=x^(8*s)
            y=y-b if y>7*k else y+s
            s=(s+y+x//4)%65536
        return s

    oracle="".join(f"{expected(v)}\n" for v in SEEDS).encode()
    return c_source,s_source,oracle,dict(functions=count,call_ids=calls,seeds=SEEDS,
                                        retained_sources=[file_id(c_old),file_id(sov_old)],
                                        checked_domain="x >= 0; abs of arithmetic and additions < 2^32; division by 4",
                                        oracle_hex=oracle.hex())


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--compiler",type=Path,default=ROOT/"compilers/linux/compiler")
    ap.add_argument("--tcc",type=Path)
    ap.add_argument("--tcc-lib",type=Path,help="explicit TCC toolchain base directory (-B)")
    ap.add_argument("--zig",type=Path,help="optional benchmark-only Zig cc path")
    ap.add_argument("--output",type=Path)
    ap.add_argument("--artifacts",type=Path)
    ap.add_argument("--cpu",type=int)
    a=ap.parse_args()
    if platform.system()!="Linux" or platform.machine()!="x86_64":
        ap.error("this benchmark is Linux x86-64 only")
    constrain()
    cpu=min(os.sched_getaffinity(0)) if a.cpu is None else a.cpu
    if cpu not in os.sched_getaffinity(0):
        ap.error("requested logical CPU is not available")
    os.sched_setaffinity(0,{cpu})
    before=pins()
    compiler=a.compiler.resolve(strict=True)
    host_cc=Path(shutil.which("cc")).resolve(strict=True)
    old=ROOT/"tests/tccinst/bin/tcc"
    tcc=a.tcc or (old if old.is_file() else Path(shutil.which("tcc")) if shutil.which("tcc") else None)
    tools=dict(sovren=tool(compiler,["--version"]),host_cc=tool(host_cc,["--version"]),
               default_backend=file_id(BACKEND))
    if not tcc or not tcc.is_file() or not os.access(tcc,os.X_OK):
        return report("tccbench", [dict(name="tcc",status="BLOCKED",passed=False,timing_score=None,
                                         reason="pinned TCC was not supplied and no local TCC was found")],
                      a.output,before,tools=tools,historical=HISTORICAL)
    tcc=tcc.resolve()
    tools["tcc"]=tool(tcc,["-v"])
    flags=[]
    lib=a.tcc_lib or (ROOT/"tests/tccinst/lib/tcc" if tcc==old else None)
    if lib is not None:
        lib=lib.resolve(strict=True)
        flags=["-B"+str(lib)]
        tools["tcc"]["toolchain_base"]={str(p.relative_to(lib)):file_id(p)
                                         for p in sorted(lib.rglob("*")) if p.is_file()}
    if a.zig is not None:
        zig=a.zig.resolve(strict=True)
        tools["zig"]=tool(zig,["version"])
    else:
        zig=None
        tools["zig"]=dict(status="NOT_SELECTED",timing_score=None)
    rows=[]
    with tempfile.TemporaryDirectory(prefix="sov-tccbench-") as td:
        d=Path(td)
        measure=Measure(d,a.artifacts,host_cc)
        if not measure.helper_ok:
            return report("tccbench",[dict(name="timing-launcher",passed=False)],
                          a.output,before,build=measure.helper_build)
        for name in NAMES:
            c_source,s_source,want,args=fixture(name,d)
            command={"sovren":(compiler,s_source,[]), "tcc":(tcc,c_source,flags)}
            if zig is not None:
                command["zig"]=(zig,c_source,["cc","-O3"])
            sample_order=orders(list(command),RUNS,SEED)
            timed={lane:[] for lane in command}
            shapes={lane:[] for lane in command}
            for i,lanes in enumerate(sample_order):
                for lane in lanes:
                    exe,src,flags_used=command[lane]
                    label=f"{name}-{lane}-{i}"
                    image=measure.work("image-"+label)/"image"
                    if lane=="zig":
                        argv=[exe,*flags_used,src,"-o",image]
                    else:
                        argv=[exe,*flags_used,"-o",image,src] if lane=="tcc" else [exe,src,"-o",image]
                    built=build(measure,argv,image,label)
                    row=measure.samples[-1]
                    observed=bool(built and correct(measure.execute([image],label+"-check"),out=want))
                    row["oracle_passed"]=observed
                    timed[lane].append(row.get("wall_ns") if observed else None)
                    shapes[lane].append(row.get("artifact"))
            for lane in ("tcc","zig"):
                if lane not in command:
                    continue
                valid=lambda key: (len(timed[key])==RUNS and all(v is not None for v in timed[key])
                                   and len({p["sha256"] for p in shapes[key]})==1)
                score=paired(timed["sovren"],timed[lane]) if valid("sovren") and valid(lane) else None
                row=dict(name=f"{name}-matched-{lane}",passed=bool(score and score["ratio_of_medians"]<=1.0),
                         parity_limit=1.0, timing_score=score, sample_order=sample_order,
                         lanes={key:summary(timed[key]) if valid(key) else None for key in ("sovren",lane)},
                         source_inputs=dict(sovren=measure.keep(s_source,name+".sov"),
                                            c=measure.keep(c_source,name+".c")),
                         hardening_equivalence_claimed=False, **args)
                rows.append(row)
        # Keep the original five fresh self-builds and raw next-generation
        # equality control, separate from cross-language timing.
        samples=[]
        gen=None
        for i in range(5):
            ns,shape=sample_compile(measure,f"self-{i}",CORE,compiler,flags=("--unsafe","--allow-fs"),
                                    expected_out=HELLO_OUT,self_probe=True)
            samples.append(ns)
            if ns is not None:
                gen=Path(shape["path"])
        next_gen=d/"self-next"
        rebuilt=bool(gen and build(measure,[gen,CORE,"-o",next_gen,"--unsafe","--allow-fs"],next_gen,"next-self"))
        fixed=rebuilt and gen.read_bytes()==next_gen.read_bytes()
        valid_self=all(s is not None for s in samples)
        rows.append(dict(name="self-fixed-point",passed=bool(valid_self and fixed),fixed_point=bool(fixed),
                         timings=summary(samples) if valid_self else None,source=file_id(CORE)))
        if any(sha(Path(values["path"]))!=values["sha256"] for values in tools.values() if "path" in values):
            rows.append(dict(name="compiler-input-drift",passed=False))
        return report("tccbench",rows,a.output,before,tools=tools,host=measure.host,
                      trace=measure.samples,helper=measure.helper_build,historical=HISTORICAL,
                      policy="fresh executable output and isolated private tool caches per sample; OS page cache not flushed; timings exclude oracle execution")


if __name__=="__main__":
    raise SystemExit(main())
