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

## Results (2026-11-30; all scored parts, run after the amended registration caea6cb3)

**Where and how long.** The same container, 8 workers, 105 scored runs. The chain took 33 minutes of wall time (21 runs per sustained cell took about 10 minutes); the identity check and the full test suite are outside that. No n was cut, and no row was doubled. The driver output is below, re-read from the stored runs after one formatting fix (the bar table's baseline column); every number is unchanged.

**Stop rules.** None fired. CTRL reproduced §14.8 exactly: share −0.00549 against −0.0055 ± 0.0005, p50 −0.0531 s against −0.053 ± 0.003. The §12.1 absolutes are clean, and `yfloor_ov_n` = 0 in every row.

**Execution witnesses (`onset_tov`, ±15 %): all in band.**

| cell | B″ | R7′ | R8 |
|---|---|---|---|
| OV-long-c | 8.22 s (8.27) | 4.75 s (4.81) | 2.43 s (2.46) |
| OV-long-e | 18.63 s (18.80) | 10.68 s (10.80) | 5.39 s (5.45) |

### Against the predictions (no-queue arm unless stated; bars as printed)

| cell, build | predicted | measured | verdict |
|---|---|---|---|
| OV-long-c, R7′ | equivalent; share −0.0060, p50 +0.003 s | **equivalent**; share −0.0062, p50 +0.0034 s (bars 0.0096 / 0.0086 s) | confirmed, in band |
| OV-long-c, R8 | dominates; share −0.0063, p50 +0.040 s | **dominates**; share −0.0067, p50 +0.0406 s | confirmed, in band |
| OV-long-c, R7′ and R8 against the engine-queue arm | dominates; share −0.0072 / −0.0075 | **dominates**; share −0.0075 / −0.0054. The bar printed is 0.0096, not the assumed 0.0088 | confirmed |
| OV-long-e (δ = 0.022), R8 | equivalent (the band edge); share −0.0059, p50 −0.0076 s | **equivalent**; share −0.0061, p50 −0.0070 s (bar 0.0086 s) | confirmed, in band; the edge is where §15.14 put it |
| OV-long-e, R7′ | worse; −0.0052, −0.092 s | **worse**; −0.0050, −0.091 s | confirmed, in band |
| OV-long-e, B″ | worse; −0.0041, −0.162 s | **worse**; −0.0034, −0.160 s | confirmed, in band |
| OVEND6-c witness, B″ | 0.857 ± 0.01 (0.900 if the cap is restored at E) | **0.8605** (rt 0.8083, predicted 0.808 ± 0.005) | the lag-shed term ℓ holds, so every ending-overload word is scored |
| OVEND6-c, B″ | equivalent; share +0.0008 ± 0.0004; whole-run +0.005 ± 0.002 | share **+0.0010** (bar 0.00115): equivalent on share; whole-run +0.0062 | confirmed on share (in band); whole-run in band |
| OVEND6-c, R7′ | equivalent; −0.0001 ± 0.0004 | share **+0.0002**: equivalent on share | confirmed, in band |
| OVEND6-c, R8 | worse; −0.0039 | share **−0.0036** (beyond −0.00115): worse on share | confirmed, in band |
| OVEND10-c, B″ | equivalent; −0.0005 | share **+0.0001** (bar 0.0025): equivalent | confirmed, in band |
| OVEND10-c, R7′ | worse; −0.0037 (margin 0.0011) | share **−0.0031**: worse | confirmed, in band |
| OVEND10-c, R8 | worse; −0.0056 | share **−0.0053**: worse | confirmed, in band |
| FALSE-c (δ = 0.05), all builds | `ov_frac` > 0 in at least one biased seed, then the bounds | **`ov_frac` = 0 in every biased seed**. The six rows are the same run | precondition refuted, so the cell is **void**: a 2 % D̂ bias makes no overload reading in this drain at all |
| FALSE at δ = 50: §15.13.5 (episodes under 26 ms) against §15.7.5 item 1 (B″ y > 1 somewhere) | §15.13.5 stands | the precondition holds (seed 2, `ov_frac` 0.00076). The longest episode is **14 ms**: B″'s y_max is 0.35, and R7′'s and R8's are 0.00 | §15.13.5 **confirmed**, §15.7.5 item 1 **refuted**. But the 14 ms episode is the known one, and the unbiased rows show it too: the bias added none. Biased − unbiased is 0 on every readout at every seed |

**The p50 premise of the ending-overload cells failed, as the registration allowed for.**
- After the end, the builds' steady p50 is 5.7 ms against rt's 7.4 ms (OVEND6-c) and 8.7 ms (OVEND10-c). Those are gaps of 1.7 and 2.9 ms against the 1.4 ms rule, and the level is far below the assumed d_h ≈ 28 ms.
- The reader's printed words there ("dominates", "a trade") therefore come from p50 in headroom. They are not words on this registration. The words above are share-only, as the amended registration says.

### What this means for the band where three-knobs loses

**Sustained overload (40 s, T = 0.4).** Against the hand-off-gated engine, the losing band moves exactly as the fluid model predicted:
- B″: 0.005 < δ < 0.078;
- R7′: 0.005 < δ < about 0.044. It ties at δ = 0.05 and loses at 0.022;
- R8: 0.005 < δ < about 0.022. It ties at 0.022 and dominates at 0.05.
- Below 0.022 nothing was run. §15.14.3's negative result (no gate-slope law with a U-and-Gott onset ties below about 0.0155) is untested by simulation, not contradicted.

**Overloads that end at 6–10 s.** The price predicted for the earlier onsets is real and measured:
- R8 reads worse on share at E = 6 and at E = 10;
- R7′ reads worse at E = 10;
- B″ is equivalent at both.

So no build is at least as good as the gated engine everywhere: each earlier onset buys sustained-overload delay with share in overloads that end. Which scoring decides is the owner's Q32 and Q33.

**False readings.** The cells were too weak to test the earlier onsets' cost (Q34):
- at δ = 0.05 the bias produced no false reading;
- at δ = 50 the only episode (14 ms) predates the bias, and R7′ and R8 stay before their onsets on it.

### Open
- **A FALSE-c that actually produces a false reading.** It needs a larger bias, or a link where the drain is not flow-limited.
- **A row below δ = 0.022,** for example δ = 0.01, to measure the negative result.
- **The OVEND p50 premise.** The builds sit about 2 ms faster than rt after the end, for a reason not derived.
- **The roadmap node `model-defect-three-knobs-delta-band`.** It is updated in this push.

## Driver output (re-read from the stored runs)

### IDENT: B'' at OV-long-c, T = 0.4, against the row printed in results-rev6.md (not scored)

| row | seeds | whole-run delivered | on time (whole run) | repairs sent | decoded | resends | net_bind (mean) | repair credits removed (mean) | onset_t | y_max | w_min_over_c |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Bpp; lifetime T=0p4, hold 0 (S5) | 6 | 0.8094 | 0.8094 | 198 | 147 | 9586 | 355353 | 3600.3 | 9.53 | 4.81 | 0.1730 |
| row | seeds | whole-run delivered | on time (whole run) | repairs sent | decoded | onset_tov (s) | onset_bind | age_bind | y_max | tov_max (s) | floor ticks | net_bind / first sends | w_min_over_c | law-side onset (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Bpp; lifetime T=0p4, hold 0 (S5) | 6 | 0.8094 | 0.8094 | 198 | 147 | 8.215 | 0.217 | 0.0026 | 4.813 | 38.741 | 0 | 0.907 | 0.1730 | 8.2 |

Column for column against the printed row: identical (10 columns)

Wall time per run (s): 145, 145, 147, 148, 148, 151


(IDENT: 6 runs, 155 s wall at 6 workers in the run; this table re-read from the stored runs)


### OV-long-c (delta = 0.05)

| row | seeds | whole-run delivered | on time (whole run) | repairs sent | decoded | onset_tov (s) | onset_bind | age_bind | y_max | tov_max (s) | floor ticks | net_bind / first sends | w_min_over_c | law-side onset (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Bpp; lifetime T=0p4, hold 0 (S5) | 6 | 0.8094 | 0.8094 | 198 | 147 | 8.215 | 0.217 | 0.0026 | 4.813 | 38.741 | 0 | 0.907 | 0.1730 | 8.2 |
| rt; today's Realtime, delta=0p05 (E-rt) | 3 | 0.8107 | 0.8101 | 147 | 95 | - | - | - | - | - | - | - | - | - |
| rteq; today's Realtime, delta=0p05 (E-rt) (engine queue) | 3 | 0.8247 | 0.0418 | 147 | 95 | - | - | - | - | - | - | - | - | - |

Dominance (12.3), paired steady window, n = paired seeds:

| build | baseline | best point | share | on time | p50 | outcome |
|---|---|---|---|---|---|---|
| B'' | rt; today's Realtime, delta=0p05 (E-rt) | T=0p4 | -0.00549 [-0.00559, -0.00538] | -0.00549 [-0.00559, -0.00538] | -0.0531 [-0.0531, -0.0531] | worse |
| B'' | rteq; today's Realtime, delta=0p05 (E-rt) (engine queue) | T=0p4 | -0.0067 [-0.00677, -0.00662] | 0.802 [0.802, 0.802] | 0.517 [0.517, 0.517] | dominates |

| build | baseline | n | share bar | p50 bar | steady share (build / base) | steady p50 (build / base) |
|---|---|---|---|---|---|---|
| B'' | rt; today's Realtime, delta=0p05 (E-rt) | 3 | 0.009592 | 0.008616 | 0.8027 / 0.8082 | 0.2254 / 0.1723 |
| B'' | rteq; today's Realtime, delta=0p05 (E-rt) (engine queue) | 3 | 0.009551 | 0.03647 | 0.8023 / 0.8090 | 0.2124 / 0.7293 |

(CTRL: 6 runs, 274 s wall at 8 workers in the run; this table re-read from the stored runs)


### OV-long-c (delta = 0.05)

| row | seeds | whole-run delivered | on time (whole run) | repairs sent | decoded | onset_tov (s) | onset_bind | age_bind | y_max | tov_max (s) | floor ticks | net_bind / first sends | w_min_over_c | law-side onset (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Bpp; lifetime T=0p4, hold 0 (S5) | 6 | 0.8094 | 0.8094 | 198 | 147 | 8.215 | 0.217 | 0.0026 | 4.813 | 38.741 | 0 | 0.907 | 0.1730 | 8.2 |
| R7p; lifetime T=0p4, hold 0 (S5) | 6 | 0.8087 | 0.8087 | 198 | 147 | 4.754 | 0.126 | 0.0026 | 8.473 | 38.716 | 0 | 0.906 | 0.0982 | 4.7 |
| R8; lifetime T=0p4, hold 0 (S5) | 6 | 0.8083 | 0.8083 | 198 | 147 | 2.428 | 0.064 | 0.0026 | 16.748 | 38.702 | 0 | 0.906 | 0.0491 | 2.2 |
| rt; today's Realtime, delta=0p05 (E-rt) | 3 | 0.8107 | 0.8101 | 147 | 95 | - | - | - | - | - | - | - | - | - |
| rteq; today's Realtime, delta=0p05 (E-rt) (engine queue) | 3 | 0.8247 | 0.0418 | 147 | 95 | - | - | - | - | - | - | - | - | - |

Dominance (12.3), paired steady window, n = paired seeds:

| build | baseline | best point | share | on time | p50 | outcome |
|---|---|---|---|---|---|---|
| B'' | rt; today's Realtime, delta=0p05 (E-rt) | T=0p4 | -0.00549 [-0.00559, -0.00538] | -0.00549 [-0.00559, -0.00538] | -0.0531 [-0.0531, -0.0531] | worse |
| B'' | rteq; today's Realtime, delta=0p05 (E-rt) (engine queue) | T=0p4 | -0.0067 [-0.00677, -0.00662] | 0.802 [0.802, 0.802] | 0.517 [0.517, 0.517] | dominates |
| R7' | rt; today's Realtime, delta=0p05 (E-rt) | T=0p4 | -0.0062 [-0.00632, -0.00607] | -0.0062 [-0.00632, -0.00607] | 0.0034 [0.0034, 0.0034] | equivalent |
| R7' | rteq; today's Realtime, delta=0p05 (E-rt) (engine queue) | T=0p4 | -0.00746 [-0.00751, -0.00739] | 0.802 [0.801, 0.802] | 0.568 [0.567, 0.569] | dominates |
| R8 | rt; today's Realtime, delta=0p05 (E-rt) | T=0p4 | -0.00669 [-0.0068, -0.00653] | -0.00669 [-0.0068, -0.00653] | 0.0406 [0.0406, 0.0406] | dominates |
| R8 | rteq; today's Realtime, delta=0p05 (E-rt) (engine queue) | T=0p4 | -0.00541 [-0.00549, -0.00531] | 0.804 [0.803, 0.804] | 0.601 [0.601, 0.601] | dominates |

| build | baseline | n | share bar | p50 bar | steady share (build / base) | steady p50 (build / base) |
|---|---|---|---|---|---|---|
| B'' | rt; today's Realtime, delta=0p05 (E-rt) | 3 | 0.009592 | 0.008616 | 0.8027 / 0.8082 | 0.2254 / 0.1723 |
| B'' | rteq; today's Realtime, delta=0p05 (E-rt) (engine queue) | 3 | 0.009551 | 0.03647 | 0.8023 / 0.8090 | 0.2124 / 0.7293 |
| R7' | rt; today's Realtime, delta=0p05 (E-rt) | 3 | 0.009592 | 0.008616 | 0.8020 / 0.8082 | 0.1689 / 0.1723 |
| R7' | rteq; today's Realtime, delta=0p05 (E-rt) (engine queue) | 3 | 0.009551 | 0.03647 | 0.8015 / 0.8090 | 0.1618 / 0.7293 |
| R8 | rt; today's Realtime, delta=0p05 (E-rt) | 3 | 0.009592 | 0.008616 | 0.8015 / 0.8082 | 0.1317 / 0.1723 |
| R8 | rteq; today's Realtime, delta=0p05 (E-rt) (engine queue) | 3 | 0.009551 | 0.03647 | 0.8036 / 0.8090 | 0.1278 / 0.7293 |

(C05: 12 runs, 279 s wall at 8 workers in the run; this table re-read from the stored runs)


### OV-long-e (delta = 0.022)

| row | seeds | whole-run delivered | on time (whole run) | repairs sent | decoded | onset_tov (s) | onset_bind | age_bind | y_max | tov_max (s) | floor ticks | net_bind / first sends | w_min_over_c | law-side onset (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Bpp; lifetime T=0p4, hold 0 (S5) | 6 | 0.8116 | 0.8116 | 148 | 117 | 18.630 | 0.486 | 0.0026 | 2.177 | 38.838 | 0 | 0.909 | 0.3924 | 18.2 |
| R7p; lifetime T=0p4, hold 0 (S5) | 6 | 0.8098 | 0.8098 | 148 | 117 | 10.675 | 0.281 | 0.0026 | 3.845 | 38.775 | 0 | 0.908 | 0.2231 | 10.3 |
| R8; lifetime T=0p4, hold 0 (S5) | 6 | 0.8088 | 0.8088 | 148 | 117 | 5.388 | 0.143 | 0.0026 | 7.485 | 38.740 | 0 | 0.906 | 0.1116 | 5.2 |
| rt; today's Realtime, delta=0p022 (E-rt) | 3 | 0.8107 | 0.8099 | 96 | 19 | - | - | - | - | - | - | - | - | - |

Dominance (12.3), paired steady window, n = paired seeds:

| build | baseline | best point | share | on time | p50 | outcome |
|---|---|---|---|---|---|---|
| B'' | rt; today's Realtime, delta=0p022 (E-rt) | T=0p4 | -0.00342 [-0.00343, -0.00339] | -0.00342 [-0.00344, -0.00339] | -0.16 [-0.16, -0.16] | worse |
| R7' | rt; today's Realtime, delta=0p022 (E-rt) | T=0p4 | -0.00502 [-0.00507, -0.00491] | -0.00502 [-0.00507, -0.00491] | -0.0911 [-0.092, -0.0894] | worse |
| R8 | rt; today's Realtime, delta=0p022 (E-rt) | T=0p4 | -0.00608 [-0.00618, -0.00593] | -0.00608 [-0.00618, -0.00593] | -0.007 [-0.007, -0.007] | equivalent |

| build | baseline | n | share bar | p50 bar | steady share (build / base) | steady p50 (build / base) |
|---|---|---|---|---|---|---|
| B'' | rt; today's Realtime, delta=0p022 (E-rt) | 3 | 0.009592 | 0.008616 | 0.8047 / 0.8082 | 0.3323 / 0.1723 |
| R7' | rt; today's Realtime, delta=0p022 (E-rt) | 3 | 0.009592 | 0.008616 | 0.8031 / 0.8082 | 0.2634 / 0.1723 |
| R8 | rt; today's Realtime, delta=0p022 (E-rt) | 3 | 0.009592 | 0.008616 | 0.8021 / 0.8082 | 0.1793 / 0.1723 |

(EDGE: 21 runs, 609 s wall at 8 workers in the run; this table re-read from the stored runs)


### OVEND6-c (delta = 0.05)

| row | seeds | whole-run delivered | on time (whole run) | repairs sent | decoded | onset_tov (s) | onset_bind | age_bind | y_max | tov_max (s) | floor ticks | net_bind / first sends | w_min_over_c | law-side onset (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Bpp; lifetime T=0p4, hold 0 (S5) | 3 | 0.9693 | 0.9693 | 11372 | 7176 | - | 1.000 | 0.0191 | 0.657 | 5.118 | 0 | 0.154 | 0.8075 | - |
| R7p; lifetime T=0p4, hold 0 (S5) | 3 | 0.9686 | 0.9686 | 11415 | 7203 | 4.712 | 0.920 | 0.0191 | 1.204 | 5.118 | 0 | 0.154 | 0.8075 | 4.7 |
| R8; lifetime T=0p4, hold 0 (S5) | 3 | 0.9652 | 0.9652 | 11617 | 7326 | 2.427 | 0.479 | 0.0194 | 2.409 | 5.121 | 0 | 0.144 | 0.4117 | 2.2 |
| rt; today's Realtime, delta=0p05 (E-rt) | 3 | 0.9631 | 0.9631 | 11754 | 7338 | - | - | - | - | - | - | - | - | - |
| rteq; today's Realtime, delta=0p05 (E-rt) (engine queue) | 3 | 0.9802 | 0.7941 | 10558 | 6574 | - | - | - | - | - | - | - | - | - |

Dominance (12.3), paired steady window, n = paired seeds:

| build | baseline | best point | share | on time | p50 | outcome |
|---|---|---|---|---|---|---|
| B'' | rt; today's Realtime, delta=0p05 (E-rt) | T=0p4 | 0.00103 [0.000974, 0.00112] | 0.00103 [0.000974, 0.00112] | 0.00169 [0.00168, 0.00169] | dominates |
| B'' | rteq; today's Realtime, delta=0p05 (E-rt) (engine queue) | T=0p4 | 0.000701 [0.000653, 0.000774] | 0.0875 [0.0872, 0.0876] | 0.00175 [0.00175, 0.00175] | dominates |
| R7' | rt; today's Realtime, delta=0p05 (E-rt) | T=0p4 | 0.000207 [0.000128, 0.000276] | 0.000207 [0.000128, 0.000276] | 0.00169 [0.00168, 0.00169] | dominates |
| R7' | rteq; today's Realtime, delta=0p05 (E-rt) (engine queue) | T=0p4 | -0.000207 [-0.000281, -7.66e-05] | 0.0866 [0.0863, 0.0868] | 0.00175 [0.00175, 0.00175] | undetermined |
| R8 | rt; today's Realtime, delta=0p05 (E-rt) | T=0p4 | -0.00356 [-0.00362, -0.00353] | -0.00356 [-0.00362, -0.00353] | 0.00173 [0.00168, 0.00175] | not dominated (a trade) |
| R8 | rteq; today's Realtime, delta=0p05 (E-rt) (engine queue) | T=0p4 | -0.000556 [-0.000661, -0.000456] | 0.0862 [0.0859, 0.0864] | 0.00175 [0.00175, 0.00175] | not dominated (a trade) |

| build | baseline | n | share bar | p50 bar | steady share (build / base) | steady p50 (build / base) |
|---|---|---|---|---|---|---|
| B'' | rt; today's Realtime, delta=0p05 (E-rt) | 3 | 0.001152 | 0.0003701 | 0.9780 / 0.9770 | 0.0057 / 0.0074 |
| B'' | rteq; today's Realtime, delta=0p05 (E-rt) (engine queue) | 3 | 0.000204 | 0.0003713 | 0.9966 / 0.9959 | 0.0057 / 0.0074 |
| R7' | rt; today's Realtime, delta=0p05 (E-rt) | 3 | 0.001152 | 0.0003701 | 0.9772 / 0.9770 | 0.0057 / 0.0074 |
| R7' | rteq; today's Realtime, delta=0p05 (E-rt) (engine queue) | 3 | 0.000204 | 0.0003713 | 0.9957 / 0.9959 | 0.0057 / 0.0074 |
| R8 | rt; today's Realtime, delta=0p05 (E-rt) | 3 | 0.001152 | 0.0003701 | 0.9734 / 0.9770 | 0.0057 / 0.0074 |
| R8 | rteq; today's Realtime, delta=0p05 (E-rt) (engine queue) | 3 | 0.000204 | 0.0003713 | 0.9954 / 0.9959 | 0.0057 / 0.0074 |

Witness (15.10.4): delivered share of the units handed over in [5.5, 6.0] s, per seed:

- Bpp; lifetime T=0p4, hold 0 (S5): 0.8643, 0.8567, 0.8605 (mean 0.8605)
- R7p; lifetime T=0p4, hold 0 (S5): 0.8167, 0.8135, 0.8120 (mean 0.8141)
- R8; lifetime T=0p4, hold 0 (S5): 0.7905, 0.7860, 0.7903 (mean 0.7889)
- rt; today's Realtime, delta=0p05 (E-rt): 0.8068, 0.8087, 0.8093 (mean 0.8083)
- rteq; today's Realtime, delta=0p05 (E-rt) (engine queue): 0.9678, 0.9713, 0.9698 (mean 0.9697)

Whole-run delivered share, build minus the no-queue arm (seed-paired):

- Bpp; lifetime T=0p4, hold 0 (S5): +0.0063, +0.0063, +0.0061
- R7p; lifetime T=0p4, hold 0 (S5): +0.0055, +0.0056, +0.0054
- R8; lifetime T=0p4, hold 0 (S5): +0.0022, +0.0023, +0.0021

(OVEND6: 15 runs, 195 s wall at 8 workers in the run; this table re-read from the stored runs)


### OVEND10-c (delta = 0.05)

| row | seeds | whole-run delivered | on time (whole run) | repairs sent | decoded | onset_tov (s) | onset_bind | age_bind | y_max | tov_max (s) | floor ticks | net_bind / first sends | w_min_over_c | law-side onset (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Bpp; lifetime T=0p4, hold 0 (S5) | 3 | 0.9443 | 0.9443 | 10043 | 6334 | 8.219 | 0.902 | 0.0107 | 1.171 | 9.115 | 0 | 0.261 | 0.7725 | 8.2 |
| R7p; lifetime T=0p4, hold 0 (S5) | 3 | 0.9415 | 0.9415 | 10219 | 6430 | 4.747 | 0.526 | 0.0109 | 2.164 | 9.114 | 0 | 0.253 | 0.4425 | 4.7 |
| R8; lifetime T=0p4, hold 0 (S5) | 3 | 0.9396 | 0.9396 | 10338 | 6514 | 2.427 | 0.271 | 0.0110 | 4.326 | 9.125 | 0 | 0.242 | 0.2206 | 2.2 |
| rt; today's Realtime, delta=0p05 (E-rt) | 3 | 0.9392 | 0.9392 | 10376 | 6499 | - | - | - | - | - | - | - | - | - |
| rteq; today's Realtime, delta=0p05 (E-rt) (engine queue) | 3 | 0.9556 | 0.6700 | 9180 | 5721 | - | - | - | - | - | - | - | - | - |

Dominance (12.3), paired steady window, n = paired seeds:

| build | baseline | best point | share | on time | p50 | outcome |
|---|---|---|---|---|---|---|
| B'' | rt; today's Realtime, delta=0p05 (E-rt) | T=0p4 | 5.73e-05 [6.25e-06, 0.000119] | 5.73e-05 [6.25e-06, 0.000119] | 0.00289 [0.00283, 0.00292] | dominates |
| B'' | rteq; today's Realtime, delta=0p05 (E-rt) (engine queue) | T=0p4 | -0.00153 [-0.00156, -0.00152] | 0.215 [0.215, 0.215] | 0.00321 [0.00315, 0.00333] | dominates |
| R7' | rt; today's Realtime, delta=0p05 (E-rt) | T=0p4 | -0.00312 [-0.00319, -0.00305] | -0.00312 [-0.00319, -0.00305] | 0.00289 [0.00283, 0.00292] | not dominated (a trade) |
| R7' | rteq; today's Realtime, delta=0p05 (E-rt) (engine queue) | T=0p4 | -0.00504 [-0.00511, -0.00493] | 0.212 [0.212, 0.212] | 0.00321 [0.00315, 0.00333] | not dominated (a trade) |
| R8 | rt; today's Realtime, delta=0p05 (E-rt) | T=0p4 | -0.0053 [-0.00533, -0.00528] | -0.0053 [-0.00533, -0.00528] | 0.00289 [0.00283, 0.00292] | not dominated (a trade) |
| R8 | rteq; today's Realtime, delta=0p05 (E-rt) (engine queue) | T=0p4 | -0.00382 [-0.00386, -0.00379] | 0.213 [0.213, 0.213] | 0.00321 [0.00315, 0.00333] | not dominated (a trade) |

| build | baseline | n | share bar | p50 bar | steady share (build / base) | steady p50 (build / base) |
|---|---|---|---|---|---|---|
| B'' | rt; today's Realtime, delta=0p05 (E-rt) | 3 | 0.002529 | 0.0004339 | 0.9495 / 0.9494 | 0.0058 / 0.0087 |
| B'' | rteq; today's Realtime, delta=0p05 (E-rt) (engine queue) | 3 | 0.001717 | 0.0004471 | 0.9641 / 0.9657 | 0.0057 / 0.0089 |
| R7' | rt; today's Realtime, delta=0p05 (E-rt) | 3 | 0.002529 | 0.0004339 | 0.9463 / 0.9494 | 0.0058 / 0.0087 |
| R7' | rteq; today's Realtime, delta=0p05 (E-rt) (engine queue) | 3 | 0.001717 | 0.0004471 | 0.9606 / 0.9657 | 0.0057 / 0.0089 |
| R8 | rt; today's Realtime, delta=0p05 (E-rt) | 3 | 0.002529 | 0.0004339 | 0.9441 / 0.9494 | 0.0058 / 0.0087 |
| R8 | rteq; today's Realtime, delta=0p05 (E-rt) (engine queue) | 3 | 0.001717 | 0.0004471 | 0.9618 / 0.9657 | 0.0057 / 0.0089 |

Witness (15.10.4): delivered share of the units handed over in [5.5, 6.0] s, per seed:

- Bpp; lifetime T=0p4, hold 0 (S5): 0.8152, 0.8083, 0.8093 (mean 0.8109)
- R7p; lifetime T=0p4, hold 0 (S5): 0.7993, 0.7972, 0.7960 (mean 0.7975)
- R8; lifetime T=0p4, hold 0 (S5): 0.7862, 0.7820, 0.7857 (mean 0.7846)
- rt; today's Realtime, delta=0p05 (E-rt): 0.8068, 0.8087, 0.8093 (mean 0.8083)
- rteq; today's Realtime, delta=0p05 (E-rt) (engine queue): 0.8065, 0.8102, 0.8072 (mean 0.8079)

Whole-run delivered share, build minus the no-queue arm (seed-paired):

- Bpp; lifetime T=0p4, hold 0 (S5): +0.0052, +0.0052, +0.0050
- R7p; lifetime T=0p4, hold 0 (S5): +0.0023, +0.0024, +0.0022
- R8; lifetime T=0p4, hold 0 (S5): +0.0004, +0.0005, +0.0003

(OVEND10: 15 runs, 243 s wall at 8 workers in the run; this table re-read from the stored runs)


### FALSEC

| row | seeds | whole-run delivered | on time (whole run) | repairs sent | decoded | onset_tov (s) | onset_bind | age_bind | y_max | tov_max (s) | floor ticks | net_bind / first sends | w_min_over_c | law-side onset (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Bpp-bias; lifetime T=0p4, hold 0 (S5) | 3 | 0.9411 | 0.9411 | 6991 | 4663 | - | - | - | 0.000 | 0.000 | 0 | 0.050 | 1.0000 | - |
| Bpp; lifetime T=0p4, hold 0 (S5) | 3 | 0.9411 | 0.9411 | 6991 | 4663 | - | - | - | 0.000 | 0.000 | 0 | 0.050 | 1.0000 | - |
| R7p-bias; lifetime T=0p4, hold 0 (S5) | 3 | 0.9411 | 0.9411 | 6991 | 4663 | - | - | - | 0.000 | 0.000 | 0 | 0.050 | 1.0000 | - |
| R7p; lifetime T=0p4, hold 0 (S5) | 3 | 0.9411 | 0.9411 | 6991 | 4663 | - | - | - | 0.000 | 0.000 | 0 | 0.050 | 1.0000 | - |
| R8-bias; lifetime T=0p4, hold 0 (S5) | 3 | 0.9411 | 0.9411 | 6991 | 4663 | - | - | - | 0.000 | 0.000 | 0 | 0.050 | 1.0000 | - |
| R8; lifetime T=0p4, hold 0 (S5) | 3 | 0.9411 | 0.9411 | 6991 | 4663 | - | - | - | 0.000 | 0.000 | 0 | 0.050 | 1.0000 | - |

| law | seed | delivered (bias - none) | on time (bias - none) | recovery (bias - none, s) | ov_frac (bias) | y_max (bias) | tov_max (bias, s) |
|---|---|---|---|---|---|---|---|
| B'' | 0 | +0.00000 | +0.00000 | +0.000 | 0 | 0.000 | 0.0000 |
| B'' | 1 | +0.00000 | +0.00000 | +0.000 | 0 | 0.000 | 0.0000 |
| B'' | 2 | +0.00000 | +0.00000 | +0.000 | 0 | 0.000 | 0.0000 |
| R7' | 0 | +0.00000 | +0.00000 | +0.000 | 0 | 0.000 | 0.0000 |
| R7' | 1 | +0.00000 | +0.00000 | +0.000 | 0 | 0.000 | 0.0000 |
| R7' | 2 | +0.00000 | +0.00000 | +0.000 | 0 | 0.000 | 0.0000 |
| R8 | 0 | +0.00000 | +0.00000 | +0.000 | 0 | 0.000 | 0.0000 |
| R8 | 1 | +0.00000 | +0.00000 | +0.000 | 0 | 0.000 | 0.0000 |
| R8 | 2 | +0.00000 | +0.00000 | +0.000 | 0 | 0.000 | 0.0000 |

(FALSEC: 18 runs, 177 s wall at 8 workers in the run; this table re-read from the stored runs)


### FALSE50

| row | seeds | whole-run delivered | on time (whole run) | repairs sent | decoded | onset_tov (s) | onset_bind | age_bind | y_max | tov_max (s) | floor ticks | net_bind / first sends | w_min_over_c | law-side onset (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Bpp-bias; lifetime T=2, hold 0 (S5) | 3 | 0.9990 | 0.6384 | 12912 | 3928 | - | 1.000 | 1.0000 | 0.117 | 0.005 | 0 | 0.000 | 0.9931 | - |
| Bpp; lifetime T=2, hold 0 (S5) | 3 | 0.9990 | 0.6384 | 12912 | 3928 | - | 1.000 | 1.0000 | 0.117 | 0.005 | 0 | 0.000 | 0.9998 | - |
| R7p-bias; lifetime T=2, hold 0 (S5) | 3 | 0.9990 | 0.6384 | 12912 | 3928 | - | 1.000 | 1.0000 | 0.000 | 0.005 | 0 | 0.000 | 0.9931 | - |
| R7p; lifetime T=2, hold 0 (S5) | 3 | 0.9990 | 0.6384 | 12912 | 3928 | - | 1.000 | 1.0000 | 0.000 | 0.005 | 0 | 0.000 | 0.9998 | - |
| R8-bias; lifetime T=2, hold 0 (S5) | 3 | 0.9990 | 0.6384 | 12912 | 3928 | - | 1.000 | 1.0000 | 0.000 | 0.005 | 0 | 0.000 | 0.9931 | - |
| R8; lifetime T=2, hold 0 (S5) | 3 | 0.9990 | 0.6384 | 12912 | 3928 | - | 1.000 | 1.0000 | 0.000 | 0.005 | 0 | 0.000 | 0.9998 | - |

| law | seed | delivered (bias - none) | on time (bias - none) | recovery (bias - none, s) | ov_frac (bias) | y_max (bias) | tov_max (bias, s) |
|---|---|---|---|---|---|---|---|
| B'' | 0 | +0.00000 | +0.00000 | +0.000 | 0 | 0.000 | 0.0000 |
| B'' | 1 | +0.00000 | +0.00000 | +0.000 | 0 | 0.000 | 0.0000 |
| B'' | 2 | +0.00000 | +0.00000 | +0.000 | 0.000755 | 0.352 | 0.0140 |
| R7' | 0 | +0.00000 | +0.00000 | +0.000 | 0 | 0.000 | 0.0000 |
| R7' | 1 | +0.00000 | +0.00000 | +0.000 | 0 | 0.000 | 0.0000 |
| R7' | 2 | +0.00000 | +0.00000 | +0.000 | 0.000755 | 0.000 | 0.0140 |
| R8 | 0 | +0.00000 | +0.00000 | +0.000 | 0 | 0.000 | 0.0000 |
| R8 | 1 | +0.00000 | +0.00000 | +0.000 | 0 | 0.000 | 0.0000 |
| R8 | 2 | +0.00000 | +0.00000 | +0.000 | 0.000755 | 0.000 | 0.0140 |

(FALSE50: 18 runs, 179 s wall at 8 workers in the run; this table re-read from the stored runs)

