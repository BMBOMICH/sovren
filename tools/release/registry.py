#!/usr/bin/env python3
"""Pin the complete library population to an existing Git commit and SHA-256."""
import argparse,hashlib,json,re,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def git(*args):return subprocess.check_output(["git",*args],cwd=ROOT)
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--check",action="store_true");a=p.parse_args()
    paths=sorted(s for s in git("ls-files","-z","--","library").decode().split("\0") if s.endswith(".sov"))
    commit=git("log","-1","--format=%H","--","library").decode().strip()
    if not re.fullmatch("[0-9a-f]{40}",commit):raise SystemExit("library commit is not a full Git commit")
    files={}
    for name in paths:
        data=(ROOT/name).read_bytes().replace(b"\r\n",b"\n")
        if data!=git("show",f"{commit}:{name}").replace(b"\r\n",b"\n"):
            raise SystemExit(f"commit library changes before pinning: {name}")
        files[name]={"sha256":hashlib.sha256(data).hexdigest(),"bytes":len(data),
                     "git_blob":git("rev-parse",f"{commit}:{name}").decode().strip()}
    registry=dict(schema=1,name="sovren-libraries",source=dict(kind="git",commit=commit,
                  repository=None,publication_status="remote repository not configured"),
                  algorithm="sha256",text_eol="lf",files=files)
    raw=(json.dumps(registry,sort_keys=True,indent=2)+"\n").encode();target=ROOT/"sovren-libraries/registry.json"
    if a.check:
        if not target.is_file() or target.read_bytes()!=raw:raise SystemExit("library registry is stale")
    else:target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
    print(f"{len(files)} files pinned to Git commit {commit}")
if __name__=="__main__":main()
