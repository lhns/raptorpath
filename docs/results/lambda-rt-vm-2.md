# Change (c), Realtime lambda = 124: the re-run of O1-S-r and RT-S-r on VM1 (2026-12-30/31)

Registration: `reg-lambda-rt-2.md` (frozen 2026-12-30T20:42:28Z, before any row; sha256 of the frozen file 94ea15be...). It follows
`lambda-rt-vm.md`, whose first session scored O1-S-r C1 "not shown" and RT-S-r's delay rail UNRESOLVED by registered bands that did
not match the cells. RT-H-r's SAME (same binaries) carries over from that session.

Arms (pinned by binary sha, checked in both packs): **A** = main `31d6551b`, binary 3907e44e30505d7b28c201b321009c54e02f1df7734f8a8fcae2696b795fcf88
(lambda = inf, wire v13); **B** = `lambda-rt` `e37b07df`, binary 79ed9f4a6da83d4145a46d1182e01c56e714f9e97cb62becbd8ea38a8ed37e87
(lambda = 124, wire v14, ADR-0099). Two chained VM1 sessions as blocks: T1 (passes 1-19, 50 rows, rc 0) and T2 (passes 20-37, 36 rows,
rc 0). 86 fresh rows, no S1/S2 row pooled. Scored with `lrtscore2.py`; C2 and the lambda* curve with `gscore.py tree --lm 124`.

**Verdict: MERGE-CLASS by the frozen rule.** O1-S-r C1 WINS, RT-S-r SAME, no rail broken or UNRESOLVED, C0 and C2 clean on every row,
RT-H-r carried over (SAME).

## Checks required by the merge rule

- Void rows: none (86 of 86 witnessed: gate, C0, C1, **C2 = 1 on every B row**).
- Give-up gauge: B gave up 69 882 entries and acts on 37 of 37 O1-S-r rows (and on every RT-S-r B row); A has no give-up and no floor on any row.
- No RIG-BROKEN, TIME-STOP or DEADLINE-STOP in either driver.log; both sessions finished (`DRIVER-DONE`, rc 0).
- Binary shas in both packs equal the pinned ones.
- Packs scrubbed (0 hits for VM user, host, IP, home); the VM run dir was deleted and the VM left idle.

## Scored cells (B - A; interval = band95, the wider of the pooled own band and the registered band)

| cell | n/arm | d ln d_mean (own; registered) | d ln sigma | dU | delay rail | goodput (delivered-share) rail | verdict |
|---|---|---|---|---|---|---|---|
| O1-S-r | 37 | **-0.3506** +-0.2476 (own 0.0795; reg 0.2476) | -0.01408 +-0.00067 | +17.52 +-3.98 WINS | ok | ok (-0.0141 > -0.0513) | **C1 WINS** (-0.3506 + 0.2476 = -0.103 < 0) |
| RT-S-r | 6 | -0.0033 +-0.0090 (own 0.0044; reg 0.0090) | -0.00027 +-0.00011 | +0.163 +-0.220 SAME | ok (0.0090 < margin 0.121) | ok | SAME |
| RT-H-r | 6 (S1) | carried: +0.0026, sigma -0.00032, dU -0.13 +-0.13 | | SAME | ok | ok | SAME |

O1-S-r: the registered band 0.2476 is under the margin 0.2506 (the frozen n = 37), so C1 is resolved, not UNRESOLVED. The S1
prediction was -0.452; the measured size is -0.351, inside S1's interval [-0.654, -0.251] and above its low end by 0.10.

## O1-S-r in detail (37 vs 37), reported

| metric | B - A | band95 |
|---|---|---|
| dark-window ln d | -0.635 | +-0.133 |
| after-window ln d | -0.073 | +-0.027 |
| d_p95 (s) | -87.9 | +-25.3 |
| content flow goodput, ln | -0.176 | +-0.029 |
| lost packets per row | +922 | +-44 |
| delivered share sigma | B about 0.986 (-0.01408 in ln) | |
| entries given up per row | +1889 | +-658 |

The benefit is the dark window: with lambda = 124, B stops carrying stale entries through the outage and its whole-row mean delay is
pinned near ln d 3.34 (about 28 s) with a sd of 0.05 on typical rows, where A swings between 3.4 and 4.2. The price is the delivered
share (sigma 0.986, 922 lost packets per row), which the registered rail allows (above 0.95) and which is the delivery price as designed.
The content-flow goodput ln_gp is -0.176, reported and not a registered clause; the registered goodput rail is on sigma.

Three B rows are heavy (pass 24: ln d 3.425, 2946 give-ups; pass 34: 3.456, 5010; pass 35: 3.717, 13 180). All are valid
(witness clean, C2 1) and stay in the score; they widen B's spread but not the sign of any clause. Reported, not explained.

## RT-S-r (6 vs 6)

B - A: ln d_mean -0.0033, sigma -0.00027, dU +0.163 +-0.220 (SAME), goodput ln +0.017 +-0.046. The delay rail band 0.0090 is under
its margin 0.121 (S1 had 0.244 from a VM2 placeholder). B gave up 710 more entries per row than A with no measurable effect on the cell.

## Source files

Scorer output with the per-row table (blocks T1, T2): `score2.txt`; C2 and lambda* curves: `gscore-T1.txt`, `gscore-T2.txt`
(kept with the packs outside the repo; the 86-row table is not copied here).
