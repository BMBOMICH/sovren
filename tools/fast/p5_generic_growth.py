#!/usr/bin/env python3
"""Measure actual emitted generic growth and diagnose the fixed instance cap.

This is correctness/byte-size evidence only. It does not perform a timing
benchmark or certify the full target fleet, core-size or translation contract.
"""
import argparse,hashlib,json,os,platform,re,resource,shlex,struct,subprocess,tempfile,time,datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def sha(data): return hashlib.sha256(data).hexdigest()
def program(count,repetitions=1):
    text='generic identity[T] value T:\n    return value\n'
    text+=''.join(f'struct S{i}:\n    value i64\n' for i in range(count))
    text+='main argc argv:\n    total: 0\n'
    for i in range(count):
        text+=f'    value{i}: S{i}(argc)\n'
        for j in range(repetitions):
            text+=f'    result{i}_{j}: identity[S{i}](value{i})\n    total: total + result{i}_{j}.value\n'
    return text+'    print total\n'
def execute(command,timeout):
    start=time.perf_counter_ns()
    try:
        p=subprocess.run(command,cwd=ROOT,capture_output=True,timeout=timeout,env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1'))
        return {'command':command,'exit':p.returncode,'stdout':p.stdout.decode(errors='replace'),'stderr':p.stderr.decode(errors='replace'),'stdout_sha256':sha(p.stdout),'stderr_sha256':sha(p.stderr),'timeout':False,'elapsed_ns':time.perf_counter_ns()-start}
    except subprocess.TimeoutExpired as error:
        return {'command':command,'exit':None,'timeout':True,'stdout':(error.stdout or b'').decode(errors='replace'),'stderr':(error.stderr or b'').decode(errors='replace'),'elapsed_ns':time.perf_counter_ns()-start}
def sizes(data):
    assert data[:6]==b'\x7fELF\x02\x01'
    off=struct.unpack_from('<Q',data,32)[0];width,count=struct.unpack_from('<HH',data,54)
    loads=[struct.unpack_from('<IIQQQQQQ',data,off+i*width) for i in range(count)]
    return {'image_bytes':len(data),'executable_load_file_bytes':sum(p[5] for p in loads if p[0]==1 and p[1]&1),'writable_load_file_bytes':sum(p[5] for p in loads if p[0]==1 and p[1]&2)}
def ancestor_pids():
    result=[];pid=os.getpid()
    while pid>1 and pid not in result:
        result.append(pid)
        try:
            status=Path(f'/proc/{pid}/status').read_text()
            parent=int(re.search(r'(?m)^PPid:\s+(\d+)',status).group(1))
        except (OSError,AttributeError,ValueError):
            break
        pid=parent
    return result
def benchmark_slot():
    path=Path('/tmp/sovren_wsl.lock');stat=path.stat();device=f'{os.major(stat.st_dev):02x}:{os.minor(stat.st_dev):02x}:{stat.st_ino}'
    rows=[]
    for line in Path('/proc/locks').read_text().splitlines():
        parts=line.split()
        if len(parts)>=8 and parts[1]=='FLOCK' and parts[2]=='ADVISORY' and parts[3]=='WRITE' and parts[5].lower()==device.lower():
            rows.append({'line':line,'owner_pid':int(parts[4])})
    ancestors=ancestor_pids()
    return {'path':str(path),'device_inode':device,'locks':rows,'current_process_ancestors':ancestors,
            'held_by_this_run':any(row['owner_pid'] in ancestors for row in rows)}
def timing_environment():
    model=None
    try:
        for line in Path('/proc/cpuinfo').read_text().splitlines():
            if line.lower().startswith(('model name','hardware')):
                model=line.split(':',1)[-1].strip();break
    except OSError:
        pass
    processes=[]
    try:
        listing=subprocess.run(['ps','-eo','pid,ppid,stat,pcpu,comm,args','--sort=-pcpu'],capture_output=True,text=True,timeout=5).stdout.splitlines()
        for line in listing[1:]:
            if re.search(r'compiler|qemu-aarch64|p5_|phase3_scale|cc1|clang|cmake|ninja',line,re.I):
                processes.append(line)
    except (OSError,subprocess.TimeoutExpired):
        pass
    return {'recorded_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
            'platform':platform.platform(),'uname':list(platform.uname()),'processor':platform.processor(),
            'cpu_model':model,'cpu_count':os.cpu_count(),
            'affinity':sorted(os.sched_getaffinity(0)) if hasattr(os,'sched_getaffinity') else None,
            'cpuinfo_sha256':sha(Path('/proc/cpuinfo').read_bytes()) if Path('/proc/cpuinfo').is_file() else None,
            'active_compiler_or_gate_processes':processes}
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--compiler',type=Path,required=True);parser.add_argument('--compiler-runner',default='');parser.add_argument('--runner',default='');parser.add_argument('--output',type=Path,required=True);parser.add_argument('--timing-samples',type=int,default=0,help='repeat every selected compile-growth point; invoke only while holding the team exclusive benchmark lock');args=parser.parse_args()
    if args.timing_samples and not 3<=args.timing_samples<=21:parser.error('--timing-samples must be 3..21, or zero to skip timing')
    if args.timing_samples:
        try:slot=benchmark_slot()
        except OSError as error:parser.error('cannot verify the exclusive /tmp/sovren_wsl.lock slot: '+str(error))
        if not slot['held_by_this_run']:parser.error('timing requires this process to hold the exclusive /tmp/sovren_wsl.lock slot')
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    compiler=args.compiler.resolve();build_runner=shlex.split(args.compiler_runner);runner=shlex.split(args.runner)
    report={'schema':3,'scope':'emitted byte growth, actual cap boundary and repeated-type reuse; timing is optional and requires the verified exclusive team benchmark slot; no fleet claim','platform':platform.platform(),'compiler_sha256':sha(compiler.read_bytes()),'compiler_bytes':compiler.stat().st_size,'compiler_runner':build_runner,'runner':runner,'gate_sha256':sha(Path(__file__).read_bytes()),'rows':[],'core_size_limit_bytes':100000,'timing_measured':False,'timing_samples_requested':args.timing_samples,'compile_timings':[]}
    if args.timing_samples:report['benchmark_slot']=slot
    with tempfile.TemporaryDirectory(prefix='sov-generic-growth-') as directory:
        root=Path(directory)
        for count,repetitions in [(0,1),(1,1),(8,1),(32,1),(64,1),(128,1),(256,1),(1,257),(257,1)]:
            path=root/f'g{count}-{repetitions}.sov';image=root/f'g{count}-{repetitions}';text=program(count,repetitions);path.write_text(text);row={'distinct_types':count,'calls_per_type':repetitions,'source_bytes':len(text.encode()),'source_sha256':sha(text.encode()),'passed':False};build=execute([*build_runner,str(compiler),str(path),'-o',str(image)],60);row['build']=build
            if count>256:
                row['expected']='positioned generic instantiation limit exceeded (256), rc=2, no image'
                row['passed']=build['exit']==2 and build.get('stderr','').startswith(str(path)+':') and re.search(r':\d+:\d+: error: generic instantiation limit exceeded \(256\)',build.get('stderr','')) is not None and not image.exists()
                row['refusal_rc2_no_image']=build['exit']==2 and not image.exists()
            elif build['exit']==0 and image.exists():
                data=image.read_bytes();row.update(sizes(data));row['image_sha256']=sha(data);run=execute([*runner,str(image)],20);row['execute']=run;expected=str(count*repetitions)+'\n';row['expected_stdout_sha256']=sha(expected.encode());row['passed']=run['exit']==0 and run.get('stdout')==expected
            report['rows'].append(row);print(('PASS ' if row['passed'] else 'FAIL ')+str(count)+' types x '+str(repetitions)+' calls'+(' image='+str(row['image_bytes']) if 'image_bytes' in row else '')+(' '+build.get('stderr','').strip() if not row['passed'] else ''),flush=True)
        if args.timing_samples:
            report['timing_environment_before']=timing_environment()
            for count in (0,1,8,32,64,128,256):
                text=program(count);source=root/f'timing-{count}.sov';source.write_text(text);samples=[]
                for sample in range(args.timing_samples):
                    image=root/f'timing-{count}-{sample}';row=execute([*build_runner,str(compiler),str(source),'-o',str(image)],60)
                    samples.append(row)
                    if row['exit']!=0 or row['timeout'] or not image.exists():
                        break
                timing={'distinct_types':count,'source_bytes':len(text.encode()),'source_sha256':sha(text.encode()),'samples':samples,'complete':len(samples)==args.timing_samples and all(row['exit']==0 and not row['timeout'] for row in samples)}
                if timing['complete']:
                    values=[row['elapsed_ns'] for row in samples]
                    timing['median_elapsed_ns']=sorted(values)[len(values)//2]
                    timing['min_elapsed_ns']=min(values);timing['max_elapsed_ns']=max(values)
                report['compile_timings'].append(timing)
                print(('TIMED ' if timing['complete'] else 'TIMING-FAIL ')+str(count)+' types samples='+str(len(samples)),flush=True)
            report['timing_measured']=len(report['compile_timings'])==7 and all(row['complete'] for row in report['compile_timings'])
            report['timing_environment_after']=timing_environment()
            report['timing_slot']='exclusive /tmp/sovren_wsl.lock verified against /proc/locks and current process ancestry'
    report['control_pass_all']=all(row['passed'] for row in report['rows']);report['core_size_pass']=report['compiler_bytes']<report['core_size_limit_bytes'];report['pass_all']=report['control_pass_all'] and report['core_size_pass'] and report['timing_measured'];report['unmet']=[]
    if not report['core_size_pass']:report['unmet'].append('complete measured compiler exceeds strict 100000-byte core limit')
    if not report['timing_measured']:report['unmet'].append('compile-time growth not measured with all requested samples under the exclusive team benchmark slot')
    points=[row for row in report['rows'] if row['calls_per_type']==1 and 'image_bytes' in row]
    report['growth_deltas']=[{'from_distinct_types':a['distinct_types'],'to_distinct_types':b['distinct_types'],'image_byte_delta':b['image_bytes']-a['image_bytes'],'executable_byte_delta':b['executable_load_file_bytes']-a['executable_load_file_bytes']} for a,b in zip(points,points[1:])]
    for reason in report['unmet']:print('UNMET '+reason,flush=True)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,indent=2)+'\n');return 0 if report['pass_all'] else 1
if __name__=='__main__':raise SystemExit(main())
