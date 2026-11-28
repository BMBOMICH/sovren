#!/usr/bin/env python3
"""Pin the complete library population to an existing Git commit and SHA-256."""
import argparse,hashlib,json,re,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def git(*args, **kwargs):return subprocess.check_output(["git",*args],cwd=ROOT, **kwargs)
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--check",action="store_true");a=p.parse_args()
    paths=sorted(s for s in git("ls-files","-z","--","library").decode().split("\0") if s.endswith(".sov"))
    commit=git("log","-1","--format=%H","--","library").decode().strip()
    if not re.fullmatch("[0-9a-f]{40}",commit):raise SystemExit("library commit is not a full Git commit")
    entries={}
    for entry in git("ls-tree","-r","-z",commit,"--","library").split(b"\0"):
        if entry:
            meta,name=entry.split(b"\t",1)
            entries[name.decode()]=meta.split()[2].decode()
    raw=git("cat-file","--batch",input=("\n".join(entries[n] for n in paths)+"\n").encode())
    committed={};offset=0
    for name in paths:
        end=raw.index(b"\n",offset);header=raw[offset:end].split();size=int(header[2])
        committed[name]=raw[end+1:end+1+size].replace(b"\r\n",b"\n")
        offset=end+size+2
    files={}
    for name in paths:
        data=(ROOT/name).read_bytes().replace(b"\r\n",b"\n")
        if data!=committed[name]:
            raise SystemExit(f"commit library changes before pinning: {name}")
        files[name]={"sha256":hashlib.sha256(data).hexdigest(),"bytes":len(data),
                     "git_blob":entries[name]}
    repository=git("remote","get-url","origin").decode().strip()
    if not re.fullmatch(r"https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:\.git)?",repository):
        raise SystemExit("registry requires a credential-free HTTPS repository identity")
    registry=dict(schema=1,name="sovren-libraries",source=dict(kind="git",commit=commit,
                  repository=repository,publication_status="commit-pinned local/CI bundle; no tag or release publication"),
                  algorithm="sha256",text_eol="lf",files=files)
    raw=(json.dumps(registry,sort_keys=True,indent=2)+"\n").encode();target=ROOT/"sovren-libraries/registry.json"
    if a.check:
        if not target.is_file() or target.read_bytes()!=raw:raise SystemExit("library registry is stale")
    else:target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
    print(f"{len(files)} files pinned to Git commit {commit}")
if __name__=="__main__":main()
