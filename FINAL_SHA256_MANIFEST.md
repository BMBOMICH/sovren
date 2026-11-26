# Final SHA-256 manifest

Snapshot refreshed for the 2026-11-27 Agent 1 process-random canary verification. Compiler executables are
hashed byte for byte. Text entries are normalized only for CRLF/LF
checkout differences. Release installs also verify
[release-files.json](release-files.json) and [sovren-libraries.lock](sovren-libraries.lock).

| Path | Bytes | SHA-256 |
| --- | ---: | --- |
| `bin/sov.py` | 18510 | `b554c2df56d6aac362b9042c78bede42d4c530b0f79765398778b58a2fec2d32` |
| `compilers/android/compiler` | 539592 | `830c1b6db13dd02187205db2027f9f0084502d587c019a6c0634c1b4d402ccd4` |
| `compilers/android/shared-object/compiler` | 531000 | `da933cd3164a33f4adf71000b973182a4235e82654766e0245cce547b91e49ae` |
| `compilers/apple/arm64_32/compiler` | 539880 | `bab87c3e8ae5560f9d5f3e41b30f0c9787d5ab06da0da033a97615699617fa4d` |
| `compilers/apple/arm64e/compiler` | 540344 | `b2127a45b533a1894fc85568dde5eb177a5008b2a1ae8c92326902606616ceac` |
| `compilers/apple/ios-simulator/compiler` | 540344 | `6243d4f7c032b42b3537345ac415e5eaf9601be8d171b6a4aa8939c426788f0d` |
| `compilers/apple/ios/compiler` | 540344 | `001100766c70ff55eb821b0e09092928b77ed493d9ef50987b9dd4a2664d161e` |
| `compilers/apple/macos-arm64/compiler` | 540344 | `2e9ab8d2e816339dbf9c0191a1207f2bc7585742f0814b4f1c5802715deee51f` |
| `compilers/apple/macos/compiler` | 184625 | `54e101a02cc9f62e7c202ddb809080511158ebcc2a0dd02ab106e79f2a8ba2e7` |
| `compilers/apple/tvos-simulator/compiler` | 540344 | `88c4b70ace2f421db7c4051e12a7f4131511e9f078d0512d11068bbc4aef6e1e` |
| `compilers/apple/tvos/compiler` | 540344 | `3b1f1c65f6d89b2c4f47daeda1442459341b34330bb16ebcafef4b3e23305fae` |
| `compilers/apple/visionos-simulator/compiler` | 540344 | `17a355b6775ff8b17773d21a9fbd164d31c9a84900dd4d7ef6d2b19bc1b1b486` |
| `compilers/apple/visionos/compiler` | 540344 | `8c3d215ca5eec458a087c52a7338a9b8f324870f5f496b4d133f34fb352b1228` |
| `compilers/apple/watchos-simulator/compiler` | 540344 | `0801a7dcae026ca21b415c369cf981400fa61b3745c2dc472e98a7a0e6168dd4` |
| `compilers/apple/watchos/compiler` | 540344 | `0d7553244fe7d6e5a25cee37d628d40a0559a93e08f7d96805771d773b1dcd12` |
| `compilers/linux/arm64-shared-object/compiler` | 531000 | `da933cd3164a33f4adf71000b973182a4235e82654766e0245cce547b91e49ae` |
| `compilers/linux/arm64/compiler` | 539592 | `830c1b6db13dd02187205db2027f9f0084502d587c019a6c0634c1b4d402ccd4` |
| `compilers/linux/arm64/compiler.arm64` | 436608 | `647a1c745bb2166e412d33cb7542ff4d5a05fa695a04b53e3170053f5b3761db` |
| `compilers/linux/compiler` | 626377 | `60d8f76cfea744e3ffff9324e4e3810c4de6bfdb3264bf4414367da95f739ea6` |
| `compilers/linux/compiler.old-cport` | 320304 | `4a2861c3502b18a10a4dd44f2fa69701a107146a52d7afcfa6603c1b589314e7` |
| `compilers/operating-systems/dragonfly/compiler` | 263495 | `fe25804416bbab0fa3c835296569de68961a5e7795b4ac81b266d14a81ab06ad` |
| `compilers/operating-systems/freebsd/compiler` | 263519 | `6590d3a514234e042d0ad54c856ca151326d1210fe31161e121c81cd8986dd6b` |
| `compilers/operating-systems/haiku/compiler` | 171217 | `89b059678b8e6252f16335feed2e08991d7f06019ada538f566955f7140ce786` |
| `compilers/operating-systems/illumos/compiler` | 263519 | `743de6bbde9a6ca853f6ee441b75c5b9f09ce77bd81fe418ae3dbf5186e5cf3c` |
| `compilers/operating-systems/menuetos/compiler` | 1393496 | `f712c3e90e938c7944a1df04b807c45bae69230262561fd9c918a4d04df4d3e8` |
| `compilers/operating-systems/netbsd/compiler` | 263519 | `1b6c91de04e988743c3196d748d846a9f4ae680c3c1640282e5a5a6d0118e531` |
| `compilers/operating-systems/openbsd/compiler` | 263519 | `c1a0c0c4d561b9fa693fa252f0f11df2be50585b7a7cec11d36066db5ab87f36` |
| `compilers/operating-systems/redox/compiler` | 263495 | `9ac25cd2a0110215f78890e7c1db269a3409f2746f6d4a02b63e148c246ba41a` |
| `compilers/operating-systems/serenityos/compiler` | 171112 | `aaf6ee14b6ac737d50ad05c5bb82a63bc7a781909df27e4c42bcbc1bf5e28f43` |
| `compilers/operating-systems/sovrenos/compiler` | 263495 | `dde786822243e4e17432d304f6e90d7231ff0f0076f8d0279e0decd44d67dd9f` |
| `compilers/webassembly/browser/compiler` | 1825840 | `9ef186e443406b1cde569b5b770aa7aa973df49e408eae6e3f314aa4f09025bd` |
| `compilers/webassembly/component-model/compiler` | 1825840 | `aa0627cea8ee6d8af034cd8fde692f594d45ef315bec7d48a24ac08815dada2c` |
| `compilers/webassembly/edge/compiler` | 1825840 | `840ff86944124d84a0589e3d726a697f648dc832f5c877cec5a225d7b00f624e` |
| `compilers/webassembly/emscripten/compiler` | 1825840 | `53efb901b59563e8340848c0665f66be446a7727f1cd0a5727f7351d810bb930` |
| `compilers/webassembly/wasm32-single-instruction-multiple-data/compiler` | 1825840 | `cad08f0fd9bb1da40ec89ea1a1ecbc3347f06ce4ee2725552775de4cb9ce97aa` |
| `compilers/webassembly/wasm32-threads-atomics/compiler` | 1825840 | `613bea97cfc8f82df5b8126e49be43eeca4767b59d0ac8a80574724da58ec7de` |
| `compilers/webassembly/wasm32-unknown-unknown/compiler` | 1825840 | `3397700e9f190da69fd2898a2ed3169b36db8ebe655e10df5e7143b419616b72` |
| `compilers/webassembly/wasm64-memory64/compiler` | 1825840 | `0d2a9fa541ab9a6c3504080478bf6248e7a3981f8c07c1666637795425f1c4ae` |
| `compilers/webassembly/webassembly-system-interface/compiler` | 1825840 | `6ab48c32a73644dadc2c1a51aed95eeae60816e5c10bfc5c4ee31620c568a9a5` |
| `compilers/webassembly/webassembly-text/compiler` | 1825840 | `c2b170b30cebd60df34fbcf2cc86ec2950d49876a9a2758bced2100970628819` |
| `compilers/windows/compiler` | 275679 | `8bb7f675b98a5f683149a1823b51f32200cd8d5cf9c35159c939b0082de63828` |
| `compilers/windows/compiler.exe` | 1454080 | `cc5a2b44af15b79f03152312d9994555d8385bae4d5ecfddd17b0ec59aebdcb1` |
| `compilers/windows/store/compiler` | 1425952 | `fc1b0bbd7f91c72d5c1c50b48d36f64154c87a145e2074c940ed4a702c4f18fd` |
| `install.ps1` | 287 | `bc1f529d13a44cfc36798322935dfed00bc3122acd97a3ff4aedf65f364c04db` |
| `install.sh` | 117 | `f58736a381a05f4ef812c82fa20496c49b246e21b6caee0afbee4cc80cab4a4c` |
| `release-files.json` | 2022 | `4941807838d2923b17a3bdaa58f5cb0fcffb6bc03d87dd98b3f167535e4df1dc` |
| `sovren-libraries.lock` | 46224 | `8d7ca9211b15d7983098ed351322b721a494bde0b9815b589c4f6e08785a3555` |
| `tools/fast/native_core.sov` | 727947 | `8a1280514063e1b21888719537ffa4fbc49293a47747d6a06963731950cc8ea9` |
| `tools/fast/native_core_arm64.sov` | 276267 | `d7c05452ef5145d76aa5e468e31775e10ed6d7cc1fea27c496123e12c6cce07e` |
| `tools/fast/rt.sov` | 37881 | `d6671a8836314806a7652a5a75d69066a4e009261363b76b1cc772fdc0b971e2` |
| `tools/fast/rt_arm64.sov` | 30218 | `ce4e0f9b07bebaa03ea68d59ffbce1c1b8dd9635a37b8a417277061d7afab43e` |
