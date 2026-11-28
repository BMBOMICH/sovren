# sovren-libraries registry

registry.json pins every retained library source to a full existing Git commit,
Git blob ID and SHA-256 digest. It includes standard modules, transitive source
files, and explicitly classified nonportable facades. A pin certifies identity;
the final verification matrix records qualification separately.

Generate only after library edits are committed:

    python3 -B tools/release/registry.py
    python3 -B tools/release_pins.py
    python3 -B tools/release/registry.py --check

The repository URL is deliberately null until an actual publication repository
is configured. No remote repository or release is claimed to exist. Publishers
must copy the pinned source commit into their release and publish its archive
digest through a trusted channel.

The local package lock embeds this registry's full source commit and SHA-256,
and retains individual LF-normalized source pins. No mutable branch or tag is
accepted as the dependency identity.
