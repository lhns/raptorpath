# copa-cwnd-maxclamp: Copa's window ceiling MAX_CWND = 10 000 (defect verdict; 2026-12-03)

Node `cc-defect-copa-cwnd-maxclamp`, ledger K01. Host only: stored VM rows under `docs/l1-raw`, no VM time,
no engine change. Scripts and outputs are in `copa-cwnd-maxclamp/` (§8).

Every number carries a tag:
- **[rows]:** read from stored rows by a script here;
- **[code]:** read from the source at main `07ae2995`;
- **[inferred]:** a step of reasoning that no row or code line shows directly.

## 0. Result

1. **The clamp and its provenance.** `PathState::clamp_cwnd_with_anchor` (`scheduler/path.rs:1092`) sets
   `W = max( clamp(c, 8, 10 000), min(round(0.85·max_bw·min_rtt), 10 000) )` after every Copa update [code].
   10 000 has **no provenance**: it came in with the first AIMD controller (`8857788d`, 2026-03-12, commit
   message "Bounds: MIN_CWND=2, MAX_CWND=10000"), whose ADR-0009 names a minimum and no maximum. Copa-lite
   replaced that controller (`4985ddca`) and kept the constant. The paper never names it: §5.7's symbol table
   says W_i "cannot bind" at its floor and is silent on the ceiling, and §11.2's register lists Copa's other
   constants but not this one [code].
2. **Bind fraction on main** (share of client `[DIAG]` ticks with `scw=` = 10 000; LATE = t ≥ 15 s; median
   [min, max] over rows) [rows]:
   - **c8 Bulk, leg 0:** 0.86 [0.39, 0.98] LATE, 46 of 48 rows ≥ 0.5; 0.65 over the whole run (t ≥ 2 s).
     **Leg 1: 0.00 on 48 of 48.**
   - **c8 Auto:** leg 0 1.00 [0.82, 1.00], leg 1 0.82 [0.51, 1.00] LATE, 18 of 18 rows.
   - **c2 Bulk** 0.86 [0.72, 0.86] (42 rows), **c2 Auto** 0.89 [0.82, 1.00] (18 rows) LATE.
   - **Not pinned:** the short c2 Realtime rows (100 MB, no LATE tick; 0.00 [0.00, 0.17] over the run, 36 rows;
     their min_rtt is 10 ms, so the anchor stays at 1.7 k), c1s and c1d (0.00, max 0.36; 96 rows).
   - Above the ledger's 0.5 threshold at c2 and c8 Bulk and Auto: **K01 is `PINNED(c2, c8)`**. The scope strings
     also cover the c2 R and c8 R seats of the pinned-law check. Those rest on its s51b seat readings (0.759 and
     0.787, a sum over legs), not on rows here. No c8 Realtime row has `scw=`.
   - **Before `scw=`** (3 005 older client logs, arms pooled, `legacy.out`): single-leg c2 rows pin in bbr48b,
     hoff68, s51b, s54, s64 and vmb1 (session medians 0.62–1.00). That includes s51b's long c2 Realtime rows,
     0.75, so Realtime pins when the rows are long and loaded. The older eras (thread-\*, place\*, disp\*,
     loop-diag, store-law-n1) read 0.00. s56–s63 mix pinned and unpinned arms. Two-leg rows give only the sum,
     which bounds a leg's share without measuring it, so c8 and c1d have no per-leg reading before `scw=` [rows].
3. **Why it binds: the anchor, through both of its inputs.** Every entry into the clamp on a main c2 or c8 row
   (221 of 221) has the anchor bdp = max_bw·min_rtt itself above 10 000, and 156 of them (0.71) the floor
   0.85·bdp [rows].
   At c8 Bulk leg 0 the floor asks for 12.9 k against a pipe of about 100 symbols: max_bw reads 12.9× the link
   (E04) and min_rtt 113 ms on a 10 ms leg (E03). With either input honest the floor is 1.0–1.1 k and never
   reaches the ceiling, at any main cell [inferred: nominal inputs]. The arms agree: the hand-off gate arms keep
   min_rtt at 15–18 ms with max_bw still 6–8× and never bind. `bbr_rs` alone keeps the wire at 25 ms but leaves
   min_rtt at 75 ms (c8) and 190 ms (c2), and it binds as main does [rows].
4. **The clamp is not the defect to fix.** Unclamped, the floor would put leg 0's window at 12–54 k, larger
   still. The ceiling only hides how far the anchor is off; its readers read the constant either way [inferred].
5. **What each reader becomes with W := 10 000** (§4). Placement's load term (K05) keeps varying with I and s
   but loses leg 0's normaliser: leg 0's queue term is I₀·s₀/10⁴, 5.7 ms or 0.09 of E₀ at c8 Bulk, while leg 1's
   term divides by its live 1.1–3.7 k window. The `active_paths` / `available()` filter and the in-flight leak
   guard become constant (no bind tick has I ≥ W, 0 of all), and so does every other `available() > 0` check on a
   pinned leg, none of them on main's Bulk path. The store law's Copa branch, the Copa pacer, the
   late brake and the pass-through window would read N·10⁴ or 10⁴, but none runs on main (gates echo and
   `ANCHOR sent=0` on every main row). The default store law F01 reads the anchor, not the window.
6. **Relation to quinn's over-read (K14): different mechanism, same family, one coupling.** Copa's max_bw is
   an ack-interval rate over our own acks with a 1 ms floor on the interval. A sample of 134 k sym/s therefore
   needs ≥ 134 received symbols reported within one ≥ 1 ms interval. One packet over a poll gap cannot produce
   it (≤ 1 000 sym/s through that floor) [code, rows]. Both are ack-interval samplers on bunched acks [inferred;
   E04's c8 case stays unconfirmed]. K14 reaches the clamp through min_rtt instead. On main's c8 leg 0, min_rtt
   is 113 ms; with `bbr_rs` alone (no wire queue) it is 75 ms. So about a third of the min_rtt factor is the
   wire queue K14 builds [inferred from the arm difference]. Per row, min_rtt / wire srtt is 0.89 [0.23, 1.95]
   [rows]. K14 is not needed for the bind: c2, and `bbr_rs`, bind without it.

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
- **The pin is absorbing.** 100 entries over 48 c8 Bulk rows, about two per row. After its first entry the
  window stays at the ceiling [rows].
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

With either input honest the floor stays at or below 2.6 k, so the ceiling binds only through the product.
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
   **The filter becomes a constant (true).** No bind tick on any row has I ≥ W, 0 of all [rows]. spare_0 is
   10⁴/I₀ − 1, about 13–65 at I₀ 150–700 (LATE medians per row). The repair cap `min(window_rate, spare)`
   (`emit_source.rs:627`, through `Scheduler::spare_capacity`, `mod.rs:632`) takes the minimum over legs, so at
   Bulk leg 1 sets it [inferred]. The other `available() > 0` checks are the best-path picks (`mod.rs:229-615`,
   the ρ < 1 seat, G01), Realtime's duplicate source send (S08, `redundant_source_path`) and the cross-path
   repair pick (`place.rs:152`, `RWM_XPATH_REPAIR`, opt-in). On a pinned leg each reads "has room", always;
   none is on main's Bulk path [code]. `active_paths()` itself is read only by `[DIAG]` (`diag.rs:553`) and by the
   store cap's `[SF]` gauge (`sender_phases.rs:173`, recorded, not an input: the cap sums over `live_paths()`)
   [code].
3. **The in-flight leak guard** (`net/tasks/report.rs:183`, `in_flight > cwnd` → decay by a quarter): never
   true on a pinned leg (sat = 0) [rows]. **A constant (off).**
4. **The store law's Copa branch** (F04's Copa-feed seat, `sender_phases.rs:96-132`):
   `cap = clamp(gain·Σ cwnd, floor, store_max)`, which with every leg pinned is gain·N·10⁴, a constant
   [code]. **Not on main:** it needs `RWM_COPA_FEED=1` or the pass-through CC. Both are off, and `ANCHOR sent=0` on
   every main row [rows]. The default store law (F01, `pooled_store_cap`) reads Σ max_bw·min_rtt, the anchor
   itself, not the window. It is not downstream of this clamp; it sits at its own clamp N·2048 because of the
   same product (F01, `PINNED(c2 at every δ)`).
5. **The Copa pacer** (`net/mod.rs:2767`, Σ cwnd_i/s_i): with leg 0 pinned, 10⁴/0.115 s ≈ 87 k sym/s from
   leg 0 alone, then clamped to `gen_rate·N` [code, inferred]. **Off on main** (`RWM_CC_PACE=0`).
6. **The late brake** (`net/mod.rs:2419`, per-path cap = cwnd): would never bind on a pinned leg (I ≪ 10⁴)
   [inferred]. **Off on main** (`RWM_LATE_BRAKE=0`).
7. **The pass-through substrate window** (`control_msg.rs:373`, `:668`, cwnd × bytes per symbol): would hand
   quinn 10⁴ symbols [code]. **Off on main** (`quic_cc` unset).
8. **Copa's own update** reads cwnd in `queue_above_target` only on the wire signal (`copa.rs:1229`, K03,
   opt-in). The monitor stats and `[DIAG]` only display it [code].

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
  cell, and their c2 Realtime rows are short and unloaded (§2).
- **UNDERIVED, extended:** MAX_CWND = 10 000 has no provenance (§1).
- **Fix class: delete (the window's readers) and input (E03, E04), not the ceiling.** Lifting MAX_CWND would
  give a larger window (§0 item 4). `place-load-law.md` already drops W_i from placement. K04's fix is the gate
  predicate (its own verdict). With honest E03 or E04 the ceiling stops binding (§3).
- **Gauge.** `scw=` per leg is the gauge, and `scan.py` computes the share. The checker's predicate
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
- The floor's own bind (floor above the update law) has no gauge. `fbind` only bounds it from the tick log.
- Pre-`scw=` sessions are read with arms pooled (`legacy.out`). Their main arms are not separated, and their
  two-leg cells (c8, c1d) are only bounded.

## 8. Files (`copa-cwnd-maxclamp/`)

| file | what |
|---|---|
| `scan.py` → `rows.tsv` | one line per row, window (ALL, LATE) and leg: bind share, floor share, entries, medians of scw, bdp, max_bw, in-flight, min_rtt, wire srtt, placement's queue term and share, the reader witnesses |
| `aggregate.py` → `bind.out` | per stage, cell, hint and arm; pooled by seat class; entries and witnesses; leg 0's min_rtt against wire srtt per row; the counterfactual |
| `scan.py --legacy` → `legacy.out` | client logs from before `scw=`: bind read from the summed `cwnd=` per session, cell and hint, arms pooled |

Run with `python -I`, from outside `docs/l1-raw`; archives are read in memory:

1. `scan.py <repo>/docs/l1-raw > rows.tsv`
2. `aggregate.py rows.tsv > bind.out`
3. `scan.py <repo>/docs/l1-raw --legacy > legacy.out`
