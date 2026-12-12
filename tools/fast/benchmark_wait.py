#!/usr/bin/env python3
"""Check blocking benchmark waits, deadlines, pipes and working directories."""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time

from loop_bench import wait_process
import roofline_audit


def main():
    for name in ('buf','aes128ecb','chacha20','sha256'):
        for warm in ((0,) if name=='buf' else (0,8)):
            sov,_,_=roofline_audit.sources(name,warm)
            assert 'syscall(228,1,ts,0,0,0,0)' in sov
            assert 'time_now_ns()' not in sov
    payload=b'byte-equal-result'
    assert roofline_audit.elapsed_payload((123).to_bytes(8,'little')+payload,124)==(123,payload)
    for data,wall in [(b'',1),((0).to_bytes(8,'little'),100),((101).to_bytes(8,'little'),100),((2**64-1).to_bytes(8,'little'),100)]:
        try:roofline_audit.elapsed_payload(data,wall)
        except AssertionError:pass
        else:raise AssertionError('invalid timing accepted')
    original = signal.getsignal(signal.SIGALRM)
    def marker(signum, frame):
        raise AssertionError('unexpected alarm')
    signal.signal(signal.SIGALRM, marker)
    try:
        p = wait_process([sys.executable, '-c',
            'import sys;sys.stdout.buffer.write(bytes(range(256))*4096);'
            'sys.stderr.buffer.write(b"error pipe"*8192)'])
        assert p.returncode == 0
        assert p.stdout == bytes(range(256))*4096
        assert p.stderr == b'error pipe'*8192
        p = wait_process([sys.executable, '-c',
            'import sys;print("partial");sys.exit(7)'])
        assert p.returncode == 7 and p.stdout == b'partial\n'
        with tempfile.TemporaryDirectory(prefix='sov-wait-') as td:
            p = wait_process([sys.executable, '-c',
                'import os;print(os.getcwd())'], cwd=td)
            assert p.returncode == 0 and Path(p.stdout.decode().strip()) == Path(td)
            previous = Path.cwd()
            try:
                os.chdir(td)
                p = roofline_audit.run([sys.executable, '-c',
                    'import os;print(os.getcwd())'])
            finally:
                os.chdir(previous)
            assert p.returncode == 0
            assert Path(p.stdout.decode().strip()) == roofline_audit.ROOT
        start = time.monotonic()
        try:
            wait_process([sys.executable, '-u', '-c',
                'import os,time;print(os.getpid());time.sleep(5)'], timeout=.1)
        except subprocess.TimeoutExpired as exc:
            pid = int(exc.output)
            try:
                os.waitpid(pid, os.WNOHANG)
            except ChildProcessError:
                pass
            else:
                raise AssertionError('timed-out child was not reaped')
        else:
            raise AssertionError('deadline was not enforced')
        assert time.monotonic() - start < 2
        assert signal.getsignal(signal.SIGALRM) is marker
        assert signal.getitimer(signal.ITIMER_REAL) == (0.0, 0.0)
    finally:
        signal.signal(signal.SIGALRM, original)
    print(json.dumps(dict(passed=True, binary_pipes=True, nonzero_exit=True,
        explicit_cwd=True, roofline_cwd=True, timeout_kills_and_reaps=True,
        alarm_handler_restored=True, monotonic_sources=True, invalid_timing_rejected=True)))


if __name__ == '__main__':
    main()
