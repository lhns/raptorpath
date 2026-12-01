# The engine's in-flight count (ledger E15): why it reads about 35, and the fix

Roadmap node `model-fix-inflight-count`. Diagnosis from source and stored ledgers only; no engine change (engine freeze until plan 69 ends). Source lines are at `github/main` 52933d56. Stored rows: `docs/l1-raw/bbr48b/diag-ld-full.tgz` (the §48b `[DIAG]` logs behind `handoff/q3_out.txt` and `q3b_out.txt`).

## 0. Short answer

- **The cause is on the charge side, not the release side.** Two recovery channels in `serve_gaps` take a per-path sequence number but skip the in-flight charge:
  - the SACK-gap retransmit: sequence at `net/sender_phases.rs:1054`, charge only under `RWM_CHARGE_RECOVERY` at `:1071-1076`;
  - the NACK repair margin: sequence at `:1139`, charge only under the same gate at `:1150-1155`.
  - `RWM_CHARGE_RECOVERY` ships off (`gates/scheduler_gates.rs:292-294`).
- The receiver counts every per-path sequence into `cum_expected` (`net/mod.rs:3757-3800`). The sender's WindowAck arm releases `d_expected` per ack: `d_received` at `net/control_msg.rs:565` (via `Scheduler::ack`, `scheduler/mod.rs:364`) plus `d_expected − d_received` at `:649`. So each uncharged recovery datagram, once acked or counted lost, releases one slot that a source datagram paid for.
- The count loses one slot per recovery datagram. It only recovers when it hits zero, because `release_in_flight` saturates there (`scheduler/path.rs:1133`), and that happens only when the path drains. At c2 the store stays full (2 048 of 2 048) and the path never drains. So the count sits on its floor, and the 30-40 it reads is what was sent since the last ack pushed it back to zero.
- Measured on the 24 stored c2 rows (BASE and CAND, two seeds, six repeats):
  - after each store-window step, the count falls at the recovery send rate. On 24 steps in 23 rows, the decay rate is 0.90-1.07 times the rate of retransmits plus coded repairs (§4.1);
  - between steps the count sits on its floor on every row (§4.2).
- **The fix:** charge every datagram that takes a sequence number, unconditionally. The honest count is `n_i − E_i` (§5). Two red tests are on this branch as ignored tests (§7).

## 1. Premise check: c2 is one path

The node's plain text says "about 2 000 symbols are outstanding at two paths (c2 cell)". The c2 rows are single-path:
- every c2 driver header reads `mode=single ... A=c2 B=c2`;
- every `[DIAG]` line has `np=1` and a single `dgq0[...]` block;
- the qdisc is one netem leg: 5 ms ± 3 ms, Gilbert-Elliott p = 1.3 %, 100 Mbit.

"c2" names the netem profile, not a path count. This also rules out every cross-path explanation, including the wire-v8 `batch_seq` contamination the gate doc describes (`gates/scheduler_gates.rs:233-239`), already fixed by v9.

## 2. The count: what it is, who writes it, who reads it

`PathState::in_flight: u32`, one per path (`scheduler/path.rs:14`), with a FIFO charge log `in_flight_log` (`:54`).

**Unit.** One unit per symbol charged. Every window-mode datagram carries exactly one symbol (`SymbolBatch::new(vec![sym], ...)` at every send site), and the receiver prices a gap as `gap × received` with received = 1 (`net/mod.rs:3786-3787`). So symbols, datagrams and per-path sequences are the same count here. They would diverge on a multi-symbol batch, and no window send site builds one.

**Writers (charge, +1 per datagram), all at hand-off to the transport, before quinn's queue.** These are every non-test `send_symbol(`, `send_symbols(` and `SymbolBatch::new(` call in the crate (`transport/quic.rs:820` wraps a caller's `seqs`):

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

**Writers (release):**
- WindowAck arm, the one that runs under `RWM_ACK_MERGE` (default on; the per-batch `Ack` is suppressed at `net/receiver.rs:2143`). It releases `d_received` (`control_msg.rs:557`, `:561` or `:565`) and then `d_expected − d_received` (`:649`). Together that is `d_expected` per ack, from the cumulative counter diff `ack_merge_counter_delta` (`scheduler/path.rs:370-384`), which is robust to ack loss and reordering.
- Per-batch `Ack` arm (`control_msg.rs:258`, `:272`, `:276`, `:355`): the same pair; inactive under the merge.
- Time sweep `expire_in_flight` (`scheduler/path.rs:1169-1195`): pops charges older than `max(4 × srtt, 250 ms)`. It is called from the report task (`net/tasks/report.rs:182`), the `[DIAG]` report for unsaturated paths (`net/diag.rs:539`) and the brake (`net/mod.rs:2407`, off by default).
- Leak guard: `in_flight -= in_flight / 4` when `in_flight > cwnd` (`net/tasks/report.rs:183-185`).
- Reset to 0 on path recovery (`scheduler/mod.rs:404-405`).

**Readers:**
- `expected_delivery_load_at`, placement's E_i = (I_i/W_i)·s_i + (½ + ε_i)·wire_i (`scheduler/path.rs:441-445`; ledger K05), through `place_e` (`scheduler/place.rs:273-276`). That feeds `place_costs` (`:321`) and the `[ETA]` prediction stamp (`:421`).
- `available()` = cwnd − I (`:456-458`). Its readers:
  - the saturation filter `active_paths()` (`scheduler/mod.rs:226-232`; ledger K04), read by the `[DIAG]` `np_act=` gauge (`net/diag.rs:532`) and the `[SF]` gauge (`net/sender_phases.rs:173`);
  - `best_source_path`, `best_repair_path`, `best_repair_path_avoiding` and `redundant_source_path` (`scheduler/mod.rs:493`, `:514`, `:529`, `:555`). These serve source placement when the window is not reliable (`net/emit_source.rs:367`) and repair placement (`:803`, `sender_phases.rs:981`, `:1131`);
  - `Scheduler::schedule` (`scheduler/mod.rs:277`), which no production path calls.
  - Reliable source placement does not read it: `place_symbol` prices every active leg (`scheduler/place.rs:387`), and `cwnd_full` exists only under the brake (`net/mod.rs:2429`, off by default).
- `spare_capacity()` = (cwnd − I)/I (`:467-472`). It is read as the repair clamp `flat_rate = window_rate.min(spare)` (`net/emit_source.rs:574-580`; ledger K04, through `Scheduler::spare_capacity`, the minimum over legs) and by `place_repair_spare_path` (`scheduler/place.rs:119-124`).
- Gauges: `[DIAG] infl=` (`net/diag.rs:542-545`), `PathStats::in_flight` (`control_msg.rs:364`, `:660`; `net/copa_feed.rs:137`), and the brake (`net/mod.rs:2408`, off by default).

## 3. The cause

1. The recovery sites take a sequence: `let seqs = batch_counter.next(nack_path);` (`sender_phases.rs:1054`) and `batch_counter.next(margin_path)` (`:1139`). Then they hand the datagram to quinn.
2. Their charge sits behind `if crate::scheduler::charge_recovery_active()` (`:1071`, `:1150`), which is false by default.
3. On the receiver, `PathBatchTracker::record` counts that sequence like any other: it adds `gap × 1` to `total_expected` and 1 to `total_received` (`net/mod.rs:3780-3799`). Both ride the next WindowAck as `cum_expected` and `cum_received` (`net/receiver.rs:2036-2037`).
4. On the sender, the WindowAck arm releases `d_expected` (`control_msg.rs:565` plus `:649`). That includes one for each recovery datagram, which was never charged. `release_in_flight` pops the oldest charge (`scheduler/path.rs:1132-1147`), which belongs to a source datagram still in flight.
5. The count therefore drifts low by one per recovery datagram. The drift is cumulative: nothing gives the slot back. The only reset is the saturating floor, because a release larger than the count is thrown away (`path.rs:1133`). The count recovers to the truth only after the path's outstanding data has drained to about zero.

**Why about 35 at c2.**
- At c2 the store is full on every line after the first ten seconds (median window 2 048/2 048). The path is paused on 64-73 % of each 250 ms tick, and recovery runs at about 250 datagrams/s (2.5 % of the 9 500-9 600 source symbols/s, at 1.3 % link loss). The outstanding never drains, so the count never recovers.
- The deficit outruns the true outstanding (about 2 000) within a few seconds of each window step. From then on every ack burst drives the count to zero.
- The 30-40 a tick reads is what the sender emitted since the last ack floored the count. It measures the phase between ack bursts and send bursts, not any outstanding quantity. *Inference, not measured:* the size matches one or two emit bursts (mean `eb_depth` 21 symbols on BASE s42 r1); no gauge shows the sub-tick floor touches.

**Why c1s, c1d and c8 read higher (not decomposed).** *Inference, not measured:* there the path probably drains often enough to reset the floor:
- c1s and c1d run 1 Gbit with a 1 ms delay, so the RTT falls to 5-20 ms when quinn's queue empties;
- c1s sends recovery at about 100/s against 86 000 source/s.

The store-outstanding gauge `sout=` is not the wire outstanding at those cells (at c8 it reads 25 000-78 000, the whole retention store), so the reconstruction in §4 cannot be run there. The cause is the same code path at every cell. How large the under-read is at c1 and c8 is not shown here.

## 4. Evidence from the stored rows

The scripts and their outputs are committed beside the §48b ones in `docs/l1-raw/bbr48b/handoff/`: `e15_trans.py`, `e15_fit.py`, `e15_recon.py` and `e15_ramp.py`, each with an `_out.txt`. Each takes a glob over the extracted `diag-ld-full.tgz` logs, run from the extraction directory, e.g. `python e15_trans.py "diag-ld/c2-100@def-*-c.log"`.

**Counters.**
- Retransmits are `retx=` (the SACK-gap channel, `dg.diag_retx`).
- The margin repairs land in `cum=.../cod/...` (`total_repair_symbols`, via `record_correction(Coded, ..)` at `sender_phases.rs:1161`). `cod` also holds the charged taper corrections and requested repairs.
- So `retx` and `retx + cod` bracket the uncharged count from below and above.

**4.1 The decay after each store-window step (`e15_trans_out.txt`).**
- When the store window steps up (Δ`sout` > 500 between ticks), the sender refills and the count jumps to the new outstanding. That is the one moment the count is honest.
- It then falls to the floor at a constant rate while the store stays full. That rate, against the recovery rate over the same lines:

| c2 rows | steps | count at peak | time to the floor | decay rate | retx rate | retx + cod rate | decay / (retx + cod) |
|---|---|---|---|---|---|---|---|
| BASE (12 rows) | 11 | 865-1 379 | 2.8-5.5 s | 238-314 /s | 206-307 /s | 235-349 /s | 0.90-1.03 |
| CAND (12 rows) | 13 | 750-1 412 | 2.5-5.5 s | 217-370 /s | 203-336 /s | 230-377 /s | 0.94-1.07 |

- BASE s42 r3 has no step above 500. BASE s7 r6 steps over two consecutive ticks (765 → 1 529 → 2 048), which the script prints as two lines of one transient; CAND s42 r1 has two real steps (t = 0.8 s and 10.3 s).
- One example, BASE s42 r1, after the window steps from 976 to 2 048 at t = 10.5 s:
  - the count falls from 1 379 to below 100 in 5.5 s, at 238/s;
  - retransmits run at 206/s, and retransmits plus coded repairs at 235/s;
  - the store outstanding is flat at 2 048.

**4.2 Between steps (`e15_fit_out.txt`, `e15_recon_out.txt`).**
- *Flat-outstanding pairs, all 24 rows.* Over consecutive lines where the count is above 100 at both ends and `sout` moved by 20 or less, the fall in the count is 0.93-1.20 times the retransmit count. 15 of 24 rows land inside the [retx, retx + cod] bracket. These pairs are mostly the transients of §4.1 again.
- *Reflected walk.* Let O(t) be `sout` and U(t) = `retx + cod`. The floored count is the reflected walk `I(t) = X(t) − min(0, min over s ≤ t of X(s))` with X = O − U.
  - It predicts the floor (0) at almost every c2 tick.
  - Observed medians are 30-40, with |observed − predicted| < 100 on 88-100 % of lines in all 24 rows.
  - This only says the count is small where the walk says it should be on the floor. The transients of §4.1 are the real test.
- At c1s the walk fails (median error 166-976, rows appended to `e15_recon_out.txt`). c2 is the only cell claimed.

**4.3 What is ruled out.**
- *Time expiry releasing a slot twice* (expired first, then acked). The horizon is `max(4 × srtt, 250 ms)`. srtt is Copa's echo-fed srtt (`copa_wire=false` in both arms' logs), about 200-213 ms at c2, so the horizon is 800-850 ms. Charge-to-ack time is the echo RTT, about 205 ms, four times below it. This term is negligible at c2.
- *Leak guard.* It needs `in_flight > cwnd`. With the count on its floor, that never happens after the first second (cwnd 250-2 000 during the ramp, 10 000 after it).
- *Path-recovery reset.* No `path timed out` line in any c2 log.
- *Cross-path gap contamination.* c2 is one path (§1), and v9 keys the gap per path.
- *Ack loss.* The counters are cumulative and diffed (`path.rs:370-384`), so a lost WindowAck only delays its release.
- *Quinn's drop-oldest queue.* A dropped datagram was charged, and its gap is counted on the next arrival, so it is released once. Balanced.
- *Unit mismatch.* All window batches are one symbol (§2).
- *The release arm releasing more than `d_expected`.* `LossCredit::apply` (`control/estimator.rs:41-50`) returns `expected` unchanged and caps `received` at it, so the two WindowAck releases add up to exactly `d_expected`.

## 5. The formula the laws need

The paper's sentence (§5.7, E15 `paper:`): "datagrams of path i sent and not yet acknowledged or declared lost". As one expression:

```text
I_i(t) = n_i(t) − E_i(t)
```

- `n_i`: datagrams handed to the transport on path i, i.e. per-path sequences taken.
  - Provenance: measured. It is the sender's own counter, the `BatchCounter` dense slot for path i (`net/mod.rs:3686-3697`), incremented once per hand-off.
  - Unit: datagrams, equal to symbols for window batches.
- `E_i`: path-i sequences at or below the highest one the receiver has seen, as of the latest WindowAck the sender applied. These are arrived or counted lost.
  - Provenance: measured. It is the receiver's `PathBatchTracker::total_expected` (v9, keyed on `path_seq`), carried as `cum_expected` and held on the sender as `PathState::ack_cum_expected`.
  - Unit: datagrams.
- Shape: per path, order 1 in the path count, never negative, and exact by telescoping. It counts quinn's queue as well as the wire, because the charge is taken before quinn's queue. That matches `sender-queue-law.md` §3's `infl_vs_out` truth, Σ(F/s + B).
- No constant, no clamp, no δ, ρ or hint input.

**The charge ledger equals this formula iff two things hold:**
- (a) every sequence taken is charged, so Σ charges = n_i;
- (b) no charge is swept by time and then also released by its ack.

(a) is false today, and that is the defect. (b) holds at c2 by about 4× margin (§4.3); a gauge is owed where it is tighter (§8).

**Two edges of the formula as written:**
- *Lost tail.* Datagrams lost after the highest one seen stay counted until a later datagram on the path arrives. Under steady flow that is within one RTT. On an idle tail the time sweep still has to clear them, so the sweep stays in the fix.
- *First datagram.* The tracker's first arrival adds `received`, not `path_seq + 1` (`net/mod.rs:3782`). If the first k datagrams on a path are lost, E_i stays k low for the whole connection, and I_i over-reads by that constant. It is bounded by the leading losses, a few datagrams at most.

## 6. Fix design

**Recommended (A): charge every sequence, unconditionally.**
- Delete the two `if charge_recovery_active()` guards around the charges at `sender_phases.rs:1071` and `:1150`. Better, fold the charge into the sequence: one helper that takes the sequence and charges the path. It would be the only caller of `BatchCounter::next` in `net/`, so a new send site cannot inherit the exception (the comment at `net/mod.rs:3464-3467` already states that rule in prose).
- Then retire `RWM_CHARGE_RECOVERY`. Deleting a gate touches the forwarding audit, the `[GATES]` echo test (`gates/tests.rs:60`, `:270`), the harness forward list and the parse witnesses (`docs/l1-raw/s45/gate_inventory.md`, "Findings").
- History: this arm was never refuted. Goal-gate (ac1aed1, line ~31932, 2026-08-18) recorded NEEDS-MORE because its pacer term was inert with `RWM_CC_PACE=0` and the battery could not attribute it within its composition. That was before wire v9 (2026-09-30), when the v8 cross-path over-release dominated the ledger.
- This makes the existing ledger equal §5 at c2. It keeps the charge log and the time sweep.

**`symbols_sent` has the same hole at the same two sites.** The arm moves it together with the charge (`sender_phases.rs:1078-1080`, `:1156-1158`). Its readers:
- the operating send-rate estimate behind T_arq's t_sym (`net/tasks/report.rs:66-75`, whose comment says it counts "wire slots of the send process");
- `PathReport` monitoring (`report.rs:208`);
- the `[ACKDIAG]` reconciliation `sent` (`net/ackdiag.rs:596`). Its module doc (`ackdiag.rs:31-34`) says `symbols_sent` is "incremented at every wire handoff, source, repair and retransmit alike", which is false in the default arm;
- `RWM_LOSS_SENT_TRUTH` (off).

Moving it changes t_sym by the recovery share (about 2.5 % at c2). That is a separate behaviour change with its own reader, so it goes in its own commit with its own witness, or is left for the owner. The in-flight fix does not need it.

**Alternative (B): compute §5 directly.**
- `I_i = n_i − ack_cum_expected_i`, plus the time sweep for the idle tail.
- This retires the charge log's role as the ledger and both release arms. Each term has one writer by construction, and the `RWM_RELEASE_1TO1` question goes away with them.
- It is a larger change, and it needs the first-datagram edge fixed on the receiver (§5).
- Worth weighing at the hand-off gate (plan 69 and after). There `sender-queue-law.md` §2.6-2.7 replaces I/W in K04 and K05 with B_i/β_i anyway, and the send gate is the count's main remaining reader.

**What the fix changes, and what its guard owes.**
- **Behaviour: the fix changes c2 during the ramp.** Copa's cwnd climbs from about 250 to 10 000 over the first 10-19 s of each c2 row, while the store outstanding is 450-2 000.
  - `e15_ramp_out.txt`: on 17-35 % of c2 lines (t ≥ 1 s, all 24 rows), `sout` ≥ cwnd. The count reads ≥ cwnd on 0 % of them today.
  - `sout` includes retained holes, so it is an upper bound on the honest count; the share is an upper bound too.
  - On those lines an honest count gives `available()` = 0 and `spare` = 0. Proactive taper repair is then clamped to zero (`flat_rate = min(window_rate, 0)`, `emit_source.rs:580`, and the taper budget's `spare` argument, `:586-591`). `best_repair_path` and its siblings find no leg and fall back to the caller's path. `np_act=` reads 0.
  - Source placement in the reliable window does not change (§2).
  - **So today's under-read is what holds the repair clamp open during the c2 ramp.** At c1d the window already binds on 20-24 % of lines and would bind more. Not predicted here.
- **Binary.** The release binary changes: a `binid: expected-change` line is needed (ADR-0082).
- **Guard.** The change moves the repair clamp and repair placement, and Bulk rows send almost no proactive repair (24-32 coded/s at c2). So the guard needs off-Bulk stages with execution witnesses (CLAUDE.md: no engine merge on a Bulk-only guard), and a ramp-phase readout of the clamp's bind fraction. All 96 stored rows are Bulk.
- **Wasm.** The wasm model is untouched, so no golden re-capture.

## 7. Red-first tests (on this branch, `#[ignore]`d, in `raptorpath/src/net/tests.rs`)

**Test 1, `every_path_seq_is_charged_to_in_flight`, runs against the engine's own source.**
- It is a source pin, in the style of `rate_law_feedback_leg_is_the_open_loop_budget` (`control/fec_rate/tests.rs:963`), because `serve_gaps` has no unit to call.
- For each of the 8 `batch_counter.next(` sites in `emit_source.rs`, `sender_phases.rs` and `net/mod.rs`, the text up to the next `charge_in_flight(` must not contain `charge_recovery_active()` and must not take another sequence first.
- Run in Docker on this branch: it fails today on `sender_phases.rs` 1054 and 1139, and on those two sites only. It passes under fix A. Under the helper form, the site count in the first assert drops to the helper's one site and is edited with it.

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
- Why the existing ledger tests pass while the wire is broken: `xpath_ledger_model` (`net/tests.rs:4256`) already models the uncharged recovery channel. But every caller runs it at 8 symbols per source batch. A lost 8-symbol batch followed by a 1-symbol recovery batch is priced `gap × 1 = 2` instead of 9. That under-release of 7 offsets the recovery over-release, which is why `charge_recovery_closes_the_un_metered_wire_and_composes_with_the_release` asserts `releases_wasted == 0` on the shipped arm.
- The engine sends one symbol per batch, where the gap prices exactly and nothing offsets.
- This test runs the same model at 1 symbol per batch. It is single-path and c2-shaped: 1.3 % loss, two recovery datagrams per drop, a 500-datagram window. The charge parameter is the resolved shipped gate, so the test turns green when the default charges.
- It is a model, not the engine. Test 1 is the engine check. This one pins why the model said "closed".
- If fix A deletes the gate, this call to `charge_recovery_active()` stops compiling: replace it with `true` (or drop the parameter) in the same commit.
- Run in Docker on this branch: red today, with 1 586 releases landing on an empty count (exactly the recovery datagrams: wire 61 586, charges 60 000), the count on its floor at 70 % of acks, and a mean of 71 against a true window of 498. The same model reads the c2 shape. With `RWM_CHARGE_RECOVERY=1` it passes.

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

**Owed with the fix (not written here; it needs an instrument change):**
- A lossy in-process loopback in the style of `tests/ackdiag_repair_recon.rs` (`RWM_L0_NETEM=c3`, one path, Bulk). At quiesce it asserts per path `cexp ≤ charged`: the receiver cannot count more datagrams on a path than the sender charged. Today `cexp` exceeds the charge by the recovery count.
- The gauge does not hold `sent` or the charge total in `AckTotals` (it reads `symbols_sent` only at report time, `ackdiag.rs:593-597`). The test needs that field added first, observation only.
- This is the execution witness that the recovery channels fired (MEASUREMENT DISCIPLINE rule 1).

## 8. Gauge

Two per-path `[DIAG]` fields, observation only, under `RWM_DIAG`:
- **`ifd=<I_i>/<n_i − E_i>`**: the count beside §5's closed form. It needs read accessors for the `BatchCounter` slot and `ack_cum_expected`.
  - Predicted today at c2: about 35 against about 2 000.
  - After fix A: equal, except for the lost tail and any time-swept-then-acked charges. A negative gap would show the second term.
- **`rwz=<binds>/<calls> m=<mass>`**: the saturating floor in `release_in_flight` (`path.rs:1133`) as a clamp with its bind fraction (CLAUDE.md: every clamp gets one). It counts the release calls where `n > in_flight` and the mass thrown away.
  - Predicted today at c2: the mass grows at the recovery rate, about 230/s.
  - After the fix: about 0.

`sender-queue-law.md` §3's `infl_vs_out` (the count against Σ(F/s + B)) is the external check. After the fix it should read about 1 at c2, where Σ(F/s + B) is about 1 900-2 030.

## 9. What K04 and K05 read after the fix

**c2, where the numbers exist** (one path, cwnd at 10 000, I about 2 000 instead of about 35):
- **K04 after the ramp:** spare = (10 000 − 2 000)/2 000 ≈ 4.0, against about 285 today (q3 median 243 / 212). The clamp `min(window_rate, spare)` compares it with a repair fraction of about 0.003 (32 repair/s against 9 500 source/s), so it does not bind. `available()` = 8 000 > 0.
- **K04 during the ramp:** the clamp and the saturation filter bind on up to 17-35 % of c2 lines (§6), where today they bind on none.
  - So K04's DEGENERATE verdict ("never binds at the paced loads", `rate-spare-clamp-verdict`) was measured through this count. Part of it is E15's artifact. The verdict should be re-read after the fix, with the bind fraction split by ramp and steady state.
  - After the ramp the clamp's slack comes from Copa's cwnd at its 10 000 maximum (K01), not from E15.
- **K05 load term** (I/W)·s = 0.2 × about 205 ms ≈ 41 ms, against about 0.7 ms today. The wire term (½ + ε)·wire is about 58 ms, so the load term becomes a real share of the price. At c2 there is one leg, so placement has nothing to choose and the price changes no decision.

**c8 (two legs, not reconstructed here).**
- The direction: the loaded leg's I rises to its outstanding, which includes quinn's queue, so its price rises where its queue grows. That is the K05 defect's missing signal.
- But W is still Copa's cwnd at about 10 000 per leg (K01). So (I/W)·s still under-reads the drain time by about W divided by the leg's real window. *Inference:* against `bbr_rs`'s window (Σ about 404 at c8, about 227 at c2, `sender-queue-law.md` §1.3), that is a factor of about 25-45.
- **So K05 stays DISHONEST-INPUT after E15, through K01.** E15's fix is necessary for K05 and K04, not sufficient. `place-fix-temperature` waits on both E15 and K11/K01.

## 10. Open

- The size of the under-read at c1s, c1d and c8: the cause is the same code, but the stored gauges cannot separate it there (§3). The `ifd=` gauge would.
- The fix's effect on the c2 ramp (§6): the repair clamp and repair placement change on up to a third of c2 lines. It needs a measured guard, not this prediction.
- K04's DEGENERATE verdict is partly an E15 artifact (§9) and owes a re-read after the fix.
- The `[ACKDIAG]` module doc claims `symbols_sent` counts every hand-off (§6). It is false in the default arm and should be corrected with the fix.
- Whether `symbols_sent` moves with the charge, given its t_sym reader (§6): an owner call or its own commit.
- A versus B: the recommendation is A now, with B weighed at the hand-off gate.
- Paper: §5.7's I_i sentence needs the formula line of §5, with its provenance, before the code lands (FORMULA-FIRST).
- The goal-gate's "owed 2×2" (`RWM_RELEASE_1TO1` × `RWM_CHARGE_RECOVERY`) is superseded for this question. At v9 the release arm is not the defect at c2, so the charge alone closes it.
