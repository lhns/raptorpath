# The loss feed counts local send-buffer drops as wire loss (ledger E06), and the low-rate over-read

Roadmap nodes `rate-defect-loss-feed-local-drops` and `rate-defect-loss-feed-low-rate`. This is a design from source and stored rows. No engine code changes here.

Source lines are at `github/main` 88aab17d (the ledger's `loc` lines for E06 are stale). quinn is 0.11.9, quinn-proto 0.11.14 (`Cargo.lock`). Stored rows:
- plan 69b stage A, `docs/l1-raw/hoff69/69b/a/diag-ld.tgz`, read by `hoff69/post/evict.py` (`evict-a.out`);
- VM batch 1 stage A, `docs/l1-raw/vmb1/sa-diag-ld.tgz` (the ledger's E06 evidence), re-read here with the same `evict.py` (`hoff69/post/evict-vmb1-sa.out`);
- plan 69b stages L, P and A, read by the new `hoff69/post/ltruth.py` (`ltruth-l.out`, `ltruth-p.out`, `ltruth-a.out`), with the Monte Carlo `hoff69/post/ge_mc.py` (`ge_mc.out`).

## 0. Short answer

**Local drops (c8 Auto).**
- Every window datagram takes its per-path sequence before it reaches quinn. quinn's `send_datagram` evicts the oldest queued datagram when its 4 MiB buffer is over capacity. The receiver's `PathBatchTracker` then sees the evicted sequence as a gap and charges it as loss.
- So the fed pair is `(E, R)` with `E = R + L + D`: received, lost on the wire, dropped locally. The rate laws need `L / (E − D)`. They get `(L + D) / E`.
- On plan 69b's B rows at c8, `fed − wire lost` equals `full=` within 0.1-1 % (24 905 against 24 890, 34 060 against 34 011, 2 618 against 2 642).
- **Recommended fix (S): the sender subtracts its own local drops from the pair it feeds.**
  - The I/O owner keeps a per-path count `D_i` of datagrams that took a sequence and never left: evicted, discarded by quinn, or rejected. It is exact for quinn's front pops and approximate only after an MTU discard (§4).
  - The ack arms feed `(ΔE − m, ΔR)` instead of `(ΔE, ΔR)`. Here `m` is the matched part of `ΔD`, carried like the reorder credit.
  - There is no wire change and no receiver change. The in-flight release keeps the raw `ΔE`.
  - Where nothing is dropped (`D = 0`) the fed pair is bit-identical to today's. That covers every stored row outside c8 Auto.
- Preventing eviction (quinn's non-dropping `send_datagram_wait`, the buffer bound of K11, the hand-off gate) is a separate behaviour change. It does not make the feed honest by construction: gate-exempt traffic can still evict, and quinn also discards datagrams for other reasons.

**Low rate (stage L).**
- **It is not a feed defect. It is the truth instrument's population.**
- `[TRUTH]` divides the qdisc's losses by every UDP datagram on the leg. At L, 42-43 % of those carry no engine datagram (QUIC ACK-only packets).
- Against the engine's own datagrams, the fed loss reads **0.973-0.994 on 12 of 12 rows** (`ltruth-l.out`).
- Those datagrams lose at 3.30 %, the other packets at 1.52 % (pooled). netem's Gilbert-Elliott chain steps per packet, and an ACK-only packet exists only after a data datagram was delivered.
- A Monte Carlo of that coupling gives 3.48 % against 1.31 %, and a data/all ratio of 1.36 against 1.25-1.29 measured (§8).
- **The fix is in the truth clause** (`truth_line`, `tools/l1/truth_check.py`): read data-datagram loss. The engine is not touched.

## 1. The code path, eviction to fed loss

| step | where (88aab17d) | what |
|---|---|---|
| 1. sequence taken | `net/emit_source.rs:487` (source); the other seven `batch_counter.next(` sites (`inflight-count.md` §2) | `BatchCounter::next` (`net/mod.rs:3776-3789`) stamps `path_seq`, the per-path sequence the tracker reads |
| 2. staged | `transport/quic.rs:788` `send_symbols` / `:824` `send_symbol` → `transport/io_owner.rs:1710` `TxBatch::stage` → `IoCmd::Send` | the sequence is in the payload from here on |
| 3. handed to quinn | `transport/io_owner.rs:1303` → `send_one` `:1583`, `conn.send_datagram(b)` `:1602` | quinn 0.11.9 `Connection::send_datagram` calls `datagrams().send(data, true)`, so drop is allowed |
| 4. eviction | quinn-proto `connection/datagrams.rs:38-48` | `while outgoing_total > datagram_send_buffer_size { pop_front }`, then `push_back`. quinn counts nothing. `DATAGRAM_SEND_BUFFER` = 4 MiB (`transport/quic.rs:229`, set at `:971`, `:1016`) |
| 5. the gap | `net/receiver.rs:1304-1312` → `PathBatchTracker::record_batch` `net/mod.rs:3855-3896` | the next arrival above the evicted sequence adds `gap × 1` to `total_expected` |
| 6. on the wire | `net/receiver.rs:2036-2037` | `cum_expected`, `cum_received` ride every `WindowAck` |
| 7. fed (WindowAck arm, default) | `net/control_msg.rs:534` → `PathState::ack_merge_counter_delta` `scheduler/path.rs:370-384` → `:625-635` → `estimator.record_batch(le, lr)` `:637` | `(ΔE, ΔR)` through `LossCredit` (`control/estimator.rs:35-57`), then the EWMA, Beta, BOCD and GE feeds (`estimator.rs:319-360`) |
| 7'. fed (per-batch Ack, `RWM_ACK_MERGE=0`) | `net/control_msg.rs:327-339` → `PathState::credit_ack_pair` `scheduler/path.rs:252` | the same pair, per batch |
| 7''. fed (`RWM_LOSS_SENT_TRUTH=1`) | `control_msg.rs:627-632`, `:327-333` → `sender_truth_loss_delta` / `_batch` `scheduler/path.rs:208`, `:274` | `symbols_sent` is counted at hand-off (`emit_source.rs:523`), so evicted datagrams are in it too |
| 8. read out | `net/diag.rs:714` `plc=` = `LossEstimator::cumulative_loss` (`estimator.rs:557`) | the value `evict.py` and `truth_check.py` compare with `[TRUTH]` |
| 9. receiver's RX feed | `net/receiver.rs:2147` → `record_incoming_loss` `:2248-2255` | the same tracker pair feeds the receiving endpoint's `RxEstimator` (§5.6) |

Three things on this path also count each evicted datagram, and they are correct as they are:
- **In-flight release.** `control_msg.rs:649` releases `ΔE − ΔR`, which includes it. The datagram is no longer in flight, so that is right (`inflight-count.md` §4.3).
- **The audit.** `dgq<i>[full=]` counts sends that met `datagram_send_buffer_space() == 0` (`io_owner.rs:1593-1599`). That is quinn's eviction predicate, read only under `RWM_DIAG`, at one quinn lock per send.
- **`dgev<i>=`.** It reads `hand − tx`, evictions plus what is still queued (`net/diag.rs:750-767`).

The paper states the defect as design: `docs/fec-arq-model.md:4845` says "datagrams dropped in quinn's buffers count as loss" in the per-path loss feed row.

## 2. Evidence (stored rows, post hoc)

**Plan 69b stage A** (Auto, ρ = 1, 600 MB; `evict-a.out`):

| cell, arm | rows | leg 0 fed/truth | leg 0 `full=` | `fed − lost` against `full` |
|---|---|---|---|---|
| c8 B (main) | 6 | 1.20 / 2.42 / 3.22 (min / median / max) | 2 642-34 011 | 0.99-1.00 |
| c8 Z (arms off) | 6 | 1.39-3.76 | 5 199-40 587 | 0.99-1.00 |
| c8 G (gate) | 6 | 0.996-1.002 | 0 | — |
| c8 leg 1, B | 6 | 0.99-1.08 (s42 r1 read `full=342`, 1.075) | 0-342 | — |
| c2 B, G, Z | 18 | 0.998-1.004 | 0 | — |

**VM batch 1 stage A** (`evict-vmb1-sa.out`, scheme 67, 60 rows): c8-100 S2 leg 0 reads 1.26 / 1.46 / 2.12 on 12 of 12 rows, `full=` 3 676 / 6 086 / 16 347. Excess over `full` is 0.985-1.004 per row. S2 leg 1 reads 0.97-1.28 (`full` > 0 on 4 rows, up to 1 352). The copy arms B0 and S1 read 0.99-1.01 at c8 on both legs: one row each has `full` 205 and 135, too small to show. All 30 c2 rows read 1.00 with `full = 0`.

**What is measured.** On every row with `full > 0` the excess equals `full`. On every row with `full = 0` the fed loss is within 1 % of the truth.

**What is not measured.** Which sequences quinn evicted: quinn logs only a `trace!`.

**Why c8 and not c2** (a shape, not a derivation). The ledger wave's K review (`docs/derivations/ledger-wave/K.md`, K11 item 5) compares the store's datagram reach N·P·s with the 4 MiB buffer: 2.53 MB at N = 1 against 5.05 MB at N = 2. So at N = 2 one leg can be handed more than quinn will queue. That review recorded it as a shape finding with "a stored N = 2 row with `full` > 0 would promote it from a margin to a measured bind" as its falsifier. The rows above are that falsifier.

## 3. The honest quantity

The rate laws need the erasure rate of the channel they buy repair against: the share of path-i datagrams that left this host and did not arrive. Per path i, cumulative from the start of the connection:

```text
  E_i = R_i + L_i + D_i^c                          (identity over the sequences at or below the highest seen)
  ε_i = L_i / W_i ,   W_i = E_i − D_i^c ,   L_i = E_i − R_i − D_i^c
```

- **E_i**: the path-i sequences at or below the highest one the receiver has seen (`PathBatchTracker::total_expected`, carried as `cum_expected`).
  - Provenance: measured, the receiver's counter.
- **R_i**: path-i datagrams received (`total_received`, `cum_received`).
  - Provenance: measured.
- **D_i^c**: path-i datagrams that took a sequence, never left the host, and whose sequence is at or below the highest seen.
  - Provenance: measured, the sender's own count `D_i` (§4), of which `D_i^c ≤ D_i` has been charged in `E_i`. The difference is the carry `c_D` of §6.
- **W_i**: what reached the wire, at or below the highest seen.
- **L_i**: lost on the wire.
  - Provenance: the identity, given that each sequence at or below the highest seen is either received, lost on the wire or dropped locally.
  - The tracker's two edges remain: reorder, credited by `LossCredit`, and the first datagram (`inflight-count.md` §5).

**Shape check.**
- Per path, order 1 in the path count, dimensionless, in [0, 1].
- No δ, ρ or hint input, and no constant.
- `D = 0` gives exactly today's `(E − R)/E`.
- The quantity is not "loss as the decoder sees it": an evicted datagram is still a hole the receiver must fill (§5.2).

**Why the laws need ε and not (L + D)/E.**
- At a full drop-oldest queue, every datagram handed evicts one older datagram, and quinn transmits at its own window rate whatever is handed.
- So repair bought against D does not cover D. It displaces older datagrams, source or repair, one for one.
- Feeding D into ε̂ closes a loop: more repair, more eviction, higher ε̂.
- D is a sender overload signal. Its remedy is to hand less (K11, the hand-off gate), not to send more repair.

## 4. The live count D_i

quinn has no eviction counter. Its queue (quinn-proto 0.11.14 `connection/datagrams.rs`) leaves in three ways:
- `write` (`:166-183`): pops the front, and pushes it back if it does not fit the packet. Each datagram written increments `stats.frame_tx.datagram` once (`connection/mod.rs:3337-3341`), and DATAGRAM frames are never retransmitted.
- The send-time eviction (`:38-48`): pops the front.
- `drop_oversized` (`:147-159`), after an MTU reduction: a `retain` over the whole queue, so not only the front.

So the I/O owner can count with a mirror of its own hand-offs:

```text
  per path, in the owner (the only caller of send_datagram on that connection):
    on Ok(send):    mirror.push_back(len);  handed += 1     (both send_datagram sites: send_one io_owner.rs:1602 and the
                                                         L0 shim's release io_owner.rs:1467, whose datagrams quinn can evict too)
    on Err(send):   rejected += 1                       (the sequence was taken; nothing was queued)
    at a full publish (io_owner.rs:1626), space read BEFORE stats, as today:
      Q_bytes = DATAGRAM_SEND_BUFFER − datagram_send_buffer_space()
      pop the mirror's front while (mirror bytes − front) ≥ Q_bytes ;  popped += n_popped
      tx      = stats().frame_tx.datagram
      D_i     = max(D_i, popped − tx + rejected)        (published as an atomic in PathView)
```

- **Exact for front pops** (transmission and eviction, the only paths the stored rows exercise).
  - The queued set is then a suffix of the hand order.
  - Its byte total is `outgoing_total`, which `send_buffer_space()` returns as `cap − outgoing_total`.
  - So the popped prefix is exactly what quinn transmitted or discarded.
- **Approximate after an MTU discard.** `drop_oversized` removes from the middle, so the byte match pops front entries in place of the removed ones.
  - The count stays right to within the size difference: the oversize datagrams are the largest, and window datagrams are near one size.
  - The count is exact again whenever the queue drains (`handed − tx` then counts every datagram that never left).
  - No stored row is known to have had an MTU reduction.
- **The one race.**
  - The driver can transmit between the space read and the stats read. Then `tx` is ahead and `D_i` reads low by those few datagrams for one publish.
  - Reading in this order can only under-read, and the next publish corrects it.
  - The `max` only stops the published value moving backwards, so the consumer's cursor stays monotone. It is a clamp, and it gets a gauge (§7).
- **What it counts.**
  - quinn's drop-oldest eviction, quinn's discards of an oversize datagram after an MTU shrink, and sends quinn rejected.
  - Not the `RWM_L0_NETEM` shim's drops (`io_owner.rs:1585-1590`): that shim is the emulated wire, so its drops are wire loss.
- **Control datagrams.** They share the buffer, take no `path_seq`, and are in `popped` and `tx` alike. An evicted control datagram is therefore subtracted from a data delta it never charged.
  - Bound: control datagrams handed on the data sender's side, 28-34 per row against 108 000-568 000 data datagrams on the stored rows (IOWN `ctrl_dg`).
  - The match clamp `m ≤ ΔE − ΔR` (§6) keeps the fed loss non-negative whatever the count.
- **Default-path cost.**
  - Per datagram: one `VecDeque<u16>` push. No lock and no atomic.
  - Per full publish: one extra `datagram_send_buffer_space()` call (one quinn lock). The publish already takes `stats()`, and under the gate it already reads the space.
  - A full publish runs only when the poll did I/O and the last one is at least `VIEW_REFRESH` = 1 ms old (`io_owner.rs:1489`, `:91`), so at most 1 000 per second per path. That is about a tenth of the per-send audit's cost, which takes a lock per datagram (about 9 000 per second on c8 leg 0: 548 000 hand-offs per row of about 60 s).
  - D_i is therefore at most 1 ms stale while the path has I/O. An idle owner does not publish, but acks and reads are I/O, so a tail still publishes.
  - The mirror holds at most the queued datagrams: about 3 500 at 4 MiB and 1.2 kB.
- **One counter, two readers.** The gate's `quinn_discards_found` (`net/hoff_gate.rs:146-152`) finds the same discards, but only when the queue reads empty. Under sustained eviction that may be never during the episode. Its `B_i` could read `D_i` instead, but that changes the gate arm (default off), so it is a follow-up.

## 5. Candidate fixes

| | S: sender subtracts D | R: sender tells the receiver | W: feed from quinn's own tx | N: never evict (`send_datagram_wait`) | B: bound the buffer (K11) | G: the hand-off gate |
|---|---|---|---|---|---|---|
| **what changes** | the fed pair `(ΔE − m, ΔR)` in the three feed arms; the owner's counter | a new cumulative `D` counter on the wire (a data header field or a control message); the tracker subtracts it from E | ε = 1 − ΔR/ΔW with W = `frame_tx.datagram` per path | the owner holds a send that would evict; back-pressure through the bounded owner channel | quinn's buffer at least the store's reach N·P·s per path (`perf-fix-send-buffer-bound`; inferred from the node and K.md's shape finding, no derivation exists) | B_i < β_i admission of first sends (`RWM_HOFF_GATE`, default off) |
| **wire** | none | **yes** (format version) | none | none | none | none |
| **estimator** | one carried term | none on the sender; E shrinks on the receiver | the whole feed moves to a two-clock delta (the `RWM_LOSS_SENT_TRUTH` residual: about a BDP of lag) | none | none | none |
| **feed honest by construction?** | yes, for every local drop the owner sees | yes, if the counter is exact | no: W includes control datagrams. On the reply sender they are most of W (at L the server's owner sent 2 235 control datagrams and 2 data datagrams, `[IOWN] phase=run`) | for eviction only; rejects and MTU discards remain | no: it covers the store's source reach; repair, resends and control on top of it can still evict | no: the same exempt classes (paper §6.8); `full = 0` measured on 18 of 18 rows, not proved |
| **D = 0 identical to today?** | **yes, bit-identical pairs** | yes | no (changes every cell) | yes, where nothing would evict | yes, where nothing would evict | no (G1 FAIL: CPU and c2 goodput, owner) |
| **no dial branch (CLAUDE.md)** | yes: no δ, ρ or hint input; one formula, `D = 0` its zero point | yes | yes | yes, but it changes Realtime staleness (an evicted old datagram becomes a late one) | yes | yes (deny-list test exists) |
| **gauge** | `ld<i>=` D, match-clamp binds, carry (§7) | the wire counter | — | owner hold time and count | the buffer's bind fraction | existing `[HOFF]` |
| **in-flight (`inflight-fix`)** | untouched: release keeps raw ΔE | **breaks** `I = n − E − T` unless D is released locally | untouched | untouched | untouched | untouched |
| **receiver's RX feed** | still inflated (§5.6) | fixed | still inflated | fixed (no eviction) | partly | measured clean where full = 0 |

**5.1 S is the only option that is honest without a wire change or a behaviour change.** It adds one term to one law and changes nothing where nothing is dropped. N, B and G decide whether eviction should happen, which is a separate question with its own costs:
- N moves Realtime from "old data evicted" to "new data waits";
- B moves queueing delay the other way: a bigger buffer holds more (4 MiB is 0.34 s at 100 Mbit, 5.05 MB is 0.40 s);
- G is the owner's call after plan 69's G1 FAIL.
Each would make D smaller, and S keeps the feed honest whatever they leave.

**5.2 What covers the evicted holes after S.**
- Today the inflated ε̂ buys extra proactive repair, which at a full drop-oldest queue displaces older datagrams one for one (§3).
- After S, the evicted holes are found by the receiver's SACK gaps and NACKs like any other hole. They are repaired by the reactive channels (`retx`, the NACK margin, `cod` from requested repair), which go through the same queue.
- So S moves repair from proactive to reactive on an evicting leg. That is a behaviour change at c8 Auto, predicted in §9 and registered as a trade clause, not claimed as neutral.

**5.3 R is rejected.** The counter is exact only as a count, not as a set of sequences. The receiver would subtract a count from E as S does, so R buys only the RX feed, at the cost of a wire version and inflight-fix's `I = n − E − T`.

**5.4 W is rejected.** It reverts the feed to a two-clock delta on every cell, and its denominator includes control datagrams.

**5.5 N is weighed, not recommended here.**
- It is "bound the buffer so eviction can't happen" in its strict form.
- The owner's select loop would need a held-send slot, like `stream_fut`.
- Its effect on Realtime lifetime and on c8 throughput is unmeasured.
- It does not cover rejects or MTU discards.
- With S landed, N becomes a pure queueing decision with no estimator consequence. That is the right order.

**5.6 The receiver's RX estimator under S (residual, bounded rather than fixed).**
- The data receiver's `RxEstimator` takes the same tracker pair (`receiver.rs:2147`, `:2254`), so its ε̂_rx of the incoming direction stays inflated.
- Its readers:
  1. The receiver shed budget, via `live_rx_loss_max` (`receiver.rs:779`, `:1746`). It is read only when `recv_shed_on`, which requires `!recv_window_reliable` (`:183`), so ρ < 1 only. That is recorded ρ-debt and is not read at stage A.
  2. That endpoint's own sender, through the mirror (`scheduler/mod.rs:445`): `nack_effectiveness` = (1 − ε_rx)² in its NACK budget (`net/mod.rs:3398`). For the reply sender a NACK lost to the peer's eviction is lost, so there that reading is not clearly wrong.
  3. `PathReport` monitoring (`net/tasks/report.rs:204`).
- Bound it with a test (§7, test 3). Fixing it needs R's wire counter, so it is deferred with R.

## 6. The recommended law (S)

Per path, the sender keeps the cursor `D⁰_i` (the last D read) and the carry `c_D`. For each fed delta `(ΔE, ΔR)` (WindowAck arm; the per-batch Ack arm with its `expected_count`; the `RWM_LOSS_SENT_TRUTH` arm with Δ`symbols_sent` in place of ΔE):

```text
  d    = c_D + (D_i − D⁰_i) ;   D⁰_i = D_i
  m    = min(d, (ΔE − ΔR)⁺)                    match clamp: drops cannot exceed the delta's missing slots
  c_D' = d − m                                 drops not yet charged by the receiver (they lead by about one RTT)
  fed  = LossCredit.apply(ΔE − m, ΔR)          the existing reorder credit, unchanged
  release_in_flight uses ΔE − ΔR, unchanged
```

- **Cumulative property.** Σ fed loss = Σ(E − R) − Σm = L + (D^c − Σm) + reorder credit held, and Σm = D − c_D. So once the carry has drained, the fed loss is exactly the wire loss, and the fed `expected` is exactly W.
- **Bias while it drains.**
  - An eviction is counted when it happens. The receiver charges its gap when the next transmitted datagram arrives, and the WindowAck brings that back about one RTT later.
  - During that lag, `m` can match a real wire loss against a not-yet-charged drop. It is paid back when the charge arrives.
  - The bound is two-sided.
    - D leads (the usual case: published within 1 ms, charged an RTT later): Σfed ≤ L, short by at most c_D, which is the drops of about one RTT plus one ack interval, plus the uncharged tail at the end of a row.
    - D trails (a drop charged before its publish, possible only when the gap charge beats the 1 ms publish or the owner was idle): that drop is fed as loss first. A later delta's real loss is then matched against it. Σfed ≥ L by at most the drops of one publish interval.
    - Both terms telescope away: the cumulative fed loss returns to L whenever c_D is 0 and D is current.
  - At c8 leg 0 that is, as an estimate, about 25 000 drops over 60 s at an echo RTT of order 0.1-1 s: tens to hundreds of datagrams against about 13 000 wire losses.
- **One helper.** It should be `PathState::wire_loss_pair(d_e, d_r, d_cum)` with the three arms as its only callers, so a fourth feed arm cannot skip it.
- **Paper edits owed before code** (FORMULA-FIRST):
  1. `docs/fec-arq-model.md:4845`, the per-path loss feed row. "datagrams dropped in quinn's buffers count as loss" becomes "local drops (`D_i`, §4) are matched out of the fed pair".
  2. §11.3's tracker law (`:4866-4885`): the identity `E = R + L + D^c` and the match-and-carry lines above.
  3. §2.6: ε̂'s population, which is datagrams that left the host.
  4. The provenance of `D_i` (the owner's mirror, measured) and the bind gauges of §7.

## 7. Red-first tests (specified here, not run on this branch)

**Test 1 (execution): sim cell `loss_feed_excludes_local_drops` in `raptorpath/tests/sim_truth.rs`.** `#[ignore]` until the fix lands, as `inflight-count.md` did.
- **Seam.**
  - `DATAGRAM_SEND_BUFFER` becomes `datagram_send_buffer()`. Under `cfg(feature = "test-seams")` it reads `RWM_TEST_DGRAM_SNDBUF`; otherwise it is the 4 MiB constant.
  - The release binary is unchanged: the seam is compiled out.
  - The `hoff_gate_tests` text pin (`datagram_send_buffer_size(DATAGRAM_SEND_BUFFER)` count == 2, `net/hoff_gate_tests.rs:137`) and `quinn_discards_found`'s capacity argument move to the function in the same commit.
- **Red cell.**
  - One path, the harness link (40 Mbit/s, 10 ms each way, 4 ms jitter), Auto, ρ = 1, loss 0.025, seed 42, 50 MB, `RWM_DIAG=1`.
  - Unpaced, so the producer outruns quinn. `RWM_TEST_DGRAM_SNDBUF=65536`, about 50 datagrams.
- **Truth.**
  - From the sim trace: client-to-server datagrams of 1 000 bytes or more.
  - Wire sent = their trace lines (evicted datagrams never reach the trace). Lost = `drop_loss` + `drop_queue` + `drop_black`. The link's own queue drops are wire loss.
- **Witness** (MEASUREMENT DISCIPLINE rule 1): the last `dgq0[full=]` > 0, and `dgev0=` > 0, on the same run.
- **Assert.**
  - At least 1 000 wire losses.
  - The final `p0 plc=` against wire lost / wire sent is in [0.90, 1.10].
  - Absolute: (plc × fed expected − wire lost) ≤ 0.1 × wire lost.
- **Predicted today:** the excess about equals `full=`, so out of band.
- **Green control:** the same cell at the default buffer must read `full = 0` and the same band. It guards against a cell that drops for another reason.
- **Under the other candidates** the witness changes, because N, B and G remove the eviction, so `full > 0` cannot hold:
  - N: `full = 0` and the owner's held-send count > 0 on the same small-buffer cell, then the same band;
  - B: the bound's own size replaces the seam's 64 KiB, so this cell no longer evicts. Its test is K11's: `full = 0` with the store at N·P·s;
  - G: `full = 0` with `hand_bind` > 0 (`reg-handoff-gate.md` §17.1).
  - None of the three tests the feed on a dropping path. That is the reason S needs its own red cell.

**Test 2 (the law): unit tests on `PathState::wire_loss_pair`, the ledger's owed host test.**
- Hand 300 sequences on one path. 100 are dropped locally (D = 100, published one ack before their gaps are charged). The other 200 are delivered without loss.
- Assert Σ fed loss = 0, Σ fed expected = 200, and `c_D` = 0 at the end.
- Add 5 wire losses: Σ fed loss = 5.
- A reordered delivery: the reorder credit still pays it back.
- N = 2 (CLAUDE.md, absolute at N = 1 and N = 2): path 1's drops never reach path 0's pair.
- `D = 0`: the pair equals today's `ack_merge_counter_delta` and `credit_ack_pair` output on a fixed vector.
- Today these do not compile (no `wire_loss_pair`), so the red form is test 1. Test 2 lands with the fix as the anchor-point pins.

**Test 3 (bound): the RX residual of §5.6.**
- In test 1's red cell, the receiver's ε̂_rx minus the wire truth is at most `D_i / E_i`, the share of drops in the charged sequences, plus 10 %.
- This pins the residual so a later change cannot grow it silently.

## 8. Low-rate over-read (stage L): the truth's population

**The cell.** Plan 69b stage L: c2, Realtime, 1 MB paced at 0.142 Mbit/s, 60 s, about 36 data datagrams per second, 6 B rows and 6 G rows. Every row reads `full = 0`, so evictions are excluded.

**The split** (`ltruth.py`, `ltruth-l.out`). Per row:
- T_all = `[TRUTH] lost/egress_dgrams`, every UDP datagram on cli0.
- T_data = (client datagrams sent − server datagrams received) / client datagrams sent, from the client's and the server's `[IOWN] phase=run` `tx_dg + ctrl_dg` and `rx_dg`.
  - These are I/O-owner counts at quinn's boundary. They are independent of `PathBatchTracker` and the feed.

| | fed/T_all | fed/T_data | non-data share of egress | per-class loss (pooled) |
|---|---|---|---|---|
| L, 12 rows (B and G) | 1.101 / 1.248 / 1.481 | **0.973 / 0.986 / 0.994** | 0.420-0.433 | data 913 / 27 656 = 3.30 %, non-data 316 / 20 751 = 1.52 % |
| P, 12 rows (`ltruth-p.out`) | 0.995-1.003 | 0.996-1.003 | 0.046-0.059 | 2.55 % and 2.54 % |
| A c2, 18 rows (`ltruth-a.out`) | 0.998-1.004 | 0.998-1.003 | 0.000-0.007 | 2.55 % and 2.25 % |

- quinn's own count confirms the population. On L B s42 r1, `qlp=100/3986`: quinn sent 3 986 packets, close to the 4 016 egress, and lost 100 against netem's 101. 2 302 of them carried an engine datagram.
- The rest are ACK-only packets answering the server's 2 235 WindowAcks.
- At RT (c2 Realtime, 100 MB, 36 rows, `ltruth-rt.out`) fed/T_data reads 0.982 / 0.999 / 1.009 and fed/T_all 0.974-1.016.
  - Its non-data share cannot be read: quinn packs several DATAGRAM frames into one UDP packet there. On B s42 r1 there are 255 586 engine datagrams in 135 600 quinn packets (`qlp=`) against 137 035 egress, so `egress − datagrams` is negative.
  - The share column assumes at most one datagram per packet. At L that holds: 2 302 datagrams, 3 986 packets.
  - T_data does not depend on packing: a lost packet loses every datagram in it.

**The mechanism** (inference, supported by the Monte Carlo; no per-packet trace exists).
- netem's `gemodel p 1.3% r 50% 1-h 100% 1-k 0%` is a two-state chain stepped per packet. At L, `gso=1.00`, so per datagram. Its stationary loss is π_B = p/(p + r) = 2.53 %, which every packet sees on average: T_all reads 2.49-2.58 %.
- At L the client's ACK-only packets are not independent of the chain. One exists only after the server answered a delivered data datagram. After a lost one there is no answer, so the next packet is the next data datagram, and it falls in the Bad state with probability 1 − r = 50 %.
- So burst continuations land on data datagrams, and ACK-only packets mostly follow a Good state.
- `ge_mc.py` models exactly this: a delivered datagram is followed by one ACK-only packet with probability q, and q = 0.77 is the rows' own ratio of ACK-only packets to delivered datagrams. It gives data 3.48 %, ACK-only 1.31 %, all 2.56 % and data/all 1.36, against 3.30 %, 1.52 %, 2.55 % and 1.29 pooled.
- At q = 0 it gives 1.000. That matches A c2, where non-data packets are under 1 % of egress.
- **P is the counter-check.** Its non-data share is 5 %, yet its per-class loss is equal (2.55 % and 2.54 %). At the paced Auto rate (`gso=3.94`), the chain steps per skb, and an ACK-only packet is not tied to one particular datagram's fate.
- So the over-read needs the coupling, not just a non-data share. Stage L is the only stored cell that has it.

**Verdict.** The feed is honest at L: 0.97-0.99 against the population it measures.
- The residual 1-3 % under-read (one or two datagrams of about 70) is the uncharged tail plus the 31-34 control datagrams in T_data's count, which take no sequence. It is within the band.
- The rate laws need data-datagram loss, so the fed value is the right one.
- `[TRUTH]`'s population is right for a datagram-agnostic link check. It is wrong as a check of this feed wherever the non-data packets' fate is coupled to the data's.

**Fix (instrument, not engine).**
- `truth_line` (`lib.sh`) and `tools/l1/truth_check.py` should score T-loss against T_data per leg: client `dgq<i>[tx=]` minus the server's `[IOWN] path=<i> rx_dg`, over the former. Or, independent of the engine, against an nft count of UDP packets on cli<i> above the smallest data datagram's size, at both ends. That counts packets, not engine datagrams, so it is exact only where packets are not packed (L), and a packet-loss rate elsewhere.
- Then L leaves `truth_owed.txt` and the L hold lifts with no engine change.
- `ltruth.py` reads one-path rows only. The multi-path pairing (per-leg IOWN path against `[TRUTH] leg=`) is owed in `truth_check.py`.

## 9. Predictions for S's off-Bulk guard (`guard-offbulk.md`)

S changes the release binary (`binid: expected-change`, ADR-0082), but not the decisions on any row with D = 0.

| stage / cell | predicted on CAND (S) | basis |
|---|---|---|
| **A c8, leg 0, T-loss** (the fixed input, scored on CAND, band registered before data) | fed/truth in **[0.90, 1.10]** on every row. Point prediction 0.98-1.02. | §6's cumulative identity; the excess equals `full` within 1-2 % on 18 stored rows; leg 0 loses about 13 000 per row, so it is scored per row |
| A c8, leg 1 | in band; rows with `full > 0` (B s42 r1: 1.075) move to about 1.00 | the same |
| A c8, BASE | out of band, 1.20-3.22 as stored | unchanged main |
| law gauge `ld0=` | > 0 on every c8 A row (ACTS) | 69b B: `full` 2 642-34 011 |
| A c2, R, P, M, L, K (Bulk c8) | `ld=0`; fed pair and every decision identical; outcome clauses inside noise | `full = 0` on every stored row of these stages (69b A c2, RT, P, L, K; M has no stored rows); in the sim, trace identity on a no-drop cell is the witness |
| c8 A: ε̂ leg 0 (`plc`, `plu`, E07) | falls to the wire value, about 0.025 from 0.030-0.085, by BASE's own fed/truth factor | §3 |
| c8 A: GE (E08), leg 0 | mean burst and σ²_burst fall: eviction runs are no longer fed as bursts | the feed's synthetic ordering (§2.6) |
| c8 A: proactive repair on leg 0 (`cod`, `pslot`), R02's anchor term | down, by up to BASE's fed/truth (1.2-3.2×) | r ≈ ε/(1 − ε) at small ε |
| c8 A: NACK budget (`worst_eps_estimator`, `net/channel_set.rs:51`) | selects on the EWMA `loss_rate()`; read on `plc` as its proxy, the worst path moves from leg 0 to leg 1 on the 5 of 6 stored rows where leg 0's fed exceeds leg 1's (0.052-0.085 against 0.043-0.053); p_upper falls to leg 1's honest value | `evict-a.out` |
| c8 A: `retx`, requested repair | up on leg 0: evicted holes move from proactive to reactive repair (§5.2) | |
| c8 A: leg-0 share of hand-offs (K05's ε term) | up (two-sided, reported) | leg 0 becomes cheaper; 69b B share about 0.84 |
| c8 A: `full=` on leg 0 | **two-sided, reported**: less repair handed lowers it, a higher leg-0 share raises it | G's rows (hand 437 k, `full=0`) show the regime only the gate reaches |
| c8 A: goodput, in-order delay, CPU per GB | **trade clauses**, registered before data, no direction claimed | 69b B in-order delay 1 035-2 639 ms over 6 rows: one arm's spread is wide |

**The c8 hold.**
- `guard-offbulk.md` §5.3 holds c8 Auto while BASE's fed/truth is out of band.
- In S's own guard, T-loss is the fixed input, so CAND is scored and BASE is expected out of band (`fixes an owed input: node rate-defect-loss-feed-local-drops`).
- After S merges, main is in band at c8 A. `rate-defect-loss-feed-local-drops` then leaves `truth_owed.txt`, and the seven placement nodes' hold lifts.
- **L does not lift with S.** It lifts with the truth reader of §8.

**Interaction with `model-fix-inflight-count`.** S touches only the fed pair, and the release keeps the raw ΔE. So the two fixes commute, but each changes c8 behaviour. Guard them separately, in either order. If inflight-fix's option B (`I = n − E − T`) is built later, its tail term should also exclude `c_D`: drops above the highest seen are not in flight.

## 10. Owed and open

- Paper edits (§6) before code. Then the owner counter (§4), the helper (§6), tests 1-3 (§7) and the gauges.
- **Gauges** (`[DIAG]`, observation only):
  - `ld<i>=<D>/<rejected>/<c_D>`;
  - `ldm<i>=<binds>/<calls>`, for the match clamp `m < d`;
  - `ldx<i>=<binds>`, for the publish `max`;
  - beside them, the existing `dgq full=` and `dgev=` as cross-checks.
  - **Prediction:** `ld0` within 1-2 % of `full=` at c8 A. `ldm` binds at each eviction episode's start for about one RTT. `ldx` is rare.
- **Ledger.**
  - E06: inputs DISHONEST at c8 Auto on main (plan 69b B), not only on the no-copy arm. `fix_class`: "input: match local drops out of the fed pair (S, loss-feed-local-drops.md §6)".
  - E06's low-rate entry: an instrument finding, not a feed defect.
  - K11: still UNDERIVED. S does not touch it.
- **Open.**
  - Why c8 leg 0 fills the buffer (K11 and `perf-fix-send-buffer-bound`).
  - N against B against G as the queue policy: an owner decision, separate from this fix.
  - The RX residual (§5.6), fixable only with a wire counter.
  - The receiver's own local drops (kernel `RcvbufErrors` and quinn's receive buffer, `[CTLD] dgrx`/`rxdrop`) are the mirror image on the far side. The paper's c1-dual 0.89-1.41 reading tracks them (§11.3). Not in scope here.
