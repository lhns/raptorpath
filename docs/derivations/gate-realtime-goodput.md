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
   3.2–4.8 k source symbols behind at 5 s (p ≤ 0.0002) [rows].
   - Mechanism [code]: with the gate on, the repair clamp reads the gate's spare predicate instead of main's
     Copa-cwnd spare (`emit_source.rs`).
   - Main's clamp binds on 71 % of first-2-s ticks during Copa's ramp; R4 reads the same 71 % [rows].
   - The gate's predicate almost never binds at Realtime (`spare_bind` 0.019) [rows], so the rate law's start-up
     output goes out unclamped. That output is at its 0.5 cap on 60 % of first-2-s ticks, because R04's saturation
     cap reads its "no cap" sentinel until the 2 s report tick supplies a throughput [rows, code].
4. **Why the predicate does not bind at Realtime: a step at the preset.** `spare_i` is a per-turn refusal bit
   [code], and the turn size is chosen by a hint branch, `use_packing = (hint == Realtime)` (`sender_policy.rs:681`,
   recorded debt).
   - Realtime emits one symbol per producer turn (about 4 500 turns per 0.25 s); Auto and Bulk emit 64-symbol
     bursts (about 360 turns) [rows, code].
   - On the same saturated c2 link, `spare_bind` reads 0.019 at Realtime against 0.984 at Auto and 0.990 at Bulk
     [rows].
   - CLAUDE.md: a behaviour step across a preset point is a defect.
5. **Verdict: a defect, not a price of the delay gain.**
   - The gate's bound costs at most the 0.2 % of busy link.
   - The delay gain is the wire queue (`wrtt` 99 → 20 ms), not the host queue the gate bounds (quinn's send queue
     154 on B against 146 on G) [rows]. So the gain belongs to `bbr_rs`'s window [inferred: no R4 Realtime row
     reads delay].
   - The gate does not starve repair, and it does not close on a stale β. It does the opposite: it sends more
     repair than main.
6. **Fix candidates.** F1 (the gate's predicate over time, not turns) removes the step. F2 (R04's t_sym from a
   fast send-rate reading) removes the cold sentinel. Both are one formula, read no hint, δ or ρ, and can be
   checked in the host sim first (§6).
   - F1 puts Realtime on Auto's behaviour on a full link: repair about 0, goodput up, delay somewhat up
     [inferred]. That trade is the owner's (§6.3).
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
  - Discards at the sender store: none on any row; `fs_over` is 0, and quinn's queue reads `full` = 0 [rows,
    `decomp-rt.out` dgq].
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
- The next scored session's R stage is again 100 MB (`reg-bbr-stack-promotion.md` §4), so it will read the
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
- **The gate's predicate replaces that clamp and reads +∞ almost always at Realtime.** `spare_bind` is 0.019 [rows,
  `gatebind.out`].
- **Main and R4 therefore hold start-up repair to about 0.1 per source by an accident of Copa's ramp; the gate
  arms emit what the law asks.**
- **The law asks for a lot in start-up, on every arm and stage** [rows, `gatebind.out`]:
  - `rsat` reads 1.0 (R04's sentinel, "no cap", `fec_rate.rs` `r_sat`) on every `[SPAN]` tick before 2 s and on
    two thirds of the 2–5 s ticks. The saturation cap needs t_sym = s/throughput, and the throughput is the send
    rate over the 2 s report tick (`REPORT_INTERVAL`, `net/tasks/report.rs`) [code].
  - With R04 off, the anchor term sits at the 0.5 `max_overhead` cap on 29–30 of 48 first-2-s ticks at Realtime on
    every arm. Its inputs are the noisy BOCD upper quantile (ledger E07; `plu` swings 0.004–0.24 within the first
    3 s of one row) and the window-mass term [rows].
- **On the ticks where the law is at its cap on every arm, the arms emit differently** (`startup-rt.out`, cap-tick
  cod/src) [rows]: G 0.319, B 0.215, Z 0.245. The law's output is the same there, so the difference is the clamp.

## 4. What the gate does at Realtime (Q2)

`gatebind.out` [rows]; Bulk and Auto are the same c2 link, stages K and A of the same session:

| stage (c2) | emission [code: `sender_policy.rs:681, 740`] | turns per 0.25 s | `hand_bind` | `spare_bind` | B/β (turn-end p50) |
|---|---|---|---|---|---|
| RT Realtime | per-symbol (`use_packing = hint == Realtime`) | 4 483 | 0.035 (0.024–0.045) | **0.019** | 0.85 |
| A Auto | bursts of 64 | 362 | 0.649 | **0.984** | 0.98 |
| K Bulk | bursts of 64 | 369 | 0.641 | **0.990** | 0.99 |

- **What holds quinn's queue.** The gate does: at Realtime the queue sits near β, with B p50 at 0.85 β and β
  160–205 datagrams.
  - Each turn stages about one symbol, and quinn drains at least that between turns, so the turn-top test
    `B < β` admits on 96 % of turns. `hand_bind` and the refusal-driven `spare_i` count turns, so they read
    almost nothing [code, rows].
  - With 64-symbol bursts the same link closes two thirds of the turns.
- **What holds the sender.** On every arm the producer spends most of its waits on the ack clock (`wait[ack]` 62–72 %
  at Realtime), not on the gate [rows].
- **Is β the right bound when δ is small?** β = R·L/s reads no δ [code]. It sizes quinn's queue to one hand-off
  latency L (7.5–9.3 ms) at 1.25 × the window rate. That makes it a feed bound (keep quinn fed across one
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
- **The delay gain** (117 → 32 ms) is the wire queue, which belongs to the controller's window: `wrtt` 99 → 20 ms,
  while quinn's queue is the same on B and G (median 154 against 146). Main's queue is in netem's 1 000-packet
  buffer, our BBR's is not [rows]. Attributing that to `bbr_rs` rather than to the gate is [inferred]: no R4
  Realtime row reads delay.
- **The 2.8 % is start-up repair that main does not send** (§2–3). It comes from two things together:
  - (D1) the gate's spare predicate does not bind at Realtime, because it counts producer turns and a hint branch
    makes Realtime's turns 64 × smaller. That is a step at the Realtime preset (`spare_bind` 0.019 against 0.98
    on the same link at Auto), a no-mode-switch defect;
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
  length is set by the hint-selected emission size.
- **Predicted** [inferred]:
  - Realtime closes about 630 turns per second (0.035 × 17.9 k), so a 7.5–9.3 ms window holds about 5 of them, and
    `spare_bind` rises to about 0.99 on this saturated cell, as at Auto and Bulk.
  - Repair on a full link then goes to about 0 at Realtime too. 69b A read that at Auto: coded share 0.032 of B's,
    goodput G/B 1.175, in-order delay 46–56 ms on a 600 MB cell. Against today's 27–37 ms at Realtime, delay would
    probably rise, by an amount this data cannot price (different row sizes).
  - So F1 turns the 2.8 % loss into a large gain against B and trades away the repair the law prescribes at small δ.
    The point is that the predicate then reads the same link the same way at every hint.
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
- **F1 (with or without F2).** Realtime on a full link behaves as Auto does today: repair about 0, goodput above B,
  delay somewhat above today's 32 ms [inferred]. That is the open overprovision question at the default
  (`rate-overprovision-verdict`; K04's fix direction "the gate predicate"), now visible at Realtime.
- **Neither.** The trade as measured is −2.8 % at 100 MB for 117 → 32 ms. By §2.3 it is −0.9 % to −2.3 % at
  600 MB, depending on the unresolved steady part.

## 7. Limits

- No R4 row at Realtime reads delay or a steady rate. The gate-against-BBR split of the start-up deficit rests on the
  68t and 68u lead-ins (older builds, n = 9). The delay split rests on `wrtt` against `rtt − wrtt`.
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
| `phases.py` | `… phases.py hoff69/69b/rt`; `… hoff68t/rep68t noseries`; `… hoff68u/rep68u noseries`; `… bbrrs69c/69c1/d noseries` | `phases-rt.out`, `phases-68t.out`, `phases-68u.out`, `phases-d.out` |
| `startup.py` | `… startup.py hoff69/69b/rt B B,G,Z`; `… hoff69/69b/rt Z Z,G,B`; `… hoff68u/rep68u X X,Y,R,G leadin`; `… hoff68t/rep68t B B,R,G leadin` | `startup-rt.out`, `startup-rt-vsZ.out`, `startup-68u.out`, `startup-68t.out` |
| `gatebind.py` | `… gatebind.py hoff69/69b/rt "69b RT (Realtime, 100 MB)"`, then `hoff69/69b/a` and `hoff69/69b/k` | `gatebind.out` (the three appended) |
| `curve.py` | `python -I curve.py` (in its own folder) | `curve.out` |
