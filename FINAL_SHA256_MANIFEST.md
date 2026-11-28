# Final SHA-256 manifest

Exact current bytes after the final fixes; identity alone is not test qualification.
The complete sweep and QEMU ARM64 suites were not rerun for this closeout.
See VERIFICATION.md for the final limited check scope.

| Path | Bytes | SHA-256 |
| --- | ---: | --- |
| bin/sov.py | 14893 | 2887b20140f11049eb759a1798319195baac7a34d29df68f1ce4f3f760bbba46 |
| bin/sov_debug.py | 7249 | 1d39fcc3b5169f13e376326b85a66742b9d3520842fc645d81d52a598c3a0b3b |
| bin/sov_install.py | 6619 | 24911f15d5609c02486580fad1bf6f18ec9bcfe91001f8447c950eb82dff25c9 |
| bin/sov_tooling.py | 25481 | 7fcf5134cc62c223583a966448eef9017cd1462cdb3c1603f5ce6b8d4b249eab |
| compilers/android/compiler | 566063 | 25ed6e01234f8365947e718ce36a9d8431a27349b13ff2705fb17ae6252e90ba |
| compilers/android/shared-object/compiler | 567074 | 3605a5f6cea83eeaec105eb08c3c038b3fa2313da22a0f69e5aa9b7444dccc9e |
| compilers/apple/arm64_32/compiler | 581386 | 53672eba98781a2b6cbcd813388f4f2273cfbcf0cc9f09d88e367ebd067ba378 |
| compilers/apple/arm64e/compiler | 580863 | 359b5bd4c7dee7495f172b0de01a1261e54f24fc2e040a5e346b0315849e9eae |
| compilers/apple/ios-simulator/compiler | 580863 | 4df234fc8d01f11eeccaa63b8af4191b261f6dcb725ef53d652f9e38969ec926 |
| compilers/apple/ios/compiler | 580863 | 385f0c1cdab642d801b0877b82dd90e301afb78f90f20337ff6798ef8e491491 |
| compilers/apple/macos-arm64/compiler | 580863 | c13c1f40e185ab4ba44137e3641bf381e180f7bed26364ceeb5ab44699adbbba |
| compilers/apple/macos/compiler | 1445460 | 59fb6aa2e90e2c158f48f8f8aab51dced072e2b728041939445da7a8a35b9ecf |
| compilers/apple/tvos-simulator/compiler | 580863 | 487a2f68916f431573b67333865a92884608005cc8541a9767d63f917e0592a9 |
| compilers/apple/tvos/compiler | 580863 | 6ed29a7860a7fd53c12d77f1ebe6a5cb003055eb7e1545bf345d1c1abc99f442 |
| compilers/apple/visionos-simulator/compiler | 580863 | f77c8fc729d8e07e913a73c9207312213164bc80b4cae6fb11d016fc3ec9bcb0 |
| compilers/apple/visionos/compiler | 580863 | 7f074957f3c1984fd8aafd86aaaaf936b589d602bc70b84187e9fe703f43f47c |
| compilers/apple/watchos-simulator/compiler | 580863 | 7dbcd26a8e9e2f305c073c572f2d576068ea78540d62e1262654b8a458bdc113 |
| compilers/apple/watchos/compiler | 580863 | a8225859299c688ff0b5886897b153178162a4e98b1ccae55c4eb773cb205688 |
| compilers/linux/arm64-shared-object/compiler | 567074 | 3605a5f6cea83eeaec105eb08c3c038b3fa2313da22a0f69e5aa9b7444dccc9e |
| compilers/linux/arm64/compiler | 566063 | 25ed6e01234f8365947e718ce36a9d8431a27349b13ff2705fb17ae6252e90ba |
| compilers/linux/arm64/compiler.arm64 | 944956 | 75ab78305c9de63c59b9f883e89eb89a832cb235fba0fd93adc59eccc3392c51 |
| compilers/linux/compiler | 479607 | 826ab9b1f54289d634f557ad4ad0970655439c4ebbe9223f2f4e06e93624f761 |
| compilers/operating-systems/dragonfly/compiler | 1068820 | d3b55e4cfe852f85711ff1ec82554fa4788811c9fd199e0332170876fee67a45 |
| compilers/operating-systems/freebsd/compiler | 1069860 | b72f1c51b96ec0f31be2679cf59e5648200cf685fc592fa4bcc3a6adc1256ab4 |
| compilers/operating-systems/haiku/compiler | 1064420 | db001a9a9e17e676c6ad2bd579d60e5c9007a9d89c414e7df2e4a83b73125e47 |
| compilers/operating-systems/illumos/compiler | 1065364 | b0e67182b32439562448caa81f881b3734f3a2f16b8bda0326bdb08a0022c784 |
| compilers/operating-systems/menuetos/compiler | 1393496 | f712c3e90e938c7944a1df04b807c45bae69230262561fd9c918a4d04df4d3e8 |
| compilers/operating-systems/netbsd/compiler | 1069828 | e09341ddad69f75a47d3bb0cb7040b366a68323041bde541c0f9c5697cbb3ec5 |
| compilers/operating-systems/openbsd/compiler | 1065396 | 18d2e7c04bbefa81e133ebec1f9e1b13c18075d32b0d9fab2dfe578f0c373738 |
| compilers/operating-systems/redox/compiler | 1064452 | 7832e5c9edd5e67f7e29c51cd060a196bab34d9e75645ffb96ba7a98fffb36b9 |
| compilers/operating-systems/serenityos/compiler | 1068660 | ac467e8bcd9f037e6d24a148261b1377d7885be1c13bbbece7aa2f4f946a81a6 |
| compilers/operating-systems/sovrenos/compiler | 1048084 | 662ffe123def6b6865628093f705cb8441b3049c087fa99b94f6d4a27c50a09b |
| compilers/registry.json | 166019 | e583f7a4f1ee0f9fd6b9d50eab38fce0643a79084443ef04a0dd0258a18680e8 |
| compilers/webassembly/browser/compiler | 1882036 | 3b2e49cce0b956a1fdda76bee36211bbcf0169278afa8c2b23b9154a465c2841 |
| compilers/webassembly/component-model/compiler | 1882036 | 770f447e4223964502e8961a7b01c54747180f912a5821e997a0396ff1cddf6f |
| compilers/webassembly/edge/compiler | 1882036 | c51fd40012ee5383a8a83f9bf7548b52977bedc4b151637812698760282603d6 |
| compilers/webassembly/emscripten/compiler | 1882036 | ea8cb00993aea999c8013608f84cd09b973490ccee467c1eb9d04e23e6a2834f |
| compilers/webassembly/wasm32-single-instruction-multiple-data/compiler | 1882036 | ed2c8ea18a315441d8f6165d3cd2b82f8cab992d00c1a23e676041cbdd31b152 |
| compilers/webassembly/wasm32-threads-atomics/compiler | 1882036 | eb8fdda915fdc7def9de19bd73e30ac141b6b7269b3e7664b1262ca07983c42c |
| compilers/webassembly/wasm32-unknown-unknown/compiler | 1882036 | 4da36fc209c8a12e1cbb9dc7d3182deba87d9bf5e58a391dc6e57a1213b7e639 |
| compilers/webassembly/wasm64-memory64/compiler | 1882036 | 068bc5f0797bb4ecdb15902a5dad9497b7e19d26b4d2ebd599ef7237796366a5 |
| compilers/webassembly/webassembly-system-interface/compiler | 1882036 | 44de5615c8d97c835a22924d94e77e5eb549d3239ed75cbdc6663396e82b1944 |
| compilers/webassembly/webassembly-text/compiler | 1882036 | 8f608a53ec0e6d645d57262b64628ede56fc8ecc3ce2a9efc2f3d944fa159688 |
| compilers/windows/compiler | 1075940 | c504a9b3d9830769fbdfac7144b77657e191ecd8cefd170b8a25571932c5c215 |
| compilers/windows/compiler.exe | 1085440 | b3a2ac8ef47c3bdf40c3f8ec70633fbacfbb9891f8fff83e0797c18e0a4d90d0 |
| compilers/windows/compiler.sov | 1211110 | 4485abcc6e0f69d2cab3e933901406eefea13b033a24ca826c85acfcd7477ef4 |
| compilers/windows/rt.sov | 84751 | 151928b1baec901d1e958773f93c4a0d73332a3530fdc9714015cd5bae7235b5 |
| compilers/windows/runtime.sov | 43689 | 7ded7d2b465ac886cee13cfc95dc993399fcdb8b23fa938dc781fce356a373e3 |
| compilers/windows/store/compiler | 1425952 | fc1b0bbd7f91c72d5c1c50b48d36f64154c87a145e2074c940ed4a702c4f18fd |
| compilers/windows/windows_runtime_native.sov | 20147 | 9b809ede88741d444d501d139ddfa8ac69146cffe1e913bdc916ac46555d405d |
| install.ps1 | 5822 | 4ef9fe8f6236cbc2e0be7a28d3cc3936dd06cca256e7bbec799f57e85019ef5a |
| install.sh | 4954 | a6107fd183a3a074640641d75eb32f5a1bd7e6d93fdda831bdbb2b959f8a745e |
| release-files.json | 2737 | a0ce7effb1df7fc907179aacd0dff4a11094f088986a9fdd8aec173cc0ccc118 |
| sovren-libraries.lock | 48146 | e7cc8807537101aaac174db905234898e80c2cbd71d8a8d118427b0121fd8542 |
| sovren-libraries/registry.json | 100420 | 0f31cd964aee9eca0f344abeffe0fc88995951d01b0e4729f237b6badb453a8a |
| tools/fast/native_core.sov | 1547943 | 5f1fc32fe66d8966bbb76bfc2de68eb0092205d9854ca3bebc4b39ff8e96a3ae |
| tools/fast/native_core_arm64.sov | 543964 | a29efb94f9cc70ef751cc5f080b46a139348775bd7ca67df71083a99c0d6fac5 |
| tools/fast/rt.sov | 84888 | e696c67dfbb4b39089e2a17cae1f7917f14bda5182134833972400103088d24a |
| tools/fast/rt_arm64.sov | 87573 | 67c0b42682aee9cd8861f41c636042dd140e1e03123b50ce7f0631f2a5a82b7d |
