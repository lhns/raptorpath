# VM proof of fix-tun-blocking-drain (B 0eedeab2) vs main (A fdc8755d): verdict

Registration: `reg-tun-drain.md` (frozen 11:14 UTC, clauses unchanged). Data: `tdrain-vm1/` (Auto, Bulk), `tdrain-vm2/` (Realtime), scrubbed (grep 0).
Tools: `content-row2/gate.py`, `tdrain/check_witness.py`, `content_stream.py bands` (github main), `tdrain/score.py` (C1, chan_full, retrans, CPU);
outputs `tdrain/bands-vm1-auto.txt`, `bands-vm1-bulk.txt`, `bands-vm2.txt`, `score-vm1.txt`, `score-vm2.txt`.

## Verdict: NOT merge-class. C1 fails at Auto H and Bulk H, and Auto H is a TRADE.

Gates: VM1 106 rows, VM2 104 rows, gate failing=0, witness void=0 (C0 holds on every row). chan_full = 0 in every row, both ends (P4 holds).
All deltas below are B - A (the bands files print A - B).

## Per cell (n per arm; arm means)

| cell | client rpath0 tx_dropped A -> B (mean; min..max) | C1 | d ln_gp (band) | d ln_d_mean (band; rail) | dU | verdict |
|---|---|---|---|---|---|---|
| Auto S (9) | 121 (0..270; 6 of 9 rows >0) -> 0 (all 9 zero) | B all 0, but A min is 0, so "below the smallest A row" is not literally satisfiable; gauge acted in 6 of 6 rows where A drops | +0.0062 (0.0131) | -0.0157 (0.103; +0.223) | +0.014 (0.055) | SAME |
| Auto H (20) | 1709 (856..2707) -> 2442 (1211..3957) | FAIL: B x1.43, ranges overlap, all 20 B rows > 0 | +0.2094 (0.0515) | +0.8671 (0.143; +0.223) BROKEN | -0.224 (0.110) | TRADE, U LOSES |
| Bulk S (12) | 1052 (427..1717) -> 0 (all zero) | HOLDS (B max 0 < A min 427) | +0.0647 (0.0115) | -0.0077 (0.047; unbreakable) | +0.0647 (0.0116) | WINS (U) |
| Bulk H (12) | 798 (471..1329) -> 1566 (885..3586) | FAIL: B x1.96, overlap, all 12 B rows > 0 | +0.4455 (0.0159) | +0.3679 (0.0227; unbreakable) | +0.4437 (0.0158) | U WINS, but C1 fails |
| Realtime S (24) | 6 (1 of 24 rows >0) -> 0 | control, no C1 | +0.0011 (0.0121; session 0.0286) | -0.0104 (0.0793; session 0.0878; rail +0.121) | n/a | SAME |
| Realtime H (28) | 35 (8 of 28 rows >0, max 326) -> 0 | control, no C1 | -0.0236 (0.0401; session 0.0653) | +0.0090 (0.1174; session 0.2157; rail +0.121) | n/a | SAME, rail not resolved (session band 0.2157 > rail 0.121) |

Rails: goodput rail (ln -0.0513) holds at every cell (B goodput is up at Auto/Bulk, flat at Realtime). Delay rail: broken only at Auto H.

## Predictions vs measured

- P1 (drops to about 0): met at Auto S (0), Bulk S (0), Realtime S/H (0). MISSED at Auto H (predicted 0..50, measured 2442) and Bulk H (0..50, measured 1566); drops ROSE vs main there. The registration said a count above 50 at Bulk H, or above 10 elsewhere, would mean a second seat holds: it does, at the H links (100/50 Mbit), and it is worse with the change.
- P2 goodput: Auto H +0.21 (predicted +0.10..+0.35, met); Bulk H +0.45 (+0.45..+0.65, at the low edge); Bulk S +0.065 (0..+0.08, met); Auto S +0.006 (0..+0.08, met, inside band); Realtime inside bands (met).
- P3 delay: Auto H +0.87 (predicted +0.2..+1.1, upper part: rail broken, as the registration warned); Bulk H +0.37 (in range); Auto S -0.016, Bulk S -0.008 (predicted -0.3..+0.1; inside band, no fall); Realtime unchanged inside band (met).
- P4 chan_full: 0 everywhere (met).
- P5 sigma/lost: lost falls at S cells (Auto S 1.8 -> 0, Bulk S 10.9 -> 0, both beyond band) and Auto H (19.8 -> 6.1, band 3.6); Bulk H and Realtime unchanged inside band. sigma unchanged.
- P6 retrans: Realtime S 16281 -> 15274 (inside +-4121), Realtime H 684 -> 795 (+111 +-120, inside noise but not "no higher"); inner retrans at S cells fall with the drops (Bulk S 1030 -> 31, Auto S 142 -> 25), at Auto H / Bulk H they rise with the drops (1692 -> 2438, 790 -> 1562), confirming main's retransmits track the ring drops.

## CPU (rig `cpu-*`, `cputh-*`; ticks of the process over the row per rpath0 packet; relative figures, the row includes idle time)

Whole process, B/A (client / server): Auto S 1.04 / 1.01; Auto H 1.14 / 1.24; Bulk S 1.06 / 1.07; Bulk H 1.05 / 1.00; Realtime S 1.02 / 1.03; Realtime H 1.03 / 1.01.
Busiest thread, B/A (client / server): Auto S 1.11 / 1.09; Auto H 1.12 / 1.22; Bulk S 1.10 / 1.11; Bulk H 0.98 / 0.97; Realtime S 1.02 / 1.01; Realtime H 1.06 / 1.09. At Realtime H the server's busiest thread in every B row is `tun-write` (the writer thread, 28 of 28 rows). The extra poll syscall costs about 0 to 10 % on the busiest thread at the S cells, more at Auto H (where goodput is also 23 % higher, so the per-packet figure is not a pure cost of the change).

## Reading

The change fixes the ring at the S links (Auto S, Bulk S: drops to 0, goodput up at Bulk S, delay flat) and is neutral at Realtime. At the H links it moves the loss the other way: the reader now empties the ring, the inner TCP window runs larger (goodput +23 % Auto H, +56 % Bulk H), and the kernel queue (qlen 500) still overflows, with more drops than main. So the reader's stall was not the only seat at H; the registration's stop rule applies ("back to the coordinator"). A hypothesis, not tested here: bursts from the faster inner flow exceed what one reader thread gets through when it competes with ten `rp-w-*` workers on 10 cores (nproc=10); the seat map (`direction.md` steps 4/5) would show it. Auto H is a TRADE under the registration's own words (delay x2.4 at Auto's rail 1.25x, goodput up), and the Auto H U falls by 0.224.

Not merge-class: C1 fails at two cells, Auto H also breaks its delay rail. Bulk S and Auto S/Realtime would pass alone.


## Correction (2026-12-26, coordinator)
P4 ("chan_full stays 0") was not measured: score.py read chan_full from the last [INTAKE] line only (the final 100 ms window). The reader-channel bound is carried instead by arithmetic in docs/results/tdrain-seat.md (a channel-blocked drop needs >= 4096 + 500 packets in flight; the largest B window was 3202).
