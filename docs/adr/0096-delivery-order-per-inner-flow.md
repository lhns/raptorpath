# ADR-0096: Delivery order is kept per inner flow; every framed packet carries its flow stamp

## Status: Accepted (2026-12-25). Owner: "only inside the stream we need ordering" (2026-12-25); the owner delegated derivation calls to the coordinator with Fable ("so you can go ahead yourself and fable can solve it", 2026-12-25). Accepted on its VM proof (docs/results/fo-vm1.md, registration reg-flow-order, frozen before the first scored cell): main vs branch on VM1, n = 6, merge-class: the probe's in-order hold falls from 14-30 ms to about 0 on every row; ping p50 x0.60-0.92; goodput x0.967-0.999 (no rail broken); Auto 100+50 dU +0.175 (WINS); one marginal registered goodput-band miss on the 100+50 Realtime rate row (0.9668 against 0.967). Wire: PROTOCOL_VERSION v13, which refuses v12 peers; WindowFloor reserved for the give-up slice. This is the first slice of the three-knobs design (roadmap model-three-knobs); it builds the unit the order knob H acts on, and neither H nor T.

## Context

- **The rule today.** The receiver delivers in tunnel-wide source-seq order. There is one `ReorderBuffer` per direction (`net/receiver.rs`), and one `next_deliver_seq` over the sender's single source-symbol counter.
- **What that costs.** The seat map (direction.md, step 4) found the whole loaded-ping rise on the 100+50 Realtime rate row on main in this hold: +13.2 of +12.5 ms. A 5/s ping has no packet of its own ahead of it. It waits for other flows' symbols on the slower path, and for other flows' lost symbols.
- **Where the order is actually needed.** The order the tunnel cites is order within an inner TCP connection (paper §1.1; RFC 5681 §3.2, duplicate ACKs, are per connection). IP promises no order across flows (RFC 791 §1.2), and the entrance already gives up cross-flow order: DRR++ interleaves flows (paper §6.9, "the claim there is per-flow order").
- **What the receiver cannot learn.** It cannot tell a hole's flow. One source symbol packs packets of several flows (`SymbolPacker`). A repair symbol is a linear combination. The entrance's flow hash is salted per process (`order-hold.md` §3). So the scope has to travel on the wire, per packet.

**The owner (2026-12-25):** "only inside the stream we need ordering, ordering according to the ordering percentage input param."

Delivery order is therefore kept only within each inner flow (one TCP connection, UDP conversation or ping exchange, identified by the entrance's flow key), and never across flows. Within a flow, the order knob bounds how long a gap may hold the flow's later packets.

This is the order knob H of the three-knobs design (lifetime T, delay price δ, order hold H; roadmap `model-three-knobs`, derivation `three-knobs.md` on branch `three-knobs`, b502ca8e). This ADR makes the inner flow the unit H applies to. H itself is not built (below).

## Decision

1. **The framing (ADR-0078's one format) carries a stamp per packet.** The new layout is `[u16 LE len][u16 LE f][u64 LE k][len bytes]`, repeated, with the zero padding still the terminator. `len` counts the payload only. `framing::put_packet` stays the only writer and `framing::unframe` the only reader. A length that overruns the symbol is still `Unframable`, and the tunnel still closes on it (ADR-0078 decision 5).

   | field | width | provenance |
   |---|---|---|
   | `f` | u16 | The bucket of `flow_key(p)` under the entrance's salted hash (`tun/entrance.rs`, `bucket`), into `NQUEUES` = 1 024 = 2^10 queues (RFC 8290's default). The narrowest whole-byte field that holds 1 024 is u16. The salt is one per process, shared by the flow stage and the packer, so in a kernel-TUN process f is the stage's own queue index. A source without a stage (memory devices, the sim) hashes with the same function. |
   | `k` | u64 | That flow's packet counter at the sender, stamped at framing, consecutive per f. It is the same width as the source seq (u64 throughout the engine), and like the seq it never wraps (at 10^9 packets/s, 584 years). So the release needs no serial-number arithmetic (RFC 1982) and no window bound. |

   - **Stamped at framing** (`SymbolPacker::push`), the one site every source packet passes, after the stage's own drops. The entrance therefore makes no k-holes.
   - Seq order is framing order: one packer, one sender task, every emission through `emit_source`. So k increases with s within a flow.
   - **The receiver treats f as an opaque key.** It never recomputes it.
   - **Collisions.** Two flows that hash to one f share one order. That is stronger and safe. They already share one stage queue, a FIFO, so the shared order adds nothing they did not have.
   - **An empty packet** (len 0) is not framed and consumes no k. Today such a push writes a terminator that cuts the rest of its symbol.

2. **The release rule.** For packet p with flow f_p, counter k_p and source seq s_p:

   ```text
   t_rel(p)  =  max( t_avail(p),  min( F(s_p),  t_rel(f_p, k_p − 1) ) )        t_rel(f, −1) = −∞
   ```

   - **t_avail(p)** is the arrival or decode of p's own symbol.
   - **F(s)** is the instant every seq below s is resolved: delivered or decoded, and at ρ < 1 also given up. It is today's `ReorderBuffer` frontier, unchanged.
   - **Sentence:** a packet is released once its own symbol is available and either the previous packet of its flow has been released, or the tunnel-wide frontier has passed it (today's rule).
   - **Today's machine** is this rule with the min's second term absent.
   - **The rule is ONE form** at every hint, δ, ρ and path count. It reads no dial. It is a min of two instants that are both always computed, so it is continuous; there is no sparse-versus-bulk case and no threshold.
   - **Code:** `net/flow_order.rs`, over the untouched `ReorderBuffer`.
     - `on_buffered` handles a symbol that is held above F.
     - `on_frontier` handles a symbol F has passed: an in-order arrival, a contiguous drain, an expiry give-up, a force-drain, a late fill, or the no-buffer arm.
     - Each packet is released exactly once.

3. **Where the order knob acts, now and later.**
   - Today the engine has no H. The only bound on a within-flow gap is the existing tunnel-wide give-up inside F (ρ < 1). ρ enters nowhere else, and that site is recorded debt C9.
   - **This ADR pins no H law.** H acts per flow on this rule's unit. What it needs from the wire is to know which packets of p's flow came before p, and the stamp (f, k) is exactly that; t_avail is the receiver's own observation. So H needs no further wire change. Its release law belongs to the three-knobs' next slice. That law must keep the three-knobs floor term (`t_rel = min(t_detect + H, t_F + H_f)`, `three-knobs.md` §2.6): without it, a packet given up at a finite T would stall its flow at H = ∞.
   - **Open, not decided here:** how ρ maps onto T and H, the three-knobs design's open question. Neither H nor T is built by this ADR; T stays ∞.

4. **What stays tunnel-wide.** These all stay per source seq:
   - the ACK and retention frontier (`next_expected`, `WindowAck`, `received_above`, SACK);
   - the entrance's `RoundClock` D, which reads off that frontier;
   - the decoder prune floor;
   - the ρ = 1 consumer hold (`WindowDelivery::lowest_held`).

   Releasing a packet early changes none of them. `recv_window_ooo` already decouples delivery from that frontier in the same way (`delivered_prefix`).

5. **What is NOT kept.**
   - **Order across flows.** Neither IP (RFC 791 §1.2) nor the entrance (§6.9) ever gave it. An application that orders across two 5-tuples (an ICMP error against its TCP flow, SIP against RTP) was already exposed at the entrance.
   - **Order between a flow's fragmented and unfragmented datagrams.** `flow_key` keys a fragment without ports: a non-first fragment carries none, and attaching it to the 5-tuple would need reassembly state at the sender. So every fragment of a datagram shares one f, kept in order among themselves, and that f differs from the flow's unfragmented packets. This is the entrance's existing behaviour, now also at the exit. It is accepted for three reasons:
     - IP reassembly does not depend on fragment order (RFC 791 §3.2);
     - TCP over the tunnel sends DF segments under PMTU discovery (RFC 1191 / RFC 8201), so a TCP connection's packets are all unfragmented;
     - a flow that mixes the two kinds already had them reordered by the entrance.

6. **MTU.** The per-packet overhead becomes 12 B (len, f, k) plus the 2 B terminator room per symbol. One constant, `framing::max_packet_len(S) = S − 2 − 12`, sets the TUN MTU clamp, the packer's capacity and truncation, and perf's chunk size.
   - The clamp moves from `S − 4` to `S − 14`: from 1 196 to 1 186 B at 1 200 B symbols (Bulk, Auto), and from 508 to 498 B at Realtime's 512.
   - **Cost:** 10 B per packet. For full-size packets that is 10/1 186 ≈ 0.84 % of goodput. A small packet pays relatively more symbol space: a 52 B TCP ACK frames as 64 B instead of 54, and a 64 B probe as 76 B instead of 66.

## Consequences

- **Wire v13** (main + 1 at merge). It is a framing change inside the source symbol; the compact frame and the control messages are unchanged.
  - **Peers must match.** The handshake refuses a version mismatch before any data (`Handshake::deserialize`, ADR-0010). A v12 peer sees "protocol version mismatch: expected 12, got 13" and the connection closes. Nothing old ever reads a v13 symbol.
  - **Reserved in the same bump:** `ControlMessage::WindowFloor { floor: u64 }` (sender → receiver: every seq below `floor` will not be sent again). It is defined and decodable, but nothing sends it in this branch, and the receiver ignores it. It is reserved for the give-up slice (`docs/results/giveup-rule.md` (e)) so that slice needs no v14. Its two-path form is not yet derived.
  - The version pin and the `hotpath_pin.rs` digests are re-captured with the bump. The v9 byte-identity test of `frame_window_packet` is replaced by a v13 layout test. The release binary changes (`binid: expected-change`), and the sim traces change, every cell, because the packets are 10 B shorter and every symbol carries the stamps.
- **Single-flow identity.** With one inner flow, every packet's predecessor is in an earlier or the same symbol. So `t_rel(f, k − 1) ≥ F(s_p)` up to p's own symbol, and the rule releases exactly what F releases, when F releases it. This holds only if no source symbol is empty: the packer emits none, and an empty packet is no longer framed. It is held by a property test over `ReorderBuffer` (`flow_order.rs`), not by the sim traces, which move for the 10 B alone.
- **Multi-flow rows change.** A packet no longer waits for another flow's in-flight or lost symbols. The red test is `tests/per_flow_order_loopback.rs`: on main, a flow's packet cannot pass another flow's hole, and the test fails. `FlowOrder.early_n`, the count of packets released ahead of F, is the executes witness.
  - **N = 1 is not an identity with two or more flows under loss.** Loss holes stop blocking other flows there too.
- **Memory.** Held packets are a subset of the symbols the reorder buffer already holds. The per-flow state is one u64 per f seen, at most 65 536, and one entry per held packet.
- **Gauges.**
  - **`[LAT]`** stays per source seq and is fed when F passes the seq. Its reorder wait R now reads the *frontier wait*: how long the symbol waited for every earlier seq. That is an upper bound on each of its packets' delivery wait, and equal to it with one flow.
  - **`[SEAT] ev=dlv`** is now stamped per packet at its own release, so the probe's `e.hold` seat is its per-flow hold. The line format is unchanged.
  - **`[SUCC]` and `[LATE]`** stay per seq.
  - Every MTU clamp or packet size taken from `S − 4` moves to `max_packet_len`.
- **The in-order guard is re-scoped, not removed.** Roadmap `infra-tunnel-inorder-guard` (`config::reject_tunnel_object_modes` and its tests) pins that a config file cannot switch the tunnel to unordered delivery (`window_out_of_order`). It stays. Its claim and message now read "in order within each inner flow", in the same commit as the rule.
- **ADR-0069's open point 3** ("in-order delivery for an inner TCP ... never re-argued at the tunnel cells") is now scoped to the flow: an inner TCP connection is one flow key, so its segments keep the order the frontier gave them. The tunnel-cell measurement it asks for is still owed. The VM registration measures the probe's hold, not inner-TCP reordering.
- **Retired debt:** none. **New debt:** none. The rule reads no hint, δ or ρ.
