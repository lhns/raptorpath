# Implementation brief: the entrance limiter (ADR-0094, paper §6.9)

For a Sonnet worker. The design is settled. Do not tune ε, p, the 8-round window, the 100 ms fallback or any bar below. If a step's stop rule fires, stop and report with the readings. Read first: CLAUDE.md (the no-mode-switch invariant, FORMULA-FIRST LAWS, "Bug fixes are branches", binid), paper §6.9, ADR-0094, and RFC 8289 §5.5–5.6 and RFC 8290 §4–4.1 (the reference pseudo-code you port).

## 0. The law (copy into the module's doc comment verbatim)

```text
   rate stage (one per tunnel, on admission into the producer)
      s_j    =  Δacked_j / max(Δsend_j, Δack_j)            the rate sample of the packet whose ack closes round j
      s_probe = the same sample for the last packet admitted in a probe round   (its flight is the probe round; it arrives one round later)
      Ĉ      =  max { s_j, s_probe of the last 16 rounds that were not source-limited }   (+ a source-limited sample that exceeds Ĉ)
      A(t)   =  (1 − ε)·Ĉ·(1 + p·π(t))                      π(t) = 1 while the admitted packet is in a probe round, else 0
      A(t)   =  +∞  before the pipe is full                   (no valid Ĉ; the session starts cold)
      ε      =  1/10 ,  p = 1/4

      round:  packet-timed; round j ends when a packet admitted after round j began is acked (SACK or cumulative)
      probe:  every 8th round once the pipe is full; a source-limited probe round is repeated in the next round;
              when s_probe arrives, the next round probes again  ⇔  s_probe ≥ (1 − ε)·A_probe
      full:   three consecutive non-source-limited rounds in which Ĉ grew by less than 25 %
      admit:  a packet of b bytes leaves the flow queues at t ≥ t_next ;  t_next ← max(t_next, t − τ) + b/A
              τ  =  max( MTU/A , L̂ )                         the credit a late producer turn may use

   flow stage (per inner flow f, on dequeue from the flow queues)
      f      =  salted hash of (protocol, src, dst, sport, dport) into 1 024 queues; ports only for TCP and UDP
      serve:  DRR++ with quantum = the device MTU, new flows before old (RFC 8290 §4)
      R̂_f    =  max of the flow's inner-RTT samples over the last 16 rounds;  100 ms if the flow has none
      I_f    =  max( R̂_f , R_t )                            R_t = the duration of the last completed round
      T_f    =  q(δ)·I_f                                     q(δ) = (b(δ) + 1)/30   (Section 6.1, unchanged)
      CoDel(T_f, I_f) on the flow's head (RFC 8289 §5.5–5.6), sojourn from the reader's fd read, the byte rule per flow
      signal: CE if the packet is ECT(0), ECT(1) or CE (RFC 3168 §5); drop otherwise
      limit:  4 096 packets in all; on overflow drop from the head of the queue holding the most bytes (RFC 8290 §4.1)
```

Definitions the code must follow exactly (paper §6.9 has the reasons):
- **Δacked** counts inner IP bytes, meaning the TUN packet lengths framed into each source symbol. A sequence counts once, at its first release by SACK mark or by cumulative frontier.
- **The rate sample** follows draft-cheng-iccrg-delivery-rate-estimation-02 §2–3. Per admitted symbol, keep `delivered`, `delivered_time`, `first_sent_time` and `is_app_limited`. At its ack: Δacked = delivered_now − P.delivered, Δack = now − P.delivered_time, Δsend = P.sent_time − P.first_sent_time. Sample = Δacked / max(Δsend, Δack).
- **Source-limited** is the draft's app-limited flag. It is set when an admission request finds every flow queue empty, and it is carried until that bubble is acked.
- **A capacity-limited round** (backlog, sample below A) is not a separate branch. It is simply a sample that is in the window. Do not add a reset rule.
- **What the rate stage reads.** It reads Ĉ, its own round state and L̂. It reads no hint, no δ and no ρ, and neither does the flow stage, except q(δ) in T_f.

## 1. Base, files and interfaces

- **Base.** Branch from `github/intake-closed-loop` (`000c968c`: `memory_stack`, `StackFeed`, the `[INTAKE]` sojourn stamp, `tests/sim_support/inner.rs`, `tests/intake_law_closed_loop.rs`), merged with `github/main`. The merge touches only soak tools; resolve to main's.
- **New module `raptorpath/src/tun/entrance.rs`.** It is pure and I/O-free. Time comes in as an argument, so it is unit-testable.
  - `FlowStage`: the queues, DRR++, per-flow CoDel state, the byte count, the 4 096 total and the fattest-queue drop.
  - `RateStage`: rounds, samples, Ĉ, the probe cycle, the full flag and t_next.
  - `RttTable`: passive TCP-timestamp matching.
  - Port CoDel from RFC 8289 §5 (`dodequeue`, `dequeue` with `drop_next`, `count`, `lastcount`) per queue. ADR-0092's build (`intake-law-build` `fdd588fc`, `raptorpath/src/tun/intake_law.rs`) has a checked single-queue port: reuse it per flow and replace its interval and target with I_f and T_f.
- **The intake path** (`tun/mod.rs`, `tun/linux/mod.rs`, `tun/windows/mod.rs`).
  - The reader task keeps the 4 096 channel only as a hand-over, carrying `(Bytes, t_read)`.
  - The producer drains every queued item into the `FlowStage` before it dequeues.
  - `read_packet` and `try_read_packet` dequeue through the stages for a stack source.
  - MemTun (`TunInterface::memory`, the Blocking source) keeps today's code path: no stages and no gauge.
  - The source kind is fixed at construction (the gauge branch's Stack/Blocking enum).
- **The release hook.** Δacked and the samples come from where the sender learns a seq is released: `net/sack.rs` `sack_release_mark_into` (its `newly`) and `sack_release_prune` or the cumulative frontier advance in `net/mod.rs`.
  - Record per admitted seq the inner bytes the packer framed into it, keyed by seq; the store already keys by seq.
  - Hand the rate stage `(seq, now)` on each first release.
  - Check that a source symbol recovered by repair at the receiver is released like a received one. If it is not, stop and report: Δacked would under-read.
- **The egress hook.** The path that writes delivered packets to the device (`write_packet`) passes each TCP packet's TSecr and reversed 5-tuple to `RttTable`. The sample is t_egress − t_deq of the first data packet that carried that TSval. pping rules: record only the first time each (flow, TSval) is seen at dequeue; match only the first echo; drop entries older than 16 rounds.
  - Parse the IPv4 and IPv6 headers (IPv6 without extension-header chains other than none or TCP: anything else is "no sample").
  - Parse the TCP options (kind 8, length 10).
- **L̂.** `HandoffGate::terms(id).l_s()`, max over live paths, as in ADR-0092's build.
- **The gauge** goes in `net/diag.rs` next to `[INTAKE]` (§3).

Scope limits: no change to `bbr_rs`, the store law, placement, the hand-off gate, the wire format or MemTun. No env switch in the release path. Test seams go behind `test-seams` only (§2.3), and are removed or kept as seams at the end, never as runtime options.

## 2. Tests (each red first; show it failing before the code)

### 2.1 Unit tests in `entrance.rs` (absolute values at fixed inputs)

- **U1, no ratchet to zero.** Capacity = Ĉ, after the pipe is full, for 100 rounds: cruise closing samples = (1 − ε)·Ĉ and probe verdicts = Ĉ. Ĉ stays exactly at its value. Then make every 8th probe source-limited: the probe repeats in the next round and Ĉ still stays.
- **U2, the probe raises Ĉ by at most 12.5 %, judged one round late.** With capacity 2Ĉ, s_probe (the last probe-round packet's sample, delivered in the following round) sets Ĉ_new = 1.125·Ĉ_old (±1e-9). The round after the verdict is a probe. After n verdicts Ĉ = 1.125ⁿ·Ĉ₀, at one verdict per two rounds, until s_probe falls under (1 − ε)·A_probe. Drive this test with the engine's real sample bookkeeping (admission and ack events), not with synthetic per-round samples.
- **U3, no re-probe at capacity.** With capacity = Ĉ: no re-probe, and one probe per 8 rounds exactly.
- **U4, outage follow.** Capacity falls from C₀ to 0.4·C₀ with a backlog. Ĉ ≤ 0.4·C₀·(1 + 1e-9) after at most 17 rounds. Source-limited rounds do not age the window: with the source idle, Ĉ is unchanged after any number of rounds.
- **U5, source-limited.** Source-limited samples below Ĉ never lower it. One above Ĉ raises it.
- **U6, cold start.** A = +∞ until three consecutive non-source-limited rounds each grew Ĉ by less than 25 %. Rounds with growth ≥ 25 % reset the count. Source-limited rounds neither count nor reset.
- **U7, pacing.** t_next advances by b/A per packet. The credit after an idle gap is capped at τ. At A = +∞ admission never waits.
- **U8, the sample interval.** It uses max(Δsend, Δack). An ack burst (Δack ≪ Δsend) yields Δacked/Δsend, never more.
- **U9, flows.** 5-tuple hashing (TCP and UDP use ports; ICMP and others use (proto, src, dst)).
  - DRR++ order with quantum = MTU: a new sparse flow is served before an old backlogged one, per the RFC 8290 §4.2 example.
  - Overflow at 4 096 drops from the head of the queue with the most bytes.
  - Per-flow CoDel reproduces RFC 8289's schedule (interval/√count, the 16·interval re-entry) on a scripted sojourn trace.
  - The byte rule is per flow.
  - CE on ECT(0)/ECT(1)/CE with a correct IPv4 checksum (RFC 1624) and the IPv6 traffic class; drop on Not-ECT.
- **U10, RTT matching.** A scripted data/echo sequence (IPv4 and IPv6, repeated TSvals, retransmissions, an echo of an unknown TSval) gives the exact expected samples. I_f = 100 ms with no sample, I_f = R_t when R_t > R̂_f, and T_f = q(δ)·I_f.
- **U11, δ continuity.** T_f at every preset δ and ±2 % around it is continuous and monotone; it is q(δ)'s existing law. The rate stage takes no δ argument: assert by the type signature in a compile-time test, or by grep in the deny-list test.

### 2.2 The closed-loop sim test (`tests/entrance_closed_loop.rs`, run in CI's `sim` job)

**The harness first.** Extend `sim_support/inner.rs`:
- **Real headers.** Data and ACK packets become IPv4/TCP with real ports and a timestamp option. TSval is the engine clock in 1 ms ticks, as Linux. The ACK echoes the TSecr of the segment that triggered it.
- **ACKs through the tunnel.** The inner receiver's ACKs go back through the tunnel: after the 60 ms outside delay, into the server engine's MemTun feed, and out of the client's `memory_stack` egress to the source. This is the topology the passive RTT needs. Both directions of a real flow cross the endpoint.
- **A sparse probe flow.** Its own UDP ports, 64 B every 20 ms, echoed by the receiver through the tunnel. The test reads its RTT.
- **A second small TCP flow.** CUBIC, its own ports, application-limited at 1 Mbit/s.
- **Witnesses.** Keep `burst_max ≥ 10` (unpaced, ACK-clocked source).
- **Cells and length.** Auto seeds 1, 2, 3, Realtime 1, Bulk 1, all on the existing legs (`LEG0`, `LEG1`). Bulk lasts 160 s and is scored from 10 s.

**Reference runs.** C_sim is the same-seed capacity arm (`SIM_INNER=capacity`). Main's CUBIC reads 1.02 × C_sim (`rhs/t5/t5-rcap0.log`, before the harness change), so the bar is 0.89 × 1.02 = 0.908 × C_sim. Re-read main's ratio on the extended harness in commit 1, and if it differs, use 0.89 × that ratio and report it. The paper (§6.9) predicts 0.85–0.92 here: the margin is thin, and (B) may fail for u, not for the estimator. "base" is the probe flow's idle RTT before the bulk starts (base50, base95).

Assertions, all absolute, from the test side unless marked:

| id | assertion | red on |
|---|---|---|
| (A) delay | the sparse probe's RTT p50 ≤ base50 + 50 ms, p95 ≤ base95 + 100 ms | main (no entrance) |
| (B) goodput | the bulk flow's in-order goodput ≥ 0.908 × C_sim (= 0.89 × main, which reads 1.02 × C_sim) | the step-0 seam at 0.85 × C_sim (shows the bar can fail) |
| (C) isolation | the small TCP flow's goodput ≥ 0.98 × its 1 Mbit/s and its RTT p50 ≤ base50 + 50 ms; engine witness: sojourn p99 of dequeues from the new-flow list ≤ MTU/A + L̂ + 1 ms while the bulk flow's sojourn p50 ≥ T_f/2 | main, and the single-queue seam (`ENTR_ONE_QUEUE=1`, every flow hashed to one queue) |
| (D) outage | kill the slow leg at bulk t = 60 s (then the fast leg, second cell), restore at 90 s. Ĉ ≤ 1.1 × the survivor's delivered rate within 17 rounds + the engine's liveness drop. The probe's RTT p95 over [60, 90] s ≤ base95 + 600 ms. After the restore, Ĉ ≥ 0.9 × the two-leg delivered rate within 25 rounds (re-probe at one verdict per two rounds) | main (delay), and a seam that disables the re-probe (restore clause) |
| (E) underload identity | ONE paced flow at 0.5 × C_sim (no probe flow, no second flow): the delivered packet sequence and the engine's decision trace equal the base tree's for the same seed. Capture the fingerprint on commit 1 (the extended harness, no stages) and store it in the test. `full` = 0, `rate_bind` = 0, `sig` = 0. A second cell with all three flows at underload asserts per-flow order and `sig` = 0 only (DRR++ may interleave flows) | — (must be green from the start; it fails if the stages delay or reorder anything at underload) |
| (F) executes | on every saturated cell: `full` = 1 after 10 s, `rate_bind` ≥ 0.3, `probe` ≥ 1 per 8 rounds, `ivl_meas` ≥ 0.9 on the bulk flow (the passive RTT routes), ≥ 1 signal; test side: the bulk flow's delivered rate ≤ 0.97 × C_sim (the limiter keeps the tunnel under capacity) | — |
| (G) estimator | Ĉ / C_sim ∈ [0.95, 1.05] in every second after `full` = 1 outside (D)'s outage | — |

### 2.3 Test seams (`test-seams` feature only)

- `ENTR_RATE_MBIT`: a constant A, which replaces the rate stage. Used by step 0 and (B)'s red run.
- `ENTR_RATE_OFF`: computes and prints Ĉ but does not apply A. Used by step 1.
- `ENTR_ONE_QUEUE`: used by (C)'s red run.
- `ENTR_NO_REPROBE`: used by (D)'s red run.

Each seam prints a witness line when set. The release binary must not contain them; the existing seam pattern in `test_seams.rs` shows how.

### 2.4 Guards that must stay green

- **Sim goldens.** The existing sim golden fingerprints and decision pins, with no `GOLDEN_CAPTURE` (MemTun is untouched).
- **Deny lists.** `tests/rho_deny_list.rs` and `tests/hint_deny_list.rs` must not grow.
- **The visualizer.** The visualizer gates in `build_visualizer.sh` (unaffected, but run them).
- **Lint and tests.** `cargo test` and clippy as CI runs them.

## 3. The gauge

`[ENTR]` is printed once per second under `RWM_DIAG`, on the stack source only. Its fields are the ones paper §6.9 lists:
- **Rate stage:** `a_mbit chat_mbit samp_mbit full round_ms rounds probe reprobe rate_bind tau_bind src_lim lim_lim cap_lim cold`.
- **Flow stage:** `flows sparse ovf dropping sig mark drop ep nostarve ivl_us ivl_meas ivl_fb ivl_rt rtt_n tgt_us soj_sparse_p50_us soj_sparse_p99_us soj_bulk_p50_us soj_bulk_p99_us`.
- **Kept:** `chan_full ring_drop rd_batch`.

Add one startup line naming the source kind (`entrance=stages` or `entrance=blocking`). It is the off-Bulk session's witness.

## 4. Steps, commits and stop rules

1. **Commit 1, the harness.** The harness extensions (§2.2), the seams' plumbing, and red runs of (A) and (C) on today's intake. Report the readings.
2. **Commit 2, the flow stage, the passive RTT and the gauge,** with the rate stage present only as the `ENTR_RATE_MBIT` seam. U9–U11 green.
   - **Step 0, the screen** (host time, before the rate law). Run T5 with the seam at 0.85, 0.90 and 0.95 × C_sim, on Auto seeds 1–3, plus Bulk 1 and Realtime 1 at 0.90.
   - **Stop rule.** If no setting meets (A) and (B) together on all three Auto seeds, stop and report. The arrangement fails in the sim, and the rate law cannot fix that. If (A) and (B) are met only at 0.95 × C_sim and not at 0.90, also stop and report: that bears on ε, which is the owner's call.
   - Report the frontier (goodput and probe RTT per setting), `sig/ep`, and `ivl_meas` on the bulk flow.
3. **Step 1, a gauge-only Ĉ.** Run `ENTR_RATE_OFF` on today's arrangement and under the 0.90 seam; read (G).
   - Under the seam: if (G) misses, stop and report the sample trace (`samp_mbit`, Δsend against Δack).
   - Without the seam (main's bursts, the regime in which the full latch is taken): Ĉ/C_sim must stay under 1.11 = 1/(1 − ε). If it does not, stop and report: the limiter would latch above capacity and never bind (paper §6.9, "The over-read at the latch"). Inside [1.05, 1.11] report and go on.
4. **Commit 3, the rate stage** (U1–U8). (A)–(G) green on all cells.
   - If (B) misses with (G) passing, read `sig/ep` and `ivl_fb`/`ivl_rt` and report. Do not tune.
   - The commit message carries `binid: expected-change entrance limiter (ADR-0094)`.
5. **Commit 4, the registration tooling.** Teach `tools/soak` (the CAKE session's `cake-driver.sh` pattern, scratchpad `release/cake-rows-vm/`) to run arms C0 and L and summarise `[ENTR]`.
6. **The roadmap.** Do not edit `docs/roadmap/nodes.yaml` unless your coordinator says so. Put the node changes for `rel-law-entrance-limiter` in your report, and the coordinator applies them.

Do not merge. Push only if your brief from the coordinator says so.

## 5. Registration (kernel-TUN VM; one session, this change alone)

- **Rig.** The rig is the CAKE session's: the clean VM on the soak topology (p0 20 Mbit/s 20 ms one way, p1 10 Mbit/s 40 ms), Auto, idle ping 42 ms, 120 s rows.
- **Arms.** C0 is main at the branch's merge base; L is the branch. No CAKE.
- **n.** n = 6 per arm per row, interleaved C0/L.
- **Statistic.** The median of 6 against the median of 6, plus the per-run range.
- **Hygiene.** As the intake brief §5.1 (`law-intake-delta-seat`): host CPU pressure under 1 %, and contended runs excluded by the rule written there, before reading.

| row | what it is (as in `cake-rows-vm`) | prediction for L | witness on L | C0 reference (CAKE session, n = 2) |
|---|---|---|---|---|
| U2 | 18 Mbit/s held, two paths (underload) | ping p50 within ±5 ms of C0, goodput within ±1 % of C0 | `full` = 0, `rate_bind` = 0, `sig` = 0 | 64 / 92 ms, 17.9 |
| S1 | one path, held below its rate | as U2 | as U2 | 42 / 76 ms, 6.0 |
| D4 | download, CUBIC, saturating | ping p50 ≤ 92 ms, p95 ≤ 200 ms; goodput ≥ 0.89 × C0 (point 0.916) | `full` = 1, `rate_bind` ≥ 0.3, Ĉ ∈ [0.95, 1.05] × C0's goodput × 1 196/1 144, `ivl_meas` ≥ 0.9 | 592 / 1 108 ms, 23.8 |
| R1 | download into the server's entrance | as D4 | as D4 (server side) | 564 / 1 168 ms, 23.7 |
| D4P | D4 with the UDP and TCP probe flows | probe udp and tcp p50 ≤ 92 ms, p95 ≤ 200 ms; D4's bars on the bulk | `sparse` share of the probes' dequeues ≥ 0.9; bulk as D4 | probes 294–323 / 712–737 ms |
| O1 | held 18 Mbit/s, p0 dark 30 s (p1, 82 ms, survives) | ping p50 within ±10 ms of C0; p95 ≤ 600 ms; goodput ≥ 0.95 × C0 | follow time (dark → Ĉ ≤ 1.1 × the survivor's delivered rate) ≤ 5 s; re-probe after the return | 69 / 2 466 ms, 15.5 |

Rules fixed before reading:
- **A miss is a miss.** Do not retune; the readings are reported against the gauges that name the cause.
- **D4 or R1 goodput under 0.89 × C0.** Split by (G). If Ĉ is under the band, the estimator is the cause. If Ĉ is in the band, the flow is over-signalled: read `sig/ep`, `ivl_fb` and `ivl_rt`.
- **Ping misses with `soj_bulk` small.** The delay is inside the tunnel (order hold, path queues). Report `[DIAG]` per-path queue and the hold; this is a finding outside the law.
- **O1 p95 miss.** With follow time ≤ 5 s, it is the dead leg's hold, outside the law. With follow time > 5 s, it is the filter.
- **U2 or S1 out of identity.** With `full` = 0 it is a code defect, because the stages acted at underload. Stop.

**The off-Bulk core session** (`docs/derivations/guard-offbulk.md`). It uses the **identity variant**: core stages A, R, P and M on MemTun, CAND = L against BASE = C0, at the form's n and statistic. It is a separate VM session, after or in parallel with the kernel-TUN session.
- **Prediction.** PASS, two-sided, no difference.
- **Witness on every row.** The startup line `entrance=blocking`: the stages did not run, by construction.
- **ACTS.** It comes from the kernel-TUN session above, which is this change's only acting stage. Writing the guard as the law variant on MemTun would read GUARD-BLIND by design.

## 6. What to report

- The commits.
- The red runs before each green one, and the step 0 frontier.
- The step 1 band reading.
- (A)–(G) per cell, with `[T5]`/`[ENTR]` excerpts.
- Every stop rule that fired.
- What you settled yourself.
- Anything in the code that contradicts this brief: the release hook for repaired symbols, the egress hook, the source-kind enum.
