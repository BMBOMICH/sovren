# Loop and register qualification

Scope: source candidate only. Packaged drivers have not been promoted.

The wide-literal LICM path now decodes side-table literals and resolves the actual back-edge header. Its counted-loop proof rejects side entries. Proven zero-origin unit induction updates use wrapping addition only after the strict-bound proof establishes that signed overflow is impossible. Persistent private locals reserve their complete containing-loop lifetimes; snapshots, calls, address-taking and unrelated register intervals retain the existing exclusions. Immediate shifts use their allocated destination directly.

Validation: generations 2 and 3 are byte identical; 233/233 conformance; 12/12 output safety; 40 unroll fixtures in three lanes; 30 invariant/home fixtures in four lanes; 2,304 shift answers per lane; 23 register fixtures plus 2,883 lifetime/owner checks; 480 full-state cases per source/native lane; 4,101 canary encodings, 594 runtime probes in three lanes and six rejected mutants. The invariant fixture is included in the regular fast verification inventory.

The 31-sample fresh-process hello median is 0.5217 ms. Hello is 4,104 bytes with exactly two PT_LOADs, PIE/W^X/NX and a sealed GNU_RELRO canary page. Dead string/f64 imports remain approximately 0.3 KiB. P5 passes its unchanged hardware-calibrated rule at 77.2% eight-worker efficiency, against a same-run C-reference efficiency of 75.1%; it does not reach nominal 80%.

Open: large TCC is 12.603 ms against 8.009 ms (1.574x); full native-core self-build is 45.342 ms. Four-worker jobs, E4 and the remaining final-driver/cross-target/package checks are not claimed closed by this batch.

DWARF public interface: both the original 4b7d6ee bin/sov.py and the current file expose the existing -g/--debug argument. No new public compiler flag was introduced. The optional --compiler selector added to E4 is confined to the verification harness and is forwarded to its existing memory-roofline selector.
