from pathlib import Path
import os, subprocess, sys
R=Path(__file__).resolve().parents[1]
for name in ['build_wasm_helpers.py','build_native_wasm.py','integrate_full_frontend.py','bootstrap_wasm_frontend.py','register_full_wasm.py']:
    subprocess.run([sys.executable,R/'tools/wasm'/name],cwd=R,check=True)
