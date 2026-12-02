# store-holding-time: the store law fed the top of the queue-free loop (formula first, 2026-12-02)

Node `store-fix-holding-time` (with `store-fix-maxbw-minrtt` and `store-defect-cap-constant`; ledger F01, E03, E04).
Base: github/main `8259fa1c`. Docs and host Python only: no cargo, no VM. Every number is *post hoc*,
read off stored rows. Scripts and outputs are in `store-holding-time/` (§8).

## 0. Result

**No candidate holds at every stored cell, so nothing is built.** The lead's law is
cap = (1 + q(δ))·Σᵢ λᵢ·R̂ᵢ, with R̂ the top of the queue-free loop, fed the oracle top 2(D + J):

| cell | ask | goodput / control | R̂ needed, as a multiple of the top |
|---|---|---|---|
| c2 | 168, on the 0.95 point | 0.95 | 1.12 for the 0.98 point |
| c8 | 273 total (0.80 of the knee, W 340) | 0.91 | 1.33 for 0.95; 1.56 for 0.98 |
| c1s | 210 (receiver-bound) | 0.56 | 4.7 for 0.95 (W ≈ 900) |

- **No statistic of the queue-free loop is the store's holding time.**
  - The sentence is missing the c8 coupling and the c1s receiver term.
  - Both were already open (`store-law.md` R6; F.md F01 step 5).

**Inputs:**
- **(a) The drained-round R̂ has nothing drained to read on main.**
  - Where the store is pinned, quinn's own ProbeRtt runs at 2.5 × the pipe.
  - Where the store binds, quinn is app-limited and skips ProbeRtt.
  - The wire then carries the store's own queue, so a maximum there ratchets (§24).
- **(b)** quinn's `rtt.min()` is the floor statistic (0.40–0.43 of the knee). At c1d it reads below propagation on 23 of 24 path-rows.
- **(c)** The one honest per-path rate on record is `bbr_rs`'s b̂ (1.01–1.06 × the link on the VM).
  - It does not exist under main's quinn BBR.
  - It was never read with the store binding near the knee.
- **The rate-free Little form collapses:**
  - to 0.54 of control at c8 (it starves the slow leg);
  - to the floor at c1s.

## 1. The law under test (before any number)

**Sentence.** *Per path, the store holds the source seqs the path delivers in one queue-free loop at the top
of its delay range, plus the standing queue the dial permits: q(δ) of that loop.*

```text
   cap  =  clamp( (1 + q(δ)) · Σᵢ λᵢ · R̂ᵢ ,  floor ,  N·pool )                         (1)

   F1 (link form):    λᵢ = an honest per-path link rate, source seqs/s
   F2 (Little form):  λᵢ = the path's own delivered source rate; with λᵢ = nᵢ/T̂ᵢ, (1) is the time law's
                      ratio update  n′ = n · (1 + q)·Σ wᵢR̂ᵢ / Σ wᵢT̂ᵢ  (F.md F01 (b)) with T* = (1 + q)·R̂
   fixed point (F2):  (1 + q(δ))·R̂ = T̂(n*)        (rate-weighted over paths)
```

**Shape check against the sentence:**
- **Order in N:** 1. It is a sum over paths with a linear ceiling. At N = 1 it has one term, and there is no path-count branch.
- **Units:** source seqs/s × s = source seqs, the store's unit.
  - F1 must convert a wire rate by (1 − repair share).
  - The shipped law does not, and is off by ×1.03 at Bulk and ×1.22–1.32 at Auto (F.md F01 2a).
- **Monotone:** non-decreasing in λ, R̂ and q.
- **δ:** enters only through q(δ) = (b(δ) + 1)/30 ∈ [0.05, 0.10] (`store_cap.rs::codel_setpoint_q`, RFC 8289 §3.2).
  - It is continuous, and non-strict at Bulk and Realtime, where b(δ) clamps.
- **No ρ and no hint input.**
- **The expression agrees with the sentence,** so a failure in §3 is a failure of the sentence.

**What the stored maps say the sentence must equal** (Little, `holdtime.out`).
- At a static store W the holding time is T_hold = W / Σλ_src.
- For F2 to land at W, (1 + q)·R̂ = T_hold(W).
- The table reads the 0.95 and 0.98 goodput points off the map at Bulk.
- **c8's 0.95 point is W 340 total** everywhere in this document: the scored value of record, `docs/l1-raw/s56/rep56-score.txt` line 269 ("measured W 340"), §56's arm medians alone. Pooling §56 with §60a's arms gives 329 (`holdtime.out`), and the coupling doc's 333.6 is a third interpolation; both are within the grid step (W 320 → 384) and neither is the scored reading.

| cell | 0.95 point: W, T_hold, needed R̂ | 0.98 point: W, T_hold, needed R̂ | 2(D+J), rate-weighted |
|---|---|---|---|
| c2 | 167, 18.44 ms, **16.76 ms** | 184, 19.69 ms, **17.90 ms** | 16.0 ms |
| c8 (total) | 340, 31.70 ms, **28.82 ms** | 410, 37.26 ms, **33.87 ms** | 21.7 ms (16 / 50 by leg) |
| c1s (no plateau) | 903, 10.27 ms, **9.33 ms** | ≈ 1 490 (coarse), 16.65 ms, 15.14 ms | 2.0 ms (app p90 on the floor arm: 3.28 ms) |

## 2. Symbols and their candidate sources

| symbol | provenance |
|---|---|
| q(δ) | cited: RFC 8289 §3.2 (5–10 % of RTT); the affine map onto b(δ) is declared (unchanged from main) |
| floor 10 | resource bound (`[SUMCAP] floor=`), unchanged |
| N·pool, pool 2 048 | resource bound with **no current provenance** (F.md F01 §3), unchanged |
| R̂ᵢ | **open:** candidates (a) and (b) below; neither is honest on main |
| λᵢ | **open:** candidate (c) below; F2 reads none |

### 2.1 (a) The drained-round R̂

**Definition.** From `bbrrs-upper-loop-registration.md` §2 and Amendment 1, on `github/bbrrs-std5` at `9d8b8807`.
- R̂ is the maximum loop sample over the events that ack a packet sent after the drain moment P_d, in the latest drained round.
- It is drained only if **the drained window ≤ L·R_ld**.
- In the simulator R̂ reads 0.96–1.04 × 2(d + j) in all 20 cells. j = 0 and c1-type cells were not scored.

**Is it available per path for the store on main? No, in either regime** (`probertt.out`).
- **Main's wire CC is quinn's BBR** (`transport/quic.rs:194`, `BbrConfig::default()`; quinn-proto 0.11.14).
  - Its ProbeRtt fires once per 10 s, unless app-limited (`congestion/bbr/mod.rs` `is_min_rtt_expired`).
  - It sets the window to `get_probe_rtt_cwnd` = 0.75·max_bw·min_rtt (`PROBE_RTT_BASED_ON_BDP = true`).
  - quinn's max_bw over-reads: ×3–20 at c2, median ×7.6 (status §24 O3).
- **Pinned store** (main today: 69c g3 BASE, t ≥ 15 s, last 3 s excluded):

  | cell, leg | window in the ProbeRtt dip / pipe L·2(D+J), p10/p50/p90 | wire srtt in the dip / 2(D+J), p10/p50/p90 |
  |---|---|---|
  | c2 | 2.12 / 2.51 / 3.47 (64 ticks, 12 rows) | 1.91 / 6.16 / 9.38 |
  | c8 leg 0 | 2.12 / 2.56 / 5.80 (58 ticks) | 2.06 / 4.09 / 8.58 |

  - The dips recur every 10 s (t ≈ 20.3, 30.3, 40.3, 50.4 on c2 s42 r1).
  - c8 leg 1 shows no ProbeRtt pattern: its window swings between 0.4 and 3 MB at every tick.
  - **The substrate's ProbeRtt round is not drained.** A maximum over it reads ≥ 2 × the top.
- **Binding store** (the regime a working law creates: §56/§60 static arms):

  | arm | wire srtt / 2(D+J), p10/p50/p90 |
  |---|---|
  | c2 W 160 | 0.94 / 0.94 / 1.00 |
  | c2 W 192 | 1.00 / 1.12 / 1.19 |
  | c2 W 256 | 1.38 / 1.50 / 1.56 |
  | c8 W 320, leg 0 / leg 1 | 1.53 / 0.92 (p50) |
  | c8 W 512, leg 0 / leg 1 | 2.31 / 1.16 (p50) |

  - quinn is app-limited here, so it skips ProbeRtt, and no substrate drain occurs.
  - The wire loop is the top plus the store's own standing queue. That queue is what (1) permits (q·R̂), and at c8 leg 0 it is also the coupling's.
  - **So a maximum read while the store binds feeds the law its own queue.** R̂ₖ₊₁ ≈ (1 + q)·R̂ₖ per period, which is §24's ratchet (option 1's kill test), one level down.
  - A drained round needs in-flight ≤ the pipe, which neither regime provides.
- **The engine cannot see quinn BBR's mode.** Its state is private.
  - `congestion_state()` yields `window()` and `metrics()` (pacing rate, §24); neither carries the mode.
  - A pass-through `Controller` wrapper (`cc_sim.rs` `ProbeCc`) would see `on_ack`'s sent time and `on_end_acks`' in-flight, but there is no drained round to watch.
- **Under `bbr_rs`** (`RWM_QUIC_CC=bbr_rs`), the round is drained by construction.
  - The drained window is T(1) = b̂·m̂, and b̂ is honest on the VM (§2.3). The controller is per path.
  - But R̂ exists only behind `#[cfg(test)]` switches on `bbrrs-std5`. No VM row has read it.
  - It is a wire statistic, so it excludes the app-side loop (receiver report cadence, sender wake, release). c1s's need is made of that loop (§3).
- **Is there an engine-side drained moment? Not today.**
  - The store's pause (`O ≥ cap`) is the *full* state.
  - A store-made drain would create one: hold O ≤ Σᵢ λ̂ᵢ·m̂ᵢ for one round every W_m, then read the app-echo maximum of the seqs sent after it.
  - That is the periodic drain status §24 recorded as "a mode, which CLAUDE.md forbids". **It is an owner ruling, not designed here.**
  - §3 shows it would not rescue the law: even the oracle top fails c8 and c1s.

### 2.2 (b) quinn's wire `rtt.min()`

- **What it is:** a lifetime minimum of `latest`, with no expiry and no ack-delay adjustment (`connection/paths.rs:332`), on the wire clock.
- **What it reads:** the last `[QCC] qmin_us` of every bbr_rs row (69c g3 CAND, 69b k R4 and G; `qmin.out`):

  | cell, leg | min / median / max | below 2(D − J) |
  |---|---|---|
  | c2 | 5.18 / 6.83 / 9.14 ms | 0 of 24 rows |
  | c8 leg 0 | 5.12 / 6.08 / 8.20 ms | 0 of 24 rows |
  | c8 leg 1 | 31.8 / 33.7 / 36.9 ms | 0 of 24 rows |
  | c1s | 1.73 / 2.13 / 2.18 ms | 2 of 12 rows below the 2 ms propagation delay |
  | c1d | 0.00 / 1.4 / 2.1 ms, both legs | **23 of 24 path-rows below 2 ms** |

- **The c1d readings are not loop samples.** A lifetime minimum keeps the one impossible sample for the whole connection. The cause is not traced here; it is a defect finding for any consumer of `rtt.min()`.
- **Verdict: it fails by shape.** Where it is sane it is the floor statistic, F.md R1's "true minimum" row.
  - F1's ask / knee is 0.43 at c2 and 0.40 at c8.
  - F2's r(W) < 1 on every stored arm of every cell, so the closed loop runs to the floor.
- **Possible role:** at most a floor or anchor (m̂ in a drained window), and not at c1d. It has no echo-minus-wire offset (`store-law-state.md` §3.2).

### 2.3 (c) The rate

**The seven failures on record** (node `store-fix-maxbw-minrtt`):
- the send-interval sampler under-reads ×0.1–0.5 (§23);
- the quinn-rate and loop-time options fail (§24);
- bbr_rs's delivered rate is circular at c2 (§27). **Qualified:** §27 was scored 2026-10-27 on `de3e11a` + `f5c200d`, a month before the app-limited fix `d3697f66` (2026-11-27). It read quinn's `pacing_rate`, not `qbw`, and predates bbr_rs's window law and one-round ProbeRtt. It is evidence about that build, not about today's b̂. A post-fix re-run is being registered on the VM;
- the derivation from committed ledgers does not close (§34);
- receiver dispersion is NOT-YET (§36, §40);
- the netem-oracle L converges only at c2 (§43b);
- the power-seeking law is not viable (§29).

**This round:**
- **Copa max_bw (shipped):** 6–24 × the link (E04).
- **quinn BBR max_bw:** over-reads (§24 O3). §2.1's dip windows show the same over-read.
- **bbr_rs b̂ (`[QCC] qbw`, `bind.out` (2), (4)):** b̂ / link payload rate on 69c g3 CAND rows, p05 / p50 / p95:

  | cell, leg | b̂ / link |
  |---|---|
  | c2 | 1.022 / 1.054 / 1.105 |
  | c8 leg 0 | 1.022 / 1.054 / 1.104 |
  | c8 leg 1 | 1.014 / 1.038 / 1.071 |
  | c1s | 0.981 / 1.012 / 1.119 |
  | c1d | 0.67–0.68 / 0.99 / 1.06–1.08 |

  - It is honest and per path. But it exists only under `bbr_rs`, not under main's quinn BBR, and its unit is wire bytes.
  - **Still not available on main (review, 2026-12-02, stands).** On the post-fix rows above (69c g3 and 69b k, after `d3697f66`), b̂ reads 1.03–1.06 × the link (p50 by cell and leg), with quinn app-limited on ≤ 17 % of ticks. So the reading is not an app-limited artefact. But b̂ is `bbr_rs`'s, and main runs quinn's BBR. R̂ is test-only on `bbrrs-std5` and has never been read on the VM.
  - On every bbr_rs row (g3 CAND, k R4 and G), the store bound below its ceiling on only 9–11 % of ticks at c2 and c8, all at t < 10 s. b̂ read 1.04–1.06 × the link there.
  - The caps on those ticks were 483–1 206 at c2 and 1 391–3 142 at c8, 3–9 × the knee. **b̂ was never read with the store binding near the knee, so §27's circularity is untested for it** (and §27 itself predates the fixes; see the list above).
- **Little (F2):** needs no estimator and is honest by definition. It is a closed loop on its own output, and §3 shows where it lands.

## 3. Test on stored rows

**Method** (`maps.py` → `maps.out`; `floorstats.py`, `holdtime.py`, `bind.py`, `probertt.py`, `qmin.py`):
- **Maps.** Static store maps from §56 (`rep56`), §60 (`rep60a`, `rep60b`). Per arm, LATE window (t ≥ 15 s; c1s ≥ 5 s):
  - the per-path first-source placement rate (`[C8CONV-S] sp=` deltas, source units);
  - goodput over the session's largest static arm.
- **Exclusions.**
  - c1 rows with quinn's window below the BDP on > 10 % of ticks are QUINN-COLLAPSE and left out, as `rep56-score.txt` does. The c1s map then reproduces that score: 0.79 / 0.89 / 0.935 / 0.963 at W 384 / 512 / 768 / 1 024.
  - §54b's arms (c8 W 1 280–4 096) sit above the knee and are left out.
- **Time inputs,** each labelled by source:
  - **TOP** = netem 2(D+J), an **oracle**. No stored row logs a drained-round maximum.
  - **TOP × 0.96 and × 1.04** = the simulator's R̂ band.
  - **P90F** = the app-echo p90 on §60's floor arm (`[WSTAT]`), the highest app-loop statistic logged on a queue-free pool. It is a lower bound on a drained-round maximum.
  - **QMIN** = the median of quinn's `rtt.min()`.
- **Settings:** q = 0.10 (Bulk). F1 uses L_src = link datagrams/s ÷ 1.032.

**F1 (honest link rate):**

| T input | c2: ask (ask/knee, gp/ctl) | c8 total: ask (ask/knee, gp/ctl) | c1s: ask (gp/ctl) |
|---|---|---|---|
| TOP (oracle) | 167.9 (1.00, 0.952) | 272.8 (0.80, 0.910) | 209.8 (0.564) |
| TOP × 0.96 / × 1.04 | 161.2 / 174.6 (0.937 / 0.966) | 261.9 / 283.7 (0.903 / 0.918) | 201.4 / 218.2 (0.553 / 0.575) |
| TOP, b̂ in place of L (p50 per tick) | 176.9 (≈ 0.97) | 285.7 (≈ 0.92) | 212.3 (≈ 0.57) |
| P90F (app, floor arm) | 170.1 (1.01, 0.956) | 282.9 (0.83, 0.917) | 344.1 (0.736) |
| QMIN | 71.7 (0.43, 0.459) | 134.4 (0.40, 0.644) | 223.5 (0.581) |
| shipped (Copa inputs) | pinned, ceiling on 1.000 of LATE ticks | 0.878 | 0.993 |

**F2 (Little, closed loop read off the map).** A stable point is a downward crossing of r(W) = ask/W = 1.

| T input | c2 landing (gp/ctl) | c8 landing (gp/ctl) | c1s |
|---|---|---|---|
| TOP | 146 (0.868) | **107 (0.535)** | r < 1 on every arm: runs to the floor |
| TOP × 0.96 / × 1.04 | 119 (0.733) / 165 (0.946) | 74 (0.384) / 138 (0.659) | to the floor |
| P90F | 154 (0.903) | 160 (0.748) | 149 (0.455) |
| QMIN | to the floor | to the floor | to the floor |

**Bind fractions:**
- **F1** with constant honest inputs asks 72–344, against ceilings of 2 048 / 4 096 and a floor of 10. Ceiling share 0 and floor share 0 at every cell.
- **F1 with b̂ per tick:** 0 / 0 at c2, c8, c1s and c1d (`bind.out` (2)).
- **F2 per tick** on the static rows (1 s source counts): ceiling 0.000 and floor 0.000 at c2, c8 and c1s (`bind.out` (3)). That is the open-loop share.
- **F2 in closed loop at c1s runs to the floor:**
  - r(W → 0) → 1.1 × 2.0 / F̂ 2.38 = 0.92 < 1;
  - so the predicted floor bind there is ≈ 1;
  - that is the degenerate case of measurement-discipline rule 18.
- **The shipped law**, for reference, on 69c g3 BASE: ceiling share 1.000 (c2), 0.878 (c8), 0.993 (c1s) and 0.000 (c1d) of LATE ticks.

**Readings:**
- **c2.** Every top-type input lands on the 0.95 point, not in the flat region.
  - F.md R1's "1.00" is this row: it means "at the 0.95 point", not "at no cost".
  - Reaching 0.98 needs R̂ = 17.9 ms, 1.12 × the top.
  - **The fit is partly coincidence.** At the 0.95 points the non-loop residual W₉₅ − L_src·2(D+J) is 0.09–0.14 of the pipe, with the loop already at its top. Fable's review reads c2 17–19 of 152.6 slots and c3 9–10 of 95.4; this doc's map reads c2 13–17 over §60's six W₉₅ (165.7–169.7) and c3 13.3 (108.7 − 95.4).
  - So at Bulk, q = 0.10 is funding that residual (holes, batching, engine timers), not the sentence's standing queue. The match of (1 + q(Bulk))·2(D+J) to the knee is not evidence for q's role in (1). Off Bulk, where q falls to 0.05, the same law would leave part of the residual unfunded.
  - The app-echo `rtt=` and `wrtt=` fields are printed in whole milliseconds. On a 16–19 ms loop the c2 comparisons above sit at that resolution.
- **c8, F1.** The law reaches 0.80–0.83 of the knee.
  - The gap is the coupling: the fast leg queues while the slow leg is funded.
  - At W 512, leg 0's wire loop is 2.3 × its top. So the store's time is not any one leg's loop top.
- **c8, F2 has a starvation fixed point.**
  - Below W 320 the placement starves leg 1: its delivered λ₁ is 3–35 /s at W 32–160, against a 1 908 /s link.
  - The term λ₁·R̂₁ then vanishes, so the law cannot fund the leg it starves.
  - The Little form reads its own placement, so it is self-consistent at 0.4–0.75 of control. This is the c8 face of §23's circularity.
- **c1s.** The cell is receiver-bound.
  - T_hold is already 2.99 ms at W 64, and 10.27 ms at the 0.95 point.
  - The wire top (2.0 ms) and the app floor-arm p90 (3.28 ms) fall short by 4.7 × and 2.8 ×.
  - Nothing in the queue-free loop carries the receiver's batching term (`store-law-state.md` §7.1).
- **Across δ: untestable on stored rows.**
  - No off-Bulk static map exists. The off-Bulk knees are λ_src rescalings, not measurements.
  - The law's δ authority is (1 + q) going from 1.10 to 1.05: −4.5 % from Bulk to Realtime at fixed λ. On the Bulk map that moves c2's F1 ask from 167.9 to 160.3 (0.93 of control).
  - Continuity: (1 + q) moves ≤ 0.02 % per ±2 % nudge between the presets, and 0 at the Bulk and Realtime clamp edges (F.md F01 §5).

## 4. Verdict

| candidate | c2 | c8 | c1s | across δ | verdict |
|---|---|---|---|---|---|
| (a) drained-round R̂, on main | — | — | — | — | **NOT AVAILABLE.** Pinned: quinn's ProbeRtt round runs at 2.5 × the pipe. Binding: quinn skips ProbeRtt, and the wire carries the law's own queue (ratchet). Only a store-made drain would give one, which is an owner ruling (§24) |
| (a) R̂ under bbr_rs (the oracle TOP stands in) | 0.95 point (−5 %) | **0.80 of knee, 0.91** | **0.56 of control** | untestable | **FAILS c8 and c1s** |
| (b) quinn `rtt.min()` | 0.43 of knee | 0.40 | 0.58 | — | **FAILS by shape** (floor statistic). At c1d it is below propagation on 23 of 24 path-rows |
| (c) bbr_rs b̂ as F1's rate | honest (1.05 × the link) | honest | honest | — | the input is **OK but not on main**, and untested with the store binding near the knee. It does not rescue (a) |
| (c) Little form F2 (no rate) | 146 (0.87) | **107 (0.54), a starvation point** | floor | — | **FAILS** |

**The lead's claim holds at c2 and c3 only, and there partly by coincidence (§3 readings: q(Bulk) funds the non-loop residual).** The claim is that rate × time × (1 + q) reproduces the knees when fed the top.
- At c3: 1.1 × 1 908 × 50 ms = 104.9, against W₉₅ 108.7 (F.md R1).
- It fails at c8 and c1s. There the store holds more than one queue-free loop per path: the slow leg's share at c8, and the receiver's batching at c1s.

**No engine code this round.** What would move it is a sentence with those two terms:
- the coupled floor Φ (`store-law.md` R6, untested off symmetric shaping);
- a receiver-bound term (F.md F01 step 5; τ_rel was withdrawn as mostly an engine timer).

After those, a drained-round or app-side top would supply the queue-free part. The node's current plain sentence overstates the lead. §7 proposes a replacement.

## 5. Red-first tests (for whichever store law ships; marked where red on this candidate)

These run in the simulator (`raptorpath/tests/sim_*`, `--features sim,test-seams`). The asymmetric cell needs per-path
link knobs in `sim_support`, a tools change (F.md R3 test 1).

1. **`store_cap_is_not_a_constant_at_load`**
   - Cells: N = 1 (SIM-40) and N = 2 (100 / 20 Mbit/s, 5 ± 3 / 20 ± 5 ms).
   - Asserts: the share of LATE `[DIAG]` ticks (t ≥ 15 s) with the window at N·pool is < 0.5, and the share at the floor is < 0.5.
   - Red on main, where the cap is pinned.
2. **`store_funds_the_slow_leg`**
   - Cell: N = 2, asymmetric, Bulk.
   - Asserts: at the law's LATE operating point, leg 1's delivered source rate is ≥ 0.8 of its link source rate.
   - Witness: leg 1 has placements > 0 in every LATE second.
   - **Red on F2-TOP by the §3 map** (λ₁ ≤ 35 /s below W 160). It catches a Little form's starvation point.
3. **`two_starts_one_point`**
   - Cells: N = 1 and N = 2.
   - Asserts: a start-low run (boot) and a start-high run (held at the ceiling for 15 s, then released) end within ±10 % of each other on LATE ticks, and both pass test 1.
   - Guards against §43's BISTABLE and against an R̂ read while the store binds (the §2.1 ratchet).
4. **`store_time_follows_delta_at_fixed_r`** (F.md R3 test 2, unchanged)
   - Asserts: store time n̄/λ_src at δ = 50 is ≤ that at δ = 0.005, non-strict since q clamps at the presets.
   - Witness: repair slots = 0 and λ_src within 1 % in both runs, else the pair is void.

Pure functions (FORMULA-FIRST; ledger rule 17):

5. **Absolute at N = 1 and N = 2** for (1), with q = 0.10:
   - λ = 9 538.0 /s and R̂ = 16 ms give 167.87, so the cap is 168;
   - adding λ₂ = 1 907.9 /s and R̂₂ = 50 ms gives 272.80, so the cap is 273;
   - two equal legs give exactly 2 × the N = 1 value;
   - the clamp gives 10 and N·pool, and a bind gauge reports both shares.
6. **±2 % continuity** through Realtime, Auto and Bulk, on (1) at fixed λ and R̂:
   - the cap moves ≤ 0.02 % per nudge;
   - it is non-increasing in δ everywhere, and strictly decreasing only at Auto (b(δ) clamps at Bulk and Realtime);
   - it is paired with test 4, because continuity passes on a constant.
7. **If (a) is built:**
   - a drained round ignores events that ack packets ≤ P_d (bbrrs Amendment 1);
   - R̂ is replaced each round and never max-accumulated, so it cannot ratchet;
   - a round whose in-flight exceeds b̂·m̂ yields no sample (the "drained" clause). This is red against a wrapper fed by quinn's BBR, or fed by a binding store;
   - execution witness: `qru_us` > 0 on every live leg.

## 6. VM guard shape (`guard-offbulk.md`, offbulk-v2, §6.1)

**Not registered, because there is no candidate.** This is the shape for the store law that does ship.

- **Variant:** law.
- **Stages.** The change reaches the repair path through the store, which bounds what repair can be sent. So **off-Bulk stages are mandatory:**
  - the core: A (c2 and c8, Auto, 600 MB), R, P and M;
  - **C**, because the law reads δ (`reads: delta`), at c8 too (`reads: multipath`);
  - **Bulk 41d G** stays as the Bulk check. It is never the source of a repair-path prediction.
- **Law gauge:** the post-bound cap per tick plus the ask (`[SUMCAP] cap= ask=`, on main), with a new LATE-tick ceiling and floor share. ACTS means the CAND ceiling share is < 0.5 where BASE reads ≥ 0.88.
- **Bind gauges in the closure:** the ceiling N·pool, the floor 10, and the R̂ window or drain if there is one. Each is a `GUARD-BIND` line.
- **Held cells today** (absolute clauses): A c8 (E06) and L.
- **Batching (§6.1).**
  - Members share the store's inputs (`depends_on`: E03, E04, F01).
  - If F02's source bound or F04's arm deletion ships in the same window, they stack after F01, with S−1 = main + F01.
  - A member whose gauge reads silent makes the batch GUARD-BLIND for that member.
- **Registered predictions at the CAND landing, against BASE:**
  - in-order delay down in every A, R and M pool: c2 0.41 → about 0.02 s, c8 4.4 → about 0.09 s at W 512 (§56);
  - goodput within the guard's tolerance only if the law lands at or above the 0.98 point. A 0.95-point landing (this candidate at c2) costs −3 to −5 % and would read FAIL. It is a trade clause only by an owner line.
- **c1s is a veto cell** for any law without a receiver term. It is predicted at 0.56–0.80 of control.

## 7. Owner questions and roadmap text (proposed, not applied)

**Owner questions:**
1. **A store-made drain.** Hold O ≤ Σλ̂ᵢm̂ᵢ for one round per 10 s, then read the app-echo maximum.
   - §24 called this a mode. Is a time-scheduled, dial-free drain acceptable?
   - It is the only way the store gets a drained round on main's quinn BBR. It is not sufficient (§3).
2. **c2's target.** Is a law that lands on the 0.95 point (−5 %) acceptable, or must it reach the 0.98 point (R̂ × 1.12)?
3. **Which term first.** The sentence needs a c8 coupling term and a c1s receiver term. Which is derived first?

**Proposed roadmap edits** (for the coordinator):
- **`store-fix-holding-time`:** the state stays `next`.
  - Append to notes: "2026-12-02 store-holding (branch `store-holding`): fed the oracle top the law lands at c2's 0.95 point, 0.80 of c8's knee (0.91 of control), 0.56 of c1s control. Drained-round R̂: quinn BBR's ProbeRtt runs at 2.5 × the pipe while the store is pinned, and is skipped while the store binds (the wire then carries the law's own queue). rtt.min() is the floor. The Little form starves leg 1 at c8. No build."
  - New plain sentence: "The store limit fed the top of the queue-free loop fits only the one-path jittered cells. At the two-path cell and the fast receiver-bound cell the store must hold more than one loop, so the holding time needs two more terms."
- **`store-fix-maxbw-minrtt`:** append to notes:
  - "Untested candidates now tested (store-holding §2). quinn rtt.min() is a floor statistic (F1 0.40–0.43 of the knee) and reads below propagation on 23 of 24 c1d path-rows. bbr_rs b̂ reads 1.01–1.06 × the link on the VM (69c g3, 69b k), but only under bbr_rs, and never with the store binding near the knee."
  - Eight failures, plus one honest rate that main does not run. §27 is qualified: it predates the app-limited fix `d3697f66`, read `pacing_rate` rather than `qbw`, and predates the window law and one-round ProbeRtt; a post-fix re-run is being registered.

## 8. Files and reproduction

| script | output | what it gives |
|---|---|---|
| `maps.py` | `maps.out` | per-arm λ per path, goodput, wire / app / Copa RTT medians; QUINN-COLLAPSE c1 rows dropped |
| `floorstats.py` | `floorstats.out` | `[WSTAT]` app-loop tmin / p10 / p50 / p90 per leg on §60's arms |
| `holdtime.py` | `holdtime.out` | the map, the needed holding times and goodput points, F1 and F2 per candidate |
| `bind.py` | `bind.out` | per-tick bind shares (shipped, F1 with b̂, F2), b̂ / link, b̂ under a binding store |
| `probertt.py` | `probertt.out` | quinn BBR's ProbeRtt dips (pinned regime) and the wire loop at the knee arms (binding regime) |
| `qmin.py` | `qmin.out` | quinn `rtt.min()` on every bbr_rs row |

**To reproduce:**
1. Unpack the stored tarballs under one root:
   - `s56/` ← `docs/l1-raw/s56/rep56-diag-ld.tgz`;
   - `s60a/` and `s60b/` ← `docs/l1-raw/s60/rep60{a,b}-diag-ld.tgz`;
   - `s54/` ← `docs/l1-raw/s54/rep54b-diag-ld.tgz`;
   - `g3/` ← `docs/l1-raw/bbrrs69c/69c1/g3/diag-ld.tgz`;
   - `k/` ← `docs/l1-raw/hoff69/69b/k/diag-ld.tgz`.
2. Run `python -I <script> <root>`. `holdtime.py` takes `maps.out <root>` instead.
