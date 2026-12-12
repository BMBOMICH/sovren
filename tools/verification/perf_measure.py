"""Report fresh process samples and keep compiler failures out of comparisons."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import platform
import random
import shutil
import signal
import statistics
import struct
import subprocess
import time

from common import ROOT

LAUNCH = Path(__file__).with_name("perf_launch.c")
SEED = 0x4D3134
CAPTURE = 16 << 20


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def file_id(path: Path) -> dict:
    return dict(path=str(path.absolute()), resolved=str(path.resolve()),
                bytes=path.stat().st_size, sha256=sha(path))


def artifact(path: Path) -> dict:
    """Describe a deployment without conflating a file with resident memory."""
    b = path.read_bytes()
    if b[:6] != b"\x7fELF\x02\x01" or len(b) < 64:
        raise ValueError("expected a complete little-endian ELF64 artifact")
    typ, machine = struct.unpack_from("<HH", b, 16)
    off = struct.unpack_from("<Q", b, 32)[0]
    width, count = struct.unpack_from("<HH", b, 54)
    if width != 56 or not 0 < count <= 128 or off + width * count > len(b):
        raise ValueError("invalid ELF program header extent")
    loads = []
    stack = interp = relro = False
    for n in range(count):
        tag, flags, p, va, _, size, memory, align = struct.unpack_from("<IIQQQQQQ", b, off + n * width)
        # An empty PT_LOAD can name a page beyond EOF without reading it.
        if size and (size > len(b) or p > len(b) - size):
            raise ValueError("truncated ELF segment")
        if tag == 1:
            if size > memory:
                raise ValueError("invalid ELF mapped extent")
            loads.append(dict(file_offset=p, virtual_address=va, file_bytes=size,
                              mapped_extent_bytes=memory, flags=flags, align=align))
        if tag == 0x6474E551:
            stack = not (flags & 1)
        interp |= tag == 3
        relro |= tag == 0x6474E552
    if machine != 62 or not loads or not any(s["flags"] & 1 for s in loads):
        raise ValueError("expected executable Linux x86-64 ELF")
    return dict(**file_id(path), machine=machine, elf_type=typ, pie=typ == 3,
                explicit_nx_stack=bool(stack), relro=relro, dynamic_interpreter=interp,
                no_wx_segment=all(s["flags"] & 3 != 3 for s in loads), loads=loads)


def summary(ns: list[int]) -> dict:
    if not ns or any(not isinstance(v, int) or v <= 0 for v in ns):
        raise ValueError("samples must be a nonempty collection of positive elapsed times")
    med = statistics.median(ns)
    return dict(raw_samples_ns=ns, median_ns=med, min_ns=min(ns), max_ns=max(ns),
                mad_ns=statistics.median(abs(x-med) for x in ns))


def paired(left: list[int], right: list[int], seed: int = SEED) -> dict:
    if len(left) != len(right) or not left or any(v <= 0 for v in (*left,*right)):
        raise ValueError("complete positive samples required on both sides of a pair")
    rng = random.Random(seed)
    n = len(left)
    estimates = []
    for _ in range(2000):
        sample = rng.choices(range(n), k=n)
        estimates.append(statistics.median(left[i] for i in sample) /
                         statistics.median(right[i] for i in sample))
    estimates.sort()
    return dict(ratio_of_medians=statistics.median(left)/statistics.median(right),
                paired_round_ratios=[x/y for x,y in zip(left,right)],
                paired_percentile_bootstrap_95=[estimates[49],estimates[1949]],
                method="resample whole paired rounds, 2000 resamples, fixed seed; descriptive at small n",
                bootstrap_seed=seed)


def orders(labels: list[str], n: int, seed: int = SEED) -> list[list[str]]:
    if not labels or len(set(labels)) != len(labels) or not 1 <= n <= 31:
        raise ValueError("unique labels and 1..31 repetitions required")
    rng = random.Random(seed)
    ordered = []
    for _ in range(n):
        r = list(labels)
        rng.shuffle(r)
        ordered.append(r)
    return ordered


def _stream(raw: bytes, saved: Path | None = None) -> dict:
    return dict(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest(),
                hex=raw.hex(), file=str(saved) if saved else None)


def _members(pgid: int, observer_pid: int) -> tuple[int,int]:
    """Sample live members of the launcher process group, excluding it."""
    total = count = 0
    for p in Path("/proc").glob("[0-9]*/stat"):
        try:
            pid = int(p.parent.name)
            fields = p.read_text().rsplit(") ", 1)[1].split()
            if pid != observer_pid and int(fields[2]) == pgid:
                total += max(0, int(fields[21])) * os.sysconf("SC_PAGE_SIZE")
                count += 1
        except (ValueError, IndexError, OSError):
            continue
    return total, count


class Measure:
    def __init__(self, scratch: Path, evidence: Path | None, cc: Path):
        self.scratch = scratch
        self.evidence = evidence
        if evidence is not None:
            evidence.mkdir(parents=True, exist_ok=False)
        self.launcher = scratch / "launch"
        self.helper_command = [str(cc), "-O2", "-Wall", "-Wextra", "-Werror",
                               str(LAUNCH), "-o", str(self.launcher)]
        result = subprocess.run(self.helper_command, cwd=ROOT, capture_output=True, timeout=15)
        self.helper_build = dict(argv=self.helper_command, rc=result.returncode,
                                 stdout=_stream(result.stdout), stderr=_stream(result.stderr),
                                 source=file_id(LAUNCH))
        self.helper_ok = result.returncode == 0 and self.launcher.is_file()
        if self.helper_ok:
            self.helper_build["image"] = self.keep(self.launcher, "launcher")
        self.host = dict(system=platform.system(), kernel=platform.release(),
                         arch=platform.machine(), python=platform.python_version(),
                         pinned_affinity=sorted(os.sched_getaffinity(0)), worker_policy="one selected logical CPU")
        cpu_info = Path("/proc/cpuinfo")
        if cpu_info.is_file():
            data = cpu_info.read_bytes()
            self.host["cpuinfo_sha256"] = hashlib.sha256(data).hexdigest()
            self.host["cpu"] = next((line.split(":",1)[1].strip() for line in data.decode().splitlines()
                                     if line.startswith("model name")), None)
            if evidence is not None:
                (evidence/"cpuinfo").write_bytes(data)
        self.samples = []

    def keep(self, file: Path, label: str) -> dict:
        result = file_id(file)
        if self.evidence is not None:
            target = self.evidence / label
            shutil.copy2(file, target)
            result["retained_file"] = str(target)
        return result

    def work(self, label: str) -> Path:
        path = self.scratch / label
        path.mkdir()
        return path

    def execute(self, argv, label, *, observe_tree=False, timeout=15) -> tuple[dict, bytes, bytes]:
        d = self.work("attempt-" + label)
        home, temp, cache = d/"home", d/"tmp", d/"cache"
        for folder in (home,temp,cache):
            folder.mkdir()
        env = dict(PATH=os.defpath, LC_ALL="C", LANG="C", TZ="UTC", HOME=str(home),
                   TMPDIR=str(temp), XDG_CACHE_HOME=str(cache), CCACHE_DISABLE="1",
                   ZIG_LOCAL_CACHE_DIR=str(cache/"zig-local"), ZIG_GLOBAL_CACHE_DIR=str(cache/"zig-global"),
                   CARGO_HOME=str(cache/"cargo"), PYTHONDONTWRITEBYTECODE="1")
        stdout_path, stderr_path = d/"stdout", d/"stderr"
        command = [str(self.launcher),str(stdout_path),str(stderr_path),*map(str,argv)]
        row = dict(label=label, argv=list(map(str,argv)), launcher_argv=command, cwd=str(ROOT), env=env,
                   cache_before_entries=sum(1 for _ in cache.rglob("*")),
                   rc=None, timer_rc=None)
        observations = []
        start = time.monotonic()
        try:
            with subprocess.Popen(command,cwd=ROOT,env=env,stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True) as proc:
                try:
                    if observe_tree:
                        while proc.poll() is None and time.monotonic() - start < timeout:
                            rss,count = _members(proc.pid,proc.pid)
                            observations.append(dict(elapsed_ns=int((time.monotonic()-start)*1e9),
                                                     members=count,sum_rss_bytes=rss))
                            time.sleep(0.001)
                    limit = max(0.001, timeout-(time.monotonic()-start))
                    output,err = proc.communicate(timeout=limit)
                except (subprocess.TimeoutExpired, KeyboardInterrupt):
                    try:
                        os.killpg(proc.pid,signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    proc.communicate(timeout=2)
                    raise
                row["timer_rc"] = proc.returncode
                row["timer_stdout"] = _stream(output)
                row["timer_stderr"] = _stream(err)
                if proc.returncode==0 and not err:
                    rc, ns, user, sys, max_rss = map(int,output.split())
                    if ns>0 and min(user,sys,max_rss)>=0:
                        row.update(rc=rc,wall_ns=ns,user_us=user,system_us=sys,
                                   wait4_max_individual_rss_bytes=max_rss*1024)
        except (subprocess.TimeoutExpired, OSError, ValueError) as e:
            row["error"] = repr(e)
        row["cache_after_entries"] = sum(1 for _ in cache.rglob("*"))
        if observe_tree:
            row["untimed_process_group_rss"] = dict(
                trace=observations,
                peak_lower_bound_bytes=max((r["sum_rss_bytes"] for r in observations),default=None),
                scope="sum of live group-member RSS excluding launcher; shared pages can count twice; sampling can miss peaks")
        blobs = []
        for kind,path in (("stdout",stdout_path),("stderr",stderr_path)):
            raw = path.read_bytes() if path.is_file() and path.stat().st_size <= CAPTURE else None
            if raw is None:
                row["error"] = "missing or oversized capture"
                row["rc"] = None
                raw = b""
            saved = self.evidence / f"{label}.{kind}" if self.evidence is not None else None
            if saved is not None:
                saved.write_bytes(raw)
            row[kind] = _stream(raw,saved)
            blobs.append(raw)
        self.samples.append(row)
        return row, *blobs


def correct(sample: tuple[dict,bytes,bytes], rc=0, out=b"", err=b"") -> bool:
    row,stdout,stderr=sample
    return (row["rc"], stdout, stderr) == (rc,out,err)


def tool(path: Path, version_flags=None) -> dict:
    record=file_id(path)
    if version_flags is not None:
        result=subprocess.run([path,*version_flags],cwd=ROOT,env={"PATH":os.defpath,"LC_ALL":"C"},
                              capture_output=True,timeout=10)
        record.update(version_argv=[str(path),*version_flags],version_rc=result.returncode,
                      version_stdout=result.stdout.decode(errors="replace"),
                      version_stderr=result.stderr.decode(errors="replace"))
    return record
