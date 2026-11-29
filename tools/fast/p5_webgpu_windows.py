#!/usr/bin/env python3
"""Cross-build and run the actual WebGPU C adapter on native Windows hardware.

Run from WSL with MinGW, gendef, dlltool, wslpath and powershell.exe available.
--wgpu-resources must contain wgpu 0.19.3's real Windows headers and DLL.
--work-root must be Windows-accessible; all generated images are temporary.
This gate does not establish Sovren execution or ABI qualification on Windows.
"""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import platform
import shlex
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--wgpu-resources', type=Path, required=True)
    parser.add_argument('--work-root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--cc', default='x86_64-w64-mingw32-gcc')
    parser.add_argument('--dlltool', default='x86_64-w64-mingw32-dlltool')
    args = parser.parse_args()
    report = {
        'schema': 1, 'gate': 'real-WebGPU-Windows-native-C-hardware',
        'recorded_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'scope': 'Windows D3D12 physical adapter C execution; Sovren Windows execution unverified',
        'sovren_windows_execution': False, 'performance_claim': False,
        'driver_cache': 'vendor-managed; no timing claim',
        'cache': 'fresh temporary adapter/probe images and device resources; no persisted Sovren build/result cache',
        'runner': platform.platform(), 'commands': [], 'pass_all': False,
    }

    def run(command, cwd=None, timeout=120):
        row = {'command': command}
        report['commands'].append(row)
        try:
            result = subprocess.run(command, cwd=cwd, capture_output=True,
                                    text=True, timeout=timeout)
        except subprocess.TimeoutExpired as error:
            row.update({'timeout': True, 'timeout_seconds': timeout})
            raise RuntimeError('command timed out') from error
        row.update({'exit_code': result.returncode, 'stdout': result.stdout,
                    'stderr': result.stderr, 'timeout': False})
        if result.returncode:
            raise RuntimeError('command failed: ' + shlex.join(command))
        return result.stdout

    def windows_path(path):
        return run(['wslpath', '-w', str(Path(path).resolve())]).strip()

    try:
        resources = args.wgpu_resources.resolve(strict=True)
        native = resources / 'wgpu_native-release.dll'
        for name in ('wgpu.h', 'webgpu.h', native.name):
            if not (resources / name).is_file():
                raise RuntimeError('missing actual dependency: ' + str(resources / name))
        args.work_root.mkdir(parents=True, exist_ok=True)
        if os.name != 'posix' or not shutil.which('powershell.exe'):
            raise RuntimeError('this native Windows route requires WSL interop with powershell.exe')
        report['sources'] = {name: digest(ROOT / name) for name in (
            'library/native/webgpu.c', 'library/native/sovren_webgpu.h',
            'tests/integrations/webgpu_native.c', 'tools/fast/p5_webgpu_windows.py')}
        report['vendor'] = {name: digest(resources / name) for name in (
            'wgpu.h', 'webgpu.h', native.name)}
        if shutil.which('git.exe'):
            git_root = windows_path(ROOT)
            report['git'] = {
                'head': run(['git.exe', '-C', git_root, 'rev-parse', 'HEAD']).strip(),
                'status': run(['git.exe', '-C', git_root, 'status', '--porcelain']),
            }
        report['compiler'] = run([*shlex.split(args.cc), '--version'])
        host = run(['powershell.exe', '-NoProfile', '-Command',
                    '$ErrorActionPreference="Stop"; @{os=(Get-CimInstance Win32_OperatingSystem | Select-Object Caption,Version,BuildNumber,OSArchitecture);gpu=@(Get-CimInstance Win32_VideoController | Select-Object Name,DriverVersion,PNPDeviceID)} | ConvertTo-Json -Depth 4'])
        report['windows_host'] = json.loads(host)
        with tempfile.TemporaryDirectory(prefix='sov-webgpu-windows-', dir=args.work_root) as directory:
            build = Path(directory)
            shutil.copyfile(native, build / native.name)
            run(['gendef', str(native)], cwd=build)
            definition = build / 'wgpu_native-release.def'
            if not definition.is_file():
                raise RuntimeError('gendef did not emit the actual vendor export table')
            report['vendor_exports_sha256'] = digest(definition)
            run([args.dlltool, '-d', str(definition), '-D', native.name,
                 '-l', str(build / 'libwgpu_native.dll.a')])
            run([*shlex.split(args.cc), '-std=c11', '-Wall', '-Wextra', '-Werror',
                 '-shared', '-I', str(resources), str(ROOT / 'library/native/webgpu.c'),
                 '-L', str(build), '-lwgpu_native', '-static-libgcc',
                 '-Wl,--out-implib,' + str(build / 'libsovren_webgpu.dll.a'),
                 '-o', str(build / 'sovren_webgpu.dll')])
            run([*shlex.split(args.cc), '-std=c11', '-Wall', '-Wextra', '-Werror',
                 '-I', str(ROOT / 'library/native'),
                 str(ROOT / 'tests/integrations/webgpu_native.c'),
                 '-L', str(build), '-lsovren_webgpu', '-static-libgcc',
                 '-o', str(build / 'probe.exe')])
            report['images'] = {name: digest(build / name) for name in (
                'probe.exe', 'sovren_webgpu.dll')}
            executable = windows_path(build / 'probe.exe').replace("'", "''")
            output = run(['powershell.exe', '-NoProfile', '-Command',
                          "& '" + executable + "'; exit $LASTEXITCODE"], cwd=build, timeout=180)
            report['result'] = result = json.loads(output)
            report['pass_all'] = bool(result.get('pass_all') and
                                      result.get('hardware_execution') and
                                      result.get('adapter_kind') in (0, 1) and
                                      result.get('sovren_windows_execution') is False)
    except Exception as error:
        report['error'] = str(error)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({'pass_all': report['pass_all'], 'output': str(args.output),
                      'scope': report['scope'], 'error': report.get('error')}))
    return 0 if report['pass_all'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
