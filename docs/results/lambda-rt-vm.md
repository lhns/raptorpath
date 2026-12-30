# Change (c), Realtime's named point lambda = 124, on VM1 (2026-12-30)

Registration: `reg-lambda-rt.md` (frozen 2026-12-30T17:16:51Z; R frozen on the VM 18:28:00Z; top-ups frozen 20:21:39Z). Arms: **A** = main
`31d6551b` (lambda = inf, wire v13), **B** = `lambda-rt` `e37b07df` (Realtime lambda = 124, wire v14, ADR-0099). Forwarded-sender rig,
`--hint realtime`, no config file, one VM1 session pair (S1 = 62 rows, S2 = re-estimate only, no top-up). Scored with `lrtscore.py`
(B - A, sessions as blocks, weights nA nB / (nA + nB), 95 % bands, band95 = the wider of the session's own pooled band and the
registered band) and `gscore.py tree --lm 124`.

**Verdict: NOT merge-class under the frozen rule. Two clauses fail by the registered band, not by the data: O1-S-r C1 (benefit) is
"not shown" and RT-S-r's delay rail is a TRADE. Nothing was merged; the owner decides.**

## Rows and witnesses

All 62 S1 rows (24 calibration rows of the two no-rate cells, 38 scored rows) are valid: gate 1,
C0 1, C1 1, **C2 1 on every B row** (max kept lambda* <= 124 < min given-up lambda*, per line gave_up = given-up entries), no void
rows. A has zero give-ups and zero floors on every row; B gave up 13 855 entries over the 7 O1-S-r rows (7 of 7 rows, the gauge acts).
Re-estimate (S2, `addendum-topups.frozen.txt`): n_final = 7 (O1-S-r), 6 (RT-H-r), 6 (RT-S-r); **topups = 0**, nothing UNRESOLVED.
R (frozen, Mbit/s payload): A H 54.33, A S 14.45, B H 58.63, B S 14.35 (6 witnessed no-rate rows each).

## Scored cells (B - A; interval = band95)

| cell | n/arm | d ln d_mean (own band; registered band) | d ln sigma (band95) | dU (band95) | delay rail | goodput rail | verdict |
|---|---|---|---|---|---|---|---|
| O1-S-r | 7 | **-0.452** (+-0.201; reg +-0.546) | -0.01412 +-0.00208 | +22.59 +-10.07 WINS | ok | ok (-0.0141 > -0.0513) | WINS on U; **C1 not shown at band95** |
| RT-H-r | 6 | +0.0026 (+-0.0027; reg +-0.0059) | -0.00032 +-0.00022 | -0.13 +-0.13 SAME | ok | ok | SAME |
| RT-S-r | 6 | +0.0005 (+-0.0036; reg +-0.244) | -0.00032 +-0.00013 | -0.03 +-0.18 SAME | **BROKEN by the registered band** (0.0005 + 0.244 >= 0.121) | ok | **TRADE** (rule) |

Why the rule fails: the registered band for O1-S-r (0.546, from the no-rate null sd_up 0.4687 at df 11) and for RT-S-r (0.244, from
the VM2 placeholder sd 0.151 at df 46) are far wider than the rated rows' own pooled sd (O1-S-r 0.173, RT-S-r 0.0028). The rule takes
the wider. On the session's own band, C1 holds (-0.452 + 0.201 < 0) and the RT-S-r delay rail holds (0.0005 + 0.0036 << 0.121). This
is a scoring-rule reading, reported as found; it is the owner's call whether the placeholder null should bind.

## O1-S-r benefit, in detail (7 vs 7)

| metric | A | B | B - A [band95] |
|---|---|---|---|
| content d_mean (ms, geometric mean over rows) | 45.6 | 29.0 | ln -0.452 [+-0.546 reg, +-0.201 own] |
| dark-window ln mean delay | 4.621 | 3.819 | -0.802 +-0.328 |
| 30 s after-window ln mean delay | 3.218 | 3.143 | -0.075 +-0.043 |
| d_p95 (ms) | | | -130 +-71 |
| delivered share sigma | 1.0000 | 0.9860 | ln -0.01412 +-0.00208 |
| lost per row | | | +924 +-136 (about 1.4 % of 66 000) |
| given-up entries per row | 0 | 1979 | |
| inner TCP (ln Mbit/s; geometric) | 7.06 | 6.40 | -0.099 +-0.054 (-9.5 %) |

P1 predicted dln d_mean about -0.7 (smaller with the rate), dark window ~145 -> ~45 ms, dln sigma -0.009: observed -0.45, dark
-0.80 in ln (the dark-window mean from about 102 ms to 46 ms), sigma -0.0141 (the cost is above the prediction, 1.4 % vs 0.9 %, but 3.6x
inside the rail). Sign and mechanism as predicted; the size is smaller, as the registration allowed.

## Cost rows (6 vs 6)

| cell | content d_mean ms A / B | ln sigma B - A | lost B - A | d_p95 B - A (ms) | inner TCP A -> B (Mbit/s) | give-ups per row (B) |
|---|---|---|---|---|---|---|
| RT-H-r | 22.9 / 22.9 | -0.00032 +-0.00022 | +20 +-14 | +0.04 +-0.13 | 19.2 -> 16.7 (ln -0.139 +-0.184) | 1858 |
| RT-S-r | 24.0 / 24.0 | -0.00032 +-0.00013 | +21 +-7 | +3.1 +-7.1 | 8.9 -> 8.2 (ln -0.086 +-0.049) | 761 |

P2 and P3 hold: delay unchanged, sigma lower by 0.03 % (predicted -0.02 / -0.03 %), far inside the -5.13 % rail. sigma above A
never occurs (C3: no defect finding). The inner TCP falls where give-ups happen (P5: -13 % RT-H-r, -8 % RT-S-r, -9 % O1-S-r),
reported only; ln differences are within or at their bands for RT-H-r.

## Reported, not scored

No-rate contrasts (B - A, 6 vs 6): RT-H-n ln d_mean -0.097 +-0.203, ln sigma -0.00018; RT-S-n ln d_mean -0.128 +-0.100, ln sigma
-0.00022; inner TCP -0.8 % (S) and +10 % (H, within band 0.22). The no-rate Realtime cells are unscored (owner 2026-12-30).
Floors: B floor_rx about 90 and floor_late about 10-17 per rated row; none on A. Full per-row table in the scorer output (not copied
into the repo: it carries 62 rows); ping and `retrans.txt` were not tabulated here.

## Open

Verdict for the owner: merge `lambda-rt` or not, given (1) the frozen rule says no (C1 not shown at the registered band; RT-S-r delay
rail broken by the VM2 placeholder band), (2) the data on its own bands say WINS / SAME / SAME with every rail inside by a wide margin
and C2 clean on all B rows. Packs and scorer output were scrubbed (0 hits for VM user, host, IP, home) and the VM run dir deleted.

