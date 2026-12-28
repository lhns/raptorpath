# tdseat: the seat of the 100+50 ring drops and delay under the TUN-drain fix (scored)

Scored 2026-12-27 against `reg-tdrain-seat.md` (FROZEN 01:09 UTC; no clause changed). Data `tdseat-vm1/` (90 passes; scrub grep for user, host,
IP, home: 0 hits), `tdseat-bands-auto.txt`, `tdseat-bands-bulk.txt` (the diff column there is A - B; below it is B - A), `tdseat-q.txt` (q.py).
Session clean: chain.log `s1 rc=0`, `s2 rc=0`, `CHAIN-DONE`; 54 + 36 driver rows rc=0 (ENDED written by the coordinator).
Same binaries as tdrain (A main fdc8755d, B fix 0eedeab2), VM1.

## Witnesses
- gate.py 90/90 pass. check_witness.py (C0): 90 rows, void 0. No VOID row; every cell at its registered n (Auto H rate 21+21, Auto H none 6+6,
  Bulk H rate 12+12, Bulk H none 6+6).
- Sampler executes: `samples_per_s_client` min 1584 over 90 rows (>= 1000). Seat executes: seat.tsv non-empty in all 90 rows.
- Limiter executes (B rate rows): every B row has `[ENTR] backlogged=1` seconds. Auto B: 7-26 s of about 173 (mean 8.1 %); Bulk B: 2-11 s
  (3.4 %). A at the rate: Auto 1-10 s (2.5 %), Bulk 0. The rate bound only a few percent of seconds in either arm (low bind fraction).

## Q1: what drops at the client ring (no-rate cells and rate cells, B)
By the registered rule, every B row with episodes classes as **reader not run, waits for a CPU**, none as burst over the ring, none blocked on the channel:

| cell (B) | rows with episodes | no-stalled-ms (burst) | stalled, wait >= fill time (CPU wait) | stalled, wait < fill (not woken) | chan_full (all [INTAKE]) |
|---|---|---|---|---|---|
| Auto H none | 6/6 | 0 | 6 | 0 | 0 |
| Bulk H none | 6/6 | 0 | 6 | 0 | 0 |
| Auto H 85.7 | 16/21 | 0 | 16 | 0 | 0 |
| Bulk H 66.9 | 12/12 | 0 | 12 | 0 | 0 |

- `ep_stalled_ms_of_21_p50` (B): 4.5 / 4.0 / 5.2 / 5.3 ms (none/none/rate/rate); A: 5.7 / 4.2 / 4.0 / 4.0, A also "reader not run" in every row.
- Run-queue wait of `tun-read` per drop second (B): Auto none 56.7 ms, Bulk none 30.4, Auto rate 45.5, Bulk rate 32.2 ms, against ring fill
  time at the episodes' own arrival rate 5.8 / 5.2 / 6.0 / 5.8 ms. Wait is 5-10x the fill time. tun-read on-CPU about 0.07-0.09 core (P1: 0.10); wait
  share 0.03-0.06 of a core (whole window), not higher in the drop seconds than overall (e.g. Auto none 0.062 vs 0.057): a thread that is runnable
  for tens of ms per second, steadily, not a drop-second spike. Bound on the reading: the rule compares wait with fill time, it does not show
  the wait fell inside the stalled ms of an episode.
- Stall share of non-empty ms: B 0.40 / 0.33 / 0.39 / 0.39 vs A 0.51 / 0.39 / 0.47 / 0.38 (none Auto, none Bulk, rate Auto, rate Bulk), so the fix
  lowers it at three cells and not at Bulk rate. Per-pair test not run.
- `ring_peak_if_reader_steady` (report only, ring 500 slots), B vs A: Auto none 1006 vs 326, Bulk none 666 vs 241, Auto rate 346 vs 215, Bulk rate 430 vs 251.
  Counterfactual above the ring: B 6/6, 6/6, 2/21, 3/12 rows; A 0 in every cell.
- **P1 falsified in its main claim**: it predicted burst over the ring; the measured class is CPU wait on every row. Drops in every no-rate B row
  held (Auto 1222-2442, Bulk 1230-3277, both inside tdrain's ranges 1211-3957 and 885-3586). chan_full = 0 in every row (held).

## Q2: where the delay sits (no rate; fwd udp = the content stream; B - A, ms)

| seat | Auto H none | Bulk H none |
|---|---|---|
| transit (sum) | +51.4 | +13.4 |
| d.wire (p0 +35.6 / +8.4; p1 +55.9 / +6.1) | +43.8 | +9.5 |
| e.hold | +7.1 | +3.9 |
| c.hand | +0.46 | +0.06 |
| b.chan + b.stage | +0.37 | +0.07 |
| a.ring | -0.56 | -0.33 |
| f.chan | +0.20 | +0.17 |

- **Answer: d.wire carries 85 % (Auto) and 71 % (Bulk) of B - A; e.hold the second (14 % / 29 %). a.ring + b.chan + b.stage is about zero.**
  Matches P2's ordering; not the tun-read intake.
- Closure: content d_mean B - A = +45.7 ms (Auto, 44.5 -> 90.2) and +12.7 (Bulk, 40.1 -> 52.8) against seat transit +51.4 / +13.4: misses
  5.7 / 0.7 ms, session d_mean band95 6.6 / 1.4 ms: closes. (P2 predicted +61 / +18: smaller here.)
- Ping (fwd icmp) transit: +44.7 Auto, +9.3 Bulk, in d.wire (+43.9 / +9.4); rev icmp +3.1 / +1.5. The delay is on the forward wire (inner window
  queues in the netem path), as in the ring-raise seat map.
- Rate cells: no seat moves. Content transit B - A: Auto -1.24 ms, Bulk +0.27 (d.wire -0.73 / -0.09, e.hold -0.04 / +0.48).

## Q3: with the rate set (scored; B - A)

| cell | ln_gp | band (wider of null-scaled, own) | ln_d_mean | band | delay rail | goodput rail | dU (delta) | C1 |
|---|---|---|---|---|---|---|---|---|
| Auto H 85.7, n 21 | +0.0835 (A 69.5, B 75.5 Mbit/s) | 0.050 (own 0.0194) | -0.0328 (A 34.3, B 33.2 ms) | 0.140 (own 0.0093) | +0.223 held | -0.0513 held | +0.0999 at 0.5 | FAIL |
| Bulk H 66.9, n 12 | +0.2784 (A 43.9, B 58.0) | 0.0133 (own) | +0.0079 (A 34.3, B 34.6) | 0.0112 (own) | unbreakable | held | +0.2784 at 0.005 | FAIL |

- **C1 fails at both cells (distributions overlap):** client rpath0 tx_dropped, A min/mean/max vs B min/mean/max:
  Auto 261/584/1138 vs 0/115/526 (B 20 % of A); Bulk 424/742/1134 vs 53/364/673 (B 49 %). B's maximum is above A's minimum in both.
  B has 5 of 21 Auto rows with zero ring drops, but the other rows overlap A's. So **the ring still drops at a set rate**.
  This is the registered falsifier of P3. Episodes per row: Auto 8.4 -> 1.2, Bulk 15.2 -> 3.6, drops per episode up (61 -> 96, 32 -> 117).
- C2 and C3 hold at both cells (Auto: delay -0.033 inside band and below rail, goodput up). C0 holds.
- Verdict classes (reg-tun-drain section 4):
  - Auto: goodput up beyond its band (+0.0835 > 0.050), delay inside (SAME). Not SAME, not WINS or DOMINATES as written (delay not down beyond the band).
    dU = +0.0999 against the null u0 band 0.110 x sqrt(20/21) = 0.107: not beyond it, so **no U WINS under the wider-of rule** (the session's own
    band, 0.0204, would call it one). This verdict is not in the listed set: goodput gain only, which the coordinator must read.
  - Bulk: **U WINS** (dU +0.278 vs band 0.0133; goodput +32 %, delay inside its band 0.011 at +0.008 and the rail cannot break).
  - Q3 = **no** at both cells by the registered rule (C1 fails), although no rail broke and goodput rose. P3 predicted C1 holds.
- Anchors: Auto A drops 584 (P3: 200-600, holds), B ln_gp +0.083 (P3: 0 to +0.10, holds), delay inside +-0.140 (holds); Bulk A drops 742
  (400-800, holds), B ln_gp +0.278 (+0.10 to +0.30, holds), ln_d_mean +0.008 (0 to +0.35, holds).
- Reported: sigma B - A: Auto +0.0001, Bulk +0.0001 (bands <= 0.0001, so a +0.01 % loss change). lost: Auto A 5.9, B 1.0; Bulk A 6.7, B 2.2.

## Perturbation control (no-rate cells vs tdrain-vm1, same binaries and VM; section 6 bands)
| cell, arm | gp now / tdrain (ln diff, band) | d_mean now / tdrain (ln diff, band) | drops now / tdrain (band) |
|---|---|---|---|
| Auto A | 73.5 / 73.1 (+0.005, 0.037) in | 44.5 / 43.7 (+0.02, 0.041) in | 1788 / 1709 (469) in |
| Auto B | 88.4 / 90.2 (-0.020, 0.034) in | 90.2 / 104.1 (-0.144, 0.095) OUT | 1898 / 2442 (762) in |
| Bulk A | 44.4 / 45.1 (-0.014, 0.021) in | 40.1 / 39.7 (+0.01, 0.021) in | 719 / 798 (229) in |
| Bulk B | 64.3 / 70.4 (-0.090, 0.021) OUT | 52.8 / 57.4 (-0.084, 0.035) OUT | 2194 / 1566 (716) in |
- All three out-of-band metrics are on the B arm, goodput and content delay lower than in tdrain; A is unperturbed. B's own spread here is large
  (Bulk none ln_gp sd_all 0.19, n=6). Q1/Q2 on B carry that caveat: the seat map is of a B that ran 7-9 % slower than in the unsampled session
  at Bulk; the direction of the d.wire result is not in doubt (it explains the closing delta).

## Open
- Auto rate cell: the listed verdicts do not cover "goodput up, delay same"; coordinator reads it.
- The fix does not clear the ring at a set rate; the seat is CPU wait of `tun-read` (reader runnable, waiting for a core 30-57 ms per drop second).
  The Q1 run-queue number is a share-of-window measure; whether another thread (rp-w workers) is what it waits behind was not measured here.
