# ADR-0095: The path report carries the receiver's one-way delay per path

## Status: Proposed (2026-12-20, draft; not built).
- Owner decision 2026-12-20 (roadmap `rel-law-entrance-rate`): a new field in the per-path report that carries the receiver-measured one-way delay back to the sender, where the entrance limiter sits. This ADR defines the field.
- Design and model: the note `entrance-rate-2.md` (rev 3 of the rate design), today in the coordinator's scratchpad; it moves to `docs/derivations/` before this ADR merges. No rate law is decided here. The note found none that passes the shape check, and the field's first reader is a gauge.
- Wire change in its own bump: main's `PROTOCOL_VERSION` + 1 at merge (ADR-0085's rule, its "Protocol version").

## Context

- **The entrance rate needs a delay reference that admission cannot move.**
  - Seven forms on the tunnel's own sojourn S failed because S has no empty-queue baseline. Behind a hand-set rate, no round reaches it (share 0.00–0.05 over 90 T5 cells; `rel-law-entrance-rate` notes).
  - A one-way delay gives a floor that is not an admission choice.
- **The data is already on the wire.** Every `SymbolBatch` carries `send_timestamp_us`, stamped in `emit_source` at the placement lock, before quinn's queue and pacer. The receiver already reads it at `receiver.rs` `record_arrival` (`batch_send_ts`), today only for the RFC 3550 jitter.
- **The sender cannot see it today.**
  - `PathReport` carries `avg_rtt_us` (the peer's EWMA, monitoring only, ADR-0061) and `jitter_us`.
  - `WindowAck` echoes the stamp, which gives a round trip. A round trip mixes in the reverse direction's queue, and that queue belongs to the other end's entrance.
- **The two clocks differ.** `now_us` is the wall clock at the process's first use plus a `CLOCK_MONOTONIC` delta.
  - Between hosts, recv − send carries a constant offset of either sign and a drift.
  - `CLOCK_MONOTONIC` is slewed by NTP. chrony's default `maxslewrate` is 83 333 ppm, and its Linux driver can set a frequency offset of up to 100 000 ppm (chrony.conf documentation).
  - A difference of two one-way readings on one path cancels the offset. Drift is not cancelled.

## Decision

1. **What is measured.** At the receiver, for every data batch read on path i:
   `o = now_us() − send_timestamp_us`, as a **signed** 64-bit µs value (the offset can make it negative), computed in `record_arrival` beside the jitter.
   It covers the sender's dwell from placement, quinn's datagram queue and pacer, the wire, and the receive kernel up to the engine read.
2. **What is reported.** Per path, over the arrivals since that path's previous `PathReport`:
   - `owd_min_us: i64`: the minimum of o;
   - `owd_mean_us: i64`: the mean of o;
   - `owd_n: u32`: the number of arrivals (0 means no arrival: both statistics are then 0 and must not be read).
   - The three fields are appended at the end of `ControlMessage::PathReport`, so no variant or field before them moves.
3. **No floor on the wire.** The receiver sends statistics of o, not a floor or an excess.
   - The sender forms any floor it needs from successive `owd_min_us`. It reads only differences of o, so the offset cancels at the sender.
   - The floor's horizon and its drift handling stay a law decision and can change without a wire change. This round found no horizon that passes both checks (Consequences).
4. **Cadence.** The field rides every `PathReport`.
   - Today that is `REPORT_INTERVAL` (2 s) on the reliable control stream, one uni stream per message (`send_control`). That is enough for a floor and for a gauge.
   - It is not enough for a rate law. In the fluid model, a 2 s report loses the outage row at every δ preset (after the outage 0.42–0.44 C, in-outage tunnel queue p95 84–425 ms). The model holds up to 0.1 s, degrades at 0.2 s and fails from 0.5 s.
   - A law that reads this field needs it at most about one round old. How it gets there is owner question Q1 below; this ADR does not decide it.
   - The interval that drives the dead-path check and the Ping does not change.
5. **Readers.** At first, a per-path gauge only (`[OWD]`, `RWM_DIAG`): the reported statistics, the sender's floor and their excess. No decision reads the field until a law passes its screen (the scratchpad note's §6).
6. **No dial.** Nothing here reads δ, ρ, a hint or the path count.

## Consequences

- **Wire change, its own bump.**
  - The `PathReport` layout changes. Old and new builds refuse each other at the version check (ADR-0010).
  - Re-captured with it: the version pin (`protocol.rs`, "the wire version moved without its pin"), the `hotpath_pin.rs` digests (their header carries the version), and the `PathReport` literals in `protocol_test.rs`, `ack_delivery.rs`, `rtcp_keepalive_test.rs` and `net/tests.rs`.
  - The release binary changes on purpose. `binid.yml`'s path filter does not cover the touched files (`protocol.rs`, `receiver.rs`, `report.rs`), so the check will not run; the commit still states the change.
- **Cost.**
  - Wire: 20 B per `PathReport`, or 10 B/s per path at today's cadence.
  - Receiver: per arrival, one compare, one add and one increment, in a loop that already runs the RFC 3550 update.
  - Transfer from the receiver task to the report build: one atomic triple per path, as `publish_rx` does today.
- **Clock caveats the consumer must carry.**
  - The offset cancels in any difference of o on one path.
  - Drift does not. A floor kept over horizon H over-reads by up to drift·H. For a floor error below the sender's loop resolution L̂ (≥ 2 ms), H stays under 20 s at 100 ppm. That holds only while neither clock is being slewed fast (a chrony correction, up to about 8 %).
  - A route change that raises the propagation delay by Δ reads as Δ of excess until the floor's horizon passes.
- **What the field does not fix (found in design, the note's §4).**
  - A sliding minimum reads a queue that never empties within the horizon as propagation.
  - In the VM rows the field's evidence came from, the data direction's per-window p10 sat 45–163 ms above the all-time floor on the unlimited rows, with 0–19 % of windows within 1 ms of it.
  - Under the window cap it sat 10–23 ms above on three of four path-rows; on the fourth (H23 p1) it was 0.2 ms, with 76 % of windows at the floor.
  - The earlier reading, "per-2 s minima stay at propagation", read the `[WSTAMP]` `min=` token, which is a running all-time minimum.
  - Whether a per-round minimum reaches the floor under a working entrance rate is not measured. That is the gauge's first question.
- **Not decided here:** the rate law, the floor's horizon and drift bound, the per-round transport (Q1), and the earlier receiver-timestamp field that ADR-0078 moved to "the next version" (unbuilt, a different quantity).

## Owner questions

- **Q1 (cadence for a law).** Default: (a).
  - (a) The same `PathReport` also goes as a control datagram (`send_control_datagram`, `Lane::Ctrl`, unreliable) at most every 100 ms per path, once a law needs it. About 110 B × 10 /s, about 9 kbit/s per path and direction. A lost one is replaced by the next.
  - (b) The per-batch excess on `WindowAck` (4 B per ack, about 8 kB/s per path at 20 Mbit/s). This is outside the placement approved on 2026-12-20.
  - (c) Gauge use only; no law reads the field.
