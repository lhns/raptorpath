# ADR-0092: A sojourn-time law (CoDel) at the TUN intake, the δ seat of the sender's queue

## Status: Proposed (2026-12-15; revised the same day after an independent review: same-RTT sizing, the byte rule, the leg-death step, a closed-loop guard; revised 2026-12-16 after the second review (MF1–MF4): paired with ADR-0093, the window cap, as one change, `docs/derivations/latency-fix-impl.md`). Derivation: paper §6.8, "The δ seat: the intake's sojourn law". Implementation brief: `docs/derivations/intake-sojourn-impl.md`. Roadmap `rel-law-intake-delta-seat`, which closes `rel-defect-tunnel-standing-queue` (a release 0.1 blocker).

## Context

- **Where the queue sits.** The hand-off gate (§6.8, ADR-0086) moved the sender's queue out of quinn and into the TUN intake. The intake has no law: a 4 096-packet channel (ADR-0011) in front of the kernel tun ring of 500.
- **What the soak measured.** On the release soak's topology, any inner TCP flow that offers more than the tunnel carries holds 1 000–2 500 packets there. Ping p50 is 0.4–0.9 s at two paths and up to 7.7 s during a path outage.
- **RTT follows buffer size alone.** A buffer of 64 + 50 packets brings ping down to 53 ms but cuts goodput from 23.7 to 7.0 Mbit/s, so a bound in packets cannot fix this.
- **The kernel's AQM never runs.** fq_codel on the tun device never engages, because the tun driver tail-drops at its own ring.
- **The paper names this seat as open.** §6.8: "Where δ sits for the queue that now waits in the sender is open."
- **Where the queue sits depends on the window** (2026-12-16). On a clean host the overload sat mostly on the wire, admitted by `bbr_rs`'s 4.7–9.5 BDP window, with the intake empty on paced sources just above capacity. Capping the window at its probe margin (ADR-0093) moves the whole overload into the intake (590–655 ms on the unlimited rows). Neither law fixes latency alone, so they ship as one change.

## Decision

1. **The law.** RFC 8289 CoDel runs at the engine's intake dequeue (`read_packet`, `try_read_packet`). It measures each packet's sojourn from the reader task's fd read, and uses:

   ```text
   R         = max_live RTprop_i
   target(δ) = q(δ) · R
   interval  = R + L̂
   above(p)  ⇔ s(p) > target ∧ bytes queued after p > the largest packet seen
   ```

   - q(δ) = (b(δ)+1)/30 is §6.1's shipped setpoint: 5 %, 6.7 % and 10 % of R at the three named points, the RFC's band of one RTT (§3.2).
   - Target and interval are sized from the same round trip, R, as the RFC sizes both from one RTT. R is the slowest live path's RTprop: every inner flow is striped over every live path, so that is a lower bound of every flow's round trip (§3.1: "the maximum round-trip time of all the connections sharing the buffer"). The first draft's target on the fastest path put target/interval at 2.2–4.5 %, below the band, and is withdrawn.
   - A leg's death steps R once (only when the slowest leg dies); the state machine carries over, so the step adds no signal before the old schedule allowed. Holding R for an interval after a death was drafted and dropped: a law term with no cited provenance.
   - L̂ = max_live L_i is the hand-off loop latency, and it goes in the interval, not the target (RFC 8289 §4.3).
   - The byte rule is RFC 8289 §4.1 and §5.6 (`bytes() <= maxpacket`): no signal while at most one maximum-size packet waits behind the head. It is what keeps a slow path, where one packet takes longer than target, from being over-signalled.
   - The interval is a lower bound of the inner round trip (resequencing, ARQ and path queues are not in it). Under the cap the shortfall is measured (inner RTT net of the intake = 1.14–1.42 intervals at p50 on saturated rows), and the over-signalling it implies is a registered prediction: signals per episode n(k) = 2 at the median (paper §6.8). The rule fixed before the gauge readings (brief §5.3) was applied with its path-queue term read; it does not close S1's gap, so the formula stands.
   - The control law is RFC 8289 §5, unchanged. Its state is fresh for each session the device is attached to.

2. **The signal is per packet.** A packet carrying ECT(0), ECT(1) or CE is marked CE (RFC 3168 §5, with the RFC 1624 checksum update for IPv4). Every other packet, UDP and ICMP included, is dropped at the head of the one FIFO. The law classifies no protocol.
3. **The source decides whether the law applies.** It applies to devices whose source reads only loss or CE: the kernel TUN on Linux and Windows. It does not apply to a source that blocks on the intake. MemTun (`perf`, the sim) keeps today's intake, because a dropped chunk would leave a `perf` object unfinished. This is fixed when the device is built, and it never reads δ, ρ or the hint.
4. **Resource bounds.** The 4 096 channel and the kernel's 500-packet ring stay as resource bounds outside the law, each with a bind gauge (`chan_full`, `ring_drop`).
5. **Gauge and class.** The gauge line is `[INTAKE]` (§6.8). The change is a **law change**, not a fix branch: it adds a law term and reads the dial. It is tested alone in its own session, on a kernel-TUN rig.

## Consequences

- **No mode bit.** The law is continuous and monotone in δ, independent of ρ (it acts before a sequence number is assigned), and order 1 in N with the same expression at N = 1. It is not keyed on a mode.
- **What becomes measurable.**
  - The intake's standing queue becomes about q(δ)·R (2.7–5.5 ms at Auto on the soak paths), where it was 0.4–7.7 s.
  - The predictions are registered in `latency-fix-impl.md`, with the cap present: saturated ping p50 ≤ 120 ms with its derived budget, held rows below capacity ≤ idle + 50 ms, goodput ≥ 0.95 × main, derived as one CUBIC flow's cycle against the setpoint (u = 0.95–0.96 of the capped capacity, 0.96–1.01 of main).
  - The known goodput risk is a single CUBIC flow against a setpoint that is small next to its BDP: on one 40 ms path the target is 2.0–4.1 ms, below the RFC's 5 ms default (§4.3).
  - The premise that each turn empties the intake at underload was read on the gauge-only branch (VM1, clean host, n = 2) under rules fixed beforehand: smin p50 0.01 ms on S1, U1, U2 and O1, so it holds (M4-a). The interval rule (M2) fired on S1 (k = 1.21) and O1 (outage queue); its path-queue term, read since from the rows' `[DIAG]` logs, is 0–1 ms on S1 and cannot close it, so the interval stays R + L̂, a lower bound. Formula unchanged.
  - At 2 Mbit/s the 4 096-packet channel is about 34 s, and the gauge rows held 11.5–12.6 s there. The low-rate row (LR) is scored: the byte rule and the target bound it, with its input band on the configured delay plus one packet's serialization.
- **No `perf` row moves.** The off-Bulk VM harness, which runs on `perf`, cannot prove this law, and no MemTun guard can (roadmap `meas-guard-kernel-tun-blind`). Its standing guard is a closed-loop sim test: a CUBIC-like inner source against the real engine through an in-memory kernel-device model, on bbr_rs paths with loss, in CI's `sim` job. It is written red against today's tail-drop intake before the law lands. The registration route is the kernel-TUN rig carrying a real inner TCP (`tools/soak/soak.sh`). Every `perf` row and existing sim golden is expected to stay unchanged, but the release binary changes (`binid: expected-change`).
- **A full stall is still bounded only by the 4 096 channel.** The law decides at dequeue; with no dequeue it cannot signal. This goes into known-limits when the law merges.
- **What it does not fix.**
  - Host-contention queueing in quinn (D2: β ∝ L).
  - The store cap pinned at its ceiling (F01).
  - Ping waiting behind a bulk flow's transient bursts. Flow isolation (RFC 8290) would fix that, and it is a separate decision.
- **The `tx_paused` comment.** Its claim that the inner flow "sees the growing TUN queue" becomes true only through this law, and the comment is rewritten with it.
