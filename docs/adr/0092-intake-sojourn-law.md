# ADR-0092: A sojourn-time law (CoDel) at the TUN intake, the δ seat of the sender's queue

## Status: Proposed (2026-12-15). Derivation: paper §6.8, "The δ seat: the intake's sojourn law". Implementation brief: `docs/derivations/intake-sojourn-impl.md`. Roadmap `rel-law-intake-delta-seat`, which closes `rel-defect-tunnel-standing-queue` (a release 0.1 blocker).

## Context

- **Where the queue sits.** The hand-off gate (§6.8, ADR-0086) moved the sender's queue out of quinn and into the TUN intake. The intake has no law: a 4 096-packet channel (ADR-0011) in front of the kernel tun ring of 500.
- **What the soak measured.** On the release soak's topology, any inner TCP flow that offers more than the tunnel carries holds 1 000–2 500 packets there. Ping p50 is 0.4–0.9 s at two paths and up to 7.7 s during a path outage.
- **RTT follows buffer size alone.** A buffer of 64 + 50 packets brings ping down to 53 ms but cuts goodput from 23.7 to 7.0 Mbit/s, so a bound in packets cannot fix this.
- **The kernel's AQM never runs.** fq_codel on the tun device never engages, because the tun driver tail-drops at its own ring.
- **The paper names this seat as open.** §6.8: "Where δ sits for the queue that now waits in the sender is open."

## Decision

1. **The law.** RFC 8289 CoDel runs at the engine's intake dequeue (`read_packet`, `try_read_packet`). It measures each packet's sojourn from the reader task's fd read, and uses:

   ```text
   target(δ) = q(δ) · min_live RTprop_i
   interval  = max_live RTprop_i + L̂
   ```

   - q(δ) = (b(δ)+1)/30 is §6.1's shipped setpoint.
   - L̂ = max_live L_i is the hand-off loop latency, and it goes in the interval, not the target (RFC 8289 §4.3).
   - The control law is RFC 8289 §5, unchanged.

2. **The signal is per packet.** A packet carrying ECT(0), ECT(1) or CE is marked CE (RFC 3168 §5, with the RFC 1624 checksum update for IPv4). Every other packet, UDP and ICMP included, is dropped at the head of the one FIFO. The law classifies no protocol.
3. **The source decides whether the law applies.** It applies to devices whose source reads only loss or CE: the kernel TUN on Linux and Windows. It does not apply to a source that blocks on the intake. MemTun (`perf`, the sim) keeps today's intake, because a dropped chunk would leave a `perf` object unfinished. This is fixed when the device is built, and it never reads δ, ρ or the hint.
4. **Resource bounds.** The 4 096 channel and the kernel's 500-packet ring stay as resource bounds outside the law, each with a bind gauge (`chan_full`, `ring_drop`).
5. **Gauge and class.** The gauge line is `[INTAKE]` (§6.8). The change is a **law change**, not a fix branch: it adds a law term and reads the dial. It is tested alone in its own session, on a kernel-TUN rig.

## Consequences

- **No mode bit.** The law is continuous and monotone in δ, independent of ρ (it acts before a sequence number is assigned), and order 1 in N with the same expression at N = 1. It is not keyed on a mode.
- **What becomes measurable.**
  - The intake's standing queue becomes about q(δ)·RTprop (2–4 ms on the soak paths), where it was 0.4–7.7 s.
  - The predictions are registered in the brief: overload ping p50 < 120 ms, and goodput within 5 % of main.
  - The known goodput risk is a single CUBIC flow against a setpoint that is small next to its BDP.
- **No `perf` row moves.** The off-Bulk VM harness, which runs on `perf`, cannot prove this law. Its proof route is the kernel-TUN rig carrying a real inner TCP (`tools/soak/soak.sh`). Every `perf` row and sim golden is expected to stay unchanged, but the release binary changes (`binid: expected-change`).
- **What it does not fix.**
  - Host-contention queueing in quinn (D2: β ∝ L).
  - The store cap pinned at its ceiling (F01).
  - Ping waiting behind a bulk flow's transient bursts. Flow isolation (RFC 8290) would fix that, and it is a separate decision.
- **The `tx_paused` comment.** Its claim that the inner flow "sees the growing TUN queue" becomes true only through this law, and the comment is rewritten with it.
