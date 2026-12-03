# copa-cwnd-maxclamp: Copa's window ceiling MAX_CWND = 10 000 (defect verdict; 2026-12-03)

Node `cc-defect-copa-cwnd-maxclamp`, ledger K01. Host only: stored VM rows under `docs/l1-raw`, no VM time,
no engine change. Scripts and outputs are in `copa-cwnd-maxclamp/` (§8). Revised 2026-12-03 after review of
`865adbb9`: onset, exits from the ceiling, the floor's bind and the counterfactual's margin are read per tick
(`dynamics.py`), and the statements they correct are rewritten in place.

Every number carries a tag:
- **[rows]:** read from stored rows by a script here;
- **[code]:** read from the source at main `2d26c219` (unchanged from `07ae2995` in every file cited except
  `emit_source.rs`, whose line refs here are `2d26c219`'s);
- **[inferred]:** a step of reasoning that no row or code line shows directly.

## 0. Result

1. **The clamp and its provenance.** `PathState::clamp_cwnd_with_anchor` (`scheduler/path.rs:1092`) sets
   `W = max( clamp(c, 8, 10 000), min(round(0.85·max_bw·min_rtt), 10 000) )` after every Copa update [code].
   10 000 has **no provenance**: it came in with the first AIMD controller (`8857788d`, 2026-03-12, commit
   message "Bounds: MIN_CWND=2, MAX_CWND=10000"), whose ADR-0009 (`dc672631:docs/adr/0009-no-congestion-control.md`,
   deleted in `94bf58dd`) names a minimum and no maximum. The BBR-style controller of `cbbbfdbd` and then
   Copa-lite (`4985ddca`) replaced that controller and kept the constant. The paper never names it: §5.7's symbol table
   says W_i "cannot bind" at its floor and is silent on the ceiling, and §11.2's register lists Copa's other
   constants but not this one [code].
2. **Bind fraction on main** (share of client `[DIAG]` ticks with `scw=` = 10 000; LATE = t ≥ 15 s; median
   [min, max] over rows) [rows]:
   - **c8 Bulk, leg 0:** 0.86 [0.39, 0.98] LATE, 46 of 48 rows ≥ 0.5; 0.65 over the whole run (t ≥ 2 s),
     44 of 48 rows ≥ 0.5. **Leg 1: 0.00 on 48 of 48.**
   - **c8 Auto:** leg 0 1.00 [0.82, 1.00], leg 1 0.82 [0.51, 1.00] LATE, 18 of 18 rows; whole run 18 of 18 and
     16 of 18 rows ≥ 0.5.
   - **c2 Bulk** 0.86 [0.72, 0.86] (42 rows), **c2 Auto** 0.89 [0.82, 1.00] (18 rows) LATE; whole run 42 of 42
     and 18 of 18 rows ≥ 0.5; at t ≥ 30 s both read 1.00.
   - **Not at the ceiling:** the short c2 Realtime rows (100 MB rows ending at 11.5 s, no LATE tick; 0.00
     [0.00, 0.17] over the run, 36 rows). They end about when the onset (item 3) begins: 10 of 36 reach the
     ceiling in their last second, so they do not show the long-row regime. c1s and c1d (0.00, max 0.36; 96 rows):
     72 of the 96 rows are 4 s long and cannot show the onset either; the 24 long ones stay below 0.5.
   - Above the ledger's 0.5 threshold at c2 and c8 Bulk and Auto: **K01 is `PINNED(c2, c8)`**. The scope strings
     also cover the c2 R and c8 R seats of the pinned-law check. Those rest on its s51b seat readings (0.759 and
     0.787, a sum over legs), not on rows here. No c8 Realtime row has `scw=`.
   - **Before `scw=`** (3 005 older client logs, arms pooled, `legacy.out`): single-leg c2 rows pin in bbr48b,
     hoff68, s51b, s54, s64 and vmb1 (session medians 0.62–1.00). That includes s51b's long c2 Realtime rows,
     0.75, so Realtime pins when the rows are long and loaded. The older eras (thread-\*, place\*, disp\*,
     loop-diag, store-law-n1) read 0.00. s56–s63 mix pinned and unpinned arms. Two-leg rows give only the sum,
     which bounds a leg's share without measuring it, so c8 and c1d have no per-leg reading before `scw=` [rows].
3. **Onset: no main row is at the ceiling before 10.3 s** [rows, `dynamics.out` A]. First tick at MAX_CWND,
   median [min, max]: c2 Bulk 20.6 s [20.3, 25.8], c2 Auto 20.5 s, c8 Bulk leg 0 14.2 s [10.5, 34.1], c8 Auto
   12.3 s (leg 0) and 16.6 s (leg 1). min_rtt is honest for the first 10 s (about 11 ms on leg 0, 39–41 ms on c8
   leg 1); after 21 s it reads 191 ms (c2 Bulk) and 118 ms (c8 Bulk leg 0). E03 records the step at 10.3 s
   (the first expiry of the 10 s min window). A second step near 20.3 s at c2 (the next expiry) is the reviewer's
   reading, consistent with the first-MAX times here [inferred]. So c2 Bulk's 0.86 is (53.2 − 20.6)/(53.2 − 15):
   zero before the onset and 1.00 after it, on 42 of 42 rows.
4. **Why it binds: the anchor, through both of its inputs.** Every entry into the clamp on a main c2 or c8 row
   (221 of 221) has the anchor bdp = max_bw·min_rtt itself above 10 000, and 156 of them (0.71) the floor
   0.85·bdp [rows].
   At c8 Bulk leg 0 the floor asks for 12.9 k (row median) against a pipe of about 100 symbols: max_bw reads
   12.9× the link (E04) and min_rtt 113 ms on a 10 ms leg (E03). With either input set to nominal, no LATE tick on
   a main c2 or c8 row reaches 10 000 (0 of 28 390 leg-ticks), but the margin is 1.3×, not more: with min_rtt
   nominal the floor reaches 7.5 k (c8 Auto leg 0), 6.4 k (leg 1), 5.5 k (c2 Auto) and 4.9 k (c8 Bulk leg 0);
   with max_bw nominal it stays ≤ 3.4 k [inferred: nominal inputs, per tick, `dynamics.out` E]. At c1s, max_bw
   nominal does not suffice: min_rtt reaches 120 ms there and 679 of 3 802 LATE ticks would reach 10 000. The
   arms agree: the hand-off gate arms keep min_rtt at 15–18 ms with max_bw still 6–8× and never bind. `bbr_rs`
   alone keeps the wire at 25 ms but leaves min_rtt at 75 ms (c8) and 190 ms (c2), and it binds as main does [rows].
5. **The floor sets the window too, and Copa's own update law is largely inert** [rows, `dynamics.out` D]. Share
   of ticks (t ≥ 2 s, anchor established) where W is the floor round(0.85·bdp) below the ceiling, a lower bound
   (|W − floor| ≤ 1):

   | cell / leg | at the floor | at the ceiling | neither (update law) |
   |---|---|---|---|
   | c2 Bulk | 0.36 | 0.64 | 0.01 |
   | c2 Auto | 0.30 | 0.70 | 0.00 |
   | c2 Realtime | 0.97 | 0.00 | 0.00 |
   | c8 Bulk leg 0 | 0.26 | 0.65 | 0.08 |
   | c8 Bulk leg 1 | 0.27 | 0.00 | 0.73 |
   | c8 Auto leg 0 / 1 | 0.20 / 0.28 | 0.80 / 0.62 | 0.00 / 0.04 |
   | c1d leg 0 / 1 | 0.53 / 0.55 | 0.00 | 0.47 / 0.45 |
   | c1s | 0.46 | 0.00 | 0.54 |

   (medians over rows; columns need not add.) On main c2 and on c8 leg 0, W = min(0.85·bdp, 10⁴) (floor or
   ceiling) on 0.92–1.00 of ticks, and Copa's update law sets W above the floor on 0.00–0.08 of them: the anchor,
   not Copa's delay law, sets the window there. The floor is a law of bdp, not a constant, so this is a finding
   about the update law, not a PINNED tag.
6. **The clamp is not the defect to fix.** Unclamped, the floor would put leg 0's window at 12–54 k, larger
   still. The ceiling only hides how far the anchor is off; its readers read the constant either way [inferred].
7. **What each reader becomes with W := 10 000** (§4). Placement's load term (K05) keeps varying with I and s
   but loses leg 0's normaliser: leg 0's queue term is I₀·s₀/10⁴, 5.7 ms or 0.09 of E₀ at c8 Bulk, while leg 1's
   term divides by its live 1.1–3.7 k window. The `active_paths` / `available()` filter and the in-flight leak
   guard become constant on a pinned tick (no bind tick has I ≥ W, 0 of all), and so does every other
   `available() > 0` check on a pinned leg, none of them on main's Bulk path. Off the ceiling the window does gate
   now and then: I ≥ W on 0.01 [0.00, 0.06] of c8 Bulk leg-0 ticks (32 of 48 rows) and 0.03 of c8 Auto leg 0;
   never on c2. The store law's Copa branch, the Copa pacer, the
   late brake and the pass-through window would read N·10⁴ or 10⁴, but none runs on main (gates echo and
   `ANCHOR sent=0` on every main row). The default store law F01 reads the anchor, not the window.
8. **Relation to quinn's over-read (K14): different mechanism, same family, one coupling.** Copa's max_bw is
   an ack-interval rate over our own acks with a 1 ms floor on the interval. A sample of 134 k sym/s therefore
   needs ≥ 134 received symbols reported within one ≥ 1 ms interval. One packet over a poll gap cannot produce
   it (≤ 1 000 sym/s through that floor) [code, rows]. Both are ack-interval samplers on bunched acks [inferred;
   E04's c8 case stays unconfirmed]. K14 reaches the clamp through min_rtt instead. On main's c8 leg 0, min_rtt
   is 113 ms; with `bbr_rs` alone (no wire queue) it is 75 ms. So about a third of the min_rtt factor is the
   wire queue K14 builds [inferred from the arm difference]. Per row, min_rtt / wire srtt is 0.89 [0.23, 1.95]
   [rows]. K14 is not needed for the bind: c2, and `bbr_rs`, bind without it. E03 has one untested candidate
   left, `bbr_rs`'s m̂; quinn's `rtt.min()` was struck by K16 (`quinn-rttmin`).

## 1. The clamp in code

Writer: every ack batch on the WindowAck arm (`control_msg.rs:572`) calls `PathState::on_ack`
(`path.rs:484`), which feeds `Copa::record_delivery` and then `on_delivery_signal`. That runs Copa's update and
then `clamp_cwnd_with_anchor` (`path.rs:514`; the loss arm at `:593` does the same) [code].

```
c'  =  Copa update of c (×0.92 above target ; ×1.5+1 ramp ; + max(0.25·(bdp − c), 2) )   copa.rs:1263 update_cwnd
W   =  clamp(c', MIN_CWND = 8, MAX_CWND = 10 000)                                          path.rs:1093
W   =  max( W , min( round(0.85 · bdp), MAX_CWND ) )         if the anchor is established  path.rs:1094-1095
bdp =  max_bw · min_rtt                       (≥ 8 delivery samples, a min_rtt sample)     copa.rs:1458
```

| symbol | provenance |
|---|---|
| MAX_CWND = 10 000 | **none.** `path.rs:116`, doc comment "Maximum congestion window." Added in `8857788d` (2026-03-12) for the AIMD controller of ADR-0009, which lists "Minimum cwnd: never go below 2 symbols" and no maximum. Not in the paper (no "10 000" in `fec-arq-model.md`), not in §11.2's register. UNDERIVED |
| MIN_CWND = 8 | doc comment: a usable trickle that keeps RTT samples flowing. Declared, not swept (out of scope here) |
| 0.85 | §11.2 register: "set by one measurement" (K01's existing UNDERIVED) |
| max_bw | E04: windowed max of ack-interval rates, 10 s window |
| min_rtt | E03: 10 s min of the app-echo RTT |

The doc comment of `clamp_cwnd_with_anchor` states the ceiling's purpose: "so an over-read BtlBw cannot
exceed the hard ceiling". It was put there to absorb an over-read. It does absorb it, so the window reads
the constant [code].

## 2. Bind fractions

`scan.py` reads every client log with `scw=` (the per-path scheduler cwnd, `[DIAG]`, since `c207e000`) in
`docs/l1-raw`: 626 rows from 69a, 69b, 69c1, 69c2, 70a and vmb1, in memory. `aggregate.py` groups them.
Main = `arm_env ''` on the BASE binary `dd0655d1` (main `3906ac6f`; vmb1's `bin-S2` has the same sha), or 70a's
P2048, as in `quinn-vm-overread.md` §1. The clamp code is unchanged from `3906ac6f` to `07ae2995` (the only
diff in `path.rs` is a test-seam line) [code].

Main rows, pooled (`bind.out`, last two blocks) [rows]:

| cell | hint | leg | rows | LATE bind, median [min, max] | rows ≥ 0.5 | whole run (t ≥ 2 s) | max_bw / link | bdp (LATE) | min_rtt | wire srtt |
|---|---|---|---|---|---|---|---|---|---|---|
| c8 | Bulk | 0 | 48 | **0.86** [0.39, 0.98] | 46 | 0.65 [0.28, 0.76] | 12.9 | 16.2 k | 113 ms | 115 ms |
| c8 | Bulk | 1 | 48 | 0.00 [0.00, 0.00] | 0 | 0.00 | 13.4 | 1.1 k | 40 ms | 215 ms |
| c8 | Auto | 0 | 18 | **1.00** [0.82, 1.00] | 18 | 0.80 | 21.0 | 51 k | 290 ms | 132 ms |
| c8 | Auto | 1 | 18 | **0.82** [0.51, 1.00] | 18 | 0.62 | 13.9 | 18.6 k | 669 ms | 916 ms |
| c2 | Bulk | 0 | 42 | **0.86** [0.72, 0.86] | 42 | 0.64 | 7.3 | 13.4 k | 190 ms | 122 ms |
| c2 | Auto | 0 | 18 | **0.89** [0.82, 1.00] | 18 | 0.70 | 7.1 | 15.1 k | 208 ms | 153 ms |
| c2 | Realtime | 0 | 36 | no LATE tick (100 MB rows) | – | 0.00 [0.00, 0.17] | 17.3 | 1.7 k | 10 ms | 92 ms |
| c1s | Bulk | 0 | 48 (12 with LATE ticks) | 0.00 [0.00, 0.26] | 0 | 0.00 | 9.1 | 3.3 k | 3 ms | 3 ms |
| c1d | Bulk | 0 / 1 | 48 (13 with LATE ticks) | 0.00 [0.00, 0.36] / 0.00 | 0 | 0.00 | 5.8 / 5.6 | 2.0 / 1.8 k | 3 ms | 3 ms |

- **Per stage**, c8 Bulk leg 0 LATE: 69c1 g3 0.90, 70a P2048 0.89, 69a g1 0.86, 69a g2 0.84, 69b k 0.83. Whole run:
  69c1 g3 0.65 [0.33, 0.74], the plan-70 prescore's 0.52–0.65 [rows].
- **The identity seat** (Z, Zon, 69a g2's CAND: main's machine in the candidate's build) reads the same:
  c8 Bulk leg 0 0.77, c8 Auto 1.00 / 0.83, c2 Bulk 0.86, c2 Auto 0.89 LATE [rows].
- **Exits** (`dynamics.out` B) [rows]. At c2 Bulk the pin holds: 42 of 42 rows never leave the ceiling after
  their first entry. At c8 Bulk leg 0 it does not: 46 of 48 rows leave it, 33 of them more than 3 s before the
  row ends. An exit is one ×0.92 step (about 9 200) or a drop to the floor; the window an exit lands on is
  9 208 (median), lowest 7 174. The share at the ceiling after the first entry is 0.90 [0.57, 1.00], and 0.85
  [0.36, 1.00] at t ≥ 30 s. Later in a row the window can fall further, to 1 013 at the lowest; W < 7 000 on
  0.00 [0.00, 0.29] of post-entry ticks (18 rows). c8 Auto: 2 of 18 rows leave on leg 0, 10 of 18 on leg 1.
- Link rate in symbols/s is the netem rate / (8 · 1 200 B), 10 417 for 100 Mbit. E04's 13–16× used about 9.8 k/s
  and so reads about 6 % higher.

## 3. Why it binds

**Entries.** On main c2 and c8 rows, 221 ticks enter the ceiling from below. On all 221 the anchor bdp is
≥ 10 000, so the pull's target lies above the ceiling. On 156 of them (0.71) the floor 0.85·bdp alone is
≥ 10 000 [rows]. (c1s: 29 transient entries, 27 with bdp ≥ 10 000; c1d: 2.) On the bind ticks as a whole the floor
is ≥ 10 000 on 0.82–1.00 (`fbind`). The rest cannot be attributed at tick resolution: the window updates once per
SRTT, so a tick can show a value set at an earlier update.

**Counterfactual** (`bind.out`, last block; medians of the main rows; honest btlbw = link rate, honest min_rtt =
nominal netem 2D) [inferred: nominal inputs, not a measured honest anchor]:

| cell, hint, leg | 0.85·bdp as read | max_bw honest | min_rtt honest | both honest |
|---|---|---|---|---|
| c8 Bulk 0 | 12 883 | 1 000 | 1 141 | 89 |
| c8 Auto 0 | 53 881 | 2 566 | 1 859 | 89 |
| c8 Auto 1 | 16 408 | 1 185 | 981 | 71 |
| c2 Bulk 0 | 12 295 | 1 684 | 646 | 89 |
| c2 Auto 0 | 13 015 | 1 846 | 624 | 89 |

The table is a median of row medians. Per LATE tick the margin is smaller (§0 item 4): with min_rtt nominal the
floor reaches 7.5 k, with max_bw nominal 3.4 k, and no c2 or c8 tick reaches 10 000 either way, so on these cells
the ceiling binds only through the product. This holds for the anchor route on 50 s rows. On main the window
gates almost nothing (I ≥ W on at most 0.06 of a row's ticks, §4 item 2), so whether Copa's +2 probe would walk an
honest-anchored window up to the ceiling on longer runs is untested.
The node's "btlbw is 13–16× the link" is half the cause: c8 leg 1 has the same 13× max_bw and an honest 40 ms
min_rtt (the leg's 2D), and never binds at Bulk.

**The arms as a check** (`bind.out`, "other" rows) [rows]:
- **Gate arms G** (`bbr_rs` + `RWM_HOFF_GATE=1`): min_rtt 15–18 ms (leg 0) with max_bw 6–8×, bdp 1.0–1.6 k:
  **bind 0.00** at every cell.
- **`bbr_rs` alone (R4, RP\*, 69c1 CAND):** leg 0's wire srtt 24–26 ms (no wire queue), but min_rtt 62–78 ms at
  c8 and 184–190 ms at c2. Bind 0.47–0.56 (c8 whole run), 0.64 (c2). min_rtt carries the sender's standing queue
  wherever it sits. Under stock BBR that is quinn's wire queue on c8 leg 0. Under `bbr_rs` it is the store and send
  buffer (E03; at c2 the store's standing queue, F01) [inferred from E01's dwell reading].

## 4. The readers, with W := 10 000

Every reader of the scheduler's Copa window, in code (`.cwnd`, `available()`, `spare_capacity()`,
`active_paths()`) [code]. The execution witness per row is `witness` in `rows.tsv`: on every main row
`RWM_CC_PACE=0`, `RWM_LATE_BRAKE=0`, `RWM_COPA_FEED=0`, `quic_cc` unset and the Copa-feed counter `ANCHOR sent=0`
[rows].

1. **Placement's load term** (K05; `path.rs:441`, through `place.rs` `place_e`), runs on every row:
   ```
   E_i  = (I_i / W_i)·s_i + (½ + ε_i)·ŵ_i
   E_0  = (I_0 / 10 000)·s_0 + (½ + ε_0)·ŵ_0          on a pinned leg
   ```
   **It does not become a constant.** I and s still move it. It loses its per-leg normaliser: at c8 Bulk leg 0's
   queue term divides by the constant 10⁴, while leg 1's divides by its live window, 1.1–3.7 k (LATE medians per
   row) [rows]. On leg-0 bind ticks the queue term is 5.7 ms, 0.09 of E₀ (c8 Bulk); 0.7 ms, 0.01 (c2 Bulk);
   60 ms, 0.46 (c8 Auto, where I is large) [rows; s read as `rtt=`, which equals Copa's srtt off the wire signal
   to rounding, E02]. So at Bulk the price is mostly its base (½ + ε)·ŵ. The queue term is small because 10 000
   is large, not because the leg is idle. Against an honest window (≈ λ·R, about 100–150 symbols on leg 0) the
   same I (150–700) would give I/W of about 1–7, a queue term of 1–7 × s [inferred].
2. **The saturation filter and spare** (K04; `path.rs:457` `available`, `:467` `spare_capacity`,
   `mod.rs:226` `active_paths`):
   ```
   active_0 ⇔ I_0 < 10 000 ;  spare_0 = (10 000 − I_0)/I_0
   ```
   **The filter becomes a constant (true) while the leg is pinned.** No bind tick on any row has I ≥ W, 0 of all
   [rows]. Off the ceiling it acts now and then: I ≥ W on 0.01 [0.00, 0.06] of c8 Bulk leg-0 ticks (32 of 48
   rows), 0.03 [0.01, 0.07] on c8 Auto leg 0, 0.11 [0.00, 0.64] on c1d, never on c2 (`dynamics.out` G). spare_0 is
   10⁴/I₀ − 1, about 13–65 at I₀ 150–700 (LATE medians per row). The repair cap `min(window_rate, spare)`
   (`emit_source.rs:626`, through `Scheduler::spare_capacity`, `mod.rs:632`) takes the minimum over legs, so at
   Bulk leg 1 sets it [inferred]. The other `available() > 0` checks are the best-path picks (`mod.rs:229-615`,
   the ρ < 1 seat, G01), Realtime's duplicate source send (S08, `redundant_source_path`) and the cross-path
   repair pick (`place.rs:152`, `RWM_XPATH_REPAIR`, opt-in). On a pinned leg each reads "has room", always;
   none is on main's Bulk path [code]. `active_paths()` is also read by `[DIAG]` (`diag.rs:553-561`), which is
   not display-only: under `RWM_DIAG=1` it calls `expire_in_flight()` on the active set only, so the filter picks
   which paths expire there. And by the store cap's `[SF]` gauge (`sender_phases.rs:173`, recorded, not an input:
   the cap sums over `live_paths()`) [code].
3. **The in-flight leak guard** (`net/tasks/report.rs:183`, `in_flight > cwnd` → decay by a quarter): never
   true on a pinned leg (sat = 0) [rows]. **A constant (off).**
4. **The store law's Copa branch** (F04's Copa-feed seat, `sender_phases.rs:96-132`):
   `cap = clamp(gain·Σ cwnd, floor, store_max)`, which with every leg pinned is gain·N·10⁴, a constant
   [code]. **Not on main:** it needs `RWM_COPA_FEED=1` or the pass-through CC. Both are off, and `ANCHOR sent=0` on
   every main row [rows]. The default store law (F01, `pooled_store_cap`) reads Σ max_bw·min_rtt, the anchor
   itself, not the window. It is not downstream of this clamp; it sits at its own clamp N·2048 because of the
   same product (F01, `PINNED(c2 at every δ)`).
5. **The Copa pacer** (`net/mod.rs:2767`, Σ cwnd_i/`p.srtt()`): with leg 0 pinned and its srtt about 0.2–0.25 s,
   10⁴/0.2 s ≈ 40–50 k sym/s from
   leg 0 alone, then clamped to `gen_rate·N` [code, inferred]. **Off on main** (`RWM_CC_PACE=0`).
6. **The late brake** (`net/mod.rs:2419`, per-path cap = cwnd): would never bind on a pinned leg (I ≪ 10⁴)
   [inferred]. **Off on main** (`RWM_LATE_BRAKE=0`).
7. **The pass-through substrate window** (`control_msg.rs:373`, `:668`, cwnd × bytes per symbol): would hand
   quinn 10⁴ symbols [code]. **Off on main** (`quic_cc` unset).
8. **Copa's own update** reads cwnd in `queue_above_target` only on the wire signal (`copa.rs:1229`, K03,
   opt-in). The monitor stats display it [code].
9. **Off or dead on main** [code]: the competitive-mode bound on 1/δ (`copa.rs:133`
   `COMPETE_INV_DELTA_MAX`, off) and the velocity cap δ·MAX_CWND (`copa.rs:1409`, off with it); the Copa-feed
   window push (`copa_feed.rs:134`, `RWM_COPA_FEED`, off); the path-recovery reset (`scheduler/mod.rs:407`,
   writes cwnd and ssthresh, reads neither); `ssthresh` (`path.rs:518`, `:595`, written, read by nothing that
   sends); `Scheduler::schedule` (`scheduler/mod.rs:274`, no caller).

**Readers on main that change:** K05 (normaliser lost, term small) and K04 / the leak guard (constant).
Nothing else that runs on main reads the window.

## 5. Relation to quinn's over-read (K14, `quinn-bhat.md`, `quinn-vm-overread.md`)

| | quinn b̂ (K14) | Copa max_bw (E04) |
|---|---|---|
| numerator | one packet's bytes (`on_ack` per packet) | the receiver's per-path received-count deltas (one per WindowAck, `control_msg.rs:531`, `:565`), summed since the last accepted sample (`record_delivery`, `copa.rs:746`); not a frontier or SACK advance |
| denominator | gap to the previous `on_ack`, a host poll gap, no floor | gap to the previous accepted sample, **≥ 1 ms** (shorter gaps add their count to the next sample) |
| clock and acks | quinn's endpoint-driver `now`; QUIC ACK frames | our control task's clock; app WindowAck datagrams |
| filter | raise-only max | 10 s windowed max |
| cap | s_max / Δ | (symbols acked within ≥ 1 ms) / 1 ms |
| measured | ≥ 2.1× link on c8 leg 0 | 12.9× (Bulk), 21× (Auto) on c8 leg 0 |

**One packet over a poll gap is excluded for Copa's sampler.** Through the 1 ms floor a single symbol gives at
most 1 000 sym/s. The median max_bw of 134 k sym/s on c8 Bulk leg 0 needs ≥ 134 symbols per sample, about 13 ms
of the link's deliveries acknowledged within about 1 ms [code, rows]. That is ack bunching, E04's §23 Q1
mechanism, confirmed at c1s and c2. At c8 it stays [inferred], as in E04: no `RWM_ACKDIAG` row here. The family
is shared: both samplers divide by an ack interval at the sender, so a host that delivers acks in bursts inflates
both [inferred].

**Where K14 does reach this clamp: min_rtt.** K14's window builds leg 0's wire queue (wire RTT₀ = qcwnd₀/C₀),
and the app-echo min_rtt carries it. The pooled medians match (min_rtt 113 ms, wire srtt 115 ms at c8 Bulk
LATE), but per row min_rtt / wire srtt is 0.89 [0.23, 1.95], so the two do not track row by row. The arm
difference gives K14's share instead: `bbr_rs` alone removes the wire queue (wire srtt 25 ms) and min_rtt
falls from 113 to 75 [50, 95] ms (37 rows). That is about a third of the min_rtt factor (11× → 7.5× over the
10 ms 2D) [rows; the share inferred from the arm difference, other changes of the arm included]. K14 is not
necessary for the bind: c2 binds with min_rtt 190 ms over a 122 ms wire srtt, and `bbr_rs` still binds through
the remaining dwell (§3) [rows]. The table behind these numbers is `bind.out`'s "Leg 0, LATE, per row" block.

**The bunching is in our ack path, not at a frontier.** The WindowAck count is the receiver's received-count
delta, so a large sample needs many WindowAcks (or one after a long gap) to reach the sender's control task
within about 1 ms. Where the bunching happens (receiver scheduling, the reverse leg, the sender's task) is not
shown here [inferred].

## 6. Verdict and ledger change

- **K01 gains `PINNED(c2, c8)`.** c8 adds to c2, measured per leg: leg 0 at Bulk, both legs at Auto. MD18:
  "this law operates as a constant" on c8 leg 0 and c2 at Bulk and Auto. The pinned-law checker's `OWED K01 c8_R`
  line goes, since the verdict now covers c8. Through `pinned_gauges.SCOPES` the tag covers the c2 R and c8 R seats.
  Those rest on the checker's s51b readings (0.759, 0.787; a sum over legs). The `scw=` rows have no c8 Realtime
  cell, and their c2 Realtime rows end at 11.5 s, at the onset (§2).
- **UNDERIVED, extended:** MAX_CWND = 10 000 has no provenance (§1).
- **Fix class: delete (the window's readers) and input (E03, E04), not the ceiling.** Lifting MAX_CWND would
  give a larger window (§0 item 6). `place-load-law.md` already drops W_i from placement. K04's fix is the gate
  predicate (its own verdict). With E03 or E04 nominal, no c2 or c8 LATE tick's floor reaches the ceiling, with a
  1.3× margin, on the anchor route of 50 s rows; at c1s max_bw alone does not suffice, and longer runs are untested
  (§3).
- **The floor's bind is a finding, not a tag.** On main c2 and c8 leg 0 the anchor sets W on 0.92–1.00 of ticks
  and Copa's update law on 0.00–0.08 (§0 item 5). The floor follows bdp, so it is not PINNED; it is recorded in
  K01's clamp field.
- **Gauge.** `scw=` per leg is the gauge, and `scan.py` computes the share; `dynamics.py` reads the floor's share
  from the same field (a lower bound). The checker's predicate
  `cwnd == 10000·np` (`pinned_gauges.py`) is a sum over legs. It reads c8 B and A as EX while leg 0 is pinned
  (s51b seats), because leg 1 never pins at Bulk. Not fixed here: the s51b archives predate `scw=`.

**Re-scoped results (rule 18: no mechanism verdict from an arm in which the law was pinned):**
- **`store-coupling.md` §2.2** ("the queue term as read is small but not zero"; the Σ cwnd lower-bound column).
  On pinned rows the term is small because W is the constant 10 000. That is a reading of the clamp, not of
  placement's load law.
- **K05's measured results on c8 and c2 main rows** price leg 0 with a fixed normaliser. That includes the
  placement-blind finding's BASE side (bursts priced by wire srtt, not by I/W).
- **`sim-c8-honest-inputs`'s window arms** run where the simulator's leg-0 window never pins (bind 0.00, §1.1
  there). The VM regime they would replace is the constant, so their results do not transfer to VM main as
  "replace a pinned W" without a VM row.
- **`reg-c8-store-place` (plan 70)** gauged the share (0.52–0.65) and is consistent with this.

## 7. Open

- The checker's sum predicate (§6). A per-leg predicate needs a seat archive with `scw=`.
- E04 at c8 (ack bunching) is still unconfirmed by an `RWM_ACKDIAG` row.
- The floor's bind is read only as a lower bound from the tick log (|W − floor| ≤ 1); no engine counter reports
  which term set W.
- Whether an honest anchor keeps W off the ceiling on runs longer than 50 s (§3).
- The onset's second step near 20.3 s at c2 is read from first-MAX times, not from a min_rtt expiry log.
- Pre-`scw=` sessions are read with arms pooled (`legacy.out`). Their main arms are not separated, and their
  two-leg cells (c8, c1d) are only bounded.

## 8. Files (`copa-cwnd-maxclamp/`)

| file | what |
|---|---|
| `scan.py` → `rows.tsv` | one line per row, window (ALL, LATE) and leg: bind share, floor share, entries, medians of scw, bdp, max_bw, in-flight, min_rtt, wire srtt, placement's queue term and share, the reader witnesses |
| `aggregate.py` → `bind.out` | per stage, cell, hint and arm; pooled by seat class; entries and witnesses; leg 0's min_rtt against wire srtt per row; the counterfactual |
| `scan.py --legacy` → `legacy.out` | client logs from before `scw=`: bind read from the summed `cwnd=` per session, cell and hint, arms pooled |
| `dynamics.py` → `dynamics.out` | main rows per tick: onset and min_rtt before and after it, exits from the ceiling, share at t ≥ 30 s, who sets W (ceiling, floor, update law), the counterfactual per tick, I/W, short rows |

Run with `python -I`, from outside `docs/l1-raw`; archives are read in memory:

1. `scan.py <repo>/docs/l1-raw > rows.tsv`
2. `aggregate.py rows.tsv > bind.out`
3. `scan.py <repo>/docs/l1-raw --legacy > legacy.out`
4. `dynamics.py <repo>/docs/l1-raw rows.tsv > dynamics.out`
