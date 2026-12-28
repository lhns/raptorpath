# feedback-law-3: why the packet threshold went silent under form F, and what a coherent form needs (2026-12-22)

Host/Docker only. This is a diagnosis: no tuning, no new constant, no change to F or to the stop rule. Read it with
`docs/results/feedback-law-2.md` (form F, §1-7, screen STOP).

- Seam: `seam-fbl2-state` (never merge), now at f9c4bfd0 on github (section 3).
- Screen outputs: `evidence\dk5\out-fbl2\`.
- New runs (seam f9c4bfd0, read-only gauge added): `evidence\dk5\out-fbl3\` (instrumentation check) and `evidence\dk5\out-fbl3b\`
  (evidence gauge).
- Scorers: `evidence\fbl3\spur.py` (spurious retransmissions per row) and `evidence\fbl3\evsum.py` (per-flight evidence
  summary).

## 0. Verdict

**The brief's hypothesis does not hold as worded.**
- The packet threshold does not count per report or per ack event.
- Its decision counts distinct delivered path-j seqs above the flight's m_f.
- That count is accumulated across all reports (`recovery_laws.rs` 128-134, 142-158).
- Batching reports does not shrink it.

**Two other causes silence it under F, one per path class.**

1. **Path-0 (fast-leg) flights: the leg's RTT clock is frozen.**
   - F starves leg 0 of echo samples. The sender's path-0 SRTT/EWMA stops at its startup value.
   - The time threshold then sits below the path's real round trip, so it ripens before any path-0 successor can be
     acknowledged.
   - The judge evaluates the packet threshold only while the time channel is not ripe
     (`fast = !time_ripe && …`, `sender_phases.rs` 449-450), so pt cannot be recorded.
   - The same early ripening resends flights that were not lost: the extra retransmissions (section 2).
2. **Path-1 (slow-leg) flights: the evidence fold never ingests the successors.**
   - The watermark (`mp_evid_max`) is once-only and positional. It sits at the 20th listed hole + 1, because the
     `MAX_NACK_GAPS` cut binds on 196 of 221 F s103 batches.
   - Every slow-leg seq is still one of the listed holes when the watermark creeps past it. A seq that was a hole when
     the watermark passed it is never ingested.
   - `above` stays 0 for 76-94 ms of judging on s103, while path 1 delivers about 40 batches per 10 ms.
   - **The mechanism is in main's code.**
     - M escapes it on the seeds read here because its slow-leg flow is bursty. A batch with fewer than 20 holes
       (13 at M s102, 514 ms) jumps the watermark over a region whose slow-leg seqs have all landed, and `above` goes
       0 → 24.
     - Why F's flow stays steady while M's is bursty is not diagnosed (section 1.3).

**Is the packet threshold a one-ack-per-datagram law?**
- Its count is not: kPacketThreshold = 3 counts packets (RFC 9002 §6.1.1), at any ACK frequency.
- But two things around it depend on the report cadence, and nothing in the law states either:
  - **The time threshold's clock supply.** The per-path SRTT is fed only by echo-bearing reports on that leg
    (`control_msg.rs` 259-267 and 446-450). That assumes an echo per arriving datagram, as RFC 9002 §5.1 gets one per
    ACK.
  - **The packet threshold's evidence horizon.** It covers the watermark, the one-seq minimum past the last gap, the
    20-gap cut, the budget gate in front of the fold and the coalesced batches that are never folded.
- So the finding is about the judge, and it holds on main as well as under F.

**Conclusion for section 4.**
- A window-paced report lane fits the judge if the judge reads state:
  - every report carries an echo of its own leg's newest arrival;
  - the packet-threshold evidence is a delivered **set** read from the report's SACK ranges, not a positional
    watermark fed by inverted gaps.
- The packet threshold's constant (3) is lawed. Its evidence horizon is the un-lawed piece.

## 1. Why the packet threshold is silent under F

### 1.1 The judge (main = seam, file `raptorpath/src/net/`)

**Ingestion** (`sender_phases.rs` 293-299 → `recovery_laws.rs` 108-158).
- Every dequeued batch's gaps are inverted into delivered intervals (`mp_delivered_intervals`).
  - Between two listed gaps, everything is delivered.
  - Past the last gap, **one seq** counts ("its extent is unknown — one seq is the provable minimum"). Yet the report
    carries the full SACK ranges. They are discarded when `on_window_ack` converts them with `sack_to_gaps`
    (`control_msg.rs` ~555), capped at `MAX_NACK_GAPS` = 20 (`sack.rs` 71).
- Each interval is ingested from `max(lo, mp_evid_max + 1)`: a positional, monotone watermark (`recovery_laws.rs`
  149-156).
  - A seq that was still a hole when the watermark passed it is never ingested, even after it is delivered.
- Batches are skipped before the fold in two places:
  - when the NACK budget is zero (`sender_phases.rs` 196-200, which precedes the fold at 298);
  - when coalesced away (`snapver.rs` 105-112: only the kept batch's gaps reach the fold).

**Decision** (`recovery_laws.rs` 128-134, 171-178).
- `|{q ∈ mp_delivered[p] : q > m_f}| ≥ MP_PACKET_THRESHOLD = 3`, where p is the live flight's path and m_f is the
  highest seq emitted when it left (§7.1, `flight_order`).

**Which channel records** (`sender_phases.rs` 446-456).
- `fast = !time_ripe && pt(...)`. pt is recorded only when it beats the time channel.
- `pt=0` on a `time=1` line says nothing about the evidence. The new `ev=judge_ev` gauge (section 3) reads the
  evidence directly.

### 1.2 Path-0 flights: frozen clock (seed 42 k2500 d2, F vs M side by side; `out-fbl2` and `out-fbl3b`)

| | M | F |
|---|---|---|
| path-0 thr at the judges of k (ms) | 15.9 → 13.9 → 33.5 → 57.4 (tracks the forward queue) | 29.364 at every judge, all flights |
| leg-0 echo-bearing reports | per-datagram acks | 84 of 747 hands, all at 154-239 ms and 888-903 ms; **none in 240-887 ms** |
| resend 1 (551 / 556 ms): watermark passes m_f | at 32 ms | never before the time channel ripens |
| `above` reaches 3 | 32 ms → **pt=1** (thr 33.5) | — |
| time channel ripens | not ripe | 33 ms → time fires (thr 29.4) |
| path-0 one-way delay at that time | 31 ms (flight 583 → fill 614) | 32 ms (flight 589 → fill 621) |
| next flight | 583 ms, by pt | 589 ms, by time; then 619 ms, **spurious** (589's copy fills at 621) |

**The path-0 threshold is one constant per run in every F cell** (`out-fbl2`, `ev=judge` for path-0 flights):
- 29 364 µs in all six seed-42 cells;
- 30 700, 28 956, 30 773, 27 068, 29 694 and 29 313 µs on fresh seeds 101-106;
- 35 826 µs in all FI cells.

**The FBL2 hand counts per 50 ms bin (F k2500 d2) show why.**
- Both legs hand exactly once per ms. Leg 1 carries the echo and leg 0 carries 0 in every bin from 300 to 850 ms.
- In each loop period both slots become handable at the same look, the first receiver event after the owner's tx
  publish.
- That event's leg gets the echo. In the two-leg phase it is a leg-1 arrival (leg 1 echoes 88-90 %) or the drain poll.
- **No term of F's law decides which leg gets the sample: intra-turn event order does.**
- §3 of feedback-law-2 named this risk ("the sender's per-path SRTT would freeze") and witness (c) was meant to catch
  it.
  - (c) passed on a whole-run count (10-11 % on leg 0), but those samples cluster at the start and the tail.
  - **(c) must be read per 50 ms bin, like (a).**
- The per-path clocks have no other feed: `record_rtt` / `record_rtt_sample` are called only at `control_msg.rs`
  266-267 and 449-450, both gated on `echo_send_timestamp_us > 0`.
- quinn's packet-timed RTT is mirrored per leg (`set_wire_rtt`, `scheduler/path.rs` 516), but the time threshold does
  not read it.

**The causal identity.**
- Let thr_p < (the live flight's real RTT on p + one report interval). Then the time channel ripens before any p-path
  successor sent after the flight can have been acknowledged.
- So the packet threshold cannot be first, and every time fire on a flight that was not lost is spurious.
- A frozen startup SRTT on a path whose forward queue grows makes this hold for every path-0 flight. In M's same phase,
  thr_0 is 33-57 ms.

**A secondary effect, downstream of the spurious resends.**
- The resends drain the 5 ms NACK budget: `MAX_NACK_REPAIRS_PER_NACK` = 10, refreshed every
  `NACK_REPAIR_COOLDOWN_US` = 5 ms (`mod.rs` 199-201, 2486).
- Then whole batches are dropped before the fold and before the judge (`bz=1`): F 0-41 per cell against M 0-3.
- So F judges k only every 5 ms in those stretches (557, 559, 564, 569 … ms).
- **This explains the open item in feedback-law-2 §7:** the Δ = 3.6 and 4.6 ms misses with a 1 ms hand interval.
- Under state reports the loss is only a delay: the next unblocked full-state batch re-lists the same delivered
  intervals.

### 1.3 Path-1 flights: the watermark skips the slow leg (fresh seed 103 vs M 102/103, `out-fbl3b`, `evsum.py`)

Each row is one flight of k: the age (ms) at which the watermark passed m_f, at which `above` reached 1 and 3, at which
the time channel ripened, and at which pt fired.

| run | flight | path | m_f | watermark > m_f | above ≥ 1 | above ≥ 3 | ripe | pt | thr |
|---|---|---|---|---|---|---|---|---|---|
| F s103 | resend 1 | 1 | 2309 | 54 | **never** | never | 94 | — | 92 |
| F s103 | resend 2 | 1 | 3025 | 39 | **never** | never | 76 | — | 75 |
| F s103 | resend 3 | 1 | 3631 | 44 | never | never | (filled at 45) | — | 81 |
| M s102 | resend 1 | 1 | 2335 | 45 | 45 | 45 | — | **45** | 76 |
| M s102 | resend 2 | 1 | 2605 | 46 | 52 | 52 | — | **52** | 59 |
| M s103 | original | 1 | 2000 | 49 | 78 | 78 | — | 78 | 80 |
| F k2500 | original | 1 | 2500 | 42 | 53 | 54 | — | 54 | 95 |

- **On F s103, path 1 keeps sending and delivering throughout.** From 460 to 580 ms there are 24-53 source emissions
  and about 40 receive batches per 10 ms (`ev=src` / `ev=rx path=1`).
  - Yet `above` stays 0 over 94 and 76 judges, after the watermark has passed m_f.
  - Path-1 seqs above m_f arrive about 45 ms after they leave (one-way 25 ms plus the queue: flight 645 → fill 690).
  - F's leg-0 reports, which carry full state every ms, push the watermark past them first, on the path-0 seqs
    interleaved with them. Once passed, they are never folded.
- **The crossing times are similar on both arms** (F 54/39/44 ms, M 45/46/49 ms). What differs is whether the
  successors are still listed holes when the watermark crosses. The `ev=batch` lines around the crossing show it:
  - **F s103, resend 1, 520-535 ms.**
    - Every batch has `ngaps=20`; `evid_max = last_hi + 1` creeps 2265 → 2353, 2-12 seqs per ms.
    - It ingests only the delivered seqs between the 20 lowest holes.
    - The path-1 seqs among those holes fill later and lie below the watermark, so they are never counted.
  - **M s102, resend 1.**
    - The watermark crept the same way, with `ngaps=20` up to 2245 at 512 ms.
    - At 514 ms, a leg-0 batch with `ngaps=13` moved it to 2452 in one step. That region's path-1 seqs had already
      landed, so `above` = 24.
    - M's leg-1 emissions are bursty (82 in 510-520 ms, 0 in 530-540 ms); F's are steady (24-53 per 10 ms).
  - **The 20-gap cut binds** on 196 of 221 batches in F s103 and 47 of 81 in M s102.
- **F is not blind on the slow leg in general.** F k2500's path-1 original reached `above` ≥ 3 at 54 ms, with the cut
  binding on only 6 of 84 batches. The blindness needs the cut binding while the slow leg's seqs are holes.
- **M shows the same skip in part.** On M s103's original (path 1), the watermark passed m_f at 49 ms, but `above`
  stayed 0 until 78 ms. The successors that landed in between were skipped, and only later ones were folded.
- **This is a defect of the fold on main.** Whether the slow leg's successors are ever counted depends on whether a
  batch with fewer than 20 holes happens to cover them after they land. Under a steady two-leg flow on main, nothing
  makes such a batch arrive.

### 1.4 Provenance of the pieces

| piece | provenance | cadence-dependent? |
|---|---|---|
| kPacketThreshold = 3 | cited, RFC 9002 §6.1.1 | no |
| m_f (seqs sent after the flight) | defined, paper §7.1 | no |
| time threshold 9/8·max(SRTT_p, EWMA_p) | cited, RFC 9002 §6.1.2 | **yes, through its input**: the SRTT_p sample supply is one per echo-bearing report on leg p; RFC 9002 §5.1 assumes one per ACK of ack-eliciting packets |
| evidence = intervals between inverted gaps, +1 past the last | argued in a doc comment ("provable minimum"); the SACK ranges that give the full extent are on the wire | yes |
| positional once-only watermark | none (an implementation choice for monotone sorted lists) | **yes**: a skipped hole is lost for good |
| `MAX_NACK_GAPS` = 20 on the evidence | resource bound for the repair loop, borrowed by the fold | yes |
| budget gate and coalescing in front of the fold | repair-loop controls, borrowed by the fold | yes |

## 2. Why retransmissions rise under F: they are spurious

**Ground truth is at the receiver.**
- `[RFA] dup_src` counts a second source copy of a seq whose source copy had already arrived: a resend whose original
  arrived anyway (`report.rs` 40-70).
- Sender `retx` comes from the last sender `[DIAG]`.
- The two counters have different denominators (a resend can race and lose twice), so they are reported side by side,
  not as a ratio.
- Per-seed values: `python -I evidence\fbl3\spur.py evidence\dk5\out-fbl2`.

| row | M retx / dup_src (median) | F retx / dup_src (median) | path-0 thr p50 (`[HOLD]`, ms) M → F |
|---|---|---|---|
| two-auto (2 legs, unpaced) | 74 / 31 | **240.5 / 212** | 45-49 → 26.6 |
| bulk (2 legs, unpaced) | 63.5 / 29 | **480 / 410** | 45-61 → 24.6-28.7 |
| one2 (N = 1) | 43 / 0 | 45.5 / 0 | 9.2 = 9.2 |
| one50 (N = 1) | 52.5 / 10.5 | 65 / 12.5 | 114.7 ≈ 114.7 |
| two-rt (2 legs, paced 20 Mbit) | 121.5 / 25.5 | 118.5 / 24 | 13.3 = 13.3 |
| burst | 0 / 0 | 0 / 0 | — |

**The increase is spurious.**
- F − M: two-auto +166 retx against +181 dup_src; bulk +416 against +381.
- On two-auto s201, F has `[HOLD] path=0 ripe_frac` = 0.996 against M's 0.069, and `[FCAUSE]` gap_refresh 246 of 255
  fires.

**The pattern fits the frozen fast-leg clock.** The large, spurious rise is confined to the two-leg unpaced rows.

**The N = 1 rows (echo supply measured from `[FBL2] ev=hand`).**
- **one2.** 1 385 of 1 386 leg-0 hands carry an echo; retransmissions are flat.
- **one50.** Only 125 of 1 337 hands carry an echo.
  - After about 500 ms every hand is echo 0, because the slot is handed at the drain poll rather than at an arrival.
  - So the clock freezes at N = 1 too.
  - At N = 1 the per-path law is inert (`mp_hole_ripe`, n ≤ 1). The freeze reaches recovery only through the N = 1
    arms' pooled-SRTT age gate and cooldown.
  - one50's retransmissions rise from 52.5 to 65 (higher on every seed), but dup_src rises only 10.5 → 12.5.
  - This is a small rise that dup_src does not classify. It is not diagnosed further.
- **two-rt.** Flat, with an identical path-0 thr (13.3 ms) on both arms. Not diagnosed further.

**Side finding on main (not F).**
- M's two-leg unpaced rows already exceed RFC 8985's 1/16 spurious budget: dup_src 31 of 74 retx on two-auto and 29 of
  63.5 on bulk.
- Recorded for the ledger. It is not chased here.

## 3. Instrumentation fixes (seam branch, pushed)

`seam-fbl2-state`, commits 84d38129 and f9c4bfd0 on github, never merge.

1. **`[FBL2] ev=sum` from a drop guard** (`receiver.rs`).
   - The counters live in a local `FblSum` whose `Drop` prints them. The sim runtime drops the receiver task, so the
     post-loop print never ran.
   - Verified: `out-fbl3\rs-F\*.log` prints the sum.
   - The `[ROW] fbl2=` field now fills (`out-fbl3b\row-two-auto-F.txt`).
   - Both peers run a receiver, so `fbl2=` holds two pairs of lines. The data side is the pair with thousands of
     changes; the control side shows changes = 2.
   - **Witness (d), now readable.** F k2500 d2, per leg:
     - changes 5 575, held 4 831 (bind fraction 0.867), handed 744;
     - echoed 82 (leg 0) and 658 (leg 1);
     - blocked looks 5 574;
     - the binding term is the loop: one hand per ms, and the lane is never near W.
2. **The sim_truth parser.**
   - The sim test helper (`tests/sim_support/mod.rs`) strips the seam's ` q_us=<n>` suffix from `TX` lines, so
     `ChildRun.trace` has main's format for every parser (`ends_with(" drop_loss")`, positional `w[6]`).
   - The new field `trace_q` keeps the suffix. sim_resend_rules and sim_fbl2_rows save `trace_q`, so saved traces
     still carry the queue wait.
   - Test- and seam-side only.
   - Verified: `sim_truth lossy_paced_count_covers_the_link_off_bulk` passes with F on and with F off
     (`out-fbl3\truth-F.txt`, `truth-M.txt`).
3. **Preset identity in the screen script** (`evidence\fbl2\run.sh`).
   - It now runs with `PRESET_SIM=1` and `PRESET_OUT=/out/preset-<arm>` for arms M and F.
   - The test has no assertion: rc = 0 means nothing. It is byte identity between two runs' trace directories.
   - What a scorer must read:
     - **M arm:** `preset-M` byte-identical to the same cells on main's binary. This proves that "seam off = main".
     - **F arm:** the form changes the wire, so identity cannot hold. Read outcome `client_ok` on every cell, and
       `spare_bind > 0` on the c2 cells (the latch's executes witness).
   - Smoke-checked on one cell only (`auto_r1_n2_lossy`, F: client_ok, spare_bind 0.987, `out-fbl3\preset-F.txt`).
   - The full 27-cell run was not made.
4. **New read-only gauge** (`sender_phases.rs` after the `on_judged` call; `test_seams::on_judged_ev`).
   - On each judge of k: `ev=judge_ev path m_f above evid_max age_us`.
   - `ev=batch` now also prints `ngaps` and `last_hi`.
   - It moves no decision, and it is what sections 1.2-1.3 read.

## 4. A coherent form: the lane paced by its own window, with the judge keeping its meaning (proposal; not screened)

### 4.1 Sentence

**Keep F's cadence law unchanged.**
- leg i hands ⇔ changed ∧ Q_i = 0;
- f_i = min(c, 1/L_i, W_i/(s̄_i R_i)).

**Make the judge read state on both channels.**
- **(R1) Clock supply.** Every report on leg i echoes the newest arrival on leg i since leg i's last report.
  - The echo is a genuine send stamp, as now; it is no longer "only if the hand coincides with an own-leg arrival".
  - The sample then carries the receiver's hold h_i, the time from that arrival to the hand-off.
- **(R2) Evidence as a set.** The packet threshold counts delivered path-j seqs above m_f in the receiver's delivered
  set: the union of what every dequeued snapshot states delivered (delivered is monotone). That set is read from the report's SACK ranges at their full extent and folded
  by membership, not by a positional watermark. The fold runs on every dequeued snapshot, before the repair loop's
  budget gate and its coalescing.

### 4.2 Formulas

```text
   (cadence, unchanged)   hand_i(t)  ⇔  changed_i(t) ∧ Q_i(t) = 0 ;      f_i = min(c, 1/L_i, W_i/(s̄_i R_i))

   (R1) clock supply      echo_i  = send_ts( newest arrival on leg i since leg i's last report )
                          sample_i = now − echo_i  =  RTT_i + h_i ,      0 ≤ h_i ≤ 1/f_i
                          samples/s on leg i  =  f_i · 1[a_i > 0]

   (R2) packet threshold  each snapshot's delivered set: cumulative prefix ∪ SACK ranges (full extent); keep path(q) = j
                          D_j(t) = ∪ over every dequeued snapshot up to t of its delivered set   (delivered is monotone)
                          lost_pt(s)  ⇔  | { q ∈ D_j(t) : q > m_f(s) } |  ≥  3        (j = live flight's path)
```

| symbol | provenance |
|---|---|
| 3 | cited: RFC 9002 §6.1.1 kPacketThreshold |
| m_f | defined: paper §7.1 (`flight_order`) |
| D_j | measured: the report's cumulative point plus SACK ranges (`received_sack_ranges`), keyed by `source_path_map`. Its reach is bounded by `MAX_SACK_RANGES` / `SACK_DATAGRAM_BUDGET`, a resource bound stated outside the law (wire budget, RFC 9000 §14) |
| h_i | measured: hold from arrival to hand-off. Bounded by the report interval 1/f_i, because the slot hands at least once per interval while data arrives |
| f_i, a_i | as in feedback-law-2 §5 (measured) |

### 4.3 Shape check

**(R1).**
- **Supply.** Leg i now yields exactly one sample per report whenever it carried data (f_i per second). Under F, leg 0
  had none: P(own-leg event is the trigger) was 0 in the two-leg phase.
- **The poll case.** It also covers the hand at the drain poll, which was echo 0 under F: one50's freeze.
- **Bias.** The sample over-reads by h_i ≤ 1/f_i, so thr_p is over-read by at most 9/8 · 1/f_i. The error falls on the
  conservative side: later, never spurious.
  - In the sim (f ≈ 1 000/s) that is ≤ 1.1 ms. On hosts, L is tens of µs, and the bound is the window term
    s̄R/W.
- **Monotonicity.** thr_p is non-decreasing in h_i, so a slower lane makes the time channel more patient, never
  trigger-happy. That is the direction the identity in 1.2 needs: thr_p ≥ RTT_p + one report interval.
- **Wire and `[ETA]`.** No wire field changes. Every echo is still a genuine send stamp of a datagram that arrived on
  that leg, so `[ETA]`'s key stays valid; its error e gains h_i, bounded the same way.
  - The exact alternative is RFC 9000 §19.3's ACK Delay field, with RFC 9002 §5.3's adjusted RTT.
  - It removes the bias, but it is a wire change: an ADR and an owner decision. **Open.**
- **N = 1 and N = 2.** Each leg's clock is fed by its own reports, independent of event order and of whether the
  hand came from the poll.
- **Every reader of the sample sees h_i, not only the threshold.**
  - The readers: Copa's srtt and min_rtt via `record_rtt_sample`, the loss estimator's EWMA, and `[ETA]`.
  - h_i is largest when the window term binds (1/f_i = s̄R/W). That is where Copa's queue estimate would read a
    phantom queue of up to s̄R/W.
  - This needs a stated term, or the ACK Delay field. **Open.**
- **A cadence-independent alternative already exists:** quinn's packet-timed RTT per leg (`set_wire_rtt`, mirrored
  every ack).
  - Fed by QUIC ACK frames of the data packets, it does not depend on the app report lane at all.
  - The trade: it starts at quinn's packetization, so it omits the engine, owner and quinn-queue wait before the
    datagram leaves. The time threshold judges a flight from its engine send stamp.
  - Using it would mean adding the measured hand-off backlog wait (the §6.8 gate's B_i) as a second term: a law
    change with its own derivation.
  - Listed as the alternative to R1, not chosen here.

**(R2).**
- **Units.** A count against a count.
- **Monotonicity.** Non-decreasing in deliveries, so a seq once delivered stays counted (the newest snapshot's
  cumulative point or SACK covers it).
- **Independence from cadence.**
  - It holds within the SACK cap: report frequency changes when evidence is seen, by at most one report interval, but
    never whether it is seen.
  - It removes all three cadence races found here: the slow-leg skip (1.3), the one-seq-past-last-gap under-read, and
    the budget-gated loss (1.2).
- **N = 1.** The law is inert (`mp_hole_ripe` with n ≤ 1), unchanged.
- **Hint, δ, ρ.** No dial is read.
- **The stale-snapshot rule.**
  - It is untouched: the snapshot-order law still decides which snapshot's holes are judged.
  - Folding the delivered facts of a stale snapshot is sound: delivered is monotone, and main already ingests a stale
    batch's facts.

**Clamp gauges.**
- (R1): h_i distribution per leg, and samples per leg per 50 ms bin. This replaces witness (c)'s whole-run count.
- (R2): the bind fraction of the SACK cap, meaning reports whose ranges were cut before the highest seen seq; and per
  judge, `above` against the true successor count from the trace.

### 4.4 What this does not settle

**(R1) and (R2) are two changes on the judge.**
- Under "one change per VM session", each carries its own gauge and registration.
- **(R2) is a fix on main independent of F.** It restores RFC 9002 §6.1.1's meaning on the slow leg.
  - It is a bug-fix branch candidate: no law term and no constant.
  - Its red test is still to be found: a main seed where a slow-leg flight is judged by time with `above` = 0 after
    the watermark has passed m_f.
    - F s103 shows the full shape.
    - On M, only the partial skip has been seen (s103 original: 29 ms of `above` = 0 after the crossing).
    - A unit test on `mp_ingest_evidence` can pin the mechanism directly: a hole that is passed and then delivered must
      count.
- (R1) only matters once a report lane is window-paced. On main, per-datagram echoes already supply the clock.

**Still open from feedback-law-2:** the reverse-bytes ceiling on hosts and the bidirectional queue predicate.

**Unscreened.** Nothing here was run under the proposed form. Whether F + R1 + R2 restores pt > 0 and removes the
spurious resends is a prediction, not a result:
- the path-0 thr should track the queue (33-57 ms, as on M);
- pt should fire on path-0 resends at about one path RTT;
- dup_src on two-auto and bulk should fall to M's level or below.

## 5. Cleanup

- Containers `dc-fbl3` and `dc-fbl3b` and volume `dctarget-fbl3` are removed. So are the worktree `evidence\wt-fbl3` and the
  local branch.
- `seam-fbl2-state` stays on github as never-merge.
- Outputs are kept in `evidence\dk5\out-fbl3\` and `out-fbl3b\`.
