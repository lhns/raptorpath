# The loss feed counts local send-buffer drops as wire loss (ledger E06), and the low-rate over-read

Roadmap nodes `rate-defect-loss-feed-local-drops` and `rate-defect-loss-feed-low-rate`. This is a design from source, stored rows and one sim red cell.

**Revision 4 (2026-12-14): S is ported to main as the bug-fix branch `fix-loss-feed-local`** (always on, no switch), after new VM evidence at c8 Realtime with the gate on. Mechanism, the gate's part, the port and its results: §12. The earlier deferral ("with the gate on, member 2 should be inert") held at c8 Auto only.

**Revision 3 (2026-12-02): S is built** on branch `lossfeed-build`, stacked on `inflight-fix` (8082d61a), after a second review (A1-A6, folded into §4, §6 and §9 below). Results, bench and log tokens are in §11. Not merged: engine merges wait for plan 69c2 and the off-Bulk guard.

**Revision 2 (2026-12-02), after an independent review of 51b9e814.** The review reproduced the mechanism, every stored number and the low-rate verdict. It found that fix S as written was not ready to build. This revision changes the following:
- The law now applies the credit first and feeds the estimator only (§6). The old form contradicted the shipped pair.
- A drop is released into the match only once the acked frontier has passed its sequence (§6). The old count-and-carry form fed zero loss during eviction episodes and then spiked, which a per-ack EWMA does not average out.
- The count is lane-aware and sequence-tagged, and it is taken at the send site by replaying quinn's drop-oldest loop (§4). The old publish-time count also counted control datagrams and could over-pop when quinn's free space saturates.
- S is scoped to the WindowAck arm. The two default-off arms are bounded by tests instead (§5.7).
- Never-evict is restated by its real cost (§5.5), and what carries overload after S is named (§5.8).
- The red cell has been run in Docker (§7).
- Citations are corrected.

Source lines are at `github/main` 88aab17d (the ledger's `loc` lines for E06 are stale). quinn is 0.11.9, quinn-proto 0.11.14 (`Cargo.lock`). Stored rows:
- plan 69b stage A, `docs/l1-raw/hoff69/69b/a/diag-ld.tgz`, read by `hoff69/post/evict.py` (`evict-a.out`);
- VM batch 1 stage A, `docs/l1-raw/vmb1/sa-diag-ld.tgz`, re-read with the same `evict.py` (`hoff69/post/evict-vmb1-sa.out`);
- plan 69b stages L, P, RT and A, read by `hoff69/post/ltruth.py` (`ltruth-l.out`, `ltruth-p.out`, `ltruth-rt.out`, `ltruth-a.out`), with the Monte Carlo `hoff69/post/ge_mc.py` (`ge_mc.out`).

## 0. Short answer

**Local drops (c8 Auto).**
- **The mechanism.**
  - Every window datagram takes its per-path sequence before it reaches quinn.
  - quinn's `send_datagram` evicts the oldest queued datagram when its 4 MiB buffer is over capacity.
  - The receiver's `PathBatchTracker` then sees the evicted sequence as a gap and charges it as loss. So the estimator is fed `(L + D)/E` where the rate laws need `L/(E − D)`.
- **Recommended fix (S, revision 2).**
  - The I/O owner replays quinn's drop-oldest rule on a mirror of its own hand-offs. It thereby learns each evicted data datagram's per-path sequence at the moment of eviction.
  - The WindowAck arm takes its shipped pair `(e, r)` after the late-arrival credit. It subtracts `m`, the number of dropped sequences that the acked frontier `cum_expected` has now passed (at most `e − r`).
  - It feeds `(e − m, r)` to the estimator only. The release, `sched.ack` and the ackdiag gauge keep `(e, r)`.
  - There is no wire change and no receiver change. Each ack's fed loss is the wire loss of that ack's delta, not only the total.
  - Where nothing is dropped the fed pair is bit-identical to today's. The binary and the owner's lock pattern do change.
- **Is S ready to build? Not yet.**
  - Owed first: the paper edits (§6), and one owner decision on the hot-path cost (§4: an 8-byte sequence tag per staged datagram, and a `stats()` read per send while the queue is full).
  - The design questions the review raised are settled here.
- **The red cell runs red on main** (§7). With a 64 KiB quinn buffer, fed/truth reads **1.682**, outside [0.90, 1.10]. Its green control (the shipped buffer) reads **1.000** with `full = 0`.
- **Prevention is a separate question.** Preventing eviction (quinn's non-dropping `send_datagram_wait`, the buffer bound of K11, the hand-off gate) is a queue-policy behaviour change, not a feed fix (§5).

**Low rate (stage L).**
- **It is not a feed defect. It is the truth instrument's population.**
- `[TRUTH]` divides the qdisc's losses by every UDP packet on the leg. At L, 42-43 % of those carry no engine datagram (QUIC ACK-only packets).
- Against the engine's own datagrams the fed loss reads **0.973-0.994 on 12 of 12 rows**. Those datagrams lose 3.30 %, the other packets 1.52 %.
- The cause is netem's per-packet Gilbert-Elliott chain sampled conditionally: an ACK-only packet exists only after a delivered datagram (Monte Carlo: 3.48 % against 1.31 %).
- **The fix is in the truth clause** (`truth_line`, `tools/l1/truth_check.py`). The engine is not touched.

## 1. The code path, eviction to fed loss

| step | where (88aab17d) | what |
|---|---|---|
| 1. sequence taken | `net/emit_source.rs:487` (source); the other seven `batch_counter.next(` sites (`inflight-count.md` §2) | `BatchCounter::next` (`net/mod.rs:3776-3789`) stamps `path_seq`, the per-path sequence the tracker reads |
| 2. staged | `transport/quic.rs:788` `send_symbols` / `:824` `send_symbol` → `transport/io_owner.rs:1710` `TxBatch::stage` → `IoCmd::Send` | the sequence is in the payload from here on |
| 3. handed to quinn | `transport/io_owner.rs:1303` → `send_one` `:1583`, `conn.send_datagram(b)` `:1602`; the L0 shim's release `:1467` | quinn 0.11.9 `Connection::send_datagram` calls `datagrams().send(data, true)`, so dropping is allowed |
| 4. eviction | quinn-proto `connection/datagrams.rs:38-48` | `while outgoing_total > datagram_send_buffer_size { pop_front }`, then `push_back`. quinn counts nothing. `DATAGRAM_SEND_BUFFER` = 4 MiB (`transport/quic.rs:229`, set at `:971`, `:1016`) |
| 5. the gap | `net/receiver.rs:1304-1312` → `PathBatchTracker::record_batch` `net/mod.rs:3855-3896` | the next arrival above the evicted sequence adds `gap × 1` to `total_expected` |
| 6. on the wire | `net/receiver.rs:2036-2037` | `cum_expected` and `cum_received` ride every `WindowAck` |
| 7. one pair, four consumers (WindowAck arm, default) | `net/control_msg.rs:534` → `ack_merge_counter_delta` `scheduler/path.rs:370-384` | it applies `LossCredit` (`control/estimator.rs:35-57`) to the raw delta and returns `(e, r)`, r ≤ e |
| | the four consumers | the ackdiag gauge `:551`; the delivery release / `sched.ack(d_received)` `:557-565`; `estimator.record_batch(le, lr)` `:637`; the loss release `release_in_flight(e − r)` `:649` |
| 7'. per-batch Ack (`RWM_ACK_MERGE=0`) | `control_msg.rs:327-339` → `credit_ack_pair` `path.rs:252` | per batch, no cumulative counter |
| 7''. `RWM_LOSS_SENT_TRUTH=1` | `control_msg.rs:627-632`, `:327-333` → `sender_truth_loss_delta` / `_batch` `path.rs:208`, `:274` | `symbols_sent` is counted at hand-off (`emit_source.rs:523`), so it includes evicted datagrams |
| 8. read out | `net/diag.rs:714` `plc=` = `LossEstimator::cumulative_loss` (`estimator.rs:557`) | the value `evict.py` and `truth_check.py` compare with `[TRUTH]` |
| 9. receiver's RX feed | `net/receiver.rs:2147` → `record_incoming_loss` `:2248-2255` | the same tracker pair feeds the receiving endpoint's `RxEstimator` (§5.6) |

Three things on this path also count each evicted datagram, and they are correct as they are:
- **In-flight release.** `control_msg.rs:649` releases `e − r`, which includes it. The datagram is no longer in flight (`inflight-count.md` §4.3).
- **The audit.** `dgq<i>[full=]` counts sends that met `datagram_send_buffer_space() == 0` (`io_owner.rs:1593-1599`). That is quinn's eviction predicate, read only under `RWM_DIAG`.
- **`dgev<i>=`.** It reads `hand − tx`: evictions plus what is still queued (`net/diag.rs:783-805`).

The paper states the defect as design: `docs/fec-arq-model.md:4845` says "datagrams dropped in quinn's buffers count as loss".

## 2. Evidence (stored rows, post hoc)

**Plan 69b stage A** (Auto, ρ = 1, 600 MB; `evict-a.out`):

| cell, arm | rows | leg 0 fed/truth | leg 0 `full=` | `fed − lost` over `full` |
|---|---|---|---|---|
| c8 B (main) | 6 | 1.20 / 2.42 / 3.22 (min / median / max) | 2 642-34 011 | 0.99-1.00 |
| c8 Z (arms off) | 6 | 1.39-3.76 | 5 199-40 587 | 0.99-1.00 |
| c8 G (gate) | 6 | 0.996-1.002 | 0 | — |
| c8 leg 1, B | 6 | 0.99-1.08 (s42 r1: `full=342`, 1.075) | 0-342 | 0.65 on the `full=342` row |
| c2 B, G, Z | 18 | 0.998-1.004 | 0 | — |

**VM batch 1 stage A** (`evict-vmb1-sa.out`, scheme 67, 60 rows):
- c8 S2 leg 0 reads 1.26 / 1.46 / 2.12 on 12 of 12 rows, with `full=` 3 676 / 6 086 / 16 347. Excess over `full` is 0.985-1.004 per row.
- S2 leg 1 reads 0.97-1.28 (`full` > 0 on 4 rows, up to 1 352).
- The copy arms B0 and S1 read 0.99-1.01 at c8 on both legs.
- All 30 c2 rows read 1.00 with `full = 0`.

**What is measured, and how far it holds.**
- On the rows with large `full` (2 600 and up), the excess equals `full` within 1-2 %.
- On the small-`full` rows (135-1 352) the ratio is 0.28-0.88 (the review's reading), with one negative: −110 against `full` 139. There the excess is inside the wire-loss count's own noise, which is a few hundred.
- The reverse does not hold exactly either: one `full = 0` row reads 1.0124 (69b Z s7 r1 leg 1).
- So the evidence is "the excess is the evictions where evictions dominate". It is not "on every row".

**What is not measured.** Which sequences quinn evicted: quinn logs only a `trace!`.

**Why c8 and not c2** (a shape, not a derivation).
- The K review (`docs/derivations/ledger-wave/K.md`, K11 item 5) compares the store's datagram reach N·P·s with the 4 MiB buffer: 2.53 MB at N = 1 against 5.05 MB at N = 2.
- That review's falsifier was "a stored N = 2 row with `full` > 0". The rows above are that falsifier.

## 3. The honest quantity

The rate laws need the erasure rate of the channel they buy repair against: the share of path-i datagrams that left this host and did not arrive. Per path i, cumulative:

```text
  E_i = R_i + L_i + D_i^c                     (identity over the sequences at or below the highest seen)
  ε_i = L_i / W_i ,   W_i = E_i − D_i^c ,   L_i = E_i − R_i − D_i^c
```

- **E_i**: the path-i sequences at or below the highest one the receiver has seen (`total_expected`, carried as `cum_expected`).
  - Provenance: measured, the receiver's counter.
- **R_i**: path-i datagrams received (`total_received`, `cum_received`).
  - Provenance: measured.
- **D_i^c**: path-i data datagrams that took a sequence, never left the host, and whose sequence is at or below the highest seen.
  - Provenance: measured, the owner's sequence-tagged drop log (§4) filtered by the acked frontier (§6).
- **W_i**: what reached the wire, at or below the highest seen.
- **L_i**: lost on the wire.
  - Provenance: the identity. Each sequence at or below the highest seen is received, lost on the wire or dropped locally.
  - The tracker's two edges remain: reorder, credited by `LossCredit`, and the first datagram (`inflight-count.md` §5).

**Shape check.**
- Per path, order 1 in the path count, dimensionless, in [0, 1].
- No δ, ρ or hint input, and no constant.
- `D = 0` gives exactly today's `(E − R)/E`.
- The quantity is not "loss as the decoder sees it": an evicted datagram is still a hole the receiver must fill (§5.2).

**Why the laws need ε and not (L + D)/E.**
- At a full drop-oldest queue, each datagram handed evicts an older one, and quinn transmits at its own window rate.
- So repair bought against D displaces older datagrams one for one, and it does not cover D.
- Feeding D into ε̂ closes a loop: more repair, more eviction, a higher ε̂.
- D is a sender overload signal (§5.8).

## 4. The live drop log

**quinn's queue** (quinn-proto 0.11.14 `connection/datagrams.rs`) leaves in three ways:
- **`write`** (`:166-183`) pops the front, and pushes it back if it does not fit the packet. Each datagram written increments `stats.frame_tx.datagram` once (`connection/mod.rs:3337-3341`), and DATAGRAM frames are never retransmitted.
- **The send-time eviction** (`:38-48`) pops the front while `outgoing_total > cap`, before the push.
- **`drop_oversized`** (`:147-159`, called on a black-hole MTU reset, `connection/mod.rs:1767-1773`) runs a `retain` over the whole queue.
  - This is **unreachable by default.** `apply_mtu_floor` (`transport/quic.rs:921-940`) sets `min_mtu = initial_mtu = 1350`, above the 1 312-byte largest datagram, so the reset never makes a queued datagram oversize. It is reachable only with `RWM_MTU_FLOOR=0`.
- `send_buffer_space()` is `cap.saturating_sub(outgoing_total)`. It reads 0 for every `outgoing_total ≥ cap`, so it cannot say how far over the cap the queue is while it is evicting.

**quinn-proto 0.11.19 (2026-12-21, the ACK-bundling bump).** quinn now charges each queued datagram its payload plus
META = `size_of::<Datagram>()` (32 B, one `Bytes`) as `memory_used`; the send-time eviction (`make_space_for`) pops the
front while `memory_used + len + META > cap`, before the push, so the queue never exceeds `cap`; `send_buffer_space()`
is `cap − memory_used − META` (saturating), so an empty queue reads `cap − META`, never `cap`. The replay below is the
same with every byte count read as a cost (`len + META`): `mb` is `memory_used`, the eviction test is
`mb + len + META > cap`, the resync is `mb = cap − META − sp`, and "empty" is `sp + META ≥ cap`
(`drop_log::quinn_cost`, `quinn_queue_empty`; the live reading is pinned by `quinn_reads_empty_at_cap_minus_meta`).
Read against 0.11.19 with the 0.11.14 rule, the drain check (`sp == cap`) never fired and the replay never evicted.

**The count: replay quinn's rule at the send site** (the review's sketch, chosen over revision 1's publish-time byte match).
- The producer stages each datagram with its tag: `Some(path_seq)` for a data datagram, `None` for control.
- The owner keeps a per-path `mirror: VecDeque<(len, tag)>` of datagrams it believes are still queued, and its byte total `mb`.
- It also keeps `popped_tx`, the mirror entries it has retired as transmitted.

```text
  before send_datagram(b, tag) on path i:
    if mb + len(b) > cap:                                 (an eviction is possible; otherwise none can happen)
      sp = datagram_send_buffer_space()
      if sp > 0:  retire front entries as transmitted until mb = cap − sp          (exact: no saturation)
      else:       tx = stats().frame_tx.datagram ;  retire (tx − popped_tx)⁺ front entries as transmitted
                  (3b: skipped when the previous hand-off read quinn and no front prefix sums to mb − cap)
      while mb > cap:  pop front → DROPPED(tag)                                   (quinn's own loop, replayed)
  on Ok:   mirror.push_back((len(b), tag))
  on Err:  DROPPED(tag)                                   (rejected: the sequence was taken, nothing was queued)
  at a full publish (already reads stats): retire (frame_tx.datagram − popped_tx)⁺ front entries   (bounds the mirror)
  at the stage site: too_large_staged (io_owner.rs:1735) and orphaned (:1823-1826) datagrams → DROPPED(tag)
  DROPPED(Some(s)): push s onto the path's drop log (an SPSC queue to the scheduler);  DROPPED(None): ctrl_dropped += 1
```

**Properties.**
- **Immediate and lane-aware.** A drop is logged with its sequence at the send call that causes it, before any later datagram is transmitted. Control datagrams (`None`) never enter the log, so a two-way evicting leg cannot grow it with WindowAcks.
- **Exact count up to `ldr`; tags may shift by a few sequences** (revision 3, after the second review's A1).
  - The race: the driver is a separate task on a multi-thread runtime and holds quinn's lock across up to 20 transmits, so it can transmit the front entry between the owner's read and its hand-off. The replay then logs a transmitted datagram as dropped (a false drop), and the mirror is one entry short.
  - The next real eviction quinn makes, the short mirror does not see (it is not over capacity yet). The false drop and the missed eviction cancel in the count; the logged sequences shift by one. Revision 2's claim that an underflow at the next retire finds every false drop was unsound: none fires unless the queue drains (the reviewer's model: 5 % races, 1 063 false and 1 063 missed, `ldr` 0).
  - `ldr` is therefore defined at drains: when quinn's queue reads empty (`space == cap`, read at a full publish, then the transmitted count), the evictions logged so far must equal the datagrams quinn accepted minus those it transmitted. The difference is the net over-count `ldr`, and the mirror is reset there (`DropMirror::drained`).
  - Effect of a shifted tag: the neighbouring sequence is released instead, within the same few acks; the count telescopes either way.
  - Pinned by `a_false_drop_is_cancelled_by_the_next_eviction_or_found_at_the_drain` (model, both cases) and `the_replay_counts_quinns_evictions_under_a_live_driver` (a two-thread stress on a real connection, §11).
- **Read before, replay after** (A5): quinn returns its errors (`Disabled`, `UnsupportedByPeer`, `TooLarge`) before its eviction loop, so the replay runs only after `Ok`; the resync read happens before the hand-off.
- **One space read** (A6): under `RWM_DIAG` the audit's `datagram_send_buffer_space()` read serves the replay too.
- **No over-pop.**
  - With `sp > 0` the byte target is exact.
  - With `sp = 0` the count comes from `frame_tx`, which is monotone; `(tx − popped_tx)⁺` saturates.
  - Revision 1's `max` latch and its "only under-reads" claim are withdrawn.
- **Default-path cost.**
  - Per datagram: a deque push, one comparison, and an 8-byte tag carried with the staged `Bytes` (a change to `TxBatch::stage` and `IoCmd::Send`).
  - While the queue is within one datagram of full: one `send_buffer_space()` per send.
  - While it reads 0: one `stats()` per send in revision 3; revision 3b reads it only when the mirror was not synced by the previous hand-off or a front prefix sums to `bytes − cap` (§11), so a queue that stays full costs one space read per send.
  - Per full publish (at most one per `VIEW_REFRESH` = 1 ms, `io_owner.rs:1489`, `:91`): nothing new, since `stats()` is already read.
  - The binary changes, and so does the owner's lock pattern: today the publish reads space only under `hoff.on` (`io_owner.rs:1630`).
- **One log, two readers.** The gate's `quinn_discards_found` (`net/hoff_gate.rs:146-152`) finds the same discards only when the queue reads empty. Its `B_i` could read this log instead. That would change the gate arm (default off), so it is a follow-up.

## 5. Candidate fixes

| | S: sender matches its drops out (revision 2) | R: sender tells the receiver | W: feed from quinn's own tx | N: never evict (`send_datagram_wait`) | B: bound the buffer (K11) | G: the hand-off gate |
|---|---|---|---|---|---|---|
| **what changes** | the owner's drop log (§4); the WindowAck arm's estimator pair (§6) | a cumulative drop counter on the wire; the tracker subtracts it | ε = 1 − ΔR/ΔW with W = `frame_tx.datagram` | the owner holds a send that would evict; back-pressure through the bounded owner channel | quinn's buffer at least the store's reach N·P·s per path (inferred from `perf-fix-send-buffer-bound` and K.md's shape finding; no derivation exists) | B_i < β_i admission of first sends (`RWM_HOFF_GATE`, default off) |
| **wire** | none | **yes** | none | none | none | none |
| **feed honest by construction?** | yes, for every drop the owner and stage see; per ack, not only in total | yes, in total | no: W includes control datagrams (the reply sender's are most of W: at L 2 235 control against 2 data) | yes: nothing is dropped. `send_err` and `too_large_staged` read 0 on every stored row | no: repair, resends and control on top of the store's reach still evict | no: gate-exempt classes can evict (paper §6.8); `full = 0` on 18 of 18 rows, measured not proved |
| **behaviour where nothing drops** | identical (the fed pair is bit-identical) | identical | changes every cell | identical | identical | changes (G1 FAIL: CPU and c2 goodput, owner) |
| **behaviour where it drops** | ε̂ honest; repair moves from proactive to reactive (§5.2) | as S | — | old data waits instead of being dropped: producer back-pressure, a full 4 MiB queue of delay (0.34 s at 100 Mbit) | a bigger standing queue (5.05 MB is 0.40 s) | the queue is held at β |
| **no dial branch (CLAUDE.md)** | yes: no δ, ρ or hint input, and `D = 0` is its zero point | yes | yes | yes | yes | yes (deny-list test) |
| **in-flight (`inflight-fix`)** | commutes: the release keeps `(e, r)` | **breaks** `I = n − E − T` unless D is released locally | commutes | commutes | commutes | commutes |
| **receiver's RX feed** | still inflated (§5.6) | fixed | still inflated | fixed | partly | clean where `full = 0` |

**5.1 S is the only option that is honest without a wire change or a queue-policy change.** N, B and G decide whether eviction should happen. Each would make the log shorter, and S keeps the feed honest whatever they leave.

**5.2 What covers the evicted holes after S.**
- Today the inflated ε̂ buys proactive repair, which displaces older datagrams at a full queue.
- After S, the receiver finds the evicted holes through SACK gaps and NACKs. The reactive channels repair them (`retx`, the NACK margin, requested repair), through the same queue.
- So on an evicting leg S moves repair from proactive to reactive. That is a behaviour change at c8 Auto, registered as a trade clause (§9).

**5.3 R is rejected.** It buys only the RX feed, at the cost of a wire version and of inflight-fix's `I = n − E − T`.

**5.4 W is rejected.** It reverts the feed to a two-clock delta on every cell, and its denominator includes control datagrams.

**5.5 N is a real alternative, set aside here as queue policy.**
- It removes drops entirely. Its uncovered classes (rejects, MTU discards) do not occur on any stored row, so "it does not cover rejects" is no argument against it.
- Its cost is behaviour:
  - the owner's select loop must hold a pending send (like `stream_fut`);
  - the producer meets back-pressure through the bounded owner channel instead of losing old data;
  - a full 4 MiB queue of delay stands in front of every resend and control datagram (K11).
- Realtime then delivers old data late instead of dropping it, and the effect on c8 throughput is unmeasured.
- It belongs with K11 and the gate, as the owner's queue-policy choice. S costs nothing on rows that do not drop, so S first and N later is safe in either order.

**5.6 The receiver's RX estimator under S (a residual, bounded rather than fixed).**
- The data receiver's `RxEstimator` takes the same tracker pair (`receiver.rs:2147`, `:2254`), so its ε̂_rx stays inflated.
- Its readers:
  1. The receiver shed budget via `live_rx_loss_max` (`receiver.rs:779`, `:1746`). It is read only when `recv_shed_on`, which requires `!recv_window_reliable` (`:183`), so ρ < 1 only (recorded ρ-debt).
  2. That endpoint's own sender, through the mirror (`scheduler/mod.rs:445`): `nack_effectiveness` = (1 − ε_rx)² (`net/mod.rs:3398`).
  3. `PathReport` monitoring (`net/tasks/report.rs:204`).
- Fixing it needs R's wire counter. It is bounded by test 3 (§7).

**5.7 The two default-off feed arms are out of S's scope, and bounded instead.**
- **Per-batch Ack** (`RWM_ACK_MERGE=0`). Each Ack carries one batch's `expected`, so a lost Ack loses its charge for good (`receiver.rs:2159-2171`), and there is no frontier to release drops against.
  - Matching drops there would bias low by about the lost-Ack share times D, and nothing telescopes.
  - It keeps today's pair. Its bound test: fed − wire ≤ D + 0.1·L on the red cell.
- **`RWM_LOSS_SENT_TRUTH`.** `symbols_sent` already misses the recovery sends unless `RWM_CHARGE_RECOVERY` (`sender_phases.rs:1072-1080`, `:1151-1159`), so its delta is off by the recovery share before drops enter.
  - It keeps today's pair, with the same bound test plus the recovery share.
  - Both bound tests document dishonesty; they do not hide it.

**5.8 What carries overload after S.**
- Today eviction reaches the rate laws only through the inflated ε̂, which is the wrong channel with the wrong sign.
- After S, no law reads the drop log. What still carries the overload:
  - the echo RTT, which includes the queue's dwell `B/x` (K11's I2: the app-echo clock equals `wrtt + B/x` within 2-15 %), read by the tail and reliability machinery;
  - the reactive repair the holes trigger (§5.2).
- Nothing makes the producer hand less. That is K11's debt, made visible rather than created. The proper reader of the drop log is the hand-off law (paper §6.8, `B_i < β_i`).
- Ledger: K11 gains "after E06's fix, local drops reach no law; the drop log `ld` is a gauge until the queue law reads it".

## 6. The recommended law (S, WindowAck arm)

Per path the scheduler keeps the drop log's unreleased sequences `U` (sorted, with `ack_cum_expected` the frontier) and an unmatched count `c_m`. At each WindowAck with counters `(cum_E, cum_R)`:

```text
  (e, r) = ack_merge_counter_delta(cum_E, cum_R)        shipped: raw delta through LossCredit, r ≤ e
  released = #{ s ∈ U : s < cum_E } ;  U = U \ those    the frontier has passed s, so s is charged in E
  d      = c_m + released
  m      = min(d, e − r)                                match clamp
  c_m'   = d − m
  estimator.record_batch(e − m, r)                      the estimator only
  ackdiag, the delivery release, sched.ack, release_in_flight(e − r):  (e, r), unchanged
```

**Why `s < cum_E` means charged.**
- `total_expected` counts each sequence at or below the highest seen h once, so `cum_E ≤ h + 1`.
- With the first-datagram edge (`inflight-count.md` §5) `cum_E` reads low by the start-up irregularity k.
- So `s < cum_E` implies `s ≤ h`, and an evicted sequence never arrives. It is therefore a charged gap. The release can only be late, by k sequences, never early.

**Windowed, not only cumulative.**
- A drop is logged at its send call, before any later datagram leaves. Its gap is charged in the first delta whose frontier passes it, and it is released in that same delta, unless the log reaches the scheduler only after that WindowAck (one owner-to-scheduler hop).
- So each ack's fed loss is that delta's wire loss, up to the drops of the delta that straddles a hop and the reorder credit.
- Revision 1 matched any missing slot against any published drop. The review's fluid model on 69b B s7 r1 (`rev/scripts/fluid.py`, 15 episodes) shows what that did: at a 100 ms charge lag, 51 % of in-episode time fed zero loss, followed by a spike of about 15× after each episode. The per-ack EWMA, BOCD and GE consumers are not cumulative, so that form is withdrawn.

**Telescoping.**
- Σ(e − r) = Σ(E − R) + H, where H is the reorder credit held (`control/estimator.rs` `LossCredit`: "Σfed = Σraw + held"; revision 2 had the sign wrong, the second review's A3).
- Σm = Σreleased − c_m.
- Σreleased = D^c − D_late, where D_late is the drops with `cum_E ≤ s ≤ h`, at most k.
- So **Σ fed loss = L + D_late + c_m + H.** D_late is at most the start-up offset k, a few datagrams. H is bounded by the reorder depth. Pinned by `local_drop_telescoping_adds_the_held_credit`.
- **Exception (A4).** A sequence below the first one the tracker sees (`f`) is never charged (`net/mod.rs` `record_batch`: the first arrival adds `received`), yet a drop of it is released once `cum_E > s` and matched against a later real loss (one datagram of under-read each). Bounded by the drops below `f`, start-up only. Pinned by `a_drop_below_the_first_seen_sequence_is_matched_against_a_later_loss`.
- c_m grows only when a released drop finds no missing slot. That happens through the reorder credit, or through a false drop from the race of §4 that then arrived.
- The uncharged drops U (sequences at or above the frontier) absorb nothing. They are held, never matched, and at a row's end they are never charged at all.

**`ldm` (the match clamp's bind fraction).**
- It binds only on those two causes, so the prediction is near 0. That is in contrast to revision 1's carry, which bound for about one charge lag at every episode (in proportion to lag × (1 + drop rate / loss rate)).
- A non-zero `ldm` is a finding: either a race (`ldr`) or reorder at a drop.

**S commutes with inflight-fix in this form only.** The release reads `(e, r)` as today. Had the credit been applied after subtracting m, the release would have moved with it.

**One helper.** `PathState::wire_loss_pair(cum_E, cum_R, log)` returns both `(e, r)` and `(e − m, r)`. The WindowAck arm is its only caller, and a text pin says so.

**Paper edits owed before code** (FORMULA-FIRST):
1. `docs/fec-arq-model.md:4845`, the per-path loss feed row: local drops are matched out of the estimator's pair at the acked frontier.
2. §11.3's tracker law (`:4866-4885`): the identity `E = R + L + D^c`, the law above, and its telescoping line.
3. §2.6: ε̂'s population is datagrams that left the host.
4. The provenance of the drop log (the owner's replay of quinn's rule; measured).
5. The scope: the two default-off arms keep the old pair and are bounded (§5.7).
6. The bind gauges `ldm` and `ldr`.

## 7. Red-first tests

**Test 1 (execution): the sim cell, run red on main in Docker** (this branch, `raptorpath/tests/sim_truth.rs`).
- **The seam.** `RWM_TEST_DGRAM_SNDBUF=<bytes>` is read in `src/test_seams.rs::dgram_send_buffer`, called from both `datagram_send_buffer_size(DATAGRAM_SEND_BUFFER)` lines of `transport/quic.rs` (`:971`, `:1016`), on the same line, behind `#[cfg(feature = "test-seams")]`.
  - No line moves, so no panic location in `.rodata` moves, and the release build is unchanged. `hoff_gate_tests`' text pin still counts 2.
  - The sim reaches those lines: `sim::client_config` only wraps the built config, and the endpoint goes through `QuicTransport`.
- **The cell.**
  - One path, the harness link (40 Mbit/s, 10 ms each way, 4 ms jitter), Auto, ρ = 1, unpaced, link loss 1.3 %, seed 42, 20 MB, 40 s virtual limit.
  - The completion assert is `outcome = client_ok`.
- **Truth.**
  - From the sim trace: client-to-server `TX` lines of 1 000 bytes or more. Evicted datagrams never appear there.
  - Lost = every fate but `ok` (link loss and the link's own queue drops are both wire loss).
- **Fed.**
  - `p0 plc=` on the data sender's line with the largest `dgq0[hand=`. Hand is cumulative per connection, so neither the reply sender's line nor a fresh sender's last tick can be taken.
- **Witness.** `dgq0[full=]` > 0 and `dgev0=` > 0 on that line.
- **Assert.** At least 300 wire losses, and fed/truth in [0.90, 1.10].

**Results** (Docker, `rust:1-slim-bookworm`, `RUSTFLAGS="--cfg tokio_unstable"`, `--features sim,test-seams`, branch commit 36d97f37):

| arm | `RWM_TEST_DGRAM_SNDBUF` | fed `plc` | wire truth | fed/truth | wire sent / lost | `hand` | `full` | `dgev0` | virtual s | result |
|---|---|---|---|---|---|---|---|---|---|---|
| red (`loss_feed_excludes_local_drops`, ignored) | 65 536 | 0.3306 | 0.1966 | **1.682** | 26 594 / 5 228 | 31 693 | 5 286 | 5 286 | 5.7 | **FAILS** (red) |
| green (`loss_feed_reads_wire_loss_without_local_drops`) | unset (4 MiB) | 0.2350 | 0.2350 | **1.000** | 25 961 / 6 102 | 25 345 | 0 | 29 (still queued) | 5.3 | passes |

- The red arm's excess, as a count: the fed expected is about wire sent plus `full`, 31 880, so the fed loss is about 0.3306 × 31 880 = 10 540. Against 5 228 + 5 286 = 10 514, the excess over the wire loss equals `full` within about 0.5 %. This is the stored rows' mechanism, reproduced in the sim.
- **Margins.**
  - The wire loss is high (20-24 %) because the unpaced cell overruns the 40 Mbit/s link's queue. Those drops are wire loss and count in the truth.
  - 5 000-6 000 losses clear the 300 floor by 17-20×.
  - Both runs complete in under 6 s of the 40 s virtual limit (about 5 s wall).
  - A lower-loss variant (paced above the link rate) would bring the cell closer to c8's 2.5 %. It is not needed for the red/green split.
- **The release binary.** The seam's two call sites sit on existing lines under `#[cfg(feature = "test-seams")]`. `test_seams.rs` is in `binid.yml`'s path filter, so the push of this branch ran the release-binary identity check: binid run 46885207766 on ff8acbce against base 88aab17d passed (binary, `.text` and `.rodata` identical).

**Still owed in test 1 with the fix.**
- A `fed expected` gauge (the estimator's `total_sent`), so the excess can be read as a count and not only as a ratio.
- The same cell with `RWM_ACK_MERGE=0` and with `RWM_LOSS_SENT_TRUTH=1`, as the bound tests of §5.7.
- A two-way cell: the server sending too, so the client's WindowAck lane evicts. Its assertion is that control evictions (`ctrl_dropped` > 0) do not enter the log, and fed/truth stays in band.

**Test 2 (the law): unit tests on `wire_loss_pair`.** These land with the fix as the anchor-point pins.
- 300 sequences on one path. 100 are dropped, logged at their send. The other 200 are delivered without loss, with the frontier advancing in 10 acks. Assert that every ack's fed loss is 0, and that Σ fed expected = 200.
- Add 5 wire losses: each ack's fed loss is the losses in its delta.
- A reordered delivery next to a drop: `ldm` counts it.
- N = 2 (CLAUDE.md): path 1's log never reaches path 0's pair.
- An empty log: both outputs equal today's `ack_merge_counter_delta` on a fixed vector.
- A text pin: `wire_loss_pair` has one caller, and `release_in_flight` and `sched.ack` read its first output.

**Test 3 (bound): the RX residual of §5.6.** In test 1's red cell, the receiver's ε̂_rx exceeds the wire truth by at most the drops' share of the charged sequences, plus 10 %.

## 8. Low-rate over-read (stage L): the truth's population

**The cell.** Plan 69b stage L: c2, Realtime, 1 MB paced at 0.142 Mbit/s, 60 s, about 36 data datagrams per second, 6 B rows and 6 G rows. Every row reads `full = 0`.

**The split** (`ltruth.py`). Per row:
- T_all = `[TRUTH] lost/egress_dgrams`, every UDP packet on cli0.
- T_data = (client datagrams sent − server datagrams received) / client datagrams sent, from the client's and server's `[IOWN] phase=run` `tx_dg + ctrl_dg` and `rx_dg`.
  - These are I/O-owner counts at quinn's boundary, independent of `PathBatchTracker`.

| | fed/T_all | fed/T_data | non-data share of egress | per-class loss (pooled) |
|---|---|---|---|---|
| L, 12 rows (B and G) | 1.101 / 1.248 / 1.481 | **0.973 / 0.986 / 0.994** | 0.420-0.433 | data 913 / 27 656 = 3.30 %, non-data 316 / 20 751 = 1.52 % |
| P, 12 rows | 0.995-1.003 | 0.996-1.003 | 0.046-0.059 | 2.55 % and 2.54 % |
| RT, 36 rows | 0.974-1.016 | 0.982 / 0.999 / 1.009 | not readable (packed) | — |
| A c2, 18 rows | 0.998-1.004 | 0.998-1.003 | 0.000-0.010 | 2.55 % and 2.25 % |

- quinn's own count confirms the population. On L B s42 r1, `qlp=100/3986`: 3 986 packets against 4 016 egress, and 100 lost against netem's 101. 2 302 of the packets carried an engine datagram; the rest are ACK-only packets answering the server's 2 235 WindowAcks.
- The share column assumes at most one datagram per packet, which holds at L (2 302 datagrams, 3 986 packets).
- At RT quinn packs: 255 586 datagrams in 135 600 packets on B s42 r1. So `egress − datagrams` is negative there, and the reader prints the share as n/a.
- T_data does not depend on packing: a lost packet loses every datagram in it.

**The mechanism** (inference, supported by the Monte Carlo; no per-packet trace exists).
- netem's `gemodel p 1.3% r 50% 1-h 100% 1-k 0%` is a two-state chain stepped per packet. At L, `gso=1.00`.
- Its stationary loss π_B = p/(p + r) = 2.53 % is what every packet sees on average. T_all reads 2.49-2.58 %.
- At L an ACK-only packet exists only after the server answered a delivered data datagram. After a lost one, the next packet is the next data datagram, and it is in the Bad state with probability 50 %.
- `ge_mc.py` models this with q = 0.77, the rows' ratio of ACK-only packets to delivered datagrams. It gives data 3.48 %, ACK-only 1.31 %, all 2.56 % and data/all 1.36. Pooled measurements: 3.30 %, 1.52 %, 2.55 % and 1.29.
- At q = 0 it gives 1.000, which matches A c2.
- **P is the counter-check.** Its non-data share is 5 %, and its per-class loss is equal. At P (`gso=3.94`) the chain steps per skb, and an ACK-only packet is not tied to one datagram's fate.

**Verdict.** The feed is honest at L: 0.97-0.99 against the population it measures.
- There is a constant shortfall of 1.7-3.0 datagrams per row, about 1-3 % of some 70 losses. It is **unexplained**. Candidates are the uncharged tail and the first-datagram edge, but neither is shown.
- It is within the band.

**Fix (instrument, not engine).**
- `truth_line` (`lib.sh`) and `tools/l1/truth_check.py` should score T-loss against data-datagram loss per leg. Preferred, because it is independent of the engine: nft counters of UDP packets on cli<i> above the smallest data datagram's size, before the qdisc and at the receiving end.
  - That counts packets. At L that equals datagrams, because there is no packing.
  - Elsewhere it is a packet-loss rate, which a lost packet makes equal to the datagram-loss rate.
  - The fallback, where nft counters are not available: client `dgq<i>[tx=]` against the server's `[IOWN] path=<i> rx_dg`.
- Then L leaves `truth_owed.txt`, and its hold lifts with no engine change.
- `ltruth.py` reads one-path rows only. The per-leg pairing is owed in `truth_check.py`.

## 9. Predictions for S's off-Bulk guard (`guard-offbulk.md`)

S changes the release binary (`binid: expected-change`). It does not change the fed pair on any row whose drop log stays empty.

| stage / cell | predicted on CAND (S) | basis |
|---|---|---|
| **A c8, leg 0, T-loss** (fixed input, scored on CAND, band registered before data) | fed/truth in **[0.90, 1.10]** on every row; point prediction 0.98-1.02 | §6's telescoping (D_late ≤ k); leg 0 loses about 13 000 per row |
| **A c8, leg 0, windowed T-loss** (new clause) | per 2 s `[DIAG]` window: fed loss increment over wire-loss increment, read against an engine-independent windowed truth. Prediction: in [0.8, 1.25] on at least 90 % of windows with ≥ 200 wire losses, including the windows inside eviction episodes. Revision 1's form would have read about 0 inside an episode and about 15× after it | §6, windowed; the review's fluid model. Needs a windowed truth reader (owed with the harness) |
| A c8, leg 1 | in band; rows with drops move to about 1.00 | the same |
| A c8, BASE | out of band, 1.20-3.22 as stored | unchanged main |
| law gauge `ld0=` (logged data drops) | > 0 on every c8 A row (ACTS); within 2 % of `full=` on the rows with large `full` | §4 |
| `ldm`, `ldr` | about 0; reported | §6, §4 |
| A c2, R, P, M, L, K (Bulk c8) | empty log; fed pair and decisions identical; outcomes inside noise | `full = 0` on every stored row of these stages (M has none); sim trace identity on a no-drop cell |
| c8 A: ε̂ leg 0 (`plc`, `plu`, E07) | falls to the wire value, about 0.025 from 0.030-0.085 | §3 |
| c8 A: GE (E08), leg 0 | mean burst and σ²_burst fall | eviction runs are no longer fed as bursts |
| c8 A: proactive repair on leg 0 (`cod`, `pslot`; R02's anchor) | down, by up to BASE's fed/truth (1.2-3.2×) | r ≈ ε/(1 − ε) |
| c8 A: NACK budget (`worst_eps_estimator`, `net/channel_set.rs:51`, on the EWMA `loss_rate()`) | on `plc` as its proxy, the worst path moves from leg 0 to leg 1 on 5 of 6 stored rows | `evict-a.out` |
| c8 A: `retx`, requested repair | up on leg 0 (§5.2) | |
| c8 A: leg-0 share, `full=` | two-sided, reported | §5.2 |
| c8 A: goodput, in-order delay, CPU per GB | **trade clauses**, registered before data, no direction claimed. CPU also carries §4's space read per send while evicting (§11: predicted +0.03 to +0.11 s/GB) | 69b B in-order delay 1 035-2 639 ms over 6 rows |

**The c8 hold.**
- In S's own guard, T-loss is the fixed input: CAND is scored, and BASE is expected out of band.
- After S merges, main is in band at c8 A. `rate-defect-loss-feed-local-drops` then leaves `truth_owed.txt`, and the seven placement nodes' hold lifts.
- L lifts with §8's truth reader, not with S.
- Under the owner's batching rule (CLAUDE.md, VM guards batched), S can share a session with fixes that share E06's input (E07, E08, R02 readers). Each shows its own gauge.

**Interaction with `model-fix-inflight-count`.**
- **Checked against inflight-fix's code (8082d61a), the batch-1 base.** inflight-fix does not touch `net/control_msg.rs`; its changes are the charge (`BatchCounter::next_charged`, every sequence charged once), the deleted leak guard and the gauges (`ifd=`, `rwz=`, `swp=`, `PathState::ack_cum_expected()` as a read accessor). The local-drop law reads `ack_cum_expected` and writes only the estimator's pair; the release keeps `(d_expected, d_received)`. Nothing either fix writes is read by the other, so they commute in this (credit-first, estimator-only) form. The build stacks S on inflight-fix (`lossfeed-build`), so S−1 = main + inflight-fix.
- **What `ifd=` counts during an eviction episode** (the second review's A4, recorded for the ledger): `I = n − E − T` counts an evicted sequence the receiver has not yet passed as in flight (it took a sequence and a charge, and no gap has charged it). That is about 180-450 datagrams in a c8 episode (the drops of one RTT). If a later change excludes the unreleased drops U from I, the ack release must become `e − released` for those, or the drop is released twice (once at exclusion, once when its gap is charged).

## 10. Owed and open

- **Done in revision 3:** the paper edits, the drop log, the law and the gauges (§11). Test 3 (the RX residual bound) and the two-way cell are not built (§11).
- **Gauges** (`[DIAG]`, observation only):
  - `ld<i>=<data drops>/<ctrl drops>/<rejected>/<stage drops>`;
  - `ldu<i>=<|U|>` and `ldm<i>=<binds>/<acks> c_m=<n>`;
  - `ldr<i>=<false drops found>`;
  - with `dgq full=` and `dgev=` as cross-checks.
- **Ledger.**
  - E06: DISHONEST-INPUT at c8 Auto on main (plan 69b B), not only on the no-copy arm. `fix_class`: match logged drops out of the estimator's pair at the acked frontier (S revision 2, §6), with the two default-off arms bounded.
  - E06's low-rate entry: an instrument finding.
  - K11: §5.8's line.
- **Open.**
  - N against B against G as the queue policy: an owner decision.
  - The RX residual (§5.6).
  - The L shortfall of 1.7-3.0 datagrams (§8).
  - The receiver-side local drops (kernel `RcvbufErrors`, quinn's receive buffer), the mirror image of this defect. Not in scope.

## 11. Build and results (revision 3, `lossfeed-build`)

**Code.** `transport/drop_log.rs` (the mirror, the log, `hand_off`), wired into `transport/io_owner.rs` (every hand-off: the shim release, `send_one`, the batch flush, and the staged/orphaned/too-large paths log their tags); `PathState::local_drop_match` (`scheduler/path.rs`), called only from the `WindowAck` arm of `net/control_msg.rs`, which feeds `(e − m, r)` to the estimator and keeps `(e, r)` for the release; the per-batch `Ack` arm drains and discards the log. The capacity is `quic::datagram_send_cap()`: the shipped constant, or the test seam's value under `test-seams` only. No dial, hint or env branch in engine code.

**Commute with inflight-fix,** checked on its code: see §9. S−1 = main + inflight-fix; every test below ran on the stack.

**Tests** (Docker, `rust:1-slim-bookworm`; sim with `--cfg tokio_unstable`, `--features sim,test-seams`; seed 42):

| test | result |
|---|---|
| red cell `loss_feed_excludes_local_drops` (unchanged asserts; 60 MB so the stack's run clears the 300-loss floor) | fed/truth **1.001** (plc 0.1278, truth 0.1276; wire 60 738 / 7 751; `full` = `dgev0` = 1 657). Was 1.682 on main. |
| control `loss_feed_reads_wire_loss_without_local_drops`, S−1 against S | identical: plc 0.1935, truth 0.1935, wire 66 823 / 12 928, hand 66 814, 178 896 sim events on both |
| `loss_feed_law_is_absolute_and_windowed` (2.5 % link loss, unpaced, 64 KiB) | logged 873 = quinn's accepted − transmitted 873, `ldr` 0; fed loss count 2 517 against 2 572 wire losses; every tick within the window |
| `loss_feed_law_holds_at_low_loss` (0.5 %, paced 38 Mbit/s, 4 KiB) | 324 drops against 181 wire losses; fed count 169 (a drop-counting feed would read about 505) |
| `loss_feed_bound_sent_truth` | passes (fed loss 506 against 1 168 wire losses with 1 080 drops: the arm under-reads, within the bound) |
| `loss_feed_bound_per_batch_ack` | **ignored**: on the stack with `RWM_ACK_MERGE=0` the cell evicts nothing and the estimator is fed once (`lfe0=1`), so the arm is not exercised in the sim |
| unit: `local_drops_feed_no_loss_on_any_ack`, `local_drops_leave_each_acks_wire_loss`, `a_drop_ahead_of_the_frontier_is_held`, `local_drops_are_per_path` (N = 2), `an_empty_drop_log_feeds_the_shipped_pair` (D = 0), `local_drop_telescoping_adds_the_held_credit` (A3), `a_drop_below_the_first_seen_sequence_is_matched_against_a_later_loss` (A4) | pass |
| `revision_1_fails_the_held_release_pin` (A2's falsifier) | revision 1's release (`frontier = u64::MAX`) fails the per-ack pin, as required |
| drop log: model tests incl. `a_false_drop_is_cancelled_by_the_next_eviction_or_found_at_the_drain` (A1) | pass |
| `the_replay_counts_quinns_evictions_under_a_live_driver` (ignored; two-thread runtime, real quinn connection) | accepted 200 000, transmitted 3 870, quinn evicted 196 130, logged 196 130, `ldr` 0 |
| lib (release), gates, `rho_deny_list`, CI sim list, `cargo check --workspace --all-targets` | pass, except the two `rcvbuf` socket tests, which fail in this Docker environment on every branch |

**What the sim cannot show.** Revision 1's release (every drop at once) and S read the same at `[DIAG]` resolution in these cells: the drops are charged within one RTT (about 30 ms), under the 250 ms tick, and most evictions come in the start-up burst. So the windowed property is pinned by the unit falsifier above, and the sim cells assert the count and a one-sided time window (`CHARGE_LAG_S` = 150 ms, calibrated: a 50 Mbit/s-paced variant fell 29 losses short at 100 ms). The absolute eviction clause compares with quinn's accepted − transmitted on the last tick, less what that tick still counts as queued; exact equality is the stress test's.

**Two-way cell: not built.** The sim's perf client has no reverse data path, so the client's `WindowAck` lane cannot be made to evict. Control lanes are covered on the drop log's quinn model by `the_replay_logs_exactly_what_quinn_evicts` (60-byte control datagrams mixed with data: control evictions counted in `ld<i>` field 2, never logged).

**Host micro-bench, revision 3b** (`drop_log::tests::ns_per_hand_off_with_quinn`, release, Docker on the host; 1 200-byte sends on a real quinn connection over loopback; per run 51 200 timed sends after 1 280 warm-up; 25 rounds, the arms rotating order, a fresh connection per run; median with p10-p90 of the per-round ns/send). Every 64 sends the loop does what the owner's full publish does: it reads `stats()` (untimed, every arm), the mirror is retired from it (timed), and the loop yields so quinn's driver transmits. `solo` is a current-thread runtime (the driver runs only at the yields), `contended` a 2-worker one (the driver runs concurrently). `never-full` is a 1 GiB queue (quinn never evicts; a 4 MiB queue evicts in the contended loop, which outruns loopback), `evicting` 64 KiB.

The revision-3 table this replaces (+218 / +327 ns solo, +1.7-1.9 µs contended) was a bench artifact: its mirror was never retired (it grew to 100 000 entries), 5 rounds in a fixed order, and a contended spread of 1.5-18 µs on the bare arm alone. Nothing in it was the engine's cost.

Ablation arms, before the cuts (1013f91f; the same bench) and after (3f8dc44c), ns/send median (p10-p90):

| | `bare` | `space` (+ space read) | `stats` (+ `stats()`) | `book` (bookkeeping, no read) | `replay` (`hand_off`) | replay − bare |
|---|---|---|---|---|---|---|
| solo never-full, before | 113 (101-167) | 141 | 164 | 164 (141-212) | 168 (145-221) | +55 |
| solo never-full, after | 139 (112-178) | 159 | 188 | 186 (148-263) | 178 (154-215) | +39 |
| solo evicting, before | 96 (82-145) | 115 | 142 | 137 (119-169) | 154 (130-171) | +58 |
| solo evicting, after | 116 (98-155) | 142 | 173 | 161 (137-338) | 179 (143-219) | +63 |
| contended never-full, before | 242 (152-671) | 340 | 349 | 248 (139-989) | 333 (139-717) | +91 |
| contended never-full, after | 261 (108-695) | 265 | 347 | 381 (200-853) | 297 (149-674) | +36 |
| contended evicting, before | 132 (67-344) | 213 | 256 | 245 (153-527) | 410 (243-530) | +278 |
| contended evicting, after | 239 (134-467) | 202 | 206 | 209 (135-293) | 366 (225-628) | +127 |

The host ran slower during the after run (solo `bare` 113 → 139 with identical code), so compare within a run. The contended rows resolve about ±100 ns: `book` and `replay` run the same code on a never-full queue and differ by 84 ns.

**Attribution.**
- **Never-full: no quinn read.** The replay reads quinn only when the mirror holds more than `cap`, which a never-full queue with a retired mirror never does (`below_capacity_quinn_is_not_read` asserts it with panicking reads). Its cost is the bookkeeping: `book` ≈ `replay`, +40-55 ns solo. Of that, the bookkeeping alone measures 16-19 ns without quinn (`ns_per_hand_off_bookkeeping`); the rest is cache pressure next to quinn's own work, which this bench cannot split further.
- **Evicting: the reads.** Before the cuts, every hand-off on a full queue read the space and then `stats()` (a lock and a struct copy). That was the contended +278 ns.
- **Allocation: none per send.** `alloc_per_symbol` (the real engine over in-process loopback, one run each) reads 20.54 allocations and 12 739 B per source symbol on S against 20.34 and 12 682 on S−1 (8082d61a). That is +1 %, not one per send; one run each does not separate it from run-to-run spread.

**Cuts** (3f8dc44c; each behaviour-neutral):
- **No `stats()` on a synced full read.** After a hand-off that read quinn, the mirror holds quinn's queue. If the driver transmitted since, quinn holds at most `cap` (after any hand-off it holds at most `cap` plus the last datagram), so it reads full only when it holds exactly `cap`, which needs a front prefix of the mirror summing to `bytes − cap`. When none does, nothing was transmitted and no read is needed (`DropMirror::full_is_ambiguous`). The contended evicting cost fell from +278 to +127 ns.
- **`accepted` is owner-local**, not an atomic per send.
- **The tag `Vec` shares the batch pool's lock**, so a data batch takes as many lock round trips as before the tags. The bench does not see this; it is per batch, not per send.
- **Not cut:** the space read on a full queue (the law needs it: it is how the replay knows what the driver transmitted), and the mirror push. `VecDeque` is already a ring that stops allocating once warm.
- **Neutral, checked:** every `sim_truth` line (`[FEED]`, `[LAW]`, `[FEEDBOUND]`) reads the same before and after, and the stress test still logs exactly quinn's evictions (192 142 = 192 142, `ldr` 0). New unit pins: `a_synced_full_queue_reads_no_transmitted_count` and `the_replay_is_exact_without_the_transmitted_count_when_unambiguous`.

**Predicted guard CPU delta** (client side; about 0.9 M hand-offs per GB at 1 198 B of payload, with repair):
- **c2** (never full, `full = 0` on all 30 stored rows): +36 to +55 ns per hand-off, so **+0.03 to +0.05 s/GB**. Against `cpu_cli/GB` of about 15 s (c1s BASE, §54 launch 1; c2 and c8 are of the same order) that is +0.2-0.3 %, inside c2's resolution (5 %, q95 0.48 s/GB).
- **c8** (leg 0 evicts on part of the row): the never-full figure on the quiet part and +63 to +127 ns on the evicting part, so **+0.03 to +0.11 s/GB** (the upper bound puts every hand-off in the evicting regime). That is +0.2-0.8 % of about 15 s, inside c8's resolution (5 %, q95 1.16 s/GB).
- So the guard should read no CPU clause change. A CPU regression it does find is not this hot path.

**Log tokens** (client `[DIAG] t=` line, after `dgev<i>=`, cumulative per path `i`, `RWM_DIAG` only):
- `ld<i>=<evicted data>/<evicted control>/<rejected>/<staged, never handed>`;
- `ldr<i>=<signed net over-count found at the latest drain>`;
- `ldu<i>=<logged drops the acked frontier has not passed>`;
- `ldm<i>=<clamp binds>/<acks with a drop>/<carry c_m>/<matched Σm>` (bind fraction = binds / acks);
- `lfe<i>=` and `lfl<i>=`: the estimator's cumulative fed expected and fed loss counts. A windowed fed-vs-truth reader differences them between ticks: fed rate = Δ`lfl` / Δ`lfe`.

**Open.**
- The per-batch `Ack` arm is unexercised in the sim on the stack (above).
- The hot-path cost: +36 to +127 ns per hand-off after the cuts (revision 3b, above), predicted +0.03 to +0.11 s/GB; the guard's CPU clauses carry it.
- The RX residual (§5.6) and test 3 are not built.

## 12. Revision 4: c8 Realtime with the gate on, and the port to main (2026-12-14)

**12.1 Evidence** (stored sessions `fate` (reg-fix-fate-span), `mw3` (reg-main-whole), `rs2` (reg-resend-same-rules); 12 + 12 rows per cell each; gate on, the shipped default; reader `docs/l1-raw/lossfeed-q/scan.py` (output `scan.out`), fed `p<i> plc=` on the client's last `[DIAG]`, truth `[TRUTH] leg=<i> loss=`):

| stage, cell, leg | rows | fed/truth min / median / max | `dgq<i> full` > 0 |
|---|---|---|---|
| A c8 (Auto), leg 0 and leg 1, B and C | 144 | 0.990 / 1.000 / 1.005 | 0 rows |
| Q c8 (Realtime), leg 0, B and C | 72 | 0.986 / 1.000 / 1.017 | 0 rows |
| Q c8 (Realtime), leg 1, B | 36 | 0.995 / **4.82** / 8.24 | 32 rows |
| Q c8 (Realtime), leg 1, C | 36 | 0.980 / **4.65** / 8.94 | 31 rows |

- Leg 1 at Q: `plc` 0.038-0.404 against a wire truth of 0.038-0.057. In `fate` B s42 r1, `dgq1[hand=113 881 tx=72 407 full=33 618 sp=0]`. Leg 1's datagrams are small repair datagrams, about 533 B (early ticks: `cap − sp` over `hand − tx` = 548 457 / 1 030 at t = 2.0 s, 873 587 / 1 640 at 3.0 s), so a full 4 MiB queue holds about 7 870 of them and the evictions are 41 474 − 7 870 ≈ 33 600, the `full` count (33 618).
- **A c8 does not evict with the gate on** (0 of 144 leg-rows `full` > 0, in band on both legs). The defect is Q c8 leg 1 only in these sessions; the guard's `GUARD-ABS T-loss stage=Q` reads `HELD-NEW` for this reason in all three.

**12.2 Why the gate does not prevent it.** The gate (paper §6.8, on by default since ADR-0086) bounds **first sends** only: `B_i < β_i`; control, resends and repair are exempt (they count in `B_i` but are never refused). At Q c8 leg 1 carries no first sends (`[HOFF] p1 fs_n=0` on every tick of the row) and only repair (`ex_n=0/0/<repair>`). The repair seam's bound `r_eff = min(r_law, spare)` reads `spare_all()`, the **maximum** over active paths: leg 0 keeps admitting, so `spare = +∞` and nothing bounds the repair handed to leg 1 (`hoff_gate.rs` `spare_all`, `emit_source.rs` `r_eff(repair_rate, ctx.hg.spare_all())`).

The onset (`fate` B s42 r1, 0.25 s ticks): through t = 10 s leg 1 is handed about 1 100 repair datagrams per tick and transmits as many (a standing queue of ~1 650 datagrams, `B` ≈ 1 650 against `β` ≈ 40, with no first send to refuse). At t = 10.5 s the repair handed rises to 3 000-3 600 per tick against 1 100-1 300 transmitted; the 4 MiB queue is full by 11.0 s and quinn evicts from then on. Leg 1's EWMA `plu` goes 0.04 → 0.47 → 0.85 within the next second while `plc` climbs to 0.34, so the inflated estimate raises the repair rate that overfills the queue (§3's loop, measured). The trigger at 10.5 s precedes the inflated estimate (`plc` 0.038 then), so the loop amplifies an overload it did not start.

The deferral of 2026-12-02 rested on plan 69b stage G (c8 **Auto**, `full = 0` on 18 of 18 rows), where leg 1 carries first sends that the gate does bound. No Realtime c8 stage existed until stage Q.

**12.3 The gate's own backlog counts the evictions.** `B_i` = staged − tx − dropped − `quinn_discards`, and `quinn_discards_found` resolves only when quinn's queue reads empty. Leg 1 at Q never drains (`sp = 0` at the end of most rows), so `B` reads 41 475 against a queue of about 7 900 (`[HOFF] p1[B=40633/41378/41475 ... dgq=41471]`): the gate reads every eviction as backlog until the next drain. Harmless for first sends at Q (leg 1 gets none), but on a leg that does carry first sends it would hold the leg closed after an eviction episode until the queue empties. The drop log counts these evictions at each hand-off; the gate's `B_i` could read `ld<i>` instead of waiting for a drain (§4's "one log, two readers"). That changes the gate's decision, so it is item 2 of §12.5, not this fix.

**12.4 Why S and not a gauge-only correction.** The brief for this revision proposed reading the existing eviction gauge (`dgq<i>[hand tx full]` or quinn's counters) with no new constant. That form does not hold:
- `dgq` (`DatagramQueueAudit`) runs only under `RWM_DIAG`, and the gate's `handed` count only under `RWM_DIAG` or the gate. A law reading either would change with a diagnostic flag.
- quinn counts no evictions. `hand − tx` is evictions plus what is still queued, and while the queue stays full (leg 1 at Q, the whole row) the queued count is unknown, so it cannot be separated; `quinn_discards` waits for a drain that does not come.
- A count released at eviction time (revision 1) feeds zero loss inside an episode and spikes after it (§6, the review's fluid model); its windowed failure is pinned by `revision_1_fails_the_held_release_pin`.

S needs no new constant either: its only parameter is quinn's configured capacity (`DATAGRAM_SEND_BUFFER`, or the test seam's value). It is the reviewed design of §4 and §6, unchanged.

**12.5 Is the eviction itself a defect? Yes; separate items, not on this branch.**
1. **Repair is unbounded per path.** The queue is not undersized: 4 MiB is about 1.4 s at leg 1's 3 MB/s, far above its BDP. The producer overfills it with gate-exempt repair because the repair seam reads the scheduler-wide spare (max over paths). The fix is a queue-policy change for the gate's owner: bound the repair placed on path i by that path's own admission (`spare_of(i)`, i.e. `B_i < β_i` for repair placed on i, or place repair only on paths whose bound is open). Its derivation belongs in paper §6.8 next to the exemption it narrows; it changes decisions at every N ≥ 2 Realtime cell, so it needs its own guard.
2. **The gate's `B_i` should read the drop log** (§12.3), not wait for a drain.
After S, neither item changes the feed: S keeps ε̂ honest whatever the queue policy leaves.

**12.6 The port** (branch `fix-loss-feed-local`, on main `e0cf6c40`). The paper and this document first; then the code of `lossfeed-build` (`2f473d83`) without its in-flight stack (main carries the in-flight fix since `b9f698c9`). Changes against revision 3, all forced by main's code since then:
- **Connection generations** (ADR-0085, the rejoin swap): quinn's queue and its transmitted count restart with each connection. At a swap the mirror retires what the old generation transmitted (its final `frame_tx.datagram`), logs the rest as dropped (closed with the connection, never sent) and restarts empty (`DropMirror::close_generation`); the drain check counts the current generation's evictions only. The publish-time sync reads this generation's count (`frame_tx_dgram − bases.frame_tx`).
- **The gate's drain test reads `datagram_send_cap()`** (the configured capacity; the constant in release). Without it a test-seam buffer below 4 MiB would never read empty to the gate.
- The shim's release path keeps main's refused-send accounting (`hoff.dropped`) next to the replay.
- **Red cell at N = 2** (`sim_truth::loss_feed_excludes_local_drops_on_the_slow_leg`): the VM's c8 topology at Realtime with the shipped 4 MiB buffer (no seam); results in §12.7.

**12.7 Results on the branch** (Docker, `rust:1-slim-bookworm`, `--cfg tokio_unstable`, `--features sim,test-seams`, release).

**The slow-leg cell** (`loss_feed_excludes_local_drops_on_the_slow_leg`: the VM's c8 legs, Realtime at ρ = 1 as stage Q, the shipped 4 MiB buffer, 150 MB; seed 42 asserted, seeds 7, 11, 13, 17, 23 by `SLOWLEG_SEED` as a readout). Ranges over the six seeds:

| reading | main (`e0cf6c40` + the cell) | branch |
|---|---|---|
| leg 1 fed/truth | **9.79-10.84** (`plc` 0.47-0.51 against 0.045-0.051): seed 42 **fails** | **0.990-1.007**: passes |
| leg 0 fed/truth | 0.994-1.002 (`full` 0) | 0.994-1.00 (`full` 0) |
| completion (virtual s) | 18.0-18.3 | 17.2-17.4 (−4 to −5 % on 6 of 6 seeds) |
| coded symbols (`cum=` field 2) | 104 834-111 022 | 86 270-91 541 (−16 to −20 %) |
| `retx` | 1 539-1 851 | 1 725-2 236 (up about 20 %: the holes the evictions leave now go to the reactive channels, §5.2) |
| leg 1 evictions (`dgq1 full=`) | 66 345-79 672 | 69 194-83 256 (about +4 %) |
| `lfm=` (drops matched out of the fed pair) | — | 0.98-0.99 × `full` on every seed |

Seed 42 at the Realtime preset ρ = 0.99 (the cell's first form) read the same way: 10.739 on main, 1.001 on the branch, coded −18 %, both arms at the 60 s limit.

| other tests | branch |
|---|---|
| one-path seam cells (legacy sender): `loss_feed_excludes_local_drops`, `loss_feed_bound_sent_truth`, `loss_feed_law_is_absolute_and_windowed` | 0.998 (`full` 20 335); excess 28 ≤ 12 240 logged + 45; logged 12 097, `ldr` 0, fed count 868 against 881 wire, every tick in the window: all pass |
| `loss_feed_law_holds_at_low_loss` (one path, gate on, 4 KiB) | logged 28 700 = quinn's accepted − transmitted, `ldr` 0; fed loss count 164 against 165 wire losses |
| `the_replay_counts_quinns_evictions_under_a_live_driver` (ignored; real quinn, two threads) | accepted 200 000, transmitted 32 537, quinn evicted 167 463, logged 167 463, `ldr` 0 |
| `a_replaced_connection_logs_its_queue_once_and_the_next_generation_starts_clean` (new, model) | passes |

- **The N = 2 difference** is where the law should act: with an honest ε̂ on the slow leg (0.05 against 0.5) the rate law buys 16-20 % fewer coded symbols, resends rise about 20 %, and the transfer completes 4-5 % sooner on every seed.
- **The eviction does not fall** (`full` about +4 %): the honest ε̂ alone does not remove the overload, which is §12.5's queue-policy item. What starts the overload in the sim and on the VM (the jump at t ≈ 10.5 s in §12.2) is not diagnosed here.
- **The one-path seam cells now run the legacy sender** (`RWM_HOFF_GATE=0`). With the gate on (main's default since these cells were written) a 64 KiB queue never fills on one unpaced path, so `loss_feed_excludes_local_drops`, `loss_feed_bound_sent_truth` and `loss_feed_law_is_absolute_and_windowed` lost their eviction witness on the first CI run of the port; the cells were calibrated gate-off. The shipped machine's eviction is the slow-leg cell and the 4 KiB low-loss cell, both gate on.
- **Identity** (`sim_preset_identity`, `PRESET_SIM=1`, fresh target volumes for both builds): all **30** cells (Bulk, Auto, Realtime × ρ = 1 and ρ < 1 × N = 1 and N = 2 on the lossy 40 Mbit/s link and the saturated c2 link, plus the no-diagnostics and legacy-sender cells) have byte-identical socket traces and identical `PRESET` lines on main and on the branch. None of them evicts, so the drop log stays empty and the fed pair is the shipped one, as §6 requires.
