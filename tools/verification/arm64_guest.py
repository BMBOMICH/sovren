#!/usr/bin/env python3
"""Run bounded ARM64 command batches in an actual Linux kernel under full-system QEMU."""

from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path, PurePosixPath
import resource
import shutil
import stat
import struct
import subprocess
import tempfile
import time

from kernel_seccomp import newc

INIT = Path(__file__).with_name("arm64_guest_init.c")
MAX_CASES = 4096
MAX_FILE = 16 << 20
MAX_MAILBOX = 64 << 20


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _cap_child(memory: int, filesize: int) -> None:
    for key, cap in ((resource.RLIMIT_AS, memory), (resource.RLIMIT_FSIZE, filesize),
                     (resource.RLIMIT_CORE, 0)):
        _, ceiling = resource.getrlimit(key)
        cap = min(cap, ceiling) if ceiling >= 0 else cap
        resource.setrlimit(key, (cap, ceiling))


def _job_path(name: str) -> str:
    p = PurePosixPath(name)
    if not p.parts or p.is_absolute() or ".." in p.parts or str(p) != name:
        raise ValueError(f"expected canonical path relative to the guest job: {name!r}")
    return str(PurePosixPath("/job") / p)


def _plan(commands: list[list[str]], exports: list[str], command_timeout: int,
          requires: list[int | None] | None = None) -> bytes:
    if not 1 <= len(commands) <= MAX_CASES or len(exports) > MAX_CASES:
        raise ValueError("empty or oversize guest plan")
    # CLI timeouts may arrive as integral floats (e.g. 15.0). The plan
    # protocol uses integer seconds; never emit a float or round a deadline.
    if (type(command_timeout) not in (int, float)
            or not 1 <= command_timeout <= 120
            or int(command_timeout) != command_timeout):
        raise ValueError("guest command timeout must be integral 1..120 seconds")
    command_timeout = int(command_timeout)
    if requires is None:
        requires = [None] * len(commands)
    if len(requires) != len(commands):
        raise ValueError("guest dependency population differs from commands")
    for index, prior in enumerate(requires):
        if prior is not None and (type(prior) is not int or not 0 <= prior < index):
            raise ValueError("guest command dependency must name an earlier command")
    lines = ["SOVREN-PLAN-2", str(len(commands))]
    for cmd, prior in zip(commands, requires):
        if not 1 <= len(cmd) <= 256 or not cmd[0].startswith("/job/"):
            raise ValueError(f"expected argv with a job executable: {cmd!r}")
        _job_path(cmd[0][len("/job/"):])
        lines.extend((str(len(cmd)), str(command_timeout), str(prior if prior is not None else -1), *cmd))
    lines += [str(len(exports)), *map(_job_path, exports)]
    encoded = [line.encode() for line in lines]
    if any(len(line) > 65535 or b"\x00" in line or b"\n" in line or b"\r" in line for line in encoded):
        raise ValueError("oversize argument or unsupported framing byte")
    return b"\n".join(encoded) + b"\n"


def _statuses(serial: bytes, count: int, requires: list[int | None] | None = None) -> tuple[list[dict], int]:
    rows = []
    size = None
    for line in serial.splitlines():
        if not line.startswith(b"SOVREN-VM "):
            continue
        fields = line.decode("ascii").split()
        if size is not None:
            raise ValueError("data after guest completion")
        if fields[1] == "DONE" and len(fields) == 3:
            size = int(fields[2])
        elif fields[1] == "RESULT" and len(fields) == 5:
            n, kind, code = int(fields[2]), fields[3], int(fields[4])
            valid = (kind == "exit" and 0 <= code <= 255
                     or kind == "signal" and 0 < code <= 64
                     or kind == "timeout" and code == 124
                     or kind == "skipped" and code == 125)
            if n != len(rows) or n >= count or not valid:
                raise ValueError(f"invalid guest process status: {line!r}")
            prior = requires[n] if requires is not None else None
            blocked = prior is not None and not (rows[prior]['status'] == 'exit' and rows[prior]['rc'] == 0)
            if (kind == 'skipped') != blocked:
                raise ValueError('guest dependency status contradicts prior command')
            rows.append(dict(status=kind, rc=-code if kind == "signal" else code))
        else:
            raise ValueError(f"invalid guest message: {line[:160]!r}")
    if size is None or not 1 <= size <= MAX_MAILBOX or len(rows) != count:
        raise ValueError("incomplete guest reply")
    return rows, size


def _captured(packet: bytes, rows: list[dict], count: int) -> list[bytes | None]:
    at = 0

    def read(optional: bool = False) -> bytes | None:
        nonlocal at
        if at + 8 > len(packet):
            raise ValueError("truncated guest artifact header")
        size = struct.unpack_from("<Q", packet, at)[0]
        at += 8
        if size == (1 << 64) - 1 and optional:
            return None
        if not 0 <= size <= MAX_FILE or at + size > len(packet):
            raise ValueError("truncated or oversized guest artifact")
        data = packet[at:at + size]
        at += size
        return data

    for row in rows:
        row.update(stdout=read(), stderr=read())
    artifacts = [read(optional=True) for _ in range(count)]
    if packet[at:] != b"SOVRENVM1":
        raise ValueError("invalid guest artifact completion")
    return artifacts


def run_guest(*, kernel: Path, inputs: dict[str, Path], commands: list[list[str]],
              exports: list[str], evidence: Path, command_timeout: int = 15,
              timeout: int = 120, qemu: str = "qemu-system-aarch64",
              requires: list[int | None] | None = None,
              system_inputs: dict[str, Path] | None = None) -> tuple[list[dict], list[bytes | None]]:
    """Run an isolated guest; preserve transport and identity even if parsing fails."""
    plan = _plan(commands, exports, command_timeout, requires)
    evidence.mkdir(parents=True, exist_ok=False)
    (evidence / "plan.txt").write_bytes(plan)
    realtime_ns = time.time_ns()
    clock_data = f"{realtime_ns // 1000000000} {realtime_ns % 1000000000}\n".encode()
    base = [
        ("dev", stat.S_IFDIR | 0o755, b"", 0, 0),
        ("dev/console", stat.S_IFCHR | 0o600, b"", 5, 1),
        ("dev/null", stat.S_IFCHR | 0o666, b"", 1, 3),
        ("proc", stat.S_IFDIR | 0o555, b"", 0, 0),
        ("sys", stat.S_IFDIR | 0o555, b"", 0, 0),
        ("tmp", stat.S_IFDIR | 0o1777, b"", 0, 0),
        ("captures", stat.S_IFDIR | 0o700, b"", 0, 0),
        ("plan", stat.S_IFREG | 0o444, plan, 0, 0),
        ("clock", stat.S_IFREG | 0o444, clock_data, 0, 0),
    ]
    directories = {"job"}
    files = []
    identity = {}
    total = 0
    entries = [(_job_path(name)[1:], name, Path(source)) for name, source in inputs.items()]
    for name, source in (system_inputs or {}).items():
        system = PurePosixPath(name)
        if (not system.is_absolute() or str(system) != name or '..' in system.parts
                or not (name.startswith('/lib/') or name.startswith('/usr/lib/'))):
            raise ValueError('system guest input must be a canonical loader/library path: ' + repr(name))
        entries.append((name[1:], name, Path(source)))
    if len({dest for dest, _, _ in entries}) != len(entries):
        raise ValueError('duplicate guest input path')
    for dest, name, source in sorted(entries):
        mode = source.stat().st_mode
        if not stat.S_ISREG(mode):
            raise ValueError(f"only regular input files are allowed: {source}")
        total += source.stat().st_size
        if total > 128 << 20:
            raise ValueError("guest input files exceed aggregate limit")
        data = source.read_bytes()
        for parent in PurePosixPath(dest).parents:
            if parent.parts:
                directories.add(str(parent))
        access = 0o755 if stat.S_IMODE(mode) & 0o111 else 0o644
        files.append((dest, stat.S_IFREG | access, data, 0, 0))
        identity[name] = dict(path=str(source), bytes=len(data), sha256=digest(data), mode=oct(access))
    if directories.intersection(f[0] for f in files) or len(exports) != len(set(exports)):
        raise ValueError("overlapping guest paths")
    with tempfile.TemporaryDirectory(prefix="sov-arm64-vm-") as td:
        work = Path(td)
        init = work / "init"
        kernel_data = kernel.read_bytes()
        image = work / "Image"
        image.write_bytes(gzip.decompress(kernel_data) if kernel_data.startswith(b"\x1f\x8b") else kernel_data)
        cc = shutil.which("aarch64-linux-gnu-gcc")
        runner = shutil.which(qemu)
        if not cc or not runner:
            raise ValueError("cross GCC and full-system AArch64 QEMU are required")
        build = [cc, "-Os", "-static", "-s", "-Wall", "-Wextra", "-Werror", str(INIT), "-o", str(init)]
        result = subprocess.run(build, check=False, timeout=30, capture_output=True,
                                preexec_fn=lambda: _cap_child(1 << 30, 16 << 20))
        (evidence / "init-build.stdout").write_bytes(result.stdout)
        (evidence / "init-build.stderr").write_bytes(result.stderr)
        meta = dict(
            scope="AArch64 Linux guest kernel under QEMU TCG; no native hardware claim",
            commands=commands, exports=exports, requires=requires, plan_format="SOVREN-PLAN-2",
            command_timeout_s=command_timeout,
            session_timeout_s=timeout, inputs=identity, plan_sha256=digest(plan),
            realtime_clock=dict(host_snapshot_ns=realtime_ns, input_sha256=digest(clock_data),
                                policy="CLOCK_REALTIME initialized from the recorded host snapshot before job children start"),
            init_build=dict(argv=build, rc=result.returncode, source_sha256=digest(INIT.read_bytes()),
                            compiler_sha256=digest(Path(cc).read_bytes())),
            kernel=dict(path=str(kernel), sha256=digest(kernel_data), boot_image_sha256=digest(image.read_bytes())),
        )
        metadata = evidence / "runner.json"
        try:
            result.check_returncode()
            rd = work / "initrd.gz"
            init_data = init.read_bytes()
            rd.write_bytes(newc([*base, *((p, stat.S_IFDIR | (0o1777 if p == "job" else 0o755), b"", 0, 0)
                                   for p in sorted(directories)),
                                 *files, ("init", stat.S_IFREG | 0o755, init_data, 0, 0)]))
            outbox = work / "result-disk.raw"
            with outbox.open("xb") as disk:
                disk.truncate(MAX_MAILBOX)
            args = [runner, "-machine", "virt", "-cpu", "max", "-accel", "tcg",
                    "-m", "512", "-smp", "1", "-nographic", "-no-reboot", "-nic", "none",
                    "-drive", f"file={outbox},if=none,format=raw,id=results",
                    "-device", "virtio-blk-device,drive=results",
                    "-kernel", str(image), "-initrd", str(rd), "-append",
                    "console=ttyAMA0 rdinit=/init panic=-1 quiet"]
            meta.update(init_sha256=digest(init_data), initrd_sha256=digest(rd.read_bytes()),
                        qemu=dict(argv=args, sha256=digest(Path(runner).read_bytes())))
            serial = evidence / "serial.log"
            with serial.open("wb") as output:
                boot = subprocess.run(args, stdin=subprocess.DEVNULL, stdout=output,
                                      stderr=subprocess.STDOUT, timeout=timeout,
                                      preexec_fn=lambda: _cap_child(2 << 30, 128 << 20))
            meta["qemu"]["rc"] = boot.returncode
            boot.check_returncode()
            rows, used = _statuses(serial.read_bytes(), len(commands), requires)
            with outbox.open("rb") as disk:
                packet = disk.read(used)
            (evidence / "mailbox.bin").write_bytes(packet)
            meta.update(mailbox_bytes=len(packet), mailbox_sha256=digest(packet))
            artifacts = _captured(packet, rows, len(exports))
            meta["complete_reply"] = True
            return rows, artifacts
        except Exception as e:
            meta.update(complete_reply=False, error=repr(e))
            raise
        finally:
            metadata.write_text(json.dumps(meta, sort_keys=True, indent=2) + "\n")
