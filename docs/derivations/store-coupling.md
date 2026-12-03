# store-coupling: why a two-path store holds more than Σ λᵢ·R̂ᵢ (formula first, 2026-12-02)

Follows `store-holding-time.md`, which found that the cap fed the queue-free loop top lands c8 at only 0.80 of its knee. Nodes: `store-fix-holding-time`, ledger F01; placement K05 and K06.
Base: github/main `b748a3a1`. Docs and host Python only: no cargo, no VM, no engine change. Every number below is *post hoc*, read off stored rows. Scripts and outputs are in `store-coupling/` (§7).

## R1. Corrections after review (2026-12-02; supersede the text they name)

**What stands:**
- The diagnosis is that c8's excess store is a standing queue on the fast leg.
- The slow leg's share follows the placement softmax.
- Both hold **on the gate-off machine** (§R1.4), with the corrections below.

**What does not stand as first written:**
- the root-cause sentence;
- Option B's "the store then needs only Σλᵢ·R̂ᵢ";
- §4's T sweep.

### R1.1 Two dishonest inputs, not one

**Placement reads two inputs in its load term.** It reads (Iᵢ/Wᵢ)·sᵢ (`path.rs:441–445`), and both the count and the window are dishonest.
- **The count Iᵢ.** On the fast leg, `in_flight` reads 0.24–0.31 of the sent-unacked count `sout=` at W 160–512.
  - Checked here on s42 r1: P80 48 against 153; G320 82 against 286; G512 99 against 420.
  - This is the first c8 reading of ledger **E15** (`inflight-count.md` §9, branch `inflight-diag`).
- **The window Wᵢ** (R1.2).

**§0's counterfactual was wrong.** It paired an honest window with that dishonest count, so its "0.03–0.40 with no fast-leg queue" is withdrawn.

**The review's fluid model.** It is a *model*, not measured here:
- with an honest window alone, the fast leg's loop is ≈ 24.6 ms and W ≈ 306;
- with both inputs honest, it is ≈ 20.2 ms and W ≈ 263;
- even then about 13 ms of fast-leg queue remains at full link shares, and the cap is ≈ 411.

**The base law does not suffice with honest inputs.** The claim "the store then needs only Σλᵢ·R̂ᵢ (272.8 → the 0.95 point)" is withdrawn.

**What fixing the count alone does.** The `inflight-fix` branch changes the term only. It moves the open-loop slow share at G320 from 0.077 to 0.089–0.285 (review reading).

### R1.2 Which window

**Where the window comes from.** With `RWM_COPA_FEED=0` the writer is the window-ack arm:
- `Scheduler::ack` (`scheduler/mod.rs:369`) → `on_ack` → `record_delivery` → `Copa::update_cwnd` (`copa.rs:1263`) → `clamp_cwnd_with_anchor` (`path.rs:1092–1096`).
- `copa_feed_attribute` never runs: `ANCHOR sent=0 gen=0` on every row.
- §1.4 had cited `path.rs` `update_cwnd`; that was imprecise.

**Its size:**
- **At the knee:** Σ cwnd reads 2 400–3 200 (`queueterm.out`), about 2.5 × the anchor floor.
- **Pinned rows:** the fast leg's cwnd sits at `MAX_CWND` = 10 000 (`path.rs:116`) on 75–90 % of late ticks.
  - That is **a clamp with no bind gauge**, a defect finding under MD18.

**"T alone splits the load" overstates.**
- With the logged per-path window, the share law gives 0.142–0.148 against a measured 0.148 (review reading).
- With the term dropped it gives 0.184–0.218.
- The queue term as read is small but not zero. Its lower-bound column in §2.2 is the better fit.

### R1.3 Prior art, and what is new

**Prior art:**
- `store-law.md` R3.3 (lines 1102–1117) already found the fast-leg queue at c8.
- Paper §5.7, "Fixed point, c8" (`docs/fec-arq-model.md`:2327), describes placement building the fast leg's queue and the price reading it back.
- Ledger K05 and E15, `sender-queue-law.md` §1.2–1.3 and §2.7, and `inflight-count.md` §9 cover the inputs.

**New here:**
- the quantified share fit over W 32–512;
- the per-leg Little split;
- the code refutation of R3.3's ½: placement has no forward-delay input.

**K05's recorded fix belongs in §6's option list.** It is I/W → B/β under the hand-off gate (`ledger-wave/K.md` item 4, `sender-queue-law.md` §2.7).

**K06 conflicts with (d2).**
- K06's ledger reading is that T = 0.15 is 2–4× too hot on a queue-free ref.
- Lowering T *raises* (d2)'s cap: 573.0 at T 0.0375 (`coupling.out`).
- So fixing K06 as recorded and shipping (d2) pull the store in opposite directions.

### R1.4 Scope: the gate-off machine

On the hand-off gate rows (69b k, arm G) the slow-leg share is 0.164. The softmax predicts 0.007–0.009 there (review reading).
- **The gate's admission splits the load, not the softmax.**
- (d2) at 458.7 would bind below the gate's operating point.

**All results in this doc are for the gate-off machine** (s56, s60a, s54b: the shipped placement with no hand-off gate).

### R1.5 §4 withdrawn

The T sweep of §4 is **withdrawn**, for these reasons:
- **Closure B is inconsistent.** It holds the loaded gap fixed while the queue it measures moves.
- **The consistent closure** gives W₉₈ ≈ 466–490 at T 0.075 and 310–326 at T 0.30. So T 0.075 sits on the refutation line.
- **No witness.** No `[GATES]` line witnesses `RWM_PLACE_T`, and `resolve_place_temperature` falls back silently on a bad value.
- **No design.** The sweep had no control, no statistics and no void rule.

**The decider is the simulator experiment `sim-c8-honest-inputs`:** honest count and honest window, separately and together, against the store map.

### R1.6 Shapes

- **(d2) is not monotone in T.** §1.4's "non-decreasing in T·ln(λ_max/λᵢ)" was wrong (`coupling.out`, "NOT MONOTONE").
  - The cap falls from 573.0 (T 0.0375) through 458.7 (0.15) to the base law at T = 0.660, where h₁ = R̂₁/R̂₀.
  - It then rises: 309.5 at T 1.0.
- **0.986 does not discriminate.**
  - (d1) and (d2) differ by 1.7 % at c8.
  - (d2)'s own sensitivity spans 390–537 (§2.3).
  - The landing is not evidence for the mechanism. The share fit is.
- **Per-leg Little is true by construction.** Σλᵢsᵢ + residual = W is an identity on a binding store, so it proves nothing on its own.
  - The independent support is that `sout=` per leg matches λᵢ·ŵᵢ: G320 fast leg 286 against 9 782 × 24.7 ms = 242, plus that leg's holes.
- **N = 3: one thin slow leg sets every leg's queue** (`coupling.out`). With legs of 100 / 100 / x Mbit/s at 16 / 16 / 50 ms:

  | thin leg | its share of λ | base cap | (d2) cap | τ on both fat legs |
  |---|---|---|---|---|
  | 2 Mbit/s | 1 % | 346 | 493 (+42 %) | 23.0 ms |
  | 5 Mbit/s | 2.4 % | 362 | 579 (+60 %) | 26.3 ms |
  | 0.05 Mbit/s | — | 336 | 336 (vanishes) | — |

  - The sentence "fund every leg's link share" lets a leg carrying 1 % of the rate queue every other leg.
  - That is a shape defect of (d2), not only an input problem.

## 0. Result

*(as first written; §R1 corrects the struck parts)*

**The c8 excess is placement's spill queue, not a store mechanism.**
- The placement softmax (`place.rs` `place_costs`, T = 0.15) divides each leg's delay cost by the fast leg's own SRTT. The slow leg is therefore fed only once the fast leg carries a standing queue.
- The store has to fund that queue. Read from the rows at c8's 0.95 point, the fast leg's loop is 26 ms against its 16 ms top.
- From the logged inputs, the placement law predicts the measured slow-leg share at every stored arm up to the flat edge: 0.001 → 0.13 over W 32 → 512.
  - pred / meas is 0.73–1.14 with the queue term dropped, and 0.76–1.21 with it at its lower bound (`queueterm.out`, §2.2).
- ~~**The queue exists because placement's window input is dishonest** (K05 DISHONEST-INPUT).~~ *(R1.1, R1.2)* The load term (Iᵢ/Wᵢ)·sᵢ has **two** dishonest inputs:
  - the count (E15: `in_flight` ≈ 0.24–0.31 of `sout=`);
  - the window (Copa's window-ack cwnd: Σ 2 400–3 200 at the knee, the fast leg at `MAX_CWND` on pinned rows).
  - ~~T alone sets the split~~: the term is small, not zero.
  - ~~Counterfactual: 0.03–0.40 at W 160–320, with no fast-leg queue~~: that paired an honest window with the dishonest count. The review's fluid model still leaves ≈ 13 ms of fast-leg queue with both inputs honest (R1.1).
- The other candidates fail:
  - **(a) in-order hold:** the gate releases per seq, and the rows refute it.
  - **(b) repair holes** and **(c) split jitter** add 17–37 and 18 seqs against a gap of 61–141 to the band.
  - **(d1) forward-arrival equalisation** (`store-law.md` R3.3): placement has no forward-delay input. Its inferred forward gap is still 6 ms where the slow leg is fed (§2.2).

**The term, from placement's own law** (§1.4). It is symmetric over paths and has no path-count branch:

```text
   hᵢ  = 1 + 2T · ln( λ_max / λᵢ )                         (ε = r = 0; full form in §1.4)
   τ   = maxⱼ R̂ⱼ / hⱼ
   cap = clamp( (1 + q(δ)) · τ · Σᵢ λᵢ·hᵢ ,  floor ,  N·pool )
```

**No form lands c8 inside its 0.95–0.98 band** (W 334–414). The candidates fed the oracle tops (`coupling.out`):

| form | c2 (N = 1) | c3 (N = 1) | **c8 (N = 2)** | c1d (N = 2, symmetric) |
|---|---|---|---|---|
| base Σλᵢ·R̂ᵢ | 167.9 (0.950) | 104.9 (0.937) | 272.8 (0.910) | 419.6 (0.863) |
| (a) in-order hold | unchanged | unchanged | 629.5 (0.996, 1.52 × W₉₈) | unchanged |
| (b) repair holes | **176.6 (0.971), moves** | **115.1 (0.976), moves** | 290–310 (0.92–0.94) | 420.5 |
| (c) split jitter | unchanged | unchanged | 291.1 (0.923) | **450.0, moves** |
| (d1) forward equalisation | unchanged | unchanged | 451.2 (0.985, 1.09 × W₉₈) | unchanged |
| **(d2) placement softmax** | **unchanged** | **unchanged** | **458.7 (0.986, 1.11 × W₉₈)** | **unchanged** |

- **(d2) is the only form whose mechanism the rows confirm.** It leaves every one-path cell and the symmetric two-path cell unchanged.
  - It lands c8 at the band's top edge: 0.986 against 0.98, +45 seqs (≈ +4.7 ms on the fast leg) over W₉₈.
  - That is within the map's resolution. W₉₈ is interpolated between 0.976 at W 384 and 0.993 at W 512, and c8's d80 is 2 % (`store-law.md` R3.2).
  - Strictly it is outside the band. A point inside it would need a slow-leg share target of 45–70 % of its link, a constant with no provenance.
- **(d1) lands within 2 % of (d2) at c8 by coincidence.** T = 0.15 meets a 5 : 1 rate ratio there.
  - The landing does not discriminate (R1.6). The code refutes (d1).
  - ~~A registered T sweep separates them~~: withdrawn (R1.5). The decider is `sim-c8-honest-inputs`.
- **c1s and c1d stay receiver-bound** (not this round). No form above moves them toward their 0.95 points.

**Verdict:** derived but not shippable as it stands, for two reasons.
- **K05 and K06 come with it.** It imports placement's underived T (K06) and the ½ + ε base (K05) into the store law.
  - It holds only while placement's load term stays as read, with its count (E15) and its window both dishonest.
  - It conflicts with K06's recorded direction (R1.3).
- **It has a shape defect at N ≥ 3** (R1.6).
- **It is scoped to the gate-off machine** (R1.4).
- **An owner ruling is open** (§6).

## 1. The candidates, formula first

**Common ground:**
- One sentence frames every candidate: *the store holds each path's source seqs for as long as one of them stays outstanding at the gate.*
- Little's law gives the gate's occupancy as Σᵢ λᵢ·Tᵢ, where Tᵢ is the mean gate time of a seq placed on leg i.
- Each candidate is a claim about Tᵢ − R̂ᵢ.
- **Units:** λ in source seqs/s and T in s, so every X is in source seqs, the store's unit. The cap is (1 + q(δ))·X.
- **Symbols every candidate shares:**

  | symbol | provenance |
  |---|---|
  | λᵢ | the leg's honest link source rate. Open: E04 (`store-holding-time.md` §2.3). The tests use the oracle L/1.032 |
  | R̂ᵢ | the top of the leg's queue-free loop. Open: `store-holding-time.md` §2.1. The tests use the oracle 2(D + J) |
  | q(δ) | cited: RFC 8289 §3.2, `codel_setpoint_q` (unchanged) |

### 1.1 (a) In-order hold: a fast-path seq waits for earlier slow-path seqs

```text
   X_a = Σᵢ λᵢ · maxⱼ R̂ⱼ          (cross term Σᵢ λᵢ·(maxⱼ R̂ⱼ − R̂ᵢ))
```

**Shape:**
- At N = 1 the max is the leg's own R̂, so X_a = λR̂.
- Order 1 in N.
- No δ.
- Monotone in every R̂.

**Provenance and the code:**
- The *retained memory* is pruned only at the cumulative ack, and that part does hold in order (`sack.rs` `store_gate_released`: "`S` is pruned only as a prefix").
- The *gate* the cap bounds releases per seq: outstanding = retained − `store_released_for_gate` = retained − max(per-seq SACK marks, received-above count) (`sack.rs:387`).
- **A seq delivered on the fast leg leaves the gate count at its own echo.** It does not wait for the frontier.
- So the mechanism is absent from the quantity the cap bounds.

**Rows** (`legs.out`):
- If (a) held at s60a G320, the fast leg alone would hold 9 782 × 47 ms ≈ 460 > W = 320.
- Measured, the fast leg holds λ₀·s₀ = 9 782 × 26 ms = 254. Its own loop closes Little, with a residual of 27.

### 1.2 (b) Repair holes: lost seqs stay at the gate for a repair loop

```text
   X_b = Σᵢ λᵢ · ( R̂ᵢ + pᵢ · T_rep,i ),   T_rep,i ∈ [ 2R̂ᵢ , 2·maxⱼ R̂ⱼ ]
```

**Provenance:**
- pᵢ is the per-datagram loss measured on the harness (`tools/l1/lib.sh` calibration):
  - c2 2.60 %;
  - c8 2.70 % on the fast leg and 4.07 % on the slow one;
  - c3 4.86 %;
  - c1 0.10 %.
- T_rep is a lower and upper bracket: one detection loop plus one resend loop, on the own leg or on the slowest.
- The 20-gap window (`MAX_NACK_GAPS`, `store-law.md` §3.4, `full-store-holes.md` §1) lengthens a hole's life only once the cross-path gaps above the frontier exceed 20. The share of gap reports cut at 20 rises through the band: LATE `[SLAWC] gaptrunc_frac` reads 0.06 at G320, 0.16 at G384, 0.35 at G512 and 0.94 at G1280 (`queueterm.out`).

**Shape:**
- At N = 1 it is λ(R̂ + p·T_rep), which is **not** the one-path law.
- It is an N = 1 term, so it moves c2 and c3 (+8.7 and +10.2 seqs). It is not a coupling.

**Size:**
- The Little residual W − Σλᵢsᵢ bounds every term outside the per-leg loops. It covers holes, batching and the ack lag.
- At the knee it reads 17–19 at c2, 9–10 at c3 and 26–30 at c8 (`legs.out`). c8's is c2's plus c3's: per-leg additive, with nothing left for a cross term.
- At c8, (b) adds 17–37 against a gap of 61–141 to the band.

### 1.3 (c) Split-ratio jitter: Bernoulli placement makes the slow leg's count fluctuate

```text
   X_c = S + 2·√( S · Σᵢ πᵢ(1 − πᵢ) ),   S = Σᵢ λᵢ R̂ᵢ,  πᵢ = λᵢ/Σλ
```

**Provenance:**
- Placement draws one leg per symbol (`place_symbol`, an inverse-CDF walk), so a store of S seqs splits binomially.
- The factor 2 is a two-sided 95 % cover, which is declared.

**Shape:**
- At N = 1, π = 1 and the term is 0. Order 1 in N.
- At two equal legs it adds 2√(S/2), so it is not exactly 2 × the N = 1 value.

**Size:** +18 at c8 and +30 at c1d. It fails.

### 1.4 (d) The fast leg's standing queue: two readings of what feeds the slow leg

**(d1) Forward-arrival equalisation** (`store-law.md` R3.3):
- *Sentence:* the slow leg is fed once the fast leg's forward delay reaches the slow leg's. Under symmetric shaping that is half the loop gap.

  ```text
     X_d1 = Σᵢ λᵢ · ( R̂ᵢ + ½·max(0, maxⱼ R̂ⱼ − R̂ᵢ) )
  ```

- **Provenance:** the ½ is the symmetric-shaping assumption (R4.5). It has no other constant.
- **Shape:**
  - At N = 1 the gap is 0.
  - Order 1 in N.
  - No δ.
  - The max is over paths, and there is no fast or slow label.
- **Prediction:** a step. The slow leg is starved until the forward gap g_fwd closes.

**(d2) The placement softmax.** This is the code's law, not a reading of it. `place.rs` `place_costs` (paper §5.7) prices each leg as follows:

```text
   costᵢ = [ (Iᵢ/Wᵢ)·sᵢ + (½ + εᵢ)·ŵᵢ ] / min_k s_k  +  w_bw(δ)·rᵢ ,     P(i) ∝ exp(−costᵢ / T)
```

**Deriving the term:**
- Assume the store must fund placement until every leg's share is its link share, P(i) ∝ λᵢ.
- Drop the queue term (Iᵢ/Wᵢ)·sᵢ.
  - Wᵢ is `PathState.cwnd`, Copa's window, not quinn's. Its writer is the window-ack arm into `copa.rs:1263` (R1.2); the count Iᵢ is dishonest too (E15, R1.1).
  - This era logs only its sum over legs (`[DIAG] cwnd=`), which reads 2 400–11 000 symbols at c8 against a pipe of Σλᵢ·R̂ᵢ = 248 (`queueterm.out`).
  - So Iᵢ/Wᵢ ≤ 0.04 at the knee, and the term is ≈ 0 *because the input is dishonest* (K05). §2.2 shows what an honest window would do.
- Write R*ᵢ for the loop leg i must run at, and set ŵᵢ = sᵢ = R*ᵢ.
- The share condition is then costᵢ + T·ln λᵢ = C, the same for all i.
- Let gᵢ = T·ln λᵢ + w_bw·rᵢ. The condition becomes (½ + εᵢ)·R*ᵢ / ref = C − gᵢ, where ref = min_k R*_k.
- The reference leg has R*_k = ref, so C = max_k(½ + ε_k + g_k).
- The smallest store that keeps every leg at or above its queue-free top has ref = τ, where:

```text
   hᵢ   = ( max_k(½ + ε_k + T ln λ_k + w_bw r_k)  −  T ln λᵢ  −  w_bw rᵢ ) / (½ + εᵢ)        (≥ 1, = 1 on the reference leg)
   τ    = maxⱼ R̂ⱼ / hⱼ ,     R*ᵢ = hᵢ·τ ≥ R̂ᵢ
   X_d2 = τ · Σᵢ λᵢ hᵢ
   (ε = r = 0:  hᵢ = 1 + 2T·ln(λ_max/λᵢ))
```

*Sentence:* each leg holds its rate times the loop at which placement's softmax gives it its link share. The legs that placement over-prefers queue until it does.

| symbol | provenance |
|---|---|
| T = 0.15 | **cited from placement** (`place.rs:18`, `PLACE_TEMPERATURE`). It is **UNDERIVED** (K06). The term must read placement's own seat (`place_temperature()`), never a copy |
| ½ + εᵢ, rᵢ = εᵢ/(1 − εᵢ) | cited from placement (`path.rs` `expected_delivery_load_at`, `correction_rate`). εᵢ is `loss_rate()`, the EWMA. K05 is **DIVERGENT, UNDERIVED, DISHONEST-INPUT** |
| (dropped) Iᵢ/Wᵢ | both dishonest: the count Iᵢ (E15, ≈ 0.24–0.31 of `sout=`) and the window Wᵢ (Copa, Σ 2 400–3 200 at the knee; `MAX_CWND` when pinned). The form is valid only while the term stays as read (R1.1–R1.2) |
| w_bw(δ) | placement's dial (`SchedulingWeights::from_delta`): 1 at Bulk, ½ at Auto, 0 at Realtime |
| λᵢ, R̂ᵢ, q(δ) | as above |

**Shape check (sentence against expression):**
- **N = 1:** h = 1, so τ = R̂ and X = λR̂ exactly. **Two equal legs:** all hᵢ = 1, so X is exactly 2 × the N = 1 value (`coupling.out`, pins).
- **Order in N:** 1. It is a sum plus two maxima over paths.
- **No path-count, fast/slow or argmax branch.**
  - k is not a selected leg: C is a max over every leg.
  - When two legs' rates cross, the terms tied for the max are equal, so X is continuous. At c8 it moves 953.16 → 953.78 → 954.40 as λ₁/λ₀ goes 0.999 → 1 → 1.001.
- **Units:** h is dimensionless, τ is in s, and λτh is in seqs.
- **Limits:**
  - **T → 0 (strict best-path):** h → 1, so τ = max R̂ and X_d2 = X_a. The fast leg must queue to the slow leg's full loop.
  - **T → ∞ (uniform placement):** no finite loop gives link shares, so X → ∞ and the N·pool ceiling binds. A bind gauge is owed.
- **Monotone:**
  - non-decreasing in every R̂;
  - ~~non-decreasing in T·ln(λ_max/λᵢ)~~: **not monotone in T** (R1.6). It falls to the base law at T 0.660 and rises after;
  - δ enters twice, through q(δ) and through w_bw(δ).
- **δ continuity** (`coupling.out`, c8 with ε at the plc LATE mean at G320):
  - ≤ 0.024 % per ±2 % nudge through all three presets;
  - non-strict at Bulk and Realtime, where both b(δ) and w_bw(δ) clamp;
  - non-increasing in δ at c8 under both loss orderings: 432.7 / 434.1 / 442.1 (Realtime / Auto / Bulk) with the fast leg lossier, 459.0 / 472.6 / 494.1 with the slow leg lossier.
  - **It is not monotone in general.** With the fast leg much lossier, w_bw's term can outweigh q's. This is a second δ seat in the store law, where R6.3 has one.
- **Reduced form:** with ε = r = 0, w_bw drops out and δ enters only through q. Placement's EWMA reads a LATE mean of ε = 0.0015 / 0.0080 at G320 (`queueterm.out`; the median is 0 in `legs.out`). Using it moves the c8 cap from 458.7 to 466.9 (+1.8 %).

## 2. Test on stored rows

### 2.1 The maps and the per-leg Little closure (`legs.py` → `legs.out`)

**Arms:**
- c2: s56, s60a, s61b.
- c3: s61a, s61c.
- c8: s56, s60a, and s54b, which is above the knee.
- c1d: s57b. It is a reported-only session, its medians include collapse rows, and its legs are symmetric.

**Per leg, LATE medians:**
- λᵢ from `[C8CONV-S] sp=`;
- the echo SRTT sᵢ;
- the scheduler's wire RTT ŵᵢ (`wpl_us`);
- εᵢ (`pl=`).

**Band points** (`coupling.out`):

| cell | W₉₅ | W₉₈ |
|---|---|---|
| c2 | 168.0 | 183.4 |
| c3 | 108.4 | 116.5 |
| c8 | 333.6 | 414.1 |
| c1d | 591 | 704 |

**c8 below and through the knee:**

| arm | W | gp/ctl | λ₀ / λ₁ | s₀ / s₁ ms | ŵ₀ / ŵ₁ ms | Little O₀ + O₁, resid | slow share: measured / placement law | g_fwd ms |
|---|---|---|---|---|---|---|---|---|
| G32 | 32 | 0.174 | 1 962 / 3 | 14 / 45 | 12.7 / 42.5 | 27 + 0, 4 | 0.001 / 0.001 | 14.8 |
| G96 | 96 | 0.488 | 5 495 / 12 | 15 / 45 | 13.9 / 42.7 | 82 + 1, 13 | 0.002 / 0.002 | 13.8 |
| P80 | 160 | 0.745 | 8 382 / 35 | 16 / 45.5 | 15.2 / 42.9 | 134 + 2, 24 | 0.004 / 0.004 | 12.7 |
| P112 | 224 | 0.869 | 9 652 / 172 | 20 / 46 | 18.5 / 43.4 | 193 + 8, 23 | 0.018 / 0.013 | 9.9 |
| G256 | 256 | 0.898 | 9 757 / 341 | 22 / 46 | 20.5 / 44.3 | 215 + 16, 26 | 0.034 / 0.025 | 8.8 |
| G320 | 320 | 0.943 | 9 782 / 815 | 26 / 48 | 24.7 / 46.0 | 254 + 39, 27 | 0.077 / 0.056 | 6.3 |
| G384 | 384 | 0.976 | 9 759 / 1 213 | 30 / 50.5 | 28.5 / 48.9 | 293 + 61, 30 | 0.111 / 0.090 | 5.4 |
| G512 | 512 | 0.994 | 9 760 / 1 427 | 39 / 61.8 | 36.9 / 58.5 | 381 + 88, 43 | 0.128 / 0.141 | 6.6 |
| P384 | 768 | 0.999 | 9 733 / 1 527 | 56.8 / 92.5 | 53.2 / 80.4 | 552 + 141, 74 | 0.136 / 0.221 | 12.1 |

**What the per-leg closure shows:**
- **Little closes per leg on each leg's own loop.** On a binding store that is an identity (R1.6); `sout=` per leg supports the split. The residual is 23–30 below W 512 at c8, against 17–19 at c2 and 9–10 at c3.
- **The c8 excess over the base law is the fast leg's loop.** s₀ rises from its 14–16 ms floor to 26 ms at W₉₅ and ≈ 32 ms at W₉₈. The slow leg sits at its top (45–50 ms) until W 384.
- That rise is the term to explain, and it is a queue on the fast leg.

### 2.2 Which reading feeds the slow leg

*2026-12-03 (`copa-cwnd-maxclamp.md` §6, rule 18):* on the c2 and c8 main rows read here, leg 0's W is the
clamp MAX_CWND = 10 000 on most LATE ticks (ledger K01 `PINNED(c2, c8)`). The queue term I/W·s is small there
because W is that constant, so this section's queue-term readings measure the clamp, not placement's load law.

**The placement-law column** is `place_costs` evaluated tick by tick from the logged inputs:
- s, ŵ and ε per leg;
- Bulk, w_bw = 1, T = 0.15;
- the queue term dropped, because the per-path window is not logged in this era. The `scw=` field came later.
- The share is averaged over LATE ticks.

`queueterm.py` evaluates the same law three ways (`queueterm.out`; ratio = pred / meas):

| arm | W | meas | queue term dropped | W = Σ cwnd (lower bound on the term as read) | honest window W = λᵢR̂ᵢ (counterfactual) |
|---|---|---|---|---|---|
| G32 | 32 | 0.0013 | 0.0010 (0.75) | 0.0010 (0.76) | 0.0027 (2.1) |
| P80 | 160 | 0.0042 | 0.0036 (0.86) | 0.0037 (0.89) | 0.032 (7.6) |
| G256 | 256 | 0.034 | 0.025 (0.74) | 0.027 (0.79) | 0.22 (6.6) |
| G320 | 320 | 0.077 | 0.056 (0.73) | 0.064 (0.83) | 0.38 (5.0) |
| G384 | 384 | 0.111 | 0.090 (0.82) | 0.098 (0.89) | 0.41 (3.7) |
| G512 | 512 | 0.128 | 0.141 (1.10) | 0.147 (1.16) | 0.38 (3.0) |

**(d2), the softmax:**
- From W 32 to W 512 the column tracks the measured share across two decades (0.001 → 0.13).
  - The ratio is 0.73–1.14 with the term dropped, and 0.76–1.21 with it at its lower bound.
- Below the flat edge it reads low. Adding the queue term as read moves it toward the measurement.

**The window counterfactual: WITHDRAWN (R1.1).**
- The column on the right paired an honest window with the dishonest count Iᵢ (E15). It does not place the cause.
- With both inputs honest, the review's fluid model still leaves ≈ 13 ms of fast-leg queue at full shares (cap ≈ 411).
- The column is kept only as a record.
- Above W 512 the slow leg is capped by its own link at a share of about 0.14:
  - 1 600 /s delivered against 1 908 /s of link source rate, the rest going to its 4 % loss and repairs;
  - placement would give it more, and its loop inflates instead (s₁ 92 → 150 ms).
- **This is the mechanism.**

**(d1), forward equalisation:**
- **The code refutes it.** Placement has no forward-delay input; it prices the loop ŵᵢ and the echo sᵢ.
- **The rows agree, under an assumption.**
  - g_fwd is inferred with the return halves at their floor-arm values, so it is not measured directly.
  - (d1) predicts a zero slow-leg share until g_fwd ≤ 0. Yet g_fwd is 6.3 ms at W₉₅ with a share of 0.077, and 5.4–6.6 ms across the band, where the slow leg carries 0.8–1.4 k/s.
  - The direct gauge is the receiver's reorder-hole lifetime, `[SUCC] orig_p50` in the `-s.log` files. It is not read here.
- (d1)'s knee location at c8 is a coincidence: ½ × 34 ms ≈ the 2T·ln 5 · τ that (d2) asks for.
- **Proposed erratum to `store-law.md` R3.3** (not applied): the c8 knee is placement's softmax, not forward-arrival equalisation.

### 2.3 Predicted cap against the knee

The full table is in §0 (`coupling.out`). Sensitivity of (d2) at c8 to the choices fixed in §1.4, one change per row:

| variant | c8 cap | gp/ctl | cap / W₉₈ |
|---|---|---|---|
| **main:** T 0.15, ε = r = 0, link λ, top R̂, coupling inside (1 + q) | **458.7** | **0.986** | 1.11 |
| coupling outside (1 + q) | 441.8 | 0.984 | 1.07 |
| ε, r = the EWMA's LATE mean (what placement reads) | 466.9 | 0.987 | 1.13 |
| ε, r = cumulative loss `plc`, LATE mean (not what placement reads) | 494.1 | 0.991 | 1.19 |
| λ = the map's delivered capacity (9 760 / 1 600) | 436.0 | 0.983 | 1.05 |
| R̂₁ = the slow leg's loaded wire loop at the flat (58.5 ms) | 536.7 | 0.994 | 1.30 |
| R̂ = floor-arm wire medians (12.7 / 42.5 ms) | 389.9 | 0.977 | 0.94 |

**Reading the variants:**
- Every variant with the top statistic lands at 0.983–0.994: **at the band's top edge or just past it, within the map's resolution.**
- The floor-median row is the only one inside the band, but it changes the time statistic. At c2 the same statistic asks 127 (0.78). It is rejected because it moves c2; it is not chosen.
- The implied fast-leg loop is τ = 33.7 ms (h₁ = 1.483). The rows read 26.5 ms at W₉₅ and ≈ 32 ms at W₉₈.

## 3. Verdict

| candidate | mechanism on the rows | c8 | one-path cells | c1d | verdict |
|---|---|---|---|---|---|
| (a) in-order hold | **absent**: the gate releases per seq (`sack.rs:387`); Little closes on the leg's own loop | 0.996, 1.52 × W₉₈ | unchanged | unchanged | **REFUTED** (code and rows). It is (d2)'s T → 0 limit |
| (b) repair holes | real, but per leg and N-independent (residual c8 ≈ c2 + c3) | 0.92–0.94 | **moves** c2 +5 %, c3 +10 % | +1 | **FAILS** (size), and it is not a coupling |
| (c) split jitter | binomial, ≤ 2σ | 0.923 | unchanged | +30 | **FAILS** (size) |
| (d1) forward equalisation | **refuted**: placement has no forward-delay input, and the slow leg is fed at an inferred g_fwd ≈ 6 ms, with no step | 0.985 | unchanged | unchanged | **REFUTED** as a mechanism; matches (d2) at c8 by coincidence |
| **(d2) placement softmax** | **confirmed**: the softmax predicts the slow-leg share at 0.73–1.21 × the measurement over 0.001–0.13. Its cause is K05's dishonest window, which zeroes the queue term | **0.986, 1.11 × W₉₈** | **unchanged** | **unchanged** | **DERIVED, at the band's top edge.** Imports K05 and K06, and holds only while K05's window is dishonest; owner ruling (§6) |

**The step-3 criterion, every multipath cell inside its 0.95–0.98 band with the one-path cells unchanged, is met by no form, strictly.**
- **c8:** the derived form lands at 0.986, the band's top edge within the map's resolution.
  - What the sentence funds is the slow leg's link share, and on c8 that is the flat edge's share.
  - Inside the band the slow leg runs at 45–70 % of its link. Aiming there needs a partial-share target, a constant with no provenance.
  - The cost of landing at 0.986 instead of 0.98: +45 seqs of store and ≈ +4.7 ms on the fast leg.
  - §6 of `store-holding-time.md` needs a landing at or above the 0.98 point for the guard's goodput clause. 0.986 satisfies it.
- **c1d:** it misses for the receiver reason, the same as c1s. (d2) neither helps nor hurts it.

**Gaps that stay open:** no stored c7 (c2/c2) or asymmetric static map exists, so there is no symmetric N = 2 static map off c1 and no c8a/c8b.

## 4. ~~The measurement that decides~~ (WITHDRAWN, R1.5; the decider is `sim-c8-honest-inputs`)

*The text below is kept as a record and is not registrable.*
- Closure B is inconsistent.
- The consistent closure puts T 0.075 on the refutation line.
- `RWM_PLACE_T` has no `[GATES]` witness and falls back silently.
- The sweep has no control, statistics or void rule.

**What it separates.**
- (d2) reads T; (d1) and (a) do not.
- `RWM_PLACE_T` is read in the release binary (`gates.rs` `place_t`, `resolve_place_temperature`), so the run needs no build.

**Cell and arms:**
- **Cell:** c8, Bulk, 600 MB, the §60 harness.
- **Static stores:** total W ∈ {192, 256, 320, 384, 448, 512, 640, 768}, plus the W 2 048 control. The grid brackets every predicted W₉₈ (250–728).
- **Temperatures:** T ∈ {0.075, 0.15, 0.30}.
- **Rows:** n = 6 per arm (s42 and s7, r1–r3).
- **Screen first** in the simulator: `sim_full_store.rs` on `fullstore` with `RWM_STORE_PATH_POOL` and `RWM_PLACE_T`, 2 seeds per arm.

**Predictions** (from `coupling.out` and the share law of §2.2):

| T | (d2) cap | (d2) τ | (d2) predicts W₉₈ | (d1) and (a) predict W₉₈ |
|---|---|---|---|---|
| 0.075 | 527.5 | 40.3 ms | **moves up, 476–728** | 414 ± the d80 |
| 0.15 | 458.7 | 33.7 ms | 414 (as stored) | 414 |
| 0.30 | 371.8 | 25.4 ms | **moves down, 250–336** | 414 ± the d80 |

**Where the bands come from.** Two closures bracket them (`coupling.out`, last block):
- **A:** the cap formula, with the slow leg held at its top: W₉₈(T) = 414 · X_d2(T)/X_d2(0.15).
- **B:** the measured gap ŵ₁ − ŵ₀ ≈ 20.4 ms held fixed, with the share condition ½·gap/s₀ = T·ln(λ₀/λ₁), and Little at G384's λ, s₁ and residual.
- At T = 0.15, B returns 409.5 against the measured W₉₈ of 414. That self-check passes.

**Per-arm clause:** the share law (`queueterm.py <root> <T>`, the column with the term at its lower bound, with `scw=` in place of Σ cwnd where logged) tracks the measured slow-leg share within ×0.6–1.5 for shares ≥ 0.01.

**Refutation clauses:**

| reading | refuted if |
|---|---|
| (d2) | W₉₈(0.30) ≥ 393 **or** W₉₈(0.075) ≤ 435, or the per-arm share clause fails on ≥ 2 arms |
| (d1) | W₉₈ moves more than 15 % at either T |

**Readings between the clauses:**
- **NEEDS-MORE:** W₉₈(0.30) in 337–392, or W₉₈(0.075) in 436–475. These lie outside (d2)'s predicted band but are not refuted.
- **(d2) CONFIRMED:** both inside their bands and the share clause passes.

**Gauges:**
- `[C8CONV-S] sp=` per leg is the execution witness: the slow leg must have placements > 0 in every LATE second at W ≥ 320.
- `[DIAG]` per-leg `rtt=`, `wpl_us`, `pl=` and `scw=` (the per-path window, present on today's main) let the queue term be included.

**A second separator, needing a harness option:** R4.5's c8a / c8b (asymmetric forward and return halves).
- (d2) reads loop RTTs only, so it predicts c8a = c8b = c8.
- (d1) predicts 470–530 and 200–250.

**The decider for the owner question is a separate arm, and it needs a build:** an honest per-path window for placement's queue term (K05).
- Its prediction from §2.2: the slow leg is fed below W 320 with no fast-leg queue.
- ~~The base law Σλᵢ·R̂ᵢ (272.8) would then land at or above c8's 0.95 point.~~ Withdrawn (R1.1).
- This is not registered here. The counterfactual is not self-consistent, so the sim screen comes first.

## 5. Red-first tests and the gauge that proves it executes

**Pure function.** It belongs wherever the store law lives, reading `place_temperature()` and never a literal. All tests below use q = 0.10 and T = 0.15:

1. **`coupled_store_is_the_loop_at_n1`:** λ = 9 537.7907, R̂ = 16 ms gives X = 152.6047 and cap = 167.8651. That equals the uncoupled law to 1e-9.
2. **`two_equal_legs_are_twice_one`:** X(two legs at 9 537.7907 and 16 ms) = 2 × X(one), exactly.
3. **`c8_coupled_store_absolute`:**
   - inputs: λ 9 537.7907 / 1 907.9457 and R̂ 16 / 50 ms, with ε = r = 0;
   - h = [1, 1.482831], τ = 33.719 ms, X = 417.0179, cap = 458.7197.
   - **Red on main:** no coupling, so it reads 272.80.
4. **`thin_short_leg_queues_when_the_fat_leg_is_long`:**
   - inputs: λ 9 538 / 1 908 and R̂ 50 / 16 ms;
   - X = 618.3418, and R*₁ = 74.1 ms > R̂₁.
   - This pins the "no fast/slow label" property.
5. **`coupling_is_continuous_where_rates_cross`:** λ₁ = λ₀·(1 ± 0.001) moves X by ≤ 0.07 %, and λ₁ = λ₀ gives the same X from either side.
6. **`coupling_reduces_to_inorder_hold_as_t_goes_to_zero`:** at T = 1e-9, X = Σλ·max R̂ = 572.29 at c8.
7. **`coupling_delta_continuity_and_authority`:**
   - **Continuity:** ±2 % through Realtime, Auto and Bulk moves the cap by ≤ 0.03 %.
   - **Monotonicity:** the cap is non-increasing in δ at the c8 inputs under both loss orderings.
   - **Authority:** cap(Bulk) − cap(Realtime) ≥ 1 seq. Continuity is paired with it because a constant passes continuity.
8. **Bind gauge:** the share of ticks where (1 + q)·X ≥ N·pool. It must be reported, because the T → ∞ limit diverges.

**Simulator** (`--features sim,test-seams`). It needs per-path link knobs in `sim_support`, the same tools change as `store-holding-time.md` §5:

9. **`slow_leg_share_follows_the_placement_law`:**
   - Setup: a 2-leg asymmetric cell (100 / 20 Mbit/s, 5 ± 3 / 20 ± 5 ms), at static stores W ∈ {160, 320, 512}.
   - The measured leg-1 share matches `place_costs` evaluated on the logged per-tick inputs within ×0.6–1.5 for shares ≥ 0.01.
   - This bounds the model-against-engine divergence (the dropped queue term) by a test, not prose.
10. **`store_funds_the_slow_leg`** (from `store-holding-time.md` §5, test 2): at the coupled law's LATE operating point, leg 1 delivers ≥ 0.8 of its link source rate.
    - Red on main, which pins the cap.
    - Red on the uncoupled top law: at 272.8, leg 1 reads ≈ 0.25 of its link on the map (0.18 at W 256, 0.43 at W 320).
11. **`coupled_store_moves_with_place_t`:** with `RWM_PLACE_T` = 0.30 against 0.075, the LATE cap's ask ordering is 0.30 < 0.15 < 0.075 at the same cell.

**Execution witness, from gauges already on main:**
- `[SUMCAP] ask=` must move with `RWM_PLACE_T` at c8 (ask(0.30) < ask(0.15) < ask(0.075)) and must not move at N = 1.
- `[C8CONV-S] sp=` must show placements on leg 1 in every LATE second at the law's landing.

**Optional extras:** new `[SUMCAP]` fields `tau_us=` and `cpl=`, the coupled share (X − Σλᵢ·R̂ᵢ)/X.
- `cpl` reads 0 at N = 1 and ≈ 0.40 at c8 ((417.0 − 248.0)/417.0).
- `cpl=0` at c8 means the term did not execute.

## 6. Owner questions and roadmap text (proposed, not applied)

**Owner questions:**
1. **Store or placement?** The c8 excess is placement's spill queue. It scales with T and K05's ½ + ε, and it exists because K05's window input (Copa's cwnd) zeroes the water-filling queue term.
   - **Option A:** fund it in the store, as (d2), with the store reading placement's seat. It is valid only while K05's window stays dishonest.
   - **Option B:** make placement's load term honest, in both the count (E15, branch `inflight-fix`) and the window. The review's fluid model gives a fast loop of ≈ 20.2 ms and W ≈ 263, still ≈ 13 ms of queue at full shares (cap ≈ 411). ~~The store needs only Σλᵢ·R̂ᵢ~~ is withdrawn (R1.1).
     - It shares the honest-rate input E04 with the store law.
   - **Option C:** K05's recorded fix: I/W → B/β under the hand-off gate (`ledger-wave/K.md` item 4, `sender-queue-law.md` §2.7).
     - On the gate rows the gate's admission already splits the load (R1.4).
   - **Option D:** re-derive T (K06). Note the conflict: a cooler T raises (d2)'s cap (573.0 at T 0.0375, R1.3).
   - How much fast-leg queue B to D remove is not settled. Measured, it is 10–16 ms in the band; the formula gives 17.7 ms; the both-honest model leaves ≈ 13 ms. `sim-c8-honest-inputs` decides.
2. **c8's target.** (d2) lands at 0.986, the band's top edge within the map's resolution (+45 seqs over W₉₈, below the flat edge at 512). Should the c8 band read "≥ 0.98, below the flat edge", which is what `store-holding-time.md` §6's goodput clause needs?
3. **The second δ seat.** If (d2) ships in full form, w_bw(δ) enters the store law. Is that acceptable, or should the store use the reduced form (ε = r = 0, +1.8 % at c8) and bound the divergence by a test?

**Proposed roadmap edits** (for the coordinator):
- **`store-fix-holding-time`** stays `next`. Append to notes:
  - "2026-12-02 store-coupling (branch `store-coupling`): the c8 excess is placement's spill queue.
  - The softmax (T 0.15, cost / fast SRTT) feeds the slow leg only once the fast leg queues. The placement law predicts the measured slow-leg share from logged inputs (0.73–1.21 × the measurement over 0.001–0.13, W 32–512).
  - Inputs: the load term reads a dishonest count (E15) and a dishonest window (Copa window-ack cwnd; `MAX_CWND` when pinned, no bind gauge). The scope is the gate-off machine.
  - Derived term: τ = maxⱼ R̂ⱼ/hⱼ, hᵢ = 1 + 2T·ln(λ_max/λᵢ), cap = (1 + q)·τ·Σλᵢhᵢ. It lands c8 at 0.986 (458.7 against W₉₈ 414), the band's top edge, and leaves c2, c3 and c1d unchanged.
  - In-order hold refuted (the gate releases per seq); holes and split jitter too small; R3.3's forward equalisation refuted (placement has no forward-delay input).
  - No build: the term imports K05/K06 and needs K05's window to stay dishonest; owner ruling on store against placement."
  - New plain sentence: "The store limit fed the top of the queue-free loop fits the one-path cells. At the two-path cell, placement only uses the slow path once the fast path queues, so the store must also fund that queue or placement must change."
- **New node `place-defect-spill-queue`** (depends_on K05, K06; blocks `store-fix-holding-time` at c8).
  - Plain sentence: "Placement sends to a slower path only after the fast path builds a queue. Its load term reads both an undercounted in-flight and an oversized window, so the term barely moves the split."
  - First steps:
    - `sim-c8-honest-inputs`: honest count and window, separately and together. (§4's T sweep is withdrawn.)
- **Ledger:** K05 and K06 gain the c8 store cost as a consequence, ≈ +170 seqs, 40 % of the c8 store at the knee. F01 gains `depends_on: K05, K06`.

## 7. Files and reproduction

| script | output | what it gives |
|---|---|---|
| `legs.py` | `legs.out` | per arm and leg: λ, echo and wire loop, ε, Little per leg and its residual, the measured slow-leg share against `place_costs` on logged inputs, g_fwd; goodput / own control. Cells c2, c3, c8, c1d |
| `coupling.py` | `coupling.out` | band points; every candidate at every cell; (d2) sensitivity; T predictions and W₉₈ bands; absolute pins; continuity in λ and δ |
| `queueterm.py` | `queueterm.out` | c8 only: the share law with the queue term dropped, at its lower bound (Σ cwnd) and with an honest window (counterfactual); LATE means of ε (EWMA), plc, in-flight, Σ cwnd, `gaptrunc_frac`. Takes T as an optional second argument |

**To reproduce:**
1. Unpack under one root:
   - `s56/` ← `docs/l1-raw/s56/rep56-diag-ld.tgz`;
   - `s60a/` ← `docs/l1-raw/s60/rep60a-diag-ld.tgz`;
   - `s54/` ← `docs/l1-raw/s54/rep54b-diag-ld.tgz`;
   - `s57b/` ← `docs/l1-raw/s57/rep57b-diag-ld.tgz` (unpacks to `s57b/rep57b/diag-ld`);
   - `s61a/`, `s61b/` and `s61c/` ← `docs/l1-raw/s61/rep61{a,b,c}-diag-ld.tgz`.
2. Run `python -I legs.py <root> > legs.out`.
3. Run `python -I coupling.py legs.out > coupling.out`.
4. Run `python -I queueterm.py <root> > queueterm.out`.
