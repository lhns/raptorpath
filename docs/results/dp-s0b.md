# dp-s0b: the delivery-price sweep's null stage, rerun on the unbraked binary (VM1, λ = ∞, main b3ca8777)

2026-12-28. Registration: the delivery-price registration §S0b (frozen). Data: kept outside the repo (pack tar sha256
`e6c330cdcec91440dffc37ee27fd4128c0fecf3179a49f287fba3bccf4385b3b`; scrubbed, grep for VM user/host/IP/home: 0 hits). Scorer output:
`gscore.py tree <pack> --lm 124.45` (stderr empty), and per-row line counts (`counts.txt`, same `count.py` as s0).
Binary sha256 `8dc4fa91...b641` in `bin.sha` (s0 was `8178061d...3fdc`). Driver: 24 rows rc=0, `DRIVER-DONE`; chain `s0 rc=0`, `CHAIN-DONE`.

## Witnesses
24 of 24 rows: gate = 1, C0 = 1, C1(A) = 1, C2 = 1; `gave_up = 0`, `floor_rx = floor_late = 0`. Given-up share 0 everywhere. No stop for the coordinator.

## Per-cell nulls (n = 12 rows; mean / sd / sd_up at df 11), against the diag-braked s0 (`docs/results/dp-s0.md`)

| metric | RT-S s0b | RT-S s0 (braked) | O1-S s0b | O1-S s0 (braked) |
|---|---|---|---|---|
| content ln d_mean | 4.1226 / 0.0725 / **0.1235** | 4.1865 / 0.0883 / 0.1504 | 4.1996 / 0.2752 / **0.4687** | 4.3450 / 0.1814 / 0.3089 |
| d_mean (geometric) | 61.7 ms | 65.8 ms | 66.7 ms | 77.1 ms |
| d_p50 ms | 53.2 / 5.82 / 9.9 | 58.2 / 7.19 | 48.1 / 5.42 / 9.2 | 49.6 / 4.63 |
| d_p99 ms | 166.4 / 12.1 / 20.6 | 172.7 / 9.9 | 259.2 / 101.4 / 172.6 | 317.2 / 74.6 |
| delivered share σ | 1.0000, sd 0 (lost 0 in 12 rows) | same | 1.0000 (lost 0.42 per row, sd 0.67, sd_up 1.14) | lost 0.5, sd 0.52 |
| late3 | 1 102 / 746 | 681 / 601 | 6 563 / 5 157 | 7 993 / 5 217 |
| reorder | 22 330 / 1 392 | 23 272 / 1 600 | 13 039 / 1 579 | 13 469 / 1 384 |
| goodput ln_gp (inner TCP) | 2.7072 / 0.0446 / 0.0760 | 2.7209 / 0.0172 | 2.5371 / 0.0470 / 0.0800 | 2.5689 / 0.0329 |
| goodput Mbit/s (iperf, `counts.txt`) | 15.00, sd 0.65 | 15.20, sd 0.26 | 12.66, sd 0.58 | 13.06, sd 0.43 |
| median λ* (the cell's own) | 172.6 (sd 11.5) | 167.3 (sd 7.8) | 133.2 (sd 15.2) | 117.7 (sd 13.2) |
| judged verdicts per row | 5 459 (sd 682) | 5 606 | 3 746 (sd 283) | 3 847 |
| stale (acked, outside the λ_m denominator) per row | 104 149 | (NS lines ~106 000) | 347 568 | (NS lines ~330 000) |
| unreachable share (nan + neg) | 0.006 % (max 0.02 %) | 0.006 % | 0.44 % (sd 1.2 %; one row 4.26 %, 149 neg) | 0.58 % |

Differences s0b - s0 (Welch t over 12 + 12 rows): ln d_mean RT-S -0.064 (t -1.9), O1-S -0.145 (t -1.5); ln_gp RT-S -0.014 (t -1.0), O1-S -0.032 (t -1.9);
Mbit/s -1.3 % (RT-S), -3.1 % (O1-S). No change reaches |t| 2; all four signs say delay and goodput both a little lower on the unbraked binary. The
sds moved both ways (RT-S ln d sd_up 0.150 -> 0.124; O1-S 0.309 -> 0.469, a few rows reach 4.7 against a best of 3.86). λ* medians moved up in both cells (RT-S 167 -> 173, O1-S 118 -> 133).

O1-S outage windows (ln of the arithmetic mean delay by send time; mean / sd / sd_up; share): dark 4.756 / 0.484 / 0.825 (s0 5.045; share 0.99998);
after (30 s) 3.903 / 0.163 / 0.277 (s0 3.877; 0.99999); affected (dark + after) 4.438 / 0.362 / 0.617 (s0 4.632; 0.99999); outside (pre + rest) 3.775 / 0.137 / 0.233
(s0 3.799; 1.0000). No content lost in the outage at λ = ∞: the cost is delay. The dark window is the one that moved (-0.29, sd bigger), the outside windows did not (-0.02).

Predicted Δ ln d̄ and Δσ from removing late content (report-only, §S0), O1-S, 12 rows (mean, row range):

| form | λ = 0: Δ ln d̄ | λ = 0: Δσ | λ_m = 124.45: Δ ln d̄ | λ_m: Δσ |
|---|---|---|---|---|
| stranded | -0.364 (-0.813 to -0.124) | -0.270 (-0.273 to -0.261) | -0.271 (-0.756 to -0.016) | -0.105 |
| bound | -0.675 (-0.998 to -0.239) | -0.545 | -0.301 (-0.784 to -0.016) | -0.116 |

s0 had -0.504 (-0.810 to -0.225) stranded at λ = 0: the mean fell, the row range now starts lower (-0.124 vs -0.225), because the null's delay is lower and more varied.
The flag stands (15 to 100 times §7 P3's -0.004 to -0.035; Δσ -0.27 is the dark 30 s of 120 s).

## n for s2 and s3 (`nsize.py` form: t(2n-2)·sd_up·√(2/n) <= margin), with the s0b sd_up

| session | scored metric | sd_up | margin | n per arm (s0 value) |
|---|---|---|---|---|
| s2 RT-S, delay rail C5 | ln d_mean | 0.1235 | 0.121 (ln 1.129) | **10** (14) |
| s2 RT-S, σ clause | σ / lost | 0 (no variance in 12 rows) | the cost prediction | still not computable from this null |
| s3 O1-S, benefit C4 | ln d_mean | 0.4687 | 0.124 (smallest row of the stranded Δ at λ = 0, pass6) | **111** (16; at s0's margin 0.225 it would be 35) |
| s3 O1-S, rail C5 | ln d_mean | 0.4687 | 0.121 | 116 (52) |

By the registered rule (smallest predicted effect = the smallest row) the binding n for s3 is 111 per arm, 333 rows, about 19 h: not reachable in a ≤ 5 h session
(≈ 90 rows per 5 h session in total). The cause is the O1-S null's larger sd_up (0.47 vs 0.31) together with a smaller smallest-row Δ (0.124 vs 0.225); one row (pass6, Δ -0.124 stranded
at λ = 0, -0.016 at λ_m) sets the margin. The registered rule gives this n; whether to size s3 on another registered margin (e.g. the mean predicted Δ) is the coordinator's/owner's call and no
form closes without the owner declaring the effect s3 must show. s2's rail n = 10 fits a session: 10 × 3 × 205 s ≈ 1.7 h.

## Diag line counts per row (this binary: one summary line per second plus a few)

`[GIVEUP-L]` per row (`counts.txt`; `[GIVEUP-NS]` = 0 everywhere, replaced by `acked=` in the summary):
RT-S client 431 / 453 / 469 (min / mean / max), server 304 / 346 / 369; O1-S client 463 / 479 / 491, server 317 / 364 / 402.
s0 per row: RT-S client 97 437 / 111 815 / 145 296, O1-S client 252 890 / 333 432 / 398 703. A drop of about 250 to 700 times; the logging confound is gone.
Totals over 12 rows: RT-S client 5 432, server 4 153; O1-S client 5 745, server 4 372.

## Reading
- The braked binary's nulls differ from the unbraked ones by about 0.06 (RT-S) and 0.15 (O1-S) in ln d_mean (-6 % and -14 % in delay), 1 to 3 % in goodput; each is within 2 Welch SEs, so the
  braking was a modest bias, not a different machine. The rig, rows and gate did not change.
- The nulls to carry into s1 to s3 are these (s0b), as the registration says.
