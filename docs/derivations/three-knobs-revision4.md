# Three knobs, Revision 4: a sender-side wait limit under sustained overload, and the engine's repair clamp (derivation, no runs)

**Status.** Design and derivation. §1–§8 were written before any run. §9 (2026-11-26) reports the step 2 sizing run, reported only, and amends §3.3. §10 (2026-11-26, derivation) adds the floor-repeat addendum. §11 (2026-11-26, derivation) adds resend eligibility and the new model's gate. §12 (2026-11-26) is the confirmation registration, written before any data of its cells.
- **What it amends.** `three-knobs.md` §13.2 (the dequeue rule). It withdraws that section's paragraph "What cannot be fixed: delay pinned near T − R", and Q12's default ("no loss price").
- **What it adds to the model of every design** (§3.3): the engine's spare-capacity clamp on repair. It also adds the engine's send gate to the designs that pause in the engine, and a second arm for today's Realtime that models the engine's real send queue, settled by an engine read (Q30).
- **What is unchanged:** L1, L2 (§2.1, and §2.2 as revised in §17.1), the protected floor (§17.1), the brake and the store pause.

**Review.**
- **First draft** (`2c8ced19`, `342f907e`): the advisor (Fable) reviewed it before it was written and again on the draft.
- **This revision** answers the coordinator's review of `342f907e`. Its six items are:
  1. repair is the other half of the gap;
  2. μ̂ in first-send units, and CL-long's drain;
  3. the floor of τ, and how a collapsed lifetime sweep is read;
  4. δ's scale;
  5. the sizing run;
  6. a gauge-first step.
- **The advisor's review of `ea56139c`** changed:
  - the law's shape: expiry is now monotone in age (§2, §3.1);
  - μ̂: it is now measured by the sender from its own reports, with no oracle (§3.2);
  - the clamp: it gets a bind gauge per cell and an explicit spare in the cells with no store pause, and every repair-on row re-runs, DECIDE included (§3.3);
  - the reading registered for the fresh cells (§4.3).
- **An independent engine read** settled Q30 and added today's Realtime engine-queue arm (§3.3).

**Inputs read.**
- `docs/derivations/three-knobs.md` on `github/main` (`c326f489`): §1–§10, Revisions 1–3 (§13, §15, §17), the findings §18 (with its amendment) and §19.
- `docs/derivations/three-knobs-stage3e-registration.md` (main): §2.5, §2.6, §4, §5, and the K-OV row of §13.
- Branch `toy-stage3e` (`e434c44c`):
  - `tools/toy/results-stage3e.md`: the OV reading of 2026-11-26 with its delay table, the CL-long DECIDE reading, and TIME;
  - `tools/toy/toy2.py`: `emit`, `dequeue_expired`, `R_now`, `o_fwd`, `fwd`, `stage_repair`, `rate_hat`.
- Paper `docs/fec-arq-model.md`:
  - §1's dial table (δ is "the marginal cost of delay, in Copa's utility `U = log(throughput) − δ·log(delay)`", on (0, ∞));
  - §4.1, §8.2 (1/δ packets), §8.3 (the BtlBw anchor, whose sampler has no app-limited flag) and §8.7.
- Engine:
  - `net/emit_source.rs:573–597` (the repair rate is `min(window_rate, spare)`);
  - `control/fec_rate.rs:729` (the taper budget's grant `.min(spare.max(0.0))`);
  - `scheduler/path.rs:458–472` (`available() = cwnd − in_flight`; `spare_capacity() = (cwnd − in_flight)/in_flight`, with +∞ at in_flight = 0);
  - `scheduler/mod.rs:229` (`active_paths()` keeps only paths with `available() > 0`).

## Short answer

> **Read first (2026-11-27):** the verdicts below compare against two baselines for today's Realtime sender, one with the engine's standing queue in quinn's datagram buffer. The engine's hand-off gate (`docs/derivations/reg-handoff-gate.md`, branch sender-queue-law) removes most of that queue, so the fair old-design baseline is the no-queue arm. Against it alone the count stays 7 of 8, OV-long's "dominates" rests on delay p50 alone (0.078 s), and the mid-price cells OV-long-m and OV-long-q read worse, not a trade. The 13.10 dequeue-time falsifier passed. See `tools/toy/results-recount.md`.

> **Read first (2026-11-27, Revision 5, §14):** build B″ (R5 ramp `w = (c⁺/x̄)/max(1, y)` plus the net repair clamp `min(r, (spare − σ)⁺)`) is at least as good as both arms of today's Realtime in every cell run, the two mid-price cells included (now "dominates", at δ = 0.1 by 4 ms over the p50 bar). Below δ ≈ 0.078 it is predicted worse on delay; that is a Q33/Q32 limit, not fixed (§14.8). See `tools/toy/results-rev5.md`.

**The finding, re-read from the stored runs.** In OV (offered λ = 12 000 units/s, link C = 10 000/s, a 1 250-datagram buffer, one path, repair RL), the stage 3e new-model rows fit one line in the intake hold `w = T − R`:

```text
   delivered(T)  ≈  0.772  +  0.07 · w          (T = 0.4, 0.6, 1, 2 give 0.7929, 0.8068, 0.8348, 0.9045)
```

- **The intercept is the steady share** `C/((1 + r)·λ)`, with r ≈ 0.087.
- **The slope term is the backlog flushed** when hand-over stops.
- **Every delivered unit waits w,** so p50 = w + 0.093 s, and within 0.4 s the share is 0.1175 for every T ≥ 0.6.

**The gap to today's Realtime (0.8165 / 0.814 / 0.172 s) has two halves.** Revision 4 takes both.
- **Delay: the intake's standing queue.** Fixed by the wait limit (§2, §3.1).
- **Share: repair that displaces source under saturation.**
  - **Measured** (stored runs plus two count-only gauges, `toy-stage3e` `fd77697a`; §3.4). Today's Realtime arm sends 10 507 repairs, and its own link queue drops 96 % of them. Of the 138 units it decodes, none were first sends the queue had dropped. So its share is set by the link buffer passing first sends: `(N − 19 187 queue-dropped first sends)·(1 − ε)/N` ≈ 0.815.
  - The new model's repair is effective: it decodes 2 821 of 2 826 lost first sends. But it takes 8.0 % of link sends, one for one from first sends, and 5 254 of its repairs are redundant.
  - The new model drops before a unit has a seq, so any r above ε/(1 − ε) displaces source.
  - The fix is the engine's own spare-capacity clamp, `r_eff = min(r, spare)`, applied to every design. The offline simulation lacks it because it has no cwnd (§3.3).

**The revised law.** In the dequeue rule, T becomes τ. τ is the same for every head, so expiry is monotone in age:

```text
   expire the head u   ⇔   a(u) + R  ≥  τ   ∧   a younger unit is waiting
   τ   =  T  −  δ · (λ̂/μ̂ − 1)⁺ · t_ov²  /  ( T − R + ô )
   μ̂   =  D̂ ,   the sender's own windowed-max rate of source datagrams the receiver reports newly received
```

**This head (2026-11-26, after the advisor's review of `ea56139c`) changes the law in one place.** The relative delay saving is now charged against `T − R + ô`, the delay §13.2 gives when the overload persists. Before, it was charged against `a(u) + ô`, the head's own delay. The old form made the expiry test `a + R + K/(a + ô) ≥ T` non-monotone in a: it falls in a until `a* = √K − ô`, where it takes its minimum `2√K − ô + R`, and rises after. So once √K > ô, a fresh head expired while a middle-aged one was held. That disagrees with the sentence the rule implements, §13.2's "give the oldest unit's slot to a younger one" (§2).

μ̂ is now a measurement the sender makes from its own reports (§3.2). The earlier form, built on a wire capacity Ĉ, looked like it could read the cell's true link rate.

- **Where it comes from.** It is derived from the paper's own utility `U = log(throughput) − δ·log(delay)`, applied to the bet "dropping the oldest unit now will be refunded by a drop the overload would force anyway". Gott's scale-free forecast (1993) gives both the odds and the horizon. The first draft's raw 1/δ odds bar is withdrawn (§2).
- **λ̂** counts hand-overs.
- **μ̂** is capacity for first sends, in the units λ̂ counts.
  - At the steady resend share it equals the delivered source rate, whatever the repair rate (§3.2).
  - Resends of the outage's one-off debt are source datagrams too, so they do not lower it.
  - CL-long's drain reads about 12 100/s with the clamp, a 21 % margin, and about 11 000/s without it, a 9.8 % margin, against 10 000 offered.
  - **A sustained under-read beyond the margin is the main risk** (§3.2).
- **ô** is §17.1's one-way term.
- **t_ov** is how long λ̂ has exceeded μ̂.
- **Inert at T = ∞:** ∞ minus a finite term.
- **Identical to Revision 3 wherever λ̂ ≤ μ̂:** the subtracted term is exactly 0.0.
- **Continuous** in δ, T and the rates.
- **The floor of τ** is reached when every unit but the newest expires, at `K ≥ (T − R)(T − R + ô)`. It gets a bind gauge, `floor_bind` (§3.1).

**Predicted for OV at T = 0.4** (delivered / on time within 0.4 s / delay p50; derived in §4.1):

| design | prediction |
|---|---|
| Revision 3 (stored) | 0.793 / 0.793 / 0.390 s |
| the clamp alone | 0.837 / 0.837 / 0.39 s |
| the wait limit alone | 0.770 / 0.770 / 0.095 s |
| Revision 4, both | 0.79–0.81 / 0.79–0.80 / 0.095–0.10 s |
| today's Realtime, the arm as stored (feeds the link's 125 ms buffer directly) | 0.8165 / 0.814 / 0.172 s |
| today's Realtime, engine queue (new arm, §3.3) | 0.84–0.88 / 0.20–0.25 / 0.65–0.70 s |

**The stored arm flatters the engine.** In the engine a Realtime first send is sent at once, with no source pause. It then waits in quinn's 4 MiB datagram queue, about 8 192 symbols, which evicts the oldest datagram when full and has no deadline. The new engine-queue arm models that, and both arms are run and reported (Fairness rule 4).

**OV cannot confirm the law.**
- OV is post-data.
- At δ = 50 the intake collapses within 0.1–0.55 s of the overload being measured, so τ sits on its floor and every finite T gives one point.
- A collapsed sweep is read as a single point by dominance, never interpolated (§3.1).
- **The cells that can test it:**
  - OV-end (an overload that ends), which prices the bet;
  - OV-crit (load at capacity), the knife edge;
  - OV at δ = 0.5, where the collapse comes 1.0, 2.7 and 5.5 s after the overload is measured at T = 0.4, 1 and 2, so the shape is visible;
  - K-OV after a time-limit amendment.

**δ's scale is open, stated honestly (Q24).**
- The bar comes from U, with δ as the paper defines it: dimensionless, the marginal cost of a relative delay.
- **The one step without provenance** is that U's throughput term is read over the forecast horizon t_ov. That is Gott's median: cited, but a choice. Nothing ships on it until Q24 is answered.
- OV-end runs δ and δ/2 at T = 2 (δ = 0.5 and 0.25). The reserve held when the overload ends is predicted short of Revision 3's by 1.57 s and 0.79 s: linear in δ (§4.3).

**Before any run of the law:** a gauge-first step (§5.3).
- It computes λ̂, μ̂, t_ov and τ as readouts only, on seed 0 of every stored new-model configuration, including μ̂ biased by −2, −5 and −10 % in CL-long's drain.
- A non-zero count of ticks with τ < T in a cell with headroom sends the law back to derivation.
- Predicted: 0 everywhere with headroom. The exception is CL-long under RL at −10 %, which exceeds its 9.8 % margin and is predicted non-zero, and so marks the edge.

**Candidates (a), (b) and (c)** are evaluated in §8 and rejected.

## 1. What the requirements force

Requirement 1, read with "τ small at zero headroom", restricts τ's form before any candidate is considered:
- **Forms that fail at T = ∞.** `min(T, x)`, `1/(1/T + 1/x)` and `(1 − h)·x + h·T`, each with x independent of T, give a finite τ at T = ∞ whenever x is finite. That means drops under overload at T = ∞, so requirement 1 fails.
- **Products need a factor bounded away from 0.** `T·φ` is inert only if φ > 0 by construction. If φ can reach 0, then ∞·0 is NaN.
- **The subtractive form is safe.** `T − y`, with y finite by construction, gives τ = ∞ at T = ∞ for any y ≥ 0. That needs δ < ∞, t_ov < ∞ and μ̂ > 0, each of which §3 secures.
- **A horizon proportional to T fails.** A forecast that compares the queue's growth over a horizon proportional to T with a deadline proportional to T reduces to a ratio test at T = ∞. For example, `c = T − R − (x − 1)·T` is −∞ at T = ∞ for x > 2, and 0·∞ at x = 2. So the forecast horizon must be measured, not T.
- **An outage must not read as overload.** With an instantaneous drain rate, an outage is overload with drain 0.
  - At the first dequeue after CL-long's store pause releases, such a rule would collapse the intake. At T = 0.4 it would lose the λ·(T − R) ≈ 3 850 units that currently survive, about 1.9 points of CL-long's 94.1 %, which is the order of the leads CL-long's PASS rests on. At T = 2 it would lose the whole 15 000-unit backlog.
  - So the drain side must be a **capacity** estimate, held through a pause, and never the current send rate.
- **Inputs that τ does not move.** τ should not read the intake length, which τ itself moves (a feedback loop). The hand-over rate and the capacity are set by the application and the path.

**Where the standing queue buys nothing.** Under saturation the link stays busy without any intake backlog. The store pause keeps about `B − λ·RTprop` ≈ 880 datagrams in the link buffer: srtt 98 ms against a 10 ms RTprop. Dropping a unit in the intake now instead of at T − R therefore changes which units are sent, not how many. The one exception is the reserve flushed when the overload ends, and that is what §2 prices.


## 2. The derivation, from the paper's δ

> **Superseded in part by §13 (2026-11-26).** Under the policy the refund premise below fails, so the odds t_ov/t_r do not apply. §13 re-derives the bet for the policy.

**What δ is.** The paper's dial table (§1) and §8.2 define δ as "the marginal cost of delay, in Copa's utility `U = log(throughput) − δ·log(delay)`", on (0, ∞).
- δ is **dimensionless**.
- It prices a **relative** change of delay against a relative change of throughput.
- "1/δ packets" is Copa's equilibrium queue under that utility. It is a consequence of δ, not its unit.

The first draft used δ as a raw odds bar (take the bet at odds ≥ 1/δ). That has no provenance and is **withdrawn**.

**The bet.** At a dequeue under overload, x = λ̂/μ̂ > 1, drop the head u now instead of letting §13.2 send it. The head is the oldest unit, of age a.
- **If the overload persists** for `t_r = (T − R − a)/(x − 1)` more seconds, the queue would reach §13.2's margin and drop a unit anyway. The drop is then refunded: the throughput is unchanged, and every unit sent while the overload lasts is one service time, 1/μ̂, younger.
- **If it ends earlier,** u would have been delivered, so one unit is lost.

**The forecast (cited).** Gott's scale-free (Jeffreys) prior on an unknown duration (J. R. Gott III, *Nature* 363, 315, 1993; its limits in C. M. Caves, 2000):

```text
   P(persist ≥ s | elapsed t_ov)  =  t_ov / (t_ov + s) ,       so the odds of a refund are   t_ov / t_r
```

**The two outcomes in U.**
- **Refund.** The drop is compared with the status quo under persistence. There, §13.2 holds the queue at its margin, and every unit is delivered at `d₀ = (T − R) + ô`: the intake wait at the margin plus the one-way delay, which includes the forward queue (§17.1). The drop makes every unit sent during the persistence 1/μ̂ younger, so ΔU = +δ·(1/μ̂)/d₀.
  - **Why d₀, and not the head's own delay `a + ô`.** The beneficiaries are the units behind the head, sent over the persistence. Their delay under the status quo is d₀, not the head's current age.
  - Charging against a + ô made the expiry test `g(a) = a + R + K/(a + ô) ≥ T` non-monotone. It has its minimum at `a* = √K − ô`, of value `2√K − ô + R`, so for √K > ô a fresh head expired while a middle-aged one was held. That contradicts "give the oldest unit's slot to a younger one", the sentence §13.2 implements.
  - With d₀ the test is a threshold in a, so expiry is monotone.
- **Loss.** One unit leaves the throughput term. That term is averaged over the horizon the forecast speaks for, N = μ̂·t_h units, so ΔU = −1/(μ̂·t_h).

**The horizon t_h.** Requirement 1 forces it to be independent of T.
- With the refund horizon t_h = t_r, t_r cancels: the condition becomes δ·t_ov ≥ d₀. At T = ∞, P = 0 and t_r = ∞, so the expected-value form is 0·∞. It drops at T = ∞.
- Requirement 4 forces t_h to be measured. The only measured scale of an overload is its age.
- So **t_h = t_ov**, which is Gott's median remaining duration. This is the one step whose provenance is a choice and not a derivation (Q24).

**The result.** Drop the head iff the expected ΔU ≥ 0:

```text
   (t_ov/t_r) · δ/d₀  ≥  1/t_ov      ⇔      T − R − a  ≤  δ·(x − 1)·t_ov² / (T − R + ô)      ⇔      a + R  ≥  T − δ·(x − 1)·t_ov² / (T − R + ô)
```

- **Units:** seconds on both sides of the middle form.
- **δ enters linearly, as the paper's price.**
  - The effective margin `T − R − K/(T − R + ô)` falls linearly in δ at a fixed t_ov, and halving δ multiplies every collapse instant by √2.
  - OV-end reads the linear part directly (§4.3).
- **Shape in a.** Expiry is a threshold on age: a ≥ `c − K/(c + ô)`, with c = T − R. So the oldest goes first, and the law is monotone in age.
- **The factor is the overload's age squared:** once from the odds, and once from the horizon.

**Why the intake needs no standing part.** Copa's 1/δ queue exists to keep the link busy. Here the store pause already holds about `B − λ·RTprop` ≈ 880 datagrams in the link buffer. So the intake's own floor can be 0 (§3.1), and dropping in the intake changes which units are sent, not how many. The exception is the reserve flushed when an overload ends, and that is exactly what the bet prices.

## 3. The law

### 3.1 The wait limit, its floor, and how a collapsed sweep is read

> **Superseded by §13.3 (2026-11-26)** for build B′. The law below stays as build B's record.

```text
   at each dequeue (toy2.py emit, after L1):
      expire the head u   ⇔   a(u) + R  ≥  τ   ∧   a younger unit is waiting                  (§13.2 with T → τ)
      τ  =  T  −  K / ( T − R + ô ) ,        K  =  δ · (λ̂/μ̂ − 1)⁺ · t_ov²
```

| symbol | provenance |
|---|---|
| T, a(u), R | as in §2.1 and §13 |
| ô | §17.1: `srtt − RTprop/2` on the resend path. It is > 0 once there is a sample, and the RFC seed before one |
| δ | declared, on (0, ∞). NaN is already a config error (the `RWM_DELTA` precedent, §3 of the derivation); +∞ becomes one too, so K is finite |
| λ̂ | measured: units **handed over** per second over the rate law's window (8·srtt in the offline simulation; the engine's `rate_hat` window) |
| μ̂ | measured: capacity **for first sends**, §3.2 |
| t_ov | measured: `now − t₀`, with t₀ the last instant at which λ̂ ≤ μ̂. It is a timestamp of state and selects no law: at x ≤ 1, K = 0 whatever t_ov is |
| (·)⁺ | a refund needs a growing queue. It is the law's one clamp, gauged as `ov_frac`, the fraction of dequeues with x > 1 |
| t_h = t_ov | Gott's median horizon (§2; Q24) |

**Shape.**
- **Units:** τ [s] = T [s] − K [s²] / (T − R + ô) [s].
- **Monotonicity.**
  - **In T:** dτ/dT = 1 + K/(T − R + ô)² > 0.
  - **In δ, x and t_ov:** non-increasing.
  - **In a:** τ does not depend on a, so expiry `a + R ≥ τ` is monotone in age.
- **The denominator is positive** once R and ô are measured: T − R + ô > 0 whenever T > R − ô, and §13.2 already expires every unit at T ≤ R.
  - Below that, τ = T − K/(non-positive) could misbehave. The test reads `K / max(T − R + ô, ô)`.
  - That max is a clamp with its own gauge, `den_bind`, which is predicted 0 in every cell with T > R. Where T ≤ R, every head expires by §13.2 alone.
- **T = ∞:** K/∞ = 0.0 and ∞ − 0.0 = ∞, so the rule never expires and the trace is unchanged. No `isinf` test is used, and no ∞·0 arises, because K is finite.
- **x ≤ 1:** K = 0.0 exactly, and T − 0.0/(T − R + ô) = T exactly, so this is §13.2 **by identity**.
- **δ → 0:** τ → T. At δ = 0.005 the collapse in OV comes 9.7 s after μ̂ is finite at T = 0.4, and 55 s after at T = 2, so not within the 10 s run (§4.1).
- **δ → ∞** (a limit only): any x > 1 collapses at once at finite T. It is still inert at T = ∞.
- **Continuity.** τ is continuous in δ, T and x, including through x = 1. A step in t_ov at a reset happens only where K = 0. τ ≤ R simply expires the head, so no clamp is needed.

**The floor of τ.** τ has no lower bound. The **effective floor is the younger-waiting clause**: the intake keeps its newest unit, so the hold floors at 0, plus the wait until the next pause release. The law reaches that floor (it collapses) once the effective margin `c − K/(c + ô)` reaches 0, with c = T − R:

```text
   collapse  ⇔   K  ≥  K_c  =  (T − R) · (T − R + ô)
```

**Bind gauges.**
- **`floor_bind`:** the fraction of dequeues at which every unit but the newest is expired.
- **`collapse_t`:** the first instant at which K ≥ K_c.
- **`deq_early`:** expiries with `a + R < T ≤ a + R + K/(T − R + ô)`.

The first draft's hysteresis band, an artefact of the non-monotone form, is gone.

**Reading a cell where the lifetime sweep collapses.** This rule is registered here, before any data. When `floor_bind ≥ 1 − (the A/A noise)` over the readable windows at every finite T of a sweep, T no longer reaches the decision.
- **The finite-T rows must agree** within the A/A floor. If they do not, that is a finding.
- **They are pooled into one point,** compared with each baseline by dominance: delivered and on time not worse beyond the bar, and delay p50 not worse.
- **No matched-share interpolation** across the jump to T = ∞. T = ∞ stays a point of its own.
- **The degeneracy is recorded as a pinned law** under MEASUREMENT DISCIPLINE 17, with a ledger verdict the owner gives (Q29). The proposed verdict is "binds by design: under sustained overload, past the δ-priced horizon, the lifetime does not bind".

**NO-MODE-SWITCH.** The law is one expression. No dial is compared with a constant. `λ̂ ≤ μ̂` sets a timestamp; the law is continuous across it.

### 3.2 μ̂: capacity for first sends, measured by the sender (units checked)

λ̂ counts handed-over units, so μ̂ must count the same units: the first-send rate the path can sustain. It is not the wire rate, not the current first-send rate (which falls during a resend burst and is 0 in an outage), and **never the cell's configured link rate**. An oracle would make the gauge-first step (§5.3) prove nothing.

```text
   μ̂  =  D̂  =  max over the last 10 qualifying round trips of  ( source datagrams newly reported received in the round ) / ( the round's duration )
```

| symbol | provenance |
|---|---|
| source datagrams newly reported received | measured by the sender from the receiver's reports: first sends and copies, counted once, from the report's frontier and hole list. It is BBR's delivery-rate sample (Cheng and Cardwell, IETF draft `draft-cheng-iccrg-delivery-rate-estimation`), restricted to source datagrams. Repairs are excluded because nothing acknowledges them individually |
| a round | from the send of a datagram to the first report that covers it (BBR's round count). Rounds advance only on reports |
| the window | the last 10 rounds (Cardwell et al., *ACM Queue* 14(5), 2016) |
| qualifying | the sender was flow-limited in the round (the store pause or the send gate bound), and no single pause in it lasted longer than R. A longer pause means acks were overdue: the path stalled, which is no evidence of its capacity. **D̂ = +∞ unless all of the last 10 completed rounds qualified**, so x = 0 then |

**Why the delivered source rate is the first-send capacity.** At the steady resend share, a first send costs `1/(1 − ε)` source datagrams on the wire, and each unit is delivered exactly once. So the delivered source rate is the first-send rate:

```text
   wire  =  μ·(1/(1 − ε) + r) ,     source datagrams delivered per second  =  μ·(1/(1 − ε))·(1 − ε)  =  μ
```

This holds whatever r is, so no mix correction is needed.
- **Under Revision 3's unprotected sends** there are no resends, and D̂ = μ(1 − ε) under-reads by ε (3 %). This affects only the gauge-first readouts of the stored rows. Under the law, units are young and resent, so the identity holds.
- **The outage's resend debt does not lower D̂.** Those resends are source datagrams, and they are delivered at the same capacity. Taking μ̂ as first sends per second would read the drain at about 9 300/s, so x = 1.075 against 10 000 offered. At δ = 50 that collapses the backlog about √(0.1165/(50·0.075)) ≈ 0.18 s into the drain at T = 0.4, and about 1.0 s in at T = 2.

**CL-long's drain** (C = 12 500, ε = 0.03):

| arm | D̂ | margin over λ = 10 000 |
|---|---|---|
| repair off, and RL with the clamp on (r_eff ≈ 0 in the drain) | 12 500/1.031 = 12 124 | 21 % |
| RL with the clamp off (r ≈ 0.107) | 12 500/(1.031 + 0.107) = 10 984 | 9.8 % |

**The main risk: a sustained under-read beyond the margin.**
- **A 10 % under-read trips the clamp-off RL arm, and §5.3's bias row is predicted to show it.** With the clamp on, which is part of this revision, the margin is 21 %.
- **What protects the estimate from reading low:**
  - It is a **maximum** over 10 rounds, so per-round noise biases it upward. Report quantisation is 2 ms against rounds of 11–100 ms, so per-round noise is up to ±18 % at srtt 11 ms.
  - Rounds where the link idled for longer than R are excluded.
  - Lost or late reports delay counts into the next round, which raises that round's sample.
- **What would make it read low:** the link idling in every one of 10 consecutive rounds while flow-limited. That happens only when the bound is the gate and not the link, so it is a risk only where cwnd_sim < BDP. That never happens here, since B ≫ λ·RTprop in every link cell.
- **The gauge-first step reads D̂ against the oracle** `C/(1/(1 − ε) + r)`, as a readout only, in every link cell, and reports the ratio's distribution.
- **RE** (estimated loss) is overloaded by its own repair after the outage (r = 0.5), so D̂ ≈ 12 500/1.531 ≈ 8 160 and x ≈ 1.23. It is reported, not counted as headroom.
- **In the engine:** D̂ is the BtlBw anchor's delivery rate (paper §8.3). Its sampler has no app-limited flag, and its window form is unread. Both are prerequisites (Q26).

### 3.3 The engine's repair clamp (every design), its send gate (the pausing designs), and today's Realtime queue

**The engine's law, read.**

```text
   r_eff  =  min( r_law ,  max(spare, 0) ) ,       spare  =  (cwnd − in_flight) / in_flight      (+∞ at in_flight = 0)
```

- It applies to the cadenced rate (`emit_source.rs:579`, `flat_rate = window_rate.min(spare.max(0.0))`) and to each taper grant (`fec_rate.rs:729`).
- `spare` is `PathState::spare_capacity` (`path.rs:467–472`).
- **The send gate:** data is placed only on paths with `available() = cwnd − in_flight > 0` (`scheduler/mod.rs:229`).
  - **This does not hold back a Realtime first send** (engine read, shipped default: quinn BBR; no `RWM_QUIC_CC`, `COPA_WIRE` or `CC_PACE`). With no path available, `best_source_path()` returns None and the send goes to path 0 (`net/mod.rs:1459`, `emit_source.rs:358–361`, `:432`).
  - **There is no source pause at Realtime either.** `tx_paused = reliable && …` (`net/mod.rs:2473`), and reliable = false at Realtime (`config.rs:293–295`).
  - The datagram then waits in quinn's send queue: 4 MiB (`quic.rs:944`), about 7 900–8 192 symbols of 512 B. When full it evicts the **oldest** queued datagrams silently (quinn-proto `connection/datagrams.rs:42–46`, documented at `io_owner.rs:135–139`). It has no deadline, sheds no first sends, and drains at BBR's rate.
  - Under passthrough or the Copa wire (both non-default), a CC-rate token bucket pauses TUN reads at every hint, and the excess waits in the 4 096-packet TUN channel.
  - **NO-MODE-SWITCH debt, recorded:** `tx_paused = reliable && …` is a ρ-selected branch (a bit derived from ρ selects whether the source pauses). It goes on the law ledger (paper §11.3) as an engine site to retire or bound with a test. Under the three knobs the store pause would apply at every T, and the intake rule does the shedding.

**What the offline simulation lacks.** It has no cwnd. The new model's only in-flight bound is the store pause (O ≥ B seqs). Today's Realtime arm has no in-flight bound at all: it fills the 125 ms link buffer, and the link drops the excess. That is where its 0.172 s comes from, and it is not the engine's queue.

**The offline simulation's form** (a deliberate model change of every design, with a `GOLDEN_CAPTURE` re-baseline of every repair row):
- **cwnd_sim = B,** in payload datagrams. B is the cell's existing store cap (`pause_B`), a resource bound, so no new constant is added. The engine's cwnd is Copa's and is anchored at about BtlBw·RTprop; that is not modelled (Q22).
  - **Cells with a configured pause:** the link cells, B = 1 000; K-OV, B = 8.
  - **Cells with no configured pause:** RT, the call cell; the file cells; the E, M and K-I2/K-L10 cells. These run with the default `pause_B` = 2 048. In_flight there is at most λ·RTT plus the outstanding holes, about 5–30 datagrams in RT (50/s, 0.1 s), so spare ≥ 60 ≫ r ≤ 0.5. **The clamp cannot bind there,** and the rows stay bit-identical.
  - That is a prediction, checked before any run: the gauge-first step reports, per cell, `in_flight_max` and `spare_bind`.
  - **RT's PASS cannot change by accident:** the identity is tested (§5.2 item 9), not assumed.
- **in_flight:** payload datagrams sent and not yet acknowledged, or declared lost by a report. This is the engine's accounting at report granularity.
- **spare** = (B − in_flight)/in_flight, and +∞ at in_flight = 0, as in the engine.
- **The gate:** no payload datagram is staged while in_flight ≥ B. It applies to the designs that pause in the engine: the new model, ADR-0084's sender and today's Bulk. It does not apply to today's Realtime, which has the two arms below.
- **The clamp:** `owed += min(r, max(spare, 0))` per first send. At r = 0 nothing changes, so **repair-off rows stay bit-identical**.

**Where it binds.**
- **CL before an outage:** in_flight ≈ λ·RTT ≈ 110, so spare ≈ 8 ≫ r. Unchanged.
- **The CL-long drain and OV:** in_flight ≈ B, so spare ≈ 0 to 0.02 and r_eff falls to about 0–0.02.
- **Gauge `spare_bind`,** per cell and arm: the fraction of first sends at which spare < r.
  - **It must read ≈ 0 outside overload and drain windows:** CL and CL-long before their outage, RT, the file, E, M and K-I2/K-L10 cells, and CLw-long before its outage.
  - It binds in OV, and in the post-outage drain of CL-long and CLw-long. That window has no spare capacity, which is consistent with the engine read: the engine's clamp exists exactly to stop repair there.

**Measured** (step 1b, coordinator, 2026-11-26; in_flight counts every unreported datagram, first sends, copies and repairs; **cwnd_sim = the cell's pause B = 1 000**; an earlier write-up said 2 048, a typo since corrected):

| | T = 0.4 | T = ∞ | RS at T = ∞ | RF3 |
|---|---|---|---|---|
| `spare_bind`, CL-long, RL (share of all first sends) | 0.12 | 0.67 | 0.77 | 0.97 |

- **Elsewhere:** about 0 in CL-long-v, Ec and RT.
- **In-flight in the post-outage drain peaks at 1 230–1 460, above B.** The store pause gates on outstanding seqs, not on datagrams in flight. Repairs, copies and unreported first sends sit above the seq count.

**The bind condition.**
- **At B = 1 000:** the clamp binds whenever `in_flight > B/(1 + r)`, about 900 at r = 0.107. That covers most of the drain, where in_flight is 1 230–1 460, so spare is negative and r_eff = 0 there.
- **Why the fraction rises with T:** it is measured over the whole run, and the drain takes a larger share of the run as T grows. At T = 0.4 the intake rule keeps only λ·(T − R) ≈ 3 850 units of backlog, against about 15 000 at T = ∞.
- **At cwnd_sim = 2 048** the threshold is about 1 850, above the drain's peak. So the clamp would not bind in CL-long at all.

**Predictions for CL-long with the clamp on, RL, at both values** (from the drain arithmetic, written before step 2 has data; both will run).

- **The arithmetic.** Recovery after the outage is the backlog over the drain headroom `h = μ − λ`, with μ the first-send capacity `C/(1/(1 − ε) + r_eff)` and λ = 10 000. The backlog is the same in every mode at a given T.
  - **Repair off:** μ = 12 124, h ≈ 2 120/s.
  - **RL:** r falls to ≈ 0.088 once the queue raises srtt (registration §2.6), so μ ≈ 11 230 and h ≈ 1 230/s. That predicts recovery 1.7× repair-off, against ADR-0084's measured 4.8 → 8.6 s (1.79×), which checks it.
  - **Clamp on at B = 1 000:** r_eff = 0 while in_flight > 900, which is most of the drain. So h ≈ 2 120/s, the repair-off value, except where in_flight dips below 900 early and late in the drain.
  - **Clamp on at 2 048:** no bind in the drain, so h is RL's.

| T | repair off | RL (stage 3e) | clamp on, B = 1 000 | clamp on, cwnd_sim = 2 048 |
|---|---|---|---|---|
| ∞, on time | 0.6500 | 0.4485 | 0.62–0.65 | RL ± A/A |
| ∞, recovery | (stage 3e repair-off value) | ≈ 1.7× repair-off | 1.0–1.1× repair-off | RL ± A/A |
| 2, on time | 0.6531 | 0.4586 | 0.62–0.65 | RL ± A/A |
| 2, recovery | | ≈ 1.7× repair-off | 1.0–1.1× repair-off | RL ± A/A |
| 0.4 | | | RL within the A/A floor; recovery within the 0.1 s resolution | the same |

- **Why the B = 1 000 on-time share sits slightly below repair-off.** Outside the drain the repair still runs at r, which costs nothing with headroom. Inside the drain, the dips below 900 let a little repair through.
- **At T = 0.4** the backlog is short, so neither value moves the reading.
- **Every clamp-on value must lie between repair-off and RL.** A value outside that interval is a finding. **The 2 048 rows must equal RL within the A/A floor,** with `spare_bind` ≈ 0 in CL-long.

**cwnd_sim = B is a modelling choice.** The engine's cwnd is BBR's under quinn by default, and the anchor of paper §8.3 holds it at about BtlBw·RTprop or more, so the bind fraction depends on that choice.
- **The conclusion** "the clamp binds in overload and drain windows, not elsewhere" holds for:

  ```text
     (1 + r)·in_flight_steady   <   cwnd   <   (1 + r)·in_flight_drain_peak
  ```

  - in_flight_steady is λ·RTT plus the outstanding holes, about 110–150 in CL before its outage.
  - in_flight_drain_peak is 1 230–1 460.
  - So the conclusion holds for **cwnd roughly between 200 and 1 400 datagrams** in CL-long, and B = 1 000 is inside the range.
- **Above it** (2 048, for example) the drain never binds, so the clamp buys nothing in CL-long but still binds in OV, where in_flight sits at the cap.
- **Near or below the BDP** (about 125–250 at 12 500/s and 10 ms RTprop), the clamp also binds in CL's steady state at 80 % load, which changes the call and CL rows.
  - If the engine read finds its cwnd there, the "≈ 0 outside overload and drain" claim fails.
  - The clamp model must then take the engine's cwnd law, and not B.
- **The gauge-first step reports in_flight quantiles per cell,** so this range can be checked against any cwnd without a rerun.
- **The CL-long RL rows change** at B = 1 000. They are re-baselined, not inherited.
- **Every repair-on row re-runs under the clamp, DECIDE included,** for every design and every cell. The DECIDE row is CL-long under RL. Its stage 3e reading (UNDETERMINED with repair, PASS with repair off) is void for the repair modes until the re-run. Repair-off rows are bit-identical by arithmetic, and are checked, not assumed.

**Today's Realtime: two arms, both run and reported (Fairness rule 4; Q30 settled by the engine read).**

1. **As stored:** first sends go straight into the link's 125 ms buffer, which tail-drops. It is kept for continuity with stage 3e, and it flatters the engine.
2. **Engine queue (new):**
   - **The queue:** a front FIFO of 4 MiB in symbols, so 8 192 symbols of 512 B, with every payload datagram counted as one symbol.
   - **Eviction:** when full, the **oldest** queued datagram is evicted, silently.
   - **No deadline.**
   - **The drain:** at the link rate, so BBR's pacing is modelled as a drain at C and the link buffer stays about empty.
   - **The same queue** takes first sends, copies and repairs.
   - **in_flight** for the clamp counts datagrams handed to the queue and not yet acknowledged, so under overload spare → 0 and r_eff → 0.
     - This assumes the engine counts in-flight at its own send, ahead of quinn's queue. That is not yet read, so it is flagged for the read-only engine check.
   - **The residence time under a sustained overload** is `Q_f/λ_wire`, the queue over its arrival rate, because the head leaves by service or by eviction.

**The predictions for both arms are in §4.1 and §4.3.**

### 3.4 What the clamp nets under saturation, from the measured mechanism

**Measured in OV under RL** (stored runs plus count-only gauges, `toy-stage3e` `fd77697a`; 120 000 units):

| design | repairs sent | repairs dropped by the link queue | units decoded | of them, queue-dropped first sends | redundant repairs | first sends dropped |
|---|---|---|---|---|---|---|
| today's Realtime, δ = 50 | 10 507 | 10 077 (96 %) | 138 | 0 | — | 19 187 by the link queue, of 29 263 queue drops |
| new model, T = 0.4 | 8 331 (8.0 % of link sends) | 0 | 2 821 (99.8 % of 2 826 lost first sends) | — | 5 254 | 24 853 at the intake (dequeue rule) |

- **Today's sender:** its repair is spent on its own queue. Its share is the link buffer passing first sends, `(120 000 − 19 187)·(1 − ε)/120 000 ≈ 0.815`, against 0.8165 measured. It is not a decode effect: the first draft's inference is refuted.
- **The new model:** its repair works, but under saturation every repair slot is a first send not made.

**The net of the clamp** (r_eff → 0 under saturation), per first send f:
- it gains r·f first sends, each delivered with probability 1 − ε;
- it loses the ε·P_dec·f units the repair decoded.

```text
   Δshare  =  (f/N) · ( r·(1 − ε)  −  ε·P_dec )
```

- **Inputs:** r = 8 331/f, with f ≈ 95 800 first sends, so r ≈ 0.087. ε ≈ 2 826/f ≈ 0.0295. P_dec = 0.998.
- **Result:** Δshare = 0.798·(0.0844 − 0.0294) = **+0.044**.
- **Check against the counts:** +8 331·0.97 − 2 821 = +5 260 units, which equals the 5 254 redundant repairs to within the loss on the freed slots.

**Applied to the 2×2 of §4.1:**
- **Wait limit off, clamp on:** 0.7929 + 0.044 = **0.837**, on time the same, p50 unchanged at 0.390 s. The units are still unprotected at T − R, so the lost ε stays lost.
- **Wait limit on, clamp on:** the units are young, so the lost ε is recovered by resend, costing ρ = ε/(1 − ε) ≈ 0.030 of link sends instead of r = 0.087. The steady share is C/((1 + ρ)·λ) = **0.808**, on time 0.80, p50 ≈ 0.10 s. That is +0.038 against the wait limit alone (0.770), with no flush.
- **Today's Realtime as stored:** the clamp removes the repairs its link queue was dropping, so its share stays ≈ 0.81. The engine-queue arm is in §4.1.

**Revised prediction rows:** clamp alone 0.837 / 0.837 / 0.39 s; Revision 4 with both parts 0.80–0.81 / 0.79–0.80 / 0.095–0.10 s.

## 4. Predictions (derived, written before any run)

**Common numbers (OV).**
- C = 10 000/s, λ = 12 000/s, R ≈ 0.102 s, ô ≈ 0.093 s, and the forward queue plus owd ≈ 0.093 s.
- The collapse threshold K_c = (T − R)(T − R + ô) is 0.1165 at T = 0.4, 0.890 at T = 1 and 3.78 at T = 2.
- **Clamp off:** μ̂ = D̂ ≈ 10 000/(1.031 + 0.087) ≈ 8 950, so x ≈ 1.34. **Clamp on:** μ̂ ≈ 10 000/(1.031 + 0.01) ≈ 9 600, so x ≈ 1.25.
- **μ̂ becomes finite after 10 qualifying rounds,** about 1 s at srtt ≈ 0.1 s. The collapse then follows after `t_ov* = √(K_c/(δ·(x − 1)))`. Before it, the queue wait is capped at `c − K/(c + ô)`, which falls from T − R.

### 4.1 OV (post-data: these rows cannot confirm the law)

**The 2×2 at δ = 50, T = 0.4** (delivered / on time ≤ 0.4 s / delay p50):

| | clamp off | clamp on |
|---|---|---|
| **wait limit off** (Revision 3) | 0.7929 / 0.7928 / 0.390 s (stored) | 0.837 / 0.837 / 0.39 s (§3.4) |
| **wait limit on** | 0.770 / 0.770 / 0.095 s | 0.79–0.81 / 0.79–0.80 / 0.095–0.10 s |

How each cell is derived:
- **Clamp alone.** r_eff ≈ 0, so there is no displacement. Units are still sent unprotected at T − R, so first-send loss stays lost: `(C/λ)(1 − ε)` = 0.808, plus a flush of 0.298·9 700·0.97/120 000 = 0.024. That gives 0.832 from capacity, and 0.837 from the measured counts (§3.4); the counts are used.
- **Wait limit alone.** `μ̂·10 s/N` with no flush, so 0.767–0.772. The collapse comes 83 ms after μ̂ becomes finite.
- **Both.** Units are young and so protected at birth (0.098 + 0.093 < 0.4). Loss is recovered by resend, at ρ ≈ ε/(1 − ε), and a resend arrives by about 0.3 s. The share is C/((1 + r_eff + ρ)·λ), which is 0.808 at r_eff = 0 and about 0.79 if r_eff stays near 0.02.

**Against today's Realtime.**
- **The stored arm:** 0.8165 / 0.814 / 0.172 s. In the steady windows its share is 0.8085, level with Revision 4's 0.808.
- **The engine-queue arm** (with the clamp, r_eff ≈ 0):
  - The FIFO fills in 8 192/(12 000 − 10 000) ≈ 4.1 s. After that, survivors wait `8 192/12 000` ≈ 0.68 s, so p50 ≈ 0.65–0.70 s.
  - On time within 0.4 s holds only while the queue is below about 3 950 symbols, the first ≈ 2.0 s, so ≈ 0.20–0.25.
  - Whole-run delivered is the link's 10 s plus the queue's 0.82 s flush, times 1 − ε: ≈ 0.84–0.88.
  - In the steady windows the share is 0.808 and on time is 0.
- **Read by §3.1's dominance rule,** since the finite-T sweep is degenerate here:
  - against the stored arm, Revision 4 with both parts is equivalent in steady share and better in delay;
  - against the engine-queue arm, it is better on steady on-time share (0.80 against 0) and on delay.

**The δ and T map with the clamp on** (x − 1 = 0.25):

| δ | T | collapse after μ̂ is finite | delivered | on time ≤ 0.4 s | p50 |
|---|---|---|---|---|---|
| 50 | 0.4 / 1 / 2 | 0.10 s / 0.27 s / 0.55 s | ≈ 0.80 | ≈ 0.80 / 0.80 / 0.79 | ≈ 0.10 s |
| 0.5 | 0.4 | 0.97 s (the wait stays at the §13.2 cap of 0.30 s until then, so on time) | ≈ 0.80 | ≈ 0.80 | ≈ 0.10 s |
| 0.5 | 1 | 2.7 s (the wait peaks at ≈ 0.6 s) | ≈ 0.80 | ≈ 0.63 | ≈ 0.10 s |
| 0.5 | 2 | 5.5 s (the wait peaks at ≈ 1.1 s at ≈ 3.5 s) | ≈ 0.81 | ≈ 0.40 | ≈ 0.7 s |
| 0.005 | 0.4 / 2 | 9.7 s / 55 s (neither within the run) | Revision 3 with the clamp: 0.837 / 0.837 / 0.39 s at T = 0.4 | | |

- **Strict order (H = ∞) at δ = 50, T = 0.4,** re-derived:
  - Young units are protected, so the floor lags each lost seq until FEC or a resend fills it.
  - With repair clamped to about 0, the resends carry the loss: about 3 % × 9 600 ≈ 290/s, against the 2 000/s budget.
  - Each blocks the strict frontier for about one R, so about 29 holes are open at once. The frontier trails the oldest of them by 0.1–0.2 s.
  - Predicted: on time 0.72–0.79, p50 0.18–0.25 s. That is not §15.2's collapse, because the holes are filled, not given up a round trip late.
  - **Low confidence:** the second resend's margin is 9 ms, and §19 found ô undershooting a persistent queue.

### 4.2 CL-long, CL, CLw-long, RT, K-I2, K-L10

**The wait limit.** x ≤ 1 at every dequeue:
- before an outage, no round qualifies, so D̂ = +∞;
- the round that straddles an outage fails the pause clause;
- after it, D̂ reads the saturated link's delivered source rate, giving the margins of §3.2 (21 % or 9.8 %).

So K = 0 and the rows are **identical to whatever the clamp makes them.** That covers:
- **repair-off rows:** bit-identical to the stored ones, for example CL-long at T = 0.4, 94.14 % delivered with on-time recovery within 0.1 s (§18 amendment);
- **repair rows:** identical to the clamp-only re-baseline.

**The clamp.** It changes the repair rows only where in_flight nears B: the CL-long and CLw-long drains, and K-OV.

**Arms overloaded by their own repair or estimate:**
- **RF3** (r = 0.36, if the clamp is off) and **RE** change, by design.
- With the clamp on, RF3's r is capped in the drain, so x ≤ 1. Predicted identical to the clamp-only row.

### 4.3 The cells that can test the law (registered before any data)

**OV-end** (new): λ = 12 000/s for 0–6 s, then 8 000/s for 6–16 s, so 152 000 units; otherwise OV's settings, clamp on. It prices the bet.
- **Revision 3** carries a reserve out of the overload, and delivers it on time:
  - μ̂·(T − R) ≈ 2 860 units at T = 0.4;
  - at T = 2, the queue at 6 s, a wait of ≈ 0.25·6 = 1.5 s or ≈ 14 400 units, drained at the 1 600/s headroom, with every wait ≤ 1.5 s < T − R.
- **Revision 4 at T = 0.4:** δ = 50 and δ = 25 collapse 0.10 s and 0.14 s after μ̂ is finite. Both lose the 2 860-unit reserve, −0.019 on time against Revision 3. The arms are indistinguishable, which checks that the cost equals the reserve.
- **Revision 4 at T = 2, δ = 0.5 and δ = 0.25.** Neither collapses before the overload ends, at 5.5 s and 7.8 s after μ̂ is finite.
  - At 6 s, with t_ov ≈ 5 s, the effective margin is `1.898 − δ·0.25·25/1.991`: 0.33 s at δ = 0.5 and 1.11 s at δ = 0.25.
  - So the reserves are about 3 170 and 10 660 units, against Revision 3's 14 400. Delivered within T falls by 0.074 and 0.025.
  - **The shortfall against Revision 3's margin, 1.57 s against 0.79 s, is linear in δ.** That ratio of 2, read from the reserve at the overload's end, is the direct test of δ's seat. The time at which each cap falls below 0.4 s, ∝ δ^(−½), tests the t_ov² horizon (Q24).
  - On time within 0.4 s: Revision 4 gains only where its cap is below 0.307 s. That is from about 5.9 s at δ = 0.5, and never within the overload at δ = 0.25, so the gain is ≤ 0.01. This row tests the cost, not the gain.
- `collapse_t`, the cap trace and the reserve at 6 s are read directly.
- **Today's Realtime in OV-end:**
  - **The stored arm:** about 0.81 share and on time in the overload windows [3, 5.5] s, at p50 ≈ 0.17 s, and ≈ 0.97–0.99 in [9, 15] s.
  - **The engine-queue arm:**
    - In [3, 5.5] s it is on time on ≈ 0: the wait passes 0.395 s at ≈ 2.0 s.
    - At 6 s the queue is full at 8 192 symbols. It drains at 2 000/s and is on time again from ≈ 8.1 s, so [9, 15] s reads ≈ 0.97–0.99.
    - Whole run: delivered ≈ 0.97 (about 3 800 evicted between 4.1 and 6 s), on time ≈ 0.57.
  - **Revision 4 with the clamp (T = 0.4, δ = 50):** 0.808 / 0.80 in [3, 5.5] s and ≈ 0.99 in [9, 15] s, so it beats the engine-queue arm in the overload windows and equals it after.

**OV-crit** (new): λ = 9 600/s, the first-send capacity with the clamp; otherwise OV, 10 s. The knife edge.
- **Predicted:** `deq_early` ≤ 1 % of hand-overs, and Revision 4 equals Revision 3 within the A/A floor on all three readouts.
- **Above that,** the knife edge bites: the law returns to derivation.
- **Today's Realtime in OV-crit.** Unclamped, its wire load is 9 600·1.087 plus resends ≈ 10 700/s > C, overloaded by its own repair.
  - **The stored arm:** the link buffer stays full and drops about 6 %. On time ≈ 0.91–0.95, p50 ≈ 0.13 s.
  - **The engine-queue arm, with the clamp:**
    - **The loop.** The queue grows, in_flight rises, spare falls and r falls; the wire then drops below C, the queue drains, spare rises and r rises again. So the clamp holds the wire near C.
    - **Predicted:** p50 ≤ 0.1 s, on time ≈ 0.95–0.97.
    - **Low confidence:** this is a feedback loop that may oscillate. `spare_bind` and the queue-length trace are read.

**OV at δ = 0.5:** the δ = 0.5 rows of §4.1. Here T still matters, and the collapse instants are 0.55, 1.4 and 2.8 s.

**K-OV** (λ = 50/s, C = 40/s, L10 loss, owd 50 ms, B = 8, 3 000 units). It was bounded at 10 s by TIME and never run, so it needs a time-limit amendment: one seed is timed first, and the bound is set from it.
- **Inputs.** R ≈ 0.21 s and ô ≈ 0.15 s, so K_c = 0.19·0.34 = 0.0646. With the clamp on, μ̂ = 40·0.9/(1 − 0.1)·… = D̂ ≈ 36, so x ≈ 1.39. μ̂ becomes finite after about 2 s, at rounds of 0.2 s. The collapse then follows in 58 ms.
- **Revision 4 at T = 0.4:**
  - delay p50 ≈ 0.16 s: the 0.1 s pause queue, plus the 50 ms owd, plus up to one ack gap;
  - delivered ≈ 0.72, on time 0.66–0.72. A resend arrives near 0.36 s, at the edge.
- **Revision 3:** the registration's ≈ 0.72 on time at p50 ≈ 0.34 s.
- **Today's Realtime:**
  - **the stored arm:** ≤ 0.1 on time, because it fills the 1 s link queue;
  - **the engine-queue arm:** 8 192 symbols at 40/s is 205 s, longer than the 60 s run, so nothing is evicted. The wait grows at (50 − 40)/40 = 0.25 s per s, giving p50 ≈ 7 s and on time ≈ 0.03 (the first ≈ 1.6 s). Delivered is ≈ 0.9–0.99 once the 15 s drain after hand-over is inside `t_limit`.

**How the fresh cells are read (registered before any data).** This applies to OV-end, OV-crit, K-OV and OV at δ = 0.5.
- **Primary readouts:** the steady-window share delivered and the steady-window share on time within 0.4 s. They are computed over hand-over windows (0.5 s wide, §17.4) inside a registered steady interval:

  | cell | steady interval |
  |---|---|
  | OV | [3, 9] s |
  | OV-end | [3, 5.5] s (overload) and [9, 15] s (after) |
  | OV-crit | [2, 9] s |
  | K-OV | [10, 55] s |

- **Readouts only:** delay p50 from hand-over over every unit, and the whole-run delivered share. The whole-run gap is the end-of-run backlog (§3.4, the flush), which the steady windows exclude.
- **A collapsed lifetime sweep** (`floor_bind` ≈ 1 at every finite T) is pooled and read by dominance (§3.1).
- **The steady prediction is level, not a lead.**
  - Revision 4 with the clamp predicts 0.808 in OV's steady windows. Today's Realtime's stored steady share is 0.8085: `(C − its carried repairs)·(1 − ε)/λ`.
  - So the share reading is predicted **equivalent**. The delay p50 (≈ 0.10 s against the stored arm's 0.172 s, and the engine-queue arm's ≈ 0.68 s) is the readout where they differ. Against the engine-queue arm, the steady on-time share differs too (≈ 0.80 against ≈ 0).
  - Today's higher whole-run delivered share (0.8165) is its own end-of-run flush of the 125 ms link buffer. It is not a steady-state difference.

### 4.4 Two paths

- **μ̂ pools the paths:** D̂ = Σ D̂_p, and x = λ̂/μ̂.
- **A path in an outage** keeps its held D̂_p. That overstates the capacity, so x reads low: the safe side, at Revision 3.
- **A path whose ô exceeds T** also counts at full capacity, again the safe side.
- **The P2 cells** run below capacity, so they are predicted identical.

## 5. Risks, tests, the gauge-first step and the sizing run

### 5.1 Risks

- **The horizon step (Q24).** Every collapse time scales with √(t_h/t_ov). Nothing ships until the owner decides, and OV-end's δ against δ/2 rows read its consequence.
- **The knife edge at x ≈ 1, amplified by δ.**
  - K grows as δ·(x − 1)·t_ov². With μ̂ biased high it reads 0, the safe side. With μ̂ biased low by more than the margin, it collapses after `√(K_c/(δ·bias))`.
  - The engine prerequisite is the app-limited exclusion (Q26). OV-crit and the bias rows of §5.3 measure the edge.
- **The capacity estimate reading low (main risk).** See §3.2.
- **Oscillation.**
  - τ reads none of the quantities it moves. λ̂ is the application's rate. D̂ changes only in qualifying rounds, and the sender stays flow-limited after a collapse. r_eff and ε̂ do not depend on the intake.
  - A collapse leaves srtt and R unchanged, because the link queue is set by B.
  - Noise near x = 1 only resets t_ov, which moves τ toward T.
- **The store pause and the gate.** The rule runs only at a dequeue. Through an outage D̂ holds, and the round that straddles it does not qualify.
- **The floor law.** Units sent young are protected, so resends return under overload (§4.1, strict order). The commitment and L1 tests are unchanged.
- **The cost of the bet** when an overload ends, `μ̂·(T − R)` per episode at high δ. OV-end measures it.
- **The clamp changes every repair row.** Every stage 3e repair baseline must be re-run under the clamp before it is compared. Repair-off rows are untouched by arithmetic.

### 5.2 Tests (red first)

FORMULA-FIRST: the law, §2's derivation and §3.3's clamp go into the paper first (near §5.6, and §5.3's rate clamp), and **only after Q24 is answered.**

1. **`wait_limit` inert at T = ∞.** τ is +∞, never NaN, for δ ∈ {0.005, 0.5, 50, 10⁶}, x ∈ {0, 1, 1.3, 100}, t_ov ∈ {0, 10⁶} and a ∈ {0, 1}.
   - The source deny test forbids `isinf`, `isfinite` and any literal comparison of δ, T or x.
2. **The identity at headroom.** τ == T exactly for every x ≤ 1.
3. **Shape.**
   - Monotone in T, δ, x and t_ov.
   - **The expiry predicate is monotone in age:** for every K ≥ 0 and every a₁ < a₂, if a₁ expires then so does a₂. This test is red against the first draft's `K/(a + ô)` form.
   - ±2 % continuity at each δ preset and at T = 0.4, and continuity through x = 1 ± 10⁻⁹.
   - The collapse threshold equals K_c = (T − R)(T − R + ô) to 10⁻¹² for a grid of T and ô. `den_bind` = 0 wherever T > R.
4. **The units of μ̂, and no oracle.**
   - μ̂ is computed only from the sender's reports: a source deny test forbids reading the cell's link rate, `link_sv` or `p0` in the estimator.
   - In CL-long, RL, clamp off, in the drain: D̂ ≈ C/(1/(1 − ε) + r) within the quantisation noise of §3.2.
   - With resends forced to their budget, D̂ does not move. It is red against μ̂ taken as "first sends per second".
5. **The sample rule.** A round with a pause longer than R never qualifies. D̂ = +∞ until 10 rounds in a row have qualified, and D̂ > 0 always.
6. **CL-long identity with an execution witness.** S5, R0, RL and RS at T ∈ {0.4, 2, ∞}, clamp on, are trace-identical to the clamp-only rows, with `ov_frac` = 0 and `deq_early` = 0 in all 12 seeds.
   - Red against the instantaneous-rate μ̂, and against the sample rule without its pause clause.
7. **OV executes.** At δ = 50 and T = 0.4, `deq_early` > 0 and `floor_bind` > 0.9 after `collapse_t` + one round.
   - The intake wait of every first send is then no greater than the longest pause gap (absolute, from `deq_log`).
8. **The burst control.** CL with a planted 200-unit burst at δ = 50 gives `deq_early` = 0.
9. **The clamp.**
   - r_eff ≤ max(spare, 0) at every accrual.
   - At r = 0 the trace equals the unclamped trace.
   - No payload datagram is staged while in_flight ≥ B.
   - `spare_bind` = 0 in CL before the outage, and in RT, the file cells and E, M, K-I2 and K-L10.
   - The RT, file and call-cell rows are trace-identical with the clamp on and off.
   - In CL-long under RL at T ∈ {0.4, 2, ∞}, the clamp-on on-time share and recovery lie between the repair-off and RL rows (§3.3).
   - Both cwnd_sim = B = 1 000 and 2 048 run. Each run states its cwnd_sim, because the bind fraction depends on it. At 2 048, CL-long's `spare_bind` is ≈ 0 and its rows equal RL.
10. **Starvation and the unchanged absolutes.**
    - With τ < R, first sends per round are greater than 0.
    - `l1_viol` = 0 and the commitment violations are 0.
    - The T = ∞ rows equal full delivery in every cell.

### 5.3 The gauge-first step (before any run of the law)

The law is added as **readouts only**: λ̂, μ̂ = D̂ (from the sender's own reports, §3.2), t_ov, K and τ at every dequeue, plus the count `n_tau_lt_T` of dequeue ticks with τ < T. **No decision reads them.**
- Also read: D̂ against the oracle `C/(1/(1 − ε) + r)`, and `in_flight_max` and `spare_bind` for the clamp. The clamp is not yet active either.
- **What it runs on:** seed 0 of every stored stage 3e new-model configuration, clamp off, as stored. The traces must equal the stored digests, which shows the readouts are inert.
- **The bias rows:** μ̂·(1 − b), for b ∈ {0.02, 0.05, 0.10}, in CL-long's drain (S5, R0, RL; T ∈ {0.4, 2}).

**Predicted.**
- **`n_tau_lt_T` = 0 in every cell with headroom:** CL, CL-long, CLw-long, RT, K-I2, K-L10, CLc, the E and M cells, and the video cells.
  - **Exceptions with headroom:** RF3 and RE, overloaded by their own repair or estimate, and RL at b = 0.10 (margin 9.8 %). These are predicted non-zero and marked in advance.
- **Non-zero:** OV, OV-long, OV-long-v and K-OV.
- **Stop rule:** a non-zero count in any other headroom cell, or at b ≤ 0.05, sends the law back to derivation before any run of the decision.

### 5.4 Sizing run (reported only, no verdict, predictions as in §4)

**Cells and arms:**
- **OV, the 2×2:** wait limit on or off × clamp on or off; S5 and RL; T ∈ {0.4, 2, ∞}; δ ∈ {0.5, 50}. That is 24 configurations. OV is post-data and confirms nothing; it is the calibration of the 2×2.
- **Today's Realtime,** both arms (as stored, and engine queue), each with the clamp on and off, at δ = 50, in OV, OV-end and OV-crit: 12 configurations.
- **OV-end:** Revision 4 with the clamp, T = 0.4 at δ ∈ {50, 25}, and T = 2 at δ ∈ {0.5, 0.25}, plus Revision 3 with the clamp at both T: 6 configurations.
- **OV-crit:** Revision 3 and Revision 4, both with the clamp, at T = 0.4 and δ = 50: 2 configurations.
- **K-OV**, after its time-limit amendment, which must cover the engine-queue arm's 15 s drain: Revision 3 and Revision 4 with the clamp, plus both of today's Realtime arms, at T = 0.4: 4 configurations.

**Size:** 3 seeds each, about 50 configurations and 150 runs. At TIME's rates (7.7–34 s per run) that is under 15 min on 9 workers, plus K-OV's measured time.

**Readouts:**
- §4's three readouts;
- the gauges `deq_early`, `floor_bind`, `collapse_t`, `den_bind`, `ov_frac` and `spare_bind`, and the reserve at the end of an overload;
- the fraction of rounds with D̂ = +∞, and D̂ against the oracle;
- r_eff and the resend rate;
- `dec_units_qdrop` and the queue drops of repairs, per design, to confirm §3.4's accounting under the clamp;
- the Gott calibration: forecast persistence against realised persistence, per episode.

## 6. Owner questions (numbering continues from Q23)

- **Q24, the horizon step (answers Q12; open, blocks shipping).** δ prices a relative delay, as the paper defines it. The bar follows from U only once the throughput term is read over a horizon.
  - Requirements 1 and 4 force that horizon to be measured and independent of T, and the overload's age t_ov is the only such scale.
  - "Horizon = age" is Gott's median, cited but a choice. **No default is proposed.** The owner decides after OV-end's δ against δ/2 rows.
  - The first draft's raw 1/δ odds bar is withdrawn.
- **Q25, the forecast.** Gott's scale-free prior, or a declared horizon. **Default: Gott**, with its calibration gauged.
- **Q26, the capacity estimate in the engine.** The BtlBw sampler needs BBR's app-limited rule, a round-counted window and the pause clause of §3.2. **Default: prerequisites of the engine step.**
- **Q27, the clamp in the offline simulation.** cwnd_sim = B and the clamp for every design, and the send gate for the designs that pause in the engine (§3.3). **Default: yes**, as a deliberate model change with a re-baseline. It replaces the first draft's "register Q22 next": the clamp is the engine's law, so it is part of this revision.
- **Q28, a standing part of the intake** (Copa's 1/δ). **Default: no.** The store pause keeps the link busy.
- **Q29, the ledger verdict for a lifetime sweep that collapses under overload** (§3.1). **Proposed: "binds by design".**
- **Q30, settled by an engine read:** today's Realtime first sends bypass the send gate and wait in quinn's 4 MiB evict-oldest datagram queue (§3.3).
  - The offline simulation gains the arm "today's Realtime, engine queue". The stored arm is kept, and both are run and reported (Fairness rule 4).
  - **Still open:** whether the engine counts in-flight ahead of quinn's queue, which the clamp in that arm assumes (read-only check).
  - **Recorded debt:** the ρ-selected `tx_paused = reliable && …` (`net/mod.rs:2473`), for the law ledger.

## 7. Effect on the earlier sections

- **§13.2:** the rule becomes `a + R ≥ τ(u)`. Its paragraph "What cannot be fixed" is withdrawn. The young-first order it mentions stays rejected (§8 item c).
- **§5's overload row:** the intake collapses once the δ-priced bet pays; the dequeue no longer expires at T − R for ever.
- **§2.9, what δ sets,** gains a job: the intake under overload, through U. That is the seat the deleted D(δ) had.
- **The registration's §2.5 and §2.6:** the repair clamp of §3.3 joins the model, so "the rate law never pays under sustained overload" now meets the engine's own limit.
- **§17.10's open item "delay pinned near T − R":** answered, subject to Q24.
- **Not changed:** L1, L2, the protected floor, the brake, the wire format and the receiver.

## 8. The candidates, evaluated

All candidates use the dequeue form `expire the head u ⇔ a(u) + R ≥ τ ∧ a younger unit is waiting`, unless stated. They share the OV numbers of §4 (x ≈ 1.30, μ̂ ≈ 9 200/s, R ≈ 0.102 s, forward queue plus owd ≈ 0.093 s) and §3's λ̂ and μ̂, sample rule included.

### (a) τ scaled by the measured headroom

```text
   τ_a  =  T · min( 1 , μ̂/λ̂ )
```

| symbol | provenance |
|---|---|
| μ̂, λ̂ | measured, as in §3. The held capacity is required. With the current send rate in place of μ̂, an outage gives `T·0`, which is NaN at T = ∞ |
| min(1, ·) | keeps τ ≤ T. It is a clamp, gauged as `ov_frac` |

- **Limits.**
  - T = ∞: ∞ × a factor in (0, 1] is ∞, so it is inert. μ̂ > 0, and λ̂ = 0 gives μ̂/0 = ∞, so the factor is 1.
  - δ → 0 and δ → ∞: no change, because δ has no seat.
  - Zero headroom (x ≤ 1): τ = T, the identity.
  - x → ∞: τ → 0⁺. That is still ∞ at T = ∞.
- **Shape.**
  - Units: seconds.
  - τ is non-decreasing in T and non-increasing in x.
  - A standing queue proportional to T remains: hold = `T/x − R`.
- **OV, RL:**

  | T | hold | p50 | delivered | on time |
  |---|---|---|---|---|
  | 0.4 | 0.21 s | 0.30 s | 0.783 (a flush of 0.016) | 0.783 |
  | 0.6 | 0.36 s | 0.45 s | 0.795 | ≈ 0.12 |
  | 2 | 1.44 s | 1.53 s | — | ≈ 0.11 |

  So the cliff only moves from T ≈ 0.41 to T ≈ 0.52.
- **CL-long:** the identity, under the same condition as §4.2.
- **Risks.**
  - **Oscillation:** none. Its inputs are not moved by τ.
  - **Store pause:** as in §5.1.
  - **Floor law.** At T = 0.4 a unit sent at hold 0.21 s is protected by 3 ms (0.21 + 0.098 + 0.093 = 0.401 against 0.4, so it sits at the margin). Strict order would sit on §15.2's knife edge.
  - **Two paths:** as in §4.3.
- **Variants.**
  - Any power `(μ̂/λ̂)^k` is a tuned k.
  - A fluid forecast over a horizon proportional to T fails at T = ∞ (§1).
  - With a measured horizon and U's price it becomes §3's law.
- **Rejected; its forecast is kept.**

### (b) A priced form: hold while δ × the queue is below the unit's worth

```text
   expire the head u   ⇔   a(u) + R ≥ T   ∨   δ · μ̂ · a(u)  ≥  1          i.e.   τ_b  =  min( T ,  R + 1/(δ·μ̂) )
```

| symbol | provenance |
|---|---|
| μ̂ · a(u) | the units handed over during u's wait: the intake length in units |
| 1/δ | Copa's equilibrium standing queue in packets (paper §8.2, cited) |
| worth | one queued unit costs δ, from Copa's equilibrium δ·Q = 1. That adds no dial, but it makes the worth absolute: it has no tie to T |

- **Limits.**
  - **T = ∞:** τ_b = R + 1/(δ·μ̂) is finite, so it drops under overload. **Requirement 1 fails.**
  - δ → 0: τ_b → T.
  - δ → ∞: τ_b → R, so the hold is 0.
  - **Zero headroom, with μ̂ = +∞ (no evidence):** 1/(δ·∞) = 0, so τ_b = R. That drops everything older than the newest unit even at headroom. With the current send rate in place of μ̂, it drops at drain rate 11 750/s, after 1/(50·11 750) ≈ 2 µs. **Requirement 2 fails** either way.
- **OV:** p50 ≈ 0.093 s and delivered ≈ 0.767 at every T, **including T = ∞** (Revision 3 there: 1.000).
- **CL-long:** after the outage the backlog is dropped.
  - At T = 0.4 that is about 3 850 units, −1.9 points on time.
  - At T = 2 it is about 15 000 units, −7.5 points.
- **Risks.**
  - **Oscillation:** none.
  - **Store pause:** every release after a pause drops the backlog.
  - **Floor law:** units sent young are protected (§4.1).
  - **Two paths:** pooled μ̂.
- **Rejected as a cap.** What survives is δ as the price of a bet whose stake is set by T and whose odds come from the forecast (§2). Worth is then one unit of share, and δ is the exchange rate.

### (c) Newest-first service within the lifetime

```text
   at the dequeue send   u*  =  argmin { a(u) : u in the intake ,  a(u) + R < T } ;     older units wait, and expire by §13.2
```

| symbol | provenance |
|---|---|
| a(u), R, T | as in §3 |
| argmin over ages | a service order, not a law. With one unit waiting it is FIFO |

- **Limits.**
  - **T = ∞:** under any backlog the order is newest-first for ever. It reduces to FIFO only through a selector, which is the mode bit §13.2 refused. **Requirement 1 fails**, because a T = ∞ byte stream is reordered.
  - δ: no seat.
  - Zero headroom: newest-first.
- **OV:**
  - p50 ≈ 0.093 s and delivered ≈ 0.767 in steady state.
  - At the end the old backlog still under T − R is served, so there is a Revision-3-like flush: ≈ 0.79 at T = 0.4.
  - The flushed units are late at T ≥ 0.6.
- **CL-long fails requirement 2.**
  - After the outage the surplus, about 1 750–2 500/s, serves the backlog from its newest end, while fresh hand-overs go first.
  - The oldest backlog units then wait `b/h` ≫ T − R instead of `b/μ̂` ≤ T − R.
  - Most of the λ·(T − R) ≈ 3 900 units FIFO delivers on time expire. That is −1.5 to −2 points on time, against leads of 1.3–2.7 points.
- **Order.**
  - `emit` assigns the seq at the dequeue, so the wire stays in seq order. **H and the floor cannot see the reordering.**
  - The application receives units out of hand-over order, which the transport can neither hold nor count.
  - A strict-order consumer (H = ∞) gets seq order, which is no longer its own order.
  - Fixing it needs an application-order field on the wire, which breaks requirement 5.
- **Risks.**
  - **Oscillation:** none.
  - **Store pause:** as in §5.1.
  - **Floor law:** units sent young are protected.
  - **Two paths:** unchanged.
- **Rejected.**


### (G) The recommended law: a bet on the overload persisting, priced in U (§2, §3)

- **Formula, symbols, floor and reading:** §3.1.
- **μ̂:** §3.2.
- **The clamp it ships with:** §3.3.
- **Predictions:** §4.
- **Risks:** §5.1.

It meets requirements 1 to 3 and 5:
- **requirement 1,** by arithmetic;
- **requirement 2,** by identity where λ̂ ≤ μ̂, with CL-long's drain at a 9.8–21 % margin;
- **requirement 3,** with no branch and one gauged `(·)⁺`;
- **requirement 5,** sender-only.

**Requirement 4 is met except for one step.** "The throughput term is read over the overload's age" (Q24) is the open step, and it blocks shipping.

## 9. Sizing results (reported only, 2026-11-26)

**Source.** Branch `toy-stage3e` at `d605afa2`: `tools/toy/results-stage3e.md`, the step 2 sizing run and items 3–8. 3 seeds, no verdict. The build sits behind config fields that default off, and with them off it reproduces the stage 3e identity sample. Readouts below are delivered / on time within 0.4 s / delay p50.

### 9.1 Predictions met and missed

**CL-long, clamp on, RL (§3.3; registered before the run):**

| T | repair off | RL, clamp off | clamp on, B = 1 000 | clamp on, 2 048 |
|---|---|---|---|---|
| 0.4 | 0.9406 / 0.9406 / recovery 0 | 0.9392 / 0.9392 / 0 | 0.9399 / 0.9399 / 0 | = clamp off |
| 2 | 0.9993 / 0.655 / 5.6 s | 0.9990 / 0.463 / 9.27 s | 0.9990 / 0.638 / 5.87 s | = clamp off |
| ∞ | 1.000 / 0.652 / 5.6 s | 1.000 / 0.453 / 9.47 s | 1.000 / 0.633 / 6.00 s | = clamp off |

- **Met:**
  - the clamp-on rows lie between repair-off and RL;
  - on time 0.633–0.638, inside the predicted 0.62–0.65;
  - recovery 1.05× and 1.07× repair-off, inside the predicted 1.0–1.1×;
  - at 2 048 the clamp never binds, and the rows equal RL;
  - T = 0.4 shows no change;
  - the wait limit is inert in CL-long (0 ticks with τ < T).
- **Missed:** the §3.3 version before the B correction had predicted 1.15–1.25× and on time 0.58–0.61. It was superseded before the data.

**OV, the 2×2 at T = 0.4, δ = 50, RL:**

| | measured | predicted |
|---|---|---|
| wait limit off, clamp off | 0.793 / 0.793 / 0.390 s | stored 0.7929 |
| wait limit off, clamp on | 0.833 / 0.833 / 0.390 s | 0.837 / 0.837 / 0.39 s, met |
| wait limit on, clamp off | 0.756 / 0.756 / 0.105 s | 0.770 / 0.770 / 0.095 s, **missed by −0.014** |
| both | 0.809 / 0.809 / 0.094 s; steady window 0.803 / 0.803 | 0.79–0.81 / 0.79–0.80 / 0.095–0.10 s, met |

- **The cause of the miss, inferred and not yet gauged.** The prediction for the wait limit alone took ρ ≈ 0. But the units it sends are young, so they are protected and get resent. Those resends add on top of the unclamped repair: `C/((1 + r + ρ)·λ)` = 10 000/(1.087 + 0.031)/12 000 ≈ 0.745, plus the start-up, which gives 0.756. The arithmetic matches.
- **Other OV rows:**
  - T = 2, δ = 50: 0.809 / 0.808 / 0.094 s. Met.
  - δ = 0.5 at T = 0.4: 0.809 / 0.809 / 0.094 s. Met.
  - δ = 0.5 at T = 2: 0.809 / 0.439 / 0.512 s, against 0.81 / 0.40 / 0.7 s. The delay is lower than predicted, the same direction as the OV-end miss below.
  - T = ∞: inert. Met.
- `collapse_t`: 1.34–1.41 s at T = 0.4 (δ = 50), 1.76 s at T = 2 (δ = 50), and 6.0 s at T = 2 (δ = 0.5).

**OV-end:**
- **T = 0.4:**
  - Revision 3 with the clamp: 0.929 / 0.929 / 0.156 s.
  - Revision 4 at δ = 50 and at δ = 25: 0.911 / 0.911 / 0.028 s, indistinguishable, as predicted.
  - The cost is 0.018, against a predicted 0.019. Met.
- **T = 2, δ = 0.25:** 1.000 / 0.310 / 0.697 s, against Revision 3's 1.000 / 0.308 / 0.701 s. The predicted gain of at most 0.01 holds. Met.
- **T = 2, δ = 0.5: missed.**
  - Measured: 0.956 / 0.522 / 0.365 s. In the [9, 15] s window on time is 0.999, against Revision 3's 0.426.
  - Predicted: a loss of 0.074 delivered and a gain of at most 0.01 on time. Measured: a loss of 0.044 and **a gain of +0.21**.
  - The cap cleared the backlog before the overload ended: there was no `collapse_t`, and τ < T on 50 030 ticks.
- **A δ sweep at T = 2 is smooth and monotone,** with no step at 0.5. The predicted "gain ≤ 0.01" holds only up to δ ≈ 0.3.

**OV-crit:**
- Revision 3 and Revision 4 with the clamp are identical: 1.000 / 1.000 / 0.093 s, with 0 ticks of τ < T. Met.
- Today's Realtime:
  - stored arm, unclamped: 0.999 / 0.999 / 0.131 s, higher than the predicted 0.91–0.95;
  - with the clamp, both arms: 0.999 / 0.999 / 0.091 s.

**K-OV (B = 8): missed for both revisions.**
- Revision 3: 0.539 / 0.539 / 0.307 s.
- Revision 4: 0.540 / 0.539 / 0.239 s.
- Predicted 0.72 delivered and 0.66–0.72 on time.
- **Repair is not the cause.** The clamp cut repairs from 503 to 20, and delivered returned to the repair-off value.
- **Superseded by §10.1:** the measured cause is the floor repeat, taking 25 % of the link. The inference that follows is withdrawn.
- **The miss is in the base arithmetic** `(C/λ)(1 − ε)`, which assumes the link is saturated. 0.54·50 = 27 units/s delivered, against 36 available. The inference is that the 8-seq store pause, with holes held in the outstanding count across an RTT of about 0.2 s, underfills the 40/s link. That is a B-sizing question for the cell, not a Revision 4 one. It is unconfirmed; `link_util_w` is the gauge to read.
- **Today's Realtime in K-OV:** the stored arm reads 0.740 / 0.007 / 1.52 s, and the ≤ 0.1 on-time prediction is met. The engine-queue arm reads 0.917 / 0.007 / 10.3 s: delivered met, on time near the predicted 0.03, p50 higher than the predicted ≈ 7 s.

**Today's Realtime, other cells (clamp on, B = 1 000):**
- **OV, stored arm:** 0.817 / 0.815 / 0.171 s; steady window 0.808. Met.
- **OV, engine-queue arm:** 0.873 / 0.160 / 0.724 s; steady window 0.815 / 0.
  - Delivered is inside the predicted range. On time (predicted 0.20–0.25) and p50 (predicted 0.65–0.70 s) are slightly outside.
- **OV-end, stored arm:** 0.916 overall, 0.808 in the overload window and 1.000 after.
- **OV-end, engine-queue arm:** 0.955 / 0.529 / 0.355 s; the overload window reads 0.837 / 0 and the window after 0.997 / 0.997.
  - On time 0 in the overload window: met. The share there (0.837 against a predicted 0.808) was missed.
- **The engine-queue arm with the clamp off is not run.** The engine has the clamp, so that arm has no engine counterpart (coordinator's amendment).
- **Also not run:** the strict-order (H = ∞) row of §4.1.

### 9.2 What the OV-end miss implies for Q24

The OV-end prediction and Q24's horizon step rest on the same arithmetic, `K = δ·(x − 1)·t_ov²`, with x and the onset of t_ov taken from §4's estimates.
- The miss: the cap fell below the on-time line well before predicted. Equivalently, the "≤ 0.01" boundary sat at δ ≈ 0.3 instead of above 0.5.
- That means the effective K was about 1.7 times the estimate at the same δ. The cause is not identified. Candidates:
  - x read higher than 1.25, for example D̂ under-reading by ε under unprotected sends (§3.2);
  - μ̂ became finite earlier than the assumed ≈ 1 s;
  - a different exponent on t_ov.
- **So the sizing run supports the law's shape** (continuous, monotone in δ, no step at a preset, inert where it should be) **but not its scale.**
- Q24 asks whether "horizon = the overload's age", that is, the t_ov² term, is right. A factor of about 1.7 in K that nobody has explained cannot be counted as evidence for it. It could equally come from the inputs or from the exponent.
- **Q24 therefore stays open, with its evidence status: shape confirmed, scale unexplained.**
- **The next step, registered before any rerun.** From the stored OV-end δ-sweep rows, fit the logged τ, K, x and t_ov per tick against `δ·(x − 1)·t_ov^k`. Read k and the input bias separately. Only a fit with k = 2 and an identified input bias would restore the prediction's standing.

### 9.3 Amendments to §3.3 (dated 2026-11-26)

1. **The send gate as written deadlocks after an outage.** "No payload staged while in_flight ≥ B" never reopens. Datagrams lost in the outage are never reported, so they stay counted in flight.
   - The frozen build uses **the engine's in-flight expiry** (`scheduler/path.rs:1169–1184`): an unreported datagram leaves in_flight after max(4·SRTT, 250 ms).
   - That is the engine's existing rule, not a new constant. Its 250 ms floor keeps whatever ledger standing it has in the engine.
   - The sizing run itself did not build the gate; the store pause on outstanding seqs gated alone.
2. **The clamp on each taper grant** (`fec_rate.rs:729`) has nothing to apply to in the offline simulation, which has no taper stage. Only the cadenced accrual is clamped. The engine's taper clamp is recorded as not modelled.

### 9.4 Dominance under overload against today's Realtime, engine-queue arm

The comparison uses the registered rule (§3.1, §4.3), in OV's steady window, Revision 4 with the clamp against the engine-queue arm with the clamp:

| readout | Revision 4 minus the engine-queue arm |
|---|---|
| on time within 0.4 s | +0.65 |
| delay p50 | −0.63 s |
| delivered | −0.012, against a bar of 0.009 |

- **As registered, this reads "not dominated": it is a trade, not a win.** Revision 4 gives up 1.2 points of steady delivered share, beyond the bar, for 0.65 of on-time share and 0.63 s of delay.
- The delivered deficit matches the engine-queue arm's steady share of 0.815 against Revision 4's 0.803.
- **The likely source of the 1.2 points** is the young units' resends plus residual repair (§9.1, OV). That is an inference and is not gauged here.
- **Against the stored arm** the steady delivered share is 0.803 against 0.808 (−0.005, inside the bar), and the delay is better.

## 10. Addendum: the floor repeat says only what the receiver may not know (2026-11-26; derivation, no runs)

### 10.1 The measured cause in K-OV

Stored rows, new model at T = 0.4, repair off, measured by the coordinator:
- **603 standalone floor datagrams in 60 s,** one per firing of the blocker timer. The timer fires every 100 ms, the sweep period `clamp(2·srtt, 25 ms, 100 ms)`, whose cap binds under a 200 ms RTT (Q17).
- **That is 25 % of the link's 2 400 slots** at 40/s.
- **The rest:** 3 resends, 0 repairs and 2 duplicates.
- **First sends:** about 1 794, delivered at 90 %, which gives the 0.54 delivered.

**So the floor repeat holds the new model at 0.54 against 0.72 carryable.** Repair and the sweep's resends do not. This replaces §9.1's inferred K-OV cause ("the 8-seq store pause underfills the link"), which is withdrawn.

**Why it fires.**
- The offline simulation's `on_blocker` calls `floor_repeat`. That sends F_ann whenever `F_ann > A_known` (`toy2.py`, `floor_repeat`; §17.3's "each fire also … repeats it while F_ann > A_known").
- Under overload at T = 0.4 the units are unprotected at birth (§15.3), so F_ann sits at the send frontier.
- A_known is the lowest seq not yet acknowledged, which includes one RTT of data still in flight. So `F_ann > A_known` holds at every fire, even when no hole lies below F.

### 10.2 When a standalone floor adds information

- **The floor already rides on every data datagram** (§15.3, header carrier Q15(a); `carry_floor`). A datagram sent at time t carries `F_ann(t)`.
- **The receiver uses the floor for one thing only:** to pass a hole below it (L6; §15.3).
- **So a standalone floor tells the receiver something new only if two things hold:**
  - the receiver may hold a hole at some seq s < F_ann;
  - and the sender has no evidence that any datagram carrying a floor above s has arrived.
- **Both are already measured** (§13.1):
  - the hole is "evidence of loss": a later datagram arrived, or s is overdue by R;
  - the arrival is the echoed largest send ordinal the receiver has received (§10.3 says why an ordinal and not a stamp).

### 10.3 The repeat law

```text
   at each repeat instant (the sweep or blocker fire, unchanged):
      send the floor   ⇔   ∃ s ∈ [A_known, F_ann) :   s unresolved   ∧   loss_ev(s, now)   ∧   rx_ord  <  carry_ord(s)
      carry_ord(s)     =   the send ordinal of the first datagram (data, copy, repair or floor) that carried a floor value > s     (+∞ if none yet)
      loss_ev(s, now)  ⇔   ord(last send of s) < rx_ord        (knowledge: a datagram sent later has arrived)
                        ∨   now ≥ t_newest_send + R             (silence: nothing sent has been followed by a report for R)
```

| symbol | provenance |
|---|---|
| F_ann, A_known, "unresolved" | sender state (§15.3, ADR-0084) |
| send ordinal | sender state: one counter per datagram sent, the offline simulation's `ps_ctr`. In the engine it is the QUIC packet number |
| rx_ord | measured: the largest send ordinal the receiver has received, echoed in its report. It is RFC 9002's "largest acknowledged" (§13.1), used in place of the send stamp τ_rx. In the engine it already comes with QUIC's acks; whether raptorpath's own report carries it is Q14 |
| carry_ord(s) | sender state: the floor is a running maximum, so carry_ord is non-decreasing in s. It is kept as a monotone list of (value, first carrying ordinal), pruned below A_known |
| t_newest_send, R | sender state, and the ack timeout of §13 |
| the repeat clock | unchanged: the sweep or blocker period. Its cap is Q17 and is not touched here |

**Why ordinals, not send stamps** (advisor review).
- The work-conserving source stages a whole burst at one instant. With stamps, an earlier member of the burst that carried a lower floor would count as "the carrier arrived".
- In the last burst before a pause, or at the end of a run, an early member can arrive while the later members are lost and nothing follows. The repeat would then be suppressed for ever, and the run would not finish. That is §18's S5v gap, "a hole sent in the same instant as the newest arrival".
- Ordinals are strictly ordered, so `rx_ord ≥ carry_ord(s)` holds exactly when the carrier itself, or a datagram sent after it, has arrived.
- **The ties go the conservative way:** any doubt keeps the repeat.

**Why the silence branch reads the newest send, not s** (§13.1's timeout reads s).
- §19 found R only about a tick above srtt. With a per-seq timeout, every in-flight datagram whose rtt exceeds R by queue jitter would become "evidenced" and would fire a repeat. Under flow that is many of them.
- The newest send is overdue only when the path has gone silent: an outage, a pause with nothing in reply, or a lost tail. Those are exactly the cases where no data can carry the floor.
- Under flow the newest send is always younger than R. So in-flight data that nobody has reported triggers nothing, which is the K-OV case.

**What the law is.**
- One predicate on sender state, with no rate, no dial and no constant. Nothing compares δ, T or ρ with anything, so there is no mode bit.
- **An efficient form.** carry_ord is non-decreasing in s, so it is enough to test the highest evidenced seq: `s* = max{ s < F_ann : s unresolved ∧ loss_ev(s, now) }`.
- **Scope.**
  - It holds under the header carrier only (Q15(a)).
  - Under the datagram carrier (Q15(b), arm S4b) every floor is standalone, and this law does not apply.
  - **Two paths are not predicted.** The standalone floor went on every live path (§17.7). A carried floor rides the one path its datagram takes. The P2 cells must be re-derived before any claim.
- **It supersedes:**
  - §15.3's liveness bullet (the sweep sends F every P while F > A_rx);
  - §17.3's bullet "each fire also … repeats it while F_ann > A_known".

**Shape against the sentence it implements** ("repeat the floor only when the receiver may not know it"):
- **A hole detected under flow** is known through a later arrival, which raises rx_ord past that datagram's ordinal.
  - If s was unprotected when that datagram was sent, the datagram carried F > s, so no repeat.
  - If the first carrier was lost and a later one arrived, rx_ord is at least the later ordinal, which is at least carry_ord(s). So again no repeat, correctly: the later one carried F > s too.
- **A hole that becomes unprotected after birth** (Revision 4's young units, after their resends fail) can repeat only in the gap between t_pass and the report of the next carrier, about one RTT.
- **After an outage, or with a lost tail,** nothing is sent or answered. The silence branch fires after R, and the floor repeats on the same clock as today.

### 10.4 Checks of the inertness premise, against the code

1. **Every datagram whose arrival can raise rx_ord carries the floor.** In `toy2.py`, `carry_floor` is called:
   - for first sends, in `emit`;
   - for copies, in `send_copy`'s `fin`;
   - for repairs, in `stage_repair`.

   Floor datagrams carry their own value. **Checked.**
2. **The guard `F_ann > lu` cannot be false while an unresolved s < F_ann exists.** lu is the lowest unresolved seq as of the last report, `min(M_known)` or `rhi_known + 1`. Any unresolved s satisfies s ≥ lu, so F_ann > s ≥ lu. **Checked.**

**Consequence.**
- A repeat is suppressed only when a datagram carrying a floor above every evidenced hole has arrived at the receiver. The receiver has then already passed those holes.
- So the instant at which each hole is passed is unchanged, and only floors that pass nothing new are removed.
- **What changes:**
  - the link slots those floors took, which is the gain;
  - the floor count;
  - and, through the freed slots, the trace of every link cell.
- **It is a model change of the new model, not an identity.** The new-model rows are re-baselined under it.
- **The readouts must not move beyond the A/A floor** where repeats were a negligible share of the link.
- **Today's designs are untouched.** ADR-0084's verdict floor keeps its own repeat, and today's Realtime sends no floor.

### 10.5 Predictions (written before any run) and the tests

**Repeat share of the link today.** At most one repeat per fire at period P = clamp(2·srtt, 25 ms, 100 ms), so the share is at most `1/(P·C)`:

| cell | P, C | share ≤ |
|---|---|---|
| K-OV | 0.1 s, 40/s | **25 %** (measured 603/2 400) |
| OV | 0.1 s, 10 000/s | 0.1 % |
| CL-long, CL | 25 ms, 12 500/s | 0.3 % |
| RT, the call cell | no link | 0 |

**K-OV, T = 0.4.**
- **Residual repeats, derived.**
  - **Revision 3:** units are unprotected at birth, so every known hole already has an arrived carrier. That leaves only the silence branch, which needs the newest send to be overdue by R while the store pause (B = 8) holds the sender. At 40/s with srtt ≈ 0.2 s the pause clears on every report, so silence is rare.
  - **Revision 4:** its young units are protected. Holes that become unprotected after a failed resend arrive at about 4/s × pc 0.1 ≈ 0.4/s, and each opens one window of about one RTT. At P = 0.1 s that is up to about 2 fires per hole.

  | | repeats predicted | `rep_fired_by_timeout` (registered) |
  |---|---|---|
  | Revision 3 | 0–30 in 60 s | 0–30 |
  | Revision 4 | 20–60 | ≤ 30 |

- **Delivered and on time.**
  - **Revision 3:** about 570–600 slots are freed, so first sends ≈ 2 360–2 390, delivered at 90 %. **Delivered and on time ≈ 0.70–0.72**, against `(C/λ)(1 − ε)` = 0.72. p50 is unchanged at about 0.31 s.
  - **Revision 4 with the clamp:** the same band. Its resends take ρ ≈ ε/(1 − ε) = 0.11, so `C/((1 + ρ)·λ)` ≈ 0.72. p50 is about 0.24 s.
- **If the timeout count exceeds its band,** R's honesty (§19) is the cause to read first.

**OV:** the floor count falls. delivered, on time and p50 stay within the A/A floor.

**CL-long:**
- During the outage nothing is sent or answered, so the silence branch repeats on every sweep, as today.
- After the outage, the first arrivals carry F, and the repeats stop.
- The hole-pass instants are unchanged, so recovery is the same within the 0.1 s resolution, and on time and delivered are within the A/A floor.

**CL, CLw-long, the K cells and the E cells:** within the A/A floor. The E cells' lost tail with nothing after it keeps its repeat by the silence branch.

**Tests (red first).**
1. **The receiver holds the floor at every suppressed repeat.** This is an absolute check on one clock in one run: whenever a repeat is suppressed, the receiver's own floor F_rx at that instant exceeds s*. Zero exceptions. It replaces the cross-run comparison of pass instants, which is ill-defined once traces diverge.
2. **A planted equal-stamp burst.** A burst staged at one instant: its first member arrives, the rest are lost, and nothing follows.
   - The repeat fires after R, the tail is passed, and the run finishes.
   - It is red against the stamp-based form (`τ_rx ≥ t_carry`), green with ordinals.
3. **Liveness.**
   - After any outage (CL-long, the K cells, E-I2), the receiver passes the post-outage holes within one repeat period plus one owd of the outage end.
   - In the E cells every run finishes (`finished`).
4. **Execution witnesses:**
   - `rep_suppressed` > 0 in K-OV and OV;
   - `rep_fired_by_timeout` > 0 through CL-long's outage window;
   - the floor share of link slots in K-OV is at most 3 %.

**Gauges:** `floor_rep` per second, `rep_suppressed`, `rep_fired_by_timeout`, `rep_fired_by_knowledge`, and the floor share of link slots.

### 10.6 Note on the engine-queue arm's steady share (§9.4)

The registered steady window [3, 9] s for today's Realtime, engine-queue arm, reads 0.815. **Second 3 of that window** falls while the 4 MiB queue is still filling (it fills at ≈ 4.1 s), and reads 0.850. **Seconds 4–9 read 0.809**, which is the link's carryable 0.808.

So the steady window as registered includes a filling transient, and the arm's true steady share is 0.809.
- Against that, Revision 4's 0.803 is −0.006, inside the 0.009 bar. The −0.012 of §9.4 is mostly the transient.
- **The dominance reading is not re-run here.** It stays as registered ("not dominated"). The transient is recorded so the next registration can start the window after the queue is full: from `fill time + 1 s`, computed from the arm's own queue-length gauge, not from a declared second.

### 10.7 Amendment: the repeat waits until the newest covering carrier is overdue (2026-11-26)

**Measured** (K-OV, Revision 4 with no gate): 94 of 95 repeats fired while a datagram carrying the covering floor was still in flight and not yet overdue, that is, before its send + R. §10.3's rule repeats as soon as the *first* carrier has not been reported. But a later carrier that is still in flight will tell the receiver the same thing.

**The law (replaces the predicate of §10.3; the ordinals are kept):**

```text
   send the floor   ⇔   ∃ s ∈ [A_known, F_ann) :   s unresolved   ∧   loss_ev(s, now)   ∧   rx_ord < carry_ord(s)   ∧   now  ≥  t_newest_carrier(s) + R
   t_newest_carrier(s)  =  the send instant of the newest DATA datagram (first send, copy or repair) that carried a floor value > s
                           (−∞ if none has; then the clause holds; standalone floors do not count, so silence repeats keep the clock P)
```

| symbol | provenance |
|---|---|
| R | the ack timeout already defined (§13; RFC 6298 §2 and RFC 9002 §6.2.1): the time after which an unacknowledged send is overdue. No new constant |
| t_newest_carrier(s) | sender state. It is the send instant of the newest data datagram whose carried floor exceeded s. Under flow it is the newest send, because the floor is a running maximum. **Standalone floors are excluded.** Counted as carriers, they would space silence repeats by R instead of P, which breaks "the same clock as today" wherever R > P (the K cells with the cap binding; cold start, R = 1 s). The waste measured in K-OV came from data carriers |

- **Why R, and not RFC 9002's 9/8 time threshold.** The 9/8 constant (RFC 9002 §6.1.2) is a reordering allowance for declaring a packet lost. Here the question is whether its report is overdue, which is R's job everywhere else in this design. It also adds no constant.
- **Under flow:** the newest carrier is always younger than R, so no repeat fires. That is the 94 suppressed in K-OV.
- **Silence** (an outage, or a lost tail): nothing is sent. After R the newest carrier is overdue, so the floor repeats on the same clock as today. **Liveness is kept.**
  - The clause also subsumes the silence branch of loss_ev, because the newest send is at least as new as the newest carrier. loss_ev keeps it for the case where nothing above s carried a floor.
  - With no carrier at all, t_newest_carrier is −∞ and the clause holds, so the floor is sent.
- **R's honesty (§19)** decides the residual. A carrier whose rtt exceeds R through queue jitter lets one repeat through: at most one per fire, and gauged as `rep_fired_carrier_overdue`.
- **Two paths (P2, 36 runs, Revision 3, measured with §10.3's rule):** every run finishes and the readouts are identical. The rule saves nothing there and breaks nothing. The amendment only removes repeats, never the silence case, so it is predicted the same there.
- **Predicted:**

  | cell | repeats | readouts |
  |---|---|---|
  | K-OV, Revision 4 | 95 → ≤ 10 in 60 s | +about 85 slots for first sends (§11.3) |
  | K-OV, Revision 3 | ≤ 10 | ≈ 0.715–0.72 |
  | OV, CL-long | fall further | within the A/A floor |

  CL-long's outage repeats are unchanged (silence).
- **Tests added:**
  - an absolute same-run check: every repeat fires at least R after the newest covering carrier was sent;
  - the planted lost-tail burst of §10.5 test 2 still finishes;
  - `rep_fired_by_timeout` > 0 through CL-long's outage.

## 11. Addendum: resend eligibility, and the gate the new model should use (2026-11-26; derivation, no runs)

### 11.1 The measured cause: resends of copies whose original can still arrive

**K-OV link slots per run** (measured; with the clamp and §10's rule, no gate):

| | first sends | resends | repairs | floors | delivered |
|---|---|---|---|---|---|
| Revision 4 | 2 077 | 188 (126 arrive twice: the original lands after the resend) | 46 | 95 | 0.644 |
| Revision 3 | 2 371 | 4 | — | — | 0.715 |

- **Under Revision 4 the units are young, so they are protected and resendable.** The engine-like blocker sweep resends the cumulative blocker after `max(last_send, last fire) + P`, with `P = clamp(2·srtt, 25 ms, 100 ms)`.
- Under K-OV's 200 ms RTT the 100 ms cap binds. **So P is below the round trip, and the sweep resends a seq whose original is still in flight.** That is Q17's defect ("sweep eligibility should be max(P, R)", §17.10), now measured as 126 wasted slots of 2 400.
- Revision 3 does not see it: its units are unprotected at birth, so they are never resent.

### 11.2 The law

"A timer may resend a seq only once its last send is overdue" (RACK's rule, RFC 8985 §6.2: a packet is lost only after the time threshold since its send; here the threshold is R, as in §13.1):

```text
   blocker deadline   =   max(  last_send(b) + max(P, R) ,   last_fire + P  )          b = A_known, the cumulative blocker
   P_reach(b)         =   max(P, R)                                                    (the same function feeds §17.1's trigger delay d(s) and the floor's protected())
```

| symbol | provenance |
|---|---|
| P | the engine's sweep period `clamp(2·srtt_pooled, 25 ms, 100 ms)` (`recovery_laws.rs::tail_sweep_timeout_us`). It is unchanged, and it stays the repeat clock for the floor |
| R | the ack timeout (§13). No new constant |
| last_send(b) | sender state |

**Report-driven resends are unchanged.** A report that lists s as missing carries knowledge that a later datagram arrived (§13.1's evidence). On one FIFO path the original is then lost, so the resend is never a duplicate. At N ≥ 2 the reorder window of §17.7 applies.

**Inert where resends are already late enough.**
- max(P, R) = P exactly when P ≥ R, that is, `clamp(2·srtt, 25 ms, 100 ms) ≥ srtt + max(4·rttvar, g) + ack_delay_max`.
- Below the cap that holds once srtt ≥ max(4·rttvar, g) + ack_delay_max, about 4–6 ms in the offline simulation.
- With the cap binding it holds only while srtt ≤ 100 ms − (R − srtt).
- **So the law is bit-identical wherever srtt stays below about 95 ms** and above a few ms. Gauge `elig_R_bind`: the fraction of blocker deadlines at which R > P.
- **In the engine** the same change also touches Bulk's resend timing. It is therefore its own guarded engine change, with off-Bulk stages (CLAUDE.md, `meas-guard-bulk-blind`). That is Q17's default.

### 11.3 Predictions (written before any run)

**K-OV, Revision 4 with the clamp and §10.7.**
- **P_reach also feeds `protected()`** (§17.1), so the new reach changes which seqs are resendable at all.
  - The intake wait is ≈ 0.239 − ô ≈ 0.09 s.
  - **Before**, the blocker's earliest resend was at 0.09 + P (0.1) + ô (0.15) = 0.34 < 0.4, so it was protected.
  - **After**, it is 0.09 + max(P, R) (≈ 0.21) + 0.15 ≈ 0.45 > 0.4, so it is **not protected**.
  - Non-blocker seqs already had d = srtt ≈ 0.2, so they were unprotected before too.
- **So, if the 188 measured resends were blocker-reach resends,** resends fall to a handful and the floor passes those holes at birth.
  - Registered band: **resends ≤ 20, duplicates ≤ 5.** The condition is checked from the stored trace's trigger field before the run is read.
- **Freed slots:** about 180 from resends and about 85 from floors.
- **The arithmetic:** first sends ≈ 2 077 + 265 ≈ 2 340, delivered at 90 %. Loss is no longer recovered by resend, and the clamp holds repair to about 0.
- **Predicted:**

  | | delivered | on time | p50 |
  |---|---|---|---|
  | Revision 4 | **0.70–0.71** | equal to delivered | ≈ 0.24 s |
  | Revision 3 | 0.715–0.72 | the same | unchanged |

  - **Revision 3 is unchanged by §11.2:** it never resends.
- **If the resends were mostly report-driven instead,** §11.2 does not touch them. Then the band is void, and the miss is read from the slot table before any further law.

**OV** (srtt ≈ 98 ms, P = 100 ms, R ≈ 102 ms):
- R exceeds P by about 2 ms, so `elig_R_bind` is ≈ 1 under overload and the sweep fires 2 ms later.
- Predicted within the A/A floor on every readout. Duplicates in OV are already rare, because the original's report arrives within srtt < R.

**CL-long:**
- Normal srtt is ≈ 11 ms, so P = 25 ms (the floor) > R ≈ 15 ms.
- In the drain, srtt ≈ B/C + RTprop ≈ 0.09 s, so P = 0.1 s (the cap). R ≈ 0.094 s only if rttvar ≈ 0.
  - At the outage end srtt steps from about 11 ms to about 90 ms, so 4·rttvar is briefly tens of ms, and R then exceeds the cap.
- **The registered prediction is therefore "within the A/A floor" on every readout.** Bit identity is claimed only if the witness reads 0.
- **The witness, `elig_R_bind`, is counted after the first RTT sample.** Before it, R is the 1.0 s seed against P ≤ 0.1 s in every cell, so the count would be non-zero by construction.

**Tests (red first):**
1. **No duplicate from the timer.** No timer-driven copy of s is staged before `last_send(s) + R`. This is absolute, from the trace.
2. **Identity where P ≥ R.** CL, CL-long and the call cells are trace-identical with and without §11.2, wherever `elig_R_bind` (counted after the first RTT sample) reads 0. Cells where it reads > 0 are compared within the A/A floor.
3. **K-OV executes.** `elig_R_bind` > 0, and the duplicates fall below 15.

### 11.4 The gate the new model should use

**Engine read** (coordinator, 2026-11-26):
- The engine's send gate on in-flight exists only when `reliable` (`net/mod.rs:2473`) and in generation mode.
- Its cap is `1.5 × Σ_p BtlBw_p·RTprop_p` (`RWM_INFL_BDP`, default 1.5; `sender_policy.rs:756–766`).
- At Realtime there is no gate.
- For K-OV the engine window would be about 12 datagrams, not the cell's B = 8.

**NO-MODE-SWITCH debt, recorded.** The gate is selected by `reliable`, a bit derived from ρ, so it is ρ-selected. It goes on the law ledger with `tx_paused` (§3.3), as engine sites to retire or bound with a test.

**What the new model's gate should use.** The new model has no ρ, so its gate cannot be selected by one. It applies at every T, as the store pause does. The default is the engine's existing law:

```text
   in_flight  <  W_gate ,      W_gate  =  1.5 · Σ_p BtlBw_p · RTprop_p          (RWM_INFL_BDP = 1.5, sender_policy.rs:756–766)
```

**Its provenance.**
- It is the engine's shipped window, with the same standing here as the spare clamp and the 250 ms in-flight expiry: the engine's law, carried as it is.
- **The 1.5 has no derivation in the paper.** It is recorded as ledger debt beside the ρ-selection, not adopted as derived. Shipping it under the three knobs needs a derivation (Q31).

**The link-busy check (the premise of §2 and Q28).** The gate must leave at least one report interval of drain in the link queue, or the link idles between reports.
- In OV the BDP is about 100 datagrams, and about 20 leave per 2 ms tick.
- At 1.5 × BDP the queue spare is 50 ≥ 20, so the link stays busy.
- At 1.05 × BDP it would be 5, so the link idles. D̂ then becomes gate-bound and reads low, which is §3.2's main risk.
- So the link-busy premise needs `(W/BDP − 1)·BDP ≥ C·g`, the drain in one report interval.

**The alternative under Q31:** paper §6.1's pooled-cap law, `(1 + q(δ))·Σ bw·RTprop` with q(δ) = (b(δ) + 1)/30.
- **For:** one bound with one provenance, shared with the store pause.
- **Against:** at δ ≥ 50, b(δ) is clamped at ½, so q = 0.05 and the window is 1.05 × BDP. That fails the link-busy check in OV and in the K cells, and B's knee is PINNED (F01).
- **Default: the engine's 1.5 × BDP,** with its debt recorded.

**Scope: the gate's cap only.**
- The repair clamp's spare (§3.3) reads the path's cwnd, which in the engine is the congestion window. The in-flight cap is `RWM_INFL_BDP`. They are two quantities unless an engine read shows them to be one.
- So the offline simulation keeps cwnd_sim for the clamp's spare (§3.3: B, and its 200–1 400 range in CL-long), and uses W_gate for the gate.
- Folding them together would put the clamp's cwnd at about 190 in CL-long, at the bottom edge of §3.3's range. The clamp would then bind in CL's steady state, and §9.1's met CL-long rows would be void.

**The offline simulation:**
- A cell's `pause_B` stays the seq bound.
- The datagram gate takes W_gate = 1.5 × D̂ × RTprop from the sender's measurements. It uses the engine's in-flight expiry of §9.3, max(4·SRTT, 250 ms), so it cannot deadlock.
- **K-OV:** W_gate ≈ 1.5 × 36/s × 0.1 s ≈ 5.4 datagrams on the propagation RTprop, below the cell's B = 8. So K-OV would be gate-bound.
  - The engine's 1.5 × BDP is about 12 on the coordinator's BDP. That implies RTprop ≈ 0.2 s, the queued RTT: a windowed minimum under a standing queue reads the queue (the RTprop limit recorded under Q18).
  - On the propagation RTprop of 0.1 s (2·owd) the engine's window would be about 6, which binds too.
  - Owner question **Q31:** whether the gate's window is the engine's 1.5 × BDP or the §6.1 law. **Default: the engine's 1.5 × BDP, with its debt recorded.** Either needs a derivation before it ships under the three knobs.
- **CL-long and OV:** W_gate ≈ 1.5 × 12 500 × 0.01 ≈ 190 and ≈ 1.5 × 10 000 × 0.01 ≈ 150 datagrams.
  - That is far below the in-flight levels of 880–1 460 measured with B = 1 000.
  - **Either window cuts the link cells' forward queue from about 88 ms to about 5 ms** (0.5 × BDP).
  - So §4's p50, R, ô and D̂ all move, and so do the readouts that depend on them.
  - **Not predicted here.** It needs its own registration before any run, which is the reason to decide Q31 first.

## 12. Confirmation registration (2026-11-26; written before any data of this part)

**Base.**
- The offline simulation on `toy-stage3e` at `8c743f0f`, the build that carries §3.3's clamp, §10.7 and §11.2 behind config fields.
- The sizing result it records: K-OV with §10.7 and §11.2 reads 0.716 for Revision 3 at p50 0.32 s, and 0.720 for Revision 4 with no gate at p50 0.166 s.
  - Revision 4 had 189 resends and 2 duplicates. The "≤ 20 resends" band of §11.3 was missed: the resends now come after R, and they recover real losses.
  - Every other cell was within the A/A floor, and P2 finished with identical readouts.
- **The cells below have not been read under any Revision 4 build,** except CL-long's new-model clamp rows (§12.4). This registration is written before any of their data.
- **Revised before any run** (2026-11-26, after the advisor's review of `70c976b2`):
  - the resend-eligibility fix goes on every design;
  - build B drops the send gate;
  - the scope is stated;
  - the video cells' delay is reported only;
  - comparisons use paired windows, and delay gets a bar;
  - CL-long's rows are labelled post-data;
  - the run time waits on a timing run.

**Scope, stated before data.**
- **Stage 3e's registered outcome for Revision 3 stands:** OV FAILS, and CL-long is UNDETERMINED under unclamped repair. §12 does not re-read it.
- **§12 is a new verdict,** for builds A and B, on its own cells, on one path.
- **Rows with unclamped repair are reported only.**

### 12.1 Builds and baselines

| code | build |
|---|---|
| **A** | Revision 3 (S5) + the repair clamp (§3.3, cwnd_sim = the cell's pause B) + the floor repeat of §10.3 with §10.7 + the resend eligibility of §11.2 (`elig = "rack"`) |
| **B** | A + the wait limit (§3.1, μ̂ = D̂ of §3.2). **No send gate.** |
| ADR-0084 at ρ ∈ {0.95, 0.98, 0.99, 0.995, 1} | with the clamp and `elig = "rack"` |
| today's Realtime, stored arm, at δ ∈ {0.5, 5, 50} plus the cell's δ | with the clamp and `elig = "rack"` |
| today's Realtime, engine-queue arm (§3.3), at the same δ | with the clamp and `elig = "rack"` |
| today's Bulk | with the clamp and `elig = "rack"` |

- **Shared machinery goes on every design.**
  - The repair clamp is the engine's, at every hint.
  - The resend eligibility of §11.2 is the sweep's timing, which every design's timer-driven resends use.
  - Without §11.2 on Bulk, the gate "S5 at T = ∞ ≡ Bulk" would fail by construction.
- **The floor-repeat rule (§10.3 with §10.7) applies to the new model only.**
  - It is part of the new model's floor law, the protected floor of §15.3.
  - ADR-0084's verdict floors are its own design, and they keep ADR-0084's repeat unchanged.
  - Today's Realtime sends no floor. Bulk sends none, because it never gives up.
- **No design has a send gate in §12.** With the gate, CL-long's repair-on rows would differ from A, so the "B ≡ A in headroom cells" stop would fire. Nor has the gate ever run together with §10.7 and §11.2. The gate (the §11.4 window, Q31) gets its own registration later.
- **Repair mode:** RL. At δ = 0.005, r = 0 exactly, so RL is the repair-off row by arithmetic and the clamp is inert.
- **The new builds sweep T as in registration §13.2:**
  - CL, CL-long, CLw-long: 15 points, plus H = ∞ at {0.4, 1.4, ∞};
  - OV-long: {0.4, 0.6, 1, 2, ∞}, plus H = ∞ at {0.4, 2, ∞};
  - the video cells: {1, 1.5, 2, 3, ∞}, plus H = ∞ at {1, 2, ∞};
  - CLc: {0.4, 1, ∞} × H ∈ {0, ∞}.
- **In the cells with headroom,** B differs from A only where λ̂ > μ̂ (§3.1). So B runs there at 3 seeds as an **identity check** against A at T ∈ {0.4, 2, ∞}: traces equal, `n_tau_lt_T` = 0. Without a gate this is an identity by arithmetic. It runs the full sweep only in the two overload cells.
- **Gates** (stop rules, as in registration §13.6):
  - S5 at T = ∞, H = ∞ (A and B) equals today's Bulk with the clamp and `elig = "rack"`, on every key and trace. Neither sends a floor at T = ∞, so the new model's floor rule is inert there;
  - every new-model run finishes. Today's Realtime is read with `unfinished` and `delivered_by_t_limit`, per the dated amendment;
  - §10.5's and §11.3's absolute tests hold in every run.

### 12.2 Readouts and the steady window

- **The readouts:**
  - the steady share delivered;
  - the steady share on time within the cell's τ (0.4 s, or 2 s in the video cells);
  - delay p50 from hand-over.
  - The outage cells also keep their registered recovery time.
- **The steady window, per arm, from its own queue gauge.** Its start is `max(fill, first RTT sample) + 1 s`. Its end is the last hand-over minus τ. "fill" is:
  - for the new builds, the first dequeue expiry (the intake at its cap);
  - for the engine-queue arm, the first instant its 4 MiB FIFO is full;
  - for the stored arm, the first link-queue drop;
  - for ADR-0084 and Bulk, the first store pause.

  If an arm's queue never fills (a cell with headroom), the window starts one second after the first RTT sample. That is the one rule, with no declared second.
- **One steady window per comparison.** Each comparison uses the later of the two arms' starts and the common end, so the per-seed differences stay paired.
- **In outage cells** the steady window excludes [outage start, the later recovery end]. The outage is read through the registered recovery time and the whole-run share by τ, as in stage 3e.
- **Bars.**
  - **For the two shares:** the registered form, `max(T_bar, NF)` with `T_bar = 0.05·(1 − share_ref)`.
  - **For delay p50:** `max(NF_p50, 0.05·p50_ref)`. The 0.05 is the same relative bar the registration already uses for shares, so no new constant is added.
- **A/A floors for the steady-window readouts.** The re-frozen A/A rows (§12.3) carry steady share, steady on time and steady p50, computed with the same paired-window rule (A against A′). NF for each is the p95 of |A − A′| over the comparison's seed count, frozen before any comparison at that count is read.

### 12.3 The reading rule

- **Matched share** (registration §13.3) applies where a build's T sweep spans a range of steady delivered shares: the outage and headroom cells.
- **Dominance** (§3.1) applies where the sweep collapses (`floor_bind` ≈ 1 at every finite T). It also applies wherever the steady delivered share does not vary with T, as in every overload cell, where it is the capacity share at every T.
  - Each baseline point is compared with the build's best finite-T point on the three readouts.
  - "Dominates" means not worse beyond the bar on any readout and better beyond it on at least one. Otherwise the result is "not dominated", a trade, and it is reported as such.
- **The video cells (δ = 0.005): delay p50 is reported only.**
  - Under the verdict there: delivered, and on time within 2 s.
  - The reason is the design record: at δ ≈ 0, delay inside the buffer is not priced (§4 of the derivation: buffered video is T = 2 s with δ ≈ 0), so delay cannot decide a comparison there.
  - So the OV-long-v prediction below is a comparison on share and on time only. Its delay difference is reported, and it feeds Q32.
- **Bars, NF and seeds** follow amendment 2 (§14.3):
  - 12 paired seeds in CL, CL-long, CLw-long, CLc, CLc-v and CL-long-v;
  - 6 in OV-long and OV-long-v, with the old senders there at 3 seeds at their dial ends (§14.4): ADR-0084 at ρ ∈ {0.95, 1}, today's Realtime at δ ∈ {0.5, 50} (or {0.005, 50} in OV-long-v), and Bulk;
  - one doubling.
- **A/A rows are re-frozen under build A,** one per cell at 12 seeds, before any comparison is read. The stage 3e floors were measured without the clamp, and are not reused.

### 12.4 Predictions (derived, with bands)

**The deciding case: CL-long against the old designs under the clamp** (λ 10 000, C 12 500, 1.5 s outage; δ = 50).
- **The clamp takes every design's drain-time repair to about 0** (§3.3: spare < r for most of the drain). So every row moves toward its repair-off reading, and the leads move toward the repair-off leads (stage 3e DECIDE, repair off):
  - **ADR-0084 at ρ ∈ {0.99, 0.995, 1}:** A's on-time lead is **+0.015 to +0.03** (repair off: +0.027) and its recovery lead **0.2 to 0.4 s** (repair off: 0.37). Read against bars of about 0.016 and 0.24, this is "shown better", or "undetermined" at the low end of the band. That is the registered risk.
  - **ADR-0084 at ρ ∈ {0.95, 0.98}:** **+0.04 to +0.06**, shown better.
  - **Today's Realtime** (both arms; the FIFO never fills at λ < C, so they are the same within A/A): **+0.035 to +0.05** on on-time share at matched share, shown better. Recovery is equivalent, as stored.
  - **Today's Bulk and the object API:** identity.
- **A's own rows are post-data,** and are labelled so: they were sized in step 2 (§9.1). They are T = 0.4 at 0.939–0.941 delivered and on time, and T = 2 and T = ∞ on time at 0.63–0.645, with recovery 5.7–6.1 s.
  - These are §9.1's measured clamp-on rows ± the A/A floor, because §10.7 and §11.2 are predicted within A/A here.
  - They confirm nothing. What is new in CL-long is the baselines under the clamp and `elig = "rack"`, which are unread.
- **The window bracket on the conclusion.** CL-long's reading under §12 holds at cwnd_sim = B = 1 000, where the clamp binds in the drain. At cwnd_sim = 2 048 the clamp never binds in CL-long (§9.1), so the stored unclamped reading, UNDETERMINED, holds there. The conclusion is stated with that bracket, and not as a property of the design alone.
- **B ≡ A** (identity check).

**CL** (the same as CL-long, but 10 s): the outage costs twice the share of a 20 s run.
- **A at T = 0.4:** delivered and on time ≈ 1 − (L − (T − R))·λ/N ≈ **0.88–0.90**.
- **Leads** over ADR-0084 and today's Realtime are in the same direction as CL-long, and **up to twice as large**, since the outage is the same and N is half. Bands: +0.02 to +0.06 against ADR-0084 at ρ ≥ 0.99, and +0.04 to +0.09 against today's Realtime.
- **B ≡ A.**

**CLw-long** (λ 8 000, C 12 500, 3 s outage):
- The headroom is 12 124 − 8 000 ≈ 4 100/s with the clamp, so x ≤ 1 and B ≡ A.
- **A's recovery at T = ∞:** the backlog λ·L = 24 000 over that headroom, on the on-time form of §19, gives **4.5–6.0 s**. At T = 0.4 it is within the 0.1 s resolution.
- **On-time leads** over ADR-0084 and today's Realtime: **+0.03 to +0.08**, shown better. Bulk is the identity.

**CLc** (CL with no outage):
- No queue builds, `spare_bind` ≈ 0 and x ≤ 1. So A equals stage 3e's RL rows within A/A, and B ≡ A.
- Every design delivers ≈ 1 − ε·(1 − P_dec) ≈ 0.995–1.000 on time at p50 ≈ 6–10 ms.
- **Predicted: equivalent to every baseline, on all three readouts.** This is the null cell.

**CLc-v, CL-long-v** (δ = 0.005, τ = 2 s): r = 0, so the clamp is inert for the new builds and for ADR-0084 and Bulk.
- **A** equals the repair-off rows; **B ≡ A**.
- **CLc-v:** equivalent across the board.
- **CL-long-v:** with τ = 2 s the backlog is delivered within τ at T ≥ 2, so the new model's lead over ADR-0084 comes from the floor's commitment, as in stage 3d. Band: **+0.00 to +0.04** on time within 2 s, "equivalent" or "shown better".
- **Today's Realtime at δ ∈ {0.5, 5, 50}** has r > 0, so the clamp moves those rows toward their repair-off readings.

**OV-long** (480 000 units, λ 12 000, C 10 000, δ = 50, τ = 0.4 s):
- **A:**
  - steady share **0.805–0.810**, which is `(C/λ)(1 − ε)` with r_eff ≈ 0: units sent at T − R are unprotected, so loss stays lost;
  - on time 0.805–0.810 at T = 0.4, and **< 0.02** at T ≥ 0.6, where the intake wait T − R exceeds 0.307 s;
  - p50 = T − R + 0.093 (0.39 s at T = 0.4).
- **B:**
  - it collapses at every finite T within about 0.6 s of μ̂ becoming finite (§4.1), so the sweep is degenerate and the cell is read by dominance;
  - steady share **0.800–0.810** (C/((1 + ρ)·λ); OV measured 0.803–0.809), on time equal to the share within 0.005, p50 **0.090–0.100 s** at every finite T.
- **Baselines:**
  - **the stored arm:** steady share 0.808, on time ≈ 0.806, p50 ≈ 0.17 s;
  - **the engine-queue arm:** steady 0.809 / 0 / 0.68–0.73 s;
  - **ADR-0084 and Bulk:** the intake grows without expiry, so on time is ≈ 0 and p50 is many seconds; share_any → 1 by t_limit.

| comparison | predicted reading |
|---|---|
| B against the stored arm | **B dominates**: share and on time within the bar, p50 better by about 0.075 s |
| B against the engine-queue arm | **B dominates**: share within the bar on the paired window, which starts at the engine-queue arm's later start, after its FIFO fills (§10.6), on time +0.8, p50 about 0.6 s better |
| B against ADR-0084 and Bulk | **not dominated**, a trade: on time +0.8 and p50 better by seconds, but share_any lower (0.81 against 1.0 by t_limit) |
| A against the stored arm | **not dominated**: equal share and on time, p50 worse by about 0.22 s |

**OV-long-v** (δ = 0.005, τ = 2 s): r = 0, and x ≈ 1.24.
- **A at T = 2:** steady share 0.805–0.810, on time within 2 s equal to the share (arrival at about 1.99 s), p50 ≈ 1.99 s. At T = 3, on time is ≈ 0.
- **B:**
  - K = 0.005·0.24·t_ov², against K_c = 3.78 at T = 2. So the cap falls slowly, from 1.90 s to about 0.99 s at 40 s, and **no collapse occurs within the run**.
  - Steady share and on time as A; **p50 1.6–1.8 s** at T = 2.
  - At T = 1 it collapses at about 27 s, and at T ≥ 1.5 not within the run.
- **Baselines:** the stored arm reads 0.808 / 0.808 / ≈ 0.17 s, and the engine-queue arm 0.809 / 0.809 / ≈ 0.69 s (its 0.68 s residence is within 2 s).
- **Predicted reading under the verdict (delivered and on time within 2 s): equivalent to both arms of today's Realtime.**
- **Reported only:** delay p50. The new builds read 1.6–2.0 s, against 0.17 s for the stored arm and 0.69 s for the engine-queue arm.
- **Q32 follows from that choice.** The verdict cannot see the standing queue at δ ≈ 0, by the design record's own pricing. So whether a standing queue that buys nothing should be shed at every δ is an owner question. It is not decided by this run.
- **ADR-0084 and Bulk:** on time ≈ 0 within 2 s, a trade as in OV-long.

### 12.5 Run count and time

**Configurations × seeds:**

| cell | build A | build B | baselines | runs |
|---|---|---|---|---|
| CL | 18 × 12 | 3 × 3 | 12 × 12 | 369 |
| CL-long | 18 × 12 | 3 × 3 | 12 × 12 | 369 |
| CLw-long | 18 × 12 | 3 × 3 | 12 × 12 | 369 |
| CLc | 6 × 12 | 3 × 3 | 12 × 12 | 225 |
| CLc-v | 8 × 12 | 3 × 3 | 14 × 12 | 273 |
| CL-long-v | 8 × 12 | 3 × 3 | 14 × 12 | 273 |
| OV-long | 8 × 6 | 8 × 6 | 7 × 3 | 117 |
| OV-long-v | 8 × 6 | 8 × 6 | 7 × 3 | 117 |
| A/A, re-frozen | | | 8 cells × 12 | 96 |
| **total** | | | | **2 208** |

- **The count is unchanged by the revision:** dropping the gate does not change B's rows, and §11.2 on the baselines does not add any.
- **No reuse.** §10.7 and §11.2 change every new-model trace, §11.2 changes the baselines' resend timing wherever R > P, and the clamp changes every repair-on row.
- **Where §11.2 changes the baselines:** wherever `elig_R_bind` > 0 after the first sample. That is the overload cells (srtt ≈ 0.1 s, with P at its cap) and the moments of CL-long's drain when rttvar spikes. Predicted within the A/A floor for every baseline readout, and gauged per row.
- **Time.** The time is not quoted until one timing run is done.
  - **The timing run:** one seed of ADR-0084 at ρ = 0.95 in OV-long-v, under the clamp and `elig = "rack"`. Stage 3e's TIME read 609 s for it without the clamp, which makes it the critical path.
  - **The estimate the timing run replaces** (stage 3e's TIME, one process each, unclamped): 7–15 s for most rows; 44 s for ADR-0084 in CL-long-v; 31–34 s, 160 s and 26 s for the new model, today's Realtime and Bulk in OV-long; 29 s, 609 s, 185 s and 24 s for the new model, ADR-0084, today's Realtime and Bulk in OV-long-v. That gives about 40 000 CPU-seconds, so about 75 min on 9 workers, or 1.5–2 h with the doubling.
  - **The schedule** is quoted from the timing run's measured value.
  - **If the run exceeds 30 min,** OV-long-v's ADR-0084 rows are reported before the batch continues, as in registration §4.
- **Order:**
  1. the A/A rows;
  2. CL-long, the deciding case;
  3. then CL, CLw-long, CLc, CLc-v and CL-long-v;
  4. then OV-long and OV-long-v.
  - Each cell is read when it finishes, and its doubling runs before the next cell.
- **Stop rules:** as §12.1's gates. A failed identity check of B against A in a headroom cell is a STOP, and sends the wait limit back to derivation.

## 13. Addendum: the wait limit's bet, re-derived for the policy (2026-11-26)

**Status.** Derivation. It uses the §12 confirmation's stored runs of OV-long and OV-long-v (6 seeds each), and one instrumented rerun of stored configurations (it logs readouts only and changes no decision). §13.5 and §13.6 are written before any run of build B′.

**Inputs.**
- `toy-stage3e` scratch build: `tools/toy/results-confirm3e.md` (OV-long, OV-long-v, CL-long), and the stored runs under `out3e/confirm/runs`, read with `confirm3e.py`'s registry.
- The per-window series below were recomputed from those runs. `reread-confirm-ov.md` is empty, so the coordinator's figures were checked against the recomputation, and they agree.
- **Instrumented reruns** (seed 0 of build A at T = 1; seeds 0–2 of build B in CL-long at T = 2). They log x̂, t_ov, R, ô, μ̂ and the head's age at each dequeue where x̂ > 1.
  - OV-long-v: x̂ = 1.226, μ̂ = 9 786/s, R = 0.105 s, ô = 0.094 s.
  - OV-long: x̂ = 1.232, μ̂ = 9 740/s, R = 0.104 s, ô = 0.095 s.
  - These are medians over 5–39 s. t_ov starts at t₀ ≈ 1.21–1.27 s, the first instant at which μ̂ is finite.

### 13.1 The refund premise, checked against the policy: refuted as stated

**§2's premise.** If the overload persists, the queue reaches §13.2's margin c = T − R and drops a unit anyway, so the head dropped now is refunded with odds t_ov/t_r.

**Under the policy that premise cannot hold.**
- The cap c_B = τ − R is non-increasing in t_ov at fixed x, so the queue never regrows to c while the overload lasts.
- The refund event of §2 ("the queue reaches c") is exactly what the policy forbids. The bet was priced against a future run by §13.2, but the future is run by the policy, so the bet is time-inconsistent.

**The measured mechanism: the bill is set by the cap when hand-over ends.** It is not set by what was shed on the way down. In a fluid model, with the link kept busy by the store pause (§1):

```text
   delivered  =  μ · (busy time) ,      busy time  =  hand-over span  +  the end drain  min( x·w_end , c )
   A − B      =  μ · ( c − x·w_end )⁺                                        w_end = B's queue-wait cap when the overload ends
```

**Why the end drain is `min(x·w_end, c)`.**
- When the overload ends, x̂ ≤ 1 resets t_ov, so B's cap returns to c.
- B's queue holds λ·w_end units at hand-over density λ. They drain at μ, so the last one is sent at age x·w_end. If x·w_end ≤ c, every one of them is delivered.
- A's queue holds λ·c units, and its head expires at age c. So A delivers only μ·c = λ·(c/x) of them; the rest expire.
- Every shed unit that the queue regains before the end is refunded: while the queue regrows, it drops nothing.

**Check against all four finite-T rows of OV-long-v** (δ = 0.005; μ̂ = 9 786, x̂ = 1.226, R = 0.105; w_end = B's `tau_min` − R, since the cap only falls):

| T | c (s) | w_end (s) | measured A − B (units) | the brief's bill with no refund, μ̂·(c − w_end) | the policy's bill μ̂·(c − x̂·w_end)⁺ |
|---|---|---|---|---|---|
| 1 | 0.895 | ≤ 0 (collapsed at 29.6 s) | 9 320 | 8 760 | 8 760 |
| 1.5 | 1.395 | 0.223 | 11 111 | 11 470 | 10 980 |
| 2 | 1.895 | 1.033 | 6 296 | 8 440 | 6 160 |
| 3 | 2.895 | 2.315 | 798 | 5 680 | 560 |

- The policy's bill fits every row to within 240–560 units. The no-refund bill (the coordinator's estimate, which is right at T = 1, where w_end = 0) fails at T = 2 and T = 3.
- **The residual, about +2–6 %, has no identified cause.** It is measured as an offset: after the collapse at T = 1, B's 4 s windows read 0.806 against A's 0.808, and in OV-long B's steady share is 0.803 against A's 0.805.
  - The inferred cause is B's young units: they are protected and resent (11 132 resends against A's 1 528 at T = 1).
  - Units per link send are equal, though (0.969 against 0.968), so the resends do not explain it by count. The offset is carried into §13.5's bands as measured, not as derived.
- **The end flush can be seen directly.** At T = 3, B delivers 1.000 of the units handed over in its last ≈ 2 s, against A's 0.808. That is λ·w_end units drained whole.

**The descent, read per window (T = 1).** B's delivered share per 4 s hand-over window, from [4, 8] s to [24, 28] s:

| | [4, 8] | [8, 12] | [12, 16] | [16, 20] | [20, 24] | [24, 28] |
|---|---|---|---|---|---|---|
| B | 0.801 | 0.790 | 0.782 | 0.777 | 0.768 | 0.763 |
| deficit against A's 0.808, measured | 0.007 | 0.018 | 0.026 | 0.031 | 0.040 | 0.045 |
| deficit predicted, `(μ̂/λ)·\|w′\|/(1 + \|w′\|)` with `\|w′\| = 2δ(x̂ − 1)·t_ov/(c + ô)` | 0.009 | 0.016 | 0.023 | 0.030 | 0.037 | 0.044 |

- After that, [28, 32] s reads 0.792 and the later windows 0.806. B never goes above A, because its cap never rises during the overload.
- The predicted collapse is at t₀ + √(c(c + ô)/(δ(x̂ − 1))) = 1.27 + 28.0 = 29.3 s, against 29.6 s measured.
- **So build B implements §3.1 as derived. The defect is in the derivation's premise, not in the code.**

**What survives of the refund, and what does not.**
1. **The free band.** The band of wait [c/x, c] is refunded for sure.
   - A cap at c/x leaves `x·w_end = c`, so the bill is 0.
   - The units A holds above c/x all expire at the end anyway: A's λc-unit reserve delivers only λ·(c/x).
   - **Shedding that band costs nothing at any δ and under any forecast.** It saves (c − c/x) of delay for every unit sent during the overload.
2. **The priced band.** Below c/x, each second of cap costs λ units, paid once and only if the overload ends while the cap is there: `bill = λ·(c/x − w)⁺`.
   - The odds t_ov/t_r of §2 describe neither band.
   - The factor in t_ov² that came from those odds has no counterpart in the policy (§13.4).

**Departures from the brief's expectations, stated.**
- **The no-refund bill is itself corrected.** The cap's end value is refunded up to `x·w_end` (the table above).
- **The new law is not inert at δ = 0.005.** The free band moves the cap from c to c/x̂ at the first overload dequeue, so p50 in OV-long-v at T = 2 goes from ≈ 1.99 s to ≈ 1.64 s, at no predicted cost in share. Only the priced band is inert there, with s_b ≈ 200–600 s, which is the brief's "≈ d₀/δ" scale.
- **The free band is §8(a)'s form.** It is τ = R + (T − R)/x̄, against §8(a)'s T·min(1, μ̂/λ̂). §8 rejected it as a whole law because it keeps a standing queue ∝ T. It returns here only as the zero-cost part, derived from the bill. The priced band removes the standing queue that §8 objected to, at δ-dependent speed.

**Premises of the bill, each with a gauge:**
- **The link stays busy.** The store pause holds about 880 datagrams in the link buffer (§1). Gauge: `link_util_w`.
- **The cap is restored when the overload ends.**
  - When hand-over stops or falls, λ̂ decays over its 8·srtt window, so x̂ falls continuously and the free-band cap c/x̂ rises faster than the head ages. With W = 0.8 s, x = 1.23 and c = 1.9, the cap is `1.55/(1 − t/W)` against a head age of `1.55 + 0.19·t`.
  - Then x̂ ≤ 1 resets t_ov, which removes the priced band.
  - Gauge: `reserve_end`, the queue wait at the last hand-over, and the delivered share of the units in it.
- **μ̂ is unbiased.** In OV-long-v, D̂ against the oracle reads 1.003–1.014 (q05–q95). Reading high is the safe side: the cap stays above c/x.

### 13.2 The bet for the policy

**The bet's objects.**
- **The cap's decision variable** is the queue wait w. Within [c/x, c] it is free (§13.1), so U prefers the lowest value, c/x, for every δ > 0.
- **Below c/x the stake is `λ·(c/x − w)`,** forfeited only if the overload ends while the cap is at w. Lowering the cap and raising it again before the end costs nothing, because the queue regrows without dropping. So the decision has no commitment and is taken afresh at each instant.

**The forecast (cited, not a choice).** Gott's scale-free prior (§2) gives, at overload age t_ov:

```text
   P(persist ≥ s | t_ov)  =  t_ov / (t_ov + s)      ⇒      hazard of ending now   h  =  1 / t_ov
```

**The flow form of U.** Per second of overload, compare the expected loss with the delay gain, both in U = log(throughput) − δ·log(delay).

```text
   expected throughput cost per second   =  h · λ·(c/x − w) / μ   =   x·(c/x − w) / t_ov          (the stake as a fraction of one second's units)
   delay gain per second                 =  δ · (c/x − w) / d₁ ,     d₁ = c/x + ô                     (relative delay, linearised at the status quo d₁, as §2 charges against d₀)
   shed below c/x   ⇔   δ/d₁  ≥  x/t_ov   ⇔   t_ov  ≥  s_b  =  (c + x·ô) / δ
```

- **Units.** Both rates are per second. s_b is in seconds.
- **The scale check** (the brief's rough scale was d₀/δ; here it is (c + x·ô)/δ, the same order):

  | cell | s_b | reading |
  |---|---|---|
  | OV-long-v, δ = 0.005, T = 1 | (0.895 + 0.115)/0.005 = 202 s | inert in a 40 s run |
  | OV-long-v, δ = 0.005, T = 3 | 603 s | inert in a 40 s run |
  | OV-long, δ = 50, T = 0.4 | 8.3 ms | at once |
  | OV-long, δ = 50, T = 2 | 40 ms | at once |

- **The median-horizon reading of §2 gives the same break-even.** Its throughput term is read over t_h = t_ov: δ/d₁ ≥ x/t_ov. So the hazard form and the median form agree on s_b.
- **The expected value over the horizon is ill-posed under Gott's prior.** The prior's remaining duration has infinite mean, so the answer depends on how the expectation is normalised:
  - normalised per horizon, E[1/S] = ∞ and the bet never pays;
  - added up per unit, E[S] = ∞ and it always pays.
  - The flow form above needs neither moment. **Reading U as a flow charged at the hazard rate** is the one step that is a choice (Q24, narrowed in §13.4).

**The optimum is a jump, so it cannot ship.**
- Linearised, the net per second is `(c/x − w)·(δ/d₁ − x/t_ov)`. That is linear in w, so the optimum is bang-bang: hold c/x until t_ov = s_b, then shed to the floor.
- Unlinearised, the gain `δ·log((c/x + ô)/(w + ô))` is convex in w, so the optimum is bang-bang too, and earlier: shed fully once t_ov ≥ t₁ = c/(δ·ln(1 + c/(x·ô))) ≤ s_b. For example t₁ = 82 s against s_b = 202 s at δ = 0.005 and T = 1.
- **The structural reason:** a cap removes the queue from the top, but the delay gain per second of wait is largest at the bottom. So once the first slice pays, every lower slice pays more.
- At fixed t_ov the jump is a step in δ at δ = (c + x·ô)/t_ov, which is a mode switch (CLAUDE.md). **So it cannot ship.**

**The continuous relaxation (a second choice, Q33).** Shed the priced band in proportion to the edge of the median bet.
- The median bet is "the overload outlasts s_b more", whose probability under Gott is P = t_ov/(t_ov + s_b).
- The shed fraction is `φ = (2P − 1)⁺ = ((t_ov − s_b)/(t_ov + s_b))⁺`.
- **Properties:**
  - it is exactly 0 until the bang-bang onset (P ≥ ½);
  - it is continuous in δ, t_ov, T and x;
  - it tends to 1 as t_ov → ∞;
  - it holds more than the U-optimum at every t_ov, so it is conservative in share.
- **Its form is the even-money Kelly fraction p − q** (J. L. Kelly, *Bell Syst. Tech. J.* 35, 917, 1956). Kelly's premise is a log-utility bet, which U's log(throughput) term shares. The mapping of our bet onto even money is not derived. So the citation gives the form, not a derivation, and it is recorded as a choice.

### 13.3 The law

**The sentence it implements.** Never hold a wait that the overload's end cannot drain (the free band). Below that, give the wait up as the δ-priced bet on the overload's persistence gains its edge (the priced band).

```text
   at each dequeue (toy2.py emit, after L1), with a younger unit waiting:
      expire the head u   ⇔   a(u) + R  ≥  T      ∨      a(u)  ≥  w
      w   =  ( c⁺ / x̄ ) · min( 1 ,  2 / (1 + y) )
      y   =  δ · t_ov / ( c⁺ + x̄·ô ) ,        c⁺ = max(T − R, 0) ,     x̄ = max(λ̂/μ̂, 1)
```

- **The first clause is §13.2 unchanged.** The second is the cap.
- In exact arithmetic the pair is one threshold, `a ≥ min(T − R, w)`. Both are always evaluated, and neither selects the other.
- For t_ov ≥ s_b, `min(1, 2/(1 + y))` equals 1 − φ, since y = t_ov/s_b.

| symbol | provenance |
|---|---|
| T, a(u), R | §2.1 and §13 of the derivation |
| ô | §17.1: `srtt − RTprop/2`. It is > 0 always (the RFC seed before a sample), so the denominator of y is > 0 |
| δ | declared, on (0, ∞); +∞ is a config error (§3.1) |
| λ̂, μ̂ = D̂, t_ov | measured, as in §3.1 and §3.2 (unchanged) |
| c/x̄ (the free band) | derived from the fluid bill, §13.1, with no choice |
| s_b = (c + x̄ô)/δ, so y = t_ov/s_b | derived: Gott's hazard (cited) and U read as a flow, linearised at d₁ (the choice of Q24) |
| `min(1, 2/(1 + y))` | the ramp (2P − 1)⁺ (the choice of Q33). It is a clamp, gauged as `onset_bind` |
| x̄ = max(x, 1) | the free band exists only under overload. It is a clamp, gauged as `ov_frac` (existing) |
| c⁺ = max(T − R, 0) | where T ≤ R, §13.2 already expires every head; w = 0 agrees. It is a clamp, gauged as `den_bind` (predicted 0 wherever T > R) |

**Shape (read before any number).**
- **Units:** w [s] = c⁺ [s] / x̄ [1] · [1]. y = δ [1] · t_ov [s] / [s].
- **In age:** w does not depend on a, so expiry is a threshold in age, and the oldest goes first.
- **In δ:** y is increasing, so w is non-increasing and continuous. dw/dδ = 0 before the onset, and there is a kink, not a step, at y = 1.
  - At ±2 % of any δ preset, |Δw|/w ≤ 2 %·y/(1 + y) < 2 %.
- **In t_ov:** non-increasing and continuous. The tail is `w ≈ 2·(c/x̄)·s_b/t_ov`, so ∝ 1/t_ov.
- **In T:** c rises, and y falls, so w rises.
- **In x:** non-increasing.
  - Before the onset, w = c/x̄.
  - After it, w = 2c/(x̄ + δ·t_ov·x̄/(c + x̄ô)), and both terms of the denominator rise with x̄.
  - At x → 1⁺, w → c·min(1, 2/(1 + y)), continuous in x.
- **T = ∞:** c⁺ = ∞ and y = δt_ov/∞ = 0.0, so min(1, 2) = 1 and w = ∞/x̄ = ∞. `a ≥ ∞` and `a + R ≥ ∞` are both false: **inert by arithmetic**, with no NaN, because x̄ is finite and ≥ 1.
- **Headroom, x̂ ≤ 1:** t_ov = 0 and x̄ = 1.0, so y = 0.0, the min is 1.0 and w = c⁺ = fl(T − R) exactly.
  - The second clause `a ≥ fl(T − R)` then differs from §13.2's `fl(a + R) ≥ T` only when a lies within one rounding of T − R.
  - So "identity" here means "identical except at one-ulp ties". The B′ ≡ A trace check is its witness. The form that is exact at ulps, `a + R ≥ T − (c − w)`, is ∞ − ∞ at T = ∞ and is rejected.
- **The x̂ = 1 edge (a regression against build B).**
  - **As a function,** w is continuous in (x, t_ov).
  - **Along a trajectory it is not.** t_ov is state, and it resets at x̂ ≤ 1. With x̂ = 1.0007 held past the onset, the cap is far below c; one tick at x̂ = 0.9999 gives c.
  - The old law did not step there in effect: its K carried (x − 1)⁺, so the cap was already at T − R whenever t_ov reset. The new priced band has no factor that vanishes as x → 1.
  - **A rise in the cap sheds nothing.** The harm runs the other way: a false x̂ > 1 that lasts past s_b in a headroom drain sheds the backlog.
    - At δ = 50 and T = 2, s_b ≈ 40 ms, and the identity margin in CL-long is t_ov ≤ 63 ms. The old law tolerated seconds. The one episode seen lasted 14 ms, over 3 seeds.
    - The free band is first order in x̂ − 1 as well: a live tick with the head at age in [c/x̂, c] expires it, and breaks the trace identity by a few units.
  - **So §1's "an outage must not read as overload" now rests on μ̂'s margin and on short false episodes,** not on the law.
  - **Gauges:**
    - `tov_resets`, the resets after the first overload dequeue;
    - `y_max` and `w_min_over_c` (the minimum of w/c⁺), reported in every identity cell.
  - **§5.2 test 3's "continuity through x = 1 ± 10⁻⁹"** is restated as continuity of w in (x, t_ov) jointly. The trajectory step is bounded by a test instead: in a planted drain with x̂ = 1 + 10⁻³ for t_ov ∈ {0.5, 1, 2}·s_b, the shed is reported against the backlog.
  - **Owner question Q34** (§13.4). It is not patched with a constant.
- **NO-MODE-SWITCH.** One expression. Three clamps, each continuous and each gauged. No dial is compared with a constant. The OR is a minimum of two thresholds, and both are always computed.
- **The floor.** w > 0 at every finite t_ov, so the old collapse threshold K_c has no counterpart. `floor_bind` is reported, and `collapse_t` is replaced by `onset_t`, the first instant with y ≥ 1, that is, t₀ + s_b.

**What it changes against build B.**
- The t_ov² is gone. w depends on t_ov linearly through y, and on x through c/x̄ and s_b.
- At δ = 0.005 only the free band acts within 40 s.
- At δ = 50 the cap reaches a few ms within a second and stays above the floor. The old law sat at the floor.

### 13.4 What this implies for Q24 and Q32 (and a new Q33)

**Q24, narrowed.**
- Of the two t_ov factors in t_ov², the **odds factor is refuted:** the policy has no refund at odds t_ov/t_r (§13.1).
- The **horizon factor** is replaced by Gott's hazard 1/t_ov. That is cited, and needs no median.
- What remains a choice is **reading U as a per-second flow,** charged at the expected loss rate and linearised at the status-quo delay d₁.
  - Its two alternatives, the expected value over the horizon normalised per horizon or per unit, are ill-posed under the prior (never, or always).
  - The median-horizon reading of §2 gives the same s_b.
- **Proposed for the owner:** the flow reading, with Gott's calibration gauged (Q25). No default is set.
- The free band takes no part in Q24: it ships on its derivation alone.

**Q32, answered in part.**
- "Whether a standing queue that buys nothing should be shed at every δ" now has a derived part: **the band [c/x, c] buys nothing at any δ, and is shed at every δ > 0.**
- The rest, c/x, buys exactly the reserve that the overload's end delivers. At δ = 0.005 U keeps it for s_b ≈ 200–600 s.
- So at video δ the new law still holds a standing queue of c/x (≈ 1.55 s at T = 2, p50 ≈ 1.64 s), against the 0.17 s of today's Realtime.
- **What Q32 still asks:** whether a reserve that U values should be held at δ ≈ 0, where the verdict cannot see delay (§12.3).

**Q34 (new; open): the priced band at x̂ → 1⁺.**
- The old law's (x − 1)⁺ came from refund odds that the policy refutes. So the new priced band has no factor that vanishes at x = 1, and a false overload reading longer than s_b sheds a headroom backlog (§13.3, the x̂ = 1 edge).
- **A candidate with provenance, not derived here:** charge the priced band only against the wait the overload itself built under A, `∫(x̂ − 1)⁺ dt`. That is the status-quo queue growth, and it is 0 in a drain whose backlog came from an outage.
- **Default: none.** The registered run measures the edge through `y_max` and `w_min_over_c` in the identity cells. §13.8 records the margin check.

**Open reading for the owner: OV-long-m against today's Realtime is predicted "equivalent" or "worse", not "dominates"** (§13.5).
- U accepts the descent's share cost for the delay it buys, and a barred dominance reading cannot price that.
- Whether the verdict at intermediate δ should read U, or dominance, is the owner's question. This registration reads dominance as §12 does.

**Q33 (new; it blocks shipping, with Q24).** The ramp `min(1, 2/(1 + y))`, the even-money Kelly form, relaxes the U-optimal jump.
- Alternatives: any continuous φ(t_ov/s_b) that is 0 below 1 and tends to 1.
- §13.5's OV-long-m rows read its shape: the onset instant, the post-onset deficit and the 1/t_ov tail.
- **Registered default: R1, the form above** (§13.8 compares the alternatives and gives the reasons). Q33 stays open for the owner.

### 13.5 Predictions (written before any run of B′)

**Build B′** = A + the law of §13.3 (no send gate), everything else as §12.1's A.

**The H = ∞ rows** (OV-long at T ∈ {0.4, 2, ∞}; OV-long-v at T ∈ {1, 2, ∞}) are **reported only**, with no band.
- The one expectation: their on time is ≤ the H = 0 row at the same T. B read 0.7908 against 0.8042 at T = 2 in OV-long.
- T = ∞, H = ∞ is §12.1's Bulk gate.

**Common numbers:**
- OV-long and OV-long-m (δ = 50, and 0.1): x̂ ≈ 1.24 (B's young units read μ̂ ≈ 9 690), R ≈ 0.104 s, ô ≈ 0.095 s, t₀ ≈ 1.2 s.
- OV-long-v: x̂ ≈ 1.226, μ̂ ≈ 9 786, R ≈ 0.105 s, ô ≈ 0.094 s.
- **The steady window:** start = the later arm's fill + 1 s, which is ≈ 2.5–3 s here (B′'s first expiry comes within ≈ 0.3 s of t₀); end = 39.6 s.

**OV-long (δ = 50, τ = 0.4 s; T ∈ {0.4, 0.6, 1, 2, ∞}, H = ∞ at {0.4, 2, ∞}):**
- s_b = 8.3 / 12.3 / 20.3 / 40.3 ms at T = 0.4 / 0.6 / 1 / 2, so `onset_bind` ≈ 0 after the first 40 ms of overload.
- The cap is `2·(c/x)·s_b/t_ov`: 3 ms → 0.1 ms over the window at T = 0.4, and 92 ms → 3 ms at T = 2.

| T | steady share | steady on time (0.4 s) | steady p50 | whole-run delivered |
|---|---|---|---|---|
| 0.4 | 0.801–0.805 | share − ≤ 0.003 | 0.090–0.105 s | 0.803–0.807 |
| 0.6, 1 | 0.800–0.805 | share − ≤ 0.003 | 0.092–0.108 s | 0.803–0.807 |
| 2 | 0.799–0.804 (descent ≈ −0.002 in the window) | share − ≤ 0.005 | 0.095–0.110 s | 0.803–0.807 |
| ∞ | = A (inert) | | | 1.000 |

- **The best point is T = 0.4.**
- **Dominance:**
  - against today's Realtime, stored arm, at δ ∈ {0.5, 50}: share −0.004 to −0.007 and on time the same, both within the ≈ 0.0096 bar; p50 better by 0.06–0.08 s, beyond the 0.0085 bar. **Dominates**, as B did.
  - against the engine-queue arm: **dominates** (on time +0.80, p50 −0.6 s).
  - against ADR-0084 and Bulk: **a trade** (share −0.19, on time +0.8).
- **Reported:** B′ against B. It should be equal within the A/A floor on every readout, except p50, which is higher by ≤ 0.01 s.

**OV-long-v (δ = 0.005, τ = 2 s; T ∈ {1, 1.5, 2, 3, ∞}, H = ∞ at {1, 2, ∞}):**
- s_b = 202 / 302 / 402 / 603 s, so **the priced band is inert: `onset_bind` = 1.000.**
- Only the free band acts. The cap is c/x̂ = 0.730 / 1.138 / 1.546 / 2.361 s, against A's c = 0.895 / 1.395 / 1.895 / 2.895 s.

| T | steady share | steady on time (2 s) | p50 (reported only) | whole-run, B′ − A |
|---|---|---|---|---|
| 1 | 0.804–0.809 | = share | 0.80–0.85 s | −0.004 to +0.001 |
| 1.5 | 0.804–0.809 | = share | 1.20–1.26 s | −0.004 to +0.001 |
| 2 | 0.804–0.809 | = share | 1.61–1.67 s | −0.004 to +0.001 |
| 3 | 0.804–0.809 | ≈ 0 (delay 2.46 s > 2) | 2.43–2.49 s | −0.004 to +0.001 |

- **The −0.002 expected in the share** is the young units' resend cost: a wait of c/x plus reach plus ô is below T at every T, so units are protected.
- **Bill check (a stop, §13.6):** A − B′ ≤ 0.004 × 480 000 ≈ 1 900 units at every finite T. B measured 9 320 at T = 1.
- **Dominance under the verdict** (delivered and on time within 2 s): against both of today's Realtime arms, at δ = 0.005 and at 50, **equivalent**, as A. B′'s best point is T = 1, the lowest p50 among the tied points.
  - It replaces B's measured "2.35 points worse".
  - It is read with the reader fix of §13.6.
- **Against ADR-0084 and Bulk:** a trade, as A.

**The headroom identity (3 seeds, traces equal: B′ ≡ A):**
- **Registered cells and lifetimes:**
  - CLc, CLc-v and CL-long-v at the default T set of §12 (B_T);
  - also CL-long, CL and CLw-long at T ∈ {0.4, 2, ∞}, because CL-long is where live ticks were seen.
- **Predicted: identical in all of them.**
  - Overload ticks appear only at CL and CL-long at T = 2, seed 2 (one trajectory: the two configs differ only in units and t_limit, and the episode lies at 3.69 s), and at CL-long-v, seed 11 (§13.8). Elsewhere x̂ ≤ 1 at every dequeue, and the identity holds by arithmetic (up to one-ulp ties).
  - CL's B rows were not read in §12: its reading stopped on an empty steady window. Its exposure comes from the coordinator's rerun.
  - **CL-long at T = 2, seed 2** (rerun): 151 ticks with x̂ ≤ 1.0007, t_ov ≤ 14 ms and head age ≤ 1.534 s, at 3.69–3.70 s in the drain.
    - There y = 50·0.014/(1.982 + 0.008) = 0.35 < 1, so w = c/x̄ = 1.981 s > 1.534 s, and nothing expires.
    - The identity would break only if x̂ > 1.29, or if t_ov > 63 ms at that x̂. **Predicted margin: kept.**
- `n_cap_lt_c` (ticks with w < c⁺) is predicted to read the same as B's `n_tau_lt_T`.

**The added overload row: OV-long-m.** OV-long's link, load and τ = 0.4 s, at **δ = 0.1**.
- **Why δ = 0.1:** s_b = (c + 0.118)/0.1 puts the onset inside the steady window at every finite T of OV-long's sweep. That reads the onset's linear dependence on (c + x·ô), so this row is MEASUREMENT DISCIPLINE 17's live witness.
- **The rate law there:** β = bulkness(0.1) = 0.349, and RL's r(0.1) = 0.046 at ε = 0.03 and srtt 0.1 s. The clamp takes it to ≈ 0 under overload (`spare_bind` ≈ 0.99 in OV-long), so μ̂ and x̂ are as in OV-long.
- **Sweep:** T ∈ {0.4, 0.6, 1, 2, ∞}, H = 0, for A and B′.

| T | s_b | `onset_t` (t₀ + s_b) | cap c/x before onset → at 39.6 s | per-window deficit right after onset | steady share | steady on time (0.4 s) | steady p50 | whole-run delivered |
|---|---|---|---|---|---|---|---|---|
| 0.4 | 4.14 s | 5.3 ± 0.4 s | 0.239 → 0.047 s | 0.023 | 0.796–0.803 | = share | 0.16–0.20 s | 0.803–0.808 |
| 0.6 | 6.14 s | 7.3 ± 0.5 s | 0.400 → 0.110 s | 0.026 | 0.792–0.802 | 0.50–0.70 (on time once the cap < 0.31 s, from t_ov ≈ 1.6·s_b) | 0.25–0.32 s | 0.806–0.812 |
| 1 | 10.1 s | 11.3 ± 0.7 s | 0.723 → 0.30 s | 0.029 | 0.789–0.799 | 0.00–0.05 (the cap reaches 0.31 s only at t_ov ≈ 37.6 s) | 0.50–0.65 s | 0.810–0.816 |
| 2 | 20.1 s | 21.3 ± 1.2 s | 1.529 → 1.05 s | 0.031 | 0.788–0.798 | ≈ 0 | 1.45–1.65 s (half the window is before the onset) | 0.828–0.836 |
| ∞ | — | — | inert | — | = A | | | 1.000 |

- **How the steady share is derived:** A's 0.805, minus the descent inside the window, `μ̂·(cap at the start − cap at the end)/(λ·window)` (−0.004 / −0.006 / −0.009 / −0.011 at T = 0.4 / 0.6 / 1 / 2), minus the protected units' resend cost (≈ −0.002 once the wait plus reach plus ô is below T).
- **Whole-run delivered** is A's row minus the bill `μ̂·(c − x̂·w_end)` (2 300 / 3 500 / 5 100 / 5 700 units).
- **A at δ = 0.1** is predicted equal to OV-long's A within the A/A floor (r is clamped, and A does not read δ otherwise).
- **The shape readouts** decide Q33. They are read from the per-window cap trace and the per-window shares, never from a pooled share:
  1. **`onset_t`** within the band at every T, and `onset_t − t₀` linear in (c + x̂ô): the T = 2 / T = 0.4 ratio is 4.86 ± 10 %.
  2. **Before the onset** the cap is c/x̂ within 3 %, and the per-window deficit against A is ≤ 0.003.
  3. **After the onset** the deficit peaks at `(μ/λ)·(c/x)/(2·s_b)` within ±30 %, then falls as `(s_b/(t_ov + s_b))²`. The old law's deficit rose linearly in t_ov instead.
  4. **The tail:** `w·t_ov` is constant within ±15 % over t_ov ∈ [2·s_b, 38 s].
- **Dominance at the best point** (T = 0.4) against today's Realtime at δ = 0.1, both arms run fresh:
  - **stored arm:** share −0.005 to −0.012 against a bar of ≈ 0.0096, on time the same, and p50 −0.01 to +0.03 against a bar of ≈ 0.0085.
    - **Predicted: "equivalent" in the upper half of the share band, "worse" in the lower half,** whichever way the share falls. It is not predicted to dominate.
    - The reason is that U accepts the descent's ≈ 0.4-point share cost for the delay it buys, while dominance with a bar cannot price it. This is a property of the reading, recorded here so that a "worse" cannot be read as a law failure.
  - **engine-queue arm:** **dominates** (on time +0.80, p50 −0.5 s).
- **Reported only:** B′ against A at every T. B′ − A in delivered equals −μ̂·(c − x̂·w_end)/N within 15 %, which is the bill check again on a live descent.

### 13.6 Registration (in the §12 style)

**Builds.**
- **A:** §12.1's A, unchanged. Its stored §12 rows are reused in OV-long and OV-long-v.
- **B′:** A + §13.3.
- **B:** stored, reported only.
- **Old senders:** reused from the stored §12 runs in OV-long and OV-long-v (the same machinery: the clamp and `elig = "rack"`).
  - In OV-long-m, today's Realtime runs fresh at δ = 0.1, both arms.
  - ADR-0084 at ρ ∈ {0.95, 1} and Bulk are reused from OV-long when their configuration fingerprint is equal (they do not read δ); otherwise they run 3 seeds.

**Cells and seeds:**

| cell | B′ | A | baselines | runs |
|---|---|---|---|---|
| OV-long | 8 × 6 | stored | stored | 48 |
| OV-long-v | 8 × 6 | stored | stored | 48 |
| OV-long-m (new) | 5 × 6 | 5 × 6 | rt and rteq at δ = 0.1, 2 × 3 (+ ADR-0084 and Bulk, 3 × 3, only if not reusable) | 66 (75) |
| identity: CLc, CLc-v, CL-long-v, CL-long, CL, CLw-long | 3 T × 3 seeds each (seeds 0–2, so CL and CL-long at T = 2 include the exposed seed 2, §13.8) | stored traces | — | 54 |
| identity, exposed seed: CL-long-v at T = 2, seed 11 (my addition; the coordinator asked for CL only) | 1 | 1, traced rerun (only seeds 0–2 carry traces) | — | 2 |
| A/A for OV-long-m | — | 2 × 12 | — | 24 |
| K-OV (reported only, §13.8) | T = 0.4 × 6 | T = 0.4 × 6 | — | 12 |
| **total** | | | | **254 (263)** |

- **Time:** about 7 000–8 000 CPU-s, so about 15 min on 9 workers at stage 3e's per-run times. The A/A floors of OV-long and OV-long-v are §12's frozen ones.

**The reading rule.**
- **Dominance in the three overload cells,** at B′'s best finite-T point (as §12.3, with its tie rule), on the paired steady window.
- The video cells' p50 is reported only (§12.3).
- B′ against A and B′ against B are reported only.
- The shape readouts of OV-long-m (§13.5, items 1–4) are read before any dominance outcome in that cell.
- **OV-long-m is in the verdict,** not reported-only: it is the only cell where the law acts mid-run.
- **The verdict sentence carries the limit of §13.8.** At δ = 0.1, every continuous relaxation puts the new model's steady share at the bar against today's stored Realtime arm at the best point: 0.008–0.010 behind it, against a bar of ≈ 0.0096. The relaxation (Q33) decides only whether the delay gain lands inside the 40 s window.
  - The registered default (R1, the Kelly ramp) is predicted "equivalent or worse". Its share sits ≈ 0.0004 inside the bar, with a ±0.002 band.
  - A "worse" there is read as that limit only if the decomposition test of §13.8 passes. Otherwise it is a law finding.
- **K-OV:** A and B′ are reported only (§13.8).

**The dominance reader fix (registered before any data of B′).** It also applies when §12's stored outcomes are re-read.

```text
   dominates     ⇔   worse beyond the bar on no readout     ∧   better beyond it on ≥ 1
   equivalent    ⇔   worse on none                           ∧   better on none
   worse         ⇔   better beyond the bar on no readout     ∧   worse beyond it on ≥ 1
   a trade       ⇔   better on ≥ 1                           ∧   worse on ≥ 1
   undetermined  ⇔   any readout undetermined (it takes precedence)
```

- Under this fix, §12's OV-long-v reading of B against today's Realtime ("not dominated (a trade)": share −0.0235, on time −0.0235, p50 reported only) is **worse**.

**Stop rules** (each STOP sends the law back to derivation):
1. **The headroom identity:** B′ ≢ A in any trace in the identity cells. One-ulp ties are reported and do not stop, but a tie must be shown to be one.
2. **The bill check in OV-long-v:** A − B′ > 1 900 units at any finite T. That would mean the free band is not free, and §13.1's mechanism is wrong.
3. **MEASUREMENT DISCIPLINE 17 in OV-long-m:** `onset_bind` ≥ 0.99 or ≤ 0.01 over the window at every finite T, so the law is inert or saturated where the onset was predicted inside. That is a defect finding and needs a ledger verdict.
4. **§12.1's gates:** every new-model run finishes, the absolute tests hold, and S5 at T = ∞, H = ∞ equals Bulk.

**Findings, not stops:**
- a shape readout of OV-long-m outside its band (it goes to Q33);
- `tov_resets` > 0 in an overload window;
- `den_bind` > 0 where T > R.

### 13.7 Config fields for `tools/toy/toy2.py` (branch `toy-stage3e`)

Names and semantics only. All default off, so every stored row reproduces.

**Config:**
- **`wait_limit_form: str = "k_t2"`.** It selects the wait-limit expression when `wait_limit = True`.
  - `"k_t2"` is §3.1's τ = T − K/(T − R + ô): build B, the current code.
  - `"rev4b"` is §13.3: the predicate `a + R ≥ T ∨ a ≥ w`, with w as §13.3.
  - It is a build selector of the offline simulation, like `wait_limit` itself, and not a dial.
- **The law as a function:** `wait_limit_w(T, R, o, delta, x, t_ov) -> w`, implementing §13.3 literally.
  - c⁺ = max(T − R, 0); x̄ = max(x, 1); y = delta·t_ov/(c⁺ + x̄·o); w = (c⁺/x̄)·min(1, 2/(1 + y)).
  - No `isinf` or `isfinite`, and no branch on δ, T or x.
  - It must return +∞ at T = ∞, and c⁺ exactly at x ≤ 1 with t_ov = 0.

**Gauges** (in `out["rev4"]`):
- **`onset_bind`:** the fraction of dequeues with x > 1 at which y ≤ 1.
- **`onset_t`:** the first instant with x > 1 and y ≥ 1, else None.
- **`n_cap_lt_c`:** dequeue ticks with w < c⁺. This is B′'s counterpart of `n_tau_lt_T`.
- **`cap_series`:** per 0.5 s window, the mean of w, of the head age at the dequeue, of x̂ and of t_ov, over dequeues with x > 1. Shape readouts 1–4 read from it.
- **`reserve_end`:** the head age at the last hand-over, and the delivered share of the units handed over after `last_hand − reserve_end`.
- **`tov_resets`:** the transitions from x > 1 to x ≤ 1 after the first dequeue with x > 1.
- **`y_max`, `w_min_over_c`:** the largest y, and the smallest w/c⁺, over the run. They are the x̂ = 1 edge's readouts (§13.3, Q34), reported in every identity cell.
- **Kept:** `den_bind`, which now counts dequeues with T < R; `ov_frac`; `floor_bind`; `deq_early_would`, counted against the §13.3 predicate.

**Cell and reader (in the confirmation driver, not in `toy2.py`):**
- **OV-long-m:** OV-long's link, load, units and τ = 0.4 s, at δ = 0.1, with the §13.5 sweep.
- **The fresh baselines:** today's Realtime at δ = 0.1, both arms.
- **The dominance reader fix of §13.6,** with a test that a row better on nothing and worse on one readout reads "worse".
- **The steady window** follows §12.2. For B′, "fill" is its first dequeue expiry.

**Tests (red first):**
- **Inert at T = ∞:** w = +∞ and never NaN over δ ∈ {0.005, 0.1, 0.5, 50, 10⁶}, x ∈ {0, 1, 1.3, 100} and t_ov ∈ {0, 10⁶}.
- **Exact at x ≤ 1:** w == max(T − R, 0) exactly.
- **Monotone in δ, t_ov and x (non-increasing) and in T (non-decreasing).** This includes ±2 % continuity at each δ preset and at y = 1.
- **The bill identity on a fluid toy:** the cap held at c/x leaves `x·w_end = c`.
- **The headroom trace identity** of §13.6's stop 1.

### 13.8 After Fable's review: Q33's default, OV-long-m under each relaxation, K-OV, and the Q34 margin (2026-11-26, before any run of B′)

**The relaxations of the bang-bang optimum.** Each is a function of y = t_ov/s_b only, multiplied into the free-band cap c/x̄. Each is continuous in δ, with no step and no threshold.

| code | shed form w/(c/x̄) | zero below the onset? | extra constant | provenance |
|---|---|---|---|---|
| R1 (§13.3) | `min(1, 2/(1 + y))` | yes | none | Kelly's even-money form p − q with P = Gott's P(S ≥ s_b) (cited form) |
| R2 | `1/(1 + y)` | no: it sheds from t_ov = 0⁺ | none | Gott's probability that the shed does not pay (probability matching) |
| R3 | `min(1, max(2 − y, 0))` | yes | the ramp width, one s_b, which has no provenance | the jump spread linearly over one s_b |
| BB | `1` for y < 1, `0` after | yes | none | the U optimum (linearised). A step in δ at fixed t_ov: **inadmissible**, and shown only as the bound |

**OV-long-m at its best point, T = 0.4** (s_b = 4.13 s; the steady window is t_ov ∈ [1.4, 38.4] s). The model:
- the base steady share is A's 0.805, or B's measured 0.803 once units are young enough to be protected (w + R + ô < T);
- minus the descent inside the window, `(μ̂/λ)·|w′|/(1 + |w′|)`;
- delay is w + 0.094 s.
- The bands are ±0.002 on shares and ±0.015 s on p50.
- The stored arm reads 0.808 / 0.806 / 0.17 s, with bars ≈ 0.0096 on shares and ≈ 0.0085 s on p50.

| law | steady share | on time (0.4 s) | p50 | whole-run | against the stored arm: share / p50 | predicted reading |
|---|---|---|---|---|---|---|
| R1 | 0.799 | 0.799 | 0.176 s | 0.806 | −0.009 / +0.006 s | **equivalent or worse** (the share is ≈ 0.0004 inside the bar) |
| R2 | 0.800 | 0.800 | 0.135 s | 0.805 | −0.008 / −0.035 s | dominates, or a trade at the low edge; **but it breaks the headroom identity** (below) |
| R3 | 0.798 | 0.798 | 0.094 s | 0.804 | −0.010 / −0.076 s | a trade, or dominates at the high edge |
| BB | ≈ 0.798 | ≈ 0.798 | 0.094 s | 0.804 | −0.010 / −0.076 s | a trade (bound only) |

**At the other lifetimes** (steady share / on time / p50):

| T | R1 | R2 | R3 |
|---|---|---|---|
| 0.6 | 0.797 / 0.61 / 0.28 s | 0.797 / 0.79 / 0.19 s | 0.795 / 0.66 / 0.09 s |
| 1 | 0.794 / 0.02 / 0.58 s | 0.793 / 0.53 / 0.34 s | 0.788 / 0.48 / 0.12 s |
| 2 | 0.793 / 0 / 1.62 s | 0.784 / 0 / 0.86 s | 0.775 / 0.04 / 1.62 s |

- **The registered bands are §13.5's** (for example 0.796–0.803 for the steady share at T = 0.4). This table is the comparison model behind them: central values, with ±0.002 inside those bands. R1's values fall inside §13.5's bands at every T.

**Fable's suspicion is confirmed.**
- R1's slow tail (w ∝ 1/t_ov) pays share across the whole window and delivers its delay gain late: p50 is 0.176 s against R3's 0.094 s. So Q33 sets the OV-long-m outcome against the stored arm, between "equivalent" (R1) and "a trade or dominates" (R3, R2).

**The limit, and its size** (carried by §13.6's verdict sentence).
- **No relaxation reads ahead of the stored arm on share.**
  - Every one reads 0.008–0.010 behind it at the best point.
  - That is made of: the new model's base deficit, measured in OV-long (A −0.0035; B −0.005 with young units' resends); plus the in-window descent, from 0.002 (R2: most of the shed lands before the window starts) to 0.005 (R3, BB: the whole band c/x = 0.239 s inside the window, `μ̂·0.239/(λ·37 s)`).
  - So the share readout sits at the bar whatever the relaxation. The relaxation decides only whether the delay gain lands inside the window.
- **R2's lead is not admissible.** It has no zero region below the onset, so it sheds a headroom backlog on a false overload reading of any length.
  - At CL and CL-long at T = 2, seed 2 (x̂ = 1.0007, t_ov = 14 ms, δ = 50), R2's cap is 1.981/(1 + 0.35) = 1.465 s, below the 1.534 s head age.
  - So B′ under R2 is predicted to fail stop 1 (the headroom identity). R1's cap there is 1.981 s.

**Q33's registered default: R1.** The reasons, in order:
1. **It adds no constant.** R3's width of one s_b has no provenance, and FORMULA-FIRST forbids shipping it; any k·s_b would do as well.
2. **It is zero below the onset,** which keeps Q34's margin (about 3× at δ = 50, below). R2 has none.
3. **It holds more than the U optimum at every t_ov,** so its error is in the conservative direction (share kept, delay paid).
4. **Its form is cited** (Kelly). The mapping onto even money is still a choice (Q33 stays open).
- **The cost of the choice, stated before data:**
  - OV-long-m is predicted "equivalent or worse" against the stored arm, not "dominates". R3 or R2 might dominate it, but R3 carries an unprovenanced width and R2 breaks the identity;
  - p50 is 0.176 s against 0.17 s;
  - the delay gain over A (p50 0.39 s → 0.18 s) is real, but it does not beat today's Realtime inside 40 s.
- **What would change the default:** an admissible relaxation with a faster tail and no added constant. None is known.

**"Worse" in OV-long-m, locked before any run.**
- It means §13.6's reader fix: better beyond the bar on no readout, and worse beyond it on at least one.
- **The cell stays in the verdict.**
- **A "worse" under R1 is read as the limit above only if all three hold.** Otherwise it is a law finding, and the law returns to derivation.
  1. The steady share against the stored arm is in [−0.012, −0.0096], and p50 is within +0.02 s.
  2. It decomposes as predicted, within ±0.002 each:
     - A against the stored arm, measured in this cell: −0.0035;
     - B′ against A: −0.0055;
     - the in-window descent, read from `cap_series`: −0.004.
  3. Shape readouts 1–4 of §13.5 pass.

**K-OV (reported only; δ = 50, τ = 0.4 s; λ 50/s, C 40/s, L10 loss, owd 50 ms, B = 8, 3 000 units; T = 0.4; 6 seeds).**
- **Inputs:** R ≈ 0.21 s and ô ≈ 0.15 s, so c ≈ 0.19 s. μ̂ = D̂ ≈ 36/s, so x̂ ≈ 1.39.
- **The law there:**
  - the free band is c/x̂ ≈ 0.137 s;
  - s_b = (0.19 + 1.39·0.15)/50 ≈ 8 ms;
  - so the cap is `2·(c/x̂)·s_b/t_ov` ≈ 2.2 ms·s / t_ov: about 2 ms after 1 s of overload, below one inter-arrival (20 ms). The queue therefore holds about the newest unit, as the old law's floor did.
- **The roadmap's "0.720 at half the delay"** is the old law's sizing row (§12 base: build B with no gate, 0.720 at p50 0.166 s, against Revision 3's 0.716 at 0.32 s). **B′ is predicted to reproduce it,** because at δ = 50 both laws reach a cap under one inter-arrival within about 0.1 s of μ̂ being finite. The reserve bill μ̂·c ≈ 7 units is negligible.

| build | delivered | on time (0.4 s) | p50 |
|---|---|---|---|
| A | 0.70–0.73 | delivered − ≤ 0.01 | 0.30–0.34 s |
| B′ | 0.70–0.73 | delivered − ≤ 0.02 (a resend arrives near 0.36 s) | 0.15–0.19 s |

- These readouts are whole-run, and K-OV has no registered steady window.
- K-OV's run time is not in §13.6's 15 min: it takes the time-limited run of §5.4, and its timing is reported when run.
- The figure is attributed to B′ only once these rows read inside their bands.

**The Q34 margin check** (the coordinator's reruns of build A with the `ana_cll` hook, at the seeds that saw overload ticks; the CL-long row is §13.5's rerun of build B).

| cell, T, seed | overload ticks | x̂ max | t_ov max | head age max | c/x̂ | R1's cap at that t_ov |
|---|---|---|---|---|---|---|
| CL, T = 2, seed 2 | 151 | 1.0007 | 14 ms | 1.534 s | 1.981 s | 1.981 s (y = 0.35) |
| CL-long, T = 2, seed 2 | 151 | 1.0007 | 14 ms | 1.534 s | 1.981 s | 1.981 s (y = 0.35) |
| CL-long-v, T = 2, seed 11 | 135 | 1.0092 | 12 ms | 1.532 s | 1.963 s | 1.963 s (δ = 0.005, y ≈ 3·10⁻⁵) |
| CL-long-v, T = 3, seed 11 | 135 | 1.0092 | 12 ms | 1.532 s | 2.954 s | 2.954 s |

- **In every headroom row with any overload tick, no tick would shed under R1.** No other headroom row of A in §12 has `ov_frac` > 0, and CLw-long has none.
- **The margin at δ = 50:** t_ov = 14 ms against s_b ≈ 40 ms, about 3×. Under R2 the same tick sheds, as above.
- **The CL and CL-long rows are one trajectory.** The two configs differ only in `n_total` and `t_limit` (checked), and the episode at 3.69 s comes before CL's 10 s end.
- **CL-long-v's live seed 11 lies outside the identity seeds 0–2.** So the 3-seed check executes no live tick there. §13.6 adds seed 11 at T = 2 as a traced pair.
- **CL at T = 2 is in the B′ identity set,** with 3 seeds including seed 2 (§13.6).
- **Q34 stays open, and blocks the engine step together with Q24.** This check bounds the edge only on the seeds seen.

### 13.9 The B′ confirmation, as registered, and the OV-long-m law finding read on stored gauges (2026-11-26; post-data, no new runs)

**Source.** `tools/toy/results-confirm13.md` (branch `toy-stage3e` at `cf22cb43`): the headroom identity table (its section "Headroom identity"), the OV-long-v, OV-long, OV-long-m and K-OV sections, and the runs under `out3e/confirm/runs`, read through `confirm13.py`'s jobs.
- The B′ rows ran on a Linux Docker host. Three stored Windows rows were rerun there and matched key for key, including one B′ row (the coordinator's check).
- The reads below use only the stored gauges: `cap_series`, the per-window series and the per-run counts. Scratch scripts: `ana13.py`, `ana13b.py`, `ana13c.py` and `fresh2.py` in the session scratchpad.

#### 13.9.1 The outcome as registered

| cell | registered prediction | outcome (`results-confirm13.md`) |
|---|---|---|
| headroom identity (every pair, including CL and CL-long at T = 2 seed 2, and CL-long-v at seed 11) | identical | identical in every pair |
| OV-long-v | equivalent to both Realtime arms; the bill A − B′ ≤ 1 900 units | equivalent to both; bill 601–776 units at T = 1–3 |
| OV-long | dominates both Realtime arms | dominates both |
| K-OV (reported only) | A 0.70–0.73 at p50 0.30–0.34 s; B′ 0.70–0.73 at 0.15–0.19 s | A 0.714 at 0.322 s; B′ 0.719 at 0.166 s. Both in band |
| OV-long-m, best point T = 0.4, against the stored arm | equivalent or worse | **worse**: share −0.0090 (bar ≈ 0.0096), p50 +0.026 s (bar ≈ 0.0086) |
| OV-long-m, against the engine-queue arm | dominates | **a trade**: share −0.0099, on time +0.80, p50 −0.54 s |

- **The engine-queue row is a prediction slip.** §13.5 predicted "dominates", but the share band (−0.008 to −0.010) already lay at that arm's bar.
- **§13.8's interpretation of "worse":**
  - condition 1 fails (p50 +0.026 s against ≤ +0.02 s);
  - condition 2 holds (−0.0034, −0.0055 and −0.0043 against −0.0035, −0.0055 and −0.004);
  - condition 3 fails: shape item 4 at T = 0.4 and 0.6 (19.1 % and 15.4 % against a 15 % bar), and item 2 at T = 2 (a pre-onset deficit of 0.0052 against a 0.003 bar).
- **By the locked rule this is a law finding.** The three reads below settle what it is a finding of. They do not change the registered word, which stays "worse".
- **A correction of reference.** §13.6's stop 3 (a law inert or saturated where it should act) is MEASUREMENT DISCIPLINE **18** in `docs/measurement-discipline.md` ("a law measured pinned or degenerate is a defect finding"). Rule 17 is the scaling-structure test.

#### 13.9.2 Read 1: the tail. The law executes as written; the 15 % bar was the error

- **The cap equals the law per window.** In every `cap_series` window with t ≥ 3 s, at every T and seed, the mean w equals `wait_limit_w(T, R = T − c⁺, ô = 0.095, δ, x̂, t_ov)` on that window's mean inputs: median relative error ≤ 10⁻⁴, and |error| ≤ 2·10⁻⁴ at p95.
- **The head sits at the cap.** The head's age at the dequeue is w within −1.0 % at T = 0.4 and within −0.07 % at T = 2, medians. It is just under the cap, as a head sent before reaching it should be.
- **§13.5's item 4 tested the wrong shape.** It assumed `w·t_ov` constant. The law gives
  ```text
     w·t_ov  =  2·(c/x̄)·s_b · y/(1 + y)
  ```
  which rises by y/(1 + y) over the tail windows.
  - Measured and law spreads are equal to three digits on the same windows: 0.140 / 0.121 / 0.084 against 0.140 / 0.121 / 0.084 at T = 0.4 / 0.6 / 1, as half-range over mean. The coordinator's metric gives 19.1 / 15.4 / 9.4 % measured against 19.7 / 15.9 / 9.7 % law.
- **Item 3 has the same kind of bar error.** Its readout is the highest 3-window mean after the onset. Most of the law's peak sits in the first window, so the 3-window mean is below the peak by an amount that grows as s_b shrinks.
  - The law's value of the statistic the reader actually computes is 0.0190 / 0.0244 / 0.0277 / 0.0303 at T = 0.4 / 0.6 / 1 / 2 (with the resend term below), against 0.0178 / 0.0231 / 0.0265 / 0.0296 measured. All are within 7 %.
  - The 0.76 to 0.96 trend in the reported ratio comes from comparing with the peak instead of with this statistic.

#### 13.9.3 Read 2: the deficits. About 7 % of the extra resends fill nothing, in both cells; the mechanism is not separated

**The counts, build B′ minus A, 6-seed means:**

| cell | T | resends (A → B′) | duplicates (A → B′) | repairs | first sends | link slots (first + resends + repairs) | delivered |
|---|---|---|---|---|---|---|---|
| OV-long-v (δ = 0.005, r = 0) | 1 | 1 528 → 12 074 | 89 → 89 | 0 | −10 578 | −32 | −758 |
| | 1.5 | 2 353 → 13 236 | 89 → 89 | 0 | −10 912 | −29 | −776 |
| | 2 | 3 192 → 13 484 | 89 → 89 | 0 | −10 304 | −12 | −704 |
| | 3 | 4 893 → 13 795 | 89 → 89 | 0 | −8 902 | 0 | −601 |
| OV-long-m (δ = 0.1) | 0.4 | 418 → 10 735 | 125 → 1 296 | −203 | −12 555 | −2 441 | −2 998 |
| | 0.6 | 727 → 12 488 | 163 → 1 519 | −267 | −15 157 | −3 663 | −4 217 |
| | 1 | 1 362 → 12 613 | 249 → 1 551 | −269 | −16 168 | −5 186 | −5 674 |
| | 2 | 2 972 → 13 106 | 444 → 1 682 | −273 | −15 730 | −5 869 | −6 308 |

**The account closes exactly from the stored fields.** For every row, `Δdelivered = Δ(first sends) − Δ(never_delivered)`. For example, OV-long-v at T = 1 gives −10 578 + 9 820 = −758, and OV-long-m at T = 0.4 gives −12 555 + 9 557 = −2 998. Each extra resend displaces a first send, or a link slot in the shorter end drain, and fills at most one hole. The fields read are `never_delivered` (= `passed_unfilled`), `pass_floor`, `late_floor`, `n_missing`, `dup` and `late`.

**Holes filled per extra resend** (Δ never_delivered / Δ resends):

| | T = 1 | 1.5 | 2 | 3 |
|---|---|---|---|---|
| OV-long-v | 0.931 | 0.931 | 0.933 | 0.932 |

| | T = 0.4 | 0.6 | 1 | 2 |
|---|---|---|---|---|
| OV-long-m | 0.926 | 0.930 | 0.933 | 0.930 |

- So **≈ 0.07 of each extra resend fills nothing**, in both cells and at every T.
- In OV-long-v that is 726 / 747 / 693 / 601 units, which is the cell's whole bill. The cap is constant there, r = 0, and the link slots balance to within 32.
- **Of the 0.07, ε ≈ 0.03 is the resend itself being lost.** The other ≈ 0.04 (≈ 410 per 10 500 resends) is not separated by the fields read: `dup` and `late_floor` do not move in OV-long-v.
  - §11.2 says a report-driven resend on one FIFO path is never a duplicate. So these ≈ 0.04 are an accounting hole, not yet a mechanism.
- **In OV-long-m the duplicate gauge rises by +1 171 to +1 356**, more than the 712–821 unfilled resends. So that gauge does not count wasted resends one for one; `late_floor` falls by 273–342 and the freed repair slots add 203–273.
  - The equal fill fraction in the two cells is therefore not shown to be one mechanism.
- **The per-window deficit B′ − A in OV-long-v** on the paired steady window is −0.0017 / −0.0019 / −0.0019 / −0.0018 at T = 1 / 1.5 / 2 / 3. It is flat in c/x̂ (0.73 → 2.36 s), and it equals the unfilled fraction at the measured extra-resend rate (≈ 280/s × 0.07 / 12 000 = 0.0016).

**What this explains:**
- **§13.1's 2–6 % residual on build B.** In OV-long-v at T = 1, B sent 9 604 extra resends (11 132 against 1 528, with duplicates 90 against 89). At 0.07 each that is ≈ 670 units, against the 240–560 measured. That is the order of the residual, and duplicates cannot carry it there.
- **The bill's excess in OV-long-m** (observed over predicted 1.29 / 1.20 / 1.11 / 1.08).
- **The post-onset "+0.002" of item 3's fall.**
- **The pre-onset deficit at T = 1** (0.0025 measured; 0.0018 from the cost at the run's own resend rate).

**What it does not explain (δ-specific, absent at r = 0):**
- **OV-long-m before the onset at T = 2:** 0.0049 measured against 0.0018, an excess of ≈ 0.003. The cap has no trend there (x̂ 1.2373 → 1.2381, w 1.5324 → 1.5310 over [11, 21.4] s), so the excess is not descent.
- **OV-long-m before the onset at T = 0.4:** 0.0013 measured against 0. The units there are unprotected (0.24 + 0.104 + 0.095 > 0.4), so they are not resent.
- OV-long-v shows no such growth with c/x̂. Both excesses therefore belong to δ = 0.1, which differs from δ = 0.005 by its repair (r = 0.046 before the clamp, ≈ 2 000 repairs sent) and by duplicates.

**Verdict on the read: it holds in part.**
- "The free band costs nothing" is **off by the unfilled fraction of the resends it causes**: about 0.07 per resend, because protected units are resent. That gives ≈ 0.0017 in share per window, and 600–780 units whole-run in OV-long-v (about 700 of OV-long-m's bill).
- The fluid bill of §13.1 leaves that cost out.
- A δ-specific pre-onset residual of up to 0.003 remains unexplained.

#### 13.9.4 Read 3: the delay. The failing condition was a prediction-convention error

- **The readings:** B′'s own steady p50 at T = 0.4 is **0.198 s**, inside §13.5's band of 0.16–0.20 s at its top edge. The stored arm's is **0.172 s**, against the 0.17 s assumed.
- **Why §13.8's condition 1 (≤ +0.02 s) missed.** It came from a central value of 0.176 s, which was the median of w + ô over *delivered* units.
- **The reader computes something else.** Its p50 is the median over *handed-over* units, with undelivered ones at +∞ (§12.2).
  - With 20 % of units undelivered, that is the 62.5th percentile of the delivered delays.
  - B′'s delay falls over the window, so that percentile sits at t_ov ≈ start + 0.375·L ≈ 15 s. There w ≈ 0.103 s, so p50 ≈ 0.197 s.
  - Recomputed with the reader's convention, the model gives 0.197 s, and a difference of +0.025 s against +0.026 s measured.
- **So condition 1 fails on the prediction, not on the law.** The stored arm's delay is flat, so the convention does not move its p50.
- **Superseded in §13.8.** Its p50 column (0.176 / 0.135 / 0.094 s for R1 / R2 / R3) used the delivered-unit median. With the reader's convention R1 reads ≈ 0.197 s.
  - So R1's predicted word against the stored arm was "worse" by the prediction's own numbers, and not "equivalent or worse".
  - R2 and R3 move up too, by less, because they shed earlier.

#### 13.9.5 What the finding is, the limit, and the corrected tests

**Reading.** The law executes as written (read 1), and the delay readout is what the law implies (read 3). The OV-long-m "worse" has two parts:
1. **The limit of R1, a Q33 matter.** R1's p50 stays above the stored arm's flat 0.172 s until the instantaneous cap falls below 0.078 s.
   ```text
      w + ô  <  0.172 s   ⇔   2·(c/x̄)/(1 + y) < 0.078 s   ⇔   y > 5.2   ⇔   t_ov  >  5.2·s_b  ≈  21.4 s  (≈ 22.7 s into the run)
   ```
   - With the reader's p50 convention, the window p50 crosses 0.172 s only in a run of ≳ 55 s.
   - **Another rerun of the same cell does not change this; only Q33 does.**
   - The share part of the limit is unchanged from §13.8: 0.009 behind, at the bar.
2. **A model gap that goes back to derivation:** the cost of the resends the free band causes (read 2).
   - **§13.1's bill becomes**
     ```text
        A − B′  =  μ̂·(c − x̂·w_end)⁺  +  κ_r·ΔN_resend ,       κ_r ≈ 0.065 units per extra resend (the unfilled fraction; measured in OV-long-v and OV-long-m, constant over T)
     ```
     - κ_r is measured, not derived, so it cannot ship as a law term.
     - It reproduces OV-long-m's four bills within 110 units (2 982 / 4 246 / 5 784 / 6 378 against 2 998 / 4 217 / 5 674 / 6 308).
   - **What is owed:**
     - a per-resend outcome gauge: of each resend, whether it filled a hole, was a duplicate, was lost, or arrived after its hole was passed. It should be read by rerunning the stored configurations, not as a new cell;
     - a derivation of κ_r from that gauge. Where r > 0 it must also cover duplicates and the freed repair slots;
     - a per-window resend, duplicate and repair series, to locate OV-long-m's δ-specific pre-onset excess (≈ 0.003 at T = 2, 0.0013 at T = 0.4).
   - Until then the excess is a recorded defect finding with no ledger verdict proposed.

**Corrected tests** (post-data on these rows; the fresh row below confirms them):
- **Item 2 (before the onset):**
  - cap·x̂/c within 3 % of 1 (unchanged);
  - deficit against A equal to `κ_r·(B′'s extra-resend rate)/λ`, computed from each run's own counts over the protected part of the run (≈ 0.0017 where units are protected, 0 where not);
  - the bar is the p95 of |A − A′| over the same windows from the cell's own A/A pair, at the comparison's seed count. That replaces any fixed number.
  - It is read only when at least 3 pre-onset windows lie inside the A-paired window; otherwise it is n/a.
  - On OV-long-m it fails at T = 2 (0.0049 against ≈ 0.0018) and is marginal at T = 0.4 (0.0013 against 0), which is the open δ-specific excess. It holds at T = 1 and in every OV-long-v row.
- **Item 3 (after the onset):** read only with 3 windows after the onset inside the window. The highest 3-window mean after the onset equals the law's value of that same statistic, `(μ/λ)·|w′|/(1 + |w′|)` averaged over 0.5 s windows plus the resend term, within ±15 %.
- **Item 4 (tail):** per tail window, `w·t_ov` equals `2·(c/x̄)·s_b·y/(1 + y)` on the window's own inputs, within ±3 %. This replaces "constant within ±15 %".
- **Delay (condition 1):** every p50 prediction uses the reader's convention (median over handed units, undelivered at +∞), on the window of the pairing it is read in.
  - The A-paired window starts at A's fill + 1 s, which differs by T. The stored-arm pairing starts at ≈ 2.7 s.
  - With those starts the model gives 0.196 / 0.318 / 0.634 / 1.63 s on OV-long-m's A pairing, against 0.198 / 0.319 / 0.626 / 1.561 s measured.
  - The T = 2 miss of 0.07 s comes from the 50 % cut falling within ≈ 0.2 s of the onset knee. There a small shift of the onset or of the window's delivered fraction moves the median along the knee.
  - Bands: ±0.015 s at T < 1, ±0.03 s at T = 1, ±0.10 s at T = 2.
- **The bill:** A − B′ equals μ̂·(c − x̂·w_end) + κ_r·ΔN_resend within ±250 units, with κ_r = 0.065 and ΔN_resend read from the run.

#### 13.9.6 The fresh middle-price row: OV-long-q at δ = 0.118 (written before any run)

**Why δ = 0.118.** The shape items read inside A's paired window, which starts at ≈ 2.9 / 3.9 / 6.0 / 11.0 s for T = 0.4 / 0.6 / 1 / 2 (A's fill + 1 s, independent of δ). Two constraints:
- **Items 2 and 3 need at least 3 windows (1.5 s) between the window start and the onset,** plus a margin over the onset's ±8 % band.
  - At T = 0.4 that means s_b ≥ 3.12 s plus the margin, so δ ≤ 0.133.
  - At δ = 0.118 the third pre-onset window ends 0.38 s before the predicted onset, outside its ±0.28 s band.
- **Item 4 at T = 2 needs tail windows:** t₀ + 2·s_b = 35.4 s ≤ 39.6 s, which gives 8 windows.
- **The earlier drafts are withdrawn:**
  - δ = 0.3 put every onset before the window start;
  - δ = 0.125 left only 0.09 s of margin at T = 0.4.

**The cell.** OV-long's link, load, units and τ = 0.4 s, at δ = 0.118.
- **The rate law there:** β = 0.314 and r(0.118) = 0.049. The clamp takes r to ≈ 0 under overload, so x̂ ≈ 1.235, μ̂ ≈ 9 695, R ≈ 0.104 s, ô ≈ 0.095 s and t₀ ≈ 1.28 s, as in OV-long-m.
- **Rows:**
  - A and B′ at T ∈ {0.4, 0.6, 1, 2, ∞}, H = 0, 6 seeds;
  - **its own A/A pair** (A at T = 0.4 against its phase variant, 2 × 12). Its per-window floor sets item 2's bar;
  - today's Realtime at δ = 0.118, both arms, 3 seeds, fresh;
  - ADR-0084 and Bulk reused by fingerprint (§13.6).

**B′ predictions.** They come from the corrected model, which reproduces OV-long-m's rows: the p50 values of §13.9.5, the item 3 statistic within 7 %, and share 0.799 against 0.799 at T = 0.4. Item 2 and the share use the resend term (≈ 0.0018 where protected). p50 is on the A pairing.

| T | s_b | `onset_t` | pre-onset windows; item 2 deficit | item 3 statistic | tail windows | steady share | on time (0.4 s) | p50, A pairing | A − B′ whole-run (units) |
|---|---|---|---|---|---|---|---|---|---|
| 0.4 | 3.50 s | 4.78 s | 3; 0 (unprotected) | 0.021 | 62 | 0.799 | = share | 0.184 s | 2 390 + 680 = 3 070 |
| 0.6 | 5.20 s | 6.48 s | 4; 0 (unprotected) | 0.028 | 55 | 0.797 | 0.67 | 0.292 s | 3 660 + 680 = 4 340 |
| 1 | 8.59 s | 9.87 s | 7; 0.0018 | 0.032 | 42 | 0.792 | 0.14 | 0.578 s | 5 510 + 680 = 6 190 |
| 2 | 17.1 s | 18.3 s | 14; 0.0018 | 0.035 | 8 | 0.787 | ≈ 0 | 1.51 s | 7 060 + 680 = 7 740 |
| ∞ | — | — | — | — | — | = A | | | 0 |

- **Bands:**
  - shares ±0.002;
  - p50 ±0.015 s at T < 1, ±0.03 s at T = 1, ±0.10 s at T = 2 (the knee, §13.9.5);
  - s_b ±8 %; item 3 ±15 %; item 4 ±3 % per window;
  - item 2 at the cell's own A/A floor; the bill ±250 units.
- **Item 1:** s_b(T = 2)/s_b(T = 0.4) = 4.87 ± 10 %.
- **The residual's tests are item 2 at all four T.**
  - At T = 1 and T = 2, a reading of 0.0018 within the floor would mean OV-long-m's excess was specific to that cell. A reading of ≈ 0.0035–0.005 would mean the δ-specific excess is real and grows with c/x, and it goes into the derivation owed in §13.9.5.
  - At T = 0.4 and 0.6 the prediction is 0. A reading like OV-long-m's 0.0013 would be the unprotected excess recurring.

**Reading (registered before any run).**
- **The best point is T = 0.4.**
- **Against the stored arm** (its pairing starts at ≈ 2.7 s; B′'s p50 there is 0.184 s): share −0.009 ± 0.002, at the ≈ 0.0096 bar; p50 +0.012 ± 0.015 s against a ≈ 0.0086 bar. **Predicted: "worse"** (or "equivalent" at the low end of both bands).
  - 5.2·s_b = 18 s here, so R1's delay gain lands too late to beat the stored arm's flat 0.172 s on the window p50.
  - This is the R1 limit of §13.9.5, at a second δ.
- **Against the engine-queue arm:** share −0.010, p50 −0.55 s, on time +0.80. **Predicted: "a trade."**
- **The cell confirms the corrected tests if all of these hold:**
  - items 1, 3 and 4 at every T;
  - item 2 within its floor at every T (the residual's test);
  - the bill and p50 in their bands.
- **Q33, Q34 and Q24 stay open.**

### 13.10 The pre-onset deficit, derived: the onset read in hand-over time, and the hole account (2026-11-26; post-data, no change to the law)

**Source.** `tools/toy/results-confirm13q.md` (branch `toy-stage3e` at `a3a83c13`) and the runs under `out3e/confirm/runs`:
- OV-long-q's rows (6 seeds, resend gauge on);
- OV-long-m's stored rows (6 seeds) and their RESEND-GAUGE reruns (3 seeds, identical to the stored runs);
- two seed-0 pairs of OV-long-q (T = 0.4 and T = 2), rerun on the host to keep per-seq arrays and to log repair spans. They read only.

Scratch scripts, in the session scratchpad:
- `item2_account.py`: the eight item 2 rows below, from one script;
- `p7.py`: the steady share and the bill;
- `c1.py`–`c4.py`: the seq-space and fine-grid checks;
- `r2.py`: the repair spans.

**The finding of §13.9.6, restated.**
- Item 2 read 0.0047 and 0.0077 at T = 1 and 2, against 0.0018 registered. At T = 0.4 and 0.6 it read ±0.001 around the resend term.
- The T = 2 steady share read 0.7891, against 0.787 ± 0.002.
- The bill's miss drifted with T: −18, −56, −152, −190 units.

#### 13.10.1 The mechanism

**1. The onset is a dequeue-time event, but the reader bins by hand-over time.**
- `confirm_read.make_series` puts each unit in the 0.5 s window of its hand-over time h. The cap acts at the dequeue, at time τ = h + w(τ), with the head at the cap (§13.9.2).
- So the unit at the head at the onset instant t_on was handed over at t_on − c/x̄. Every unit handed over in [t_on − c/x̄, t_on] is dequeued after the onset and meets the descending cap.
- **So the first c/x̄ seconds of the descent's shedding land in hand-over windows before the onset.** That is 1.53 s of windows at T = 2, 0.72 s at T = 1, 0.40 s at T = 0.6 and 0.24 s at T = 0.4.
- **Witnesses:**
  - **Where neither build resends, A and B′ are identical by send time before the onset.** In seed 0 at T = 0.4, their send times agree seq by seq up to the first resend at 5.99 s. (Where B′ resends, its first-send rate is lower by the resends, 9 639 against 9 948/s at T = 2; that is the steady term below, not the shift.)
  - **On a 0.05 s grid of hand-over time** (seed 0), B′'s sent fraction steps down where the band starts, and A has no step:

    | T | step in B′'s sent fraction | at | predicted t_on − c/x̂ |
    |---|---|---|---|
    | 2 | 0.80 → 0.77 | 16.80 s | 18.316 − 1.531 = 16.785 s |
    | 0.4 | 0.83 → 0.80 | 4.50 s | 4.736 − 0.241 = 4.495 s |

  - **Per seed, the pre-onset deficit sits in the windows inside the band** (≈ 0.03 each). Outside the band it is ≈ 0.001 at every T (table in §13.10.3, "clear of the band").
- **The cap sheds nothing extra before the onset.** The band's shed is the descent's own, and moving it in hand-over time leaves the whole-run bill unchanged. Item 2, as registered, tested a quantity that the binning moves. What is lost before the onset is only the steady term d_ss below.

**2. The steady part is a hole account, and it is not one constant per resend.**
- **Premises:**
  - loss is iid: first sends are lost at p₀ and copies at p_c;
  - every arriving copy that is not a duplicate fills a hole (the resend gauge's `late` and `other` classes are 0, and so is `qdrop`).
- Under these, a build's delivered rate is, exactly in expectation,

```text
   delivered/s  =  F·(1 − p₀)  +  S·(1 − p_c)  −  dup  +  dec ,       F = C − S − P
```

- Differencing the two builds at equal link capacity C gives the steady deficit:

```text
   d_ss  =  [ ΔS·(p_c − p₀)  +  ΔP·(1 − p₀)  +  Δdup  −  Δdec ] / λ          Δ = B′ − A, rates per second
```

- **It explains §13.9.5's κ_r.**
  - Cell I2 (`toy.CELLS`) declares p₀ = 0.03 and p_c = 0.10. So a resend displaces a first send worth 0.97, and fills a hole with probability 0.90.
  - At r = 0 (OV-long-v, where ΔP = Δdup = Δdec = 0) that gives κ_r = p_c − p₀ = 0.07 exactly, against a measured fill of 0.931–0.935.
- **It corrects §13.9.3's split** ("ε ≈ 0.03 is the resend itself being lost; the other ≈ 0.04 is not separated").
  - The copies are lost at p_c = 0.10, and the gauge reads lost/n = 0.096. There is no accounting hole.
  - Where repair runs, κ_r = d_ss·λ/ΔS is 0.040–0.064 per row. Fewer repairs (ΔP < 0) and the decode–duplicate pair (Δdec ≈ +32/s, Δdup ≈ +27–39/s) move it. The constant 0.065 fits only at T = 2.
- **Where neither build resends** (T = 0.4, before the onset), **d_ss is a repair-span effect.** This is the 0.001 that §13.9.3 called "unprotected".
  - `stage_repair` cuts a span at the worth edge, a + ô < T (`span_edge_ok`). A's units are sent at age c = T − R, so only seqs sent within R − ô ≈ 9 ms of the staging survive the cut.
  - So A's spans hold ≈ 83 members (logged). B′'s younger units leave the full A* = 200.
  - With no resends, an equation decodes alone only if it holds exactly one unknown: P₁(n) = n·p₀·(1 − p₀)^(n−1). That is 0.22 at n ≈ 80 and 0.014 at n = 200 (logged: 0.22 and 0.009).
  - So A decodes 10.7/s from its 52.7 repairs/s, and B′ decodes 0.5/s. The difference is 0.0009 of λ.
  - **This is a second amendment to "the free band costs nothing"** (§13.1).
  - It is a property of the repair span, not of w: A* ≫ 1/p₀ = 33, so a full span decodes poorly on its own.

#### 13.10.2 The formula

```text
   d₂  =  d_ss  +  (F_B/λ) · ( w(τ₁) − w(τ₂) ) / L ,        τᵢ = hᵢ + w(τᵢ) ,   L = h₂ − h₁
```

- **[h₁, h₂] is item 2's set of hand-over windows** (§13.9.5). It runs from the start of the A-paired window to the end of the last window that ends at or before the seed-mean onset.
- **w is the law of §13.3.** The second term is exact for a head held at the cap. Units handed over in [h₁, h₂] are dequeued over [τ₁, τ₂], and F_B of them are sent per second during that time.
- **Before the onset the second term is 0 in expectation.** The cap c/x̂ only fluctuates with x̂, and that fluctuation is item 2's per-seed noise. Evaluated on each run's own cap, the term correlates 0.67–0.88 with the per-seed deficit at T ≥ 1 in OV-long-q.

**The closed form when h₂ ≤ t_on.** Over the band the descent is near y = 1, so

```text
   d₂  ≈  d_ss  +  D₀ · ℓ / L ,     D₀ = (F_B/λ) · g/(1 + g) ,   g = c/(2·x̄·s_b) = δ·c / (2·x̄·(c + x̄·ô)) ,   ℓ = [ h₂ − max(h₁, t_on − c/x̄) ]⁺
```

- D₀ is §13.5's post-onset deficit at the onset, (μ/λ)·|w′|/(1 + |w′|) with |w′| = (c/x̄)/(2·s_b).
- ℓ is the overlap of the item 2 windows with the band [t_on − c/x̄, t_on].

**Shape (read before any number).**
- **Units:** g is [1] (δ [1] · c [s] / [s]), and so is ℓ/L.
- **Direction:** D₀ rises with δ and with c.
- **Size:** ℓ ≤ c/x̄. It is 0 whenever c/x̄ < t_on − h₂, and t_on − h₂ is always less than one window (0.5 s).
  - That is why T = 0.4 and 0.6 read ≈ d_ss, with noise of either sign.
  - At T = 1 and 2, item 2 reads several times d_ss.

**The closed form of d_ss.**
- **At r = 0:** d_ss = (p_c − p₀)·S/λ.
- **Where neither build resends:** d_ss = r_P·(1 − p₀)·[P₁(n_A) − P₁(n_B)]/λ, with
  - n_A = F_A·(R − ô) − D,
  - n_B = min(A*, F_B·(R − ô + c·(1 − 1/x̄)) − D).
  - On OV-long-q's inputs that is 0.00087, against 0.00089 from the measured rates.
- **In between** (every row where B′ resends before the onset, T ≥ 0.6 here), ΔS, ΔP, Δdup and Δdec are measured per row. There d_ss closes on measured rates; it is not an ex-ante prediction.

| symbol | provenance |
|---|---|
| p₀ = 0.03, p_c = 0.10 | declared: cell I2 (`toy.CELLS`), the loss of first sends and of copies |
| C = 10 000/s, λ = 12 000/s | declared: OV-long's link capacity and hand-over rate |
| T, δ | declared dials |
| c, x̄, ô, R, t₀, s_b, t_on = t₀ + s_b | the law's measured inputs (§13.3); registered values in §13.9.6 |
| t_L, w_end = w(t_L) | t_L: the last hand-over (declared by the cell: 480 000 units at λ); w_end: the law at t_L (derived) |
| w(τ) | the law of §13.3; equal to `cap_series` to 10⁻⁴ (§13.9.2) |
| h₁, h₂, L | declared by the test: the item 2 reader's window rule (§13.9.5) |
| F_B = C − S_B − P_B, F_A = C − P_A | derived from C and the measured rates |
| S, P, dup (per 0.5 s), dec (per 1 s) | measured: the resend gauge's series and `rep3e.series.decoded`, over the whole seconds inside [h₁, t_on) |
| r_P = 52.7/s, A* = 200, D = 10 | measured: the repair rate, the `astar` series, and `delta_off` = ⌈rate·J⌉ with J = 1 ms declared |
| P₁(n) | derived: the binomial probability of exactly one unknown under iid loss (cell I2 is iid) |
| D₀, g, ℓ | derived from the law (above) |

#### 13.10.3 Predicted against measured

**Item 2 as the reader computes it:**
- "Registered inputs" puts §13.9.6's x̂, R, ô and t₀ into w. "Seeds" uses each seed's own t₀ and s_b.
- d_ss comes from each row's own rates. OV-long-m's come from its RESEND-GAUGE reruns.
- ± is the seed standard error of the measured mean.

| cell | T | c/x̄ (s) | band ℓ (s) | d_ss | predicted d₂, registered inputs | predicted d₂, seeds | measured | clear of the band (measured) |
|---|---|---|---|---|---|---|---|---|
| OV-long-q | 0.4 | 0.239 | 0 | 0.0009 (decode term) | 0.0009 | 0.0009 | 0.0010 ± 0.0003 | 0.0009 ± 0.0005 |
| | 0.6 | 0.401 | 0 | 0.0011 | 0.0011 | 0.0011 | 0.0008 ± 0.0005 | 0.0008 ± 0.0005 |
| | 1 | 0.724 | 0.38 | 0.0011 | 0.0044 | **0.0047** | **0.0047 ± 0.0004** | 0.0011 ± 0.0005 |
| | 2 | 1.532 | 1.22 | 0.0017 | 0.0079 | **0.0080** | **0.0077 ± 0.0005** | 0.0012 ± 0.0010 |
| OV-long-m | 0.4 | 0.239 | 0 | 0.0009 (decode term) | 0.0009 | 0.0009 | 0.0012 ± 0.0003 | 0.0012 ± 0.0003 |
| | 0.6 | 0.401 | 0.01 | 0.0011 | 0.0011 | 0.0012 | 0.0011 ± 0.0003 | 0.0013 ± 0.0004 |
| | 1 | 0.724 | 0.32 | 0.0010 | 0.0027 | 0.0027 | 0.0025 ± 0.0002 | 0.0006 ± 0.0002 |
| | 2 | 1.532 | 1.12 | 0.0016 | 0.0050 | 0.0050 | 0.0052 ± 0.0002 | 0.0018 ± 0.0005 |

- **Every row is within one seed standard error:** the largest |measured − predicted|/se is 0.96 (OV-long-m at T = 0.4 and T = 1). That covers OV-long-q's total deficits at T = 1 and 2, the small values at T = 0.4 and 0.6, and OV-long-m's 0.0013 at T = 0.4 from §13.9.3 (0.0012 on this reader's windows).
- **OV-long-q at T = 2** reads 0.0077 against 0.0080. That is inside one seed standard error, but outside the registered A/A floor of 0.0001.
  - That floor does not bound the B′ − A noise. B′'s cap carries x̂'s noise, scaled by c/x̄, and A's cap does not (corrected test in §13.10.4).
- **The worst row is OV-long-m at T = 1, clear of the band:** 0.0006 ± 0.0002 against d_ss = 0.0010. It is not tuned; it is listed as open.
- **Item 3, read in hand-over time** (τ(h) as above), moves the measured/law ratio:
  - in OV-long-q at T ≥ 0.6: from 0.95–0.96 to 0.96–0.98;
  - in OV-long-m: from 0.87–0.99 to 0.91–1.01.

**The steady share and the bill, closed on the same account** (OV-long-q; `p7.py`).

**The paired-window share** is

```text
   B′ − A  =  −[ d_ss  +  (F_B/λ)·(w(τ₁) − w(τ₂))/L  −  (1 − F_B/λ)·(h₂ − (t_L − w_end))⁺/L ]
```

- d_ss is taken from the pre-onset rates before the band, and from the post-onset rates after it.
- **The last term is the end flush.** The units handed over in the last w_end are all sent (§13.1). At T = 2 that covers the window's last 0.44 s (from t_L − w_end = 39.06 s to h₂ = 39.5 s), since w_end = 0.94 s is longer than τ = 0.4 s.

| T | 0.4 | 0.6 | 1 | 2 |
|---|---|---|---|---|
| B′ − A predicted | −0.0059 | −0.0085 | −0.0126 | −0.0157 |
| B′ − A measured | −0.0058 | −0.0084 | −0.0126 | −0.0156 |

- **So the T = 2 share is 0.7890 predicted, against 0.7891 measured.**
- The registered 0.787 left out the flush (+0.0031), and used μ̂/λ where F_B/λ belongs.

**The bill** is

```text
   A − B′  =  F_B·(c − c/x̄)  +  F_B·(c/x̄ − w_end)  −  (λ − F_B)·w_end  +  λ·Σ d_ss·span
```

- **Its terms,** in order: the free band at the start, the descent, the end flush, and the hole account per phase.
- The first three sum to F_B·c − λ·w_end. That equals §13.1's fluid bill μ̂·(c − x̂·w_end) only when μ̂ = F_B and x̂ = λ/F_B; here μ̂·x̂ ≈ λ, but μ̂ exceeds F_B by 50–60/s.

| T | 0.4 | 0.6 | 1 | 2 |
|---|---|---|---|---|
| miss, this form (units) | +41 | +58 | −1 | +21 |
| miss, §13.9.5's form (units) | −18 | −56 | −152 | −190 |

- **The drift is gone, and it sat in the fluid term.** With the whole-run hole account on §13.1's μ̂ form the misses are still +28, +48, −65, −142: the drift remains. The fluid term's rate on c is the cause: (μ̂ − F_B)·c is ≈ 18 / 26 / 47 / 97 units at T = 0.4 / 0.6 / 1 / 2, growing with c.
- Replacing the constant κ_r = 0.065 by the hole account moves the four misses by +46 / +104 / +87 / +48 units: an offset with no trend in T. After the onset B′ resends at 313–319/s at every T and d_ss is 0.0015–0.0017; before the onset at T ≤ 1 it is 0.0009–0.0012.
- **The four-term form was chosen after seeing the misses.** Its terms are each derived (above), but this is not a registered prediction.

#### 13.10.4 What it changes

**The law (B′, §13.3): unchanged.**
- The mechanism moves the descent's shed in hand-over time. It leaves the total as §13.1 and §13.5 give it.
- The steady part is the accounting of build A's resend and repair machinery, not a term of w.
- **No registered rerun is required.** The confirmation rows already measure every quantity the formula reads.

**The tests change: item 2 and its bar, item 3, the steady share and the bill.** These are post-data on OV-long-q and OV-long-m. They apply to the next row that reads them.
- **Item 2:**
  - Read d₂ with §13.10.2's formula, on registered inputs, with d_ss from the row's own rates.
  - Or read it on the windows clear of the band (h + 0.5 ≤ t_on − c/x̄), where it equals d_ss.
  - **The bar is two seed standard errors of the per-seed B′ − A mean, not the A/A floor.**
    - The floor is the p95 of |A − A′| in a row with no resends and no x̂-dependent cap.
    - It read 0.0001–0.0004, against B′ − A seed errors of 0.0002–0.0010.
- **Item 3:** the law's statistic is evaluated at τ(h), not at the window's own time.
- **The steady share:** the flush term is included, and F_B/λ replaces μ̂/λ.
- **The bill:** A − B′ = F_B·c − λ·w_end + λ·Σ d_ss·span (the four-term form above), with d_ss from the hole account per phase.
  - κ_r is withdrawn as a constant. It is p_c − p₀ at r = 0, and a per-row quantity where repair runs.

**Recommended, not done here: size the repair span against the loss rate.**
- **The span is too long for this cell.** The repair law's span, A* = ⌈rate·min(b·srtt, 2·srtt)⌉ = 200, is six times 1/p₀ here.
- In build A, the worth edge cuts it to ≈ 80 only because A's units are old.
- **A span law that reads p₀ would remove B′'s 0.0009 decode deficit at T = 0.4.** It would probably raise every design's decode rate there too.
- That belongs to the repair law (§3.3 and the paper's §5.3), with its own derivation and test.

#### 13.10.5 Still open

- **OV-long-m at T = 1, clear of the band:** 0.0006 ± 0.0002 against d_ss = 0.0010 from its own rates. That is 2 standard errors.
- **The pre-onset resend rate at T ≤ 1** reads 288–291/s, against 320/s at T = 2 and after the onset at every T.
  - The two rates match p₀·F (one resend per hole) and p₀·F/(1 − p_c) (resent until delivered).
  - That suggests a second resend fits before T only when the margin T − (c/x̄ + R + ô) exceeds the cooldown. This is consistent with the numbers, but it was not read from `protected()`.
  - d_ss takes the rate as measured either way.
- **Q33, Q34 and Q24 are unchanged.** The R1 limit of §13.9.5 stands: its share part is unchanged, and this section does not touch its delay part.

## 14. Revision 5: the mid-price loss against the no-queue arm, derived, and build B″ (2026-11-27; derivation, written before any run of B″)

**Why.** Against the fair old-design baseline (today's Realtime with no engine queue, the stored arm; `tools/toy/results-recount.md`), B′ reads **worse** in OV-long-m (δ = 0.1) and OV-long-q (δ = 0.118) at its best point T = 0.4: share −0.0090 / −0.0092 (bar ≈ 0.0096), p50 +0.026 / +0.012 s (bar ≈ 0.0086 s). Every other cell is equivalent or better. The owner's goal is "at least as good". This section finds the cause term by term and changes the law until the prediction says so, before any run.

**Inputs.** The stored runs of `results-confirm13.md` and `results-confirm13q.md` (the `toy-stage3e` store at `46d76096`), read only. Predictor: `tools/toy/rev5_predict.py` (reads only).

### 14.1 The cause, term by term (shape first)

At T = 0.4 the share gap is the sum of three terms. Each is checked in shape before its size.

```text
   B′ − stored  =  −[ P·(1 − p₀) − dec_only ] / λ          (1) repairs that displace first sends
                   −  S·(p_c − p₀) / λ                       (2) the resend hole account (13.10.1)
                   −  (F_B/λ) · ( w(τ₁) − w(τ₂) ) / L        (3) the cap's descent inside the window (13.10.2)
```

**(1) Repair displacement. This is the whole of A's gap to the stored arm.**
- Under overload the intake is backlogged. Every repair takes the link slot of a first send, and that first send's unit is shed at the intake instead. A first send is delivered with probability 1 − p₀ = 0.97; a repair recovers at most one unit, and here far less.
- The clamp `r_eff = min(r, spare⁺)` does not prevent this. A store-paused sender sends a first send whenever O < B, so `spare = (B − in_flight)/in_flight` is a small positive sliver at many first sends.
  - A sends 2 284 repairs per run (57/s) at δ = 0.118, with `spare_bind` at 0.991. B′ sends 2 064.
  - The stored arm has no pause. Its in_flight exceeds B, so spare < 0, and it sends 195.
- **Shape:** the term must vanish at r = 0. In OV-long-v (δ = 0.005, r = 0), A − stored is −0.00005 and B′ − stored is −0.0017, which is term (2) alone (13.9.3). It does vanish.
- **Size:**
  - A at δ = 0.118, T = 0.4: (2 284 · 0.97 − 546)/480 000 = **0.00348**, against A − stored = **−0.00346** measured. Closed.
  - At δ = 50: (2 379 · 0.97 − 525)/480 000 = 0.0037, against −0.00345.
- The stored arm's own displacement is (195 · 0.97 − 109)/480 000 = 0.0002. The fix below therefore would not gain the baseline anything.

**(2) The resend account.**
- S ≈ 315/s after the onset at every T, and p_c − p₀ = 0.07. That is 0.0018 wherever units are protected (13.10.1).
- It is the cost of protecting young units in a cell that loses copies at 0.10. It is not a law term, and it is unchanged here.

**(3) The descent inside the window.**
- The free band and the ramp shed c/x̄ − w_end of queue wait during the window. In hand-over time that costs `(F_B/λ)·Δw/L` of share (13.10.2): 0.79 · (0.239 − 0.040)/36.9 = 0.0043 at δ = 0.118.
- **Shape:** the cost is set by how much of the band is shed between the window's ends, not by how fast it is shed. A faster ramp moves it only by the extra part of w_end it removes.
- At δ = 50 the same bill is paid before the window opens (s_b = 8 ms). That is why OV-long reads only terms (1) and (2).

**Sum at δ = 0.118:** 0.0041 + 0.0017 + 0.0043 = 0.010, against 0.0092 measured.

**The delay gap comes from the ramp's tail.**
- B′'s delay is w + ô, with ô ≈ 0.095 s (the store pause's link queue). The stored arm's is flat at 0.172 s (its 125 ms link buffer).
- The reader's p50 is the median over handed units, with undelivered units at +∞ (13.9.4). It is therefore the delay of the unit handed at h*, where h* is the time after which one half of the window's units are delivered: h* ≈ 16.5 s in a window of [2.7, 39.6] s.
- R1's cap there is `2·(c/x̄)/(1 + y)`, with y = t_ov/s_b ≈ 3.7 (δ = 0.1) or 4.4 (δ = 0.118). That gives 0.102 / 0.089 s, so p50 = 0.197 / 0.184 s, against 0.198 / 0.185 s measured.
- The onset s_b = (c + x̂ô)/δ does not set it, and neither does the free band c/x̄. The tail does (13.9.5, limit 1).

### 14.2 Fix 1: repair only into capacity the intake is not shedding for

**The sentence is the engine clamp's own: repair uses only spare capacity.** A unit the intake sheds is first-send demand the link did not serve. So the spare left for repair is the clamp's spare **net of the sheds**:

```text
   r_eff  =  min( r ,  ( spare − σ )⁺ ) ,        σ  =  n_shed(8·srtt) / n_first(8·srtt)
```

| symbol | provenance |
|---|---|
| r | the rate law (unchanged) |
| spare | the engine's `(cwnd − in_flight)/in_flight` (§3.3, unchanged). It is compared with r per first send, the engine's own convention |
| n_shed(8·srtt) | measured: the units the intake gave up (L1 at age ≥ T, and the dequeue expiry of §13.2 and §13.3) within the rate law's window, the window that λ̂ and r̂ already use |
| n_first(8·srtt) | measured: the first sends in the same window. It is ≥ 1 at a first send, so σ is finite |
| (·)⁺ | the clamp's existing max(·, 0). It gets a new count, `net_bind`: the first sends at which σ lowers r_eff below the shipped clamp's value |

**Shape.**
- **Units:** σ is sheds per first send, which is dimensionless and the unit of r.
- **Exactly the shipped clamp wherever nothing is shed in the window.** There σ = 0, and `spare − 0.0 = spare` bit for bit. This covers:
  - T = ∞ at every load: nothing is ever shed, so OV-long's T = ∞ row and the S5 ≡ Bulk gate are untouched, by arithmetic;
  - every headroom cell without an outage;
  - every row at r = 0 (OV-long-v, CLc-v, CL-long-v), since min(0, ·) = 0.
- **Under sustained overload,** σ ≈ (λ − F)/F ≈ 0.24 ≫ spare, so r_eff = 0. No repair displaces a first send.
- **Continuity:** continuous and non-increasing in σ. There is no threshold on δ, ρ, T or x̂, and nothing selects a code path.
- **Where it acts with headroom:** in an outage drain at finite T, while the backlog's head is expiring (CL, CL-long and CLw-long at T < ∞).
  - The same sentence applies there: a repair delays the queue by one slot, and so sheds one more unit.
  - But it breaks the B ≡ A identity there, so those cells are rerun in full (§14.5).
- **Fairness.**
  - It is a new-model law: only the new model sheds at its intake.
  - The baselines keep the shipped clamp. The stored arm's own displacement is 0.0002 (§14.1).

### 14.3 Fix 2: the ramp at the bet's own horizon

**The family.** Place §13.2's bet over a horizon s.
- The stake is λ(c/x̄ − w) units, lost if the overload ends within s.
- The gain if it persists is δ(c/x̄ − w)·s/d₁ in U.
- With d₁ = c/x̄ + ô, the odds are b = δs/(x̄d₁) = s/s_b.
- Gott gives the win probability p = P(S ≥ s | t_ov) = t_ov/(t_ov + s).

Kelly's fraction (Kelly 1956, f* = p − q/b) is then

```text
   f*(s)  =  t_ov/(t_ov + s)  −  ( s/(t_ov + s) ) · ( s_b/s )  =  ( t_ov − s_b ) / ( t_ov + s )
```

- f*(s) ≤ 0 for t_ov ≤ s_b at every horizon, so the onset is s_b whatever s is.
- **R1 is the case s = s_b,** the horizon at which the odds are even. §13.2 itself says "the mapping onto even money is not derived".
- **§13.2 fixes s.** It says: "Lowering the cap and raising it again before the end costs nothing … the decision has no commitment and is taken afresh at each instant." A bet re-placed at every instant has horizon s → 0, and

```text
   f*(0)  =  1 − s_b/t_ov  =  1 − 1/y ,        so        w  =  ( c⁺ / x̄ ) / max(1, y)            (R5)
```

- **The rest of §13.3 is unchanged:** expire the head u ⇔ a(u) + R ≥ T ∨ a(u) ≥ w, with c⁺ = max(T − R, 0), x̄ = max(λ̂/μ̂, 1) and y = δ·t_ov/(c⁺ + x̄·ô).

**Shape.**
- **Bit-identical to R1 wherever y ≤ 1.** There w = c⁺/x̄ exactly: `1/max(1, y)` is 1.0, and so is R1's `min(1, 2/(1 + y))`. This covers:
  - OV-long-v (`onset_bind` 1.000);
  - every headroom row (y_max ≤ 0.35);
  - T = ∞, where y = 0.0 and w = ∞. There is no division by zero, because max(1, y) ≥ 1.
- **Above the onset,** w = (c/x̄)·s_b/t_ov. The tail is exactly w·t_ov = (c/x̄)·s_b, half R1's.
- **Continuity and monotonicity:** continuous, with a kink at y = 1 (slope −1, against R1's −½). Non-increasing in δ, t_ov and x̄; non-decreasing in T. At ±2 % of δ, |Δw|/w ≤ 2 %.
- **Q33's criteria (§13.8)** are zero below the onset (which keeps Q34's 3× margin), no added constant, and holding more than the bang-bang optimum at every t_ov.
  - R5 meets all three, and is the fastest member of the Kelly family.
  - It remains a choice: Kelly's log-utility premise is mapped onto this bet. Q33 stays open, and R5 replaces R1 as its default.

**Neither fix is enough alone** (predictor, §14.4):
- with R5 alone, the share reads −0.0094 / −0.0095 at δ = 0.1 / 0.118, at the ≈ 0.0096 bar ("equivalent" and "undetermined" on the predictor's 3 seeds);
- with fix 1 alone, p50 stays at +0.012 / +0.026 s, which reads worse.

### 14.4 The predictor, and its calibration

**Build B″** = A + §13.3 with R5 (`wait_limit_form = "rev5"`) + §14.2 (`clamp_net = True`). Everything else is as in B′.

**The predictor** (`rev5_predict.py`) rebuilds each stored B′ run's per-window series:
- The law's inputs per dequeue window are the run's own `cap_series`.
- A unit handed over at h is dequeued at τ = h + w(τ). Its delay moves by w₅(τ₅) − w₁(τ₁).
- The units delivered per hand-over window scale by (1 − w₁′)/(1 − w₅′).
- After the run's first shed, every B′ repair becomes a first send delivered at 1 − p₀, less the decodes no resend would have replaced (the hole account below).

The rebuilt series are read with the registered reader against the stored rows.

**Calibration.** The cap transform alone takes R1 at δ = 0.1 to δ = 0.118, and is compared with the measured B′ at 0.118:

| T | 0.4 | 0.6 | 1 | 2 |
|---|---|---|---|---|
| share, transformed | −0.0091 | −0.0117 | −0.0158 | −0.0202 |
| share, measured | −0.0092 | −0.0117 | −0.0158 | −0.0180 |
| p50, transformed | 0.185 s | 0.298 s | 0.574 s | 1.488 s |
| p50, measured | 0.185 s | 0.297 s | 0.580 s | 1.483 s |

T = 2's share is 0.002 off, from the end flush, so its band is widened.

**After the advisor's review of this section's draft** (2026-11-27, before any B″ run):
- **R5's provenance in one line.** f = 1 − s_b/t_ov maximises Kelly's growth rate per second, G(f) = f/s_b + ln(1 − f)/t_ov, with the band as the bankroll:
  - per second of persistence, the shed fraction f earns f·δ/(x̄d₁) = f/s_b (in the band's own stake units);
  - at Gott's hazard 1/t_ov it loses the fraction f of the band;
  - G′(f) = 1/s_b − 1/((1 − f)·t_ov) = 0 gives f = 1 − s_b/t_ov (test `test_kelly_growth_optimum`).
  - Taking the band as the bankroll is the Q33 choice.
- **σ uses its own windows.** It does not use `rate_hat`'s queue, so it cannot move r̂ (§14.6).
- **The predictor's repair term** is closed on §13.10.1's hole account, not on a guessed decode loss:
  - added rate = [P·(1 − p₀) − dec + (dup_B′ − dup_A)]/t_last. That is B′'s repairs become first sends, and its decodes are lost except where a resend also reached the unit (the duplicates B′ has above A at the same seed, which a resend now fills).
  - It gives 36–40/s in OV-long-m and OV-long-q at T = 0.4, against the first draft's 50/s.
  - The first draft's form is kept as the band's upper edge (`--hi`).

### 14.5 Registration (written before any run of B″)

**The gauge-only pass** (reads only; `confirm_rev5.py --only GAUGE`).
- **What ran:** build A with `net_gauge` at the identity set's lifetimes, seeds 0–2, 54 runs.
- **Every run equals its stored A row** on every id3e key. The gauge decides nothing.
- **Where the net clamp would act:**

| cell | T | first sends at which it binds (`net_bind`, per run) | repair credits removed (per run) | stored repairs (per run) |
|---|---|---|---|---|
| CL-long, CL | 0.4 | 6 408–6 490 | 281–286 | 19 160 / 8 180 |
| CL-long, CL | 2, ∞ | 0 | 0 | |
| CLw-long | 0.4 | 5 489–5 581 | 314–319 | 15 900 |
| CLw-long | 2 | 6 348–6 417 | 264–267 | 13 100 |
| CLw-long | ∞ | 0 | 0 | |
| CLc, CLc-v, CL-long-v | every T | 0 | 0 | |

- So the identity B″ ≡ A is predicted in CLc, CLc-v and CL-long-v at every lifetime, and at T = ∞ everywhere.
- In the outage cells it is predicted wherever no shed occurs (CL and CL-long at T ≥ 2, before the drain), but not at T = 0.4, and not at CLw-long's T = 2.
- The rule acts in the drain, where the backlog's head expires.

**Builds and rows.**
- **B″:** as in §14.4.
- **A, B′ and every baseline:** the stored rows, read from a copy of the stage's store (the stored fingerprints are unchanged: §14.6).

| part | rows | runs |
|---|---|---|
| IDENT | B″ in CLc, CLc-v, CL-long-v at their B_T, seeds 0–2, traced, plus CL-long-v at T = 2, seed 11 (and its traced A) | 28 (+1) |
| OV-long-v | B″, 8 rows × 6 | 48 |
| OV-long | B″, 8 rows × 6 | 48 |
| OV-long-m | B″, 5 rows (H = 0) × 6 | 30 |
| OV-long-q | B″, 5 rows (H = 0) × 6 | 30 |
| CL-long, CL, CLw-long | B″ over build A's whole sweep (18 rows) × 12, read as the new curve with the registered matched-share reader against every baseline, ADR-0084 included | 648 |
| K-OV | B″ at T = 0.4 × 6, reported only | 6 |
| **total** | | **838 (+ doublings)** |

**Reading rules.** These are §12.2, §12.3 and §13.6's, unchanged:
- the same seeds and the same stored baselines;
- the paired steady window, the bars and the frozen A/A floors (`confirm_nf.json`, `confirm13_nf.json`, `confirm13q_nf.json`);
- the dominance reader fix of §13.6;
- matched share in the outage cells, and dominance in the overload cells;
- one doubling for an undetermined comparison (arms to twice their seeds, at most 24), read again after it.

**What "at least as good" means here.** It is decided per cell against both arms of today's Realtime:
- **pass:** the registered word is "dominates", "equivalent" or "better" on every readout;
- **an undetermined word after the doubling:** counts as a pass only if its interval lies entirely above −bar, so it cannot be worse beyond the bar. It is then reported as "not worse (undetermined)".
- Against ADR-0084 and Bulk, the words are compared with A's re-read words in each cell: a changed word there is reported and counts as a lost cell if it moves toward worse.

**Stop rules** (STOP5; a stop sends the law back to derivation):
1. **IDENT:** B″ ≢ A in any trace or key.
2. **OV-long-v:** B″ ≢ B′ on any id3e key at any row and seed. There r = 0 and y ≤ 1 throughout, so both fixes are inert by arithmetic.
3. **CL, CL-long, CLw-long:** B″ ≢ A at any row whose gauge pass read `net_bind` = 0 (T = 2 and ∞ in CL and CL-long, T = ∞ in CLw-long). Also the T = ∞, H = ∞ row ≢ Bulk.
4. **§12.1's absolutes:** every new-model run finishes, and l1, commit, worth, carrier and eligibility violations are 0.

**Predictions** (`rev5_predict.py`, centre; band edge from `--hi` and the calibration). Steady readouts on the A-paired or Realtime-paired window, as each comparison reads.

*OV-long-m (δ = 0.1) and OV-long-q (δ = 0.118), B″ at its best point T = 0.4, against today's Realtime:*

| cell | against | share | on time | p50 difference (positive: B″ faster) | B″ p50 | predicted word |
|---|---|---|---|---|---|---|
| OV-long-m | stored arm | −0.0061 (band −0.0080 to −0.0045) | = share | +0.012 s (band −0.003 to +0.027) | 0.161 s ± 0.015 | **dominates** if the p50 lead clears the 0.0086 s bar, else **equivalent**; an undetermined p50 is doubled |
| OV-long-m | engine-queue arm | −0.0069 (−0.0088 to −0.0053) | +0.80 | +0.57 s | | **dominates** |
| OV-long-q | stored arm | −0.0062 (−0.0081 to −0.0046) | = share | +0.022 s (band +0.007 to +0.037) | 0.150 s ± 0.015 | **dominates** (equivalent at the band's low edge) |
| OV-long-q | engine-queue arm | −0.0067 (−0.0086 to −0.0051) | +0.80 | +0.58 s | | **dominates** |

- Against ADR-0084 and Bulk: a trade, as before (share −0.19, on time +0.8).
- **Not worse in any case.** The share's whole band lies inside the ≈ 0.0096 bar, and the p50 band's lower edge is above −0.0086 s.

*The other lifetimes* (steady share and p50 on the stored-arm pairing, B″ − A share on the A pairing; bands ±0.002 on shares, p50 ±0.015 s at T < 1 and ±0.03 s at T = 1; T = 2 ±0.004 and ±0.10 s, where the calibration misses the end flush):

| cell | T | B″ steady share | B″ p50 | B″ − A share | B″ − B′ share (stored arm pairing) |
|---|---|---|---|---|---|
| OV-long-m | 0.6 | 0.7989 | 0.255 s | −0.0060 | +0.0022 |
| | 1 | 0.7936 | 0.520 s | −0.0114 | +0.0003 |
| | 2 | 0.7896 | 1.595 s | −0.0164 | −0.004 |
| OV-long-q | 0.6 | 0.7987 | 0.231 s | −0.0062 | +0.0023 |
| | 1 | 0.7930 | 0.461 s | −0.0121 | +0.0006 |
| | 2 | 0.7881 | 1.370 s | −0.0179 | −0.002 |

- At T ≥ 1 R5 sheds more of the band inside the window than R1, so the share falls by up to 0.004 against B′, while p50 falls by 0.04–0.12 s.
- These rows are not the best point. They decide nothing, but are read against their bands.
- **Shape, read per window:**
  - item 1 (the onset, s_b(2)/s_b(0.4) = 4.87 ± 10 %) is unchanged;
  - R5's tail is w·t_ov = (c/x̄)·s_b within 3 % per window past 1.05·s_b (median, `tail_check`);
  - `onset_t` is in §13.9.6's bands (the onset is the same instant under R1 and R5).

*OV-long (δ = 50), best point T = 0.4.* From B′'s measured row plus the repair term: the stored rows' displaced repairs are 2 067 per run, decoded 1 822, with duplicates above A.
- **Predicted:** share −0.0016 against the stored arm (band −0.004 to 0), p50 +0.078 s (B′'s, ± 0.005).
- **Dominates both arms.** The cap's halving at δ = 50 moves p50 by under 2 ms.
- The predictor's T = 2 whole-run figure is a transform artefact (end windows) and is not used.

*OV-long-v.* **B″ ≡ B′ bit for bit** (stop 2), so the registered words (equivalent to both arms) carry.

*IDENT.* **Identical** at every row, including CL-long-v seed 11.

*CL-long, CL, CLw-long.*
- **Identical to A** where the gauge read 0 (stop 3).
- **Where it binds,** B″'s whole-run delivered and on time rise by about the removed repairs that would not have decoded: 0.8 × the credits removed / N. That is **+0.0011** (CL-long, T = 0.4), **+0.0022** (CL, T = 0.4), **+0.0015 / +0.0013** (CLw-long, T = 0.4 / 2), each ± 0.0010. Recovery is within 0.1 s of A.
- **Every registered word against every baseline is unchanged from A's re-read words** (today's Realtime: on time shown better and recovery equivalent in CL-long and CLw-long; ADR-0084 and Bulk as re-read). The curve moves by less than the bars (0.0038–0.0075) everywhere.
- **The marginal words.** ADR-0084 at ρ ≥ 0.99 in CL-long reads equivalent, and CL at ρ = 1 reads undetermined with its doubling owed. These move by at most the shift above, and that shift favours B″. Any change in them is reported.

*K-OV* (reported only): B″ 0.71–0.73 delivered, p50 0.15–0.19 s. The stored B′ sends 15 repairs and decodes 4.5 per run, so the net clamp's effect is ≤ 0.003.

### 14.6 Mechanics

- **Fingerprints.** `clamp_net` and `net_gauge` are in `batch3e.REV4_FIELDS`, so they are left out of the hash at their defaults. Rerunning one stored B′ row (K-OV) and one stored Realtime row (CL, δ = 50) reproduced them key for key, on this Windows host and in the Linux container used for the runs.
- **σ's windows.** σ keeps its own deques of shed and first-send times, so `rate_hat`'s queue and r̂ are untouched. The gauge pass's 54 runs equal the stored A rows.
- **Tests** (`test_toy2.Rev5Law`):
  - R5 is inert at T = ∞, never NaN, and exact at headroom;
  - R5 ≡ R1 wherever y ≤ 1;
  - the tail w·t_ov = (c/x̄)·s_b, and the onset slope −(c/x̄)/s_b (R1: half);
  - the Kelly growth optimum;
  - monotone in δ, t_ov, x and T, and continuous at each preset to within 2 %;
  - both laws branch-free;
  - the net spare is exact with no sheds;
  - fingerprints;
  - the gauge changes no decision (trace equal) and the rule executes under overload (`net_bind` > 0, fewer repairs);
  - B″ ≡ A at T = ∞ and in a cell without sheds.

### 14.7 Result (2026-11-27; post-data, `tools/toy/results-rev5.md`)

**Verdict: against both arms of today's Realtime, B″ is at least as good in every cell run**: the eight cells of §12 and both mid-price cells. It is **not** shown for every δ: below δ ≈ 0.078 it is predicted worse on delay (§14.8).
- **OV-long-m** goes from "worse" (B′) to **dominates**: share −0.0063, p50 0.0127 s better, against the stored arm.
- **OV-long-q** goes from "worse" to **dominates**: share −0.0065, p50 0.0224 s better.
- **Against the engine-queue arm, both dominate.**
- **OV-long** still dominates. Its share gap to the stored arm shrinks from −0.0051 to −0.0019, which is §14.1's term (1), removed.
- **OV-long-v** is bit-identical to B′ (48 of 48 runs).
- **CLc, CLc-v and CL-long-v** are identical to A (IDENT, 28 of 28, traces).
- **CL, CL-long and CLw-long** were rerun in full, with every Realtime word unchanged:
  - B″ ≡ A wherever the gauge read 0, including the Bulk identity;
  - whole-run delivered is +0.0016 / +0.0032 / +0.0004 at T = 0.4.

**Every registered prediction at the best points held,** as did the mid-price levels at every T and R5's tail (within 1 % per window).

**Misses** (detail in the results file):
- CLw-long's gain is about a quarter of the predicted size.
- OV-long-q's T = 2 share sits on its −0.004 edge.
- Five ADR-0084 words in CL and CL-long moved from "equivalent" to "undetermined" after the doubling. They moved toward better, and every interval lies above −bar.
- CL's owed doubling at ρ = 1 has run, and it stays undetermined toward better.

**The cost B″ pays.**
- **At T ≥ 1 at mid price,** R5 sheds more of the band inside the window: the steady share is up to 0.006 below B′'s at T = 2, for a p50 0.10–0.12 s lower. Neither row is the best point.
- **The design trade is unchanged:** share −0.19 against ADR-0084 and Bulk under overload, for on time +0.80.

**Open, unchanged by this run.**
- **Q24:** U read as a flow.
- **Q33:** R5 replaces R1 as the default; it is still a choice of Kelly's premise.
- **Q34:** the x̂ → 1⁺ edge, unchanged because the onset is unchanged.
- **The engine side of the net clamp.** Porting it needs an engine source for σ: the count of units the sender gives up at its intake. The engine was not read for it here.

### 14.8 The boundary the fix moves, and a row below it (2026-11-27; written after §14.7, before the row runs)

**The fix moves the mid-price loss; it does not remove it.**
- §14.1's delay form at the best point T = 0.4 predicts B″'s reader p50 as ≈ ô + (c/x̄)·s_b/t_ov* ≈ 0.095 + 0.0065/δ s. The measured values are 0.160 s at δ = 0.1 and 0.150 s at 0.118.
- Against the stored arm's flat 0.172 s and its 0.0086 s bar, the predictor's cap transform of the stored B′ rows (`rev5_predict.transform(…, delta_new=δ)`, with the repair term), read against the δ = 0.1 Realtime row, gives:

| δ | 0.03 | 0.05 | 0.07 | 0.076 | 0.08 | 0.09 | 0.1 (measured) |
|---|---|---|---|---|---|---|---|
| share against the stored arm | −0.0048 | −0.0055 | −0.0058 | −0.0059 | −0.0059 | −0.0060 | −0.0063 |
| p50 against the stored arm (positive: B″ faster) | −0.138 s | −0.053 s | −0.016 s | −0.009 s | −0.005 s | +0.005 s | +0.013 s |
| word | worse | worse | worse | worse | equivalent | equivalent | dominates |

- So B″ reads "dominates" for δ ≳ 0.095, "equivalent" for about 0.078–0.095, and **worse on delay below δ ≈ 0.078**. Its share stays inside the bar throughout.
- At δ = 0.1, "dominates" rests on p50 alone, 4 ms over the bar at 3 seed pairs, as OV-long's did in the recount.
- Below δ = 0.005, the video price, the verdict does not read delay (§12.3). The band in which delay is read and B″ is predicted worse is therefore about **0.005 < δ < 0.078**.

**Why it is not fixed here.**
- **The structural reason:** U holds the reserve c/x̄ until the onset s_b = (c + x̄ô)/δ, the throughput it would forfeit if the overload ended. Today's stored arm holds no reserve. A dominance reading on a 40 s window cannot price the reserve (§13.4, Q32).
- **Even the U optimum, bang-bang at s_b** (inadmissible as a mode switch), loses on delay once its onset passes the reader's median point: s_b ≳ 15 s, which is δ ≲ 0.03.
- **Between that and δ ≈ 0.078, a faster relaxation could win.** But R5 is the fastest member of the Kelly family (§14.3). Anything faster needs an added constant (R3's width) or a step. So the region is the Q33 choice, and it stays an open owner question.
- **Below δ ≈ 0.03,** no shed law that U accepts beats the stored arm's delay inside 40 s. That is Q32: should a reserve U values be held at all when the reading cannot see its worth?

**The row (registered here, before it runs).** OV-long-c is OV-long's link, load, units and τ = 0.4 s, at δ = 0.05.
- **Runs:** B″ and A at T = 0.4, 6 seeds; today's Realtime at δ = 0.05, both arms, 3 seeds, fresh.
- **Reading:** dominance at T = 0.4, the best point at every other price here. The A/A floor is OV-long-q's, which has the same link, load and T.
- **Predicted, against the stored arm:**
  - share −0.0055 ± 0.002, which is equivalent;
  - p50 −0.053 ± 0.015 s, worse beyond the bar;
  - B″'s p50 0.225 ± 0.015 s;
  - **word: worse.**
- **Predicted, against the engine-queue arm: dominates** (on time about +0.80, p50 about 0.5 s better).
- **If the row reads not worse,** the boundary sits lower than the transform puts it, and that is reported as a misprediction.

**Two §14.7 statements made precise.**
- **The net clamp binds by design under overload.** Over the dequeues of each finite-T overload row, its bind fraction (`net_bind`/first sends) is 0.75–0.91 in OV-long-m and OV-long-q, and 0.91 in OV-long.
  - The rest are first sends before the run's first shed, or first sends where the shipped clamp already gives 0.
  - Repairs fall from about 2 060 to about 240 per run.
  - **Proposed ledger verdict:** "binds by design: under sustained overload no repair displaces a first send". It is pinned exactly where the sentence says repair has no spare. It is not degenerate, because σ = 0 wherever nothing is shed.
  - In K-OV the fraction is 0.03–0.05, since the shipped clamp already sends little there.
- **The identity in CLc, CLc-v and CL-long-v holds beyond the identity set.**
  - The stored A rows of CLc and CLc-v show 0 intake sheds at every row and seed (72 and 96 runs), so σ = 0 there by arithmetic.
  - CL-long-v sheds in its drain, but r = 0 at δ = 0.005, so min(0, ·) = 0. And y ≤ 1 throughout, so R5 ≡ R1.
  - So B″ ≡ A at every row of the three cells, not only at the 3 × 3 identity set.

**The outage cells' cost, stated in full.**
- **CL at T = 1.3** recovers in 12.73 s against A's 11.84 s, and the row is censored-adjacent: CL's runs are 10 s, and 14.5 s is the censor cap. That is the largest change.
- **At T = 0.6–1.35,** whole-run on time is 0.0016–0.0036 lower than A's in CL and CL-long, and recovery is 0.02–0.07 s later, while delivered is 0.0015–0.003 higher.
  - **Mechanism, inferred and not separated by a gauge:** at those lifetimes the drain's units are young enough to be resent. The removed repairs had decoded some units earlier than a resend round trip would, so fewer units arrive within 0.4 s, although more arrive at all.
- **No Realtime word moves.** The ADR-0084 moves are listed in §14.7.

**The row's result (post-data, `results-rev5.md`).** OV-long-c (δ = 0.05) reads, against the stored arm, share −0.0055 and p50 0.053 s slower: **worse**, exactly as predicted (−0.0055 ± 0.002, −0.053 ± 0.015 s). Against the engine-queue arm it **dominates**. So the boundary is measured, not only predicted: B″ is at least as good as today's no-queue Realtime for δ ≳ 0.08 and in the video cells, and worse on delay in between. That remainder is Q33 (a faster admissible relaxation, none known) and Q32 (whether a reserve U values should be held when the reading cannot price it); it is not fixable by a law that stays continuous in δ without an unprovenanced constant.

## 15. Revision 6: the ramp on U's own log delay, and what remains of the band (2026-11-29; derivation and registration, written before any run of B‴)

**Why.** Node `model-defect-three-knobs-delta-band`: for 0.005 < δ < 0.078, B″ delivers later than today's no-queue Realtime. At δ = 0.05 (OV-long-c) it was measured as predicted: p50 0.053 s slower (§14.8). §14.8 closed the question with "R5 is the fastest member of the Kelly family". That holds only for the gain **linearised at d₁** (§13.2's flow form). This section removes that linearisation and changes nothing else. It then registers what the result can close and what it cannot.

### 15.1 The mechanism, with the numbers

The setting is T = 0.4 in the OV-long link, where c = 0.296 s, x̄ = 1.238 and ô = 0.095 s, so c/x̄ = 0.239 s and c + x̄ô = 0.414 s.
- **B″'s reader p50 is the delay of the unit handed over at h\*,** which is ô + w(t\*).
  - Take §14.1 and the three measured R5 rows. The formula p50 = 0.095 + (c/x̄)·s_b/t\*, with t\* = 15.2 s, reproduces 0.225 / 0.160 / 0.150 s at δ = 0.05 / 0.1 / 0.118, each within 1 ms.
  - The predictor is `tools/toy/rev6_fluid.py`.
- **The stored arm sits at 0.172 s** (its 125 ms link buffer). To tie it, w(t\*) ≤ 0.077 s, a third of the band c/x̄.
- **Two things set w(t\*).**
  1. **The onset, s_b = (c + x̄ô)/δ = 0.414/δ.** For δ < 0.027, s_b > t\*. So every law that holds the band until s_b still holds all of it at the reader's median point. That covers R1, R5 and the linearised optimum BB of §13.8.
  2. **The ramp past the onset.** R5's tail is w = (c/x̄)·s_b/t_ov, which is 0.130 s at δ = 0.05.
- **Where the ramp's slope comes from.** R5 maximises G(f) = f/s_b + ln(1 − f)/t_ov (§14.4).
  - Its gain term f/s_b is δ·Δd/d₁: the delay gain linearised at d₁ = c/x̄ + ô.
  - But U's delay term is δ·log(delay), and log is concave in d. The linearisation therefore undercounts the gain from shedding the lower slices of the band, where the delay is already short.
  - Shedding the whole band gains δ·ln(d₁/ô) = δ·1.257. The linearised gain is δ·a = δ·0.715, with a = (c/x̄)/d₁.

### 15.2 The law (R6)

**The sentence:** keep R5's bet, bankroll and onset, and read the delay gain as U reads it, as a log, not linearised.

```text
   G(f)  =  −(δ/c)·ln(1 − a·f)  +  ln(1 − f)/t_ov ,          a = c/(c + x̄ô) = (c/x̄)/d₁
   G′(f) = 0   ⇒   f = (y − 1)/(y − a)                        (y = t_ov/s_b as before; y ≥ 1)
```

The law on its own line, as the code computes it:

```text
   w  =  ( c⁺/x̄ )  /  ( 1 + ( δ·t_ov − (c⁺ + x̄·ô) )⁺ / ( x̄·ô ) )                                   (R6)
```

- **Against R5:** R5 is the same line with `c⁺ + x̄·ô` as the last denominator in place of `x̄·ô`.
- **Past the onset,** R6 reduces to `w = c·ô/(δ·t_ov − c)`. It reads most easily as a share of the unit's delay:

```text
   w/(w + ô)  =  min( c/(c + x̄ô) ,  c/(δ·t_ov) )
```

- So past the onset, the sender's wait may be at most the fraction c/(δ·t_ov) of the unit's delay.
- Past the onset w no longer depends on x̄. x̄ only sets the onset and the free band.

| symbol | provenance |
|---|---|
| c⁺, x̄, ô, t_ov, δ, s_b, y | §13.3, unchanged (measured, declared, or derived there) |
| the log in G's gain | U's own δ·log(delay) (the paper's §1 dial table). The linearisation is removed; nothing is added |
| the bankroll c and the log on the stake | R5's Kelly premise (§14.4), unchanged. **It is still the Q33 choice** |
| (·)⁺ | the onset (y ≤ 1 gives 0). It is the same clamp as R5's max(1, y), gauged as `onset_bind` |

**No new constant.** The only change against R5 is which term of x̄·d₁ divides the excess.

**Checks of the optimum.**
- G is concave at the stationary point (G″ ∝ a − 1 < 0), and that point is unique on [0, 1). So it is the maximum.
- The gain term alone is convex, so the test checks the maximum on a grid of f.
- At small f, G equals R5's G to first order: G′(0) = 1/s_b − 1/t_ov. So the onset is s_b again.
- **§14.3's "fastest member of the Kelly family" holds only for the linearised gain.** §14 is left as written.

### 15.3 Shape (before any number)

- **Units:** δ·t_ov, c⁺ + x̄ô and x̄ô are all in seconds, so the ramp factor is dimensionless, and w is in seconds.
- **Bit-identical to R5 wherever y ≤ 1.** There the excess is 0.0, the divisor is 1.0, and w = c⁺/x̄ exactly. That covers, by arithmetic:
  - OV-long-v at every T within 40 s (s_b ≥ 200 s);
  - every headroom row (y_max ≤ 0.35);
  - the identity cells.
- **T = ∞:** c⁺ = ∞, the excess is (finite − ∞)⁺ = 0.0, and w = ∞/x̄ = ∞. There is no NaN, because ô > 0 always (§13.3).
- **T ≤ R:** c⁺ = 0 and w = 0, as in R5.
- **Monotone:** non-increasing in δ, t_ov and x̄, and non-decreasing in T (past the onset ∂w/∂c > 0: the numerator rises and the denominator falls).
- **Faster than R5 at every y > 1:** w₆/w₅ = y·x̄ô/(x̄ô + (y − 1)(c + x̄ô)) < 1.
- **Continuous in δ, with a sharper kink.**
  - Past the onset the elasticity is |∂ln w/∂ln δ| = δt_ov/(δt_ov − c). It is largest just past the onset, where it equals E = 1 + c/(x̄ô). R5's is 1.
  - In this link E = 3.5 at T = 0.4 and 17 at T = 2. A +2 % nudge of δ at y = 1⁺ moves w by about −6.6 % at T = 0.4 and −25 % at T = 2.
  - It is Lipschitz, not a step: the change shrinks in proportion to the nudge (tested at 2 %, 0.2 % and 0.02 %).
  - **But E grows without bound as c/ô grows** (a long lifetime on a short path). So at large T/ô, R6 approaches the bang-bang it relaxes.
  - That is the honest cost of following U's log. U's own optimum is a jump (§13.2), and the more the band dominates the delay, the closer the Kelly optimum comes to it. **Owner question Q35** (§15.6).
- **The tail:** past the onset, w·(δt_ov − c) = c·ô exactly. R5's is w·t_ov = (c/x̄)·s_b.
- **Q34 (a false overload at x̂ → 1⁺).**
  - The onset is unchanged, so §13.8's 3× margin is unchanged.
  - Past the onset R6 sheds more. Take a false overload of 2·s_b at T = 2 (δ = 50, x̄ = 1.0007, ô = 0.095): R5's cap is c/(2x̄) ≈ 0.95 s, and R6's is c·ô/(δ·2s_b − c) = 1.896·0.095/(2·2.01 − 1.896) ≈ 0.085 s.
  - So a false episode that outlives s_b would shed nearly the whole backlog. This is reported here; Q34 stays open, and now matters more.
- **NO-MODE-SWITCH.** One expression, with no comparison of a dial against a constant. Both terms are always computed, and the (·)⁺ is a max with 0.

### 15.4 What it can close, predicted (the fluid model of 15.1, t\* = 15.2 s; `rev6_fluid.py`, which reads only)

| δ | 0.005 | 0.01 | 0.02 | 0.03 | 0.04 | 0.045 | 0.05 | 0.07 | 0.1 | 0.118 | 0.5 | 50 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| R5 p50 against the stored arm, s (+: faster) | −0.162 | −0.162 | −0.162 | −0.140 | −0.085 | −0.067 | −0.053 | −0.016 | +0.012 | +0.022 | +0.064 | +0.077 |
| R6 p50 against the stored arm, s | −0.162 | −0.162 | −0.162 | −0.098 | −0.013 | +0.005 | +0.017 | +0.040 | +0.054 | +0.058 | +0.073 | +0.077 |
| R6 − R5 steady share (the in-window descent) | 0 | 0 | −0.0015 | −0.0011 | −0.0009 | −0.0008 | −0.0007 | −0.0005 | −0.0004 | −0.0003 | +0.0014 | 0 |

**With the 0.0086 s bar, R6 reads worse below δ ≈ 0.041, equivalent up to about 0.048, and dominates above that.**
- The band narrows from (0.005, 0.078) to about **(0.005, 0.041)**. It does not close.
- **About 0.027–0.041 is the relaxation's price (Q33).** The linearised jump BB would already have shed at t\* (s_b < t\*), but the Kelly ramp has not shed enough.
- **Below about 0.027 is the onset (Q24, Q32).** There s_b > t\*, so no law that keeps the band until s_b can help.
  - U's unlinearised break-even for a full shed, t₁ = c/(δ·ln(d₁/ô)) = 0.236/δ (§13.2), would move that edge to about 0.016, but only through a jump.
  - Moving the onset itself means changing Gott's hazard or U's flow reading.
- **An estimate, not a derivation.** Read after the fact over this 40 s cell's whole run, holding the reserve buys only the end flush: about μ̂·c ≈ 2 900 units, about 0.6 % of throughput, for δ·ln(d₁/ô) of log delay.
  - That break-even is δ ≈ 0.005.
  - So in a sustained 40 s overload, U itself prefers no reserve over essentially the whole band. The band is the price of hedging against an end that this cell never delivers.
- **The 0.005 lower edge belongs to the reader,** not to any law: §12.3 does not read delay at the video price.

### 15.5 Registration (written before any run of B‴)

**Build B‴** is B″ with `wait_limit_form = "rev6"` (R6 in place of R5). The net repair clamp and everything else are as in B″.

**The store.** The stage store is not on this host, so every row runs fresh into a new store (`CONFIRM_OUT`).
- The A/A floors are rebuilt from the JSON printed in `results-confirm3e.md` (OV-long), `results-confirm13.md` (OV-long-m) and `results-confirm13q.md` (OV-long-q).
- The new rows at δ = 0.03 and 0.05 read OV-long-q's floor, as §14.8 did. At these shares the bars are set by their relative terms anyway: 0.05·(1 − share) ≈ 0.0096 and 0.05·p50 ≈ 0.0086 s.
- The seeds are the registered ones.
- **Driver:** `confirm_rev6.py --only PART`, with results going to `results-rev6.md`.

| part | rows | runs |
|---|---|---|
| CTRL | B″ at δ = 0.05, T = 0.4, 6 seeds, with fresh rt (3 seeds) and rteq (3) | 12 |
| C05 | B‴ at δ = 0.05, T = 0.4, 6 seeds, read against CTRL's rt and rteq | 6 |
| C03 | B‴ at δ = 0.03, T = 0.4, 6 seeds; rt and rteq at δ = 0.03, 3 each | 12 |
| MID | B‴ at δ = 0.1 and 0.118, at T = 0.4, 1 and 2, 6 seeds each; rt and rteq at each δ, 3 each | 48 |
| OVL | B‴ at δ = 50, T = 0.4, 6 seeds; rt and rteq, 3 each | 12 |
| K-OV | B‴ at T = 0.4, 6 seeds (reported only) | 6 |
| WIT | CL at T = 2, seed 2 (the live overload tick of §13.8): B‴ and B″, traced | 2 |

**Stop rules** (STOP6):
1. **CTRL** must reproduce §14.8's stored reading: B″ against the stored arm at share −0.0055 ± 0.0005 and p50 −0.053 ± 0.003 s. Otherwise the fresh store is not comparable, and nothing else is read.
2. **WIT:** B‴ ≡ B″ on the id3e keys and the trace. y_max there is 0.35, so R6 ≡ R5 by arithmetic.
3. **§12.1's absolutes** hold on every new-model run.

**Predictions** at T = 0.4, against today's no-queue arm rt. The bands are ±0.002 on shares and ±0.012 s on p50 unless stated.

| part | share against rt | p50 against rt, s (+: B‴ faster) | B‴ p50 | word against rt | word against rteq |
|---|---|---|---|---|---|
| C05 (δ = 0.05) | −0.0062 | +0.017 | 0.155 s | **dominates** (equivalent at the band's low edge) | dominates |
| C03 (δ = 0.03) | −0.0059 | −0.098 (±0.02) | 0.270 s | **worse** | dominates |
| MID, δ = 0.1 | −0.0067 | +0.054 | 0.118 s | **dominates** | dominates |
| MID, δ = 0.118 | −0.0068 | +0.058 | 0.114 s | **dominates** | dominates |
| OVL (δ = 50) | −0.0019 (±0.003) | +0.077 (±0.005) | 0.095 s | **dominates**, the same as B″ within noise (s_b = 8 ms) | dominates |

- **MID at T = 1 and T = 2 is reported only,** not the best point. The faster ramp sheds more of the band inside the window. Steady share is given against B″'s measured rows (`results-rev5.md`):

| | T = 1, δ = 0.1 | T = 1, δ = 0.118 | T = 2, δ = 0.1 | T = 2, δ = 0.118 |
|---|---|---|---|---|
| y at t\* | 1.69 | 1.99 | 1.01 | 1.19 |
| B‴ steady share − B″'s | −0.0035 ± 0.003 | −0.0030 ± 0.003 | −0.015 ± 0.006 | −0.013 ± 0.006 |
| B‴ p50 | 0.20 ± 0.04 s | 0.17 ± 0.04 s | 1.42 s, band 0.4–1.6 s | 0.45 s, band 0.25–1.0 s |

  - At T = 2 the reader's median point sits at the onset (y ≈ 1). The p50 there is therefore not predictable to better than the bands shown.
- **The tail, per window past 1.05·s_b:** |w·(δt_ov − c)/(c·ô) − 1| ≤ 3 % (median). x̄ô is recovered as δ·`onset_tov` − c.
- **K-OV:** within 0.005 of B″'s 0.7229 delivered and 0.164 s p50 (s_b ≈ 8 ms there too).
- **Mispredictions, stated in advance.** If C05 reads worse, the fluid model's tail is wrong. If C03 reads not worse, the remaining band is lower than predicted. Either is reported as a misprediction.

**Not rerun, by arithmetic:** OV-long-v, CLc, CLc-v, CL-long-v and the outage cells. y ≤ 1 throughout them, so B‴ ≡ B″ bit for bit; WIT is the one live witness. Two paths remain uncovered, as for B″.

### 15.6 Owner questions

- **Q35 (new).** R6's δ-elasticity at the onset is 1 + c/(x̄ô).
  - It is continuous, but unbounded as the lifetime outgrows the path's queue delay, so at long T it nearly reproduces U's jump.
  - **The choice:** accept that as the price of following U's log, or keep R5 (linearised, elasticity 1) and accept the wider band. Both are continuous, and neither adds a constant.
- **Q33** stays open (Kelly's bankroll mapping), now with R6 as the candidate default.
- **The remainder below δ ≈ 0.041** is Q33 (about 0.027–0.041) and Q24/Q32 (below about 0.027).
  - **The choice:** accept it as the hedge's price in a sustained overload, or change the forecast.
  - A fair test of the hedge needs a cell whose overload ends (Q32).

### 15.7 Amendment after review: where R6's faster shed costs something, the continuity gate, and the band in overload age (2026-11-29; written before any run of these cells, while §15.5's chain runs)

**Why.** The §15.5 plan has no cell in which shedding more past the onset can cost anything:
- each of its overload cells is sustained;
- every one of its headroom cells reads y ≤ 1.

The advisor asked for two cells of that kind to be registered before any claim of a win: an overload that ends mid-run, and a false overload reading. It also asked for a check against the project's ±2 % gate.

#### 15.7.1 Correction to 15.1

The linearised gain δ·a = δ·0.715 is **57 %** of the true δ·ln(d₁/ô) = δ·1.257, not "about 0.7". The figures in 15.1 stand; only the ratio was misstated in the hand-off.

#### 15.7.2 The band in overload age, not δ

Both laws depend on δ and t_ov only through δ·t_ov. Past the onset:
- R6: w = c·ô/(δt_ov − c);
- R5: w = (c/x̄)(c + x̄ô)/(δt_ov).

The edges below are for this link at T = 0.4:

| edge | R6: δ·t_ov | R5: δ·t_ov |
|---|---|---|
| tie with the stored arm (w = 0.077 s) | 0.66 s | 1.28 s |
| worse beyond the 0.0086 s bar (w > 0.0856 s) | 0.62 s | 1.16 s |
| §14.8's transform edge (δ = 0.078 at t\* = 15.2 s) | | 1.19 s |

- **The 0.041 edge belongs to this 40 s cell.** At the reader's median overload age t\* = 15.2 s, the worse edge is δ = 0.62/15.2 = 0.041.
- **A cell with a longer sustained overload moves the edge down in δ.** A shorter overload moves it up.

#### 15.7.3 The ±2 % gate (checked, not run)

**The gate.** `raptorpath-visualizer/test_visualizer.mjs` §7d3 (the NO-MODE-SWITCH build gate) nudges δ by ±2 % around each preset (0.005, 0.5, 50). It allows a change in log₁₀ of the law of `1.5 × SLOPE × 2·log₁₀(1.02)` = 0.0258·SLOPE.
- SLOPE is a **fixed constant per law**, its steepest analytic slope in decades per decade.
- The comment says a flat bound "let a ~1.47× step through", which is the defect class the gate exists for.
- `test_knobs.mjs` gates the knob laws at T ∈ {0.4, 2} with ±2 % nudges in the same spirit. It holds no wait-limit law today.

**Neither R5 nor R6 is in either gate yet.** Both are toy-only (`tools/toy/toy2.py`).

**R6 against that gate.** Across the 4 % window straddling the onset, w changes by the factor 1 + 0.02·E, with E = 1 + c/(x̄ô):

| path and lifetime | E | change over ±2 % | log₁₀ change | SLOPE needed |
|---|---|---|---|---|
| OV-long link (ô = 0.095 s), T = 0.4 | 3.5 | 1.07× | 0.029 | 1.1 |
| the same link, T = 2 | 17 | 1.35× | 0.13 | 5 |
| 5 ms path (ô ≈ 0.0025 s), T = 0.4 | 97 | 2.9× | 0.47 | 18 |
| 5 ms path, T = 2 | 614 | 13× | 1.1 | 44 |

R5 has E = 1: a change of 1.02×, which passes with SLOPE = 1.

- **E depends on measured inputs (c, x̄, ô) and has no upper bound.** So no fixed SLOPE constant admits R6 at every reachable input.
- On a short path with a long lifetime, R6 changes by more than the 1.47× step the gate was written to catch.
- **By the project's own gate, R6 as written is a step in all but name on short paths. That blocks adoption** in the visualizer and `raptorpath-core`. The toy tests in `Rev6Law` assert a bound derived from R6 itself (2 %·E), so they cannot catch this.
- **This is a defect finding against R6, recorded before any data.** Fixing it would need an upper bound on E with provenance, for example a measured floor on ô. None is proposed here.

**The same amplification applies to measurement noise.** Past the onset, ∂ln w/∂ln t_ov = −E and ∂ln w/∂ln c = +E, with E = δt_ov/(δt_ov − c). ∂ln w/∂ln ô = 1, and ∂ln w/∂ln x̄ = 0.
- **c = T − R carries R's jitter.** A 5 ms wobble in R is:
  - 1.7 % of c at T = 0.4, so 6 % in w (E = 3.5);
  - 0.26 % at T = 2, so 4.5 % in w (E = 17);
  - on a 5 ms path, multiplied by E ≈ 100–600.
- **An error in t_ov's start is the same as an error in t_ov.** For example, an episode reset by one tick at x̂ ≤ 1.
- R5 passes all of these through at elasticity ≤ 1.

#### 15.7.4 The burst-estimate defect (`model-defect-ge-after-outage`): can it start the overload clock?

**The engine mechanism, by reading.**
- After a long outage, the Gilbert–Elliott mean-burst estimate explodes (B̂ ≈ 1.1·10⁸).
- The burst term then drives the repair law to its cap R_MAX = 0.5.
- If the repairs overfill the link (1.5·λ > C; in CL-long 15 000 > 12 500), first sends are delayed or dropped. The sender's first-send delivery rate D̂ then reads below λ̂ in rounds where it is flow-limited.
- x̂ = λ̂/μ̂ > 1 starts t_ov. At δ = 50 and T = 2, s_b ≈ 40 ms, so the cap then sheds the drain's backlog. R6 sheds far more of it than R5 (15.3's Q34 numbers).
- **So yes, it can, if the inflated repair outlives the drain while the sender is flow-limited.** The spare-capacity clamp limits repair to (cwnd − in_flight)/in_flight, which reduces this but does not remove it.

**In the toy.** The toy evaluates its rate law at σ² = 1 and mean burst 1 (`controller_rate_parts`), so the estimator defect cannot occur there. The toy's proxy for it is stage 3e's bracket arm RB: r is held at R_MAX from the outage start until 3 s after its end (`rb_A`).

#### 15.7.5 The three cells (run after §15.5's parts; parts `OVEND`, `FALSE`, `GE` of `confirm_rev6.py`)

**OVEND: the overload ends mid-run.**
- **Setup:** the OV-long link and δ = 0.05, T = 0.4. Hand-over runs at 12 000/s for 20 s, then 8 000/s for 20 s (`rate2 = 8000`, `rate2_t = 20`, 400 000 units, 40 s).
- **Rows:** B‴, B″, and both Realtime arms at δ = 0.05, 3 seeds each.
- **Readouts:**
  - the whole-run delivered share;
  - the share on time within 0.4 s;
  - delivered share and p50 of the units handed over in [10, 20] s (past the onset, before the end).
- **Mechanism (13.1's bill).** At the overload's end the queue refunds x̄·w_end of wait. B″ ends at w₅ = 0.105 s and B‴ at w₆ = 0.044 s (t_ov ≈ 18.8 s).
- **Predicted, B‴ − B″:**
  - **whole-run delivered:** −μ̂·x̄·(w₅ − w₆) = −742 units (band −1 100 to −400), −0.0019 of the share;
  - **whole-run on time:** the same;
  - **units handed over in [10, 20] s:** p50 0.166 ± 0.015 s against B″'s 0.238 ± 0.015 s.
- **Today's no-queue arm** reads about 0.172 s there and is reported. The words against both arms are reported, not registered.
- **The cost to state:** the faster shed buys 72 ms of delay over half the run for 0.19 % of the units. That trade is priced, not hidden.

**FALSE: a false overload reading during a drain.**
- **Setup:** CL-long (δ = 50), T = 2, with `dhat_bias = 0.02`, so x̂ reads 2 % high on every finite D̂. Seeds 0–2.
- **Rows:** B‴ and B″, plus B″ without the bias as the reference.
- **Readouts:** whole-run delivered, on time, recovery, the dequeue sheds (`intake_expired_deq`), `ov_frac` and `y_max`.
- **Predicted:**
  1. both biased rows read overload ticks (`ov_frac` > 0), and y_max > 1 in at least one seed;
  2. B‴ sheds at least as many units as B″ at every seed, and its delivered is ≤ B″'s;
  3. **size: not derived.** It depends on how old the backlog is when the false episode outlives s_b. The band B‴ − B″ delivered ∈ [−0.02, 0] is registered as a bound, not a prediction;
  4. if `y_max` ≤ 1 in every seed, B‴ ≡ B″, and the cell is reported as having had no false episode longer than s_b at this bias.

**GE: the burst-estimate proxy.**
- **Setup:** CL-long (δ = 50), repair RB (r held at R_MAX until 3 s after the outage), T = 2, seeds 0–2.
- **Rows:** B‴ and B″.
- **Predicted:** B‴ ≡ B″ (y_max ≤ 1). The reason: while backlogged, the sender is not flow-limited, so D̂ = +∞ and x̂ = 0. Any reading with y_max > 1 is reported as the mechanism of 15.7.4 executing, and R6's extra shed is reported against B″.
- **Low confidence.** This prediction rests on D̂'s qualification rule, not on a measurement.

**Reading.** All three are reported. They decide no word of §15.5. **Any claim that R6 is "a win" waits for them.**

### 15.8 Corrections to §15.3 and §15.7 after the advisor's review (2026-11-29, post-data for C05 only; the registered text above is unchanged)

1. **§15.7.4's engine chain, now read.**
   - `raptorpath/src/control/fec_rate.rs:457–493` feeds `ge.mean_burst_length()` (the Gilbert–Elliott estimate, `raptorpath-math/src/gilbert_elliott.rs`, decay 0.999) into the rate law. Line 167 clamps that law to [0, `max_overhead`]. So a blown burst estimate does reach the repair rate and its cap.
   - The rest of the chain is **inferred, not read in the engine**: the repair overfilling the link, D̂ falling below λ̂, and x̂ > 1 starting the overload clock. That last link exists only in the toy's law, and the engine has no wait limit yet.
2. **The Q34 figure used the wrong cell's inputs.** §15.3 took c = 1.896 s and ô = 0.095 s from the overloaded OV-long link.
   - **CL's inputs.** The false episode of §13.8 is in CL at T = 2, where c/x̂ = 1.981 s (x̂ = 1.0007), so c ≈ 1.982 s. §13.3's s_b ≈ 40 ms at δ = 50 then gives c + x̄ô ≈ 2.0 s, so ô ≈ 0.018 s.
   - **At two s_b past the start:** R5's cap is c/(2x̄) ≈ 0.99 s, and R6's is c·ô/(δ·2s_b − c) ≈ 0.018 s, roughly ô itself. That is a gap of about 56×, not 11×.
   - **R6's elasticity there is E = 1 + c/(x̄ô) ≈ 111.** So a false episode that outlives s_b at δ = 50 would shed essentially the whole drain backlog older than about 18 ms. The FALSE cell's bound [−0.02, 0] stands as registered, and this makes its lower end plausible.
3. **The gate's worst case was understated.** The gate compares δ/1.02 with 1.02·δ. With the low end at the onset, the change is 1 + 0.0404·E, not 1 + 0.02·E:
   - **OV-long link:** 1.14× at T = 0.4 and 1.70× at T = 2;
   - **CL drain at T = 2:** about 5.5×, from that cell's measured inputs.
   - The "5 ms path" rows of §15.7.3 are extrapolations, not measurements. Under a real overload ô is mostly the store pause's link queue, so a small ô arises in headroom or under a false overload reading (CL above).
   - **The conclusion stands and is stronger.** The gate exists to catch a step of about 1.47×, and R6 exceeds that at T = 2 on the overloaded link and in the CL drain. **Adoption is blocked** until E has a bound with provenance.
4. **The onset clamp's bind gauge for C05** (`onset_bind`, the fraction of overload dequeues with y ≤ 1): B″ 0.217–0.218 over 6 seeds, B‴ 0.217–0.218 over 4 seeds. The onset is unchanged, as derived. The clamp binds for the first s_b ≈ 8.3 s of a 38 s overload. It is not degenerate.
5. **The source deny tests pass on the edited `toy2.py`** (`DenyTest`, `Stage3c.test_7`, `Stage3e.test_16`). The full `test_toy2` suite was stopped by the host's memory reaper and is still owed.

### 15.9 Ruling and closing pass (2026-11-29; fluid predictor only, `tools/toy/rev6_slope.py`, no runs)

**Ruling (advisor, via the coordinator).** R6 as written is out. It fails the owner's standing ±2 % continuity rule (§15.7.3, §15.8), and its CL figures (a 5.5× change across the gate window, a 56× gap to R5 under a false overload) are an instability on their own merits. The remaining ~90 runs of §15.5 and §15.7.5 are not run.

**Seeds (check 0).** The δ = 0.05 reading paired B‴ seeds 0, 1 and 2 with the no-queue arm's seeds 0, 1 and 2. The reader takes the first n seeds of each row (`confirm3e.recs(job, n)`, n = min of the two rows). These are the registered seeds, not a selection from the four that finished.

**Could a bounded slope do it? (checks 1 and 2).** Take the family of ramps with a constant δ-elasticity k past R5's onset:

```text
   w  =  ( c⁺/x̄ ) / max(1, y)^k            (R5: k = 1)
```

Its elasticity is k everywhere past the onset, so it would carry a fixed SLOPE in the gate. At the reader's median overload age t\* (calibrated on B″ as in §15.1), the k needed to tie the no-queue arm's 0.172 s, and to clear the 0.0086 s bar, is:

| T | c/(x̄ô) | δ = 0.03 | 0.04 | 0.05 | 0.07 | 0.1 | 0.118 |
|---|---|---|---|---|---|---|---|
| 0.4 | 2.5 | 11.5 / 12.7 | 2.9 / 3.2 | **1.86 / 2.05** | 1.20 / 1.32 | 0.87 / 0.96 | 0.77 / 0.85 |
| 1 | 7.6 | ∞ | ∞ | ∞ | 13.6 / 14.3 | 4.3 / 4.5 | 3.3 / 3.4 |
| 2 | 16.1 | ∞ | ∞ | ∞ | ∞ | 336 / 349 | 17 / 18 |

Each entry is the k to tie, then the k to clear the bar. ∞ means the onset lies after t\*, where no ramp past the onset helps.

- **The advisor's figures check out:** about 1.9 to tie and 2.1 to clear at δ = 0.05 and T = 0.4. At k = 1.5, the gate's allowance over R5, p50 is 0.191 s against 0.172 s, which is still worse.
- **The cells that need no steepening:**
  - CL and the other headroom and outage cells never pass the onset (y ≤ 1), so any k is identical there;
  - K-OV and OV-long are at δ = 50 (y\* ≫ 1), so k ≤ 1 already suffices.
- **The needed slope is not roughly constant.** In one cell at T = 0.4 it rises from below 1 (δ ≥ 0.1) through 2 (δ = 0.05) and 11 (δ = 0.03) to ∞ as y\* → 1⁺. It also grows with c/(x̄ô), the same quantity that makes R6's own elasticity unbounded.
- **So only an unbounded law could win across the band.** A fixed k would close only part of it. A k chosen by δ or T would be a mode switch. Either way, nothing here gives a number with provenance. **Direction closed.** Check 3, the search for a bounded slope's provenance, does not apply.

**Outcome.** Cause confirmed (§15.1): the band comes from the reserve held until the onset s_b, then shed by a ramp. R5's ramp is too slow because it is linearised. R6, the unlinearised Kelly optimum, is fast enough at δ = 0.05, where it measured "dominates" as registered. **But R6 is refuted by the continuity gate, and the band stays open.** What remains is the owner's: Q33 (the ramp family) and Q24/Q32 (the onset and the forecast). One lead, not pursued: the steepness and the false-alarm cost may share a root, namely that the bet treats the overload reading as certain.

### 15.10 The hedge's price: R5 against the no-queue arm in an overload that ends (2026-11-29; fluid predictor only, `tools/toy/rev5_hedge.py`, no runs)

**Question.** §15.4 estimated, without deriving it, that the band is the price of hedging against an overload end that OV-long-c never delivers. This section derives that price. Take each δ in the band and T ∈ {0.4, 1, 2}. At what overload length does B″ (R5) tie today's no-queue Realtime (the stored arm, rt) on the registered reader? And does it win below that length?

**The cell family OV-end(E).** It uses OV-long's link and λ = 12 000/s over [0, E], then λ₂ = 8 000/s until 40 s. That is OVEND's second rate (§15.7.5), and OVEND itself is E = 20. The reader is the one in §12.2 and §12.3, unchanged:
- the window runs [H₁, 40 − τ] in hand-over time, with H₁ = the later fill + 1 s;
- share and on time are taken over the units handed over in the window;
- p50 is taken over every one of those units, with undelivered units at +∞, on the reader's 1 % bins;
- the bars are max(0.05·(1 − share_rt), NF) and 0.05·p50_rt.

#### 15.10.1 The model (formula first)

Each arm is a fluid queue in hand-over time h.

```text
   B″, before E:  dequeued at τ with h = τ − w(τ), delay ô + w(τ), delivered fraction μ / (λ (1 − w′(τ)))      w = R5 (§14.3)
   B″, the lag:   λ̂ is the 8·srtt boxcar, so after E  x̂(t) = [λ (W − t) + λ₂ t] / (W μ)  until x̂ ≤ 1 resets t_ov at
                      t_r = W (λ − μ) / (λ − λ₂)
                  until t_r the cap is R5 at the falling x̂, and heads older than it expire
   B″, after:     the cap is c; every unit is delivered behind the draining backlog
   rt:            delay p_rt, delivered fraction μ/λ (drop-tail) before E; after E, all delivered behind its link buffer
   Z:             B″'s sender with the cap at 0 below the free band (the law's own alternative, shed at once): delay ô, μ/λ, no reserve
```

**The lag shed.** It is new here. §13.1 checked "the cap is restored when the overload ends" only for hand-over that stops.
- While the head is shed, its age equals the cap. The cap rises at κ·w with κ = (λ − λ₂)/(λW). The head ages at 1 − μ/λ.
- So heads expire while the head is still among the overload's units, and the reserve delivers only at the link rate:

```text
   ℓ  ≈  μ·w_E · ( x̄ − 1/(1 − κ·w_E) )⁺ ,           positive  ⇔  w_E < t_r
```

- Here: ℓ ≈ 290 units at T = 0.4 (259 in the stepped model). It is 0 at T ≥ 1, where w_E = c/x̄ ≥ 0.72 s > t_r = 0.46 s.

**What the reader credits.** In the steady window, B″'s link spends [H₁, H₁ + w(H₁)] on units handed over before the window, so the window starts with a debit of μ·w(H₁). The reserve is therefore credited at

```text
   (λ − μ)·w_E − ℓ        against its whole-run worth   λ·w_E − ℓ          (the window credits (x̄ − 1)/x̄ = 19 % of it, before the lag)
```

**The three edges** (end time E; L_end = 40 − τ; S′ = §14.1's resend term, 22 units per second of overload):

```text
   share better beyond its bar   ⇔   E − H₁  <  [ (λ − μ)·w_E − ℓ ] / ( 0.05·(λ − μ) + S′ )               (the bar is 5 % of rt's own losses)
   p50 tie, ends at              E_p  =  [ λ·H₁ + λ₂·(L_end − 2·t_d) ] / (λ + λ₂) ,    t_d = [ λ·w_E + μ(ô − d_h) − ℓ ] / (μ − λ₂)
   U tie (B″ = rt in U, both reserves at whole-run worth), leading order:
                                     λ·w̄ − ℓ − μ·(p_rt − ô)  =  δ·μ·A·ln((ô + w̄)/p_rt)  +  S′·A      (A: overload in the run)
```

- **The U tie is leading order only.** It leaves out the drain's delay cost: post-end units queue behind B″'s larger backlog. So it overstates the tie: at T = 0.4 it puts the tie 2–4 s later than the stepped model does (8.0 s against 4 s at δ = 0.05; 23.9 s against 21.5 s at δ = 0.01). The tables use the stepped model.

- **The p50 edge E_p** is the end time at which half the window's units are handed over after B″'s drain. Below it, both medians are post-end units at the headroom delay d_h. It does not contain δ, except through w_E inside t_d.

| symbol | provenance |
|---|---|
| λ, λ₂, run length | declared: the cell (OV-long, OVEND) |
| μ = λ/x̄, x̄ = 1.238, ô = 0.095 s, R = 0.104 s | measured: §13.5 and §14, via `rev6_fluid` |
| p_rt = 0.172 s | measured: the stored arm's overload delay (§14.1) |
| d_h = 0.028 s | measured: OV-end (§9.1), whole-run p50 of Revision 4 at δ = 50. **That it is equal in every arm is a premise.** The nearest stored pair, OV-crit (§9.1, near headroom), reads the new build at 0.093 s and clamped rt at 0.091 s: a 2 ms gap, above the 1.4 ms bar. Gauged below |
| T₀ = 1.25 s, H₁ = 2.7 s at T = 0.4 | measured: CTRL's onset_t − s_b, and §14.1's window. At T ≥ 1, H₁ = (c/x̄)/(1 − 1/x̄) + 1 s, B″'s fill |
| W = 8·srtt ≈ 0.8 s; the t_ov reset at x̂ ≤ 1 | read: `toy2.lam_hat`, `toy2.ov_inputs` (srtt ≈ 0.1 s, from R = srtt + 4·rttvar + tick = 0.104 s) |
| S′ = 22/s | measured: §14.1 term (2), 315/s · 0.07 |
| NF = 10⁻⁴ | measured: OV-long-q's A/A floor, the one §14.8 used |
| U = log(throughput) − δ·log(delay) | the paper's §1, per delivered unit |

**Shape.**
- Every edge is in seconds. E_p is a weighted mean of H₁ and L_end, shifted by the drain.
- The share edge grows with the reserve and shrinks with the bar.
- The U tie scales as 1/δ, because only the delay term carries δ.
- At y ≤ 1, w_E = c/x̄ for every δ. So the share edge and E_p do not move with δ until the onset precedes E.

**Calibration** (E = 40, the sustained cell, against the measured B″ rows):

| T, δ | 0.4, 0.05 | 0.4, 0.1 | 0.4, 0.118 | 1, 0.1 | 1, 0.118 | 2, 0.1 | 2, 0.118 |
|---|---|---|---|---|---|---|---|
| p50, model | 0.223 s | 0.159 s | 0.150 s | 0.530 s | 0.461 s | 1.617 s | 1.393 s |
| p50, measured | 0.225 s | 0.160 s | 0.150 s | 0.522 s | 0.461 s | 1.611 s | 1.383 s |

- The share against rt at T = 0.4 is −0.0059 / −0.0065 / −0.0066 in the model, against −0.0055 / −0.0063 / −0.0065 measured.

#### 15.10.2 The numbers

**T = 0.4, the best point.** E is in seconds of hand-over, on a 0.5 s grid.

| δ | s_b | reader word over E (model) | share: better than rt for | p50 worse from E = | p50 loss, sustained | worst p50 loss (at E) | U: B″ beats rt for E ≤ | U: B″ beats Z for E ≤ |
|---|---|---|---|---|---|---|---|---|
| 0.01 | 41 s | dominates ≤ 5; equivalent to 15.5; worse after | E ≤ 5 | 16 | −0.163 s | −0.201 s (17) | 21.5 | 18.5 |
| 0.02 | 21 s | the same | E ≤ 5 | 16 | −0.163 s | −0.201 s (17) | 11.5 | 10 |
| 0.03 | 14 s | dominates ≤ 5; equivalent to 16; worse after | E ≤ 5 | 16.5 | −0.135 s | −0.151 s (17) | 7.5 | 6.5 |
| 0.04 | 10 s | the same | E ≤ 5 | 16.5 | −0.082 s | −0.094 s (17) | 5.5 | 5 |
| 0.05 | 8.3 s | dominates ≤ 5; equivalent to 16.5; worse after | E ≤ 5 | 17 | −0.051 s | −0.060 s (17) | 4 | 4 |
| 0.06 | 6.9 s | the same | E ≤ 5 | 17 | −0.030 s | −0.038 s (17) | 3.5 | 3.5 |
| 0.07 | 5.9 s | dominates ≤ 5; equivalent to 9.5; worse 10–40 (share 10–18.5, then p50) | E ≤ 5; worse 10–18.5 | 17 | −0.014 s | −0.022 s (17) | never | 3 |
| 0.078 | 5.3 s | dominates ≤ 5; equivalent to 8; worse 8.5–20; equivalent after | E ≤ 5; worse 8.5–20 | 17 (one grid point) | −0.005 s | −0.013 s (17) | never | never |

- **Without the lag shed** (the cap restored at E), every "dominates ≤ 5" becomes "dominates ≤ 6.5". The lag takes 259 of the 551 units that the window credits.
- **The "dominates ≤ 5" entries are inside the model's error.** They rest on share margins of 0.0003–0.0004 over the bar (at E = 5.5 s: +0.0008 against a 0.0011 bar), while the share calibration misses by 0.0004, and S′ and d_h are premises. So a win on the reader is not established; only the tie is.
- **Above the band** (δ = 0.1 and 0.118), B″ reads worse at E ≈ 6.5–17 s, through the descent's share cost against a bar that is thin at those E. It reads a trade at 17–22 s and dominates beyond. So the losing range moves from long overloads to short ones as δ rises. Read at face value, no δ is at least as good at every E. That is a fluid prediction on thin share margins, outside this section's question, and no cell is registered for it.

**T = 1 and T = 2.** No end time passes at either lifetime.
- **Short overloads read a trade:** share better, on time worse. The held band puts each overload unit's delay at 0.82 s (T = 1) or 1.63 s (T = 2), late against τ = 0.4 s.
- **Longer overloads read worse.** The word changes at E = 15–18 s (T = 1) and 29–35 s (T = 2), each earlier at higher δ.
- **p50 reads worse from E = 15 s (T = 1) and 13 s (T = 2).**
- The worst p50 loss is −0.79 s at T = 1 (E = 18) and −1.61 s at T = 2 (E = 20). The sustained losses are −0.65 s and −1.46 s.
- **In U, B″ beats rt** at T = 1 for every E at δ = 0.01, and for E ≤ 21 / 13 / 8 / 6 at δ = 0.02–0.05; never at δ ≥ 0.06. At T = 2 it beats rt at every E at δ ≤ 0.02, for E ≤ 20 / 13 at δ = 0.03 / 0.04, and never at δ ≥ 0.05 (the window starts at 9 s).
- They are not the best point, which is T = 0.4 in every cell here.

#### 15.10.3 The outcome: on the reader a δ-free tie, not a priced hedge; (a) holds only in U

**On the registered reader** (the brief's terms), at the best point T = 0.4:
- **The tie.** B″ ties today's no-queue Realtime for overloads ending by E_p ≈ 16–17 s, at every δ in the band. E_p does not depend on δ, because it is where the reader's median passes from post-end units into overload units.
- **A win is not established.** The model reads "dominates" for E ≤ 5 s, from the share refund alone, but the margin is inside its error (§15.10.2).
- **The loss.** From E_p on, B″ reads worse up to the sustained cell. The loss is not monotone in the overload's length: it is worst near E ≈ 17 s (−60 ms at δ = 0.05, −0.20 s at δ ≤ 0.02), larger than the sustained figure (−51 ms and −0.163 s). There the reader's median sits on B″'s youngest-overload units, which are still in the held band.
- **At T = 1 and T = 2** nothing passes: on time is lost for every overload unit.

**So the brief's (a)/(b) split does not partition the result.**
- (a) needs a win below a tie length L(δ). The reader gives a tie at a δ-free E_p, and no established win.
- (b) needs B″ never to win, with the onset law the cause. B″ does not win on the reader, but the cause is the reader, not an onset term. There are two structural reasons, each in the formulas above:
  1. **The steady window starts after the reserve is built.** It credits the reserve at (λ − μ)·w_E, which is (x̄ − 1)/x̄ = 19 % of its worth, and the lag shed takes about half of that.
  2. **p50 is a median.** The reserve's worth never enters it.

**In U (an addition beyond the brief) the band is a priced hedge, and (a) holds.**
- Count both arms' reserves at whole-run worth. B″ then beats the no-queue arm in U only if the overload ends early: at T = 0.4, by E_U ≈ 0.22/δ s of hand-over (stepped model: 21.5 s at δ = 0.01, 11.5 s at 0.02, 4 s at 0.05; never at δ ≥ 0.07).
- Beyond that it loses: in a sustained 40 s overload, 51 ms of p50 at δ = 0.05.
- **In the brief's form, in U:** "R5 loses by 51 ms (δ = 0.05) in a sustained overload of 40 s, and wins for overloads ending before about 0.22/δ s" (4 s at δ = 0.05, an overload about 2.75 s long).

**No onset term is named as the defect.**
- Against its own alternative Z (shed at once, the same sender), B″ wins in U for E ≤ 4 s at δ = 0.05 and E ≤ 18.5 s at δ = 0.01. Ex post, holding pays for overloads up to about 0.3·s_b. The ex-ante bet holds to s_b under Gott's forecast.
- That gap is the known linearisation (t₁ = c/(δ·ln(d₁/ô)) = 0.57·s_b, §15.1) plus Gott's prior. Neither is new, and neither is a mode question.
- **One term is new and secondary: the stake.** §13.2 prices the stake as λ·(c/x̄ − w), forfeited only at an end. With the λ̂ lag at an end that falls to λ₂ > 0, the reserve is delivered at the link rate. It is worth ≈ μ·w_E/(1 − κw_E), not λ·w_E: here 0.9× rather than 1.24×, about 25 % less.
  - That would move the onset earlier by the same factor.
  - The cleaner fix is the reset: an end read faster than one λ̂ window. That is an estimator question, not a change to the law. It is recorded, and not changed here.

**For the owner (Q32, sharpened).**
- The band is the price of the hedge in U, at E_U ≈ 0.22/δ (T = 0.4).
- The registered dominance reader cannot price it. Its window starts after the reserve is built, and its p50 is a median, so it would read B″ "worse" for any overload ending after about 16.5 s at every band δ, even in cells where the hedge pays in U.
- **The choice:**
  1. read the band through U, or through a reader whose window credits a reserve at its whole-run worth (start the window at the overload's start, or count units by delivery rather than by hand-over);
  2. keep the reader, and accept that a reserve cannot win on it.
- The roadmap node stays open.

**Premises with gauges.**
- **d_h equal in both arms.** Between E ≈ 5 and 16 s, p50 reads both arms at the headroom delay, against a 1.4 ms bar. A difference of 2 ms in the arms' headroom delay would turn "equivalent" into a word either way. It is gauged as each arm's steady p50 over the post-end windows.
- **The reserve as the window credits it.** It is gauged by the delivered share of the hand-over window just before E (below).

#### 15.10.4 Registration (written before any run; not run here)

**A reader fix comes first.** `confirm_read.make_series` binned the units handed over at u·dt, and `confirm3e.run_job` set `last_hand` = (units − 1)·dt. In a rate2 cell both are wrong after `rate2_t`:
- the windows' handed counts are compressed into the first units·dt seconds;
- the window end moves.

Fixed in this commit:
- `make_series(…, hand=)` takes the hand-over time of every unit (toy2's `Sim.ht`, vectorised in `run_job`), and `last_hand = sm.ht(units − 1)`;
- the constant-rate path is unchanged bit for bit, since `hand=None` keeps u·dt;
- test: `test_confirm3e.Reader.test_series_of_a_rate_that_falls`.

**Cell 1, the confirming one: OVEND6-c.**
- **Setup:** OV-long's link, δ = 0.05, T = 0.4, `rate2 = 8000`, `rate2_t = 6.0`, `n_total = 344 000` (40 s).
- **Rows:** B″ (R5, net clamp) and today's Realtime at δ = 0.05, both arms, 3 seeds each. Read on §15.5's rules, with the A/A floor of OV-long-q.
- **Why E = 6 s:** it is where the two refund hypotheses give different words.

| readout | the lag shed modelled (registered) | the cap restored at E (the alternative) |
|---|---|---|
| **the witness:** B″'s delivered share of the units handed over in [5.5, 6.0] s | **0.857 ± 0.01** | 0.900 |
| the same window, rt | 0.808 ± 0.005 | 0.808 |
| steady share, B″ − rt (bar ≈ 0.0012) | **+0.0008 ± 0.0004** | +0.0016 |
| steady p50, both arms | d_h ≈ 0.028 s, equal within the 1.4 ms bar | the same |
| word against rt | **equivalent** | dominates |
| whole-run delivered, B″ − rt: (λw_E − ℓ − μ(p_rt − ô) − S′A)/units | +0.005 ± 0.002 | +0.006 |

- **Against the engine-queue arm:** reported, not modelled.
- **Read the witness first.** A value at 0.90 ± 0.01 refutes the lag-shed term (§15.10.1), and the share word then reads "dominates". A value at 0.86 confirms it.
- **The p50 word rests on the d_h premise.** A gap above 1.4 ms between the arms' post-end p50 is reported as the premise failing, not as a word.

**Cell 2, the false alarm: FALSE-c.** "False alarm" is read here as a false overload reading at a band δ, where the onset is the hedge's other side.
- **Setup:** CL-long's outage drain, δ = 0.05, T = 0.4, `dhat_bias = 0.02`. Rows: B″ with the bias and B″ without it, 3 seeds.
- **Mechanism:**
  - At δ = 0.05, s_b = (c + x̄ô)/δ ≈ (0.382 + 0.018)/0.05 = 8 s, with c and ô as in CL (§15.8; CL-long's link is assumed to match).
  - A false episode shorter than s_b moves only the free band, to c/x̂ ≥ c/1.04. So it can expire only heads in the last 4 % of the lifetime: about 15 ms of age at T = 0.4.
  - This is the case the slow onset protects. At δ = 50 the same episode passes s_b within 40 ms (§15.8).
- **Predicted:**
  1. `ov_frac` > 0 in at least one seed (the bias does create false readings), and `y_max` ≤ 1 at every seed (no false episode as long as 8 s);
  2. whole-run delivered and on time with the bias, against without it, within [−0.001, 0] at every seed;
  3. recovery within 0.1 s.
- **If `y_max` > 1 at any seed,** the ramp acted on a false reading. The bound is then void, and the cell is reported as a misprediction of the false-episode length.

**Where these can run.**
- Not on this host. The toy needs memory this host does not have, and the stage store is not here.
- `.github/workflows` has no job that runs `tools/toy`: `ci.yml` runs `tools/ci/run_py_tests.py` and the roadmap checks.
- `ci.yml`, `nightly.yml` and the others accept `workflow_dispatch`. GitHub dispatches only a workflow file that exists on the default branch, but it runs the file as it stands on the `--ref` given.
- So a job added to `nightly.yml` on this branch could be run with `gh workflow run nightly.yml --ref three-knobs-dband`.
- But a dispatch also runs nightly's whole matrix (cargo suites, up to 240 min), and once merged the job would run every night. Guarding it behind a dispatch input, installing numpy and uploading the store as an artifact is more than a few lines, and it is outside the tier conventions of ADR-0080. **None is added.**
- **Route:** a Linux container or runner with ≥ 16 GB, running `confirm_rev6.py` with two added parts (OVEND6-c, FALSE-c), after the reader fix above.

### 15.11 The onset is late against U's own objective; a candidate onset from U (R7), checked against the gate (2026-11-29; algebra and the fluid predictor only, no runs)

**Correction to §15.10.3's framing (after review).**
- The (a)/(b) split is dropped.
- "The cause is the reader" is withdrawn. The registered defect stands under both scorings:
  - in U, B″ beats the no-queue arm only for overloads ending by about 0.22/δ s;
  - the measured cell is a sustained 40 s overload.
- §15.10's numbers stand.

#### 15.11.1 Where the factor of about 1.9 comes from

R5's onset is s_b = (c + x̄ô)/δ (0.414/δ at T = 0.4). U's break-even in §15.10 is about 0.22/δ. Both are ∝ 1/δ, so their ratio is a property of the inputs, not of δ. Write u = c/(x̄ô) and a = u/(1 + u) (§15.2).

```text
   s_b  =  c / (δ·a)                                   the first slice's marginal gain δ·a/c against the hazard 1/t_ov (§13.2, linearised at d₁)
   t₁   =  c / (δ·ln(1 + u))                           the whole band's U gain δ·ln(d₁/ô) against the stake c (§13.2, "unlinearised ... t₁ ≤ s_b")
   t₁′  =  (c/x̄)·g / (δ·ln(1 + u)) ,   g = 1/(1 − κ·c/x̄)   the same with the stake the reserve actually returns (§15.10.1's lag)

   s_b / t₁′  =  [ ln(1 + u)/a ] · [ x̄ / g ]  =  1.757 · 1.115  =  1.96        (T = 0.4, this cell)
```

The two factors:
- **The gain.** Shedding the whole band gains δ·ln(1 + u), while the first slice gains only δ·a. The ratio ln(1 + u)/a ≥ 1, with equality only as u → 0. It is 1.76 at T = 0.4, 2.44 at T = 1 and 3.02 at T = 2.
- **The stake.** It is §15.10's 25 % mispricing: 1.115 in this cell. It points the same way.

**Does a forecast assumption make holding to s_b correct?**
- **The forecast is not the difference.** Both lines use the same Gott hazard 1/t_ov. Holding to s_b would be U-optimal only under a hazard about 1.76/t_ov (times 1.115 with the lag), that is P(persist ≥ s | t) = (t/(t + s))^1.76. §13 does not derive that, and Gott gives exponent 1.
- **What does hold the band to s_b** is a valuation premise, not a forecast: the band treated as a Kelly bankroll, with the log taken on the stake (§14.4).
  - Under it, G(f) = −(δ/c)·ln(1 − a·f) + ln(1 − f)/t_ov.
  - Its slope at f = 0 is 1/s_b − 1/t_ov (§15.2), whether the gain is linearised or not. So the onset is the first slice's break-even.
  - Under U read as a flow (§13.2's own objective, risk-neutral in units), the value of shedding is V(f) = −δ·ln(1 − a·f) − f·c/t_ov. That is convex in f, so the whole band pays from t₁ on.
- **§14.4 records the bankroll as "the Q33 choice"; it is not derived.** Against the law's own objective the onset is therefore late, by ln(1 + u)/a, and by the stake factor on top of that.

**The sentence for the owner (Q33, with Q24).** "The sender values its reserve as a Kelly bankroll, shedding a slice only once that slice's own marginal delay gain beats the hazard, not when the whole band's U gain beats the stake."
- **Accept:** s_b stands, and the band of §15.4 is the price of that premise.
- **Reject:** the onset is t₁ (below).

#### 15.11.2 A candidate onset from U: R7

**The sentence.** Keep R5's ramp, and start it where U's flow says the whole band pays (t₁), not where the first slice pays (s_b).

```text
   w  =  ( c⁺/x̄ ) / max( 1 ,  δ·t_ov·ln(1 + c⁺/(x̄·ô)) / c⁺ )                                           (R7)
```

| symbol | provenance |
|---|---|
| c⁺, x̄, ô, t_ov, δ | §13.3, unchanged |
| ln(1 + c⁺/(x̄ô)) = ln(d₁/ô) | U's own δ·log(delay) over the whole band (§13.2's t₁). Nothing is added |
| the stake c⁺ (in seconds of service) | §13.2, unchanged |
| max(1, ·) and the ramp 1/y | R5's (Q33), unchanged; gauged as `onset_bind` |

**No new constant.** Against R5 the only change is that the divisor (c⁺ + x̄ô) becomes c⁺/ln(1 + c⁺/(x̄ô)).

**The stake correction is not folded in.**
- g needs κ = (λ − λ₂)/(λW), and λ₂, the rate after the end, is not known while the overload lasts. Folding it in would need a forecast of λ₂, which is a new input with no provenance.
- The cleaner fix is the estimator: read an end faster than one λ̂ window. That is recorded and not changed here. Without g, R7's onset is the 1.76 part of the 1.96.

**Shape.**
- **Units:** δ·t_ov·ln(·)/c⁺ is dimensionless.
- **R7's onset is never later than R5's.** Since ln(1 + u) ≥ u/(1 + u), t₁ ≤ s_b, and t₁ → s_b as u → 0 (a band small against the path's delay).
- **Headroom (x̂ ≤ 1):** t_ov = 0, so w = c⁺ exactly, as in R5.
- **The video price stays inert in 40 s.** In OV-long-v the onset moves from 202 / 402 / 602 s to 83 / 133 / 178 s at T = 1 / 2 / 3.
- **T = ∞ is open.** c⁺ = ∞ makes ln(1 + ∞)/∞ = ∞/∞, which is NaN in IEEE arithmetic; the limit is 0, so w = ∞.
  - Adopting R7 needs a NaN-free form that is the same expression at every T, with a test, because a branch at T = ∞ would be a mode bit.
  - None is proposed here. **This is a blocker for adoption, not for the evaluation.**
- **Monotone** in δ and t_ov (y increases).
- **Bounded elasticities past the onset,** all in measured inputs: ∂ln w/∂ln δ = −1; ∂ln w/∂ln c ∈ [1, 2); ∂ln w/∂ln ô = u/((1 + u)·ln(1 + u)) ∈ (0, 1]; ∂ln w/∂ln x̄ ∈ (−1, 0].
  - Each lies in the same bounded class as R5's (R5: −1, [1, 2), (0, 1], (−1, 0]).
  - This is unlike R6, whose E = 1 + c/(x̄ô) is unbounded (§15.7.3).

**The ±2 % continuity gate (checked first, before any number).**
- Across δ/1.02 to 1.02·δ, w changes by at most the factor 1.0404, attained only past the onset, where w ∝ 1/δ. That is the same as R5, so a fixed SLOPE = 1 admits R7 at every reachable input.
- At the onset itself there is a kink, not a step: the slope changes from 0 to −1, as in R5.
- **R7 passes the gate by construction; R6 fails it (§15.8).**

**What it costs (Q34).**
- The earlier onset makes a false overload reading shed sooner.
- In the CL drain at T = 2, δ = 50 (u ≈ 110), the onset moves from s_b ≈ 40 ms to t₁ ≈ 8 ms. That is a factor ln(1 + u)(1 + u)/u = 4.75, logarithmic in u rather than R6's linear E.
- Q34 stays open and matters more under R7.

#### 15.11.3 What R7 would close (fluid model of §15.1, t\* calibrated per T on B″; not a prediction for a run)

At T = 0.4, p50 against the stored arm (positive: faster; the bar is 0.0086 s):

| δ | 0.02 | 0.03 | 0.04 | 0.043 | 0.045 | 0.05 | 0.07 | 0.1 | 0.118 |
|---|---|---|---|---|---|---|---|---|---|
| R5 | −0.162 | −0.140 | −0.085 | −0.074 | −0.067 | −0.053 | −0.016 | +0.012 | +0.022 |
| R7 | −0.108 | −0.046 | −0.015 | −0.009 | −0.005 | +0.003 | +0.024 | +0.040 | +0.046 |
| R7 − R5 steady share | −0.0012 | −0.0008 | −0.0006 | −0.0006 | −0.0005 | −0.0005 | −0.0003 | −0.0002 | −0.0002 |

- **The band narrows** from δ ≈ 0.078 to about 0.043 at T = 0.4. R6 reached 0.041 and failed the gate; R7 passes it.
- **At δ = 0.05, R7 reads equivalent** (+3 ms), not dominates.
- **At T = 1 and T = 2 the onset factor is larger** (2.44 and 3.02). p50 falls by 0.1–0.5 s at mid δ, at a share cost of up to −0.008 (T = 1) and −0.021 (T = 2). These are not the best point.
- **Below δ ≈ 0.043 at T = 0.4,** the remainder is the ramp (Q33) and, below t₁ > t\* (δ ≲ 0.016), the onset itself.

**In an overload that ends, R7 gives up the reserve earlier, by design.** By §15.10's U column, that is the side U prefers in this link; the reader cannot price it either way.

**Status.**
- R7 is a candidate. It is not adopted, and nothing is built or run.
- **Owed before any run:**
  1. the owner's answer to the sentence above;
  2. a NaN-free form at T = ∞;
  3. the gate test written red-first in `test_toy2` (±2 % at the presets, and the elasticity bounds above);
  4. a registration in the §15.5 style.
- The roadmap node stays open.

### 15.12 Four paper checks of R7, and which arm the engine matches (2026-11-29; algebra and the fluid predictor only, no runs)

**Correction to §15.11.3.** At δ = 0.05, T = 0.4, R7's +3 ms lies inside the 8.6 ms bar. That is a tie ("equivalent"), not a win.

**Which arm the engine's own Realtime matches.**
- §3 says the stored (no-queue) arm "flatters the engine". The engine sends a Realtime first send at once into quinn's 4 MiB datagram queue, which has no deadline, and the engine-queue arm models exactly that.
- §14 and the note at the top of this document call the no-queue arm "the fair old-design baseline". The reason given there: the engine's hand-off gate (`reg-handoff-gate.md`, branch `sender-queue-law`) removes most of that queue.
- That gate is not on this branch. The roadmap on main tracks its plan runs.
- **So the shipped engine matches the engine-queue arm.** The no-queue arm is the engine as it would be with the unmerged hand-off gate.
- In this δ range, R5 dominates the engine-queue arm in every overload cell. It loses only against the no-queue arm.
- The results files' name "today's Realtime" covers both arms. It should be read as "today's design, with and without the engine queue".

#### 15.12.1 Words in every registered cell

The word is registered at each build's best finite-T point, T = 0.4 in every overload cell. T = 1 and T = 2 are reported only.
- R5's T = 0.4 words were measured (`results-rev5.md`, `results-rev6.md`).
- R7's words are on paper: the fluid model of §15.1, plus R7 − R5 from §15.11.3.

**T = 0.4.** Share bars ≈ 0.0096, p50 bars ≈ 0.0086 s.

| cell (δ) | R5 vs no-queue | R5 vs engine-queue | R7 vs no-queue (paper) | R7 vs engine-queue (paper) |
|---|---|---|---|---|
| OV-long-c (0.05) | **worse**: p50 −0.053 s | dominates | **equivalent**: p50 +0.003 s, share −0.0060 | dominates |
| OV-long-m (0.1) | dominates (p50 +0.013 s) | dominates | dominates (p50 +0.040 s, share −0.0065) | dominates |
| OV-long-q (0.118) | dominates (+0.022 s) | dominates | dominates (+0.046 s, −0.0067) | dominates |
| OV-long (50) | dominates | dominates | dominates (R7's cap differs from R5's by under 1 ms past 8 ms) | dominates |
| OV-long-v (0.005) | equivalent | equivalent | **identical to R5**: y_max = 0.83 (§15.12.3) | equivalent |
| CLc, CLc-v, CL-long-v | identical to A | identical to A | identical where y_max·F ≤ 1 (F below); y = 0 throughout CLc and CLc-v (no sheds); CL-long-v (δ = 0.005) has s_b ≥ 200 s, so identical | the same (the two arms' rows are identical in these cells) |
| CL, CL-long, CLw-long (50) | A's words (better on time) | the same | **not identical by arithmetic** (§15.12.4): the one live tick (CL, T = 2, seed 2, y_max = 0.35) reads y = 1.66 under R7. Word not predictable on paper | the same |

F = ln(1 + u)·(1 + u)/u is R7's onset factor over R5. In CL, F = 3.25 at T = 0.4 and 4.75 at T = 2.

**T = 1 and T = 2 (reported only).** Steady share against the no-queue arm. R5's figures are measured; R7's add §15.11.3's R7 − R5.

| | R5 share (B″ level − 0.8082) | R7 share | share bar | R5 p50 | R7 p50 | engine-queue arm p50 |
|---|---|---|---|---|---|---|
| T = 1, δ = 0.1 / 0.118 | −0.0146 / −0.0151 | −0.017 / −0.017 | 0.0096 | 0.522 / 0.461 s | 0.271 / 0.244 s | ≈ 0.74 s |
| T = 2, δ = 0.1 / 0.118 | −0.0199 / −0.0241 | −0.031 / −0.034 | 0.0096 | 1.611 / 1.383 s | 0.598 / 0.521 s | ≈ 0.74 s |
| T = 1, δ = 0.05 | not run | R5 − 0.0048 | 0.0096 | 0.819 s (fluid) | 0.447 s | ≈ 0.74 s |
| T = 2, δ = 0.05 | not run | R5 − 0.0214 | 0.0096 | 1.627 s (fluid) | 1.101 s | ≈ 0.74 s |

**What R7 adds on share.** −0.008 is R7's largest added share cost at T = 1 (δ = 0.03), 0.83 of a bar. −0.021 is its largest at T = 2 (δ = 0.05), 2.2 bars.
- Both add to R5's own deficit, which is already beyond the bar at T ≥ 1 against both arms.
- So at T = 1 and T = 2, both laws read **worse** against the no-queue arm.
- Against the engine-queue arm they read a **trade**: share worse beyond the bar, and delay better wherever p50 is below ≈ 0.74 s. R5 at T = 1 and δ = 0.05 (0.819 s) and R5 at T = 2 are worse on delay too.
- **R7 does not change any registered word except OV-long-c against the no-queue arm** (worse becomes equivalent). The CL outage cells are not predictable on paper.

#### 15.12.2 The ramp's provenance

R7's onset t₁ comes from U read as a flow. Under that same reading, V(f) is convex in the shed fraction, so past t₁ the U optimum is the whole band at once (§15.11.1). The ramp w = (c/x̄)·t₁/t_ov is therefore not U's, and it is not Kelly's either: Kelly's ramp belongs to the onset s_b that R7 rejects.
- **A Gott reading fits it.** t₁/t_ov is Gott's probability that an overload which has reached t₁ is still running at t_ov: P(D ≥ t | D ≥ t₁) = t₁/t under the scale-free prior. So R7 holds the band in proportion to that survival.
- **But no objective is maximised by that rule, so it is a reading, not a derivation.**
- **The honest sentence: "we kept R5's slope 1".** It is the slowest relaxation that passes the ±2 % gate with SLOPE = 1, and nothing more. The derivation stops here: the ramp is an open Q33 choice under R7, as under R5.

#### 15.12.3 The onset at the video price, recomputed

§15.11.2 gave the onsets in OV-long-v only for T ≥ 1. With the OV-long-v inputs (c = T − 0.105, x̂ = 1.226, ô = 0.095), t₁ = c/(δ·ln(1 + c/(x̂ô))):

| T | 0.4 | 0.6 | 1 | 2 | 3 |
|---|---|---|---|---|---|
| R5 onset s_b | 82 s | 122 s | 202 s | 402 s | 602 s |
| R7 onset t₁ | **47 s** | 60 s | 83 s | 133 s | 178 s |

- **The margin over the cell.** The overload clock starts at ≈ 1.25 s and runs to the last hand-over at 40 s, so t_ov ≤ 38.75 s. At T = 0.4, y_max = 38.75/46.7 = 0.83, a margin of 8 s (17 %).
- R7 is therefore identical to R5 in OV-long-v by arithmetic.
- **The margin is thin.** An overload clock started 8 s earlier, or a cell longer than ≈ 48 s, would put R7's ramp to work at the video price.

#### 15.12.4 The false alarm, the after-outage path, and T = ∞

**Against the estimator's own resolution.**
- In CL, R ≈ 0.018 s, so srtt ≲ 0.018 s. That gives λ̂'s window W = 8·srtt ≲ 0.14 s, and a D̂ round of about one srtt.
- At δ = 50, T = 2, R5's onset is 40 ms: about 2–3 D̂ rounds, and under a third of W. R7's onset is 8 ms: **shorter than one D̂ round**. So under R7 a single high D̂ reading can start the shed.
- The one false episode seen (§13.3, CL, T = 2, seed 2) lasted 14 ms. Under R5 it stays before the onset (y = 0.35, free band only). Under R7 it passes the onset (y = 1.66), and the cap falls to (c/x̄)/1.66 ≈ 1.19 s, so drain units older than 1.19 s expire.
  - Those units are already late against τ = 0.4 s. So on time should not fall, but delivered would. The size is not derivable on paper.
- **R7 turns §13.3's observed false episode into a shed.** That is a concrete Q34 cost.

**The after-outage path (`model-defect-ge-after-outage`, §15.7.4, §15.8).** If the inferred chain starts t_ov during a drain, a blown burst estimate drives repair to R_MAX until the link overfills, D̂ falls below λ̂, and x̂ rises above 1.
- That lasts the drain, which takes seconds. Both onsets (40 ms and 8 ms) are passed, so both laws shed.
- They differ in depth past the onset: R7's cap is F = 4.75 times lower than R5's at the same age (R6's was about 56×).
- The engine has no wait limit, and the toy cannot produce the chain (σ² = 1). So this stays an inferred risk, now 4.75× deeper under R7.

**T = ∞ as one expression.** With b = x̄ô/(c⁺ + x̄ô), R7's ramp variable is

```text
   y  =  δ·t_ov·ln( b^(−b) ) / ( x̄ô·(1 − b) )          (= δ·t_ov·ln(1 + c⁺/(x̄ô))/c⁺ for finite c⁺ > 0)
   w  =  ( c⁺/x̄ ) / max(1, y)
```

- **At T = ∞:** c⁺ = ∞ gives b = x̄ô/∞ = 0, b^(−b) = 0^(−0) = 1 (IEEE, Python, Rust and JS alike), ln 1 = 0 and y = 0/(x̄ô) = 0. Then w = ∞/x̄ = ∞.
  - There is no isFinite, no comparison on Infinity, and no ∞/∞.
  - It agrees with the log1p form to 1e−11 relative at c⁺ = 1e−6 and 1e6 (checked). At c⁺ = 1e300 it underflows to 0 where the log1p form gives 3e−298, which is harmless.
- **One corner is still open: T ≤ R (c⁺ = 0).**
  - There b = 1, and both ln(1^(−1)) and 1 − b are 0, so the expression is 0/0.
  - R5 never meets this corner, because its divisor c⁺ + x̄ô is > 0.
  - The first clause (a + R ≥ T) already expires every head there, but the law must still not produce NaN.
  - **This blocks adoption with T ≤ R in range, as T = ∞ did before.** No fix is proposed here.

**Status.** R7 is unchanged as a candidate: not adopted, not built, not run.
- Against §15.11 it now carries:
  - a ramp kept by choice ("slope 1"), not derived;
  - a thin margin at the video price (8 s at T = 0.4);
  - an onset below one estimator round at δ = 50 in CL, which turns the one observed false episode into a shed;
  - the T ≤ R corner.
- Owed before any run, as in §15.11: the owner's answer to the Kelly-bankroll sentence, a red-first gate test, and a registration.

### 15.13 R7′: the ramp from U's secant odds, the T ≤ R corner, the onset one estimator round late, and R7′ in every cell (2026-11-30; algebra, `toy2.wait_limit_w7`, `tools/toy/rev7_fluid.py`; no runs)

This section answers the four blockers that §15.12 left on R7. The answer is a successor, **R7′**. Its onset is R7's t₁ moved one round later, and it changes R7's §15.11.3 numbers by under 1 ms. It differs from R7 only at high δ and in the CL cells, where blocker 3 lives.

#### 15.13.1 Blocker 1: the ramp, derived as far as it can be

**From U alone, read as a flow (§13.2's Q24 choice), no ramp can be derived.** (Qualified in §15.13.7: with a log on the stake, R6's G of §15.2, there is an interior optimum, so the claim holds only under the flow reading.)
- The value of shedding the fraction f of the band, with U read as a flow (§13.2, §15.11.1), is

```text
   V(f)  =  −δ·ln(1 − a·f)  −  f·c/t′ ,          a = c/(c + x̄ô) ,   t′ the overload age the forecast uses
```

- V is convex in f and V(0) = 0, so its maximum on [0, 1] is at f = 0 or f = 1. U's optimum is therefore the jump at t₁ (§13.2), and the jump is a step in δ, which is a mode switch.
- **So every continuous law is a relaxation, and it needs a premise from outside U.** This part of blocker 1 cannot be closed. The rest of the derivation shows which premise is needed and that nothing else is.

**The premise already on record: Q33, Kelly's bankroll at fixed odds** (Kelly 1956, cited in §13.2; re-placed at every instant, §14.3). Take odds of ρ per second of persistence for each unit of band staked, and Gott's hazard 1/t′:

```text
   G(f)  =  ρ·f  +  ln(1 − f)/t′          ⇒          f*  =  1 − 1/(ρ·t′) ,   onset at t′ = 1/ρ
```

With fixed odds, the onset is 1/ρ and the ramp is the Kelly fraction. Neither is a separate choice.

**Two requirements select the odds among fixed odds** (written as "U forces the odds"; overstated, corrected in §15.13.7: requirement 2 restates "onset ≤ t₁", requirement 1 holds only weakly, and the shed f\* itself loses U on part of the ramp):
1. **No shed where every shed loses U.** By convexity V(f) ≤ f·V(1), so for t′ < t₁ every f in (0, 1] has V(f) < 0.
2. **The shed starts where shedding the whole band pays.** V(1) > 0 for every t′ > t₁.

- If ρ > 1/t₁, the law sheds on (1/ρ, t₁), which breaks requirement 1.
- If ρ < 1/t₁, it holds the whole band on (t₁, 1/ρ), which breaks requirement 2. That is R5: it uses the tangent odds ρ = δa/c = 1/s_b.
- **So among fixed odds, only the secant of U's delay term over the band meets both requirements as worded** (§15.13.7: §14.3's horizon family meets them too, so they fix the onset, not the ramp; the secant is a designer choice):

```text
   ρ  =  1/t₁  =  δ·ln(1 + c/(x̄ô)) / c  =  δ / ( x̄·L(d₁, ô) ) ,          L(p, q) = (p − q)/ln(p/q) , the logarithmic mean
```

- **The reading:** R5 prices each second of wait at the delay d₁ at the top of the band, where log's tangent is flattest. R7′ prices it at L(d₁, ô), the point where log's tangent equals its secant over the band (the mean-value point).

**The ramp follows from the odds:**

```text
   f  =  1 − t₁/t′          w  =  (c/x̄)·(1 − f)  =  (c/x̄) / max(1, t′/t₁)
```

This is R7's ramp in t′; R7's is in t_ov, and the two differ by the round R (§15.13.3, §15.13.7). Test: `test_kelly_on_the_secant_odds_and_U_break_even`.

**Why the odds are fixed rather than U's own curved gain.**
- Using U's own curvature in place of fixed odds gives R6 (§15.2), whose δ-elasticity 1 + c/(x̄ô) has no bound; the ±2 % gate refuted it (§15.8, §15.9).
- With fixed odds, w ∝ 1/δ past the onset, so the elasticity is exactly −1.
- So "fixed odds" is the part of the Kelly premise that the gate leaves standing. Fixed odds are the Q33 premise; **the chord (secant) odds are an added premise.** §15.11.1 says the bankroll premise gives the onset s_b (the tangent odds), so the secant is not that premise (§15.13.7).

**Correction to §15.12.2.**
- "Kelly's ramp belongs to the onset s_b that R7 rejects" is wrong. Kelly's ramp belongs to whatever fixed odds are posted: tangent odds give s_b, secant odds give t₁.
- The sentence "we kept R5's slope 1" and the Gott-survival reading are withdrawn. The ramp is Kelly's, on the secant odds, which are a designer choice (§15.13.7), not forced by U.

**Against the doc's other figures** (T = 0.4, OV-long link):
- s_b = 0.414/δ is the tangent onset.
- t₁ = 0.235/δ is the secant onset.
- §15.10's ex-post U break-even, E_U ≈ 0.22/δ s of hand-over, is a different quantity: an end time, inside the window, with the stake factor g. It agrees with t₁ to about 7 %, which is a consistency check, not provenance.

**Blocker 1: closed to R5's level, plus one choice** (corrected in §15.13.7). R7′'s ramp rests on what R5's rests on, the Q33 bankroll premise with fixed odds, and on one more premise: the secant odds, i.e. t₁ as the onset, a designer choice (the earliest onset meeting the weak requirement 1). That a ramp cannot come from U alone is shown above under the flow reading (Q24), not in general.

#### 15.13.2 Blocker 2: T ≤ R in one expression

**The secant odds as the code computes them.** With b = x̄ô/(c⁺ + x̄ô) ∈ (0, 1]:

```text
   S  =  ln( b^(−b) ) / max(1 − b, φ) / (x̄ô)          (= ln(1 + c⁺/(x̄ô))/c⁺ for 0 < c⁺ < ∞)          toy2.secant_odds
```

**φ never reaches the output, so it has no value to justify.**
1. For every float b < 1, 1 − b ≥ 2⁻⁵³. The largest float below 1 is 1 − 2⁻⁵³, and the subtraction is exact (Sterbenz). So for any φ ≤ 2⁻⁵³ the max returns 1 − b.
2. When b = 1, the numerator ln(1^(−1)) is exactly 0, so S = 0.0 for every φ > 0.
3. φ divides the numerator alone, so 0/φ is 0 even at the least subnormal.

- The code uses φ = 2⁻⁵³. Test `test_floor_value_does_not_reach_the_output` checks bit identity for φ ∈ {2⁻⁵³, 2⁻⁶⁰, 2⁻¹⁰⁷⁴}.
- **Its bind gauge is §13.3's `den_bind`.** The max binds exactly where c⁺ = 0 (and below c⁺ ≈ 10⁻¹⁷ s, where c⁺ + x̄ô rounds to x̄ô), which is the c⁺ clamp's own bind set. No new gauge is needed.

**The corners, by arithmetic:**
- **T ≤ R:** c⁺ = 0, b = 1 and S = 0.0, so w = 0/x̄/max(1, 0) = 0.0. The true limit of S is 1/(x̄ô), but w is 0 whatever S is.
- **T = ∞:** b = x̄ô/∞ = 0, 0^(−0) = 1 (IEEE, Python, Rust and JS alike), so S = 0.0 and w = ∞/x̄ = ∞.
- There is no 0/0, no ∞/∞, no isFinite and no comparison. Python raises no ZeroDivisionError.

**Why w = 0 is the right limit:**
1. **The clauses agree.** At T ≤ R, clause 1 (a + R ≥ T) holds at every age, so every head expires. w = 0 says the same thing.
2. **No step.** 0 ≤ w ≤ c⁺/x̄, so the effective threshold min(T − R, w) goes to 0 as T ↓ R, whatever S reads. Test: `test_t_le_R_limit_is_zero_continuous_and_nan_free`, at T = R + 10⁻¹⁵ … 10⁻³, non-decreasing in T.
3. **R7′ reduces to R5 at the corner.** On a band of zero width the secant is the tangent: S → 1/(x̄ô), which is R5's 1/(c⁺ + x̄ô) at c⁺ = 0.

**Precision.**
- The relative error of the b form is about ε/(b·ln(1/b)): about 10⁻¹¹ at c⁺ = 10⁻⁶ s and at 10⁶ s.
- Below c⁺ ≈ 10⁻¹⁵ s, S reads low or 0. There w < 10⁻¹⁵ s whatever S is, which is §13.3's one-ulp class.

**Blocker 2: closed.**

#### 15.13.3 Blocker 3: the onset at least one estimator round after the clock starts

**The sentence.** Gott's forecast is applied to the age of the overload that the estimator has evidenced. The reading that starts the clock shows an overload. It does not show that the overload persists until a later D̂ round can contradict it, and that round closes within R.

```text
   t′  =  (t_ov − R)⁺
   y   =  δ·(t_ov − R)⁺·S                                                                                    (R7′)
   w   =  (c⁺/x̄) / max(1, y)
```

| symbol | provenance |
|---|---|
| c⁺, x̄, ô, t_ov, δ | §13.3, unchanged (measured or declared) |
| S | §15.13.1: U's secant odds (U's δ·log(delay), §1 of the paper); the computed form is §15.13.2's |
| R (the round) | the law's own input (§13.3): R = srtt + max(4·rttvar, g) + ack_delay_max (RFC 6298 §2, RFC 9002 §6.2.1; `toy2.R_now`). A D̂ round closes on the first report that covers a datagram sent after the round began (`toy2.dhat_close_round`), and R is the time by which such a report is due. No new input |
| (·)⁺ on the age | the evidenced age. It is a clamp, gauged as `age_bind` (the share of overload dequeues with t_ov ≤ R), owed in the build |
| max(1, ·) | the Kelly onset (§15.13.1), gauged as `onset_bind` (unchanged) |
| the ramp 1/y | Kelly's fraction (Q33's bankroll premise) at the secant odds, which are a designer choice, not forced (§15.13.1, §15.13.7) |

**Shape.**
- **The onset is at t_ov = R + t₁ ≥ R at every δ.** For t_ov ≤ R, w = c⁺/x̄ exactly (`test_onset_is_one_round_after_r7s`).
- **δ enters only through the linear factor in y.** Past the onset w ∝ 1/δ: the elasticity is exactly −1, so a ±2 % nudge moves w by at most 2.04 %. The kink at y = 1 is a change of slope, not a step.
  - `test_continuity_within_2_percent_at_each_preset` checks this at δ ∈ {0.005, 0.01, 0.03, 0.043, 0.05, 0.078, 0.1, 0.118, 0.5, 5, 50} (Bulk, Auto, Realtime and every cell δ), at T from R + 10⁻⁶ to 10⁴, through the onset, at 2 %, 0.2 % and 0.02 %.
- **Monotone:** non-increasing in δ, t_ov and x̄; non-decreasing in T through T = R and up to ∞ (`test_monotone`).
- **In t_ov past the onset** the elasticity is −t/(t − R), which lies in [−(1 + R/t₁), −1). That bound grows with δ (about 23 at δ = 50, T = 0.4) and R is a noisy input (§15.13.7). The time profile is R7's moved later by R, and it is no steeper in absolute time. It is state, not a dial.
- **NO-MODE-SWITCH.** One expression, with three max clamps (c⁺, the age, the onset) and the output-free φ. Nothing compares a dial with a constant (`test_branch_free` denies `if`, `else`, `==`, `<` and `>` in both functions).

**Against blocker 3** (CL drain, δ = 50; §15.8's inputs: x̄ = 1.0007, ô = 0.018 s, R = 0.0176 s):

| T | R5 onset | R7 onset | R7′ onset | the 14 ms false episode (§13.3) |
|---|---|---|---|---|
| 0.4 | 8.0 ms | 2.5 ms | **20.1 ms** | R5 y = 1.75 (sheds), R7 5.7, **R7′ y = 0 (free band only)** |
| 2 | 40.0 ms | 8.4 ms | **26.0 ms** | R5 0.35, R7 1.66, **R7′ 0** |

- **R7′ is identical to R5 at the one observed episode.** It sheds less than R5 at T = 0.4.
- **Its margin is thinner than R5's:** 26/14 = 1.9×, against R5's 2.9× at T = 2. Test: `test_the_cl_false_episode_stays_before_the_onset`.
- **R5 has the same defect at δ = 50.** Its onset is 8.3 ms in OV-long against a round of R = 104 ms; the measured B″ rows at δ = 50 carry it. R7′ moves that onset to 109 ms. In a 40 s overload this changes p50 by under 1 ms (+0.077 s in the fluid model either way).
- **Cost at mid δ:** 0.104 s added to a 4.71 s onset (T = 0.4, δ = 0.05). p50 moves by under 1 ms (§15.13.4).

**Blocker 3: closed,** with one owner choice: one round = R, the round's due time. srtt (the mean round) is shorter and would thin the margin. Two rounds would double it and double the cost.

#### 15.13.4 Blocker 4: R7′ in every cell §15.12 checked

**Every cell reading in this subsection is a fluid-model prediction; nothing here calls `toy2.run`** (labelled after review, §15.13.7). The tools:
- `rev7_fluid.py` holds §15.1's fluid model (t\* = 15.22 s at T = 0.4).
- §15.10's OV-end(E) model (`rev5_hedge`) runs with each law put in turn into its stepped queue.
- Shares are anchored on B″'s measured rows at δ = 0.05 and moved by each law's descent cost (§13.10.2).
- `test_the_predictor_evaluates_this_law` pins the vectorised R7′ to `toy2.wait_limit_w7`.

**Sustained OV-long, T = 0.4, against the hand-off-gated engine (no-queue arm).** p50 is positive when faster, with a bar of 0.0086 s. The share bar is 0.0096, and the engine-queue arm's share bar is 0.0088.

| δ | onset R5 / R7′ | p50 R5 (fluid) | p50 R7 (fluid) | p50 R7′ (fluid) | R7′ share | word, R7′ vs no-queue | R7′ share vs engine-queue |
|---|---|---|---|---|---|---|---|
| 0.005 | 82.7 / 47.2 s | −0.162 | −0.162 | −0.162 | −0.0015 | worse | −0.0027 |
| 0.01 | 41.4 / 23.6 s | −0.162 | −0.162 | −0.162 | −0.0035 | worse | −0.0047 |
| 0.02 | 20.7 / 11.9 s | −0.162 | −0.108 | −0.109 | −0.0050 | worse | −0.0062 |
| 0.03 | 13.8 / 7.95 s | −0.140 | −0.046 | −0.047 | −0.0056 | worse | −0.0068 |
| 0.04 | 10.3 / 5.99 s | −0.085 | −0.015 | −0.016 | −0.0058 | worse | −0.0070 |
| 0.043 | 9.62 / 5.58 s | −0.074 | −0.009 | −0.010 | −0.0059 | worse | −0.0071 |
| 0.045 | 9.19 / 5.34 s | −0.067 | −0.005 | −0.006 | −0.0059 | equivalent | −0.0071 |
| 0.05 | 8.27 / 4.81 s | −0.053 | +0.003 | +0.003 | −0.0060 | equivalent | −0.0072 |
| 0.06 | 6.89 / 4.03 s | −0.031 | +0.015 | +0.015 | −0.0061 | dominates | −0.0073 |
| 0.078 | 5.30 / 3.12 s | −0.006 | +0.030 | +0.029 | −0.0062 | dominates | −0.0074 |
| 0.1 | 4.14 / 2.46 s | +0.012 | +0.040 | +0.040 | −0.0063 | dominates | −0.0075 |
| 0.118 | 3.51 / 2.10 s | +0.022 | +0.046 | +0.045 | −0.0063 | dominates | −0.0075 |
| 50 | 0.008 / 0.109 s | +0.077 | +0.077 | +0.077 | −0.0015 | dominates | −0.0027 |

- **The R7 column reproduces §15.11.3 to the digit.** R7′ is within 1 ms of R7 at every δ.
- **Against the gated engine, R7′ does not tie across δ ≈ 0.005–0.078.**
  - It ties from δ ≈ 0.044 and dominates from about 0.06.
  - For 0.005 < δ < 0.044 it reads worse on p50: −0.162 s for δ ≤ 0.015, where R7′'s onset falls after t\*, so no ramp can act; −0.109 s at 0.02; −0.016 s at 0.04.
  - That is R7's band (§15.11.3), and blockers 1–3 do not move it. What remains is the price of the relaxation. U's own optimum, the jump at t₁, would tie down to δ ≈ 0.0155, where t₁ = t\*; below that, only the onset or the forecast can act (Q24). The jump is excluded by the no-mode-switch rule.
- **Against the shipped engine (engine-queue arm),** R7′ is predicted (fluid) to dominate at every δ in the sustained cell; the on-time figure below is R5's and R6's measured rows, not R7′'s. Its share sits 0.0013–0.0061 inside the bar, its p50 (at most 0.334 s) is at least 0.4 s better than the arm's ≈ 0.74 s, and its on time is about +0.80 (results-rev6 C05, R5 and R6 rows). The thinnest margin is 0.0013, at δ = 0.1–0.118.

**The registered cells** (T = 0.4 words; R5's measured, R7′'s on paper):

| cell (δ) | R5 vs no-queue | R7′ vs no-queue | R7′ vs engine-queue | how |
|---|---|---|---|---|
| OV-long-c (0.05) | worse (p50 −0.053 s) | **equivalent** (+0.003 s, share −0.0060) | dominates | fluid |
| OV-long-m (0.1) | dominates | dominates (+0.040 s, −0.0063) | dominates | fluid |
| OV-long-q (0.118) | dominates | dominates (+0.045 s, −0.0063) | dominates | fluid |
| OV-long (50) | dominates | dominates (onset 109 ms, p50 unchanged) | dominates | fluid |
| OV-long-v (0.005) | equivalent | **identical to R5:** onset 46.9 s (T = 0.4) against t_ov ≤ 38.75 s, a margin of 8.2 s; 59.8 / 82.9 / 133 / 178 s at T = 0.6 / 1 / 2 / 3 | equivalent | arithmetic |
| CLc, CLc-v, CL-long-v | identical to A | identical: y = 0 throughout, or s_b ≥ 200 s | the same | arithmetic |
| CL, CL-long, CLw-long (50) | A's words (better on time) | **identical to B″** (changed from §15.12's "not predictable") | the same | arithmetic |

- **Why the CL row is identical.** §15.12.1 records one live tick across the CL rows: T = 2, seed 2, y_max = 0.35, an episode of 0.35·s_b = 14 ms. Every other tick reads y = 0. Both are shorter than R = 17.6 ms, so R7′'s y is 0.0 at every tick, and its cap is c⁺/x̄ wherever B″'s is.
- This rests on the stored y_max. A build has to re-gauge it with R7′'s own y.

**T = 1 and T = 2 (reported only).** These are R7's figures (§15.12.1), within 6 ms of p50:
- p50: 0.450 / 0.272 / 0.245 s at T = 1, and 1.107 / 0.601 / 0.524 s at T = 2 (δ = 0.05 / 0.1 / 0.118);
- share against R5: −0.0048 / −0.0024 / −0.0020 at T = 1, and −0.0214 / −0.0115 / −0.0097 at T = 2.
- The words are as in §15.12.1: worse against the no-queue arm, and a trade against the engine-queue arm.

**In an overload that ends: the OV-end(E) family at T = 0.4, against the no-queue arm.** This is new against §15.12, which had not evaluated the fluid model for R7. Every entry rests on the unvalidated lag-shed term ℓ (§15.10.1; OVEND6-c's witness, §15.13.5).

| δ | R7′ word over E (s of hand-over) | R5's word (§15.10.2) | OVEND6-c (E = 6): R5 / R7′ |
|---|---|---|---|
| 0.02 | dominates 3–5; equivalent 5.5–16; worse 16.5–40 | the same shape, worse from 16 | equivalent / equivalent |
| 0.05 | dominates 3–5; equivalent 5.5–7; **worse 7.5–21 (share)**; equivalent 21.5–40 | dominates ≤ 5; equivalent to 16.5; worse after (p50) | equivalent (share +0.0008) / equivalent (−0.0001) |
| 0.078 | dominates 3–4; **worse 5–16.5 (share)**; trade 17–24; dominates 24.5–40 | dominates ≤ 5; equivalent to 8; worse 8.5–20 | equivalent / **worse** |
| 0.1 | worse 4–16.5; trade 17–24.5; dominates 25–40 | worse ≈ 6.5–17; trade; dominates beyond | equivalent / worse |

- **R7′ trades words in this family.**
  - In long overloads it turns R5's p50 loss into a tie or a win.
  - In mid-length overloads it turns R5's tie into a share loss. At δ = 0.05, E = 10: −0.0037 against a bar of 0.0026, where R5 reads −0.0005.
- **This is R5's own above-band pattern** (§15.10.2: R5 worse at E ≈ 6.5–17 for δ ≥ 0.1) moved down by R7′'s onset factor: the shed is earlier, and its descent cost meets a share bar that is thin at short E.
- **In U** (R7′ − R5, the window's dU):
  - at δ = 0.05: +0.0002 at E = 10, +0.0051 at 20, +0.0101 at 40; −0.0003 / −0.0006 at E = 6 / 8;
  - at δ = 0.078 and 0.1: ≥ 0 at every E;
  - at δ = 0.02: −0.0009 / −0.0019 at E = 14 / 20.
  - Crediting the reserve at its whole-run worth changes none of these signs.
  - So U prefers R7′ except where the overload ends soon after R7′'s onset, which is the side of the hedge the forecast prices.
- **Against the engine-queue arm the family is not modelled** (as in §15.10.4).

**Blocker 4: answered, not closed in R7′'s favour.**
- R7′ keeps R7's results: OV-long-c becomes equivalent, the band narrows to δ ≈ 0.044, and R7′ is predicted (fluid) to dominate the shipped engine in every sustained cell.
- It does not tie the gated engine across 0.005–0.078.
- In overloads ending at E ≈ 5–21 s it reads worse on share than R5 does.

#### 15.13.5 Which VM cells are still needed, and what each would falsify

- **CTRL.**
  - **Needed:** only as the reproduction gate on whatever runner runs a new row (stop rule 1 of §15.5): B″ at δ = 0.05 against the no-queue arm must read share −0.0055 ± 0.0005 and p50 −0.053 ± 0.003 s.
  - **Falsifies:** comparability of the runner and store with the calibration that every table here uses (T₀ = 1.25 s, t\* = 15.22 s). It tests nothing about R7′.
  - It passed once (results-rev6). It is owed again only if the runner or the store changes.
- **OVEND6-c** (§15.10.4).
  - **Still needed, now with an R7′ row** added to B″ and rt.
  - **Falsifies:** the lag-shed term ℓ, through the witness (B″'s delivered share of the units handed over in [5.5, 6] s: 0.857 if ℓ holds, 0.900 if the cap is restored at E). Every OV-end prediction above rests on ℓ, and R7′'s rest on it more: 531 units at E = 6 against R5's 259.
  - **R7′'s row, predicted:** equivalent; steady share −0.0001 ± 0.0004 against rt; p50 at d_h.
  - **What it cannot do:** tell R5 from R7′ by its word, since R7′ − R5 = −0.0009 is below the 0.0012 bar.
  - **The cell that would falsify the mid-E cost** (§15.13.4) is E ≈ 10 at δ = 0.05. There R7′ is predicted worse (share −0.0037 against a 0.0026 bar) and R5 equivalent (−0.0005). It is not registered here (owner).
- **FALSE-c** (§15.10.4: CL-long drain, δ = 0.05, T = 0.4, `dhat_bias` 0.02).
  - **More needed under R7′.** Its onset there is 2.51 s against R5's 8.0 s (x̂ ≤ 1.04, ô = 0.018 s).
  - **Falsifies:** "a 2 % D̂ bias makes no false episode as long as the onset". Under R7′ the bound is 2.5 s, not 8 s.
  - **Predicted for R7′'s row:** y_max (R7′'s own y) ≤ 1 at every seed, and delivered and on time within [−0.001, 0] of the unbiased row. Low confidence: no stored data gives biased episode lengths.
  - If y_max > 1, R7′ sheds drain units at a band δ, which is a Q34 cost.
- **Outside the three, but the cell that tests blocker 3's fix: FALSE at δ = 50** (§15.7.5: CL-long, T = 2, bias 0.02).
  - **Falsifies:** "false episodes under the bias are shorter than R + t₁ = 26 ms" (R5: 40 ms).
  - It needs R7′'s y and t_ov's per-episode maximum as gauges.
- **Before any of these:** R7′ wired into `toy2` as a build (`wait_limit_form`), with its own y in the `onset_bind` and `y_max` gauges and the new `age_bind`. None is built here.

#### 15.13.6 Status and owner questions

**R7′ is a candidate:** not adopted, not built, not run.

| blocker | status |
|---|---|
| 1, the ramp | Kelly at fixed odds (Q33) on the secant odds, a designer choice, not forced by U (§15.13.7). Not derivable from U read as a flow (Q24); with a log on the stake there is an interior optimum |
| 2, T ≤ R | closed: one expression, w = 0, no step, φ never reaches the output |
| 3, the onset | closed: onset R + t₁ ≥ one round, continuous in δ, with R's provenance |
| 4, the cells | answered on the fluid model only: the band narrows to δ ≈ 0.044 and no further. R7′ is predicted to dominate the shipped engine in every sustained cell, and trades words against R5 in overloads that end |

**For the owner:**
1. **Q33 with secant odds: t₁ is a designer choice.** "The sender values its reserve as a Kelly bankroll at fixed odds, the odds being U's whole-band delay gain per unit of band." t₁ is the earliest onset meeting the weak requirement 1 (§15.13.7), not forced. Accept, or keep R5's tangent odds (s_b), the onset at which the shed never loses U.
2. **The round.** R (the round's due time) against srtt (its mean, which thins the margin at the CL episode, now 26 ms against 14 ms) or two rounds.
3. **Q32, sharpened.** R7′ buys OV-long-c and long overloads at the price of share words in overloads that end at about 5–21 s. U prefers R7′ there except just past its onset. Which scoring decides?
4. **The band 0.005 < δ < 0.044.** Below about 0.0155 it is the onset itself (t₁ > t\*); above, it is the Kelly relaxation's price. Accept it as the price of continuity, or reopen the forecast (Q24).

**Tests:** `python -m unittest test_toy2.Rev7Law` (12 tests, with §15.13.7's) passes, together with `DenyTest`.

#### 15.13.7 Correction after an independent review: R7′'s provenance (2026-11-30; algebra and the fluid predictor only, no runs)

The review's points were each recomputed here before this was written. The text above is edited only where it overstated; this subsection is the record.

**1. "From U alone, no ramp" is conditional on the flow reading.**
- V(f) is convex only because U is read as a flow, the stake charged linearly as f·c/t′ (§13.2, "the one step that is a choice (Q24)").
- With a log on the stake (R6's G, §15.2), G″ < 0 at its stationary point and there is an interior optimum, a ramp. So the claim holds under Q24's flow reading, not unconditionally. §15.13.1's bold line and §15.13.6's table now say so.

**2. "U forces the secant odds" is overstated.**
- Among fixed odds, only ρ = 1/t₁ meets both requirements **as worded**. But:
  - requirement 2 ("the shed starts where shedding the whole band pays") is "onset ≤ t₁" restated, which is the open owner question of §15.11.1 and §15.13.6 item 1;
  - requirement 1 holds only weakly. V′(0) = δa − c/t′ < 0 until t′ = s_b, so small sheds lose U on (t₁, s_b), and so does the law's own shed f\* = 1 − t₁/t′ on part of that range.
- **V(f\*) < 0 for t′ ∈ (t₁, k₀·t₁).** V/δ depends only on u = c/(x̄ô) and k = t′/t₁:

```text
   V(f*)/δ  =  −ln(1 − a·(1 − 1/k))  −  (1 − 1/k)·ln(1 + u)/k ,       a = u/(1 + u)
```

  | inputs | u | k₀ (V(f\*) = 0) | s_b/t₁ |
  |---|---|---|---|
  | OV-long link, T = 0.4 (x̄ 1.238, ô 0.095, R 0.104) | 2.52 | **1.529** | 1.757 |
  | the same link, T = 1 | 7.62 | 1.886 | 2.437 |
  | the same link, T = 2 | 16.1 | 2.164 | 3.016 |
  | CL inputs, T = 2 (x̄ 1.0007, ô 0.018, R 0.0176) | 110 | **2.932** | 4.753 |

- R5's shed never loses to holding: past s_b, V′(0) ≥ 0 and V is convex with V(0) = 0, so V(f) ≥ 0 for every f.
- **§15.13.4's own dU row shows the loss.** In hand-over time E (overload clock start T₀ = 1.25 s), the analytic window V(f\*) < 0 at δ = 0.05, T = 0.4 is E ∈ T₀ + R + (t₁, 1.529·t₁) = (6.06, 8.55) s. The fluid predictor (`rev5_hedge` with each law) reads it slightly wider: R7′ − R5 in U is negative for E ≈ 5.5–9.5 s on its 0.5 s grid (−0.0003 at E = 6, −0.0006 at E = 7–8), positive from E = 10.
- **"The shed never loses to holding" is equally a U requirement, and it selects s_b.** No continuous ramp starting at 0 meets both it and requirement 2: a ramp from an onset below s_b has small sheds with V < 0, and an onset at s_b breaks requirement 2.
- **The requirements fix only the onset.** §14.3's horizon family on the secant odds, f = (t′ − t₁)/(t′ + s), is 0 for t′ ≤ t₁ and positive past it, so it meets both requirements at every s ≥ 0. The ramp f = 1 − t₁/t′ (s = 0) comes from §13.2's "taken afresh at each instant", as in R5, not from the requirements.
- **"The Q33 premise, not a new one" is overstated.** §15.11.1 records that the bankroll premise gives the onset s_b. The chord odds are an added premise.
- **So R7′ becomes: t₁ is a designer choice (owner question), the earliest onset meeting the weak requirement 1.** It is not forced by U.

**3. Kelly = R7's ramp holds in t′, not t_ov.** R7′'s ramp is 1 − t₁/t′ with t′ = (t_ov − R)⁺; R7's is 1 − t₁/t_ov. They agree as functions of the forecast's age, not of the clock.

**4. Non-blocking, recorded.**
- **The computed y steps to 0 near c⁺ ≈ 10⁻¹⁷ s.** `secant_odds` reads 8.39 / 9.72 at c⁺ = 10⁻¹⁵ / 10⁻¹⁶ s (the limit 1/(x̄ô) = 8.50) and 0.0 from about 10⁻¹⁷ s, and at c⁺ = 0. w is below 10⁻¹⁵ s either way, but a `y_max` or `onset_bind` gauge read at T ≤ R (or within 10⁻¹⁷ s of it) would report "before the onset" where the true y is positive. Those gauges must exclude rows with T ≤ R, or report them separately (`den_bind`'s set).
- **ô > 0 is now a hard precondition.** At ô = 0, `secant_odds` raises ZeroDivisionError (x̄ô = 0 in the last divisor), where R5 returns a value for c⁺ > 0. §13.3's ô is > 0 always (the RFC seed), so this is a precondition, not a reachable defect; it is stated here and in the code is left as is.
- **The age elasticity bound 1 + R/t₁ grows with δ** (t₁ ∝ 1/δ): about 1.02 at δ = 0.05 and about 23 at δ = 50 (T = 0.4), and R is a noisy input. It is state, not a dial, so the ±2 % gate in δ does not see it; a jitter of R moves w past the onset by up to that factor in relative terms.

**5. Every §15.13.4 cell reading is a fluid-model prediction.** Nothing in §15.13 calls `toy2.run`. The labels are now on the R5 p50 column, on "dominates the shipped engine in every sustained cell" (its +0.80 on-time comes from R5 and R6 measured rows, results-rev6 C05, not from R7′), on "had not run it for R7" (now: the fluid model had not been evaluated for R7), and on the OV-end table, which rests on the unvalidated lag-shed term ℓ.

**Test (red-first):** `Rev7Law.test_the_laws_own_shed_loses_U_just_past_the_onset` pins k₀ = 1.529 and 2.932, V(f\*) < 0 inside (t₁, k₀t₁), > 0 beyond, R5's shed ≥ 0 everywhere past s_b, and the same sign through `wait_limit_w7` itself. Written against the claim "the shed never loses" (k₀ = 1) first, it fails.

### 15.14 Q24: the onset as an ex-ante U optimum at a fixed gate slope (R8), and why no gate-slope law with a U-and-Gott onset closes the band below δ ≈ 0.0155 (2026-11-30; algebra and `tools/toy/q24_fluid.py`, a fluid predictor; no runs; the predictions in §15.14.4 are written before any run)

**The question.** Find a continuous, provenanced law that ties or beats the hand-off-gated engine (the no-queue Realtime arm) across δ ≈ 0.005–0.078. Fixed: no step or threshold on δ or ρ; no constant without provenance; the registered scoring and fairness rules (Q32 is not reopened). Open: t₁ and the flow reading, which §15.13.7 shows are choices.

**The answer, in short.**
- Within the gate-slope family w ∝ (t_on/t′)^κ with an onset from U and Gott (the dynamic program confirms optimality over all ramps at κ = 1 only), at T = 0.4 and on the p50 criterion, no member ties below δ ≈ 0.0155. That edge is U's own jump at t₁. An earlier onset would tie, but only with a constant fitted to t\*.
- The best gate-passing candidate found, R8, ties from δ ≈ 0.022. It pays with share words in overloads that end at about 4–16 s, OVEND6-c among them.
- So this is a negative result for the band below 0.022, with the evidence below.

#### 15.14.1 The objective: a summed reading of U (a new Q24 reading, labelled)

§13.2 reads U as a flow and decides afresh at each instant. Under that reading the pointwise optimum is the jump at t₁, and every continuous law is a relaxation with no objective of its own (§15.12.2: "no objective is maximised by that rule").

**The reading here.** The law is one fixed function of the state, chosen once. Score each candidate ramp by U's flow value summed over the overload's ages, each age weighted by Gott's survival P(D ≥ t) ∝ 1/t (the scale-free prior §13.2 cites). In k = t′/t₁:

```text
   J(k_on)  =  ∫ V( f(k), k ) dk/k ,      V/δ  =  −ln(1 − a·f)  −  f·ln(1 + u)/k ,      f  =  ( 1 − (k_on/k)^κ )⁺ ,      a = u/(1 + u)
```

- **The ramp family is the gate's.** Past an onset, w ∝ (t_on/t′)^κ has δ-elasticity exactly κ. That is the most a fixed SLOPE = κ admits (§15.7.3), so for each κ this is the steepest ramp the gate passes.
- **For κ = 1 the family is not a restriction.** A dynamic program over every monotone ramp with δ-elasticity ≤ 1 (`python q24_fluid.py --dp`, u = 2.5 and 110) finds the same optimum: hold until k ≈ 0.50, then the steepest ramp at every point.
- **The optimum, on paper.** Substitute s = k/k_on and cut the integral at a fixed age K (the session's end). The gain term then depends on k_on only through its upper limit, where it tends to ln(1 + u). The stake term gives ln(1 + u)·B/k_on, with B = ∫₁^∞ (1 − s^−κ) ds/s² = κ/(1 + κ). So:

```text
   dJ/dk_on  =  ( ln(1 + u)/k_on ) · ( B/k_on − 1 )     ⇒     k_on*  =  κ/(1 + κ)
```

- k_on\* is independent of u, of K, and of the gain's shape below its asymptote. Test: `Q24Onset.test_onset_factor_is_kappa_over_one_plus_kappa` (κ = 1, 2; u = 0.3, 2.5, 110).

**What this reading costs, stated before any number:**
1. **J itself diverges:** the gain tends to δ·ln(1 + u) per unit of ln t. Only dJ/dk_on converges, and only under a cut at a fixed age. That is the ill-posedness §13.2 records for the expectation under Gott. The fixed-age cut is the regularisation; a cut that scaled with k_on would give another answer. **A choice (Q24).**
2. **It departs from §13.2's "taken afresh at each instant"** because the gate's slope bound couples the instants, not because the objective reverses itself. With the bound carried into the continuation, the objective is additive in ln k and Gott's conditional weight is still ∝ 1/k, so the optimal path is its own optimal continuation (restarting the dynamic program at k = 1, f = 0.5 on the path keeps the steepest ramp at 99.9 % of grid points). Re-optimised without the bound, it would jump. **A choice (Q24):** the bound is part of the objective. **A choice (Q24).**
3. **It sheds on (κ/(1 + κ)·t₁, t₁), where every shed has V < 0.** That breaks requirement 1 of §15.13.1, the requirement §15.13.7 says defines t₁. It buys the later ages' gain with those early losses.

#### 15.14.2 The law (R8, exploratory; `q24_fluid.law8`, not in `toy2`)

**The sentence:** R7′'s ramp, at the onset that maximises U summed over Gott's survival among the ramps the gate admits at SLOPE κ.

```text
   w  =  ( c⁺/x̄ ) / max( 1 ,  (1 + 1/κ)·δ·(t_ov − R)⁺·S )^κ ,          κ = 1                                   (R8)
```

| symbol | provenance |
|---|---|
| c⁺, x̄, ô, t_ov, δ, R, S | §15.13 (R7′), unchanged |
| (1 + 1/κ) | derived in §15.14.1: k_on\* = κ/(1 + κ), under the summed reading (a Q24 choice) |
| κ = 1 | **a designer choice**: the gate's SLOPE for this law. Any fixed κ passes the gate; κ → ∞ is the jump |
| max(1, ·)^κ | the onset and the ramp, gauged as `onset_bind` |

**Shape.**
- **The onset** is at t_ov = R + t₁·κ/(1 + κ): half of t₁ past the round, at κ = 1.
- **At κ = 1, R8 is R7′ evaluated at twice the evidenced age** (test `test_law8_onset_and_r7p_at_twice_the_age`).
- **Past the onset** the δ-elasticity is −κ. It is continuous with a kink, and monotone as R7′.
- **NO-MODE-SWITCH.** One expression, with no comparison of a dial against a constant.

#### 15.14.3 The negative result, as a formula

At the reader's median age t\* (calibrated on B″, §15.1), the law ties the no-queue arm on p50 when w(t\*) ≤ 0.077 + 0.0086 s. That is a held ratio ρ_h = w/(c/x̄) ≤ 0.358 at T = 0.4. With any onset ∝ 1/δ, here t_on = (κ/(1 + κ))·t₁ with t₁·δ = 0.235 s:

```text
   δ_min(κ)  =  t₁δ · ( κ/(1 + κ) ) / ( (t* − R) · ρ_h^(1/κ) )
```

| κ | 1 | 2 | 4 | 10 | ∞ (the jump) |
|---|---|---|---|---|---|
| δ_min (T = 0.4) | 0.0217 | 0.0173 | 0.0161 | 0.0157 | 0.0155 |

- **δ_min falls with κ** to t₁δ/(t\* − R) = 0.0155, which is U's own jump. **No member reaches 0.005.**
- **The structural reason.** Every onset that U and Gott give scales as 1/δ, so the band's lower edge scales as 1/t\*, which is a property of the cell's length.
  - To tie at δ = 0.005 with κ = 1, onset·δ must be ≤ 0.027 s, 8.7× below t₁δ.
  - A constant of that size would be fitted to t\* and the bar after reading them. It is an unprovenanced constant, and excluded.
- **So below about 0.0155 only a different forecast or valuation can act** (Q24 proper: the hazard, or a stake not charged at Gott's rate). No such forecast or valuation with provenance is known here.

#### 15.14.4 Predictions (fluid model only; nothing here calls `toy2.run`; written before any run)

**OV-long-c (sustained, δ = 0.05, T = 0.4), against the no-queue arm:**
- R8: p50 **+0.040 s** (bar 0.0086), share **−0.0063** (bar 0.0096), so **dominates**.
- R7′: +0.003 s and −0.0060, equivalent.
- Against the engine-queue arm, R8's share is −0.0075 (bar 0.0088): dominates.
- **Falsifier:** a measured p50 gain below +0.0086 s, or a share below −0.0096.

**The band, sustained, T = 0.4 (fluid):**

| δ | 0.005 | 0.01 | 0.0155 | 0.02 | 0.022 | 0.025 | 0.03 | 0.05 | 0.078 | 0.118 | 50 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| R8 onset (s) | 23.6 | 11.9 | 7.70 | 5.99 | 5.45 | 4.81 | 4.03 | 2.46 | 1.61 | 1.10 | 0.106 |
| R8 p50 vs no-queue (s) | −0.162 | −0.109 | −0.043 | −0.016 | −0.008 | +0.003 | +0.015 | +0.040 | +0.053 | +0.061 | +0.077 |
| R8 word | worse | worse | worse | worse | equivalent | equivalent | dominates | dominates | dominates | dominates | dominates |
| R7′ word | worse | worse | worse | worse | worse | worse | worse | equivalent | dominates | dominates | dominates |

R8's shares sit at −0.0035 to −0.0064 against the 0.0096 bar throughout.

**An ending overload: E = 10 s, δ = 0.05, T = 0.4** (OV-end(E), `rev5_hedge`; it rests on the unvalidated lag-shed term ℓ):
- R8: **worse**, share **−0.0056** (bar 0.0026), p50 tied, on time −0.0056.
- R7′: worse, −0.0037. R5: equivalent, −0.0005.
- **In U against the no-queue arm:** R8 −0.0082, R7′ −0.0106. R8 is the better of the two in U here, and both lose to the arm.
- **Falsifier:** a share above −0.0026. That would mean ℓ or the descent cost is wrong.

**Other cells, R8 against R7′ (fluid or arithmetic):**
- **OVEND6-c (E = 6):** R8 is **worse** (share −0.0039, bar 0.0012), where R7′ is equivalent. A registered word flips.
- **OV-end(E) spans:**
  - at δ = 0.05, R8 is worse at E = 4–16.5, a trade at 17–24.5, and dominates at 25–40 (R7′: worse 7.5–21, equivalent 21.5–40);
  - at δ = 0.02, worse from E = 10 (R7′ from 16.5);
  - at δ = 0.078, worse at 3–16.5.
  - In U (R8 − R7′) at δ = 0.05: −0.0004 to −0.0008 for E = 4–6, positive from E = 8 (+0.0024 at 10, +0.0105 at 40).
- **OV-long-v** at its registered T ≥ 1: the onset is 41.5 s (T = 1) against t_ov ≤ 38.75 s. It stays identical to R5, with a thin margin of 2.75 s. At T = 0.4, which is not registered there, the onset is 23.5 s and R8 would shed.
- **The CL false episode (14 ms, δ = 50):** R8's onset is 18.8 ms (T = 0.4) and 21.8 ms (T = 2), so y is still 0 there. The margin falls from 1.9× to 1.56× at T = 2.
- **FALSE-c (CL-long, δ = 0.05):** the onset is 1.27 s (R7′ 2.51 s, R5 8.0 s). Q34's cost doubles again.

#### 15.14.5 Status and owner questions

**R8 is the best continuous candidate found, not a solution.**
- It narrows the sustained band from δ ≈ 0.044 to about 0.022.
- It flips OVEND6-c to worse and widens the mid-E share loss.
- It rests on a summed reading of U, which §13.2 calls ill-posed, regularised by a fixed-age cut.
- Nothing is built or run.

**What is still open.** By §15.14.3, no member of the slope-κ family with a U-and-Gott onset closes the band 0.005 < δ < 0.0155 (T = 0.4, p50); an onset early enough would need a constant fitted to t\*. Between 0.0155 and 0.022 the edge depends on κ.

**For the owner:**
1. **Q24, the reading.** Keep the flow reading (§13.2: onset t₁ or s_b, a relaxation with no objective), or adopt the summed reading with a fixed-age cut (§15.14.1: onset κ/(1 + κ)·t₁; it has an objective, with the gate's slope bound part of it, and it sheds where V < 0).
2. **κ, the gate slope.** It is a designer choice. κ = 1 ties from 0.022, κ = 2 from 0.017. A larger κ moves toward the jump and sharpens Q34.
3. **The price in overloads that end** (Q32 as it stands, not reopened). R8 trades OVEND6-c and the share words at E ≈ 4–16 s for the sustained band. Is that acceptable under the registered scoring?
4. **Below 0.0155:** accept the band as the price of Gott's forecast, or bring a forecast or stake with provenance (Q24 proper). This section found none.

**Tests:** `python -m pytest -q test_toy2.py -k "Q24Onset or Rev7Law"` (14 tests). The fluid tables: `python q24_fluid.py` (a few minutes, low memory); the dynamic program: `python q24_fluid.py --dp`.

### 15.15 The band below the edge, simulated, and a false reading that happens (2026-12-01; the fluid predictor of §15.14 and the raw-reading gauge `xraw_series`; predictions written and committed before any scored row; registration and results in `tools/toy/results-neg.md`)

results-r8 left two things untested:
- nothing below δ = 0.022 was simulated, so §15.14.3's negative result had no row;
- the FALSE cells made no false reading, so the cost of an earlier onset on a misread delay estimate (Q34) had no row either.

#### 15.15.1 Below the edge: OV-long-f (δ = 0.015) and OV-long-g (δ = 0.01), fluid predictions

**The cells.** OV-long-c's shape (12 000/s against a 10 000/s link, 40 s, T = 0.4), at δ = 0.015 (f) and 0.01 (g). The builds are B″, R7′ and R8 (κ = 1); the baseline is the no-queue arm.

**The formulas** (§15.13, §15.14). With c = T − R = 0.296 s, x̄ = 1.238, ô = 0.095 s and R = 0.104 s, t₁δ = c/ln(1 + c/(x̄ô)) = 0.2354 s and s_bδ = c + x̄ô = 0.4136 s.

```text
   onset (in t_ov):   B''  s_b = (c + x̄ô)/δ        R7'  R + t₁        R8  R + t₁/2
   p50 gain against the no-queue arm  =  p_nq − ( ô + w(t*) ) ,     p_nq = 0.172 s ,   t* = 15.22 s
   w(t*)/(c/x̄)  =  1/max(1, y(t*)) :   B''  δt*/(s_bδ)      R7'  δ(t* − R)/(t₁δ)      R8  2δ(t* − R)/(t₁δ)
```

| δ | onset B″ / R7′ / R8 (s) | y(t\*) B″ / R7′ / R8 | p50 gain B″ / R7′ / R8 (s) | share B″ / R7′ / R8 | word, every build |
|---|---|---|---|---|---|
| 0.015 | 27.57 / 15.80 / 7.95 | 0.55 / 0.96 / 1.93 | −0.162 / −0.162 / −0.047 | −0.0029 / −0.0045 / −0.0056 | worse (on p50; every share is inside the 0.0096 bar) |
| 0.01 | 41.36 (past the run's last overload age, about 38.7 s: no onset) / 23.64 / 11.87 | 0.37 / 0.64 / 1.28 | −0.162 / −0.162 / −0.109 | −0.0015 / −0.0035 / −0.0050 | worse |

The values come from `q24_fluid.law8` and `rev7_fluid.law5` / `law7p`, with the shares anchored as in §15.13.4. At δ = 0.022 the same machinery predicted results-r8's rows to within 0.0007 on share and 2 ms on p50.

**What these cells test, and what they do not.**
- **Every word is "worse", so the words are cheap.** The test is in the numbers. R8's p50 at 0.015 (−0.047 s) and at 0.01 (−0.109 s), within §15.5's ±0.012 s band, checks §15.14.3's mapping from onset to p50 below the edge (δ_min(1) = 0.0217).
- **At δ = 0.015 the family bound reduces to R + t₁ > t\*** (δ_min(κ → ∞) = t₁δ/(t\* − R) = 0.0155), and R7′ measures that.
  - R7′'s onset (15.80 s) falls 0.58 s after t\* (15.22 s). So **R7′'s p50 equals B″'s**: no part of R7′'s ramp acts before the reader's median.
  - The margin is thin. results-r8's onsets read about 1 % early, which would leave 0.42 s.
- **κ > 1 is not simulated.** A κ = 2 member (δ_min 0.0173) would need its own build, and the jump (κ = ∞) is excluded by the no-mode-switch rule.
  - So the cells test the bound's formula at κ = 1, and its κ → ∞ limit through R7′'s onset. They do not test the family as a whole.

#### 15.15.2 The false reading, formula first

**Where the bias enters.**
- x = λ̂/μ̂ with μ̂ = D̂·(1 − b) (`toy2.ov_inputs`).
- D̂ is +∞ unless each of the last 10 rounds was flow-limited, meaning the sender paused on its window, with no pause longer than R (`toy2.DHat`).
- The bias reaches the run only through the dequeue cap: a head is shed when its age a ≥ w = (c⁺/x̄)/max(1, y)^κ (the second dequeue threshold, `w_dq` in `toy2`).
- x_raw = λ̂/D̂ is the unbiased reading (0 where D̂ = +∞).

Three inequalities decide what a bias does:

```text
   reading:    x_raw(t) > 1 − b            on an interval I              (the false clock runs on I; t_ov = t − start(I))
   duration:   y_L( t_ov, x̄ = x_raw/(1 − b), ô, R ) ≥ 1  somewhere in I     (the build's onset is inside the episode)
   cost:       a(t) ≥ w_L(t)                somewhere in I                (a head is shed: only here does the run change)
```

**Reading.**
- In a headroom drain the sender is flow-limited only while it drains a backlog. D̂ is then the bottleneck's delivery rate of source datagrams, so x_raw ≈ λ/C.
  - CL-long: 10 000/12 500 = 0.8. The measured value is 0.83 in the drain, with a short rise toward 0.9–1.0 in its first 0.1–0.4 s.
- Outside the drain D̂ = +∞ and x_raw = 0, so **no multiplicative bias reads a false overload there**.
- A false clock needs b > 1 − x_raw: about 0.17–0.2 over the drain, or about 0.1 for the short rise at its start. That is 5–10 times results-r8's 0.02, which is why FALSE-c read nothing.

**Duration.**
- The episode lasts at most the drain's flow-limited span F.
- The onset grows with x̄, through ln(1 + c/(x̄ô)) and c + x̄ô. So a larger bias never makes the onset earlier, and a build can cross only if its onset at x̄ = 1 is shorter than F.
- In the drain's own inputs (ô ≈ 0.073 s, R ≈ 0.082 s, measured):
  - **CL-long, δ = 0.05, T = 0.4 (FALSE-c):** F = 0.70 s (4.26–4.96 s). R8's onset at x̄ = 1 is about 2.0 s, and R7′'s and B″'s are later. **No bias crosses, for any build**: the rule reads y ≤ 0.31 at b = 0.3, and no crossing below 0.6.
  - **CL-long, δ = 0.05, T = 2:** F ≈ 7.4–7.6 s (3.67–11.3 s). R8's onset, R + t₁/2 ≈ 5.9 s, fits. R7′'s R + t₁ ≈ 11.7 s and B″'s s_b ≈ 40 s do not, at any bias: the rule reads y ≈ 0.64 and 0.19 at the end of the span.
  - **CL-long, δ = 50, T = 2:** the onsets are 20–40 ms. The short high-x_raw rise at the drain's start (0.12–0.43 s at b ≈ 0.1) holds all three.

**Cost.**
- Before the onset w = c⁺/x̄, so a bias can shed while y < 1. Past the onset w falls as 1/y^κ.
- **In the T = 2 drain nothing is shed at δ = 0.05.**
  - The head is at most 1.50–1.53 s old, at the drain's start; c⁺/x̄ is about 1.89 s before any onset.
  - R8's onset comes at about 9.6 s, when the head is young.
- **At δ = 50, about λ·(a − w) units are shed at once.** w falls to 0.07–0.7 s within 40 ms of the episode's start, while the head is 1.5 s old.

**The rule as evaluated** (`confirm_neg.episode_y`).
- It was fixed in commit b8968ec2, before the calibration rows ran. The head-age term was added before they were re-run.
- It reads the unbiased run's `xraw_series`. Per 10 ms bin, that series holds:
  - the minimum x_raw and the tick count;
  - the means of x_raw, ô and R;
  - the head's largest age after the expiry loop.
- An episode is a run of consecutive bins whose minimum is above 1 − b.
  - t_ov in a bin is at least (bin start − episode start).
  - x̄ is the bin's mean x_raw/(1 − b).
- Until the first shed, the biased run is the unbiased one. Test `R8Build.test_raw_reading_series_bounds_every_false_episode` checks the series bin for bin up to the first false tick.
  - So the reading, the duration and the first shed are predicted exactly, up to the bin width.
  - Everything after a shed is a fluid estimate.

**The least bias** b\*_L is the least b on a 0.001 grid at which build L's y reaches 1. **Across seeds, the registered bias is the maximum of the per-seed b\*,** so that every seed crosses.

**The fluid estimates after a shed.**
- In the drain, the head's age falls at a constant rate s = (C_eff − λ)/λ. Measured: 1.5 s over the 7.4 s drain, so s = 0.203.
- A shed of the largest excess E = max_I (a − w)⁺ removes λE units. Every later unit's wait is then E/(1 + s) shorter.

```text
   delivered (bias − none)   ≈  −λE/N
   on time   (bias − none)   ≈  +min( λE/(s·N) ,  late share − λE/N )          (late units handed after the cut become timely)
   recovery  (bias − none)   ≈  −min( recovery , E/s )
```

Here λ = 10 000/s and N = 200 000 units.

#### 15.15.3 The registered biases and what each build does (calibration rows read first, as inputs; then registered)

**The calibration (CAL, not scored).**
- The unbiased B″ rows of the three drains (3 seeds each) were run and read before this subsection was written. This is the same use as t\*, read from B″'s rows before §15.4.
- They are inputs to the rule above, and also the minus side of every scored difference.
- results-neg.md reports them with the per-seed b\*.

| drain | b\* per seed: B″ | R7′ | R8 | registered |
|---|---|---|---|---|
| δ = 0.05, T = 0.4 (FALSE-c) | none below 0.6 | none | none | not run: no bias crosses |
| δ = 0.05, T = 2 (**FALSE1**) | none | none | 0.178, 0.180, 0.183 | **b₁ = 0.183** |
| δ = 50, T = 2 (**FALSE2**) | 0.108, 0.097, 0.107 | 0.108, 0.097, 0.107 | 0.078, 0.097, 0.107 | **b₂ = 0.108** (every build crosses at every seed) |

**FALSE1 (δ = 0.05, T = 2, b = 0.183): a false onset with no shed at this bias (the cost inequality does not hold; a larger bias sheds before any onset, §15.15.4).**
- R8's y crosses 1 at every seed: y_max 1.26 / 1.28 / 1.29, with the onset at about 9.61–9.64 s (t_ov ≈ 5.95 s, against R + t₁/2 ≈ 5.9 s).
- Neither of the other builds crosses: R7′'s y_max is 0.63–0.65 and B″'s is 0.19.
- No build sheds a head: the cost inequality never holds, E = 0.
  - So every biased row is its unbiased row: delivered, on time and recovery differ by exactly 0.
- The false clock: the first false tick comes at 3.67–3.69 s, and the longest episode lasts 7.40 / 7.56 / 7.60 s.

**FALSE2 (δ = 50, T = 2, b = 0.108): a false onset that sheds the backlog.**

| build | onset (s) | first shed (s) | E (s) | delivered | on time | recovery (s) |
|---|---|---|---|---|---|---|
| B″ | 3.71 / 3.69 / 3.73 | 3.73 / 3.71 / 3.75 | 0.78 / 0.87 / 1.29 | −0.039 / −0.044 / −0.064 | +0.19 / +0.22 / +0.30 | 5.70 → 1.9, 5.80 → 1.5, 6.00 → about 0 |
| R7′ | 3.71 / 3.69 / 3.73 | 3.71 / 3.69 / 3.73 | 1.26 / 1.27 / 1.42 | −0.063 / −0.064 / −0.071 | +0.30 / +0.29 / +0.30 | about 0 |
| R8 | 3.70 / 3.69 / 3.72 | 3.71 / 3.69 / 3.72 | 1.37 / 1.37 / 1.46 | −0.069 / −0.068 / −0.073 | +0.29 / +0.29 / +0.29 | about 0 |

- **The reading.**
  - At δ = 50, a D̂ read 10.8 % low makes every build shed most of a 1.5 s post-outage backlog, within 40 ms of the drain's start.
  - That costs 4–7 % of delivered units. All of them were late against τ = 0.4 s in the unbiased run.
  - The units behind them become timely, so on time rises by about 0.2–0.3.
- **R7′'s onset one round late (blocker 3) does not help here.** The episode (0.12–0.43 s) is longer than R + t₁ (about 0.1 s).
- **So at δ = 50 the false reading is not a Q34 cost on the reader's on-time readout.** It is a cost in delivered share.
  - Whether U counts it as a loss depends on how U values a unit 1.5 s late at δ = 50. That is not scored here.

**What would falsify the rule:**
- at FALSE1:
  - R8 not crossing at some seed;
  - R7′ or B″ crossing;
  - any difference other than 0;
- at FALSE2:
  - a build not crossing;
  - a shed outside the bounds in results-neg.md.

#### 15.15.4 After review: how b\* was found, fresh seeds, the region where all three inequalities hold, and the old design in the δ = 50 drain (2026-12-01; registered before the parts EQ, RT50, FRESH1, FRESH2 and FALSE3 run)

**How the least crossing bias was found.**
- It came from the formula on the unbiased trace, not from biased trial rows.
- `confirm_neg.b_star` evaluates `episode_y` on each CAL seed's unbiased `xraw_series`, at b = 0.001, 0.002, …. It returns the first b at which the build's own y reaches 1 inside an episode.
- No biased row of any drain was run before the registration (78673ec4). The only biased simulation before it was the unit test's: δ = 50, T = 0.4, b = 0.25, a 50 000-unit cell, seed 0. It was not read for the choice.
- **Consequence.** On seeds 0–2 the registered crossings are witnesses by construction: the rule was tuned on those very traces, and the biased run equals the unbiased one until the first shed. So FALSE1 and FALSE2 on seeds 0–2 confirm only that the rule computes what the simulator does. **Only rows on fresh seeds may read "held."**

**Fresh seeds (FRESH1, FRESH2).**
- FALSE1's and FALSE2's registered biases (0.183 and 0.108) are re-run unchanged on seeds **3, 4, 5**, which neither CAL nor any scored row used. Each build runs with and without the bias.
- Because b₁ and b₂ are the maxima of the per-seed b\* on seeds 0–2, a fresh seed can need more. A miss there is a real miss.

**The region where all three inequalities hold** (reading, duration, cost at or after the onset), for δ ∈ [0.022, 0.05] and T ∈ [0.4, 3], in the CL-long drain.
- **Fluid model.** The drain is described by:
  - x_raw = 0.83;
  - the head's age a(t) = a_s − s·t, with s = 0.203 and a_s = min(1.5 s, c);
  - the span F = a_s/s;
  - ô = 0.073 s and R = 0.082 s.
- For each build and each b ∈ (0.18, 0.995) it asks whether some t ≤ F has y(t) ≥ 1 and a(t) ≥ w(t). Using the unbiased a(t) after any earlier shed makes this an upper bound on a, so it can only overstate the region.
- **The region is empty for every build, every δ in the range and every T** (δ = 0.022, 0.03, 0.04, 0.05; T = 0.4, 0.7, 1, 1.5, 2, 3).
- **Why.** Past the onset w = (c/x̄)/y, and y reaches 1 only at t ≥ τ_L. By then the head has aged down by s·τ_L. Taking R8's ramp:

```text
   a ≥ w past the onset  ⇒  x̄·y(t)·(1 − t/F) ≥ c/a_s ≥ 1 ;  y(t) ≈ (t − R)/(τ − R)  ⇒  max over t of y(1 − t/F) ≈ F/(4τ)  ⇒  F ≳ 4τ/x̄
```

- Every onset in this range is too long against F:
  - R8's onset at δ ≤ 0.05 is τ ≥ 5.9 s at T = 2, against F ≈ 7.4 s.
  - For c < 1.5 s both F and τ scale with c, with F/τ ≈ 2.5·δ·ln(1 + c/(x̄ô)) ≤ 0.4 at δ = 0.05.
  - A larger x̄ does not help: it lengthens τ (through ln(1 + c/(x̄ô)) and c + x̄ô) in proportion.
- **The traces agree.** On the CAL traces (δ = 0.05, T = 0.4 and T = 2, seeds 0–2), no b < 0.99 gives a shed at or after an onset, for any build.
- **So no cell in δ ∈ [0.022, 0.05] has all three.** That is the result for this question, and no three-inequality cell is registered.

**What does cost: reading and cost without the onset.**
- Before any onset the cap is c⁺/x̄. A bias large enough that x̄ > c⁺/a sheds the drain's oldest heads at the start of the episode. It does so in every build alike, because y plays no part before the onset.
- On the CAL traces the least such bias is:
  - **0.335, 0.335, 0.26** at δ = 0.05, T = 2 (the head is 1.50–1.53 s old against c⁺ = 1.92 s);
  - 0.705 at T = 0.4.
- **So a false reading does have a cost in this drain.** At a mid δ it is paid by every build equally, B″ included. It is not paid by the earlier onsets of R7′ and R8.
- **This is cell FALSE3:** δ = 0.05, T = 2, **b₃ = 0.335**, the maximum over the CAL seeds. It is scored on the fresh seeds 3–5.

**The δ = 50 drain under a correct reading (RT50).**
- At T = 2 every build keeps the 1.5 s post-outage backlog, because no overload is read.
- The no-queue arm (today's Realtime, hand-off-gated) has no queue, so the outage's units are never queued behind it.
- The stored rows (results-confirm3e, CL-long, 12 seeds) predict:
  - the no-queue arm and the engine-queue arm alike: delivered 0.925, on time 0.925, recovery 0 s;
  - the builds at T = 2: 0.999 / 0.638 / 5.7–6.0 s;
  - B at T = 0.4: 0.940 / 0.940 / 0 s.
- **So at T = 2 the builds are worse than the old design in this drain** (on time −0.29, recovery 5.8 s later) and better only on delivered (+0.074). At T = 0.4 they are better on both delivered and on time.
- Both arms are run fresh, beside the builds' unbiased rows at T = 2 (stored) and T = 0.4 (run now).

**The engine-queue arm below the edge (EQ).**
- OV-long-e, -f and -g did not carry the engine-queue arm. It is run now, 3 seeds each, beside the build rows: the stored -f and -g rows, and -e's re-run (it was in results-r8's store, which is gone).
- **Fluid prediction:** the builds' share against it is B″'s measured −0.0067 at δ = 0.05 plus the descent difference (§15.13.4); the p50 gain is p_eq − (ô + w(t\*)), with p_eq = 0.729 s (results-r8, δ = 0.05) as a premise.

| δ | share B″ / R7′ / R8 | p50 gain B″ / R7′ / R8 (s) | word, every build |
|---|---|---|---|
| 0.022 | −0.0053 / −0.0064 / −0.0071 | +0.395 / +0.465 / +0.550 | dominates |
| 0.015 | −0.0041 / −0.0057 / −0.0068 | +0.395 / +0.395 / +0.510 | dominates |
| 0.01 | −0.0027 / −0.0047 / −0.0062 | +0.395 / +0.395 / +0.448 | dominates |

- So below the edge the builds lose to the hand-off-gated engine but are predicted to beat the shipped engine-queue arm.
- If the gate does not become the default, the engine-queue arm is the design the three knobs must beat. Against it, the sustained band would then be closed on the fluid model at every δ.

### 15.16 The utility the model optimises, scored per unit, and the δ = 50 drain under it (2026-12-01; derivation and registration, written and committed before any run of the registered cells; roadmap node `model-defect-stale-backlog-high-delta`)

**The question (Q34 as the node states it).** Does delivering a unit inside its lifetime T but behind the 0.4 s readout bar count as a loss? §15.15.3 left it open: "Whether U counts it as a loss depends on how U values a unit 1.5 s late at δ = 50. That is not scored here." §15.15.4 then read the δ = 50 drain (RT50) on the on-time readout and attributed the builds' loss to T = 2. That attribution is post-hoc. This subsection fixes the utility first, then registers what it predicts on cells that have not run.

#### 15.16.1 What the derivation defines, and the gap

**Defined.** Every bet in this document is priced in the paper's U (§1 dial table, §8.2; Copa [Copa2018]):

```text
   U  =  ln(throughput)  −  δ · ln(delay)
```

- §2 and §13.2 use only its marginal form: a lost unit costs its share of the horizon's units, and a delay change costs δ·Δd/d. The paper's own currency is the same (fec-arq-model.md: "a bandwidth fraction enters linearly, a delay as δ·Δd/d").
- T is the give-up age: "the limit beyond which the data is useless" (three-knobs.md §4), enforced by L1.
- The 0.4 s bar is a readout reference (three-knobs.md §11 item 1, `share_by_0p4`). It is not a dial, and U does not contain it.

**The gap.** U is written for one flow at one delay, and §2 assumes every unit has the same delay d₀. Nothing in the derivation says how a run whose units have different delays is scored, or how a unit delivered after T counts. So the on-time and recovery readouts that §15.15.4 scored are not the model's objective, and the objective was never evaluated on a run.

**Closing it, from the existing dials only.** Read U over a run of N handed-over units, unit by unit:

```text
   U_run(T, δ)  =  ln( n_T / N )  −  δ · (1/n_T) · Σ_{i ∈ D_T} ln d_i ,        D_T = { i : delivered, d_i ≤ T } ,   n_T = |D_T|
```

| symbol | provenance |
|---|---|
| d_i | measured: delivery minus hand-over of unit i, in seconds (the age T is measured in, L1) |
| D_T, n_T | T declared: a unit delivered after T is worthless by T's definition, so it leaves both terms. This is L1's per-unit comparison of an age with T, the kind §2.10 accepts; nothing compares a dial with a constant |
| N | the cell: every unit handed over, expired and never-sent units included (the denominator `share_any` already uses) |
| ln(n_T/N) | U's throughput term, with the run as the horizon (see "run length" below) |
| mean of ln d_i | **derived:** the one aggregation whose marginal is §2's per-unit charge. Changing one unit's delay by Δd changes U by −(δ/n_T)·Δd/d, the same rule for every unit. The other reading, δ·ln(mean d), charges Δd against the mean delay, so a unit's charge depends on the other units' delays; it is computed as a sensitivity, not as the score |
| δ | declared, unchanged. U is linear in δ, so it is continuous through every preset with no step |
| ρ | absent. Under the three-knob proposal ρ is a reported outcome, not a dial (three-knobs.md §2.9); feeding it into the objective would make the loop that section forbids |

- **Units.** d_i appears only in a mean of logs, and arms are compared by differences, so any reference delay cancels. ΔU is dimensionless.
- **Run length.** Both the throughput difference and the delay difference caused by an outage scale as (units the outage touches)/N. So the sign of ΔU, and any break-even δ, does not depend on the run length; the magnitude falls as 1/N.

**The answer to Q34, as a formula.** Adding one unit of delay d to D_T changes U by

```text
   ∂U  =  (1/n_T) · [ 1  −  δ · ln( d / d_g ) ] ,          d_g = exp( mean of ln d_i over D_T ),   the run's geometric-mean delay
```

- A late unit inside its lifetime is **never scored as a loss by a bar**. It carries a delay charge, continuous in d and in δ.
- It is a **net loss** exactly when d > d_g·e^{1/δ}. At δ = 50, e^{1/δ} = 1.020: a unit more than 2 % slower than the run's geometric mean is worth less than nothing. At δ = 0.5 the crossing is 7.4·d_g. At δ = 0.005 it is e^{200}·d_g, so within any finite T no unit is a net loss.
- So under the model's own utility, every unit of a 1.5 s post-outage backlog at δ = 50 is a net loss. What was missing was the scoring rule, not an owner preference.

#### 15.16.2 What it predicts for the δ = 50 drain (fluid model; written before any registered row runs)

**Inputs.** All come from §15.15 and were measured on earlier runs (labelled as such):
- CL-long: λ = 10 000/s, N = 200 000, outage [2.0, 3.5] s;
- in the drain, the head's age falls at s = 0.203 per second, and the forward delay is q ≈ 0.073 s;
- the backlog's head is 1.5 s old at T = 2, and about 0.33 s at T = 0.4 (from the stored delivered shares 0.9990 and 0.9415 against 0.9251).
- The old design's per-unit delay is not stored anywhere. It enters as a band, d₀ ∈ [0.006, 0.1] s: from the 5 ms one-way delay plus serialisation, up to the drain's full link queue.

**The fluid ΔU** (builds minus the no-queue arm).
- The drain delivers the units handed over from (outage end − a₀) to the drain's end. That is a fraction f = λ(a₀ + a₀/s)/N of the run, at delay a + q, with a falling linearly from a₀ to 0.
- The old design delivers its units at d₀.

```text
   ΔU  ≈  ln( S_build / S_old )  −  δ · ( f / S_build ) · ( m(a₀) − ln d₀ ) ,        m(a₀) = ( F(a₀ + q) − F(q) ) / a₀ ,   F(x) = x ln x − x
```

| cell | f | throughput term | delay difference (mean ln d), d₀ = 0.1 / 0.006 s | ΔU | break-even δ\* |
|---|---|---|---|---|---|
| δ = 50, T = 2 | 0.445 | +0.077 | 0.85 / 2.10 | **−42 to −105** | 0.04–0.09 |
| δ = 50, T = 0.4 | 0.098 | +0.018 | 0.080 / 0.37 | **−4.0 to −18.6** | 0.05–0.22 |
| δ = 20, T = 2 | 0.445 | +0.077 | 0.85 / 2.10 | **−17 to −42** | 0.04–0.09 |
| δ = 20, T = 0.4 | 0.098 | +0.018 | 0.080 / 0.37 | **−1.6 to −7.4** | 0.05–0.22 |

- **The prediction: the old design wins under U in all four cells, at T = 0.4 as well as at T = 2.** The T = 0.4 word on the on-time readout ("better") does not carry over. At δ = 50 the 0.33 s backlog costs far more in delay than its +0.016 of delivered share buys.
- **If this holds, the attribution "the loss is T = 2, not the law" is wrong.** T only sets how large the stale backlog is. The builds keep it at any T, because the drain has headroom (x̂ = λ̂/μ̂ ≈ 0.83 < 1): the wait limit's overload clock never starts, so δ never acts on the backlog.
- **Inputs not banded.** δ = 20 uses δ = 50's drain inputs (s, q). The rate law moves with δ through β(δ), which shifts f slightly.
- **The three builds are predicted identical to each other at every seed.** Their laws differ only past an onset, and no onset is read in a headroom drain (RT50's rows are identical).

#### 15.16.3 Registration (the cells, the score, the reading, the falsifiers)

**Cells (fresh: no row of any of them has run).**
- CL-long's drain (§15.15.4 RT50's cell) at δ = 50, and at a neighbouring δ = 20 (a new cell, `CL-long-20`, with the same link, load and outage).
- Seeds **30, 31, 32**. CL-long's stored rows used seeds 0–23, and no other part used 30–32.
- Builds B″, R7′ and R8 (`confirm_r8.LAW_KW`, unbiased), at T = 2 and T = 0.4.
- The old design is the no-queue arm (today's Realtime, hand-off-gated) at the cell's δ, and it is the baseline. The engine-queue arm is run beside it and reported.
- In all: 2 δ × (3 builds × 2 T + 2 arms) × 3 seeds = 48 runs, in the `toyneg:py311` container on the Docker host.

**The score.** It is fixed here and computed by `tools/toy/q34_score.py`, committed with this registration.
- For each run and each T ∈ {0.4, 2}, it records n_T, Σ ln d_i over D_T, and N, from the run's per-unit hand-over and delivery times (`toy2.Sim.h_seq`, `dlv`).
- The old design is scored at the same T as the build it is compared with, and at the cell's δ.
- **ΔU = U_build − U_old, paired per seed.** It is reported with its two terms (throughput, and δ × delay), and with the ln-of-mean-delay form as a sensitivity only.
- **A witness of where the difference sits:** the mean of ln d over units handed over before the outage, in [0.5, 2.0) s, per row. It is predicted equal between builds and arm within 0.1. The steady state is common to both: results-confirm3e reads their steady p50s 0.2–0.4 ms apart.

**Reading.** "Worse" if ΔU < 0 at all three seeds, "better" if ΔU > 0 at all three, otherwise "mixed". There is no bar: the predicted margins are 10³–10⁴ times the throughput term's seed spread.

**Falsifiers.**
1. Any cell reading "better" or "mixed".
2. A ΔU outside its band in the table above at any seed. It is reported "out of band"; the word still stands.
3. The pre-outage witness differing by more than 0.1 between a build and the arm.
4. The three builds differing from one another at a seed in any scored number (they are predicted identical).

**Post-hoc only, not a test.**
- RT50's stored seeds 0–2 (δ = 50, T = 2 and T = 0.4, both arms and the builds) are re-run in the same container and scored with the same code. Their delivered, on-time and recovery numbers have already been read, so their U scores are reported as post-hoc.
- They also serve as the identity gate. The re-run must reproduce results-neg.md's printed per-seed delivered, on time and recovery, or the chain stops before any fresh row is read.

#### 15.16.4 Result (2026-12-01; post-data, `tools/toy/results-q34.md`; the registered text above is unchanged)

**The identity gate (post-hoc part) passed.** The re-run of RT50's seeds 0–2 reproduced every per-seed delivered, on-time and recovery figure printed in results-neg.md. The chain then ran the registered cells: 48 runs, seeds 30–32.

**The registered cells (fresh seeds 30, 31, 32).** ΔU = U_build − U_old against the no-queue arm:

| cell | ΔU per seed | word | registered band | band reading |
|---|---|---|---|---|
| δ = 50, T = 2 | −109.70 / −108.08 / −108.16 | **worse** | −42 to −105 | out of band (below) |
| δ = 50, T = 0.4 | −15.16 / −15.45 / −15.44 | **worse** | −4.0 to −18.6 | in band |
| δ = 20, T = 2 | −43.95 / −43.77 / −43.11 | **worse** | −17 to −42 | out of band (below) |
| δ = 20, T = 0.4 | −6.01 / −6.11 / −6.11 | **worse** | −1.6 to −7.4 | in band |

- **The words held in all four cells**, at T = 0.4 as well as at T = 2. Falsifier 1 did not fire.
- **Falsifier 2 fired at T = 2, in both cells.** ΔU came out 3–5 % below the band's low end.
  - The measured pre-outage delay is about 6 ms (mean ln d ≈ −5.11 to −5.18). That is the band's low end for d₀.
  - So the fluid model's drain-delay term is slightly short at T = 2. The likely cause is the forward delay q, which was taken as 0.073 s.
  - The word stands, as registered.
- **Falsifier 3 did not fire.** The pre-outage mean of ln d differs by 0.06–0.07 between a build and the arm, inside the 0.1 bound. So the difference sits in the outage and its drain.
- **Falsifier 4 did not fire.** B″, R7′ and R8 are identical in every scored number at every seed.
- **The ln-of-mean form agrees.** It has the same sign everywhere and about twice the magnitude.
- **The engine-queue arm equals the no-queue arm exactly**, at every seed.
- **The throughput term is +0.077 at T = 2 and +0.017–0.018 at T = 0.4.** In every cell it is 2–3 orders of magnitude smaller than the delay term.

**Post-hoc (RT50's seeds 0–2; not a test).** These read the same: −108.7 / −107.7 / −111.2 at T = 2 and −15.27 / −15.22 / −15.23 at T = 0.4, with every word "worse".

**What this says about the node.**
- Under the model's own utility, every three-knob build loses to the old design in the high-price drain at both lifetimes. So the attribution "the loss is T = 2, not the law" (§15.15.4) is refuted.
- The builds keep the stale backlog at any T. The drain has headroom (x̂ ≈ 0.83), so the wait limit's overload clock never starts and δ never acts on the backlog. T only sets the backlog's size.

#### 15.16.5 PROPOSAL (not a decision; not built, not run): a head-drop term for a backlog that is draining

**The bet, priced as §2 prices it.** Take a draining backlog: x̂ = λ̂/μ̂ < 1, with the head of age a.
- Dropping the head makes every unit sent for the rest of the drain one service time 1/μ̂ younger. The drain lasts t_c = a·x̂/(1 − x̂).
- The forward delay is ô, and a unit sent at time t of the drain waits d(t) = ô + a·(1 − t/t_c).
- The gain in U is δ·∫₀^{t_c} dt/d(t) = δ·(t_c/a)·ln(1 + a/ô). The loss is one unit. Both carry the same factor 1/n_T, so the horizon cancels and no forecast is needed.

```text
   drop the head   ⇔   δ · ( x̂ / (1 − x̂) ) · ln( 1 + a/ô )  ≥  1          (x̂ < 1)
```

| symbol | provenance |
|---|---|
| δ | declared |
| x̂ = λ̂/μ̂ | measured, as in §3.2 |
| a | measured: the head's age |
| ô | measured, as in §17.1 |
| the bet | §2's accounting under the per-unit U of §15.16.1; the drain is taken as certain while x̂ holds |

**Shape.**
- It is a threshold in a at fixed inputs, so expiry stays monotone in age.
- It is linear in δ: the aggregate moves continuously through every preset.
- **At the drain's measured inputs** (x̂ = 0.83, a = 1.5 s, ô = 0.073 s) it breaks even at δ ≈ 0.066. That falls inside the fluid break-even range of §15.16.2 (0.04–0.09).
- So it would shed the backlog at δ = 50 and δ = 20, and hold it at δ = 0.05.

**Open problem 1: it sheds at T = ∞, which breaks requirement 1 (§1).**
- Nothing in the rule reads T. It also overlaps §8(b)'s rejected priced hold: §8(b) dropped CL-long's post-outage backlog, and that drop was one reason it was rejected.
- §1's "an outage must not read as overload", and the backlog-keeping it protects, were argued on the delivered and on-time readouts, not on U.
- So either the requirement gives way at a high δ, or the stake must be tied to T. No provenanced way to tie it to T is known here.

**Open problem 2: a discontinuity at x̂ → 1.**
- As x̂ → 1⁻ the rule drops at any δ, because t_c → ∞.
- Just above 1, the overload law (§13.3; R5–R8) holds until its onset, under Gott's forecast.
- The two sides price the same bet with different persistence assumptions: certain on the drain side, Gott's on the overload side. Joining them needs one forecast for both. That choice is open in the same way as Q24, and until it is made the rule has a step in state at x̂ = 1.

#### 15.16.6 Corrections after an independent review (2026-12-01; post-data; 15.16.1–15.16.3 stay as registered)

The review re-ran seed 30 of the FRESH part and reproduced it bit for bit, with the per-unit arrays and the wait limit's gauges kept. These corrections follow from it.

**1. The closure in 15.16.1 is a choice, not a derivation.**
- §2 assumes one delay d₀ for every unit, so it cannot pick how delays are aggregated over a run.
- The paper already scores runs another way. fec-arq-model.md §7.4 ("Scoring") uses `ΔU = ln(g/g_CTL) − δ·ln(lat_p95/lat_p95,CTL)`, and 15.16.1 did not cite it.
- **The mean of ln d over delivered units has a selection defect.** Dropping slow units raises U. On seed 30 at δ = 50, the old design would gain +4.5 by keeping only its fastest 12.8 % of units.
- **It also contradicts T's own meaning** ("beyond T the data is useless", three-knobs.md §4). A unit just under T scores far below a unit just over T, which scores 0.
- So 15.16.4's words rest on a scoring rule with a known defect. 15.16.7 replaces it. The words are re-tested in 15.16.8 on fresh seeds.

**Sensitivity of ΔU to the aggregation** (review, seed 30, δ = 50; the build minus the no-queue arm):

| form | T = 2 | T = 0.4 |
|---|---|---|
| mean of ln d over delivered units (15.16.1, registered) | −109.70 | −15.16 |
| ln of mean d | −208.7 | −71.6 |
| §7.4: ln g − δ·ln p95, p95 over delivered units | −263 | −163 |
| sum of ln(T/d) over N | −88.2 | −10.9 |
| over all N, a unit not delivered by T charged T (U_N, 15.16.7) | −88.2 | −10.9 |
| mean of ln d, no T cut | −109.75 | −15.16 |
| ln g − δ·ln p50 | −9.2 | **+1.3** |

The median form is the only one that flips the sign.

**2. "The sign does not depend on run length" (15.16.1) is false.**
- Outside the outage, the build's mean ln d is 0.065 below the arm's, at every seed and cell. At δ = 50 that is worth about +3.2 in U to the build. Its cause is in item 6.
- This offset is a per-unit constant, so it does not shrink as the run grows, while the outage's effect falls as 1/N.
- Extending the steady state synthetically (review): the mean-ln sign flips at about 5.5× the run length at T = 0.4, and at about 35× at T = 2.
- Falsifier 3's bound of 0.1 was too loose. It allows an offset worth about 5 in U.
- The break-even δ from the arrays is 0.035 at T = 2, outside 15.16.2's range of 0.04–0.09, and 0.057 at T = 0.4.

**3. The cause given in 15.16.4 for the T = 2 band miss is wrong.**
- The miss is not the forward delay q. The drain's population is 0.482 of the run, against the fluid model's 0.445: the link queue fills and flushes around the intake drain.
- T = 0.4 landed in band because two errors offset each other.

**4. "The overload clock never starts" (15.16.4) is too strong.**
- On stored seed 2 it did start: 151 dequeues with x̂ > 1 over 14 ms from 3.684 s, with y up to 0.35. Nothing was shed.
- x̂ peaks at 0.91–0.945 at the drain's start.
- The correct statement: in this drain the wait limit never reaches an onset, so δ never sheds the backlog.
- results-q34.md carried no execution witness, because the scorer dropped the gauges. 15.16.8 adds them.

**5. The proposal (15.16.5) has a derivation error, and its open problems were understated.**
- **The loss side omits the head's own term.** Under U_run the condition is:

```text
   δ · [ x̂/(1 − x̂) · ln(1 + a/ô)  +  ln( (a + ô)/d_g ) ]  ≥  1          (break-even about δ = 0.049 at the drain's inputs)
```

- **A forecast is needed after all.** d_g is a run-level quantity, so the condition is not forecast-free.
- **The 0.066 figure was compared with a whole-backlog figure.** The rule decides one head at a time.
- **Its left side is R7′'s y,** with band a, horizon t_c and x̄ = 1.
- **The open problems, in full:**
  - It sheds at T = ∞ against requirement 1. At Auto (δ = 0.5, T = ∞) and x̂ = 0.83 it sheds a 1.5 s backlog down to 37 ms, and it does so at any x̂ above about 0.39.
  - Its small-a limit is §8(b)'s rejected form.
  - It negates requirement 2 (identity at headroom) inside a drain.
  - It steps at x̂ → 1.
- It stays a PROPOSAL. **I recommend against building it as written.** 15.16.9 restates it under U_N.

**6. The steady offset has a cause: the receiver, not the sender** (investigated after the review, on seed 30).
- The old design's units are about 0.2 ms slower in the steady state. Its mean fwd delay is 6.06 ms against 5.66 ms, and its p50 is 5.81 ms against 5.61 ms, at equal link utilisation (0.906–0.908) and an equal resend count per window.
- Its receiver differs: today's receiver `R0e` holds units in order (H = ∞), while the builds use `RH` with H = 0. A unit behind a hole waits there until the hole is filled.
- **Swapping only the receiver swaps the offset exactly** (19 000-unit runs, the steady window [0.5, 1.9) s):
  - the old design with `recv="RH", Hk=0` reads mean ln d −5.1778, the build's value;
  - the build with `recv="R0e", Hk=∞` reads −5.1153, the old design's value.
- Changing the sender (S5), the window or pause (`cwnd_sim`, `pause_B`) or the repair edge leaves it unchanged.
- **So the offset is the order hold H** (three-knobs.md §4, "H = 0 for a call"). It is a gain from the order knob, not from the wait limit or the lifetime. It has to be separated from the drain's effect, and 15.16.7's steady-corrected ΔU\*_N does that.

#### 15.16.7 The closure without the selection defect (derivation; the numbers below are read from the review's seed-30 arrays, so they are post-data inputs, not tests)

**The form.** Score every unit handed over. A unit not delivered by T (lost, expired, never sent, or delivered after T) is charged delay T:

```text
   U_N(T, δ)  =  ln( n_T / N )  −  δ · (1/N) · Σ_{i=1..N} ln min( d_i , T ) ,        d_i = +∞ for a unit never delivered
```

| symbol | provenance |
|---|---|
| ln(n_T/N) | §7.4's throughput term ln g, with g read as the share delivered within the lifetime (L1's meaning of T) |
| min(d_i, T) | T declared: beyond its lifetime a unit is as useless as a unit at T, so its delay is capped there, and its delay charge does not drop when it is dropped |
| (1/N)·Σ ln | the per-unit additive reading (U's δ·Δd/d charge per unit), now over every unit handed over, so the set being averaged does not depend on what is delivered |
| δ, N | as in 15.16.1; ρ still absent (three-knobs.md §2.9) |

**Checks** (tests in `test_q34.py`).
- **Selection.** Dropping a delivered unit of delay d < T changes U_N by `−1/n_T − δ·ln(T/d)/N < 0` (test `test_dropping_a_delivered_unit_never_raises_un`). Keeping only the fastest units can never raise U_N.
- **Monotone.** A unit's contribution is non-increasing in its own delay, all the way to +∞.
- **At d = T.** The delay term is continuous. The throughput term steps by one unit's share (ln n_T − ln(n_T − 1) ≈ 1/n_T) as d crosses T. That step is L1's definition of the lifetime, applied per unit. It is not a comparison of a dial with a constant, and summed over a delay distribution with no atom at T, U_N is continuous in T. A form with no step at all would have to drop the throughput term, and then a loss would cost nothing as δ → 0. So the step is kept, and stated here.
- **No dial threshold.** T enters only as min(d, T) and as the per-unit comparison d ≤ T. U_N is linear in δ.
- **T = ∞.** Every unit that is never delivered contributes ln ∞, so U_N = −∞ for any arm that loses a unit. That is requirement 1 ("at T = ∞ nothing is dropped") as a property of the objective (test `test_un_at_T_infinite_scores_any_lost_unit_minus_infinity`).

**Compared with §7.4's p95 form.**
- §7.4 uses the same family, ln g − δ·ln(a delay statistic), but its statistic is a quantile.
- Over delivered units it keeps the selection defect, since dropping the tail lowers p95. On seed 30 it reads −263 at T = 2 and −163 at T = 0.4.
- With lost units charged at T, it reads the arm's 7.5 % loss as its p95 (= T) and flips sign: +15.5 at T = 2 and +0.02 at T = 0.4.
- A quantile reads one point of the distribution, so it jumps when mass crosses it. U_N's geometric mean of min(d, T) uses every unit, with losses capped at T.
- So U_N is proposed as the scoring for the drain cells. Whether it should replace §7.4's form for the recovery batteries is not decided here.

**Run length, and the steady-corrected score.**
- U_N is still per-unit additive, so the steady offset of 15.16.6 item 6 (Δm_ss, build minus arm, mean ln min(d, T) over the steady windows) adds a constant δ·Δm_ss to ΔU_N, while the outage's part scales as 1/N.
- The outage is therefore read on

```text
   ΔU*_N  =  ΔU_N  +  δ · Δm_ss ,        Δm_ss = unit-weighted mean over the pre-outage [0.5, 2.0) s and post-drain [12, 19.5) s hand-over windows
```

  - ΔU\*_N removes the offset as if it applied to every unit.
  - N·ΔU\*_N, the outage's increment, does not depend on the run length to first order.
  - ΔU_N for the whole 20 s run is reported beside it.
- From the seed-30 arrays, ΔU_N's sign flips at about 28× the run length at T = 2 and 4.4× at T = 0.4, at both δ. ΔU\*_N's sign does not flip.

**Seed-30 values** (review arrays; inputs to 15.16.8's bands):

| cell | ΔU_N | Δm_ss pre / post | ΔU\*_N | break-even δ, whole run / steady-corrected |
|---|---|---|---|---|
| δ 50, T 2 | −88.20 | −0.063 / −0.065 | −91.43 | 0.043 / 0.042 |
| δ 50, T 0.4 | −10.89 | −0.063 / −0.065 | −14.11 | 0.079 / 0.061 |
| δ 20, T 2 | −35.36 | −0.061 / −0.066 | −36.67 | 0.043 / 0.042 |
| δ 20, T 0.4 | −4.30 | −0.060 / −0.066 | −5.60 | 0.080 / 0.061 |

#### 15.16.8 Registration (written and committed before any run of these seeds)

**Cells.**
- 15.16.3's rows, unchanged: CL-long at δ = 50 and `CL-long-20` at δ = 20; builds B″, R7′ and R8 at T = 2 and T = 0.4; the no-queue arm as baseline; the engine-queue arm reported.
- Seeds **40, 41, 42**, which no part has used. 48 runs.
- They are preceded by **IDENT2**, a re-run of seed 30 for all 16 rows, not scored. Its gate requires:
  - every mean-ln ΔU to equal results-q34.md FRESH at seed 30, to 3 decimals;
  - every B″ ΔU_N to equal the table above to ±0.0015.
- The runner is `tools/toy/q34n_score.py` in `toyneg:py311` on the Docker host.

**Score.** ΔU_N and ΔU\*_N, paired per seed, build minus the no-queue arm. Reported beside them:
- the steady offsets, pre and post, separately;
- the mean-ln form of 15.16.1;
- both p95 forms;
- the gauges, as the execution witness: `ov_frac`, `tov_max`, `y_max`, `onset_t`, `n_cap_lt_c`, `w_min_over_c`, the peak of x̂ (the largest 10 ms bin minimum of x_raw) and the dequeue-expiry count.

**Reading.** "Worse" if the value is < 0 at all three seeds, "better" if > 0 at all three, otherwise "mixed". The word is read on ΔU\*_N (the outage), and ΔU_N's word is reported.

**Predictions.** The bands are the seed-30 value widened by the T = 2 build's seed spread on seeds 30–32 (1.6) and by the T = 0.4 spread (0.3), scaled to δ.

| cell | ΔU_N band | ΔU\*_N band | word (both) |
|---|---|---|---|
| δ 50, T 2 | [−91, −85] | [−94.5, −88.5] | worse |
| δ 50, T 0.4 | [−11.5, −10.3] | [−14.8, −13.4] | worse |
| δ 20, T 2 | [−36.5, −34.3] | [−37.9, −35.5] | worse |
| δ 20, T 0.4 | [−4.6, −4.0] | [−5.95, −5.25] | worse |

- **Steady offset Δm_ss:** −0.064 ± 0.006 in both windows, every build, cell and T. Its cause is the receiver's order hold (15.16.6 item 6).
- **The three builds:** identical in every scored number at every seed.
- **Execution witness, every build row:**
  - `onset_t` is none, `y_max` < 1 and `w_min_over_c` ≥ 0.99: the wait limit never reaches an onset;
  - `ov_frac` ≤ 0.002 and `tov_max` ≤ 0.05 s;
  - the x̂ peak is in [0.85, 1.05];
  - the dequeue-expiry count is 0 at T = 2. At T = 0.4 it is §13.2's lifetime expiry during the outage, which is reported and not a wait-limit witness.
- **The engine-queue arm:** equal to the no-queue arm to within 0.01 in U_N.

**Falsifiers.**
1. A cell whose word is not "worse" on ΔU\*_N.
2. A value outside its band (reported "out of band"; the word stands).
3. Δm_ss outside −0.064 ± 0.006 in either window.
4. A build row whose witness fails (the row is then void as a test of "the wait limit does not act").
5. The builds differing at a seed.

#### 15.16.9 The proposal restated under U_N (PROPOSAL; not built, not run; not recommended as written)

**The bet.** Take a draining backlog (x̂ < 1) with the head of age a.
- Dropping the head moves its own charge from ln(a + ô) to ln T and costs one unit of throughput.
- Every unit sent for the rest of the drain is one service time younger, a gain of ln(1 + a/ô)·x̂/(1 − x̂) in Σ ln d, as in 15.16.5.
- Both sides carry 1/N (the throughput step is 1/n_T ≈ 1/N), so:

```text
   drop the head   ⇔   δ · [ x̂/(1 − x̂) · ln(1 + a/ô)  −  ln( T/(a + ô) ) ]  ≥  N/n_T ≈ 1          (x̂ < 1)
```

- **Inert at T = ∞.** The head's own term is −∞, so it never sheds there. Requirement 1 holds, Auto and Bulk at T = ∞ included.
- **No run-level d_g, hence no forecast for the head's own term.**
- **At the drain's inputs** (x̂ = 0.83, ô = 0.073 s) it breaks even at δ = 0.068 for a 1.5 s head at T = 2, and δ = 0.12 for a 0.33 s head at T = 0.4.
- **At δ = 50** it sheds heads older than about 56 ms at T = 2 and 25 ms at T = 0.4. At δ = 0.5 those ages are 108 ms and 64 ms.

**Open problems (it stays a PROPOSAL).**
1. **Requirement 2 (identity at headroom).** It changes the trace inside every drain at a finite T, at any δ where a backlog's head passes its age. That covers every finite-T drain at δ ≥ about 0.07, the Realtime point included.
2. **The overlap with §8(b).** §8(b) was rejected partly for dropping CL-long's post-outage backlog. This rule does that too, at a finite T and a high δ, on purpose. Whether that is now wanted is a scoring question, and U_N answers it only if U_N is accepted as the objective.
3. **The step at x̂ → 1.** As x̂ → 1⁻, t_c → ∞ and the rule sheds at any finite T, while the overload law just above 1 holds until its onset under Gott's forecast. One persistence forecast has to cover both sides, a choice of the Q24 kind. Until then the rule has a step in state at x̂ = 1.
4. **The certain drain.** x̂ is taken to hold for t_c. A drain whose input rises again is not priced.

#### 15.16.10 Result of 15.16.8 (2026-12-01; post-data, `tools/toy/results-q34.md` IDENT2 and FRESH2; the registration above is unchanged)

**IDENT2 passed.** At seed 30, every mean-ln ΔU equals results-q34.md FRESH, and every B″ ΔU_N equals the review's arrays.

**FRESH2 (seeds 40, 41, 42), the build minus the no-queue arm:**

| cell | ΔU_N per seed | band | ΔU\*_N per seed | band | word (ΔU\*_N; ΔU_N the same) |
|---|---|---|---|---|---|
| δ 50, T 2 | −85.98 / −85.74 / −88.58 | in | −89.21 / −89.03 / −91.82 | in | **worse** |
| δ 50, T 0.4 | −10.66 / −10.34 / −10.97 | in | −13.89 / −13.63 / −14.20 | in | **worse** |
| δ 20, T 2 | −34.35 / −34.95 / −35.34 | in | −35.69 / −36.29 / −36.66 | in | **worse** |
| δ 20, T 0.4 | −4.27 / −4.22 / −4.33 | in | −5.60 / −5.55 / −5.65 | in | **worse** |

**Falsifiers.**
- **1 did not fire.** Every word is "worse".
- **2 did not fire.** Every value is in its band.
- **3 did not fire.** Δm_ss is −0.059 to −0.068 in both windows, at every seed and cell.
- **5 did not fire.** B″, R7′ and R8 are identical in every scored number and every gauge at every seed.
- **The engine-queue arm** equals the no-queue arm exactly.

**Falsifier 4, the witness, fired on one gauge at T = 0.4.**
- The registered x̂-peak band was [0.85, 1.05]. The T = 0.4 rows read 0.816–0.824, at every seed and δ. The band was taken from the T = 2 drain, whose backlog is longer.
- So the six T = 0.4 build rows are void as a test of "the wait limit does not act".
- The gauges that show whether it acts all read nothing at every row, T = 2 and T = 0.4 alike: `ov_frac` 0, `tov_max` 0, `y_max` 0, `onset_t` none, `n_cap_lt_c` 0, `w_min_over_c` 1.000. On these seeds the overload clock never started.
- At T = 2 the x̂ peak is 0.92–0.96, inside its band. The dequeue expiries are 0 at T = 2, and 375–384 at T = 0.4: those are §13.2's lifetime expiries during the outage.

**What it says.** Scored over every unit handed over, with losses charged at T and the receiver's steady offset removed, the three-knob builds lose to the old design in this drain at δ = 50 and δ = 20, at T = 2 and at T = 0.4.
- The wait limit does not act there.
- The outage's backlog is kept at whatever size T allows.
- Under U_N each of its units costs more delay than its delivery is worth, from about δ = 0.04 (T = 2) or 0.06 (T = 0.4) upward. That estimate is from seed 30, not tested here.
- Whether U_N is the objective, and whether a drain rule like 15.16.9 is wanted, is left open.

#### 15.16.11 Second review round: what aba37f12 held, the properties a run score must have, where requirements 1 and 2 come from, and receivers matched (2026-12-01; registration in part (d), written before any run of seeds 50–52)

**(a) What the registration commit aba37f12 contained.** Checked with `git show aba37f12`.
- It already held the steady-corrected reading `ΔU*_N = ΔU_N + δ·Δm_ss` (§15.16.7).
- It held the reading rule that the word is read on ΔU\*_N, and every band in §15.16.8, the witness bands included: x̂ peak in [0.85, 1.05], `ov_frac` ≤ 0.002, `tov_max` ≤ 0.05 s, `y_max` < 1, no onset, `w_min_over_c` ≥ 0.99.
- No band or reading in §15.16.10 was added after the run.
- **What ΔU\*_N assumes.** It removes the receiver's steady offset as if the order hold cost the same during the drain as in the steady state. Part (d) tests that assumption by matching receivers instead of subtracting.

**(b) The properties a run score must have, checked before any verdict is quoted.**

| property | U_N (§15.16.7) | §7.4 p95 form, delivered units only | §7.4 p95 form, lost units at T |
|---|---|---|---|
| P1: dropping a delivered unit never raises the score | **holds**, strictly: −1/n_T − δ·ln(T/d)/N < 0 | **fails**: dropping tail units lowers p95 | holds, weakly: the dropped unit moves to T, so p95 can only rise |
| P2: non-increasing in each unit's delay | holds, strictly below T | holds, weakly: flat except at the quantile | holds, weakly: flat except at the quantile |
| P3: every unit's delay counts | holds: each unit enters with weight 1/N | **fails**: only the 95th-percentile unit moves the score | **fails**: the same |
| P4: continuous in δ | holds: linear | holds: linear | holds: linear |
| P5: no jump as the lost share crosses about 5 % | holds: each lost unit adds δ·ln(T/d)/N and 1/n_T | holds: losses enter only through ln g | **fails**: once losses exceed 5 %, p95 jumps to T, a step of δ·ln(T/p95) |
| P6: sees an outage that touches under 5 % of units | holds | **fails**: the tail beyond p95 is invisible | **fails**: the same |
| P7: a unit's delay charge is continuous at d = T | holds (only the throughput term steps, by 1/n_T: L1's definition of T) | delay term undefined beyond T | holds |
| P8: T = ∞ prices a lost unit infinitely (requirement 1) | holds: ln ∞ | **fails**: losses only through ln g | holds only if losses exceed 5 % |
| P9: an outage's effect scales with run length as the outage's share | holds (1/N); a steady offset does not shrink, so it is read separately | holds only while the outage's share is above 5 % | the same |

- **The §7.4 p95 form with lost units charged at T reads the builds BETTER than the old design.**
  - Seed 30: +15.5 at T = 2 and +0.02 at T = 0.4.
  - Seeds 40–42: +16.6 / +16.7 / +15.5 at T = 2, and +0.02 at T = 0.4.
  - The reason is P5. The old design loses 7.5 % of units, more than 5 %, so its p95 is T itself. The builds lose 0.14 % at T = 2, so their p95 is 1.47 s.
  - At T = 0.4 both lose more than 5 % (5.9 % against 7.5 %), so both p95 equal T, and the score reduces to the throughput term.
- **So "worse" holds for the mean-type scores** (U_N, the per-unit mean of ln d, ln of the mean) **and fails for the quantile score**.
- That quantile score fails P3, P5 and P6, and its sign here comes from the old design's loss crossing the 5 % point. The delivered-units p95 form reads "worse" (−263 / −163) but fails P1.
- No score here meets every property; U_N meets all but the 1/n_T step of P7, which is the definition of T. That is a reason to prefer U_N, not proof that U_N is the owner's objective.

**(c) Where requirements 1 and 2 come from.**
- **The numbered list was never written into the repository.** §1 ("What the requirements force") cites requirements 1–5 by number from the start, in its first draft 2c8ced19 ("Requirement 1, read with "τ small at zero headroom", restricts τ's form…"). The list came from the brief for Revision 4, which is not in the repository.
- **The commit message of 2c8ced19** states what the draft meant by 1 and 2: "Inert at T = inf by arithmetic, identical to Revision 3 wherever hand-over rate <= held capacity (CL-long)."
- **What the repository has for requirement 1 (inert at T = ∞):**
  - three-knobs.md, the owner's proposal (2026-11-23, written up by the derivation's author and labelled "Proposal (owner, 2026-11-23)"): "T = ∞ means "never give up" (today's ρ = 1), reached as a limit and not handled as a special case."
  - three-knobs.md §2.10, the design's own table: L1 "at T = ∞: never true, so nothing is dropped".
  - three-knobs.md §4, the design's named points: Bulk "T = ∞ … none (bit-identical, P1)".
  - None of the verbatim owner quotes listed in three-knobs.md mentions T = ∞ or overload. So requirement 1 rests on the owner's "never give up" as written up in the proposal, and on the design's Bulk bit-identity.
- **What the repository has for requirement 2 (identity at headroom, "τ small at zero headroom"):**
  - Only the design's own argument, in §1 of this file: "An outage must not read as overload. … At T = 0.4 it would lose the λ·(T − R) ≈ 3 850 units that currently survive, about 1.9 points of CL-long's 94.1 %, which is the order of the leads CL-long's PASS rests on. At T = 2 it would lose the whole 15 000-unit backlog."
  - three-knobs.md §13.2: "At no overload the head is sent at age ≈ 0 and nothing expires either."
  - No owner statement or ADR states it. So requirement 2 is the design's own choice, argued on the delivered and on-time readouts, and those are the readouts §15.16 found are not U.
  - It holds no ADR status, so it can be revisited without superseding an accepted decision.

**(d) Registration: receivers matched.** The arms differ in two parts:
- the sender law;
- the receiver's order hold: the builds use `RH` with H = 0, today's Realtime uses `R0e` with H = ∞ (§15.16.6 item 6).

Until both arms have the same receiver, the loss is not attributed to the sender.

**Cells.**
- The four cells: CL-long at δ = 50 and `CL-long-20` at δ = 20, at T = 2 and T = 0.4.
- Builds B″, R7′ and R8, against the no-queue arm.
- Two pairings, each with the same receiver on both sides:

| pairing | receiver on both sides |
|---|---|
| **RH0** | `recv = "RH"`, `Hk = 0`: the old arm gets the builds' receiver |
| **R0e** | `recv = "R0e"`, `Hk = ∞`, `r0e_max = 500` (the old arm's own value): the builds get the old arm's receiver |

- Only these three receiver fields change. Every sender field stays as registered.
- Seeds **50, 51, 52**, which no part has used. 2 δ × 2 receivers × (6 build rows + 1 arm) × 3 seeds = 84 runs.
- Runner: `tools/toy/q34m_score.py --part MATCH` in `toyneg:py311` on the Docker host.

**Calibration, read before these bands were written (CAL; seed 30, already seen; not scored; results-q34.md).**
- With receivers matched, the steady offset is gone: |Δm_ss| ≤ 0.001 in every row. That confirms the receiver as its cause.
- Seed-30 values:

| cell | ΔU_N, RH0 | ΔU_N, R0e | p95 form (lost at T), RH0 / R0e |
|---|---|---|---|
| δ 50, T 2 | −91.20 | −78.24 | +15.46 / +18.86 |
| δ 50, T 0.4 | −13.88 | −14.11 | +0.017 / +0.013 |
| δ 20, T 2 | −36.60 | −29.66 | +6.18 / +8.32 |
| δ 20, T 0.4 | −5.54 | −5.49 | +0.017 / +0.014 |

- With the in-order receiver at T = 2, the builds deliver 0.9942 instead of 0.9988: units held behind holes miss T.

**Predictions.** The bands are the seed-30 value widened by the seed spread seen on seeds 30 and 40–42 (±3 at T = 2, δ 50; ±0.7 at T = 0.4, δ 50; scaled by δ).

| cell | ΔU_N band, RH0 | ΔU_N band, R0e | word, ΔU_N | p95 form band, RH0 / R0e | word, p95 form |
|---|---|---|---|---|---|
| δ 50, T 2 | [−94.5, −87.5] | [−82, −74.5] | worse | [+14, +17.5] / [+17, +21] | better |
| δ 50, T 0.4 | [−14.6, −13.2] | [−14.9, −13.3] | worse | [+0.010, +0.020] / [+0.008, +0.020] | better |
| δ 20, T 2 | [−37.9, −35.3] | [−31.2, −28.2] | worse | [+5.5, +7.0] / [+7.4, +9.2] | better |
| δ 20, T 0.4 | [−5.9, −5.2] | [−5.85, −5.15] | worse | [+0.010, +0.020] / [+0.008, +0.020] | better |

- **Steady offset:** |Δm_ss| ≤ 0.005 in both windows, every row.
- **The builds:** identical in every number at every seed.
- **Witness, every build row:**
  - `onset_t` is none, `y_max` < 1, `n_cap_lt_c` = 0 and `w_min_over_c` ≥ 0.99;
  - the x̂ peak is in [0.78, 1.0];
  - dequeue expiries are 0 at T = 2.

**Falsifiers.**
1. A ΔU_N word other than "worse" in either pairing.
2. A band miss, reported with the word standing.
3. |Δm_ss| > 0.005.
4. The builds differing.
5. A witness showing an onset, or `w_min_over_c` < 0.99. That voids the row as evidence that the wait limit does not act.

**What the outcome attributes.**
- If the RH0 pairing reads "worse" with the witness clean, the loss is in the sender. Given the witness, it is not anything the wait limit does: it is the sender keeping the outage's backlog for as long as T allows (L1 and §13.2's `a + R ≥ T`), with no rule that prices that backlog.
- If R0e also reads "worse", the order hold is not what makes the builds lose.

#### 15.16.12 Result of 15.16.11 (d): receivers matched (2026-12-01; post-data, `tools/toy/results-q34.md` MATCH; the registration is unchanged)

**Seeds 50, 51, 52, the build minus the no-queue arm, both with the same receiver:**

| cell | ΔU_N, RH0 | ΔU_N, R0e | word, ΔU_N | p95 form (lost at T), RH0 | p95 form (lost at T), R0e | word, p95 form |
|---|---|---|---|---|---|---|
| δ 50, T 2 | −92.71 / −89.66 / −94.16 | −78.79 / −75.10 / −77.17 | worse, both | +15.12 / +16.67 / +14.72 | +18.70 / +20.51 / +19.63 | better, both |
| δ 50, T 0.4 | −14.25 / −13.78 / −14.09 | −14.35 / −13.96 / −14.29 | worse, both | +0.017 / +0.018 / +0.017 | +0.013 / +0.014 / +0.013 | better, both |
| δ 20, T 2 | −35.51 / −36.56 / −36.47 | −29.96 / −29.98 / −30.79 | worse, both | +6.71 / +6.42 / +6.39 | +8.26 / +8.25 / +7.89 | better, both |
| δ 20, T 0.4 | −5.60 / −5.48 / −5.63 | −5.66 / −5.57 / −5.71 | worse, both | +0.018 / +0.018 / +0.017 | +0.014 / +0.014 / +0.013 | better, both |

- **Bands.** Every value is inside its registered band.
- **No falsifier fired.**
  - |Δm_ss| ≤ 0.002 in every row.
  - B″, R7′ and R8 are identical in every number.
  - The witness is clean in every build row: `ov_frac` 0, `tov_max` 0, `y_max` 0, no onset, `n_cap_lt_c` 0, `w_min_over_c` 1.000, x̂ peak 0.818–0.983. Dequeue expiries are 0 at T = 2; at T = 0.4 they are 356–382 lifetime expiries during the outage.

**What it attributes.**
- With the same receiver on both sides, the builds lose under U_N in all four cells, under either receiver.
- The loss is in the sender, and by the witness it is not anything the wait limit does: the wait limit never acts in this drain. It is the outage's backlog, which the sender keeps for as long as T allows, with no rule that prices it.
- The order hold is not the cause.
  - At T = 0.4 the two pairings agree within 0.2.
  - At T = 2 the in-order receiver makes the builds lose less: −77 against −92 at δ 50. In the build it costs units held behind holes past T, and those units are charged T rather than their late delay.
- §15.16.7's ΔU\*_N at δ 50, T 2 (seeds 40–42: −89.2 / −89.0 / −91.8) agrees with the RH0 pairing to within the seed spread. So, on this drain, subtracting the steady offset was a good stand-in for the RH0 pairing; it says nothing about the R0e pairing.
- **The quantile score reads the opposite way** in every cell and both pairings. As §15.16.11 (b) says, that sign comes from the old design's 7.5 % loss crossing the 5 % point (P5), not from the delays.

### 15.17 One wait law across the overload edge (roadmap node `model-fix-drain-backlog`; toy only; 2026-12-01)

**Decision this section works under (coordinator, with Fable).** U_N does not become the paper's objective, and §7.4 stays as it is. The finding of §15.16 is that the wait law applies its own δ trade only above x̂ = 1. This section makes that trade apply on both sides of x̂ = 1.

#### 15.17.1 Two facts, checked and quoted

**1. §2 derives the wait limit as a mean-type trade:** δ·Δd/d is charged per unit, summed over the units that benefit, against one unit's share of the horizon's units. Quoted from §2:
- "**Refund.** … The drop makes every unit sent during the persistence 1/μ̂ younger, so ΔU = +δ·(1/μ̂)/d₀."
- "**Loss.** One unit leaves the throughput term. That term is averaged over the horizon the forecast speaks for, N = μ̂·t_h units, so ΔU = −1/(μ̂·t_h)."

§13.2 keeps the same shape in flow form: "expected throughput cost per second = h · λ·(c/x − w) / μ …; delay gain per second = δ · (c/x − w) / d₁ … (relative delay, linearised at the status quo d₁, as §2 charges against d₀)".

So the law's own trade is a per-unit mean of relative delay against a per-unit share. No quantile appears anywhere in its derivation.

**2. The VM guard's delay clause in clause set v2, `inorder_delay_mean`, is an arithmetic mean.** It is the mean of the client's per-tick in-order delay samples, in ms.
- `tools/l1/threadp1_parse.py`, `inorder_delay_stats`: `return {"mean": sum(d) / len(d), "p95": d[...], "n": len(d)}`.
- `tools/l1/place38_parse.py` (status 41d): `row["inorder_mean"] = st["mean"] * 1e3`, and `row["inorder_p95"] = …  # reported only: quantised at the 250 ms tick, never scored`.
- `docs/derivations/guard-clause-dry.md`: "the one-sided clause `inorder_delay_mean` (B mean, higher is worse, ms …) … B p95 never scored".

So the engine guard scores the mean and never the p95. It is a mean of delay in ms, not of ln d, and it is sampled per 250 ms tick, not per unit.

#### 15.17.2 Registration: a fixed-δ sweep of the drain across the break-even (written before any run of these seeds)

**Cells.**
- CL-long's drain (link, load and outage unchanged) at δ ∈ {0.02, 0.05, 0.1, 0.2, 0.5, 2}, each a cell of its own (`CL-long-d<δ>`), at T = 2 and T = 0.4.
- Builds B″, R7′ and R8, against the no-queue arm.
- Receivers matched as RH0: the arm uses the builds' receiver, `RH` with H = 0.
- Seeds **60, 61, 62** (unused).
- In all: 6 δ × 7 rows × 3 seeds = 126 runs, by `tools/toy/q34s_score.py` in `toyneg:py311` on the Docker host.

**Score.**
- ΔU_N (§15.16.7) per seed, build minus arm. It is the mean-type score, the shape of the law's own trade (15.17.1).
- §7.4's p95 form with losses charged at T, reported beside it.
- Witness per build row: `onset_t`, `y_max`, `w_min_over_c` and the x̂ peak.

**Prediction.**
- It comes from the seed-30 calibration of §15.16.11, receivers RH0. There ΔU_N = thr − δ·D, with:

| T | thr | D | δ = 50 point | δ = 20 point |
|---|---|---|---|---|
| 2 | +0.0764 | 1.826 | −91.20 | −36.60 |
| 0.4 | +0.0172 | 0.278 | −13.88 | −5.54 |

- Assumption: thr and D do not depend on δ.
- **Break-even of the whole run:** δ\* = thr/D = **0.042 at T = 2** and **0.062 at T = 0.4**.
  - This is lower than the per-head break-even of the proposal (§15.16.9: 0.068 and 0.12). The whole-run figure averages over the backlog, while the per-head figure is the bar for shedding one head.

| δ | ΔU_N predicted, T = 2 | word | ΔU_N predicted, T = 0.4 | word |
|---|---|---|---|---|
| 0.02 | +0.040 | better | +0.0116 | better |
| 0.05 | −0.015 | worse | +0.0033 | better (thin) |
| 0.1 | −0.106 | worse | −0.0106 | worse |
| 0.2 | −0.289 | worse | −0.038 | worse |
| 0.5 | −0.84 | worse | −0.122 | worse |
| 2 | −3.58 | worse | −0.54 | worse |

- **Band** for each value: ±(0.003 + 0.08·δ·D). The 0.08 covers the seed spread (±2 %) and an unknown δ-dependence of the repair rate.
- **The registered claim:** ΔU_N changes sign once per T, between δ = 0.02 and 0.05 at T = 2, and between 0.05 and 0.1 at T = 0.4.
  - Within the T = 0.4 band, the 0.05 point is not resolved from 0.
- **The p95 form** reads "better" at every δ, because the arm's 7.5 % loss sets its p95 to T. At T = 0.4 it equals the throughput term.
- **Witness:** every build row has no onset, `y_max` < 1, `w_min_over_c` ≥ 0.99, and an x̂ peak in [0.78, 1.0]. At δ ≤ 2 in a headroom drain no overload is read.

**Falsifiers.**
1. A sign change outside the registered intervals, or more than one sign change per T.
2. A value outside its band. It is reported, and the word stands.
3. A witness showing an onset. That voids the row.
4. The builds differing.

#### 15.17.2a Result of the sweep (post-data; `tools/toy/results-q34.md` SWEEP; registration b4d2ba5b unchanged)

| δ | ΔU_N, T = 2 (seeds 60 / 61 / 62) | word | band | ΔU_N, T = 0.4 | word | band |
|---|---|---|---|---|---|---|
| 0.02 | +0.0418 / +0.0425 / +0.0422 | better | in | +0.0131 / +0.0121 / +0.0122 | better | in |
| 0.05 | −0.0109 / −0.0097 / −0.0101 | worse | in | +0.0051 / +0.0040 / +0.0052 | better | in |
| 0.1 | −0.099 / −0.097 / −0.099 | worse | in | −0.0084 / −0.0097 / −0.0084 | worse | in |
| 0.2 | −0.278 / −0.285 / −0.283 | worse | in | −0.036 / −0.038 / −0.038 | worse | in |
| 0.5 | −0.81 / −0.85 / −0.82 | worse | in | −0.119 / −0.123 / −0.120 | worse | in |
| 2 | −3.55 / −3.59 / −3.56 | worse | in | −0.545 / −0.543 / −0.550 | worse | in |

- **Every word and every value held.**
- ΔU_N changes sign once per T:
  - between δ = 0.02 and 0.05 at T = 2, as predicted (δ\* = 0.042);
  - between 0.05 and 0.1 at T = 0.4, as predicted (δ\* = 0.062).
- B″, R7′ and R8 are identical at every seed.
- The witness is clean in every row: no onset, `y_max` 0, `w_min_over_c` 1.000, and an x̂ peak of 0.82–0.93.
- **The p95 form** reads "better" at every δ and both T. At T = 0.4 it equals the throughput term.
- **So the law's own mean-type trade says the backlog should go from δ ≈ 0.04 (T = 2) or 0.06 (T = 0.4) upward. The law never sheds it at any δ in this drain.**

#### 15.17.3 R9: one wait law across x̂ = 1 (derivation; the formula before the code)

**The sentence.** Shed the band in proportion to the edge of U's bet, with the bet's horizon being how long the backlog would otherwise persist. Above x̂ = 1 that horizon is the evidenced age of the measured rates (Gott's median). Below x̂ = 1 the horizon is also capped by the time the backlog takes to clear at the measured rates.

```text
   w  =  ( c⁺/x̄ ) / max( 1, y ) ,        y  =  δ · H · S( c⁺, x̄, ô ) ,        S = ln(1 + c⁺/(x̄ô)) / c⁺  (R7′'s secant odds, unchanged)

   H  =  h_e · a·x̂ / ( a·x̂  +  h_e·(1 − x̂)⁺ ) ,        h_e = ( t_e − R )⁺                                                       (R9)
```

**H as a harmonic combination.** H is `1/(1/h_e + 1/t_c)`, with t_c = a·x̂/(1 − x̂) the backlog's clearing time (infinite at x̂ ≥ 1). It is written so that nothing divides by (1 − x̂).

| symbol | provenance |
|---|---|
| c⁺, x̄, ô, R, S, δ | R7′ (§15.13), unchanged |
| a | measured: the head's age at the dequeue |
| x̂ = λ̂/μ̂ | measured (§3.2). It is 0 when D̂ = +∞, i.e. no evidence |
| t_e | measured: the time since x̂ was last not positive (D̂ = +∞), a state timestamp like t_ov's. It is the age of the evidence that the measured rates hold |
| t_c = a·x̂/(1 − x̂) | derived: at constant λ̂ and μ̂ a backlog of head age a clears in a·x̂/(1 − x̂) |
| the harmonic combination | **a choice, of the Q24 kind.** The backlog ends at the first of two independent events, clearing or the rates changing, so the two hazards add. The hazard of the rates changing is Gott's 1/h_e, the same forecast R7′ uses above 1. Its provenance is that of §13.2's flow reading, no more |
| (·)⁺, −R | R7′'s one-round evidence rule (§15.13.3) |

**What it changes against R7′.**
- **Above x̂ = 1,** H = h_e, R7′'s term with t_e in place of t_ov. Since t_e ≥ t_ov always (any instant with x̂ ≤ 0 also has x̂ ≤ 1), R9 sheds at least what R7′ does. The two are equal wherever D̂ became finite when the overload began.
  - They differ where the rates were evidenced before x̂ crossed 1: an overload that follows a drain, knife-edge cells, and brief crossings such as stored seed 2's 14 ms episode.
- **Below x̂ = 1,** R7′ reads t_ov = 0 and holds; R9 prices the backlog.
- **The band stays R7′'s c⁺ on both sides.** Using the head's age a below 1, as §15.16.6 item 5 identified, would put a step at x̂ = 1 wherever a ≠ c⁺/x̄. Keeping c⁺ lowers the drain-side odds against band a, by 15 % at T = 2 (S(1.918) = 1.724 against S(1.5) = 2.047, ô = 0.073 s).

**Checks** (tests in `tools/toy/test_r9.py`, 12 pass).
- **Continuity at x̂ → 1, both sides.** H is continuous in x̂ (its numerator and denominator are), and so is w.
  - |w(1 + ε) − w(1 − ε)| ≤ 10ε·w at ε = 10⁻³, 10⁻⁶ and 10⁻⁹.
  - Across ±2 % the change is bounded by the x̂-elasticity 1 + h_e/(h_e + t_c)/(1 − x̂). That is about 4 at x̂ = 0.98 with the drain's inputs, a measured 6.7 % against a bound of 8.7 %. **The law is continuous but steep in x̂ just below 1. That is its μ̂ sensitivity:** a μ̂ read 10 % low at x̂ = 0.83 raises H by up to about 20 %.
- **Continuous in δ through every preset.** w moves by at most 2.05 % for ±2 % in δ at δ = 0.005, 0.5 and 50 (y is linear in δ).
- **Monotone in age.** H increases with a, and S does not read a, so w is non-increasing in a. The expiry test `a ≥ w(a)` is a single threshold, and the oldest head still goes first. In the code the cap is evaluated per head inside the expiry loop.
- **No evidence, no term.** At x̂ = 0 (D̂ = ∞), with no backlog (a = 0), or with h_e = 0 (less than one round of evidence), H = 0 and w = c⁺/x̄ exactly. No 0/0: the denominator is floored at 2⁻⁵³ only where the numerator is 0 or below h_e·2⁻⁵³.
- **T = ∞.** S = 0.0, y = 0.0, w = ∞. Trace for trace, R9 equals R7′ at T = ∞ in CL-long (60 000 units, outage and drain) and OV-long (30 000 units, overload). Every other build (B″, R7′, R8 at T = 0.4, 2 and ∞) and today's Realtime arms in CL-long produce traces identical to the previous `toy2.py` (`check_ident_r9.py`, 20 of 20, run against b4d2ba5b's toy2.py).
- **T ≤ R:** c⁺ = 0 and w = 0.0, as in R7′.
- **No path count is read,** so N = 1 / N = 2 tests do not apply.

**Where R9 sheds in the drain (fluid model of §15.15.4: the head ages down at s = 0.203; ô = 0.073 s; R = 0.082 s; t_e taken as the time since the drain began, an upper bound).**
- A head is shed when a ≥ w, that is when a·y ≥ c⁺/x̄. The least δ at which a·H·S reaches c⁺ somewhere in the drain:
  - **T = 2:** about 0.70 at x̂ = 0.83, falling to 0.50 at x̂ = 0.95;
  - **T = 0.4:** about 0.84 at x̂ = 0.83, falling to 0.61 at x̂ = 0.95.
- **The gap.** That is 10–20 times the whole-run break-even of 15.17.2 (0.042 and 0.062). Between those δ, R9 holds the backlog as the old laws do.
- The gap comes from three things together:
  - the Kelly fraction (it sheds only past y = 1, and then as 1/y);
  - the head's own age falling as y rises;
  - the 15 % lower odds of band c⁺.
- It is reported, and not closed with a fitted constant.

**Scoring T = ∞ cells.** Before any T = ∞ cell is scored by U_N:
- **A unit still queued or in flight at the end of a run** is right-censored: d_i = t_end − h_i, where t_end is the run's last simulated instant. Each table reports how many units this charge binds on.
- **A unit the sender gave up on, or one lost with no further copy,** is never delivered, and at T = ∞ it is charged ln ∞, so U_N = −∞. That is requirement 1 as a property of the score.
- No T = ∞ cell is scored by U_N in this section. Step 4's T = ∞ rows use their cells' own registered readouts.

#### 15.17.4 Registration: R9 in the sweep (written before any R9 run)

**Cells.**
- 15.17.2's cells at δ ∈ {0.02, 0.05, 0.1, 0.2, 0.5, 2}, plus δ = 20 and δ = 50 (`CL-long-d20`, `CL-long-d50`).
- T = 2 and T = 0.4, receivers RH0.
- **Seeds 60–62, reused as a paired design.** At each δ, R9 and B″ run on the same seeds. At 15.17.2's δ, the B″ rows must reproduce SWEEP's printed values (identity gate).
- In all: 8 δ × 5 rows × 3 seeds = 120 runs.

**Predictions.**

| δ | R9 at T = 2 | R9 at T = 0.4 |
|---|---|---|
| 0.02–0.2 | identical to B″: no dequeue expiry, ΔU_N equal to SWEEP's | identical to B″ |
| 0.5 | identical to B″ expected (fluid shed bar 0.50–0.70); a small shed would read ΔU_N above B″'s | identical to B″ (bar 0.61–0.84) |
| 2 | sheds: ΔU_N in [−1.5, 0], against B″'s −3.56 | sheds: ΔU_N in [−0.5, +0.05], against B″'s −0.545 |
| 20 | ΔU_N in [−2, +1], against B″'s ≈ −36 | ΔU_N in [−0.5, +0.5], against B″'s ≈ −5.5 |
| 50 | ΔU_N in [−3, +1], against B″'s ≈ −91 | ΔU_N in [−1, +1], against B″'s ≈ −14 |

- **Where R9 sheds:** a drain onset (`y1_t`) inside the drain, and dequeue expiries > 0.
- **The shape at high δ.** Past the onset, the head's age settles where a·y(a) = c⁺: roughly a ≈ √(c⁺/(δ·S·x̂/(1 − x̂))), about 67 ms at δ = 50 and T = 2, and 0.34 s at δ = 2. After that the queue drains naturally.

**Falsifiers.**
1. R9 not identical to B″ at δ ≤ 0.2.
2. No shed at δ = 2, 20 or 50.
3. R9's ΔU_N below B″'s at any δ where it sheds.
4. A value outside its band (reported; the direction stands).
5. B″ not reproducing SWEEP at 15.17.2's δ (that voids the part).

#### 15.17.5 Step 4, the plan (registered; each cell family gets its own registration before its run)

**Requirement 1 binds. Requirement 2 is the design's own (§15.16.11 (c)) and may be revised.**

**Gauge-first (§5.3's method).**
- Every registered build row of revision 4/5 and §15.13–§15.16 is re-run at seed 0 with R7′ as the build and `r9_gauge` on, which computes R9's cap beside it as a readout only.
- The rows come from `confirm3e`, `confirm13`, `confirm13q`, `confirm_rev5`, `confirm_rev6`, `confirm_r8` and `confirm_neg`.
- The gauge reports the first dequeue at which R9 would expire a head that R7′ keeps (`r9.first`), the count, and the largest excess a − w9. Before that instant the two traces are equal.
- **A cell with no such dequeue is predicted identical to R7′** in all its registered readouts. **A cell with one gets a written fluid prediction of its cost** before its R9 rows run.
- Each driver's IDENT and CTRL stops must pass before any R9 row of it is read.

#### 15.17.4a Result of R9 in the sweep (post-data; `results-q34.md` SWEEP-R9; registration 7c1ce85e unchanged)

**Identity gate.** At every δ of 15.17.2, B″ reproduced SWEEP's printed values.

**R9 against the no-queue arm, ΔU_N** (seeds 60 / 61 / 62; B″ beside it):

| δ | T = 2: R9 | B″ | R9 sheds | T = 0.4: R9 | B″ | R9 sheds |
|---|---|---|---|---|---|---|
| 0.02–0.2 | = B″ | | no | = B″ | | no |
| 0.5 | = B″ (onset at 5.2 s; no head reached w) | −0.81…−0.85 | no | = B″ | −0.12 | no |
| 2 | **−2.01 / −2.01 / −1.99** | −3.55…−3.59 | 6 127–6 196 units | = B″ (onset at 4.48 s; no head reached w) | −0.54 | **no** |
| 20 | **−6.16 / −6.57 / −6.23** | −35.7…−36.7 | 12 120–12 349 | **−4.94 / −5.03 / −4.98** | −5.53…−5.62 | 725–735 extra |
| 50 | **−10.73 / −11.13 / −10.74** | −89.4…−92.8 | 13 180–13 662 | **−11.52 / −11.82 / −11.58** | −13.89…−14.20 | 969–974 extra |

**Against the registered predictions.**
- **Held:**
  - R9 is identical to B″ at δ ≤ 0.2, and also at 0.5.
  - It sheds at δ = 2 (T = 2), 20 and 50.
  - Wherever it sheds, its ΔU_N is above B″'s.
- **Falsifier 2 fired at δ = 2, T = 0.4.** The drain onset came at 4.48 s, but no head reached w. The evidence clock starts when D̂ turns finite, about 0.8 s after the outage ends (4.3 s), and by then most of the 0.33 s backlog has drained.
- **Falsifier 4 (bands) fired in five cells, all on the same side.** R9 recovers less than predicted:
  - δ = 2, T = 2: −2.0 against [−1.5, 0];
  - δ = 20 and δ = 50, both T, out of band below.
- **The word against the old design stays "worse"** in every cell, though the δ = 50, T = 2 loss falls from about −91 to about −11.

**Why R9 still loses at high δ (read from the gauges and the law's own shape).**
1. **A standing remainder.** Past the onset the head settles where a·y(a) = c⁺, about 50–70 ms at δ = 50 (w_min/c⁺ = 0.056, so w ≈ 0.11 s at T = 2). The Kelly fraction keeps a queue proportional to 1/√δ, and at δ = 50 every millisecond of it is priced (§15.16.6).
2. **The evidence lag.** h_e counts from D̂ turning finite. The units drained before the onset, 0.17 s after the outage at T = 2 and 0.8 s at T = 0.4, are kept at full age. At T = 0.4 that lag is most of the drain.
3. **The break-even gap** of 15.17.3: R9 first sheds at δ between 0.5 and 2, while U_N's whole-run break-even is 0.042 (T = 2) and 0.062 (T = 0.4). Between those values R9 is B″.
- None of the three is closed here with a fitted constant.
- **The p95 form** reads R9 almost equal to the arm at δ ≥ 20 (+0.006 to +0.016), because R9 now loses about 7 % too, so both p95 equal T.

#### 15.17.6 Step 4: the gauge-first pass, and the registration of the cells where R9 departs (written before any of their R9 rows ran)

**GAUGE-R9** (`results-q34.md`; seed 0; R7′ as the build, R9's cap as a readout). It covered 74 unique build configurations across the seven drivers.
- **No divergence in 66 of them.** R9 would expire no head that R7′ keeps in:
  - every overload cell: OV-long at δ = 50, OV-long-c/d/e/f/g/m/q/v, K-OV, OVEND6-c, OVEND10-c and OV-end-c, at every registered T;
  - every low-δ drain: CL-long-c (δ = 0.05, including its FALSE-c, FALSE1 and FALSE3 biases) and CL-long-v;
  - every headroom cell: CLc and CLc-v;
  - every T = ∞ row;
  - CLw-long at T = 0.4.
- **Divergence in 8.** These are the δ = 50 outage drains:

| configuration | R9 first sheds at (s) |
|---|---|
| CL, T = 0.4 | 4.35 |
| CL, T = 2 | 3.70 |
| CL-long, T = 0.4 | 4.35 |
| CL-long, T = 2 (unbiased, FALSE50 b = 0.02, FALSE2 b = 0.108, GE's repair-RB row) | 3.70–3.79 |
| CLw-long, T = 2 | 5.84 |

**Prediction for the 66.** R9 equals R7′ trace for trace at every registered seed. Their registered readouts are R7′'s:
- **Where R7′ was run:** results-r8 and results-neg (OV-long-c, OV-long-e/f/g, OVEND6-c, OVEND10-c, FALSE-c, FALSE1/2/3, EQ). Those readouts carry over unchanged.
- **Where the registered build was B, B′ or B″ and R7′ was never run** (confirm3e, confirm13, confirm13q, confirm_rev5 and confirm_rev6's B‴ cells), R9's readouts are R7′'s, and **those R7′ rows are owed**. They are not run in this round.
- The seed-0 gauge covers seed 0 only. A divergence at another seed would show as a trace difference in the owed rows.

**Registration of the 8 (STEP4, `tools/toy/q34r4_score.py`).**
- Cells: CL, CL-long and CLw-long at δ = 50, T = 2 and T = 0.4, with R9 and R7′ against both of today's Realtime arms. Every row keeps its registered receiver (builds RH with H = 0; the arms R0e with H = ∞).
- Also CL-long at T = 2 with D̂ bias 0.02 (FALSE50) and 0.108 (FALSE2), R9 against R7′.
- Seeds 0–2, the registered seeds of these B rows. Their R7′ readouts were seen before (results-neg RT50 for CL-long), so **only the R9 rows are new.**
- 66 runs.
- **Readouts:** the outage cells' registered ones (confirm3e: whole-run delivered, on time within 0.4 s, recovery), plus ΔU_N against the no-queue arm.

**Predictions (R9).**

| cell | delivered | on time (0.4 s) | recovery | ΔU_N vs arm |
|---|---|---|---|---|
| CL-long, T = 2 | [0.925, 0.945] (R7′ 0.999) | [0.86, 0.94] (R7′ 0.638) | [0, 1.5] s (R7′ 5.9) | [−15, −5] (R7′ ≈ −88) |
| CL-long, T = 0.4 | [0.930, 0.942] (R7′ 0.9415) | equal to delivered within 0.003 | 0 | [−14, −9] |
| CL, T = 2 / 0.4 | the same direction as CL-long | higher than R7′ at T = 2 | shorter than R7′ at T = 2 | larger magnitude than CL-long (the run is half as long, so the outage's share doubles) |
| CLw-long, T = 2 | lower than R7′ | higher than R7′ | shorter than R7′ | the same direction |
| CLw-long, T = 0.4 | not run (no divergence) | | | |

- **The biased rows (FALSE50, FALSE2):** R9's biased and unbiased rows differ by less than R7′'s do, since R9 sheds the backlog with or without the false reading. Predicted |Δdelivered| ≤ 0.02, against R7′'s −0.036 to −0.073 at b = 0.108.
- **Words against the old design** on the registered readouts:
  - at T = 2: delivered better or equal, on time within 0.07 of the arm's 0.925 (sign not predicted), recovery worse than the arm's 0;
  - at T = 0.4: delivered and on time better (≥ 0.925), recovery equal.
- **Falsifiers:**
  - R9 equal to R7′ in any of the 8;
  - any number outside its band (reported);
  - a biased-minus-unbiased difference for R9 larger than R7′'s.

#### 15.17.7 Result of STEP4 (post-data; `results-q34.md` STEP4; registration 799be9ea unchanged)

**Seeds 0–2, each row with its registered receiver.** Readouts are confirm3e's outage-cell set; ΔU_N is against the no-queue arm.

| cell, T | row | delivered | on time (0.4 s) | recovery (s) | ΔU_N |
|---|---|---|---|---|---|
| CL-long, 2 | R7′ | 0.999 | 0.632–0.644 | 5.8–6.0 | −86 to −90 |
| CL-long, 2 | **R9** | 0.931–0.934 | 0.920–0.922 | 0.30 | **−7.6 to −7.7** |
| CL-long, 0.4 | R7′ | 0.941–0.942 | the same | 0 | −10.7 to −11.0 |
| CL-long, 0.4 | **R9** | 0.938–0.939 | the same | **0.90** | −8.4 to −8.8 |
| CL, 2 | R7′ | 0.998 | 0.26–0.29 | none in the run | −153 to −155 |
| CL, 2 | **R9** | 0.861–0.868 | 0.840–0.843 | 0.30 | −18.7 to −18.8 |
| CL, 0.4 | R7′ | 0.882–0.884 | the same | 0 | −25.0 to −25.3 |
| CL, 0.4 | **R9** | 0.876–0.878 | the same | **0.90** | −20.3 to −20.9 |
| CLw-long, 2 | R7′ | 0.948 | 0.713 | 2.80 | −40.3 to −40.4 |
| CLw-long, 2 | **R9** | 0.889 | 0.817 | 0.80 | −13.3 to −13.6 |
| CLw-long, 0.4 | R7′ = R9 | 0.867–0.868 | the same | 0 | −2.6 to −2.9 |
| arms (no-queue = engine-queue) | rt / rteq | CL 0.850, CL-long 0.925, CLw-long 0.850 | the same | 0 | |

**Against the registration.**
- **Held:**
  - CL-long at T = 2, on all four numbers.
  - CL-long at T = 0.4, on delivered and on time.
  - Every direction in CL and CLw-long.
  - R9 departs from R7′ in all 8 configurations.
  - CLw-long at T = 0.4 (run, though not registered for a run) is R9 = R7′, as the gauge-first pass predicted.
- **Missed: recovery at T = 0.4 in both CL and CL-long.**
  - Predicted 0. Measured 0.90 s.
  - R9's onset at 4.32–4.34 s sheds 570–600 more heads than R7′, and that opens a dip in the post-outage on-time windows.
  - R9 trades recovery (0 → 0.9 s) and 0.3 % of delivered for ΔU_N +2.3 (CL-long).
- **ΔU_N out of band (above) at CL-long, T = 0.4:** −8.4 to −8.8 against [−14, −9].
- **Biased rows.**
  - R9's biased-minus-unbiased delivered is −0.0001 to −0.0002 at b = 0.02 and −0.0008 to −0.0009 at b = 0.108, within the predicted |Δ| ≤ 0.02. R7′'s is 0 at b = 0.02 and −0.057 at b = 0.108.
  - So at b = 0.108 a false reading no longer changes R9's outcome.
  - At b = 0.02 R9's difference is larger than R7′'s exact 0, by 2·10⁻⁴. **The registered falsifier fires there, by that margin.**
- **Words against the old design on the registered readouts:**
  - **T = 2:** delivered is better in all three cells; on time is within 0.07 (−0.004 CL-long, −0.009 CL, −0.033 CLw-long); recovery is worse (0.3–0.8 s against 0).
  - **T = 0.4:** delivered and on time are better in CL and CL-long; recovery is worse (0.9 s against 0), a miss against the registered "equal".
- **The run's warnings** are empty post-drain windows in CL's 10 s run. They feed only the steady-offset readout, which STEP4 does not use.

**What step 4 says.**
- In the 66 configurations where the gauge-first pass found no departure, R9 is R7′.
- In the 8 high-price outage drains, R9 recovers most of the drain loss under U_N (−88 → −7.7 in CL-long, T = 2). It gives on time within 1 point of the old design and recovery within 0.3 s.
- It still does not tie the old design under U_N, for the reasons in 15.17.4a: the Kelly remainder and the evidence lag.
- At T = 0.4 it costs 0.9 s of recovery, which the old laws did not pay.
- **Still owed:** the R7′ = R9 rows of the cells whose registered build was B, B′ or B″ (15.17.6).

### 15.18 After an independent review of R9: corrections, two derived horizons, and their registration (2026-12-01; derivation and registration, written before any run of seeds 70–72)

#### 15.18.1 Corrections to §15.17 (accepted from the review; the registered text above is unchanged)

1. **R9 does not stand as the candidate law.** It stands only as a toy candidate for the T = 2, high-δ drain.
   - Its H has the provenance "a choice", which is not one of CLAUDE.md's four kinds.
   - The premise given for it ("the backlog ends at the first of clearing or the rates changing") is doubtful. A change of the rates does not end a backlog, and x̂ > 1 prolongs it.
2. **The low-δ gap comes from three choices together:** the harmonic horizon, band c⁺, and the Kelly test a ≥ c⁺/y.
   - The least shedding δ is 0.695 for R9 against 0.067 for the derived bet (band a, horizon t_c, y ≥ 1) at T = 2.
   - At T = 0.4 it is 0.843 against 0.120.
3. **At T = 0.4, R9 regresses on every registered readout.** Delivered goes 0.9412 → 0.9384 and recovery 0 → 0.9 s; only ΔU_N improves.
   - At 4.34 s it sheds 567 units about 100 ms old, inside the 0.4 s bar, that would have drained by 4.8 s.
   - §7.4's literal score is flat across builds at T = 0.4.
4. **"Removes most of the loss" holds only at T = 2 and δ ≥ 20.** The share of the loss removed is 44 / 82 / 88 % at δ = 2 / 20 / 50 at T = 2, and 0 / 11 / 17 % at T = 0.4.
   - The first shed comes at δ 0.6–0.8 at T = 2, and at δ 6–10 at T = 0.4.
5. **The remainder is not the Kelly fraction.** It is about 0.11 s and comes from the young evidence clock through the harmonic. The Kelly fixed point goes as δ^−½, while U_N's threshold is about constant.
   - The link queue (ô of 53–77 ms after the sender's queue empties) is a part that no wait law reaches.
6. **The evidence lag is D̂'s 10-round rule:** 0.166 s at T = 2 and 0.756 s at T = 0.4.
   - Its constant 10 and the flow-limited flag enter the law through t_e, so they belong in its symbol table (added below).
   - With a holding estimator (a windowed max), t_e would be the connection's age.
7. **The ±2 % x̂ test bounded the law by its own elasticity, so it could not fail.** It is replaced by an absolute bound (15.18.2).
   - R9's slope at x̂ → 1⁻ is unbounded: its elasticity is h_e/a.
   - Bind gauges for (t_e − R)⁺ and for max(1, y) are added.
8. **Identity and reporting.**
   - `check_ident_r9.py` never ran R9. The review ran 18 trace-hash matches.
   - Only 7 of the 8 STEP4 configurations ran as R9 changes; CLw-long at T = 0.4 did not diverge.
   - STEP4's CL-long bands were a replication.
   - The headline −88 → −7.7 used unmatched receivers. Matched (RH0), it is −90.2 → −10.8.
   - "False readings are harmless under R9" is shown in one cell only.

#### 15.18.2 Two derived horizons (formula first)

**The bet.** At a dequeue with a backlog, drop the head (age a) or keep it.
- **Keeping it** costs one service slot of delay to every unit sent while the backlog lasts. At constant λ̂ and μ̂ that is t_c = a·x̂/(1 − x̂) (infinite at x̂ ≥ 1).
- **Dropping it** costs the unit: one share of throughput, plus, under the per-unit reading of §15.16.9, its delay charge moved from ln(a + ô) to ln T.
- Unit for unit, as in §2 and §15.16.5:

```text
   gain  =  δ · ∫₀^{H*} P(rates persist ≥ t) · dt / d(t) ,   d(t) = ô + a·(1 − t/t_c)          loss  =  1  +  δ·ln( T/(a + ô) )
```

| symbol | provenance |
|---|---|
| δ, T | declared |
| a, x̂ = λ̂/μ̂, ô, R | measured, as in §3.2 and §17.1 |
| t_c = a·x̂/(1 − x̂)⁺ | derived: deterministic clearing at the measured rates |
| h_e = (t_e − R)⁺ | measured. t_e is the time since D̂ was last +∞. D̂ is finite only after **10** consecutive flow-limited rounds with no pause longer than R (§3.2; Cardwell et al. 2016 for the 10). The 10 and the flow-limited flag enter through t_e |
| P(persist ≥ t) = h_e/(h_e + t) | cited: Gott's scale-free forecast (§2), applied to the measured rates with elapsed age h_e |
| the head term δ·ln(T/(a + ô)) | derived: §15.16.9, under U_N's per-unit charge, where a unit not delivered by T is charged T |

**Two readings of the gain, each with its provenance.**
- **MIN (the rates taken as persisting for their evidenced median):** gain = δ·min(h_e, t_c)·S(b), with S(b) = ln(1 + b/(x̄ô))/b the secant odds over band b. Division-free:

```text
   H_min  =  h_e·a·x̂ / max( a·x̂ ,  h_e·(1 − x̂)⁺ )
```

  - Provenance: Gott's median as the span the rates are evidenced for, which is the same step as §2's t_h = t_ov (Q24), capped by deterministic clearing.
  - This is a reading of the forecast, not a new choice.
- **SUM (the gain summed over Gott's survival), in closed form for band a:**

```text
   gain_sum  =  δ · h_e · [ ln(1 + t_c/h_e)  +  ln(1 + a/ô) ]  /  ( ô + a + a·h_e/t_c )
```

  - Provenance: the expectation of the gain under the cited forecast, with no median step.
  - As h_e → ∞ it reduces to §15.16.5's δ·t_c·ln(1 + a/ô)/a; as h_e → 0 it goes to 0.
  - **It diverges as ln(1/(1 − x̂)) as x̂ → 1⁻** and is +∞ at x̂ ≥ 1. That is §13.2's "the expectation under Gott is ill-posed", here met at the edge. So its join at x̂ = 1 stays a Q24-type decision.
  - It is run only to measure it. Above 1 it sheds every head at once wherever h_e > 0 and T is finite.

**The shed rule and the band.**
- **Band a** (the head's own bet, the derived form): shed iff z = gain − δ·ln(T/(a + ô)) ≥ 1. Built as MIN-a and SUM-a.
- **Band c⁺** (R7′'s band and Kelly cap): w = (c⁺/x̄)/max(1, δ·H_min·S(c⁺, x̄, ô)). Built as MIN-c.
- **SUM with band c⁺ is not built.** At T = ∞ and x̂ ≥ 1 it is ∞/∞. Making it inert would need a rule for the order of the two limits, which no provenance supplies.

**Checks** (`tools/toy/test_r10.py`).
- **H_min = min(h_e, t_c)** on a grid.
- **Inert at T = ∞**, for 20 000 random inputs and every form. Trace for trace, each form, R9 included, equals R7′ at T = ∞ in CL-long (60 000 units). For SUM-a at T = ∞ and x̂ ≥ 1 the bet is ∞ − ∞. The code reads it as no shed, because NaN compares false; that is stated here as the join problem, not claimed as inertness by derivation.
- **No term without evidence.**
- **Absolute continuity bound at x̂ → 1 (MIN forms).** For x̂ within (h_e/(h_e + a), 1) the min horizon is h_e, so |y(1 − ε) − y(1)| ≤ 10⁻¹² and |y(1 + ε) − y(1)| ≤ ε·|y(1)|, at ε = 10⁻³, 10⁻⁶ and 10⁻⁹. The slope is bounded at the edge, unlike R9's.
  - Below that range H_min follows t_c, with x̂-elasticity 1/(1 − x̂). That is the μ̂ sensitivity of every drain term.
- **SUM's log divergence** at x̂ → 1⁻, checked against δ·h_e·ln(1000)/(ô + a).
- **MIN-c's cap is non-increasing in age.**
- **Band a's decision is not monotone in age where h_e binds.** h_e·S(a) falls with a while the head term rises, so a younger head can pass where an older one fails. The code tests only the head (FIFO), so the oldest still goes first, but the decision is not a single age threshold. This is reported as a property of the derived form.
- **Linear in δ** for every form.
- **No path count is read.**

#### 15.18.3 Registration

**Cells.**
- **The drain sweep:** CL-long's drain at δ ∈ {0.02, 0.05, 0.1, 0.2, 0.5, 2, 20, 50}, T = 2 and T = 0.4.
- **OVD (new):** CL-long's link and outage, but the hand-over rate rises from 10 000/s to 13 000/s at 4.5 s (above the link's 12 500/s), to 20 s, at δ = 0.05 and 50, T = 2 and T = 0.4.
  - At T = 2 the overload starts in mid-drain, after about 0.8 s of rate evidence. At T = 0.4 it starts as the short drain ends.
  - This is the cell where R9's change above 1 (t_e for t_ov) can act.
- **Builds:** R7′, R9, MIN-c, MIN-a and SUM-a. The baseline is the no-queue arm, with receivers matched as RH0 (RH, H = 0, on both sides).
- **T = ∞ inertness** is the trace test in 15.18.2, not sweep rows.
- **Seeds 70, 71, 72** (unused). In all: 10 cells × 11 rows × 3 seeds = 330 runs, by `tools/toy/q34v_score.py` in `toyneg:py311`.

**Readouts, every row.**
- The registered outage readouts: whole-run delivered, on time within 0.4 s, recovery. In OVD the recovery readout assumes a constant hand-over rate, so it is reported but not read.
- ΔU_N against the arm.
- **§7.4's literal score:** ΔU = ln(g/g_CTL) − δ·ln(lat_p95/lat_p95,CTL), with g the delivered share and the p95 over delivered units.
- The p95 form with losses charged at T.
- Witness: dequeue expiries, the onset (drain or overload) with y_max, and the bind counts of (t_e − R)⁺ and of max(1, y).

**Predictions.**
- **Least δ at which each form sheds in the drain** (fluid model of §15.15.4 with the measured evidence lag 0.166 s at T = 2 and 0.756 s at T = 0.4; x̂ 0.83–0.95):

| form | T = 2 | T = 0.4 |
|---|---|---|
| R9 | 0.6–0.8 (as measured) | 6–10 (as measured) |
| MIN-c | 0.43 | 1.9 |
| MIN-a | 0.034–0.093 | 0.18–0.38 |
| SUM-a | 0.055–0.155 | 0.22–0.67 |

- **Words per drain row:**
  - "identical to R7′" (every readout equal) below each form's range;
  - "sheds" (dequeue expiries above R7′'s) above it;
  - unregistered inside it.
- **Where a form sheds:**
  - ΔU_N is above R7′'s;
  - at T = 2, delivered is below R7′'s and on time above it;
  - at T = 0.4, recovery is ≥ R7′'s (0).
- **Band a against R9, where both shed:** MIN-a and SUM-a read ΔU_N at least as high as R9's at δ ≥ 20.
  - Band [−12, 0] at δ = 50, T = 2. Per head, MIN-a stops shedding near a ≈ 55 ms at δ = 50, because the head term charges a dropped unit ln T.
- **§7.4 literal score:**
  - at T = 0.4: within ±10 % of R7′'s value for every form that does not shed, and within ±25 % for those that do (flat, per the review);
  - at T = 2: higher than R7′'s wherever a form sheds. Sign against the arm not predicted.
- **OVD:**
  - **R9 and MIN-c** shed earlier in the overload than R7′ (their h_e counts from the drain's rate evidence, not from x̂ crossing 1). They have lower delivered and lower on-time lateness than R7′ at δ = 50; at δ = 0.05 the difference is within 0.01 of delivered.
  - **MIN-a** sheds above 1 once h_e·S(a) exceeds the head term plus 1/δ: at δ = 50 at once, at δ = 0.05 after h_e of several seconds.
  - **SUM-a** sheds every head but the newest from the first overload dequeue with h_e > 0, at both δ. Its delivered is the lowest of all builds, at δ = 0.05 by more than 0.05.
- **Falsifiers:**
  - a form identical to R7′ above its range, or shedding below it;
  - a shedding form with ΔU_N below R7′'s;
  - SUM-a not shedding at overload onset in OVD;
  - the T = ∞ trace test failing.

#### 15.18.4 Result (post-data; `results-q34.md` V; registration db99efdf unchanged)

**Identity.**
- `check_ident_r9.py` against b083f018's toy2.py matched 26 of 26 traces: B″, R7′, R8 and R9 at T = 0.4, 2 and ∞ in CL-long and OV-long, and both Realtime arms in CL-long. So this round changed no earlier build, R9 included.
- The T = ∞ trace test passed for MIN-c, MIN-a, SUM-a and R9 (`test_r10.py`, 12 tests; with `test_r9.py`, 24 pass).

**The drain (receivers RH0; seeds 70–72).** ΔU_N against the no-queue arm, as the mean of the three seeds. "=" means identical to R7′ in every readout.

| δ | T | R7′ | R9 | MIN-c | MIN-a | SUM-a |
|---|---|---|---|---|---|---|
| 0.02 | 2 | +0.042 | = | = | = | = |
| 0.05 | 2 | −0.012 | = | = | = | = |
| 0.1 | 2 | −0.101 | = | = | −0.094 | = |
| 0.2 | 2 | −0.281 | = | = | −0.139 | −0.190 |
| 0.5 | 2 | −0.832 | = | −0.739 | −0.224 | −0.228 |
| 2 | 2 | −3.58 | −2.01 | −1.54 | −0.51 | −0.37 |
| 20 | 2 | −36.3 | −6.28 | −5.34 | −3.69 | −2.81 |
| 50 | 2 | −91.4 | −10.9 | −9.38 | −9.20 | −7.17 |
| 0.02–0.5 | 0.4 | +0.011 … −0.125 | = | = | = | = |
| 2 | 0.4 | −0.550 | = | = | −0.505 | −0.548 (2 of 3 seeds shed) |
| 20 | 0.4 | −5.65 | −5.08 | −4.87 | −4.94 | −5.20 |
| 50 | 0.4 | −14.3 | −11.9 | −11.6 | −12.4 | −13.0 |

**Registered readouts where the forms shed** (seed means).

At T = 2:

| δ | R7′ | MIN-a | SUM-a |
|---|---|---|---|
| 0.5 | 0.999 / 0.637 / 5.9 s | 0.940 / 0.865 / 1.2 s | 0.943 / 0.889 / 0.9 s |
| 2 | — | 0.930 / 0.892 / 0.7 s | 0.928 / 0.908 / 0.4 s |

(delivered / on time / recovery)

At T = 0.4 and δ ≥ 20, every shedding form has:
- delivered 0.935–0.941, against R7′'s 0.938–0.942;
- recovery 0.9–1.0 s, against R7′'s 0.

**§7.4's literal score** (ln g − δ·ln p95 over delivered units, build minus arm):
- **T = 0.4:** flat. Every form is within 0.1 of R7′ at every δ; for example −173.9 against −173.8 at δ = 50.
- **T = 2:** below R7′ wherever a form sheds at δ ≤ 0.5 (e.g. MIN-a −0.475 against −0.471 at δ = 0.1; −2.73 against −2.67 at δ = 0.5). Above it from δ = 2 (SUM-a −3.8 against −10.9; at δ = 50, −27 to −61 against −274).
- **The p95 form with losses at T** reads as before: it is driven by the arm's 7.5 % loss.

**OVD (overload from 4.5 s at 13 000/s).**

| δ | T | R7′ | R9 | MIN-c | MIN-a | SUM-a |
|---|---|---|---|---|---|---|
| 0.05 | 2 | 0.961 / 0.081 / −0.039 | 0.955 / 0.081 / −0.044 | as R9 | 0.885 / 0.321 / −0.084 | 0.888 / 0.820 / **−0.007** |
| 0.05 | 0.4 | 0.895 / = / −0.032 | 0.895 / −0.031 | as R9 | 0.889 / −0.006 | 0.891 / **+0.004** |
| 50 | 2 | 0.887 / 0.813 / −8.05 | 0.888 / 0.878 / +1.13 | 0.887 / 0.878 / +0.42 | 0.885 / 0.865 / +2.54 | 0.884 / 0.872 / **+4.93** |
| 50 | 0.4 | 0.891 / = / +2.21 | +3.31 | +3.38 | +3.23 | +3.18 |

(delivered / on time / ΔU_N; the arm delivers 0.888)

- In OVD at δ = 0.05, T = 2, R7′ is on time for only 8 % of units: its 2 s lifetime holds the overload queue at about 2 s.

**Against the registration.**
- **Least shedding δ, T = 2: held for every form.**
  - R9 between 0.5 and 2; MIN-c at 0.5; MIN-a at 0.1; SUM-a at 0.2.
  - Each form is identical to R7′ below its range.
- **Least shedding δ, T = 0.4: missed for three forms** (the fluid model's T = 0.4 drain, with its 0.756 s evidence lag, still runs too early):
  - MIN-a does not shed at 0.5 (predicted from 0.18–0.38);
  - MIN-c does not shed at 2 (predicted 1.9, marginal);
  - SUM-a sheds at δ = 2 on 2 of 3 seeds.
- **Held:** "a shedding form reads ΔU_N above R7′'s", at every δ and T.
- **Held:** at T = 2, delivered falls and on time rises; at T = 0.4, recovery is ≥ 0.
- **"Band a at least as high as R9 at δ ≥ 20":** held at T = 2, with MIN-a and SUM-a inside the [−12, 0] band at δ = 50. **Missed at T = 0.4:** SUM-a at δ = 20 and 50, and MIN-a at δ = 50, read below R9.
- **§7.4 literal score:** held flat at T = 0.4. **Missed at T = 2 for δ ≤ 0.5:** shedding lowers the literal score there (registered "higher wherever a form sheds"). It is higher from δ = 2.
- **OVD:**
  - R9 and MIN-c shed earlier than R7′ (more dequeue expiries at δ = 0.05, T = 2: 11 000 against 9 400), with delivered within 0.01 at δ = 0.05. **Held.**
  - "Lower delivered at δ = 50" **missed**: R9 0.888 against R7′ 0.887.
  - SUM-a sheds from the overload's start. **Held.** Its delivered 0.888 is 0.073 below R7′ (registered "> 0.05", held), but MIN-a's 0.885 is lower still (registered "the lowest", missed).
  - In OVD, every derived form beats R7′ on ΔU_N at δ = 50. At δ = 0.05, T = 2, SUM-a is at −0.007, against R7′'s −0.039.
- **T = ∞ trace test: held.**

**What it says.**
1. **The derived band-a forms (the head's own bet) recover the most at T = 2.**
   - At δ = 2, MIN-a and SUM-a remove 86–90 % of R7′'s loss (R9 44 %).
   - At δ = 20, they remove 90–92 % (R9 83 %).
   - Their first shed is at δ ≈ 0.1–0.2, against U_N's break-even of 0.042.
   - None ties the old design at δ ≥ 2. The residue at δ = 50 (−7 to −9) is the link queue and the last ~50 ms the head term keeps.
2. **At T = 0.4 no form helps much.**
   - At δ ≥ 20 every shedding form costs 0.9–1.0 s of recovery and 0.1–0.6 % of delivered.
   - It gains 0.5–0.8 on ΔU_N at δ = 20 and 1.3–2.7 at δ = 50, and §7.4's literal score is flat.
   - The short drain is mostly over before D̂'s 10-round evidence arrives.
3. **§7.4's literal score and U_N disagree at low δ on whether shedding pays** (T = 2, δ ≤ 0.5). They agree from δ = 2.
4. **SUM-a, run only to measure it, sheds the whole overload backlog at any δ** (its log divergence). In OVD at δ = 0.05 that is the best ΔU_N but costs 0.07 of delivered. That is the Q24-type join question in numbers.
5. **No form is proposed as the law here.**
   - MIN-a has the cleanest provenance (a cited median, deterministic clearing, the U_N head term) and a bounded slope at x̂ = 1. But its age test is not monotone where h_e binds.
   - SUM-a is not usable above x̂ = 1 as written.

### 15.19 How much any wait law could still gain in the drain, and when to stop law rounds (2026-12-01; registered before the oracle cells run; no law rounds after this)

**Why this section.** On the roadmap (28c23db3), candidate rounds on the drain law are paused. Before any further round, this section sets the same stopping logic used for BBR:
1. bound what any wait law could do;
2. split the remaining gap into the estimator's part and the law's part;
3. stop when the headroom is inside the seed spread, or when the cause lies in the estimator.

#### 15.19.1 The oracle bound

**CUT(a\*).** R7′ plus one oracle cut at the outage's end (t = 3.5 s): every queued unit handed over before 3.5 − a\* is expired at once.
- **Why it bounds every FIFO head-drop wait law in this drain.** Under any per-unit score that charges a unit's delay to the units behind it (U_N, the §2 trade), shedding a given set of units earlier never makes any unit later. And among sets of equal size, the oldest units are the right ones to shed.
  - So for each number of shed units, the best a wait law could do is to shed the oldest of them at the first instant it knows the drain exists, which is the outage's end.
  - Scanning a\* scans that number.
- **Grid:** a\* ∈ {0, 0.05, 0.1, 0.2, 0.4, 0.8} s at T = 2, and {0, 0.05, 0.1, 0.2} s at T = 0.4. a\* = 0 sheds the whole queued outage backlog, the old design's choice.
- **The bound per score** is the best seed-mean over the oracle rows: every CUT row, plus the LAG0 rows of 15.19.2.
- **What it does not bound:**
  - The link queue. The units already in the link buffer at the outage's end (ô 53–77 ms, §15.18.1 item 5) are out of any wait law's reach, and are in every row.
  - Non-FIFO service, which §13.2 refused.

#### 15.19.2 The estimator's part against the law's part

**LAG0.** MIN-a and SUM-a are handed the true x̂ = 0.83 from the outage's end, while D̂ has no evidence yet. This is the measured drain mean of §15.15.4. So their evidence clock starts at 3.5 s instead of after D̂'s 10 flow-limited rounds (0.166 s at T = 2, 0.756 s at T = 0.4).
- The gap between a law row (MIN-a or SUM-a at T = 2; R7′ at T = 0.4) and the oracle bound splits as:
  - **estimator:** LAG0 minus the law;
  - **law:** the bound minus LAG0.
- The share LAG0 recovers is printed per score.

#### 15.19.3 The stopping rule (registered)

**Stop law rounds on this drain** when, on ΔU_N and on §7.4's literal score alike, either:
- (a) the headroom (bound minus the best law row) is inside the law row's seed spread (max − min over the three seeds); or
- (b) at least half of the headroom is recovered by LAG0. The cause then lies in the estimator's evidence lag, and the next round belongs to D̂ (roadmap), not to the wait law.

Only if neither holds on either score is another law round justified. It then needs a stated reason why its family can reach the bound.

#### 15.19.4 Registration

**Cells.**
- CL-long's drain at δ ∈ {0.5, 2, 20, 50}, T = 2 and T = 0.4, receivers RH0 on both sides.
- Rows: R7′, MIN-a, SUM-a (the law references, re-run on these seeds); MIN-a LAG0 and SUM-a LAG0; the CUT rows; the no-queue arm.
- Seeds **80, 81, 82** (unused). 4 δ × 21 rows × 3 seeds = 252 runs, by `tools/toy/q34o_score.py` in `toyneg:py311`.
- **Readouts:** delivered, on time within 0.4 s, recovery, ΔU_N and §7.4's literal score, every row.
- **The oracle fields are inert by default.** With them at their defaults (`oracle_cut_age` = ∞, `oracle_cut_t` = ∞, `oracle_x` = 0), every build's trace equals 15c073f9's (`check_ident_r9.py`, run before the oracle rows are read).

**Predictions.**

| cell | best ΔU_N of any CUT | at a\* |
|---|---|---|
| δ = 50, T = 2 | [−6, −1] | ≤ 0.05 |
| δ = 20, T = 2 | [−3, 0] | ≤ 0.1 |
| δ = 2, T = 2 | [−0.4, +0.05] | ≤ 0.2 |
| δ = 0.5, T = 2 | [−0.25, +0.05] | |
| δ = 50, T = 0.4 | [−10, −4] | 0 |
| δ = 20, T = 0.4 | [−4, −1.5] | 0 |

- **Headroom above the best law row on ΔU_N:**
  - at T = 2 and δ ≥ 20, 2–6 (outside the seed spread);
  - at T = 0.4 and δ ≥ 20, 2–8 above R7′.
- **LAG0's share of that headroom:** at T = 0.4 at least 0.5 (the 0.756 s lag is most of the drain); at T = 2 below 0.5.
- **§7.4's literal score:** the best CUT is above every law row at T = 2 for δ ≥ 2. At T = 0.4 the headroom on it is within ±5 % of the law's value (it is flat).
- **Predicted outcome of the stopping rule:**
  - at T = 0.4: rule (b) holds, so the cause is the estimator;
  - at T = 2: neither rule holds at δ ≥ 20, where a law round could still gain, at δ ≤ 2 rule (a) holds.
  - Each rule is applied as written to the measured table, whatever this prediction says.

#### 15.19.5 Result (post-data; `results-q34.md` O; registration 29b16805 unchanged)

**Identity.** With the oracle fields at their defaults, `check_ident_r9.py` matched 26 of 26 traces against 15c073f9.

**ΔU_N against the no-queue arm** (seed means; seeds 80–82; receivers RH0):

| δ | T | R7′ | best law (MIN-a / SUM-a) | best CUT (a\* = 0) | LAG0 (MIN-a = SUM-a) | headroom over the best law | law spread | LAG0's share |
|---|---|---|---|---|---|---|---|---|
| 0.5 | 2 | −0.84 | −0.228 | −0.090 | **−0.036** | +0.19 | 0.016 | 1.00 |
| 2 | 2 | −3.63 | −0.363 | −0.399 | **−0.136** | +0.23 | 0.028 | 1.00 |
| 20 | 2 | −37.0 | −2.93 | −4.11 | **−1.36** | +1.56 | 0.32 | 1.00 |
| 50 | 2 | −92.3 | −7.47 | −9.81 | **−3.42** | +4.05 | 1.32 | 1.00 |
| 0.5 | 0.4 | −0.122 | = R7′ | −0.008 | **−0.005** | +0.12 | 0.007 | 1.00 |
| 2 | 0.4 | −0.546 | (R7′) | −0.039 | **−0.020** | +0.53 | 0.018 | 1.00 |
| 20 | 0.4 | −5.63 | (R7′) | −0.39 | **−0.18** | +5.45 | 0.17 | 1.00 |
| 50 | 0.4 | −14.05 | (R7′) | −0.76 | **−0.36** | +13.7 | 0.49 | 1.00 |

**§7.4's literal score** has the same shape:
- LAG0 is the best row in every cell (−0.002 to −10 against the arm).
- At δ = 50, the law row is −53 (T = 2) and R7′ is −174 (T = 0.4).

**Registered readouts.**
- **LAG0:** delivered 0.922–0.924 (below the arm's 0.925: it sheds about 1 300 units more than the outage's backlog), on time 0.918–0.924, recovery 0.1–0.2 s.
- **CUT0:** delivered 0.925–0.929, on time 0.925, recovery 0.
- On delivered, CUT0.8 at T = 2 is the best row (0.969).
- At T = 0.4 no oracle row beats R7′ on delivered or recovery: the headroom there is −0.006 and 0, inside the spread.

**Against the registration.**
- **A premise failed: one cut at the outage's end does not bound every wait law.**
  - The LAG0 rows beat every CUT row on ΔU_N and on §7.4 in all 8 cells.
  - After the cut, the units handed over during the drain still queue behind the link buffer and the resends. A law that keeps shedding through the drain gains more than one early cut.
  - So the measured bound is LAG0's, and the "LAG0 share" column reads 1.00 by construction. Whether a law could do better than LAG0 is not bounded here.
- **Best-CUT bands:** missed at T = 2 for δ = 20 and 50 (−4.1 and −9.8, below the bands) and at T = 0.4 (−0.39 and −0.76, far above the bands). Held at δ = 0.5 and 2.
- **Headroom:**
  - T = 2, δ ≥ 20: 1.6 and 4.1, against 2–6 registered; δ = 20 below the band. Outside the spread, as predicted.
  - T = 0.4: 5.4 and 13.7, against 2–8; δ = 50 above.
- **LAG0's share:** held at T = 0.4 (≥ 0.5). Missed at T = 2 (predicted below 0.5, measured 1.00).
- **§7.4:** the best CUT is not above the law rows at T = 2 (missed). At T = 0.4 the headroom is far outside ±5 % (missed): LAG0 removes nearly all of R7′'s −174.

**The stopping rule, applied as registered.**
- On ΔU_N and on §7.4 alike, in every cell, rule (b) holds: LAG0 recovers all of the measured headroom. Rule (a) does not hold on either score in any cell.
- **So law rounds on this drain stop, and the cause lies in the estimator.**
  - With the drain's rates evidenced from the outage's end instead of after D̂'s 10 flow-limited rounds (0.166 s at T = 2, 0.756 s at T = 0.4), the derived band-a laws come to −0.02 to −0.36 of the old design at T = 0.4, and to −1.4 / −3.4 at T = 2, δ = 20 / 50.
  - The next round belongs to the estimator: how soon D̂, or another drain-rate reading, can evidence a drain after an outage, with its own provenance and a false-reading cost. It is not a wait-law round.
- **Limits of this result.**
  - LAG0 is an oracle handed the drain mean x̂ = 0.83 measured in §15.15.4. A real estimator gets it later and with noise.
  - The bound above LAG0 is not measured.
  - LAG0 also sheds about 1 300 more units than the outage backlog, which shows in delivered (0.922 against the arm's 0.925).
