# Registration: the tail-sweep fix, no-regression guard (roadmap `rec-defect-tail-sweep-pace`)

Plan step 4. Coordinator decision 2026-12-30: option 1 (this guard), after the O2 smoke below.

## What this session can and cannot show (stated plainly)
The fix's own defect is a lost tail with NO delivered seq above it: only then does the sender's tail sweep alone name the seqs, one per fire.
That cannot occur on this rig, which always carries later traffic (ping to DUR + 25 s, iperf, the content end marker). The gauge clause of the fix-branch bar
("its gauge firing on the VM rows") therefore **cannot fire on the current rig**. The defect is proven instead by the sim test
`sim_delivery_price::n1_long_lost_tail_is_given_up_within_one_sweep_period` (598-seq tail; fails before the walk, 314 of 598 outstanding at the 30 s limit; passes on the branch;
in the branch's CI). This session is only the third bar clause: **no regression against main** at a finite lambda.
Smoke evidence (one both-path-cut row per arm, not scored; the row was dropped and its branch archived as tag `archive/rig-o2-both-dark`): during a 4 s cut both arms give up
~10 seqs/s while the retransmit buffer grows 300 -> 1800 (tail seqs are resent into the dead paths, not judged lost), and both clear the whole tail in one tick at the return
(A 1157 seqs, B 1270): the first receiver report names the gap range and the existing gap loop walks it.

## The change
`fix-tail-sweep-pace-2`: a tail-sweep fire (`FireCause::Timer`) names the retransmit buffer's first seq; at a finite `delivery_price` it gave that seq up and stopped. The fix walks on to the new
first seq under the same flight test and verdict, stopping at the first seq it resends, the first not judged lost, a seq a receiver report shows delivered, or the buffer's end.
At lambda = inf nothing is given up and the walk stops at its first seq.

## Arms (both at a config-set finite lambda; the named point stays inf in both binaries)
Both arms: `--config cfg/dp124.toml` (`delivery_price = 124`, the owner's approved Realtime value) on BOTH ends; Realtime hint; order hold 0.
- **A** = github `main` 29bba0e22e234806e78799f5c6a89c700f1156e1 (tar sha256 `f75fb06ece3710a9e52b30441fd601df27a29a1e6e611842866243a678c8f3df`). Binary sha256 `6a0049251d6a4d57e7293b467f0df072642f11b4282cbe52916ad0a085c9f9c2`.
- **B** = `fix-tail-sweep-pace-2`, tip 8f3dc381c2b985de05b353d4047ba7acdfe57638 (ci success; binid success by workflow_dispatch, expected-change line). The tar (sha256 `edd64c2b954985552e9bdc50e54ffaa6e3dfea61a243f8da71ba55907d390078`)
  was cut from its parent def2be33; same tree 0df9f756 (8f3dc381 is an empty commit). Binary sha256 `4da746b8667ac8d1a5ce2540df5e3c2201def4b57cdd3b9b7d7e6f15b8dab308`. Diff A to B = the 6 files of the fix.
- Rig: `tools/soak` of 2a21a430 (tag `archive/rig-o2-both-dark`, tar sha256 `f4e0eb3e8c4d64973f4ce8f58ecbd22240addb9b65460888e6a66a0a4a442feb`). Rows O1 and D4 are unchanged from main's `intake_rows.sh`; the extra O2 row and `client-start.txt` are unused here.
- Built on VM1 from `git archive`, sha256 checked on both ends, `--release --locked`, fresh target dirs (before this registration; binaries reused).

## Cells (one session; Realtime; 200 B content at 600 pps for 110 s; 120 s rows; links 20/40 ms one way, loss 0.5/1 %)
- **O1-S** (primary): row O1, 20 + 10 Mbit, iperf3 held 18 Mbit/s, path 0 dark both ways for 30 s from t = 40 s (the lambda sweep's outage cell).
- **RT-H** (second): row D4, 100 + 50 Mbit, iperf3 unlimited (the lambda sweep's fast-link cell).
  Departure from the coordinator's "RT-H with a rate set": a rate (0.95 x each arm's measured speed) needs a per-arm speed measurement first, which this single launch does not have. RT-H runs without a rate; the rate-set version is left to step 5.

## n and order
n = 19 passes per cell (coordinator: fine). Provenance: delay rail ln 1.129 = 0.121, O1-S sd of ln d_mean at lambda 124.45 = 0.134 (`lambda-sweep.md`, s3 scores, 29 rows), sd_up 0.182, smallest n with t(2n-2) sd_up sqrt(2/n) <= 0.121 is 19.
RT-H takes the same n (its sd at lambda 124.45 was not computed; the achieved band is reported). Each pass is 4 rows (A and B in both cells); arm and cell order rotate by pass mod 4 (`driver.sh`).
Cost about 19 x 4 x 185 s = 3.9 h; hard stop 16000 s inside `timeout 17400`.

## Clauses (paired by pass, B - A, mean and 95 % t-interval, df n - 1)
Scored metrics: content ln d_mean (first copy, one-way), delivered share sigma. Inner-TCP ln goodput: reported only.
- **SAME** (merge-class) on a cell: for ln d_mean the interval is not wholly above 0 and its mean is not past the delay rail (ln 1.129); for sigma the interval is not wholly below 0.
  Both cells must be SAME. Bands for comparison: the null sds of `dp-s0b.md` and the curves of `lambda-sweep.md`; the achieved interval width is reported against them.
- Anything else (an interval wholly on the harmful side of 0, or a mean past the rail) is a regression: reported with the numbers, not merged, goes to the owner.
- Witnesses per row (else the row is VOID, reported, not re-run): gate ok (marker, margin >= 4 s, UdpNoPorts 0), C0 (`[DPRICE] lambda=124` on both ends, `[ORDER] hold_s=0`), C2 (every kept lambda* <= 124 < every given-up lambda*), C1 (give-ups > 0 on the data sender).
- Observation, no clause: give-up counts per arm in the O1-S dark window and in the 30 s after the return (`[GIVEUP] seqs`, each line placed by the last `[INTAKE] t=` epoch before it).

## Scoring (host, after `CHAIN-DONE`)
Pack `~/ts2/s1/pack.tar.gz`. `python -I tsscore.py tree <untarred pack>` in `release/tailsweep-kit/` (witnesses, content and outage windows by the sweep's `gscore.py`). Results go to `docs/results/tailsweep.md`.

## Freeze
Smoke (RT-H row per arm, driver as launched): witnesses ok on both, [DPRICE] lambda=124 on both ends, rows 173 s.

FROZEN 2026-12-30T12:02:03Z: sha256 of this file above this line: 6ed27f8b020e59fc198ba38231c764d8cb7c21e6d3662c3bdacd6af8dd1117d9
