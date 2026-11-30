# R7′ and R8 as simulated builds (three-knobs-revision4.md §15.13, §15.14): registration and results

## Registration (written and committed before any scored row runs)

**What is built.** Two builds beside B″ in `toy2`, the same machinery and code paths otherwise: `wait_limit_form = "rev7p"` (R7′, `toy2.wait_limit_w7`, §15.13.3) and `"rev8"` (R8, `toy2.wait_limit_w8`, §15.14.2, κ = 1), each with `clamp_net` as B″. Everything else (A's sender, the net clamp, the seeds, the reader) is B″'s.

**Gauges, per run (`rev4` block).** Each build's gauges read its own ramp variable y (`toy2.ONSET_Y`): `onset_bind` (overload dequeues before the onset, y ≤ 1), `onset_t` / `onset_tov` (the first y ≥ 1), `y_max`, `w_min_over_c`. New for every build: `age_bind` (overload dequeues with t_ov ≤ R, the (t_ov − R)⁺ clamp), `tov_max` (the longest overload age reached), `yfloor_ov_n`.
- **The T ≤ R misreading (§15.13.7 item 4) is fixed.** Where the secant floor binds (c⁺ ≈ 0), R7′ and R8 compute y = 0 although the true y is positive. Those overload dequeues are left out of `onset_bind`, `age_bind` and `y_max` and counted in `yfloor_ov_n`. R5's y is true there, so B″'s gauges are unchanged (its `yfloor_ov_n` is 0 by construction).
- **Bind fractions reported for every clamp, per row:** `onset_bind`, `age_bind`, the net clamp's `net_bind` / first sends, and `yfloor_ov_n`.

**Tests** (`test_toy2.R8Build`, written red-first: 6 of 6 fail on the base commit e118afe9 and pass here):
- `wait_limit_w8` equals `q24_fluid.law8` bit for bit and its vectorised form to 1e−12;
- R8's corners (T ≤ R gives 0, T = ∞ gives ∞), its onset at R + t₁/2, ±2 % continuity at every preset, monotonicity, and no branches;
- each form's gauge y reproduces its own cap;
- a simulation routes to each law (δ = 50: traces differ from rev5, the onset is at least one round, R8's is before R7′'s, `age_bind` > 0), and the three builds are identical where no onset is reached (δ = 0.005);
- the T ≤ R ticks are counted apart;
- the fingerprints differ.

**Driver:** `confirm_r8.py`. Store: fresh, in the container. Runner: a Linux container (`python:3.11-slim`, numpy 2.4.3) on a remote 20-CPU server. Not on this host.

### Identity check (not scored)
- **IDENT:** B″ at OV-long-c (δ = 0.05, T = 0.4), 6 seeds. This is the stored CTRL row of `results-rev6.md`, and it has the same fingerprint.
  - **Pass:** each of the ten printed columns equal at its printed precision (delivered 0.8094, on time 0.8094, repairs 198, decoded 147, resends 9586, net_bind 355353, credits removed 3600.3, onset_t 9.53, y_max 4.81, w_min_over_c 0.1730).
  - **Also:** seed 0 run with the base commit's code (e118afe9) and with this branch's, every key equal (`check_ident_r8.py`). The rev4 block is compared key by key; the only difference allowed is keys this branch adds.
- **These runs are also the timing rows.** They are read for nothing else.

### Scored cells, n, and the reading

The reading rules are §12.2, §12.3 and §15.5's, unchanged: dominance at T = 0.4 on the paired steady window [H₁, 40 − τ]. The undelivered count at +∞ in p50.
- **Bars (registered rule):** share and on time `max(0.05·(1 − ref), 1/units, NF_n)`, p50 `max(NF_n, 0.05·p50_ref)`. Here ref is the baseline's paired-window mean at n seeds, and NF_n is OV-long-q's A/A floor at n (n = 3: share 1.02e−4, on time 1.02e−4, p50 0).
- **The paired n is min(build seeds, baseline seeds) = 3 in every cell.** Seeds 3–5 of the 6-seed rows appear only in the gauge rows.
- **No doubling.** An "undetermined" word is possible: at n = 3 the reader returns one when an interval straddles a bar, and §12.3 would allow one doubling.
  - It is reported as **undetermined**, with its interval, and neither confirms nor refutes a predicted word.
  - If its interval lies entirely above −bar, it is also reported as "not worse (undetermined)" (§14.5's rule).
- **Falsifiers are read at the bar the run prints:** the registered rule at n = 3, applied to the measured baseline. The "≈" values below are what the predictions assumed, not the thresholds.
- **Number bands.** Where a cell predicts numbers as well as a word, §15.5's bands are applied (±0.002 on share, ±0.012 s on p50), and each number is reported "in band" or "out of band". A word can hold while its numbers fall out of band; both are reported.
- **1/units** uses the cell's base `n_total` (480 000) in the ending-overload cells, as in `confirm_rev6`. It is 2.1e−6 and never binds.

| cell | rows (seeds) | paired n | bars the predictions assume |
|---|---|---|---|
| **OV-long-c** (δ = 0.05, T = 0.4, sustained) | B″ (IDENT's 6), R7′ 6, R8 6; no-queue rt 3, engine-queue rteq 3 | 3 | share 0.0096, p50 0.0086 s against rt; share 0.0088 against rteq |
| **OV-long-e** (δ = 0.022, T = 0.4, sustained: R8's band edge, §15.14.4) | B″ 6, R7′ 6, R8 6; no-queue rt 3 | 3 | share ≈ 0.0096, p50 ≈ 0.0086 s against rt |
| **OVEND6-c** (12 000/s for 6 s, then 8 000/s; 344 000 units, 40 s) | B″, R7′, R8, rt, rteq: 3 each | 3 | share ≈ 0.0012, p50 ≈ 0.0014 s against rt |
| **OVEND10-c** (the same with E = 10 s; 360 000 units) | B″, R7′, R8, rt, rteq: 3 each | 3 | share ≈ 0.0026 against rt |
| **FALSE-c** (CL-long's drain, δ = 0.05, T = 0.4, `dhat_bias` 0.02) | each of B″, R7′, R8 with and without the bias: 3 each | per seed | the fixed bounds below (no bar) |
| **FALSE at δ = 50** (CL-long, T = 2, `dhat_bias` 0.02) | the same | per seed | the fixed bounds below |

Baselines: the no-queue arm (today's Realtime with no engine queue: the hand-off-gated engine, §15.12) is the scored baseline. The engine-queue arm is read the same way, and scored only where a prediction exists.

**Stop rules.**
1. IDENT fails.
2. CTRL: B″ against the fresh rt reads outside share −0.0055 ± 0.0005 or p50 −0.053 ± 0.003 s (§15.13.5).
3. Any §12.1 absolute (unfinished, l1, commit, worth, carrier, eligibility) is nonzero.

A stop ends the chain before the next part.

**Execution witnesses.** A miss means the law did not run as derived, and it **voids that row's word in both directions**: the word is reported, neither confirmed nor refuted.
- **`onset_tov` in the two sustained cells**, the seed mean within ±15 %. The three bands are disjoint, so the witness tells the builds apart:

  | cell | B″ | R7′ | R8 |
  |---|---|---|---|
  | OV-long-c | 8.27 s | 4.81 s | 2.46 s |
  | OV-long-e | 18.80 s | 10.80 s | 5.45 s |

- **`yfloor_ov_n` = 0** in every overload row (T = 0.4 > R).
- **`age_bind` is reported, but it is not a witness.** It counts t_ov ≤ R whatever the law; B″'s IDENT row reads 0.0026.
- **In the ending-overload and false-episode cells,** `onset_tov` is reported and is not a witness. B″'s onset is not reached before E = 6 s.

### Predictions (copied from the paper, fluid model; not chosen after any run)

**OV-long-c (§15.13.4, §15.14.4), against the no-queue arm:**

| build | share | p50 (positive: faster) | word | against the engine-queue arm |
|---|---|---|---|---|
| B″ (CTRL, measured before) | −0.0055 ± 0.0005 | −0.053 ± 0.003 s | worse | dominates |
| R7′ | −0.0060 | +0.003 s | **equivalent** | dominates (share −0.0072) |
| R8 | −0.0063 | +0.040 s | **dominates** | dominates (share −0.0075) |

- **Falsifiers,** at the printed bars:
  - **R8:** a p50 gain below the p50 bar (≈ +0.0086 s), or a share below −bar (≈ −0.0096).
  - **R7′:** either readout beyond its bar, in either direction.
  - **Against the engine-queue arm,** the predicted "dominates" for R7′ and for R8 is falsified by a share below −bar (≈ −0.0088), or by any other word.
- **Number bands** (§15.5): R8 share −0.0063 ± 0.002 and p50 +0.040 ± 0.012 s; R7′ share −0.0060 ± 0.002 and p50 +0.003 ± 0.012 s.
  - R8's word passes at any p50 gain of 0.0086 s or more, so its band is what tests the predicted size.

**OV-long-e (δ = 0.022, sustained, T = 0.4): R8's band edge** (§15.14.4).
- The values come from `q24_fluid.law8` and `rev7_fluid` evaluated at δ = 0.022, the machinery of §15.14.4's tables.

Against the no-queue arm:

| build | share | p50 (positive: faster) | word |
|---|---|---|---|
| B″ | −0.0041 | −0.162 s | worse |
| R7′ | −0.0052 | −0.092 s | worse |
| R8 | −0.0059 | **−0.0076 s** | **equivalent**: a tie at the edge, 1 ms inside the bar |

- **Falsifiers:** for R8, any word other than equivalent, in either direction; for B″ and R7′, any word other than worse.
- **Bands:** ±0.002 on share, ±0.012 s on p50.
  - R8's p50 band, [−0.020, +0.004] s, straddles the bar. If R8 reads "worse" in band, that is reported as the edge sitting a few ms lower than predicted, and as a falsified word.
- **The no-queue arm at δ = 0.022 runs fresh,** 3 seeds.
  - The prediction assumes its p50 is 0.172 s, as at δ = 0.05 and 0.1, because the arm has no queue.

**OVEND10-c (E = 10 s; §15.13.5, §15.14.4; rests on the lag-shed term ℓ, unvalidated):**

| build | share against rt | p50 | on time | word |
|---|---|---|---|---|
| B″ | −0.0005 | tied | | equivalent |
| R7′ | −0.0037 | tied | | **worse** |
| R8 | −0.0056 | tied | −0.0056 | **worse** |

- **Falsifiers,** at the printed bar (≈ 0.0026):
  - **R8:** a share above −bar (§15.14.4), which would mean ℓ or the descent cost is wrong;
  - **R7′:** a share at or above −bar. Its predicted margin is only 0.0011;
  - **B″:** a share outside ±bar, that is, any word other than equivalent.
- **p50 sits in post-overload headroom in both ending-overload cells** (the medians are post-end units at d_h). These words are therefore share-only in effect. The p50 comparison is printed, and the d_h premise is read as in OVEND6-c.
- U against rt (R8 −0.0082, R7′ −0.0106) is not a reader readout. It is not scored.
- The engine-queue arm is reported only.

**OVEND6-c (E = 6 s; §15.10.4, §15.13.5, §15.14.4):**

| readout | B″ | R7′ | R8 | rt |
|---|---|---|---|---|
| witness: delivered share of the units handed over in [5.5, 6.0] s | **0.857 ± 0.01** (0.900 if the cap is restored at E) | reported | reported | 0.808 ± 0.005 |
| steady share, build − rt | +0.0008 ± 0.0004 | −0.0001 ± 0.0004 | −0.0039 | |
| steady p50 | ≈ 0.028 s, within 1.4 ms of rt | the same | | ≈ 0.028 s |
| word against rt | **equivalent** | **equivalent** | **worse** | |
| whole-run delivered, build − rt | +0.005 ± 0.002 | reported | reported | |

- **Falsifiers,** at the printed bar (≈ 0.0012):
  - **R7′:** any word other than equivalent, that is, a share outside ±bar (its band is −0.0001 ± 0.0004);
  - **R8:** a share at or above −bar;
  - **B″:** any word other than equivalent, if the witness confirms ℓ.
- **Read the witness first** (B″'s row, seed mean). Every ending-overload prediction rests on ℓ:
  - **0.847–0.867** (0.857 ± 0.01): ℓ holds, and every OVEND6-c and OVEND10-c word above is scored.
  - **0.89–0.91** (0.900 ± 0.01): ℓ is refuted.
    - B″'s OVEND6-c word is then predicted "dominates", and is scored against that.
    - The OVEND6-c and OVEND10-c words of R7′ and R8, and B″'s OVEND10-c word, are **void**. They were derived with ℓ, so they are reported, neither confirmed nor falsified.
  - **Outside both, including the unassigned gap 0.867–0.89:** neither hypothesis holds. Every ending-overload word is **void** and reported only; the witness value itself is the finding.
- **The p50 word rests on the d_h premise.** A gap of more than 1.4 ms between the arms' p50 is reported as the premise failing, not as a word.
- The engine-queue arm is reported only.

**FALSE-c (§15.10.4 for B″, §15.13.5 for R7′; low confidence):** for each of B″ and R7′,
1. `ov_frac` > 0 in at least one biased seed, and `y_max` (the build's own y) ≤ 1 at every biased seed;
2. whole-run delivered and on time, biased − unbiased, within [−0.001, 0] at every seed;
3. recovery within 0.1 s.

- If `y_max` > 1 at any seed, the build shed on a false reading. The bound is void, and that is a misprediction of the false-episode length (onsets: B″ 8.0 s, R7′ 2.51 s).
- **R8:** the paper gives only its onset (1.27 s). Its rows are read with the same three readouts and **reported only**.

**FALSE at δ = 50 (§15.13.5; CL inputs, R ≈ 17.6 ms):**
- **Precondition, as in FALSE-c:** `ov_frac` > 0 in at least one biased seed. Without it there was no false reading: the cell is void, and a `y_max` ≤ 1 shows nothing.
- **Two registered predictions conflict here; this one stands, decided before the run.**
  - §15.7.5 item 1 registered `y_max` > 1 in at least one seed for B″, that is, an episode longer than B″'s 40 ms onset.
  - §15.13.5 registers R7′'s episodes as shorter than R7′'s 26 ms onset.
  - An episode over 40 ms would refute R7′ too, so at most one can stand.
  - **§15.13.5 is the prediction:** it is later, and was written with the one observed false episode (14 ms) in hand. §15.7.5 item 1 is its registered alternative.
  - The first draft of this registration said "B″: the same against 40 ms". That line was not from the paper and is withdrawn.
- **Reading, on `tov_max` of the biased rows.** The biased rows of the three builds are the same run until an onset is reached, so one episode length reads all of them:
  - under 26 ms at every seed: §15.13.5 confirmed, §15.7.5 item 1 refuted;
  - over 40 ms at any seed: §15.7.5 item 1 confirmed, §15.13.5 refuted;
  - between the two: both refuted.
  - Each build's own `y_max` is printed beside it.
- **R8** (onset 21.8 ms): reported only.
- Delivered, on time and recovery, biased − unbiased, are reported only (§15.7.5 registered none).
- **This is the cell that tests blocker 3's fix,** the onset placed one estimator round after the clock starts.

**Non-blocking, labelled.**
- **R8's onset (1.27 s) is the earliest in FALSE-c.** In a biased seed whose `tov_max` stays below it, the three builds' biased rows are the same run; the report says so.
- **A law-side onset is printed in each gauge row:** the start of the first `cap_series` window that holds a tick with y > 1.

**Not run:** the CTRL re-run of every other §14 cell, T = 1 and T = 2, and K-OV.

**Budget and cut rule.** 105 scored runs (CTRL 6, OV-long-c 12, OV-long-e 21, OVEND6-c 15, OVEND10-c 15, FALSE-c 18, FALSE at δ = 50 18) plus 6 + 1 + 1 identity runs, at 6 workers, total under 5 h.
- If the IDENT wall times project the scored parts past 4 h, the cut is made in a commit before any scored row, in this order: FALSE at δ = 50 dropped first; then the 6-seed rows of R7′ and R8 at OV-long-c cut to 3 seeds (the paired n stays 3).
- No cut after a scored row has run.

## Identity check (run 2026-11-30, before any scored row; not scored)

- **Runner:** the container above, source shipped as a tar of this branch's `tools/toy`, with the base commit e118afe9 as `git archive`.
- **IDENT passes.** B″ at OV-long-c, T = 0.4, 6 seeds (fingerprint 8c9773dff0…), reproduces the `results-rev6.md` CTRL row on all ten printed columns at their printed precision: 0.8094, 0.8094, 198, 147, 9586, 355353, 3600.3, 9.53, 4.81 and 0.1730.
- **Seed 0, base commit against this branch** (`check_ident_r8.py compare`): every one of the 124 top-level keys is equal, the `rev4` block included key by key. Two readouts are NaN in both (`iso_p50`, `iso_mean`, which are empty). The branch adds only `age_bind`, `tov_max` and `yfloor_ov_n`.
- **B″'s new gauges on this row:**
  - `onset_tov` 8.215 s (predicted 8.27 s, inside ±15 %);
  - `onset_bind` 0.217 (as results-rev6);
  - `age_bind` 0.0026 (R5 has no age clamp; the share is reported only);
  - `tov_max` 38.74 s;
  - `yfloor_ov_n` 0;
  - net clamp bind fraction 0.907 (§14.8: 0.75–0.91).
- **Timing:** 145–151 s per OV-long-c run at 6 workers, with the server's load near 24–31 from other work.
  - That projects the 84 scored runs at about 6 workers × 150 s → roughly 40–60 min.
  - That is inside the budget, so no cut.
