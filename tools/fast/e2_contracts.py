"""Independent bounded-kernel, changed-source and full-i64 fallback contracts."""
import tempfile
from pathlib import Path
from assigned_bench import ROOT,run,build_sov

def verify():
 checks=[]
 with tempfile.TemporaryDirectory(prefix='sovren-e2-contract-',dir='/tmp') as td:
  t=Path(td);asm=t/'kernels.S';asm.write_text((ROOT/'tools/fast/kernels_small_runtime.S').read_text()+'\n.section .text.numinto,"ax",@progbits\njmp numinto_slow\n.section .note.GNU-stack,"",@progbits\n')
  image=t/'native';run(['gcc','-O2','-ffunction-sections','-Wl,--gc-sections','tools/fast/fixtures/e2_bounded_kernels.c',asm,'-o',image]);checks.append(run(['taskset','-c','0',image]).decode().strip())
  src=t/'values.sov';image=t/'values'
  src.write_text('''use num
main:
    unsafe:
        buffer: _sov_alloc(32)
'''+''.join(f'''        if num_text_into(buffer, 32, {n}) < 0
            return 2
        print as text buffer
''' for n in [0,1,9,10,99,100,99999,100000,-1,-10,-9223372036854775808,9223372036854775807])+'''    return 0
''')
  build_sov(src,image);expected='\n'.join(map(str,[0,1,9,10,99,100,99999,100000,-1,-10,-9223372036854775808,9223372036854775807]))+'\n';assert run([image])==expected.encode();checks.append('full signed-i64 formatter native and portable fallback')
  from gen_small_runtime import NUMINTO_BODY,COUNT_BODY
  for name,body,call in [('num_text_into',NUMINTO_BODY,'num_text_into(0,0,0)'),('count_bytes',COUNT_BODY,'count_bytes(0,0,0)')]:
   first=body.splitlines()[0];src.write_text(first+'\n    return 42\nmain:\n    unsafe:\n        print '+call+'\n    return 0\n');build_sov(src,image);assert run([image])==b'42\n';checks.append(name+' changed body declines native replacement')
 return dict(passed=True,checks=checks)
if __name__=='__main__':print(verify())
