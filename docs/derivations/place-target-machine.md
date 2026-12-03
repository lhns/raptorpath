# place-target-machine: which machine placement's c8 fix targets (host re-read of plan 69, 2026-12-03)

Nodes: `place-fix-load-term`, `place-defect-spill-queue`. Answers `place-load-law.md` §9.3 step 2 ("decide the target machine before deriving").
Base: github/main `743e2828`. Docs and host Python on stored rows only: no cargo, no VM, no engine change. Every number is post hoc, read off plan 69's committed ledgers (`docs/l1-raw/hoff69/`) and, for one caveated line, plan 68r's (`docs/l1-raw/hoff68r/`). Scripts and outputs are in `place-target-machine/` (§6).

## 0. Result in short

- **A premise of the question is out of date.** The gate code is on main: `gate-step2` merged as `e0cc044e` (2026-12-02), both arms default off (`RWM_HOFF_GATE`, `gates.rs:391`; `RWM_QUIC_CC=bbr_rs`). So "the gate machine" is main with two env arms, not a branch. Both arms are owner-reserved defaults, and both have failed their scored guards: G1 (`bbr_rs` plus the gate) FAIL p = 0.0009, not CPU-only; 69c G3 (`bbr_rs` alone) FAIL, carried by c8.
- **The gate's measured effect on the split (job 2's headline).** Read like for like with `store-coupling.md`'s static map (source placements, `[C8CONV-S] sp=`), at Bulk:
  - main's slow-leg source share is 0.150 [0.146, 0.155] (G1, n = 12) and 0.150 [0.149, 0.151] (K, n = 6);
  - `bbr_rs` alone (R4) reads 0.152 [0.150, 0.154];
  - the gate machine reads 0.168 [0.164, 0.172] and 0.167 [0.160, 0.170].
  - The ranges do not overlap in either stage. Capacity share is 0.167 (0.164 net of each leg's loss).
  - So at the shipped store (cap 4 096) main under-feeds the slow leg's sources by about 10 %. That continues the static map (0.128 at W 512, 0.136 at W 768). The gate closes the gap; `bbr_rs` alone does not.
- **That gap is not what costs main at c8** (§1, n = 18 Bulk rows):
  - The wire share is 0.175–0.177, because resends fill the slow leg.
  - Both legs queue on the link: 90–108 ms of wire queue on the fast leg and 191–222 ms on the slow, from quinn's BBR window (≈ 1 000–1 160 datagrams against a fast-leg BDP of ≈ 124).
  - The store is pinned at its cap on 72–78 % of late ticks, and in-order delay is 4.4–4.8 s. Those are `rec-defect-full-store-holes` and quinn's window (K09), not placement's.
  - The spill with a large share deficit sits on the VM at static stores below ≈ 512 (share 0.077 at W 320, `store-coupling.md` §2.1). Main reaches that only if a future store law sets its cap there.
- **On the gate machine at saturation, placement's price is inert** (a degenerate-law finding, §3.1):
  - The gate is closed on 0.71 / 0.84 of producer turns.
  - The slow leg's source share is 0.167 (0.168 on G1), where the softmax predicts 0.007–0.009 (R1.4's review reading, not reproduced here).
  - The fast leg's remaining wait is 12.2–12.5 ms of wire queue plus 7.8–9.3 ms of sender wait. The first is `bbr_rs`'s window (≈ 2× BDP on both legs: 246 against 124, 181 against 85 datagrams). The second is the gate's reserve β. Neither belongs to placement.
- **What the gate machine buys, attributed through R4** (stage K, n = 6 per arm):
  - `bbr_rs` moves the fast leg's queue off the link (wire 90 → 12 ms).
  - With the gate off, `bbr_rs` puts that queue in quinn's buffer instead (B 885, sender wait 92 ms).
  - The gate takes it out (B 90, sender wait 9 ms).
  - Total fast-leg wait (echo − floor): main 172 ms, R4 105 ms, G 22 ms.
  - The gate with quinn's BBR (plan 68r QK8, n = 3, an older binary, and its r1 carries `STOP68 fs-over`: 2 leaked first sends) cuts the sender wait to 7 ms but leaves 118 / 865 ms on the wires. So the c8 result needs both arms.
- **Not measured: the gate machine at a static store.** No gate-on row ever ran with `RWM_STORE` set, so its W₉₅ is unknown. Below roughly its fast leg's window plus β (≈ 246 + 84–101 datagrams) the gate stays open, and the price decides as on main (§2).
- **K05's recorded fix is a gate-selected input as written** (§4):
  - The ledger verdict and `sender-queue-law.md` §2.7 say "I/W → B/β under the gate".
  - K.md's successor table lists (I/Ŵ)·s for gate off and B/x for gate on as two successors that "conflict".
  - K.md's own formula line, E = B/x̂ + (½ + ε̂)·ŵ, reads no gate.
  - **Proposed one formula:** E_i = B_i/x̂_i + Q_i + (½ + ε̂_i)·ŵ_i. Every term is computed on both machines; the gate changes the state B, not the law.
  - Its first term closes on the rows: B/x matches echo − wire within ≈ 10 % on every arm and leg except main's slow leg, where B ≈ 1 and its queue sits on the link.
  - Q_i, the link-queue price, is the open derivation of `place-load-law.md`.
- **Verdict (§5): the gate machine is the design target, through one formula that is also defined on main.**
  - Do not derive a gate-off-only link toll now.
    - On main's shipped store the share deficit is about 10 % of the slow leg's sources, and it is not what costs main at c8.
    - Its large-deficit regime (a cap ≲ 512) is reached only if a future store law puts main there.
    - In the simulator, main's W₉₅ is 324.8. The best tested laws reach 298.8–299.2 (−8 %). The split-only bound is 277.0 (−15 %), or 292.0 with round 2's residuals (−10 %, r ≈ 0.63). Nothing reaches r ≥ 0.7 (W₉₅ ≤ 288.4) (`sim-c8-honest-inputs/reg7.out`, `place-load-law.md` §3.3).
  - What ships without the owner: the ledger verdict for §3.1's degeneracy; the one-formula K05 term behind a default-off arm, with B counted on the arm's path (K11); and a host-simulator screen of the gate machine at static stores.
  - Making the gate, or `bbr_rs`, the default stays the owner's (pending items 5, 7 and 13; §8.4 amendment first).

## 1. The stored c8 rows, per arm

**Sessions and seats.** All plan-69 rows ran on the binaries pinned in `hoff69/README.md`: BASE `dd0655d1…` (main `3906ac6f`), CAND `cae42aff…` (`gate-step2` `0522c480`).

| stage | hint | arm | seat and env | n |
|---|---|---|---|---|
| 69a G1 (scored) | Bulk | BASE | main, quinn's BBR | 12 |
| | | CAND (= G) | `RWM_QUIC_CC=bbr_rs RWM_HOFF_GATE=1` | 12 |
| 69b K | Bulk | B | main | 6 |
| | | G | `bbr_rs` + gate | 6 |
| | | R4 | `bbr_rs`, gate off | 6 |
| 69b A | Auto | B | main | 6 |
| | | G | `bbr_rs` + gate | 6 |
| | | Z | CAND, both arms off | 6 |
| 68r K8 (caveat: plan-68r binary `42fc69b9`) | Bulk | QK8 | gate on, quinn's BBR | 3 |
| | | GK8 | `bbr_rs` + gate | 3 |

Every gate-on row prints `[HOFF] gate=on`; no other row does (`c8arms-*.out` headers). The cell is c8: leg 0 netem `delay 5ms 3ms rate 100Mbit`, leg 1 `delay 20ms 5ms rate 20Mbit` (the rows' own `QDISC` lines).

### 1.1 What each field is (print sites at the binaries' commits; CAND line first, BASE second where it differs)

| field | source | meaning, proven from the code |
|---|---|---|
| store occupancy / cap | `[DIAG] win=a/b`, `diag.rs:943,945` / `:922,924` | a = `store_len` (`net/mod.rs:2307` / `:2302`): outstanding minus SACK-released (`sack_release_outstanding`). b = `effective_store_cap` (`net/mod.rs:2468`) |
| echo srtt | per-leg `rtt=`, `diag.rs:569` / `:548` | `p.estimator.rtt()`, the app-echo loop, store dwell included |
| wire RTT | per-leg `wpl_us=`, `diag.rs:717–718` / `:696` | `p.wire_rtt()`, the wire RTT the scheduler holds. It is the `wire` that placement prices (`path.rs:444`). `wrtt=` (quinn's srtt, `diag.rs:516–520`) agrees to the ms |
| engine in-flight | per-leg `infl=`, `diag.rs:566` / `:545` | `p.in_flight`, the count E15 shows reads low |
| `sout` | per-leg `sout=`, `diag.rs:608` / `:587` | symbols retained in `sent_store` and charged to the leg at first placement (`emit_source.rs:541`, `sack.rs:93`); released only by the ack that removes them. On G it equals the store (549 = 549). On main and R4 the sum is 47–82 k against a store of 4 096: it counts the SACK-released payloads still retained behind holes. **It is not in-flight**, and the table uses rate × wire RTT instead |
| quinn queue B | `dgq<i>[hand tx full sp]`, `diag.rs:803` / `:782`; `quic.rs:587–599` / `:568` | hand = datagrams accepted by `send_datagram`; tx = quinn's transmitted DATAGRAM frames; full = hand-offs met with zero buffer space, one eviction each (`io_owner.rs:1597–1599` / `:1370`); sp = free buffer bytes. With full = 0 (every Bulk row), hand − tx is the queue exactly. With full > 0 (main and Z at Auto) the queue is read from sp against the buffer size, fitted on the full = 0 rows: sp + B·size = 4.19 MB (range 4.15–4.29 MB, n = 23–48 per stage) |
| leg rate x | Δtx / Δt over the late window | quinn's transmitted datagrams per second |
| in flight per leg | x · wire RTT (Little on the wire) | calibrated on the CAND arms against `[HOFF] F=` (quinn's bytes in flight, `hoff.rs:449`, `cur.qinfl`) divided by the leg's wire bytes per packet: ratio 1.06 on G, 0.98 on R4 (IP and UDP headers in the divisor). Applied unchanged to main |
| quinn cwnd | per-leg `qcwnd=` bytes / wire bytes per packet | quinn's congestion window (`quinn_path_stats`) |
| β, hand_bind | `[HOFF] p<i>[… beta= hand_bind=]`, `hoff.rs:449` | **gate on:** the gate's own row (`take_row`). **Gate off (R4, Z):** the `None =>` branch (`hoff.rs:434`, τ_o tagged `assumed`), a shadow model: what β would be, and the share of turns with B above it. It is not a gate binding, and it is reported only as shadow (`c8arms-k.out`) |
| slow-leg share | four readings | source placements `[C8CONV-S] p<i>:sp=` (`diag.rs:1052`, `c8c_src_placed`: the first placement of each source symbol); hand-offs (Δhand); quinn transmits (Δtx); wire (`[TRUTH] egress_dgrams`, the harness's netem count). The hand-off and later readings include resends and repair |
| goodput | driver summary `mean_mbps` | the scorer's goodput |
| in-order delay | client `cum=` src / ack | `tools/l1/threadp1_parse.py:143–186`, re-implemented. It reproduces the ledger's `P69ROW inorder_mean` on all 36 rows that carry it (gap ≤ 7e-16) |
| floors | 12.7 / 42.5 ms | the measured wire RTT on the stored W 32 rows (`store-coupling.md` §2.1, G32: leg 0 at 0.17 of its link, leg 1 near idle). The netem mean loop is 10 / 40 ms and its top 16 / 50 ms. Every "queue" below is wire RTT − floor; a 2–3 ms error in the floor moves it by that much |

Per row, a tick field is the median over the late window (5 s ≤ t ≤ last tick − 2 s, 150–193 ticks per row). The table gives the median over rows and the row range [min, max].

### 1.2 Bulk (G1, n = 12 + 12; stage K, n = 6 + 6 + 6)

| | main (G1 BASE) | main (K B) | R4 (K) | G (K) | G (G1 CAND) |
|---|---|---|---|---|---|
| goodput Mbit/s | 99.7 [95.5, 102.5] | 96.9 [95.4, 98.6] | 95.7 [94.4, 97.7] | 107.7 [107.5, 107.9] | 107.8 [107.4, 108.0] |
| in-order delay ms | 4 410 [3 101, 5 074] | 4 790 [4 175, 5 189] | 6 426 [6 104, 6 719] | 132 [116, 145] | 118 [109, 125] |
| slow share: source / hand-off / wire | 0.150 / 0.164 / 0.175 | 0.150 / 0.166 / 0.177 | 0.152 / 0.169 / 0.171 | 0.167 / 0.170 / 0.170 | 0.168 / 0.170 / 0.170 |
| link utilisation leg 0 / 1 (WHOLE row, start-up and tail included; rates below are late-window) | 0.92 / 0.89 | 0.90 / 0.88 | 0.88 / 0.88 | 0.99 / 0.99 | 0.99 / 0.99 |
| rate x, dgr/s, leg 0 / 1 | 9 457 / 1 859 | 9 159 / 1 823 | 9 004 / 1 850 | 9 796 / 2 008 | 9 806 / 2 008 |
| **fast-leg wire queue** ms (wpl − 12.7) | 108 [73, 198] | 91 [66, 140] | 12.0 [10.2, 14.2] | 12.5 [10.1, 15.9] | 12.2 [9.7, 13.3] |
| slow-leg wire queue ms (wpl − 42.5) | 222 [139, 318] | 191 [145, 230] | 47 [42, 51] | 50 [48, 52] | 47 [40, 50] |
| sender wait ms, leg 0 / 1 (echo − wpl) | 75 / 10 | 83 / 11 | 92 / 160 | 9.3 / 9.5 | 7.8 / 8.6 |
| B/x ms, leg 0 / 1 | 77 / 0.5 | 89 / 0.5 | 98 / 175 | 9.2 / 9.0 | 7.9 / 8.0 |
| **total wait** ms, leg 0 / 1 (echo − floor) | 183 / 244 | 172 / 206 | 105 / 201 | 22 / 60 | 20 / 56 |
| store occupancy / cap | 4 096 / 4 096 | 4 096 / 4 096 | 4 096 / 4 096 | 549 / 2 553 | 520 / 2 282 |
| late ticks at cap | 0.78 | 0.72 | 0.70 | 0.00 | 0.00 |
| in flight (x·wpl), leg 0 / 1 | 1 140 / 485 | 940 / 424 | 226 / 164 | 247 / 185 | 245 / 180 |
| quinn cwnd, dgr, leg 0 / 1 | 1 159 / 1 164 | 997 / 1 080 | 242 / 178 | 246 / 181 | 242 / 177 |
| quinn queue B, leg 0 / 1 | 730 [0, 1 149] / 1 | 804 [90, 1 397] / 1 | 885 / 318 | 90 / 18 | 78 / 16 |
| engine `infl` (E15), leg 0 / 1 | 468 / 134 | 390 / 75 | 183 / 12 | 55 / 24 | 41 / 23 |
| β (gate on), leg 0 / 1 | – | – | (shadow 80.5 / 15.7) | 101 / 19.0 | 83.5 / 16.8 |
| hand_bind, leg 0 / 1 | – | – | (shadow 1.00 / 1.00) | 0.71 / 0.84 | 0.72 / 0.85 |

Ranges for every cell are in `c8arms-g1.out` and `c8arms-k.out`. The fast-leg BDP is ≈ 9 800/s × 12.7 ms ≈ 124 datagrams; the slow leg's is ≈ 2 000/s × 42.5 ms ≈ 85.

**Plan 68r, gate on with quinn's BBR (QK8, n = 3, binary `42fc69b9`; caveated: an older binary in a different session, and QK8 r1 carries `STOP68 fs-over`, 2 first sends staged with B ≥ β)** (`c8arms-68r.out`):
- QK8: goodput 104.9, in-order delay 1 491 ms, wire queue 118 / 865 ms, sender wait 6.9 / 7.5 ms.
- GK8 (`bbr_rs` plus the gate, same session): 107.8, 123 ms, 13 / 46 ms, 7.8 / 8.4 ms.

### 1.3 Auto (stage A, n = 6 + 6 + 6; `c8arms-a.out`)

| | main (B) | Z (both arms off) | G |
|---|---|---|---|
| goodput Mbit/s | 88.6 [87.3, 89.3] | 87.6 [86.9, 88.2] | 107.0 [106.2, 107.7] |
| in-order delay ms | 1 560 [1 035, 2 639] | 1 374 [1 076, 1 652] | 124 [114, 141] |
| slow share: source / hand-off / wire | **0.037** / 0.164 / 0.177 | **0.039** / 0.166 / 0.180 | 0.166 / 0.170 / 0.170 |
| wire queue ms, leg 0 / 1 | 92 / 775 | 102 / 820 | 11.5 / 49 |
| sender wait ms, leg 0 / 1 | 292 / 45 | 297 / 28 | 10.1 / 10.8 |
| B/x ms, leg 0 / 1 (B from sp on full > 0 rows) | 290 / 32 | 302 / 15 | 9.4 / 9.4 |
| total wait ms, leg 0 / 1 | 388 / 915 | 396 / 903 | 21 / 61 |
| store at cap | 0.70 | 0.72 | 0.00 |

On main at Auto, source symbols go 96 % to the fast leg, and the slow leg's link is filled by repair. This is not the spill. The price's choice agrees with the total waits (388 against 915 ms), and both legs' queues are quinn's.

## 2. What the gate already does to the spill queue, and what a new law would have to add

**The spill queue** (`place-load-law.md` §0) is the standing queue placement's arrival-time price holds on the fast leg while the slow leg is under-fed, at a store that binds near the knee.

**Main as shipped (store cap 4 096):**
- The slow leg's sources are under-fed by about 10 %: source share 0.150 against a capacity share of 0.164–0.167. That continues the static map (0.128 at W 512, 0.136 at W 768). The wire share is 0.175–0.177, because resends fill the rest.
- **The gate closes that gap; `bbr_rs` alone does not.** Source share is 0.167–0.168 on G and 0.152 on R4, with non-overlapping ranges in both stages. This is the only in-session reading of the gate's effect on the split.
- The fast leg's queue (≈ 90–108 ms on the wire, plus 75–83 ms in quinn's buffer) belongs to quinn's BBR window. That window sits at 8–9× the BDP while the store is pinned.
- No placement law can remove a queue that the controller's window admits. The store law and the hole backlog own the 4.4–4.8 s delay (`rec-defect-full-store-holes`: in the simulator, a fixed cap of 700 cut D to 0.16 s).

**Main at a static store near the knee** (the VM map, `store-coupling.md` §2.1, quinn's BBR):
- The spill is real here: share 0.077 at W 320 (ŵ₀ 24.7 ms), 0.111 at W 384, 0.128 at W 512 (ŵ₀ 36.9 ms). W₉₅ = 334, W₉₈ = 414.
- This is the only VM regime in which a gate-off placement law has work. In the simulator (round 2, `sim-c8-honest-inputs/reg7.out`), main's W₉₅ is 324.8. The best tested laws reach 298.8 (MW) and 299.2 (FWX), −8 %. The split-only bound is 277.0 (−15 %), or 292.0 (−10 %) with round 2's residuals. Nothing reaches r ≥ 0.7, which needs W₉₅ ≤ 288.4 (`place-load-law.md` §3.3).

**The gate machine at saturation (store not binding):**
- The admission does the split. The slow leg's source share is 0.167–0.168 at 0.99 link use on both legs, where the price alone gives 0.007–0.009.
- The fast leg's remaining wait is 12.2–12.5 ms on the wire plus 7.8–9.3 ms in quinn's buffer, about 22 ms in all.
  - The wire part is `bbr_rs`'s window: quinn cwnd 242–246 against a BDP of ≈ 124. That is the b̂·m̂ + A that `sender-queue-law.md` §1.3 and paper §8.4 give the controller, a δ-side quantity.
  - The buffer part is the gate's reserve: B ≈ β, by its law (`sender-queue-law.md` §2.3).
- G holds 520–549 store symbols, never at its cap. Its slow leg's loop is 102 ms (`bbr_rs`'s window: 181 datagrams against a BDP of ≈ 85). No main row at matching goodput and store exists to compare it with.

**The gate machine at a static store: NOT MEASURED.**
- No gate-on row ever ran with `RWM_STORE` set (§1 list; `docs/l1-raw` holds none).
- By its mechanism the gate closes on a leg only when B_i ≥ β_i. While the store, not the window, limits the sender, the fast leg can take every symbol until its window (≈ 246) plus β (≈ 84–101) are full. Over that range the gate stays open, and the split is the softmax's, exactly as on main.
- So below W ≈ 330–350 the gate machine should spill as main does (with `bbr_rs`'s window in place of quinn's). Above it the admission forces the excess onto the slow leg.
- This is a reading of the mechanism and is **unmeasured**. It puts the gate's change in behaviour right at main's W₉₅ (334), so the gate machine's W₉₅ could land on either side of main's.

**What a new placement law would have to add:**

| machine, regime | measured? | what placement's law must add |
|---|---|---|
| main, default store | yes (n = 18 Bulk, 6 Auto) | about 10 % more source share to the slow leg (0.150 → 0.164–0.167). The queue and the delay belong to the controller and the store |
| main, static store W ≈ 300–512 | yes (VM map; simulator rounds 1–2) | feed the slow leg before the fast leg's link queue grows. Needs the link-queue price Q (unobservable floor ŵ⁰, gain × lag bound). Simulator: main 324.8, best law −8 %, split bound −10 to −15 % |
| gate machine, saturation | yes (n = 18 Bulk + 6 Auto) | nothing: the admission splits, and the price is inert (§3.1) |
| gate machine, W below ≈ cwnd₀ + β₀ | **no** | the same job as main's static-store row, with B/x̂ in the price |
| gate machine, headroom, Realtime, low rate at c8 | **no** (plan 69's L and P ran on c2) | open |

## 3. Findings

### 3.1 Placement's price is inert on the gate machine at c8 saturation (rule 18; ledger verdict owed)

- On every G row (n = 24 Bulk + Auto) the gate is closed on 0.70–0.73 of fast-leg turns and 0.83–0.85 of slow-leg turns.
- The slow leg's source share is 0.160–0.172. The price predicts 0.007–0.009 (`store-coupling.md` R1.4, review reading).
- The 0.007–0.009 is R1.4's review reading of `place_costs` on logged inputs. It is not reproduced here, and the verdict below should cite it as that reading, or recompute it.
- So placement's law decides almost nothing about the c8 split there. That is a law measured degenerate over its operating range: MEASUREMENT DISCIPLINE 18 requires a ledger verdict, not a footnote. **Proposed row:** K05, verdict `DEGENERATE(gate on, c8 saturation)`.
- Its consequence for the target: a law derived for the gate machine is scored where the gate is open, not at c8 saturation.

### 3.2 `pending-decisions.md` item 7 is stale

It still reads "Plan 69's outcome (pending)". §18 of `reg-handoff-gate.md` has it:
- G1 FAIL p = 0.0009, carried by CPU **and** c2 goodput (−0.52 %), so not a CPU-for-delay trade;
- Realtime G/B goodput 0.972.

The `bbr_rs`-alone guard (69c) also FAILed, through c8 in-order delay (`cc-vm-bbrrs-alone-guard`). Not edited here; for the coordinator.

### 3.3 The share in R1.4

R1.4's 0.164 is the slow leg's share on the gate rows (the brief's "fast-leg share" is a slip). Re-read here:

| reading | value |
|---|---|
| source placements | 0.167 [0.160, 0.170] |
| G1 source placements | 0.168 [0.164, 0.172] |
| hand-offs, quinn transmits and wire | 0.170 |

0.164 lies inside the source-placement range of both stages.

## 4. K05's recorded fix against the no-mode-switch rule

**What the record says.**

| site | text | form |
|---|---|---|
| `law-ledger.md` K05 verdict | "Fix direction: I_i/W_i → B_i/beta_i under the gate" | a substitution conditioned on the gate |
| `sender-queue-law.md` §2.7 | "Under the gate the substitution is I_i/W_i → B_i/β_i" | the same |
| `ledger-wave/K.md` §4 table | successor A (W3): (I/Ŵ)·s; successor B (gate): B/x. "The two successors conflict, and this doc does not pick" | two laws, one per machine |
| `ledger-wave/K.md` K05 item 4 | E_i = B_i/x̂_i + (½ + ε̂_i)·ŵ_i, with B_i·0 = 0 at idle | one formula; no gate read |

- **As recorded, the fix is a gate-selected input.** Built as written, placement would read I/W with the gate off and B/β with it on, so the law changes form when the arm flips.
  - `RWM_HOFF_GATE` is an arm, not a dial, so the invariant's text (hints, δ, ρ and bits derived from them) does not name it.
  - But it is the pattern CLAUDE.md calls the enemy: two behaviours selected by a bit instead of one formula. If the gate became the default, the off branch would stay as recorded debt.
  - β is the gate's own quantity. With the gate off it exists only as the DIAG shadow (§1.1).
- **What the engine does today.** `place_costs` reads no gate (`scheduler/place.rs:321`; E_i at `path.rs:443–444`). The gate acts only through the candidate set, `place_symbol_among` over the open legs (`place.rs:102–107`: "the same law on the restricted set … not a re-pricing").
  - So main has no gate-selected price today.
  - The recorded fix would add the first one.

**The one-formula form (proposed):**

```text
   E_i  =  B_i / x̂_i  +  Q_i  +  (½ + ε̂_i)·ŵ_i
   B_i  =  hand_i − tx_i        (quinn's queue, counted whenever the term is on, gate or not)
   x̂_i  =  Δtx_i / Δt           (quinn's transmit rate over the last 250 ms report tick; B_i = 0 ⇒ term 0 at idle)
   Q_i  =  the link-queue price  (OWED: place-load-law.md §9.3 step 3)
```

- **The stalled-leg limit:** with B_i > 0 and x̂_i = 0 (a leg that transmits nothing for a whole tick) the term is +∞, and the leg takes no symbol. That is the right price for a dead leg, but it is a pole. A build states it, or bounds x̂ below by one datagram per tick (B_i·tick at most), with a bind gauge.
- **Sentence:** the time a symbol handed to leg i now waits before it reaches the wire, plus the time it waits on the wire, plus half the loop. Every term is computed on both machines, and the gate flag is not read.
  - The gate bounds B_i ≤ β_i, so its term is ≤ L_i ≈ 8–11 ms. That changes the state, not the law.
  - With the gate off, the same term reads quinn's unbounded queue.
- **Provenance of B/x̂:** identity I2 (`sender-queue-law.md` §2.1). On the stored c8 rows, B/x against echo − wire per arm and leg (§1.2–1.3):
  - G 9.2 / 9.0 against 9.3 / 9.5 ms;
  - R4 98 / 175 against 92 / 160;
  - main leg 0: 77–89 against 75–83 at Bulk, and 290 against 292 at Auto (B from sp).
  - **One exception:** main's slow leg reads B/x 0.5 ms against a 10–11 ms gap. B ≈ 1 there, and the queue sits on the link (191–222 ms), which ŵ prices. This is K05's own recorded exception (stale echo on an under-filled leg). It is why Q_i is needed on the gate-off machine and not on the gate machine.
- **What the form owes:**
  - K11: B on the default path (today the `dgq` audit counts hand and tx only under `RWM_DIAG`, `quic.rs:345` at `0522c480`; the gate keeps its own count when it is on).
  - Q_i's derivation, with the floor ŵ⁰ unobservable and gain × lag bounded (`place-load-law.md` §1.3, §8.3).
  - The (I/W)·s term retires on both machines at once. On the gate-off machine at a static store, dropping it with Q = 0 is the "load term 0" limit, which the simulator scores worse than main (W₉₅ 351.7, `place-load-law.md` §4.1). So the form does not ship on main without Q, or without a guard that shows it costs nothing.
- **Tests it carries:**
  - Bit-identity of E_i with the gate on and off at equal (B, x̂, ŵ, ε̂), with no gate argument in the signature.
  - K.md's absolute anchor: 1 800 staged at 9 600/s prices 187.5 ms ± 2 %.
  - N = 1 gives P = 1; N = 2 with equal states gives ½; idle (B = 0) gives a term of exactly 0.
  - The ±2 % δ continuity is unchanged, since the term takes no dial.

## 5. Verdict: the target machine

**Target the gate machine's form, written as one formula that is also defined on main (§4). Do not open a gate-off-only derivation of the link toll now.**

Reasons:
1. **Main as shipped has a small share defect at c8, and it is not what costs main.** The slow leg's sources are about 10 % short (0.150 against 0.164–0.167). The 4.4–4.8 s delay and the 0.88–0.92 link use belong to the store and quinn's window (§2). The large-deficit regime exists only at a static cap ≲ 512, which no shipped or derived store law sets yet (`store-fix-holding-time` is still deriving its c8 term). The one formula's B/x̂ term acts on main's 10 % too, because main's fast leg carries 77–89 ms of B/x.
2. **The gate-off toll's best case is small and uncertified.** In the simulator the best tested law gives −8 % of main's W₉₅ (324.8) and the split bound −10 to −15 %; r ≥ 0.7 is not reached. The floor is unobservable, and the toll failed its gain × lag limit (`place-load-law.md` §3.3, §8.3).
3. **On the gate machine the admission already does what the toll was for, at saturation.** The fast leg's residual is the controller's window and the gate's β, both priced elsewhere (δ, `sender-queue-law.md` §2.3).
4. **The engineering direction converges on the gate** (Fable's note; the default-off merge). **The owner has not decided:** the default is the owner's (`reg-handoff-gate.md` §5, §17.1), and both scored guards FAILed (G1; 69c G3). The owner's "i want bbr fixed" (pending item 5) was about building F1, not a lean toward the gate. One formula keeps main and the gate machine on one law, so the owner's call, either way, changes no placement code.
5. **The gate machine's open regime is the same problem as main's** (W below ≈ cwnd₀ + β₀, §2). So the Q_i derivation, when it comes, serves both machines and is scored on the gate-open regime.

**What the owner has decided, and what can ship without the owner:**

| item | status | owner needed? |
|---|---|---|
| gate code on main, default off | done, `e0cc044e` | no |
| gate default on | G1 FAIL (CPU and c2 goodput, RT −2.8 %); pending items 5, 7, 13; §8.4 amendment before any default change | **yes** |
| `bbr_rs` default | 69c G3 FAIL (c8 delay); `cc-user-bbrrs-promotion` | **yes** |
| §3.1 ledger verdict (K05 degenerate under the gate) | a doc row | no |
| one-formula K05 term behind a default-off arm (B counted on the arm's path): paper sentence and derivation first (FORMULA-FIRST), off-arm trace identity and binid identity, then its own guard with off-Bulk stages (`meas-guard-bulk-blind`) | engine change, default off | no (the G2 pattern) |
| host-simulator screen of the gate machine at static stores (`sim_full_store` with `RWM_QUIC_CC=bbr_rs RWM_HOFF_GATE=1 RWM_STORE` ∈ {256, 320, 384, 512}, against main) | host cargo, no engine change | no |
| any default change to placement on main | a scored guard with off-Bulk stages | no, unless it rides on the gate default |

**Next, in order:**
1. The §3.1 ledger verdict.
2. The simulator screen of the gate machine's static-store map. It decides whether the gate machine has a residual spill below cwnd₀ + β₀, and where its W₉₅ falls against main's 334. Use the void rule of `place-load-law.md` §5.3, and 6 s rows or longer, never 4 s.
3. Only if that screen shows a spill on the gate machine: derive Q_i (`place-load-law.md` §9.3 step 3), scored in the gate-open regime.

## 6. Files (`docs/derivations/place-target-machine/`)

| script | input | output |
|---|---|---|
| `c8arms.py` | a plan-69 or 68r stage dir with `ld.log`, and a directory holding its extracted `diag-ld/` | `c8arms-g1.out`, `c8arms-k.out`, `c8arms-a.out`, `c8arms-68r.out` |

Reproduce from the repository root. Each tarball goes into its own empty directory outside the tree, then:

```sh
R=$(pwd); X=<an empty scratch dir>; for s in 69a/g1 69b/k 69b/a; do d=$X/$(echo $s | tr / _); mkdir -p $d && (cd $d && tar xzf $R/docs/l1-raw/hoff69/$s/diag-ld.tgz); done
python -I docs/derivations/place-target-machine/c8arms.py docs/l1-raw/hoff69/69a/g1 $X/69a_g1 "69a_G1_(Bulk,_scored)"
python -I docs/derivations/place-target-machine/c8arms.py docs/l1-raw/hoff69/69b/k  $X/69b_k  "69b_K_(Bulk)"
python -I docs/derivations/place-target-machine/c8arms.py docs/l1-raw/hoff69/69b/a  $X/69b_a  "69b_A_(Auto)"
python -I docs/derivations/place-target-machine/c8arms.py docs/l1-raw/hoff68r/rep68r docs/l1-raw/hoff68r/rep68r "68r_K8_(Bulk,_plan_68r_binary_42fc69b9)"
```

(`hoff68r/rep68r/diag-ld/` is committed unpacked.) The `.out` files were produced this way, with `PYTHONIOENCODING=utf-8`.
