#!/usr/bin/env python3
"""Measure complete signed Mach-O files, including their code signatures."""
import argparse,hashlib,json,os,platform,statistics,subprocess,tempfile,time
from pathlib import Path
import build_macho
from agent8_macho_gate import inspect
ROOT=Path(__file__).resolve().parents[2]
TARGETS={"macos":12288,"macos-arm64":36864}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output",type=Path,required=True)
    a=ap.parse_args()
    source=ROOT/"tools/verification/fixtures/ci-hello.sov"
    rows=[]
    with tempfile.TemporaryDirectory(prefix="sov-z4-") as td:
        for target,ceiling in TARGETS.items():
            driver=Path(td)/target
            build=build_macho.build(target,driver)
            image=ROOT/"tools/fast/evidence/artifacts"/("z4-"+target+"-hello")
            image.parent.mkdir(parents=True,exist_ok=True)
            samples=[]
            for _ in range(3):
                start=time.monotonic_ns()
                subprocess.run([str(driver),str(source),"-o",str(image)],cwd=ROOT,check=True,timeout=15,capture_output=True)
                samples.append((time.monotonic_ns()-start)/1e6)
            info=inspect(image.read_bytes(),build_macho.TARGETS[target])
            assert info["bytes"]<=ceiling,(target,info["bytes"],ceiling)
            assert info["signature_bytes"]==116+32*info["sha256_pages_checked"]
            rows.append(dict(target=target,build=build,artifact_path=str(image.relative_to(ROOT)),
                signed_size_target_bytes=ceiling,samples_ms=samples,median_ms=statistics.median(samples),
                signature=info,native_macos_verified=False))
    receipt=dict(schema=1,item="Z4",date="2026-11-28",
        command="taskset -c 0 python3 -B tools/fast/z4_gate.py --output tools/fast/evidence/Z4-2026-11-28.json",
        source_sha256=sha(ROOT/"tools/fast/native_core.sov"),
        arm64_source_sha256=sha(ROOT/"tools/fast/native_core_arm64.sov"),
        compiler_sha256=sha(ROOT/"compilers/linux/compiler"),fixture_sha256=sha(source),
        host=platform.platform(),cpu_pin=sorted(os.sched_getaffinity(0)),sample_count=3,rows=rows,
        status="VERIFIED_SIGNED_MACHO_GATE",native_macos_status="CI_REQUIRED",
        scope="Full signed writer artifacts and every SHA-256 page hash; Apple signing and execution are separately measured by macos_guest.py.")
    a.output.write_text(json.dumps(receipt,indent=2)+"\n")
    print(json.dumps({x["target"]:dict(bytes=x["signature"]["bytes"],signature=x["signature"]["signature_bytes"],target=x["signed_size_target_bytes"]) for x in rows}))
if __name__=="__main__":main()
