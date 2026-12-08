from pathlib import Path
import sys,tempfile,json,subprocess
r=Path('/root/sovren-fast');w=r/'work/completion-20261207/closeout';sys.path.insert(0,str(r/'tools/verification'))
from common import pins,constrain
constrain();before=pins()
from workload_population import qualify as workloads
from library_population import qualify as libraries
for name,fn in [('workload',workloads),('library',libraries)]:
 with tempfile.TemporaryDirectory(prefix='sov-promoted-population-') as td:
  rows,expected,metadata=fn(r/'compilers/linux/compiler','',Path(td))
  report=dict(rows=rows,total=expected,passed=sum(x['passed'] for x in rows),population=metadata,input_sha256=before,input_drift=before!=pins())
  (w/('promoted-'+name+'-population.json')).write_text(json.dumps(report,indent=2)+'\n')
  print(name,report['passed'],expected,metadata,flush=True)
for lane in ['x86','arm64']:
 cmd=[sys.executable,'tools/verification/library_surface.py','--lane',lane,'--output',str(w/('promoted-library-surface-'+lane+'.json'))]
 p=subprocess.run(cmd,cwd=r);print('SURFACE',lane,p.returncode,flush=True)
