# Implementation brief: the entrance limiter (ADR-0094, paper §6.9)

> **Status (2026-12-17):** this is the revision-2 build brief, kept for its steps and stop rules. The build differs: the rate stage ships as a user-configured rate (`rate_limit_mbit`), the target is T = q(δ)·I + κ(δ)·R_t, and interval form a is chosen. Paper §6.9 and ADR-0094 are current where they disagree.


For a Sonnet worker. Read first: CLAUDE.md (the no-mode-switch invariant, FORMULA-FIRST LAWS, "Bug fixes are branches", binid), paper §6.9, ADR-0094, and RFC 8289 §5.5–5.6 and RFC 8290 §4–4.1 (the reference pseudo-code you port).

**Revision 2 (2026-12-16, after the review of `efe2949d`, whose write-up is lost; see roadmap infra-defect-lost-evidence).**
- **What changed.**
  - The rate stage is **withdrawn**. There is no rate law to build, and the paper (§6.9, "Why the rate stage is open") records why.
  - The passive TCP-timestamp RTT (`RttTable`, the egress hook) is **dropped**, replaced by two fixed interval forms that step 0 screens.
  - The input of any later rate stage is a **count-based delivered counter**.
- **Unchanged.** The harness (commit 1) and the flow stage are as in revision 1, apart from the interval and one added sim cell.
- **What you build.** The flow stage, the constant-rate test seam and the counter gauge. You then run step 0 in the sim and register the step-0 rows on the VM.

If a stop rule fires, stop and report with the readings. Do not tune any constant or bar below.

## 0. The law (copy into the module's doc comment verbatim)

```text
   flow stage (per inner flow f, on dequeue from the flow queues)
      f      =  salted hash of (protocol, src, dst, sport, dport) into 1 024 queues; ports only for TCP and UDP
      serve:  DRR++ with quantum = the device MTU, new flows before old (RFC 8290 §4)
      I      =  one of   I_a = max(100 ms, R_t)   or   I_b = R_t + 100 ms      (chosen by step 0; same for every flow)
      R_t    =  the tunnel's round trip: admission to end-to-end ack, windowed minimum over the last 16 rounds
      T      =  q(δ)·I                                        q(δ) = (b(δ) + 1)/30   (Section 6.1, unchanged)
      CoDel(T, I) on each flow's head (RFC 8289 §5.5–5.6), sojourn from the reader's fd read, the byte rule per flow
      signal: CE if the packet is ECT(0), ECT(1) or CE (RFC 3168 §5); drop otherwise
      limit:  4 096 packets in all; on overflow drop from the head of the queue holding the most bytes (RFC 8290 §4.1)

   delivered counter (input of any rate stage; gauge only in this build)
      D(t)   =  next_expected + received_above                the count of distinct seqs received, on every WindowAck
      Δacked =  Σ inner IP bytes of the seqs D advanced over  (exact below the frontier; mean bytes per seq above it)
```

Definitions:
- **Rounds.** A round is packet-timed: round j ends when the counter D first covers a seq admitted after round j began. R_t is the windowed minimum of round durations over the last 16 rounds. Before the first round completes, R_t is undefined, and I = I_a's 100 ms (form a) or 100 ms + 0 (form b).
- **The interval during step 0.** Both forms are compiled. The test seam `ENTR_IVL=a|b` selects one for step 0. After step 0 the coordinator names one form, and you delete the other and the seam. No runtime option remains.
- **What the flow stage reads.** It reads δ only through q(δ) in T. It reads no hint and no ρ.

## 1. Base, files and interfaces

- **Base.** Branch from `github/intake-closed-loop` (`000c968c`: `memory_stack`, `StackFeed`, the `[INTAKE]` sojourn stamp, `tests/sim_support/inner.rs`, `tests/intake_law_closed_loop.rs`), merged with `github/main`. The merge touches only the roadmap and soak tools; resolve those to main's.
- **New module `raptorpath/src/tun/entrance.rs`.** It is pure and I/O-free. Time comes in as an argument, so it is unit-testable.
  - `FlowStage`: the queues, DRR++, per-flow CoDel state, the byte count, the 4 096 total and the fattest-queue drop.
  - Port CoDel from RFC 8289 §5 (`dodequeue`, `dequeue` with `drop_next`, `count`, `lastcount`) per queue. Take the file `raptorpath/src/tun/intake_law.rs` from branch `intake-law-build` (`fdd588fc`); it is not on the base. It is a checked single-queue port: reuse it per flow and replace its interval and target with I and T.
  - `RoundClock`: per admitted seq, `(admit_time, inner_bytes)` in a ring keyed by seq. It is owned by the sender task and needs no sharing. Entries leave when D covers them. It is sized like the sender store's seq ring, and it is bounded by the store cap, because nothing is admitted past it.
- **The intake path** (`tun/mod.rs`, `tun/linux/mod.rs`, `tun/windows/mod.rs`).
  - The reader task keeps the 4 096 channel only as a hand-over, carrying `(Bytes, t_read)`.
  - The producer drains every queued item into the `FlowStage` before it dequeues.
  - `read_packet` and `try_read_packet` dequeue through the stage for a stack source.
  - MemTun (`TunInterface::memory`, the Blocking source) keeps today's code path: no stage and no gauge.
  - The source kind is fixed at construction (the gauge branch's Stack/Blocking enum).
- **The constant-rate seam** (`ENTR_RATE_MBIT`, `test-seams` only). Admission from the flow stage waits for t_next.
  - t_next advances by b/A per packet, and the credit after a gap is capped at max(MTU/A, L̂).
  - The wait lives in the producer: `try_read_packet` returns `None` while t < t_next, and `read_packet` sleeps until t_next inside the producer's existing `select!` arm. Do not add a new task.
  - L̂ = `HandoffGate::terms(id).l_s()`, max over live paths.
- **The counter hook.** Read `next_expected` and `received_above` from each `WindowAck` where the sender handles it. Advance D, end rounds and feed `RoundClock`.
  - Do not use the SACK release marks (`SackMemo::mark_into`, `net/mod.rs`). They exist only at ρ = 1, and they cap at 64 ranges.
  - A seq counts once: D is monotone, and a WindowAck that reads lower than the last one (reordered on the control path) is ignored.
  - Repaired symbols are counted like received ones by the receiver already (`received_seqs`).
- **The gauge** goes in `net/diag.rs` next to `[INTAKE]` (§3).

Scope limits:
- No change to `bbr_rs`, the store law, placement, the hand-off gate, the wire format or MemTun.
- No env switch in the release path. Seams go behind `test-seams` only (§2.3).
- No TCP option parsing.

## 2. Tests (each red first; show it failing before the code)

### 2.1 Unit tests in `entrance.rs` (absolute values at fixed inputs)

- **U9, flows.** 5-tuple hashing (TCP and UDP use ports; ICMP and others use (proto, src, dst)).
  - DRR++ order with quantum = MTU: a new sparse flow is served before an old backlogged one, per the RFC 8290 §4.2 example.
  - Overflow at 4 096 drops from the head of the queue with the most bytes.
  - Per-flow CoDel reproduces RFC 8289's schedule (interval/√count, the 16·interval re-entry) on a scripted sojourn trace.
  - The byte rule is per flow.
  - CE on ECT(0)/ECT(1)/CE with a correct IPv4 checksum (RFC 1624) and the IPv6 traffic class; drop on Not-ECT.
- **U10, the interval.**
  - I_a = 100 ms at R_t = 0.05 s and = R_t at R_t = 0.15 s.
  - I_b = R_t + 0.1 s.
  - T = q(δ)·I at each preset.
  - R_t is the minimum over exactly the last 16 rounds: a 17th-oldest short round no longer counts.
- **U11, δ continuity.** T at every preset δ and ±2 % around it is continuous and monotone (q(δ)'s existing law).
- **U12, the counter.**
  - D advances by next_expected + received_above, and a lower reading is ignored.
  - Δacked sums the recorded inner bytes of the covered seqs.
  - A round ends exactly when D first covers a seq admitted after the round began.
  - With the frontier stalled behind a hole and received_above rising, D still advances and rounds still end.
- **U13, the seam's pacing.**
  - t_next advances by b/A.
  - The credit after an idle gap is capped at max(MTU/A, L̂).
  - With the seam unset, admission never waits.

### 2.2 The closed-loop sim test (`tests/entrance_closed_loop.rs`, run in CI's `sim` job)

**The harness first** (commit 1). Extend `sim_support/inner.rs`:
- **Real headers.** Data and ACK packets become IPv4/TCP with real ports and a timestamp option. TSval is the engine clock in 1 ms ticks, as Linux. The ACK echoes the TSecr of the segment that triggered it.
- **ACKs through the tunnel.** The inner receiver's ACKs go back through the tunnel: after the 60 ms outside delay, into the server engine's MemTun feed, and out of the client's `memory_stack` egress to the source.
- **A sparse probe flow.** Its own UDP ports, 64 B every 20 ms, echoed by the receiver through the tunnel. The test reads its RTT.
- **A second small TCP flow.** CUBIC, its own ports, application-limited at 1 Mbit/s.
- **Witnesses.** Keep `burst_max ≥ 10` (unpaced, ACK-clocked source).
- **Cells and length.** Auto seeds 1, 2, 3, Realtime 1, Bulk 1, all on the existing legs (`LEG0`, `LEG1`). Bulk lasts 160 s and is scored from 10 s.
- **Added in revision 2 (review MF3): one more cell, Auto seed 1, with the 60 ms outside delay on the SOURCE side.** The data waits 60 ms before it enters the client's `memory_stack`, and the ACKs return without the extra delay. It is the download topology, where the inner round trip contains a leg the tunnel never sees.

**Reference runs.** C_sim is the same-seed capacity arm (`SIM_INNER=capacity`). The bar is 0.89 × main's ratio, where main's ratio (bulk goodput / C_sim) is re-read on the extended harness in commit 1. It read 1.02 before the harness change, which gives 0.908 × C_sim. "base" is the probe flow's idle RTT before the bulk starts (base50, base95).

Assertions, all absolute, from the test side unless marked. They are run in step 0 with the seam set:

| id | assertion | red on |
|---|---|---|
| (A) delay | the sparse probe's RTT p50 ≤ base50 + 50 ms, p95 ≤ base95 + 100 ms | main (no entrance) |
| (B) goodput | the bulk flow's in-order goodput ≥ 0.89 × main's ratio × C_sim | the seam at 0.85 × C_sim (shows the bar can fail) |
| (C) isolation | the small TCP flow's goodput ≥ 0.98 × its 1 Mbit/s and its RTT p50 ≤ base50 + 50 ms; engine witness: sojourn p99 of dequeues from the new-flow list ≤ MTU/A + L̂ + 1 ms while the bulk flow's sojourn p50 ≥ T/2 | main, and the single-queue seam (`ENTR_ONE_QUEUE=1`) |
| (E) underload identity | ONE paced flow at 0.5 × C_sim (no probe flow, no second flow), seam unset: the delivered packet sequence and the engine's decision trace equal commit 1's for the same seed (capture the fingerprint on commit 1 and store it in the test); `sig` = 0. A second cell with all three flows at underload asserts per-flow order and `sig` = 0 only | — (green from the start) |
| (H) pacer | with the seam at A and a backlog: achieved admission / A ≥ 0.97 over every second (SF1) | — |

(D) outage, (F) executes and (G) estimator belonged to the withdrawn rate stage and are not written.

### 2.3 Test seams (`test-seams` feature only)

- `ENTR_RATE_MBIT`: a constant admission rate. Used by step 0 and by (B)'s red run.
- `ENTR_RATE_SHAPE=probe`: with `ENTR_RATE_MBIT`, admit at 1.125 × the rate for one round in eight. Step 0's probe-shaped arm.
- `ENTR_IVL=a|b`: the interval form, until step 0 picks one.
- `ENTR_ONE_QUEUE`: used by (C)'s red run.

Each seam prints a witness line when set. The release binary must not contain them; the pattern in `test_seams.rs` shows how.

### 2.4 Guards that must stay green

- **Sim goldens.** The existing sim golden fingerprints and decision pins, with no `GOLDEN_CAPTURE` (MemTun is untouched).
- **Deny lists.** `tests/rho_deny_list.rs` and `tests/hint_deny_list.rs` must not grow.
- **The visualizer.** The visualizer gates in `build_visualizer.sh`.
- **Lint and tests.** `cargo test` and clippy as CI runs them.

## 3. The gauge

`[ENTR]` is printed once per second under `RWM_DIAG`, on the stack source only:
- **Flow stage:** `flows sparse ovf dropping sig mark drop ep nostarve ivl_us ivl_rt tgt_us soj_sparse_p50_us soj_sparse_p99_us soj_bulk_p50_us soj_bulk_p99_us`. Here `ivl_rt` is the share of dequeues where form a's max picked R_t.
- **Counter:** `d_mbit` (delivered inner IP bytes per second from D), `rt_ms` (R_t), `rounds`.
- **Seam:** `seam_mbit`, `achieved_mbit` (admission over the backlogged time), `window_mbit` (admission over the whole window), `backlog_us` and `bind_frac` (= backlog_us / window, the shaper's bind fraction), `backlogged` (1 if the stage never ran empty in the window, so one empty poll zeroes it; read `bind_frac`), `tau_bind`.
- **Kept:** `chan_full ring_drop rd_batch`.

Add one startup line naming the source kind (`entrance=stages` or `entrance=blocking`). It is the off-Bulk session's witness.

## 4. Steps, commits and stop rules

1. **Commit 1, the harness** (§2.2, including the source-side cell), the seams' plumbing, and red runs of (A) and (C) on today's intake. Report the readings, and main's ratio on the extended harness.
2. **Commit 2, the flow stage, the counter, the gauge and the seams.** U9–U13 green, and (E) and (H) green.
3. **Step 0, the screen in the sim.** Run T5 with these arms:
   - the seam at 0.85, 0.90, 0.93, 0.95 and 1.00 × C_sim, each with I_a and with I_b, on Auto seeds 1–3 and the source-side cell;
   - Bulk 1 and Realtime 1 at 0.90 with both forms;
   - one probe-shaped arm (`ENTR_RATE_SHAPE=probe` at 0.90).
   Report for each arm: goodput / C_sim, the probe's RTT p50/p95, the small flow's numbers, `sig/ep`, `soj_bulk` and the in-tunnel queue (`[QCC]` qsr − qrt per path).
   - **Stop rules** (report, do not pick):
     - no setting meets (A), (B) and (C) together on all three Auto seeds;
     - (A) and (B) are met only at 0.95 or above;
     - the two forms differ by more than 0.02 in goodput on the source-side cell.
   - The coordinator chooses the form, then you delete the other and `ENTR_IVL`.
4. **Commit 3, the registration tooling.** Teach `tools/soak` (the CAKE session's `cake-driver.sh` pattern, scratchpad `cake-rows-vm/` (raw data not kept)) to run arms C0 and E (this branch with `ENTR_RATE_MBIT` from a test-seams build) and to summarise `[ENTR]`.
   - The release binary of this branch has no rate stage, so its D4 rows are expected to read like main's in-tunnel delay, with flow isolation.
   - The commit that changes the release binary carries `binid: expected-change entrance flow stage (ADR-0094)`.
5. **The roadmap.** Do not edit `docs/roadmap/nodes.yaml` unless your coordinator says so. Put node changes in your report.

Do not merge. Push only if your brief from the coordinator says so.

## 5. Registration (kernel-TUN VM; one session, this change alone)

- **Rig.** The CAKE session's: the clean VM on the soak topology (p0 20 Mbit/s 20 ms one way, p1 10 Mbit/s 40 ms), idle ping 42 ms, 120 s rows.
- **Arms.**
  - C0 is main at the merge base.
  - E is this branch with the seam at 22.5 Mbit/s: CAKE F075's rate, with the engine's own flow stage in place of CAKE.
  - E93 is the seam at 23.3 Mbit/s (0.93 × 25.06, the unmeasured gap).
  - F is this branch's release build (the flow stage, no rate).
- **n and statistic.** n = 6 per arm per row, interleaved; the median of 6 against the median of 6, plus the per-run range.
- **Hygiene.** As the intake brief §5.1 (`law-intake-delta-seat`).
- **Register for every row and arm:**
  - admission / C0's delivered inner-IP rate (C0 goodput × 1 196/1 144);
  - the paths' netem backlog, against CAKE's anchors (F075 173–328 packets; main 302; F085 887);
  - `sig/ep`, `soj_bulk`, `soj_sparse`.

| row | preset | prediction for E | prediction for F | C0 reference (CAKE session, n = 2) |
|---|---|---|---|---|
| U2 | Auto | ping p50 within ±5 ms of C0, goodput within ±1 % | as E | 64 / 92 ms, 17.9 |
| S1 | Auto | as U2 | as U2 | 42 / 76 ms, 6.0 |
| D4 | Auto | ping p50 ≤ 92 ms, p95 ≤ 200 ms; goodput ≥ 0.89 × C0 | ping like C0 (no rate stage); probe flows isolated (D4P) | 592 / 1 108 ms, 23.8 |
| D4 | Realtime | as D4 Auto; T is 0.75× Auto's | reported | not measured (new C0 rows) |
| D4 | Bulk | as D4 Auto; T is 1.5× Auto's | reported | not measured (new C0 rows) |
| D4-nots | Auto, client `tcp_timestamps = 0` | as D4 | reported | not measured; prices the no-timestamp case, which this interval form covers by construction |
| R1 | Auto | as D4 | as D4 | 564 / 1 168 ms, 23.7 |
| D4P | Auto | probe udp and tcp p50 ≤ 92 ms, p95 ≤ 200 ms | probe flows p50 ≤ C0's in-tunnel delay + 50 ms; `sparse` ≥ 0.9 of the probes' dequeues | probes 294–323 / 712–737 ms |
| O1 | Auto, p0 dark 30 s | ping p95 ≈ C0's (a fixed rate cannot follow; CAKE's O1 read 2.4 s at every rate) | as E | 69 / 2 466 ms, 15.5 |

Rules fixed before reading:
- **A miss is a miss.** Read it against the gauges that name the cause.
- **E misses D4 with `soj_bulk` small and the netem backlog above F075's.** The delay is inside the tunnel at a rate CAKE held: a flow-stage or seam defect (check `achieved_mbit` / `seam_mbit`).
- **E meets D4 and E93 does not.** The operating point lies in (0.90, 0.93). This is the anchor the rate stage's derivation needs.
- **U2 or S1 out of identity.** A code defect. Stop.

**The off-Bulk core session** (`docs/derivations/guard-offbulk.md`). It uses the identity variant: core stages A, R, P and M on MemTun, CAND = F against BASE = C0, at the form's n and statistic.
- **Prediction.** PASS, two-sided.
- **Witness on every row.** `entrance=blocking`.
- **ACTS.** It comes from the kernel-TUN rows above.

## 6. What to report

- The commits.
- The red runs before each green one.
- The step 0 table.
- The VM table with the registered witnesses.
- Every stop rule that fired.
- What you settled yourself.
- Anything in the code that contradicts this brief: the WindowAck handling site, the source-kind enum, the producer's `select!`.
