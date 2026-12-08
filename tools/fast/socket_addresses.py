#!/usr/bin/env python3
"""IPv4 byte layout, temporary ownership, syscall failures and CAP_NET controls."""
import argparse, hashlib, json, socket, struct, subprocess, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
SOURCE = """use sock
main:
    unsafe:
        i: 0
        as long as i < 256
            a: sock_addr4(i,255 - i,i * 3,i * 7,30000 + i)
            if sys_write(1,a,16) is not 16
                return 2
            _sov_free(a)
            i: i + 1
        first: _sov_heap_alloc(16)
        _sov_free(first)
        fd: sock_listen(0)
        if fd < 0
            return 3
        sock_close(fd)
        check: _sov_heap_alloc(16)
        if check is not first
            return 4
        _sov_free(check)
        if sock_listen(BUSY) >= 0
            return 5
        check: _sov_heap_alloc(16)
        if check is not first
            return 6
        _sov_free(check)
        if sock_connect(127,0,0,1,REFUSED) >= 0
            return 7
        check: _sov_heap_alloc(16)
        if check is not first
            return 8
        _sov_free(check)
        cap_deny(CAP_NET)
        if sock_listen(0) >= 0 or sock_connect(127,0,0,1,REFUSED) >= 0
            return 9
        return 0
"""
def sha(data):
    return hashlib.sha256(data).hexdigest()
def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--compiler', type=Path, required=True)
    ap.add_argument('--runner', default='')
    ap.add_argument('--output', type=Path, required=True)
    a = ap.parse_args()
    compiler = a.compiler.resolve()
    with socket.socket() as busy, socket.socket() as refused, tempfile.TemporaryDirectory(prefix='sov-sock-') as td:
        busy.bind(('127.0.0.1', 0)); busy.listen()
        refused.bind(('127.0.0.1', 0))
        source = SOURCE.replace('BUSY', str(busy.getsockname()[1])).replace('REFUSED', str(refused.getsockname()[1]))
        root = Path(td); src = root / 'check.sov'; image = root / 'check'
        src.write_text(source)
        prefix = a.runner.split()
        build = [*prefix, str(compiler), str(src), '-o', str(image), '--allow-net']
        result = subprocess.run(build, cwd=ROOT, capture_output=True, timeout=30)
        if result.returncode:
            raise RuntimeError((result.returncode, result.stdout, result.stderr))
        command = [*prefix, str(image)]
        result = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=30)
        expected = b''.join(struct.pack('<H', 2) + struct.pack('>H', 30000+i) + bytes([i,255-i,i*3 & 255,i*7 & 255]) + bytes(8) for i in range(256))
        passed = result.returncode == 0 and result.stdout == expected and not result.stderr
        report = dict(passed=passed, compiler_sha256=sha(compiler.read_bytes()), library_sha256=sha((ROOT/'library/net/sock.sov').read_bytes()), source_template_sha256=sha(SOURCE.encode()), source_sha256=sha(source.encode()), image_sha256=sha(image.read_bytes()), build=build, command=command, returncode=result.returncode, stderr=result.stderr.decode(errors='replace'), expected_sha256=sha(expected), actual_sha256=sha(result.stdout), byte_layout_cases=256, checks=['ephemeral listen success and address reuse', 'bind failure and address reuse', 'connect refusal and address reuse', 'CAP_NET refusal for both entry points'])
        a.output.parent.mkdir(parents=True, exist_ok=True)
        a.output.write_text(json.dumps(report, indent=2)+'\n')
        print(json.dumps({k:report[k] for k in ('passed','returncode','byte_layout_cases','checks')}))
        return 0 if passed else 1
if __name__ == '__main__':
    raise SystemExit(main())
