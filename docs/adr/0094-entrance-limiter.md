# ADR-0094: An entrance limiter: admission below the measured delivery rate, flow queues, per-flow CoDel on the flow's own round trip

## Status: Proposed (2026-12-16). Owner decision to build: 2026-12-16 (roadmap `rel-law-entrance-limiter`; release 0.1 waits for it). Derivation: paper §6.9. Implementation brief: `docs/derivations/entrance-limiter-impl.md`. Supersedes the unmerged ADR-0092 (intake sojourn law; `law-intake-delta-seat` `7c9cf9a1`, build `intake-law-build` `fdd588fc`). Does not adopt ADR-0093 (window probe-margin cap, same branches).

## Context

- **No signal reaches the inner flow in time.** The tunnel hides loss, so an inner TCP flow slows down only when the TUN channel overflows (VM download row: about 2 700 drops in 120 s, 0.6–1.1 s of queue, ping 592 / 1 108 ms against 42 ms idle).
- **Upstream brakes only move the surplus.** Two window caps and BBR pacing each emptied the wire queue and filled the entrance by the same amount.
- **The single-FIFO sojourn law (ADR-0092) cost 31 %.** Its interval was the paths' round trip (91 ms) against an inner round trip of 149–280 ms. Speed followed the interval: 0.69 / 0.80 / 0.92 at 1× / 2.5× / 4× (sim).
- **CAKE on the TUN works at one point.** At 0.898 of the tunnel's delivered inner-IP rate it gave ping 83 / 142 ms at −11 % goodput. At 1.018 it failed (256 / 622 ms). It failed at every rate during a path outage, because its rate is fixed (`release/cake-rows-vm`).

## Decision

1. **Rate stage.** Inner packets leave the entrance at A(t) = (1 − ε)·Ĉ·(1 + p·π(t)).
   - Ĉ is a max filter over the last 16 packet-timed rounds that were not source-limited, of end-to-end delivery-rate samples in inner IP bytes (draft-cheng-iccrg-delivery-rate-estimation §2.2–2.3).
   - Once in every 8 rounds a probe raises A by p = 1/4; its verdict is the sample of its last packet, one round later. The next round probes again while the probe is delivered at its own rate (BBR's ProbeBW cycle and ProbeBW_UP).
   - ε = 1/10, from CAKE's measured working point.
   - A = +∞ until BBR's full-pipe test passes.
   - No hint, δ or ρ is read.
2. **Flow stage.**
   - RFC 8290 flow queueing: DRR++ over 1 024 salted-hash queues on the inner 5-tuple, new flows served first, a 4 096-packet total with drop from the fattest queue's head.
   - RFC 8289 CoDel on each queue, with interval I_f = max(R̂_f, R_t) and setpoint T_f = q(δ)·I_f.
   - R̂_f is the flow's inner round trip, measured passively from TCP timestamps at the tunnel endpoint, which sees both directions. A flow with no samples gets 100 ms (RFC 8289 §4.2).
   - Signal: CE for ECT packets, a drop otherwise.
3. **Sources.** The entrance applies to the kernel device and its in-memory model (`memory_stack`) only. Blocking MemTun sources (`perf`) keep today's intake. This is a device property fixed at construction, as in ADR-0092.
4. **What is not adopted.** The window cap of ADR-0093, and a δ-dependent ε. ε has one measured point; the dial acts through q(δ).

## Consequences

- **The kernel-TUN guard is the only ACTS stage.** Every `perf` row, every existing sim scenario and the off-Bulk harness run MemTun and are unchanged by construction. The off-Bulk core session is the identity variant. The kernel-TUN rows and the closed-loop sim test (built on `intake-closed-loop` `000c968c`) carry the law. The release binary changes (`binid: expected-change`).
- **Goodput.** Under one saturating flow about 0.92 of main is expected on the VM (owner bar 0.89). The margin is thin, and the sim may read lower (0.85–0.92). Below saturation there is no change.
- **Outages.** A path outage is followed within 16 loaded rounds (2–5 s on the soak's outage row), with no mode bit.
- **New engine state.** Per-flow state at the entrance (at most 1 024 queues) and a passive TCP-timestamp table, also read at the egress.
- **Known limits.** Bulk QUIC or UDP flows with round trips above 100 ms are over-signalled. A full stall is still bounded only by 4 096 packets.
- **Paper and docs.** Paper §6.8's open δ seat now points to §6.9. ε joins the open-constants register (§11.2) until a second working point is measured.
