"""Provenance and bounded commands for the dated master-plan row gates."""
import datetime
import hashlib
import json
import os
from pathlib import Path
import platform
import signal
import statistics
import subprocess
import time

ROOT = Path(__file__).resolve().parents[2]


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def command(args, *, cwd=ROOT, env=None, timeout=15):
    args = list(map(str, args))
    start = time.monotonic()
    try:
        process = subprocess.Popen(args, cwd=cwd, env=env, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, start_new_session=os.name != 'nt')
        try:
            out, err = process.communicate(timeout=timeout)
            rc = process.returncode
        except subprocess.TimeoutExpired:
            if os.name == 'nt':
                subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'], capture_output=True, timeout=5)
            else:
                os.killpg(process.pid, signal.SIGKILL)
            out, err = process.communicate(timeout=2)
            rc = 124
    except OSError as exc:
        out, err, rc = b'', str(exc).encode(), 125
    return dict(command=args, cwd=str(cwd), rc=rc, stdout=out.decode('utf-8', 'replace'),
                stderr=err.decode('utf-8', 'replace'), seconds=time.monotonic() - start)


def identity(lane):
    commit = command(['git', 'rev-parse', 'HEAD'])['stdout'].strip()
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    local = 'local-' + now.replace(':', '').replace('-', '').replace('+0000', 'Z') + '-' + commit[:12]
    return dict(schema=1, started_utc=now, commit=commit, lane=lane,
                run_id=os.environ.get('GITHUB_RUN_ID', local),
                run_attempt=os.environ.get('GITHUB_RUN_ATTEMPT', '1'),
                host=platform.platform(), architecture=platform.machine(),
                cpu_pin=sorted(os.sched_getaffinity(0)) if hasattr(os, 'sched_getaffinity') else 'not available',
                process_timeout_seconds=15)


def save(output, report):
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    report['artifact_path'] = str(output)
    output.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({k: report[k] for k in ('kind', 'run_id', 'passed') if k in report}), flush=True)
    return 0 if report.get('passed') else 1


def measurements(samples):
    return dict(sample_count=len(samples), samples_seconds=samples,
                median_seconds=statistics.median(samples) if samples else None)
