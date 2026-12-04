# place-load-law: what placement's load term must price so that c8's slow leg is fed before the fast leg queues (formula first, 2026-12-03)

Nodes: `place-defect-spill-queue`, `place-fix-load-term`, `model-defect-placement-blind`. Follows `sim-c8-honest-inputs.md` §6–7 (round 2: honest inputs leave the queue; the excess form removes part; hotter T does not; no arm reached r ≥ 0.7).
Background: `store-coupling.md` (corrected), ledger K05/K06 (`ledger-wave/K.md`), `sender-queue-law.md` §1–2.7, `store-law.md` R3.3, paper §5.7 "Fixed point, c8", `scheduler/place.rs`, `scheduler/path.rs:441–445`.
Base: github/main `2f6a2067`. Docs and host Python, plus six round-2 rows re-run in the host simulator with its wire trace on (§8.1): no engine change, no VM. Every number is post hoc, read off the committed round-2 extracts (`r2-extract.txz`, `r7-extract.txz`; tree built by `place-load-law/mktree.py`) and round 1's post hoc W₉₅ (`power2.out`). Scripts and outputs are in `place-load-law/` (§7).

## 0. Result in short

- **The shipped law implements the wrong sentence for this target.** Its load term prices "when would a symbol handed to leg i now arrive" (an arrival time). With the propagation base (½ + ε)·ŵ, the arrival-time price is equalised across the used legs. That is the Wardrop (user) equilibrium, and at c8 it **requires** a fast-leg queue: one-way gap G = (½+ε)(ŵ₁ − ŵ₀) ≈ 13–15 ms, less what the softmax needs, ≈ 6 ms at T = 0.15. No honest input changes that (§2).
- **Round 2, read off the formula** (`decomp4.out`, ms at the crossing cells):
  - FW charges both legs their pipe occupancy ((I/W)·s ≈ k·s²/R̂ with honest inputs: the queue is read twice on the fast leg, and the slow leg pays ≈ its own RTT × its fill as soon as it is fed). The two charges cancel to −4 ms, so FW's cost gap D ≈ 9 ms equals M's: FW leaves the queue.
  - The excess form drops pipe occupancy from both legs. Its clamp binds at 0 on the slow leg on ≥ 86 % of ticks up to W 304 (a rule-18 finding), so only the fast leg's queue is charged: D ≈ 6.3 ms. It removes part.
  - MW lands on the same D because main's count reads the slow leg at 0.15–0.18×: the under-read does by accident what the excess form does by construction. That is why FWX ≈ MW (D5) and why "the count fix cancels the honest window's gain" (§7's reviewer note).
  - Temperature widens the softmax at every load, including W 192–256 where the fast leg is below its link. It is not saturation-aware.
  - "The rest" at T 0.15 is G against the queue price: the fast leg must pay ≈ G − T·ref·ln((1−S)/S) ≈ 8 ms of queue charge before the slow leg reaches S ≈ 0.11.
  - The srtt input does read the fast leg's own queue (in I, in s and in ref = s₀). All three reads are negative feedback or soften the softmax; none holds the queue.
- **The scored target, as a sentence** (§1.1): at a static store the score is the rate carried at fixed W − R. Its optimum equalises each used leg's **marginal loop cost** s_i + λ_i·ds_i/dλ_i (full loop, the no-reordering hold included). The shipped law equalises an average one-way cost instead, which is why it queues.
  - **This is the optimum of the simulator's score, not of paper §5.7's stated objective** (completion time). Feeding the slow leg trades latency for store, which is δ's trade. And ds/dλ is not observable to the engine, so the sentence is a **target** a law is scored against, not a law (§9.2).
- **A candidate law, not the sentence** (§1.2): the marginal-delay toll, a surrogate for that marginal cost on the shipped ½ŵ base.

  ```text
  E_i  =  q_i + λ̂_i·q_i²  +  (½ + ε_i)·ŵ_i ,    q_i = (ŵ_i − ŵ⁰_i)⁺ ,   λ̂_i = I_i / s_i
  ```

  - **λ̂q² is not derived for this plant.** It is M/M/1's stationary-mean externality; conditional on the found wait it would be linear in q with gain ρ/(1−ρ), and the plant is not M/M/1. The own queue is also counted 1.5× (q, plus ½q inside ½ŵ).
  - **The model identifies gain, not this form.** A linear 10·q reaches the same W₉₅ (277.2 against 277.3), as do q + 3q³ (277.3) and the toll on a full-loop base (277.6) (§4.1, `chk2`).
  - **Its gain times its input's lag makes it oscillate** (§1.3, §8.3). Its slope is 1 + 2λ̂q, ≈ 20 at its setpoint, on an input a loop late. In the screen a law read now on the true backlog is steady at any gain tried, and the same law read a loop late loses more the higher its gain; the count read 17 ms late loses too.
  - **It carries the mode-switch pattern.** P(slow) goes 0.019 → 0.99998 over 1.5 ms of queue, at a threshold set by an unsourced floor (§1.3).
- **No law is certified at r ≥ 0.7** (W₉₅ ≤ 288.4), and **state-blind share-raising is exhausted** (§3.3): raising the slow share regardless of the fast leg's state stops paying at ≈ 0.11. The deficit against each arm's own W 2048 sits 77 % or more on the slow leg at T 0.15 (`deficit.out`), so a split that feeds the slow leg only out of the fast leg's queue is untested, not ruled out.
  - `fluid3.py` fails its round-2 check.
  - `fluid4.py`'s share fit is in-sample (its plant is built from the same cells), and its W₉₅ is optimistic by +7.9 to +38.6 on all 13 arm-rounds.
  - With round 2's residuals only, the split bound is 277.0 + 15.0 = 292.0 (r ≈ 0.63). The remaining 11 symbols ≈ 1 ms of s₀ is at s₀'s log resolution and below the spread of R (32–46) and off₀ (12–24).
  - Model-free: gp/ctl peaks at 0.937 at W 288 near S ≈ 0.11 across nine laws; r ≥ 0.7 needs 0.95.
- **c1d is a predicted regression** (§1.3): its queue is sender dwell, so q ≡ 0 and the load term is ≡ 0 there. One-path cells are unchanged by construction.
- **K05's B/x** was not modelled. The 351.7 row is "load term 0", the limit B/x takes where the queue sits on the link. The claim that the toll "composes with the gate" is asserted, not derived (§4.4).
- **Round 3 as specified is NOT READY** (§5).
- **Where the rest sits** (§8.2, six round-2 rows re-run with the wire trace, identical to the scored rows):
  - The fast leg carries a 4.7–7.3 ms standing link queue (45–72 datagrams) that grows with its utilisation (93–100 % of the link).
  - At a static store that queue is the store the pipes leave over. Hand-offs are store-clocked bursts (97 % fall in a 1 ms step with an ACK arrival). Whether the bursts hold the queue is **not shown either way**: the one run that smoothed them (pace 1.0 in the screen) also took the queue out of ŵ₀, so the law fed the slow leg less (§8.2).
  - One row (FWX W 304 s203) holds a 6 s leg-0 outage, the lost-path chain recovering inside the dead-path timer. It is set apart.
  - quinn's window does not bind (median 0.3–0.8 MB against a ≈ 0.2 MB BDP), so BBR's gain cycle is not a periodic cause.
  - Split oscillation cannot be resolved from the wire. R is not decomposed (≈ 16 of it is loss repair, by estimate).
- **The time-domain screen** (§8.3: lag, 1 ms steps, calibrated to the trace, passing the T 0.15 check and failing the T 0.60 one in the direction that favours the toll) **reverses the static ranking.**
  - The toll oscillates bang-bang (10 ms share 0–0.66) and reads gp/ctl 0.870 / 0.906 / 0.914 at W 288 / 304 / 320, against FWX's 0.921 / 0.940 / 0.956. At the traced floors (14.5 / 44) it reads 0.907 / 0.920 / 0.942.
  - Linear 10·q is worse (≈ 0.77).
  - What decides stability is **gain × lag**. On the true backlog the same law reads 0.98–1.00 read now and 0.67–0.80 read a loop late at k ≥ 2.5 (§8.3). The count-driven excess term is steady at ×4–×8 only because the model's count is read now; 17 ms late, ×4 falls to 0.773. Its gains sit inside the model's known biases (§8.3's caveats).
  - The toll is not a candidate for a simulator round in its present form.
- **Post hoc, a source-collapse class** (`outage3.out`): 43 of 928 goodput-valid static rows carry a late ≥ 2 s collapse with the window at W. With it as a void, **every round-2 decision line D1–D6 reads as registered at ≥ 2 s**; at ≥ 1 s it makes MWT60 UNSCOREABLE and D6 on the MW machine NOT DECIDED (§9.1). The registered verdicts stand.
- **Next** (§9.3): decide the target machine (gate-on or gate-off) before deriving; then derive the window's provenance, a gain bounded by burst-scale smoothness, and the paper sentence first.

## 1. The sentence, the formula, its symbols and its shape

### 1.1 What the shipped law implements

```text
   shipped:   E_i = (I_i/W_i)·s_i + (½ + ε_i)·ŵ_i ,    c_i = E_i/ref + w_bw(δ)·r_i + V_i ,   P(i) ∝ exp(−c_i/T)
```

- **Its sentence** (K05 item 2): *the expected time for a symbol handed to leg i now to complete.* That is an arrival time.
- **Equalising arrival times across used legs** is Wardrop's first principle, the user equilibrium.
  - A symbol on a queued fast leg still arrives sooner than on the slow leg until the queue's wait reaches the one-way propagation gap.
  - So when the law builds c8's fast-leg queue it is doing what its sentence says. The spill queue is the law's equilibrium, not a malfunction.
- **The system optimum** minimises the total delay of all symbols, by equalising marginal rather than average costs (Beckmann, McGuire & Winsten 1956).
  - For a queue, the marginal cost of one more symbol is its own wait plus the wait it adds to the symbols behind it.
  - A self-optimising arrival joins a queue that the social optimum would keep shorter, and a toll of exactly that externality closes the gap (Naor 1969).
  - `sender-queue-law.md` §2.2 reaches the same conclusion for the sender's own queue from U = log x − δ·log d: a queue above what keeps the link busy buys no throughput **at any δ**. That makes the sender's own queue δ-free; it does not make the split δ-free, because feeding the slow leg trades latency for store (below, §9.2).
- **The scored target.** At a static store W the score is goodput, and by Little the carried rate is Σλ_i with Σλ_i·s_i(λ_i) = W − R. Maximising Σλ_i under that constraint gives, at every used leg,

  ```text
     s_i + λ_i · ds_i/dλ_i  =  const        (full echo loop, the no-reordering hold included)
  ```

  - This is the marginal loop cost. It is what the split-only bound of §3.3 solves on the measured envelopes.
  - The shipped law equalises an average **one-way** cost, so it is neither this nor its arrival-time analogue.
  - **Whose optimum this is.** It is the optimum of the simulator's score (rate at fixed store), not of paper §5.7's stated objective, completion time. Feeding the slow leg buys store at the price of per-symbol latency, and that is δ's trade, not a δ-free one. And ds/dλ is not observable to the engine. So this sentence is a **target** a law is scored against, not a law (§9.2).
  - Read off the envelopes (`chk1`), the marginal term λ·ds/dλ is lumpy, not a smooth function of the queue wait. On leg 0 it is 1.4–5 ms below 8 500/s, 23–99 ms at 9 160–9 720/s, and 420–2 470 ms past 9 800/s. On leg 1 most of it is the hold: 2–48 ms up to 1 780/s, where q = (ŵ − 50)⁺ is 0.
- **The toll below is a surrogate** for that marginal cost, kept on the shipped ½ŵ base: it prices only the network queue above a floor, by a queueing formula. The base is not changed. The toll on a full-loop base scores the same in the model (277.6, §4.1).

### 1.2 A candidate law: the marginal-delay toll

*Candidate sentence: each symbol goes to the leg where it costs the stream least: its own expected arrival there, plus the delay it adds to every symbol queued behind it on that leg.* This is a surrogate for §1.1's target, not the target itself.

**The formula.** Only the load term changes; the base, ref, T, w_bw·r and V are the shipped ones.

```text
   E_i  =  q_i + λ̂_i·q_i²  +  (½ + ε_i)·ŵ_i
   q_i  =  (ŵ_i − ŵ⁰_i)⁺          λ̂_i  =  I_i / s_i
```

**The marginal-delay part, and why it is not derived here.**
- For an M/M/1 queue with arrival rate λ and sojourn d = 1/(μ − λ), the delay one more arrival adds to the others is λ·∂d/∂λ = λ·d² (Kleinrock 1975). With the measured wait q in place of d it reads λ̂·q².
- That is the **stationary-mean** externality, an average over states. A placement decision is taken **conditional on the wait found now**. In M/M/1 the conditional externality is linear in q, with gain ρ/(1−ρ), and that needs a service rate μ that no symbol here sources.
- The plant is not M/M/1: a drop-tail FIFO behind a paced BBR sender, deterministic service, jitter without reordering.
- So λ̂q² is a modelling choice with the right sign and growth, not a derivation. The FORMULA-FIRST rule asks for provenance for every symbol, and this term has none beyond its analogy.
- **The own queue is counted 1.5×:** q in the load term, plus ½q inside ½ŵ (ŵ = ŵ⁰ + q). Either the base should read ½ŵ⁰ + ½(ŵ − ŵ⁰) and the load term ½q, or the 1.5 must be stated as part of the gain. Not fixed here: the model shows the gain, not the split between terms, is what matters (§4.1).

| symbol | meaning | provenance |
|---|---|---|
| ŵ_i | quinn's packet-timed smoothed RTT of leg i (`wire_rtt`), already the base's input | measured (paper §5.7 table). Live on an idle leg (quinn's own traffic), so q_i does not freeze |
| ŵ⁰_i | leg i's queue-free wire RTT **at the rate it carries** | **owed, and not identifiable from engine observables.** It is rate-dependent (the hold rises with rate), and an engine sees only the sum of hold and queue. quinn's `min_rtt` and BBR's RTprop are minima, below the mean under jitter. The simulator value (the loop top, below) is a harness artefact, known only because the harness's delay law is |
| q_i | the queue wait a symbol handed to leg i now meets in the network | derived: (I2) of `sender-queue-law.md` §2.1 (echo = wire + B/x) with the network part ŵ − ŵ⁰. It omits the sender-side dwell (B/x and the rest of s − ŵ), 1.6 / 2.6 ms median on legs 0 / 1 here (§4.4, and c1d in §1.3) |
| λ̂_i | leg i's rate | measured: Little on the leg's own count. Honest only with E15's fix (`inflight-fix`). Round 2 read k₀ = I₀/(λ₀s₀) = 1.06–1.17, so λ̂₀ over-reads λ₀ by that factor |
| (·)⁺ | no negative wait | a clamp: **bind gauge owed** (the share of evaluations with ŵ_i ≤ ŵ⁰_i, per leg). See the rule-18 reading below |
| (½ + ε_i)·ŵ_i, ref, T, w_bw(δ)·r_i, V_i | unchanged | as shipped, with their recorded debts (K05: ε̂ under-read, the cold-r 10.0; K06: T = 0.15 underived, ref carries dwell) |

**The floor in the simulator.** The harness's legs delay each datagram one way by D + U[0, J), with no reordering within a leg (`sim_full_store.rs` header).
- So a datagram cannot overtake the one before it, and a leg's delay rises with its rate toward the top D + J: each datagram waits for the slowest one sent just before it. That hold is not a queue.
- **The model runs used the loop top 2(D + J), 16.0 / 50.0 ms,** the R̂ round 2's oracle window already uses (152.6 = 9 538 × 16 ms; 95.4 = 1 908 × 50 ms).
- **The trace (§8.2) shows both are high.**
  - The hold does not reach the top at these rates. Leg 0's forward hold is 5.6 of 6 ms, and its queue-free loop is ≈ 14.5 ms.
  - Leg 1's `wpl` (45.1–47.6 ms) never reaches 50, yet it holds 1.7–4.2 ms of link queue, so its queue-free loop is ≈ 43–46 ms.
  - So q = ŵ − 16 under-reads leg 0's queue by ≈ 1.5 ms, and q = (ŵ − 50)⁺ misses leg 1's queue entirely.
- **The measured unloaded floors (15.4 / 43.8 ms, the round-2 W 192 cells with that leg idle)** are nearer leg 1's truth than 50 is.
  - At those floors the open-loop toll charges leg 1 11–55 ms at W 288–320 (`floor4.out`, second table).
  - Part of that is queue, not phantom. The split between them is not identifiable from engine observables.
- **Floor sensitivity is two-sided** (`fluid4.out`, `chk1`). W₉₅ by leg-0 floor:

  | leg-0 floor (ms) | 15.0 | 16.0 | 16.5 | 17.0 | 18.0 |
  |---|---|---|---|---|---|
  | W₉₅ | 280.3 | 277.3 | 277.4 | 280.3 | 285.4 |

  At 18.0 it is worse than FWX (284.2). The fast leg's setpoint follows the floor 1:1 (s₀ at W 288: 18.6, 19.0, 19.5, 20.4 ms for floors 16.0–18.0). So the law's operating point is set by an input the engine cannot observe.
- The toll's open-loop charge on round-2 ticks is also floor-sensitive: 11–55 ms of phantom toll on leg 1 at the unloaded floors.

**The clamp, read as rule 18 requires** (`floor4.out`, loop-top floors):
- **Leg 1:** binds on 91–100 % of ticks at W ≤ 288 in every arm, and on 66–94 % at W 320. Over most of the range where the slow leg is being fed, its term is the constant 0.
  - This is the same finding as FWX's slow-leg excess clamp (≥ 86 %, §2.3), and it gets the same treatment: a degenerate-range defect finding that owes a ledger verdict. No verdict is pre-written here.
- **Leg 0:** binds on 45–59 % of ticks at W 192 and 4–19 % at W ≥ 256.

**What the formula drops.** The window W_i is no longer read by placement. K01's dishonest window leaves the price (Copa at `MAX_CWND` on 75–90 % of pinned VM ticks), and its seat moves to ŵ⁰.

### 1.3 Shape, read before any number

- **Units.** q in s; λ̂·q² is [1/s]·[s²] = s. E_i in s; c_i = E_i/ref dimensionless, as shipped.
- **Order in N.** Per leg: E_i reads only leg i's state. The only cross-leg quantity is ref = min_j s_j, unchanged from shipped. Evaluation is O(N).
  - **N = 1:** P = 1 whatever E holds (the softmax over one candidate). c2 and c3 are unchanged by construction. The `[ETA]` stamp reads the same E (`place_e`, one seat), so the stamp gauge changes at N = 1 too. The stamp feeds only gauges and the default-off X_i (§5.7), so no behaviour changes.
  - **N = 2, equal legs:** equal states give equal costs, so P = ½. Each c_i rises strictly with its own load wherever q_i > 0 (∂E/∂q = 1 + 2λ̂q > 0; ∂E/∂λ̂ = q² ≥ 0), so the one-crossing argument of §5.7 "Fixed point, c1d" still gives one fixed point, at ½.
  - **c1d: a predicted regression.** Paper §5.7 records c1d's legs at s ≈ 20–45 ms against ŵ ≈ 2–8 ms: its queue is sender dwell, which q_i does not read.
    - So q_i ≡ 0 on both legs, and the load term is ≡ 0 there. The split is held at ½ by symmetry alone, with no load feedback; the shipped term's feedback came through s (the dwell) and I.
    - Any asymmetry would go unanswered: a transiently slower leg, a receiver stall, unequal dwell. That is the behaviour `place_shifts_monotonically_with_load` and the 6/6 half of the water-filling test require (§6).
    - What would avoid it: pricing the sender-side wait as well, e.g. q_i = B_i/x̂_i + (ŵ_i − ŵ⁰_i)⁺, which needs B on the default path (K11). Not derived. Reading q from the echo s would price the dwell, but s freezes on an idle leg (§5.7's idle constraint).
  - **N = 3:** adding a leg adds one cost and changes no other leg's cost (except through ref, as shipped). Absolute anchor: c8's two legs plus a copy of the slow leg, fast queue 0.5 ms (state B of §6), gives P = (0.96244, 0.01878, 0.01878). The two copies split about what one slow leg took at N = 2 (0.01914): the toll has no path-count term.
- **Monotone** in each leg's own queue and rate, but not strictly monotone in I_i at q_i = 0. The shipped test `place_shifts_monotonically_with_load` sweeps in_flight at zero queue and asserts a strict shift, a lag-free response to load. That is a requirement the toll fails, not a pin of the retired law (§4.3, §6 item 8).
- **Continuity.**
  - In δ: E takes no δ, so c_i − w_bw(δ)·r_i is bit-identical at every preset and at ±2 %.
  - In ρ: not read.
  - Across rate crossings: when one leg's rate passes another's, nothing changes form.
  - At the floor: E is continuous, with a kink (slope 0 → 1) at ŵ = ŵ⁰. It is a clamp, not a branch, and it is gauged.
- **No branch** on a hint, δ, ρ, the path count, or a derived bit. No new constant beyond the M/M/1 analogy (§1.2); ŵ⁰ is an input (owed and not identifiable), not a tuned number.
- **But the mode-switch pattern, a concern recorded here.** Anchors B → C of §6 move P(slow) from 0.019 to 0.99998 over 1.5 ms of fast-leg queue, at a threshold the floor sets.
  - This is formally one continuous formula. Behaviourally it is a step: the slow leg is either unfed or takes nearly everything, and where the step falls is decided by an unsourced input that moves the setpoint 1:1 (§1.2).
  - The invariant forbids a behaviour step across a point. A law whose gain makes a step out of a threshold on an unobservable input is the same defect in continuous dress.
  - Any law here must show its share is a smooth function of the queue at the gain it ships with, over the floor's error band.
- **Idle.** The toll part is exactly 0 at I_i = 0 (λ̂ = 0). The wait q_i is not 0 at idle: an idle leg with a live network queue (cross traffic) pays it. §5.7's idle constraint was written against a frozen s_i, and ŵ does not freeze.
- **Gain, and the stability limit.** The toll's slope is dE/dq = 1 + 2λ̂q. It grows with the leg's rate as well as its queue, so the fastest leg gets the highest gain.
  - At c8's fast leg (λ̂ ≈ 10⁴/s) it is ≈ 20 at the model's setpoint (q ≈ 1 ms) and ≈ 41 at q = 2 ms. The excess form's slope is ≈ 2.5.
  - **The linearised limit.** Take the fast-leg queue as an integrator, dq/dt = (λ₀ − C₀)/C₀, with λ₀ = (1 − S)·Λ and S the softmax of the cost gap. A step in q reaches S after about one loop (srtt's EWMA plus the echo). The loop gain is then K ≈ (Λ/C₀)·S(1−S)·k/(T·ref) per ms, with k the slope; at c8, K ≈ 0.037·k per ms. Stability of an integrator behind a lag τ needs K·τ < π/2. With τ ≈ 17–25 ms that gives **k ≲ 1.8–2.5 per ms**, up to about 3 with a shorter effective lag.
  - **The limit is on gain × lag, and §8.3 bears that out:** the same law on the true backlog, read now, half a loop late and a loop late, holds at k = 1 and loses more with lag the higher k is (§8.3's control table). Every ŵ-driven law is a loop late, so every one oscillates in the screen.
  - **FWX's count is read now in the model,** so its τ is near 0 there and ×4–×8 stay steady. The same count read 17 ms late loses (×4: 0.982 → 0.773). The earlier reading here, "the input's lag decides, not the gain", was wrong too: both decide, through their product.
  - Paper §5.7 already records sub-250 ms share oscillation on the shipped law.
  - The static model cannot see any of this. The time-domain screen in §8 is the check.

## 2. Why round 2 came out as it did, from the formula

**What was registered before the data, and what is read afterwards.**

| Reading | Status |
|---|---|
| FW leaves the queue (pipe occupancy on both legs) | **Registered before data:** round 2's prediction V (FW LEAVES, FWX PARTIAL or REMOVES) and D4's LOAD-TERM FORM branch (`sim-c8-honest-inputs.md` §5) |
| FWX removes part | **Registered before data:** X1 crossover, X2 s₀ ordering, X3 S_FWX/model, all HOLD (§6) |
| FWX ≈ MW (D5) | **Registered before data** as a decision line; MW's 0.16× count as its cause is read here afterwards |
| T is not saturation-aware (§2.4) | **Post hoc.** Round 2 registered the opposite direction (prediction V: MWT30 and FWXT30 REMOVES, from fluid3) |
| The term-by-term decomposition, and "what holds the rest" (§2.5) | **Post hoc** |

- **D = logit within 1.3 ms** is a routing witness: it shows the law as coded produced the measured split at the median state. It is not a test of the law's sentence.

### 2.1 The cost gap, term by term (`decomp4.py`, medians over LATE ticks then rows, ms)

D = E₁ − E₀ is the cost gap; L_i the load terms; G = (½+ε₁)ŵ₁ − (½+ε₀)ŵ₀ the propagation gap; T·ref the softmax's width in ms.
- **The law routes as coded at the median state.** D equals T·ref·ln((1−S)/S) at the measured share S within 1.3 ms in every cell of every arm (W 256–336).
- The per-tick mean of the softmax over-reads S by 1.1–1.6× (Jensen over the tick spread), so the medians are the right closure. fluid4 uses them (§3).

| arm, W 288 | L0 | L1 | G | D | T·ref | logit at measured S | S |
|---|---|---|---|---|---|---|---|
| M | 3.7 | 0.2 | 12.6 | 9.4 | 3.30 | 9.1 | 0.059 |
| F | 7.1 | 2.0 | 13.8 | 8.6 | 3.22 | 8.2 | 0.073 |
| FW | 32.1 | 28.1 | 13.3 | 9.2 | 3.30 | 8.2 | 0.077 |
| MW | 13.5 | 4.9 | 14.6 | 6.2 | 3.00 | 6.3 | 0.109 |
| FWX | 8.4 | 0.0 | 14.3 | 6.3 | 3.08 | 6.9 | 0.097 |
| MWT30 | 12.0 | 6.8 | 15.5 | 10.5 | 5.70 | 10.7 | 0.134 |
| MWT60 | 10.6 | 10.1 | 17.5 | 17.1 | 10.80 | 16.9 | 0.173 |
| FWXT30 | 5.9 | 0.0 | 15.4 | 10.4 | 6.00 | 11.3 | 0.133 |
| FWXT60 | 3.9 | 4.4 | 16.8 | 17.6 | 11.40 | 18.5 | 0.165 |

### 2.2 Honest count plus honest window LEAVES the queue (FW)

Substitute the honest inputs into the shipped term: I_i = k_i·λ_i·s_i, and W_i = λ_i·R̂_i (the oracle is the queue-free pipe):

```text
   (I_i/W_i)·s_i  =  k_i · s_i² / R̂_i
```

- **On the fast leg the queue is read twice** (through I and through s). The term is ≈ 1.08·s₀²/16 ms: 26–42 ms at W 256–336.
- **On the slow leg** it is ≈ (λ₁s₁ + a₁)/95.4 × s₁ (a₁ = 11–16 symbols of the fixed count above λ₁s₁): the leg's own RTT times its fill. It is 22–38 ms as soon as the leg is fed, and it rises with its share.
- So feeding the slow leg raises its own price almost as fast as queueing raises the fast leg's. L1 − L0 ≈ −4 ms, and D stays at 8.7–9.5 ms, which is M's value (8.5–10.7).
  - FW's share curve sits on M's (0.077 against 0.059 at W 288), and its W₉₅ (318.7) is not separated from M's: LEAVES, as registered.
- **The pricing error is pipe occupancy charged as wait.** A leg carrying exactly its pipe pays a full extra loop. That is §3.4's reading of round 1, here checked on every cell.

### 2.3 The excess form removes part; MW lands in the same place by accident

- **FWX:** ((I − W)⁺/W)·s drops the pipe from both legs.
  - **On the slow leg the clamp binds at 0** on ≥ 86 % of ticks up to W 304 (the leg-1 excess is positive on 0–14 % of LATE ticks at W 192–304, `reg7.out` §5.11 readout). So over the deciding range the slow leg's load term is the constant 0: **a rule-18 finding, the term is degenerate over its operating range.**
  - On the fast leg the term is the queue's wait times (1 + q/R̂₀), plus a standing charge from the count's k₀ = 1.07–1.11 above the oracle (≈ 2 ms at zero queue). L0 = 6.4–12.2 ms.
  - D falls to 6.1–7.6 ms: the slow leg is fed at a smaller fast-leg queue (s₀ 20.5 against 22 ms at W 288).
- **MW:** main's count reads the slow leg at 0.15–0.18× its outstanding at W 192–336 (`reg7.out` count witness). L1 is 4–7 ms where FW's is 28, while the fast leg pays 13.5 ms. D = 6.2 ms, FWX's value.
  - The under-read removes the slow leg's pipe charge, which is what the excess form does on purpose. That is the reading behind D5 (FWX − MW = 0.4, not separated).
  - It also explains §7's reviewer note. The count fix restores the slow leg's pipe charge, so under the shipped form it cancels the honest window's gain. Only with the form changed (FWX) does the honest count stop costing.

### 2.4 Temperature does not remove it

T sets the softmax's width: T·ref = 3 ms at 0.15, 6 ms at 0.30, 11 ms at 0.60. It raises the slow leg's share at **every** load.
- **MWT60 at W 192:** S = 0.160 while the fast leg runs at λ₀ = 6 772/s with s₀ = 16 ms, far below its link; the slow leg carries 1 287/s at 48 ms.
  - At a static store each unit of rate on the slow leg costs about 3× the store of one on the unsaturated fast leg (48 against 16 ms of residence). So gp/ctl falls to 0.716 (FWX: 0.810).
- **At the crossing, goodput is flat in the split.** At W 304, gp/ctl is 0.948–0.957 across MW, FWX, MWT30, FWXT30 and FWXT60, with S from 0.113 to 0.164.
  - Hotter T moves the split along that flat top and adds the low-W loss above, so W₉₅ cannot fall by T.
  - At 0.60 the split is pinned near the slow leg's capacity share at every W (0.160–0.173), and the fast leg runs below its link up to W 336 (λ₀ 8 472/s at W 288). gp/ctl at W 288 is 0.891, and W₉₅ rises to 319.
- **The price is not saturation-aware.** It feeds the slow leg in proportion to a fixed cost gap, whether or not the fast leg has room.

### 2.5 What holds "the rest"

- **The propagation price.** Under FWX, G = 13.8–14.9 ms; at the loop tops, (½+ε)·(50 − 16) ≈ 17 ms.
  - The softmax needs T·ref·ln((1−S)/S) ≈ 6.4–6.9 ms for S ≈ 0.10–0.12.
  - So the fast leg must carry ≈ 8 ms of queue **charge** before the slow leg reaches that share.
  - Under the excess form that charge is ≈ (1 + q/R̂)·q plus the 2 ms count offset, so q₀ ≈ 4–5 ms: ≈ 40–50 symbols of store at 9 600/s.
- **It is not the softmax as such.** The softmax only converts the gap into a share. At any T the queue charge needed is G − T·ref·ln(…), and T cannot rise past ~0.3 without the low-W loss of §2.4.
- **It is not a loop on the srtt input, but the input does read the fast leg's own queue,** three times:
  1. **In the load term** (s₀, and through Little I₀). That is negative feedback: the cost rises with the queue (∂c₀/∂q₀ > 0, §5.7's one-crossing argument).
  2. **In ref = min s = s₀.** T·ref grows with the fast queue (MW: 2.85 → 3.30 ms from W 256 to 336). That **softens** the softmax and feeds the slow leg sooner: its sign helps, and it does not hold the queue.
  3. **In the base, through ŵ₀:** half the queue is charged as arrival.
  - None is a positive loop. The queue is priced, but at a gain of 1–2 per ms against a ≈ 15 ms gap. A law reading its own queue is what a congestion price must do; the defect is the size of the price, not the read.
- **What no state-blind split removes** (§3.2, §3.3): at W 304 every arm runs 14–24 symbols of fast-leg queue above that leg's measured delay-rate envelope, and R = 35–46 symbols of Little residual (holes and ACK runway, `sender-queue-law.md` (I1)). A split that feeds the slow leg only out of the fast leg's queue is untested against either (§3.3).

## 3. The model: fluid3's check, fluid4, and what it can certify

### 3.1 fluid3 against rounds 1–2

`fluid3.py` (`sim-c8-honest-inputs/fluid3.out`) was checked against round 1 before round 2 (−3.7 to +16.1). Against round 2 (`reg7.out`):

| arm | fluid3 W₉₅ | measured | residual |
|---|---|---|---|
| M | 322.0 | 324.8 | +2.8 |
| MW | 272.9 | 298.8 | +25.9 |
| F | 302.8 | 322.2 | +19.4 |
| FW | 316.3 | 318.7 | +2.4 |
| FWX | 283.9 | 299.2 | +15.3 |
| MWT30 | 250.8 | 305.4 | **+54.6** |
| MWT60 | 277.3 | 319.0 | **+41.7** |
| FWXT30 | 260.4 | 299.9 | **+39.5** |
| FWXT60 | 269.9 | 304.3 | **+34.4** |

**It fails.** It gets the direction of T wrong (predicted better, measured worse), and its MW residual is +26. Two structural causes are visible in `cells4.out`:
- **The slow leg has no cap and no queue in fluid3** (s₁ fixed at 47 ms). Measured λ₁ tops out at 1 890/s, and s₁ climbs to 54–80 ms near it (MWT60: 48 → 79.5 ms over W 192–448). fluid3's hot-T points sit above the slow leg's link ('*') and were still summed into its W₉₅.
- **The fast leg in fluid3 has a hard knee** (16.5 ms up to L₀, then a free queue). Measured s₀ rises before λ₀ saturates: 17 ms at 9 100/s, 19 at 9 540, 20.8 at 9 800.

### 3.2 fluid4: a measured plant, and the law at the median state

`fluid4.py` keeps fluid3's closure (the softmax plus Little at a static W; goodput = (λ₀ + λ₁)/C) and changes the plant.
- **Each leg's echo RTT is read off its measured delay-rate envelope.** That is the least echo RTT at which the simulator has carried that rate, over all 90 round-2 cells at W ≤ 448 (`cells4.out`). It is piecewise linear between corners and infinite past the largest carried rate (9 889 and 1 890/s).
- **Inputs, all measured on round 2:**
  - C = 11 319/s (gp/ctl = (λ₀ + λ₁)/C within ±0.01 on 83 of 90 cells, worst −0.034);
  - R = 38 (sensitivity 35/42);
  - local dwell s − ŵ = 1.6 / 2.6 ms;
  - counts k₀ = 1.08, a₁ = 15 (fixed); 0.53 / 0.17 (main count, window arms); 0.50 / 0.20 (M; its Copa windows 620 / 1 300 are round 1's `scw` medians, not re-taken);
  - floors 16.0 / 50.0 ms (§1.2).

**The check before any proposal:** reproduce all nine round-2 arms, including W₉₅ getting worse at T 0.60, and round 1's four.

- **The law side fits, in sample.** The plant's envelopes are built from these same cells, so the fit is not an out-of-sample test. Model share / measured share is 0.91–1.32 over all 54 cells at W 256–336 of the nine arms (`fit4.out`); the T 0.30 and 0.60 arms read 0.91–1.02. Model s₀ is within +0.4 / −1.4 ms of the measured, mostly below.
- **The plant side is optimistic on every arm.** Model W₉₅ (`fluid4.out`, R 38 [35, 42]) against measured:

  | arm | fluid4 W₉₅ | round 2 measured, residual | round 1 post hoc, residual |
  |---|---|---|---|
  | M | 309.1 [306.1, 313.1] | 324.8, +15.7 | 319.4, +10.3 |
  | MW | 281.1 [278.1, 285.1] | 298.8, +17.7 | 289.0, +7.9 |
  | F | 292.1 [289.1, 296.1] | 322.2, +30.1 | 316.9, +24.8 |
  | FW | 299.3 [296.3, 303.3] | 318.7, +19.4 | 312.6, +13.3 |
  | FWX | 284.2 [281.2, 288.2] | 299.2, +15.0 | — |
  | MWT30 | 278.5 [275.5, 282.5] | 305.4, +26.9 | — |
  | MWT60 | 280.4 [277.4, 284.4] | 319.0, +38.6 | — |
  | FWXT30 | 277.4 [274.3, 281.4] | 299.9, +22.5 | — |
  | FWXT60 | 278.0 [275.0, 282.0] | 304.3, +26.3 | — |

  - The residual is +7.9 to +38.6 and always positive.
  - The model does not reproduce the ordering at the hot-T arms: it puts MWT60 near MW, and MWT60 measured 20 worse. **So fluid4 fails the check.** Its W₉₅ is a lower bound with a law-dependent offset, not a prediction. Its shares are in-sample fits; for a new law they are extrapolations.

**Where the offset sits** (`offenv4.out`). Store at the crossing cells: W = pipe on the envelopes + off₀ (fast-leg queue above its envelope) + off₁ (slow leg likewise) + R.

| W 304 | pipe | off₀ | off₁ | R | gp/ctl |
|---|---|---|---|---|---|
| M | 243.7 | 16.1 | 0.8 | 42.8 | 0.933 |
| MW | 245.0 | 17.1 | 2.6 | 39.5 | 0.956 |
| FW | 243.0 | 23.9 | 1.6 | 35.4 | 0.941 |
| FWX | 245.7 | 13.9 | 2.6 | 41.6 | 0.957 |
| MWT30 | 245.5 | 17.0 | 2.0 | 39.8 | 0.948 |
| FWXT30 | 249.2 | 14.8 | 0.9 | 37.8 | 0.956 |
| FWXT60 | 245.2 | 23.2 | 0.0 | 34.9 | 0.950 |

- Every arm carries 14–24 symbols of fast-leg queue above the least the simulator has shown at that rate.
  - At W 304 it does not follow the split (S 0.07–0.16) or the form.
  - At W 320 it does: 27.5–34.2 at S 0.085–0.103 (M, F, FW), against 20.8–23.8 at S 0.125–0.146 (FWX, MW, MWT30, FWXT30).
- It is queue at a given mean rate, so it comes from the time structure, which a fluid model does not hold. §8 traces it.
- Note that off₀ is read through s₀, which `[DIAG]` prints in whole ms (≈ 10 symbols at this rate), so the column is coarse.
- R (35–46) is not placement's either.

### 3.3 The split-only bound, and reachability

- **The bound.** The best split at every W, with both legs on their envelopes, gives W₉₅ = **277.0** [274.0 at R 35, 281.0 at R 42] (`fluid4.out`).
- **With round 2's residuals only** (the round being extended): the smallest, FWX's +15.0, gives **292.0, r ≈ 0.63**. Round 1's smaller residuals (MW +7.9) came from a different control and seeds, and are not used to widen the band.
- **r ≥ 0.7 needs W₉₅ ≤ 288.4.**
  - That is ≈ 11 symbols below FWX's 299.2 at the same goodput, ≈ 1 ms of s₀ at 9 600/s.
  - 1 ms is s₀'s log resolution (`[DIAG]` prints whole ms).
  - It is also below the across-arm spread of R (32–46) and of off₀ (12–24) at the crossing.
  - A law could reach the line by a change no split-level readout can resolve, and fail to by noise in terms no split moves.
- **The model-free reading.**
  - Across all nine round-2 laws, gp/ctl at W 288 peaks at 0.937 (MW, S ≈ 0.11) and falls away on both sides: M 0.921 at S 0.059; MWT60 0.891 at S 0.173. r ≥ 0.7 needs 0.95.
  - At W 304 every arm with S in 0.11–0.16 reads 0.948–0.957.
  - **State-blind share-raising is exhausted; the split axis is not.** The laws seen span the share range, and the best is 1.4 % short. But they raise the share whatever the fast leg's state. `deficit.py` (→ `deficit.out`, on `cells4.out`) reads each arm's per-leg rate at W 288 against its own W 2048:

    | Arm group, W 288 | fast leg / own W 2048 | slow leg / own W 2048 | deficit /s (fast, slow) | slow leg's part |
    |---|---|---|---|---|
    | T 0.15 (M, F, FW, MW, FWX) | 0.98–1.00 | 0.40–0.67 | −29…205, 560…910 | 77–103 % (M over 100 %: its fast leg beats its own control) |
    | T 0.30 (MWT30, FWXT30) | 0.95 | 0.77–0.79 | 502–534, 366–414 | 42–44 % |
    | T 0.60 (MWT60, FWXT60) | 0.90–0.91 | 0.92–0.95 | 861–971, 90–145 | 8–14 % |

    - At T 0.15 the loss is almost all on the slow leg. Hot T raises the slow share only by taking rate off the fast leg: the summed deficit stays 725–1 060/s (W 288; W 304 is the same shape).
    - What is untested is a split that feeds the slow leg **only out of the fast leg's queue**, so the fast leg keeps its rate. No round-2 arm does that, so the round cannot bound it.
- **The envelope is the minimum of the same data,** so the split bound is not a floor for a law that changes the time structure. Whether any placement law does is an open question for §8, not a claim of this section.

## 4. The candidate: the marginal-delay load term (the toll)

### 4.1 What the model does and does not pick out

- **Fewest moving parts among the forms tried.**
  - It changes one term of E; the base, ref, T and the burden stay.
  - It removes one dishonest input from the price (the window) and adds one owed input (ŵ⁰).
  - It keeps the count (via λ̂), which needs E15's fix, as every honest-input arm did.
- **The model identifies gain, not the toll's form** (`fluid4.out`; variants from `chk2.py`, all at fixed count, floors 16.0 / 50.0, T 0.15, R 38):

| law | model W₉₅ | comment |
|---|---|---|
| shipped (FW) | 299.3 | pipe occupancy on both legs (§2.2) |
| load term 0 (only ½ŵ prices the queue) | 351.7 | the limit B/x takes where the queue sits on the link. K05's law itself was not modelled (§4.4) |
| honest wait, no toll: q (linear, k = 1) | 301.0 | the arrival-time law with honest parts, gain 1 per ms (1.5 with the base's ½q) |
| linear k·q, k = 2 / 3 / 5 | 286.8 / 284.3 / 279.2 | |
| **linear 10·q** | **277.2** | at the split-only bound, with no λ̂ and no queueing formula |
| linear k·q, k = 20 / 40 | 280.7 / 281.5 | overshoots: feeds the slow leg too early |
| excess form (FWX) | 284.2 | gain ≈ 2.5 per ms (q·(1+q/R̂) plus the count offset); slow-leg term degenerate |
| **toll q + λ̂q²** | **277.3** | |
| q + 3q³ (ms) | 277.3 | |
| toll on a full-loop base (1 + ε)·ŵ | 277.6 | |
| toll, T 0.075 / 0.30 | 277.1 / 279.5 | the split depends little on T at W ≥ 256 |
| toll, floors 15.4/43.8, 15.0/50.0, 17.0/50.0, 18.0/50.0 | 277.8, 280.3, 280.3, 285.4 | two-sided floor sensitivity (§1.2) |

- **What the table says.** Any law whose slope at the fast leg's setpoint is about 10 per ms reaches the bound: linear, quadratic or cubic, on either base. Slopes of 1–5 under-feed the slow leg; 20–40 over-feed it.
- **What it does not say.** It does not select the marginal-delay sentence, and it does not single out λ̂q². The static model cannot tell a sentence from a gain.
- **A linear 10·q has fewer moving parts than the toll:** no λ̂, no E15 dependence, and a slope that does not grow with rate. But it is a tuned constant with no provenance, which FORMULA-FIRST forbids.
- **Every slope that reaches the bound is 4–5× above the linearised stability limit of §1.3** (≈ 1.8–3 per ms). §8's time-domain screen decides whether the static ranking survives the lag.
- **"Honest wait, no toll" is worse than FWX,** though it is the honest arrival time. FWX beats it through two dishonesties that raise its gain (s/R̂ and the count offset). The data reward gain, and so far say nothing about which sentence supplies it.

### 4.2 What it is predicted to do (fluid4 state, `fit4.out`)

| W | 224 | 256 | 272 | 288 | 304 | 320 | 336 |
|---|---|---|---|---|---|---|---|
| S, toll | 0.036 | 0.091 | 0.117 | 0.136 | 0.153 | 0.160 | 0.161 |
| S, FWX | 0.029 | 0.067 | 0.087 | 0.108 | 0.123 | 0.136 | 0.143 |
| s₀ ms, toll / FWX | 18.3 / 18.4 | 18.5 / 19.4 | 18.5 / 19.8 | 18.6 / 20.1 | 18.6 / 20.5 | 19.1 / 20.8 | 20.0 / 21.8 |
| fast queue above 16.5 ms, symbols, toll / FWX | 16 / 18 | 18 / 28 | 19 / 32 | 20 / 35 | 20 / 39 | 25 / 42 | 34 / 52 |

- **The candidate's signature:** under the toll the fast leg's loop stays at 18.5–18.6 ms from W 256 to 304 while the slow share rises from 0.091 to 0.153. Under FWX the loop rises 19.4 → 20.5 ms over the same cells.
- **Measured W₉₅, if the static model held: 292.3–296.7**, the model's 277.3 plus round 2's oracle-input residuals (FWX +15.0 to FW +19.4), r 0.55–0.62: PARTIAL. Round 1's smaller residuals are not used (§3.3). The time-domain behaviour (§1.3, §8) is outside this band.
- **The gain over FWX is weak.** The model's −6.9 against FWX is the same size as its −6.8 for FWXT30, and FWXT30 measured +0.7.

### 4.3 What it does not do, and its risks

- **It is not certified at r ≥ 0.7 (§3.3),** and it is not shown to be the right sentence (§4.1). It was screened in §8.3 and failed there.
- **ŵ⁰ is owed.**
  - The engine has only minima (quinn `min_rtt`, BBR RTprop), which sit below the mean under jitter, and on a no-reordering link the right floor depends on the rate (§1.2).
  - A floor error δ moves the charge by the slope times δ, (1 + 2λ̂q)·δ, ≈ 20·δ at the setpoint. The setpoint itself follows the floor 1:1 (§1.2). With the measured unloaded floors it would charge the slow leg 11–55 ms of hold at W 288–320 (`floor4.out`).
  - ŵ⁰ is not identifiable from engine observables (§1.2), so this is not a gap a later input fills in the obvious way.
  - Not shippable until an honest floor exists. The same seat stood empty in the excess form (the honest window, K01).
- **Gain on a loop-late input (§1.3).** It oscillates in the time-domain screen and reads below FWX there, at the loop-top floors and at the traced ones (§8.3).
- **c1d (§1.3): a predicted regression.** q ≡ 0 where the queue is sender dwell, so the load term is ≡ 0 and the split has no load feedback.
- **It fails two existing requirements (§6).**
  - `place_shifts_monotonically_with_load` requires a lag-free response to load, with the heavy path largely abandoned. The toll does not respond to in_flight at zero queue.
  - The 6/6 half of `place_backlog_waterfills_proportional_to_capacity` requires water-filling between equal legs, which the toll does not do where q = 0.
  - These are requirements, not pins of the retired law. A build would have to meet them, not rewrite them away.

### 4.4 Against K05's recorded fix (I/W → B/x, under the hand-off gate)

This is a comparison by formula and scope; the extracts carry no B.
- **K05's load term is E_i = B_i/x̂_i + (½ + ε̂_i)·ŵ_i**, B_i the sender's staged backlog. Under the gate, B_i ≤ β_i, so the term is at most L_i ≈ 4–7 ms. The split is done by the gate's admission (hand to leg i only while B_i < β_i), not by the price: on the gate rows the slow-leg share is 0.164 (`store-coupling.md` R1.4).
- **On this machine (gate off, quinn BBR, queue on the link) it reads the local dwell** (s − ŵ: 1.6 / 2.6 ms on legs 0 / 1) and prices almost nothing that moves. Its limit there is the "load term 0" row of §4.1 (351.7, worse than main). That row is load term 0, not K05's law, which was not modelled.
  - K05 itself records B ≈ 1 where the queue sits on the link (c8 BASE leg 1).
  - So K05's fix is a gate-on result and does not transfer to the price on the gate-off machine.
- **Whether the two compose is asserted, not derived.**
  - The gate's admission B_i < β_i acts like an infinite-gain limit on a sender-side queue, and the toll prices the network part ŵ − ŵ⁰. That is an analogy.
  - Pricing q_i = B_i/x̂_i + (ŵ_i − ŵ⁰_i)⁺ with the toll would charge the gate's own reserve. The reserve is β₀ ≈ 63 datagrams, ≈ 6.5 ms at 9 600/s, so λ̂q² ≈ 10⁴ × (6.5 ms)² ≈ 420 ms. That is hundreds of ms for a queue the gate keeps on purpose. So the toll and the gate do not compose as written.
- **Moving parts.**
  - K05's route needs the gate (β_i from R_i, and L_i with the owner timer τ̂_o, ℓ̂ and p̂), `bbr_rs` so that the queue sits in the sender, and B on the default path (K11).
  - The toll needs one term and one owed input.
  - Both leave the fast leg a residual: the gate's reserve β₀ ≈ 63 datagrams (B averages ≈ batch/2 ≈ 13); the toll's off-envelope queue.

## 5. Simulator round 3: NOT READY (draft kept for the record; not registered, nothing run)

**Do not run this round as specified.** It must be revised before registration:
1. **The EQ arms are mis-specified.**
   - `FS_LEG1` = leg 0's parameters makes leg 1 a 16 ms-loop leg, but the env keeps leg 1's floor at 50.0 and its oracle window at 95.4.
   - They need `RWM_TEST_PLACE_FLOOR=16.0,16.0` and `RWM_TEST_PLACE_WIN=152.6,152.6`.
2. **The floor is untested.** Add floor-error arms, e.g. FWT with the leg-0 floor at −1 and +1 ms. The setpoint follows the floor 1:1, and its sensitivity is two-sided (§1.2).
3. **No arm separates gain from form.** Add a linear-gain control arm (a seam for k·q, k sourced before the round). Without it no line can attribute a result to the toll's sentence (§4.1).
4. **The target machine is not stated.** Either add a gate-on arm, or state that the round tests the gate-off machine only, where K05's route does not apply.
5. **P-flat and P-q read s₀, which `[DIAG]` prints in whole ms.** They need the per-leg `wpl_us` readouts.
6. **P-W's lower edge** must come from round 2's residuals only (292.3), not round 1's.
7. **The oscillation falsifier needs a sub-RTT share readout.** The 0.25 s `[DIAG]` tick cannot see a 20–100 ms cycle. It must also stand alone, not as a conjunction with P-W failing.
8. **D3's claim is withdrawn** (below).
9. **§8.3's screen ran: the toll oscillates and loses to FWX in the time-domain model.** No toll arm should run as specified. A round needs a law that passes that screen first.
10. **A source-collapse void is added** (§5.3 item 3, found post hoc on round 2: §9.1); its threshold is still a post hoc proposal.


### 5.1 The seam and the binaries

- **The seam:** `test_seams::place_toll`, on the existing seam line of `path.rs:443` so that no line moves; test-seams builds only.
  - `RWM_TEST_PLACE_FLOOR=<ŵ⁰₀>,<ŵ⁰₁>` (ms) replaces the load term by q_i, with q_i = (ŵ_i − ŵ⁰_i)⁺ and ŵ_i the `wire` argument.
  - `RWM_TEST_PLACE_TOLL=1` adds λ̂_i·q_i², with λ̂_i = in_flight/srtt.
  - The base (½ + ε)·ŵ is unchanged.
  - Witness line: `[PQSEAM] floor=<list> toll=<0|1> p<i>=<q>0>/<calls> t<i>=<toll>0>`.
- **Binaries.**
  - **m** = github/main (`2f6a2067`, which already carries the window and excess seams) plus the toll seam. It runs arm M.
  - **f** = `b2193de6` (on `github/sim-c8-honest-inputs-fix`: round 2's main plus `inflight-fix` plus the seams) with the toll seam merged in. It runs every other arm.
  - Between `02cf9213` (round 1's fidelity ref) and main, `raptorpath/src` differs only in `test_seams.rs` and the seam line, so witness I can pass.
  - Fresh target volumes. The identity rows run on the very binary that ran the grid (round 2's §7 deviation: a rebuild was not byte-reproducible).

### 5.2 Arms, cells, seeds

| arm | binary | env | load term | T |
|---|---|---|---|---|
| M | m | none | shipped (I/W)·s, main's count, Copa | 0.15 |
| FWX | f | `RWM_TEST_PLACE_WIN=152.6,95.4 RWM_TEST_PLACE_EXCESS=1` | excess (round 2's law, replication) | 0.15 |
| FWQ | f | `RWM_TEST_PLACE_FLOOR=16.0,50.0` | q (honest wait, no toll: attribution) | 0.15 |
| **FWT** | f | `RWM_TEST_PLACE_FLOOR=16.0,50.0 RWM_TEST_PLACE_TOLL=1` | **q + λ̂q² (the proposal)** | 0.15 |
| FWT30 | f | FWT's + `RWM_PLACE_T=0.30` | toll | 0.30 |
| EQ-FWX, EQ-FWT | f | FWX's / FWT's, plus `FS_LEG1` = leg 0's parameters (`100,2,6,0.0253,1250000,6.3`) | equal legs (link-queued; a symmetry check, **not** c1d, §1.3) | 0.15 |

- **N = 1** is not run: `sim_full_store` builds two legs. The N = 1 claim rests on the formula (§1.3) and the pin of §6.
- **Cells.**
  - Static W ∈ {192, 224, 256, 272, 288, 304, 320, 336, 384, 448} (`RWM_STORE_PATH_POOL` = W/2) for the five base arms, plus W 2048 for M and FWX (the control).
  - W 320 for the EQ arms.
  - The grid brackets the predicted band (292.3–296.7, §4.2; the draft's 285.2 used round 1's residuals and is superseded), the r ≥ 0.7 region (≤ 288.4) and the low-W cost (W 192).
- **Seeds.** 301–310 for every arm and cell. Fresh: 42, 7, 11, 101–108, 201–216, 221–224, 231–244 and 999 are used.
  - **Fixed n = 16** for M, FWX and FWT at W 272–336, and for M and FWX at W 2048 (seeds 311–316), registered now and not triggered by voids.
  - Top-up seeds 321–324, one round, at any cell where an arm has n < 8, for every arm in that cell.
- **Rows:** 5 × 10 × 10 + 2 × 10 (W 2048) + 3 × 5 × 6 + 2 × 6 (W 2048 extension) + 2 × 10 (EQ) + 2 identity = 644. About 1.4 h at round 2's 7.7 rows/min. No VM.

### 5.3 Void classes, in order, applied before any scored field is read

1. **NO_DATA:** `[FS] outcome` ≠ `client_ok`.
2. **LOST-PATH (named, row level, new).** Either of:
   - `[FS] outcome=virtual_limit` with leg 0's `sp` frozen (round 1's class);
   - a completed row whose LATE `[DIAG] win=O/C` reads C = W/2 on consecutive ticks spanning ≥ 2.0 s. That is one 2 s report tick, the cadence of the dead-path check (`net/tasks/report.rs`): the pooled cap counting one live path (round 2 §6.6).
   - Decided from those fields alone. The row is void in every field, counted per arm and reported. It is not retried (deterministic per seed) and is never a cell void.
   - **Dry run on the round-2 tree** (`voids5.py` → `voids5.out`): the class takes 37 static rows. Afterwards **no** static-store witness failure is left, so the cell-void rule can no longer be reached by the halving.
3. **SOURCE-COLLAPSE (named, row level, new; found post hoc on round 2, §9.1).** A completed static row whose LATE `[DIAG] src=` stays below half the row's LATE median for ≥ 2.0 s of consecutive 0.25 s ticks **with the window still at W** (so LOST-PATH, which reads C = W/2, does not take it), not starting on the first LATE tick and not touching the last four (`outage3.py`'s rule; `posthoc9.py` applies it).
   - On round 2 it takes 43 of 928 goodput-valid static rows (33 with leg 0 alone going quiet, FWX W 304 s203's signature); FW carries 10, at ≥ 6 s all four at W 272–288.
   - Void in every field, counted per arm and reported, never a cell void.
   - **The 2 s threshold is a post hoc proposal,** to be registered with round 3 before its data. It was chosen after seeing round 2 (§9.1), and its one stated reason, that 1 s (90 rows) starts emptying cells, is a choice by outcome. It has no other provenance yet.
   - Order: this draft lists it before STALL and the static-store witness; `posthoc9.py` applied it after them. On round 2 that makes no difference (no void cells either way).
4. **STALL by kind** (`stall2.py`, unchanged from round 2 §5.3): late voids the row; pre voids its goodput fields.
5. **The static-store witness** on the survivors (C = W on ≥ 95 % of LATE ticks, W ≤ 448). A failing row is void; more than one in a cell voids the cell.
6. **n per cell and per field ≥ 8**, else that field is unscoreable in that cell.

### 5.4 Witnesses (an arm whose witness fails is UNSCOREABLE)

- **R (release identity):** `cargo build --release -p raptorpath` at both new refs gives the same `raptorpath` sha256 as at their bases (`2f6a2067`, `b2193de6`). Checked before any row.
- **I (identity rows):**
  - M W 320 s42 on m is byte-equal (`-c.log`) to the fidelity row.
  - FWX W 320 s201 on f has client `[DIAG]` lines equal to round 2's FWX W 320 s201 row (the new seam unset is inert).
- **Seams.**
  - `[PWSEAM]` and `[PXSEAM]`: on for FWX, off elsewhere, as round 2.
  - `[PQSEAM]`: on for FWQ, FWT and FWT30, with q > 0 on leg 0 in ≥ 5 % of calls at W ≥ 288, and (FWT, FWT30) toll > 0 likewise; `floor=-` and calls = 0 elsewhere.
- **T echo, gate-off, count fix:** as round 2 (`[PTSEAM]`, `[GATES] RWM_HOFF_GATE=0`, k₀ in 0.9–1.3 on the f arms).
- **Control pool:** the median goodput of every goodput-valid W 2048 row of **M and FWX** (16 seeds each), locked now, needing n ≥ 24. The toll arms are left out, as round 2 left out its untested law: at W 2048 the fast leg runs near 100 ms, where the toll's behaviour is unknown.

### 5.5 Scores and decision lines

- **Primary score: W₉₅** against the pooled control, with r(X) = (W₉₅(M) − W₉₅(X))/(W₉₅(M) − 272.8) and a joint bootstrap (2 000 resamples, seeded).
  - Verdicts are by round 2's `score3.classify`: REMOVES needs r ≥ 0.7, a lower bound > 0.3 and W₉₅ ≤ 313.7.
- **Secondary, scored as mechanism predictions (§5.6):** the share curves S(W), s₀ and s₁.
- **"Not separated"** throughout means the 90 % bootstrap interval of the difference contains 0.
- Every line reads only the arms it names, and a NOT-DECIDED never falls through.

| line | reads | statement |
|---|---|---|
| D1 | FWT, FWX | W₉₅(FWT) − W₉₅(FWX): wholly < 0 **THE TOLL NEEDS LESS STORE THAN THE EXCESS FORM**; wholly > 0 **MORE**; else **NOT SEPARATED** |
| D2 | FWT | REMOVES / PARTIAL / LEAVES the spill queue (the marginal-delay law, honest count, oracle floor) |
| D3 | FWQ, FWT | W₉₅(FWQ) − W₉₅(FWT) wholly > 0: **MORE GAIN THAN THE HONEST WAIT HELPS**; else NOT SHOWN. Without the linear-gain arm this line cannot attribute anything to the externality form (§4.1) |
| D4 | FWT, FWT30 | W₉₅ not separated, **and** \|S_FWT30 − S_FWT\| ≤ 0.01 at W 256–336 (twice round 2's per-seed share spread of ±0.005): **THE SPLIT DOES NOT NEED T** on this machine; else T STILL MATTERS |
| D5 | EQ-FWX, EQ-FWT | both shares' intervals inside 0.50 ± 0.03 (§38's share clause), and the goodput ratio EQ-FWT/EQ-FWX not separated from 1: **EQUAL-LEG SYMMETRY HOLDS**; else it fails |

### 5.6 Predictions (registered with their source; scored three-way: HOLDS / REFUTED / NOT SHOWN)

| # | prediction | source | refuted if |
|---|---|---|---|
| P-rep | W₉₅(M) in 318.7–336.5 and W₉₅(FWX) in 296.6–306.5 (round 2's intervals); shares within max(0.008, 15 %) of round 2 at ≥ 5 of 7 cells | round 2 | an interval wholly outside, or ≥ 3 cells outside |
| P-S | S_FWT/model in 0.80–1.35 at W 256, 272, 288, 304, 320 (model 0.091, 0.117, 0.136, 0.153, 0.160) | fluid4's law side (round 2: 0.91–1.32) | ≥ 3 of 5 outside |
| P-order | S_FWT > S_FWX at W 256–304, and S_FWQ < S_FWX at W 256–320 | fluid4 | the opposite shown at any of them |
| **P-flat** (the signature) | s₀,FWT(304) − s₀,FWT(256) ≤ 1.0 ms (model 0.1), while s₀,FWX(304) − s₀,FWX(256) ≥ 1.5 ms (round 2: 2.0) | fluid4, §1.2's sentence | FWT's rise > 2.0 ms |
| P-q | s₀,FWT(304) < s₀,FWX(304), s₀,FWT(304) in 18.5–20.0 ms (model 18.6, plus round 2's 0 to +1.4 ms model offset) | fluid4 | the difference wholly ≥ 0, or s₀,FWT(304) > 21 ms |
| P-W | (superseded: §4.2 now gives 292.3–296.7 from round 2's residuals only, and fix 6 above applies) W₉₅(FWT) in 285.2–296.7; W₉₅(FWQ) in 308.9–320.4 | fluid4 + the oracle-input residuals (+7.9 to +19.4) | the interval wholly outside |
| P-D1 | NOT SEPARATED or FWT < FWX (model −6.9; weak, §4.2) | fluid4 | FWT > FWX (wholly) |
| P-T | D4 holds; at W 192, S_FWT30 ≈ 0.047 against S_FWT ≈ 0.003 (the toll is 0 at low load, so T still spreads there) | fluid4 | D4 fails |
| P-EQ | D5 holds | formula (§1.3) | D5 fails |

**Registered readouts (not scored):**
- off₀ and R at W 288–320 per arm (`offenv4.py` on the new cells);
- **the oscillation readout:** per row, the standard deviation of the per-tick share (from `[C8CONV-S]` deltas) and s₀'s p90 − p50, at W 288–320;
- the `[PQSEAM]` clamp bind fraction per leg and W (rule 18; expected ≥ 0.9 on leg 1 at W ≤ 288, §1.2);
- gp/ctl at W 192.

**Falsifier of the form:** the oscillation readout of FWT above FWX's (interval wholly above 0) at every W 288–320 while P-W fails high. That would mean the gain is too high for its lagged input, and the form needs a dynamic term before any build.

## 6. Tests for a build (the seam round needs none beyond witness R)

All are absolute, at T = 0.15 and ε = 0 unless stated, in the shapes `scheduler/tests.rs` already uses (`set_rtt`, `prob_of`). Floors are 16.0 / 50.0 ms.

**The record of a withdrawn candidate, not a build plan.** The toll failed the screen (§8.3), and these anchors use the loop-top floors 16.0 / 50.0, which §1.2 shows are wrong (the traced queue-free loop is ≈ 14.5 ms, §8.2). Item 8 stays live: it lists requirements any law here must meet.

**Like K05's after review, these are build specs.** None compiles on main: each needs the floor input ŵ⁰, which main's scheduler does not hold. Each is marked by what it would read on main's term, (I/W)·s.

1. **`place_toll_prices_wait_plus_externality`** (red: main reads (I/W)·s). ŵ = ŵ⁰ + 2 ms, I = 200, s = 20 ms → load term 2 + 10 000 × 0.002² s = **42.0 ms ± 0.1 %**.
2. **`place_toll_is_zero_without_queue`** (red). ŵ ≤ ŵ⁰ → load term exactly 0 whatever I and cwnd hold (main: (I/W)·s > 0), and the clamp gauge increments by one per evaluation.
3. **`place_toll_c8_anchor`** (N = 2, red at B and C; leg 1 at s = 46, ŵ = 43.4, I = 0 in all three):
   - (A) leg 0 at s = 16.5, ŵ = 15.0, I = 171 (no queue): P(1) = **0.0032129**;
   - (B) leg 0 at s = 17.6, ŵ = 16.5, I = 180: P(1) = **0.0191370**;
   - (C) leg 0 at s = 19.1, ŵ = 18.0, I = 200: P(1) = **0.9999813**.
   - Each ± 1 % relative (C: 1 − P(1) within ±1 %).
4. **`place_toll_three_legs_no_count_term`** (N = 3, B plus a copy of leg 1; red): P = (0.962445, 0.018778, 0.018778) ± 1 %.
5. **`place_toll_single_leg_is_identity`** (N = 1; a pin, which main also passes): P = 1 at q = 0 and at q = 5 ms with I = 10 000.
6. **`place_toll_equal_legs_split_half`** (N = 2; a pin): identical states at any q give P = 0.5 exactly.
7. **`place_toll_is_not_a_dial`** (a pin; extends `scheduling_weights_are_the_dial_not_a_mode`): c_i − w_bw(δ)·r_i is bit-identical at Bulk, Auto and Realtime and at each ±2 %; there is no ρ input.
8. **Existing requirements the toll fails. Do not weaken them** (§4.3):
   - `place_shifts_monotonically_with_load` requires a lag-free response (strict in in_flight, read without waiting a loop for ŵ) and a heavily loaded path largely abandoned (p₀ < 0.1). At equal RTTs and zero queue the toll gives P = ½ at every in_flight. It fails both clauses.
   - `place_backlog_waterfills_proportional_to_capacity` has two halves.
     - The 8/4 half (equal fill fraction ⇒ balanced) pins the shipped occupancy fixed point, the one this work retires. It may be rewritten with an owner decision.
     - The 6/6 half (equal stock, unequal capacity ⇒ more to the higher-capacity path) is a requirement. The toll fails it at zero queue.
   - A build of any law here must pass both requirements, or bring an owner ruling that retires them with their reason.

## 7. Files (`docs/derivations/place-load-law/`)

- `mktree.py`: builds the round-2 scoring tree (§7's replacement applied) from `r2-extract.txz` (sha256 `adf24f70…205743d`) and `r7-extract.txz` (`3e8b1c5d…3f20cb`) into an empty directory; 2 336 files.
- `cells4.py` → `cells4.out`: per-cell medians (rates, RTTs, counts, gp/ctl, R) under `score3.load`'s voids.
- `decomp4.py` → `decomp4.out`: the cost gap term by term (§2.1), with the per-tick softmax and the leg-wise excess bind share.
- `fluid4.py` → `fluid4.out`: the model (§3.2), its round-1 and round-2 residuals, the candidates (§4.1), the split-only bound (§3.3).
- `fit4.py` → `fit4.out`: the model's shares and s₀ against round 2, and the state per W for the round-3 arms (§4.2).
- `offenv4.py` → `offenv4.out`: the store at the crossing cells split into envelope pipe, off-envelope queue and R (§3.2).
- `floor4.py` → `floor4.out`: the toll's clamp and its open-loop charge on round-2 ticks, at the loop-top and the measured unloaded floors (§1.2).
- `voids5.py` → `voids5.out`: round 3's void order dry-run on round 2 (§5.3).
- `chk1.py` → `chk1.out`, `chk2.py` → `chk2.out`: the review's checks, committed as run. `chk1` covers the floor sensitivity and the envelope's marginal cost; `chk2` covers the gain variants of §4.1.
- `trace8.sh`: the traced re-run of six round-2 rows (§8.1). `trace8.py` → `trace8.out`: where the fast leg's store sits, from the wire trace (§8.2). The traces themselves (64 MB a row) are not committed; they are reproducible from `b2193de6`, and the identity check of §8.1 ties them to the scored rows.
- `loop5.py` → `loop5.out`: the time-domain screen (§8.3).
- The review's second-pass checks, committed as run (each takes `.` or `cells4.out` / the tree as argument): `l5x.py`, `l5y.py`, `l5z.py` → `.out` (loop5 variants: out-of-sample FW, placed share, lagged count, present wait, estimate cadence, batches, window error, the gain × lag table); `deficit.py cells4.out` → `deficit.out` (§3.3); `outage3.py <tree> ../sim-c8-honest-inputs` → `outage3.out` (§5.3, §9.1).
- `posthoc9.py <tree> ../sim-c8-honest-inputs <s>` → `posthoc9-1s.out`, `posthoc9-2s.out`, `posthoc9-6s.out`: round 2 re-scored with the source-collapse void (§9.1). With the void off (`1e9`) it reproduces `reg7.out` line for line, witnesses R and I aside (carried).
- `trace8-identity.sha256`: the six traced rows' extracts (§8.1).
- **Run:**
  - `python -I mktree.py <dir>`;
  - then `python -I cells4.py <dir> > cells4.out`, and `decomp4.py`, `floor4.py` and `voids5.py` likewise;
  - `python -I fluid4.py > fluid4.out`;
  - `python -I fit4.py cells4.out > fit4.out`;
  - `python -I offenv4.py cells4.out > offenv4.out`.
- `fluid3.py` is unchanged.

**References.**
- M. Beckmann, C. B. McGuire, C. B. Winsten, *Studies in the Economics of Transportation* (1956): the system optimum as the equilibrium under marginal-cost prices.
- P. Naor, "The regulation of queue size by levying tolls", *Econometrica* 37 (1969).
- L. Kleinrock, *Queueing Systems*, vol. 1 (1975): the M/M/1 sojourn time.
- J. G. Wardrop, "Some theoretical aspects of road traffic research" (1952): the user equilibrium.

## 8. Where the rest sits, and the time-domain screen (post hoc, host only)

> **Qualifier (2026-12-03, `quinn-bhat.md`).** The periodic leg-0 near-stall after each 10 s ProbeRtt entry is sim-only: the sim's
> 1 ms clock caps quinn's b̂ at one packet per ms, so its ProbeRtt window is 4–6 datagrams (VM: 256–729). The
> decomposition and `loop5` stand for the simulator.

### 8.1 The traced rows

- **Six round-2 rows were re-run with the harness's per-datagram wire trace on** (`FS_TRACE=1`): FWX W 256 s201, W 288 s202, W 304 s201–s203, and FW W 304 s201.
  - Binary: `b2193de6` (round 2's f source), rebuilt in a fresh volume (`trace8.sh`), at round 2's ports and env.
  - No engine code: `FS_TRACE` only writes the trace the harness already records.
- **Identity.** Each row's `[DIAG]` extract (`slim.py` then `extract.py`) is byte-equal to the round-2 row's. So the trace is the trace of the scored row. The sha256 of the six extracts is in `trace8-identity.sha256`; `sha256sum -c` against the round-2 tree (`mktree.py`) passes for all six.
- The `[DIAG]` fields that matter here are in the full logs, not the extracts:
  - `wpl_us`, the wire SRTT in µs;
  - `qcwnd`, quinn's window.

### 8.2 The fast leg's store, decomposed (`trace8.py` → `trace8.out`)

The script rebuilds the sim link's `next_free` exactly from the TX lines (`sim.rs`). So each datagram's link queue wait is exact, and the rest of its one-way delay splits into D and hold (jitter plus the no-reordering clamp).

Leg 0 in **FWX W 304 s201**, LATE means, in symbols (ms × carried rate 9 533/s). The parts sum to λ₀·rtt₀ ≈ 210:

| Part | sender dwell (rtt − wpl) | link queue | ser | D | fwd hold | return one-way | residual (ACK delay, sample offsets) |
|---|---|---|---|---|---|---|---|
| symbols | 21.6 | **61.8** | 0.9 | 19.1 | 53.6 | 64.6 | −11.9 |
| ms | 2.26 | **6.49** (p90 10.6) | 0.10 | 2 | 5.62 | 6.78 | −1.25 |

**The fast leg carries a standing link queue, and it grows with the fast leg's utilisation.** Across five of the six rows (FWX W 304 s203 is set apart below):

| Row | link queue | fast-leg hand-off rate (outside ProbeRtt seconds) |
|---|---|---|
| FWX W 256 | 4.7 ms | 94–98 % of the link |
| FWX W 288 | 5.5 ms | 93–98 % |
| FWX W 304 (s201, s202) | 5.8–6.5 ms | 94–100 % |
| FW W 304 | 7.3 ms | 97–100 % |

- **FWX W 304 s203 is a different row.** Its leg 0 carries nothing for 6 s from ≈ 41 s, after a ProbeRtt entry: the lost-path chain of `sim-c8-honest-inputs.md` §6.6, recovering just inside the 6 s dead-path timer, so no void class takes it.
  - Its means (leg 0 at 7 837/s; leg-1 share sd 0.35 with r 0.91) are dominated by that outage. They are reported in `trace8.out` and left out of the readings here.

That is 45–72 datagrams. A static store fixes where the remainder sits: the mean queue is the store left over after both pipes, and the question is only which leg holds it.
- Most of it is already inside the delay-rate envelope, which is the least delay at a rate, not a queue-free one. off₀ (§3.2) is only the cell-to-cell excess above that envelope.

**The candidates, against the data:**

| Candidate | What the trace shows | Verdict |
|---|---|---|
| **Store-clocked bursts** (hand-off batches released by ACK arrivals; quinn's pacer burst) | Half of all 1 ms steps carry no leg-0 hand-off. The datagram-weighted burst is 37–41, at most 204–275. **97 % of leg-0 hand-offs fall in a step with an ACK arrival** (either leg), against 63–70 % of steps. ACKs arrive bunched too: 45 % of steps carry none, up to 19 in one, from the no-reordering hold on the return path. | **Bursts shown; whether they hold the queue is not shown.** The one smoothing run, the screen's pacing at 1.0 × the link, is confounded: it moves the ≈ 75 datagrams from the link into the sender, so the wire SRTT the law reads (ŵ₀) drops from 20.5 to 14.1 ms, and the law **lowers** the slow share (P 0.130 → 0.110) and goodput falls (0.940 → 0.922). That is the law reacting to a queue it can no longer see, not the bursts' cost. A run that smooths with the law's input held fixed is owed |
| **quinn BBR's gain cycle** | Leg 0's median `qcwnd` is 0.29–0.82 MB in five rows and 78.6 MB in FWX W 288 s202, and over 1 MB on 34–50 % of ticks, against a BDP of ≈ 0.2 MB: the window does not bind, so pacing does not hold the rate. 16 ms windows exceeding the link by 10 % make up 29–32 % (a pure 8-phase cycle gives 12.5 %), and the queue after them is only 0.5–0.7 ms higher. The queue's autocorrelation has no peak above r = 0.08 at 30–400 ms. | **Not shown as a periodic cause** |
| **ProbeRtt** | The queue is 0.3–1.5 ms lower in the second after each 10 s entry, flat otherwise. | **Small** |
| **Split oscillation** | Outside s203, the wire-level leg-1 share in 10 ms bins has sd 0.10–0.17, with an autocorrelation peak at 40–50 ms (r 0.29–0.71). That is leg 1's own ~47 ms loop clocking its sends: the wire shows sends, not decisions. Its correlation with the leg-0 queue 20 ms earlier is −0.02 to −0.23: the store coupling (a leg-1 burst takes store from leg 0), not a response by the law. | **Not resolvable from the wire.** `diag-tracing.patch` with `RUST_LOG` would not help: the scheduler emits no per-placement event (only control-message `debug!` lines), so a decision trace needs engine code. A fixed-S arm in a screen model can bound the split's share of the queue (not run) |
| **Simulator time step** (1 ms; all of a step's hand-offs queue behind each other) | 0.5 ms of the 6.5 | **Small, an artefact** |

**By timescale** (FWX W 304 s201, the link wait if each m-ms block's hand-offs were spread evenly):

| Timescale | ≤ 1 ms (step) | 1–4 ms | 4–16 ms | 16–64 ms | 64–128 ms | 128 ms–1 s | > 1 s |
|---|---|---|---|---|---|---|---|
| ms of the 6.55 | 0.50 | 0.86 | 1.10 | 1.91 | 0.93 | 1.22 | 0.03 |

- The other rows split the same way.
- These are open-loop counterfactuals: the wait the same hand-offs would meet if smoothed. Variation exists at every timescale from 1 ms to 1 s, and no periodic mechanism dominates.
- They do not say which timescale holds the store. At a static store the mean queue is set by the store, the pipes and the split; burstiness sets how often the fast link idles under it.
- **The floor.** On leg 0 the forward hold is 5.6 ms of a possible 6 (D + J = 8 ms one way), so the queue-free loop at this rate is ≈ 14.5 ms, not 16. q = ŵ − 16 under-reads the queue by ≈ 1.5–2 ms: another face of §1.2's unidentifiable floor.
- **R.** The trace does not tie datagrams to symbols, so R (35–46) is not decomposed.
  - An estimate, assuming each loss holds its symbol for one loop of detection plus one fast-leg repair loop: leg 0 loses ≈ 240/s (TRUTH loss 2.5–3.0 %) for ≈ 44 ms, ≈ 11 symbols; leg 1 ≈ 70/s (4.6–4.8 %) for ≈ 72 ms, ≈ 5.
  - So ≈ 16 of R is loss repair, and the rest is unattributed.
- **Reading for the law.** At a static store the fast-leg queue is where the store goes when the slow leg is not fed. A law cuts it only by feeding the slow leg more. §3.3 bounds that for state-blind shares only; feeding the slow leg out of the fast leg's queue alone is untested. A law reading a loop-late input cannot act on sub-RTT bursts at high gain (§8.3).

### 8.3 Time-domain screen (`loop5.py` → `loop5.out`; the review's variants `l5x.py`, `l5y.py`, `l5z.py` → `.out`)

**The model**, closed-loop at a static store, 1 ms steps:
- W − R outstanding datagrams (R = 38). Freed slots are placed by the law, one at a time or in hand-off batches.
- Per leg:
  - a pacer at 1.25 × the link, 2 ms deep;
  - a FIFO link;
  - D + U[0, J) one way, no reordering, both directions.
- The law reads EWMA (1/8) echo and wire SRTTs and the outstanding counts.
- An idle leg gets one probe per 20 ms outside the store; without it the high-gain laws lock a leg out on a frozen estimate.
- Floors are 16 / 50.

**Which lags are the engine's and which are assumed.**
- **The engine's:** the count is charged per symbol at hand-off (`scheduler/path.rs` `charge_in_flight`) and released per ACK batch (`net/control_msg.rs`, `release_in_flight(received_ids.len())`), so it rises with no lag and falls a loop late in batches. The SRTTs are EWMAs a loop late, sampled per ACK batch. The model samples per ACK; one sample per 26 ACKs moves FWX and excess ×4 by ≤ 0.001 and lin k = 1 (on ŵ) by +0.007 (0.917 → 0.924), and makes the toll worse (0.906 → 0.873) (`l5x.out` (5)).
- **Assumed:** the pacer (rate and depth), batch 1 for the main screen, the probe, the floors, and that the law reads its count with no further delay.

**What the model is fitted to, and what it is not.**
- **The calibration is one knob fitted on one moment:** the pacer rate (1.25 × the link), chosen so that FWX W 304's fast link queue is 63.7 datagrams against the traced 62. Nothing else is fitted.
- **gp/ctl is divided by the model's own W 2048 control (1.041).** That is a second constant. Undivided, the model over-reads round 2's FWX by +2.5 / +4.7 / +9.3 % at T 0.15 / 0.30 / 0.60 (the review's reading of `loop5.out`).
- **The S column is the time-mean placement probability, not the placed share.** At FWX W 304 it reads 0.130; the share actually placed is 0.106 (`l5x.out` (2)). Every S below is P unless it says "placed".
- **The T 0.60 failure has a mechanism:** the model's fast link runs at utilisation 1.000 at every law and W, and the model is too smooth. Its released share has 10 ms sd 0.04–0.06 at the steady laws against the traced 0.10–0.17 (§8.2), and its bursts reach ≤ 25 datagrams against the traced p99 of 75–83 (the review's reading of `trace8.out` and the model). So feeding the slow leg costs the model's fast leg nothing in idle time, which the plant pays.
- **Out-of-sample check (FW, the shipped form, not used in the calibration).** Model − measured gp/ctl at W 256 / 288 / 304 / 320 is +0.011 / −0.007 / −0.008 / −0.008, and the model's fast link queue at W 304 is 68 against the traced FW W 304 s201's 72 (`l5x.out` (1)). It passes at T 0.15, as FWX does.

**The check against round 2 (FWX, gp/ctl, model − measured at W 192–320):**

| T | Residual | Reading |
|---|---|---|
| 0.15 | +0.019 to −0.017 | |
| 0.30 | +0.004 to +0.031 | |
| 0.60 | −0.021 at W 192, **+0.028 to +0.077** at W 256–320 | **Fails, like fluid3 and fluid4:** the model under-charges feeding the slow leg |

That bias **favours** laws that feed the slow leg more. So a law it rates below FWX is rated generously.

**The screen (batch 1, gp/ctl at W 288 / 304 / 320; P over 10 ms bins):**

| Law | gp/ctl | P p5–p95 | Fast link queue | Slow-leg queue |
|---|---|---|---|---|
| FWX (excess) | 0.921 / 0.940 / 0.956 | 0.04–0.28 | 59–69 | 0.4–3.9 |
| honest wait, k = 1 | 0.909 / 0.917 / 0.918 | 0.00–0.41 | 62–78 | 3–13 |
| linear k = 2.5 | 0.843 / 0.840 / 0.832 | 0.00–0.69 | 53–66 | 22–38 |
| linear k = 10 (the static model's best) | 0.761 / 0.765 / 0.779 | 0.00–0.98 | 47–60 | 40–53 |
| **toll** | **0.870 / 0.906 / 0.914** | **0.00–0.66** | **23–26** | **33–45** |

- **The static ranking does not survive the lag.** Every law that prices ŵ oscillates between legs: the 10 ms P swings from 0 to 0.4–1.0, with cycles of 77–220 ms. Each loses 0.01–0.18 of gp/ctl against FWX.
- The toll does what its sentence says to the fast leg: it cuts that leg's queue to 23–26. But it moves more than that onto the slow leg, where a datagram of queue costs 5× the store.

**Gain × lag decides, not lag alone** (`l5z.out`; one model, so a reading of the model, not independent evidence). The same laws read the **true** backlog (pacer plus link, no floor), now, half a loop late and one loop late (W 304, gp/ctl):

| Law | now | half a loop late | one loop late |
|---|---|---|---|
| linear k = 1 | 0.942 | 0.934 | 0.922 |
| linear k = 2.5 | 0.980 | 0.948 | 0.804 |
| linear k = 10 | 1.000 | 0.832 | 0.667 |
| toll | 0.999 | 0.862 | 0.718 |

- Read now, every law is steady and the high gains reach 0.98–1.00. A loop late, the loss grows with the gain. That is §1.3's K·τ limit, not a property of ŵ.
- **The count is not exempt.** Excess ×4 on the count reads 0.982 read now and **0.773** read 17 ms late (`l5x.out` (3)). Its steadiness in the screen comes from the model reading the count with no lag.
- **The toll's rejection stands.** Its engine input (ŵ, s) is a loop late, and at that lag it reads 0.718–0.906 against FWX's 0.940.

**The excess ×k direction** (W 288 / 304 / 320):

| Law | gp/ctl | placed share (W 288 / 304) |
|---|---|---|
| FWX | 0.921 / 0.940 / 0.956 | 0.088 / 0.106 |
| excess ×2 | 0.940 / 0.962 / 0.981 | 0.107 / 0.127 |
| excess ×4 | 0.959 / 0.982 / 0.999 | 0.125 / 0.145 |
| excess ×8 | 0.974 / 0.995 / 1.000 | 0.138 / 0.156 |

- **That is not a result.** The gains (+0.02 to +0.06) are the size of the model's biases:
  - ×4–×8 **place** 0.125–0.156 of the symbols (their P reads 0.24–0.36; the earlier text compared that P with the T 0.60 failure and was wrong). The placed share is the range the T 0.30 arms measured (0.13–0.14), where the model over-reads by +0.004 to +0.031 after the control division and +4.7 % raw.
  - The model is too smooth (above), so it does not charge the bursts a fed slow leg brings.
- **It follows the window 1:1** (`l5y.out` (b)). A fast-leg window 10 % / 20 % high takes excess ×4 at W 288 from 0.959 to 0.940 / 0.920; 10 % low lifts it to 0.979. The setpoint sits where the count meets the window, so the law is as good as the window. The window is the owed honest window, K01; the screen used the oracle.
- **Hand-off batches break it** (`l5y.out` (a)). At batch 26, ×4–×8 read 0.923–0.960 with P sd 0.16–0.21 (×1: 0.886–0.904). At batch 64 they read 0.833–0.886, no better than ×1 (0.838–0.861): the gain is gone.
- **At the traced bursts it is step-like.** The fast leg's datagram-weighted burst is 37–41 (§8.2). At T 0.15 one nat of cost is 22.9/k symbols of excess (the review's arithmetic: T·ref over the excess term's slope per symbol), so one burst is 6.6 nats at ×4 and 13 at ×8: a burst flips the split. The same pattern §1.3 records for the toll.
- **k has no provenance.** ×4 and ×8 are screen points, not a derived gain.
- **It fails a requirement.** (I − W)⁺ is flat below W, so at zero excess it does not respond to in_flight, and fails the strict clause of `place_shifts_monotonically_with_load` (§6 item 8).
- **"The count, or the sender backlog B" splits by machine.** On the gate-off machine B ≈ 1 (K05: the queue sits on the link), so B prices nothing there and the count is the only hand-off-time input. On the gate-on machine the gate rows already sit at share 0.164 (`store-coupling.md` R1.4). Which machine is the target decides the input (§9.3).

**The traced floors do not rescue the toll.**

| Floors | Toll gp/ctl (W 288 / 304 / 320) | P sd |
|---|---|---|
| 14.5 / 44 (traced) | 0.907 / 0.920 / 0.942 | 0.19–0.21 |
| 16 / 44 | 0.914 / 0.931 / 0.943 | |
| 14.5 / 50 | 0.833 / 0.862 / 0.838 | |

- Still below FWX at every floor, and still oscillating. The linear laws read 0.83–0.91 at every floor tried.

**Robust to the assumptions tried.**
- Hand-off batches of 26 lower every law by 0.02–0.05 and keep the order.
- The toll's result holds with probes every 5 ms or none (0.910–0.911 at W 304) and at T 0.30 (0.907). At T 0.60 it reads 0.871, against FWX's 0.940.

**What it does not show.**
- Whether a ŵ-driven law with a slow enough correction can be stable and still reach the static split.
- Whether a law on a hand-off-time input keeps its gain under the plant's bursts, an honest window and the engine's batches.

**Verdict of the screen:** the toll is not a candidate for a simulator round in its present form, and neither is any ŵ-driven linear law. A high-gain price on the count is a direction, bounded by the caveats above, not a candidate. §5 stays NOT READY.

## 9. Post hoc re-read, the target, and the next step

### 9.1 Round 2 re-read with a source-collapse void (POST HOC; the registered verdicts stand)

- **The class** (`outage3.py` → `outage3.out`): a late run of `[DIAG] src=` below half the row's late median, with the window still at W, so LOST-PATH (C = W/2) does not take it. Among the 928 goodput-valid static rows: 90 at ≥ 1 s, 43 at ≥ 2 s, 14 at ≥ 6 s. At ≥ 2 s, 33 have leg 0 alone going quiet (FWX W 304 s203's signature, §8.1); FW carries 10, FWX 5, FWXT30 6, M 6, MW 1. At ≥ 6 s FW carries 4, all at W 272–288.
- **The re-read** (`posthoc9.py` → `posthoc9-<s>s.out`): `score3.score` unchanged, with the class as a row void in every field after round 2's own voids (93 / 44 / 15 rows at 1 / 2 / 6 s, share-only rows included; restricted to the goodput-valid rows the same rule gives outage3's 90 / 43 / 14). With the void off it reproduces `reg7.out`. **This is post hoc and not a result:** the threshold was chosen after seeing the data, and the registered verdicts are not replaced.

| Line | registered (`reg7.out`) | void ≥ 2 s (and ≥ 6 s) | void ≥ 1 s |
|---|---|---|---|
| D1 (F) | leaves | same | same |
| D2 (MW) | partly removes | same | same |
| D3 (FW) | leaves | same | same |
| D4 (FWX − FW) | LOAD-TERM FORM, −19.5 [−27.2, −12.5] | same, −19.6 [−25.6, −13.9] | same, −18.6 [−24.1, −14.5] |
| D5 (FWX − MW) | not separated, 0.4 [−3.6, 13.7] | same, 0.3 [−5.2, 12.8] | same, 0.5 [−2.9, 11.8] |
| D6, FWX machine | NOT T EITHER | same | same |
| D6, MW machine | T DOES NOT REMOVE IT | same | **NOT DECIDED** (MWT60 UNSCOREABLE) |
| Per-arm verdicts | MW, FWX, MWT30, FWXT30, FWXT60 PARTIAL; F, FW, MWT60 LEAVES | same; W₉₅ moves ≤ 2.7 (MWT30 305.4 → 302.7) | same, but MWT60 UNSCOREABLE |
| Predictions | R3 NOT SHOWN; rest as `reg7.out` | **R3 HOLDS** (F > M now shown at W 224); rest same | R1 M, R3, X1 UNSCORED; R2 NOT SHOWN; rest same |

- **No decision line reads differently at ≥ 2 s or ≥ 6 s.** The class is not what kept FW at LEAVES or any arm from REMOVES. Its only effect there is R3, a mechanism prediction, from NOT SHOWN to HOLDS.
- **At ≥ 1 s it costs scoreability, not direction:** cells fall below n = 8 (M at W 192, 224, 384; FWXT30 at 192, 384, 448; MWT60's deciding cells), and D6 on the MW machine can no longer be decided.
- §5.3 proposes 2 s for round 3; it becomes a registration only when round 3 is registered.
- **R3's flip rests on one row:** M W 224 s209 (7.0 s collapse) is the row whose removal shows F > M at W 224.

### 9.2 The target, and what paper §5.7 should say

- §1.1's equal-marginal condition is the optimum of the **simulator's score** (rate carried at a fixed store). Paper §5.7 states completion time as the objective. They differ exactly where this work lives: feeding the slow leg buys store and costs per-symbol latency.
- **That trade is δ's** (§1.1's δ-free claim covered only the sender's own queue, `sender-queue-law.md` §2.2). How a law should carry δ, if at all, is not derived here; a proposal would be one formula continuous in δ, per the no-mode-switch invariant.
- **It is a target, not a law:** ds/dλ is not observable to the engine (§1.1: lumpy, and dominated by the hold on leg 1). A law is scored against it in the simulator; it is not computed.
- The paper sentence this needs is owed with the derivation (§9.3); it is not written here.

### 9.3 Next step (in this order)

1. **This post hoc re-read** (§9.1): done; no decision line moves at the 2 s threshold.
2. **Decide the target machine before deriving.** Gate-off (quinn BBR, the queue on the link, B ≈ 1) and gate-on (the gate's admission does the split, share 0.164 on its rows) want different inputs: the outstanding count on the first, the sender backlog B on the second (§8.3, §4.4). Any count-price arm runs beside a gate-on arm, or the round states it tests gate-off only.
3. **Then derive, paper sentence first:**
   - the window's provenance: the law's setpoint follows the window 1:1 (§8.3), so the honest window (K01) comes before the gain;
   - a gain bounded by burst-scale smoothness: one traced burst (37–41) must move the cost by well under a nat, and K·τ < π/2 at the input's real lag (§1.3), with the input's lag taken from the engine (charge per symbol, release per ACK batch);
   - every symbol with its provenance, per FORMULA-FIRST.
4. **Screen before any round,** in a model with per-symbol draws (not the time-mean P), the traced burst sizes, and a window-error band of at least ±20 %; and only then specify round 3.
