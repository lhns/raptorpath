# Why `bbr_rs` plus the hand-off gate costs 2.8 % goodput at Realtime c2 (post hoc, stored rows only)

**Status:** diagnosis, 2026-12-03, corrected after review (§10). Stored VM rows only: no VM, no engine change.
Every number is post hoc. Tags: [rows] read from stored rows by a committed script, [code] read from the source at
`main` `4268b71f`, [inferred] reasoning on top of the two.

**Question.** 69b stage RT (c2, Realtime, ρ = 1, 100 MB, n = 12 per arm) read G/B goodput 0.972 at rank-sum
p < 0.0001 (`reg-handoff-gate.md` §18.1), while in-order delay fell from 117 to 32 ms. Where does the 2.8 % go, what
does the gate do at Realtime, and is the loss a price of the delay gain or a defect?

**Rows read.** `docs/l1-raw/hoff69/69b/rt` (B = main; G = `bbr_rs` + gate; Z = the candidate binary with both arms
off, the null arm: a different binary from B, not an A/A pair). `docs/l1-raw/bbrrs69c/69c1/d` (main's controller
with diagnostics off and on). No `bbr_rs`-alone (R4) row exists at Realtime in either session; the R4 comparison
comes from the 5 s saturating Realtime lead-in of the bursty W cells in 68t and 68u (`docs/l1-raw/hoff68t/rep68t`,
`hoff68u/rep68u`; c2, Realtime, ρ = 1, n = 9 per arm), older builds of the same family.

**Tick convention.** `[DIAG]`, `[HOFF]` and `[SPAN]` print every 0.25 s. A reading "at t" is the last tick at or
before t; phases are [0, 2), [2, 5) and [5, end) s, except `rlaw.out`, whose bins are [0, 2), [2, 3.5], (3.5, 5) and
[5, end).

## 0. Answer

1. **The whole 2.8 % is the source share of the symbols sent.** The link is as busy on G as on B (0.998). G sends
   19 % more repair symbols per row (55.1 k against 46.4 k), so 3.4 % fewer of the symbols on the wire are source
   [rows].
2. **About two thirds of the excess repair is sent in the first 5 s**, and the loss is mostly a start-up deficit:
   G is 5.7 k source symbols behind B at t = 2 s and 6.1 k behind at 5 s (p < 0.0001) [rows]. After 5 s no steady
   price is resolved: G's source-rate ratio times its fill ratio is 0.999 against B (§2.2).
3. **The start-up excess is the gate's, not our BBR's.** In the same seat of 68u, G is 5.5 k source symbols behind
   R4 at 2 s and 5.4 k behind at 5 s (p 0.0001); R4 starts like main [rows]. At Bulk on 69's binaries neither arm is
   behind at 2 s (§3.1).
4. **D1 is a defect.** The gate's spare predicate is a per-turn refusal bit, and the turn size is selected by a hint
   branch and a ρ branch (`emit_batch_on = emit_batch && reliable && !coded_wire && !use_packing`,
   `sender_policy.rs:740`). Realtime, and any hint at ρ < 1, emits one symbol per turn, and the predicate's bind
   steps from 0.99 at Auto and Bulk to 0.02 at Realtime on the same saturated link [rows, code]. A behaviour step
   at a preset is a no-mode-switch defect, and §6.8 derives "c2 saturated: 0" for any hint.
5. **The 2.8 % start-up repair and the steady repair are an unpriced delay trade, not a defect to remove.** Main
   also sends 0.25 repair per source in steady state at Realtime (0.250 after 5 s, G 0.259) [rows]. The 32 ms was
   measured with that repair on; the same gate with repair cut read 41–49 ms at Bulk and 46–56 ms at Auto (other
   cells and sizes: direction only) [rows, §18.1]. Fixing D1 through the predicate (W-pred, §6.1) takes G's repair
   on a full link to about 0: a behaviour change whose delay cost is unmeasured, for the owner.
6. **The start-up mechanism is not fully read.** The gate swaps main's Copa clamp for its own predicate, but even
   Copa's clamp computed on G's own state binds on 14 % of first-2-s ticks against B's 71 %: the gate changes the
   state the clamp reads, not only the clamp (§3.2). About 20 % of the 5 s deficit accrues before the first refusal
   (0.5 s). R04's cold sentinel (D2) sets the law's start-up output on every arm (§3.3).
7. **Fixes are candidates, not proven.** W-pred and T-send (§6) are formulas with predicted ranges. Part B (§9)
   registers a sim proof of D1's mechanism (turn size, not hint) before any paper or code change.

## 1. Decomposition (Q1)

Exact per-row identity (`decomp.py`, checked on every row to 1e-9; S = 10⁸ B, C = 100 Mbit/s, T the driver's
transfer time, Sent the client netem egress bytes):

```text
goodput / C = busy · fill · useful · pack · keep
  busy   = Sent·8 / (C·T)                 link busy over the row
  fill   = S / (512·src)                  payload per source symbol
  useful = src / (src + cod)              source share of the symbols sent (1 − coded share)
  pack   = 512·(src + cod) / (egress·b)   symbol bytes per wire byte (b = Sent / netem packets)
  keep   = egress / netem packets         lost datagrams take no link time
```

G/B and Z/B, geometric means over 12 + 12 rows (`decomp-rt.out`) [rows]:

| term | G/B | share of G's log loss | Z/B |
|---|---|---|---|
| goodput | **0.9709** (median ratio 0.9723) | 1.00 | 1.0055 |
| busy (link idle) | 0.9978 | 0.07 | 1.0056 |
| fill | 1.0047 | −0.16 | 1.0000 |
| **useful (repair share)** | **0.9665** | **1.15** | 1.0037 |
| pack (framing, copies) | 1.0015 | −0.05 | 0.9964 |
| keep (netem loss) | 1.0004 | −0.01 | 0.9998 |

- **Repair share carries it all.** G sends 55 107 coded symbols per row against B's 46 354 and Z's 45 304
  (medians); coded share 0.215 against 0.186 [rows].
- **The scorer's coded share missed it.** It reads only t ≥ 5 s (`post/stage69b.py`), so it printed G/B 1.022,
  p 0.075. Over the whole row the ratio is 1.155.
- **Nothing else contributes.** Link idle 0.2 %; no discards (`full` = 0, `F2 undeliv=0 unframable=0` on 36 of 36
  driver lines, `gatebind.out`); no deadline drops at ρ = 1; netem loss equal (keep 1.0004); no pacer.
- **Not an instrument effect for main's controller.** 69c1 D reads the same wire efficiency with diagnostics off and
  on (0.676–0.679, goodput ratios 0.993–1.001, `decomp-d.out`). No gate row ran with diagnostics off at Realtime.

## 2. When the excess repair is sent

### 2.1 By phase (`phases-rt.out`, pooled per arm) [rows]

| arm | cod/src 0–2 s | 2–5 s | ≥ 5 s | source sent 0–2 s |
|---|---|---|---|---|
| B | 0.128 | 0.257 | 0.250 | 33 802 |
| G | **0.288** | **0.302** | 0.259 | **28 841** |
| Z | 0.141 | 0.271 | 0.232 | 33 465 |

- G's excess repair against B: +3 986 symbols per row in 0–2 s, +1 867 in 2–5 s, +2 486 after 5 s.
- **Main sends repair too.** After 5 s every arm sends about 0.25 repair per source at Realtime: that is the law's
  steady output, not a gate effect.

### 2.2 As time (`startup-rt.out`, `startup-rt-vsZ.out`, `cumcurve.out`) [rows]

| reading | G/B | p | Z/B (null arm) | p |
|---|---|---|---|---|
| source sent by t = 0.5 s | 0.862 (−1 361) | | 1.012 | |
| source sent by t = 2 s | 0.852 (−5 699) | < 0.0001 | 0.991 | 0.67 |
| source sent by t = 5 s | 0.932 (−6 123) | < 0.0001 | 0.996 | 0.51 |
| source rate 5–11 s | 0.9947 | 0.07 | **1.0134** | **0.010** |
| G/Z, source rate 5–11 s | 0.9816 | 0.0001 | | |

- **The deficit opens in start-up.** 22 % of the 5 s deficit is in place at 0.5 s, the first tick on which any G
  row reads `hand_bind` > 0 (`f1est.out`, `cumcurve.out`).
- **No steady price is resolved.** Source rate is not goodput: G's fill term is 1.0047 against B (§1), so its steady
  goodput ratio against B is about 0.9947 × 1.0047 ≈ 0.999. Against Z it is about 0.986, but Z/B itself reads
  +1.3 % at p 0.01 on this stage, so the null arm is no tighter reference than B.

### 2.3 What a transfer of a given size reads (`ackcurve.out`) [rows]

Time for the sender's cumulative ack to reach N source symbols (12 + 12 rows, ratio = B's time over G's, the
goodput a transfer of that size would read):

| size | 5 MB | 10 MB | 20 MB | 40 MB | 60 MB | 80 MB | 95 MB |
|---|---|---|---|---|---|---|---|
| G/B (acked) | 0.922 | **0.858** | 0.886 | 0.934 | 0.964 | 0.965 | 0.973 |
| p | 0.0006 | 0.0002 | < 0.0001 | < 0.0001 | < 0.0001 | < 0.0001 | < 0.0001 |
| Z/B | 1.015 | 0.988 | 0.993 | 1.000 | 1.003 | 1.006 | 1.008 |

- **Short transfers are worse, not better.** The deficit is set in the first second, so a 10 MB transfer loses 14 %.
  The ratio approaches 1 with size only as fast as the start-up deficit is diluted; no steady price is resolved
  past 5 s (§2.2), so no extrapolation beyond 100 MB is made. The earlier closed-form size curve (fitted deficit
  0.268 s, a value fitted to the same 0.972 it then reproduced) is withdrawn.

### 2.4 What the 0.98 is

- The 0.98 is pending item 17b's default for the store law at c2 (`docs/owner/pending-decisions.md` item 17b:
  "landing c2 at its 0.95 goodput point ... or must it reach 0.98? Default: 0.98"). It is not a line for Realtime.
  `reg-bbr-stack-promotion.md` §9 leaves the Realtime price unnamed until the owner names it.
- The promotion's Realtime clause reads goodput over the transfer. That is the right axis here: wire efficiency is
  exactly what G loses, and a datagram-count axis would hide it. The clause is not mis-specified.

## 3. The gate's share against our BBR's

### 3.1 Rows

No R4 row exists at Realtime in 69b or 69c1. The 68t and 68u W cells open with 5 s of saturating Realtime
(`RWM_PERF_BURST=…+126000`, ρ = 1, c2) and carry R4 [rows, `startup-68t.out`, `startup-68u.out`,
`startup-68u-vsR.out`, `phases-68t.out`, `phases-68u.out`]:

| session, seat | arm | cod/src 0–2 s | 2–5 s | source against the seat's R4 or main | p |
|---|---|---|---|---|---|
| 68t (pre-fix `bbr_rs`) | B main | 0.108–0.151 | 0.20–0.26 | – | |
| | R4 | 0.087–0.114 | 0.21–0.22 | by 5 s, R/B 1.003 | 0.93 |
| | G | 0.255–0.290 | 0.28 | by 5 s, G/B 0.963 (−3 218) | 0.0002 |
| 68u CAND (app-limited fix) | X = R4 | 0.063–0.112 | 0.20–0.27 | – | |
| | Y = gate | 0.231–0.278 | 0.28–0.29 | by 5 s, Y/X 0.961 (−3 448) | 0.0001 |
| 68u BASE (68t build) | R = R4 | 0.076–0.100 | 0.17–0.26 | – | |
| | G | 0.245–0.262 | 0.29–0.30 | **same seat, G/R: by 2 s −5 488 (0.858), by 5 s −5 390 (0.939)** | 0.0001 |

- **Our BBR alone starts like main; every gate arm starts behind.** The same-seat 68u G/R pair is the cleanest read.
- **At Bulk on 69's binaries (stage K, `x-startup-k.out`)** neither arm is behind by 2 s: R4/B 1.044 (p 0.22),
  G/B 1.018 (p 0.84). At Auto (`x-startup-a.out`) G/B is 0.975 by 2 s (p 0.76). The start-up deficit appears at
  Realtime only.

### 3.2 The clamp, and what it does not explain

[code] `emit_source.rs`:

```text
spare = hg.spare_all()            if the gate is on   (paper §6.8: spare_i = 0 iff a waiting first send was refused
                                                      on path i in the last completed turn, else +∞)
      = sched.spare_capacity()    otherwise           (Copa: (cwnd − infl)/infl, scheduler/path.rs:467; ledger K04)
flat_rate = window_rate.min(spare)                    (the law's r, clamped)
```

- **Main's Copa clamp binds in start-up only.** Its spare is below 0.25 (about the law's steady r) on 71 % of
  first-2-s ticks on B, 57 % on Z, 71 % on R4 (68u X); 0–11 % in 2–5 s; 0–2 % after 5 s [rows, `startup*.out`
  copa0–2]. Copa's own ramp, not link headroom (K04: DEGENERATE as a headroom law).
- **The swap alone does not explain the deficit.** The same Copa spare, computed from G's own `cwnd` and `infl`,
  binds on only 14 % of G's first-2-s ticks (`startup-rt.out` copa0: G 0.143, B 0.714) [rows]. With the gate on, the
  sender's in-flight stays small (window 494 against 2 013 on B), so Copa's ratio reads headroom. Restoring Copa's
  clamp on gate rows would therefore not restore B's start-up repair [inferred].
- **On ticks where the law is at its cap on every arm** the arms emit cod/src G 0.319, B 0.215, Z 0.245
  (`startup-rt.out`) [rows]. The law's output is the same there, so the difference is downstream of the law.
- **About 20 % of the 5 s deficit accrues before the gate's first refusal** (0.5 s, §2.2). That part cannot come
  from the predicate at all; it is the start-up state (window, in-flight, the gate's admission) and is unread.

### 3.3 What the law asks for in start-up (every arm)

- **R04's cold sentinel.** `rsat` reads 1.0 ("no cap", `fec_rate.rs` `r_sat`) on every `[SPAN]` tick through
  t = 3.5 s on every arm of RT, A and K (`gatebind.out`), then about 0.3 (`rsat_t.out`). [code] The cause of the
  3.5 s: the report task seeds its previous counter on its first tick (`net/tasks/report.rs:73`, the first
  delta is 0), and the throughput is an EWMA with α = 0.125 starting from zero (`control/estimator.rs:492`), so the
  first usable t_sym arrives at the second report tick and starts far low.
- **With R04 at its sentinel the anchor term sits at the 0.5 `max_overhead` cap** on 28–30 of 48 first-2-s ticks
  on every arm [rows, `gatebind.out`]; the `[SPAN]` `rr` reads ≥ 0.45 on 58 % of G's first-2-s ticks against 33 %
  on B (`rlaw.out`).

## 4. What the gate does at Realtime (Q2)

`gatebind.out`, `f1est.out` [rows]; Bulk and Auto are the same c2 link, stages K and A of the same session:

| stage (c2) | emission [code: `sender_policy.rs:681, 740`] | turns per 0.25 s | `hand_bind` | `spare_bind` | B/β (turn-end p50) |
|---|---|---|---|---|---|
| RT Realtime | per-symbol (`use_packing = hint == Realtime`) | 4 483 | 0.039 (0.032–0.042) | **0.020** (t < 2 s: 0.016) | 0.85 |
| A Auto | bursts of 64 | 362 | 0.643 | **0.990** (t < 2 s: 0.974) | 0.98 |
| K Bulk | bursts of 64 | 369 | 0.647 | **0.992** (t < 2 s: 0.981) | 0.99 |

Per-tick values, median over ticks t ≥ 2 s, then over rows. (Line numbers are `main`'s; `gate-cpu-up` has them at
684/743.)

- **Why the step (D1).** `spare_i` is latched from the last completed turn (`hoff_gate.rs:459` `begin_turn`) [code].
  A one-symbol turn rarely finds B ≥ β at its top (3.9 % of turns), and only the sends of the turn after a refusal
  are cut, so `spare_bind` ≈ the closed share. With 64-symbol bursts two thirds of turns close and nearly every send
  follows one. The turn size comes from two branches, not one:
  - `use_packing = (hint == Realtime)`: Realtime's packed emission path (`net/mod.rs:3240`) never enters the burst
    loop (`net/mod.rs:3307`, where `check_live` ends a burst on a closed gate) [code]. Ledger S09.
  - `emit_batch_on = emit_batch && reliable && !coded_wire && !use_packing` (`sender_policy.rs:740`): at ρ < 1
    batching is off at every hint, so Auto at ρ < 1 has the same one-symbol turns [code]. D1 is wider than the hint.
- **Where the predicate does read 0.** On G, the `[SPAN]` `rr` (the clamped rate) is below 0.05 on 38–42 % of ticks
  after 2 s, against 0–2 % on B (`rlaw.out`). `spare_bind` counts sends, and a gate-paused producer sends nothing,
  so a predicate that reads 0 for about 40 % of the time can bind on 2 % of sends [rows; the 40 % pause share is
  inferred from the `rr` share].
- **What holds quinn's queue, and the sender.** The gate, at the margin: B at p50 0.85 β (β 160–205 datagrams), the
  sender window at 494 of 2 048. Main's window sits at 2 013 of 2 048: the store holds it [rows].
- **β and δ.** β = R·L/s reads no δ [code]: a feed bound (keep quinn fed across one hand-off latency L, median
  5.7 ms here), not a delay budget. At Realtime the wire loop dominates (`wrtt` 20 ms against a host part of 7 ms)
  [rows]. Nothing here asks for a δ term in β [inferred].
- **Stale β.** `fs_over` is 0 on every G row and `beta_q` tracks B [rows].

## 5. Verdict (Q3)

- **D1 is a defect.** The spare predicate's bind steps at the Realtime preset (0.020 against 0.990 on the same
  link) and at ρ < 1, through turn size. CLAUDE.md: a behaviour step across a preset point is a defect, and §6.8
  derives "c2 saturated: 0" for Auto and Realtime alike. Whether turn size is the whole mechanism is what §9 tests.
- **The repair is a trade, not a defect.** Main sends the law's 0.25 repair per source at Realtime after 5 s, and G
  sends the same. The 32 ms in-order delay was measured with that repair on. The gate with repair cut (Bulk, Auto)
  read 41–49 ms and 46–56 ms on other cells and sizes [rows]: the direction says repair buys delay at Realtime, the
  size is unmeasured. The 2.8 % start-up excess and the steady repair together are an **unpriced delay trade**.
- **D2 (R04's cold sentinel) is a law defect on every arm.** Main's Copa ramp hides it; the gate's state does not.
- **The gate's bound itself** costs the busy-link term, 0.2 %.
- **The delay gain needs the gate.** `bbr_rs` alone parks the queue in quinn's buffer (68u lead-in: 870–1 550
  datagrams against the gate's 105–150, at the same `wrtt` 20–22 ms; 68t bursty p99 146–199 ms against 45–61 ms)
  [rows].

## 6. Fix candidates (Q4)

FORMULA-FIRST: both go into the paper before any code (§6.8 for W-pred, §4.4 for T-send), and both need a sim proof
first (§9). Neither reads a hint, δ, ρ or N. (Renamed from F1/F2, which name the `gate-cpu` timer arms.)

### 6.1 W-pred: the spare predicate over a time window, not a turn (removes D1; a behaviour change)

```text
spare_i(t) = 0   if a waiting first send was refused on path i at any turn in (t − H_i, t]
           = +∞  otherwise
```

- **H_i has no derivation yet.** The earlier draft set H_i = L_i (the gate's hand-off latency, β's horizon). The
  rows say refusal spacing is set by ack wakes, not by L (review reading of `f1est.out`), so L is a candidate, not a
  derived horizon. The paper must derive H before code.
- **Predicted bind (with H = L), a range, not a point** [rows, `f1est.out`; inferred]: closures come in runs
  (closed turns 703/s in 221 reopen episodes/s; `hand_bind`/`spare_bind` ≈ 2), so the relevant rate is episodes,
  not turns. At L = 5.74 ms that is 1.27 episodes per L (1.98 counting cut sends), so `spare_bind` 0.72 (Poisson
  on episodes) to 0.86 (Poisson on cut sends), up to 1.0 if episodes are regular. The earlier 0.97 overcounted.
- **It is a behaviour change.** With the predicate binding at Realtime, G's repair on a full link goes toward 0, as
  at Auto and Bulk today; the 32 ms was measured with repair on (§5). Goodput rises, in-order delay probably rises
  toward the 41–56 ms the gate reads without repair elsewhere [inferred]. It is the owner's trade, not a defect fix.
- **FORMULA-FIRST consequence.** With W-pred the clamp binds near 1.0 on every saturated cell at every hint. A clamp
  that always binds turns the rate law into a constant and hides its shape (CLAUDE.md "Every clamp gets a
  bind-fraction gauge"); that needs a ledger verdict before it ships.
- **It worsens §6.8's registered "bursts with headroom" limit.** A frame larger than β meets refusals on a path with
  headroom; W-pred holds spare = 0 for H after each, so such frames lose all their repair while the link idles. No
  stored cell has frames above β (`reg-handoff-gate.md` §11.6), so this is unmeasured; §9 adds the cell.
- **Alternative through the turn size.** S09's proposed fix, batching at every δ and ρ (`hint-keyed-continuous.md`
  §4.3), would give per-symbol arms burst turns and remove the step without a new horizon. It inherits the same
  trade (repair toward 0 at Realtime).

### 6.2 T-send: R04's t_sym from a fast send-rate reading (removes D2)

```text
t_sym = s / x̂_send,   x̂_send = the path's symbols_sent over the A* anchor's horizon (≈ 8 SRTT, paper §5.3)
```

- Today x̂_send is that counter over the 2 s report tick, seeded on the first tick (`report.rs:73`) and smoothed
  by an α = 0.125 EWMA from zero (`estimator.rs:492`) [code].
- The A* anchor (`control/anchor.rs:165`, fed per source send at `emit_source.rs:662`) is a windowed **max** of the
  source send rate. T-send reuses only its **horizon**; whether t_sym takes the windowed mean or max is a choice the
  paper must state (the max reads a lower t_sym and a looser cap).
- `estimator.throughput()` has other readers (`fec_rate.rs:500, 567`, `scheduler/path.rs:450`, `control_msg.rs`,
  the report's `throughput_bps`). T-send must name which of them move, or add a separate reading.
- **It changes main on every arm.** The release binary changes (`binid: expected-change`), and it needs its own
  off-Bulk guard (CLAUDE.md "No engine merge on a Bulk-only guard").
- **Predicted** [inferred]: `rsat` < 1 from a few SRTT on; G's 0–5 s cod/src falls toward its steady 0.26. On a
  saturated cell where W-pred binds, T-send is invisible (the clamp already holds repair near 0).

### 6.3 What is left for the owner

- **Today's stack:** −2.8 % at 100 MB (−14 % at 10 MB) for 117 → 32 ms, with D1 present (§2.3).
- **D1 fixed (W-pred or S09's batching):** repair near 0 on a full link at Realtime, goodput up, delay up by an
  unmeasured amount, and the rate law hidden behind a clamp that always binds.
- **D1 kept, T-send only:** start-up repair falls toward the steady law; the steady repair stays as on main.

## 7. Limits

- No R4 row at 69's binaries runs Realtime. The gate-against-BBR split rests on the 68t and 68u lead-ins (older
  builds, n = 9).
- No steady price is resolved (§2.2); Z/B flags at p 0.01 on this stage.
- `spare_bind` counts sends staged while spare = 0, not time. Main's Copa clamp has no bind gauge; its 71 % is read
  from `[DIAG]` `cwnd` and `infl` against 0.25.
- 20 % of the deficit and the gate's start-up state (§3.2) are unexplained.
- The delay effect of cutting repair at Realtime is unmeasured; 41–56 ms comes from other cells and sizes.
- Nothing in §6 has been run.

## 8. Reproduce

From `docs/l1-raw/` (scripts read the stored tarballs in memory; 68t's logs are stored unpacked):

| script | run | output |
|---|---|---|
| `decomp.py` | `python -I ../derivations/gate-realtime-goodput/decomp.py hoff69/69b/rt rt` (and `bbrrs69c/69c1/d d`) | `decomp-rt.out`, `decomp-d.out` |
| `phases.py` | `… phases.py hoff69/69b/rt`; `… hoff68t/rep68t noseries`; `… hoff68u/rep68u`; `… bbrrs69c/69c1/d noseries`; `… hoff69/69b/a`, `… hoff69/69b/k` | `phases-*.out`, `x-phases-a.out`, `x-phases-k.out` |
| `startup.py` | `… startup.py hoff69/69b/rt B B,G,Z`; `… hoff69/69b/rt Z Z,G,B`; `… hoff68u/rep68u X X,Y,R,G leadin`; `… hoff68u/rep68u R R,G leadin`; `… hoff68t/rep68t B B,R,G leadin`; `… hoff69/69b/a B B,G,Z`; `… hoff69/69b/k B B,G,R4` | `startup-rt.out`, `startup-rt-vsZ.out`, `startup-68u.out`, `startup-68u-vsR.out`, `startup-68t.out`, `x-startup-a.out`, `x-startup-k.out` |
| `gatebind.py` | `… gatebind.py hoff69/69b/rt "69b RT (Realtime, 100 MB)"`, then `hoff69/69b/a` and `hoff69/69b/k` | `gatebind.out` |
| review checks | `f1est.py hoff69/69b/{rt,a,k}`; `cumcurve.py` and `ackcurve.py hoff69/69b/rt B B,G,Z`; `rlaw.py`, `rsat_t.py hoff69/69b/rt` | `f1est.out`, `cumcurve.out`, `ackcurve.out`, `rlaw.out`, `rsat_t.out` |

## 9. Sim proof of D1's mechanism: registration (2026-12-03, before any sim row)

**Question.** Is D1's step turn size (and therefore any arm with one-symbol turns, whatever the hint), or something
else the hint carries (symbol size 508 against 1 196 B, the packer)? No predicate change is built here.

**Build.** Branch `gate-realtime-sim` from `github/gate-cpu-up` (`84417565`, where the gate runs in the L0 sim and
`tests/sim_gate_identity.rs` pins its instruments), one test-only commit: `raptorpath/tests/sim_gate_turn_size.rs`.
The release binary is unchanged (tests only). One path, c2 as the VM's netem: 100 Mbit/s, 5 ± 3 ms each way, GE
1.3 %/50 % on the data direction (`SIM_LEG0=100,5,3,0.0253,1500000,2`), `RWM_QUIC_CC=bbr_rs`, ρ = 1 unless named,
seed 42 (seeds 7 and 1 added if a reading sits within 0.05 of a limit). Readings are medians over 0.25 s `[HOFF]`
ticks at t ≥ 2 s (t ≥ 4 s in the frame cells), from the test's `TURN` lines.

| cell | arms | prediction (registered) | what it tests |
|---|---|---|---|
| **(a) witness** | Realtime, Auto; gate on and off; 40 / 60 MB | gate on: `hand_bind` > 0 on ≥ 50 % of ticks and L finite at both hints. If the sim reproduces the VM: `spare_bind` ≤ 0.05 at Realtime and ≥ 0.9 at Auto; gate-on Realtime cod/src in t < 2 s ≥ 2 × gate-off and source at 2 s ≥ 10 % behind gate-off | the gate executes; the step exists in the sim |
| **(b) turn size, hint fixed** | Auto gate on: `RWM_EMIT_BATCH=0` (one-symbol turns), `RWM_EMIT_BURST` 2, 4, 8, 16, 32, 64 (default); Auto ρ < 1; Realtime ρ < 1 | Auto one-symbol `spare_bind` ≤ 0.10 and within 0.10 of Realtime's; non-decreasing in burst size (within 0.05 per step), ≥ 0.8 at 32 and 64; Auto ρ < 1 and Realtime ρ < 1 ≤ 0.10 | **D1 is turn size** if all hold. If Auto one-symbol reads ≥ 0.5 while Realtime reads ≤ 0.10, the mechanism is not turn size alone |
| **(c) headroom control** | Realtime and Auto, gate on, object fed at 70 Mbit/s (`RWM_PERF_RATE_MBIT=70`) | `spare_bind` ≤ 0.05 and `hand_bind` ≤ 0.05 at both hints | the predicate stays open with headroom (§6.8) at every turn size |
| **(c) frames above β** (§11.6 BW) | Realtime, 2.8 s saturating lead-in, then k = 10, 20, 40 datagrams every 33 ms; gate on and off | β p50 < 20 in the frame phase; at k = 20 `hand_bind` > 0 on ≥ 50 % of frame-phase ticks; gate-on frame-phase cod/src ≥ 0.9 × gate-off at every k (today's per-turn predicate does not cut a Realtime frame's repair) | the cell exists for W-pred's limit (§6.1): a reading of today's behaviour, not of W-pred |

**Bounding test (CI).** `spare_bind_follows_turn_size_not_hint`: 20 MB on the same cell, gate on; Realtime and Auto
one-symbol both ≤ 0.10 and within 0.10 of each other, Auto 64-burst ≥ 0.80, and each arm's executes witness
(`hand_bind` > 0, L printed). It pins the step to turn size; fixing D1 re-pins it.

**What the paused clock does and does not prove.** The sim's tokio clock is paused and the producer's
backpressure poll is 1 ms, so refusals fall on a regular grid and host work takes no virtual time (L is its floor
terms). The cells can show which turn the predicate reads and that its bind follows turn size in the engine's own
code. They cannot show the VM's refusal statistics (episode runs, ack-wake spacing), so they do not test W-pred's
bind range (0.72–1.0), L's value, or any delay.

### 9.1 Post-hoc revisions (2026-12-03, after the seed-42 rows, before the rows they govern)

Registered after the seed-42 sweep of §9's cells was read; each is marked post hoc where it is scored.

- **Reader corrections (`tests/sim_gate_turn_size.rs`, test-only).** Both peers print `[DIAG]` then `[HOFF]` from one
  report call (`net/diag.rs` `report`) [code]. The seed-42 reader mixed the receiver's lines in: its `[DIAG]` totals
  made "late" repair per source parse NaN, and its `[HOFF]` lines (one every 2 s, `hand_bind` 0) entered the medians
  and the "> 0 on" shares. The reader now keeps a `[DIAG]` whose source total is at or above the running maximum and
  the lines that follow it. §9's quantities are unchanged; every cell is re-run at seed 42 with the corrected reader,
  and those are the rows scored.
- **Sending-phase reading.** At ρ < 1 the perf object never completes (§11), so t ≥ 2 s includes an idle tail to
  the 120 s limit. The reader adds the same medians over late ticks up to the last tick at which the source total
  grew (`sending_to=`). §9's ρ < 1 predictions are scored as registered (all late ticks) and on this reading.
- **ρ < 1 gate off** (`b_auto_rho_ng`, `b_rt_rho_ng`): diagnostic, no prediction.
- **Frames above β, revised setup.** At k = 10 and 20 the frame-phase β read 108–109 (seed 42), so no frame exceeded
  it and the cell's setup condition failed. Revised: the same cell with k = 200 and 400 (24 and 48 Mbit/s of payload
  in 33 ms frames on the 100 Mbit/s link, so headroom is kept), gate on and off (`c_frames200`, `c_frames400`, `_ng`),
  seed 42, frame phase t ≥ 4 s. Predictions:

  | reading (gate on unless named) | prediction | role |
  |---|---|---|
  | β p50, frame phase | < k at both k | setup: frames above β |
  | `hand_bind` > 0, share of frame-phase ticks | ≥ 50 % at both k | setup: frames meet refusals |
  | `spare_bind` median, frame phase | ≤ 0.10 at both k | D1: one-symbol turns at Realtime |
  | frame-phase cod/src, gate on / gate off | ≥ 0.9 at both k | today's predicate does not cut a Realtime frame's repair |

  If a setup row fails, the cell reads nothing about the gate and is reported as not met, as at k = 10 and 20.
  Added before the k = 200 and 400 rows were read: β < k and `hand_bind` > 0 also hold on a plainly saturated link,
  so the phase must also be frame-shaped: frame-phase source symbols per 0.25 s tick (from `[DIAG]` `cum=`) within
  ±20 % of the offered 7.58·k, and frame-phase turns per tick below 0.8 × the saturated Realtime 4 900. The frame
  clock starts when the last lead-in chunk is taken in (`perf.rs` `lead_end`), about 3.8 s at Realtime, so t ≥ 4 s
  is the frame phase.
- **ρ < 1 completion control** (`b_auto_rho_nl`, `b_rt_rho_nl`: the ρ < 1 cells with the link's loss set to 0,
  gate on). Prediction: `client_ok` within 10 s virtual at both hints. If so, the 120 s runs are the perf object's
  completion rule (`perf.rs` acks an object only when every chunk arrived) meeting ρ < 1's abandonment, not a
  sender that stops.

## 10. Corrections after review (2026-12-03)

Against `ff3bcc2e`:
- F1 was presented as a defect fix; it is a behaviour change (main sends the same steady repair; the 32 ms was
  measured with it). The headline is now §0 items 4–5.
- F1's bind prediction 0.97 counted turns, not closure episodes; replaced by the range 0.72–0.86, up to 1.0, and
  L is no longer called a derived horizon.
- Added: W-pred worsens the bursts-with-headroom limit; the clamp-always-binds consequence; D1's ρ branch; the
  counterfactual Copa clamp (14 %) and the pre-refusal 20 %; R04's 3.5 s cause; T-send's mean/max choice, other
  readers, and guard needs.
- The size curve is withdrawn (fill term omitted; fitted deficit circular) and replaced by the acked-frontier table.
- The 0.98 is item 17b's store-law default, not a Realtime line; the Realtime clause is not mis-specified.
- F1/F2 renamed W-pred/T-send; Z is the null arm, not an A/A pair; tick boundaries stated.
