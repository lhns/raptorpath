# The path-stall fix D1: VM guard (VM1, 2027-01-01)

Registration: `reg-path-stall.md` (frozen 2027-01-01T14:51:06Z with addendum section 10, before any scored row; kit sha256
`8725c1f3d183e27bc8769307693061a6302c7239bf35c72383670e136bd24475`). Design and diagnosis: `docs/derivations/path-stall.md` (branch
`fix-path-stall`). Scored with `pscore.py score --json` of the frozen kit; verbatim output in the evidence archive
(`release/path-stall/pscore.txt`, `pscore.json`). Session S2 (S1 stopped at its smoke gate on a witness regex, nothing scored). Start 19:18Z,
driver done 21:22Z, `CHAIN-DONE`. Raw data: `raptorpath-evidence/release/path-stall/` (`run/smoke` and `run/scored` legs with full logs, `session/`).

Arms: **B** = github main `56d1d1d5` (the engine of RC `df7ca01e`), binary sha256 `79ed9f4a6da8...`; **C** = `fix-path-stall` `264f85ab` (D1: the
`RWM_DIAG` tick no longer expires active legs' in-flight charges), binary sha256 `000bec21c7f2...`; both wire 14, built from the crate dir, shas
equal `session/bin.sha`. Both with `RWM_DIAG=1`. The soak's own cell (S links, held 18M, ping 1 Hz, short flows, content 600 pps, path 0 cut for 30 s,
12 outages per leg at stratified onsets). Legs ABBA: Realtime B, Realtime C, Auto C, Auto B. 6 legs witnessed (2 smoke, 4 scored), **0 VOID**,
no replacement needed.

## Verdict: `VERDICT-O realtime=OK/OK auto=OK/OK`: the frozen rule PASSES

| item (frozen text section 5) | Realtime | Auto |
|---|---|---|
| gauge on C (report-tick sweep calls over the T_rep bound) | **24 of 24 sender-outages inside the bound; FIX-NOT-EXECUTING: no** | 24 of 24 inside; no |
| gauge on B (same bound), discrimination | over the bound in 24 of 24, median 3.15 sweeps/s | over in 24 of 24, median 4.11/s |
| clause: lost pings in the windows, C <= B | B 31, C 6 (ratio 0.19; predicted about 0.25) ok | B 0, C 0 ok |
| clause: lost content in the windows, C <= B | B 5 849, C 2 459 ok | B 635, C 448 ok |

C's sweep rate is 0.5-0.65/s on leg 0 until the death verdict (predicted about 0.5/s), B's 1.5-4.5/s (predicted about 4/s); C's calls are 3-5 per
sender-outage against bounds of 4-5. The fix executes and changes the rate it targets.

## Reported, no clause

1 Hz ping gap per outage (soak limit 3 s):

| leg | per-outage gaps (s), k = 0..11 | max | over 3 s |
|---|---|---|---|
| Realtime B | 3.09 4.15 3.06 2.02 4.10 3.03 4.10 2.96 1.29 6.16 3.16 2.05 | 6.16 | 8 of 12 |
| Realtime C | 2.06 2.05 1.29 1.28 1.33 2.12 2.20 1.29 1.10 1.27 1.27 1.12 | 2.20 | 0 of 12 |
| Auto B | 2.05 1.28 1.28 1.46 1.44 1.31 1.88 1.25 1.50 1.51 1.31 1.19 | 2.05 | 0 of 12 |
| Auto C | 1.29 1.18 1.13 1.21 1.14 1.31 1.62 1.34 1.14 1.47 1.38 1.18 | 1.62 | 0 of 12 |

C at Realtime is inside the predicted 2.0-3.0 s and inside the soak's 3 s on all twelve; B reproduces the soak's defect (8 of 12 over). Time to the
death verdict is unchanged, about +6 to +8 s after the onset on both arms (`death+` on every OUTAGE line). `[GIVEUP]` seqs over the outages at Realtime:
B 35 839, C 34 192 (about the same; Auto gives none at lambda = inf).

SAME lines (B against C, two-sided, one leg per arm; no bound registered):

| | Realtime B / C | Auto B / C |
|---|---|---|
| content delivered share outside the windows | 0.9999 / 0.9999 | 1.0000 / 1.0000 |
| held-TCP goodput outside the windows (Mbit/s) | 11.71 / 12.56 | 17.68 / 17.74 |
| short flows completed | 150/150, 150/150 | 150/150, 150/150 |
| short flow p50 / p99 (s) | 1.65 / 9.54 against 1.52 / 9.69 | 3.18 / 8.24 against 3.15 / 6.60 |

All SAME by eye. The Realtime held flow reads 11.7-12.6 of 18 on both arms, the held-TCP cost of `rt-tcp-seats.md`, which the fix neither causes nor
changes.

## What this does and does not show

- Bug-fix bar (CLAUDE.md): the reproducing test (`sim_path_stall::diag_does_not_move_the_outage_cell`, CI), the gauge firing on the VM rows (above),
  and no regression against main (clauses and SAME lines above; the host trace identity of `path-stall.md` section 3). All three hold.
- D2 (the probe's cost) is not built or tested. Stage G (Bulk) is outside this guard.
- The off-Bulk core of registration section 7 was registered but not armed (its budget is two further VM sessions); no regression is read from it.
  Section 0 leaves that choice open; here no-regression rests on stage O's two-sided reads plus the host trace identity.
- n = 12 outages per arm and hint, one leg per arm; the clause is the registered literal (C <= B), not a resolved difference. The lost-ping totals
  (31 against 6) and the gap table make the Realtime direction clear; the SAME lines are not resolved.
- The 0.3.0 soak's own client `[DIAG]` logs were not copied; this session's B leg at Realtime is the same defect read on the same rig (gaps of
  4.1 s at three outages here, 4.1 s at the soak's outage 1; 8 of 12 over 3 s).
