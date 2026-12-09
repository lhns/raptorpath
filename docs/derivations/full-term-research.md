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

## 6. Step 1 results (2026-12-08, scored as registered; the lossy-link D values are superseded by §16: a `[DIAG]` counter artefact)

Build `6dc7e23e` (main's engine), Docker, 60 rows, every row `client_ok`. Rates over the sending phase, symbols/s.

| cell | seed | D, least squares r_f ≤ 0.3 (registered) | D, all floors | D, endpoints r_f 0.1 → 0.4 | src + cod over the sweep |
|---|---|---|---|---|---|
| `fullnl_a1` (full, loss-free) | 42 / 7 | **1.033 / 1.025** | 1.083 / 1.077 | 1.06 / 1.06 | 9 560–10 390 (constant: full) |
| `full_a1` (full, lossy, Auto, 1200 B) | 42 / 7 | **0.669 / 0.878** | 0.756 / 0.773 | 0.74 / 0.77 | 9 690–10 250 |
| `full_rt` (full, lossy, Realtime, 512 B) | 42 / 7 | **0.678 / 0.963** | 0.993 / 1.137 | 1.12 / 1.13 | 22 010–23 480 |
| `head_a1` (70 Mbit/s feed) | 42 / 7 | **0.000 / 0.000** | 0.000 / 0.000 | 0 | source fixed at the feed (7 712); the sum rises with r_f |
| `head_rt` (70 Mbit/s feed) | 42 / 7 | **0.000 / 0.000** | 0.495 / 0.468 | (0.4 fills the link) | source fixed at 18 450 until r_f = 0.4 |

- **Lines.** Headroom: D = 0 on every row (holds). Full: the loss-free cell holds (1.03, 1.03); the lossy cells hold on one
  seed of two each (full_a1 0.878, full_rt 0.963) and miss on seed 42 (0.67, 0.68). As registered the line holds in
  the loss-free cell and is mixed on the lossy link.
- **Why the registered estimator is noisy on the lossy link** [inferred from the rows]: below the law's own rate
  (about 0.10 at Auto, 0.19 at Realtime) the floor adds no repair, so the r_f ≤ 0.1 points move the source rate by
  noise with the repair rate fixed, and the slope is fitted mostly to that noise. The endpoint estimator (r_f 0.1 →
  0.4, where the floor binds) is stable across seeds: **0.74–0.77 at Auto, 1.12–1.13 at Realtime, 1.06 loss-free.**
- **What this says about the premise.** On a full path repair displaces source; with headroom it displaces nothing.
  The ratio is near 1 on a clean link but not exactly 1 on the lossy one, and it differs by carrier: a repair symbol
  costs about three quarters of a source symbol at Auto (1200 B) and about 1.1 at Realtime (512 B). The total
  (source + repair) rate is not constant there: at Auto it rises 3–5 % with the floor, at Realtime it falls about
  2 % above r_f = 0.2. So "one for one" is an approximation within about ±25 % on c2; a derived price should carry D
  as a measured input, not assume 1. The carrier difference is unexplained (candidates: how the controller reads
  loss masked by repair, and per-datagram overhead at 512 B); it is the next measurement before step 2.
- **The full-reading witness is not available on main** (`full_share` is a gauge on `brake-dial`, not merged); the
  rows show fullness directly instead: in the full cells the sum is pinned near capacity while the source falls,
  in the headroom cells the source stays at the feed.
- **d(r), first look (direction only).** In-order delay does not move with the repair rate in any cell: 27–35 ms in the
  full cells and 15–17 ms with headroom across r_f 0 → 0.3, until r_f = 0.4 fills the headroom cell (32 ms). On
  these cells extra repair buys no in-order delay in the sim; step 2 needs a cell where losses reach the in-order
  delay (a deeper loss or a slower resend round) before d(r) can be fitted.
- Raw: `scratchpad/dk5/out-fp1/` (not committed); reader `full-term-research/d_read.py`.

## 7. Step 1b: the carrier difference in D (registered before any row, 2026-12-08)

D at Auto (1200 B) is 0.74–0.77 and at Realtime (512 B) 1.12–1.13 on the lossy c2 link (§6). Three candidates, each
with its own observable; the cells separate the symbol size from the δ price, with one-symbol turns everywhere:

| candidate | what it predicts |
|---|---|
| H1 the sender's rate moves with repair (fewer holes and resends open the flow control, or the controller reads loss differently) | the client's wire rate (UDP bytes/s, from the socket trace) changes with r_f; D follows δ or the machine, not the size |
| H2 per-datagram cost differs between source and repair (QUIC packs two 512 B datagram frames per UDP packet at Realtime: a repair frame that does not pair costs a whole packet) | the wire bytes/s stay pinned at the link while the packet count and the packet-size modes move with r_f; D follows the size (512 B), not δ |
| H3 repair displaces resends as well as source | the resend rate (`[DIAG] retx=`) falls with r_f; D < 1 where resends are many |

Cells (`sim_full_price.rs`, `car_*`, seeds 42 and 7, r_f ∈ {0, 0.1, 0.2, 0.3, 0.4}, traces kept): the two
original carriers again (`car_a1`, `car_rt`), and the crossed pair `car_a1d50` (Auto hint, 1200 B, δ = 50) and
`car_rtd05` (Realtime hint, 512 B, δ = 0.5). Reader `full-term-research/carrier_read.py`, D by the endpoint estimator
(r_f 0.1 → 0.4, where the floor binds; §6 shows the registered least-squares form is noise-limited below the law's
own rate).

**Lines.** D follows the size if |D(car_a1d50) − D(car_a1)| ≤ 0.1 and |D(car_rtd05) − D(car_rt)| ≤ 0.1 (and follows δ if
the crossed cells swap). H2 holds if the wire Mbit/s moves by ≤ 2 % across the sweep in the full cells while the
packets/s or the size modes move; H1 if the wire rate moves by > 2 %; H3 if the resend rate falls by > 30 % from
r_f 0.1 to 0.4. More than one can hold.

## 8. Step 2a: a cell where repair moves the in-order delay (registered before any row)

On c2 the in-order delay does not move with repair (§6). Candidates for a cell where it should: deeper loss (GE 5 %,
mean run 2) and a slower resend round (40 ms one way), each full and with headroom (fed at 50 Mbit/s), Realtime hint
(`dl_rt`, `dl_hrt`, `sr_rt`, `sr_hrt`) and the Auto hint with one-symbol turns at deep loss with headroom (`dl_ha1`),
r_f ∈ {0, 0.1, 0.2, 0.3, 0.4}, seeds 42 and 7.

**Prediction.** With headroom, repair is free and recovers losses before a resend round, so the in-order delay falls
with the realised repair: at r_f = 0.3 at least 10 % below r_f = 0 in `dl_hrt` and `sr_hrt`. Full cells are reported (repair
also displaces source there). A cell that moves becomes step 2's d(r) cell; if none moves, the sim cannot fit d(r) on
these links and step 2 needs a VM cell or a different reading (the delay witness D0 of `realtime-goodput-098.md` §6.3
failed on this cell family, so sim delays are directions until a witness holds).

## 9. Check: did C1's Realtime delay rise come from the batching or the missing repair? (registered before any row)

C1 (batching at every δ) took Realtime repair from 0.178 to 0.009 and its in-order delay rose 33 → 59 ms
(`realtime-goodput-098.md` §6.1); on c2 the floor sweep (§6) moves no delay. Branch `fixa-delay-check` (from
`brake-dial`, research seams, test-seams only), `tests/sim_fixa_check.rs`: Realtime hint, δ = 50 (packer hold
1 ms, as C1), saturated c2, ρ = 1, 40 MB, seeds 42 / 7 / 1. Cells: `t1` (today), `t1_cap` (turn 1, repair capped
at 0.01), `t1_nb` (turn 1, latch off), `t64` (turn 64, the latch acting: C1), `t64_nb` (turn 64, latch off: batching
with repair kept), `t64_cap` (turn 64, latch off, repair capped at 0.01).

**Reading.** If `t1_cap` reads like `t64` (≈ 59 ms) and `t64_nb` like `t1` (≈ 30 ms), the missing repair caused the
rise. If `t64_nb` reads like `t64` and `t1_cap` like `t1`, the batching did. Delay is a direction (D0), so the line is
the ordering on the median of three seeds, with a 10 % margin.

## 10. Results of §7, §8 and §9 (2026-12-08, scored as registered)

Build `6ce4f7e7` (main's engine) for §7–8, 90 rows; `ff64f29a` (`brake-dial` + research seams) for §9, 18 rows; all
`client_ok`.

### 10.1 The carrier difference (§7; superseded by §16: at the socket D ≈ 1 on both sizes, the split was a `[DIAG]` counter artefact)

| cell | size, δ | D (r_f 0.1 → 0.4), seeds 42 / 7 | wire Mbit/s, r_f 0.1 → 0.4 | UDP packets/s | resends/s |
|---|---|---|---|---|---|
| `car_a1` | 1200 B, 0.5 | 0.739 / 0.771 | 101.8 → 102.4 / 102.5 → 102.7 | 10 141 → 10 175 / 10 213 → 10 213 | 147 → 16 / 134 → 32 |
| `car_a1d50` | 1200 B, 50 | 0.762 / 0.773 | 102.4 → 102.5 / 102.7 → 102.8 | 10 197 → 10 188 / 10 225 → 10 219 | 143 → 29 / 131 → 32 |
| `car_rt` | 512 B, 50 | 1.117 / 1.126 | 102.5 → 102.6 / 102.7 → 102.6 | 11 646 → 11 600 / 11 662 → 11 604 | 214 → 38 / 234 → 60 |
| `car_rtd05` | 512 B, 0.5 | 1.112 / 1.120 | 102.5 → 102.6 / 102.7 → 102.6 | 11 646 → 11 606 / 11 674 → 11 612 | 221 → 39 / 236 → 71 |

- **D follows the symbol size, not δ** (line holds): swapping δ moves D by ≤ 0.03 on both sizes.
- **H1 fails:** the wire rate is pinned at the link (≤ 0.6 % across the sweep) in every full cell; the sender's rate
  does not move with repair.
- **H3 holds:** the resend rate falls 76–89 % from r_f 0.1 to 0.4 on both sizes. At 1200 B, counting resends with
  source, repair displaces 0.81 symbols per symbol (`car_a1` seed 42: Δsrc −1 289, Δretx −131 against Δcod +1 744).
- **H2 is suggested, not shown:** at 512 B two symbols ride one UDP packet (the 1 100 B mode), and the packet count
  falls 0.4 % while the symbol count (source + repair + resend) falls 2.1 %, so bytes per symbol rise with repair (a
  repair datagram is larger than a source one, which costs more at 512 B). At 1200 B the same count moves the other
  way (−3 %). The `[DIAG]` symbol counts and the trace's packet counts disagree by up to 3 %, so the per-kind wire size
  needs a labelled reading (bytes by kind at the socket) before H2 can be scored.
- **So:** D ≠ 1 has two measured parts: repair also replaces resends (pushing D below 1), and a size-dependent
  per-datagram cost (pushing it above 1 at 512 B). A price must take D measured per carrier, or the symbol size must
  be one (the owner's one-size question) for one D to serve.

### 10.2 A cell where repair moves the in-order delay (§8 and §9)

- **§8 fails as registered:** with the floor, no cell moves its delay: deep loss with headroom 15–17 ms, slow round
  with headroom 80–81 ms, full cells within ±10 % across r_f 0 → 0.3 (the slow-round full cell rises at r_f = 0.4, when
  repair takes the link). The floor only raises repair above the law's own rate, and above it the delay is flat.
- **§9: the rise in C1 came from the missing repair, not from the batching** (Realtime, δ = 50, c2, medians of three seeds):

| cell | turn | latch | repair cap | coded share | in-order ms | goodput Mbit/s |
|---|---|---|---|---|---|---|
| `t1` (today) | 1 | on | – | 0.157 | 29.9 | 74.3 |
| `t1_nb` | 1 | off | – | 0.156 | 31.3 | 74.5 |
| `t1_cap` | 1 | on | 0.01 | 0.007 | **57.3** | 85.8 |
| `t64` (C1) | 64 | on | – | 0.009 | **62.3** | 85.5 |
| `t64_nb` | 64 | off | – | 0.158 | 31.4 | 74.5 |
| `t64_cap` | 64 | off | 0.01 | 0.007 | **62.1** | 85.5 |

  `t1_cap` reads like C1 and `t64_nb` like today: the batching (turn 64, the 1 ms packer hold unchanged) moves the
  in-order delay by ≤ 5 %; removing the repair doubles it. **The trade the owner was shown stands**: on a saturated
  Realtime link, repair buys about 30 ms of in-order delay at about 13 % of goodput.
- **So the d(r) cell is c2 itself, below the law's rate.** The floor could not show it because the law already asks
  for more repair than the knee; the repair cap (a research seam) can. The cap sweep (§11) fits d(r) there.

## 11. d(r) below the law's rate (post hoc: run after §10, not registered; an exploration for step 2's design)

`ff64f29a`, Realtime, δ = 50, c2, ρ = 1, 40 MB, the repair cap (research seam) at 0.005 … 0.12 and uncapped, saturated
and fed at 70 Mbit/s, seeds 42 and 7. Coded share is the realised repair (cod / (src + cod)).

| cap | saturated: coded · in-order ms (42 / 7) · goodput | headroom (70 Mbit/s): coded · in-order ms (42 / 7) |
|---|---|---|
| 0.005 | 0.006 · 55.5 / 83.7 · 85.8 | 0.007 · 27.1 / 26.0 |
| 0.02 | 0.016 · 53.1 / 53.6 · 85.4 | 0.013 · 25.4 / 22.7 |
| 0.04 | 0.033 · 53.4 / 42.7 · 83.9 | 0.030 · 20.9 / 24.2 |
| 0.06 | 0.049 · 30.9 / 41.0 · 82.8 | 0.056 · 17.2 / 17.6 |
| 0.08 | 0.063 · 38.3 / 33.8 · 81.7 | 0.062 · 17.5 / 16.6 |
| 0.12 | 0.097 · 29.9 / 33.4 · 78.8 | 0.099 · 16.0 / 15.8 |
| none (law) | 0.156 · 29.8 / 31.2 · 74.2 | 0.154 · 15.9 / 15.7 |

- **d(r) is a knee, not a slope.** In-order delay falls from about 54 ms (saturated) / 25 ms (headroom) to about 31 /
  16 ms as the realised repair passes roughly 0.05–0.10, then stays flat. The knee sits near the link's stationary
  loss (2.53 %) plus its burst variance, as the P_fec cliff of `realtime-goodput-098.md` §9.4 predicts; two seeds
  disagree inside the knee (0.04–0.06), so its position is ±0.02.
- **The law asks for about twice the knee here.** The shipped rate (0.155) sits on the flat part: above the knee each
  further 0.01 of repair costs about 0.75 Mbit/s of goodput on the saturated link and buys no delay. A derived price
  would set repair near the knee at Realtime (about 0.08–0.10 on c2), which is where δ's trade lives.
- **Consequence for step 2.** A smooth d(r) for the optimum must come from the knee's own shape (the mean recovery
  delay as P_fec(r) crosses the loss), not from the p99 cliff; the cap sweep is the cell to fit it in (finer caps
  between 0.03 and 0.12, more seeds), registered before rows.

## 12. Step 2b: the d(r) knee model and the derived repair rate (registered before any row, 2026-12-08)

**The model** (every symbol measured or shipped; nothing fitted except where marked):

```text
   P_fec(r) = Φ( √W · (r(1−ε) − ε) / √(ε(1−ε)(r + σ²)) )        shipped: raptorpath_math::p_fec_normal (paper §4.2)
   d(r)     = d_∞ + (1 − P_fec(r)) · T_arq,   T_arq = 1.5 · SRTT    a window that FEC does not clear waits one resend
                                                                    round (the shipped L_arq, paper §4.4)
   knee     = [r₅₀, r₉₀]: P_fec(r₅₀) = 0.5 (r₅₀ = ε/(1−ε)), P_fec(r₉₀) = 0.9
```

| symbol | provenance |
|---|---|
| ε, σ² | the netem cell's declared loss: c2 stationary 2.53 %, GE mean run 2, so q = 0.5, p = 0.013, σ² = 1 + 2(1 − p − q)/(p + q) = 2.90 (shipped `burst_variance_factor`) |
| W | measured: the median `[SPAN] a_star` of the cell's uncapped run, t ≥ 2 s |
| SRTT | measured: the median `[DIAG] rtt=` of the cell's uncapped run, t ≥ 2 s |
| d_∞ | measured: the uncapped run's in-order delay (the plateau; the one fitted offset) |

**The derived rate.** U = log x − δ·log d with x = C/(1 + D·r) (D measured per carrier, §10.1: 0.76 at 1200 B, 1.12 at 512 B):

```text
   r* solves   −d′(r)/d(r) = D / (δ·(1 + D·r))       on the upper side of the knee (the smooth branch)
```

and the goodput there, against the uncapped run: G(r*) = G(r_law)·(1 + D·r_law)/(1 + D·r*), r_law = the uncapped run's
realised repair per source.

**Cells** (`fixa-delay-check`, `sim_fixa_check.rs` `kn_rt` / `kn_a1`, Realtime δ = 50 / Auto δ = 0.5, one-symbol turns,
ρ = 1, c2, 40 MB): caps 0.02, 0.03, 0.04, 0.05, 0.06, 0.07, 0.08, 0.09, 0.10, 0.12 and uncapped; saturated and fed at
70 Mbit/s; seeds 42, 7, 1, 3, 5. The per-kind wire bytes (`[HOFF] kc=` / `kb=`, staged datagrams and bytes per kind:
first / resend / repair / control, a research gauge on that branch) are read over the sending phase for H2.
Reader `full-term-research/knee_read.py`.

**Lines.**
1. **Knee position:** the fitted knee (the smallest realised repair at which the median delay over seeds is at or below
   d_∞ + ½·(d₀ − d_∞), d₀ the median at the smallest cap) lies in [r₅₀ − 0.01, r₉₀ + 0.01] in at least 3 of the 4
   (carrier, feed) cells.
2. **Shape:** the model's d(r) is within ±25 % of the measured median delay at ≥ 70 % of the cap points.
3. **H2:** repair datagrams' staged bytes per datagram exceed first sends' by more than 1 % at 512 B (and the ratio
   explains D's excess over the resend-corrected 0.81 at 512 B within 0.1).
- **Prediction for step 2 (Realtime, δ = 50, saturated c2):** r* from the model with the measured inputs, and G(r*)
  against today's G at r_law ≈ 0.155. From §11's rows a rough expectation is r* ≈ 0.08–0.10 and G ≈ +6–8 %; the
  registered number is the model's, computed from the uncapped runs' inputs before the capped rows are read.
- **Decision:** lines 1 and 2 holding make the knee a model (step 2 then writes r* into the paper as a candidate law,
  continuous in δ by construction where log d is smooth); line 1 failing sends the model back (W or T_arq is not the
  right input).

## 13. Step 2b results (2026-12-08, scored as registered)

Build `5ed7404d` (`fixa-delay-check`: `brake-dial` + research seams and the per-kind bytes gauge), 220 rows, all
`client_ok`. Full output: `full-term-research/knee.out`. Realised repair r is cod/src per source (the law's unit).

| cell | W, SRTT | knee predicted [r₅₀, r₉₀] | knee fitted | shape within 25 % | r_law (today) | r* (derived) |
|---|---|---|---|---|---|---|
| Realtime, saturated | 201, 31.9 ms | [0.026, 0.051] | 0.043 **in** | 8 / 10 | 0.187 | **0.102** |
| Auto (1-symbol turns), saturated | 201, 30.6 ms | [0.026, 0.051] | 0.025 **in** | 7 / 10 | 0.099 | 0.075 |
| Realtime, 70 Mbit/s | 150, 15.9 ms | [0.026, 0.055] | 0.033 **in** | 7 / 10 | 0.179 | 0.113 |
| Auto (1-symbol turns), 70 Mbit/s | 117, 15.4 ms | [0.026, 0.059] | 0.030 **in** | 5 / 10 | 0.103 | 0.086 |

- **Line 1 (knee position) holds in 4 of 4 cells:** the knee sits where the shipped P_fec, fed with the link's loss
  and burst variance and the measured window, puts it.
- **Line 2 (shape) fails narrowly:** 27 of 40 points (68 %) against 70 %. Above the knee the model matches
  (±5 %); below it the model over-predicts the delay by up to 60 % (77 ms against 48–54 ms saturated): not every
  window FEC fails to clear waits a full 1.5·SRTT resend round. T_arq is the model's weak term.
- **Line 3 (H2):** a repair datagram is 13–14 bytes larger than a first send (1 237 against 1 224 B at 1200 B,
  +1.1 %; 549 against 536 B at 512 B, +2.5 %). The first clause holds; the second fails: +2.5 % explains about 0.03
  of D's 0.31 excess at 512 B. The rest is unexplained. A candidate is datagram pairing: two 536 B frames fit one UDP
  packet (the 1 100 B mode) and two 549 B repair frames may not. That needs a per-packet composition reading.

**The derived rate at Realtime (saturated c2), against today.** r* = 0.102 against the law's 0.187 (coded share
about 0.09 against 0.155).
- Goodput, predicted from D: G(r*) = 74.33 × (1 + 1.12·0.187)/(1 + 1.12·0.102) = **80.7 Mbit/s, +8.5 %**.
- Goodput, measured at the nearest caps: 80.6 at r = 0.083 and 79.1 at r = 0.108. At r* that interpolates to about
  79.5, so the prediction is about 1.5 % high.
- In-order delay at r*: about 33–34 ms against 29.4 ms (direction only). r* sits just above the knee, as the
  derivation puts it.

**A finding for the owner (direction only, sim delay).** The same derivation at the Auto price (δ = 0.5) gives r* ≈
0.075 on a full path. Today's Auto cuts saturated repair to about 0.012 (the latch at 64-symbol turns).
- In this sim, repair near the knee at Auto would trade about 5 % goodput for about a third less in-order delay
  (47 → 31–32 ms).
- U = log x − 0.5·log d prefers that trade: Δlog x ≈ −0.05, −0.5·Δlog d ≈ +0.20.
- So a derived price would move the Auto preset too. Paper §6.8's "c2 saturated: 0" is then not U-optimal on this
  cell, if the sim's delays hold on the VM. The sim's delay witness (D0) failed on this cell family, so this is a
  direction to check on the VM before any law change, not a result.

## 14. Step 2c: the derived hole wait (paper §4.4, "Research: the in-order delay of a window FEC does not clear")

The §12 model charged every FEC miss 1.5·SRTT, which over-predicted the delay below the knee by up to 60 %. The
paper now derives the wait: a hole's repair time T_h = (SRTT + t_rep/2)/(1 − ε) (one resend round, half the 2 ms
gap-report spacing, a lost resend repeats), holes at rate λ_h = (1 − P_fec(r))·x_src/W, and a source symbol's extra
wait E[(T_h − A)⁺] = T_h − (1 − e^(−λ_h·T_h))/λ_h, A the age of the newest earlier hole. No new constant.

**Re-scored on the stored §12 rows (post hoc: the model was written after those rows were read).** Shape within
25 %: **40 of 40** points (10/10 in every cell, against 27/40 for the fixed 1.5·SRTT). Knee in band 4/4 (unchanged).
The derived rate moves little: r* = 0.103 (Realtime, saturated), 0.069 (Auto, saturated), 0.111 and 0.074 with
headroom. The largest residual is the Realtime saturated plateau above the knee (model 29.5 ms against 32.7–36.6),
a tail the model leaves out. Output: `full-term-research/knee-hole-posthoc.out`.

## 15. Confirmation on fresh seeds (registered before any row, 2026-12-08)

The same cells, caps and build (`5ed7404d`), seeds **11, 13, 17, 19, 23** (none used before), the hole-wait model of
§14 with each cell's inputs from its own fresh uncapped runs.
- **Line A (shape):** within 25 % at ≥ 70 % of the 40 points (post hoc read 100 %).
- **Line B (knee):** fitted knee in [r₅₀ − 0.01, r₉₀ + 0.01] in ≥ 3 of 4 cells.
- **Line C (the derived rate):** r* within ±0.015 of §14's (0.103, 0.069, 0.111, 0.074).
- **Line D (the goodput prediction at Realtime, saturated):** the measured goodput at the cap nearest r* within ±3 % of
  G(r*) = G(r_law)·(1 + 1.12·r_law)/(1 + 1.12·r*), both from the fresh rows.

## 16. Step 1c: the carrier difference at the socket (a reading, not registered: run after §13)

**Per-packet composition at 512 B** (`car_rt` traces, §7 cells).
- The UDP payload modes are:
  - 1 105 B: two source frames of 536 B each, plus 33 B of packet overhead;
  - 1 118–1 119 B: one source frame plus one 549 B repair frame;
  - 563–580 B: a single frame, under 2 % of packets.
- Two repair frames (about 1 131 B) never share a packet, even at r_f = 0.4, when repair is 38 % of frames. The
  packets carry up to 1 226 B, so size is not what stops them. Repair is emitted at most one slot per source send,
  so a repair is always next to a source frame.
- So pairing wastes no capacity, and it does not explain D > 1 at 512 B.

**D at the socket** (`[HOFF] kc= kb=`, staged datagrams and bytes per kind). Floors 0.25 to 0.5 plus the uncapped law,
seeds 42 / 7 / 1, saturated c2, one-symbol turns.
- The staged total stays at 97.7–101.7 Mbit/s on every row: the path is full.
- First-send plus resend bytes against repair bytes, least squares over the five points:

  | symbol size | D in bytes | repair datagram larger by (§13) |
  |---|---|---|
  | 512 B | **1.046** | +2.5 % |
  | 1200 B | **1.020** | +1.1 % |

- **D in bytes is 1 plus the repair datagram's size excess, within the noise:** about ±2 % run to run in the staged total.
- The 0.75 / 1.12 split of §6 and §10.1 does not survive at the socket. It came from the `[DIAG]` symbol counters,
  which disagree with the socket's counts by up to 3 %. A price should read D at the socket. On a full path D ≈ 1
  plus the per-datagram excess of repair, which is 13–14 B.
- **Below the knee the path is not full.** From cap 0.04 to the uncapped law at Realtime, the staged total rises from
  95.4 to 100 Mbit/s while repair rises, so repair partly fills free capacity there (D 0.53–0.65). Holes stall the
  source through the ρ = 1 store. The full premise holds from the knee upward, which is where the derived rate sits.

## 17. The confirmation on fresh seeds (§15), scored as registered

220 rows, seeds 11 / 13 / 17 / 19 / 23, all `client_ok`. Output: `full-term-research/knee-confirm.out`.

| line | result | verdict |
|---|---|---|
| A, shape within 25 % at ≥ 70 % of points | 40 of 40 | **holds** |
| B, knee in band in ≥ 3 of 4 cells | 4 of 4 (fitted 0.026, 0.034, 0.033, 0.033) | **holds** |
| C, r* within ±0.015 of §14 | 0.103, 0.069, 0.111, 0.073 against 0.103, 0.069, 0.111, 0.074 | **holds** |
| D, Realtime goodput at r* within ±3 % of G(r*) | G(r*) = 74.47 × (1 + 1.12·0.188)/(1 + 1.12·0.103) = 80.8 Mbit/s; measured at the nearest cap (realised r 0.107) 79.2, −2.0 % | **holds** |

The hole-wait model (paper §4.4, research) holds on fresh seeds. At saturated Realtime the derived repair rate is
r* ≈ 0.10, against the law's 0.19, for about +6.5–8.5 % goodput and about +1–4 ms of in-order delay. In this
derivation D is the `[DIAG]`-based 1.12; at the socket it reads 1.05 (§16), which moves G(r*) down by about 1 %.

**With D read at the socket** (1.05 at 512 B, 1.02 at 1200 B; `D_RT=1.05 D_A1=1.02` in the reader): r* is unchanged at
Realtime (0.103 saturated, 0.112 with headroom) and moves by ≤ 0.004 at Auto (0.067, 0.069). G(r*) at Realtime,
saturated: 74.47 × (1 + 1.05·0.188)/(1 + 1.05·0.103) = **80.5 Mbit/s** (+8.1 %), 0.45 % below the D = 1.12 figure; the
measured 79.2 at the nearest cap is −1.6 % from it.

## 18. The VM knee session (`vm-knee-1`, frozen plan `vm-knee-plan.md`), read for step 2 (post hoc readings, not registered)

The session showed every stage, with no voids. Data: `scratchpad/rjres/kn/`. Readers in `full-term-research/`: `vm_paired.py` (each
arm paired with its own group's reference arm, since a group shares one netem seed), `vm_fit.py` / `vm_fit2.py`
(σ² fits, a bootstrap over groups, the r*(δ) sweep). Outputs: `vm-paired.out`, `vm-fit.out`, `vm-fit2.out`. The hole wait is evaluated with
`−expm1(−x)/λ`. The frozen scorer's `(1 − e^(−x))/λ` cancels when 1 − P_fec is one ulp, which is why its KA sim-constants rN line read
47.16 ms against d_∞ 36.32.

**Readings (medians; paired figures are median [min, max] over six groups):**

- **Realtime (KR).**
  - The knee is 0.069, inside the registered band [0.025, 0.072].
  - Uncapped: r 0.257, 68.6 Mbit/s, 34.4 ms.
  - Every cap is U-negative at δ = 50 against uncapped. The best is r12 (realised r 0.102): +2.6 ms [−4.2, +7.7], Δlog x +0.114, U −3.3 [−11.4, +6.2].
  - No arm sits between 0.10 and 0.257.
- **Auto, one-symbol emission (KA).**
  - The knee is 0.022, below the band.
  - Against r02 (r 0.007: 46.9 ms, 89.5 Mbit/s, the same as AD's shipped t64 at 47.8 / 89.5), r12 (r 0.085) reads U(δ = 0.5) = +0.092 [+0.035, +0.136], positive in all six groups. r08 reads +0.056 [−0.032, +0.149].
  - Only the uncapped law rate (r 0.191) is negative: −0.038.
- **AD (600 MB).**
  - t1 against t64: U −0.005 [−0.065, +0.100], a tie.
  - t1c02 equals t64 (+0.027 [−0.076, +0.090]): at low repair, the emission turn does not matter.
  - The shipped Auto's low repair (r 0.005) comes from the brake latch (`spare_bind` 0.99 at turn 64), not from the law.

**σ² is not identified at n = 6.** The fit is σ² = 2.90·g^α on the paired Δd, α from 0 to 3, bootstrapped over the groups:

| stage | best α | 10–90 % range | note |
|---|---|---|---|
| KR | 1.5 | [1.25, 2.0] | |
| KA | 0 | [0, 0.75] | 69 % of draws at the grid edge |

The two stages disagree. The two lowest caps miss by +4 to +11 ms at every α: the measured top delay is below the model's
d_∞ + T_h, the overlapping-hole limit the model states. A fitted α has no provenance either way. The engine's own
σ̂²_burst (GE estimator over datagrams, `fec_rate.rs` `rate_snapshot`) is the measured input, but no log prints it yet.

**r*(δ) is not continuous** (`vm-fit2.out`). The global argmax of U(r) = −log(1 + D·r) − δ·log d(r) jumps from 0 to 0.05–0.16
somewhere in δ 0.2–1; at α = 2 the jump lands on Auto's δ = 0.5. The cause is d(r)'s sigmoid in r: P_fec is cut to 0 below ε/(1−ε),
so U is not concave. The first-crossing scan hides the jump by flooring at ε/(1−ε) ≈ 0.026 for every small δ, which would
give Bulk 2.6 % repair. The measured d(r) is much smoother than the model's: KA falls roughly linearly from 47 to 34 ms.
A law built on this d(r) would step in δ, so it cannot ship as is (no-mode-switch).

Where r* lands at the named points, on the VM inputs (α 0 / 1 / 2):

| point | r* | measured |
|---|---|---|
| Realtime (δ = 50) | 0.10 / 0.158 / 0.26 | knee 0.069 |
| Auto (δ = 0.5) | 0.066 / 0.090 / at the jump | best arm 0.085 |

## 19. Step 2: the window failure share, and the priced rate (derivation; paper §4.4, "Research: the priced repair rate")

**F fits where σ² does not** (`vm_fit_ge.py`, `vm-fit-ge.out`). The hole wait is evaluated with F(r) = P(K > rW), exact for a Gilbert-Elliott
channel of mean bad run B datagrams, and fitted on the paired Δd:

| stage | best B | bootstrap range | rms | Gaussian's best rms |
|---|---|---|---|---|
| KR | 6 | [5, 6] | 2.75 ms | 3.0 |
| KA | 6–8 | [3, 20] | 2.86 ms | 5.5 |

Both stages agree, and the low-r miss is gone. B ≈ 6 sits at about 1.5–2 times the GSO factor (3.5 / 4.2). That is the netem skb run of
the sim's GE (mean 2 per packet), seen in datagrams. The engine measures this share directly (§4.3's failure statistic), so
the law takes F as a measured input, and σ² and B leave the delay model.

**Continuity** (`price_hull.py`, `price-hull.out`, `price_ge6.py`, `price-ge6.out`):
- **The plain argmax steps.** With the Gaussian at σ² = 2.9 on the VM's Realtime inputs, it jumps from 0 to 0.055 at δ ≈ 0.14.
- **The majorant makes U concave** (paper §4.4), so the argmax is unique and continuous. The steepness is bounded:
  |dr/d ln δ| = r + 1/D on a linear piece.
- **On the fitted F (B = 5–8),** a 2 % δ nudge moves r_U by at most 0.035 (Realtime inputs) and 0.010 (Auto inputs), at the onset (δ 0.22–0.30).
  The majorant's U loss is ≤ δ·0.023.
- **Smoothing P_fec over the ε̂ spread** is about W/N_est of the window variance, so it is negligible and dropped.

**Predictions on the VM inputs:**

| point | prediction |
|---|---|
| Realtime, δ = 50 | r_U ≥ r_law, so unchanged |
| Auto, δ = 0.5 | r 0.050–0.070, −3 to −5 % goodput, −15 to −18 % in-order delay, U +0.04 to +0.05 |
| Bulk | unchanged (r_law = 0) |
| δ → 0 | r_eff = min(r_law, spare), the shipped brake as a limit |

**Open:** d_∞, the in-order delay with no open hole, has no sender reading yet (paper §4.4).

## 20. Step 2 sim screen (registered before any row, 2026-12-09)

**Prototype.** `r_eff = min(r_law, r_U)` (paper §4.4), with F from the engine's own window loss mass and d_∞ := SRTT (a
declared stand-in for the screen only; the `[PRICE]` gauge prints it beside the receiver's in-order floor). The spare share is graded and measured: s = max(0, R_cc − x_wire)/x_src (the congestion controller's allowed rate against
the wire rate). It is not the gate's binary `spare_all()`, which reads ∞ at Realtime although repair there displaces source one for one
(VM: x_src·(1 + D·r) stays constant across the KR caps). 
It sits
behind the research seam `RWM_TEST_PRICED=1` (test-seams only; the release binary stays byte-identical).

**Amendment 2 (before any row).** The smoke row (au_b2, seed 42, no scored reading) showed the graded spare reads 0.30–0.78 on a
saturated cell: Σ cwnd/SRTT is the controller's window allowance, not the link's spare, and btlbw reads 8× the source rate on the VM.
The screen's P arm therefore prices with s := 0, a declared stand-in valid for its saturated cells only; `[PRICE]` prints
`s_cwnd`, `s_btl` as gauges. A measured spare share is the law's second open input, beside d_∞.

**Amendment 3 (before any row; research §21).** The rule is now the Gibbs mean at τ = 0.005 (paper §4.4), not the argmax of the majorant.
The reader `price_screen.py` predicts with the same rule. Two gauges are added to `[PRICE]`, `bind_law` and `bind_price`.
Registered expected binds on the screen cells (s = 0):
- `bind_price` ≈ 1 on Realtime, Auto and δ = 5, and 0 at Bulk.
- `bind_law` at Realtime: ≥ 0.8 at run 8, where the law binds, and ≤ 0.2 at run 2, where r_U binds.
- `bind_law` ≤ 0.2 at Auto (δ = 0.5), and 1 at Bulk.
These are reported, not scored.

**Amendment 4 (before any scored row).** The rows are 200 MB, not 40 MB. The smoke rows (seed 42; not scored) ran 3.5–4.3 s,
which leaves a reading window of 1.5–2.3 s after t = 2 s. The mass statistics' warm-up still covered 14–30 % of the reads there.
Lengthening the rows takes nothing away from them. Everything else is unchanged.

**Cells.** c2, saturated, ρ = 1, N = 1, 40 MB; seeds 42, 7, 1. Two loss shapes, `SIM_LEG0` mean run 2 (c2 as shipped) and mean
run 8 (about the VM's datagram run, §19). Arms M (seam off) and P (seam on). Hints:

- Realtime (δ = 50);
- Auto at the shipped turn (δ = 0.5);
- Auto at δ = 5;
- Bulk.

**Predictions** (computed by `price_screen.py` from M's own inputs per cell, before reading P: W, SRTT, x_src, ε̂ and
r_law = the median `[SPAN] rr=` of M (the law's own rate, read before the latch); s = 0 (saturated cells; P's `[PRICE] s=` is the witness, median ≤ 0.02); F exact GE at the cell's run, which is what the sim draws; D = 1.05 at 512 B, 1.02 at 1200 B):

| line | cell | holds if |
|---|---|---|
| S1 | Realtime, run 8 | r_U ≥ r_law: P's coded share within ±0.02 of M's, goodput within ±2 % |
| S2 | Realtime, run 2 | P's coded share within ±0.02 of the predicted min(r_law, r_U); P's goodput within ±3 % of G(r_eff) = G_M·(1 + D·r_M)/(1 + D·r_P) |
| S3 | Auto δ = 0.5, both runs | P's coded share within ±0.02 of the prediction; goodput within ±3 % of G(r_eff); in-order delay lower than M's (direction only) |
| S4 | Auto δ = 5, both runs | as S3 |
| S5 | Bulk, both runs | P's coded share equals M's (r_law = 0, so the min binds) |
| S6 | the law itself (unit tests in raptorpath-math) | ±2 % δ nudges at Bulk, Auto, Realtime and δ = 5 move r_U by ≤ 0.035; r_U non-decreasing in δ; r_U = s at δ → 0 (absolute, at s = 0 and s = 0.05); r_U = r_max-capped at δ → ∞; N = 1 and N = 2 absolute |

**Gauges** (each reported, never scored):
- `[PRICE]`: r_law, r_U, s, D, d_∞, F(r_eff), the majorant slope at r_U;
- the bind share of the min (which side binds);
- the share of reads where F was not yet valid (the mass statistics' 30-block warm-up), during which r_U falls back to r_law, the min's own value.

**Verdict.**
- **F-based delay model holds:** S1–S5 hold in ≥ 2 of 3 seeds each.
- **Refuted:** S1 or S2 fails on all seeds (the Realtime split between the two loss shapes is the model's sharpest prediction).
- **Defect, not a result:** any S6 failure.

## 21. Review of the priced rate as a formula (2026-12-09, before any screen row)

1. **x_wire must not contain the priced repair.** As first written, s read the law's own output. It is now
   s = max(0, C − x_base)/x_src with x_base = source + resend datagrams per second. C is still open (amendment 2): the screen uses s := 0.
2. **Bind gauges.** `bind_law` covers the min; `bind_price` covers (r − s)⁺. The expected binds per preset are registered in §20, amendment 3.
   At Realtime the margin is thin: r_U 0.257 (B = 6) and 0.244 (B = 5), against r_law 0.257. It is immaterial, at most 1.1 % in goodput.
3. **The concave majorant had no provenance, and is retracted.**
   - The price term −ln(1 + D·r) is convex in r. So the argmax of U jumps wherever h is nearly linear, and the majorant only makes those stretches linear.
     `price-hull.out` shows the same jump with and without it, which §19's continuity claim missed.
   - The chord is not attainable either: time-sharing two rates attains the mean of d, and −ln(mean d) ≤ mean(−ln d).
   - The rule is now the Gibbs mean (entropy-regularised choice) at a declared τ = 0.005. It is analytic and monotone in δ
     (dr/d ln δ = δ·Cov_π(r, h)/τ ≥ 0), and gives up at most 0.005 in U at the presets (`price_soft.py`, `price-soft.out`).
   - τ is a declared constant with no measured provenance, so it is listed as open.
4. **Continuity against the dial gate.** The gate's rule (1.5 × analytic slope × 2 % width; slope r + 1/D per unit ln δ) allows 0.057–0.074 in r at the presets.
   - Measured |r(1.02δ) − r(δ/1.02)|: Bulk 0; Auto 0.0025 (GE) / 0.0005 (Gaussian); Realtime 0.0015 / 0.0002.
   - The largest 2 % move anywhere on δ ∈ [0.003, 100] is 0.0017–0.0025.
   - The argmax version moved Auto by 0.010. That is inside the gate's tolerance at the preset, but it was a jump at δ ≈ 0.24, a step between presets.
5. **d_∞ := SRTT has no provenance.** It is fine for the screen. It is a **blocker** before any VM registration, as is the capacity C in s.
6. **The Realtime break-even δ** (`vm_breakeven.py`, `vm-breakeven.out`; paired per group, U(δ*) = 0, i.e. δ* = Δlog x/Δlog d):

   | arm | median δ* | per group |
   |---|---|---|
   | r12 (r 0.102) | **3.3** | 0.47, 0.70, 1.02, 5.6, ∞, ∞ (two groups where r12 was both faster and higher in goodput) |
   | r10 | 0.93 | [0.26, 1.46] |
   | r08 | 1.30 | [0.25, 4.35] |

   The ratio of medians gives 1.65 for r12. Above δ ≈ 1–3, the VM prefers the law's rate at Realtime.

   **The owner's 0.98** is Realtime goodput ≥ 0.98 of the legacy reference arm BL, measured in the same session. The paired
   same-session ratios are below 0.98:
   - rejoin-3 stage R: main (flip + T-send) S/BL 0.976, with 4 of 12 groups below 0.98;
   - flip without T-send: M/BL 0.964;
   - the stack sessions read alike.

   (An earlier cross-session reading of 1.001, KR's 68.61 against stack-session B's 68.55, is withdrawn. Sessions differ by more than the gap.)

   **The gap is about 0.4 %**: 0.98/0.976 = 1.0041. Its range across these readings runs up to 1.7 % (0.964). Goodput tracks the source share,
   G ∝ 1/(1 + D·r), from r0 = 0.257 (`rt098-gap.out`):

   | same-session S/BL | gap | r that reaches 0.98 | cut |
   |---|---|---|---|
   | 0.976 (main) | +0.41 % | ≤ 0.252 | 0.005 |
   | 0.970 | +1.03 % | ≤ 0.245 | 0.012 |
   | 0.964 (no T-send) | +1.66 % | ≤ 0.237 | 0.020 |

   **Which repair cut closes it.** A Realtime repair share 0.005 below the law's rate, about 2 % relative, closes main's gap.

   **Does the priced rate give it? Only if the measured F is short-run.** It depends on the burst length the measured F carries
   (Gibbs, τ = 0.005, KR inputs):

   | F | r_U at δ = 50 | closes the gap? |
   |---|---|---|
   | GE, B = 5 | 0.249 | yes |
   | GE, B = 6 (the fit) | 0.280 | no: r_law 0.257 binds; r_U = 0.252 needs δ ≈ 24 |
   | GE, B = 8 | 0.335 | no: r_U = 0.252 needs δ ≈ 9 |

   The knee fit cannot separate B = 5 from 6 (bootstrap [5, 6]). So whether the priced rate reaches 0.98 at δ = 50 sits on the edge of what
   the VM resolved. It is not a dependable fix for the 0.98 line.

   The cut the line needs is tiny: 0.005 in r, and in-order delay +0.1 ms on the model's flat tail. If the owner wants both the line and δ = 50,
   the honest options are:
   - (a) a slightly lower δ at Realtime, 10–24 by the fit;
   - (b) accept that U at δ = 50 rates the gap as not worth closing.

   Only a same-session legacy arm scores either option.

7. **τ's provenance (owed before the VM; the screen keeps the declared 0.005).** The Gibbs mean is exact for one model of the decision.
   If the engine's estimate Û(r) carries i.i.d. Gumbel noise of scale τ, then the argmax of Û is distributed as π ∝ exp(U/τ) (the logit choice law).
   With Gaussian noise it is the probit law, close to it. Under this route r_U is the mean of the decision the engine's own noisy argmax would take. τ then has a
   measured value: the standard error of a U difference over one decision window,

   ```text
      τ  =  sqrt( σ²(ln x̂) + δ²·σ²(ĥ) )
   ```

   - σ(ln x̂) is the relative noise of the source-rate estimate over the window.
   - σ(ĥ) is the noise of −ln d̂ that the window's F̂ (the mass statistic's counting error over its memory) and SRTT induce.

   Both are estimator outputs, with no new constant. τ grows with δ. At δ → 0 it is σ(ln x̂) > 0, so continuity holds everywhere.
   The derivation of σ(ĥ) from the mass statistic's counts, and the reading of both terms on the VM logs, are owed.
   Sensitivity on the VM inputs (`price-soft.out`): Auto at δ = 0.5 reads r 0.066 / 0.067 / 0.069 / 0.075 at τ = 0.002 / 0.005 / 0.01 / 0.02. Realtime is unchanged at every τ.
   Bulk is r_eff = 0 at every τ, because r_law = 0.

## 22. The step 2 sim screen (§20, amendments 1–4), scored as registered

48 rows: 4 hints × 2 runs × 2 arms × 3 seeds, at 200 MB, all `client_ok`. They were built from `priced-rate` f242dd27, with the release
binary identical to the parent's (85dee389…). S6 is the unit tests: all pass (±2 % gate at 0.005, 0.05, 0.5, 5, 50; monotone; δ → 0; the VM values).
Outputs in `full-term-research/`: `price-screen.out` (scorer), `price-gauges.out` (the P arm's own `[PRICE]` medians), and
`price-screen-rows.out`. Raw logs are in `scratchpad/dk5/out-prs1/dump/`.

| line | cell | registered | P against M (medians over seeds) | verdict |
|---|---|---|---|---|
| S1 | Realtime, run 8 | P = M (r_U ≥ r_law) | r 0.226 against 0.249, goodput +1.5 %, in-order +2.0 to +3.3 ms | **fails 0/3** |
| S2 | Realtime, run 2 | P at r_pred 0.142 | r 0.184 against M's 0.188 (P ≈ M), goodput +0.3 % | **fails 0/3** |
| S3 | Auto δ = 0.5, run 2 | P at r_pred | r 0.060, goodput −4.4 %, in-order −16.6 to −21.1 ms | **fails 0/3** (see below) |
| S3 | Auto δ = 0.5, run 8 | P at r_pred | r 0.026 against 0.006, goodput −2.0 %, in-order −0.4 to −6.0 ms | **fails 0/3** |
| S4 | δ = 5, run 2 | P at r_pred | r 0.109 against pred 0.102, goodput within 1 % of G | **holds 3/3** |
| S4 | δ = 5, run 8 | P at r_pred | r 0.135–0.144 against pred 0.069–0.175 | fails 1/3 |
| S5 | Bulk, both runs | P = M | identical coded share, goodput and delay | **holds 3/3, 3/3** |
| S6 | unit tests | all | all pass | **holds** |

**Verdict as registered: REFUTED.** S1 and S2 fail on every seed. The Realtime split predicted between the two loss shapes did not occur.

**Why (post hoc; nothing here re-scores the lines).** The engine's own gauges (`price-gauges.out`) show that two of the reader's inputs
were not the engine's:
1. **r_law.** The reader took r_law from M's `[SPAN] rr=`, which reads 0 at Auto: M's latch acts before the print, so the "law's own rate" premise
   was wrong. P's `[PRICE]` reads r_law 0.134 (run 2) and 0.24 (run 8) at Auto. So r_U binds there, and S3's predicted r = 0 was an input error.
   Against r_U, the run-2 rows match the reader's own r_U to 0.001 (0.060 against 0.0597–0.0610).
2. **The burst run the law sees.** The engine's GE gauge reads the sim's run well at Auto: mean_burst 1.9 at run 2 and 7.1–7.5 at run 8,
   with σ̂² 2.7–2.8 and 12.9–13.6. At Realtime (512 B) it reads 3.8 and 14: two symbols per lost datagram. The reader used the datagram run,
   so its Realtime F was too light. The engine's r_U at Realtime is 0.239 (run 2) and 0.353 (run 8), above the law's 0.198 and 0.315:
   the law binds at run 2 (bind_law 0.73), as the engine's inputs imply.

**Measured behaviour of the law, read on its own terms:**
- **Bulk:** untouched (r_law = 0, so the min binds), at both runs.
- **Auto (δ = 0.5), run 2:** repair 1.2 % → 6.0 %, goodput −4.4 %, in-order delay 52–57 → 36–38 ms (−33 %).
  U(δ = 0.5) ≈ +0.18. This is larger than the VM's +0.05–0.09, because the sim's in-order delay without repair is higher.
- **Auto, run 8:** repair 0.6 % → 2.6 %, goodput −2.0 %, delay −0.4 to −6 ms. That is less repair at the longer run: with long bursts, a
  little repair clears fewer windows (F at r_eff is 0.106 against 0.038), so the price buys less delay.
- **Realtime, run 8 — a model miss.** r_U binds 61 % of reads (bind_law 0.39). r_eff is 0.28 against r_law 0.315, and the realised share is
  0.226 against 0.249. Goodput is +1.5 %, but in-order delay rises 2.0–3.3 ms (+6–9 %), so U at δ = 50 falls by about 4. The model places
  r_U on a flat stretch of d(r), but the measured delay is not flat between 0.225 and 0.25. That is the VM KR pattern again: delay keeps
  falling up to the law's rate. The hole-wait model with d_∞ := SRTT understates the delay's sensitivity near r_law at long runs.
- **The realised share runs below r_eff** at every off-Bulk cell: 0.060 against 0.077, 0.026 against 0.053, 0.109 against 0.119, 0.184 against
  0.195, 0.226 against 0.28. The slot path delivers 0.01–0.05 less repair than the rate it is given.

**What this leaves:**
- The Auto direction holds in the sim, strongly at run 2.
- The Realtime part of the model fails at long runs: the priced rate cut Realtime repair where the delay was not flat.
- The registered prediction failed partly on reader inputs (r_law, the per-symbol run), and partly on the model (Realtime, run 8).
- Before any new registration:
  - (a) predictions from the engine's own `[PRICE]` inputs, not from M's `[SPAN]`;
  - (b) the hole-wait model checked against the measured d(r) near r_law at long runs. The sim can sweep caps at run 8, as the VM KR
    stage did. This is the next screen;
  - (c) the realised-against-r_eff gap explained;
  - (d) d_∞, the capacity in s, and σ(ĥ) for τ, as before.

## 23. Step 2d: d(r) near the law's rate, a sim cap sweep (registered before any row, 2026-12-09)

**Question.** Is the hole-wait model's d(r) flat near r_law at Realtime, as the priced rate assumes? The VM's KR stage and §22's run-8 P
rows say no: in both, delay kept falling up to the law's rate. The model's shape there decides both the priced rate at Realtime and the
cost of the 0.98 option (a 0.005 cut).

**Seams** (test-seams only; the release binary stays identical):
- `RWM_TEST_R_CAP=c` caps the law's rate. It is ported from `fixa-delay-check`, and acts at the same seam.
- `RWM_TEST_PRICE_GAUGE=1` computes the priced rate and prints `[PRICE]` without acting, so the gauge and the cap compose with the shipped law.
- `[PRICE]` gains `dcurve=` (the engine's model d at r = 0.10, 0.15, 0.20, 0.225, 0.25, 0.275, 0.30 from its own current F, W, x_src, SRTT, ε̂ and
  d_∞ := SRTT) and `dlaw=` (the model d at the row's r_law).

**Cells.**
- Saturated c2, ρ = 1, N = 1, 200 MB, Realtime (δ = 50), mean runs 8 and 2.
- Seeds 42, 7 and 1. A cell's caps share the seed, so they are paired.
- Gauge arms: caps 0.10, 0.15, 0.20, 0.225, 0.25, 0.275, 0.30 and none, with `RWM_TEST_PRICE_GAUGE=1`.
- One P arm per cell and seed (`RWM_TEST_PRICED=1`), for reading (c).
- 54 rows in all.

**Predictions** come from the engine's own inputs (a), per seed. The model's Δd(c) is the uncapped row's median `dcurve(c)` minus its median
`dlaw`, over t ≥ 2 s. The measured Δd(c) is the capped row's in-order delay minus the uncapped row's, same seed.

| line | holds if |
|---|---|
| K1 (run 8: shape) | at ≥ 5 of the 7 caps, \|model Δd − measured Δd\| ≤ max(1 ms, 0.3·\|measured Δd\|), in ≥ 2 of 3 seeds |
| K2 (run 2: shape) | as K1 |
| K3 (flatness near r_law, run 8) | the model's claim: Δd(0.25) − Δd(r_law) ≤ 0.5 ms. Measured: in-order delay at cap 0.25 minus uncapped ≤ 0.5 ms, in ≥ 2 of 3 seeds |

**Reported, not scored:**
- (c) the realised share against the rate given: the capped rows' Δcod/Δsrc and Δpslot/Δsrc against the cap, and the P rows' realised share against
  the `[PRICE]` median r_eff;
- the local slope Δln d per 0.01 of r between cap 0.25 and uncapped;
- the δ at which a 0.005 cut is U-neutral: δ₀.₉₈ = 0.0041 / Δln d(0.005).

**What it means for the owner's Realtime choice** (rule, written before rows):
- **The 0.98 cut is U-positive at δ = 50 only if d(r) is flat to Δln d ≤ 0.0041/50 = 8·10⁻⁵ over the last 0.005 of r** (about 3 µs at 34 ms).
  That is effectively exact flatness. On the VM's average slope between r 0.102 and 0.257 (+2.6 ms over 0.155), the 0.005 cut costs
  Δln d ≈ 0.0024, so δ₀.₉₈ ≈ 1.7.
- **If K3 fails** (measured delay not flat near r_law): with δ = 50 taken literally, U never favours the 0.98 cut. The owner then chooses
  between (1) a lower Realtime δ, near δ₀.₉₈ as the sweep reads it, and (2) keeping δ = 50 with 0.98 as a goodput floor outside U, a
  constraint with a cost U names.
- **If K3 holds:** the cut is free in delay, and the priced rate can deliver it at δ = 50.

## 24. Step 2d results (§23), scored as registered

54 rows, all `client_ok`, built from `priced-rate` 2b33df0c (release binary identical to the parent, 85dee389). Reader `sweep_read.py`;
output `sweep.out`, rows `sweep-rows.out`, raw logs in `scratchpad/dk5/out-pcs1/dump/`.

| line | result | verdict |
|---|---|---|
| K1, run 8, shape | at most 2 of 7 caps per seed within the band | **fails 0/3** |
| K2, run 2, shape | 6 / 4 / 4 of 7 caps match | fails 1/3 |
| K3, run 8, flatness | the model's claim holds (d(0.25) − d(r_law) = 0.00 / 0.13 / 0.31 ms); measured: +1.10 / +1.08 / −2.53 ms | **fails 1/3** |

**The model's d(r) is refuted at run 8.** Two things are wrong:

1. **It underestimates the delay cost of cutting repair by about 3–5×.** At cap 0.10 the model says +1.1 to +2.4 ms, the rows +5.0 to
   +7.4 ms. At cap 0.15, +0.7 to +1.2 ms against +0.4 to +3.4. That holds even at the realised share (below).
2. **It is flat near r_law where the delay is not.** At cap 0.25 the model is within 0.3 ms of r_law, the rows +1.1 ms in two seeds.
   Row noise is about ±2 ms (seed 7's uncapped row is 2–3 ms above its capped rows).

At run 2 the model's shape is roughly right: it is flat above r ≈ 0.18 and rises below. The misses there are within the row noise.

**(c) The repair the slot path delivers is a fraction of the rate it is given:**

| row | delivered / given |
|---|---|
| cap 0.10 | 0.80–0.84 |
| cap 0.20 | 0.78 |
| cap 0.25 | 0.73–0.75 |
| cap 0.30 | 0.68–0.70 |
| uncapped | 0.82–0.92 |
| P rows, run 8 | 0.78–0.88 (gap 0.03–0.06) |
| P rows, run 2 | 0.93–0.96 (gap 0.009–0.015) |

The proactive share (pslot) tracks the realised share within 0.003. So the gap is not reactive repair. The law's r and the wire's
coded share are different quantities, and their ratio falls as r rises. Every rate in this research that came from the law
(r_law, r_U, the caps) is a rate given, not a rate sent. Until this mapping is derived, no prediction in r can be read on the wire.

**Local slope near r_law at run 8 and the owner's Realtime choice (§23 rule).** Between cap 0.25 and uncapped, Δln d per 0.005 of realised r is
0.0025 / 0.0023 / −0.0053 (seeds 1 / 42 / 7). So δ₀.₉₈ = 1.65 / 1.78 / ∞, median 1.78. That agrees with the VM's 1.7 (paired KR rows).

K3 failed. **So at δ = 50, U does not favour the 0.98 cut in the sim either.** The cut costs about 0.24 % of in-order delay per 0.005 of
r, against 0.41 % of goodput, a trade δ = 50 rates at −0.11 in U.

The resolution needed to see "flat enough for δ = 50" (Δln d ≤ 8·10⁻⁵, about 3 µs) is three orders below the row noise. No sweep
can show it. The choice is therefore about what δ means, not about more data:

- (1) **A Realtime δ near 1.7.** This moves the Realtime named point a long way, toward Auto. Every δ-dependent law moves with it
  (turn size, tail target, span horizon), not only repair.
- (2) **Keep δ = 50 and hold 0.98 as a goodput floor outside U.** The floor is a contract constraint, and U prices what it costs:
  about +0.24 % in-order delay for the +0.41 % goodput at today's gap.

(2) is the smaller change. The floor must still be expressed as one formula continuous in δ (for example a cap on the law's rate that holds
at every δ, not a Realtime branch). Its form and provenance are owed.

**For the priced rate:** with the model's d(r) wrong at long runs, r_U is not usable at Realtime. The Auto evidence stands on measurement
(VM paired U +0.06 to +0.09 at r 0.054–0.085; sim run 2 +0.18), not on the model.

**Next, if pursued:** derive the given-to-sent mapping (c). Then either fit d(r) as measured, through F with the per-symbol run the engine
sees, or replace the model with the measured delay slope.

## 25. The given-to-sent repair gap: mechanism (code reading) and a check (registered before any row, 2026-12-09)

**Owner decision (2026-12-09):** Realtime chases delay (U at δ = 50), so its repair stays at r_law. There is no cut, no floor and no δ change, and 0.98
becomes a printed readout. The research turns to Auto and to this gap.

**The mechanism, from the code** (`priced-rate` 2b33df0c, the same on main):
- `emit_source.rs` adds r to `repair_debt` per source emission, and fires one proactive slot per whole unit.
- `sender_phases.rs` subtracts r per newly ACKed source symbol and r per NACKed symbol, both floored at 0. The comment there reads "ACK'd symbols no longer need proactive coverage".

So a symbol's share of debt is cancelled if its ACK (or NACK) arrives before the debt it added has been spent. The rate sent is

```text
   r_sent  =  r · (1 − φ) ,      φ = (applied ACK + NACK reductions) / (debt added)
```

where "applied" is a reduction after the floor. The identity fired = added − applied reductions − debt_end makes φ the whole gap. φ depends on how many emissions
fall between ACK events, against 1/r. A constant ACK cadence cancels nearly all of it; bursty ACKs let debt cross 1 first
(`debt_model.py`, a stylised check of the sign: with ACKs per symbol, nothing fires after the start-up transient).

**Why it is a defect:**
- The law's r is a wire quantity: R = r·W repairs per window, which is what P_fec and F are evaluated at (§4.2, §4.3).
- The trailing-span placement (§5.3) codes over symbols that have *already landed*, exactly the ones an ACK is about to cancel. The ACK
  reduction comes from leading-window repair (cover only what is unacknowledged), and it contradicts the trailing placement the engine uses.
- Every slot the law asks for and the ACK cancels is a repair the window was provisioned with and did not get. That is 8–32 % in the §24 rows.

**A reader artefact, noted.** §24's "given" was min(cap, median r_law). Near r_law the instantaneous min is often below the median, so the
ratios at caps 0.25–0.30 (0.69–0.75) overstate the gap. The rows well below the law (caps 0.10–0.20: 0.78–0.84) and the gauge below are the reading.

**Check (sim, registered before rows).**

*Seams* (test-seams only):
- A `[DEBT]` gauge per `RWM_DIAG` tick, cumulative: `added` (Σ r per emission), `fired`, `ack_red` and `nack_red` (applied, after the floor),
  `clamp` (the amount the floor absorbed), `blocked` (emissions where the gate's spare cut the loop), `end` (the current debt), and `given` = added / emissions.
- `RWM_TEST_NO_ACK_DEBT=1` removes the two reductions.

*Cells:* saturated c2, 200 MB, ρ = 1, N = 1, seeds 42, 7, 1. Realtime run 8 and Auto (δ = 0.5) run 2, with arm M (main) and arm N (the seam on); both carry the gauge. Twelve rows.

*Lines:*
- **G1 (the identity executes).** In every M row, |fired − (added − ack_red − nack_red − end)| ≤ 1 slot, and fired equals the `pslot` delta.
- **G2 (the mechanism is the whole gap).** In M rows, 1 − fired/added is within ±0.02 of (ack_red + nack_red)/added, and is ≥ 0.05 at Realtime run 8.
- **G3 (removing it closes the gap).** In N rows, fired/added ≥ 0.97.

*Reported:* the N against M change in coded share, goodput and in-order delay. This is a behaviour change, so its effect on U is read, not scored.
*Verdict:* the mechanism is confirmed if G1–G3 hold in ≥ 2 of 3 seeds per cell.

## 26. The given-to-sent check (§25), scored as registered

12 rows, all `client_ok`, built from `priced-rate` 84c5e60c (release binary identical, 85dee389). Reader `debt_read.py`, output `debt.out`, raw
logs `scratchpad/dk5/out-pdc1/dump/`.

| line | Realtime run 8 | Auto run 2 | note |
|---|---|---|---|
| G1 (identity; fired = pslot delta) | **fails 0/3** | **fails 0/3** | the identity half holds in every row (residual ≤ 0.8 slot); the `pslot` half fails: [DIAG] `pslot=` is not the slot loop's count (fired − pslot = +99 k at Realtime, +26 to +42 at Auto), so the registered comparison was mis-specified |
| G2 (the reductions are the whole gap) | **holds 3/3** | **holds 3/3** | 1 − fired/added = (ack + nack)/added by the identity |
| G3 (removing them closes it) | **holds 3/3** (sent/added 1.0000) | **holds 3/3** (0.980–0.999) | |

**The mechanism is confirmed.** The gap between the rate the law adds and the slots fired is exactly the ACK/NACK debt cancellation.
Its size:

| cell | φ | note |
|---|---|---|
| Realtime run 8 | 0.067–0.068 | the same on all three seeds |
| Auto run 2 | 0.12–0.22 | on a negligible base: the law adds r ≈ 0.0002 per emission there, because the latch zeroes it upstream, and Auto's 1.2 % coded share is reactive |

The floor absorbs about 1.1× the added debt at Realtime: most reductions arrive with the debt already near 0.

**Correction to §24.** §24's 0.68–0.92 "given-to-sent" ratios were mostly the reader's "given" (min(cap, median r_law)), not φ. At Realtime the law
adds a mean r of 0.266 per emission (`given`) against a median r_law print of 0.275–0.305. The true cancellation is 6.7 %. Every r in this research that
came from a `[SPAN] rr=` or `[PRICE] r_law=` median is a print, not the added rate. The fits must use `given` (the [DEBT] gauge) as the
rate the law applied, and fired/emissions as the rate sent.

**Removing the cancellation (N against M; a behaviour change, reported):**

| cell | coded share | goodput | in-order delay |
|---|---|---|---|
| Realtime run 8 | +0.017 to +0.021 | −1.4 to −1.7 % | +0.4 / −3.1 / +0.5 ms |
| Auto run 2 | unchanged | | |

At Realtime the extra 7 % of repair buys no delay that the rows resolve, at δ = 50. The owner's Realtime-chases-delay decision makes this
neutral to negative: −0.015 in log goodput against a delay change within the ±2 ms row noise.

**Verdict on the defect.** It is real but small: the law's r and the wire's coded share differ by φ ≈ 7 % at Realtime, and the code's
own comment says this is deliberate ("ACK'd symbols no longer need proactive coverage"). It contradicts the law's wire-rate definition, but
removing it costs goodput without a resolved delay gain. Two ways to settle it:
- (a) **Account for it.** Report φ as a gauge, and fit every model in r_sent = (1 − φ)·r.
- (b) **Remove it and re-derive.** Remove the cancellation and re-derive the law's provisioning at the wire rate. This changes every off-Bulk preset.

(a) is the no-behaviour-change route, and the research uses it from here.

**For the Auto fit (next).** At Auto the proactive path is all but off on main (given ≈ 0.0002), so the Auto d(r) must be read from capped arms *with the latch
open*. KA on the VM had the latch open through one-symbol turns, and the §22 P rows through the price. In both, r is fired/emissions from the gauge.

## 27. Step 2e: d(r) at Auto from measured inputs, a sim cap sweep (registered before any row, 2026-12-09)

**Question.** At Auto, does the hole-wait d(r) hold when it is evaluated on the engine's own measured inputs? The inputs are F from the mass statistic
at the per-symbol run the engine sees, W, x_src, SRTT and ε̂, with d_∞ := SRTT. Repair is the rate the slot loop actually fired,
r_sent = fired/emissions, read from `[DEBT]`.

**Cells.**
- Saturated c2, ρ = 1, N = 1, 200 MB, Auto hint (δ = 0.5) with `RWM_EMIT_BATCH=0`. That gives one-symbol turns, so the latch stays open, as on the VM's KA stage.
- Mean runs 2 and 8; seeds 42, 7 and 1, paired within each run and seed.
- Arms: caps 0.02, 0.04, 0.06, 0.08, 0.10 and 0.12 with `RWM_TEST_PRICE_GAUGE=1`, plus `aN`, the same with no cap. 42 rows.
- `[PRICE] dcurve=` is evaluated on a grid of 0.02, 0.04, 0.06, 0.08, 0.10, 0.12, 0.15, 0.20 and 0.30, and `[DEBT]` is on.

**Prediction.** The model's Δd at each capped row's r_sent is aN's median dcurve, interpolated in r, at r_sent(cap), minus the same at r_sent(aN).
The measured Δd is the capped row's in-order delay minus aN's.

| line | holds if |
|---|---|
| A1 (run 2: shape) | at ≥ 4 of 6 caps, \|model Δd − measured Δd\| ≤ max(1 ms, 0.3·\|measured Δd\|), in ≥ 2 of 3 seeds |
| A2 (run 8: shape) | as A1 |
| A3 (the scale, both runs) | the measured Δd at the smallest cap has the model's sign and lies within a factor of 2 of it, in ≥ 2 of 3 seeds per run |

**Reported, not scored:**
- φ per arm;
- the paired U(δ = 0.5) of every cap against aN, and against the latched shipped Auto (§22's M rows of the same seeds as a reference);
- **if A1/A2 fail**, the least-squares scale k on Δd that fits each run, as a reading for the next registration. That would be a fitted correction, and it would need its own provenance before any use.

**Verdict.** If A1–A3 hold, the model on measured inputs fits at Auto, and the priced rate's Auto prediction stands on it. If not, the
Auto evidence remains measurement only: VM paired U +0.06 to +0.09, and the sim's +0.18 at run 2.

## 28. Step 2e results (§27), scored as registered

42 rows, all `client_ok`. Built from `priced-rate` 4c1a6a06 (release binary identical, 85dee389). Reader: `autosweep_read.py`, output
`autosweep.out`, raw logs in `scratchpad/dk5/out-pas1/dump/`. The reference for the latched shipped Auto is §22's M rows (`out-prs1`).

| line | result | verdict |
|---|---|---|
| A1 (run 2, shape) | 4 / 5 / 3 of 6 caps within the band (seeds 1 / 42 / 7) | **fails 1/3** |
| A2 (run 8, shape) | 2 / 4 / 1 of 6 | **fails 1/3** |
| A3 (scale at the smallest cap) | run 2: 2/3; run 8: 0/3 | **holds run 2, fails run 8** |

**The model on the engine's measured inputs gets the shape roughly right at Auto, but understates the delay cost of low repair.**
- The least-squares scale (measured Δd ≈ k·model) is **k = 1.33 at run 2** and **k = 1.90 at run 8**. The understatement grows with the burst
  run, as at Realtime in §24 (3–5× at run 8 low caps).
- **Reader artefact, noted.** The cap-0.02 rows sent r 0.0008–0.0010, below the dcurve grid's 0.02. The reader clamps to the grid, so the model
  value there is d(0.02), not d(0.001), and A1/A3's smallest-cap misses are partly this. On caps 0.04–0.12, run 2 matches 4/5, 5/5 and 3/5.
- k has no provenance (it is a fit), so it is a reading for the next registration, not a correction to use.

**φ depends strongly on r at Auto.** The ACK/NACK cancellation takes 0.95 of the debt at cap 0.02, 0.60–0.66 at 0.04, 0.46–0.48 at 0.06, 0.38–0.39
at 0.10, 0.30–0.32 at 0.12, and 0.16–0.22 uncapped. A small provisioned r is mostly cancelled: the debt reaches 1 only after about 1/r
emissions, by which time those symbols' ACKs are arriving. So r_sent(r) is convex near 0, with a soft dead zone below about r 0.03. This
is a structural nonlinearity between the law and the wire, continuous but steep. Every model fitted in the provisioned r inherits it, which is why
the fits here use r_sent. At Realtime (r ≈ 0.27) φ is 0.067. The dependence on r is what the Auto/Realtime difference in φ was.

**Measured U(δ = 0.5) at Auto** (paired by seed):

| arm | run 2 (r_sent) | run 8 (r_sent) |
|---|---|---|
| a004 against latched shipped M | +0.07 to +0.10 (0.015) | −0.005 to +0.05 (0.013) |
| a008 against M | +0.16 to +0.20 (0.044) | +0.02 to +0.05 (0.041) |
| a012 against M | **+0.18 to +0.22** (0.075) | **+0.03 to +0.08** (0.069) |
| a012 against uncapped aN | +0.009 to +0.044 | +0.04 to +0.07 |

- The measured optimum on this grid is r_sent ≈ 0.07 (cap 0.12) at both runs. It beats both the latched shipped Auto and the uncapped law rate (aN, r_sent 0.10 / 0.16).
- That agrees with the VM's KA stage (best arm r 0.085, U +0.09 against r 0.007).
- Caveat: the M reference runs the shipped 64-symbol turn, while the sweep arms run one-symbol turns. At low repair the turn did not matter on the VM (AD t1c02 against t64).

**What this settles for Auto:**
- The direction and the size are measured three ways: VM KA, sim §22 and this sweep. Auto at δ = 0.5 is U-better at r_sent ≈ 0.07 than both today's
  latched near-zero repair and the law's uncapped rate.
- The model under-predicts the delay gain by 1.3–1.9×, so the priced rate built on it would choose too little repair at Auto, about 0.06 against 0.07
  in the sim.
- A law for Auto needs one of:
  - (a) a d(r) whose scale has provenance: the measured k, explained by burst overlap, the model's stated limit;
  - (b) a rate set from the measured delay slope;
  - (c) an Auto target expressed directly in r_sent with φ(r) accounted for.
- Still owed before any VM registration: d_∞, C and σ(ĥ).

## 29. The delay-scale miss and the debt dead zone (exploration on the §24/§26/§28 rows; not registered)

Readers: `scale_probe.py` (`scale-probe.out`) and `phi_model.py` (`phi-model.out`).

**The scale miss (option a).** The engine's own dcurve per uncapped row was inverted for its hole rate λ(r). Three variants were then fitted on the
paired Δd at r_sent. Rows below the dcurve grid's first point are dropped. §28's k = 1.33 / 1.90 and §24's 3–5× leaned on those rows, where the
reader clamped to the grid.

| cell | model rms | best variant | inputs (mean run per symbol, F(r_unc), W) |
|---|---|---|---|
| Auto run 2 | 2.00 ms | **overlap** (holes in one round share the wait) 1.31 ms; rate ×0.6 1.24 ms | 1.9, 0.044, 201 |
| Auto run 8 | 1.75 ms | rate ×1.6 0.96 ms, or +8.5 ms per round 0.97 ms; overlap worsens it (2.32) | 7.5, 0.144, 201 |
| Realtime run 2 | 1.01 ms | none needed (row noise) | 4.0, 0.0011, 201 |
| Realtime run 8 | 2.24 ms | no variant improves it | 13.6, 0.00046, 201 |

Overlap is the right sign only at the short run. At the long run the measured delay asks for more holes than failed windows/W, or a longer round,
and neither has a derivation that predicts 1.6× (or 8.5 ms) from F, the run and W. The Realtime run-8 miss sits at the row noise
(about ±2 ms). **Verdict: (a) does not close within the row noise.** The Auto rate is set from measurement, options (b) or (c).

**The debt dead zone (paper §4.4).** r_sent/r = 1/(rμ·(e^(1/(rμ)) − 1)), with μ = x_emit·t_ack.
- Auto runs 2 and 8: μ = 15 / 14 (rms 0.038 / 0.024).
- The cap-0.02 point is over-predicted: 0.08–0.10 against 0.045–0.055, the deepest part of the dead zone.
- t_ack = 14.5/9 473 = 1.53 ms predicts Realtime μ = 27.7, i.e. sent/given 0.936 against 0.933 measured (fit 27).

## 30. The dead-zone law on new rows (registered before any row, 2026-12-09)

**Prediction.** For each capped and uncapped Realtime row of `cap_sweep` (priced-rate 4c1a6a06, which carries `[DEBT]`):
sent/given = 1/(rμ(e^(1/(rμ)) − 1)), with r = the row's `given`, μ = x_emit·1.53 ms, and x_emit = emissions / t from the row's last `[DEBT]` line.
t_ack is fixed at the Auto fit and not refitted.

**Cells.** Realtime, runs 2 and 8; arms c010, c015, c020, c0225, c025, c0275, c030 and cN; seeds 42, 7, 1. 48 rows.

| line | holds if |
|---|---|
| P1 | \|predicted − measured sent/given\| ≤ 0.015 in ≥ 80 % of rows |
| P2 | the predicted ordering holds: sent/given rises with given within each (run, seed), in ≥ 2 of 3 seeds per run |

**Reported:** the residual against given, and against run.
**Verdict:** if P1 and P2 hold, the dead-zone law (with t_ack still to be read) is the given-to-sent map for fits; if not, φ stays a measured gauge only.

## 31. The dead-zone law on new rows (§30), scored as registered

48 rows, all `client_ok` (priced-rate 4c1a6a06; raw logs `scratchpad/dk5/out-pdz1/dump/`). Reader `deadzone_read.py`, output `deadzone.out`.

| line | result | verdict |
|---|---|---|
| P1 (\|predicted − measured\| ≤ 0.015) | 44 of 48 rows. The 4 misses are cap 0.10 (3 at run 2, by +0.039 to +0.043; 1 at run 8, by +0.017) | **holds** |
| P2 (measured sent/given rises with given) | 0/3 at both runs | **fails** |

**P2 fails at the top of the range.** Measured sent/given is not monotone near r_law. At run 8 it rises to 0.928 at cap 0.25 and then falls to
0.916 at cap 0.30, at given 0.20–0.22. At run 2, caps 0.20–0.30 give nearly the same `given` (0.19–0.20, the law below its cap), so the ordering is
decided by ±0.002 differences. The law is monotone by construction, so the measured ratio wobbles by about ±0.01 where it saturates. There are also small systematic residuals:
the law reads +0.012 high at run 2 and −0.01 low around given 0.2 at run 8. It is accurate to within ±0.015 across r_sent 0.08–0.25 and both
burst runs, with t_ack fixed at the Auto fit. It over-predicts the deepest part of the dead zone (cap 0.02, §29; cap 0.10 at run 2 here).

**Verdict as registered:** P1 holds and P2 fails, so φ stays a measured gauge, as the §30 rule says. The law
1/(rμ(e^(1/(rμ)) − 1)) is a good description of the debt rule's given-to-sent map, within ±0.015 over the operating range. It
can serve as a fitted reading, not as a proven map, until t_ack is read and the dead-zone end is understood.

## 32. The last screen of this node: the Auto optimum above 0.07 at the shipped turn, with the Realtime hard line (registered before any row, 2026-12-09)

**Re-read first** (`reread_voided.py`, `reread-voided.out`). This re-reads §28 with the rows whose r_sent falls below the dcurve grid voided, not clamped.

| run | best arm | U(0.5) against uncapped aN | the model's sent rate sits at | per-seed U gap to the best arm |
|---|---|---|---|---|
| 2 | a012 (r_sent 0.075) | +0.027 [+0.009, +0.044] | a010 (0.060 sent, §22 P) | +0.020 / +0.006 / +0.028 |
| 8 | a012 (0.069) | +0.064 [+0.043, +0.071] | a006 (0.026 sent; provisioned r_U 0.053, mostly cancelled in the dead zone) | −0.001 / +0.021 / +0.038 |

So the model under-provisions at Auto, consistently in direction but only by 0.02–0.03 in U, which is near the noise. The best arm is the last cap at both runs, so 0.07 is a lower bound.

**Seam.** `RWM_TEST_R_FIX=c` puts a fixed provisioned rate through the priced path: r_eff = min(r_law, c), with the brake bypassed as under PRICED. Every Auto arm then runs the shipped 64-symbol turn, so the reference and the arms share the turn size.

**Cells.**
- Saturated c2, ρ = 1, N = 1, 200 MB; seeds 42, 7, 1.
- Auto (δ = 0.5, shipped turn), runs 2 and 8: M (shipped, latched), P (priced), and F at c = 0.08, 0.10, 0.12, 0.14, 0.16, 0.18, 0.20, 0.24.
- Realtime, runs 2 and 8: M and P.
- 72 rows.

**Reader.** `fix_read.py` reads r_sent from `[DEBT]` (fired/emissions), and U(0.5) paired by seed against M. Before scoring it must pass a **self-test**:
it replays the §22 and §28 stored rows and reproduces two values, or the screen is not scored. The two values are §28's run-2 a012 U against aN (+0.0270 median) and §22's au_b2 P realised coded share (0.0600 seed 1, 0.0589 seed 42, 0.0603 seed 7, ±0.0002).

**Lines.**

| line | holds if | registered prediction |
|---|---|---|
| H1 (hard: Realtime must not move) | at both runs, in ≥ 2 of 3 seeds: \|r_sent(P) − r_sent(M)\| ≤ 0.005, in-order Δ ≤ +0.5 ms, and median `bind_law` ≥ 0.95 | **fails at run 8** (§22: r_U binds on 61 % of reads, +2–3 ms) |
| Q1 (where the optimum is) | the F arm with the highest median U(0.5) against M, per run | reported: the r_sent of the best arm, and whether it is interior (U falls on both sides) |
| Q2 (the model's rate) | median U(P) is within 0.01 of the best F arm's median U against M, per run | reported pass or fail |

**Exit rule for the node:**
- **If H1 fails:** parked, "measured gain at Auto, no law yet", with the measured optimum from Q1.
- **If H1 holds and Q2 holds at both runs:** a VM plan, after the owed items: d_∞, C, σ(ĥ), t_ack and pslot.

## 33. The last screen (§32), scored as registered; the node is parked

72 rows, all `client_ok` (priced-rate c2e9d14d, release binary identical 85dee389; raw logs `scratchpad/dk5/out-pfx1/dump/`). The reader's self-test passed
on the stored §22 and §28 rows before scoring. Output: `fix.out`.

| line | result | verdict |
|---|---|---|
| H1 (Realtime must not move) | run 2: r_sent −0.004 to −0.005, in-order +0.0 to +1.6 ms, bind_law 0.68–0.73. Run 8: r_sent −0.023 to −0.024, in-order +2.0 to +3.3 ms, bind_law 0.37–0.43 | **fails at both runs** (predicted at run 8) |
| Q1 (the Auto optimum at the shipped turn) | run 2: best f010, r_sent 0.070, U(0.5) +0.194 against the latched shipped Auto, interior. Run 8: best f014, r_sent 0.096, U +0.064, interior | measured |
| Q2 (the model's rate at the optimum) | run 2: P at r_sent 0.053, U +0.146 (−0.049). Run 8: P at r_sent 0.028, U +0.006 (−0.058) | **fails at both runs** |

**The measured Auto curve** (U(0.5) against the shipped, latched Auto at the same 64-symbol turn; median over seeds):

| run | rising part | plateau | falling part |
|---|---|---|---|
| 2 | +0.17 at r_sent 0.05 | +0.17 to +0.19 from r_sent 0.05 to 0.11; best +0.194 at r_sent 0.070 | +0.156 at 0.109 |
| 8 | | +0.05 to +0.064 from r_sent 0.05 to 0.11 | +0.03 at 0.12, +0.003 at 0.15 |

- **Interior optimum.** The plateau is broad: any r_sent in about 0.05–0.10 takes most of the gain at both runs.
- **Why the model's rate falls short.** At run 2 it sits at the plateau's lower edge. At run 8 its provisioned 0.05 falls into the debt dead zone (sent 0.028) and gets almost nothing.
- **A fixed rate beats the priced one at the same mean.** f008 and P send the same mean r_sent at run 2 (0.053), but f008 reads U +0.173 against P's +0.146.

**Exit (§32 rule): parked.**
- **What is established.** There is a measured gain at Auto, three ways:
  - VM KA: +0.06 to +0.09 against uncapped one-symbol;
  - sim §22;
  - this sweep at the shipped turn: +0.19 at run 2 and +0.06 at run 8 against the latched shipped Auto, on a plateau of r_sent 0.05–0.10.
- **No law yet.** The only one-formula candidate, the priced rate:
  - moves Realtime (H1), because its d(r) is flat near r_law where the delay is not;
  - under-provisions Auto (Q2), more so at long bursts through the dead zone.
- **(b) and (c) are not laws as they stand** (paper §4.4).
- **Owed before any future attempt:** d_∞, C, σ(ĥ), t_ack and the pslot sim/VM difference.
- **What a future attempt would need.** A delay model that is not flat near r_law. A provisioned rate that clears the dead zone, for example by provisioning in r_sent through the §29 map. And a Realtime witness that it does not bind.
