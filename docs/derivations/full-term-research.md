# full-term-research: what modelling the path-full term properly would need (research note)

**Status:** note, 2026-12-08, no code. Owner: "we dont want random shit in our laws, but if they really exist we do
want to model them". Context: `turn-brake-dial.md` (S1's β = 4φ(1 − φ) and g = 1 − φ are declared, not derived) and
`turn-size-full-reading.md` (the full reading F, turn-free).

## 1. The proper form

The brake should read the real full state at every δ and cut by a derived price, not by a weight that is zero at
the named points by construction:

```text
   r_eff = r_law − F · max(0, r_law − r*_full(δ, inputs))       F = the full reading (1: the path is full)
   r*_full = the repair rate that maximises U = log x − δ·log d on a full path
```

With F = 0 (headroom) the law's rate stands; with F = 1 the repair rate is the one U prefers when each repair
symbol displaces a source symbol. No turn, no hint, no bump.

## 2. What it would move (both named points)

- **Auto.** Today the latch cuts on 0.998 of sends at saturation; F reads 0.943 (the drains between refusals). With
  r*_full ≈ 0 at δ = 0.5 about 5 % of sends regain repair: a small move, but a move of the named point.
- **Realtime.** Today the latch cuts on 0.006 of sends (one-symbol turns); F reads 0.95–0.97. Unless r*_full(50)
  is close to r_law, the brake cuts most saturated repair at Realtime, which is Fix A's direction (C1: repair → 0
  on a full link, delay 33 → 59 ms in the sim). How far it goes is exactly what r*_full must decide.
- So the proper form cannot meet "the named points do not move" unless the derived r*_full happens to reproduce
  today's latch at both, which there is no reason to expect. It is an owner decision on the derived numbers.

## 3. What would derive r*_full

1. **The displacement premise, measured.** Paper §6.8 asserts repair displaces source one for one on a full path.
   Measure the displacement ratio D = −Δ(source rate)/Δ(repair rate) at F = 1 and F = 0: c2 saturated and paced at
   70 %, sweeping a repair floor (`RWM_MIN_R`, the existing arm) at fixed δ. D ≈ 1 at F = 1 and ≈ 0 at F = 0 makes
   the throughput term x = C/(1 + D·r) a measured law rather than a premise. Sim first, then one VM stage.
2. **The delay term, smooth in r.** U needs d(r). The δ-seat attempt (`realtime-goodput-098.md` §9.4) used the p99
   recovery tail, which has a cliff where P_fec jumps near ε/(1 − ε), so the argmin over r jumps in δ (2 548 of 4 000
   input points). A derivation needs a d(r) with log d convex in r:
   - the mean in-order delay, E[d](r) = owd + P_unrec(r)·(resend round), with P_unrec from the shipped Gaussian
     P_fec, which is smooth in r; or
   - the first-order form r_sat − (1/δ)/((1 + r_sat)·L″), which §9.4 found continuous and within 3·10⁻⁴ of the
     argmin at δ = 50, but which reads 0.010 at Auto against 0.106 and needs a derived Auto-side bound.
3. **The optimum.** With x = C/(1 + D·r) and that d(r), r*_full solves D/(1 + D·r) = δ·(−∂ log d/∂r), continuous in
   δ when log d is convex. Every symbol then has a provenance: D measured, d(r) from the shipped P_fec and the
   measured resend round, δ the dial.
4. **Measurements owed before any build.**
   - D at F = 1 and F = 0 (sim, then VM), with the full reading as the execution witness.
   - d(r) on c2 at δ = 0.5, 5, 50 from the repair-floor sweep: does the measured mean delay fall smoothly in r, and
     where does it flatten?
   - The continuity map of r*_full over the §9.4 input grid (no jump inside ±2 % of any preset).

## 4. Recommendation

Keep S0 (the turn from the dial, today's latch) as the default. Do not ship S1/S2's declared weights. Open a node for
the derived full-path price (§3), with D measured first: if D is far from 1 on a full path, the premise of every
"repair displaces source" argument (paper §6.8, §3.3, the δ seat) needs revisiting before any price is derived.

## 5. Step 1: the displacement ratio D in the sim (registered before any row, 2026-12-08)

Branch `full-price-research` (from main `ea8a0dce`), test `raptorpath/tests/sim_full_price.rs`, reader
`docs/derivations/full-term-research/d_read.py`. The engine is main's; nothing is built into it.

**Method.** The repair floor `RWM_MIN_R` = r_f forces at least r_f repair per source symbol on top of the law (it is
applied after the clamp). Sweep r_f ∈ {0, 0.05, 0.1, 0.2, 0.3, 0.4}; per run read the data sender's source and repair
rates over the sending phase (t ≥ 2 s to the last tick at which the source total grew, `[DIAG] cum=`), in symbols
per second. Per cell and seed, D = −(slope of source rate against repair rate), least squares over the floors.

- The proactive-slot guard stops spending repair debt while the spare latch reads 0, so the floor reaches the wire
  only where the latch rarely binds: every cell runs one-symbol turns (the Realtime hint, or the Auto hint with
  `RWM_EMIT_BATCH=0`), where `spare_bind` is 0.005–0.08. The witness is the realised repair rate rising with r_f.
- **Cells** (c2, `bbr_rs` + the gate, ρ = 1, seeds 42 and 7):
  - full: `full_rt` (Realtime, 40 MB), `full_a1` (Auto, one-symbol turns, 40 MB), `fullnl_a1` (the same on the
    loss-free link, where every repair symbol is pure overhead); F = `full_share` ≈ 0.93–0.97 (the witness);
  - headroom: `head_rt`, `head_a1`, fed at 70 Mbit/s (30 MB); F = 0. Their source rate is the feed; repair at
    r_f ≤ 0.3 adds at most 0.3 × 70 = 21 Mbit/s, inside the 100 Mbit/s link, so it should displace nothing.
- **Predictions:** D ∈ [0.8, 1.1] in the three full cells (one repair symbol takes one source slot; symbols are one
  size on a carrier); D ≤ 0.1 in the headroom cells for r_f ≤ 0.3 (r_f = 0.4 is reported only: 70 × 1.4 = 98 Mbit/s
  approaches the link). Reported beside it: in-order delay against the realised repair rate (direction only: the
  sim's delay witness failed on this cell family), the first data for step 2's d(r).
- **Decision:** D near 1 on a full path and near 0 with headroom confirms the displacement premise of paper §6.8
  (and §3.3), and step 2 (a smooth d(r)) follows. D far from 1 on a full path sends the premise back to the paper
  before any price is derived.
