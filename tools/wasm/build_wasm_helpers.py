"""Reproduce binary helper bodies used by the first-party Wasm emitter."""
from pathlib import Path
import os
import wasmtime

HERE=Path(__file__).resolve().parent
types='''
(type $block (func (param i32) (result i32)))
(type $syscalltype (func (param i32 i64 i64 i64 i64 i64 i64 i64) (result i64)))
(type $flagtype (func (param i32 i64 i64 i64 i32 i32 i32)))
(type $shifttype (func (param i32 i64 i64 i64 i32 i32)))
(type $mulflagtype (func (param i32 i64 i64 i64)))
(type $divtype (func (param i32 i64)))
(type $multype (func (param i32 i64 i32)))
(type $resumetype (func (param i32 i32) (result i64)))
(type $consttype (func (result i32)))
(type $starttype (func))
(type $steptype (func (param i32 i32 i32) (result i32)))
(type $checktype (func (param i64 i64 i32) (result i64)))
'''
module=wasmtime.wat2wasm('(module '+types+'''
(import "sovren" "syscall" (func $syscall (type $syscalltype)))
(memory 1)
(func $bad (type $block) (param i32) (result i32) unreachable)
'''+(HERE/'wasm_runtime.wat').read_text()+')')
def uleb(data,offset):
    n=0;shift=0
    while True:
        v=data[offset];offset+=1;n|=(v&127)<<shift;shift+=7
        if not v&128:return n,offset
def sections(module):
    parts={};p=8
    while p<len(module):
        key=module[p];n,at=uleb(module,p+1);parts[key]=module[at:at+n];p=at+n
    return parts
parts=sections(module)
count,p=uleb(parts[3],0)
assert count==7 and parts[3][p:]==bytes([0,2,3,4,5,6,11])
count,p=uleb(parts[10],0)
assert count==7
def array(name,data):
    return 'static const B '+name+'[] = {\n'+''.join(' '+','.join(str(b) for b in data[i:i+24])+',\n' for i in range(0,len(data),24))+'};\n'
header='/* Generated deterministically by build_wasm_helpers.py. */\n'
header+='#define WASM_BLOCK_TYPE 0\n#define WASM_SYSCALL_TYPE 1\n#define WASM_RESUME_TYPE 7\n#define WASM_CONSTANT_TYPE 8\n#define WASM_START_TYPE 9\n#define WASM_STEP_TYPE 10\n'
header+=array('wasm_types',parts[1])
header+=array('wasm_helper_types',parts[3][1:])
header+=array('wasm_helper_bodies',parts[10][p:])
import re
runtime64=re.sub(r'(i(?:32|64)\.(?:load|store)\w*(?: offset=\d+)? )\(local.get \$(ctx|pt)\)',r'\1(i64.extend_i32_u (local.get $\2))',(HERE/'wasm_runtime.wat').read_text())
module64=wasmtime.wat2wasm('(module '+types+'(import "sovren" "syscall" (func $syscall (type $syscalltype))) (memory i64 1600 1048576) (func $bad (type $block) (param i32) (result i32) unreachable)'+runtime64+')')
cfg=wasmtime.Config();cfg.wasm_memory64=True
wasmtime.Module(wasmtime.Engine(cfg),module64)
p64=sections(module64);n64,b64=uleb(p64[10],0);assert n64==7
header+=array('wasm_memory64_helper_bodies',p64[10][b64:])
errno_values=[0,7,13,98,99,97,11,114,9,74,16,125,10,103,111,104,35,89,33,122,17,14,27,113,43,84,115,4,22,5,106,21,40,24,31,90,72,36,100,102,101,23,105,19,2,8,37,67,12,42,92,28,38,107,20,39,131,88,95,25,6,75,130,1,32,71,93,91,34,30,29,3,116,110,26,18,13]
errno='(func $errno (param $e i32) (result i64)\n'+''.join('(if (i32.eq (local.get $e) (i32.const '+str(i)+')) (then (return (i64.const '+str(-value)+'))))\n' for i,value in enumerate(errno_values))+'(i64.const -5))\n'
wlen='''(func $wlen (param $p i32) (result i32) (local $n i32)
(block $done (loop $again
(drop (call $memcheck (i64.add (i64.extend_i32_u (local.get $p)) (i64.extend_i32_u (local.get $n))) (i64.const 1) (i32.const 1)))
(br_if $done (i32.eqz (i32.load8_u (i32.add (local.get $p) (local.get $n)))))
(local.set $n (i32.add (local.get $n) (i32.const 1))) (br $again))) (local.get $n))'''
stat='''(func $stat_copy (param $from i32) (param $to i32)
(memory.fill (local.get $to) (i32.const 0) (i32.const 144))
(i64.store (local.get $to) (i64.load (local.get $from)))
(i64.store offset=8 (local.get $to) (i64.load offset=8 (local.get $from)))
(i64.store offset=16 (local.get $to) (i64.load offset=24 (local.get $from)))
(i32.store offset=24 (local.get $to) (select (i32.const 16877) (i32.const 33188) (i32.eq (i32.load8_u offset=16 (local.get $from)) (i32.const 3))))
(i64.store offset=48 (local.get $to) (i64.load offset=32 (local.get $from)))
(i64.store offset=56 (local.get $to) (i64.const 4096))
(i64.store offset=64 (local.get $to) (i64.div_u (i64.add (i64.load offset=32 (local.get $from)) (i64.const 511)) (i64.const 512)))
'''+''.join('(i64.store offset='+str(dest)+' (local.get $to) (i64.div_u (i64.load offset='+str(src)+' (local.get $from)) (i64.const 1000000000)))\n(i64.store offset='+str(dest+8)+' (local.get $to) (i64.rem_u (i64.load offset='+str(src)+' (local.get $from)) (i64.const 1000000000)))\n' for src,dest in [(40,72),(48,88),(56,104)])+')\n'
wasi=(HERE/'wasm_wasi.wat').read_text()
imports,body=wasi.split('(global $heap',1)
body='(global $heap'+body
wasi_module=wasmtime.wat2wasm('(module '+types+imports+'(memory 1600 65536)'+body+'(func $bad (type $block) (param i32) (result i32) unreachable)'+(HERE/'wasm_runtime.wat').read_text()+wlen+errno+stat+(HERE/'wasm_wasi_paths.wat').read_text()+')')
wasmtime.Module(wasmtime.Engine(),wasi_module)
wp=sections(wasi_module)
nc,iat=uleb(wp[2],0);nh,hat=uleb(wp[3],0);nb,bat=uleb(wp[10],0)
assert nc==20 and nh==nb==12
header+='#define WASM_WASI_IMPORTS 20\n#define WASM_WASI_HELPERS 12\n#define WASM_WASI_ARGS_SIZES 16\n#define WASM_WASI_ARGS_GET 17\n#define WASM_WASI_EXIT 15\n#define WASM_WASI_RANDOM 14\n'
header+=array('wasm_wasi_types',wp[1])+array('wasm_wasi_imports',wp[2])+array('wasm_wasi_globals',wp[6])
header+=array('wasm_wasi_helper_types',wp[3][hat:])+array('wasm_wasi_helper_bodies',wp[10][bat:])
(HERE/'wasm_helpers.h').write_text(header)
print('Generated',len(parts[10][p:]),'bytes of helper function bodies')
