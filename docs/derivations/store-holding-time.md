# store-holding-time: the store law fed the top of the queue-free loop (formula first, 2026-12-02)

Node `store-fix-holding-time` (with `store-fix-maxbw-minrtt`, `store-defect-cap-constant`; ledger F01, E03, E04).
Base: github/main `8259fa1c`. Docs and host Python only: no cargo, no VM. Every number is *post hoc*,
read off stored rows. Scripts and outputs: `store-holding-time/` (§8).

## 0. Result

**No candidate holds at every stored cell, so nothing is built.** The lead's law is
cap = (1 + q(δ))·Σᵢ λᵢ·R̂ᵢ, where R̂ is the top of the queue-free loop.

- **c2.** Fed the oracle top 2(D + J), the law lands exactly on the knee: W 168, the 0.95 goodput point.
  The flat region starts at 192 and would need R̂ = 1.15 × the top.
- **c8.** It asks 0.80 of the knee (W 273 against 340), at 0.91 of control.
- **c1s.** It asks W 210, at 0.60 of control. The cell is receiver-bound and needs about 4 × the top.
- **Shape.** The three cells need 1.15, 1.9 and about 4 times the same statistic. So no statistic of the
  queue-free loop is the store's holding time. The sentence is missing the c8 coupling and the c1s
  receiver term. Both were already open (`store-law.md` R6, F.md F01 step 5).
- **Inputs.**
  - (a) On main, the drained-round R̂ has no drained round to read. Quinn's own ProbeRtt runs at 2.5 × the pipe.
  - (b) quinn's `rtt.min()` is the floor statistic, at 0.39–0.43 of the knee.
  - (c) The one honest per-path rate on record is `bbr_rs`'s b̂ (1.01–1.05 × the link on the VM). It does not exist under main's quinn BBR.
  - The rate-free Little form collapses: to 0.54 of control at c8 (slow-leg starvation) and to the floor at c1s.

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
- **Order in N.** 1: a sum over paths with a linear ceiling. At N = 1 it has one term; no path-count branch.
- **Units.** Source seqs/s × s = source seqs, the store's unit. F1 must convert a wire rate by (1 − repair share). The shipped law misses this (×1.03 Bulk, ×1.22–1.32 Auto; F.md F01 2a).
- **Monotone** non-decreasing in λ, R̂ and q.
- **δ.** It enters only through q(δ) = (b(δ) + 1)/30 ∈ [0.05, 0.10] (`store_cap.rs::codel_setpoint_q`, RFC 8289 §3.2). That is continuous, and non-strict at Bulk and Realtime, where b(δ) clamps.
- **No ρ, no hint.**
- **Agreement.** The expression agrees with the sentence, so a failure in §3 is a failure of the sentence.

**What the stored maps say the sentence must equal (Little, `holdtime.out`).** At a static store W the
holding time is T_hold = W / Σλ_src. For F2 to land at W, (1 + q)·R̂ = T_hold(W). At Bulk:

| cell | knee (0.95) W, T_hold, needed R̂ | flat edge W, T_hold, needed R̂ | 2(D+J) (rate-weighted) |
|---|---|---|---|
| c2 | 168, 18.49 ms, **16.81 ms** | 192, 20.30 ms, **18.45 ms** | 16.0 ms |
| c8 (total) | 340, 31.70 ms, **28.82 ms** | 512, 45.77 ms, **41.61 ms** | 21.7 ms (16 / 50 by leg) |
| c1s | no plateau; 0.98 point at W 768: T_hold 8.89 ms, **8.08 ms** | — | 2.0 ms (app p90 on the floor arm 3.28 ms) |

## 2. Symbols and their candidate sources

| symbol | provenance |
|---|---|
| q(δ) | cited: RFC 8289 §3.2 (5–10 % of RTT); the affine map onto b(δ) is declared (unchanged from main) |
| floor 10 | resource bound (`[SUMCAP] floor=`), unchanged |
| N·pool, pool 2 048 | resource bound with **no current provenance** (F.md F01 §3), unchanged |
| R̂ᵢ | **open:** candidates (a), (b) below; neither honest on main |
| λᵢ | **open:** candidate (c) below; F2 reads none |

### 2.1 (a) The drained-round R̂

The definition is `bbrrs-upper-loop-registration.md` §2 and Amendment 1, on `github/bbrrs-std5` `9d8b8807`. R̂ is the maximum loop sample over
the events that ack a packet sent after the drain moment P_d, within the latest drained round. It is drained only if
**the drained window ≤ L·R_ld**. In the simulator R̂ reads 0.96–1.04 × 2(d + j) in all 20 cells. j = 0 and c1-type
cells are not scored there (§8, "Not scored").

- **Is it available per path for the store on main? No.**
  - **Main's wire CC is quinn's BBR** (`transport/quic.rs:194`, `BbrConfig::default()`; quinn-proto 0.11.14).
    - Its ProbeRtt fires every 10 s (`congestion/bbr/mod.rs` `is_min_rtt_expired`, keyed to the last ProbeRtt start).
    - Its window is `get_probe_rtt_cwnd` = 0.75·max_bw·min_rtt (`PROBE_RTT_BASED_ON_BDP = true`).
    - Its max_bw over-reads (×3–20 at c2, median ×7.6; status §24 O3).
    - So the substrate's ProbeRtt round is **not drained**. On the 12 + 12 main rows of plan 69c g3 (`probertt.out`):

    | cell, leg | quinn window in the dip / pipe L·2(D+J) (p10/p50/p90) | wire srtt in the dip / 2(D+J) (p10/p50/p90) |
    |---|---|---|
    | c2 | 2.06 / 2.54 / 3.46 | 1.87 / 3.44 / 8.57 |
    | c8 leg 0 | 0.06 / 2.52 / 5.80 | 1.51 / 2.88 / 8.19 |
    | c8 leg 1 | no ProbeRtt pattern; window 2.0–8.0 × pipe | 1.59 / 3.88 / 7.14 |

    The dips repeat at t ≈ 20.3, 30.3, 40.3, 50.4 s, about 40 ms of wire srtt against a 16 ms top. A max
    over such a round reads ≥ 2.4–3.4 × the top. This is §24's kill test for option 1 again, one level down.
  - **The engine cannot see quinn BBR's mode either.** The controller's state is private. `congestion_state()` yields
    `window()` only. A pass-through `Controller` wrapper (the `cc_sim.rs` `ProbeCc` pattern) would see `on_ack`'s
    sent time and `on_end_acks`' in-flight, but the round it would watch is still not drained.
- **Under `bbr_rs`** (`RWM_QUIC_CC=bbr_rs`), the round is drained by construction:
  - its drained window is T(1) = b̂·m̂;
  - b̂ is honest on the VM (§2.3);
  - the controller is per path (`[QCC]` p0 and p1).

  Even so, R̂ exists only behind `#[cfg(test)]` switches on `bbrrs-std5`. No VM row has read it, and it is a wire statistic: it excludes
  the app-side loop (receiver report cadence, sender wake, release), which is what c1s's need is made of (§3).
- **Is there an engine-side drained moment? Not today.**
  - The store's pause (`O ≥ cap`) is the *full* state, not a drained one.
  - A store-made drain would create one: hold O ≤ Σᵢ λ̂ᵢ·m̂ᵢ for one round every W_m, then read the app-echo maximum of the seqs sent after it.
  - That is the periodic drain status §24 recorded as "a mode, which CLAUDE.md forbids". **This is an owner ruling, not designed here.** §3 shows it would not save the law either: the law fails at c8 and c1s even on the oracle top.

### 2.2 (b) quinn's wire `rtt.min()`

- **What it is.** A lifetime minimum of `latest`, with no expiry and no ack-delay adjustment (`connection/paths.rs:332`), on the wire clock.
- **What it reads** (`[QCC] qmin_us`, 69c g3 CAND rows):
  - 6.23–6.32 ms at c2;
  - 6.86 / 35.7–37.3 ms at c8;
  - 2.11–2.12 ms at c1s;
  - **0.44 ms and 0.95 ms on c1d CAND s42 r1**, below the 2 ms propagation delay: a lifetime minimum that can latch an impossible sample.
- **Verdict.** It is the floor statistic, F.md R1's "true minimum" row. It fails by shape:
  - F1 ask/knee is 0.39 (c2) and 0.43 (c8);
  - F2's r(W) < 1 on every stored arm of every cell, so the closed loop runs to the floor.
- **Possible role.** At most a floor or anchor, e.g. m̂ in a drained window. It has no echo-minus-wire offset (`store-law-state.md` §3.2).

### 2.3 (c) The rate

**The seven failures on record** (node `store-fix-maxbw-minrtt`):
- the send-interval sampler under-reads ×0.1–0.5 (§23);
- quinn's rate and the loop-time options fail (§24);
- bbr_rs's delivered rate is circular at c2 (§27);
- the derivation from committed ledgers does not close (§34);
- receiver dispersion is NOT-YET (§36, §40);
- the netem-oracle L converges only at c2 (§43b);
- the power-seeking law is not viable (§29).

**This round:**
- **Copa max_bw (shipped):** 6–24 × the link (E04).
- **quinn BBR max_bw:** over-reads (§24 O3). §2.1's dip windows show the same.
- **bbr_rs b̂ (`[QCC] qbw`, 69c g3 CAND rows, `bind.out`):** b̂ / link payload rate, p05 / p50 / p95:

  | cell, leg | b̂ / link |
  |---|---|
  | c2 | 1.022 / 1.054 / 1.105 |
  | c8 leg 0 | 1.022 / 1.054 / 1.104 |
  | c8 leg 1 | 1.014 / 1.038 / 1.071 |
  | c1s | 0.981 / 1.012 / 1.119 |
  | c1d | 0.67–0.68 / 0.99 / 1.06–1.08 |

  **Honest, and per path. But:**
  - it exists only under `bbr_rs`, not under main's quinn BBR;
  - its unit is wire bytes, so it needs the (1 − r) conversion;
  - every CAND row ran with the store pinned at its ceiling, so it has never been read under a binding store, and §27's circularity is untested for it.
- **Little (F2):** needs no estimator and is honest by definition. It is a closed loop on its own output, and §3 shows where it lands.

## 3. Test on stored rows

**Method** (`maps.py` → `maps.out`, `floorstats.py`, `holdtime.py`, `bind.py`, `probertt.py`):
- **Maps.** Static store maps from §56 (`rep56`), §60 (`rep60a`, `rep60b`) and §54b. Per arm, LATE window (t ≥ 15 s; c1s ≥ 5 s):
  - the per-path first-source placement rate (`[C8CONV-S] sp=` deltas, source units);
  - goodput over the session's largest static arm.
- **Time inputs**, labelled by source:
  - **TOP** = netem 2(D+J), an **oracle**: no stored row logs a drained-round max. TOP×0.96 and ×1.04 is the simulator's R̂ band.
  - **P90F** = app-echo p90 on §60's floor arm (`[WSTAT]`): the highest app-loop statistic logged on a queue-free pool. It is a lower bound on a drained-round max.
  - **QMIN** = quinn `rtt.min()`.
- **Settings.** q = 0.10 (Bulk). F1 uses L_src = link datagrams/s ÷ 1.032.

**F1 (honest link rate):**

| T input | c2 ask (ask/knee, gp/ctl) | c8 ask total (ask/knee, gp/ctl) | c1s ask (gp/ctl) |
|---|---|---|---|
| TOP (oracle) | 167.9 (1.00, 0.952) | 272.8 (0.80, 0.910) | 209.8 (0.602) |
| TOP × 0.96 / × 1.04 | 161.2 / 174.6 (0.937 / 0.966) | 261.9 / 283.7 (0.903 / 0.918) | 201.4 / 218.2 (0.59 / 0.61) |
| TOP with bbr_rs b̂ in place of L (per tick, p50) | 176.9 (≈ 0.97) | 285.7 (≈ 0.92) | 212.3 (≈ 0.60) |
| P90F (app, floor arm) | 170.1 (1.01, 0.956) | 282.9 (0.83, 0.917) | 344.1 (0.774) |
| QMIN | 65.8 (0.39, 0.424) | 146.9 (0.43, 0.695) | 222.4 (0.618) |
| shipped (Copa inputs) | pinned: ceiling on 1.000 of LATE ticks | 0.878 | 0.993 |

**F2 (Little, closed loop read off the map; a stable point is a downward crossing of r(W) = ask/W = 1):**

| T input | c2 landing (gp/ctl) | c8 landing (gp/ctl) | c1s |
|---|---|---|---|
| TOP | 146 (0.868) | **107 (0.535)** | r < 1 on every arm: to the floor |
| TOP × 0.96 / × 1.04 | 119 (0.733) / 165 (0.946) | 74 (0.384) / 138 (0.659) | to the floor |
| P90F | 154 (0.903) | 160 (0.748) | 142 (0.465) |
| QMIN | to the floor | to the floor | to the floor |

**Bind fractions:**
- F1 with constant honest inputs asks 66–344, against ceilings 2 048 / 4 096 and floor 10: ceiling 0, floor 0 on every cell.
- With b̂ per tick the shares are also 0 / 0 at c2, c8, c1s and c1d (`bind.out` (2)).
- F2 per tick on the static rows (1 s source counts): ceiling 0.000, floor 0.000 at c2, c8, c1s (`bind.out` (3)). That is the open-loop share.
- In closed loop, F2 at c1s runs to the floor: r(W → 0) → 1.1 × 2.0 / F̂ 2.38 = 0.92 < 1, so the predicted floor bind there is ≈ 1. This is the degenerate case of measurement-discipline rule 18.
- The shipped law, for reference: ceiling share 1.000 (c2), 0.878 (c8), 0.993 (c1s), 0.000 (c1d) of LATE ticks on 69c g3 BASE.

**Readings:**
- **c2.** Every top-type input lands on the knee, which is the −5 % point. None lands in the flat region (≥ 192).
  F.md R1's "1.00" is this row. It means "at the 0.95 point", not "at no cost". The guard's goodput clause
  would read the −3 to −5 %.
- **c8, F1.** 0.80–0.83 of the knee. The gap is the coupling: the fast leg queues while the slow leg is
  funded. At W 512 leg 0's app loop is 39 ms against a 16 ms top. So the store's time is not any one leg's
  loop top.
- **c8, F2 has a starvation fixed point.**
  - Below W 320 the placement starves leg 1: its delivered λ₁ is 3–35 /s at W 32–160, against a 1 908 /s link.
  - So leg 1's term λ₁·R̂₁ vanishes, and the law cannot fund the leg it starves.
  - The Little form reads its own placement, so it is self-consistent at 0.4–0.75 of control. It is the c8 face of §23's circularity.
- **c1s.**
  - It is receiver-bound: T_hold is 3.06 ms already at W 64 and 8.9 ms at the 0.98 point.
  - The wire top (2.0 ms) and the app floor-arm p90 (3.28 ms) are 4.0 × and 2.5 × short.
  - Nothing in the queue-free loop carries the receiver's batching term (`store-law-state.md` §7.1).
- **Across δ: untestable on stored rows.** No off-Bulk static map exists, and the off-Bulk knees are λ_src rescalings, not measurements.
  - The law's δ authority is (1 + q) from 1.10 down to 1.05: −4.5 % from Bulk to Realtime at fixed λ.
  - On the Bulk map that moves c2's F1 ask from 167.9 to 160.3, which is 0.93 of control.
  - Continuity: q moves ≤ 0.20 % per ±2 % nudge between the presets and 0 at the Bulk and Realtime clamp edges (F.md F03).

## 4. Verdict

| candidate | holds at c2 | c8 | c1s | across δ | verdict |
|---|---|---|---|---|---|
| (a) drained-round R̂, on main | — | — | — | — | **NOT AVAILABLE:** quinn's ProbeRtt round is not drained (window 2.5 × pipe, srtt 3.4 × top). No engine-side drained moment exists without a store drain, which is an owner ruling (§24) |
| (a) R̂ under bbr_rs (oracle TOP stands in) | at the knee, −5 % | **0.80 of knee** | **0.60 of control** | untestable | **FAILS c8, c1s** |
| (b) quinn `rtt.min()` | 0.39 of knee | 0.43 | 0.62 | — | **FAILS by shape** (floor statistic); c1d reading 0.44 ms is a defect |
| (c) bbr_rs b̂ as F1's rate | honest (1.05 × link) | honest | honest | — | input **OK, but not on main**, and untested under a binding store; does not rescue (a) |
| (c) Little F2 (no rate) | 146 (0.87) | **107 (0.54), starvation point** | floor | — | **FAILS** |

**The holding-time lead's claim (rate × time × (1 + q) reproduces the knees when fed the top) holds at c2
and c3 only** (c3: 1.1 × 1 908 × 50 ms = 104.9 against W₉₅ 108.7, F.md R1). It does not hold at c8 or c1s.
There the store holds more than one queue-free loop per path: the slow leg's share at c8, and receiver
batching at c1s. **No engine code this round.**

What would move it is a sentence with those two terms:
- the coupled floor Φ (`store-law.md` R6, untested off symmetric shaping);
- a receiver-bound term (F.md F01 step 5; τ_rel was withdrawn as mostly an engine timer).

Then a drained-round or app-side top for the queue-free part. The node's
current plain sentence overstates the lead. Proposed replacement in §7.

## 5. Red-first tests (for whichever store law ships; each is red on this candidate where marked)

Simulator (`raptorpath/tests/sim_*`, `--features sim,test-seams`). The asymmetric cell needs `sim_support`
link knobs per path (a tools change, F.md R3 test 1).

1. **`store_cap_is_not_a_constant_at_load`**, N = 1 (SIM-40) and N = 2 (100/20 Mbit/s, 5 ± 3 / 20 ± 5 ms): the share of LATE `[DIAG]` ticks (t ≥ 15 s) with the window at N·pool is < 0.5, and at the floor < 0.5. Red on main (pinned).
2. **`store_funds_the_slow_leg`**, N = 2 asymmetric, Bulk: at the law's LATE operating point, leg 1's delivered source rate is ≥ 0.8 of its link source rate. Witness: leg 1 placements > 0 in every LATE second. **Red on F2-TOP by the §3 map** (λ₁ ≤ 35 /s below W 160). This is the test that catches a Little form's starvation point.
3. **`two_starts_one_point`**, N = 1 and N = 2: a start-low (boot) and a start-high run (held at the ceiling for 15 s, then released) end within ±10 % on LATE ticks, and both pass test 1. This guards against §43's BISTABLE and a queue-latched R̂.
4. **`store_time_follows_delta_at_fixed_r`** (F.md R3 test 2, unchanged): store time n̄/λ_src at δ = 50 is ≤ at δ = 0.005 (non-strict, since q clamps at the presets), with repair slots = 0 and λ_src within 1 % in both runs, else void.

Pure functions (FORMULA-FIRST, ledger rule 17):

5. **Absolute at N = 1 and N = 2** for (1) with q = 0.10:
   - λ = 9 538.0 /s, R̂ = 16 ms gives 167.87 (cap 168);
   - adding λ₂ = 1 907.9 /s, R̂₂ = 50 ms gives 272.80 (cap 273);
   - two equal legs give exactly 2 × the N = 1 value.
   - The clamp gives 10 and N·pool, and a bind gauge reports both shares.
6. **±2 % continuity** through Realtime, Auto and Bulk on (1) at fixed λ and R̂:
   - the cap moves ≤ 0.20 % per nudge;
   - it is non-increasing in δ everywhere and strictly decreasing only at Auto, since b(δ) clamps at Bulk and Realtime.
   - This is paired with test 4, because a continuity test passes on a constant.
7. **If (a) is built:**
   - a drained round ignores events that ack packets ≤ P_d (bbrrs Amendment 1);
   - R̂ is replaced each round, never max-accumulated (no ratchet);
   - a round whose window exceeds b̂·m̂ yields no sample (the "drained" clause, red against a quinn-BBR-fed wrapper);
   - an execution witness `qru_us` > 0 on every live leg.

## 6. VM guard shape (`guard-offbulk.md`, offbulk-v2, §6.1)

**Not registered: no candidate.** The shape below is for the store law that does ship.

- **Variant: law.** The change reaches the repair path through the store, which bounds what repair can be
  sent. So **off-Bulk stages are mandatory:** core A (c2 and c8 Auto, 600 MB), R, P and M. **C** is added because
  the law reads δ (`reads: delta`), at c8 too (`reads: multipath`).
- **Bulk 41d G** stays as the Bulk check. It is never the source of a repair-path prediction.
- **Law gauge:** the post-bound cap per tick plus the ask (`[SUMCAP] cap= ask=`, on main), with a new LATE-tick ceiling and floor share. ACTS means the CAND ceiling share is < 0.5 where BASE reads ≥ 0.88.
- **Bind gauges in the closure:** ceiling N·pool, floor 10, and the R̂ window or drain if any. Each is `GUARD-BIND`.
- **Absolute held cells today:** A c8 (E06) and L.
- **Batching (§6.1).** Members share the store's inputs (`depends_on`: E03, E04, F01). If F02's source bound or F04's arm deletion ships in the same window, they stack after F01 with S−1 = main + F01. A member whose gauge is silent makes the batch GUARD-BLIND for it.
- **Registered predictions** at the CAND landing, against BASE:
  - in-order delay down at every A, R and M pool (c2 0.41 → about 0.02 s, c8 4.4 → about 0.09 s at W 512; §56);
  - goodput within the guard's tolerance only if the law lands in the flat region. A knee landing (this candidate at c2) costs −3 to −5 % and would read FAIL. It is a trade clause only by owner line.
- **c1s is a veto cell** for any law without a receiver term: it is predicted at 0.60–0.80 of control.

## 7. Owner questions and roadmap text (proposed, not applied)

1. **A store-made drain** (hold O ≤ Σλ̂ᵢm̂ᵢ for one round per 10 s, then read the app-echo max): §24 called it a mode. Is a time-scheduled, dial-free drain acceptable? It is the only way the store gets a drained round on main's quinn BBR. It is not sufficient (§3).
2. **c2's landing.** Is a law that lands on the 0.95 knee (−5 %) acceptable, or must it reach the flat region (R̂ × 1.15)?
3. **Which terms.** The sentence needs a c8 coupling term and a c1s receiver term. Which is derived first?

Proposed roadmap edits (for the coordinator):
- `store-fix-holding-time`:
  - state stays `next`;
  - notes append "2026-12-02 store-holding (`store-holding` branch): fed the oracle top the law lands at c2's 0.95 knee, 0.80 of c8's knee, 0.60 of c1s control; drained-round R̂ has no drained round under quinn BBR; rtt.min() is the floor; Little form starves leg 1 at c8. No build.";
  - plain: "The store limit fed the top of the queue-free loop fits only the one-path jittered cells; at the two-path cell and the fast receiver-bound cell the store must hold more than one loop, so the holding time needs two more terms."
- `store-fix-maxbw-minrtt`, notes append:
  - "Untested candidates now tested (store-holding §2): quinn rtt.min() is a floor statistic (F1 0.39–0.43 of knee; c1d reads 0.44 ms on a 2 ms path); bbr_rs b̂ reads 1.01–1.05 × link on the VM (69c g3) but only under bbr_rs and never under a binding store."
  - Eight failures, plus one honest rate that main does not run.

## 8. Files and reproduction

- `store-holding-time/maps.py` → `maps.out`: per-arm λ per path, goodput, wire / app / Copa RTT medians.
- `store-holding-time/floorstats.py` → `floorstats.out`: `[WSTAT]` app-loop tmin / p10 / p50 / p90 per leg on §60's arms.
- `store-holding-time/holdtime.py` → `holdtime.out`: the map, the needed holding times, F1 and F2 per candidate.
- `store-holding-time/bind.py` → `bind.out`: per-tick bind shares (shipped, F1 with b̂, F2) and b̂ / link.
- `store-holding-time/probertt.py` → `probertt.out`: quinn BBR's ProbeRtt dips on main rows.

To reproduce, unpack the stored tarballs into one root (`s56/` ← `docs/l1-raw/s56/rep56-diag-ld.tgz`; `s60a/`,
`s60b/` ← `docs/l1-raw/s60/rep60{a,b}-diag-ld.tgz`; `s54/` ← `docs/l1-raw/s54/rep54b-diag-ld.tgz`; `g3/` ←
`docs/l1-raw/bbrrs69c/69c1/g3/diag-ld.tgz`). Then run `python -I <script> <root>`; `holdtime.py` takes
`maps.out <root>`.
