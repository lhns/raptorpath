# The engine's in-flight count (ledger E15): why it reads about 35, and the fix

Roadmap node `model-fix-inflight-count`. This is a diagnosis from source and stored ledgers only. No engine behaviour changes here (the engine freeze holds until plan 69 ends).

Source lines are at `github/main` 52933d56. Stored rows are in `docs/l1-raw/bbr48b/diag-ld-full.tgz`, the §48b `[DIAG]` logs behind `handoff/q3_out.txt` and `q3b_out.txt`.

An independent review confirmed the cause at c2:
- 8 `batch_counter.next` sites, 6 of them charged;
- no double release;
- pooled Σ(−ΔI) / Σ(retx + cod) = 1.006 over 323 ticks.

It also found the leak guard of §6 and corrected several claims of the first version. Its corrections are folded in here.

## 0. Short answer

**The cause is on the charge side, not the release side.** Two recovery channels in `serve_gaps` take a per-path sequence number but skip the in-flight charge:
- the SACK-gap retransmit: sequence at `net/sender_phases.rs:1054`, charge only under `RWM_CHARGE_RECOVERY` at `:1071-1076`;
- the NACK repair margin: sequence at `:1139`, charge only under the same gate at `:1150-1155`;
- `RWM_CHARGE_RECOVERY` ships off (`gates/scheduler_gates.rs:292-294`).

**How a missing charge becomes a low count.**
- The receiver counts every per-path sequence into `cum_expected` (`net/mod.rs:3757-3800`).
- The sender's WindowAck arm releases exactly `d_expected` per ack: `d_received` at `net/control_msg.rs:565`, via `Scheduler::ack` (`scheduler/mod.rs:364`), plus `d_expected − d_received` at `:649`.
- So each uncharged recovery datagram, once it is acked or counted lost, releases one slot that a source datagram paid for.

**Why it reads about 35 at c2.**
- The count loses one slot per recovery datagram. It only recovers when it reaches zero, because `release_in_flight` saturates there (`scheduler/path.rs:1133`), and that needs the path to drain.
- At c2 the store stays full (2 048 of 2 048) and the path never drains. So the count sits on its floor, and the 30-40 it reads is what was sent since the last ack pushed it back to zero.

**Measured on the 24 stored c2 rows** (BASE and CAND, two seeds, six repeats):
- After each store-window step the count falls at the recovery send rate: on 24 steps in 23 rows, the decay is 0.90-1.07 times the rate of retransmits plus coded repairs (§4.1).
- Between steps it sits on its floor on every row (§4.2).

**The fix has two parts.**
- Charge every datagram that takes a sequence number, unconditionally.
- Delete the report task's leak guard (`net/tasks/report.rs:183-185`). Once the count is honest, the guard cuts it by a quarter whenever it exceeds cwnd, and nothing gives that back (§6).

The honest count is `n_i − E_i` (§5). Two red tests are on this branch as ignored tests (§7). Paper edits owed before any code: §10.

## 1. Premise check: c2 is one path

The roadmap node's plain text (not E15) says "about 2 000 symbols are outstanding at two paths (c2 cell)". The c2 rows are single-path:
- every c2 driver header reads `mode=single ... A=c2 B=c2`;
- every `[DIAG]` line has `np=1` and a single `dgq0[...]` block;
- the qdisc is one netem leg: 5 ms ± 3 ms, Gilbert-Elliott p = 1.3 %, 100 Mbit.

"c2" names the netem profile, not a path count. This also rules out every cross-path explanation, including the wire-v8 `batch_seq` contamination that the gate doc describes (`gates/scheduler_gates.rs:233-239`), which v9 fixed.

## 2. The count: what it is, who writes it, who reads it

The count is `PathState::in_flight: u32`, one per path (`scheduler/path.rs:14`), with a FIFO charge log `in_flight_log` (`:54`).

**Unit.** One unit per symbol charged.
- Every window-mode datagram carries exactly one symbol (`SymbolBatch::new(vec![sym], ...)` at every send site).
- The receiver prices a gap as `gap × received`, with received = 1 (`net/mod.rs:3786-3787`).
- So symbols, datagrams and per-path sequences are the same count here. They would diverge on a multi-symbol batch, and no window send site builds one.

**Charge writers (+1 per datagram).** All charge at hand-off to the transport, before quinn's queue. They are every non-test `send_symbol(`, `send_symbols(` and `SymbolBatch::new(` call in the crate; `transport/quic.rs:820` only wraps a caller's `seqs`.

| site | channel | charged |
|---|---|---|
| `net/emit_source.rs:437` → `:455` | source (systematic or coded) | always |
| `net/emit_source.rs:515` → `:524` | Realtime redundant copy | always |
| `net/emit_source.rs:806` → `:825` | taper correction | always |
| `net/mod.rs:3455` → `:3471` | requested repair (v8 RepairRequest) | always |
| `net/sender_phases.rs:445` → `:453` | generation coded | always |
| `net/sender_phases.rs:547` → `:555` | generation recovery | always |
| `net/sender_phases.rs:1054` → `:1075` | **SACK-gap retransmit** | **only under `RWM_CHARGE_RECOVERY`** |
| `net/sender_phases.rs:1139` → `:1154` | **NACK repair margin** | **only under `RWM_CHARGE_RECOVERY`** |

`Scheduler::schedule` also charges (`scheduler/mod.rs:354`), but no production path calls it.

**Release writers.**
- **WindowAck arm.** This is the arm that runs under `RWM_ACK_MERGE` (default on). The per-batch `Ack` is suppressed at `net/receiver.rs:2143`.
  - It releases `d_received` (`control_msg.rs:557`, `:561` or `:565`), then `d_expected − d_received` (`:649`). Together that is `d_expected` per ack.
  - The deltas come from the cumulative counter diff `ack_merge_counter_delta` (`scheduler/path.rs:370-384`), which is robust to ack loss and reordering.
  - `LossCredit::apply` (`control/estimator.rs:41-50`) returns `expected` unchanged and caps `received` at it.
- **Per-batch `Ack` arm** (`control_msg.rs:258`, `:272`, `:276`, `:355`): the same pair. It does not run under the merge.
- **Time sweep `expire_in_flight`** (`scheduler/path.rs:1169-1195`): pops charges older than `max(4 × srtt, 250 ms)`. It is called from:
  - the report task (`net/tasks/report.rs:182`);
  - the `[DIAG]` report, for unsaturated paths only (`net/diag.rs:539`);
  - the brake (`net/mod.rs:2407`, off by default).
- **Leak guard**: `in_flight -= in_flight / 4` when `in_flight > cwnd`, once per report tick (2 s), ungated (`net/tasks/report.rs:183-185`). It does not touch the charge log.
- **Reset** to 0 on path recovery (`scheduler/mod.rs:404-405`).

**Readers.**
- `expected_delivery_load_at`: placement's E_i = (I_i/W_i)·s_i + (½ + ε_i)·wire_i (`scheduler/path.rs:441-445`; ledger K05).
  - It is read through `place_e` (`scheduler/place.rs:273-276`), which feeds `place_costs` (`:321`) and the `[ETA]` prediction stamp (`:421`).
- `available()` = cwnd − I (`:456-458`). Its readers:
  - the saturation filter `active_paths()` (`scheduler/mod.rs:226-232`; ledger K04), read by the `[DIAG]` `np_act=` gauge (`net/diag.rs:532`) and the `[SF]` gauge (`net/sender_phases.rs:173`);
  - `best_source_path`, `best_repair_path`, `best_repair_path_avoiding` and `redundant_source_path` (`scheduler/mod.rs:493`, `:514`, `:529`, `:555`);
    - these serve source placement on the non-reliable seat (`net/emit_source.rs:367`, through `select_source_path`, which falls back to path 0 when no leg has room, `net/mod.rs:1457`);
    - and repair placement (`emit_source.rs:803`, `sender_phases.rs:981`, `:1131`);
  - `Scheduler::schedule` (`scheduler/mod.rs:277`), which nothing calls.
  - Reliable source placement does not read `available()`: `place_symbol` prices every active leg (`scheduler/place.rs:387`), and `cwnd_full` exists only under the brake (`net/mod.rs:2429`, off by default).
- `spare_capacity()` = (cwnd − I)/I (`:467-472`). Its readers:
  - the repair clamp `flat_rate = window_rate.min(spare)` and the taper budget's `spare` argument (`net/emit_source.rs:574-591`; ledger K04), through `Scheduler::spare_capacity`, the minimum over legs;
  - `place_repair_spare_path` (`scheduler/place.rs:119-124`).
- Gauges: `[DIAG] infl=` (`net/diag.rs:542-545`), `PathStats::in_flight` (`control_msg.rs:364`, `:660`; `net/copa_feed.rs:137`), and the brake (`net/mod.rs:2408`, off by default).

## 3. The cause

1. The recovery sites take a sequence: `let seqs = batch_counter.next(nack_path);` (`sender_phases.rs:1054`) and `batch_counter.next(margin_path)` (`:1139`). Then they hand the datagram to quinn.
2. Their charge sits behind `if crate::scheduler::charge_recovery_active()` (`:1071`, `:1150`), which is false by default.
3. On the receiver, `PathBatchTracker::record` counts that sequence like any other. It adds `gap × 1` to `total_expected` and 1 to `total_received` (`net/mod.rs:3780-3799`). Both ride the next WindowAck as `cum_expected` and `cum_received` (`net/receiver.rs:2036-2037`).
4. On the sender, the WindowAck arm releases `d_expected` (`control_msg.rs:565` plus `:649`). That includes one release per recovery datagram, which was never charged. `release_in_flight` pops the oldest charge (`scheduler/path.rs:1132-1147`), which belongs to a source datagram still in flight.
5. The count therefore drifts low by one per recovery datagram, and the drift is cumulative. The only reset is the saturating floor: a release larger than the count is thrown away (`path.rs:1133`). The count returns to the truth only after the path's outstanding data has drained to about zero.

**Why about 35 at c2.**
- On every line after the first ten seconds the store is full (median window 2 048/2 048).
- The path is paused on 64-73 % of each 250 ms tick.
- Recovery runs at about 250 datagrams/s: 2.5 % of the 9 500-9 600 source symbols/s, at 1.3 % link loss.
- The outstanding never drains, so the count never recovers. From the first window step on, every ack burst drives it to zero.
- So the 30-40 a tick reads is what the sender emitted since the last ack floored the count. It reflects the timing between ack bursts and send bursts, not any outstanding quantity.
- *Inference, not measured:* that size matches one or two emit bursts (mean `eb_depth` 21 symbols on BASE s42 r1). No gauge shows the sub-tick floor touches.

**Why c1s, c1d and c8 read higher (not decomposed).**
- *Inference, not measured:* there the path probably drains often enough to reset the floor.
  - c1s and c1d run 1 Gbit with a 1 ms delay, so the RTT falls to 5-20 ms whenever quinn's queue empties.
  - c1s sends recovery at about 100/s against 86 000 source/s.
- The store-outstanding gauge `sout=` does not measure what is on the wire at those cells. At c8 it reads 25 000-78 000, the whole retention store. So the reconstruction in §4 cannot be run there.
- The cause is the same code path at every cell. The size of the under-read at c1 and c8 is not shown here.

## 4. Evidence from the stored rows

The scripts and their outputs are committed beside the §48b ones, in `docs/l1-raw/bbr48b/handoff/`:
- `e15_trans.py`, `e15_fit.py`, `e15_recon.py` and `e15_ramp.py`, each with an `_out.txt`;
- each takes a glob over the extracted `diag-ld-full.tgz` logs, run from the extraction directory, e.g. `python e15_trans.py "diag-ld/c2-100@def-*-c.log"`.

**Counters.**
- Retransmits are `retx=`, the SACK-gap channel (`dg.diag_retx`).
- The margin repairs land in `cum=.../cod/...` (`total_repair_symbols`, via `record_correction(Coded, ..)` at `sender_phases.rs:1161`). `cod` also holds the charged taper corrections and the requested repairs.
- So `retx` is a lower bound on the uncharged count, and `retx + cod` an upper bound.

**4.1 The decay after each store-window step (`e15_trans_out.txt`).**
- When the store window steps up (Δ`sout` > 500 between ticks), the sender refills and the count jumps.
- The count is not honest even at its peak. The deficit from before the step carries over: BASE s42 r1 peaks at 1 379 against about 2 000 outstanding.
- It then falls to the floor at a constant rate while the store stays full. That rate, against the recovery rate over the same lines:

| c2 rows | steps | count at peak | time to the floor | decay rate | retx rate | retx + cod rate | decay / (retx + cod) |
|---|---|---|---|---|---|---|---|
| BASE (12 rows) | 11 | 865-1 379 | 2.8-5.5 s | 238-314 /s | 206-307 /s | 235-349 /s | 0.90-1.03 |
| CAND (12 rows) | 13 | 750-1 412 | 2.5-5.5 s | 217-370 /s | 203-336 /s | 230-377 /s | 0.94-1.07 |

- BASE s42 r3 has no step above 500.
- BASE s7 r6 steps over two consecutive ticks (765 → 1 529 → 2 048). The script prints that one transient as two lines.
- CAND s42 r1 has two real steps, at t = 0.8 s and 10.3 s.
- An example, BASE s42 r1, after the window steps from 976 to 2 048 at t = 10.5 s:
  - the count falls from 1 379 to below 100 in 5.5 s, at 238/s;
  - retransmits run at 206/s, and retransmits plus coded repairs at 235/s;
  - the store outstanding is flat at 2 048.
- The independent review pooled the same transients (323 ticks) and gets Σ(−ΔI) / Σ(retx + cod) = 1.006.

**4.2 Between steps (`e15_fit_out.txt`, `e15_recon_out.txt`).**
- *Flat-outstanding pairs, all 24 rows.* Take consecutive lines where the count is above 100 at both ends and `sout` moved by 20 or less.
  - The fall in the count is 0.93-1.20 times the retransmit count.
  - 15 of 24 rows land inside the [retx, retx + cod] bracket.
  - These pairs are mostly the transients of §4.1 again.
- *Reflected walk.* Let O(t) be `sout` and U(t) = `retx + cod`. The floored count is then the reflected walk `I(t) = X(t) − min(0, min over s ≤ t of X(s))`, with X = O − U.
  - It predicts the floor (0) at almost every c2 tick.
  - Observed medians are 30-40, with |observed − predicted| < 100 on 88-100 % of lines in all 24 rows.
  - This only shows the count is small where the walk puts it on the floor. The transients of §4.1 are the real test.
- At c1s the walk fails (median error 166-976; those rows are appended to `e15_recon_out.txt`). c2 is the only cell claimed.

**4.3 What is ruled out.**
- *Time expiry releasing a slot twice* (expired first, then acked).
  - The horizon is `max(4 × srtt, 250 ms)`. srtt is Copa's echo-fed srtt (`copa_wire=false` in both arms' logs).
  - After the ramp srtt is about 200-213 ms at c2, so the horizon is 800-850 ms.
  - Time from charge to ack is the echo RTT, about 205 ms, four times below the horizon.
  - In the first 10 s the echo RTT is 34-63 ms and the 250 ms floor sets the horizon, still above the RTT.
- *Leak guard.* It fires only when `in_flight > cwnd`. With the count on its floor that does not happen after the first second. It matters after the fix (§6).
- *Path-recovery reset.* No `path timed out` line appears in any c2 log.
- *Cross-path gap contamination.* c2 is one path (§1), and v9 keys the gap per path.
- *Ack loss.* The counters are cumulative and diffed (`path.rs:370-384`), so a lost WindowAck only delays its release.
- *Quinn's drop-oldest queue.* A dropped datagram was charged, and its gap is counted on the next arrival, so it is released once.
- *Unit mismatch.* All window batches are one symbol (§2).
- *Release larger than `d_expected`.* `LossCredit::apply` leaves `expected` unchanged (§2).

**4.4 Note, 2026-12-01: the "zero every 2 s" in the engine sim is a second sender's line.**

*The lead.* A probe of the E15 seed cell in the engine sim (`sim_determinism` child, env knobs only; logs in the session's `validation-review/work/probe1` and `probe2`) saw `[DIAG] infl=0` at every multiple of 2 s, in every cell. That is the report task's cadence, and the report task holds the leak guard.

*The trace.* At each multiple of 2 s the sim log carries two `[DIAG]` lines with the same `t=`. For example, `cell-paced-clean.log` at t = 4.0 s has:
- `win=0/128 ... src=0sym/s cum=1/0/1 ... cwnd=10 infl=0 ... rtt=28.0ms`;
- `win=59/254 ... src=2080sym/s cum=8306/0/8247 ... cwnd=10000 infl=59 ... rtt=26.7ms`.

*Why it is a second sender.* The zero line is the other end's sender, the perf server's reply direction. It has sent one symbol (`cum=1/0/1`, the 64-byte ack object), its cwnd never left `INITIAL_CWND` = 10, and its store window is 0/128.
- The sim child runs server and client in one process, so both senders print to one stream.
- On the VM they are separate processes, and the same line appears every 2 s in the server logs: every `c2-100@def-*-s.log` starts `[DIAG] t=2.0s win=0/128 ... cum=1/0/1 ... cwnd=10 infl=0`. No client log (`-c.log`) has a `cum=1/0/1` line.
- *Inference, not traced:* the idle reply sender's loop prints only when the report tick wakes it, hence the 2 s cadence.

*What it is not.*
- Not the leak guard. The guard cuts a quarter, so it cannot produce exactly 0 from a positive count, and it needs `in_flight > cwnd` (59 against 10 000 here).
- Not a reset in the report task. No `path timed out` or `path recovered` line appears in the probe logs.
- The client's own count on those ticks is the second line, which is not zero.

*Consequences.*
- Any per-tick average over the sim log that keeps the zero lines is biased low. In `cell-paced-clean.log` they are 9 of 88 lines, about 10 %. The probe's count/link ratios should be re-read with lines keyed on `cum=1/0/1` (or `cwnd=10`, `src=0`) dropped.
  - The ordering in its table survives: paced clean 2.03, paced 1.3 % loss 0.21, unpaced 1.3 % loss 0.03, and 1.03 / 0.77 with `RWM_CHARGE_RECOVERY=1`.
  - With the gate on, the count recovers from 0.03 or 0.21 to about 1. That is the cause of §3 reproduced in the sim.
- The stored VM rows of §4.1-4.2 are client logs and contain no such line, so §4 is unaffected.
- **Fix A does not change.** The leak guard still has to go, for the reason in §6: it fires once the count is honest. This lead neither shows it firing nor rules that out.

## 5. The formula the laws need

The quantity is "datagrams of path i sent and not yet acknowledged or declared lost". That sentence is the ledger's paraphrase in E15's `paper:` field. The paper itself defines I_i differently, as the charge log "charged at placement, released by ack or expiry" (`docs/fec-arq-model.md:2244`). As one expression:

```text
I_i(t) = n_i(t) − E_i(t)
```

- `n_i` is the number of datagrams handed to the transport on path i, i.e. per-path sequences taken.
  - Provenance: measured. It is the sender's own counter, the `BatchCounter` dense slot for path i (`net/mod.rs:3686-3697`), incremented once per hand-off.
  - Unit: datagrams, equal to symbols for window batches.
- `E_i` is the number of path-i sequences at or below the highest one the receiver has seen, as of the latest WindowAck the sender applied. These have either arrived or been counted lost.
  - Provenance: measured. It is the receiver's `PathBatchTracker::total_expected` (v9, keyed on `path_seq`), carried as `cum_expected` and held on the sender as `PathState::ack_cum_expected`.
  - The sender only reads it in the `RWM_ACK_MERGE` arm. Under the per-batch `Ack` it would be the running sum of `expected_count`.
  - Unit: datagrams.
- Shape check:
  - per path, order 1 in the path count, never negative, exact by telescoping;
  - it counts quinn's queue as well as the wire, because the charge is taken before quinn's queue. That is `sender-queue-law.md` §3's `infl_vs_out` truth, Σ(F/s + B);
  - no constant, no clamp, no δ, ρ or hint input.

**The shipped ledger equals this formula iff four things hold:**
1. Every sequence taken is charged, so Σ charges = n_i. **False today: this is the defect.**
2. No charge is swept by time and then also released by its ack. This holds at c2 by about a 4× margin (§4.3). The `ifd=` gauge (§8) shows it where the margin is tighter.
3. The leak guard never cuts. **After fix 1 alone it does cut** (§6).
4. No path-recovery reset happens while data is outstanding.

**The ledger as shipped carries constants without provenance.** Each needs provenance and a bind gauge, or removal (FORMULA-FIRST):
- the sweep horizon `max(4 × srtt, 250 ms)`: the 4 and the 250 ms floor are both unprovenanced, and the floor binds in the first 10 s at c2 (echo RTT 34-63 ms);
- the leak guard's ¼ and its threshold `in_flight > cwnd`;
- the saturating floor in `release_in_flight`.

The formula needs none of them except a loss horizon for the tail (below).

**Edges of the formula:**
- *Lost tail.* Datagrams sent after the highest one seen are either in flight or lost but not yet detected. The full form is:

  ```text
  I_i(t) = n_i(t) − E_i(t) − T_i(t)
  T_i(t) = #{ sequences above the highest seen on path i, sent before t − H_i }
  ```

  H_i is the engine's own loss horizon. The candidate is `mp_time_threshold_split`, the RFC 9002 9/8 × srtt with the recovery plane's floor, as the `RWM_RELEASE_1TO1` arm uses. T_i needs per-path send stamps by sequence (the charge log already holds them in order). Under steady flow T_i ≈ 0. On an idle tail it is the whole correction.
- *First datagram.* The tracker's first arrival adds `received`, not `path_seq + 1` (`net/mod.rs:3782`). Any start-up irregularity leaves E_i low by a constant for the whole connection, and I_i over-reads by it:
  - if the first k datagrams on a path are lost;
  - or if they arrive out of order: sequence 1 before 0 counts 1, and the late 0 adds nothing.
  It is bounded by the start-up losses and reorder, a few datagrams.

## 6. Fix design

**Recommended (A): charge every sequence unconditionally, and delete the leak guard.**
- *Charge.* Delete the two `if charge_recovery_active()` guards around the charges at `sender_phases.rs:1071` and `:1150`.
  - Better, fold the charge into taking the sequence: one helper that takes the sequence and charges the path. It would be the only caller of `BatchCounter::next` in `net/`, so a new send site cannot inherit the exception. The comment at `net/mod.rs:3464-3467` already states that rule in prose.
  - Then retire `RWM_CHARGE_RECOVERY`. Deleting a gate touches the forwarding audit, the `[GATES]` echo test (`gates/tests.rs:60`, `:270`), the harness forward list and the parse witnesses (`docs/l1-raw/s45/gate_inventory.md`, "Findings").
  - History: this arm was never refuted. Goal-gate (ac1aed1, line about 31932, 2026-08-18) recorded NEEDS-MORE: its pacer term was inert at `RWM_CC_PACE=0`, and the battery could not attribute it within its composition. That was before wire v9 (2026-09-30), when the v8 cross-path over-release dominated the ledger.
- *Leak guard* (`net/tasks/report.rs:183-185`). It cuts `in_flight` by ¼ every 2 s whenever `in_flight > cwnd`, without touching the charge log, and nothing restores the cut until the count next floors.
  - Today the count never exceeds cwnd after the first second, so the guard is idle.
  - With the charge fixed, the honest count reaches cwnd on 17-35 % of c2 ramp lines (`e15_ramp_out.txt`), and the guard fires.
  - The review's replay of the fixed ledger over the stored rows:
    - 1-4 cuts per row;
    - a permanent deficit of 12-746;
    - a steady count at 64-99 % of the truth (median 88 %).
  - So the charge fix alone trades a 60× under-read for one of about 12 %. The guard's stated job is "anything the expiry can't see (direct in_flight writes that bypassed the charge log)". With every sequence charged and the sweep popping the same log, nothing writes past the log except the guard itself and the recovery reset.
  - Delete it. Or, if the owner keeps it, bind-gauge it (`lgc=`, §8) and show 0 cuts before any merge.
- *Constants.* The sweep horizon and the saturating floor stay under A. Each needs a bind gauge in the same change (§8). Their provenance is owed (§5).

**`symbols_sent` has the same hole at the same two sites.** The arm moves it together with the charge (`sender_phases.rs:1078-1080`, `:1156-1158`). Its readers:
- the operating send-rate estimate behind T_arq's t_sym (`net/tasks/report.rs:66-75`), whose comment says it counts "wire slots of the send process";
- `PathReport` monitoring (`report.rs:208`);
- the `[ACKDIAG]` reconciliation `sent` (`net/ackdiag.rs:596`). The module doc (`ackdiag.rs:31-34`) says `symbols_sent` is "incremented at every wire handoff, source, repair and retransmit alike". That is false in the default arm;
- `RWM_LOSS_SENT_TRUTH` (off).

Moving it changes t_sym by the recovery share (about 2.5 % at c2). That is a separate behaviour change with its own reader, so it belongs in its own commit with its own witness, or to the owner. The in-flight fix does not need it.

**Alternative (B): compute §5 directly.**
- `I_i = n_i − ack_cum_expected_i − T_i`, with the tail term of §5.
- This retires the charge log's role as the ledger, both release arms, the leak guard and the saturating floor. Each term has one writer by construction, and the `RWM_RELEASE_1TO1` question goes away.
- Costs:
  - a larger change;
  - E_i exists only in the `RWM_ACK_MERGE` arm;
  - the first-arrival edge (§5) needs fixing on the receiver;
  - the tail term needs send stamps by sequence.
- Worth weighing at the hand-off gate (plan 69 and after). There `sender-queue-law.md` §2.6-2.7 replaces I/W in K04 and K05 with B_i/β_i anyway.
- **"A now, B later" holds only if A deletes the leak guard.** A that keeps the guard ships a count that is about 12 % low and drifts, and B would then be the only honest form.

**What the fix changes.**
- **c2 ramp, repair clamp and repair placement.** Copa's cwnd climbs from about 250 to 10 000 over the first 10-19 s of each c2 row, while the store outstanding is 450-2 000.
  - On 17-35 % of c2 lines (t ≥ 1 s, all 24 rows) `sout` ≥ cwnd (`e15_ramp_out.txt`). Today the count reaches cwnd on none of them.
  - `sout` includes retained holes, so it is an upper bound on the honest count, and the share is an upper bound too.
  - On those lines an honest count gives `available()` = 0 and `spare` = 0:
    - proactive taper repair is clamped to zero (`emit_source.rs:580`, `:586-591`);
    - `best_repair_path` and its siblings find no leg and fall back to the caller's path;
    - `np_act=` reads 0.
- **Non-reliable seat, source placement.** `best_source_path` filters `available() > 0`, and `select_source_path` falls back to path 0 when no leg has room (`net/mod.rs:1457`). So an honest count moves source off the cost-ranked leg onto path 0 whenever every leg is full. Today the count never reports full.
- **Recorded ρ-branch debt.** These sites already split on `reliable` (law-ledger debt, paper §11.3). The fix changes only the non-reliable sides, so the two sides diverge further:
  - `emit_source.rs:362`, source placement;
  - `sender_phases.rs:976`, retransmit path;
  - `sender_phases.rs:1125`, margin path.
- **K01's hint-selected cwnd gains.** Copa's queue target and δ are set by the hint (`set_hint`, `scheduler/path.rs:386-390`; K01). Today the cwnd reaches the repair clamp and the placement price only through a count pinned near zero, so the hint's effect there is masked. After the fix the hint-dependent cwnd enters both through I/W and cwnd − I.
- **c1d.** The window already binds on 20-24 % of lines, and would bind more. Not predicted here.
- **Binary.** The release binary changes, so a `binid: expected-change` line is needed (ADR-0082).

**What its guard owes.**
- **Off-Bulk stages** with execution witnesses (CLAUDE.md: no engine merge on a Bulk-only guard). Bulk rows send almost no proactive repair (24-32 coded/s at c2), and all 96 stored rows are Bulk.
- **Preset-continuity stages** (±2 % around each named point), because the hint-selected cwnd now reaches two laws.
- **Bind-fraction readouts** for the repair clamp, split by ramp and steady state, and for the gauges of §8.
- The wasm model is untouched, so no golden re-capture is needed.

## 7. Red-first tests (on this branch, `#[ignore]`d, in `raptorpath/src/net/tests.rs`)

**Test 1, `every_path_seq_is_charged_to_in_flight`, is a text pin on the engine's own source.**
- It reads the source and proves nothing about execution. It follows `rate_law_feedback_leg_is_the_open_loop_budget` (`control/fec_rate/tests.rs:963`), because `serve_gaps` has no unit to call.
- The check: for each of the 8 `batch_counter.next(` sites in `emit_source.rs`, `sender_phases.rs` and `net/mod.rs`, the text up to the next `charge_in_flight(` must not contain `charge_recovery_active()`, and must not take another sequence first.
- Run in Docker on this branch, it fails today on `sender_phases.rs` 1054 and 1139, and on those two sites only. It passes under fix A.
- Under the helper form, the site count in the first assert drops to the helper's one site and is edited with it.
- It does not cover the leak guard. A second pin is owed with the fix: `report.rs` contains no `in_flight -=`.

```rust
#[test]
#[ignore = "red until model-fix-inflight-count lands (docs/derivations/inflight-count.md)"]
fn every_path_seq_is_charged_to_in_flight() {
    let files = [
        ("emit_source.rs", include_str!("emit_source.rs")),
        ("sender_phases.rs", include_str!("sender_phases.rs")),
        ("mod.rs", include_str!("mod.rs")),
    ];
    let mut sites = 0;
    let mut bad = Vec::new();
    for (name, src) in files {
        for (at, pat) in src.match_indices("batch_counter.next(") {
            sites += 1;
            let rest = &src[at + pat.len()..];
            let line = src[..at].lines().count();
            match rest.find("charge_in_flight(") {
                None => bad.push(format!("{name}:{line}: no charge after the sequence")),
                Some(end) if rest[..end].contains("charge_recovery_active()") => {
                    bad.push(format!("{name}:{line}: charge gated on RWM_CHARGE_RECOVERY"))
                }
                Some(end) if rest[..end].contains("batch_counter.next(") => {
                    bad.push(format!("{name}:{line}: next sequence taken before the charge"))
                }
                Some(_) => {}
            }
        }
    }
    assert_eq!(sites, 8, "the sequence sites moved; re-read E15 before editing this count");
    assert!(bad.is_empty(), "path_seq taken without an unconditional charge: {bad:#?}");
}
```

**Test 2, `ledger_closes_at_one_symbol_per_batch_with_recovery`, bounds the model-versus-engine gap.**
- *Why the existing ledger tests pass while the wire is broken.*
  - `xpath_ledger_model` (`net/tests.rs:4256`) already models the uncharged recovery channel, but every caller runs it at 8 symbols per source batch.
  - A lost 8-symbol batch followed by a 1-symbol recovery batch is priced `gap × 1 = 2` instead of 9. That under-release of 7 hides the recovery over-release.
  - So the sibling test `charge_recovery_closes_the_un_metered_wire_and_composes_with_the_release` asserts that "under v9 the legacy arm never releases into an empty gauge" (`releases_wasted == 0`, `net/tests.rs` about 4755). **That is false for the engine**, which sends 1 symbol per batch. That assertion should move to 1 symbol per batch and flip sign, or be deleted with the gate.
- *This test.* The same model at 1 symbol per batch, single-path and c2-shaped: 1.3 % loss, two recovery datagrams per drop, a 500-datagram window.
- *The gate parameter.* The model's charge parameter reads the process-global gate `charge_recovery_active()`, resolved once per test process.
  - So the result depends on the test process's environment, not only on the code.
  - If fix A deletes the gate, this call stops compiling: replace it with `true`, or drop the parameter, in the same commit.
- It is a model, not the engine. It pins why the model said "closed".
- It does not model the leak guard. The guard needs `cwnd`, which the model does not carry.
- *Docker results on this branch.*
  - Red today: 1 586 releases land on an empty count, exactly the recovery datagrams (wire 61 586, charges 60 000). The count sits on its floor at 70 % of acks, with a mean of 71 against a true window of 498.
  - With `RWM_CHARGE_RECOVERY=1` it passes.

```rust
#[test]
#[ignore = "red until model-fix-inflight-count lands (docs/derivations/inflight-count.md)"]
fn ledger_closes_at_one_symbol_per_batch_with_recovery() {
    let batches = 60_000u32;
    let r = xpath_ledger_model(
        batches, 1, 1, [0.013, 0.0], 500, 200_000,
        Release::Legacy, crate::scheduler::charge_recovery_active(), 2,
    );
    let x = r[0];
    assert!(x.wire > batches as u64 + 500, "the recovery channel must fire ({x:?})");
    assert!(x.outstanding_mean > 400.0, "the model must hold a real window ({x:?})");
    assert_eq!(x.releases_wasted, 0, "no release may land on an empty count ({x:?})");
    assert!(
        x.infl_mean >= 0.9 * x.outstanding_mean,
        "the count must read the outstanding window: {:.1} against {:.1}",
        x.infl_mean, x.outstanding_mean
    );
    assert!(x.false_empty_frac < 0.01, "the count sits on the floor ({x:?})");
}
```

**The execution witness, owed with the fix (not written here; it needs instrument changes).**
- An engine-level check that the count equals §5 on a real run: a lossy in-process loopback in the style of `tests/ackdiag_repair_recon.rs` (`RWM_L0_NETEM=c3`, one path, Bulk, and one off-Bulk preset).
- At every ack, and at quiesce, it asserts per path `in_flight == n_i − E_i − T_i`, within the tail term.
- It reads the three terms through test-seam accessors: the `BatchCounter` slot, `ack_cum_expected`, and the count.
- It must also show that the recovery channels fired (`retx > 0` and margin repairs > 0). That is the MEASUREMENT DISCIPLINE rule 1 witness the text pin cannot give.
- Today it would fail by the recovery count. Under a fix that keeps the leak guard, it would fail by the guard's cuts.

## 8. Gauges

All per-path `[DIAG]` fields, observation only, under `RWM_DIAG`.

- **`ifd=<n_i − E_i>`**: §5's closed form, to read beside `infl=<I_i>` (the count; the gauge does not repeat it). It needs read accessors for the `BatchCounter` slot and `ack_cum_expected`.
  - Predicted today at c2: about 35 against about 2 000.
  - After the charge fix with the leak guard kept: 64-99 % of the closed form (median 88 %), with the shortfall steady after the ramp.
  - After full fix A (guard deleted): equal, except for the lost tail and any swept-then-acked charges. A negative difference would show the latter.
- **`rwz=<binds>/<calls> m=<mass>`**: the saturating floor in `release_in_flight` (`path.rs:1133`), as a clamp with its bind fraction (CLAUDE.md: every clamp gets one). It counts the release calls where `n > in_flight`, and the mass thrown away.
  - Predicted today at c2: the mass grows at the recovery rate, about 230/s.
  - After the fix: about 0.
- **`lgc=<cuts> m=<mass>`**: leak-guard cuts and the mass they removed (`report.rs:183-185`), for as long as the guard exists.
  - Predicted today at c2: 0 after the first second.
  - After the charge fix alone: 1-4 cuts per row and a mass of 12-746.
- **`swp=<floor binds>/<sweeps> m=<mass>`**: how often the 250 ms floor of the sweep horizon sets the horizon, and the mass the sweep releases.
  - Predicted at c2: the floor binds while the echo RTT is below 62.5 ms (the first 10 s); the swept mass is about 0.

`sender-queue-law.md` §3's `infl_vs_out` (the count against Σ(F/s + B)) is the external check. After full fix A it should read about 1 at c2, where Σ(F/s + B) is about 1 900-2 030.

## 9. What K04 and K05 read after the fix

**c2, where the numbers exist** (one path; after the ramp, cwnd 10 000 and I about 2 000 instead of about 35).

- **K04, after the ramp.**
  - spare = (10 000 − 2 000)/2 000 ≈ 4.0, against about 285 today (q3 median 243 / 212).
  - The clamp `min(window_rate, spare)` compares it with a repair fraction of about 0.003 (32 repair/s against 9 500 source/s), so it does not bind. `available()` = 8 000 > 0.
- **K04, during the ramp.** The clamp and the saturation filter bind on up to 17-35 % of c2 lines (§6), where today they bind on none.
  - That is shown only on these store-full Bulk rows.
  - K04's own verdict rows are a different seat: the evicting seat's block E (status §51, `docs/status.md` about 1708-1713). There, at paced PL and PM, φ = 0 over 1 105 LATE windows, and at overdriven U the clamp already binds 0.960 on today's count.
  - So this diagnosis does not reach that verdict. K04 should still be re-read after the fix, with its bind fraction split by ramp and steady state.
- **K05 load term.** (I/W)·s = 0.2 × about 205 ms ≈ 41 ms, against about 0.7 ms today. The wire term (½ + ε)·wire is about 58 ms, so the load term becomes a real share of the price. At c2 there is one leg, so placement has nothing to choose and the price changes no decision.

**c8 (two legs, not reconstructed here).**
- The direction: the loaded leg's I rises to its outstanding, which includes quinn's queue, so its price rises where its queue grows. That is the K05 defect's missing signal.
- But W is still Copa's cwnd, at its 10 000 maximum (K01). (I/W)·s reads the backlog's drain time as `I · srtt / W`. Against the window the leg actually keeps outstanding (about 2 000 at c2), that is about 5× short.
- **So K05 stays DISHONEST-INPUT after E15, through K01.** K05's `depends_on` should include K01. E15's fix is necessary for K05 and K04, not sufficient. `place-fix-temperature` waits on E15, K01 and K11.

## 10. Owed before code (FORMULA-FIRST), and open

**Paper edits owed.** The paper states the opposite of the fix as shipped design:
1. `docs/fec-arq-model.md:1327-1330` says gap copies and margin repairs are not charged unless `RWM_CHARGE_RECOVERY` is set. It should say every datagram that takes a sequence is charged.
2. `:2244`, the I_i row ("charged at placement, released by ack or expiry"). It should be replaced by §5's definition and formula line, with the provenance of n_i, E_i and T_i, and the loss horizon H_i.
3. `:3261`, "neither binds at c2 or c8". That is true only on the under-read count. It should say the clamp and the filter bind during the c2 ramp once the count is honest.
4. The formula line `I_i = n_i − E_i − T_i` itself, in §5.7, before the code lands.

**Open.**
- The size of the under-read at c1s, c1d and c8. The cause is the same code, but the stored gauges cannot separate it there (§3). The `ifd=` gauge would.
- The fix's effect on the c2 ramp, the non-reliable seat and the preset neighbourhoods (§6). That needs a measured guard, not this prediction.
- Whether `symbols_sent` moves with the charge, given its t_sym reader (§6): an owner call, or its own commit. Correct the `[ACKDIAG]` module doc either way.
- The provenance or removal of the sweep horizon's 4 and 250 ms, the leak guard's ¼ and threshold, and the saturating floor (§5).
- A versus B: A now (with the guard deleted), B weighed at the hand-off gate.
- The goal-gate's "owed 2×2" (`RWM_RELEASE_1TO1` × `RWM_CHARGE_RECOVERY`) is superseded for this question. At v9 the release arm is not the defect at c2.

## Appendix: proposed E15 row (for the ledger owner)

```yaml
- id: E15
  name: "engine per-path in-flight count (PathState::in_flight)"
  area: "estimator"
  reach: "default, every cell: read by available() (active_paths, best_*_path, non-reliable source placement), spare_capacity (K04 repair clamp, place_repair_spare_path) and placement's load term (K05)"
  loc: "charge scheduler/path.rs:1114 at the 8 sequence sites: net/emit_source.rs:437->455, :515->524, :806->825; net/mod.rs:3455->3471; net/sender_phases.rs:445->453, :547->555 (always), :1054->1075 and :1139->1154 (only under RWM_CHARGE_RECOVERY, default off); release net/control_msg.rs:557/:561/:565 + :649 (WindowAck, d_expected), :258/:272/:276/:355 (per-batch Ack, merged off); sweep scheduler/path.rs:1169; leak guard net/tasks/report.rs:183-185; reset scheduler/mod.rs:404; readers scheduler/path.rs:441-444, :456-458, :467-472"
  formula: "I_i += 1 per charged datagram ; I_i -= d_expected per WindowAck ; I_i -= charges older than max(4*srtt, 250 ms) ; I_i -= I_i/4 per 2 s while I_i > cwnd ; floor 0"
  paper: "fec-arq-model.md:2244 (I_i row), :1327-1330 (recovery uncharged as design), :3261; all three owed edits (inflight-count.md §10)"
  derivation: "honest form I_i = n_i - E_i - T_i (inflight-count.md §5): n_i the BatchCounter slot, E_i the receiver's cum_expected, T_i the undetected lost tail; not in the paper yet"
  regime: "measured at c2 only (24 rows, bbr48b diag-ld): 33-37 against about 2 000 outstanding; after each store-window step the count decays at 0.90-1.07 x (retx + cod) per second (24 steps, 23 rows; pooled 1.006 over 323 ticks) and then sits on the floor"
  clamp: "saturating floor in release_in_flight (binds at the recovery rate at c2); leak guard 1/4 at I > cwnd (idle today, 1-4 cuts per c2 row once the charge is fixed); sweep floor 250 ms (binds in the first 10 s at c2). No bind gauge on any of the three"
  inputs: "DISHONEST: the SACK-gap retransmit and the NACK repair margin take a path_seq without a charge, and the WindowAck arm releases every path_seq the receiver counts, so each recovery datagram releases a source datagram's slot"
  modeswitch: "none"
  verdicts: [DISHONEST-INPUT, UNDERIVED]
  measured: "partial (c2 only)"
  gauge: "no (ifd=, rwz=, lgc=, swp= proposed, inflight-count.md §8)"
  fix_class: "input: charge every path_seq unconditionally and delete the leak guard (fix A, inflight-count.md §6); the paper edits first; alternative B (I = n - E - T directly) at the hand-off gate"
  depends_on: []
  ships_with: []
  evidence: "docs/derivations/inflight-count.md (branch inflight-diag): cause sender_phases.rs:1054/:1139 + :1071/:1150; red tests every_path_seq_is_charged_to_in_flight and ledger_closes_at_one_symbol_per_batch_with_recovery (ignored); the existing ledger model ran at 8 symbols per batch, which masks the over-release. c2 is single-path"
```
