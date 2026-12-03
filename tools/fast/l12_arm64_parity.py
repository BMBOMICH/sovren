#!/usr/bin/env python3
"""Fresh x86-64/AArch64 contracts; ARM64 execution is QEMU qualification."""
import argparse,hashlib,json,os,struct,subprocess,sys,tempfile
from pathlib import Path
import p5_values as values
R=Path(__file__).resolve().parents[2]
ARM=R/'compilers/drivers/sovren-backend-arm64.pack';X86=R/'compilers/linux/compiler'
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def run(command,timeout=120):
 p=subprocess.run(list(map(str,command)),cwd=R,capture_output=True,timeout=timeout)
 assert p.returncode==0,(command,p.returncode,p.stdout.decode(errors='replace'),p.stderr.decode(errors='replace'))
 return p

def main():
 ap=argparse.ArgumentParser(description=__doc__)
 ap.add_argument('--section',choices=['all','exceptions','utf8','ffi','fixedpoint','cli'],default='all')
 ap.add_argument('--shard',default='1/1')
 a=ap.parse_args()
 assert struct.unpack_from('<H',ARM.read_bytes(),18)[0]==183
 assert struct.unpack_from('<H',X86.read_bytes(),18)[0]==62
 sections=[('exceptions','p5_effects.py',[]),('utf8','p5_values.py',sum((['--case',row[0]] for row in values.CASES if row[0].startswith('utf8-')),[])),('ffi','p5_ffi.py',[])]
 comparisons=[]
 with tempfile.TemporaryDirectory(prefix='sov-l12-',dir='/tmp') as temporary:
  d=Path(temporary)
  for section,script,options in sections:
   if a.section not in ('all',section):continue
   results=[]
   for arch in ['x86-64','arm64']:
    report=d/(section+'-'+arch+'.json')
    target=[] if arch=='x86-64' else ['--compiler',str(ARM),'--compiler-runner','qemu-aarch64','--runner','qemu-aarch64 -L /usr/aarch64-linux-gnu']
    p=run([sys.executable,'-B',R/'tools/fast'/script,*target,*options,'--shard',a.shard,'--timeout','15','--output',report])
    data=json.loads(report.read_text());assert data['pass_all'] and all(row['pass'] for row in data['cases'])
    assert data['compiler_sha256']==sha(X86 if arch=='x86-64' else ARM)
    results.append(data)
    print(arch+' '+section+': '+str(len(data['cases']))+' passed',flush=True)
   contract=lambda data:[(row['name'],row['expected_stdout_sha256'],row['expected_rc'],row['reject'],row['trap']) for row in data['cases']]
   assert contract(results[0])==contract(results[1]),section
   comparisons.append(dict(section=section,cases=len(results[0]['cases']),identical_contracts=True,x86_passed=True,arm64_qemu_passed=True))
  if a.section in ('all','fixedpoint'):
   # AArch64 seed -> gen1 -> gen2 must all match, with actual AArch64 images.
   previous=ARM
   for generation in [1,2]:
    output=d/('compiler-g'+str(generation))
    run(['qemu-aarch64',previous,R/'tools/fast/native_core_arm64.sov','-o',output,'--unsafe','--allow-fs'],30)
    assert output.read_bytes()==ARM.read_bytes(),'ARM64 compiler fixed point changed'
    previous=output
  if a.section in ('all','cli'):
   # Exercise the distributed front door and structured test runner's target.
   source=d/'parity_test.sov'
   source.write_text('main:\n    bytes: array(u8,2)\n    bytes[0]: u8(195)\n    bytes[1]: u8(169)\n    text: utf8(bytes)\n    try\n        raise text[0]\n    except value\n        print value\n')
   source.with_suffix('.test.json').write_text(json.dumps({'schema':1,'assertions':[{'stream':'stdout','equals':'233\n'}]}))
   image=d/'cli-arm64'
   run([sys.executable,'-B',R/'bin/sov.py','build',source,'--target','linux-arm64','-o',image])
   assert struct.unpack_from('<H',image.read_bytes(),18)[0]==183
   run([sys.executable,'-B',R/'bin/sov.py','test',source,'--target','linux-arm64','--json',d/'cli-test.json'])
   for cc,prefix in [(X86,[]),(ARM,['qemu-aarch64'])]:
    source.write_text('f value value:\n    return value\nmain:\n    print f(1,2)\n');out=d/'invalid';out.unlink(missing_ok=True)
    p=subprocess.run([*prefix,str(cc),str(source),'-o',str(out)],cwd=R,capture_output=True,timeout=10)
    assert p.returncode==2 and b'error:' in p.stderr and not out.exists(),'duplicate signature binding accepted'
 print(json.dumps(dict(passed=True,section=a.section,shard=a.shard,comparisons=comparisons,case_executions=2*sum(row['cases'] for row in comparisons),compiler_sha256={'x86-64':sha(X86),'arm64':sha(ARM)},runtime_sha256={'x86-64':sha(R/'tools/fast/rt.sov'),'arm64':sha(R/'tools/fast/rt_arm64.sov')},arm64_fixed_point_generations=3 if a.section in ('all','fixedpoint') else None,linux_arm64_cli=a.section in ('all','cli'),native_arm64_hardware=False,affinity=sorted(os.sched_getaffinity(0)))))
if __name__=='__main__':main()
