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

