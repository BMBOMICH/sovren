from pathlib import Path
import sys,subprocess,json
r=Path('/root/sovren-fast');w=r/'work/completion-20261207/closeout'
commands=[
 [sys.executable,'tools/verification/conformance.py','--compiler',r/'compilers/linux/compiler','--output',w/'promoted-conformance-x86.json'],
 [sys.executable,'tools/verification/conformance.py','--compiler',r/'compilers/linux/arm64/compiler.arm64','--runner','qemu-aarch64','--output',w/'promoted-conformance-arm64.json'],
 [sys.executable,'tools/verification/arm64_host.py','--case','bti','--output',w/'promoted-bti.json'],
 [sys.executable,'tools/fast/r14_upgrade_e2e.py','--output',w/'promoted-linux-upgrade.json']]
for cmd in commands:
 print('COMMAND',*map(str,cmd),flush=True)
 p=subprocess.run(list(map(str,cmd)),cwd=r);print('RESULT',p.returncode,flush=True)
