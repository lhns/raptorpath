# rt2 guard (sharper rho guard, VM1) - verdict: OUTSIDE, real effect on content delay -> BISECT 2e41ae81 vs 0555c6da

Registration `reg-rhodel-rt2.md` (frozen 2026-12-27 23:21 UTC). A = main 9022d0b5 (bin 3a644f6a...), B = eddb9059 (bin 50cc3ffa...). Data: `rhoid-rt2/run` (scrubbed), scorer `rhoid-rt2-score.py`, output `rhoid-rt2-score.txt`. Metrics: `content_stream.row_metrics` from github main. Arm order checked against each `ARM` file (i mod 4 in {1,0} = A). Diff shown is B - A; the band is the wider of the registered value and the session's own (t*sd_pooled*sqrt(1/12+1/12)).

## Witness
`gate.py`: rows=48 failing=0 (lost mean 1.5, max 7). Chain clean (`s1 rc=0`, every row rc=0, DRIVER-DONE, 02:03:16Z). All 48 rows pass: block 1 config=oh_inf.toml, zero_s 0, PAWSEstab 0 in every row; block 2 config=none; A shedh 152-153 in every row, B 0; [DPRICE] lambda=inf once per log; giveup 0; giveupL gave_up=0; floor_rx/floor_late 0. No VOID row; n = 12 per arm per block.

## Clauses
| block | clause | B - A | registered band | own band | result |
|---|---|---|---|---|---|
| 1 | inner-TCP ln_gp | +0.0169 | 0.023 | 0.0380 | inside (own band governs) |
| 1 | content ln_d_mean | +0.0406 | 0.004 | 0.0272 | OUTSIDE (B slower by 4.1 %) |
| 2 | content ln_d_mean | +0.6641 | 0.0024 | 0.1628 | OUTSIDE (B slower by 94 %) |
| 2 | delivered share sigma | 0.0000 | 0.0004 | 0.0000 | inside |
| 2 | inner TCP ln_gp (reported) | +0.1263 | - | 0.1390 | not scored |

Block 1 was a true no-collapse block (zero_s 0, PAWS 0) but its band is wider than registered on both clauses (ln_gp sd_pooled 0.045, ln_d_mean 0.032 against the 0.021-0.027 and ~0.007 the registration assumed); it is below the 0.05 failed-block line on ln_gp. The delay clause fails even at the wider own band.

## Reported (B - A)
Block 1: d_p50 +0.83 ms (A 34.3), d_p95 +5.9 ms (A 54.0), d_p99 +14.4 ms (A 72.3), lost +0.7, reorder 0 both, gp 63.7 -> 64.7 Mbit/s. Per-row delay: B rows 34.8-38.5 ms, A rows 32.0-36.2 ms (one A row, pass 9, 32.0 with gp 54.8); the shift is present across the block, not a few outliers.
Block 2: d_mean A 29.2 ms (ln 3.376), B 56.9 ms (ln 4.040); every B row 33.7-79.9 ms (8 of 12 above 56), A rows 25.7-33.2 ms; d_p50 +18.7 ms, d_p95 +95.6, d_p99 +123.4; reorder A 7773, B 18898; lost +1.0. Zero-second seconds per row: A 6.0, B 3.0; receiver PAWSEstab sum per row: A 122301, B 191647. The inner TCP is a collapse at H = 0 in both arms and not scored; B reads +0.126 (inside its own band 0.139).

## Verdict (rule as registered)
Two of the four clauses (block 1 content delay, block 2 content delay) are outside their bands, in the direction of B cost. The effect is real; no third identity run. Next step as registered: bisect `2e41ae81` (tick-format [GIVEUP-L], logging only) vs `0555c6da` (seat deletion) on top of main with the same rig, failing blocks only (both blocks have a failing clause), 12 per arm. The coordinator decides the merge on that result; none is read from this guard alone. Note: this contradicts the first guard (content delay identical to 0.0000 at Realtime H on VM1), so the bisect should also check whether main's TUN-drain merge (in both arms here) changes the picture, and the host identity evidence (sim byte-identical) says the sim cannot show it.
