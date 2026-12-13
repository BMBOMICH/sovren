from pathlib import Path
import argparse,hashlib,json,os,subprocess,platform,time
R=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser();p.add_argument('--profile');p.add_argument('--output',type=Path);a=p.parse_args()
cc={'linux-x64':'compilers/linux/compiler','linux-arm64':'compilers/linux/arm64/compiler.arm64','macos-arm64':'compilers/apple/macos-arm64/compiler.macos','macos-x64':'compilers/apple/macos/compiler.macos','windows-x64':'compilers/windows/compiler.exe'}[a.profile]
rows=[]
for case,expected in [('count-oracle','196608\n'),('count-edge','2\n'),('count-negative',None)]:
 image=a.output.parent/(case+('.exe' if os.name=='nt' else ''))
 source=R/'.candidate/count-fixtures'/(case+'.sov')
 build=subprocess.run([str(R/cc),str(source),'-o',str(image)],cwd=R,capture_output=True,timeout=30)
 valid=build.returncode==0 and image.is_file();signature=True
 if valid and platform.system()=='Darwin':
  verify=subprocess.run(['codesign','--verify','--strict',str(image)],capture_output=True);signature=verify.returncode==0
 if valid:
  image.chmod(0o755);start=time.monotonic();q=subprocess.run([str(image)],cwd=R,capture_output=True,timeout=30)
  passed=(q.returncode==0 and q.stdout.decode()==expected and not q.stderr) if expected is not None else ((q.returncode==0 and q.stdout==b'32\n' and not q.stderr) if a.profile in ['linux-arm64','macos-arm64'] else (q.returncode in [-4,-5,78,0xc000001d] and not q.stdout and not q.stderr))
  row=dict(case=case,passed=passed and signature,source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),image_sha256=hashlib.sha256(image.read_bytes()).hexdigest(),rc=q.returncode,stdout=q.stdout.decode(errors='replace'),stderr=q.stderr.decode(errors='replace'),seconds=time.monotonic()-start,original_signature_verified=signature)
 else:row=dict(case=case,passed=False,build_rc=build.returncode,stderr=build.stderr.decode(errors='replace'))
 rows.append(row)
result=dict(profile=a.profile,rows=rows,passed=all(x['passed'] for x in rows),cases=196610)
a.output.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({'passed':result['passed'],'checks':len(rows)}));raise SystemExit(int(not result['passed']))
