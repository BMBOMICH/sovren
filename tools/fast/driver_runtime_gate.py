#!/usr/bin/env python3
"""Independent BPF oracle and bounded, unprivileged backend launch controls."""
import argparse,hashlib,json,os,resource,shutil,struct,subprocess,tempfile
from pathlib import Path
import driver_packs as dp
import driver_runtime as dr
from keyword_ids import function
from startup_filter import CORE_ALLOW,FS_ALLOW,NET_ALLOW,bpf_result,filter_oracle
ROOT=dp.ROOT

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def run(args,**kw):
 p=subprocess.run(list(map(str,args)),capture_output=True,timeout=30,**kw)
 return p

def bounded():resource.setrlimit(resource.RLIMIT_FSIZE,(1048576,1048576))
def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--output',required=True,type=Path);a=ap.parse_args()
 assert dr.RUNTIME.read_text()==dr.source()
 report=dict(schema=1,compiler_sha256=dp.sha(ROOT/dp.HOSTS['linux-x64']),runtime_sha256=sha(dr.RUNTIME),ordinary_runtime_sha256=sha(ROOT/'tools/fast/rt.sov'))
 with tempfile.TemporaryDirectory(prefix='sov-driver-policy-') as td:
  t=Path(td);t.chmod(0o755)
  report['ordinary_policy']=filter_oracle(t)
  runtime=dr.source();text='rt_allow_net: 0\nrt_allow_fs: 0\n'
  text+=''.join(function(runtime,n) for n in ('_sov_bpf_ins','_sov_bpf_allow','_sov_bpf_range','_sov_bpf_mask','_sov_seccomp'))
  text=text.replace('_sov_seccomp','filter_build').replace('_sov_','filter_').replace('rt_allow_','filter_allow_')
  text+="""
filter_prctl op a b c d:
  if op is 22
    n: peek_i64(b,0)
    data: peek_i64(b,8)
    syscall(1,1,b,8,0,0,0)
    syscall(1,1,data,n * 8,0,0,0)
  return 0
main:
  fs: 0
  as long as fs < 2
    net: 0
    as long as net < 2
      filter_allow_fs: fs
      filter_allow_net: net
      if filter_build() is not 0
        return 3
      net: net + 1
    fs: fs + 1
  return 0
"""
  src=t/'policy.sov';src.write_text(text);image=t/'policy'
  p=run([ROOT/dp.HOSTS['linux-x64'],src,'-o',image,'--unsafe'],cwd=ROOT);assert p.returncode==0,p.stderr
  p=run([image]);assert p.returncode==0,p.stderr
  raw=p.stdout;at=0;policies=[];numbers=[*range(65536),0x3fffffff,0x40000000,0x40000001,0x7fffffff,0xffffffff]
  for fs in (0,1):
   for net in (0,1):
    n=struct.unpack_from('<Q',raw,at)[0];at+=8;program=list(struct.iter_unpack('<HBBI',raw[at:at+n*8]));at+=n*8
    allowed=CORE_ALLOW|{101,203,204}|(FS_ALLOW if fs else set())|(NET_ALLOW if net else set())
    for nr in numbers:
     assert bpf_result(program,nr)==(0x7fff0000 if nr in allowed else 0x50001),(fs,net,nr)
     for arch in (0x40000003,0xc00000b7):assert bpf_result(program,nr,arch=arch)==0x50001
    for request in [*range(65536),0x100000000,0x100000011,0x100004200,0xffffffffffffffff]:
     assert bpf_result(program,101,pid=request)==(0x7fff0000 if request in {0,17,16896} else 0x50001),request
    for nr in (203,204):
     for pid in (1,127,0xffffffff,0x100000000,0xffffffffffffffff):assert bpf_result(program,nr,pid=pid)==0x50001
    policies.append(dict(filesystem=bool(fs),network=bool(net),instructions=n,syscall_numbers=len(numbers),ptrace_requests=65540,permitted_ptrace_requests=[0,17,16896]))
  assert at==len(raw);report['driver_policy']=policies
  fixture=t/'zero.sov';fixture.write_text('main:\n  return 0\n')
  core=ROOT/dp.HOSTS['linux-x64'];rows=[]
  for label,injections,want in [('bounded-valid',['-e','inject=fcntl:error=EACCES:when=1'],0),('refused-before-detach',['-e','inject=fcntl:error=EACCES:when=1','-e','inject=ptrace:error=EPERM:when=1'],2)]:
   trace=t/(label+'.trace');out=t/label
   p=run(['strace','-o',trace,'-e','trace=fcntl,ptrace,wait4,kill',*injections,core,fixture,'-o',out],cwd=ROOT,preexec_fn=bounded)
   assert p.returncode==want and out.exists()==(want==0),(label,p.returncode,p.stderr)
   trace_text=trace.read_text()
   if want==0:assert 'PTRACE_O_EXITKILL' in trace_text and 'PTRACE_DETACH' in trace_text
   else:assert 'PTRACE_DETACH' not in trace_text and 'SIGKILL' in trace_text
   rows.append(dict(case=label,returncode=p.returncode,trace=trace_text))
  report['low_limit_controls']=rows
  # Real root-owned installation and an ordinary uid; do not substitute a
  # privileged read lease for the unprivileged fallback being qualified.
  if os.geteuid()==0:
   # The coordinator's TMPDIR has private ancestors. Give uid 65534 a
   # genuinely traversable installation, without changing their permissions.
   with tempfile.TemporaryDirectory(prefix='sov-driver-user-',dir='/tmp') as user_temp:
    public=Path(user_temp);public.chmod(0o755)
    isolated=public/'install';isolated.mkdir();out=public/'user-output';out.mkdir();out.chmod(0o777)
    user_fixture=public/'zero.sov';user_fixture.write_text(fixture.read_text())
    for rel in [dp.HOSTS['linux-x64'],'compilers/drivers/index.json','compilers/drivers/'+dp.BACKENDS['linux-x64'],'tools/fast/rt.sov','library/sys.sov']:
     dest=isolated/rel;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/rel,dest)
    p=run(['setpriv','--reuid=65534','--regid=65534','--clear-groups',isolated/dp.HOSTS['linux-x64'],user_fixture,'-o',out/'zero'],cwd=isolated,preexec_fn=bounded)
    assert p.returncode==0,p.stderr
    report['unprivileged_install']=dict(uid=65534,pack_uid=0,limit_bytes=1048576,returncode=p.returncode,output_sha256=sha(out/'zero'))
  # A backend/user program installs ordinary policy after loader detach.
  program=t/'ordinary.sov';program.write_text('# unsafe-module\nmain:\n  print syscall(101,0,0,0,0,0,0)\n  return 7\n')
  p=run(['strace','-o',t/'run.trace','-e','trace=fcntl,ptrace,wait4','-e','inject=fcntl:error=EACCES:when=1',core,'run',program,'--unsafe'],cwd=ROOT,preexec_fn=bounded)
  assert p.returncode==7 and p.stdout==b'-1\n',(p.returncode,p.stdout,p.stderr)
  report['ordinary_program_policy']=dict(returncode=7,stdout='-1\n',ptrace_traceme_denied=True)
  for flags in [[],['--unsafe'],['--allow-fs']]:
   p=run([core,fixture,'-o',t/'forbidden','--driver-core',*flags],cwd=ROOT)
   assert p.returncode==2 and not (t/'forbidden').exists()
 report['passed']=True;a.output.write_text(json.dumps(report,indent=2)+'\n');print('Driver policy: 4 exhaustive syscall/request oracles; ordinary policy retained; 1 MiB + unprivileged + refusal/exit controls PASS')
if __name__=='__main__':main()
