# Group R: rate-law rows R01 R02 R03 R04 R05 R07 R09

Read at main `a3aecd6e` … `5100bc6e` (main moved during the session by docs and roadmap commits only;
no file under `raptorpath/`, `raptorpath-math/` or `raptorpath-wasm/` changed, so the code line numbers hold).
Scratch scripts and outputs: `ledger-plan\R-work\` (`span_read`, `bud_read`, `succ_read`,
`forms_at_measured`, `rsat_forms`, `deadline_hint`; each `.py` has its `.out`). Every number taken
from stored logs here is **post-hoc**: a check of a formula against rows that were registered for
something else. Stored rows used: `docs/l1-raw/vmb1/sa-diag-ld.tgz` (VM batch 1, Stage A Auto and
R1 Realtime, arms B0/S1/S2) and `docs/l1-raw/s51e/s51e-session.tgz` (block E, evicting seat).

Not run: the Rust oracle. The Docker server's disk was 99 % full (1.8 GB free); the build died with
"No space left on device" and I removed my volume. K0–K3 on `pfec-oracle` `08bdfa96` are **read,
not re-run**.

| row | status | next action |
|---|---|---|
| R01 | DERIVED (a declared mix; nothing to re-derive) | ledger text only |
| R02 | PLAN | the term-value readout row, then the tail-target sweep (`rate-overprovision-fix.md` §9) |
| R03 | PLAN | rebase the oracle on main, K4 and a new K5 against the five stored PL rows, then readings at the measured points |
| R04 | PLAN | forced-r curve (Bulk + `RWM_MIN_R`), after R03 names the form |
| R05 | PLAN (owner call first) | state the sentence (per symbol or per transfer); the glide is 0 wherever p_upper ≤ 0.05 |
| R07 | PLAN (owner call first) | paper table at the real presets; a which-term gauge |
| R09 | PLAN (owner call first) | seat disposition; the derived law for a generation already exists |

**After review (2026-12-01).** An independent review re-read the same stored rows (its scripts:
`scratchpad\R-review\`; I re-ran them, output in `R-work\review_rerun.out`, and they reproduce).
Changed claims below are struck through, not removed, and each row ends with a dated note. The
statuses in the table stand. What changed most:
- R03's "executed" column mixed three different events, and none is the law's event. The c8 value
  was not a per-loss share. The "10² to 10⁴ times" comparison and "below the bound at all four
  cells" are withdrawn.
- R07's reading of `wsize = 201` was wrong: it is the head-side `win_cap`, not the keep-behind clip.
  At c2/c8 W\* has no effect on the window at all.
- R04's table used the wrong source rates, and its σ² is back-solved from `rsat`, so its anchors are
  circular. The qualitative finding (the closed form is conditional on R03) survives the corrected sweep.
- Several "red today" tests were degeneracy findings or could not be shown red; they are relabelled.

---

## R01 rate mix r(β)

1. **Triage.** Inputs: β(δ) (declared dial, D04), r_anchor (R02), r_late (R05). Covered by paper
   §4.5 (formula, exactness at presets, continuity bound) and `rate-overprovision-fix.md` §2, §10
   (off-Bulk reading). Three knobs: L5 keeps it unchanged. ADR-0084: not a site.
2. **Sentence and formula.** "The repair rate is the dial-weighted blend of the anchor law and the
   late-is-fine law, both always computed, with no step at any preset."
   ```text
   r(δ) = (1 − β(δ))·r_anchor + β(δ)·r_late ,   β = clamp((log δ_auto − log δ)/(log δ_auto − log δ_bulk), 0, 1)
   ```
   Shape: dimensionless; no N; β(50) = β(0.5) = 0, β(0.005) = 1 exactly; |r − r_bulk| ≤ (1 − β)·r_max.
   Sentence and formula agree. New from R05's formula: r_late is 0 whenever χ = 0 **or** p_upper ≤
   ~~0.05. χ = 0 on every measured row, so there r = (1 − β)·r_anchor.~~ (see the note: true of the rows read here, not of every measured row.) The second term is degenerate everywhere
   measured, not only at Bulk.
3. **Provenance.** δ_auto 0.5: cited (Copa). δ_bulk 0.005: declared (ζ = 100). β: derived from the
   dial. Linear in log δ: declared, no derivation (named as such). r_anchor, r_late: other rows.
4. **Status: DERIVED** as a declared mix. Owed is evidence text, not derivation: `measured` is no
   longer "no" (VM batch 1 Stage A, `[SPAN] rlaw=… b=0.000` on 48 rows; §51 T1 PASS at three presets).
5. **Verify.** No red test exists at formula level, and I do not invent one: the three pins are
   green (`the_rate_mix_is_byte_identical_at_the_presets`, the no-step test,
   `test_continuum_one_law_across_the_dial`). Owed: a bounding test for the degenerate second term
   (assert r_late == 0 for p_upper ≤ 0.05 at χ ∈ {0, 0.5, 1}; green today, it pins R05's finding).
   Execution witness: `rlaw=` prints both terms and β on every SPAN tick.
6. **Falsifier.** An interior-δ row where consumed r departs from (1 − β)·r_anchor(t_tail(δ)) by more
   than the tick spread, or a step at a preset.
7. **Cost and order.** Docs-only. Follows R02 and R05.

> **After review (2026-12-01), R01.**
> - "χ = 0 on every measured row" holds for the default and tunnel rows read here (`[CHI] n` max 0
>   on every VM batch 1 and block E row). It does not cover the r battery's GLIDE arm, which runs
>   with `RWM_COMPLETION_EXPOSURE=1` (`tools/l1/r_battery.sh:29`; 24 GLIDE rows summarised in
>   `docs/l1-raw/dof39/rfa_split.out`; the raw logs are not in the repo, so neither χ nor r_late
>   can be read from them).
> - The 48 Stage A rows are all β = 0 (`b=` max 0.0). They witness the anchor term only. The mix at
>   interior β rests on §51's sweep, which I did not re-read.
> - Status and next action unchanged.

---

## R02 controller_rate (anchor term body)

1. **Triage.** Inputs: p_upper (E07), σ² and B̂ (E08), srtt (E01), W (R07), t_tail (declared dial,
   D06), mass statistics (R06), r_sat (R04, which reads R03). Covered today by
   `rate-overprovision-fix.md` (term-win reading, conditional fix direction, registered predictions
   §9, proposed ledger text §10, not yet landed) and `adr50-split-choice.md` (the NACK credit). Three
   knobs: unchanged (B″ is a clamp, inert at ρ = 1). ADR-0084: no.
2. **Sentence and formula.** "Send the least repair rate at which a source symbol falls to ARQ with
   probability at most t_tail(δ), never above the p99 knee or the overhead cap."
   ```text
   r = clamp( soft_sat( max(r_core, r_burst, r_mass), r_sat ), 0, r_max )
   r_core = max(0, ε̂/(1−ε̂) + Φ⁻¹(1 − t/ε̂)·√(ε̂σ²/(W(1−ε̂)))) + ε_codec·1{core > 0}
   ```
   Shape check:
   - **The sentence is not delivered.** c2 Auto, no copies: P(late) 0.0037 per source against 10⁻⁵
     (370×). The output is clamp-set on 0.48 (c2) / 0.71 (c8) of ticks (fix doc §2).
   - **`max` is half derived.** If each term were the least r meeting its own monotone constraint,
     the least r meeting all is the max; that is a derivation. But r_core and r_mass are two models
     of the **same** constraint P(K > R) ≤ t/ε̂ (normal tail, measured tail), so their max is "the more
     cautious of two estimates", a declared choice. r_burst has a different sentence (one mean burst
     per round trip) and no tail target; it wins ≤ 1.5 % of ticks.
   - **r_core inherits R03's event error**: §4.2 divides a window-failure probability by ε̂.
   - **`+ ε_codec·1{core > 0}` is a step** of size ε_codec·(1 − (1−p)^W) as core crosses 0. ~~Inert~~
     ~~if the backend passes codec_overhead = 0; I did not check which backends pass more.~~
     **Live:** the RLC backend passes 0.004 (`control/fec_rate.rs:359`), so the step is about 0.004
     at W 201.
   - N: none. The law reads the worst-ε leg's estimator for a window that rides every leg.
3. **Provenance.** p_upper: measured (BOCD; the 0.95 quantile is declared). σ², B̂: measured (E08,
   lumped feed). ~~W: R07 (201 on every off-Bulk tick).~~ W: the encoder window;
   at c2/c8 it is set by the head-side `win_cap` = 200 (`net/mod.rs:3593–3595`), not by R07. t_tail: declared dial. z: derived. r_mass:
   measured statistics (w₀ = 64 declared). r_sat: R04 (C has none). r_max 0.5: declared. `max` over
   core and mass: declared. ε_codec: paper §3.6.
4. **Status: PLAN** = `rate-overprovision-fix.md` §9, predictions already written there:
   - §9.1 readout row (`[SPAN]` gains σ², r_core, r_mass, r_burst; c2-100 and c8-100 Auto, n ≥ 6):
     σ² p50 15–19 / 18–23; r_mass p50 0.20–0.30 / 0.24–0.33 on free ticks; term shares within ±0.05.
   - §9.2 tail-target sweep (tight side by `RWM_DELTA` 5 and 50, no new binary): consumed r ratio
     ≤ 1.25 (c2) and ≤ 1.10 (c8); P(late) falls < 1.5× on the tight side.
   - §9.3 honest ε̂ feed: mean r moves within ±10 %.
5. **Verify.**
   - Red today: continuity of `controller_rate` as core → 0⁺ with codec_overhead > 0 (jump = ε_codec,eff).
   - Bounding test for the divergence (green today, flips when fixed): in an engine sim cell
     (`raptorpath/tests/sim_*`, GE at c2's per-datagram fit, Auto) P(late)/t_tail lies in [100, 1000].
   - Absolute anchors (core term only, mass excluded): N = 1 c2 (ε .025, σ² 16.6, W 201, t 10⁻⁵)
     r_core = 0.180; N = 2 c8 worst leg (ε .048, σ² 20) r_core = 0.300.
   - ±2 % through presets: the existing no-step test, extended through t_tail(δ).
   - Bind gauges: `rlaw` bound `sat` and `cap` exist; the term values are owed (§9.1).
   - Execution witness: `rlaw=` winner shares per row.
6. **Falsifier.** Fix doc §9.2: a c2 tight-side ratio above 1.25 refutes the clamp reading.
7. **Cost and order.** Readout: small engine diag change (`binid: expected-change`), then one VM row
   set. Waits on E07, E08; the clamp half waits on R04 and so on R03.

> **After review (2026-12-01), R02.**
> - The codec step is live (RLC passes 0.004), so the red test is red as stated, with a jump of
>   about 0.004.
> - "W: R07" was wrong provenance: at c2/c8 the window the law reads is the head-side cap (see R07).
> - The anchors 0.180 / 0.300 are function values at σ² 16.6 / 20. Those σ² are not printed
>   anywhere; they were back-solved from `rsat`. So the anchors are pins of the formula at stated
>   inputs, not readings of the cells. The §9.1 readout (which prints σ²) is what makes them checkable.
> - Term shares: no R-work script of mine printed them; I quoted `score.txt`. They are now in
>   `review_rerun.out` (t ≥ 2 s): mass 0.70–0.83 at Auto and 0.90–0.92 at Realtime; sat 0.39–0.54;
>   cap 0.05–0.20.

---

## R03 P_fec normal approximation, truncated (most depth)

### 1. Triage

- **Root inputs, as the two callers actually pass them** (`emit_source.rs:636–641`,
  `fec_rate.rs:193, 205`):

  | input | shed budget (`residual_loss_after_fec`) | `r_saturation` |
  |---|---|---|
  | ε̂ | `est.loss_rate()`, the point estimate | `p_upper`, the 0.95 quantile |
  | r | `flat_rate`, the **handed** rate | the grid value |
  | W | A\* | `encoder.window_size()` |
  | σ² | GE estimator | GE estimator |

  The two callers read different ε̂. The handed r is not the wire rate: the stored consumed share
  W1 is 0.51 (PL) and 0.86 (PM).
- **Covered:** `pfec-continuous.md` (the event error; the block-exact law C6, confirmed within 1 %
  against the repo's block oracle; a one-sided sliding bound; no form recommended; owner path (b)),
  `pfec-oracle-spec.md` (build spec; §6 governs), branch `pfec-oracle` `08bdfa96` (K0–K3,
  test-only, not merged, based on `e7d7228e`).
- **Three knobs:** removes the count budget (1 − ρ)·S_src, D(δ) as a give-up age, T_cut and
  `find_t_cut`. So the shed-budget caller and M04's T_cut caller go. P_fec stays in `r_saturation`
  and in the reported share L3.
- **ADR-0084 (frozen, do not build on it):** the budget becomes (1 − ρ)·src_total with ρ declared
  and "R a gauge". Same consequence.
- ~~**So both successors leave one deciding caller: `r_saturation` at W 201.** The oracle spec's~~
  ~~decidable cells (A\* 3–7) serve the caller that becomes a gauge; at W 201 the spec says the body~~
  ~~separates nothing (§6.4). That changes the order and the cost of the oracle work.~~
  **After review:** this is conditional. On main the shed budget still decides. It becomes a gauge
  only if ADR-0084 decision 5 is built (frozen) or three knobs is adopted (a proposal). And the spec
  does have a decidable W 201 rule that I left out: §6.5's tail rule (at 10⁵ holes, 310 misses at c2
  and 171 at c3 separate shipped/Φ from the block forms, at the spec's nominal inputs). So the
  `r_saturation` caller has one decidable cell, the tail; only its body separates nothing.

### 2. Sentence and formula

Sentence (paper `:205`): "P_fec is the probability that a lost symbol is FEC-recovered." Each caller
reads it at a deadline: the shed budget "within D(δ) of its send", `r_saturation` "before an ARQ
round would land".

Shipped (`raptorpath-math/src/lib.rs:920–928`):
```text
P_fec = 0                                             if r(1−ε) − ε ≤ 0
      = Φ( √W·(r(1−ε) − ε) / √(ε(1−ε)(r + σ²)) )      otherwise
```
Shape check, sentence against formula. They disagree in five ways:
- **Event.** The formula is the window event P(C ≥ K), which counts loss-free windows. The sentence
  is per lost symbol (size-biased).
- **Step.** 0 → ½ at r = ε/(1−ε): a threshold on r selects a branch.
- **No deadline.** No symbol for d, though both callers read it at one.
- **Inputs.** A\* and the handed r go in; the decoder slides and the wire carries W1·r.
- **Limit.** ε → 0 gives 1 at any r > 0; the per-loss value is min(1, rW).

Block-exact law (derived in `pfec-continuous.md` §0–§2; exact for a block window with iid repair
erasure; no constant):
```text
P_fec(r) = Σ_{k=1..W} [k·π_W(k)/(Wε)]·[(1−f)·S(k; n₀) + f·S(k; n₀+1)] ,  n₀ = ⌊rW⌋, f = rW − n₀, S(k; n) = P(Bin(n, 1−ε) ≥ k)
```
It agrees with its own sentence, and it is the law of a **block** decoder (the generation seat,
R09), not of the sliding callers. The sliding per-loss law with a deadline is **not derived**.

### 3. Provenance per symbol

| symbol | provenance |
|---|---|
| ε̂ | measured; two readings, one per caller. At PL the point estimate reads 0.0072 where the receiver counts 0.0244 holes per source (post-hoc) |
| σ² | measured (GE estimator, lumped feed, E08): 3.1–3.6 at PL, 10.2 at PM, ≈ 16.6 / 20 implied at W 201 (back-solved from `rsat`, not printed) |
| W | A\* derived from δ, rate, RTprop (S02); or the encoder window (~~R07's clip, 201~~ the head-side `win_cap` = 200, read 201; see R07) |
| r | the handed rate; not the consumed rate |
| Φ | cited (CLT, paper §4.2). Not in its regime at any operating window: C6 − Φ shrinks as 1.5/√W |
| the cut | **none** (since `da837ee9`) |
| deadline d | **missing**: no symbol in the shipped law |
| m̄, W1 | measured on block E (m̄ 2.05 / 9.9; W1 0.51 / 0.86); not in the law |

### 4. Status: PLAN

**What the stored rows already say (post-hoc).** "Executed" is the receiver's `[SUCC]` share of
detected holes closed by a repair before the seat's other resolution (give-up at the hold on the
evicting seat; a resend on the reliable seat). Columns keep the law's own inputs apart from the
wire truth. **After review: the last column is a different event on each seat and none of them is
the law's event; read it with the note at the end of this row.**

| cell | inputs | shipped / Φ | C6 | C5 | sliding bound, no deadline (Δ 1) | **engine, executed** |
|---|---|---|---|---|---|---|
| PL (evicting, 700 sym/s, A\* 6) | law: ε̂ .0072, σ² 3.4, r .41 | 1.0000 | 0.647 | 0.601 | 0.726 (SE .012) | **0.232** (rows 0.211–0.251; 5 206 holes); abandoned 0.766 |
| | wire ε .0253, σ² 2.9, consumed r .21 | 0.944 | 0.384 | 0.349 | 0.419 (.005) | |
| PM (evicting, 8 855 sym/s, A\* 77) | law: ε̂ .0035, σ² 10.2, r .245 | 1.0000 | 0.907 | – | 0.932 (.001) | **0.726** (0.660–0.763; 67 134 holes); abandoned 0.224 |
| | wire ε .0253, σ² 10.2, consumed r .21 | 0.9991 | 0.784 | – | 0.852 (.003) | |
| c2 Auto, W 201, no copies | law: ε̂ .025, σ² 16.6, r .235 | 1.0000 (gauge `pfec` p50 1.0000) | 0.948 | – | 1.000 | ~~**0.852**~~ (153 276 holes). 0.852 is "decoded before the resend landed" (resend p50 229 ms). On the repair timescale the share is a bracket, about 0.43–0.77 |
| | wire ε .0253, σ² 13, consumed r .188 | 1.0000 | 0.937 | – | 0.963 (.037) | |
| c8 Auto, W 201, no copies | law: ε̂ .048, σ² 20, r .28 | 0.9994 (gauge p50 0.9998) | 0.914 | – | 0.986 (.009) | ~~**0.434**~~ (465 396 holes). Not a per-loss share: 44 % of these holes closed by their own original arriving late. Bracket 0.434–0.780 |
| | ε .048, σ² 12, consumed r .249 | 0.9998 | 0.965 | – | 1.000 | |

Readings:
- ~~**The shipped form's miss is 10² to 10⁴ times below the engine's executed miss at every stored~~
  ~~off-Bulk cell.** PL: 0 against 0.77. c2: ≤ 10⁻⁴ against 0.15.~~
  Withdrawn as a same-event comparison (see the note).
- ~~**The engine sits below the no-deadline bound at all four cells**, as an upper bound should allow,~~
  ~~and below C6 at all four.~~
  Unsupported (see the note): the engine's own no-deadline share is above the bound at PL.
- **The shed budget reads 0 almost always.** `bud=` is 0.0000 on 86–98 % of SPAN ticks on the ten
  paced rows, while the sender shed 0.33–0.53 % of sources and the receiver abandoned 1.8 % (PL).
  - The gate is `shed_total + 1 ≤ budget_frac × src_total` (`shed.rs:39–49`): the instantaneous
    fraction times the cumulative source count. So a momentary `bud` spike admits a batch of sheds.
  - **The zero has two candidate causes and the print cannot separate them:** P_fec ≈ 1 (this row),
    ~~or ε̂ ≈ 0 (`[DIAG] pl=` has a median of 0.0000–0.0001 on these rows; I did not verify that~~
    ~~`pl=` is the `loss_rate()` the budget reads).~~
    **After review:** `pl=` is `loss_rate()` (`net/diag.rs:682`), and it is below 10⁻⁴ on 49 % (PL)
    and 77 % (PM) of ticks. So ε̂ ≈ 0 alone explains half to three quarters of the zero-budget ticks. At the scorer's steady-window ε̂ 0.007 and r 0.41
    the law gives R = 0 on its own (P = 1.0000).
  - The PINNED verdict (MEASUREMENT DISCIPLINE 18) therefore belongs to S04's row, with R03 and
    E06 as the two candidate causes.
- **Which side of the crossing the engine runs on is settled** for Auto and Realtime at c2/c8:
  `pfec` ≥ 0.99 on 85–97 % of ticks. The cut branch executes (`pfec == 0` with `rr > 0`) on 0.8 %
  of c2 ticks and 3.5–5.7 % of c8 ticks.
- **Confounds of "executed":** the `[SUCC]` attribution rule; block E's tree still had copy slots
  (about 10 % of slots at PL; main has none since ADR-0079); c8 has two paths and the models one
  chain; the hold is srtt/2.

**The exact work, in order.**

- **W0, docs-only, now.** Ledger R03: `gauge` and `measured` are no longer "no"; add the table
  above. Correct the oracle spec against stored rows (see "Spec against stored rows" below).
- **W1, host cargo (blocked today by the Docker disk).** Rebase `pfec-oracle` on main.
  - The debt and ack string pins still match main: `emit_source.rs:748, 751, 752`,
    `sender_phases.rs:1332–1333, 1379`, `mod.rs:3593`.
  - `span_seat` / `trailing_span` are not on main (still inline at `emit_source.rs:619–625,
    770–782`), and the emit block changed (the copy branch is deleted). The extraction commit
    must be redone. K0–K3 must pass again.
- **W2, K4 against the five stored PL rows** (inputs printed in `rep51e-score-vm.txt`: ε̂
  0.0064–0.0078, σ² 3.07–3.65, r 0.40–0.43, A\* 5.6, Δ 1, m̄ 2.04–2.07). W1 in count form
  (the slot count, whatever the slot carried). Known answer: engine W1 0.511–0.521. The spec's bound
  1 − 1/(r·m̄) is negative there, so it predicts nothing; the engine value is the target.
  **The oracle's channel runs at wire truth, and the law is evaluated at ε̂.** The scorer's K4 line
  prints the estimator's eps (0.0064–0.0078); the rows' `[TRUTH] loss=` is 0.0244–0.0251 (gso 1.02)
  at PL and 0.0251–0.0255 (gso 2.03) at PM, and the receiver counts 0.0242–0.0256 holes per source.
  A channel at 0.007 would lose 3.4× less than the row did, which moves both W1 and P.
- **W3, a new known-answer K5: the oracle's P against the engine's executed share on the same
  rows.** K4 checks the emission count only; K5 checks the event the law is about. Prediction
  written now: the oracle (copies off, one chain, give-up at srtt/2 from detection) reads **0.20–0.30
  at PL** (the known answer) and **0.65–0.80 at PM** (reported only: PM has no steady windows, so its
  inputs are row medians). A PL reading ~~≥ 0.40 (the no-deadline bound at wire truth)~~ ≥ 0.52
  (the engine's own no-deadline share, `fill_coded/det`) means the deadline rule or the clock is
  wrong, and no reading is taken. Add the same check without a deadline: the oracle's P(∞) against
  `fill_coded/det` 0.518 (PL) and 0.839 (PM).
- **W4, registered readings at the measured points**, Δ = 1, both input columns, d per caller.
  Frozen predictions: the form columns of the table. Decidability at the measured point, by the
  spec's own rule: at PL's ε̂ = 0.0072 the tolerance τ = 10⁻³/ε̂ is 0.139, B ≈ 0.18, and the
  shipped-to-C6 gap 0.35 is below 2B = 0.36. **So the spec's "decidable at 20/20" holds at its
  nominal ε = 0.048 and not at the measured ε̂.** At the wire ε it separates (τ 0.04, gap 0.56).
- **W5, the sliding per-loss law with a deadline**, derived against the oracle (with Fable).
  Required: P(0) = 0 with no branch; continuous and non-decreasing in r and d; continuous in ε and
  σ². A hint only, post-hoc, one cell each, not a law: the block law taken on the **deadline
  window** d at the **consumed** r reads 0.27–0.36 at PL (d 3.3–5.3 slots; executed 0.232) ~~and
  0.69–0.78 at PM (d 60–77, σ² 10.2; executed 0.726)~~. The PM figure was a selected sub-range: over
  the d I computed (40–100) it reads 0.52–0.87 at σ² 10.2, and 0.33–1.00 across σ² 2.9–16.6
  (`deadline_hint.out`). PM gives the hint no support.
- **W6, the surviving caller (W 201, d = L_arq·rate): a fork to put to the owner before the 10⁵-hole
  ~~tail run.** Prediction: the one-chain oracle reads ≥ 0.93 at c2's inputs (its Python bound reads~~
  ~~0.96–1.00), while the engine reads 0.852 at c2 and 0.434 at c8. If so, the gap is outside the~~
  ~~oracle's model (the 200-symbol window eviction, GSO-lumped bursts, the resend race, two paths at~~
  ~~c8), and the `r_saturation` caller needs engine-sim cells (`raptorpath/tests/sim_*`), not the~~
  ~~one-chain oracle.~~
  **After review:** the fork rests on c2 alone (c8's 0.434 is not a per-loss share), and c2's 0.852
  is a different event from the oracle's. It is a question to settle with the same-event readout in
  the note, not a prediction with a stored basis. The one-chain reading (0.96–1.00, no deadline)
  against c2's repair-timescale bracket (0.43–0.77) still points the same way.

**Spec against stored rows (contradictions to fix in `pfec-oracle-spec.md`).**
- §3 runs the W 201 cells at Δ 32 / 11. Stored: Δ = 1 on 100 % of ticks at every cell (block E
  predicted 9–27 and read 1.00; the jitter-direction defect, `rate-delta-jitter-fix`). Δ = 1 is the
  primary cell; a jitter-derived Δ is a readout for after that fix.
- §6.1–§6.2 wait for an evicting-seat row. It exists: five PL rows are K4-SCOREABLE. PM is
  K4-UNSCOREABLE (0–1 steady windows).
- §1's copy-slot row is moot on main (ADR-0079 landed: every proactive slot is coded).
- §5's cells are nominal (ε .048, σ² 2.9–3.76, r ≤ 2·r_c at W 201). The measured points are
  ε̂ .007 / σ² 3.4 / r .41 (PL) and r .19–.28 with σ² ≈ 16–20 (W 201).
- §6.2's W1 = cod/(rr·src) must become the count form (roadmap `meas-w1-bracket-fix`).
- §6.2's K4 inputs take ε from the row. The scorer prints the estimator's ε̂ (0.007), not the wire
  loss (0.0245). The channel input must be `[TRUTH] loss=`; ε̂ is only what the law is evaluated at.

### 5. How to verify correctness

- **Red on today's code:**
  1. continuity at the cut: |P(r_c(1+h)) − P(r_c(1−h))| ≤ W·2h·r_c at h = 10⁻⁶. Red: the jump is 0.500.
  2. the per-loss limit in the iid case: at ε = 10⁻⁶, σ² = 1, W 5, r 0.1 the value is min(1, rW) = 0.5.
     Red: shipped gives 1.0.
  3. law against the executed oracle at the PL inputs: |P_law − P_oracle(d)| ≤ 3·SE + τ. ~~Red by
     about 0.77.~~ **Owed, not shown red:** it needs the oracle, which was not run. This re-targets
     `test_p_fec_normal_vs_paper_phi_divergence_is_bounded`.
  4. the budget's bind gauge: share of evaluations with `bud` < 10⁻⁴ while holes exist ≤ 0.5. Red
     on the stored rows (0.86–0.98); it must print ε̂ and P_fec beside `bud` so the cause is readable.
     **After review:** this is S04's and E06's test, not R03's. It stays red at PM under a correct
     P_fec law, because ε̂ is below 10⁻⁴ on 77 % of ticks there.
- **Absolute anchors:** P(0) = 0 exactly (R(0) = ε, the engine pin); the block law at the pin
  (R(0.34; A\* 4, σ² 3.76) = 0.0309); K2's five C5 values; the measured-point values above.
- **±2 % continuity:** the callers take δ through A\*(δ) and r(δ). The step sits at δ ≈ 0.045–0.058,
  between presets, so the test is a dial sweep (every 1 % of log δ over [0.005, 50]) with the
  derived tolerance tol_R of `pfec-continuous.md` §7 R4, in linear space, with no monotonicity
  clause. P_fec takes no N; the callers' W is pinned at N = 1 (c2) and N = 2 (c8, worst-leg ε̂).
- **Bind gauges:** the cut (`pfec == 0` with `rr > 0`, readable today); the budget (`bud` zero share).
- **Execution witness:** `[SPAN] pfec=` and `rsat=` on every tick (the `r_saturation` caller runs
  on every cell, Bulk included); `shed=/bud=` only at ρ < 1. For the oracle: K0–K5.

### 6. Falsifier

- For "the shipped form over-predicts recovery": an oracle or engine row at an A\* cell with
  P(d) ≥ shipped − (3·SE + τ).
- For the W5 hint: the oracle's P(d) outside [C6(d − 1), C6(d + 1)] at the consumed r on half or
  more of the A\* cells.
- ~~For the W6 fork: the oracle reading ≤ 0.88 at c2's W 201 inputs. Then one chain does explain~~
  ~~the engine's 0.852 and there is no fork.~~
  **After review:** restated against the same-event readout: the oracle's P(d = L_arq) within 3·SE of
  the engine's share decoded within L_arq at c2 means one chain explains it and there is no fork.

### 7. Cost and order

- W0 docs-only. W1–W4 host cargo, test-only; the extraction is a refactor that needs the sha proof
  or guard α. W5 a derivation. The law change is engine + paper + a wasm `GOLDEN_CAPTURE=1`
  (ships with M04).
- `depends_on` is empty in the ledger, but the inputs are not honest: E06/E07 (ε̂ reads 3.4× low at
  PL), E08 (σ²), C11 (handed against consumed r), S03 (Δ pinned at 1).
- The owner's successor for ρ (three knobs, or ADR-0084 when unfrozen) decides whether the shed
  caller exists at all. Until then, do not spend the A\* grid's full registration on it.

> **After review (2026-12-01), R03.**
> - **"Executed" is three events, and none is the law's.**
>
>   | seat, cell | what the column counts | timescale |
>   |---|---|---|
>   | evicting, PL / PM | decoded before the receiver gave up | give-up p50 5.6–9.2 ms |
>   | reliable, c2 | decoded before the resend landed | resend p50 229 ms |
>   | reliable, c8 | the same, plus holes closed by their own late original | two-path reordering |
>
> - **c8 is a bracket, 0.434–0.780.** 206 224 of the 465 396 holes (44 %) closed by their own
>   original arriving late. Excluding them gives 0.780 (rows 0.756–0.804). `rtx_n` is a lower bound
>   on resend closes, so 0.780 is the upper end. `docs/l1-raw/vmb1/c8-belowfloor-diag.md` records
>   the same structure: 22–35 % of c8's coded symbols arrive inert.
> - **c2 is a bracket on the repair timescale, about 0.43–0.77, not 0.852.** The repair-close p50 is
>   7.2–8.2 ms on every row, but p90 is 213 ms on 7 of 12 rows and p99 is 262 ms: those late decodes
>   happen on the resend timescale, while a span covers only the newest 200 symbols (about 25 ms).
> - **Withdrawn:** "the shipped form's miss is 10² to 10⁴ times below the engine's" as a same-event
>   comparison. What stands is narrower. At PL the engine decoded 0.232 of holes before a give-up
>   at about 6 ms, where the shed caller reads the law at D(δ) of 5–6 ms and the law says 1.0000.
>   That event is close to the caller's, not identical (hold from detection against D from send).
> - **Withdrawn:** "below the no-deadline bound and below C6 at all four cells". The engine's own
>   no-deadline share, `fill_coded/det`, is 0.518 at PL and 0.839 at PM. In the wire-truth column
>   that is above the Python bound at PL (0.419) and above C6 at both (0.384, 0.784). So at PL either
>   the consumed-r input is the wrong one for this comparison, or a premise of the bound fails, as
>   `pfec-continuous.md` §8.3 already suspected. `fill_coded` includes fills after abandonment
>   (`late_after_aban/aban` 0.954 at PL).
> - **A same-event readout, proposed** (receiver, diag only, behaviour-neutral). Per detected hole,
>   record the lag from detection to its decode, and count:
>   - `rep_by_hold`: decoded within srtt/2 (the evicting seat's rule);
>   - `rep_by_larq`: decoded within 1.5·srtt (`r_saturation`'s event);
>   - `rep_any`: decoded at all;
>   - `reord`: closed by its own original (not a loss; leaves the denominator).
>
>   Then P(d) = rep_by_d / (det − reord), on every seat, with the lag histogram kept so any other
>   deadline is a readout. This is the engine-side twin of the oracle spec's recovery-lag record,
>   and it is what K5 should compare against.
> - **The zero budget:** `pl=` is `loss_rate()`; ε̂ ≈ 0 explains 49 % (PL) to 77 % (PM) of ticks.
>   Red test 4 belongs to S04/E06.
> - **Triage:** the spec's §6.5 tail rule is a decidable W 201 cell that I omitted; "becomes a gauge"
>   is conditional on ADR-0084 decision 5 and on three knobs.
> - **Tests:** red tests 1 and 2 stand (formula-only). Test 3 is owed, not shown red. The W5 hint has
>   support at PL only.
> - Status PLAN and the order W0–W4 are unchanged. W6 becomes a question for the readout above.

---

## R04 r_saturation soft cap

1. **Triage.** Inputs: P_fec (R03), srtt (E01), σ² (E08), W (R07), ε̂ (E07), t_sym. Covered by
   `rate-overprovision-fix.md` §3 (closed form, bind fractions, proposed ledger and paper text).
   Three knobs: no. ADR-0084: no.
2. **Sentence and formula.** "r_sat is the rate past which more repair raises the p99 delay."
   ```text
   r_sat = argmin_{r ∈ 0.01..1.0 step 0.005} (1 − P_fec(r))·1.5·srtt + B·t_sym·(1+r)/(r(1−ε)) + C·(1+r)·W·t_sym ,  B = (σ²+1)/2 , C = 0.5
   r_sat ≈ √(B/(C·W·(1−ε)))     where 1 − P_fec ≈ 0 at the minimum
   ```
   Shape check:
   - Units: seconds in every term. N: none. δ and ρ: none, so it is a δ-blind clamp on a δ-priced
     law; it binds on 0.37–0.50 of Auto ticks.
   - **"p99" is a sum of three means.** The first term is a probability times a latency.
   - **The third term's sentence belongs to a block code.** "Wait for the window to complete" has
     no counterpart in the trailing-span machine. C = 0.5 looks like the mean of a uniform position
     in the window; a p99 reading would be 0.99 and would move r_sat by 0.71×.
   - **The closed form is conditional on R03** (`rsat_forms.out`). It holds because the Φ tail makes
     1 − P ≈ 10⁻⁹ at the knee. With the block-exact C6 in its place:

     | inputs | shipped, srtt 10 → 600 ms | C6, srtt 10 → 600 ms |
     |---|---|---|
     | ~~c2 (ε .025, σ² 16.6, W 201)~~ | ~~0.300 → 0.300~~ | ~~0.355 → 0.515~~ |
     | ~~c8 worst leg (ε .048, σ² 20)~~ | ~~0.330 → 0.355~~ | ~~0.435 → 0.645~~ |
     | ~~c2 at nominal σ² 2.9~~ | ~~0.140 → 0.140~~ | ~~0.145 → 0.175~~ |

     So "srtt is inert for r_sat" is a property of the Φ tail. Under any heavier-tailed P_fec, srtt
     (dwell-inclusive, E01) is a first-order input again, and the fix doc's conditional removal of
     E01 from R04 must wait for R03. ~~The engine's executed miss (0.15 at c2, 0.57 at c8) is far~~
     ~~above both forms' miss at the knee.~~ (See the note: these are not the law's event, and c8's is a bracket.)
   - The grid is a 0.005 staircase in every input. `rsat=1.0000` (no cap, or the grid top; the print
     cannot tell them apart) is on 4–8.5 % of Auto ticks and 21–22 % of Realtime ticks.
3. **Provenance.** 1.5·srtt: the paper's L_arq (§3.7), not measured (resend-close p50 is 229–295 ms;
   1.5·srtt is 395 ms on the live srtt and 15 ms on RTprop). B: derived (§2.4). **C = 0.5: none.**
   Grid range and step: none. `SAT_SOFTNESS` 0.1: argued in a doc comment, which is not provenance.
4. **Status: PLAN.**
   - After R03 names the form for this caller (event: FEC before the resend lands).
   - **A forced-r curve with no new binary:** c2-100, Bulk hint (law r = 0), `RWM_MIN_R` ∈ {0.1, 0.2,
     0.3, 0.4, 0.5, 0.7}, n = 6 per arm; check first that `RWM_MIN_R` is in `RWM_FORWARD`. Scored:
     hole-close p90/p99 and in-order delay p99; goodput reported.
   - Prediction now. Shipped model: a p99 minimum near r = 0.30. Mine: **no interior minimum up to
     0.5**; hole-close time falls monotonically with r, and goodput falls as C/(1 + r) (the wire
     identity of the fix doc §1).
   - Also §9.1 of the fix doc: on ticks with rsat < 1, |rsat − √((σ²+1)/(201(1−plu)))| ≤ 0.01 on
     ≥ 90 % of ticks. That checks the code against its own formula and stays valid.
5. **Verify.**
   - Red today: continuity of `r_saturation` in ε at a tolerance below the grid (sup over 0.1 %
     nudges < 10⁻³; today the step is 0.005). ~~Red today: `r_saturation(t_sym → 0⁺)` against its~~
     ~~value 1.0 at t_sym = 0 (a step on a validity predicate).~~ Withdrawn: it compares against a sentinel.
   - Bounding (green): r_sat equals the closed form within one grid step wherever 1 − P < 10⁻³;
     degree +½ in σ² and −½ in W over W = 16…512.
   - Absolute anchors: N = 1 0.300 (σ² 16.6, ε .025, W 201); N = 2 0.331 (σ² 20, ε .048). (Formula
     values at stated inputs; see the note on circularity.)
   - ±2 %: r_sat takes no δ or ρ; it rides R01's test through `soft_sat`.
   - Bind gauges: `rlaw` bound `sat` and `rsat=` exist; add the share of rsat = 1.0.
   - Execution witness: `rsat=` on every SPAN tick.
6. **Falsifier.** The forced-r curve shows an interior p99 minimum within ±0.05 of the printed r_sat.
7. **Cost and order.** The curve is VM-only. A law change is engine + paper + golden re-capture.
   Waits on R03 (the form), E08 (σ²), and E01 if the FEC-miss term becomes live.

> **After review (2026-12-01), R04.**
> - **The table used the wrong source rates** (18 500 and 20 000 sym/s). Stored: about 8 100 (c2
>   Auto), 9 100 (c8 Auto) and 17 400 (c2 Realtime). And **σ² at W 201 is not printed**: 16.6 / 20
>   were back-solved from `rsat` through the closed form. So the anchors 0.300 / 0.331 restate the
>   `rsat` median; they pin the formula at stated inputs and are not independent readings.
> - **Corrected sweep** (`rsat_forms2.out`, measured rates, σ² swept, srtt 10 → 640 ms):
>
>   | inputs | shipped | C6 |
>   |---|---|---|
>   | c2 Auto, σ² 2.9 | 0.140 → 0.140 | 0.145 → 0.165 |
>   | c2 Auto, σ² 8 | 0.215 → 0.215 | 0.230 → 0.300 |
>   | c2 Auto, σ² 16.6 | 0.300 → 0.300 | 0.335 → 0.485 |
>   | c8 Auto worst leg, σ² 8 | 0.220 → 0.235 | 0.255 → 0.355 |
>   | c8 Auto worst leg, σ² 20 | 0.330 → 0.345 | 0.400 → 0.610 |
>
>   The finding survives: the closed form and "srtt is inert" hold only under the Φ tail. How large
>   the shift is depends on a σ² that nobody has read; at σ² ≈ 3 it is within 0.025.
> - **"Executed miss 0.15 at c2, 0.57 at c8" is withdrawn as evidence here.** c8's is a bracket
>   (0.22–0.57) and neither is `r_saturation`'s event (see R03's note).
> - **The t_sym → 0⁺ red test is withdrawn** (it compares with the sentinel 1.0). The grid-staircase
>   test stays red.
> - Status, the forced-r curve and its prediction are unchanged.

---

## R05 completion exposure χ and BULK_TAIL_BUDGET

1. **Triage.** Inputs: T_rem (only the perf client has it), srtt (E01), rttvar = 0.125·srtt (E09),
   p_upper. No derivation doc. Paper §4.6, §11.2; ~~`[CHI] n=0` on every stored row of every seat.~~ `[CHI] n=0` on every default and tunnel row read here (see the note).
   Three knobs: T is a lifetime, not T_rem; nothing replaces χ. Owner call open (is χ ≡ 0 the tunnel
   contract?).
2. **Sentence and formula.** "χ is the chance that a loss suffered now cannot hide its ARQ round
   behind the remaining sends; at exposure χ the Bulk target glides from the channel itself to the
   completion-tail budget."
   ```text
   χ = Φ̄((T_rem − 1.5·srtt)/σ) , σ = max(4·rttvar, srtt/4)
   t_eff = p + (0.05 − p)·χ
   ```
   Shape check:
   - **As wired, σ ≡ srtt/2.** rttvar is the stand-in srtt/8, so 4·rttvar always wins. The constants
     4 and ¼ are both inert; χ = Φ̄(2·T_rem/srtt − 3), a function of T_rem/srtt alone.
   - **The glide is 0 at every χ whenever p_upper ≤ 0.05** (`rsat_forms.out`). Then t_eff ≥ p, so
     z = −∞, the burst fraction is 0 and the mass term returns 0. It raises r only on ticks where
     the 0.95 quantile p_upper is above 0.05 (p = 0.06: r = 0.034 at χ = 1; p = 0.10: 0.111).
     p_upper is the estimator's upper quantile, not the channel loss: at c2 (wire 2.5 %) it is above
     0.05 on roughly 15–25 % of ticks (the fix doc §5 puts plu above 2× truth there), and at c3
     (4.8 %) probably on many. So where the glide acts, it acts on estimator spikes, not on exposure.
   - **Units.** The code comment's sentence is per transfer ("the residual probability of one serial
     ARQ round at end-of-stream"); the formula applies 0.05 per symbol. A per-transfer reading gives
     t = 0.05/n with n = rate·1.5·srtt exposed symbols: r(χ = 1) = 0.074 at c2 and 0.116 at c3,
     where the shipped law gives 0. That is a candidate for the owner, not a derived law.
3. **Provenance.** 1.5: the paper's L_arq, unmeasured (as in R04). 4·RTTVAR: RFC 6298 by analogy,
   not stated. srtt/4 floor: none. 0.125·srtt: "the arm's own constant" (code comment). **0.05:
   none** ("an e.g. promoted to a constant"). T_rem: measured, perf client only.
4. **Status: PLAN**, owner call first.
   - If χ ≡ 0 is the tunnel contract: the late term is dead on the tunnel; record
     DEGENERATE(by contract) and keep or delete the opt-in arm.
   - If kept: write the sentence (per symbol or per transfer) in the paper first. Then one engine
     sim cell (finite object, c2-like GE, `RWM_COMPLETION_EXPOSURE` on against off). Prediction now,
     shipped formula: `[CHI] n > 0`, χ > 0.99 in the last 1.5·srtt, and **r_late > 0 exactly on the
     ticks with p_upper > 0.05**. That share is the gauge to read (expected 15–25 % of exposed ticks
     at c2); completion time moves by less than the control's spread. The stored `r_battery` GLIDE
     arms were not read.
5. **Verify.**
   - Red today **if** the sentence is "the glide provisions the end of a transfer":
     `controller_rate(late-is-fine, χ = 1, p = 0.025) > 0` (returns 0). Under the per-symbol sentence
     the same line is a bound (== 0 for p ≤ 0.05, green).
   - Absolute anchors: χ(T_rem = 1.5·srtt) = 0.5; χ(0) = Φ̄(−3) = 0.99865; χ(∞) = 0; t_eff(0) = p;
     t_eff(1) = 0.05.
   - δ, ρ, N: none taken (δ enters through β, R01).
   - Clamp [0, 1] gauge: `[CHI]` exists. Execution witness: `[CHI] n > 0`; ~~today n = 0 everywhere,~~
     ~~so the law has never executed on a measured row.~~ (Not so for the r battery's GLIDE arm; see the note.)
6. **Falsifier.** A tick with p_upper ≤ 0.05 and χ > 0 on which r_late > 0; or r_late = 0 on a tick
   with p_upper > 0.05 and χ > 0.
7. **Cost and order.** Docs-only plus the owner call; then a sim. Waits on E09 (a real RTTVAR) and
   E01 (the dwell-inclusive srtt stretches the exposed window 26× at c2).

> **After review (2026-12-01), R05.**
> - "Never executed on a measured row" holds only for default and tunnel rows. The r battery's
>   GLIDE arm runs with the gate on (`tools/l1/r_battery.sh:29`), and 24 GLIDE rows are summarised
>   in `docs/l1-raw/dof39/rfa_split.out` (c3 and c8 cells). Their raw logs are not in the repo, so
>   `[CHI]`, p_upper and r_late cannot be read from them.
> - So the glide **has** run on measured rows; what is missing is its gauge. The formula finding
>   (r_late = 0 on every tick with p_upper ≤ 0.05) is unaffected, and the GLIDE rows are where the
>   p_upper > 0.05 share should be read if the logs can be recovered. That replaces the sim cell as
>   the cheaper first step.

---

## R07 W\* derived window and the keep-behind clip

1. **Triage.** Inputs: srtt (E01), rate (estimator throughput), ε̂ upper (E07), σ² (E08), t_tail(δ).
   No derivation doc. Paper §4.8; bounded by `derived_window_runs_one_rtt_budget_at_every_delta` and
   `keep_behind_is_w_star_clipped_to_the_seat_cap`. Owner calls open (budget b(δ)·SRTT or retabulate;
   the 200 cap). Three knobs: L4 keeps b(δ)·RTT as the span width; W is not replaced.
2. **Sentence and formula.** "W balances the margin (∝ W^−½), the recovery latency (W/rate within
   the budget) and room for a mean burst."
   ```text
   W* = clamp( clamp(W_over, min(W_bur, W_lat), W_lat), 16, 512 ) ;  keep_behind = clamp(W*, 16, 200)
   W_over = z²σ²(1−ε)/(εα²) ,  W_lat = srtt·rate ,  W_bur = ((σ²+1)/2)/(ε(1−ε))
   ```
   Shape check (`rsat_forms.out`):
   - **The law reduces to one term.** Whenever W_over ≥ W_lat **or** W_bur ≥ W_lat the clamp returns
     W_lat, so
     ```text
     keep_behind = clamp(srtt·rate, 16, 200)
     ```
     At the engine's own targets W_over is 10⁴–10⁵ on every measured cell (c2 Auto 116 441; c2 Bulk
     31 747; PL at Realtime 131 751), so ε̂, σ² and t_tail have no effect anywhere measured. On a
     grid (`w_grid.out`: ε̂ 10⁻³…0.1, σ² 1…20, W_lat 16…5 000) W\* differs from clamp(W_lat, 16, 512)
     at 0 of 6 480 points at Realtime, 0 of 6 480 at Auto and 10 of 6 480 at Bulk (ε̂ ≈ 2·t_tail,
     σ² = 1, W_lat ≥ 512). For ε̂ ≥ 0.005 the smallest W_over on the grid is 779.
   - **The knee sentence is never met.** "Margin within α of the floor" needs W ≈ 10⁵; at W 201 the
     margin is 6.0× the floor at c2, against α = 0.25.
   - **The paper's table uses other targets.** §4.8 tabulates at 10⁻², 10⁻⁴, 10⁻⁶; §4.1's presets
     are 10⁻³, 10⁻⁵, 10⁻⁷. Its one "overhead knee" row (WiFi Bulk, 120) exists only at 10⁻²; at the
     real Bulk preset that row is latency-bound (130 on the engine's 1 RTT budget, 260 on the paper's 2 RTT).
   - ~~**Clamps bind almost everywhere** (post-hoc): `wsize` = 201 on 83–100 % of c2/c8 ticks (Auto~~
     ~~and Realtime) and 89 % at PM; PL sits on the floor (W 26–28 = 16 kept + about 10 in flight).~~
     Wrong reading of `wsize`; see the note.
   - ~~**The 200 clip binds at c2 because of E01.** srtt·rate is 4 866 on the live srtt (263 ms) and~~
     ~~185 on RTprop (10 ms).~~
     Wrong on both counts; see the note.
   - **The latency sentence is implemented twice.** A\* = clamp(⌈rate·min(b(δ), 2)·RTprop⌉, 1, W)
     already carries the dial and the better RTT. W only caps A\* (A\* ≥ W on 90–100 % of ticks) and
     feeds the rate law's W.
   - N: none; at two paths `rate` is one leg's throughput for a window that rides both.
3. **Provenance.** α 0.25: none. [16, 512]: none. `MAX_WINDOW_SIZE` 200: none (below W_mp at the
   heterogeneous cell). Budget = 1 RTT: declared in code; the paper says b(δ) RTT (DIVERGENT).
   z, σ², ε̂: measured or derived.
4. **Status: PLAN**, owner calls first.
   - Docs-only now: the reduction with its validity condition (W_over ≥ W_lat or W_bur ≥ W_lat), and
     §4.8's table at the real presets.
   - A which-term gauge (`[SPAN]` prints W_over, W_bur, W_lat, the winner and each clamp's bind),
     behaviour-neutral.
   - ~~Prediction for a b(δ)·SRTT budget build: no change at c2 or c8 at any preset (srtt·rate ≥ 4 866~~
     ~~stays above 400); PL stays on the floor; only PM-like loads (W_lat 128–221) move, to about~~
     ~~64–110 at Realtime. INERT-AS-DERIVED at every full-rate cell.~~
     **After review:** same prediction, different reason. No change at c2 or c8 because W\* does not
     reach the window there at all. PL stays on the floor. PM (W_lat ≈ 127) moves to about 64 at
     Realtime.
   - Candidate for the owner, not decided here: keep_behind = what a future span can still cover
     (A\* + Δ + unacked), with W_over and W_bur deleted.
5. **Verify.**
   - ~~Red today~~ Degeneracy finding, not a test (rule 17 shape): "W\* responds to ε̂ or σ² somewhere on the grid at Auto and at
     Realtime". It does not (0 of 6 480 each). At Bulk it responds in a narrow band only (10 of
     6 480), so there the test is a bound on the band's size.
   - ~~Red today~~ Degeneracy finding, not a test: the unclamped W_over ≤ 512 at a measured cell. It is not at any (smallest 8 836, at PL
     on the Bulk target).
   - Red today: `derive_window` at Realtime equals ½·RTT·rate (the paper's row). The engine gives 1 RTT.
   - Absolute anchors: N = 1 c2 (~~4 866~~ about 2 000 → 512 → 200); N = 2 c8 (~~12 000~~ 5 800–9 700 → 200); the floor at PL (8.4 → 16).
   - ±2 % through presets: flat in δ today, so trivially continuous; with b(δ) it stays continuous.
   - Bind gauges owed: floor 16, ceiling 512, clip 200, which term. Proxy today: `wsize`.
   - Execution witness: `[SPAN] wsize=`.
6. **Falsifier.** A measured cell where the printed W\* differs from clamp(srtt·rate, 16, 512); or a
   b(δ) build that moves c2/c8 goodput or hole-close time at any preset.
7. **Cost and order.** Docs-only now (table, reduction, PINNED tag). The gauge is a small engine
   diag change. A law change waits on the owner calls, E01 (~~it decides whether 200 binds at c2~~ it sets W_lat wherever W\* is read) and E07.

> **After review (2026-12-01), R07.**
> - **`wsize = 201` is the head-side cap, not the keep-behind clip.** `net/mod.rs:3593–3595` evicts
>   the oldest symbol whenever the window exceeds `win_cap` = 200. W\* has one reader
>   (`sender_phases.rs:1287`, `:1376`), which only trims behind the cumulative ack.
> - **At c2 and c8 W\* has no effect at all.** The window starts ahead of the cumulative ack on
>   100 % of ticks (`win_start − ack` p50 1 844 at c2, 10 353 at c8; `review_rerun.out`), so
>   `ack − keep_behind` never trims, for any keep_behind in [16, 200]. That is a wider degeneracy
>   than mine: there the law is not one term plus clamps, it is unread.
> - **Where W\* does act:** at PM the window trails the ack by 31–81 symbols (p50 67), so W\* ≈ 127
>   acts and the 200 clip is not what binds. At PL the window trails by 17: the floor 16 executes.
>   PL is the one real witness of a clamp of this law.
> - **My W_lat inputs were wrong.** 4 866 mixed Auto's srtt (about 247 ms) with Realtime's rate
>   (about 17 400 sym/s). Auto is about 2 000 (247 ms × 8 100), Realtime about 1 650 (95 ms ×
>   17 400). "185 on RTprop" would be 81 at Auto. PM's 221 used 25 ms; the measured 13–15 ms gives
>   about 127.
> - **Red tests.** The first two were degeneracy findings: they can never go green under my own
>   candidate, which is also independent of ε̂ and σ². They are relabelled. The only red test is the
>   paper-budget one (½·RTT at Realtime), and it is green or red by the owner's choice.
> - **My candidate** (keep what a future span can still cover) would also be inert at c2/c8, since
>   the window is already entirely ahead of the ack. The live question there is the head-side cap 200
>   (S02's ceiling on A\*), not W\*.
> - **Still standing:** the reduction to clamp(srtt·rate, 16, 512) wherever W_over ≥ W_lat or W_bur ≥
>   W_lat, the grid count, the paper table's targets being 10× looser than the presets, and the
>   engine's 1 RTT budget against the paper's b(δ).

---

## R09 generation repair floor 0.15 / 0.20 (opt-in seat)

1. **Triage.** No inputs. Opt-in generation seat, never run on a measured row; refused below ρ = 1
   at config time per paper §11.3 C8 (an ADR-0084 corner: frozen, not built on; not checked in code). No derivation doc. Paper §5.8,
   §11.2, §11.3. Three knobs: not addressed. The seat has no disposition (status §3.2).
2. **Sentence and formula.** "A generation carries K_G(1 + r) coded symbols so that it decodes
   without a recovery round at the expected loss" (`emit_source.rs:738–747`).
   ```text
   r_gen = max( r(β) ∧ spare , 0.15 systematic | 0.20 coded )      (RWM_GEN_R overrides, clamp [0, 2])
   ```
   Shape check: the sentence needs r to follow ε; the formula is constant in ε. 0.15 equals
   ε/(1−ε) at ε = 13.0 % (0.20 at 16.7 %), so above that the sentence fails; at ε = 2.5 % it is 6×
   the floor. At Bulk it still sends 15–20 % where r(β) = 0. No N, no δ.
3. **Provenance.** 0.15, 0.20: none. [0, 2]: none. `RWM_GEN_R`: a test knob.
4. **Status: PLAN** = the owner's call on the seat. If it is kept, **the derived law already
   exists**: a generation is a block, and "decodes without a recovery round" is the window event.
   That is `compute_r_star_exact` / `p_fec_exact` (paper §4.7) at W = the generation size, with the
   block-exact per-loss law (R03's C6) where a per-symbol target is meant. Work: a
   `raptorpath-math` test plus one engine sim cell with generation coding at ε ∈ {0.025, 0.05, 0.15}.
   Prediction: the derived r moves with δ and the generation size where the constant does not. At
   ε .025, σ² 2.9 and an illustrative G = 200 (the seat's G was not read) the closed form gives about
   0.06 at the Bulk target and 0.09 at Auto, with the exact value 30–50 % higher (§4.2's stated
   limitation); at ε 0.15 it is above 0.176 at every target.
5. **Verify.** Red today: at ε = 0.15 systematic, proactive cod/src ≥ ε/(1−ε) = 0.176 (the floor
   gives 0.15)~~; and r_gen(Bulk, χ = 0) = r(β) = 0 (gives 0.15).~~ (withdrawn; see the note).  Bounding test today:
   `generation_repair_floor_is_the_constant_prior`. Anchors: 0.15 and 0.20 at N = 1 and N = 2 (no N).
   δ: constant, so continuous. Clamp [0, 2]: reachable only through `RWM_GEN_R`. Execution witness:
   the gate echo plus cod > 0 on a generation row; none exists.
6. **Falsifier.** A generation-seat sweep where the constant beats the derived r on completion time
   at every ε.
7. **Cost and order.** Owner call, docs-only. Otherwise an engine change in an opt-in seat. Waits
   on nothing but the disposition.

> **After review (2026-12-01), R09.**
> - **My two red tests conflict at Bulk.** One asks for cod/src ≥ 0.176 at ε = 0.15, the other for
>   r_gen = r(β) = 0 at Bulk. The second also stays red under the law I proposed (the window-event
>   r is above 0 at the Bulk target). The second is withdrawn.
> - The conflict is the seat's own: "a generation decodes without a recovery round" against Bulk's
>   "late is fine". Which sentence the seat implements is part of the owner's disposition.
> - The one red test, scoped: at the dial's target, r_gen is at least the window-event r at
>   W = generation size, and it changes with ε (today it is 0.15 at ε 0.025 and at ε 0.15).
> - **A ledger contradiction I missed:** the row's formula has no `max`. The code is
>   `repair_rate.max(gen_repair_floor)` (`emit_source.rs:743–744`), so the law's r rules whenever it
>   is above the floor.

---

## Where this contradicts the ledger (law-ledger.yaml, lines 644–840)

- **R02 `gauge: "no"`, "no engine gauge … of which max() term wins", "which term wins at c2 is
  undecided", "core term's margin is 85–90 % of r":** stale. `[SPAN] rlaw=` is on main and was read
  on 48 Stage A rows: mass wins 0.68–0.80, sat binds 0.37–0.50, cap 0.07–0.21. The correction is
  already drafted in `rate-overprovision-fix.md` §10 and has not landed.
- **R03 `measured: "no"`, `gauge: "no"`, "whether the engine ever ran on the P_fec > 0 side is
  unsettled":** stale. `[SPAN] pfec=` is on main; ≥ 0.99 on 85–97 % of off-Bulk ticks; the cut side
  on 0.8 % (c2) and 3.5–5.7 % (c8).
- **R03 `inputs`:** the two callers read different ε̂ (point estimate against the 0.95 quantile),
  and the shed caller passes the handed r, not the consumed r. Neither is in the row.
- **R03 `fix_class` "next = an executed sliding oracle":** the oracle's decidable cells serve the
  shed caller, which three knobs and ADR-0084 both turn into a gauge. *(After review: conditional on
  ADR-0084 decision 5 and on three knobs; and the spec's §6.5 tail rule is a decidable W 201 cell.)*
- **R04 "No r_sat gauge exists":** stale (`rsat=`). Its DISHONEST-INPUT(srtt) is disputed by the fix
  doc §3; my check shows that dispute is conditional on R03's form.
- **R05:** DEGENERATE is wider than "tunnel": the glide is 0 at every χ on every tick with p_upper ≤ 0.05.
- **R06 (not my row) "never active on a measured cell":** it wins 68–80 % of anchor ticks.
- **R07:** no PINNED tag although `liveness-audit.md:57` records PIN; and the paper's §4.8 table
  uses targets 10× looser than §4.1's presets. *(After review: the audit's PIN evidence, "`wsize=201`
  (keep-behind clip 200)", is itself mis-attributed. It is the head-side `win_cap`. At c2/c8 W\* is
  unread; the real witnesses are PL (floor 16) and PM (W\* ≈ 127 acting).)*
- **R09 (after review):** the row's formula lacks the `max` with the law's r.
- **R02 (after review):** the row's `inputs` do not say that W at c2/c8 is the head-side cap.
- **Stale `loc` lines:** R03 `lib.rs:885` → `:920` (cut `:921–923`), callers `:952` and
  `fec_rate.rs:819` / `emit_source.rs:636`; R04 `lib.rs:917` → `:952`, `soft_saturate :1058` →
  `:1117`; R05 `sender_phases.rs:1316` → `:1317`; R07 `lib.rs:1000` → `:1035`,
  `fec_rate.rs:531–553` → `:566–590`, `sender_phases.rs:1375` → `:1376–1379`; R09
  `emit_source.rs:686` → `:743–744`.
- **Roadmap:** `rate-pfec-oracle` "waiting on the evicting-seat test's measured rows" (they exist);
  `rate-owner-calls` "needs the off-Bulk reading of which side of the P_fec crossing" (readable now).
