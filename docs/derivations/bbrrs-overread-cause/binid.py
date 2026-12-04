#!/usr/bin/env python3
"""bbrrs-overread-cause.md §6.6: compare two release binaries section by section, and decode each differing
byte of .data.rel.ro as part of a core::panic::Location {file: &str (ptr, len), line: u32, col: u32}.
Usage: binid.py A B"""
import hashlib
import struct
import sys


def sections(path):
    b = open(path, "rb").read()
    shoff, = struct.unpack_from("<Q", b, 0x28)
    shentsize, shnum, shstrndx = struct.unpack_from("<HHH", b, 0x3A)
    hdr = [struct.unpack_from("<IIQQQQIIQQ", b, shoff + i * shentsize) for i in range(shnum)]
    stro = hdr[shstrndx][4]
    out = {}
    for h in hdr:
        name = b[stro + h[0]: b.index(b"\0", stro + h[0])].decode()
        out[name] = (h[3], h[4], h[5])  # addr, offset, size
    return b, out


a, sa = sections(sys.argv[1])
b, sb = sections(sys.argv[2])
print(f"A {hashlib.sha256(a).hexdigest()}  {sys.argv[1]}")
print(f"B {hashlib.sha256(b).hexdigest()}  {sys.argv[2]}")
for name in (".text", ".rodata", ".data.rel.ro"):
    (_, oa, na), (_, ob, nb) = sa[name], sb[name]
    xa, xb = a[oa:oa + na], b[ob:ob + nb]
    diff = [i for i in range(min(na, nb)) if xa[i] != xb[i]]
    print(f"{name}: size {na}/{nb} sha {hashlib.sha256(xa).hexdigest()[:12]}/{hashlib.sha256(xb).hexdigest()[:12]} differing bytes {len(diff)}")
    if name != ".data.rel.ro":
        continue
    seen = set()
    for i in diff:
        w = i - i % 4
        if w in seen:
            continue
        seen.add(w)
        # Location layout: ptr (8) len (8) line (4) col (4); the differing word is `line` if the word
        # 8 bytes before it is a plausible path length and the next word a plausible column.
        la, = struct.unpack_from("<I", xa, w)
        lb, = struct.unpack_from("<I", xb, w)
        plen, = struct.unpack_from("<Q", xa, w - 8)
        col, = struct.unpack_from("<I", xa, w + 4)
        path = [s for s in (b"src/transport/bbr_rs.rs", b"raptorpath/src/transport/bbr_rs.rs") if len(s) == plen]
        print(f"  .data.rel.ro+{w:#x}: u32 {la} -> {lb}; the Location's path len {plen}"
              f" ({path[0].decode() if path else '?'}), column {col}")
