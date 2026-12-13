from pathlib import Path
import hashlib,json,os,platform,socket,subprocess,sys
R=Path(__file__).resolve().parents[1];out=R/'candidate-ci'
data=dict(platform=platform.platform(),machine=platform.machine(),hostname=socket.gethostname(),runner={k:os.environ.get(k) for k in ['RUNNER_NAME','RUNNER_OS','RUNNER_ARCH','GITHUB_RUN_ID','GITHUB_SHA']})
commands=([['lscpu','-J'],['lscpu','-e=CPU,CORE,SOCKET,NODE,ONLINE'],['uname','-a']] if sys.platform.startswith('linux') else [['sysctl','hw.model','hw.physicalcpu','hw.logicalcpu','machdep.cpu.features']] if sys.platform=='darwin' else [['powershell','-NoProfile','-Command','Get-CimInstance Win32_Processor | Select-Object Name,NumberOfCores,NumberOfLogicalProcessors | ConvertTo-Json']])
data['observations']=[]
for cmd in commands:
 p=subprocess.run(cmd,capture_output=True,text=True);data['observations'].append(dict(command=cmd,rc=p.returncode,stdout=p.stdout,stderr=p.stderr))
(out/'runner-environment.json').write_text(json.dumps(data,indent=2)+'\n')
