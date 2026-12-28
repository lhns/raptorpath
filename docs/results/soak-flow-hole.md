# Soak flows.tsv holes: harness bug, not the tunnel

Verdict: harness. `flow_loop` in tools/soak/soak.sh (github main) loses its clock to awk's default number format. The tunnel carried everything else through every hole.

## Mechanism
```
next=$(awk -v n="$next" -v e="$FLOW_EVERY" -v c="$(now)" 'BEGIN{n+=e; print (n<c?c:n)}')
```
awk `print` of a non-integer uses OFMT=%.6g. An epoch time such as 1797914993.6 prints as `1.79791e+09` = 1797910000, so it rounds to a 10 000 s grid. Two consequences:
1. While `next` is rounded down it is in the past, so `sleep_until` returns at once and flows run back to back (one per ~1.7 s, the curl time) instead of every 10 s (FLOW_EVERY=10).
2. When the epoch crosses x5000 the value rounds UP to the next 10 000 boundary (e.g. 1797915000 -> 1797920000). `next` is then up to 5000 s in the future and the loop sleeps until it. It later falls back to the grid only when n<c again.
Integer-valued `next` (as after the round-up) prints exactly, so the loop then keeps a true 10 s cadence until some flow takes more than 10 s (n<c), which re-enters the rounding.

## soak-02 (soak-02-vm2/flows.tsv; T0 = run_start in events.tsv = 1797914090.03)
- t=0..903.6 s: back-to-back flows, ~1.7 s apart (median spacing 1.71 s, min 0.92 s) instead of 10 s. Buckets of 600 s: 357, 173 flows.
- Last flow before the hole: abs 1797914993.6 (t=903.6). Next iteration abs >= 1797915000 rounds to 1797920000 = t=5909.97. First flow after the hole: t=5910.001. Exactly the grid point.
- t=5910..~8400: true 10 s cadence (60 flows per 600 s bucket), `next` integral.
- t=8400: outage_start path 0 (events.tsv, abs 1797922490), a flow runs over 10 s, n<c, rounding re-enters: `next` rounds down to 1797920000, back-to-back again (340, 330, 352, 339 per bucket).
- Last flow t=10901.25 = abs 1797924991.3. Next print is >= 1797925000, rounds to 1797930000 = t=15910, past the 14400 s end. No flows after, as observed.
- Total 2195 rows, 2194 rc=0 plus one rc=7 (the t=8400-ish outage flow). The 4151 vs 2193 difference is cadence plus the holes, not the tunnel.

## 0.1.0 (soak-rc-vm2/full/flows.tsv; T0 1797541958.1)
- Gap from abs 1797544992.1 (t=3034) to abs 1797550000.019 (t=8041.9): the resume time is exactly a 10 000 s grid point, the start is just before the 1797545000 rounding edge. Last flow at t=13035 = abs 1797554993, again just before an x5000 edge, so the loop sleeps to 1797560000 (t=18042) and nothing follows. Same mechanism; the hole positions differ only because the epoch phase differs.

## Tunnel evidence during the holes (soak-02)
- ping.log: 4999 replies logged inside t=903..5910, no gaps beyond the scheduled outages (gaps at t~1799, 3281, 5400, 6480, 8400, 9000, 12599... are the scheduled faults in events.tsv).
- samples.tsv: 982 samples in the hole, 0 dead samples in the run; both pids alive at run_end (events.tsv).
- ERROR lines: 11 in client.log, TimedOut on uni stream accept at 20-minute-spaced times (04:55:20, 05:15:20 ... = the scheduled single-path outages, UTC clock), none at t=903 s, 5910 s or 10.9 ks. Server LocallyClosed lines are at 10-minute-spaced times, the same outage series.
- The held iperf (iperf.log) ran throughout and the flows that did run were all 200 / 1 048 576 bytes at p50 1.55 s, so no flow was started and left hanging (a stuck curl would be cut by -m 60 and logged with rc 28 and a row).

A tunnel stall of short flows would leave rows with rc != 0 or long times; the file has none in the holes, it has no rows at all, because the loop was asleep.

## One-line fix (tools/soak/soak.sh flow_loop)
Replace `print (n<c?c:n)` by `printf "%.6f", (n<c?c:n)` in the `next=$(awk ...)` line. Same OFMT hazard to check elsewhere: any awk `print` of an epoch value (sleep_until prints only a small delta; the schedule sleeps use printf "%.3f", both fine).

## Consequences for the results
- Short-flow criterion is judged on flows at a ~1.7 s cadence in most of the run (not 10 s), with no flows in t=903-5910 and t>10.9 ks: about 8.5 ks of 14.4 ks (59 % covered). The 1 MB-flow numbers (p50 1.55 s) are valid for the covered time. Faults (t, kind) with no flow evidence: 1200 outage_start; 1800 both_start; 2400 outage_start; 3600 outage_start; 4800 outage_start; 5400 both_start; 12000 outage_start; 12600 both_start; 13200 outage_start. Covered by flows: 6000, 6480, 7200, 8400, 9000, 9600, 10800.
- No rerun is needed for the tunnel verdict; fix the awk line before the next soak.
