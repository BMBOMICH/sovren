# In-memory compiler envelope

The retained decoder and BCJ sources are the public-domain 7-Zip 24.09 C
sources by Igor Pavlov, retained from
https://github.com/ip7z/7zip/tree/24.09/C. See each file header. Only LF and trailing whitespace are normalized;
UPSTREAM.json records original and retained SHA-256 hashes.

The envelope decompresses the complete unchanged self-hosted ELF into anonymous
RW/NX memory, reverses the address filter, maps its original ELF
segments, and only then sets their original final permissions. It jumps to the
original entry using the original argument/environment stack. It never creates
an executable file, subprocess, disk cache, or W+X mapping. The compiler's
source and generated program images are unchanged.

The maintenance build performs ordinary Sovren self-hosting, followed by the
deterministic envelope stage. Fixed-point verification checks both unchanged
raw self-hosted bytes and reproducibility of the entire shipped envelope.
The reported on-disk compiler size includes the decoder, tables, ELF headers
and compressed payload; unpacked bytes and startup cost are separately recorded.
