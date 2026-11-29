#!/usr/bin/env python3
"""Fresh real wgpu-native compute controls, with explicit adapter identity.

Requires --wgpu-resources pointing to wgpu 0.19.3's actual C headers and native
library, and --compiler-flag=--allow-fs for vendor/driver discovery. A CPU adapter
is software WebGPU evidence only. --require-hardware refuses that fallback.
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
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import p5_values as v

v.CASES.clear()
v.GATE_SOURCE = Path(__file__)
v.GATE_SCOPE = 'Linux x86-64 real wgpu-native compute; adapter identity determines hardware scope'
SHADER = '@group(0) @binding(0) var<storage, read_write> data: array<u32>; @compute @workgroup_size(64) fn main(@builtin(global_invocation_id) id: vec3<u32>) { if (id.x < arrayLength(&data)) { data[id.x] = data[id.x] * 3u + 7u; } }'


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def controls(hardware, kind):
    opened = ('main:\n    unsafe:\n        context: sov_wgpu_open(i32(' + str(int(hardware)) + '))\n'
              '        if context is 0\n            print -100\n            return 0\n')
    def case(name, code, expected):
        v.case(name, 'use ffi/webgpu\n' + opened + code, expected)
    case('WebGPU-dispatch-readback',
         '        print sov_wgpu_adapter_kind(context) is i32(' + str(kind) + ')\n'
         '        values: array(u32,259)\n        index: 0\n        as long as index < values.len\n'
         '            values[index]: u32(index)\n            index: index + 1\n'
         '        shader: ' + json.dumps(SHADER) + '\n'
         '        status: sov_wgpu_apply_u32(context,as ptr shader,values.ptr,u32(values.len),u32(5))\n'
         '        print status\n        index: 0\n        as long as index < values.len\n'
         '            if values[index] is not u32(index * 3 + 7)\n                raise 1102\n'
         '            index: index + 1\n'
         '        print values[0]\n        print values[63]\n        print values[258]\n'
         '        print sov_wgpu_close(context)\n', '1\n0\n7\n196\n781\n0\n')
    case('WebGPU-validation-recovery',
         '        values: array(u32,1)\n        values[0]: u32(42)\n        bad: "this is not WGSL"\n'
         '        status: sov_wgpu_apply_u32(context,as ptr bad,values.ptr,u32(1),u32(1))\n'
         '        print status is not i32(0)\n        print values[0]\n'
         '        shader: ' + json.dumps(SHADER) + '\n'
         '        print sov_wgpu_apply_u32(context,as ptr shader,values.ptr,u32(1),u32(1))\n'
         '        print values[0]\n        print sov_wgpu_close(context)\n', '1\n42\n0\n133\n0\n')
    case('WebGPU-parameter-refusal',
         '        values: array(u32,1)\n        shader: ' + json.dumps(SHADER) + '\n'
         '        print sov_wgpu_apply_u32(context,as ptr shader,values.ptr,u32(1),u32(0))\n'
         '        print sov_wgpu_apply_u32(context,as ptr shader,0,u32(1),u32(1))\n'
         '        print sov_wgpu_apply_u32(context,as ptr shader,0,u32(0),u32(0))\n'
         '        print sov_wgpu_close(context)\n', '-2\n-1\n0\n0\n')
    v.case('WebGPU-null-context', 'use ffi/webgpu\nmain:\n    unsafe:\n        print sov_wgpu_close(0)\n        print sov_wgpu_adapter_kind(0)\n', '-1\n-1\n')
    v.case('WebGPU-needs-unsafe', 'use ffi/webgpu\nmain:\n    print sov_wgpu_version()\n', reject=True)


def main():
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('--wgpu-resources', required=True, type=Path)
    parser.add_argument('--require-hardware', action='store_true')
    parser.add_argument('--vulkan-driver', action='append', default=[], type=Path)
    args, remaining = parser.parse_known_args()
    sys.argv = [sys.argv[0], *remaining]
    if '--output' not in sys.argv:
        raise SystemExit('--output is required for adapter provenance')
    if '--runner' in sys.argv or '--compiler-runner' in sys.argv:
        raise SystemExit('this gate requires matching host-native vendor libraries')
    report = Path(sys.argv[sys.argv.index('--output') + 1])
    resources = args.wgpu_resources.resolve()
    native = resources / 'libwgpu_native-release.so'
    for name in ('webgpu.h', 'wgpu.h', native.name):
        if not (resources / name).is_file():
            raise SystemExit('missing actual dependency: ' + str(resources / name))
    with tempfile.TemporaryDirectory(prefix='sov-webgpu-') as directory:
        root = Path(directory)
        adapter = root / 'libsovren_webgpu.so'
        (root / 'libwgpu_native.so').symlink_to(native)
        cc = shlex.split(os.environ.get('CC', 'cc'))
        command = [*cc, '-std=c11', '-pthread', '-Wall', '-Wextra', '-Werror', '-shared', '-fPIC',
                   '-I', str(resources), str(v.ROOT / 'library/native/webgpu.c'),
                   '-L', str(resources), '-l:libwgpu_native-release.so',
                   '-Wl,-z,relro,-z,now', '-Wl,-rpath,$ORIGIN', '-o', str(adapter)]
        build = subprocess.run(command, capture_output=True, text=True, timeout=60)
        if build.returncode:
            raise RuntimeError(build.stderr)
        vendor_keys = ('VK_DRIVER_FILES','XDG_CACHE_HOME','XDG_RUNTIME_DIR','MESA_SHADER_CACHE_DISABLE','LP_NUM_THREADS','MALLOC_ARENA_MAX')
        previous_vendor = {key: os.environ.get(key) for key in vendor_keys}
        drivers = [p.resolve(strict=True) for p in args.vulkan_driver]
        previous = os.environ.get('LD_LIBRARY_PATH')
        try:
            if drivers:
                os.environ['VK_DRIVER_FILES'] = ':'.join(map(str, drivers))
            os.environ['XDG_CACHE_HOME'] = str(root / 'cache')
            os.environ['XDG_RUNTIME_DIR'] = str(root)
            os.environ['MESA_SHADER_CACHE_DISABLE'] = 'true'
            # Bound the software driver's worker/allocator overhead under the same
            # unchanged 1 GiB child limit. Shader and input sizes remain identical.
            os.environ['LP_NUM_THREADS'] = '1'
            os.environ['MALLOC_ARENA_MAX'] = '2'
            library = ctypes.CDLL(str(adapter))
            library.sov_wgpu_open.argtypes = [ctypes.c_int32]
            library.sov_wgpu_open.restype = ctypes.c_void_p
            library.sov_wgpu_adapter_kind.argtypes = [ctypes.c_void_p]
            library.sov_wgpu_adapter_kind.restype = ctypes.c_int32
            library.sov_wgpu_adapter_name.argtypes = [ctypes.c_void_p]
            library.sov_wgpu_adapter_name.restype = ctypes.c_char_p
            library.sov_wgpu_close.argtypes = [ctypes.c_void_p]
            library.sov_wgpu_close.restype = ctypes.c_int32
            context = library.sov_wgpu_open(int(args.require_hardware))
            if not context:
                raise RuntimeError('no usable WebGPU adapter; require_hardware=' + str(args.require_hardware))
            try:
                kind = library.sov_wgpu_adapter_kind(context)
                name = library.sov_wgpu_adapter_name(context).decode(errors='replace')
            finally:
                library.sov_wgpu_close(context)
            controls(args.require_hardware, kind)
            os.environ['LD_LIBRARY_PATH'] = str(root) + (':' + previous if previous else '')
            result = v.main()
            payload = json.loads(report.read_text())
            payload['webgpu'] = {
                'adapter_name': name, 'adapter_kind': kind,
                'hardware': kind in (0, 1), 'require_hardware': args.require_hardware,
                'scope': 'compute on vendor-reported hardware adapter; no timing claim' if kind in (0, 1) else 'software WebGPU compute; no physical GPU claim',
                'environment': {k: os.environ.get(k) for k in ('XDG_CACHE_HOME','XDG_RUNTIME_DIR','MESA_SHADER_CACHE_DISABLE','VK_ICD_FILENAMES','VK_DRIVER_FILES','LP_NUM_THREADS','MALLOC_ARENA_MAX')},
                'platform': platform.platform(), 'build_command': command,
                'adapter_sha256': digest(adapter), 'vendor_runtime_sha256': digest(native),
                'native_source_sha256': digest(v.ROOT / 'library/native/webgpu.c'),
                'native_header_sha256': digest(v.ROOT / 'library/native/sovren_webgpu.h'),
                'module_sha256': digest(v.ROOT / 'library/ffi/webgpu.sov'),
                'headers': {n: digest(resources / n) for n in ('webgpu.h', 'wgpu.h')},
                'explicit_vulkan_drivers': {str(p): digest(p) for p in drivers},
                'cache': 'fresh adapter, contexts, programs, buffers and shaders; no persisted result cache; no timing claim',
            }
            report.write_text(json.dumps(payload, indent=2) + '\n')
            return result
        finally:
            for key, value in previous_vendor.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
            if previous is None:
                os.environ.pop('LD_LIBRARY_PATH', None)
            else:
                os.environ['LD_LIBRARY_PATH'] = previous


if __name__ == '__main__':
    raise SystemExit(main())
