#!/usr/bin/env python3
"""Actual pthread contention on unchanged Sovren-emitted SysV worker code.

The test host supplies pthread lifecycle and W^X ELF mapping, not an atomic
implementation. This does not certify a public Sovren thread/spawn runtime.
"""
import argparse,hashlib,json,os,resource,statistics,struct,subprocess,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
SOV='''main p n:
    unsafe:
        i: 0
        sum: 0
        as long as i < n
            sum: sum + atomic_add(p,1)
            i: i + 1
        return sum
'''
C=r'''#define _GNU_SOURCE
#include <elf.h>
#include <pthread.h>
#include <sched.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>
#include <fcntl.h>
static long (*sov)(long*,long);
static pthread_barrier_t ready,start;
static long cells[8][16];
struct arg {int cpu,lane,index,shared; long sum,tid,pid;};
static uint64_t now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1000000000ull+t.tv_nsec;}
static long twin(long*p,long n){long sum=0;for(long i=0;i<n;i++)sum+=__atomic_fetch_add(p,1,__ATOMIC_SEQ_CST);return sum;}
static void *worker(void*v){struct arg*a=v;cpu_set_t s;CPU_ZERO(&s);CPU_SET(a->cpu,&s);if(pthread_setaffinity_np(pthread_self(),sizeof s,&s))exit(4);a->tid=syscall(SYS_gettid);a->pid=getpid();pthread_barrier_wait(&ready);pthread_barrier_wait(&start);long*p=cells[a->shared?0:a->index];a->sum=a->lane?sov(p,100000):twin(p,100000);return 0;}
static void*load(const char*path,long at){int fd=open(path,O_RDONLY);struct stat st;if(fd<0||fstat(fd,&st)||st.st_size<64||st.st_size>1048576)exit(2);unsigned char*raw=malloc(st.st_size);long have=0;while(have<st.st_size){long n=read(fd,raw+have,st.st_size-have);if(n<=0)exit(2);have+=n;}close(fd);Elf64_Ehdr*e=(void*)raw;if(memcmp(e->e_ident,ELFMAG,4)||e->e_machine!=EM_X86_64||e->e_type!=ET_DYN||e->e_phnum>16||e->e_phoff+e->e_phnum*sizeof(Elf64_Phdr)>st.st_size)exit(2);Elf64_Phdr*p=(void*)(raw+e->e_phoff);size_t size=0;for(int i=0;i<e->e_phnum;i++)if(p[i].p_type==PT_LOAD){if(p[i].p_offset+p[i].p_filesz>st.st_size||p[i].p_filesz>p[i].p_memsz)exit(2);size_t n=(p[i].p_vaddr+p[i].p_memsz+4095)&~4095ull;if(n>size)size=n;}if(size>1048576||at<0||at>=size)exit(2);unsigned char*map=mmap(0,size,PROT_NONE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);if(map==MAP_FAILED)exit(2);for(int i=0;i<e->e_phnum;i++)if(p[i].p_type==PT_LOAD){size_t lo=p[i].p_vaddr&~4095ull,hi=(p[i].p_vaddr+p[i].p_memsz+4095)&~4095ull;if(mprotect(map+lo,hi-lo,PROT_READ|PROT_WRITE))exit(2);memcpy(map+p[i].p_vaddr,raw+p[i].p_offset,p[i].p_filesz);int prot=0;if(p[i].p_flags&PF_R)prot|=PROT_READ;if(p[i].p_flags&PF_W)prot|=PROT_WRITE;if(p[i].p_flags&PF_X)prot|=PROT_EXEC;if((prot&(PROT_WRITE|PROT_EXEC))==(PROT_WRITE|PROT_EXEC)||mprotect(map+lo,hi-lo,prot))exit(2);}free(raw);return map+at;}
int main(int argc,char**argv){if(argc!=6)return 2;int lane=atoi(argv[1]),n=atoi(argv[2]),shared=atoi(argv[3]);if(n<1||n>8)return 2;sov=load(argv[4],strtol(argv[5],0,10));cpu_set_t set;sched_getaffinity(0,sizeof set,&set);int cpus[CPU_SETSIZE],nc=0;for(int i=0;i<CPU_SETSIZE;i++)if(CPU_ISSET(i,&set))cpus[nc++]=i;if(nc<1)return 5;pthread_barrier_init(&ready,0,n+1);pthread_barrier_init(&start,0,n+1);pthread_t th[8];struct arg a[8];for(int i=0;i<n;i++){a[i]=(struct arg){.cpu=cpus[i%nc],.lane=lane,.index=i,.shared=shared};if(pthread_create(th+i,0,worker,a+i))return 3;}pthread_barrier_wait(&ready);uint64_t s=now();pthread_barrier_wait(&start);for(int i=0;i<n;i++)pthread_join(th[i],0);uint64_t elapsed=now()-s;long sum=0,total=0;for(int i=0;i<n;i++){sum+=a[i].sum;if(a[i].pid!=getpid()||a[i].tid==getpid())return 6;for(int j=0;j<i;j++)if(a[j].tid==a[i].tid)return 6;}for(int i=0;i<(shared?1:n);i++)total+=cells[i][0];long ops=n*100000L,want=shared?ops*(ops-1)/2:n*100000L*99999/2;if(total!=ops||sum!=want)return 7;printf("%lu %ld %ld",elapsed,total,sum);for(int i=0;i<n;i++)printf(" %ld",a[i].tid);puts("");return 0;}
'''
def sha(b):return hashlib.sha256(b).hexdigest()
def run(cmd):return subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=ROOT,capture_output=True,timeout=18)
def atomic_xadd64_at(data, at):
    """Recognize one complete LOCK REX.W XADD memory instruction.

    REX.R/B/X may name high registers. ModRM register operands are invalid
    with LOCK; SIB and displacement bytes must be present before acceptance.
    This is the worker's opcode check, not a general x86 instruction decoder.
    """
    if at < 0 or at + 5 > len(data):
        return 0
    if data[at] != 0xf0 or not 0x48 <= data[at + 1] <= 0x4f:
        return 0
    if data[at + 2:at + 4] != b"\x0f\xc1":
        return 0
    modrm = data[at + 4]
    mode, base = modrm >> 6, modrm & 7
    if mode == 3:
        return 0
    end = at + 5
    if base == 4:
        if end == len(data):
            return 0
        sib = data[end]
        end += 1
        if mode == 0 and sib & 7 == 5:
            end += 4
    elif mode == 0 and base == 5:
        end += 4
    if mode == 1:
        end += 1
    elif mode == 2:
        end += 4
    return end - at if end <= len(data) else 0

def entry(data):
    ep=struct.unpack_from('<Q',data,24)[0]
    # Decode only the documented straight-line startup instructions. A new
    # CSPRNG seed call may precede the two ABI argument reloads.
    assert data[ep:ep+4]==bytes.fromhex('f30f1efa'),data[ep:ep+40].hex()
    args=ep+4
    if data[args]==0xe8:
        seed=args+5+struct.unpack_from('<i',data,args+1)[0]
        assert 0<=seed<len(data) and data[seed:seed+4]==bytes.fromhex('f30f1efa')
        args+=5
    elif data[args:args+5]==bytes.fromhex('0f1f440000'):
        # Exact five-byte NOP emitted when no live task needs a seed.
        args+=5
    reload=bytes.fromhex('488b3c24488d742408')
    assert data[args:args+9]==reload,data[ep:ep+50].hex()
    call=args+9
    if data[call]==0xe8 and data[call+5:call+14]==reload and data[call+14]==0xe8:
        call+=14
    else:
        assert data[call:call+3]==bytes.fromhex('5756e8') and data[call+7:call+10]==bytes.fromhex('5e5fe8'),data[ep:ep+50].hex()
        call+=9
    at=call+5+struct.unpack_from('<i',data,call+1)[0]
    assert data[at:at+4]==bytes.fromhex('f30f1efa') and any(atomic_xadd64_at(data,j) for j in range(at,len(data)))
    return at

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--repeat',type=int,default=5);ap.add_argument('--verify-only',action='store_true');ap.add_argument('--output');a=ap.parse_args();resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0));cc=ROOT/a.compiler;rows=[]
    affinity=sorted(os.sched_getaffinity(0))
    topology={}
    for cpu in affinity:
        siblings=Path(f'/sys/devices/system/cpu/cpu{cpu}/topology/core_cpus_list').read_text().strip()
        assert siblings,('empty CPU topology',cpu)
        topology.setdefault(siblings,[]).append(cpu)
    with tempfile.TemporaryDirectory(prefix='sov-contention-') as td:
        t=Path(td);src=t/'worker.sov';src.write_text(SOV);img=t/'worker';p=run([cc,src,'-o',img]);assert p.returncode==0,(p.returncode,p.stderr);data=img.read_bytes();at=entry(data);cs=t/'host.c';cs.write_text(C);host=t/'host';p=run(['gcc','-O3','-march=native','-pthread',cs,'-o',host]);assert p.returncode==0,p.stderr
        for shared in (False,True):
            for threads in (1,2,4,8):
                samples={'sov':[],'gcc':[]};tids={k:[] for k in samples}
                for i in range(1 if a.verify_only else a.repeat):
                    for lane in list(samples)[::1 if i%2==0 else -1]:
                        p=run([host,int(lane=='sov'),threads,int(shared),img,at]);assert p.returncode==0,(shared,threads,lane,p.returncode,p.stderr,p.stdout);vals=list(map(int,p.stdout.split()));ns,total,checksum=vals[:3];assert len(vals[3:])==threads and len(set(vals[3:]))==threads and total==threads*100000;samples[lane].append(ns);tids[lane].append(vals[3:])
                med={k:statistics.median(v) for k,v in samples.items()};rows.append(dict(threads=threads,shared=shared,status='verified',worker_cpu_affinity=[affinity[i%len(affinity)] for i in range(threads)],oversubscribed=threads>len(affinity),operations=threads*100000,samples_ns=samples,median_ns=med,ratio=med['sov']/med['gcc'],operations_per_second={k:threads*100000*1e9/v for k,v in med.items()},linux_thread_ids=tids,unique_ticket_sum_verified=True));print(threads,'shared' if shared else 'separate',med,flush=True)
    report=dict(cpu_affinity=affinity,physical_cores=len(topology),cpu_siblings=topology,pin_policy='permitted logical CPUs in ascending order, shared cyclically when threads exceed CPUs',compiler_sha256=sha(cc.read_bytes()),source_sha256=sha(SOV.encode()),host_source_sha256=sha(C.encode()),sov_flags=[],gcc_flags=['-O3','-march=native','-pthread'],scope='Actual pthreads execute unchanged emitted Sovren worker, 100k seq-cst fetch-add each; barrier release, loops and joins timed; creation and mapping excluded',thread_lifecycle='C host supplies pthread lifecycle and maps emitted PIE PT_LOAD segments with W^X. No public Sovren thread/spawn runtime is claimed.',canonical_rule='New native worker fixture; missing November 17 8x100k source is not closed',rows=rows,passed=all(r['status']=='verified' for r in rows))
    if a.output:(ROOT/a.output).write_text(json.dumps(report,indent=2)+'\n')
    print(sum(r['status']=='verified' for r in rows),'actual thread contention rows')
    return 0 if report['passed'] else 1
if __name__=='__main__':raise SystemExit(main())
