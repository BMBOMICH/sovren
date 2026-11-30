#!/usr/bin/env python3
"""Execute real LP64 BLAS/LAPACK, SQLite and temporary PostgreSQL controls.

This gate requires the named system libraries and PostgreSQL server tools.
Pass --compiler-flag=--allow-net to grant the real database socket capability.
It builds only a small correctly typed libpq cleanup adapter, never a stand-in
for the vendor libraries. All programs, adapters and database files are fresh
temporary inputs. Missing dependencies fail rather than becoming skipped PASS.
"""
import argparse
import hashlib
import json
import os
import platform
from pathlib import Path
import pwd
import shlex
import subprocess
import sys
import struct
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import p5_values as v

v.CASES.clear()
v.GATE_SOURCE = Path(__file__)
v.GATE_SCOPE = 'Linux x86-64 LP64 BLAS/LAPACK, SQLite and real PostgreSQL/libpq'
case, body = v.case, v.main_body


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def checked(command, **kwargs):
    result = subprocess.run(list(map(str, command)), capture_output=True,
                            text=True, timeout=60, **kwargs)
    if result.returncode:
        raise RuntimeError(f'{command!r}: {result.returncode}\n{result.stdout}{result.stderr}')
    return result


def imported(module, code):
    return 'use ffi/' + module + '\n' + body(code)


def native(module, code):
    return imported(module, 'unsafe:\n' + '\n'.join('    ' + line for line in code.splitlines()))


def controls(dsn):
    arrays = 'a: array(f64,3)\nb: array(f64,3)\na[0]: f64(1)\na[1]: f64(2)\na[2]: f64(3)\nb[0]: f64(5)\nb[1]: f64(5)\nb[2]: f64(9)\n'
    case('BLAS-dot', native('blas', arrays + 'print blas_dot(a,b) is f64(42)'), '1\n')
    case('BLAS-norm', native('blas', 'a: array(f64,2)\na[0]: f64(3)\na[1]: f64(4)\nprint blas_norm2(a) is f64(5)'), '1\n')
    case('BLAS-empty', native('blas', 'a: array(f64,0)\nprint blas_dot(a,a) is f64(0)'), '1\n')
    case('BLAS-length-refusal', native('blas', 'try\n    a: blas_dot(array(f64,1),array(f64,2))\nexcept e\n    print e'), '1101\n')
    case('BLAS-no-coercion', native('blas', 'print blas_norm2(array(i64,2))'), reject=True)
    case('BLAS-raw-needs-unsafe', imported('blas', 'print cblas_dnrm2(i32(0),0,i32(1))'), reject=True)

    case('BLAS-wrapper-needs-unsafe', imported('blas', 'print blas_norm2(array(f64,0))'), reject=True)

    matrix = 'a: array(f64,4)\na[0]: f64(4)\na[1]: f64(12)\na[2]: f64(12)\na[3]: f64(37)\n'
    case('LAPACK-Cholesky', native('lapack', matrix + 'print lapack_cholesky_lower(a,2)\nprint a[0] is f64(2)\nprint a[2] is f64(6)\nprint a[3] is f64(1)'), '0\n1\n1\n1\n')
    case('LAPACK-nonpositive-info', native('lapack', matrix + 'a[3]: f64(35)\nprint lapack_cholesky_lower(a,2)'), '2\n')
    case('LAPACK-dimension-refusal', native('lapack', 'try\n    info: lapack_cholesky_lower(array(f64,3),2)\nexcept e\n    print e'), '1104\n')
    case('LAPACK-order-refusal', native('lapack', 'try\n    info: lapack_cholesky_lower(array(f64,0),0)\nexcept e\n    print e'), '1103\n')

    case('LAPACK-wrapper-needs-unsafe', imported('lapack', 'print lapack_cholesky_lower(array(f64,1),1)'), reject=True)

    opened = 'filename: ":memory:"\ndb: 0\nstmt: 0\nunsafe:\n    print sqlite3_open_v2(as ptr filename,addr_of db,i32(6),0)\n'
    query = 'sql: "SELECT 40 + 2"\nunsafe:\n    print sqlite3_prepare_v2(db,as ptr sql,i32(-1),addr_of stmt,0)\n    print sqlite3_step(stmt)\n    print sqlite3_column_int64(stmt,i32(0))\n    print sqlite3_finalize(stmt)\n    print sqlite3_close_v2(db)'
    case('SQLite-query', imported('sqlite', opened + query), '0\n0\n100\n42\n0\n0\n')
    query = 'sql: "SELECT ?1 + ?2, ?3"\nunsafe:\n    print sqlite3_prepare_v2(db,as ptr sql,i32(-1),addr_of stmt,0)\n    print sqlite3_bind_int64(stmt,i32(1),20)\n    print sqlite3_bind_int64(stmt,i32(2),22)\n    print sqlite3_bind_null(stmt,i32(3))\n    print sqlite3_step(stmt)\n    print sqlite3_column_int64(stmt,i32(0))\n    print sqlite3_column_type(stmt,i32(1))\n    print sqlite3_reset(stmt)\n    print sqlite3_step(stmt)\n    print sqlite3_column_int64(stmt,i32(0))\n    print sqlite3_finalize(stmt)\n    print sqlite3_close_v2(db)'
    case('SQLite-parameters-reset-null', imported('sqlite', opened + query), '0\n0\n0\n0\n0\n100\n42\n5\n0\n100\n42\n0\n0\n')
    query = 'sql: "SELECT missing_column"\nunsafe:\n    print sqlite3_prepare_v2(db,as ptr sql,i32(-1),addr_of stmt,0)\n    print stmt\n    print sqlite3_close_v2(db)'
    case('SQLite-query-error', imported('sqlite', opened + query), '0\n1\n0\n0\n')
    query = 'sql: "SELECT ?1"\nunsafe:\n    print sqlite3_prepare_v2(db,as ptr sql,i32(-1),addr_of stmt,0)\n    print sqlite3_bind_double(stmt,i32(1),f64(42.5))\n    print sqlite3_step(stmt)\n    print sqlite3_column_double(stmt,i32(0)) is f64(42.5)\n    print sqlite3_finalize(stmt)\n    print sqlite3_close_v2(db)'
    case('SQLite-double', imported('sqlite', opened + query), '0\n0\n0\n100\n1\n0\n0\n')
    case('SQLite-needs-unsafe', imported('sqlite', 'print sqlite3_libversion_number()'), reject=True)

    opened = 'conninfo: ' + json.dumps(dsn) + '\nunsafe:\n    db: PQconnectdb(as ptr conninfo)\n    print PQstatus(db)\n    if PQstatus(db) is not i32(0)\n        message: PQerrorMessage(db)\n        print as text message\n        sov_pq_finish(db)\n        return 0\n'
    query = '    sql: "SELECT 40 + 2 AS answer, NULL::text"\n    result: PQexec(db,as ptr sql)\n    print PQresultStatus(result)\n    print PQntuples(result)\n    print PQnfields(result)\n    value: PQgetvalue(result,i32(0),i32(0))\n    print as text value\n    print PQgetlength(result,i32(0),i32(0))\n    print PQgetisnull(result,i32(0),i32(1))\n    print sov_pq_clear(result)\n    print sov_pq_finish(db)'
    case('PostgreSQL-query-null-cleanup', imported('postgres', opened + query), '0\n2\n1\n2\n42\n2\n1\n0\n0\n')
    query = '    sql: "SELECT missing_column"\n    result: PQexec(db,as ptr sql)\n    print PQresultStatus(result)\n    print sov_pq_clear(result)\n    print sov_pq_finish(db)'
    case('PostgreSQL-query-error', imported('postgres', opened + query), '0\n7\n0\n0\n')
    case('PostgreSQL-null-cleanup', imported('postgres', 'unsafe:\n    print sov_pq_clear(0)\n    print sov_pq_finish(0)'), '-1\n-1\n')
    case('PostgreSQL-needs-unsafe', imported('postgres', 'print PQlibVersion()'), reject=True)


def main():
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('--vendor-arch', choices=('x86_64', 'aarch64'), default='x86_64')
    parser.add_argument('--vendor-libdir', type=Path)
    parser.add_argument('--cc', default=os.environ.get('CC', 'cc'))
    args, remaining = parser.parse_known_args()
    sys.argv = [sys.argv[0], *remaining]
    if '--output' not in sys.argv:
        raise SystemExit('--output is required for dependency provenance')
    report = Path(sys.argv[sys.argv.index('--output') + 1])
    emulated = args.vendor_arch == 'aarch64'
    has_runner = '--runner' in sys.argv and '--compiler-runner' in sys.argv
    if emulated and (not has_runner or not args.vendor_libdir):
        raise SystemExit('aarch64 requires explicit compiler/target runners and real --vendor-libdir')
    if not emulated and ('--runner' in sys.argv or '--compiler-runner' in sys.argv):
        raise SystemExit('x86_64 vendor libraries require native execution')
    machine = 183 if emulated else 62
    vendor_dir = args.vendor_libdir.resolve(strict=True) if args.vendor_libdir else None
    def elf_machine(path):
        data = Path(path).read_bytes()
        if data[:6] != b'\x7fELF\x02\x01':
            raise RuntimeError('expected little-endian ELF64 dependency: ' + str(path))
        return struct.unpack_from('<H', data, 18)[0]
    with tempfile.TemporaryDirectory(prefix='sov-real-domains-') as directory:
        root = Path(directory)
        root.chmod(0o755)
        cc = shlex.split(args.cc)
        flags = shlex.split(checked(['pkg-config', '--cflags', 'libpq']).stdout)
        adapter = root / 'libsovren_pq.so'
        links = ['-L', str(vendor_dir), '-Wl,-rpath-link,' + str(vendor_dir), '-l:libpq.so.5'] if vendor_dir else ['-lpq']
        command = [*cc, '-std=c11', '-Wall', '-Wextra', '-Werror', '-shared', '-fPIC',
                   *flags, v.ROOT / 'library/native/postgres.c', *links,
                   '-Wl,-z,relro,-z,now', '-o', adapter]
        checked(command)
        if elf_machine(adapter) != machine:
            raise RuntimeError('adapter architecture does not match --vendor-arch')
        previous = os.environ.get('LD_LIBRARY_PATH')
        os.environ['LD_LIBRARY_PATH'] = str(root) + (':' + str(vendor_dir) if vendor_dir else '') + (':' + previous if previous else '')
        bindir = Path(checked(['pg_config', '--bindir']).stdout.strip())
        pg = root / 'postgres'
        pg.mkdir(mode=0o700)
        prefix = []
        if os.geteuid() == 0:
            owner = pwd.getpwnam('postgres')
            os.chown(pg, owner.pw_uid, owner.pw_gid)
            prefix = ['runuser', '-u', 'postgres', '--']
        data, socket = pg / 'data', pg / 'socket'
        checked([*prefix, 'mkdir', '-m', '700', socket])
        checked([*prefix, bindir / 'initdb', '-D', data, '-A', 'trust', '-U', 'sovren_gate'])
        started = False
        try:
            # Only a fresh private Unix socket; no TCP listener or external DB.
            checked([*prefix, bindir / 'pg_ctl', '-D', data, '-l', pg / 'server.log',
                     '-o', f"-h '' -k {socket} -c unix_socket_permissions=0700", '-w', 'start'])
            started = True
            dsn = f'host={socket} dbname=postgres user=sovren_gate connect_timeout=5'
            controls(dsn)
            metadata = {
                'scope': ('ARM64 user-QEMU client and real ARM64 vendor libraries; host-native temporary PostgreSQL server' if emulated else 'host-native Linux x86-64; real libraries and temporary PostgreSQL server'),
                'vendor_arch': args.vendor_arch, 'expected_elf_machine': machine,
                'native_arm_hardware': False,
                'platform': platform.platform(),
                'uname': list(os.uname()),
                'cpuinfo_sha256': digest('/proc/cpuinfo'),
                'cache': 'fresh compiler children, adapter and private database; no persisted build/result cache; no performance claim',
                'adapter_build_command': list(map(str, command)),
                'adapter_sha256': digest(adapter),
                'adapter_elf_machine': elf_machine(adapter),
                'adapter_source_sha256': digest(v.ROOT / 'library/native/postgres.c'),
                'cc_version': checked([*cc, '--version']).stdout,
                'postgres_version': checked([bindir / 'postgres', '--version']).stdout.strip(),
                'libraries': {}, 'module_sources': {},
            }
            listing = checked(['ldconfig', '-p']).stdout.splitlines()
            for name in ('libblas.so.3', 'liblapacke.so.3', 'liblapack.so.3', 'libpq.so.5', 'libsqlite3.so.0'):
                matches = ([str(vendor_dir / name)] if vendor_dir else
                           [line.split('=>', 1)[1].strip() for line in listing
                            if line.strip().startswith(name + ' ') and 'x86-64' in line])
                if not matches:
                    raise RuntimeError('missing target dependency: ' + name)
                library = Path(matches[0]).resolve(strict=True)
                actual_machine = elf_machine(library)
                if actual_machine != machine:
                    raise RuntimeError('wrong target architecture: ' + str(library))
                metadata['libraries'][name] = {'path': str(library), 'sha256': digest(library), 'elf_machine': actual_machine}
            if vendor_dir:
                metadata['vendor_elf_files'] = {str(p.resolve()): digest(p) for p in vendor_dir.glob('*.so*')
                                                if p.is_file() and p.read_bytes()[:4] == b'\x7fELF'}
            for module in ('blas', 'lapack', 'sqlite', 'postgres'):
                metadata['module_sources'][module] = digest(v.ROOT / f'library/ffi/{module}.sov')
            result = v.main()
            payload = json.loads(report.read_text())
            payload['external_dependencies'] = metadata
            report.write_text(json.dumps(payload, indent=2) + '\n')
            return result
        finally:
            if started:
                checked([*prefix, bindir / 'pg_ctl', '-D', data, '-m', 'fast', '-w', 'stop'])
            if previous is None:
                os.environ.pop('LD_LIBRARY_PATH', None)
            else:
                os.environ['LD_LIBRARY_PATH'] = previous


if __name__ == '__main__':
    raise SystemExit(main())
