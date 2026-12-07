#!/usr/bin/env python3
"""Exact atomic effect ordering, wrapping counters and checked overflow oracles."""
import argparse,hashlib,inspect,json,resource,struct,subprocess,tempfile
from pathlib import Path
import agent2_contention as owner
b=owner
R=Path(__file__).resolve().parents[2]
LO=-(1<<63);HI=(1<<63)-1

def boundaries(D,cc):
    host=b.C[:b.C.index('int main(')]+r'''#include <signal.h>
    static long *observed;
    static void trapped(int sig){write(1,observed,8);_exit(64);}
    int main(int argc,char**argv){if(argc!=5)return 2;sov=load(argv[1],strtol(argv[2],0,10));long cell=strtol(argv[4],0,10);observed=&cell;struct sigaction sa={.sa_handler=trapped};sigemptyset(&sa.sa_mask);sigaction(SIGILL,&sa,0);long result=sov(&cell,strtol(argv[3],0,10));long v[2]={cell,result};write(1,v,16);return 0;}
    '''
    (D/'boundary-host.c').write_text(host);subprocess.run(['gcc','-O3','-march=native','-pthread',D/'boundary-host.c','-o',D/'boundary-host'],check=True)
    LO=-(1<<63);HI=(1<<63)-1;MASK=(1<<64)-1
    cases=[('zero',0,1,False,False,False),('origin5',5,1,False,False,False),('index-exit',0,1,True,False,False),('stride2',0,2,False,False,False),('changing-bound',0,1,False,True,False),('checked-body',0,1,False,False,True)]
    rows=[];images=[]
    for name,origin,stride,index_exit,bound_change,extra in cases:
     source='main p n:\n    unsafe:\n        i: '+str(origin)+'\n        sum: 0\n        as long as i < n\n            sum: sum + atomic_add(p,1)\n'
     if extra:source+='            sum: sum + 1\n'
     source+='            i: i + '+str(stride)+'\n'
     if bound_change:source+='            n: n - 1\n'
     source+='        return sum'+(' + i' if index_exit else '')+'\n'
     image=D/('boundary-'+name);path=image.with_suffix('.sov');path.write_text(source);p=subprocess.run([cc,path,'-o',image],cwd=R,capture_output=True,timeout=30);assert not p.returncode,(name,p.returncode,p.stderr)
     at=b.entry(image.read_bytes());images.append(dict(name=name,source_sha256=hashlib.sha256(source.encode()).hexdigest(),image_sha256=hashlib.sha256(image.read_bytes()).hexdigest()))
     for n in [-10,-1,0,1,2,3,5,6,7,8,9,31,256,1000]:
      for initial in [LO,LO//2,-100,-1,0,1,100,HI//2,HI//2+1,HI-1,HI]:
       cell=initial;total=0;i=origin;bound=n;trap=False
       while i<bound:
        old=cell;cell=((cell+1+(1<<63))&MASK)-(1<<63);total+=old
        if not LO<=total<=HI:trap=True;break
        if extra:
         total+=1
         if not LO<=total<=HI:trap=True;break
        i+=stride
        if bound_change:bound-=1
       if index_exit and not trap:
        total+=i
        if not LO<=total<=HI:trap=True
       p=subprocess.run([D/'boundary-host',image,str(at),str(n),str(initial)],capture_output=True,timeout=5)
       want=struct.pack('<q',cell) if trap else struct.pack('<qq',cell,total)
       ok=(p.returncode,p.stdout,p.stderr)==(64 if trap else 0,want,b'')
       row=dict(case=name,n=n,initial=initial,trap=trap,counter_at_exit=cell,passed=ok,returncode=p.returncode,stdout_hex=p.stdout.hex());rows.append(row);assert ok,row
     print(name,'154 exact state/trap controls passed',flush=True)
    report=dict(passed=True,cases=len(rows),compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),images=images,rows=rows)
    print(len(rows),'exact state/trap controls passed');return report

def expressions(D,cc):
    host=D/"boundary-host"
    entry_source=inspect.getsource(owner.entry).replace(' and any(atomic_xadd64_at(data,j) for j in range(at,len(data)))','')
    ns={'struct':struct};exec(entry_source,ns);entry=ns['entry']
    def checked(v):
     if v<LO or v>HI:raise OverflowError
     return v
    def atomic(cell,delta):
     old=cell[0];cell[0]=((old+delta+(1<<63))&((1<<64)-1))-(1<<63);return old
    CASES={
     'delta-n':('sum: sum + atomic_add(p,n)',lambda c,n,i,s:checked(s+atomic(c,n))),
     'delta-i':('sum: sum + atomic_add(p,i)',lambda c,n,i,s:checked(s+atomic(c,i))),
     'delta-remaining':('sum: sum + atomic_add(p,n - i)',lambda c,n,i,s:checked(s+atomic(c,n-i))),
     'two-effects':('a: atomic_add(p,1)\nb: atomic_add(p,2)\nsum: sum + a\nsum: sum + b',None),
     'nested-effects':('sum: sum + atomic_add(p,atomic_add(p,1))',lambda c,n,i,s:checked(s+atomic(c,atomic(c,1)))),
     'old-snapshot':('old: sum\nsum: sum + atomic_add(p,1)\nsum: sum + old',None),
     'old-copy':('old: sum\ncopy: old\nsum: sum + atomic_add(p,1)\nsum: sum + copy',None),
     'old-derived':('old: sum\nsum: sum + atomic_add(p,1)\nlater: old + 1\nsum: sum + later',None),
     'live-arguments':('a: n + i\nb: n - i\nx: atomic_add(p,a)\ny: atomic_add(p,b)\nsum: sum + x\nsum: sum + y',None),
    }
    rows=[];sources={}
    for name,(body,model) in CASES.items():
     source='main p n:\n    unsafe:\n        i: 0\n        sum: 0\n        as long as i < n\n'+''.join('            '+line+'\n' for line in body.splitlines())+'            i: i + 1\n        return sum\n'
     sources[name]=source
    sources['outside-loop']='main p n:\n    unsafe:\n        return atomic_add(p,n)\n'
    sources['ordinary-shadow']='atomic_add a b:\n    return b + 7\nmain p n:\n    i: 0\n    sum: 0\n    as long as i < n\n        sum: sum + atomic_add(p,n)\n        i: i + 1\n    return sum\n'
    prefix,body=sources['ordinary-shadow'].split('main p n:\n',1)
    sources['ordinary-shadow']=prefix+'main p n:\n    unsafe:\n'+''.join('    '+line for line in body.splitlines(True))
    for name,source in sources.items():
     path=D/('expression-'+name+'.sov');out=path.with_suffix('');path.write_text(source)
     q=subprocess.run([cc,path,'-o',out],cwd=R,capture_output=True,timeout=30);assert q.returncode==0,(name,q.stderr)
     data=out.read_bytes();at=entry(data)
     xadds=sum(owner.atomic_xadd64_at(data,j)>0 for j in range(at,len(data)))
     assert (xadds==0 if name=='ordinary-shadow' else xadds>0),(name,xadds)
     for n in [-10,-1,0,1,2,3,4,5,7,8,15,100]:
      for initial in [LO,LO//2,-10,-1,0,1,10,HI//2,HI//2+1,HI-1,HI]:
       cell=[initial];s=0;trap=False
       try:
        if name=='outside-loop':s=atomic(cell,n)
        else:
         for i in range(max(n,0)):
          if name=='ordinary-shadow':s=checked(s+checked(n+7))
          elif name=='two-effects':
           a=atomic(cell,1);b=atomic(cell,2);s=checked(s+a);s=checked(s+b)
          elif name in ['old-snapshot','old-copy']:
           old=s;s=checked(s+atomic(cell,1));s=checked(s+old)
          elif name=='old-derived':
           old=s;s=checked(s+atomic(cell,1));later=checked(old+1);s=checked(s+later)
          elif name=='live-arguments':
           a=checked(n+i);b=checked(n-i);x=atomic(cell,a);y=atomic(cell,b);s=checked(s+x);s=checked(s+y)
          else:s=CASES[name][1](cell,n,i,s)
       except OverflowError:trap=True
       q=subprocess.run([host,out,str(at),str(n),str(initial)],capture_output=True,timeout=5)
       want=(64,struct.pack('<q',cell[0])) if trap else (0,struct.pack('<qq',cell[0],s))
       ok=(q.returncode,q.stdout)==want and not q.stderr
       row=dict(case=name,n=n,initial=initial,trap=trap,counter_at_exit=cell[0],passed=ok,returncode=q.returncode,stdout_hex=q.stdout.hex());rows.append(row);assert ok,row
     print(name,132,'state/trap controls passed; emitted atomic sites',xadds,flush=True)
    report=dict(passed=True,cases=len(rows),compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),sources_sha256={k:hashlib.sha256(v.encode()).hexdigest() for k,v in sources.items()},rows=rows)
    print(len(rows),'expression controls passed');return report

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--compiler',type=Path,default=R/'compilers/linux/compiler')
    ap.add_argument('--output',type=Path)
    a=ap.parse_args();cc=a.compiler.resolve()
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    with tempfile.TemporaryDirectory(prefix='sov-atomic-effects-') as td:
        d=Path(td);boundary=boundaries(d,cc);expression=expressions(d,cc)
    result=dict(passed=True,cases=boundary['cases']+expression['cases'],boundaries=boundary,expressions=expression)
    if a.output:a.output.write_text(json.dumps(result,indent=2)+'\n')
    print(result['cases'],'exact atomic state/trap cases passed')
if __name__=='__main__':main()
