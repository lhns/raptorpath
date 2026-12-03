# The slow-leg attribution of c8 below-floor arrivals, and the [SHEDH] bind of VM batch 1

Read-only, on the kept logs: `sa-diag-ld.tgz` (stage A, 60 rows; R1, 30 rows). Code at `f619f069`. Parser: `slowleg.py` (stdlib; `python -I slowleg.py <sa/diag-ld> <r1/diag-ld>`). Background: `c8-belowfloor-diag.md` and the registration record's "c8 below-floor hold" section.

## Plain answer

- **Verdict on the slow-leg cause: not decidable by a gauge, and nothing in the logs contradicts it.** Three independent tests all point at p1 (the c3 leg). Only one of them, the FIFO argument, settles the attribution, and it rests on a structural assumption (no reordering on p0), not on a counter.
  - **Counting alone is weak.** It proves that at least 0–9.3 k of the coded below-floor arrivals (median 3.3 k) per row came over p1. The p0 hypothesis fails on 2–6 windows per row.
  - **FIFO.** Under FIFO on p0 (`tools/l1/lib.sh:174-178`), p1 carries at least `bf_cod − (cod − pslot)` = 26.0–42.0 k per row, i.e. at least 92 % of the count.
  - **A lag model built from sender RTTs reproduces the count and its onset.** Inputs are the sender's per-leg RTT and the receiver's cumulative ack. It predicts 0 on p0 (24 on one row) and 22.5–43.8 k on p1, against 28.1–43.3 k measured: Pearson r = 0.84 over the 12 rows, totals within 12 %.
- **The ~6.2 k source remainder is accounted for in class but not in split.**
  - Every below-floor source arrival is one of three things:
    - a copy (NACK retransmit) of a hole that something else closed first;
    - a late p1 original of a seq already resolved (decoded or copied);
    - by FIFO, never a p0 original.
  - At most 6.1–9.6 k copies per row fail to resolve their seq, and at least 1.6–3.6 k late originals do. Both bounds are wide enough to hold the whole remainder.
  - The logs cannot split it further. The gauge below does.
- **[SHEDH] in batch 1: the receiver-hold law operates as a constant on every row.**
  - c8: `interior_frac = 1.0000`, with hold = 200 ms = 4 × the unmeasured `DEFAULT_SRTT` (50 ms) on all 30 rows.
  - c2: the 60 ms floor binds on 56 of 60 rows (`floor_frac ≥ 0.9999`). The other 4 rows sit in the interior at a frozen per-row value.
  - `cap_frac` and `dial_frac` are 0 everywhere.
  - At ρ = 1 the hold is also inert, because the reliable reorder buffer never expires a hole.
  - This is a MEASUREMENT DISCIPLINE 18 finding. It needs a law-ledger verdict (owner).
- **Owed:** a per-path, per-kind below-floor gauge, specified in section 4. It is RWM_DIAG-gated and changes the release binary only under a `binid: expected-change` line.

## 1. What the logs carry per path

There is no per-path `below_floor`. These per-path fields do exist, all cumulative and last line wins:

- **receiver `[CTLD]`**: datagrams received per path;
- **receiver `[ETA] site=receiver`**: per path, `n` = arrivals carrying the sender's ETA stamp and `bind` = the fraction without one.
  - Only a first-send source is stamped (`emit_source.rs:401`); copies and coded symbols carry 0.
  - So `n_p` counts first copies per path, and `n_p/(1−bind_p) − n_p` counts unstamped arrivals per path (copies + coded).
  - The stamped total equals `src_n − copies` exactly.
- **receiver `[C8CONV-R]`**: per path, `fst` = first resolutions credited to the arrival path (coded fills included) and `dup` = source arrivals for a seq still in `received_seqs`, above the floor (= `dup_src + preempt_src` to within 1–2 %);
- **sender `[DIAG]`**: per path `dgq hand`, `fp/on` (copies sent on), and `rtt`; `[C8CONV-S]` `sp` (first copies sent on); `[SPAN]` `ack` (the receiver's cumulative point as the sender sees it) and the window end `we`, at 0.5 s;
- **driver `[TRUTH]`**: per-leg datagram loss.

`[HOLD]`, `[QCC]` and `[SHEDH]` carry nothing per path that bears on the floor. `[SHEDH]` is process-global. `[HOLD]` is the sender's path-1 hold sampler.

## 2. The slow-leg test

### 2.1 End-of-run ledger (c8 S2, per row)

- `bf_src` is from the `[RFA]` identity with the sender's N (as in `bfsrc.py`), and `bf_cod = bf − bf_src`.
- Coded arrivals per path = unstamped − copies. The copies (`src_n − Σ stamped`, exact) are split by `fp/on` × (1 − leg loss).

| row | bf | bf_src | bf_cod | coded arr p0 / p1 | bf_cod / p1 coded arr | FIFO floor on p1: bf_cod − (cod − pslot) | lag model p0 / p1 |
|---|---|---|---|---|---|---|---|
| s42r1 | 48 688 | 5 395 | 43 293 | 38.1 k / 80.0 k | 0.54 | 42 030 | 0 / 33 396 |
| s42r2 | 45 026 | 7 633 | 37 393 | 38.1 k / 77.9 k | 0.48 | 35 815 | 0 / 36 074 |
| s42r3 | 47 679 | 6 701 | 40 978 | 43.4 k / 78.7 k | 0.52 | 39 351 | 0 / 34 366 |
| s42r4 | 47 216 | 5 879 | 41 337 | 36.3 k / 78.8 k | 0.52 | 39 905 | 0 / 34 420 |
| s42r5 | 39 496 | 6 135 | 33 361 | 34.8 k / 74.3 k | 0.45 | 31 856 | 0 / 31 846 |
| s42r6 | 47 097 | 6 677 | 40 420 | 35.3 k / 78.4 k | 0.52 | 38 873 | 0 / 36 578 |
| s7r1 | 47 329 | 6 357 | 40 972 | 40.1 k / 81.1 k | 0.51 | 39 521 | 0 / 43 774 |
| s7r2 | 47 996 | 5 795 | 42 201 | 39.2 k / 80.5 k | 0.52 | 40 849 | 0 / 39 736 |
| s7r3 | 35 316 | 6 124 | 29 192 | 47.2 k / 79.1 k | 0.37 | 27 482 | 24 / 23 281 |
| s7r4 | 44 122 | 8 063 | 36 059 | 43.4 k / 80.7 k | 0.45 | 34 096 | 0 / 28 354 |
| s7r5 | 35 517 | 7 453 | 28 064 | 47.8 k / 72.8 k | 0.39 | 25 997 | 0 / 22 503 |
| s7r6 | 47 192 | 5 860 | 41 332 | 43.8 k / 78.1 k | 0.53 | 39 787 | 0 / 37 175 |

- **Counting alone does not decide.** p0 receives 35–48 k coded symbols, about as many as `bf_cod`. So `bf_cod − coded_arr_p0` is negative on 7 of 12 rows.
- **The p1 hypothesis is never over-committed.** `bf_cod` ≤ p1's coded arrivals on every row (ratio 0.37–0.54).
- **Rows where fewer coded symbols went inert are rows where the frontier sat closer to the newest seq.** Examples: s7r3 and s7r5, where p0 carried more coded symbols (47–48 k). The lag model follows them.

### 2.2 Timeline (5 `[RFA]` ticks per window, about 5 s; 9 windows per row)

- **The per-window identity.** `bf_src(t) = src_n − (Σ fst − fill_coded) − dup_src − preempt_src` at each `[RFA]` tick.
  - Σ fst is the receiver's own first-resolution count, so no sender count is needed mid-run.
  - Each window compares `Δbf_cod` with each path's Δ unstamped arrivals, an upper bound on that path's coded arrivals.
- **p0 alone fails.** On every row, 2–6 windows show `Δbf_cod > Δunst_p0 + 200`, at up to 1.1–3.6 × p0's unstamped arrivals.
- **p1 alone holds.** It fails on 2 windows in 108.
  - s42r6: 10 171 against 7 421.
  - s7r5: 14 967 against 9 341. This window exceeds both paths' unstamped arrivals together (13 509), so it is tick-alignment noise of about 1.5 k, not a p0 contribution.
- **The counting lower bound on p1**, with that noise taken off: Σ max(0, Δbf_cod − Δunst_p0 − 1 500) per row. It is 0–9.3 k, median 3.3 k. That is the only attribution the counters make without a structural argument.

### 2.3 The FIFO bound

A p0 symbol cannot land below the floor if two conditions hold:
- its content was fixed at placement, as a first copy or a proactive span ending at the newest seq;
- p0 does not reorder (netem with `rate`, `tools/l1/lib.sh:174-178`; one datagram queue per path).

The reason: everything that could push the floor past it was placed later, and goes either behind it on p0 or on the slower p1.

So on p0 only copies and reactive repair can go inert. That bounds p0's coded share by `cod − pslot` (1.3–2.0 k per row) and gives the FIFO column above: at least 92 % of `bf_cod` on p1. The bound is structural. A per-path gauge turns it into a measurement (section 4).

### 2.4 The lag model

- **Rule.** A proactive repair placed on path p at t covers a span ending at the newest seq `we(t)`. It is predicted below the floor iff

  ```
  ack(t + rtt_p(t))  ≥  we(t) + 2·W_cap + 1
  ```

  - `ack` is the receiver's cumulative point as the sender sees it, linearly interpolated over the 0.5 s `[SPAN]` ticks.
  - `rtt_p` is the sender's smoothed RTT on p at the `[DIAG]` tick.
  - Each tick's coded sends on p are `Δhand − Δsp − Δon`, weighted by (1 − leg loss).
  - No fitted constant.
- **On S2 c8.**
  - Predicted p0 = 0 on 11 rows and 24 on one. This is the FIFO argument reproduced from timing: p0's RTT of 0.1–0.5 s is always below the frontier lag.
  - Predicted p1 = 22.5–43.8 k, against `bf_cod` of 28.1–43.3 k. Pearson r = 0.836, Σ pred / Σ measured = 0.88.
- **Onset.** In s42r1, `ack(t + rtt1) − we` is negative until t ≈ 10.3 s and first turns positive at 12.3 s, when rtt1 passes 1.2 s. `bftl.py` puts the onset at 12–13 s.
- **Why S2 reads about 50 % and not 100 %.** On S2 the frontier lag `we − ack` is 5–40 k seqs (0.5–4 s), the same order as rtt1 of 0.7–2.6 s. So a p1 trailing span lands live or inert depending on whether a hole is holding the frontier when it arrives. This is the "frontier stall" pattern in `c8-belowfloor-diag.md` §4.
- **B0 and S1 as a control.**
  - Their frontier lag is 50–68 k seqs (5–7 s), far above rtt1. So the same rule predicts 0 for newest-span symbols.
  - Run with the span end set to `ack(t)` (a copy of the oldest unacked seq), it predicts about 76 k inert on p1 plus about 32 k on p0. That is the order of their measured 92 k, all of it source.
  - So the model explains both why the copy era read about 92 k and why S06's trailing spans read about half that.
- **Limits.** Smoothed RTT and 0.25–0.5 s ticks, so the per-row fit is approximate. It is a consistency check, not a gauge.

## 3. The c8 source remainder (5.4–8.1 k, median 6.2 k)

- **The identity.** Non-resolving source arrivals = `dup_src + preempt_src + bf_src` (7.8–12.2 k per row).
- **They split as:**
  - **copies:** at most `R − rtx_n` (6.1–9.6 k). Here R = copy arrivals (exact) and `rtx_n` = `[SUCC]`'s lower bound on holes closed by a copy.
  - **late first copies:** at least `Σ stamped − (N − fill_coded − rtx_n)` (1.6–3.6 k).
  - By FIFO, all late first copies are p1 originals.
- **A p0 original can never be dup, preempt or below the floor.** The `[C8CONV-R]` p0 `dup` of 344–2 692 is therefore p0 copies.
- **The bounds overlap the whole remainder.** On s42r1, copies alone (≤ 5 747 − 344 = 5 403) can hold all 5 395 below-floor sources, and so can late p1 originals.
- **What is settled:** the remainder sits entirely in the two known classes, copies after a close and late p1 originals, plus only copies on p0. No third class is needed, and the ledger closes.
- **What is not settled:** the split between the classes. It needs the gauge's first/copy split (section 4).

## 4. Gauge specification (not implemented)

- **Counter.** Per arrival path p and kind, add four `u64` counters in the receiver task, beside `c8r_dup` (`net/receiver.rs:331`):
  - `bfs_first[p]`, a below-floor source with `batch_eta_rel_us ≠ 0` (a first copy);
  - `bfs_copy[p]`, a below-floor source with `eta = 0` (a copy);
  - `bfc[p]`, a below-floor repair;
  - `bfd[p]`, Σ (floor − span end) over p's below-floor repairs, in seqs, so `bfd/bfc` is the mean depth behind the horizon.
- **Site.** At the `add_symbol` call (`net/receiver.rs:1394` and `:1401`), under `c8r_on` (RWM_DIAG):
  - read `win_dec.below_floor()` before and after the call, and attribute a delta of 1 to `path_id` by `symbol.is_repair` and `batch_eta_rel_us` (in scope, `:1151`);
  - for the depth, `win_dec.floor()` minus `anchor + width` from the repair header (bytes 0..8 and 8..10, as the `gen_widths` loop already parses).
  - `fec/unified.rs` gains two read-only `pub(crate)` getters, `below_floor()` and `floor()`.
  - Nothing in `add_symbol`'s refusal arms changes, and no new branch is reachable without RWM_DIAG.
- **Line.** Columns are appended to `[C8CONV-R]` per path (the additive-column rule, so existing parsers keep reading):

  ```
  [C8CONV-R] p0:fst=.. dup=.. lead=.. unb=../..ms bfs=<first>/<copy> bfc=<n> bfd=<sum> p1:...
  ```
- **Identity to test.** `Σ_p (bfs_first + bfs_copy + bfc) = below_floor`, for both the unit test and the scorer.
  - **Unit test:** a new test in `fec/unified.rs`'s test module or in `tests/sim_slow_leg_bound.rs`, not `net/tests.rs`. It feeds a two-path sim and asserts that the identity holds, and that the slow path holds all of `bfc`.
  - **Extending the existing bounding test:** `bfc[p0] = 0` on its two-path case, which is the gauge's own "executes" witness.
  - **Scorer:** read the identity on the last line of every row, within one `[RDIAG]` cadence.
- **Binary.** It touches `net/receiver.rs` (a binid-watched path), so the release `.text` changes. The commit carries `binid: expected-change per-path below-floor gauge, RWM_DIAG-gated, behaviour-inert`, in its own commit, and no other behaviour change rides with it. The decision pins and the host ns bench must stay green.
- **Reading that confirms the slow-leg cause, pre-registered before the session.** On every c8 S2 (Auto) row:
  - `bfc[p1] / Σ bfc ≥ 0.92`, the FIFO floor observed here;
  - `bfc[p0] ≤ cod − pslot`;
  - `bfd[p1]/bfc[p1]` of the order of `rate × (rtt1 − frontier lag)`, i.e. hundreds to thousands of seqs, not tens.
  - Control: c2 rows read `bfc = 0`.
- **Reading that rejects it.** Any c8 S2 row with `bfc[p0] > cod − pslot`, or a p1 share below 0.92. That would mean p0 reorders or something besides lag sends repair inert, and it reopens the class (a) verdict.
- **Reading that settles the remainder.** The per-path split of `bfs_first` and `bfs_copy`. The prediction is `bfs_first[p0] = 0` (FIFO), and `bfs_first[p1]` plus all `bfs_copy` sum to `bf_src`. A nonzero `bfs_first[p0]` falsifies FIFO on p0.

## 5. [SHEDH] bind fractions, batch 1

- The `[SHEDH]` line is in the stage A and R1 diag logs only. Stages G1, G2, R2, pool and T kept ledgers without it, so they cannot be reported.
- The last line of the receiver process is read (the counters are process-global, `net/shed.rs`). Fractions are per row.

| stage | cell | seat | rows | floor_frac | cap_frac | interior_frac | dial_frac | hold (mean) | receiver SRTT input |
|---|---|---|---|---|---|---|---|---|---|
| A | c2 | B0 | 6 | 1.0000 (6/6) | 0 | 0 | 0 | 60 ms | 9.5–13.5 ms |
| A | c2 | S1 | 12 | 1.0000 on 11; 0 on s7r5 | 0 | 1.0000 on s7r5 | 0 | 60 ms; 63.3 ms | 7.2–15.8 ms |
| A | c2 | S2 | 12 | 1.0000 on 10; 0 on s7r2, s7r5 | 0 | 1.0000 on s7r2, s7r5 | 0 | 60 ms; 86.4, 61.6 ms | 9.0–21.6 ms |
| A | c8 | B0 | 6 | 0 | 0 | 1.0000 | 0 | 200 ms | 50.000 ms (all) |
| A | c8 | S1 | 12 | 0 | 0 | 1.0000 | 0 | 200 ms | 50.000 ms (all) |
| A | c8 | S2 | 12 | 0 | 0 | 1.0000 | 0 | 200 ms | 50.000 ms (all) |
| R1 | c2 | B0 | 6 | 1.0000 | 0 | 0 | 0 | 60 ms | 9.2–12.2 ms |
| R1 | c2 | S1 | 12 | ≥ 0.9999 on 11; 0 on s42r3 | 0 | 1.0000 on s42r3 | 0 | 60 ms; 69.4 ms | 9.4–17.4 ms |
| R1 | c2 | S2 | 12 | ≥ 0.9999 (12/12) | 0 | 0 | 0 | 60 ms | 8.1–12.6 ms |

- **The input is frozen per row.**
  - On every row, mean hold = 4 × the receiver's `[QCLK]` `srtt_us_mean` exactly, and the fractions are all-or-nothing (0.24–0.63 M evaluations per row).
  - The SRTT the receiver feeds the law is the maximum over paths of its own sender's TX view (`receiver.rs:1742`, `live_tx_views`). The server's sender sends about 2 symbols, so that view never moves after the first sample.
  - At c8 the maximum is p1's never-measured `DEFAULT_SRTT` of 50 ms (`scheduler/copa.rs:248`; the server `[DIAG]` shows p1 `rtt=50.0 rtp0ms`). So the hold is 200 ms on all 30 rows.
- **The dial arm never runs.** `dial_frac = 0`, because the shed law is not armed at ρ = 1 (`shed_armed` requires `!reliable`). Every batch 1 row ran `reliable=1`, R1's Realtime rows included.
- **The hold is inert at ρ = 1.** `ReorderBuffer::new_reliable` never expires a hole (`net/succ.rs`, the `aban` note), so no batch 1 row's delivery depended on it.
- **Verdict input for the law ledger (MEASUREMENT DISCIPLINE 18).** In batch 1 the receiver-hold law `clamp(4·SRTT, 60, 300) ms` operates as a constant: 60 ms at c2 (the floor binds) and 200 ms at c8 (a default input).
  - The cause is upstream of the clamp: an SRTT input that is not a measurement at the receiver.
  - No batch 1 result depends on the hold, because it is inert at ρ = 1.
  - Any ρ < 1 result read through this law must first show the input moving.
  - The ledger entry ("bind not reported in a status section") can now cite this table.
