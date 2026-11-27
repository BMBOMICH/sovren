#!/usr/bin/env python3
"""String concatenation copies: whole-byte oracle, self/partial aliases and long inputs."""
import argparse,hashlib,json,resource,subprocess,tempfile
from pathlib import Path
from fixture_source import unsafe_tasks
ROOT=Path(__file__).resolve().parents[2]
def run(cmd):return subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=ROOT,capture_output=True,timeout=18)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--arm64',action='store_true');ap.add_argument('--output');a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    cc=ROOT/('compilers/linux/arm64/compiler.arm64' if a.arm64 else a.compiler);prefix=['qemu-aarch64'] if a.arm64 else [];rows=[]
    with tempfile.TemporaryDirectory(prefix='sov-strcat-') as td:
        t=Path(td)
        def case(name,body,expected):
            src=t/(name+'.sov');src.write_text(unsafe_tasks('use string\nmain:\n'+(body.replace('syscall(1,1,','syscall(64,1,') if a.arm64 else body)));out=t/name
            p=run([*prefix,cc,src,'-o',out]);assert p.returncode==0,(name,'compile',p.returncode,p.stderr)
            p=run([*prefix,out]);assert p.returncode==0 and p.stdout==expected,(name,p.returncode,p.stdout[:100],p.stderr[:200])
            rows.append(dict(name=name,source_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),result_sha256=hashlib.sha256(expected).hexdigest(),result_bytes=len(expected),passed=True));print('ok',name,flush=True)
        case('literal-and-empty','    print str_cat("ab", "cd")\n    print str_cat("", "x")\n    print str_cat("y", "")\n',b'abcd\nx\ny\n')
        case('self-alias','    s: str_cat("abc", "def")\n    print str_cat(s,s)\n',b'abcdefabcdef\n')
        case('suffix-alias','    s: _sov_class_alloc(64)\n    _sov_mem_copy(s,"abcdef",7)\n    print str_cat(s,s + 2)\n',b'abcdefcdef\n')
        case('ahead-alias','    s: _sov_class_alloc(64)\n    _sov_mem_copy(s,"abc",4)\n    _sov_mem_copy(s + 5,"01234567890123456789",21)\n    print str_cat(s,s + 5)\n',b'abc01234567890123456789\n')
        case('nonlast-reallocation','    s: str_cat("hello", " world")\n    other: _sov_class_alloc(64)\n    poke_byte(other,0,0)\n    print str_cat(s,s + 6)\n',b'hello worldworld\n')
        count=20 if a.arm64 else 24
        case('materialized-doublings','    s: "a"\n    i: 0\n    as long as i < '+str(count)+'\n        s: str_cat(s,s)\n        i: i + 1\n    n: str_len(s)\n    sent: 0\n    as long as sent < n\n        got: syscall(1,1,s + sent,n - sent,0,0,0)\n        if got <= 0\n            return 1\n        sent: sent + got\n',b'a'*(2**count))
    result=dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),architecture='aarch64-qemu' if a.arm64 else 'x86-64-native',cases=rows,passed=True)
    if a.output:(ROOT/a.output).write_text(json.dumps(result,indent=2)+'\n')
if __name__=='__main__':main()
