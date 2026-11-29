#!/usr/bin/env python3
"""Pin library sources to a separate published Git tree; checking is offline.

Fetch the publication commit before checking if it is not in the local object
database. No build/result cache is created.
"""
import argparse,hashlib,json,re,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def git(*args, **kwargs):return subprocess.check_output(["git",*args],cwd=ROOT, **kwargs)
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--check",action="store_true")
    p.add_argument("--repository",help="credential-free HTTPS sovren-libraries repository")
    p.add_argument("--commit",help="full existing library publication commit");a=p.parse_args()
    target=ROOT/"library/registry.json"
    previous=json.loads(target.read_bytes()) if target.is_file() else {}
    source=previous.get("source",{}).copy()
    if bool(a.repository)!=bool(a.commit):p.error("--repository and --commit are required together")
    if a.repository:
        source=dict(kind="git",repository=a.repository,commit=a.commit,
                    publication_status="separate Git repository; release artifacts require integrated acceptance")
    repository,commit=source.get("repository",""),source.get("commit","")
    if not re.fullmatch(r"https://github\.com/[A-Za-z0-9_.-]+/sovren-libraries(?:\.git)?",repository):
        raise SystemExit("registry requires a separate credential-free HTTPS sovren-libraries repository")
    if not re.fullmatch("[0-9a-f]{40}",commit):raise SystemExit("library commit must be a full Git commit")
    paths=sorted(s for s in git("ls-files","-z","--","library").decode().split("\0") if s.endswith(".sov"))
    probe=subprocess.run(["git","cat-file","-e",commit+"^{commit}"],cwd=ROOT,capture_output=True)
    if probe.returncode:raise SystemExit("library publication commit unavailable locally; fetch "+repository+" "+commit)
    entries={}
    for entry in git("ls-tree","-r","-z",commit,"--","library").split(b"\0"):
        if entry:
            meta,name=entry.split(b"\t",1)
            if name.decode().endswith(".sov"):
                if meta.split()[0]!=b"100644":raise SystemExit("library tree must contain regular sources: "+name.decode())
                entries[name.decode()]=meta.split()[2].decode()
    if set(entries)!=set(paths):raise SystemExit("published and installed library source inventories differ")
    raw=git("cat-file","--batch",input=("\n".join(entries[n] for n in paths)+"\n").encode())
    committed={};offset=0
    for name in paths:
        end=raw.index(b"\n",offset);header=raw[offset:end].split()
        if len(header)!=3 or header[1]!=b"blob":raise SystemExit("missing published Git blob: "+name)
        size=int(header[2]);committed[name]=raw[end+1:end+1+size]
        offset=end+size+2
    files={}
    for name in paths:
        data=(ROOT/name).read_bytes().replace(b"\r\n",b"\n")
        if data!=committed[name]:
            raise SystemExit(f"publish library changes before pinning: {name}")
        files[name]={"sha256":hashlib.sha256(data).hexdigest(),"bytes":len(data),
                     "git_blob":entries[name]}
    registry=dict(schema=1,name="sovren-libraries",source=source,
                  algorithm="sha256",text_eol="lf",files=files)
    raw=(json.dumps(registry,sort_keys=True,indent=2)+"\n").encode()
    if a.check:
        if not target.is_file() or target.read_bytes().replace(b"\r\n",b"\n")!=raw:raise SystemExit("library registry is stale")
    else:target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
    print(f"{len(files)} SHA-256 and Git blob pins at {repository} commit {commit}")
if __name__=="__main__":main()
