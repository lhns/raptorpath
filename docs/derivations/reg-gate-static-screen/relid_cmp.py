"""Witness R (release identity) from relid.sh logs: PASS if the base's two builds agree (control: the build is
reproducible) and the launch commit's build equals the base on the binary, .text and .rodata.
usage: python -I relid_cmp.py <base log> <base2 log> <head log> > identity-r.txt   (sgs.py reads the RESULT line)"""
import re
import sys


def read(p):
    t = open(p, encoding="utf-8", errors="replace").read()
    m = re.search(r"^ref=(\S+)", t, re.M)
    return (m.group(1) if m else p), dict(re.findall(r"^RELID (\S+) (\w+)", t, re.M))


(b, B), (b2, B2), (h, H) = (read(p) for p in sys.argv[1:4])
for nm, ref, d in (("base", b, B), ("base2", b2, B2), ("head", h, H)):
    print(f"{nm} {ref}: " + " ".join(f"{k} {v[:16]}" for k, v in sorted(d.items())))
keys = ("bin", ".text", ".rodata")
ctl = all(B.get(k) and B.get(k) == B2.get(k) for k in keys)
same = all(B.get(k) and B.get(k) == H.get(k) for k in keys)
print("RESULT " + ("PASS: the release binary, .text and .rodata are identical to the base" if ctl and same else
                   "BROKEN: the base does not reproduce itself" if not ctl else
                   "FAIL: " + ", ".join(k for k in keys if B.get(k) != H.get(k)) + " differ from the base"))
