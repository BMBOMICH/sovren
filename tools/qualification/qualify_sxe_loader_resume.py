import os
from pathlib import Path
def _sovren_root():
    return Path(os.environ.get('SOVREN_ROOT', str(Path(__file__).resolve().parents[2])))
def _sovrenos_root():
    return Path(os.environ.get('SOVRENOS_ROOT', str(_sovren_root().parent/'sovrenos')))

from pathlib import Path
import copy, hashlib, json, struct, subprocess

C=_sovren_root()
O=_sovrenos_root()
W=O/'work/compiler-sxe-loader-checks';W.mkdir(parents=True,exist_ok=True)
source='''# unsafe-module
use file
include ../../kernel/sxe_native_loader.sov
mem_equal a b n:
    i: 0
    as long as i < n
        if peek_byte(a, i) is not peek_byte(b, i) -> return 0
        i: i + 1
    return 1
main argc argv:
    raw: file_read_all(as text peek_ptr(argv, 1))
    total: file_size(as text peek_ptr(argv, 1))
    capacity: peek_raw64(raw, 0)
    image: raw + 8
    size: total - 8
    copy: _sov_alloc(size)
    mem_copy(copy, image, size)
    plan: _sov_alloc(192)
    destination: _sov_alloc(capacity + 131072 + 262144)
    code: destination
    ro: destination + capacity
    data: ro + 131072
    mem_zero(destination, capacity + 131072 + 262144)
    poke_byte(code, 0, 165)
    poke_byte(ro, 0, 165)
    poke_byte(data, 0, 165)
    sxe_plan_begin(plan)
    sxe_plan_section(plan, 1, code, capacity, 1073741824)
    sxe_plan_section(plan, 2, ro, 131072, 1140850688)
    sxe_plan_section(plan, 3, data, 262144, 1207959552)
    result: sxe_load_sections(image, size, plan)
    print result
    print mem_equal(image, copy, size)
    if result > 0
        print peek_raw64(plan, 0)
        print peek_raw64(plan + 112, 0)
        print peek_raw64(plan + 160, 0)
        print peek_byte(code, 0)
        print peek_byte(code, result - 1)
        if peek_raw64(plan + 160, 0) >= 8
            print peek_raw64(data, 0)
    if result < 0
        print peek_byte(code, 0)
        print peek_byte(ro, 0)
        print peek_byte(data, 0)
    return 0
'''
(W/'runner.sov').write_text(source)
q=subprocess.run([C/'compilers/linux/compiler',W/'runner.sov','-o',W/'runner'],cwd=C,capture_output=True)
assert q.returncode==0,q.stdout+q.stderr

def fixture(code_len=32,ro_len=16,data_len=16,reloc=True):
    sections=[(1,4096,code_len),(2,4096+code_len,ro_len),(3,4096+code_len+ro_len,data_len)]
    if reloc: sections.append((4,4096+code_len+ro_len+data_len,24))
    data=bytearray(4096+code_len+ro_len+data_len+(24 if reloc else 0))
    struct.pack_into('<QQQQ',data,0,4544595,1,4096,len(sections))
    for i,s in enumerate(sections):struct.pack_into('<QQQ',data,32+i*24,*s)
    data[4096:4096+code_len]=bytes([49])*code_len
    data[4096+code_len:4096+code_len+ro_len]=bytes([82])*ro_len
    if reloc:struct.pack_into('<QQQ',data,sections[-1][1],sections[2][1],sections[1][1],1)
    return data

cases=[]
def add(name,data,want,capacity=2097152,extra=None):
    cases.append((name,bytes(data),want,capacity,extra))
for length in (32,12288,12289,65536,2097152):
    image=fixture(code_len=length,ro_len=65536,data_len=131072)
    add('code-'+str(length),image,length,extra=[1073741824,65536,131072,49,49,1140850688])
base=fixture()
for offset,value,name in [(0,0,'magic'),(8,2,'version'),(16,0,'entry-before-code'),(16,4128,'entry-in-rodata'),(24,0,'empty-table'),(24,5,'too-many-sections'),(32,0,'unknown-zero-kind'),(32,5,'unknown-kind'),(40,32,'table-overlap'),(40,2**63-1,'offset-overflow'),(48,0,'zero-length'),(48,2**63-1,'length-overflow'),(56,1,'duplicate-code'),(64,4096,'sections-overlap'),(112,2,'relocation-type'),(120,0,'not-used')]:
    if name in ('relocation-type','not-used'):continue
    bad=bytearray(base);struct.pack_into('<Q',bad,offset,value);add(name,bad,-8)
for length in (0,7,31,55,56,127,4096,4159): add('truncated-'+str(length),base[:length],-8)
add('code-capacity',fixture(code_len=12289),-27,capacity=12288)
add('rodata-capacity',fixture(ro_len=131073),-27)
add('data-capacity',fixture(data_len=262145),-27)
rel=struct.unpack_from('<Q',base,112)[0]
for offset,value,name in [(rel,0,'reloc-outside-code'),(rel,4130,'reloc-target-rodata'),(rel,4154,'reloc-target-straddles-end'),(rel+8,0,'reloc-invalid-addend'),(rel+16,0,'reloc-invalid-type')]:
    bad=bytearray(base);struct.pack_into('<Q',bad,offset,value);add(name,bad,-8)

report=dict(shipping_module_sha256=hashlib.sha256((O/'kernel/sxe_native_loader.sov').read_bytes()).hexdigest(),execution='Sovren module compiled and executed on Linux; native SovrenOS integration kernel builds separately',whole_os_or_compiler_self_qualification=False,cases=[])
for name,data,want,capacity,extra in cases:
    path=W/(name+'.fixture');path.write_bytes(struct.pack('<Q',capacity)+data)
    q=subprocess.run([W/'runner',path],cwd=C,capture_output=True,timeout=20)
    expected=[want,1]+(extra if extra is not None else [165,165,165])
    got=q.stdout.decode().splitlines()
    passed=q.returncode==0 and got==list(map(str,expected)) and q.stderr==b''
    report['cases'].append(dict(name=name,passed=passed,expected=expected,stdout=q.stdout.decode(),stderr=q.stderr.decode(),rc=q.returncode))
    if not passed: print(name,report['cases'][-1],flush=True)
report['passed']=all(x['passed'] for x in report['cases']);report['count']=len(cases)
(O/'work/compiler-sxe-loader-report.json').write_text(json.dumps(report,indent=2))
print(json.dumps({'checks':len(cases),'passed':report['passed']}),flush=True)
raise SystemExit(0 if report['passed'] else 1)
