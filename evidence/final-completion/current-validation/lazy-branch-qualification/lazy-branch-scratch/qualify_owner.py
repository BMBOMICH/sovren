from pathlib import Path
import importlib.util,sys
R=Path('/root/sovren-fast');D=Path(__file__).resolve().parent
p=D/'owner-bench-matching.py'
s=(R/'tests/tccbench/bench.py').read_text().replace('ROOT = Path(__file__).resolve().parents[2]', 'ROOT = Path("/root/sovren-fast")')
s=s.replace("source = ROOT / 'tools/fast/native_core.sov'", 'source = Path('+repr(str(D/'native_core.sov'))+')')
p.write_text(s)
sys.argv=[str(p),'--compiler',str(D/'scratch5'),'--output',str(D/'tcc-owner.json')]
spec=importlib.util.spec_from_file_location('matching_owner',p);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
raise SystemExit(m.main())
