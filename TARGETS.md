# Targets

`compilers/registry.json` retains 39 target IDs. The target ID names the
output format and ABI; the driver may be hosted on a different OS.
Older registry certifications refer to historical artifact hashes.

| Driver | Host used | Current scope |
| --- | --- | --- |
| Linux x86-64 | WSL2 Linux kernel | Self-host, native corpus, Goose, loader and CLI |
| Linux ARM64 | QEMU Linux user mode | Self-host, native corpus under emulation, atomics, source loading |
| Windows x64 | Windows | Packaged prebuilt driver; build and run hello |
| Other retained targets | See the evidence | Native target OS execution remains unverified |

Use `sov targets` for driver routing names. For fresh details, see
[the final verification matrix](FINAL_VERIFICATION_MATRIX.md).
