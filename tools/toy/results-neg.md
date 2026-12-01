# The band below the edge, and a false reading that happens (three-knobs-revision4.md §15.15): registration and results

## Registration (written and committed before any scored row runs)

**What is run.**
- The builds are B″, R7′ and R8 (κ = 1), exactly as in results-r8 (`confirm_r8.LAW_KW`).
- The baseline is the no-queue arm (today's Realtime, no engine queue).
- **Driver:** `confirm_neg.py`. The store is fresh. The runner is a Linux container (`python:3.11-slim`, numpy 2.4.3, psutil) on the 20-CPU docker host, not this host.

**One change to `toy2`, a gauge only.**
- `rev4.xraw_series` holds the raw reading λ̂/D̂ per 10 ms bin: its minimum, the tick count, the means of x_raw, ô and R, and the head's largest age.
- No decision reads it.
- Test: `R8Build.test_raw_reading_series_bounds_every_false_episode`, written red-first (it fails with a KeyError on the base, ca11cb2b). Together with `R8Build`, `Rev7Law`, `Q24Onset` and `DenyTest`, 26 tests pass.

**The reading rules, bars, seeds, words and the undetermined rule are results-r8's, unchanged** (§12.2, §12.3, §15.5).
- Dominance is read at T = 0.4 on the paired steady window.
- **Bars:**
  - share and on time: `max(0.05·(1 − ref), 1/units, NF_n)`;
  - p50: `max(NF_n, 0.05·p50_ref)`;
  - NF_n is OV-long-q's A/A floor at n = 3.
- The paired n is 3 in every cell. There is no doubling.
- An undetermined word is reported with its interval, and neither confirms nor refutes a prediction.
- Falsifiers are read at the bar the run prints.
- **Number bands:** ±0.002 on share and ±0.012 s on p50 (§15.5). Each number is reported "in band" or "out of band", apart from its word.

**Stop rules (results-r8's).**
1. IDENT fails.
2. CTRL reads B″ outside share −0.0055 ± 0.0005 or p50 −0.053 ± 0.003 s.
3. Any §12.1 absolute is nonzero.

A stop ends the chain before the next part.

### Identity and control (not scored)
- **IDENT:** B″ at OV-long-c (δ = 0.05, T = 0.4), 6 seeds. It must reproduce results-rev6's printed row on all ten columns: 0.8094, 0.8094, 198, 147, 9586, 355353, 3600.3, 9.53, 4.81, 0.1730.
  - With the new gauge, this also shows that the gauge changes no run.
- **CTRL:** the no-queue arm at δ = 0.05, 3 seeds; then B″ against it (stop 2).

### Part 1: the negative-result cells (§15.15.1)

| cell | rows (seeds) | paired n |
|---|---|---|
| **OV-long-f** (δ = 0.015, T = 0.4, sustained) | B″, R7′, R8 3 each; no-queue rt 3 | 3 |
| **OV-long-g** (δ = 0.01) | the same | 3 |

**Predictions (fluid, §15.15.1; positive p50 means faster; bars assumed: share 0.0096, p50 0.0086 s):**

| cell, build | share | p50 | word |
|---|---|---|---|
| f, B″ | −0.0029 | −0.162 s | **worse** |
| f, R7′ | −0.0045 | −0.162 s | **worse** |
| f, R8 | −0.0056 | **−0.047 s** | **worse** |
| g, B″ | −0.0015 | −0.162 s | **worse** |
| g, R7′ | −0.0035 | −0.162 s | **worse** |
| g, R8 | −0.0050 | **−0.109 s** | **worse** |

- **Falsifiers:** any word other than "worse"; for R8 in particular, a p50 within the bar (a tie below δ_min(1) = 0.0217).
- **Bands:** each share ±0.002, and each p50 ±0.012 s.
- **The family-bound readout (OV-long-f):** R7′'s p50 minus B″'s p50 lies in [−0.012, +0.012] s; predicted 0.000, because R7′'s onset (15.80 s) falls after t\* (15.22 s). A larger gain means R7′'s ramp acts before the reader's median, so the κ → ∞ edge t₁δ/(t\* − R) = 0.0155 is placed too low.
- **Premise:** the no-queue arm's steady p50 is 0.172 ± 0.003 s, as at δ = 0.022 and 0.05. If it falls outside, the p50 numbers are void. The words are still read against the printed bar.

**Execution witnesses** (`onset_tov`, seed mean; a miss voids that row's word in both directions):

| cell | B″ | R7′ | R8 |
|---|---|---|---|
| OV-long-f | 27.57 s ± 15 % | 15.80 s ± 15 % | 7.95 s ± 15 % |
| OV-long-g | **no onset:** `onset_tov` None, `onset_bind` = 1, `y_max` in [0.85, 1.0) (predicted 0.94 = δ·tov_max/(c + x̄ô)) | 23.64 s ± 15 % | 11.87 s ± 15 % |

- The bands are disjoint within each cell.
- `yfloor_ov_n` = 0 in every row.
- `age_bind` is reported, not a witness.

### Part 2: a false reading that happens (§15.15.2, §15.15.3)

**The calibration (CAL, not scored), read before this registration was written, as inputs.**
- The unbiased B″ rows of three CL-long drains, 3 seeds each, were run and read before this registration: δ = 0.05 at T = 0.4 and at T = 2, and δ = 50 at T = 2.
- They are also the unbiased (minus) side of every FALSE difference. Their output is printed below, under CAL.
- The rule that reads them (`confirm_neg.episode_y`, `b_star`) was committed before they ran (b8968ec2). The head-age term was added afterwards, and CAL was re-run with the same rule.

**The least crossing bias, per seed (CAL):**

| drain | B″ | R7′ | R8 | registered |
|---|---|---|---|---|
| δ = 0.05, T = 0.4 (FALSE-c) | none below 0.6 | none | none | **not run**: no bias crosses (the flow-limited span is 0.70 s; R8's onset is about 2 s) |
| δ = 0.05, T = 2 | none | none | 0.178, 0.180, 0.183 | **FALSE1, b₁ = 0.183** |
| δ = 50, T = 2 | 0.108, 0.097, 0.107 | 0.108, 0.097, 0.107 | 0.078, 0.097, 0.107 | **FALSE2, b₂ = 0.108** |

- **Across seeds, the registered bias is the maximum of the per-seed b\*** (and at FALSE2, also over builds), so every seed crosses.
- **Rows:** each build with and without the bias, 3 seeds each. The readouts are per seed, biased minus unbiased: whole-run delivered, on time within τ = 0.4 s, and recovery (`recovery_time`), plus the biased row's `ov_t0`, `onset_t`, `onset_tov`, `tov_max` and `y_max`.
- No bar is used; these are fixed bounds.

**FALSE1 (CL-long drain, δ = 0.05, T = 2, `dhat_bias` 0.183).**
- **Witness, read first:** in every biased row, `ov_t0` lies in [3.6, 3.8] s and `tov_max` within ±0.1 s of 7.40 / 7.56 / 7.60 s (seeds 0 / 1 / 2). A miss voids the cell, which is then reported only.
- **R8:** `y_max` in [1.0, 1.6] at every seed (rule: 1.26 / 1.28 / 1.29), and `onset_t` in [9.3, 9.9] s (rule: 9.61 / 9.64 / 9.64).
- **R7′:** `y_max` in [0.5, 1.0) at every seed (rule: 0.63–0.65). **B″:** `y_max` in [0.1, 0.3] (rule: 0.19). Neither crosses.
- **Every build:** delivered, on time and recovery, biased minus unbiased, are **exactly 0** at every seed. No head is shed: E = 0.
- **Falsifiers:** R8 not crossing at a seed; R7′ or B″ crossing; any nonzero difference.

**FALSE2 (CL-long drain, δ = 50, T = 2, `dhat_bias` 0.108).**
- **Witness, read first:** in every biased row, `ov_t0` lies in [3.6, 3.8] s and `onset_t` in [3.65, 3.80] s (rule: 3.69–3.73). A miss voids that row.
- **Every build crosses** (`y_max` > 1) at every seed.
- **Fixed bounds** (falsifiers), every build, every seed:
  - delivered (bias − none) in [−0.10, −0.01];
  - on time (bias − none) > 0;
  - recovery (bias − none) ≤ +0.1 s.
- **Numbers (fluid, §15.15.2), each reported in or out of band:**

| build | delivered, per seed (band ±0.02) | on time, per seed (band ±0.08) | recovery, biased (band ±1.0 s) |
|---|---|---|---|
| B″ | −0.039 / −0.044 / −0.064 | +0.19 / +0.22 / +0.30 | 1.9 / 1.5 / 0 s |
| R7′ | −0.063 / −0.064 / −0.071 | +0.30 / +0.29 / +0.30 | 0 / 0 / 0 s |
| R8 | −0.069 / −0.068 / −0.073 | +0.29 / +0.29 / +0.29 | 0 / 0 / 0 s |

- **Low confidence on the on-time and recovery numbers.** They assume that after the shed the queue drains at the unbiased rate, with every later wait shorter by E/(1 + s). The delivered number is λE/N, the units older than the cap at the shed.

**Budget.**
- CAL 9 runs (done). IDENT 6, CTRL 3, NEGF 12, NEGG 12, FALSE1 18 and FALSE2 18, of which 3 + 3 of the unbiased B″ rows are CAL's.
- The OV-long runs took about 150 s each in results-r8. The total is well under 1 h at 9 workers.
- No cut is planned. None will be made after a scored row has run.

**Not run:** κ > 1, T = 1 and T = 2 in the sustained cells, the engine-queue arm below the edge, and the FALSE-c drain at T = 0.4. The rule shows that no bias crosses there.

## CAL output (not scored; run 2026-12-01 before this registration, read as inputs)
#### CAL (not scored): the raw reading in the three drains, and each build's least crossing bias b* (15.15.2)

| drain | seed | ticks with finite D_hat | x_raw max of bin minima (s from start) | b* B'' | b* R7' | b* R8 | episode at b* R8 (s) |
|---|---|---|---|---|---|---|---|
| FALSE-c | 0 | 0.043 | 0.8176 (4.66) | None | None | None |  |
| FALSE-c | 1 | 0.043 | 0.8228 (4.67) | None | None | None |  |
| FALSE-c | 2 | 0.043 | 0.8202 (4.32) | None | None | None |  |
| FALSE-cT2 | 0 | 0.445 | 0.8698 (3.67) | None | None | 0.178 | 3.67-11.07 |
| FALSE-cT2 | 1 | 0.454 | 0.8696 (3.70) | None | None | 0.18 | 3.69-11.25 |
| FALSE-cT2 | 2 | 0.457 | 0.9093 (3.70) | None | None | 0.183 | 3.69-11.29 |
| FALSE-50 | 0 | 0.451 | 0.9457 (3.67) | 0.108 | 0.108 | 0.078 |  |
| FALSE-50 | 1 | 0.451 | 0.9033 (3.78) | 0.097 | 0.097 | 0.097 | 3.67-3.79 |
| FALSE-50 | 2 | 0.462 | 1.0001 (3.69) | 0.107 | 0.107 | 0.107 | 3.69-4.12 |

(CAL: 9 runs, 26 s wall at 9 workers)


## Results (2026-12-01; every scored part, run after the registration 78673ec4)

**Where and how long.** The container above, 10 workers, one chain: IDENT, CTRL, NEGF, NEGG, FALSE1 and FALSE2 took 19 minutes of wall time (CAL beforehand: under 1 minute). No stop rule fired. IDENT reproduced results-rev6's row on all ten columns (so the gauge changes no run). CTRL read share −0.00549 and p50 −0.0531 s. The §12.1 absolutes are clean, and `yfloor_ov_n` = 0 in every overload row. The no-queue arm's steady p50 is 0.1723 s at δ = 0.015 and 0.01, so the p50 premise holds.

### Part 1: below the edge (no-queue arm; bars 0.0096 share, 0.0086 s p50)

| cell, build | predicted share / p50 / word | measured share / p50 / word | witness `onset_tov` (predicted) | verdict |
|---|---|---|---|---|
| f (0.015), B″ | −0.0029 / −0.162 / worse | −0.0018 / −0.160 / **worse** | 27.32 s (27.57 ± 15 %) | held, in band |
| f, R7′ | −0.0045 / −0.162 / worse | −0.0040 / −0.160 / **worse** | 15.59 s (15.80) | held, in band |
| f, R8 | −0.0056 / −0.047 / worse | −0.0056 / **−0.0465** / **worse** | 7.84 s (7.95) | held, in band |
| g (0.01), B″ | −0.0015 / −0.162 / worse | −0.00004 / −0.162 / **worse** | no onset; `onset_bind` 1.000, `y_max` 0.999 (in [0.85, 1.0)) | held, in band |
| g, R7′ | −0.0035 / −0.162 / worse | −0.0025 / −0.160 / **worse** | 23.29 s (23.64) | held, in band |
| g, R8 | −0.0050 / −0.109 / worse | −0.0048 / **−0.107** / **worse** | 11.74 s (11.87) | held, in band |
| f, R7′ p50 − B″ p50 | 0.000 in [−0.012, +0.012] s | **0.000** (0.3323 / 0.3323 s) | | held |

- Every word held, every number is in band, and every witness is in its band.
- R8 misses the p50 bar by 38 ms at δ = 0.015 and by 98 ms at 0.01, as §15.14.3's formula put it. R7′'s onset (15.59 s) falls after the reader's median, so its p50 is B″'s to the ms.

### Part 2: the false reading (fixed bounds; per seed 0 / 1 / 2)

**FALSE1 (δ = 0.05, T = 2, b = 0.183).** The witness is in band: `ov_t0` 3.664 / 3.682 / 3.684 s, and `tov_max` 7.416 / 7.570 / 7.610 s (predicted 7.40 / 7.56 / 7.60).

| build | y_max (predicted) | onset_t (predicted bin) | delivered, on time, recovery (bias − none) | verdict |
|---|---|---|---|---|
| R8 | 1.277 / 1.293 / 1.304 (1.26–1.29; bound [1.0, 1.6]) | 9.602 / 9.630 / 9.634 s (9.61 / 9.64 / 9.64) | exactly 0 at every seed | held |
| R7′ | 0.638 / 0.646 / 0.652 (bound [0.5, 1.0)) | none | exactly 0 | held |
| B″ | 0.187 / 0.191 / 0.192 (bound [0.1, 0.3]) | none | exactly 0 | held |

**FALSE2 (δ = 50, T = 2, b = 0.108).** The witness is in band: `ov_t0` 3.646–3.684 s, and `onset_t` 3.676–3.724 s, within 10 ms of the predicted bins. Every build crosses at every seed.

| build | delivered (predicted ± 0.02) | on time (± 0.08) | recovery, biased (± 1.0 s) | fixed bounds |
|---|---|---|---|---|
| B″ | −0.036 / −0.037 / −0.033 (−0.039 / −0.044 / **−0.064: out**) | +0.184 / +0.190 / +0.166 (0.19 / 0.22 / **0.30: out**) | 2.1 / 2.0 / 2.7 s (1.9 / 1.5 / **0: out**) | held |
| R7′ | −0.057 / −0.057 / −0.057 (−0.063 / −0.064 / −0.071: in) | +0.290 / +0.286 / +0.299 (in) | 0.0 / 0.1 / 0.3 s (in) | held |
| R8 | −0.060 / −0.065 / −0.067 (−0.069 / −0.068 / −0.073: in) | +0.289 / +0.279 / +0.291 (in) | 0.0 / 0.1 / 0.1 s (in) | held |

- Every fixed bound held: delivered in [−0.10, −0.01], on time > 0, and recovery no later.
- **One number missed, at B″ seed 2, on all three readouts.** The cause is visible in the gauges:
  - the rule's unbiased episode at seed 2 lasts 0.43 s, but the biased run's false clock ends after 0.09 s (`tov_max`), because the shed itself ends the high-x_raw rise;
  - so B″'s y reaches 2.27 and not 10.6, and E is smaller.
  - The fluid estimate assumed the episode survives the first shed. It does not, and this matters only where E would grow after it, which is B″ at seed 2.
- The R7′ and R8 rows shed within 30–40 ms, before the episode ends, so they are in band.

### What this means

- **The negative result below δ ≈ 0.0155 now has rows, and they agree with it.**
  - At δ = 0.015 and 0.01, all three builds are worse than the hand-off-gated engine on p50, by the amounts the fluid model gave.
  - At 0.015, R7′'s onset lands after the reader's median, which is the κ → ∞ edge t₁δ/(t\* − R) = 0.0155 seen from the inside. R7′ is then exactly B″ on p50.
  - This does not prove that the family has no member that ties (κ > 1 was not built). It confirms the formula the bound rests on, at κ = 1 and at the jump's onset.
- **False readings.**
  - In this toy, a multiplicative D̂ bias can only misread inside a flow-limited drain. Elsewhere D̂ is +∞.
  - In the registered T = 0.4 drain, no bias up to 0.6 makes any build cross: the span is 0.70 s and the onsets are about 2 s. Raising the bias in FALSE-c would never have worked.
  - At δ = 0.05, T = 2, a bias of 0.183 gives a 7.5 s false clock. R8's ramp crosses 1 but sheds no head at this bias, since its cap stays above the head's age; the difference is exactly 0 for every build at this bias. A larger bias (0.26–0.335) sheds before any onset, in every build alike (§15.15.4).
  - At δ = 50, T = 2, a bias of 0.108 makes every build shed most of the post-outage backlog within 40 ms: delivered −3 to −7 %. All of those units were late, and **on time rises by +0.17 to +0.30**, with recovery 3–6 s sooner.
  - So in these cells the earlier onsets of R7′ and R8 have no cost at δ = 0.05, and at δ = 50 they cost delivered share for a large on-time gain. Whether U scores that as a loss is not settled here (Q34).
- **Open.**
  - A κ = 2 build at δ ≈ 0.017–0.02 to test the bound's κ-dependence.
  - A false reading where the cost inequality holds at a mid δ: that needs a drain with the head near c⁺ when the onset arrives.
  - B″ holds a 1.5 s stale backlog in a headroom drain at δ = 50, which a false reading happens to fix. That looks like a separate model question.

## Driver output (scored chain)

## IDENT: B'' at OV-long-c, T = 0.4, against the row printed in results-rev6.md (not scored)

| row | seeds | whole-run delivered | on time (whole run) | repairs sent | decoded | resends | net_bind (mean) | repair credits removed (mean) | onset_t | y_max | w_min_over_c |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Bpp; lifetime T=0p4, hold 0 (S5) | 6 | 0.8094 | 0.8094 | 198 | 147 | 9586 | 355353 | 3600.3 | 9.53 | 4.81 | 0.1730 |
| row | seeds | whole-run delivered | on time (whole run) | repairs sent | decoded | onset_tov (s) | onset_bind | age_bind | y_max | tov_max (s) | floor ticks | net_bind / first sends | w_min_over_c | law-side onset (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Bpp; lifetime T=0p4, hold 0 (S5) | 6 | 0.8094 | 0.8094 | 198 | 147 | 8.215 | 0.217 | 0.0026 | 4.813 | 38.741 | 0 | 0.907 | 0.1730 | 8.2 |

Column for column against the printed row: identical (10 columns)

Wall time per run (s): 138, 126, 126, 132, 126, 123


(IDENT: 6 runs, 142 s wall at 10 workers)


### OV-long-c (delta = 0.05)

| row | seeds | whole-run delivered | on time (whole run) | repairs sent | decoded | onset_tov (s) | onset_bind | age_bind | y_max | tov_max (s) | floor ticks | net_bind / first sends | w_min_over_c | law-side onset (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Bpp; lifetime T=0p4, hold 0 (S5) | 6 | 0.8094 | 0.8094 | 198 | 147 | 8.215 | 0.217 | 0.0026 | 4.813 | 38.741 | 0 | 0.907 | 0.1730 | 8.2 |
| rt; today's Realtime, delta=0p05 (E-rt) | 3 | 0.8107 | 0.8101 | 147 | 95 | - | - | - | - | - | - | - | - | - |

Dominance (12.3), paired steady window, n = paired seeds:

| build | baseline | best point | share | on time | p50 | outcome |
|---|---|---|---|---|---|---|
| B'' | rt; today's Realtime, delta=0p05 (E-rt) | T=0p4 | -0.00549 [-0.00559, -0.00538] | -0.00549 [-0.00559, -0.00538] | -0.0531 [-0.0531, -0.0531] | worse |

| build | baseline | n | share bar | p50 bar | steady share (build / base) | steady p50 (build / base) |
|---|---|---|---|---|---|---|
| B'' | rt; today's Realtime, delta=0p05 (E-rt) | 3 | 0.009592 | 0.008616 | 0.8027 / 0.8082 | 0.2254 / 0.1723 |

(CTRL: 3 runs, 229 s wall at 10 workers)


### OV-long-f (delta = 0.015)

| row | seeds | whole-run delivered | on time (whole run) | repairs sent | decoded | onset_tov (s) | onset_bind | age_bind | y_max | tov_max (s) | floor ticks | net_bind / first sends | w_min_over_c | law-side onset (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Bpp; lifetime T=0p4, hold 0 (S5) | 3 | 0.8136 | 0.8136 | 122 | 96 | 27.315 | 0.707 | 0.0025 | 1.497 | 38.864 | 0 | 0.911 | 0.5740 | 27.2 |
| R7p; lifetime T=0p4, hold 0 (S5) | 3 | 0.8109 | 0.8109 | 122 | 96 | 15.587 | 0.408 | 0.0026 | 2.686 | 38.819 | 0 | 0.909 | 0.3272 | 15.2 |
| R8; lifetime T=0p4, hold 0 (S5) | 3 | 0.8094 | 0.8094 | 122 | 96 | 7.838 | 0.207 | 0.0026 | 5.177 | 38.767 | 0 | 0.907 | 0.1638 | 7.7 |
| rt; today's Realtime, delta=0p015 (E-rt) | 3 | 0.8107 | 0.8099 | 72 | 4 | - | - | - | - | - | - | - | - | - |

Dominance (12.3), paired steady window, n = paired seeds:

| build | baseline | best point | share | on time | p50 | outcome |
|---|---|---|---|---|---|---|
| B'' | rt; today's Realtime, delta=0p015 (E-rt) | T=0p4 | -0.00176 [-0.00185, -0.00168] | -0.00176 [-0.00186, -0.00168] | -0.16 [-0.16, -0.16] | worse |
| R7' | rt; today's Realtime, delta=0p015 (E-rt) | T=0p4 | -0.00402 [-0.00409, -0.00391] | -0.00402 [-0.00409, -0.00392] | -0.16 [-0.16, -0.16] | worse |
| R8 | rt; today's Realtime, delta=0p015 (E-rt) | T=0p4 | -0.00559 [-0.00569, -0.00545] | -0.00559 [-0.00569, -0.00545] | -0.0465 [-0.0465, -0.0465] | worse |

| build | baseline | n | share bar | p50 bar | steady share (build / base) | steady p50 (build / base) |
|---|---|---|---|---|---|---|
| B'' | rt; today's Realtime, delta=0p015 (E-rt) | 3 | 0.009592 | 0.008616 | 0.8064 / 0.8082 | 0.3323 / 0.1723 |
| R7' | rt; today's Realtime, delta=0p015 (E-rt) | 3 | 0.009592 | 0.008616 | 0.8041 / 0.8082 | 0.3323 / 0.1723 |
| R8 | rt; today's Realtime, delta=0p015 (E-rt) | 3 | 0.009592 | 0.008616 | 0.8026 / 0.8082 | 0.2188 / 0.1723 |

(NEGF: 12 runs, 279 s wall at 10 workers)


### OV-long-g (delta = 0.01)

| row | seeds | whole-run delivered | on time (whole run) | repairs sent | decoded | onset_tov (s) | onset_bind | age_bind | y_max | tov_max (s) | floor ticks | net_bind / first sends | w_min_over_c | law-side onset (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Bpp; lifetime T=0p4, hold 0 (S5) | 3 | 0.8155 | 0.8155 | 90 | 71 | - | 1.000 | 0.0025 | 0.999 | 38.841 | 0 | 0.911 | 0.8069 | - |
| R7p; lifetime T=0p4, hold 0 (S5) | 3 | 0.8125 | 0.8125 | 90 | 71 | 23.292 | 0.605 | 0.0026 | 1.858 | 38.845 | 0 | 0.910 | 0.4908 | 23.2 |
| R8; lifetime T=0p4, hold 0 (S5) | 3 | 0.8102 | 0.8102 | 90 | 71 | 11.740 | 0.309 | 0.0026 | 3.510 | 38.772 | 0 | 0.907 | 0.2455 | 11.7 |
| rt; today's Realtime, delta=0p01 (E-rt) | 3 | 0.8108 | 0.8099 | 45 | 3 | - | - | - | - | - | - | - | - | - |

Dominance (12.3), paired steady window, n = paired seeds:

| build | baseline | best point | share | on time | p50 | outcome |
|---|---|---|---|---|---|---|
| B'' | rt; today's Realtime, delta=0p01 (E-rt) | T=0p4 | -3.81e-05 [-0.000151, 9.82e-05] | -3.81e-05 [-0.000151, 9.82e-05] | -0.162 [-0.163, -0.16] | worse |
| R7' | rt; today's Realtime, delta=0p01 (E-rt) | T=0p4 | -0.00254 [-0.00258, -0.00251] | -0.00254 [-0.00258, -0.00251] | -0.16 [-0.16, -0.16] | worse |
| R8 | rt; today's Realtime, delta=0p01 (E-rt) | T=0p4 | -0.0048 [-0.00487, -0.00468] | -0.0048 [-0.00487, -0.00468] | -0.107 [-0.108, -0.105] | worse |

| build | baseline | n | share bar | p50 bar | steady share (build / base) | steady p50 (build / base) |
|---|---|---|---|---|---|---|
| B'' | rt; today's Realtime, delta=0p01 (E-rt) | 3 | 0.009592 | 0.008616 | 0.8081 / 0.8082 | 0.3345 / 0.1723 |
| R7' | rt; today's Realtime, delta=0p01 (E-rt) | 3 | 0.009592 | 0.008616 | 0.8056 / 0.8082 | 0.3323 / 0.1723 |
| R8 | rt; today's Realtime, delta=0p01 (E-rt) | 3 | 0.009592 | 0.008616 | 0.8034 / 0.8082 | 0.2797 / 0.1723 |

(NEGG: 12 runs, 312 s wall at 10 workers)


### FALSE1 (CL-long-c, delta 0.05, T = 2, dhat_bias 0.183)

| row | seeds | whole-run delivered | on time (whole run) | repairs sent | decoded | onset_tov (s) | onset_bind | age_bind | y_max | tov_max (s) | floor ticks | net_bind / first sends | w_min_over_c | law-side onset (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Bpp-bias0.183; lifetime T=2, hold 0 (S5) | 3 | 0.9990 | 0.6408 | 5127 | 3573 | - | 1.000 | 0.0022 | 0.190 | 7.532 | 0 | 0.000 | 0.8992 | - |
| Bpp; lifetime T=2, hold 0 (S5) | 3 | 0.9990 | 0.6408 | 5127 | 3573 | - | - | - | 0.000 | 0.000 | 0 | 0.000 | 1.0000 | - |
| R7p-bias0.183; lifetime T=2, hold 0 (S5) | 3 | 0.9990 | 0.6408 | 5127 | 3573 | - | 1.000 | 0.0022 | 0.646 | 7.532 | 0 | 0.000 | 0.8992 | - |
| R7p; lifetime T=2, hold 0 (S5) | 3 | 0.9990 | 0.6408 | 5127 | 3573 | - | - | - | 0.000 | 0.000 | 0 | 0.000 | 1.0000 | - |
| R8-bias0.183; lifetime T=2, hold 0 (S5) | 3 | 0.9990 | 0.6408 | 5127 | 3573 | 5.945 | 0.792 | 0.0022 | 1.291 | 7.532 | 0 | 0.000 | 0.7658 | 5.8 |
| R8; lifetime T=2, hold 0 (S5) | 3 | 0.9990 | 0.6408 | 5127 | 3573 | - | - | - | 0.000 | 0.000 | 0 | 0.000 | 1.0000 | - |

| law | seed | delivered (bias - none) | on time (bias - none) | recovery (bias - none, s) | ov_frac (bias) | y_max (bias) | tov_max (bias, s) |
|---|---|---|---|---|---|---|---|
| B'' | 0 | +0.00000 | +0.00000 | +0.000 | 0.4457 | 0.187 | 7.4159 |
| B'' | 1 | +0.00000 | +0.00000 | +0.000 | 0.4545 | 0.191 | 7.5700 |
| B'' | 2 | +0.00000 | +0.00000 | +0.000 | 0.4571 | 0.192 | 7.6100 |
| R7' | 0 | +0.00000 | +0.00000 | +0.000 | 0.4457 | 0.638 | 7.4159 |
| R7' | 1 | +0.00000 | +0.00000 | +0.000 | 0.4545 | 0.646 | 7.5700 |
| R7' | 2 | +0.00000 | +0.00000 | +0.000 | 0.4571 | 0.652 | 7.6100 |
| R8 | 0 | +0.00000 | +0.00000 | +0.000 | 0.4457 | 1.277 | 7.4159 |
| R8 | 1 | +0.00000 | +0.00000 | +0.000 | 0.4545 | 1.293 | 7.5700 |
| R8 | 2 | +0.00000 | +0.00000 | +0.000 | 0.4571 | 1.304 | 7.6100 |

| law | seed | first false tick ov_t0 (s) | onset_t (s) | onset_tov (s) | tov_max (s) | y_max | predicted onset bin, unbiased series (s) |
|---|---|---|---|---|---|---|---|
| B'' | 0 | 3.664 | - | - | 7.416 | 0.187 | - |
| B'' | 1 | 3.682 | - | - | 7.570 | 0.191 | - |
| B'' | 2 | 3.684 | - | - | 7.610 | 0.192 | - |
| R7' | 0 | 3.664 | - | - | 7.416 | 0.638 | - |
| R7' | 1 | 3.682 | - | - | 7.570 | 0.646 | - |
| R7' | 2 | 3.684 | - | - | 7.610 | 0.652 | - |
| R8 | 0 | 3.664 | 9.602 | 5.938 | 7.416 | 1.277 | 9.610 |
| R8 | 1 | 3.682 | 9.630 | 5.948 | 7.570 | 1.293 | 9.640 |
| R8 | 2 | 3.684 | 9.634 | 5.950 | 7.610 | 1.304 | 9.640 |

(FALSE1: 18 runs, 146 s wall at 10 workers)


### FALSE2 (CL-long, delta 50, T = 2, dhat_bias 0.108)

| row | seeds | whole-run delivered | on time (whole run) | repairs sent | decoded | onset_tov (s) | onset_bind | age_bind | y_max | tov_max (s) | floor ticks | net_bind / first sends | w_min_over_c | law-side onset (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Bpp-bias0.108; lifetime T=2, hold 0 (S5) | 3 | 0.9637 | 0.8181 | 16219 | 4642 | 0.040 | 0.376 | 0.2041 | 2.516 | 0.100 | 0 | 0.036 | 0.3978 | -0.2 |
| Bpp; lifetime T=2, hold 0 (S5) | 3 | 0.9990 | 0.6384 | 12912 | 3928 | - | 1.000 | 1.0000 | 0.117 | 0.005 | 0 | 0.000 | 0.9998 | - |
| R7p-bias0.108; lifetime T=2, hold 0 (S5) | 3 | 0.9421 | 0.9300 | 18380 | 5114 | 0.033 | 0.414 | 0.2724 | 5.566 | 0.075 | 0 | 0.036 | 0.1794 | -0.2 |
| R7p; lifetime T=2, hold 0 (S5) | 3 | 0.9990 | 0.6384 | 12912 | 3928 | - | 1.000 | 1.0000 | 0.000 | 0.005 | 0 | 0.000 | 0.9998 | - |
| R8-bias0.108; lifetime T=2, hold 0 (S5) | 3 | 0.9348 | 0.9246 | 19101 | 5288 | 0.029 | 0.415 | 0.3172 | 9.957 | 0.066 | 0 | 0.036 | 0.1064 | -0.2 |
| R8; lifetime T=2, hold 0 (S5) | 3 | 0.9990 | 0.6384 | 12912 | 3928 | - | 1.000 | 1.0000 | 0.000 | 0.005 | 0 | 0.000 | 0.9998 | - |

| law | seed | delivered (bias - none) | on time (bias - none) | recovery (bias - none, s) | ov_frac (bias) | y_max (bias) | tov_max (bias, s) |
|---|---|---|---|---|---|---|---|
| B'' | 0 | -0.03604 | +0.18351 | -3.600 | 0.005961 | 2.568 | 0.1020 |
| B'' | 1 | -0.03720 | +0.18970 | -3.800 | 0.006327 | 2.714 | 0.1080 |
| B'' | 2 | -0.03266 | +0.16585 | -3.300 | 0.005149 | 2.265 | 0.0900 |
| R7' | 0 | -0.05714 | +0.28966 | -5.700 | 0.004572 | 5.703 | 0.0760 |
| R7' | 1 | -0.05670 | +0.28624 | -5.700 | 0.004788 | 5.883 | 0.0800 |
| R7' | 2 | -0.05691 | +0.29902 | -5.700 | 0.003993 | 5.112 | 0.0680 |
| R8 | 0 | -0.05992 | +0.28873 | -5.800 | 0.003192 | 6.495 | 0.0540 |
| R8 | 1 | -0.06529 | +0.27917 | -5.700 | 0.004746 | 12.386 | 0.0780 |
| R8 | 2 | -0.06726 | +0.29070 | -5.900 | 0.00394 | 10.990 | 0.0660 |

| law | seed | first false tick ov_t0 (s) | onset_t (s) | onset_tov (s) | tov_max (s) | y_max | predicted onset bin, unbiased series (s) |
|---|---|---|---|---|---|---|---|
| B'' | 0 | 3.664 | 3.704 | 0.040 | 0.102 | 2.568 | 3.710 |
| B'' | 1 | 3.646 | 3.686 | 0.040 | 0.108 | 2.714 | 3.690 |
| B'' | 2 | 3.684 | 3.724 | 0.040 | 0.090 | 2.265 | 3.730 |
| R7' | 0 | 3.664 | 3.700 | 0.036 | 0.076 | 5.703 | 3.710 |
| R7' | 1 | 3.646 | 3.682 | 0.036 | 0.080 | 5.883 | 3.690 |
| R7' | 2 | 3.684 | 3.712 | 0.028 | 0.068 | 5.112 | 3.730 |
| R8 | 0 | 3.664 | 3.696 | 0.032 | 0.054 | 6.495 | 3.700 |
| R8 | 1 | 3.646 | 3.676 | 0.030 | 0.078 | 12.386 | 3.690 |
| R8 | 2 | 3.684 | 3.708 | 0.024 | 0.066 | 10.990 | 3.720 |

(FALSE2: 18 runs, 159 s wall at 10 workers)


## Follow-up registration (after review; written and committed before the parts EQ, RT50, FRESH1, FRESH2 and FALSE3 run; §15.15.4)

**Status of FALSE1 and FALSE2 above.**
- The biases were found by the rule on the unbiased CAL traces of seeds 0–2, not by biased trial rows. Those traces are the unbiased side of each scored difference.
- So the crossings on seeds 0–2 are witnesses by construction, and confirm only the rule's agreement with the simulator. Their "held" is withdrawn.
- **Only FRESH1 and FRESH2 (seeds 3, 4, 5) may read held.**

**The region where all three inequalities hold** (reading, duration, a shed at or after the onset) is **empty** for δ ∈ [0.022, 0.05] and T ∈ [0.4, 3]. This comes from the fluid scan `neg_region.py` and from the CAL traces (no b < 0.99, any build), so no such cell is registered.
- The fluid scan's "cost before onset" column overstates at T ≤ 1.5, because it assumes the head sits at c. The traces give 0.705 at T = 0.4.
- **What does cost** is reading plus cost before any onset, which every build pays alike: **FALSE3**.

**Parts, seeds and predictions.**

*FRESH1* (CL-long drain, δ = 0.05, T = 2, `dhat_bias` 0.183, seeds 3–5, each build with and without the bias).
- **Witness:** `ov_t0` in [3.6, 3.8] s and `tov_max` in [7.3, 7.7] s at every biased seed. A miss voids the seed.
- **R8:** `y_max` in [1.0, 1.6] and `onset_t` in [9.3, 9.9] s at every seed.
- **R7′:** `y_max` in [0.5, 1.0). **B″:** `y_max` in [0.1, 0.3].
- **Every build:** delivered, on time and recovery, biased minus unbiased, exactly 0.
- **Falsifiers:** R8 not crossing at a seed (b₁ sat at seed 2's own b\*, so this can happen); R7′ or B″ crossing; any nonzero difference.

*FRESH2* (CL-long drain, δ = 50, T = 2, `dhat_bias` 0.108, seeds 3–5).
- **Witness:** `ov_t0` in [3.6, 3.8] s and `onset_t` in [3.65, 3.80] s.
- **Every build crosses** (`y_max` > 1) at every seed.
- **Fixed bounds:**
  - delivered (bias − none) in [−0.10, −0.01];
  - on time (bias − none) > 0;
  - biased recovery ≤ unbiased + 0.1 s.
- **Number ranges** (seeds 0–2's per-seed predictions, widened by their bands):

| build | delivered | on time | recovery, biased |
|---|---|---|---|
| B″ | [−0.084, −0.019] | [+0.11, +0.38] | [0, 2.9] s |
| R7′ | [−0.091, −0.043] | [+0.21, +0.38] | [0, 1.0] s |
| R8 | [−0.093, −0.048] | [+0.21, +0.38] | [0, 1.0] s |

*FALSE3* (CL-long drain, δ = 0.05, T = 2, `dhat_bias` 0.335 = the maximum over CAL seeds of the least bias at which the rule sheds a head: 0.335, 0.335, 0.26; seeds 3–5).
- **Every build sheds before any onset:** delivered (bias − none) < 0 at every seed. The shed is the same in every build, so the delivered differences of B″, R7′ and R8 agree within ±0.0005 at each seed.
- **On time:** (bias − none) ≥ 0.
- **R8** crosses later, at about 10 s (`y_max` 1.19–1.22 on CAL seeds), and adds no shed (the region above is empty). **R7′ and B″** do not cross (`y_max` < 1).
- **Size at the edge:** about −0.0003 delivered at CAL seeds 0–1 and −0.008 at seed 2. Reported, not banded.
- **Falsifiers:** a zero or positive delivered difference at a seed; builds disagreeing beyond ±0.0005.

*RT50* (CL-long, δ = 50, 3 seeds): the no-queue arm and the engine-queue arm, and the builds' unbiased rows at T = 0.4 (T = 2 is stored above).
- **Predicted, from the stored 12-seed rows in results-confirm3e:**
  - both arms: delivered 0.925 ± 0.003, on time 0.925 ± 0.003, recovery 0 s;
  - the builds at T = 0.4: delivered 0.940 ± 0.003, on time equal to delivered within 0.003, recovery 0 s, all three builds identical (no onset).
- **Words, read on these readouts:**
  - at T = 2 the builds are **worse than the old design** on on time (−0.29) and recovery (+5.8 s), and better on delivered;
  - at T = 0.4 they are **better** on delivered and on time, with recovery equal.
- **Falsifier:** the arms outside the bands, or the opposite sign of either comparison.

*EQ* (OV-long-e, -f and -g; the engine-queue arm, 3 seeds; the build rows of -f and -g are stored, and -e's are re-run).
- **Predicted, every build:** **dominates**. The fluid shares and p50 gains are in §15.15.4's table.
- **Premise:** the arm's steady p50 is 0.729 ± 0.03 s. If it falls outside, the p50 numbers are void and the words are still read.
- **Falsifier:** a share below −bar (printed, ≈ 0.0096), or any other word.
- **Bands:** ±0.002 on share and ±0.012 s on p50. results-r8's R8 share against this arm read 0.0021 outside its band, so out-of-band shares are expected to be possible.

**Budget:** 9 + 15 + 18 + 18 + 18 runs, under 30 minutes.

## Follow-up results (2026-12-01; run after the follow-up registration 205e09b9; 141 runs, about 13 minutes at 12 workers)

| part | prediction | measured | verdict |
|---|---|---|---|
| EQ, e / f / g, every build | dominates the engine-queue arm | **dominates** in all 9 rows. Share −0.0045 / −0.0062 / −0.0073 (e), −0.0027 / −0.0051 / −0.0068 (f), −0.0009 / −0.0036 / −0.0060 (g), against a 0.0096 bar; the arm's p50 is 0.7293 s (the premise holds) | **held.** Every share is in band. Four p50 gains are 13–18 ms out of the ±12 ms band (R7′ at e and f, R8 at f and g; the builds are faster than predicted) |
| RT50, the arms in the δ = 50 drain | 0.925 / 0.925 / 0 s | rt and rteq both 0.9251 / 0.9251 / 0.00 s | held |
| RT50, builds at T = 0.4 | 0.940 ± 0.003, identical, recovery 0 | 0.9415 / 0.9414 / 0.00 s, all three identical | held |
| RT50, the words | worse than the old design at T = 2 (on time, recovery); better at T = 0.4 | T = 2: on time 0.638 against 0.925, recovery 5.9 s against 0 s, delivered 0.999 against 0.925. T = 0.4: delivered and on time 0.941 against 0.925, recovery equal | **held** |
| FRESH1 (δ = 0.05, T = 2, b 0.183, seeds 3–5) | R8 crosses at about 9.6 s; R7′ and B″ do not; every difference 0 | R8 `y_max` 1.256 / 1.264 / 1.274, onset 9.62 s; R7′ 0.63, B″ 0.19; every difference exactly 0. Witness: `ov_t0` 3.66–3.68 s, `tov_max` 7.36–7.54 s | **held** |
| FRESH2 (δ = 50, T = 2, b 0.108, seeds 3–5): crossing, witness | every build crosses; `ov_t0` and `onset_t` in band | all cross (`y_max` 1.36–6.5); `ov_t0` 3.64–3.69 s, `onset_t` 3.67–3.73 s | held |
| FRESH2: fixed bounds | delivered in [−0.10, −0.01]; on time > 0; recovery no later | **B″ seed 3: delivered −0.0052, outside the bound.** Every other row is inside: B″ −0.036 / −0.038; R7′ −0.046 to −0.059; R8 −0.058 to −0.061. On time > 0 and recovery earlier in every row | **failed** (one row of nine) |
| FRESH2: number ranges | B″ [−0.084, −0.019], R7′ [−0.091, −0.043], R8 [−0.093, −0.048] (with the on-time and recovery ranges) | B″ seed 3 is out on all three readouts (on time +0.028, recovery 5.5 s); R7′ seed 3's recovery is 1.3 s (range [0, 1.0]); every other number is in range | partly out |
| FALSE3 (δ = 0.05, T = 2, b 0.335, seeds 3–5) | every build sheds before any onset (delivered < 0) | **delivered, on time and recovery differences exactly 0** in all nine rows. R8 crosses at about 10.0 s (`y_max` 1.18–1.20) and sheds nothing | **failed** |

**What the misses say.**
- **FRESH2, B″ at seed 3.**
  - The false clock ran 54 ms. B″'s y reached only 1.36, so w stayed at about 1.3 s and only the oldest heads went.
  - The shed ends the high-x_raw rise, so the episode does not grow after it. This is the same mechanism as seed 2's band miss in FALSE2.
  - B″'s onset, 40 ms after the clock starts, sits at the edge of that short rise. Whether it sheds 0.5 % or 4 % depends on the rise's length at the seed.
  - R7′ and R8 cross earlier in their own y and shed the whole backlog at every seed.
- **FALSE3.**
  - b₃ = 0.335 was the least shedding bias at CAL seeds 0–1, with an excess of only 5 ms. On seeds 3–5 the head at the drain's start is younger (the episodes start at 3.66–3.68 s, as at seeds 0–1), so c⁺/x̄ ≈ 1.53 s stays above it.
  - So the cost before the onset does exist (seed 2: 161 ms of excess at 0.335), but its least bias is seed-dependent. On fresh seeds it is above 0.335.
  - The registered cell did not produce a cost. It is reported failed, not re-tuned.

**What this means.**
- **The engine-queue arm.** Below the edge (δ = 0.022, 0.015, 0.01) every build dominates the shipped engine-queue arm, by +0.40 to +0.56 s on p50 and +0.80 on on time, at a share cost of 0.001–0.007 inside the bar.
  - If the hand-off gate does not become the default, the band where the three-knob builds lose closes at these δ in sustained overload.
  - Against the gated arm it stays open, as Part 1 measured.
- **The δ = 50 drain under a correct reading.** Both old arms drop the outage's units: 0.925 delivered, 0.925 on time, recovery 0.
  - At T = 2 every build keeps the 1.5 s stale backlog. They are worse than the old design on on time (−0.29) and recovery (+5.8 s), and better only on delivered (+0.074).
  - At T = 0.4 they beat it on both delivered and on time (0.941 against 0.925).
  - So the loss is the lifetime choice T = 2 at δ = 50, not the law.
- **False readings.**
  - The fresh-seed FRESH1 rows hold: at δ = 0.05, T = 2, a bias of 0.183 makes R8's ramp cross with no shed, at every seed.
  - At δ = 50 a bias of 0.108 makes R7′ and R8 shed the backlog at every seed. B″ sheds 0.5–4 % depending on the seed; one row fell outside its registered bound.
  - The region where reading, duration and a shed at or past the onset all hold is empty for δ ∈ [0.022, 0.05] (fluid scan and traces).
  - The cost before the onset, which every build pays alike, appeared on one CAL seed only. On fresh seeds it needs a bias above 0.335.
  - **No result here supports "false readings cost nothing":**
    - at δ = 50 they cost 3–6 % of delivered units (and buy on time);
    - at mid δ a large enough bias sheds in every build;
    - neither cost depends on the earlier onsets of R7′ and R8.

## Follow-up driver output

### OV-long-e (delta = 0.022)

| row | seeds | whole-run delivered | on time (whole run) | repairs sent | decoded | onset_tov (s) | onset_bind | age_bind | y_max | tov_max (s) | floor ticks | net_bind / first sends | w_min_over_c | law-side onset (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Bpp; lifetime T=0p4, hold 0 (S5) | 3 | 0.8116 | 0.8116 | 149 | 117 | 18.621 | 0.486 | 0.0026 | 2.179 | 38.836 | 0 | 0.909 | 0.3926 | 18.2 |
| R7p; lifetime T=0p4, hold 0 (S5) | 3 | 0.8099 | 0.8099 | 149 | 117 | 10.697 | 0.282 | 0.0026 | 3.855 | 38.773 | 0 | 0.908 | 0.2233 | 10.4 |
| R8; lifetime T=0p4, hold 0 (S5) | 3 | 0.8089 | 0.8089 | 149 | 117 | 5.383 | 0.143 | 0.0026 | 7.495 | 38.738 | 0 | 0.906 | 0.1117 | 5.2 |
| rteq; today's Realtime, delta=0p022 (E-rt) (engine queue) | 3 | 0.8246 | 0.0422 | 96 | 19 | - | - | - | - | - | - | - | - | - |

Dominance (12.3), paired steady window, n = paired seeds:

| build | baseline | best point | share | on time | p50 | outcome |
|---|---|---|---|---|---|---|
| B'' | rteq; today's Realtime, delta=0p022 (E-rt) (engine queue) | T=0p4 | -0.00447 [-0.00463, -0.00429] | 0.805 [0.804, 0.805] | 0.397 [0.397, 0.397] | dominates |
| R7' | rteq; today's Realtime, delta=0p022 (E-rt) (engine queue) | T=0p4 | -0.00618 [-0.00625, -0.00604] | 0.803 [0.803, 0.803] | 0.482 [0.48, 0.483] | dominates |
| R8 | rteq; today's Realtime, delta=0p022 (E-rt) (engine queue) | T=0p4 | -0.00733 [-0.0074, -0.00724] | 0.802 [0.801, 0.802] | 0.559 [0.559, 0.559] | dominates |

| build | baseline | n | share bar | p50 bar | steady share (build / base) | steady p50 (build / base) |
|---|---|---|---|---|---|---|
| B'' | rteq; today's Realtime, delta=0p022 (E-rt) (engine queue) | 3 | 0.009551 | 0.03647 | 0.8045 / 0.8090 | 0.3323 / 0.7293 |
| R7' | rteq; today's Realtime, delta=0p022 (E-rt) (engine queue) | 3 | 0.009551 | 0.03647 | 0.8028 / 0.8090 | 0.2474 / 0.7293 |
| R8 | rteq; today's Realtime, delta=0p022 (E-rt) (engine queue) | 3 | 0.009551 | 0.03647 | 0.8017 / 0.8090 | 0.1706 / 0.7293 |

### OV-long-f (delta = 0.015)

| row | seeds | whole-run delivered | on time (whole run) | repairs sent | decoded | onset_tov (s) | onset_bind | age_bind | y_max | tov_max (s) | floor ticks | net_bind / first sends | w_min_over_c | law-side onset (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Bpp; lifetime T=0p4, hold 0 (S5) | 3 | 0.8136 | 0.8136 | 122 | 96 | 27.315 | 0.707 | 0.0025 | 1.497 | 38.864 | 0 | 0.911 | 0.5740 | 27.2 |
| R7p; lifetime T=0p4, hold 0 (S5) | 3 | 0.8109 | 0.8109 | 122 | 96 | 15.587 | 0.408 | 0.0026 | 2.686 | 38.819 | 0 | 0.909 | 0.3272 | 15.2 |
| R8; lifetime T=0p4, hold 0 (S5) | 3 | 0.8094 | 0.8094 | 122 | 96 | 7.838 | 0.207 | 0.0026 | 5.177 | 38.767 | 0 | 0.907 | 0.1638 | 7.7 |
| rteq; today's Realtime, delta=0p015 (E-rt) (engine queue) | 3 | 0.8247 | 0.0424 | 72 | 4 | - | - | - | - | - | - | - | - | - |

Dominance (12.3), paired steady window, n = paired seeds:

| build | baseline | best point | share | on time | p50 | outcome |
|---|---|---|---|---|---|---|
| B'' | rteq; today's Realtime, delta=0p015 (E-rt) (engine queue) | T=0p4 | -0.00272 [-0.00284, -0.00253] | 0.806 [0.806, 0.806] | 0.397 [0.397, 0.397] | dominates |
| R7' | rteq; today's Realtime, delta=0p015 (E-rt) (engine queue) | T=0p4 | -0.00514 [-0.00523, -0.00505] | 0.804 [0.804, 0.804] | 0.413 [0.413, 0.413] | dominates |
| R8 | rteq; today's Realtime, delta=0p015 (E-rt) (engine queue) | T=0p4 | -0.00683 [-0.00691, -0.00671] | 0.802 [0.802, 0.802] | 0.523 [0.521, 0.523] | dominates |

| build | baseline | n | share bar | p50 bar | steady share (build / base) | steady p50 (build / base) |
|---|---|---|---|---|---|---|
| B'' | rteq; today's Realtime, delta=0p015 (E-rt) (engine queue) | 3 | 0.009549 | 0.03647 | 0.8063 / 0.8090 | 0.3323 / 0.7293 |
| R7' | rteq; today's Realtime, delta=0p015 (E-rt) (engine queue) | 3 | 0.009549 | 0.03647 | 0.8039 / 0.8090 | 0.3162 / 0.7293 |
| R8 | rteq; today's Realtime, delta=0p015 (E-rt) (engine queue) | 3 | 0.009549 | 0.03647 | 0.8022 / 0.8090 | 0.2068 / 0.7293 |

### OV-long-g (delta = 0.01)

| row | seeds | whole-run delivered | on time (whole run) | repairs sent | decoded | onset_tov (s) | onset_bind | age_bind | y_max | tov_max (s) | floor ticks | net_bind / first sends | w_min_over_c | law-side onset (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Bpp; lifetime T=0p4, hold 0 (S5) | 3 | 0.8155 | 0.8155 | 90 | 71 | - | 1.000 | 0.0025 | 0.999 | 38.841 | 0 | 0.911 | 0.8069 | - |
| R7p; lifetime T=0p4, hold 0 (S5) | 3 | 0.8125 | 0.8125 | 90 | 71 | 23.292 | 0.605 | 0.0026 | 1.858 | 38.845 | 0 | 0.910 | 0.4908 | 23.2 |
| R8; lifetime T=0p4, hold 0 (S5) | 3 | 0.8102 | 0.8102 | 90 | 71 | 11.740 | 0.309 | 0.0026 | 3.510 | 38.772 | 0 | 0.907 | 0.2455 | 11.7 |
| rteq; today's Realtime, delta=0p01 (E-rt) (engine queue) | 3 | 0.8247 | 0.0428 | 45 | 3 | - | - | - | - | - | - | - | - | - |

Dominance (12.3), paired steady window, n = paired seeds:

| build | baseline | best point | share | on time | p50 | outcome |
|---|---|---|---|---|---|---|
| B'' | rteq; today's Realtime, delta=0p01 (E-rt) (engine queue) | T=0p4 | -0.000893 [-0.000993, -0.000752] | 0.808 [0.808, 0.808] | 0.395 [0.394, 0.397] | dominates |
| R7' | rteq; today's Realtime, delta=0p01 (E-rt) (engine queue) | T=0p4 | -0.00358 [-0.00374, -0.0034] | 0.805 [0.805, 0.806] | 0.397 [0.397, 0.397] | dominates |
| R8 | rteq; today's Realtime, delta=0p01 (E-rt) (engine queue) | T=0p4 | -0.00601 [-0.00606, -0.00592] | 0.803 [0.803, 0.803] | 0.466 [0.465, 0.468] | dominates |

| build | baseline | n | share bar | p50 bar | steady share (build / base) | steady p50 (build / base) |
|---|---|---|---|---|---|---|
| B'' | rteq; today's Realtime, delta=0p01 (E-rt) (engine queue) | 3 | 0.009549 | 0.03647 | 0.8081 / 0.8090 | 0.3345 / 0.7293 |
| R7' | rteq; today's Realtime, delta=0p01 (E-rt) (engine queue) | 3 | 0.009549 | 0.03647 | 0.8054 / 0.8090 | 0.3323 / 0.7293 |
| R8 | rteq; today's Realtime, delta=0p01 (E-rt) (engine queue) | 3 | 0.009549 | 0.03647 | 0.8030 / 0.8090 | 0.2634 / 0.7293 |

(EQ: 18 runs, 1067 s wall at 12 workers)


### RT50: the no-queue and engine-queue arms in the delta 50 drain (CL-long), against the builds' unbiased rows at T = 2 and T = 0.4

| row | seeds | whole-run delivered | on time (whole run) | repairs sent | decoded | onset_tov (s) | onset_bind | age_bind | y_max | tov_max (s) | floor ticks | net_bind / first sends | w_min_over_c | law-side onset (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| rt; today's Realtime, delta=50 (E-rt) | 3 | 0.9251 | 0.9251 | 20397 | 5584 | - | - | - | - | - | - | - | - | - |
| rteq; today's Realtime, delta=50 (E-rt) (engine queue) | 3 | 0.9251 | 0.9251 | 20397 | 5584 | - | - | - | - | - | - | - | - | - |
| Bpp; lifetime T=2, hold 0 (S5) | 3 | 0.9990 | 0.6384 | 12912 | 3928 | - | 1.000 | 1.0000 | 0.117 | 0.005 | 0 | 0.000 | 0.9998 | - |
| R7p; lifetime T=2, hold 0 (S5) | 3 | 0.9990 | 0.6384 | 12912 | 3928 | - | 1.000 | 1.0000 | 0.000 | 0.005 | 0 | 0.000 | 0.9998 | - |
| R8; lifetime T=2, hold 0 (S5) | 3 | 0.9990 | 0.6384 | 12912 | 3928 | - | 1.000 | 1.0000 | 0.000 | 0.005 | 0 | 0.000 | 0.9998 | - |
| Bpp; lifetime T=0p4, hold 0 (S5) | 3 | 0.9415 | 0.9414 | 18847 | 5234 | - | - | - | 0.000 | 0.000 | 0 | 0.050 | 1.0000 | - |
| R7p; lifetime T=0p4, hold 0 (S5) | 3 | 0.9415 | 0.9414 | 18847 | 5234 | - | - | - | 0.000 | 0.000 | 0 | 0.050 | 1.0000 | - |
| R8; lifetime T=0p4, hold 0 (S5) | 3 | 0.9415 | 0.9414 | 18847 | 5234 | - | - | - | 0.000 | 0.000 | 0 | 0.050 | 1.0000 | - |

| row | seed | delivered | on time | recovery (s) |
|---|---|---|---|---|
| rt; today's Realtime, delta=50 (E-rt) | 0 | 0.9251 | 0.9251 | 0.00 |
| rt; today's Realtime, delta=50 (E-rt) | 1 | 0.9251 | 0.9251 | 0.00 |
| rt; today's Realtime, delta=50 (E-rt) | 2 | 0.9250 | 0.9250 | 0.00 |
| rteq; today's Realtime, delta=50 (E-rt) (engine queue) | 0 | 0.9251 | 0.9251 | 0.00 |
| rteq; today's Realtime, delta=50 (E-rt) (engine queue) | 1 | 0.9251 | 0.9251 | 0.00 |
| rteq; today's Realtime, delta=50 (E-rt) (engine queue) | 2 | 0.9250 | 0.9250 | 0.00 |
| Bpp; lifetime T=2, hold 0 (S5) | 0 | 0.9990 | 0.6400 | 5.80 |
| Bpp; lifetime T=2, hold 0 (S5) | 1 | 0.9991 | 0.6437 | 5.80 |
| Bpp; lifetime T=2, hold 0 (S5) | 2 | 0.9988 | 0.6315 | 6.00 |
| R7p; lifetime T=2, hold 0 (S5) | 0 | 0.9990 | 0.6400 | 5.80 |
| R7p; lifetime T=2, hold 0 (S5) | 1 | 0.9991 | 0.6437 | 5.80 |
| R7p; lifetime T=2, hold 0 (S5) | 2 | 0.9988 | 0.6315 | 6.00 |
| R8; lifetime T=2, hold 0 (S5) | 0 | 0.9990 | 0.6400 | 5.80 |
| R8; lifetime T=2, hold 0 (S5) | 1 | 0.9991 | 0.6437 | 5.80 |
| R8; lifetime T=2, hold 0 (S5) | 2 | 0.9988 | 0.6315 | 6.00 |
| Bpp; lifetime T=0p4, hold 0 (S5) | 0 | 0.9412 | 0.9412 | 0.00 |
| Bpp; lifetime T=0p4, hold 0 (S5) | 1 | 0.9422 | 0.9422 | 0.00 |
| Bpp; lifetime T=0p4, hold 0 (S5) | 2 | 0.9409 | 0.9409 | 0.00 |
| R7p; lifetime T=0p4, hold 0 (S5) | 0 | 0.9412 | 0.9412 | 0.00 |
| R7p; lifetime T=0p4, hold 0 (S5) | 1 | 0.9422 | 0.9422 | 0.00 |
| R7p; lifetime T=0p4, hold 0 (S5) | 2 | 0.9409 | 0.9409 | 0.00 |
| R8; lifetime T=0p4, hold 0 (S5) | 0 | 0.9412 | 0.9412 | 0.00 |
| R8; lifetime T=0p4, hold 0 (S5) | 1 | 0.9422 | 0.9422 | 0.00 |
| R8; lifetime T=0p4, hold 0 (S5) | 2 | 0.9409 | 0.9409 | 0.00 |

(RT50: 15 runs, 104 s wall at 12 workers)


### FRESH1 (CL-long-c, delta 0.05, T = 2, dhat_bias 0.183, seeds (3, 4, 5))


| law | seed | delivered (bias - none) | on time (bias - none) | recovery biased / none (s) | ov_t0 (s) | onset_t (s) | tov_max (s) | y_max (bias) |
|---|---|---|---|---|---|---|---|---|
| B'' | 3 | +0.00000 | +0.00000 | 5.70 / 5.70 | 3.663 | - | 7.366 | 0.185 |
| B'' | 4 | +0.00000 | +0.00000 | 5.70 / 5.70 | 3.669 | - | 7.362 | 0.186 |
| B'' | 5 | +0.00000 | +0.00000 | 5.90 / 5.90 | 3.682 | - | 7.536 | 0.189 |
| R7' | 3 | +0.00000 | +0.00000 | 5.70 / 5.70 | 3.663 | - | 7.366 | 0.628 |
| R7' | 4 | +0.00000 | +0.00000 | 5.70 / 5.70 | 3.669 | - | 7.362 | 0.632 |
| R7' | 5 | +0.00000 | +0.00000 | 5.90 / 5.90 | 3.682 | - | 7.536 | 0.637 |
| R8 | 3 | +0.00000 | +0.00000 | 5.70 / 5.70 | 3.663 | 9.621 | 7.366 | 1.256 |
| R8 | 4 | +0.00000 | +0.00000 | 5.70 / 5.70 | 3.669 | 9.627 | 7.362 | 1.264 |
| R8 | 5 | +0.00000 | +0.00000 | 5.90 / 5.90 | 3.682 | 9.618 | 7.536 | 1.274 |

(FRESH1: 36 runs, 169 s wall at 12 workers)


### FRESH2 (CL-long, delta 50, T = 2, dhat_bias 0.108, seeds (3, 4, 5))


| law | seed | delivered (bias - none) | on time (bias - none) | recovery biased / none (s) | ov_t0 (s) | onset_t (s) | tov_max (s) | y_max (bias) |
|---|---|---|---|---|---|---|---|---|
| B'' | 3 | -0.00518 | +0.02788 | 5.50 / 6.00 | 3.683 | 3.723 | 0.054 | 1.360 |
| B'' | 4 | -0.03632 | +0.18664 | 2.10 / 5.80 | 3.643 | 3.683 | 0.104 | 2.618 |
| B'' | 5 | -0.03793 | +0.19171 | 2.20 / 6.10 | 3.694 | 3.734 | 0.102 | 2.567 |
| R7' | 3 | -0.04615 | +0.23383 | 1.30 / 6.00 | 3.683 | 3.713 | 0.054 | 3.258 |
| R7' | 4 | -0.05649 | +0.28757 | 0.10 / 5.80 | 3.643 | 3.673 | 0.076 | 5.698 |
| R7' | 5 | -0.05911 | +0.29691 | 0.10 / 6.10 | 3.694 | 3.724 | 0.076 | 5.761 |
| R8 | 3 | -0.06096 | +0.29359 | 0.00 / 6.00 | 3.683 | 3.711 | 0.054 | 6.516 |
| R8 | 4 | -0.05839 | +0.28724 | 0.00 / 5.80 | 3.643 | 3.671 | 0.054 | 6.364 |
| R8 | 5 | -0.06129 | +0.29615 | 0.00 / 6.10 | 3.694 | 3.722 | 0.054 | 6.342 |

(FRESH2: 36 runs, 128 s wall at 12 workers)


### FALSE3 (CL-long-c, delta 0.05, T = 2, dhat_bias 0.335, seeds (3, 4, 5))


| law | seed | delivered (bias - none) | on time (bias - none) | recovery biased / none (s) | ov_t0 (s) | onset_t (s) | tov_max (s) | y_max (bias) |
|---|---|---|---|---|---|---|---|---|
| B'' | 3 | +0.00000 | +0.00000 | 5.70 / 5.70 | 3.663 | - | 7.366 | 0.184 |
| B'' | 4 | +0.00000 | +0.00000 | 5.70 / 5.70 | 3.669 | - | 7.362 | 0.184 |
| B'' | 5 | +0.00000 | +0.00000 | 5.90 / 5.90 | 3.682 | - | 7.536 | 0.188 |
| R7' | 3 | +0.00000 | +0.00000 | 5.70 / 5.70 | 3.663 | - | 7.366 | 0.590 |
| R7' | 4 | +0.00000 | +0.00000 | 5.70 / 5.70 | 3.669 | - | 7.362 | 0.594 |
| R7' | 5 | +0.00000 | +0.00000 | 5.90 / 5.90 | 3.682 | - | 7.536 | 0.599 |
| R8 | 3 | +0.00000 | +0.00000 | 5.70 / 5.70 | 3.663 | 9.997 | 7.366 | 1.181 |
| R8 | 4 | +0.00000 | +0.00000 | 5.70 / 5.70 | 3.669 | 9.981 | 7.362 | 1.189 |
| R8 | 5 | +0.00000 | +0.00000 | 5.90 / 5.90 | 3.682 | 10.004 | 7.536 | 1.197 |

(FALSE3: 36 runs, 62 s wall at 12 workers)

