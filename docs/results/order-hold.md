# The order contract and the probe's in-order hold (direction.md step 5, seat: e.hold)

Host only: the seat-map rows already on disk (`evidence\release\seatmap-vm1\sm{1,2}`, n = 6 per arm and row), the code at
main = github/main c25bfe22 (all line numbers; `git diff --stat cfcc9510 c25bfe22 -- raptorpath tools` is empty, so the
binary the rows ran has this code). Scripts and outputs:
`evidence\release\order-hold\` (`hold_cause.py` -> `hold-cause.txt`, `own_flow.py` -> `own-flow.txt`, `loss_vs_rep.py` ->
`loss-vs-rep.txt`). M = main, B = ring raise, as in `seatmap.md`.

**Return: no form closes without the owner declaring X**, where X = *the tunnel's delivery order is scoped to the
inner flow (the entrance's flow key), and the wire carries that scope: every framed packet in a source symbol carries
`(f: u16, k: u64)`, the sender's flow-queue index of `flow_key(p)` and that flow's packet counter, both stamped at
framing. It is an ADR-0078 framing change (protocol v12 -> v13), and it moves the TUN MTU clamp from `symbol_size - 4`
to `symbol_size - 14` (`net/mod.rs:714-721`).*
The receiver cannot learn a hole's flow any other way (section 3). Once X is declared, the form is section 4's.

## 1. Order contract: one sequence space for the whole tunnel

**Yes.** Delivery is tunnel-wide sequence order across every inner flow.

- `net/receiver.rs:153-160`: one `ReorderBuffer` per receiver task (per tunnel direction). It is `new_reliable()` at
  ρ = 1, which these rows ran: the log line from `net/mod.rs:700`, "reliable window mode", is present.
- `net/reorder.rs:11-12, 27`: it "delivers them in sequence order" from one `next_deliver_seq`. The seq is the
  sender's single source-symbol counter, not a per-flow one.
- `net/receiver.rs:984-985` gives the claimed reason: "in-order delivery (default: TCP-in-tunnel and Realtime need
  the frontier)".
- An unordered corner exists (`recv_window_ooo`, `receiver.rs:937-980`). Per `net/mod.rs:1116-1121`, only the native
  object API sets it; "the run() tunnel path never sets window_out_of_order".

**The cited need is order within a flow.** The contract is stronger than that.

- Paper §1.1 (`fec-arq-model.md:69-70`): "A tunnel carrying TCP wants in-order delivery without the latency spikes
  that make the inner TCP collapse." TCP's sequence space, and its sensitivity to reordering (duplicate ACKs, RFC 5681
  §3.2), is per connection.
- ADR-0069 (lines 21-23, 109-112): in-order delivery "for an inner TCP" was "originally a block property ... the
  window path's frontier now provides it, but that equivalence was never re-argued at the tunnel cells".
- Paper §4.11 (line 1222) and §5.5 (lines 1979-1983) treat ordering as "a delivery policy that adds or removes
  L_reorder". Neither derives a cross-flow need.
- IP promises no order across flows, or even within one (RFC 791 §1.2: no mechanisms for "sequencing").
- **The tunnel's own entrance already gives only per-flow order.** Paper §6.9 (line 4059): "With several flows DRR++
  can interleave packets that arrived in the same turn, so the claim there is per-flow order." The entrance
  (`tun/entrance.rs:1-8`, RFC 8290 DRR++ over 1 024 flow queues) reorders across flows before any seq is assigned.

So the receiver enforces a cross-flow order that the paper never derives and that the entrance does not keep.
Tunnel-wide order is stronger than the cited need (order within an inner TCP flow), and the extra strength is exactly
the probe's hold: a 5/s ping waits for other flows' symbols.

## 2. Hold split: (a) predecessor in flight vs (b) predecessor lost

**There is no per-hole record in these logs.** `[SEAT]` stamps only probe packets; `[SUCC] dump=0/0`, because
`RWM_SUCC_DUMP`, `gates.rs:114`, was off. So no probe hold can be tied to the seq it waited on. An exact split needs
that dump, or a `[SEAT] dlv` field naming the releasing hole's outcome. What the data supports is a bracket:

- **(b) hard lower bound, per probe** (`hold_cause.py`). Originals are stamped in seq order (`net/succ.rs:41-46`), so
  every original sent before the probe has arrived by `emit + G`. G is the largest one-way gap of any source symbol on
  any path, from the `[SEAT] ev=owd` windows that can hold the releasing arrival: windows closing in
  `[arr, dlv + WINDOW_US]`, where `WINDOW_US` = 1 s (`net/seat.rs:38`). Hold beyond `emit + G` cannot be an original
  in flight; it was closed by a copy or by repair.
- **Tunnel-wide proxy, not a bound.** Take the tunnel-wide `[LAT]` p0 reorder-wait share whose release was a decoder
  reconstruction or a same-path arrival (`net/lat.rs:26-33`), and multiply it by the probe's hold (`hold-cause.txt`,
  last block). The share is the download's, not the probe's, and it counts every repair release as a loss.
- **The proxy overstates (b): repair mostly rebuilds symbols that were never lost** (`loss-vs-rep.txt`). On fwd, the
  holes closed by repair or a copy outnumber all netem drops on the data direction by 3.7x (rate row), 8.4-14x (Auto)
  and 17-18x (S). The drops also count lost QUIC ACK and control packets, so they over-count lost symbols. Most
  "repair" releases are coding filling in a slow-path symbol that was still in flight: (a) cut short, not (b).
- **So the data gives a one-sided result, not the split direction.md asks for.** (b) is at least the lower bound.
  Its true size sits somewhere under the proxy, with no measured value; that is a settled limitation of these
  logs.

Mean ms per probe packet, fwd + rev summed, ICMP, n = 6 passes (about 1 930 packets per direction per arm):

| row | arm | e.hold | (b) lower bound | (b) tunnel-wide proxy | (a) at most = hold - lower bound | own-flow-only hold | ping falls by |
|---|---|---|---|---|---|---|---|
| H Realtime, rate | M | 13.95 | 0.45 | 4.64 | 13.50 | 0.00 | **13.95** |
| | B | 18.37 | 0.44 | 6.11 | 17.93 | 0.00 | 18.37 |
| H Auto, no rate | M | 22.10 | 0.64 | 7.22 | 21.46 | 0.00 | 22.10 |
| | B | 69.96 | 7.28 | 44.19 | 62.68 | 0.81 | 69.15 |
| S Realtime, no rate | M | 21.94 | 0.56 | 15.57 | 21.38 | 0.05 | 21.89 |
| | B | 46.51 | 0.39 | 40.52 | 46.12 | 0.84 | 45.67 |
| UP control (unloaded) | M | 0.76 | 0.25 | 0.14 | | | |

The per-direction numbers and the six per-pass lower bounds are in `hold-cause.txt`; the lower bound keeps its size in
every pass.

- **Rate row (main):** at least 0.45 ms of the 13.95 ms hold waits for a lost predecessor, closed by a copy or by
  repair after every original had landed. The proxy (4.64 ms) overstates (b). The rest is the 20 ms path skew, which
  agrees with `seatmap.md`'s hold p95 of 19.7 ms against a 19.85 ms wire gap.
- **Finding: on the queue rows the lower bound is degenerate.** On S fwd and Auto B fwd, G includes the slow path's
  standing queue (p1 wire p50 76-133 ms), so the horizon covers almost every hold and the bound reads 0.00-0.01 ms
  by construction, not by measurement. On those rows only the bracket's upper side says anything.
- **Placement can reach only (a).** Under tunnel-wide order it leaves at least the lower bound: 0.45 ms on the rate
  row and 7.3 ms on Auto B. It acts on where the download's symbols go, not on the probe's seat.
- **A per-flow scope removes both (a) and (b)**, down to the own-flow-only hold. That value comes from the
  arrival-only recursion `R_i = max(avail_i, R_(i-1))` over the probe flow's own packets, `own_flow.py`, with
  recovered probes included. It is exactly 0 on three of the six rows, and 0.05 ms on S M: the previous ping went out 200 ms earlier and was
  delivered long before. Auto B and S B keep 0.8 ms, where queued pings overtake one another across paths (a
  within-flow reorder).

## 3. Flow identity of a packet not yet received

**The receiver cannot know it.**

- **The wire format.** A data datagram is the compact frame (`transport/protocol.rs:119, 260-300`): tag, flags,
  `path_id`, `block_id`, `payload_id`, `send_ts`, `batch_seq`, `path_seq`, `eta`, then the symbol bytes. No field
  names a flow.
- **A source symbol arrives in clear inside the frame.** It is systematic: `[u16 len][packet]...`,
  `net/framing.rs:1-8`, inside QUIC's own encryption. So the inner IP header of a packet that ARRIVED is readable
  before any decoding; `seat.rs` `on_arrival` reads it with `unframe`.
- **A repair symbol is a linear combination.** Nothing in it is readable until the decoder rebuilds the source seq.
- **Holes are per source-symbol seq** (`ReorderBuffer` keyed by seq; `[SUCC]` holes are seqs). A missing seq carries
  no information: `succ.rs:11-16` notes that the receiver "never sees the lost symbol" and that more "would need ... a
  wire change".
- **One symbol mixes flows.** `SymbolPacker::push_inner` (`framing.rs:182-216`) appends whatever the stage dequeues,
  in DRR order across flows, until the symbol is full. A packet never spans symbols (an oversize one is truncated, not
  split). So a hole can hold packets of several flows, and a per-symbol flow id is not enough: the scope has to be
  stamped per packet.
- **The receiver cannot recompute the sender's flow index.** `tun/entrance.rs:700-712` salts the hash per process.

- **The stamp has to be made at framing.** `flow_key` (`tun/entrance.rs:330`) is a pure function of the packet's
  bytes. Framing (`SymbolPacker::push`, `frame_window_packet`) is the one site every source packet passes, including
  sources that never reach the entrance (the memory devices, and with them the sim). So f and k are defined there for
  every source, and a source without the entrance hashes with the same function.

So a per-flow release needs the sender to stamp, per framed packet, `(f, k)`. That is X, a wire field in ADR-0078's
framing with a protocol version bump: ADR territory, the owner's.

## 4. The form that X closes

**Sentence.** A packet is released when its own symbol is available and either every earlier packet of its inner flow
has been released, or the tunnel-wide resolved prefix has passed its seq (today's rule).

**Rule.** For packet p, with flow f_p, per-flow counter k_p and source seq s_p:

```text
t_rel(p) = max( t_avail(p),  min( F(s_p),  t_rel(f_p, k_p - 1) ) )        t_rel(f, -1) = -inf
```

- `t_avail` is the arrival or decode of p's own symbol.
- `F(s)` is the instant every seq below s is resolved: delivered or decoded, and at ρ < 1 also given up. This is
  today's `next_deliver_seq` frontier, unchanged.
- Today's machine is the rule with the min's second term absent.
- `f` is the sender's flow-queue index of `flow_key(p)`; `k` is that flow's packet counter. Both are stamped at
  framing, which runs after the stage's own drops, so the entrance makes no k-holes. A k-hole from
  a later loss or a shed is passed by the `F` term, which is how ρ < 1 give-up still works without knowing the
  hole's flows.
- The ACK and retention frontier (`next_expected`, WindowAck, `received_above` and the entrance `RoundClock` D read off
  it, the decoder prune floor) stays tunnel-wide. The `recv_window_ooo` path already decouples delivery from that
  frontier (`receiver.rs:964-979`, `delivered_prefix` / `lowest_held`), so that is the precedent.

**Provenance.** Every symbol is a declared dial, a citation, or a resource bound stated outside the law; no new
constant:

| symbol | source |
|---|---|
| f | the entrance's flow, `tun/entrance.rs:328-345` `flow_key`, hashed into RFC 8290's 1 024 queues |
| field widths | f: u16 (NQUEUES = 1 024 < 2^16), k: u64 (never wraps), so 10 B per packet; the MTU clamp follows: `symbol_size - 4 - 10` |
| per-flow order scope | RFC 791 §1.2; TCP's per-connection sequence space; paper §6.9 line 4059 (the entrance's own per-flow order claim); SCTP and QUIC scope order per stream the same way |
| F | the shipped frontier |

**Invariant check.** It is one rule for every flow, with no sparse-vs-bulk distinction and no hint, δ or ρ read. It is
continuous: a min of two instants, both always computed. ρ enters only through `F`'s existing give-up, which is
recorded debt C9. When f collides, two flows share one order, which is stronger and safe.

**Reach.**

- **Changes:** every row where a packet waits on another flow's hole.
  - On the mapped rows: the probe's hold on all three failing rows, both arms, by the "ping falls by" column.
  - Also any row with ping or echo probes beside a download, at every hint.
- **N = 1 changes too.** With one path there is no skew, so (a) is only in-path reordering. Loss holes, (b), still
  block other flows today, and the rule removes that wait. It is NOT an identity at N = 1 with two or more flows under
  loss.
- **Unchanged:**
  - A single-flow row, apart from the 10 B per packet: with one flow, `t_rel(f, k-1)` reaches `F(s_p)` because every
    source symbol carries that flow. The packer emits no empty symbol: `flush` of an empty buffer returns None,
    `net/framing/tests.rs:286-288`. Other source emitters on the `run()` path were not audited, so the identity is
    owed as a test.
  - The download's own hold: iperf runs one stream (`num_streams` 1), so its wait is behind its own flow's symbols on
    the slow path and stays placement's / the window's seat.
- **Bulk is not mapped.** Bulk sends no repair slots, so its loss holes wait for ARQ, and (b) there is likely larger.
  This is inferred, not read.
- **Wire:** 10 B per packet, and the TUN MTU drops by 10 B (1196 -> 1186 at 1 200 B symbols). The release binary and
  the sim golden fingerprints change (`binid: expected-change`, `GOLDEN_CAPTURE=1`).

**What breaks if order within a flow is the only guarantee:**

1. **Cross-flow order disappears.** IP never promised it, and the entrance already gives it up under load (§6.9). An
   application relying on order between two 5-tuples (for example an ICMP error relative to its TCP flow, or SIP and
   RTP) was already exposed at the entrance.
2. **Fragments.** `flow_key` keys every fragment of a datagram without ports, so they share one queue
   (`entrance.rs:328-329`), but that queue differs from the flow's unfragmented packets. A flow mixing fragmented and
   unfragmented datagrams can be reordered between the two. This is the entrance's existing behaviour, now also at the
   exit.
3. **The gauges defined on the tunnel frontier change meaning.** `[LAT]` R (delivery minus buffered) becomes per
   packet; `[SUCC]` and `[LATE]` stay per seq. Each needs its definition restated and its identity re-asserted.
4. **Peers must match.** The handshake refuses a version mismatch (`protocol.rs:113`, `Handshake::deserialize`).
5. **The TUN MTU clamp shrinks by 10 B.** The inner stack sees a smaller MTU, and a peer or path that relied on
   1196 fragments or re-probes PMTU.
6. **Memory is not new.** The held set is a subset of today's, bounded by the same store.

## 5. Arithmetic: loaded ping if the probe's hold went to its own-flow value (rate row; not a prediction)

Means, from `seatmap.md` and `own-flow.txt`; all other seats are held fixed.

| | probe RTT | e.hold fwd + rev | own-flow-only hold | probe RTT after | unloaded control | rise before -> after |
|---|---|---|---|---|---|---|
| M | 62.82 | 10.65 + 3.30 = 13.95 | 0.00 | **48.87** | 50.28 | +12.54 -> **-1.41** |
| B | 68.80 | 14.09 + 4.28 = 18.37 | 0.00 | 50.43 | 50.03 | +18.78 -> +0.40 |

The loaded ping would fall by 13.95 ms on main.

- **Like for like:** the control carries 0.76 ms of hold that the same rule would also remove (0.25 ms of it
  provably loss-related), so against a per-flow control the rise would be about -0.65 ms.
- **Why main lands below its control:** the packer holds 2.4 ms less under load than unloaded (c.pack fwd -0.99,
  rev -1.45; the symbol fills before the timer). That give-back stays.
- **Seats left in place:** f.chan (+1.6 ms on M) and ring + reader (+0.7 ms).
- **f.chan was not removed.** It is "bursts released by the hold queue" (`seatmap.md`), so it would likely shrink as
  well. That is inferred, not counted.
- **Means only.** No p50 can be derived from per-seat means, and cell2's ping p50 (62.3 ms on M D4P) is not
  recomputed here.

## Open (reported, not pursued)

- **`[SUCC] aban` at ρ = 1.** It reads 3-30 holes per row and arm on Auto and S (`loss-vs-rep.txt`). These runs used
  the reliable buffer, and `succ.rs:55-58` says the class "is structurally empty there and a nonzero reading is a
  finding about the engine". No ledger line seen.
- **What "H" means is contradictory.** `receiver.rs:146-147` names in-order "H = ∞" and unordered "H = 0". Paper §4.11
  (line 1222) and `mod.rs:1116` name H -> ∞ the out-of-order corner.
- **The exact (a)/(b) split** needs `RWM_SUCC_DUMP` on the next seat session, or a `[SEAT] dlv` field naming the
  releasing hole's outcome. These logs give only the lower bound and a proxy.
