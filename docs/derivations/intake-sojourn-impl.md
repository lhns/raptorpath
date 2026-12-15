# Implementation brief: the intake's sojourn law (ADR-0092)

This is for a Sonnet worker. The design is settled; do not reopen it.
- **The law, its provenance and its shape:** paper `docs/fec-arq-model.md` §6.8, "The δ seat: the intake's sojourn law".
- **The decision:** `docs/adr/0092-intake-sojourn-law.md`.
- **The diagnosis and its rig:** `docs/derivations/intake-sojourn/` (`diagnosis.md`, `exp.sh`, `drive.sh`, `table.py`, `ts.py`, and the gauge-only `tunq-diag.patch` it used).

Read CLAUDE.md first. This is a **law change**: it gets one session of its own, is never stacked with another change, and has no env switch and no off path.

## 0. The law you implement (copy it into the code's doc comment, verbatim)

```text
   target(δ)  =  q(δ) · min_{i ∈ live} RTprop_i        q = codel_setpoint_q(pol.delta_b)   (net/store_cap.rs, reuse it)
   interval   =  max_{i ∈ live} RTprop_i  +  L̂          L̂ = max_{i ∈ live} hg.terms(i).l_s()
   s(p)       =  t_deq(p) − t_read(p)                    both from net::now_us()
   RFC 8289 §5 dequeue state machine, unchanged (above ⇔ s > target ∧ intake non-empty after p; interval/√count; 16·interval re-entry)
   signal: ECT(0) | ECT(1) | CE → mark CE (IPv4: RFC 1624 incremental checksum);  anything else → drop
   cold (no live path has ever had an RTprop sample): no signal;  live set empty after an anchor: hold last target/interval
```

Hard rules:
- **No dial branches.** No `if` on hint, δ, ρ or a bit derived from them. δ enters only through `codel_setpoint_q(pol.delta_b)`, read as a number.
- **Not ρ-gated.** The law runs at every ρ.
- **No new constants** beyond the RFC's 16 (the re-entry window), which is cited in the comment.

## 1. Files and functions

1. **New `raptorpath/src/tun/intake_law.rs`.** It is I/O-free and reads no env and no clock; the caller passes times in µs. It holds:
   - `pub(crate) fn intake_target_us(b: f64, rtprop_min_us: u64) -> u64` (= `codel_setpoint_q(b) · rtprop_min_us`, rounded).
   - `pub(crate) fn intake_interval_us(rtprop_max_us: u64, l_hat_us: u64) -> u64`.
   - `pub(crate) fn live_extremes(rtprops_us: impl Iterator<Item = Option<u64>>) -> Option<(u64, u64)>` (min and max over the samples that exist). Feed it the live paths only.
   - `pub(crate) struct IntakeCodel`. Its state is `target_us: Option<u64>` (None = cold), `interval_us`, `first_above_us`, `dropping`, `drop_next_us`, `count`, `lastcount`, plus the gauge counters (§3).
     - `fn set(&mut self, target_us: Option<u64>, interval_us: u64)`.
     - `fn decide(&mut self, now_us: u64, sojourn_us: u64, more_queued: bool) -> Verdict { Pass, Signal }`.
     - It is a per-packet transcription of RFC 8289 §5.5–5.6's `dequeue()` and `dodequeue()`, where the RFC's inner drop loop becomes the caller taking the next packet. Write the mapping in a comment, line by line, against the RFC's pseudocode. `more_queued = false` is the RFC's `bytes() <= maxpacket` at packet granularity.
   - `pub(crate) fn mark_or_drop(pkt: Bytes) -> Option<Bytes>`:
     - `Some(pkt with CE)` for ECT(0), ECT(1) or CE (a CE packet is returned unchanged);
     - `None` for Not-ECT, and for anything `looks_like_ip` rejects;
     - IPv4: the ECN bits are the low 2 bits of byte 1; fix the header checksum per RFC 1624 eqn 3;
     - IPv6: the ECN bits are wholly in byte 1, mask `0x30` (the traffic class's low 2 bits; only the DSCP straddles bytes 0 and 1). IPv4 reads `pkt[1] & 0x03`, IPv6 `(pkt[1] & 0x30) >> 4`; CE is `0b11` in both;
     - copy only on a mark (`BytesMut::from(&pkt[..])`).
2. **`raptorpath/src/tun/mod.rs`.** The source property (ADR-0092 decision 3):
   - **Type.** `TunInterface`'s receive half becomes an enum over the device's source kind: `Stack { rx: lease of mpsc::Receiver<(u64, Bytes)>, law: IntakeCodel }` and `Blocking { rx: lease of mpsc::Receiver<Bytes> }`.
   - **Who builds which.** The kind is fixed by the constructor: `TunDevice::create` builds Stack, while `TunDevice::memory` and `TunInterface::memory` build Blocking, with MemTun's public `feed: Sender<Bytes>` unchanged. `RxHome`/`RxLease` follow the enum.
   - **Read paths.** `read_packet` and `try_read_packet` loop on Stack until a packet passes or is marked: each `Signal` either marks (return the marked packet) or drops (count it, take the next). On Blocking they are exactly today's code.
   - **Other methods.** `has_queued` is unchanged on both kinds. Add `pub fn set_intake_law(&mut self, target_us: Option<u64>, interval_us: u64)`, a no-op on Blocking, and `pub fn intake_gauge(&mut self) -> Option<IntakeGauge>` (None on Blocking).
   - **The sim's Stack device.** Add `TunDevice::memory_stack(mtu) -> (TunDevice, StackFeed)`, the in-memory model of a kernel device, for the sim test. `StackFeed::send(pkt)` stamps `now_us()` and `try_send`s, counting a full channel as `chan_full` and dropping the packet, as the kernel ring would. Gate it behind `#[cfg(any(test, feature = "test-seams"))]`.
3. **`raptorpath/src/tun/linux/mod.rs`.**
   - The reader task stamps `crate::net::now_us()` at the fd read and sends `(t, pkt)`.
   - It counts sends with `try_send` first: on `Full` it increments a shared `chan_full` atomic, then awaits `send` (today's blocking). It also counts total sends.
   - Keep the channel at 4 096. Replace the ADR-0011 comment with: "resource bound outside the intake law (paper §6.8, ADR-0092); bind gauge `chan_full`".
4. **`raptorpath/src/tun/windows/mod.rs`.** The same, with `blocking_send`. Check that `now_us()` is callable from the `spawn_blocking` thread (tokio's clock); if not, capture the runtime handle. Wintun's ring is `MAX_RING_CAPACITY`, not 500, and `ring_drop` prints `na` on Windows. You cannot run Windows here, so make it compile under `cargo check --target x86_64-pc-windows-gnu` if the toolchain allows, and otherwise report it as unverified.
5. **Engine (`raptorpath/src/net/sender_phases.rs`, beside `refresh_store_cap`, the same 5 ms cadence).**
   - Add `refresh_intake_law(...)`. It takes `scheduler.live_paths()`, each path's `min_rtt()` in µs, `hg.terms(id).l_s()` for the same ids, and `pol.delta_b`, and calls `tun.set_intake_law(...)`.
   - It holds the last value when the live set is empty or has no sample, and gives `None` before the first anchor.
   - Call it in `net/mod.rs` next to `refresh_store_cap` (before `tx_paused`).
   - With the gate off, `hg.terms` must give the cold floors (L̂ = 2 ms). Confirm this; do not branch on `hg.on()`.
6. **`raptorpath/src/net/mod.rs`, the comment above `tx_paused` (≈ line 1878).** Replace "the inner flow sees the growing TUN queue and slows down (flow control)" with: the source is paused, and the inner flow is told by the intake's sojourn law (paper §6.8, ADR-0092), CE or drop, not by the queue's growth. That is a comment change only. Check `hoff_gate_tests.rs`' source-string pins (`lettx_paused=...`) still match.
7. **The gauge, `[INTAKE]`.** Emit it once per second under `pol.diag_on`, beside `[HOFF]` (`net/hoff.rs` shows the pattern). §3 gives the fields.

## 2. Tests (write each red first, and show it failing before the code)

| id | where | asserts |
|---|---|---|
| T1 | `tun/intake_law.rs` unit | **Absolute values at the presets.** At RTprop 40 ms, target is 2 000 / 2 667 / 4 000 µs (b = ½, 1, 2 via `span_horizon_b(δ)` at δ = 50, 0.5, 0.005). **Continuity.** Within ±2 % of δ around each preset, target moves by < 2 % and is monotone (non-increasing in δ). **Interval.** `intake_interval_us(82_000, 8_000) = 90_000`. |
| T2 | same | **N absolute.** `live_extremes` at N = 1 gives (r, r), and target and interval equal the single-path expressions. At N = 2 it gives (41 ms, 82 ms) → 2 733 / 82 000 + L̂ (Auto). An empty set or one with no sample gives `None`. |
| T3 | same | **RFC 8289 state machine on virtual µs.** No signal while s ≤ target. No signal while s > target for less than one interval. The first signal comes at first_above + interval. As in RFC 8289 §5.5–5.6, entering the dropping state signals once and sets drop_next = now + interval/√1, so the gaps between successive signals are interval, interval/√2, interval/√3, … The first dequeue with s ≤ target leaves the dropping state. Re-entry within 16·interval resumes count − lastcount. `more_queued = false` never signals (the `nostarve` counter increments). |
| T4 | same | **ECN.** IPv4 ECT(0) and ECT(1) → CE, with the checksum recomputed from scratch equal to the incremental one. IPv6 ECT → CE. CE → unchanged `Some`. Not-ECT (v4 and v6) → `None`. Garbage → `None`. |
| T5 | `tun/intake_law.rs` (model, virtual time, deterministic, no engine) | **The red control test.** See below. |
| T6 | `tests/intake_law_sim.rs` (`sim`, `test-seams`) | **The engine executes the law.** See below. |
| T7 | existing | **Identity.** The full suite stays green and unchanged: `hint_deny_list` and `rho_deny_list` with no new rows (`pol.delta_b` is read arithmetically only), decision pins, sim golden fingerprints with **no** `GOLDEN_CAPTURE` (MemTun is Blocking, so nothing the sim runs may move), `perf_loopback`, `gauge_reachability` (add `[INTAKE]` to it), the visualizer gates via `build_visualizer.sh`, and `formula_agreement`. Any golden that moves is a defect in your change: report it, do not re-capture. |
| T8 | `net/hoff_gate_tests.rs` | **L̂ is not circular.** With fixed hand-off histograms, `terms(id).l_s()` is the same before and after an intake that holds 0 and then 3 000 stamped packets with signals firing. |

**T5, the red control test.** It is a fluid-and-packet model on a µs clock, with one inner flow against the real `IntakeCodel`.
- **The server** serves the intake at C = 2 500 packets/s, about 23.9 Mbit/s at 1 196 B, the soak's two-path capacity. It serves in turns every 5 ms, taking up to C·5 ms per turn (a model of the hand-off batch).
- **The path.** The base RTT outside the intake is 60 ms. The law's inputs are RTprop_min = 40 ms, RTprop_max = 80 ms and L̂ = 5 ms, so at Auto target = 2 667 µs and interval = 85 ms.
- **The source** is a CUBIC sender (RFC 9438: C = 0.4, β = 0.7, Reno-friendly region on). Its application offers 2·C, so the window limits it. It is ack-clocked: an ack returns one base RTT after service. A drop is detected 3 packets later, with at most one reduction per RTT. A CE mark is echoed with the ack and reduces once per RTT, with no retransmission.
- **The run** lasts 60 s from slow start at cwnd 10. Measure from t = 10 s.
- **Assert, on the law intake:**
  - **(A) delay.** The per-interval minimum sojourn is ≤ target in ≥ 95 % of intervals, and the p99 of all packets' sojourn is ≤ target + interval.
  - **(B) goodput.** Packets served ≥ 0.95 · C · 50 s.
- **Assert, on today's intake** (FIFO tail drop at 4 096 + 500, the same source): (A) fails, so the test can tell the two apart.
- **Run it at the three presets.** Assert (A) at all three and (B) at Auto, and print utilisation at each.
- **If (B) fails at Auto, stop and report** the utilisation and the cwnd trace. That is the registered risk: a setpoint small next to the BDP for a single CUBIC flow. **Do not change q, target or interval to pass it.**
- **The ECN variant** (ECT source): the same assertions, plus zero retransmissions.

**T6, the engine executes the law.** Use the `sim_support` harness with one leg (`SIM_LEG0=10,20,0,0,<queue>`) and a `memory_stack` client device, Auto.
- **The source** is a test-side, unresponsive feed of 1 196 B Not-ECT IPv4 packets at 2 × 10 Mbit/s for 3 s virtual. The engine is the real one; the source is unresponsive on purpose, because this test proves wiring, not control.
- **Assert:**
  - an `[INTAKE]` line exists with `src=stack`;
  - `tgt_us == intake_target_us(b_auto, rtp_min_us)`, using the line's own `rtp_min_us` (formula agreement, MEASUREMENT DISCIPLINE rule 1), and `ivl_us == rtp_max_us + lhat_us`;
  - `drop > 0` and `dropping > 0`;
  - **conservation:** packets fed = delivered to the peer + intake drops + `chan_full` drops;
  - **the control run:** the same scenario on a Blocking `memory` device prints `src=blocking`, has no drops, and leaves the existing gauge lines byte-equal to today's.

## 3. The gauge

```text
[INTAKE] t=<s> src=stack|blocking tgt_us= ivl_us= lhat_us= l_share=<L̂/ivl> rtp_min_us= rtp_max_us=
         deq= sig= mark= drop= dropping=<share of dequeues in dropping state> nostarve=<share of above-target
         dequeues exempted> cold=<share of dequeues with target None> smin_p50_us= smin_p90_us=
         soj_p50_us= soj_p99_us= soj_max_us= depth_max= chan_full=<share of reader sends that found the channel full>
         ring_drop=<Δ /sys/class/net/<name>/statistics/tx_dropped | na>
```

- **What each field is for.**
  - `dropping` is the law's bind fraction, under the clamp rule.
  - `chan_full` and `ring_drop` are the binds of the two resource bounds.
  - `cold` and `nostarve` are the binds of the two degenerate branches.
  - `smin` is the premise gauge for "L̂ belongs in the interval, not the target".
- **Cost.** Read the sysfs counter in the 1 s emitter, never on the packet path. Quantiles over the second use a fixed histogram, which needs no allocation per packet.

## 4. Commits

- **Engine.** One engine commit (plus tests). Its message carries `binid: expected-change intake sojourn law (ADR-0092)`, since the release binary changes (ADR-0082). The commit for the `tx_paused` comment may be the same commit.
- **Roadmap.** Update `docs/roadmap/nodes.yaml` node `rel-law-intake-delta-seat` (state, notes) in the same push, then run `python tools/roadmap/build.py` and `python tools/roadmap/check.py`.
- **Cargo** runs only in Docker, on your own fresh cargo volume, which you delete afterwards.
- **No merge.** Push to the branch only if your brief allows it.

## 5. Registration on the kernel-TUN rig (one session, this change alone)

The off-Bulk VM harness runs `perf` through MemTun, so it **cannot see this law**: MemTun is a Blocking source, and every `perf` row is predicted unchanged. The proof route is a kernel-TUN rig carrying a real inner TCP. Use the soak topology through `docs/derivations/intake-sojourn/exp.sh` and `drive.sh` (two netns; p0 20 Mbit/s, 20 ms, 0.5 %; p1 10 Mbit/s, 40 ms, 1 %; netem limit 1 000; PSK; `RWM_DIAG=1`; `HINT` env selects the hint).

**The rig scripts.** They are the diagnosis's, copied as they ran. `drive.sh` expects the binaries at `/runs/<name>-bin` and a `summ.py` that was never committed. Adapt it, or call `exp.sh` directly per row; `exp.sh` is self-contained. The registration reads `table.py` over the row directories, plus the `[INTAKE]` lines.

**`perf` identity.** It is not registered as a VM session. MemTun keeps today's read path, but the hot loop changes (the enum match in `read_packet`, and the 5 ms `refresh_intake_law`). T7 (decision pins, the sim goldens, `perf_loopback`) is the identity proof. If the owner wants a VM `perf` identity row as well, that is a separate, gauge-only session.

**Rig hygiene.**
- **The container.** Privileged, `--cpuset-cpus` pinned to 8 cores, with `/proc/pressure/cpu` recorded per second (`exp.sh` does this).
- **Contended rows.** A row whose `[HOFF]` L on path 0 has p50 > 20 ms is the D2 contention branch, which this law does not address. Mark it contended, exclude it and re-run it.
- **Duration and arms.** Rows run as long as the diagnosis rows did: 120 s on two paths, 90 s on one path, and 150 s for P4 (outage from t = 40 s for 30 s, the diagnosis's O0). The arms are main (the branch's merge base) and the branch, interleaved row by row, **n = 6 per arm** on every scored row. Do not cut n or shorten rows (CLAUDE.md).

**Rows and predictions.** "base" is the same session's main U1 ping p50 (about 89–94 ms historically).

| row | load | scored | prediction (branch) | witness |
|---|---|---|---|---|
| P1 = D4 | 2 paths, unlimited TCP, Auto | yes | **ping p50 < 120 ms and ≤ base + 25 ms**; goodput ≥ 0.95 × main's D4 (main: 22.7–23.7 Mbit/s, ping p50 391–517 ms) | `sig > 0`, `dropping` > 0, `smin` p50 ≤ `tgt_us`, `chan_full = 0`, `ring_drop = 0` (main: ring drops ≈ inner retx) |
| P2 = D3 | 2 paths, 27M | yes | ping p50 < 120 ms; goodput ≥ 0.95 × main | as P1 |
| P3 = S4 | p0 only, unlimited | yes | ping p50 ≤ main S2's p50 + 25 ms (main S4: 706 ms); goodput ≥ 0.95 × main's S4 (16.7) | as P1; `ivl_us` ≈ 41 ms + L̂ |
| P4 = O0 | 2 paths, 18M, p0 out 30 s at t = 40 s | reported | ping p95 < 400 ms, max < 1.5 s (main: p95 1 401 ms, max 7 658 ms) | `rtp_min_us` steps to p1's at the outage; `sig` during the outage |
| U1 = R1b, U2 = D1, U3 = S2 | 18M, 9M (2 paths); 12M (p0) | identity | `sig = 0` and `dropping = 0` (every dequeue passes); ping p50 within ±10 ms of main; goodput equal (rate-limited) | `smin` p50 < `tgt_us` (the L̂-in-interval premise) |
| RT, BK | D4 at `HINT=realtime` and `HINT=bulk` | yes (off-Auto) | ping p50 < 120 ms; goodput ≥ 0.95 × main at the same hint | `tgt_us` in the ratio 0.75 : 1 : 1.5 against P1 at equal RTprop (the dial acting, with no step) |
| E1 | D4 with the client namespace at `sysctl net.ipv4.tcp_ecn=1` | reported | `mark > 0`, and `drop` only on the ping's Not-ECT packets; inner TcpRetransSegs < 10 % of main's | `mark`, `drop` |

**The bar.**
- **To pass:** P1, P2, P3, RT and BK meet their predictions, U1–U3 hold identity, and every scored row shows its witnesses.
- **If goodput misses:** that is the registered risk. Report it with the `smin`, `dropping` and cwnd readings (`ss -ti` in `samples.txt`). Do not tune.
- **Reported but not scored:** P4 and E1.
- **Separately, not by this session:** the soak harness's `iperf3 -b` catch-up after faults (diagnosis §4).

## 6. What to report

- the head;
- each test's red, then green, output line;
- T5's utilisation at the three presets;
- the T7 identity statement (which suites ran, with no golden re-captured);
- the Windows compile status;
- anything in this brief that turned out to be false in the code (with evidence), in place of a workaround.
