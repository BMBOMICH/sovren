#!/usr/bin/env python3
"""Real CUDA Driver API gate. Missing driver/device is an unmet failing gate.

Compile-only/header/PTX/refusal results are retained separately and never count
as GPU execution. No stub driver, emulation or host replacement kernel is used.
Requires actual NVIDIA cuda.h, ptxas, and SM 5.0+ hardware for full completion.
"""
import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import platform
import shlex
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def execute(command, *, env=None):
    command = list(map(str, command))
    try:
        child = subprocess.run(command, cwd=ROOT, env=env, capture_output=True, timeout=60)
        return dict(command=command, exit=child.returncode, stdout=child.stdout.decode(errors='replace'),
                    stderr=child.stderr.decode(errors='replace'), timeout=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        return dict(command=command, exit=None, error=str(error), timeout=isinstance(error, subprocess.TimeoutExpired))


def program(ptx):
    return '''use ffi/cuda
require_cuda status i32:
    if status is not i32(0)
        raise i64(status)
    return 0
drop_context context i64:
    unsafe:
        return cuCtxDestroy_v2(context)
drop_module module i64:
    unsafe:
        return cuModuleUnload(module)
drop_buffer buffer u64:
    unsafe:
        return cuMemFree_v2(buffer)
main:
    unsafe:
        require_cuda(cuInit(u32(0)))
        device: i32(0)
        context: 0
        module: 0
        function: 0
        buffer: u64(0)
        count: u32(259)
        require_cuda(cuDeviceGet(addr_of device,i32(0)))
        require_cuda(cuCtxCreate_v2(addr_of context,u32(0),device))
        defer drop_context(context)
        ptx: ''' + json.dumps(ptx) + '''
        require_cuda(cuModuleLoadData(addr_of module,as ptr ptx))
        defer drop_module(module)
        name: "sov_scale_u32"
        require_cuda(cuModuleGetFunction(addr_of function,module,as ptr name))
        require_cuda(cuMemAlloc_v2(addr_of buffer,u64(count) * u64(4)))
        defer drop_buffer(buffer)
        values: array(u32,259)
        index: 0
        as long as index < values.len
            values[index]: u32(index)
            index: index + 1
        require_cuda(cuMemcpyHtoD_v2(buffer,values.ptr,u64(count) * u64(4)))
        parameters: array(i64,2)
        parameters[0]: addr_of buffer
        parameters[1]: addr_of count
        require_cuda(sov_cuda_launch_1d(function,count,u32(64),parameters.ptr))
        require_cuda(cuCtxSynchronize())
        require_cuda(cuMemcpyDtoH_v2(values.ptr,buffer,u64(count) * u64(4)))
        index: 0
        as long as index < values.len
            if values[index] is not u32(index * 3 + 7)
                raise 1101
            index: index + 1
        print values[0]
        print values[63]
        print values[258]
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compiler', type=Path, default=ROOT / 'compilers/linux/compiler')
    parser.add_argument('--cuda-include', required=True, type=Path)
    parser.add_argument('--ptxas', required=True, type=Path)
    parser.add_argument('--compiler-flag', action='append', default=[])
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    compiler = args.compiler.resolve()
    include = args.cuda_include.resolve()
    fixture = ROOT / 'tests/integrations/cuda_scale.ptx'
    ptx = fixture.read_text()
    report = dict(schema=1, scope='Linux LP64 CUDA Driver API; real SM 5.0+ NVIDIA GPU required',
                  platform=platform.platform(), compiler_sha256=digest(compiler),
                  compiler_flags=args.compiler_flag, hardware_execution=False, pass_all=False,
                  source_sha256={str(p.relative_to(ROOT)): digest(p) for p in
                    (Path(__file__), ROOT / 'library/ffi/cuda.sov', ROOT / 'library/native/cuda.c', fixture)},
                  cuda_header_sha256=digest(include / 'cuda.h'), checks=[], unmet=[])
    with tempfile.TemporaryDirectory(prefix='sov-real-cuda-') as directory:
        root = Path(directory)
        cc = shlex.split(os.environ.get('CC', 'cc'))
        object_file = root / 'cuda.o'
        command = [*cc, '-std=c11', '-Wall', '-Wextra', '-Werror', '-fPIC', '-c',
                   '-I', include, ROOT / 'library/native/cuda.c', '-o', object_file]
        row = execute(command)
        row.update(name='actual-header-adapter-compilation', passed=row['exit'] == 0,
                   output_sha256=digest(object_file) if object_file.exists() else None)
        report['checks'].append(row)
        cubin = root / 'kernel.cubin'
        row = execute([args.ptxas.resolve(), '-arch=sm_75', fixture, '-o', cubin])
        row.update(name='real-NVIDIA-PTX-assembly', passed=row['exit'] == 0,
                   output_sha256=digest(cubin) if cubin.exists() else None,
                   assembler_sha256=digest(args.ptxas.resolve()) if args.ptxas.is_file() else None)
        report['checks'].append(row)
        source, image = root / 'cuda.sov', root / 'cuda'
        source.write_text(program(ptx))
        row = execute([compiler, source, '-o', image, *args.compiler_flag])
        row.update(name='CUDA-native-image-emission', passed=row['exit'] == 0 and image.exists(),
                   source_sha256=digest(source), image_sha256=digest(image) if image.exists() else None)
        report['checks'].append(row)
        refusals = [
            ('unsafe-required', 'print cuInit(u32(0))'),
            ('exact-argument-type', 'unsafe:\n    print cuInit(0)'),
            ('no-secret-argument', 'secret address: 42\nunsafe:\n    print cuModuleLoadData(0,address)'),
        ]
        for name, code in refusals:
            rejection = root / (name + '.sov')
            rejected_image = root / name
            rejection.write_text('use ffi/cuda\nmain:\n' + ''.join('    ' + line + '\n' for line in code.splitlines()))
            row = execute([compiler, rejection, '-o', rejected_image, *args.compiler_flag])
            row.update(name=name, passed=row['exit'] == 2 and 'error:' in row.get('stderr', '') and not rejected_image.exists(),
                       source_sha256=digest(rejection))
            report['checks'].append(row)
        try:
            driver = ctypes.CDLL('libcuda.so.1')
            driver.cuInit.argtypes = [ctypes.c_uint32]
            driver.cuInit.restype = ctypes.c_int32
            status = driver.cuInit(0)
            report['driver_init_status'] = status
            if status:
                report['unmet'].append('real CUDA driver initialization failed: ' + str(status))
            else:
                count = ctypes.c_int32()
                driver.cuDeviceGetCount.argtypes = [ctypes.POINTER(ctypes.c_int32)]
                driver.cuDeviceGetCount.restype = ctypes.c_int32
                status = driver.cuDeviceGetCount(ctypes.byref(count))
                report['device_count_status'], report['device_count'] = status, count.value
                if status or count.value < 1:
                    report['unmet'].append('no usable real NVIDIA CUDA device')
                else:
                    paths = {Path(line.split()[-1]).resolve() for line in Path('/proc/self/maps').read_text().splitlines()
                             if '/libcuda.so' in line and line.split()[-1].startswith('/')}
                    if not paths:
                        raise RuntimeError('cannot identify the loaded real CUDA driver')
                    driver_path = sorted(paths)[0]
                    report['driver'] = {'path': str(driver_path), 'sha256': digest(driver_path)}
                    adapter = root / 'libsovren_cuda.so'
                    row = execute([*cc, '-shared', object_file, driver_path, '-Wl,-z,relro,-z,now', '-o', adapter])
                    row.update(name='real-driver-adapter-link', passed=row['exit'] == 0,
                               output_sha256=digest(adapter) if adapter.exists() else None)
                    report['checks'].append(row)
                    if all(check['passed'] for check in report['checks']):
                        env = dict(os.environ, CUDA_CACHE_DISABLE='1', CUDA_CACHE_PATH=str(root / 'cache'),
                                   LD_LIBRARY_PATH=str(root) + ':' + os.environ.get('LD_LIBRARY_PATH', ''))
                        row = execute([image], env=env)
                        expected = '7\n196\n781\n'
                        row.update(name='real-device-dispatch-readback', passed=row['exit'] == 0 and row.get('stdout') == expected,
                                   expected_stdout_sha256=hashlib.sha256(expected.encode()).hexdigest(),
                                   stdout_sha256=hashlib.sha256(row.get('stdout', '').encode()).hexdigest())
                        report['checks'].append(row)
                        report['hardware_execution'] = row['passed']
        except (OSError, RuntimeError) as error:
            report['unmet'].append(str(error))
        report['pass_all'] = report['hardware_execution'] and all(row['passed'] for row in report['checks'])
        report['cache'] = 'fresh compiler children, object, PTX assembly, image, device buffers; driver JIT cache disabled; no timing claim'
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + '\n')
    for row in report['checks']:
        print(('PASS ' if row['passed'] else 'FAIL ') + row['name'])
    for reason in report['unmet']:
        print('UNMET ' + reason)
    return 0 if report['pass_all'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
