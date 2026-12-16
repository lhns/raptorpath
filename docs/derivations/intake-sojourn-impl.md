# Implementation brief: the intake's sojourn law (ADR-0092)

This is for a Sonnet worker. The design is settled; do not reopen it.
- **The law, its provenance and its shape:** paper `docs/fec-arq-model.md` §6.8, "The δ seat: the intake's sojourn law".
- **The decision:** `docs/adr/0092-intake-sojourn-law.md`.
- **The diagnosis and its rig:** `docs/derivations/intake-sojourn/` (`diagnosis.md`, `exp.sh`, `drive.sh`, `table.py`, `ts.py`, and the gauge-only `tunq-diag.patch` it used).

**Superseded in part (2026-12-16, second review MF1–MF4).** This law now ships together with the window cap (ADR-0093) as one change, registered and briefed in `docs/derivations/latency-fix-impl.md`. That brief replaces T5 and T5d below (its §2.1–§2.2), the rows, predictions and bar of §5.4–§5.5 (its §4.3), and the commit plan of §4 (its §3). §0–§3 and §5.1–§5.3 here stay in force.

Read CLAUDE.md first. This is a **law change**: it gets one session of its own, is never stacked with another change, and has no env switch and no off path.

**Gate before building: passed.** The two rules in §5.3 were decided on 2026-12-15 by the gauge-only branch `intake-gauge` (9308b95e, VM1): M4-a on every underload row, and M2's fallthrough (the interval stays R + L̂). Neither changes §0. The verdicts are in §5.3 and on the roadmap node.

**Revision (2026-12-15, after the independent review `intake-review-fable`).** Target is now sized on the same round trip as the interval (R, the slowest live path's RTprop), the non-starvation rule is the RFC's byte rule, a leg's death steps R with the state machine carried over, T5 is a closed-loop test against the real engine (it replaces the toy model), and §5 gains the gauge-decided rules, a goodput statistic, an input band, the low-rate, asymmetric and download rows, and the contended-row fix.

## 0. The law you implement (copy it into the code's doc comment, verbatim)

```text
   R          =  max_{i ∈ live} RTprop_i
   target(δ)  =  q(δ) · R                       q = codel_setpoint_q(pol.delta_b)   (net/store_cap.rs, reuse it)
   interval   =  R  +  L̂                         L̂ = max_{i ∈ live} hg.terms(i).l_s()
   s(p)       =  t_deq(p) − t_read(p)            both from net::now_us()
   RFC 8289 §5.5–5.6 dequeue state machine, unchanged:
      above ⇔ s > target ∧ bytes queued after p > M   (M = largest packet seen, RFC 8289 §4.1; §5.6 `bytes() <= maxpacket`)
      interval/√count spacing; 16·interval re-entry
   signal: ECT(0) | ECT(1) | CE → mark CE (IPv4: RFC 1624 incremental checksum);  anything else → drop
   cold (no path has had an RTprop sample this session): no signal;  live set empty after an anchor: R holds
   each attach (a new session on the device) starts the state machine and R cold
```

Hard rules:
- **No dial branches.** No `if` on hint, δ, ρ or a bit derived from them. δ enters only through `codel_setpoint_q(pol.delta_b)`, read as a number.
- **Not ρ-gated.** The law runs at every ρ.
- **No new constants** beyond the RFC's 16 (the re-entry window), which is cited in the comment.

## 1. Files and functions

1. **New `raptorpath/src/tun/intake_law.rs`.** It is I/O-free and reads no env and no clock; the caller passes times in µs. It holds:
   - `pub(crate) fn intake_target_us(b: f64, r_us: u64) -> u64` (= `codel_setpoint_q(b) · r_us`, rounded).
   - `pub(crate) fn intake_interval_us(r_us: u64, l_hat_us: u64) -> u64` (= `r_us + l_hat_us`).
   - `pub(crate) fn live_max_rtprop(rtprops_us: impl Iterator<Item = Option<u64>>) -> Option<u64>`: R, the max over the samples that exist. Feed it the live paths only. The caller holds the last R when it returns `None` after an anchor.
   - `pub(crate) struct IntakeCodel`. Its state is `target_us: Option<u64>` (None = cold), `interval_us`, `first_above_us`, `dropping`, `drop_next_us`, `count`, `lastcount`, `max_pkt` (largest packet seen, bytes), plus the gauge counters (§3).
     - `fn set(&mut self, target_us: Option<u64>, interval_us: u64)`. A new value takes effect at the next decision. It does **not** reschedule `drop_next_us` or `first_above_us` (both were set with the interval then in force; paper §6.8, "the step when a leg dies").
     - `fn decide(&mut self, now_us: u64, sojourn_us: u64, pkt_len: usize, bytes_after: usize) -> Verdict { Pass, Signal }`. It updates `max_pkt` from `pkt_len` first, then applies the RFC's test with `bytes_after <= max_pkt` as `bytes() <= maxpacket`.
     - It is a per-packet transcription of RFC 8289 §5.5–5.6's `dequeue()` and `dodequeue()`, where the RFC's inner drop loop becomes the caller taking the next packet. Write the mapping in a comment, line by line, against the RFC's pseudocode.
   - `pub(crate) fn mark_or_drop(pkt: Bytes) -> Option<Bytes>`:
     - `Some(pkt with CE)` for ECT(0), ECT(1) or CE (a CE packet is returned unchanged);
     - `None` for Not-ECT, and for anything `looks_like_ip` rejects;
     - IPv4: the ECN bits are the low 2 bits of byte 1; fix the header checksum per RFC 1624 eqn 3;
     - IPv6: the ECN bits are wholly in byte 1, mask `0x30` (the traffic class's low 2 bits; only the DSCP straddles bytes 0 and 1). IPv4 reads `pkt[1] & 0x03`, IPv6 `(pkt[1] & 0x30) >> 4`; CE is `0b11` in both;
     - copy only on a mark (`BytesMut::from(&pkt[..])`).
2. **`raptorpath/src/tun/mod.rs`.** The source property (ADR-0092 decision 3):
   - **Type.** `TunInterface`'s receive half becomes an enum over the device's source kind: `Stack { rx: lease of mpsc::Receiver<(u64, Bytes)>, queued_bytes: Arc<AtomicUsize>, law: IntakeCodel }` and `Blocking { rx: lease of mpsc::Receiver<Bytes> }`. The reader adds a packet's length to `queued_bytes` before it sends; the dequeue subtracts it, and `bytes_after` is the value after the subtraction.
   - **Who builds which.** The kind is fixed by the constructor: `TunDevice::create` builds Stack, while `TunDevice::memory` and `TunInterface::memory` build Blocking, with MemTun's public `feed: Sender<Bytes>` unchanged. `RxHome`/`RxLease` follow the enum.
   - **Fresh per attach.** The `IntakeCodel` (and the engine's held R) are built when a session takes the lease, never carried from the session before (a client redial gets count 0, not dropping, target cold). Put the law in the lease, not in `RxHome`.
   - **Read paths.** `read_packet` and `try_read_packet` loop on Stack until a packet passes or is marked: each `Signal` either marks (return the marked packet) or drops (count it, take the next). On Blocking they are exactly today's code.
   - **Other methods.** `has_queued` is unchanged on both kinds. Add `pub fn set_intake_law(&mut self, target_us: Option<u64>, interval_us: u64)`, a no-op on Blocking, and `pub fn intake_gauge(&mut self) -> Option<IntakeGauge>` (None on Blocking).
   - **The sim's Stack device.** Add `TunDevice::memory_stack(mtu) -> (TunDevice, StackFeed)`, the in-memory model of a kernel device, for the sim tests. `StackFeed::send(pkt)` stamps `now_us()`, adds to `queued_bytes` and `try_send`s, counting a full channel as `chan_full` and dropping the packet, as the kernel ring would. Gate it behind `#[cfg(any(test, feature = "test-seams"))]`.
3. **`raptorpath/src/tun/linux/mod.rs`.**
   - The reader task stamps `crate::net::now_us()` at the fd read and sends `(t, pkt)`.
   - It counts sends with `try_send` first: on `Full` it increments a shared `chan_full` atomic, then awaits `send` (today's blocking), adding the time it waited to `rd_wait_us`. It also counts total sends.
   - **Reader lag.** Per readiness wake-up it counts the packets it takes from the fd before the read would block, into a fixed histogram (`rd_batch`). That count is the ring depth the reader found.
   - Keep the channel at 4 096. Replace the ADR-0011 comment with: "resource bound outside the intake law (paper §6.8, ADR-0092); bind gauge `chan_full`".
4. **`raptorpath/src/tun/windows/mod.rs`.** The same, with `blocking_send`. Check that `now_us()` is callable from the `spawn_blocking` thread (tokio's clock); if not, capture the runtime handle. Wintun's ring is `MAX_RING_CAPACITY`, not 500, and `ring_drop` prints `na` on Windows. You cannot run Windows here, so make it compile under `cargo check --target x86_64-pc-windows-gnu` if the toolchain allows, and otherwise report it as unverified.
5. **Engine (`raptorpath/src/net/sender_phases.rs`, beside `refresh_store_cap`, the same 5 ms cadence).**
   - Add `refresh_intake_law(...)`. It takes `scheduler.live_paths()` and each path's `min_rtt()` in µs into `live_max_rtprop`, takes `hg.terms(id).l_s()` for the same ids and `pol.delta_b`, computes R, target and interval, and calls `tun.set_intake_law(...)`.
   - It gives `None` before the first anchor, and R holds when the live set is empty.
   - Call it in `net/mod.rs` next to `refresh_store_cap` (before `tx_paused`).
   - With the gate off, `hg.terms` must give the cold floors (L̂ = 2 ms). Confirm this; do not branch on `hg.on()`.
   - **Trace events for the sim tests** (test seam, `[TSEAM]`, the existing `test_seams` pattern): `ev=intake_sig t_us= count= tgt_us= ivl_us= r_us=` per signal, and `ev=intake_r t_us= r_us=` whenever R changes.
6. **`raptorpath/src/net/mod.rs`, the comment above `tx_paused` (≈ line 1878).** Replace "the inner flow sees the growing TUN queue and slows down (flow control)" with: the source is paused, and the inner flow is told by the intake's sojourn law (paper §6.8, ADR-0092), CE or drop, not by the queue's growth. That is a comment change only. Check `hoff_gate_tests.rs`' source-string pins (`lettx_paused=...`) still match.
7. **The gauge, `[INTAKE]`.** Emit it once per second under `pol.diag_on`, beside `[HOFF]` (`net/hoff.rs` shows the pattern). §3 gives the fields.

## 2. Tests (write each red first, and show it failing before the code)

| id | where | asserts |
|---|---|---|
| T1 | `tun/intake_law.rs` unit | **Absolute values at the presets.** At R = 40 ms, target is 2 000 / 2 667 / 4 000 µs (b = ½, 1, 2 via `span_horizon_b(δ)` at δ = 50, 0.5, 0.005), so target/R = 0.050 / 0.0667 / 0.100 (the RFC band). **Continuity.** Within ±2 % of δ around each preset, target moves by < 2 % and is monotone (non-increasing in δ). **Interval.** `intake_interval_us(82_000, 8_000) = 90_000`. |
| T2 | same | **N absolute.** N = 1: R = r, and target and interval equal the single-path expressions. N = 2 at (41 ms, 82 ms): R = 82 ms → target 5 467 µs (Auto), interval 82 000 + L̂. No sample: `None`. **Live-set changes:** the 82 ms path leaving gives R = 41 ms; the 41 ms path leaving leaves R at 82 ms. Empty live set after an anchor: the caller's R holds. |
| T3 | same | **RFC 8289 state machine on virtual µs.** No signal while s ≤ target. No signal while s > target for less than one interval. The first signal comes at first_above + interval. As in RFC 8289 §5.5–5.6, entering the dropping state signals once and sets drop_next = now + interval/√1, so the gaps between successive signals are interval, interval/√2, interval/√3, … The first dequeue that is not above leaves the dropping state. Re-entry within 16·interval resumes count − lastcount. **Byte rule:** with s > target, `bytes_after ≤ max_pkt` never signals (the `nostarve` counter increments), including the case of one small packet (60 B) behind the head, which the first draft's packet rule would have signalled; `max_pkt` follows the largest `pkt_len` seen. **Step:** `set()` to a halved interval mid-dropping leaves `drop_next` where it was, and the next gap after it is the new interval/√count. |
| T4 | same | **ECN.** IPv4 ECT(0) and ECT(1) → CE, with the checksum recomputed from scratch equal to the incremental one. IPv6 ECT → CE. CE → unchanged `Some`. Not-ECT (v4 and v6) → `None`. Garbage → `None`. |
| T5 | `tests/intake_law_closed_loop.rs` (`sim`, `test-seams`), CI `sim` job | **The closed-loop control test, and the standing guard for the kernel-TUN blind spot.** See below. |
| T6 | `tests/intake_law_sim.rs` (`sim`, `test-seams`) | **The engine executes the law (wiring).** See below. |
| T7 | existing | **Identity.** The full suite stays green and unchanged: `hint_deny_list` and `rho_deny_list` with no new rows (`pol.delta_b` is read arithmetically only), decision pins, sim golden fingerprints with **no** `GOLDEN_CAPTURE` (MemTun is Blocking, so nothing the existing scenarios run may move), `perf_loopback`, `gauge_reachability` (add `[INTAKE]` to it), the visualizer gates via `build_visualizer.sh`, and `formula_agreement`. Any golden that moves is a defect in your change: report it, do not re-capture. |
| T8 | `net/hoff_gate_tests.rs` | **L̂ is not circular.** With fixed hand-off histograms, `terms(id).l_s()` is the same before and after an intake that holds 0 and then 3 000 stamped packets with signals firing. |
| T9 | `tun/mod.rs` unit | **Fresh per attach.** Drive a Stack lease into the dropping state (count ≥ 3), release it, attach a new session: its first `intake_gauge` reads cold, count 0, not dropping. |

**T5, the closed-loop test** (as first specified; **built differently and restated**: see `latency-fix-impl.md` §2.1 for the test as built on `intake-closed-loop` 000c968c, unpaced, 160 s, and its restated clauses (A1)–(A3)). One CUBIC-like inner flow against the **real engine** in the deterministic sim. It replaces the first draft's fluid model, which was phase-locked to the turn, easier than the rig (its RTT was below the interval) and served at a constant rate.
- **Harness.** A new mode of the `sim_support` child, `SIM_INNER=cubic` or `SIM_INNER=cubic-ecn`. The client engine runs `run_with_tun` on `TunDevice::memory_stack(1500)`; the server engine runs `run_with_tun` on a `TunInterface::memory(1500)` device (not `perf::server`), and the test's inner receiver reads the server's `delivered` channel. Everything runs on the sim's virtual clock (tokio paused time), in the child.
- **Packets.** IPv4, 1 196 B, a valid header checksum, a 4-byte sequence number after the header. Not-ECT for `cubic`, ECT(0) for `cubic-ecn`.
- **Reverse path.** The inner receiver returns, per packet it sees, the next expected sequence, the highest sequence seen and a CE echo, to the source through a test-side delay line of 60 ms (a virtual-time sleep), outside the tunnel. With the slow leg's 43 ms one-way delay the inner RTT is ≈ 103 ms plus the resequencing wait, against an interval of ≈ 86 ms + L̂: **at or above the interval, as on the rig** (rig: inner RTT p50 ≈ 90 ms, p95 ≈ 130 ms, against an interval of ≈ 90 ms). Witness (asserted): the source's RTT p50 over the scored window ≥ the `[INTAKE]` `ivl_us` p50.
- **Source.** CUBIC per RFC 9438 (C = 0.4, β = 0.7, fast convergence, the Reno-friendly region), slow start from cwnd 10, an unlimited application (cwnd-limited). Loss: three packets above a hole → retransmit, one reduction per RTT; RTO = max(200 ms, srtt + 4·rttvar) → cwnd 1. CE echo → one reduction per RTT, no retransmission. Pacing as Linux's internal pacing: 2× cwnd/srtt in slow start, 1.2× after.
- **Legs.** Two bbr_rs legs (the default) with loss on the data direction: `SIM_LEG0=20,21,1,0.005,1196000` and `SIM_LEG1=10,43,1,0.01,1196000`. RTprop ≈ 42 / 86 ms plus serialization: not multiples of the 5 ms turn, with 1 ms uniform jitter, and the service rate varies with bbr_rs's probing and loss repair.
- **Seeds and duration.** Three seeds per variant, 40 s virtual each, scored from t = 10 s. Hint Auto for `cubic` and `cubic-ecn`; Realtime and Bulk once each (seed 1) for the per-preset readings.
- **The capacity reference.** In the same test, the same legs and seed with an unresponsive Not-ECT feed at 2× the legs' sum on a Blocking `memory` device (T6's control). Its delivered rate over the scored window is C_sim.
- **The base.** Before the bulk flow starts, the source sends a probe of one packet per 10 ms for 2 s through the same tunnel; its RTT p50 and p99 are base50 and base99. The configured-leg law values are R_cfg = 2 · 43 ms, target_cfg = q(δ) · R_cfg and interval_cfg = R_cfg (the formula on the configured legs, L̂ left out, which makes the bound tighter).
- **Assert, per run, from the test side** (the source's own RTT samples over the scored window; these read the outcome, not the law's gauge, so they also fail on today's intake):
  - **(A) delay.** RTT p50 ≤ base50 + 25 ms (the rig's registered "base + 25 ms"), and RTT p99 ≤ base99 + target_cfg + interval_cfg.
  - **(B) goodput.** The inner receiver's in-order delivered rate ≥ 0.95 · C_sim (the rig's bar).
  - **ECN variant:** (A) and (B), and zero retransmissions by the source.
- **Assert, the law's wiring** (from the engine's `[INTAKE]` lines in the scored window, ≥ 25 lines; separate from (A), because these exist only once the law does):
  - **(W1)** `tgt_us == intake_target_us(b, r_us)` and `ivl_us == r_us + lhat_us` on every line, using the line's own values, at Realtime, Auto and Bulk;
  - **(W2)** `smin_p50_us ≤ tgt_us` on ≥ 90 % of lines; `sig > 0` (`mark > 0` in the ECN variant).
- **Report, not asserted:** signals per episode (`sig/ep`, the registered prediction ≈ 1, paper §6.8), utilisation at each preset, and the cwnd trace.
- **It must fail on today's intake.** Land it **red first**: commit 1 adds `memory_stack` (stamps, `StackFeed`, `chan_full`, the 4 096 tail drop) and this test with no law; (A) fails there (the intake fills toward the channel: the source's RTT grows by seconds). (W1)–(W2) are added in commit 2. Put the failing lines in commit 1's message. Commit 2 adds the law and turns it green. No off path survives; the red run is the record.
- **If (B) fails, stop and report** C_sim, the utilisation and the cwnd trace. That is the registered risk: a setpoint small next to the BDP for a single CUBIC flow. **Do not change q, target, interval or the bar to pass it.**
- **CI.** Add `--test intake_law_closed_loop` to the `sim` job's list in `.github/workflows/ci.yml`. Report its wall time; do not cut seeds or duration to fit.

**T5d, the leg-death step** (**superseded** by `latency-fix-impl.md` §2.2: the "no burst" bound below contradicts the law's own spacing, review MF3) (same file, same harness, `cubic`, Auto, one seed each). Kill one leg at t = 20 s for the rest of the run with `SIM_BLACKOUT<i>=both;20;30`: once the slow leg (1), once the fast leg (0). Read the `ev=intake_r` and `ev=intake_sig` trace events. Let t_d be the instant the engine drops the leg from the live set, I_old the interval in force at t_d.
- **R follows the live set.** Slow-leg death: R takes the fast leg's RTprop within one 5 ms refresh of t_d. Fast-leg death: R does not change.
- **No burst from the step.** Signals in (t_d, t_d + I_old] ≤ signals in (t_d − I_old, t_d] + 1.
- **No oscillation.** In (t_d, t_d + 3 s], successive entries to the dropping state are at least one interval in force apart.
- **It settles.** From t_d + 3 s to the end, (W2) holds on the new R.

**T6, the engine executes the law (wiring).** Use the `sim_support` harness with one leg (`SIM_LEG0=10,20,0,0,<queue>`) and a `memory_stack` client device, Auto.
- **The source** is a test-side, unresponsive feed of 1 196 B Not-ECT IPv4 packets at 2 × 10 Mbit/s for 3 s virtual. The engine is the real one; the source is unresponsive on purpose, because this test proves wiring, not control.
- **Assert:**
  - an `[INTAKE]` line exists with `src=stack`;
  - `tgt_us == intake_target_us(b_auto, r_us)`, using the line's own `r_us`, `r_us == rtp_max_us` (one leg, none dead), and `ivl_us == r_us + lhat_us` (formula agreement, MEASUREMENT DISCIPLINE rule 1);
  - `drop > 0` and `dropping > 0`;
  - **conservation:** packets fed = delivered to the peer + intake drops + `chan_full` drops;
  - **the control run:** the same scenario on a Blocking `memory` device prints `src=blocking`, has no drops, and leaves the existing gauge lines byte-equal to today's.

## 3. The gauge

```text
[INTAKE] t=<s> src=stack|blocking tgt_us= ivl_us= r_us= lhat_us= l_share=<L̂/ivl> rtp_min_us= rtp_max_us=
         deq= sig= mark= drop= ep=<dropping-state entries> dropping=<share of dequeues in dropping state>
         nostarve=<share of sojourn-above dequeues exempted by the byte rule> max_pkt=
         cold=<share of dequeues with target None> smin_p50_us= smin_p90_us=
         soj_p50_us= soj_p99_us= soj_max_us= depth_max= qbytes_max=
         chan_full=<share of reader sends that found the channel full> rd_wait_ms=<reader time blocked on a full channel>
         rd_batch_p50= rd_batch_max=<packets per reader wake-up> ring_drop=<Δ /sys/class/net/<name>/statistics/tx_dropped | na>
```

- **What each field is for.**
  - `dropping` is the law's bind fraction, under the clamp rule.
  - `sig/ep` is signals per dropping episode, the registered prediction ≈ 1 (paper §6.8).
  - `chan_full`, `ring_drop`, `rd_wait` and `rd_batch` are the binds of the two resource bounds and the ring's reader lag.
  - `cold` and `nostarve` are the binds of the two degenerate branches.
  - `smin` is the premise gauge for "L̂ belongs in the interval, not the target" (§5.3, rule M4).
  - `r_us` shows the step at a leg's death.
- **Cost.** Read the sysfs counter in the 1 s emitter, never on the packet path. Quantiles over the second use a fixed histogram, which needs no allocation per packet.

## 4. Commits

- **Engine.** Commit 1: `memory_stack` and T5 red (§2). Commit 2: the law and the other tests. Commit 2's message carries `binid: expected-change intake sojourn law (ADR-0092)`, since the release binary changes (ADR-0082). The commit for the `tx_paused` comment may be commit 2.
- **Known-limits** (`docs/known-limits.md`, applied with the merge, on main's text, which this branch does not carry): replace the "tunnel queues seconds of data" bullet with: "**A full stall still queues up to 4 096 packets at the tunnel's intake.** The intake's time bound (ADR-0092) acts when packets leave the intake; while nothing leaves (every path down, or the engine stalled), it cannot act, and the intake fills to its 4 096-packet channel plus the kernel's 500-packet ring." Expect a conflict with main's bullet when this branch merges; main's text wins except for this replacement.
- **Roadmap.** Update `docs/roadmap/nodes.yaml` node `rel-law-intake-delta-seat` (state, notes) in the same push, then run `python tools/roadmap/build.py` and `python tools/roadmap/check.py`.
- **Cargo** runs only in Docker, on your own fresh cargo volume, which you delete afterwards.
- **No merge.** Push to the branch only if your brief allows it.

## 5. Registration on the kernel-TUN rig (one session, this change alone)

The off-Bulk VM harness runs `perf` through MemTun, so it **cannot see this law**: MemTun is a Blocking source, and every `perf` row is predicted unchanged. T5 is the standing guard; the registration route is a kernel-TUN rig carrying a real inner TCP. Use the soak topology through `docs/derivations/intake-sojourn/exp.sh` and `drive.sh` (two netns; p0 20 Mbit/s, 20 ms, 0.5 %; p1 10 Mbit/s, 40 ms, 1 %; netem limit 1 000; PSK; `RWM_DIAG=1`; `HINT` env selects the hint; `IPERF_ARGS=-R` makes the row a download; `P0_DELAY`, `P0_RATE` override p0).

**The rig scripts.** They are the diagnosis's, with three additions (`IPERF_ARGS`, `P0_DELAY`/`P0_RATE`, and `table.py` printing the server's retransmits and ping loss). `drive.sh` expects the binaries at `/runs/<name>-bin`. The registration reads `table.py` over the row directories, plus the `[INTAKE]` lines of both ends' logs (a download's intake is the server's).

**`perf` identity.** It is not registered as a VM session. MemTun keeps today's read path, but the hot loop changes (the enum match in `read_packet`, and the 5 ms `refresh_intake_law`). T7 (decision pins, the sim goldens, `perf_loopback`) is the identity proof. If the owner wants a VM `perf` identity row as well, that is a separate, gauge-only session.

### 5.1 Rig hygiene

- **The container.** Privileged, `--cpuset-cpus` pinned to 8 cores, with `/proc/pressure/cpu` recorded per second (`exp.sh` does this).
- **Contended runs.** A run whose `[HOFF]` L on path 0 has p50 > 20 ms, **taken over the windows where every configured leg is up**, is the D2 contention branch, which this law does not address. Mark it contended, exclude it and re-run it. For P4 the windows are t < 40 s and t > 75 s (the outage plus 5 s); the first rule, over the whole run, would have excluded the diagnosis's own O0 (L0 = 21 ms, read while p0 was dark).
- **The input band.** Per run, `[INTAKE] rtp_min_us` and `rtp_max_us` p50, over the all-legs-up windows, must lie within [0.98, 1.10] × the configured 2·delay (40 / 80 ms; 10 / 80 ms on AS). The diagnosis read 1.02–1.06 (R1b, D3, D4). A run outside the band is an input over-read: it is reported and its delay prediction is not scored (an over-read only loosens the bound), while its goodput is scored.
- **Duration and arms.** Rows run as long as the diagnosis rows did: 120 s on two paths, 90 s on one path, and 150 s for P4 (outage from t = 40 s for 30 s, the diagnosis's O0). The arms are main (the branch's merge base) and the branch, interleaved row by row, **n = 6 per arm** on every scored row. Do not cut n or shorten rows (CLAUDE.md).

### 5.2 Statistics

- **Goodput.** Per row and arm, the median of the 6 runs' iperf3 received rate. Pass iff median(branch) ≥ 0.95 × median(main). A miss is a miss: no extra runs, no re-scoring; it is reported with all 12 values, `smin`, `dropping`, `sig/ep` and the cwnd readings (`ss -ti` in `samples.txt`). Only contended or out-of-band runs are re-run, and only to replace themselves.
- **Ping.** Per run: p50, p95, max and loss (%). Delay predictions read the median over the 6 runs of each run's p50 (or p95); every row reports p95 and loss. Pings are Not-ECT, so the law can drop one that sits at the head when a signal is due: ping loss is reported on every row, and on the scored rows it is registered as ≤ 2 % (median over runs).
- **Law readings.** Per run, the medians over the scored window of the `[INTAKE]` fields; per row, the median over runs.

### 5.3 Rules fixed before the gauge readings (review M2 and M4)

These are decided by the gauge-only branch `intake-gauge` (main's intake, no signalling; rows S1, U1, U2, D4, O1 and a download), and are written here before any of its numbers are read. Its `smin` is computed over the interval R + L̂ of §0, so it reads what the law would read.

**Rule M4 (the underload premise).** Per underload row (S1, U1, U2, O1), with target the Auto value of §0 on that row's R:
- **M4-a, the premise holds:** `smin` p50 ≤ target. The row stays an identity row (predicted `sig = 0`).
- **M4-b, phase lock:** `smin` p50 > target and within ±50 % of the row's `[HOFF]` L p50, without the burst signature below. The premise has failed: **the law is not built as written**, and the derivation returns to review.
- **M4-c, source bursts:** `smin` p50 > target and `soj_max` within ±25 % of one 128 KB block's drain at the row's tunnel rate (131 072 · 8 / goodput capacity: ≈ 63 ms on p0 alone, ≈ 45 ms on two paths). The row becomes a scored burst row: goodput ≥ 0.99 × offered (it is rate-limited), ping p95 below main's, retransmits allowed, `sig/ep` median 1. The paper's arithmetic predicts this on S1 (63 ms drain against a 49 ms interval) and not on U1 or U2 (45 ms against 90 ms).
- **Neither:** report the readings; the row is unexplained, and the build waits for a verdict.

**Verdict M4 (2026-12-15, `intake-gauge` 9308b95e, VM1, CPU pressure < 1 %, n = 2):** smin p50 = 0.01 ms on S1, U1, U2 and O1 in both passes, against targets of 2.7–5.5 ms → **M4-a on all four**. They stay identity rows; S1 is not a burst row (`soj_max` signature absent: depth_max 4–14, sojourn p95 0 ms; ping p50 41.8 ms against the diagnosis's 136 ms on a contended host).

**Rule M2 (the interval).** On the underload rows (U1, U2, O1, and S1 unless M4-c), let R_in = the inner TCP's srtt p95 over the row's samples (`ss -ti`) minus the same row's intake `soj` p50 (the queue the law would control), and k = R_in / `ivl_us` p50.
- **Why p95.** RFC 8289 §4.2 asks for an interval "slightly larger than the RTT seen by most of the connections", "the largest RTT seen if the value is not an outlier (use of a 95-99th percentile value should work)". The rig carries one bulk flow, so "most connections" is read as most of that flow's round trips, at the RFC's lower percentile. A p50 rule would pass on data already in hand (underload ping p50 89–94 ms against an interval of ≈ 90 ms, k ≈ 1.0) while the review's evidence is the tail (ping p95 126–135 ms, k ≈ 1.4–1.5); ping is not the inner srtt, so the gauge rows decide, but the expected outcome is k > 1.10.
- **The 1.10** is declared: the RFC's "slightly larger", given a number here; it is not cited.
- **k ≤ 1.10 on every row:** the interval stays R + L̂. Its provenance is "a lower bound, measured within 10 % of the inner RTT's p95".
- **k > 1.10 on any row:** decompose the gap with measured terms only, in this order:
  1. the paths' own queues, max over live paths of (srtt_i − RTprop_i) at p95, from `[DIAG]`;
  2. the remainder, which is the receiver's resequencing wait and ARQ: no sender-side gauge measures it.
  If term 1 brings k to ≤ 1.10, R becomes max over the live set of srtt_i instead of RTprop_i, **for target and interval both** (the same-RTT shape stays), and the paper's symbol table and T1/T2 change with it. If it does not, the interval stays a lower bound, the risk is carried by the `sig/ep` prediction (mean > 2 on a one-flow row is a registered miss), and a receiver-side hold gauge is opened as its own roadmap node. No multiplier on R, fitted or declared, is admissible.

**Verdict M2 (same rows; term 1 read 2026-12-16, see the end of this paragraph):** k (pass 1 / pass 2) = 1.03 / 1.21 on S1, 0.73 / 0.75 and 0.85 / 0.96 on the two underload two-path rows, 28.1 / 27.6 on O1. k > 1.10 on S1 (pass 2; median of the two 1.12) and on O1, so the rule fires. Term 1 needs `[DIAG]` per-path srtt, which these rows did not record, so it is not shown to close the gap, and the fallthrough applies as written: **the interval stays R + L̂ (§0 unchanged)**, the risk is carried by `sig/ep` (mean > 2 on a one-flow row is a registered miss), and the receiver-side hold gauge is opened (`meas-receiver-hold-gauge`).
- **How the rule treats O1.** O1's srtt p95 (2.39–2.46 s) contains the outage queue, which the law exists to remove; the rule subtracts the intake sojourn at p50 (0 ms on O1), not at the quantile of the srtt, so the outage queue stays in R_in. The rule has no exclusion for it, and none is added after the reading. It does not change the outcome, because S1 fires the rule on its own. The quantile mismatch is recorded as a defect of the rule for the second review, not repaired.
- **Term 1, read (2026-12-16, review MF2).** The rows' full logs carry `[DIAG]` `wrtt/rtp` per path (`latency-fix/m2cap-ig.tsv`). On S1 (one path) the path queue p95 is 0–1 ms, so term 1 does not bring k ≤ 1.10 and the fallthrough stands as written. n = 2 straddles the threshold on S1, so this decides the build, not the formula's truth. The overload reading under the window cap is in paper §6.8 (k p50 1.14–1.42) and feeds the signals-per-episode prediction n(k).

### 5.4 Rows and predictions

**Superseded** by `latency-fix-impl.md` §4.3 (the predictions now assume the window cap; LR's band is on 2·delay + serialization; the delay predictions carry their derived budgets). Kept for the record.

"base" is the same session's main U1 ping p50 (about 89–94 ms historically). Witnesses are read on the branch.

| row | load | scored | prediction (branch) | witness |
|---|---|---|---|---|
| P1 = D4 | 2 paths, unlimited TCP, Auto | yes | **ping p50 < 120 ms and ≤ base + 25 ms**; goodput (§5.2) vs main's D4 (main: 22.7–23.7 Mbit/s, ping p50 391–517 ms) | `sig > 0`, `dropping > 0`, `smin` p50 ≤ `tgt_us`, `soj` p50 ≤ `tgt_us` + `lhat_us`, `sig/ep` median 1 and mean ≤ 1.5, `chan_full = 0`, `ring_drop = 0` (main: ring drops ≈ inner retx), `rd_batch_max` reported |
| P2 = D3 | 2 paths, 27M | yes | ping p50 < 120 ms; goodput vs main | as P1 |
| P3 = S4 | p0 only, unlimited | yes | ping p50 ≤ main S2's p50 + 25 ms (main S4: 706 ms); goodput vs main's S4 (16.7). The single-path target is 2.7 ms, below the RFC's 5 ms: this row carries the goodput risk | as P1; `r_us` ≈ 41 ms, `ivl_us` ≈ 41 ms + L̂ |
| DL | 2 paths, unlimited, `IPERF_ARGS=-R` (download: the server's intake) | yes | as P1, read on the server's `[INTAKE]`; inner retx from the server's nstat | as P1, server side |
| AS | 2 paths, unlimited, p0 at 5 ms one-way (`P0_DELAY=5`), p1 as usual | yes | ping p50 ≤ AS's main 18M ping p50 + 25 ms; goodput vs main | `rtp_min_us` ≈ 10 ms, `rtp_max_us` ≈ 80 ms, `tgt_us` = q·`rtp_max_us` (≈ 5.3 ms at Auto, not q·10 ms); as P1 |
| LR | p0 only at 2 Mbit/s (`P0_RATE=2mbit`), unlimited | yes | goodput vs main (main on intake-gauge: 1.24–1.40 Mbit/s); ping p50 ≤ LR's idle ping + 50 ms (main: 12.3–12.9 s); **`soj` p50 ≤ `tgt_us` + `lhat_us` + 2·T_pkt and `smin` p50 ≤ `tgt_us` + T_pkt**, with T_pkt = 1 196 B · 8 / the run's goodput (≈ 7 ms; main: `soj` p50 11.5–12.6 s) | one packet takes longer than the target (3.5–6.7 ms), so the byte rule governs: `nostarve` > 0; `chan_full = 0` (main: > 0); `sig/ep` reported. The input band (§5.1) applies to the branch's runs: main's LR runs read `r_us` 52–100 ms, out of band, which is expected while the main arm holds seconds of queue |
| P4 = O0 | 2 paths, 18M, p0 out 30 s at t = 40 s | reported | ping p95 < 400 ms, max < 1.5 s (main: p95 1 401 ms, max 7 658 ms) | `r_us` unchanged at the outage (R is p1's 82 ms before and after; `rtp_min_us` steps); `sig` during the outage |
| O1 | 2 paths, 18M, p1 out 30 s at t = 40 s | reported | ping as main ± 10 ms outside the outage | `r_us` ≈ 41 ms once p1 leaves the live set; no burst of `sig` in the second after |
| U1 = R1b, U2 = D1, U3 = S2, S1 | 18M, 9M (2 paths); 12M, 6M (p0) | identity, unless §5.3 M4-c moves a row | `sig = 0` and `dropping = 0`; ping p50 within ±10 ms of main; goodput equal (rate-limited) | `smin` p50 < `tgt_us` (the premise) |
| RT, BK | D4 at `HINT=realtime` and `HINT=bulk` | yes (off-Auto) | ping p50 < 120 ms; goodput vs main at the same hint | per preset, absolute: `tgt_us` = q(δ)·`r_us` (0.050 and 0.100), `smin` p50 ≤ that `tgt_us`, `soj` p50 ≤ `tgt_us` + `lhat_us`; `tgt_us` in the ratio 0.75 : 1 : 1.5 against P1 at equal R (the dial acting, with no step) |
| E1 | D4 with the client namespace at `sysctl net.ipv4.tcp_ecn=1` | reported | `mark > 0`, and `drop` only on the ping's Not-ECT packets; inner TcpRetransSegs < 10 % of main's | `mark`, `drop` |

### 5.5 The bar

- **To pass:** P1, P2, P3, DL, AS, LR, RT and BK meet their predictions, U1–U3 (and S1 per §5.3) hold identity, and every scored row shows its witnesses, including `sig/ep`.
- **If goodput misses:** that is the registered risk. Report it per §5.2. Do not tune.
- **Reported but not scored:** P4, O1 and E1.
- **Separately, not by this session:** the soak harness's `iperf3 -b` catch-up after faults (diagnosis §4).

## 6. What to report

- the head;
- each test's red, then green, output line (T5's red from commit 1);
- T5's utilisation and `sig/ep` at the three presets, and its wall time in CI;
- T5d's R trace and signal counts around each leg death;
- the T7 identity statement (which suites ran, with no golden re-captured);
- the Windows compile status;
- anything in this brief that turned out to be false in the code (with evidence), in place of a workaround.
