# ADR-0097: The order hold H, a declared dial: how long a flow's later packets wait behind its own gap

## Status: Proposed (2026-12-25). Owner decisions it carries (2026-12-25): order is kept only inside each inner flow (ADR-0096, Accepted); H is how long a flow's later packets may wait behind a gap in that same flow before they are released anyway; the owner's values were Realtime H = 0, Auto and Bulk H = ∞; delivery stays complete at every preset (ρ = 1); presets are named points carrying their H. Second slice of the three-knobs design (roadmap `model-three-knobs`), after ADR-0096 built the unit H acts on. Every named point is H = ∞ until the owner declares Realtime's value: at the VM proof Realtime H = 0 broke the inner-TCP rail at 100+50 (inner TCP −20 %, from PAWS discards of the reordered segments; `release/ohold-vm2.md`, `release/ohold-tcp-diag.md`). Acceptance waits on its VM proof (registration `reg-order-hold`: the content row and an inner-TCP stop row at Realtime, Auto and Bulk as identity controls).

## Context

- **What ADR-0096 left.** A packet waits for the previous packet of its own flow without bound (`t_rel(f, k − 1)` in the min), so a flow's lost or slow-path packet holds every later packet of that flow until it is filled. ADR-0096 decision 3 reserved this knob for the next slice and pinned no H law.
- **What the owner asked.** "only inside the stream we need ordering, ordering according to the ordering percentage input param" (2026-12-25), and the values: Realtime H = 0, Auto and Bulk H = ∞; Realtime's H = 0 failed its VM proof and is returned to the owner (Status). H is a dial, read as a number; the hint is a named point on it.
- **Why seconds, not a fraction of T.** three-knobs §2.7: a fraction of the lifetime cannot be stated at T = ∞ (every preset here) and needs T at the receiver. Seconds need nothing beyond the receiver's own H.
- **What the receiver already has.** The stamp (f, k) on every framed packet (ADR-0096 decision 1) and its own arrival clock. That is everything the law reads.

## Decision

1. **The release law** (paper §3.8.1):

   ```text
   t_rel(p)  =  max( t_avail(p),  min( F(s_p),  t_rel(f_p, k_p − 1),  t_det(f_p, k_p) + H ) )
   t_det(f, k)  =  min{ t_avail(q) : q of flow f, k_q ≥ k }      (the first instant the gap in front of k was seen)
   ```

   - H = ∞ is ADR-0096's rule exactly; H = 0 releases every packet when its own symbol is available. Continuous and non-decreasing in H between them; no packet waits longer than H.
   - The timer belongs to the gap: packets held behind one gap share t_det and go out together, in k order.
   - A gap packet that arrives after its successors were released is delivered on arrival, late and out of order, never dropped. It is the only packet released out of k order.
   - F(s_p) is the floor term ADR-0096 decision 3 requires: every give-up (ρ < 1 today, the sender's floor later) is already in F.
   - The law reads no hint, δ, ρ or path count, and compares H with no literal. H = ∞ is a value: the hold deadline `t_det + H` is not representable, so no timer is armed, by arithmetic.

2. **H is a declared dial.** `order_hold_s` in the config file (seconds; TOML `inf` accepted; NaN or negative is a startup error). Unset, `config::resolve` takes the hint's named point. The receiver gets the number, never the hint.

3. **The named points.** The one hint table, `ProtocolHint::named_point` (`control/fec_rate.rs`; the match moved there from `tail_loss_scale`, which now reads ζ from it), returns (ζ, H):

   | point | ζ (δ = 0.5/ζ) | H | source of H |
   |---|---|---|---|
   | Realtime | 0.01 | ∞ | provisional, until the owner declares Realtime's value. The owner's H = 0 (2026-12-25; real-time media reorders in its own playout buffer, RFC 3550 §5.1) cost an inner TCP 20 % at 100+50 at the VM proof (PAWS discards), so it is not the named point |
   | Auto | 1 | ∞ | owner, 2026-12-25; today's strict per-flow order |
   | Bulk | 100 | ∞ | owner, 2026-12-25; today's strict per-flow order |

   The match keeps its three variant tokens in one scope, so `hint_deny_list.rs` keeps its ceilings; the row's scope is renamed.

4. **No wire change.** H is read at the receiver only; the sender is untouched. A pair of ends with different H is two well-defined receivers, one per direction, not a stall: each end's H governs only what it delivers. Protocol stays v13.

5. **The gauge.** `[CTLD]` (RWM_DIAG, 1 Hz, per receiver, so per direction) gains `flow_ahead` (packets released while an earlier packet of their flow that the hold passed is still missing) and `flow_late` (packets released after a later packet of their flow: the late gap packets, RFC 4737 §3.3's reordered count). Both are 0 at H = ∞ and ρ = 1 by construction; at H = 0 they are the witness that the knob acts.

6. **Built in two commits.** First the law and the dial with every named point at H = ∞, proven identical to main (sim and golden traces unchanged, no re-capture; property tests at H = ∞ on the reliable and the evicting buffer). A second commit setting Realtime H = 0 was built and failed its VM proof; it is not merged, and every named point stays H = ∞. `order_hold_s` still sets H = 0 (the loopback tests use it).

## Consequences

- **An inner TCP inside a tunnel at H < ∞ sees reordering.** Each hole in its connection, and at N ≥ 2 each packet a slower path delivers after its successor on a faster one, arrives out of order. Linux TCP tolerates that up to its reordering window (RFC 8985 §6.2, min_RTT/4 to start, adapted by DSACK); beyond it, spurious retransmits and window cuts until DSACK undo. The registration's Realtime inner-TCP download is the stop row for this cost (goodput rail 0.95); at Realtime H = 0 it was broken (−20 %, PAWS).
- **At H < ∞ content loses its own-flow hold** (no named point now). A paced stream's packets behind its own gap no longer wait for the fill; the gap packet itself is still delivered, late. ADR-0096 removed the cross-flow hold; a finite H removes the rest.
- **No named point changes.** H = ∞ is ADR-0096 term for term at Realtime, Auto and Bulk.
- **The model.** The L0 knob model (`raptorpath-wasm` `knobs.rs` `release_at`, `consumer.rs`; `knobs-visualizer.html`) already carries H as a slider with the three-knobs L6 release, `min(t_detect + H, t_floor + H_f)`, on one stream, and its own named points put Bulk and Auto at H = ∞ and Realtime at H = 0 (the model's points are not the engine's; the engine's Realtime value is open). It has one stream, so the per-flow scope is not modelled; at one flow the engine's law has the same shape (release at the gap's detection plus H; the floor term is the model's `t_floor + H_f`, the engine's F). Its gates (`knob_sim_tests.rs`, `test_knobs*.mjs`) already sweep H and are unchanged; the main visualizer has no H.
- **Memory.** One arrival-order queue entry per held packet, dropped when the packet is released. At H = 0 nothing stays held, but each passed gap is remembered per flow until its packet comes (for the gauge); at ρ < 1 a gap whose packet is given up is never filled, so that set only grows there (ρ < 1 is experimental, ADR-0090). Passing a gap walks every k from the flow's next to the due packet, which is the gap's length.
- **Open, not decided here.** A finite H at Auto or Bulk (three-knobs §4: the owner accepted late out-of-order delivery after a long outage once the release rule ships; its value waits on `meas-disorder-price`). How a late packet is scored at a finite lifetime (late counts as lost only for finite T, not in this slice).
- **Retired debt:** none. **New debt:** none; the law has no constant, clamp or mode switch.
