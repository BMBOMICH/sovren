"""Give only CI's temporary fault injector the tracing privilege it needs.

PR_SET_DUMPABLE=0 remains enabled in production. Linux still requires
CAP_SYS_PTRACE for PEEKDATA/POKEDATA after that transition, including for a
TRACEME parent. Hosted verification provisions strace/gdb the same way.
"""
import os
from pathlib import Path
import subprocess


def qualify_fault_injector(path):
    if os.environ.get("GITHUB_ACTIONS") != "true":
        return {"scope": "calling host's existing ptrace permissions"}
    path = Path(path).resolve(strict=True)
    subprocess.run(["sudo", "-n", "setcap", "cap_sys_ptrace=ep", str(path)],
                   check=True, capture_output=True, timeout=15)
    observed = subprocess.check_output(["getcap", str(path)], text=True, timeout=15).strip()
    if not observed.endswith(" cap_sys_ptrace=ep"):
        raise RuntimeError("fault injector does not have the required tracing capability: " + observed)
    return {"scope": "temporary CI fault injector", "capabilities": "cap_sys_ptrace=ep"}
