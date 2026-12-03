# cc-defect-bbrrs-c8-delay — diagnosis (2026-12-02, stored logs only, no VM, unregistered)

Script: `docs/derivations/bbrrs-c8-delay/waits.py` (host Python, reads the committed archives;
`python3 -I docs/derivations/bbrrs-c8-delay/waits.py` from the repo root). Its output is
`waits.out` beside it.
Data: plan 69b stage K (`docs/l1-raw/hoff69/69b/k/diag-ld.tgz`, c8 Bulk, 6 rows each of B = main's
quinn BBR, R4 = `bbr_rs` with the gate off, G = `bbr_rs` with the gate on) and plan 68
(`docs/l1-raw/hoff68/rep68/diag-ld`, 3 rows each of BK8, RK8, GK8).

This is a diagnosis from stored logs. It is not a registered confirmation. reg-bbrrs-alone §9.1
asks for a registered run before any fix; §6 names that run. Below, "measured" is a gauge read
and "inferred" is a reading of measured accounting.

## 0. Summary

- **Measured: the queue did move, and the move adds about zero to the delay.** On the slow leg,
  R4's queue sits in quinn's send queue instead of netem's: dwell Q1 rises from 24 to 202 ms and
  the wire RTT W1 falls from 243 to 86 ms. The slow leg's echo round trip E1 barely changes
  (267 to 288 ms). Summed over the slowest leg, the queue's move adds +148 ms and the wire's drop
  takes away −146 ms. Net, about zero of the +1 676 ms difference.
- **Measured: the in-order delay at c8 Bulk is a standing out-of-order backlog, in main too.**
  D = (sent − in-order ack) / r; B sits at 4.8 s, R4 at 6.4 s and G at 0.13 s. 97–100 % of D, and
  of every difference between arms, is the hole wait H: what the frontier waits beyond the
  slowest leg's own round trip.
  - H is a residual, not a gauge: `waits.py` (line 152) computes H = D − E on the slower leg.
    What is measured is that the queue move nets about zero; that the rest is hole wait follows
    from the subtraction.
  - Independent support, from the receiver: on 69c1 G3's c8 rows, `[SUCC]` same-path hole
    lifetimes have p50 4.5 s (B), 6.8 s (R4) and 4.7 s (Z), against D 4.3, 6.2 and 4.5 s. R4's
    extra open holes are the same losses living longer: holes detected fall from 199k to 108k
    per row while the resends stay at about 13.5k.
- **Measured: two clamps bind on every B and R4 row and on no G row.**
  - The store's outstanding cap is pinned on 71–84 % of source ticks (G: under 1 %), and the
    sender is paused 75–80 % of the time.
  - The SACK prefix is at its cap of 64 ranges in 96–98 % of report intervals (G: 18 ranges per
    report, never at the cap).
- **Measured: under the same pinned cap, R4 holds more open holes and less round-trip occupancy.**
  The store's accounting (§2) is:

  ```text
  C  =  Σ_x r_x·E_x  +  open holes
  ```

  - R4's round-trip occupancy is about 500 datagrams lower, and its hole room C − Σ r_x·E_x is
    1.42× B's (1.47× in 68).
  - The receiver's own `[SUCC]` open-hole count moves by the same amount: +552 against +547
    (69b), +508 against +404 (68).
  - With D ≈ κ · room / (r·p), and κ = 1.11–1.25 on all 18 pinned rows, the room ratio gives
    R4/B 1.43 (measured 1.40) and 1.51 (measured 1.47).
- **Inferred: the leg that matters is the fast one.** R4 cuts leg 0's wire occupancy by about 790
  datagrams, and quinn's queue on leg 0 absorbs only +113 of it (68: −758 against +1). On the
  slow leg, quinn's queue absorbs all of the wire cut and more (−240 against +363). As
  accounting shares of the room gain:
  - leg 0's shorter round trip: +118 %;
  - the slow leg: −33 % (it takes room);
  - C: +14 %.

  These shares are accounting, not proof of direction: the logs cannot tell whether the free
  slots draw the holes in, or the holes make the store pin. §6's C sweep is the check.
- **Verdict.** The hypothesis holds as an observation (the queue moved) and fails as the cause
  (the move nets about zero). The excess sits in hole wait, under a pinned store whose room
  R4's shorter fast-leg round trip enlarges.
- **Remedy the numbers favour: the hand-off gate.** It is measured on both data sets: D =
  0.11–0.15 s, 0.020 × R4 and 0.027 × B. It leaves the regime: the store is unpinned and the
  SACK prefix is never full. No fall is predicted for a slow-leg window or for placement pricing
  while the store pins; their size is not determined.
- **G3 (69c1) c8 `inorder_delay_mean`, predicted:** R4/B median 1.35–1.50, with all or nearly
  all R4 rows above all B rows. **FLAGS.** §6 lists the witnesses and the falsifiers.

## 1. Readout (medians per arm; `waits.out` has every row)

Per tick (250 ms client `[DIAG]`, so tick means are time means), D(t) = t − t_emit(ack(t)) is the
score's own `inorder_delay` (`threadp1_parse`). The medians reproduce the ledger's: 4 790, 6 426
and 132 ms. Per leg x:

- B_x = `dgq_x` hand − tx. These are quinn send-queue datagrams, read from `[DIAG]` because B's
  binary prints no `[HOFF]` line; `[HOFF]`'s `dgq` field is the same quantity.
- E_x = echo RTT (`rtt`; it includes the send queue) and W_x = quinn's wire RTT (`wrtt`).
  Q_x = E_x − W_x.
- On the leg x* with the larger E (leg 1 on 58–100 % of ticks):

  ```text
  D = Q* + W* + H
  ```

  H is the residual D − E* (E* = Q* + W*); it is not read on its own.

### 1a. Per-path waits and the decomposition (ms; B in datagrams)

| arm | D | Q* | W* | H | B0 | B1 (p90) | E0 / W0 | E1 / W1 |
|---|---|---|---|---|---|---|---|---|
| 69b B | 4 790 | 58 | 233 | 4 491 | 724 | 42 (94) | 163 / 88 | 267 / 243 |
| 69b R4 | 6 426 | 203 | 83 | 6 146 | 783 | 404 (963) | 105 / 24 | 288 / 86 |
| 69b G | 132 | 10 | 91 | 31 | 94 | 19 (26) | 35 / 25 | 101 / 91 |
| 68 BK8 | 4 233 | 56 | 212 | 3 919 | 881 | 33 (75) | 166 / 90 | 244 / 225 |
| 68 RK8 | 6 154 | 227 | 82 | 5 843 | 801 | 446 (1 025) | 105 / 22 | 309 / 83 |
| 68 GK8 | 123 | 9 | 90 | 24 | 74 | 15 (20) | 33 / 25 | 99 / 90 |

On arm means the parts add exactly:

| difference | ΔD | ΔQ* | ΔW* | ΔH |
|---|---|---|---|---|
| 69b R4 − B | +1 676 ms (1.354×) | +148 (+8.9 %) | −146 (−8.7 %) | +1 673 (+99.8 %) |
| 68 RK8 − BK8 | +1 830 ms (1.413×) | +175 (+9.6 %) | −148 (−8.1 %) | +1 802 (+98.5 %) |
| 69b G − R4 | −6 282 ms | −199 | +8 | −6 090 (97 %) |

### 1b. The receiver's holes (`[SUCC]`, final line, `over=0`) and the clamps

| arm | hole mean | same-path p50 | cross-path p50 / p90 | resends on leg 1 (lost on leg 1) | SACK ranges/report (intervals at cap) | store pinned | paused | `[LAT]` coverage |
|---|---|---|---|---|---|---|---|---|
| 69b B | 412 ms | 5.2 s | 86 / 221 ms | 0.60 (0.28) | 63 (0.98) | 0.79 | 78 % | 0.15 |
| 69b R4 | 916 ms | 6.8 s | 111 / 475 ms | 0.65 (0.29) | 63 (0.98) | 0.76 | 77 % | 0.10 |
| 69b G | 55 ms | 59 ms | 49 / 66 ms | 0.26 (0.29) | 18 (0.00) | 0.006 | 0.5 % | 1.00 |
| 68 BK8 | 394 ms | 4.7 s | 82 / 213 ms | 0.66 (0.28) | 63 (0.96) | 0.81 | 80 % | 0.21 |
| 68 RK8 | 925 ms | 7.3 s | 131 / 524 ms | 0.66 (0.27) | 64 (0.96) | 0.82 | 80 % | 0.13 |

Reading the reorder wait the node asks for:

- **Cross-path reorder wait.** `[SUCC]` holes closed by an arrival on the other leg are 96 % of
  holes in B and R4. They are short (p50 about 0.1 s), and their tail doubles in R4 (p90 221 to
  475 ms), as the leg skew E1 − E0 widens from 104 to 183 ms. That is about +254 ms of tail,
  roughly 15 % of ΔD in duration, and it is not additive to H.
  - The cross-path class is not pure reorder: same-path holes are only 36–48 % of loss holes
    (69c1 G3 c8, same-path holes over resends: R4 0.36, B 0.48), so many losses are closed by a
    resend on the other leg and counted cross-path. Part of the p90 rise is therefore
    composition (more long-lived loss holes in the class), not a longer reorder wait.
- **Same-path and repair holes.** These are the losses. They live 5–7 s, about D itself, and
  they are what holds the frontier.
- **Resend placement.** B and R4 place 60–66 % of resends on the slow leg, though only 28 % of
  the losses happened there; G places 26 %.
- **`[LAT]` is censored here.** Its arrival records are capped at `PENDING_MAX` = 16 384 and the
  oldest are evicted (`over` = 1.9 × n in R4). It covers only 10–21 % of B and R4's
  deliveries, against 99.8 % of G's, and it loses exactly the long waiters. Its A_x and
  `rw_xp` therefore read low on the arms that matter. The node's "per-leg delivered delay about
  equal" came from this gauge and does not stand.

## 2. The pinned-store accounting

The store gates intake on outstanding = retained − released, where released is a lower bound on
what the receiver holds (`store_released_for_gate`). The cap C is the pooled law's ceiling
N · pool = 4 096 from about t = 10 s. Pinned (outstanding = C), the seqs the sender cannot yet
release are:

- those still on their round trip, placement to the sender learning of receipt;
- the open holes.

Little's law applies to each term:

```text
C  =  Σ_x r_x·E_x  +  r·p·L̄
D  ≈  κ·(C − Σ_x r_x·E_x)/(r·p)       with L̄ = D/κ
```

Each symbol, with its provenance:

- r_x: the datagram rate of leg x per tick, from quinn's `dgq_x` tx counter (measured).
- E_x: the echo RTT of leg x (measured).
- r: the source emission rate (measured).
- p: the wire loss over all datagrams, from the drv `[TRUTH]` (measured).
- C: the effective store cap (`win=` field, measured).
- κ: mean hole life over D. Fitted; it is not a law constant.

This is an accounting closure, not a causal law: given C and E_x it must reproduce the ratio.

Read over the source phase:

| arm | C | Σ r_x·E_x (leg 0 / leg 1) | room | `[SUCC]` open holes | D_model | D measured | κ |
|---|---|---|---|---|---|---|---|
| 69b B | 3 645 | 2 358 (1 862 / 490) | 1 340 | 2 025 | 3 922 | 4 585 | 1.11–1.21 |
| 69b R4 | 3 708 | 1 861 (1 198 / 669) | 1 887 | 2 577 | 5 527 | 6 415 | 1.12–1.17 |
| 68 BK8 | 3 563 | 2 430 (1 916 / 493) | 1 294 | 1 909 | 3 786 | 4 186 | 1.11–1.25 |
| 68 RK8 | 3 557 | 1 876 (1 174 / 701) | 1 698 | 2 417 | 5 301 | 6 103 | 1.13–1.15 |
| 69b G | 2 519 | 573 (359 / 214) | (not pinned) | 122 | — | 132 | — |

- **The receiver's own count.** `[SUCC]` open holes = hole-seconds over time, every
  class, from detection. `waits.py` divides the whole transfer's hole-seconds by the source-phase
  time, so the drain's hole-seconds inflate it. With a linear drain taken out, G3's R4 − B step
  moves from +625 to about +560, against the room step +566. It runs a near-constant 615–720 above the room in every pinned arm;
  that offset is plausibly the cross-path gaps, which are seqs still on their round trip. Its
  R4 − B step equals the room's: +552 against +547 (69b), +508 against +404 (68). So the open-hole
  increase is counted at the receiver, not only fitted through κ.
- **Fit.** κ is the same in both arms (B 1.19, R4 1.15).
- **The shorter "D measured".** It is lower than the score's D (4 790) because it averages
  source-phase ticks only; the drained tail is excluded.
- **Shape (formula-first).** D is linear in the room, inverse in r·p, independent of N except
  through C, and falls as any E_x rises. In this regime a CC with a smaller wire queue reads a
  longer in-order delay.
- **G does not pin.** Its holes close within about one round (mean 55 ms).
- **Mechanism of entry.** Why B and R4 enter the pinned regime (D > 1 s at t = 1.5–5.5 s) and G
  never does is not decomposed here. The candidate is hole resolution that stops scaling once
  the SACK prefix is full: a hole past the 64th received run is not reported until the frontier
  reaches it, so hole life grows with the backlog, which fills the store. G's queues (B0 about
  90, E0 35 ms) keep the open runs under 64. No stored gauge splits a report's 64 ranges into
  loss holes and cross-path gaps, so this stays a hypothesis.

## 3. Verdict

1. **"R4 moves the slow leg's queue from netem into quinn" (observation): HOLDS.**
   B1 42 to 404 (p90 94 to 963), Q1 24 to 202 ms, W1 243 to 86 ms.
2. **"That move carries the c8 in-order delay excess" (cause): NOT SUPPORTED.** The additive
   split gives it +8.9 % (queue) − 8.7 % (wire), about 0. The slow leg's echo E1 moves only
   +21 ms.
3. **What the rows show instead.** The excess is hole wait (98–100 %). Both arms sit with the
   store pinned. Under the same cap, R4 holds more open holes, and the receiver counts them too.
   - R4's lower round-trip occupancy is mostly leg 0's: its wire queue is cut and not taken up
     by quinn's queue.
   - Leg 0's +118 % and leg 1's −33 % are accounting shares of the room gain, not established
     causal shares.
4. **Routing (reg-bbrrs-alone §9.5): the owner's call.** The trigger is a controller property:
   `bbr_rs` keeps the fast leg's queue short. The amplifier is in the engine: a pinned store
   cap, and hole resolution that main also suffers (B 4.8 s against G 0.13 s). §9.5's line,
   "if its confirmed cause is the queue moving into quinn's send buffer", does not match what
   the rows show, and §9 point 5 (a cause outside the controller) fits only half of it. The
   finding goes to the owner as both, with the gate as the measured remedy.
5. **Defect findings (measurement discipline 17/18; not footnotes).** Three clamps bind on main
   at c8 Bulk:
   - the store cap is pinned on 71–84 % of ticks, so its law reads as a constant;
   - `MAX_SACK_RANGES` is full on 96–98 % of report intervals;
   - `[LAT]`'s `PENDING_MAX` binds on 79–90 % of deliveries.

   Each needs a ledger verdict. Proposed new node, not added here, for the owner to place: *a
   c8 Bulk defect verdict on main*. Its terms:
   - the pinned store and the SACK prefix hold the in-order delay at 4–5 s, against 0.13 s
     unpinned;
   - `[LAT]`'s pending bound censors the readout;
   - done when each clamp has a ledger verdict.

## 4. Remedies

| remedy | status | predicted effect on c8 D | reason |
|---|---|---|---|
| **hand-off gate** (on main, default off) | measured, 9 rows on 2 plans | **0.11–0.15 s** (0.020 × R4, 0.027 × B) | leaves the regime: store unpinned 99 %, SACK 18 ranges/report |
| placement pricing the send queue (`place-fix-load-term`, needs the in-flight fix) | not built | no fall predicted while pinned; size not determined | does not touch C or hole resolution; it moves occupancy between legs, and the accounting gives no direction to that |
| `bbr_rs` slow-leg window (a window tied to the leg's ack clock; one continuous law in the ack rate, no leg- or threshold-selected branch) | not built | no fall predicted while pinned; size not determined | the slow leg carries −33 % of the room gain already; B's leg 1, the end state of a larger window, has the same E1 (267 against 288 ms) |
| engine: hole resolution past the SACK prefix, or the store cap law | outside this node | would lower B and R4 alike; no number | the regime's root on main too |

**The numbers favour the gate.** It is the only remedy with a measured effect, and the only one
whose mechanism leaves the regime.

## 5. Stacks

- **Gate on, with nothing else** (the owner's §9.5 call). D about 0.13 s. Read as R4-with-gate/B,
  that is 0.027.
- **Gate + in-flight fix + `place-fix-load-term`.** About G, within ±20 %. The regime is already
  left, and placement moves hole life by tens of ms at most (G's same-path p50 is 59 ms).
- **Either non-gate fix without the gate.** R4/B stays ≥ 1.2 unless the store unpins. No
  stored row lets that be told apart.

## 6. Prediction for plan 69c1 G3, c8 `inorder_delay_mean`

G3 runs the K binaries on K's seeds (42, 7) at n = 12, so it is a replication (reg-bbrrs-alone).

- **Ratio.** R4/B median 1.35–1.50: the accounting gives 1.43–1.51, and K and 68 measured 1.34
  and 1.45.
- **Rows.** R4 rows 6.0–6.9 s, B rows 3.8–5.3 s. All 12 R4 rows above all 12 B rows, at
  least 11 of 12. **FLAGS** (one-sided rank-minp p well under 0.05).
- **Witnesses** to read on every B and R4 row:
  - store pinned ≥ 0.7 of source ticks;
  - SACK prefix at cap ≥ 0.95 of report intervals;
  - `[SUCC]` open holes − room within 500–850, in both arms;
  - κ in 1.05–1.30;
  - R4's Q1 150–250 ms and W1 under 100 ms;
  - R4's leg-0 wire occupancy at least 500 below B's, with quinn's leg-0 queue taking up under
    a third of it.
- **Falsifiers.** Any of these would mean the accounting in §2 is not what sets D:
  - a B or R4 row that does not pin (store pinned < 0.5) and reads D < 1 s;
  - κ differing between arms by more than 0.1;
  - the `[SUCC]` open-hole step R4 − B far from the room step;
  - R4/B outside 1.2–1.7.
- **Registered check owed for §9.1.** A c8 Bulk stage that varies C (for example the
  `RWM_STORE_PATHS` pool at 1 024 / 2 048 / 4 096), with R4 and B at each value. It settles the
  direction §0 leaves open.
  - Predicted: D scales with C − Σ r_x·E_x, with κ unchanged, and the R4 − B excess shrinks with
    C.
  - Executes witness: the store-pin share and the `win=` cap on every row.
  - Bulk-only guard caveat: this is a diagnosis stage, not an engine-merge guard.

## 7. Limits

- n = 9 per arm (two plans, the same seeds). No row has the gate's B-level queues without the gate.
- κ is fitted, not derived. §2 is an accounting closure under pinning: it explains how big D
  is, not why the store pins, and not which way the room and the holes drive each other.
- The SACK-prefix mechanism of entry (§2) is a hypothesis. No stored gauge splits a report's
  ranges.
- E_x is an EWMA echo RTT and r_x·E_x is a per-tick Little's-law product. Both arms are read
  the same way, so the ratio is robust and the absolute room is good to about ±15 % (κ ≠ 1).
