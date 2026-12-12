#!/usr/bin/env python3
"""Materialize every public task reachable from a standard module import.

This supplements import smoke execution. Taking each public task's address
requires its body and reachable callees to compile and resolve. It does not
claim runtime correctness of an API that the smoke program never calls.
"""
import argparse
import json
from pathlib import Path
import re
import tempfile
from common import ROOT, constrain, pins, report, run, sha
from library_classification import classification

def public_surface(path):
    library=(ROOT/"library").resolve()
    pending=[path.resolve()];seen=set();names={};ambiguous=set()
    while pending:
        current=pending.pop()
        if current in seen:continue
        if not current.is_relative_to(library) or not current.is_file():
            raise ValueError(f"missing or external library dependency: {current}")
        seen.add(current)
        for line in current.read_text().splitlines():
            # Only declarations at column zero are module exports/imports.
            if not line or line[0].isspace() or line.startswith("#"):continue
            imported=re.fullmatch(r"use\s+([\w/.-]+)\s*(?:#.*)?",line)
            if imported:
                pending.append(library/(imported[1]+".sov"));continue
            included=re.fullmatch(r'include\s+["\x27]?([^"\x27#\s]+)["\x27]?\s*(?:#.*)?',line)
            if included:
                pending.append(current.parent/included[1]);continue
            head=re.fullmatch(r"(?:(pub|private)\s+)?([A-Za-z_]\w*)([^:#]*):\s*(?:#.*)?",line)
            if not head or head[1]=="private" or head[2] in {"enum","struct","extern","mod","trait","interface"}:continue
            name=head[2]
            rel=current.relative_to(ROOT).as_posix()
            if name in names and names[name]!=rel:ambiguous.add(name)
            names[name]=rel
    if ambiguous:
        raise ValueError("ambiguous public tasks: "+", ".join(sorted(ambiguous)))
    return dict(sorted(names.items())),sorted(p.relative_to(ROOT).as_posix() for p in seen)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lane",choices=("x86","arm64"),required=True)
    parser.add_argument("--shard",default="1/1")
    parser.add_argument("--module",action="append")
    parser.add_argument("--output",required=True,type=Path)
    a=parser.parse_args();constrain();before=pins()
    files=sorted((ROOT/"library").glob("*.sov"))
    if a.module:
        names=set(a.module);files=[p for p in files if p.stem in names]
        if {p.stem for p in files}!=names:parser.error("unknown module")
    part,total=map(int,a.shard.split("/"))
    if not 1<=part<=total<=len(files):parser.error("invalid shard")
    files=files[len(files)*(part-1)//total:len(files)*part//total]
    from case_batch import native_arm64
    runner=[] if a.lane=="x86" or native_arm64() else ["qemu-aarch64"]
    cc=ROOT/("compilers/linux/compiler" if a.lane=="x86" else "compilers/linux/arm64/compiler.arm64")
    rows=[]
    with tempfile.TemporaryDirectory(prefix="sov-library-surface-") as td:
        source=Path(td)/"surface.sov";binary=Path(td)/"surface"
        for path in files:
            build=None;execute=None;error=None;api={};closure=[];source_hash=None
            try:
                api,closure=public_surface(path)
                category=classification(path.stem,"\n".join((ROOT/name).read_text() for name in closure))
                if category:
                    rows.append(dict(name=path.relative_to(ROOT).as_posix(),passed=category["valid"],
                                     classification=category,public_task_count=len(api),closure=closure,
                                     public_bodies_verified=False,scope="reviewed provider classification only; no API execution"))
                    continue
                text=f"use {path.stem}\nmain:\n    unsafe:\n"
                names=list(api)
                # Each helper owns at most 64 address roots, below the current
                # per-task reachability record limit. Read the landing pad to
                # prove every body was emitted and every address resolved.
                parts=[names[i:i+64] for i in range(0,len(names),64)]
                for i in range(len(parts)):
                    text+=f"        if qualification_part_{i}() is not 0\n            return 98\n"
                text+='        print 1\n'
                pad=4196274163 if a.lane=="x86" else 3573752927
                for i,names in enumerate(parts):
                    text+=f"qualification_part_{i}:\n    unsafe:\n"
                    for name in names:
                        text+=f"        pointer: addr_of {name}\n        if pointer < 4096\n            return 97\n        if peek_i32(pointer,0) is not {pad}\n            return 96\n"
                    text+='    return 0\n' 
                source.write_text(text);source_hash=sha(text.encode());binary.unlink(missing_ok=True)
                build=run([*runner,cc,source,"-o",binary])
                execute=run([*runner,binary]) if build["rc"]==0 and binary.is_file() else None
                passed=bool(execute and (execute["rc"],execute["stdout"],execute["stderr"])==(0,"1\n",""))
            except (OSError,ValueError) as failure:
                passed=False;error=str(failure)
            rows.append(dict(name=path.relative_to(ROOT).as_posix(),passed=passed,error=error,
                             source_sha256=source_hash,public_tasks=api,public_task_count=len(api),
                             closure=closure,build=build,execute=execute,public_bodies_verified=passed,classification=dict(category="standard library"),scope="public task bodies and fixups materialized; not API execution"))
    # Keep console output compact; complete public-name maps stay in JSON.
    return report("library-public-surface",rows,a.output,before,lane=a.lane,shard=a.shard)

if __name__=="__main__":raise SystemExit(main())
