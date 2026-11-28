# Compiler repair qualification

These tools record compiler builds, generated program output and repeated
self-compilation. They do not measure translation speed.

Use Python 3 on Linux with QEMU user/system emulation, an AArch64 GCC cross
toolchain, and Unicorn installed. Set `SOVREN_ROOT` to this project and
`SOVRENOS_ROOT` to the separate SovrenOS project when running OS checks.
Modeled operating-system interfaces are identified in their reports; these
checks do not establish native platform/device support.

The reports are under `work/repair/resume/`. No translations are retained or
reused between compiler invocations. Generated files are verification artifacts.

Examples:

```
python3 tools/qualification/qualify_arm_final_resume.py
python3 tools/qualification/qualify_arm_final_resume.py --shared-only
python3 tools/qualification/qualify_menuetos_resume.py --qemu
python3 tools/qualification/qualify_apple_qemu_resume.py --target arm64_32
python3 tools/qualification/qualify_foreign_cpu_cases.py --targets freebsd
python3 tools/qualification/qualify_foreign_cpu_self.py --targets freebsd
python3 tools/qualification/check_sovrenos_paging_native_resume.py
python3 tools/qualification/check_sxe_loader_native_resume.py
python3 tools/qualification/qualify_prefault_resume.py
```

The QEMU Darwin/Menuet loaders must first be compiled from the accompanying C
sources into the paths expected by their scripts. They are verification hosts;
shipping SovrenOS loader/paging behavior is Sovren code under its kernel folder.

Native SovrenOS final qualification (run heavy checks serially):

```
python3 tools/qualification/qualify_prefault_resume.py
python3 tools/qualification/qualify_native_program_resume.py
python3 tools/qualification/qualify_native_volume_resume.py
python3 tools/qualification/qualify_native_volume_edges_resume.py
python3 tools/qualification/qualify_shipping_native_resume.py
python3 tools/qualification/qualify_package_builder_resume.py
```

The volume builder and boot builder are compiled afresh. Disk images remain in the home cache directory.

