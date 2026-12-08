#!/usr/bin/env python3
"""The c2s link's seeded loss pattern after a `tc qdisc change` (rejoin registration 3, section 4; model by Fable, scratchpad rvrj3/netem_ge.py).

The harness's netem on cli0 is `loss gemodel p 1.3% r 50% 1-h 100% 1-k 0% ... seed <row seed>`, and the blackout's restore is a `tc qdisc change` carrying the same
seed. Linux sch_netem's netem_change re-seeds the PRNG (prandom_seed_state, no warm-up) and resets the Gilbert-Elliott state to GOOD, so the drop pattern by skb
index after EVERY change, the restore included, is a fixed function of the seed. Shown on the VM (engine-free, coordinator 2026-12-08, scratchpad rj/nt_out.txt):
seeds 534, 859 and 366 dropped exactly the indices below after the restore (test_netem_ge.py pins them).

Draws per skb: the GE step takes 2 draws; a skb that passes takes 1 more (the delay jitter, tabledist uniform); a dropped skb takes none.

    netem_ge.py <n> <seed>...        the dropped skb indices among the first n after a change, per seed
"""
import sys

M = 0xFFFFFFFF
P_GOOD_TO_BAD, R_BAD_TO_GOOD = 0.013, 0.5      # the harness's gemodel p and r (lib.sh); 1-h 100 % (the bad state drops all), 1-k 0 % (the good state drops none)


def _seed_state(seed):
    i = ((seed >> 32) ^ (seed << 10) ^ seed) & M
    return [x + m if x < m else x for x, m in ((i, 2), (i, 8), (i, 16), (i, 128))]


def _taus(s, a, b, c, d):
    return (((s & c) << d) & M) ^ ((((s << a) & M) ^ s) >> b)


def _rnd(st):
    st[0] = _taus(st[0], 6, 13, 4294967294, 18)
    st[1] = _taus(st[1], 2, 27, 4294967288, 2)
    st[2] = _taus(st[2], 13, 21, 4294967280, 7)
    st[3] = _taus(st[3], 3, 12, 4294967168, 13)
    return st[0] ^ st[1] ^ st[2] ^ st[3]


def drops(seed, n, p=P_GOOD_TO_BAD, r=R_BAD_TO_GOOD):
    """The 1-based indices of the skbs netem drops among the first n after a change carrying `seed`."""
    a1, a2 = round(p * M), round(r * M)
    st, bad, out = _seed_state(int(seed)), False, []
    for k in range(1, n + 1):
        if not bad:
            if _rnd(st) < a1:
                bad = True
            drop = _rnd(st) < 0      # 1-k 0 %: the good state never drops (the draw is still taken)
        else:
            if _rnd(st) < a2:
                bad = False
            drop = _rnd(st) > 0      # 1-h 100 %: the bad state drops (unless the draw is exactly 0)
        if drop:
            out.append(k)
        else:
            _rnd(st)      # the passing skb's delay-jitter draw
    return out


if __name__ == "__main__":
    n = int(sys.argv[1])
    for s in sys.argv[2:]:
        print(f"seed {s}: dropped skb indices among the first {n} after a change: {drops(int(s), n)}")
