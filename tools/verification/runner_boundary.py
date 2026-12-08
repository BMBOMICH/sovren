"""Describe absent qualification runners without scoring them as passes."""
from pathlib import Path
import os
import platform
import shutil


def host():
    cpus = sorted(os.sched_getaffinity(0)) if hasattr(os, 'sched_getaffinity') else []
    physical = set()
    for cpu in cpus:
        base = Path(f'/sys/devices/system/cpu/cpu{cpu}/topology')
        try:
            physical.add(((base/'physical_package_id').read_text().strip(),
                          (base/'core_id').read_text().strip()))
        except OSError:
            pass
    text = Path('/proc/cpuinfo').read_text() if Path('/proc/cpuinfo').is_file() else ''
    fields = dict(line.split(':', 1) for line in text.splitlines() if ':' in line)
    fields = {k.strip():v.strip() for k,v in fields.items()}
    flags = fields.get('flags', '').split()
    return dict(system=platform.system(), machine=platform.machine(), kernel=platform.release(),
                cpu_model=fields.get('model name', platform.processor()),
                logical_cpus=len(cpus), physical_cores=len(physical) or None,
                cpu_ibt='ibt' in flags, cpu_shstk='user_shstk' in flags or 'shstk' in flags,
                tcc=shutil.which('tcc'),
                native_foreign_scope='Requires a current matching native OS/ISA runner; emulation is separate evidence')


def disposition(check_id, evidence, measured_passed, runner):
    """Only concrete, absent prerequisites can explain a nonpassing row.

    Raw process results and all other failures remain in the sweep. A blocked
    row never satisfies release acceptance and never changes a timing ceiling.
    """
    if check_id == 'acceptance-cfi-hardware':
        if runner['machine'] == 'x86_64' and not runner['cpu_ibt']:
            return 'BLOCKED', (runner['cpu_model'] + ': CPUID IBT unavailable; native CET acceptance '
                               'requires CET-capable hardware and an enforcing kernel. Emulated faults do not qualify native hardware.')
    if not measured_passed and check_id in ('scale-phase3-jobs', 'scale-phase3-jobs8'):
        if runner['physical_cores'] is not None and runner['physical_cores'] < 8:
            return 'BLOCKED', (f"{runner['physical_cores']} physical cores / {runner['logical_cpus']} logical CPUs; "
                               'requires the specified eight-physical-core runner for 3.5x scaling qualification. '
                               'Raw timing misses and worker correctness remain recorded.')
    if check_id == 'acceptance-domain-inventory' and evidence:
        blocked = []
        for row in evidence.get('rows', []):
            if row.get('passed') is False and 'contention' in row.get('name', ''):
                if runner['physical_cores'] is not None and runner['physical_cores'] < 8:
                    row['status'] = 'BLOCKED'
                    row['runner_note'] = (f"{runner['physical_cores']} physical cores / {runner['logical_cpus']} logical CPUs; "
                                          'requires the specified eight-physical-core runner for this contention ceiling; raw ratio retained.')
                    blocked.append(row['name'])
            elif row.get('passed') is False:
                row['status'] = 'FAIL'
        if not measured_passed and blocked:
            remaining = [r['name'] for r in evidence.get('rows', [])
                         if r.get('passed') is False and r.get('status') != 'BLOCKED']
            if not remaining:
                return 'BLOCKED', (f"{runner['physical_cores']} physical cores / {runner['logical_cpus']} logical CPUs; "
                                   'all failed contention ceilings require the specified eight-physical-core runner.')
            return 'FAIL', ('Some domain predicates are BLOCKED for eight-physical-core contention '
                            f'({", ".join(blocked)}); remaining failed predicates: {", ".join(remaining)}')
    return ('PASS' if measured_passed else 'FAIL'), None
