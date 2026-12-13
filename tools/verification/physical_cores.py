#!/usr/bin/env python3
"""Require eight distinct cores in both process affinity and CPU capacity."""
import argparse
import json
import os
from pathlib import Path

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output", type=Path, required=True)
    a = ap.parse_args()
    affinity = sorted(os.sched_getaffinity(0))
    topology = {}
    for cpu in affinity:
        try:
            siblings = Path(f"/sys/devices/system/cpu/cpu{cpu}/topology/core_cpus_list").read_text().strip()
        except OSError:
            raise SystemExit("Linux could not attest physical core topology")
        if not siblings:
            raise SystemExit("Linux returned an empty core CPU list")
        topology[siblings] = topology.get(siblings, []) + [cpu]
    # Respect hierarchical cgroup v2 quotas, not only the leaf cpu.max.
    groups = Path("/proc/self/cgroup").read_text().splitlines()
    base = Path("/sys/fs/cgroup")
    relative = next((g.split(":", 2)[2] for g in groups if g.startswith("0::")), None)
    quotas = {}
    if relative is not None:
        path = base / relative.lstrip("/")
        for group in (path, *path.parents):
            if not group.is_relative_to(base):
                break
            quota = group / "cpu.max"
            if quota.is_file():
                limit, period = quota.read_text().split()
                if limit != "max":
                    quotas[str(quota)] = int(limit) / int(period)
    # Hosted vCPU counts cannot attest physical cores. The privileged runner
    # registration must also select a bare-metal eight-core machine.
    passed = relative is not None and len(topology) >= 8 and all(q >= 8 for q in quotas.values())
    result = dict(passed=passed, status="PASS" if passed else "BLOCKED",
                  requirement="At least eight physical cores; hosted virtual topology alone cannot attest physical hardware",
                  distinct_cores=len(topology), affinity=affinity,
                  cpu_siblings=topology, cgroup_v2=relative is not None, quotas=quotas)
    a.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))
    return 0 if passed else 1

if __name__ == "__main__":
    raise SystemExit(main())
