#!/usr/bin/env python3
"""Fresh build, launch and runtime baselines with independent output oracles."""

from __future__ import annotations

import argparse
from functools import lru_cache
import os
from pathlib import Path
import platform
import shutil
import sys
import tempfile

from common import ROOT, constrain, pins, report
from perf_measure import Measure, SEED, artifact, correct, file_id, orders, paired, sha, summary, tool

CASES = ("hello-compile", "self-compile", "startup", "fib", "lcg", "tak")
RUNS = 7
HELLO = ROOT / "tests/hello.sov"
HELLO_OUT = b"Hello from Sovren! Fully self-hosted!\n30\nz is big\nloop\nloop\nloop\n"
CORE = ROOT / "tools/fast/native_core.sov"
BACKEND = ROOT / "compilers/linux/compiler"
ASSEMBLER = ROOT / "sovren-assembler/sa"
MATCHED = ROOT / "tests/performance"
# Retain this measured miss as a historical noncomparable result. It does not
# satisfy the fresh same-work predicate, even when that predicate passes.
HISTORICAL = dict(source_revision="6f5b65d43d3713f647492df4d6cc827e6890d869",
                  value=15.3767, threshold=1.0, status="FAIL",
                  units="compiler self-build median / assembler self-build median",
                  comparable=False, workloads=["tools/fast/native_core.sov", "sovren-assembler/sa.asm"],
                  citation="2026-12-09 audit quantitative-limits.json and QUANTITATIVE_CEILINGS.md",
                  acceptance_role="retired by owner on 2026-12-14", release_blocker=False)


def output_for(case: str) -> bytes:
    """Arithmetic definitions independent of the Sovren and GCC binaries."""
    if case == "fib":
        a,b=0,1
        for _ in range(34):
            a,b=b,a+b
        result=a
    elif case == "tak":
        @lru_cache(maxsize=None)
        def tak(a,b,c):
            return c if a<=b else tak(tak(a-1,b,c),tak(b-1,c,a),tak(c-1,a,b))
        result=tak(24,16,8)
    elif case == "lcg":
        # Exponentiate the affine map over words modulo 2^64. This is a
        # logarithmic oracle rather than the timed program's linear loop.
        x=88172645463325252
        mul,add=6364136223846793005,1442695040888963407
        mask=(1<<64)-1
        count=200000000
        while count:
            if count&1:
                x=(mul*x+add)&mask
            mul,add=(mul*mul)&mask,(mul*add+add)&mask
            count>>=1
        result=x&2147483647
    else:
        raise ValueError(case)
    return f"{result}\n".encode()


def build(measure, argv, image, label, *, untimed_profile=False):
    if image.exists():
        raise ValueError(f"fresh build output already exists: {image}")
    trial=measure.execute(argv,label,observe_tree=untimed_profile)
    row=trial[0]
    row.update(artifact_preexisted=False, artifact_present=image.is_file())
    if not correct(trial) or not image.is_file():
        row["accepted_artifact"]=False
        if image.is_file():
            row["unaccepted_output"]=measure.keep(image,label+".unaccepted")
        return False
    try:
        row["artifact"] = dict(artifact(image), **{
            k:v for k,v in measure.keep(image,label+".elf").items() if k=="retained_file"})
        row["accepted_artifact"]=True
        return True
    except (OSError,ValueError) as e:
        row["artifact_error"]=repr(e)
        row["unaccepted_output"]=measure.keep(image,label+".unaccepted")
        row["accepted_artifact"]=False
        return False


def sample_compile(measure, label, source, compiler, *, assembler=False,
                   flags=(), expected_rc=0, expected_out=b"", self_probe=False,
                   observe_tree=False):
    d=measure.work("image-"+label)
    image=d/"image"
    args=([compiler,source,image] if assembler else [compiler,source,"-o",image,*flags])
    if not build(measure,args,image,label,untimed_profile=observe_tree):
        return None,None
    row=measure.samples[-1]
    if self_probe:
        witness=d/"hello"
        good=build(measure,[image,HELLO,"-o",witness],witness,label+"-hello")
        image=witness
    else:
        good=True
    if good:
        good=correct(measure.execute([image],label+"-check"),rc=expected_rc,out=expected_out)
    row["oracle_passed"]=good
    return row.get("wall_ns") if good else None, row["artifact"]


def latency(name, samples, threshold=None):
    row=dict(name=name,passed=False,unit="ms")
    if threshold is not None:
        row["threshold"]=threshold
    else:
        row["timing_role"]="diagnostic_only"
    if len(samples)==RUNS and all(v is not None for v in samples):
        row.update(summary(samples))
        row["value"]=row["median_ns"]/1_000_000
        row["passed"]=threshold is None or row["value"]<=threshold
    return row


def paired_row(name, samples, order, threshold=1.0):
    labels=list(samples)
    row=dict(name=name,passed=False,unit=f"{labels[0]}/{labels[1]}",
             sample_order=order,value=None)
    if threshold is None:
        row["timing_role"]="diagnostic_only"
    else:
        row["threshold"]=threshold
    if all(len(v)==len(order) and all(n is not None for n in v) for v in samples.values()):
        row.update(paired(*samples.values()))
        row["by_tool"]={k:summary(v) for k,v in samples.items()}
        row["value"]=row["ratio_of_medians"]
        # For a retired timing comparison, PASS means all builds, timings and
        # output oracles completed. The ratio remains diagnostic data only.
        row["passed"]=threshold is None or row["value"]<=threshold
    return row


def assembler_cases(measure, compiler, rows):
    for name,expected in (("exit7",7), ("sum",sum(range(5000))%256), ("calls",sum(range(64))%256)):
        tasks={"sovren":(MATCHED/(name+".sov"),compiler),
               "sa":(MATCHED/(name+".sa"),ASSEMBLER)}
        sample_order=orders(list(tasks),RUNS,SEED)
        ns={key:[] for key in tasks}
        images={key:[] for key in tasks}
        for idx,lanes in enumerate(sample_order):
            for lane in lanes:
                source,command=tasks[lane]
                elapsed,shape=sample_compile(measure,f"matched-{name}-{idx}-{lane}",source,command,
                                              assembler=lane=="sa",expected_rc=expected)
                ns[lane].append(elapsed);images[lane].append(shape)
        row = paired_row("matched-assembler-"+name,ns,sample_order,threshold=None)
        keys=("pie","explicit_nx_stack","relro","dynamic_interpreter","no_wx_segment")
        deployment={lane:({k:items[0][k] for k in keys} if items[0] else None)
                    for lane,items in images.items()}
        row.update(workload=name, oracle=dict(returncode=expected,stdout_hex="",stderr_hex=""),
                   inputs={lane:file_id(source) for lane,(source,_) in tasks.items()},
                   scope="same observable integer task; translator frontend and ELF protections differ",
                   deployment=deployment, release_deployment_parity_qualified=False,
                   identical_raw_output_within_each_lane=all(
                       all(items) and len({item["sha256"] for item in items})==1 for items in images.values()))
        row["passed"] &= row["identical_raw_output_within_each_lane"]
        rows.append(row)


def execute_case(case, measure, compiler, host_cc):
    rows=[]
    if not measure.helper_ok:
        return [dict(name="timing-launcher-build",passed=False)]
    if case in ("hello-compile","self-compile"):
        own=case=="self-compile"
        source,flags=(CORE,("--unsafe","--allow-fs")) if own else (HELLO,())
        ns=[]
        for i in range(RUNS):
            sample,_=sample_compile(measure,f"compile-{i}",source,compiler,flags=flags,
                                    expected_out=HELLO_OUT,self_probe=own)
            ns.append(sample)
        sample_compile(measure,"compile-rss-profile",source,compiler,flags=flags,
                       expected_out=HELLO_OUT,self_probe=own,observe_tree=True)
        rows.append(latency("self-compile-latency" if own else case,ns))
        if own:
            rate=dict(name="self-compile-throughput",passed=False,value=None,
                      unit="decimal source MB/s",timing_role="diagnostic_only",
                      raw_source_bytes=source.stat().st_size)
            if all(x is not None for x in ns):
                rate.update(summary(ns))
                rate["value"]=rate["raw_source_bytes"]*1000/rate["median_ns"]
                # Throughput remains visible as a diagnostic; complete output checks above govern.
                rate["passed"]=True
            rows.append(rate)
            assembler_cases(measure,compiler,rows)
        return rows

    if case=="startup":
        source=measure.scratch/"empty.sov"
        source.write_text("main:\n    return 0\n")
    else:
        source=ROOT/f"tests/exec/{case}.sov"
    programs={"sovren":measure.scratch/"sovren-program"}
    build_ok=build(measure,[compiler,source,"-o",programs["sovren"]],programs["sovren"],"build-sovren")
    oracle=b"" if case=="startup" else output_for(case)
    if case!="startup":
        twin=ROOT/f"tools/fast/twins/{case}.c"
        programs["gcc"]=measure.scratch/"reference-program"
        ref_ok=build(measure,[host_cc,"-O3",twin,"-o",programs["gcc"]],programs["gcc"],"build-gcc")
        build_ok &= ref_ok
    if not build_ok:
        return [dict(name=case,passed=False,value=None,reason="at least one translator did not return a fresh complete ELF")]
    ns={lane:[] for lane in programs}
    sample_order=orders(list(programs),RUNS,SEED)
    for i,lanes in enumerate(sample_order):
        for lane in lanes:
            triplet=measure.execute([programs[lane]],f"execute-{i}-{lane}")
            good=correct(triplet,out=oracle)
            triplet[0]["oracle_passed"]=good
            ns[lane].append(triplet[0].get("wall_ns") if good else None)
    for lane,program in programs.items():
        measure.execute([program],f"runtime-rss-profile-{lane}",observe_tree=True)
    if case=="startup":
        rows.append(latency(case,ns["sovren"],0.30))
    else:
        rows.append(dict(name=case+"-differential",passed=all(all(x is not None for x in v) for v in ns.values()),
                         expected_stdout_hex=oracle.hex(),reference_source=file_id(twin)))
        rows.append(paired_row(case,ns,sample_order))
    return rows


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--case",choices=CASES,required=True)
    ap.add_argument("--output",required=True,type=Path)
    ap.add_argument("--artifacts",type=Path,help="save raw binaries and every captured process stream in a new directory")
    ap.add_argument("--compiler",type=Path,default=ROOT/"compilers/linux/compiler")
    ap.add_argument("--cpu",type=int)
    a=ap.parse_args()
    if platform.system()!="Linux" or platform.machine()!="x86_64":
        ap.error("this measurement profile requires Linux x86-64")
    constrain()
    cpu=min(os.sched_getaffinity(0)) if a.cpu is None else a.cpu
    if cpu not in os.sched_getaffinity(0):
        ap.error("requested logical CPU is not available")
    os.sched_setaffinity(0,{cpu})
    before=pins()
    compiler=a.compiler.resolve(strict=True)
    host_cc=Path(shutil.which("cc")).resolve(strict=True)
    toolchain={"sovren":tool(compiler,["--version"]), "host_cc":tool(host_cc,["--version"]),
               "default_backend":file_id(BACKEND)}
    aux = {name:shutil.which(name) for name in ("as","ld","objdump")}
    for name,path in aux.items():
        if path:
            toolchain[name]=tool(Path(path),["--version"])
    if a.case=="self-compile":
        toolchain["sa"]=dict(tool(ASSEMBLER),version="locked assembler artifact; no version switch available")
    with tempfile.TemporaryDirectory(prefix="sov-perf-") as tmp:
        measure=Measure(Path(tmp),a.artifacts,host_cc)
        try:
            rows=execute_case(a.case,measure,compiler,host_cc)
        except (OSError,ValueError) as e:
            rows=[dict(name=a.case,passed=False,error=repr(e))]
        if sha(compiler)!=toolchain["sovren"]["sha256"]:
            rows.append(dict(name="compiler-input-drift",passed=False))
        return report("performance-"+a.case,rows,a.output,before,
                      execution_scope="Linux x86-64 on one logical CPU",
                      host=measure.host,tools=toolchain,launch_helper=measure.helper_build,
                      compiler_sha256=toolchain["sovren"]["sha256"],
                      cache_policy="fresh processes and output files per sample; empty private compiler cache dirs; OS page cache not flushed",
                      timing="wall clock includes fork/exec/wait; oracle and slow RSS profile outside timed accepted samples",
                      sample_order_seed=SEED,samples=RUNS,trace=measure.samples,
                      historical_unequal_assembler_gate=HISTORICAL if a.case=="self-compile" else None)


if __name__=="__main__":
    raise SystemExit(main())
