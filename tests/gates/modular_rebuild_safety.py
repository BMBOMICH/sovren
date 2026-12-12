#!/usr/bin/env python3
"""Challenge modular rebuild chains and live publication with real ELF fixtures."""
import argparse
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools/fast'))
import rebuild as rb
from promotion import publish

FIXTURE = r'''#define _POSIX_C_SOURCE 200809L
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
int main(int argc, char **argv) {
    if (argc < 4 || strcmp(argv[2], "-o")) return 92;
    const char *mode = getenv("SOVREN_REBUILD_TEST_MODE");
    if (!mode) return 93;
    const char *out = argv[3];
    const char *name = strrchr(out, '/');
    int generation = 0;
    if (!name || sscanf(name + 1, "gen%d", &generation) != 1) return 94;
    if (!strcmp(mode, "first-fails") && generation == 1) return 7;
    if (generation == 2) {
        if (!strcmp(mode, "second-fails")) return 9;
        if (!strcmp(mode, "missing-output")) return 0;
        if (!strcmp(mode, "symlink")) return symlink("/dev/null", out) != 0;
        if (!strcmp(mode, "fifo")) return mkfifo(out, 0700) != 0;
    }
    int fd = open(out, O_WRONLY|O_CREAT|O_EXCL, 0700);
    if (fd < 0) return 95;
    if (generation == 2 && !strcmp(mode, "empty")) { close(fd); return 0; }
    if (generation == 2 && (!strcmp(mode,"partial-write") || !strcmp(mode,"short-success") || !strcmp(mode,"timeout"))) {
        if (write(fd, "partial", 7) != 7) return 96;
        close(fd);
        if (!strcmp(mode, "timeout")) { sleep(60); return 0; }
        return !strcmp(mode, "partial-write") ? 28 : 0;
    }
    int src = open("/proc/self/exe", O_RDONLY);
    if (src < 0) return 97;
    char buf[65536]; ssize_t n;
    while ((n = read(src, buf, sizeof buf)) > 0)
        if (write(fd, buf, (size_t)n) != n) return 98;
    if (n < 0) return 99;
    close(src);
    if (!strcmp(mode, "different")) {
        if (write(fd, &generation, sizeof generation) != sizeof generation) return 100;
    }
    if (generation == 2 && !strcmp(mode, "wrong-machine")) {
        unsigned char arm[2] = {183, 0};
        if (pwrite(fd, arm, sizeof arm, 18) != sizeof arm) return 101;
    }
    close(fd);
    if (generation == 2 && !strcmp(mode, "killed")) raise(SIGKILL);
    if (generation == 2 && !strcmp(mode, "leaked-child")) {
        pid_t child = fork();
        if (child < 0) return 102;
        if (!child) { sleep(60); _exit(0); }
    }
    return 0;
}
'''


def digest(data):
    return hashlib.sha256(data).hexdigest()


def snapshot(paths):
    return {str(p): (p.read_bytes().hex(), p.stat().st_mode & 0o777) if p.exists() else None for p in paths}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--artifacts', type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error('controls require assertions enabled')
    rows = []
    with tempfile.TemporaryDirectory(prefix='sov-modular-controls-') as directory:
        root = Path(directory)
        fixture_source, compiler = root / 'fixture.c', root / 'compiler'
        fixture_source.write_text(FIXTURE)
        command = ['gcc', '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror', str(fixture_source), '-o', str(compiler)]
        built = subprocess.run(command, capture_output=True, timeout=15)
        assert built.returncode == 0, built.stderr
        source = root / 'input.sov'
        source.write_text('synthetic compiler source\n')
        for mode in ('stable', 'first-fails', 'second-fails', 'missing-output', 'empty', 'different',
                     'partial-write', 'short-success', 'timeout', 'killed', 'leaked-child',
                     'symlink', 'fifo', 'wrong-machine'):
            before = snapshot([compiler, source])
            log = io.StringIO()
            failed = None
            try:
                with patch.dict(os.environ, SOVREN_REBUILD_TEST_MODE=mode), contextlib.redirect_stdout(log):
                    candidate = rb.chain('fixture', source, compiler, 62, root / mode, timeout=0.4)
            except (rb.BuildFailure, OSError) as error:
                failed = str(error)
            stable = mode == 'stable'
            correct = (failed is None if stable else failed is not None) and before == snapshot([compiler, source])
            if stable:
                correct = correct and candidate.read_bytes() == compiler.read_bytes() and len(list((root / mode).glob('gen*'))) == 2
            rows.append(dict(case='chain-'+mode, passed=bool(correct), error=failed, stdout=log.getvalue()))

        # A later ISA failure or index error cannot publish an earlier image.
        for phase in ('arm-fails', 'index-missing', 'complete-batch'):
            folder = root / phase
            folder.mkdir()
            x64, arm = folder / 'compiler-x64', folder / 'compiler-arm64'
            for path in (x64, arm):
                path.write_bytes(b'original ' + path.name.encode())
                path.chmod(0o755)
            index = folder / 'index.json'
            data = dict(schema=2, format='standalone-native-v1', images=[
                dict(host='linux-x64', executable=x64.name),
                dict(host='linux-arm64', executable=arm.name)])
            if phase == 'index-missing':
                data['images'].pop()
            index.write_text(json.dumps(data))
            a, b = folder / 'candidate-a', folder / 'candidate-b'
            a.write_bytes(b'new x64'); b.write_bytes(b'new arm')
            before = snapshot([x64, arm, index])
            failed = None
            effects = [a, rb.BuildFailure('injected later ISA failure')] if phase == 'arm-fails' else [a, b]
            try:
                with patch.object(rb, 'ROOT', folder), patch.object(rb, 'INDEX', index), \
                     patch.object(rb, 'backend', side_effect=lambda host: x64 if host == 'linux-x64' else arm), \
                     patch.object(rb, 'chain', side_effect=effects):
                    rb.rebuild(folder)
            except rb.BuildFailure as error:
                failed = str(error)
            if phase == 'complete-batch':
                good = failed is None and x64.read_bytes() == b'new x64' and arm.read_bytes() == b'new arm'
                updated = json.loads(index.read_text())
                good = good and all(row['sha256'] == digest((folder / row['executable']).read_bytes()) for row in updated['images'])
            else:
                good = failed is not None and before == snapshot([x64, arm, index])
            rows.append(dict(case=phase, passed=bool(good), error=failed))

        # Test live publication after the first rename, including a new file.
        for kind in ('rename-error','termination','new-file-error','duplicate','invalid-late-row','symlink-destination'):
            folder = root / kind; folder.mkdir()
            first, second = folder/'first', folder/'second'
            first.write_bytes(b'old first'); second.write_bytes(b'old second')
            first.chmod(0o715)
            if kind=='new-file-error': first.unlink()
            if kind=='symlink-destination': first.unlink(); first.symlink_to(second)
            before = snapshot([first,second])
            updates=[(first,b'new first',0o755),(second,b'new second',0o644)]
            if kind=='duplicate': updates[1]=(first,b'duplicate',0o644)
            if kind=='invalid-late-row': updates[1]=(second,b'',0o644)
            replace = os.replace
            counter = [0]
            def faulty_replace(src, dst):
                if Path(src).name=='new':
                    counter[0] += 1
                    if counter[0]==2:
                        if kind=='termination': raise SystemExit(143)
                        raise OSError('injected second rename failure')
                return replace(src,dst)
            caught=False
            try:
                if kind in ('rename-error','termination','new-file-error'):
                    with patch('promotion.os.replace',side_effect=faulty_replace): publish(updates)
                else:
                    publish(updates)
            except (OSError, ValueError, SystemExit):
                caught=True
            rows.append(dict(case=kind,passed=caught and before==snapshot([first,second])
                             and not list(folder.glob('.modular-rebuild-*'))))
        if args.artifacts:
            args.artifacts.mkdir(parents=True,exist_ok=False)
            shutil.copy2(compiler,args.artifacts/'fixture-compiler')
            shutil.copy2(fixture_source,args.artifacts/'fixture.c')
            for row in rows:
                (args.artifacts/(row['case']+'.json')).write_text(json.dumps(row,indent=2)+'\n')
        result=dict(kind='modular-rebuild-negative-controls',rows=rows,total=len(rows),
                    passed=sum(row['passed'] for row in rows),pass_all=bool(rows) and all(row['passed'] for row in rows),
                    fixture_source_sha256=digest(FIXTURE.encode()),fixture_compiler_sha256=digest(compiler.read_bytes()),
                    fixture_build=command,fixture_build_rc=built.returncode,
                    scope='Real Linux ELF synthetic compiler chains; synthetic late-core/index faults; live filesystem rollback')
        if args.output:
            args.output.parent.mkdir(parents=True,exist_ok=True)
            args.output.write_text(json.dumps(result,indent=2)+'\n')
        print(json.dumps({key:result[key] for key in ('kind','total','passed','pass_all')}))
        return 0 if result['pass_all'] else 1


if __name__=='__main__':
    raise SystemExit(main())
