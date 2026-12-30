# Content-row null re-run 2 (VM2, fixed receiver), 2026-12-25

Data: `evidence\release\content-null2-vm2\` (128 rows: Realtime S/H 23 passes per arm, Auto S/H 9 per arm; same binary both arms, main 61052dca, sha bc425ad9...; rig content-row 83345f2a). Scrubbed (grep 0).
Raw band output: `evidence\release\bands50.txt` (Realtime, --delta 50), `evidence\release\bands05.txt` (Auto, --delta 0.5). Chain: s1 rc=0, s2 rc=0, CHAIN-DONE.

Gate (`evidence\release\content-row2\gate.py`): rows=128 failing=0 (every row recv_reason=marker, margin >= 4 s, UdpNoPorts 0). refused mean 0.00 (all rows), lost mean 27.9, max 235.

## Bands (band95 = 95% half-width of a difference of two same-binary arm means; diff = A-B actually observed)

| metric | RT-S (n 23) | RT-H (n 23) | Auto-S (n 9) | Auto-H (n 9) |
|---|---|---|---|---|
| ln_gp band95 | 0.0124 | 0.0442 | 0.0131 | 0.0765 |
| gp_mbit band95 (mean) | 0.187 (15.1) | 0.996 (22.4) | 0.240 (18.3) | 4.24 (55.9) |
| sigma band95 (mean, in-window, true) | 0.0004 (0.9994) | 0.0003 (0.9996) | 0.0000 (1.0000) | 0.0005 (0.9994) |
| lost band95 (mean) | 28.2 (36) | 17.7 (26) | 1.4 (0.9) | 34.3 (39) |
| refused | 0 | 0 | 0 | 0 |
| d_p50 band95 (ms) | 6.7 | 0.38 | 16.2 | 1.22 |
| d_mean band95 (ms) | 7.2 | 7.2 | 18.4 | 14.6 |
| ln_d_mean band95 | **0.081** | **0.1295** | **0.103** | **0.214** |
| d_p95 band95 (ms) | 30.3 | 37.2 | 39.5 | 151 |
| late2 / late3 / late5 band95 | 935 / 641 / 457 | 728 / 725 / 691 | 1475 / 662 / 372 | 1004 / 1034 / 1013 |
| u0 = ln g - delta ln d_mean band95 | 4.05 | 6.50 | 0.055 | 0.164 |
| sd_pooled of ln_d_mean | 0.136 | 0.218 | 0.103 | 0.2145 |

True sigma on main (both arms pooled, artifact gone): RT-S 0.9994-0.9995, RT-H 0.9995-0.9997, Auto-S 1.0000, Auto-H 0.9992-0.9996. Loss is of the order of 10-50 packets per 66 000.

## Rails: can the cell resolve it?

- Delay rail (ln d_mean band95 below the rail margin; 0.121 Realtime, 0.223 Auto):
  - RT-S 0.081 < 0.121: yes.
  - RT-H 0.1295 > 0.121: NO, by 7 % (sd_pooled 0.218, not the 0.2006 the n=6 estimate gave). Needs about n = 27 per arm (0.1295 x sqrt(23/27)); not reached.
  - Auto-S 0.103 < 0.223: yes (n = 3 would have sufficed).
  - Auto-H 0.214 < 0.223: yes, marginally (4 % margin); a candidate whose diff lies within 0.01 of the rail is not decided.
- Goodput rail (0.95x, ln 0.95 = -0.051; ln_gp band95 below it): RT-S 0.012, RT-H 0.044, Auto-S 0.013 yes; Auto-H 0.0765 NO (needs about n = 20 per arm for 0.051).
- u0 (ln g - delta ln d_mean): bands 4.05 / 6.50 (Realtime) are dominated by delta x ln_d_mean (50 x 0.081, 50 x 0.13); Auto 0.055 / 0.164. A U comparison at Realtime resolves only effects of several units; at Auto it is tight.

## Recommendation for registrations (replaces the bands table advice)

Usable metrics, with the n of each cell:
- `ln_gp` (goodput) and `ln_d_mean`: the two rail statistics. Registered n: Realtime S 23 per arm; Realtime H at least 27 per arm (at 23 its rail is not resolvable; say so or raise n); Auto S 3-9; Auto H 9 for the delay rail, about 20 for the goodput rail.
- `d_p50` and `d_lnmean`: tight, usable as secondary (RT-S d_p50 band 6.7 ms because RT-S carries a bimodal tail).
- `sigma`/`lost`: usable now that the receiver is fixed (refused = 0, sigma 0.9994-1.0): sigma band 0.0003-0.0005 resolves a loss change above about 0.05 % of the stream. `lost` as a count has sd about as large as its mean (heavy tail); use sigma.
- NOT usable (sd >= effect size at these n): `late2/3/5/10`, `d_p95`, `d_p99`, `d_max` (heavy-tailed, single events dominate; band95 equals the mean or more). Report them, never register a verdict on them.
- Read a candidate on a metric only if |arm diff| > band95 of its own cell; the observed null diffs here are all within their bands (check done by reading diff vs band95 in `bands50.txt`/`bands05.txt`; the single largest, Auto-H ln_gp 0.030 vs 0.077).
- Seam: Realtime cells need 46 passes (about 3.1 h plus Auto at 18 passes about 4 h of rows); one session of 5 h holds about 90 rows.
