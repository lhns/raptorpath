# ADR-0094: An entrance limiter: flow queues with per-flow CoDel and a user-configured rate at the TUN entrance

## Status: Proposed (2026-12-16; revision 2 the same day after the review of `efe2949d`; revision 3 2026-12-17 describes the built design: flow stage, a user-configured rate, the δ-driven target).
- Owner decision to build: 2026-12-16 (roadmap `rel-law-entrance-limiter`; release 0.1 waits for it).
- Derivation: paper §6.9. Implementation brief (revision 2, historical; the build differs where this ADR says so): `docs/derivations/entrance-limiter-impl.md`.
- Owner 2026-12-16: release 0.1 ships a configured entrance rate (`rate_limit_mbit`); the automatic rate stage goes to 0.2 (`rel-law-entrance-rate`).
- Supersedes the unmerged ADR-0092 (intake sojourn law; `law-intake-delta-seat` `7c9cf9a1`, build `intake-law-build` `fdd588fc`). Does not adopt ADR-0093 (window probe-margin cap, same branches).

## Context

- **No signal reaches the inner flow in time.** The tunnel hides loss, so an inner TCP flow slows down only when the TUN channel overflows. On the VM download row: about 2 700 drops in 120 s, 0.6–1.1 s of queue, and ping 592 / 1 108 ms against 42 ms idle.
- **Upstream brakes only move the surplus.** Two window caps and BBR pacing each emptied the wire queue and filled the entrance by the same amount.
- **The single-FIFO sojourn law (ADR-0092) cost 31 %.** Its interval was shorter than the inner round trip.
- **CAKE on the TUN works at a fixed rate.** At 0.898–0.912 of the tunnel's delivered inner-IP rate it gave ping 83 / 142 ms at −11 % goodput. At 1.018 it failed. During a path outage it failed at every rate.
- **Revision 1's rate law fails.** It was a BBR-style max filter with a probe. A probe needs a standing backlog of a quarter round, and a flow held by per-flow CoDel keeps 0.05–0.16 of one. The law then either pinned the probe on or ratcheted its estimate down (review MF1, fluid model).

## Decision

1. **Flow stage.**
   - RFC 8290 flow queueing: DRR++ over 1 024 salted-hash queues on the inner 5-tuple, new flows served first, and a 4 096-packet total with drop from the head of the fattest queue.
   - RFC 8289 CoDel on each queue, with target T = q(δ)·I + κ(δ)·R_t, q(δ) = (b(δ) + 1)/30, κ(δ) = b(δ) − ½ (R_t not yet measured: the κ term is 0). δ is the only dial it reads, as numbers passed in; the target is continuous in δ.
   - The interval is I = max(100 ms, R_t), one formula for every flow (form a, built). R_t is the tunnel's measured round trip, the minimum over the last 16 rounds. Form b (R_t + 100 ms) stays a test seam (`ENTR_IVL=b`).
   - Signal: CE for ECT packets, a drop otherwise.
   - No hint or ρ is read; δ enters only through q.
2. **Delivered counter.** D = next_expected + received_above, read from every `WindowAck`. It is the tunnel's round clock now and the input of a later rate stage. It is exact at ρ = 1. At ρ < 1 it over-counts by the seqs the receiver gave up on, which errs toward a looser limit.
3. **Rate stage: a user-configured rate; the automatic law is open.**
   - `rate_limit_mbit` (a total, or one number per path, summed over the live paths) sets the admission rate A in inner IP Mbit/s: t_next ← max(t_next, t − τ) + bytes/A, τ = max(MTU/A, L̂). Unset, the stage is the flow queues alone.
   - It does not follow a fall in capacity (a path outage), as CAKE did not. Guidance: about 90 % of the measured tunnel speed.
   - No automatic rate law ships until the paper derives one: an integrating per-path fullness observable, a jitter margin from a quantity that does not contain the queue, and the mean and peak of admission / capacity against the anchors 0.898–0.912 (works) and 1.018 (fails).
4. **Sources.** The entrance applies to the kernel device and its in-memory model only. Blocking MemTun sources, and Windows, keep today's intake; a set `rate_limit_mbit` there is ignored with one startup warning. This is a device property fixed at construction.

## Consequences

- **The kernel-TUN rows and the closed-loop sim are the only stages where the change acts.** The off-Bulk core session is the identity variant. The release binary changes (`binid: expected-change`).
- **What the flow stage gives alone.** Sparse flows (ping, DNS, calls) bypass a bulk flow's entrance queue. A saturating flow still fills the tunnel's own queues, which every flow shares (CAKE F093: 389 / 798 ms). The 0.1 latency goal therefore still needs the rate stage, or a configured rate as CAKE ran. The configured rate is the owner's call (0.1), and it fails during an outage as CAKE did.
- **New engine state.** Per-flow queues (at most 1 024) and a per-seq admission ring. No TCP parsing.
- **Known limits.**
  - Downloads whose round trip exceeds the chosen interval are over-signalled, unless form b is chosen.
  - A full stall is still bounded only by 4 096 packets.
  - The delivered counter needs a give-up count on the wire to be exact at ρ < 1.
