# Why `bbr_rs` plus the hand-off gate costs 2.8 % goodput at Realtime c2 (post hoc, stored rows only)

**Status:** diagnosis, 2026-12-03. Stored VM rows only: no VM, no engine change. Every number is post hoc.
Tags: [rows] read from stored rows by a committed script, [code] read from the source at `main` `4268b71f`,
[inferred] reasoning on top of the two.

**Question.** 69b stage RT (c2, Realtime, ρ = 1, 100 MB, n = 12 per arm) read G/B goodput 0.972 at rank-sum
p < 0.0001 (`reg-handoff-gate.md` §18.1), while in-order delay fell from 117 to 32 ms. The next scored stack session
(`reg-bbr-stack-promotion.md` §7) predicts FAIL through this clause, and the owner's recorded line is 0.98. Where
does the 2.8 % go, what does the gate do at Realtime, and is the loss a price of the delay gain or a defect?

**Rows read.** `docs/l1-raw/hoff69/69b/rt` (B = main, G = `bbr_rs` + gate, Z = the candidate with both arms off).
`docs/l1-raw/bbrrs69c/69c1/d` (Boff, Zoff, Bon, Zon: main's controller with diagnostics off and on). No `bbr_rs`-alone
(R4) row exists at Realtime in either session. The R4 comparison comes from the only stored Realtime rows that carry
R4: the 5 s saturating Realtime lead-in of the bursty W cells in 68t and 68u
(`docs/l1-raw/hoff68t/rep68t`, `hoff68u/rep68u`; c2, Realtime, ρ = 1, n = 9 per arm). Those are older builds of
the same family: 68t has the pre-fix `bbr_rs`; 68u's X/Y seat carries the app-limited fix, as 69's CAND does.

## 0. Answer

1. **The whole 2.8 % is the source share of the symbols sent.** The link is as busy on G as on B (busy ratio
   0.998). G sends 19 % more repair symbols per row (55.1 k against 46.4 k), so 3.4 % fewer of the symbols on the
   wire are source [rows].
2. **About two thirds of that excess repair is sent in the first 5 s.** The loss is a fixed start-up deficit: G is
   5.7 k source symbols behind B at t = 2 s and 6.1 k behind at 5 s (both p < 0.0001). That is about 0.35 s of
   link time, against a measured row-time gap of 0.33 s. After 5 s the source rate is G/B 0.995 (p 0.07) or G/Z
   0.982 (p 0.0001); the same-code pair Z/B reads 1.013 (p 0.01), so the steady part is not resolved [rows].
3. **The excess is the gate's, not our BBR's.** In the stored Realtime lead-ins, R4 sends start-up repair like main
   (0.06–0.11 repair per source in the first 2 s) and is not behind main. Both gate arms send 0.23–0.29 and are
   3.2–4.4 k source symbols behind at 5 s (p ≤ 0.0002) [rows].
   - Mechanism [code]: with the gate on, the repair clamp reads the gate's spare predicate instead of main's
     Copa-cwnd spare (`emit_source.rs`).
   - Main's clamp binds on 71 % of first-2-s ticks during Copa's ramp; R4 reads the same 71 % [rows].
   - The gate's predicate almost never binds at Realtime (`spare_bind` 0.020) [rows], so the rate law's start-up
     output goes out unclamped. That output is at its 0.5 cap on 60 % of first-2-s ticks. R04's saturation cap
     reads its "no cap" sentinel (r_sat = 1.0) on every tick through t = 3.5 s on every arm and stage [rows]; it
     needs a throughput, which only the 2 s report tick supplies [code]. Why it lags to 3.5 s is unread.
4. **Why the predicate does not bind at Realtime: a step at the preset.** `spare_i` is a per-turn refusal bit,
   latched from the last completed turn (`begin_turn`, paper §6.8 "The latch") [code]. The turn size is chosen by
   a hint branch, `use_packing = (hint == Realtime)` (`sender_policy.rs:681`). That is ledger S09, recorded as
   MODE-SWITCH(live) and "not measured at Realtime".
   - Realtime emits one symbol per producer turn (about 4 500 turns per 0.25 s); Auto and Bulk emit 64-symbol
     bursts (about 360 turns) [rows, code].
   - A one-symbol turn rarely finds B ≥ β at its top (3.9 % of turns), and only the sends of the turn after a
     refusal are cut. So the cut share is about the closed share: `spare_bind` 0.020. With 64-symbol bursts two
     thirds of turns close and nearly every send follows one: 0.990 at Auto and 0.992 at Bulk, on the same
     saturated c2 link [rows, code].
   - Paper §6.8 derives "c2 saturated: 0" and "any transfer that saturates its path off Bulk (Auto or Realtime)
     ... its proactive repair is off". The rows confirm that at Auto and refute it at Realtime.
   - CLAUDE.md: a behaviour step across a preset point is a defect.
5. **Verdict: a defect, not a price of the delay gain.**
   - The gate's bound costs at most the 0.2 % of busy link.
   - The delay gain needs both halves of the stack. `bbr_rs` takes the queue out of netem (`wrtt` 99 → 20 ms)
     [rows, 69b RT]. Without the gate it parks that queue in quinn's send buffer instead: in the 68u Realtime
     lead-in, R4 holds 870–1 550 datagrams there against the gate's 105–150, at the same `wrtt` of 20–22 ms
     [rows, `phases-68u.out`]. `reg-handoff-gate.md` §13's bursty cells (68t) read the same: R4 p99 146–199 ms against the gate's 45–61 ms.
   - So the gate is needed for the delay gain. But the 2.8 % does not pass through β: it passes through the swap
     of the repair clamp (§3).
   - The gate does not starve repair, and it does not close on a stale β. It does the opposite: it sends more
     repair than main.
6. **Fix candidates.** F1 (the gate's predicate over time, not turns) removes the step. F2 (R04's t_sym from a
   fast send-rate reading) removes the cold sentinel. Both are one formula, read no hint, δ or ρ, and can be
   checked in the host sim first (§6).
   - F1 makes the engine do what §6.8 already states for Realtime: repair about 0 on a full link, as at Auto.
     Goodput then rises above B, and delay probably rises somewhat [inferred]. The owner sees that effect (§6.3).
   - Ledger S09's own proposed fix (batching at every δ, `hint-keyed-continuous.md` §4.3) would remove the step
     too, through the turn size instead.
   - The size curve (§2.3) applies to the stack as it is today.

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
  (medians). Its coded share is 0.215 against B's 0.186 [rows].
- **The scorer's coded share missed it.** The scorer's coded share reads only t ≥ 5 s (`cod_src` over the late
  ticks, `post/stage69b.py`), so it printed G/B 1.022, p 0.075. Over the whole row the ratio is 1.155.
- **Nothing else contributes.**
  - Link idle: 0.2 % [rows]. That is the only term through which the gate's bound could cost throughput directly.
  - Discards: none. Quinn's datagram queue reads `full` = 0 on every row and arm, and every driver line reads
    `F2 undeliv=0 unframable=0` (36 of 36) [rows, `gatebind.out`].
  - Deadline drops: none at ρ = 1.
  - Netem loss: equal on every arm (keep 1.0004).
  - Pacing: no pacer on this cell.
- **Not an instrument effect.** 69c1 D reads the same wire efficiency with diagnostics off and on, at 0.676–0.679
  on all four arms, with goodput ratios 0.993–1.001 (`decomp-d.out`) [rows]. That covers main's controller only;
  no gate row ran with diagnostics off at Realtime.

## 2. When the excess repair is sent

### 2.1 By phase (`phases-rt.out`, pooled per arm) [rows]

| arm | cod/src 0–2 s | 2–5 s | ≥ 5 s | source sent 0–2 s |
|---|---|---|---|---|
| B | 0.128 | 0.257 | 0.250 | 33 802 |
| G | **0.288** | **0.302** | 0.259 | **28 841** |
| Z | 0.141 | 0.271 | 0.232 | 33 465 |

- G's excess repair against B is +3 986 symbols per row in the first 2 s, +1 867 in 2–5 s and +2 486 after 5 s.
- The part after 5 s is mostly G having more source left to send there. Its rate difference is 0.009 per source.

### 2.2 As time (`startup.out`) [rows]

| reading | G/B | p | Z/B (A/A) | p |
|---|---|---|---|---|
| source sent by t = 2 s | 0.852 (−5 699) | < 0.0001 | 0.991 | 0.67 |
| source sent by t = 5 s | 0.932 (−6 123) | < 0.0001 | 0.996 | 0.51 |
| source rate 5–11 s | 0.9947 | 0.07 | **1.0134** | **0.010** |
| G/Z, source rate 5–11 s | 0.9816 | 0.0001 | | |

- **The deficit is fixed.** 6.1 k source symbols at G's 17.3 k per second is 0.35 s. The measured median row times
  are 11.89 s on G and 11.57 s on B, a gap of 0.33 s.
- **The steady part is unresolved.** The A/A pair (Z/B, the same engine decisions on the host sim) reads +1.3 % at
  p 0.01 on this stage. A steady G price somewhere between 0.5 % (against B) and 1.8 % (against Z) cannot be
  narrowed at n = 12.

### 2.3 What that means for the 0.98 line (`curve.py`, `curve.out`) [inferred extrapolation]

g(L) = 1 / (1/s + D/T_B(L)), with s the steady ratio and D the fixed deficit:

| s | D | 100 MB | 200 MB | 600 MB | 1 GB | g = 0.98 at |
|---|---|---|---|---|---|---|
| 0.9947 (vs B) | 0.27–0.35 s | 0.965–0.972 | 0.980–0.983 | 0.990–0.991 | 0.992 | 0.15–0.20 GB |
| 0.9816 (vs Z) | 0.27–0.35 s | 0.953–0.960 | 0.967–0.971 | 0.977–0.978 | 0.979 | 1.4–1.8 GB |

- **The 0.972 belongs to an 11.6 s row.** The owner's 0.98 reads like a rate.
- **At 100 MB no steady price meets 0.98.** On longer transfers the clause meets it at about 0.2 GB if the steady
  price is B's 0.5 %, and only past about 1.5 GB if it is Z's 1.8 %.
- The next scored session's R stage is again 100 MB (`reg-bbr-stack-promotion.md` §2), so it will read the
  start-up deficit, as predicted there.

## 3. The gate's share against our BBR's

### 3.1 Rows

No R4 row exists at Realtime in 69b or 69c1. The 68t and 68u W cells open with 5 s of saturating Realtime
(`RWM_PERF_BURST=…+126000`, ρ = 1, c2), and they carry R4 [rows, `startup-68t.out`, `startup-68u.out`,
`phases-68t.out`, `phases-68u.out`]:

| session, seat | arm | cod/src 0–2 s | 2–5 s | source by 5 s against R4 or main | p |
|---|---|---|---|---|---|
| 68t (pre-fix `bbr_rs`) | B main | 0.108–0.151 | 0.20–0.26 | – | |
| | R4 | 0.087–0.114 | 0.21–0.22 | R/B 1.003 | 0.93 |
| | G | 0.255–0.290 | 0.28 | G/B 0.963 (−3 218) | 0.0002 |
| 68u CAND (app-limited fix) | X = R4 | 0.063–0.112 | 0.20–0.27 | – | |
| | Y = gate | 0.231–0.278 | 0.28–0.29 | Y/X 0.961 (−3 448) | 0.0001 |
| 68u BASE (68t build) | R = R4 | 0.076–0.100 | 0.17–0.26 | R/X 1.011 | 0.95 |
| | G | 0.245–0.262 | 0.29–0.30 | G/X 0.950 (−4 409) | 0.0001 |

- **Our BBR alone starts like main; every gate arm starts behind.** This replicates across three sessions and two
  builds. The start-up loss belongs to the gate.

### 3.2 Mechanism

[code] `emit_source.rs`:

```text
spare = hg.spare_all()            if the gate is on   (paper §6.8: spare_i = 0 iff a waiting first send was refused
                                                      on path i in the last completed turn, else +∞)
      = sched.spare_capacity()    otherwise           (Copa: (cwnd − infl)/infl, scheduler/path.rs:467; ledger K04)
flat_rate = window_rate.min(spare)                    (the law's r, clamped)
r_eff     = r_eff(rate, spare_all)                    (gate on; hoff_gate.rs: min(r, spare))
```

- **Main's Copa clamp binds in start-up only.** Its spare is below 0.25 (about the law's steady r here) on 71 % of
  first-2-s ticks on B, 57 % on Z and 71 % on R4 (68u X). In 2–5 s that falls to 0–11 %, and after 5 s to 0–2 %
  [rows, `startup*.out` copa0–2].
- It binds there because Copa's own window is ramping, not because the link has no headroom (K04: DEGENERATE as a
  headroom law).
- **The gate's predicate replaces that clamp and reads +∞ almost always at Realtime.** `spare_bind` is 0.020 [rows,
  `gatebind.out`].
- **Main and R4 therefore hold start-up repair to about 0.1 per source by an accident of Copa's ramp; the gate
  arms emit what the law asks.**
- **The law asks for a lot in start-up, on every arm and stage** [rows, `gatebind.out`]:
  - `rsat` reads 1.0 (R04's sentinel, "no cap", `fec_rate.rs` `r_sat`) on every `[SPAN]` tick through t = 3.5 s,
    on every arm of RT, A and K (`gatebind.out`, last such tick 3.5 s on nearly every row). The saturation cap
    needs t_sym = s/throughput, and the throughput is the send rate over the 2 s report tick (`REPORT_INTERVAL`,
    `net/tasks/report.rs`) [code]. Why the first usable value lands at 3.5 s rather than 2 s is unread.
  - With R04 off, the anchor term sits at the 0.5 `max_overhead` cap on 28–30 of 48 first-2-s ticks at Realtime on
    every arm. Its inputs are the noisy BOCD upper quantile and the window-mass term [rows]. `plu` (ledger E07)
    peaks at 0.04–0.34 per row in the first 3 s against a wire loss near 0.025.
- **On the ticks where the law is at its cap on every arm, the arms emit differently** (`startup-rt.out`, cap-tick
  cod/src) [rows]: G 0.319, B 0.215, Z 0.245. The law's output is the same there, so the difference is the clamp.

## 4. What the gate does at Realtime (Q2)

`gatebind.out` [rows]; Bulk and Auto are the same c2 link, stages K and A of the same session:

| stage (c2) | emission [code: `sender_policy.rs:681, 740`] | turns per 0.25 s | `hand_bind` | `spare_bind` | B/β (turn-end p50) |
|---|---|---|---|---|---|
| RT Realtime | per-symbol (`use_packing = hint == Realtime`) | 4 483 | 0.039 (0.032–0.042) | **0.020** (t < 2 s: 0.016) | 0.85 |
| A Auto | bursts of 64 | 362 | 0.643 | **0.990** (t < 2 s: 0.974) | 0.98 |
| K Bulk | bursts of 64 | 369 | 0.647 | **0.992** (t < 2 s: 0.981) | 0.99 |

Per-tick values, median over ticks t ≥ 2 s, then over rows.

- **What holds quinn's queue, and the sender.** The gate does, at the margin. At Realtime B sits at p50 0.85 β
  with β 160–205 datagrams, and the sender window stays at 494 of the store's 2 048. On B (main) the window sits
  at 2 013 of 2 048: main's sender is held by the store [rows, `gatebind.out`, `decomp-rt.out`].
  - Each turn stages about one symbol, and quinn drains at least that between turns, so the turn-top test
    `B < β` admits on 96 % of turns. `hand_bind` and the refusal-driven `spare_i` count turns, so they read
    almost nothing [code, rows].
  - With 64-symbol bursts the same link closes two thirds of the turns.
  - `wait[]` names the arm that ended each wait (`net/diag.rs`), not the limiter. A gate-paused producer is woken by
    acks, so its holds book under `ack` (51–72 % on every arm and stage).
- **Is β the right bound when δ is small?** β = R·L/s reads no δ [code]. It sizes quinn's queue to one hand-off
  latency L (median 5.7 ms on RT's G rows, 5.5–7.0 per row) at 1.25 × the window rate. That makes it a feed bound (keep quinn fed across one
  hand-off), not a delay budget.
  - At Realtime the host part of the loop is small: `rtt − wrtt` is 7 ms on G against 15 ms on B. The wire part
    dominates: `wrtt` 20 against 99 ms [rows].
  - The in-order delay at Realtime (27–37 ms on G) sits above the first-draft bound for the A5 reading
    (`reg-bbr-stack-promotion.md` §3.4). That gap is the wire loop, which the gate does not set.
  - Shrinking β with δ would starve quinn, cost throughput and buy at most the 7 ms host term. Nothing in these
    rows asks for a δ term in β [inferred].
- **Stale β.** β reads cwnd and srtt off the published path stats on every turn. `fs_over` is 0 on every G row, and
  `beta_q` tracks B. There is no sign of a decision on an old β, and the loss does not pass through β in any case
  [rows, §1].

## 5. Verdict (Q3): a defect, not the price of the delay gain

- **The price of the bound itself** is the busy-link term, 0.2 %. The steady source rate after start-up is
  unresolved between −0.5 % and −1.8 % (§2.2).
- **The delay gain** (117 → 32 ms) is the stack's. `bbr_rs` moves the queue out of netem (`wrtt` 99 → 20 ms);
  alone, it parks it in quinn's buffer (68u lead-in, 870–1 550 datagrams); the gate holds that buffer near β
  (105–150) [rows]. The gate is needed for the gain, so dropping it would not keep the delay.
- **The 2.8 % is start-up repair that main does not send** (§2–3), and it does not pass through β. It comes from
  two things together:
  - (D1) the gate's spare predicate does not bind at Realtime, because it counts producer turns and a hint branch
    (S09) makes Realtime's turns 64 × smaller. That is a step at the Realtime preset (`spare_bind` 0.020 against
    0.990 on the same link at Auto), a no-mode-switch defect, and a miss of §6.8's own derivation;
  - (D2) the law's start-up output sits at its 0.5 cap, because R04's saturation cap reads its sentinel for the
    first ~3.5 s (ledger R04, E07). That is a law defect, which main's degenerate Copa clamp (K04) hides.
- **The gate does not starve repair.** It does the opposite.

## 6. Fix candidates (Q4)

FORMULA-FIRST: both go into the paper before any code (§6.8 for F1, §4.4 for F2), and both are host-sim checks
before VM time. Neither reads a hint, δ, ρ or N.

### 6.1 F1: the gate's spare predicate over time, not turns (removes D1)

```text
spare_i(t) = 0   if a waiting first send was refused on path i at any turn in (t − L_i(t), t]
           = +∞  otherwise
```

- **L_i** = τ̂_o + ℓ̂_o + τ̂_p + ℓ̂_p is the gate's own measured hand-off latency. It is the same horizon β is built
  on (β = R·L/s; paper §6.8, `hoff_gate.rs`) [code]. No new constant. It replaces "the last completed turn", whose
  length is set by the hint-selected emission size (S09).
- **It keeps §6.8's test.** "Spare must read 0 whenever a first send waits for the path": a refusal within the
  last hand-off latency is a first send that waited. It is still a refusal predicate, not the window or B/β forms
  §6.8 rejects.
- **Predicted** [inferred]:
  - Realtime closes about 700 turns per second (0.039 × 4 483 × 4), so a 5.7 ms window holds about 4 of them. If
    they arrive independently, `spare_bind` rises to about 0.97 on this saturated cell, as at Auto and Bulk.
  - Repair on a full link then goes to about 0 at Realtime too, which is what §6.8 says it should do. 69b A read
    that at Auto: coded share 0.032 of B's, goodput G/B 1.175, in-order delay 46–56 ms on a 600 MB cell. Against
    today's 27–37 ms at Realtime, delay would probably rise, by an amount this data cannot price (different row
    sizes).
  - So F1 turns the 2.8 % loss into a large gain against B, and the predicate reads the same link the same way at
    every hint.
- **Alternative through the turn size.** S09's proposed fix, batching at every δ (`hint-keyed-continuous.md` §4.3,
  roadmap `model-fix-hint-keyed-paths`), would give Realtime burst turns and probably remove the step as well. F1
  makes the predicate independent of turn size, whichever way S09 is settled.
- **Sim check (red first):**
  - **The cell:** the sim engine (`--features sim`), one path at 100 Mbit/s, 5 ± 3 ms each way, GE loss p 1.3 %,
    r 50 %, ρ = 1. Arms: `RWM_QUIC_CC=bbr_rs` with and without `RWM_HOFF_GATE=1`, at the Realtime and Auto hints.
  - **Red on main:** `spare_bind` ≤ 0.05 at Realtime and ≥ 0.9 at Auto on the same cell; gate-on first-2-s
    cod/src ≥ 2 × gate-off; gate-on source at 2 s ≥ 10 % behind.
  - **Green with F1:** `spare_bind` at Realtime within 0.05 of Auto's.
  - A bounding test pins `spare_bind` against the hint on a fixed saturated cell, so the step cannot return.

### 6.2 F2: R04's t_sym from a fast send-rate reading (removes D2)

```text
t_sym = s / x̂_send,   x̂_send = the path's symbols_sent counter over the A* anchor's horizon (≈ 8 SRTT, paper §5.3)
```

- Today x̂_send is the same counter over the 2 s report tick, fed through an EWMA (`net/tasks/report.rs`,
  `estimator.rs` `record_throughput`) [code].
- It is the same quantity (the achieved send rate, which the report tick documents as the right input) on a
  measured horizon instead of a 2 s timer. No new constant, and every arm gets it.
- **Predicted** [inferred]:
  - `rsat` < 1 from about 8 SRTT on (about 0.2 s here) instead of about 3.5 s.
  - G's emitted cod/src in 0–5 s falls from 0.29–0.30 to about its steady 0.26. That recovers about 3 k of the
    8.3 k excess repair symbols per row, roughly 1 point of the 2.8 %.
  - Main barely changes in 0–2 s, because its Copa clamp (about 0.13) already sits under r_sat ≈ 0.3.
- **Sim check:** on the same cell, red first. `rsat` = 1.0 on every first-2-s `[SPAN]` tick on main; with F2,
  `rsat` < 1 by t = 0.5 s on every arm, and gate-on cod/src in 0–5 s within ±0.03 of its steady value. The R04
  preset ±2 % continuity and N = 1/N = 2 absolutes apply if R04 moves to `raptorpath-core`.

### 6.3 What is left for the owner (the trade, once D1 and D2 are fixed)

- **F2 alone.** G still sends the law's steady repair (0.26 per source) from t ≈ 0.2 s, where main sends about
  0.13 during Copa's ramp. The residual against B is about 1.8 % on a 100 MB row and shrinks with size per §2.3
  [inferred]. Whether that start-up repair buys in-order delay is unmeasured: the rows give only whole-row
  in-order means.
- **F1 (with or without F2).** Realtime on a full link behaves as Auto does today, as §6.8 intends: repair about 0,
  goodput above B, delay somewhat above today's 32 ms [inferred]. If the owner wants repair on a full link at
  small δ after all, that changes §6.8's semantics. It is the open overprovision question
  (`rate-overprovision-verdict`; K04's fix direction "the gate predicate"), now visible at Realtime.
- **Neither.** The trade as measured is −2.8 % at 100 MB for 117 → 32 ms. By §2.3 it is −0.9 % to −2.3 % at
  600 MB, depending on the unresolved steady part.

## 7. Limits

- No R4 row at 69's binaries runs Realtime. The gate-against-BBR split of the start-up deficit and of the queue
  rests on the 68t and 68u lead-ins (older builds, n = 9).
- The steady G price is unresolved (§2.2): the A/A Z/B flags at p 0.01 on this stage, as it did on in-order delay
  and coded share (`reg-handoff-gate.md` §18.2).
- `spare_bind` counts first sends staged while spare = 0. It is the gate's gauge; main's Copa clamp has no bind
  gauge, so its 71 % is read from the `[DIAG]` `cwnd` and `infl` fields at 0.25 s ticks, against 0.25, about the
  law's steady r here [rows]. The cap-tick comparison (§3.2) does not depend on that threshold.
- The F1 and F2 effects are predictions. Nothing was run in the sim.

## 8. Reproduce

From `docs/l1-raw/` (scripts read the stored tarballs in memory; 68t's logs are stored unpacked):

| script | run | output |
|---|---|---|
| `decomp.py` | `python -I ../derivations/gate-realtime-goodput/decomp.py hoff69/69b/rt rt` (and `bbrrs69c/69c1/d d`) | `decomp-rt.out`, `decomp-d.out` |
| `phases.py` | `… phases.py hoff69/69b/rt`; `… hoff68t/rep68t noseries`; `… hoff68u/rep68u` (with the series); `… bbrrs69c/69c1/d noseries` | `phases-rt.out`, `phases-68t.out`, `phases-68u.out`, `phases-d.out` |
| `startup.py` | `… startup.py hoff69/69b/rt B B,G,Z`; `… hoff69/69b/rt Z Z,G,B`; `… hoff68u/rep68u X X,Y,R,G leadin`; `… hoff68t/rep68t B B,R,G leadin` | `startup-rt.out`, `startup-rt-vsZ.out`, `startup-68u.out`, `startup-68t.out` |
| `gatebind.py` | `… gatebind.py hoff69/69b/rt "69b RT (Realtime, 100 MB)"`, then `hoff69/69b/a` and `hoff69/69b/k` | `gatebind.out` (the three appended) |
| `curve.py` | `python -I curve.py` (in its own folder) | `curve.out` |
