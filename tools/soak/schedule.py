#!/usr/bin/env python3
"""Fault schedule for tools/soak/soak.sh.

Prints one line per event: `<t_seconds> <kind> <arg> <duration>`, t relative to the run start.
  single  <path>  <dur>   one path dark (iptables DROP), paths alternate
  both    -       <dur>   both paths dark (under the hold time)
  kill    -       0       client SIGKILL, restarted at once

Events never overlap: each claims [t - GUARD, t + dur + SETTLE]; priority kill > both > single, a
lower-priority event that would overlap a placed one is dropped (and said so on stderr). Nothing
starts before START_PAD (the tunnel settles) or ends later than TAIL before the end (the scorer's
post-event windows must fit).
"""
import argparse
import sys

GUARD = 5.0   # quiet time before an event
SETTLE = 25.0  # quiet time after it (scorer windows: single +10 s, both +5 s, restart +10 s)


def build(duration, single_every, single_dur, both_every, both_off, both_dur,
          kill_frac, start_pad=60.0, tail=30.0):
    cand = []  # (priority, t, kind, dur)
    if kill_frac:
        cand.append((0, duration * kill_frac, "kill", 0.0))
    if both_every:
        k = 0
        while both_off + k * both_every + both_dur + SETTLE <= duration - tail:
            cand.append((1, both_off + k * both_every, "both", both_dur))
            k += 1
    if single_every:
        t = single_every
        while t + single_dur + SETTLE <= duration - tail:
            cand.append((2, float(t), "single", single_dur))
            t += single_every
    placed, dropped = [], []
    for pri, t, kind, dur in sorted(cand):
        lo, hi = t - GUARD, t + dur + SETTLE
        if t < start_pad or any(lo < b and a < hi for a, b, *_ in placed):
            dropped.append((t, kind))
            continue
        placed.append((lo, hi, t, kind, dur))
    placed.sort(key=lambda p: p[2])
    out, path = [], 0
    for _, _, t, kind, dur in placed:
        if kind == "single":
            out.append((t, kind, str(path), dur))
            path ^= 1
        else:
            out.append((t, kind, "-", dur))
    return out, dropped


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--duration", type=float, required=True)
    ap.add_argument("--single-every", type=float, default=1200)
    ap.add_argument("--single-dur", type=float, default=30)
    ap.add_argument("--both-every", type=float, default=3600)
    ap.add_argument("--both-off", type=float, default=1800)
    ap.add_argument("--both-dur", type=float, default=20)
    ap.add_argument("--kill-frac", type=float, default=0.45)
    a = ap.parse_args(argv)
    ev, dropped = build(a.duration, a.single_every, a.single_dur, a.both_every, a.both_off,
                        a.both_dur, a.kill_frac)
    for t, kind, arg, dur in ev:
        print(f"{t:.0f} {kind} {arg} {dur:.0f}")
    for t, kind in dropped:
        print(f"schedule: dropped {kind} at {t:.0f} s (overlap or outside window)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
