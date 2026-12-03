#!/bin/bash
# Release identity (ADR-0082's binid method, in Docker): `cargo build --release` of raptorpath from the crate dir,
# the same /src and /target paths in every container; prints the binary's sha256 and those of .text and .rodata.
set -u
apt-get -qq update >/dev/null 2>&1 && apt-get -qq install -y binutils >/dev/null 2>&1
cd /src/raptorpath && cargo build --release > /out/build.txt 2>&1 || { tail -20 /out/build.txt; exit 3; }
B=/target/release/raptorpath
echo "RELID bin $(sha256sum $B | cut -d' ' -f1)"
for s in .text .rodata; do objcopy -O binary --only-section=$s $B /tmp/s.bin && echo "RELID $s $(sha256sum /tmp/s.bin | cut -d' ' -f1)"; done
