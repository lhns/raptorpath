# Tail-sweep fix: no-regression guard at a finite lambda (2026-12-30)

Registration: `reg-tailsweep.md` (frozen 2026-12-30T12:02:03Z, clauses unchanged). Fix under test: branch `fix-tail-sweep-pace-2`
(tip 8f3dc381, tree 0df9f756) against github main 29bba0e2, both at `delivery_price = 124` on both ends, Realtime. 19 passes per cell,
4 rows per pass (76 rows). Full per-row table and paired intervals: `tailsweep-scores.tsv` (output of `tsscore.py tree`).

Witnesses: gate ok, C0, C2 on all 76 rows; C1 (give-ups > 0 on the data sender) on every row. No row void.

## Verdict: SAME on every scored clause (merge-class)

Paired by pass, B - A, mean and 95 % t-interval (df 18).

| cell | metric | A mean | B mean | B - A [95 %] | clause | result |
|---|---|---|---|---|---|---|
| O1-S | content ln d_mean | 3.5603 | 3.5130 | -0.0473 [-0.1218, +0.0272] | not wholly above 0; mean not past ln 1.129 = 0.121 | pass |
| O1-S | sigma | 0.99044 | 0.98958 | -0.00086 [-0.00380, +0.00208] | not wholly below 0 | pass |
| RT-H | content ln d_mean | 3.7629 | 3.7329 | -0.0300 [-0.2647, +0.2048] | not wholly above 0; mean not past 0.121 | pass |
| RT-H | sigma | 0.99979 | 0.99976 | -0.000026 [-0.000074, +0.000021] | not wholly below 0 | pass |

Reported only, no clause: inner-TCP ln goodput B - A: O1-S -0.0175 [-0.099, +0.064]; RT-H +0.0410 [-0.139, +0.221].

Precision: the O1-S ln d_mean interval half-width is 0.074 (registered target 0.121); RT-H half-width is 0.235, wider than the 0.121 target
(RT-H's sd, 0.49, was not known when n was chosen), so RT-H shows no regression but cannot exclude one up to +0.20 in ln d_mean.

## Observation (no clause): give-ups, O1-S, mean over 19 rows

| arm | seqs given up in the dark window | in the 30 s after the return | total |
|---|---|---|---|
| A (main) | 814.3 | 105.6 | 1282.5 |
| B (fix) | 828.4 | 109.0 | 1208.4 |

The two arms give up alike: the gauge could not fire on this rig, as registered (the rig always carries later traffic, so the tail is
named by the receiver's gap report, not the sweep alone). The defect is proven by the sim test
`sim_delivery_price::n1_long_lost_tail_is_given_up_within_one_sweep_period` (fails on main, 314 of 598 left at 30 s; passes on the branch), not by this session.
