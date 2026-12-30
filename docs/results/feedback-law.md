# feedback-law: a law for the receiver's feedback lane (IW10's sim_resend_rules regression), 2026-12-22

Host/Docker only, no VM, nothing pushed or merged. Arms (Docker rust:1-slim-bookworm, `--cfg tokio_unstable`,
`cargo test -p raptorpath --features sim,test-seams`, one k per run via `RS_K`):

- **I**: cc-iw10-v4 0dd74cfc (IW10, quinn-proto 0.11.19) + scratch instrumentation (`feedback-law/scratch-iw.diff`).
- **Q14**: the same tree with 0791ed77 (the quinn bump) reverted, keeping the three-k test
  (`feedback-law/scratch-q14-revert.diff`). This is IW10 on quinn-proto 0.11.14 at the same base.
- **I200**: I with `SCRATCH_SRV_IW=200` (receiver-side initial window 200 packets; diagnosis only).

The scratch instrumentation (test-seams only) adds `[FBL]` events: every control datagram the receiver sends (kind,
bytes, leg), the receiver's per-leg congestion state at each ACK end (in-flight, window, app-limited, smoothed RTT),
its packet sends, and the sim link backlog `q_us` on every TX line of the trace.

Data: `feedback-law/data-i/`, `data-q14/` (cell logs and sim traces, `rs-k*.txt`, `rs-summary.txt`). Readouts:
`lane-*.txt`, `fq-*.txt`, `ret-*.txt`. Scripts: `feedback-law/scripts/` (`lane.py` per-leg lane, `fq.py` link queues,
`ret.py` FIFO-matched return delay and advertise causes).

## Verdicts

1. **The brief's premise about the load is wrong.** The feedback lane does not carry "one report per 2 ms". The
   receiver sends one `WindowAck` per data datagram on each leg: about 4 000/s per leg at 40 Mbit/s. Every ack on
   which the cumulative point advanced carries the full SACK list (up to 64 ranges, about 1 kB). The 2 ms limiter
   gates only the acks sent while the frontier is stalled. A law on gap reports alone cannot fit the window: the
   72-byte acks without ranges already need 42 kB in flight on leg 1 at its 148 ms lane RTT, against a 24 kB
   window. At an unqueued 52 ms they would need 15-19 kB; leg 0's 290 kB/s at 18-35 ms fits its 23 kB window.
2. **The quinn bump is not the mechanism.** On Q14 (0.11.14) all three bounds hold, but the leg-1 lane is just as
   saturated: app-limited 0.00, in-flight equal to the window, return delay up to 195 ms. The pass is incidental. It
   depends on which leg wins the shared limiter at the critical moment, and on a time threshold inflated by the
   forward queue. **R_i is the lane's own measured RTT on either quinn version.** It is dominated by the data
   sender's forward queue, through which the lane's QUIC ACKs return. A forward ACK delay was not isolated, and it
   is not needed to explain the data.
3. **The law that falls out:** every live leg sends one full report per R_i/8 whenever the receiver's state has
   changed since that leg's last report, whichever leg the data came in on. R_i is the receiver's own RTT on that
   leg, and 8 = 1/(kTimeThreshold − 1). Feedback in flight is then at most (n + 1)·s_max = 10.8 kB on any leg at any
   R. That is at most W_init = 12 kB from the first packet.
   - The law replaces the 2 ms constant, the merge-only/advertise split and the arrival-leg rule.
   - It changes the ack clock on every row, so there are no identity rows.
   - **No screen was run:** the advisor advised against it this round, and an owner question is open. The stop rule
     is written below.

## 1. Measurements (step 1)

### The lane, per leg (I, k = 2000, drops = 3; `lane-i-k2000d3.txt`, `fq-i-k2000d3.txt`, `ret-i-k2000d3.txt`)

Receiver = server. Rates per 50 ms bin. "adv" = acks carrying SACK ranges (len > 100 B). "infl/win" = the receiver's
own controller on that leg. "c>s q" = the backlog in the sim link from data sender to receiver.

| bin ms | leg | acks/s | ack kB/s offered | adv/s | wire kB/s | infl / win kB | app-ltd | lane RTT ms | c>s q ms (mean/max) |
|---|---|---|---|---|---|---|---|---|---|
| 450 | 0 | 4000 | 354 | 1280 | 426 | 16 / 23 | 1.00 | 35 | 24 / 24 |
| 450 | 1 | 3980 | 495 | 2080 | 568 | 23 / 32 | 1.00 | 55 | 12 / 29 |
| 500 | 1 | 4000 | 1849 | 3580 | 638 | 48 / 49 | 0.38 | 71 | 48 / 62 |
| 550 | 1 | 4000 | 493 | 380 | 296 | 56 / 56 | 0.00 | 98 | 43 / 56 |
| 600 | 1 | 2560 | 222 | 260 | 1534 | 47 / 57 | 0.00 | 102 | 17 / 32 |
| 700 | 1 | 4000 | 1992 | 4000 | 2064 | 86 / 100 | 0.52 | 81 | 75 / 100 |
| 750 | 1 | 3980 | 3930 | 3960 | 318 | 137 / 138 | 0.00 | 90 | 99 / 100 |
| 800 | 1 | 4000 | 3381 | 3020 | 505 | 142 / 145 | 0.00 | 121 | 91 / 100 |
| 850 | 1 | 4000 | 595 | 360 | 1425 | 134 / 145 | 0.00 | 149 | 85 / 96 |
| 900 | 1 | 3980 | 287 | 0 | 1277 | 123 / 144 | 0.00 | 148 | 54 / 77 |
| 600-850 | 0 | 2740-4000 | 200-300 | 0-180 | 250-360 | 5-11 / 23 | 1.00 | 18-35 | 13-24 / 24 |

- **What sits in the window: only `WindowAck`s.** Over the run the receiver sent 2 706 acks (209 kB) on leg 0 and
  2 378 (738 kB) on leg 1, plus one `Pong` per leg. There were no `RepairRequest`s (`[REQS] on=0`), no path reports
  and no other control datagrams. QUIC ACK-only packets are not counted in flight. The large leg-1 packets (600 B to
  1 200 B) are queued acks that quinn coalesces once the window opens.
- **Cadence: one ack per data datagram.** `window_ack_emission` always emits. It advertises (attaches SACK ranges)
  when `cumulative_advanced || gap_report_due`. The 2 ms `GAP_ACK_MIN_INTERVAL` gates only the second term.
  Advertise causes (`ret.py`: an ack whose `next_expected` exceeds every earlier one counts as "cum"):
  - Leg 1 carries 80-200 SACK-bearing acks per 50 ms, nearly all "cum".
  - Leg 0 carries 0-10 per 50 ms, all "gapdue".
  - The leg whose arrivals advance the frontier is the late one: leg-1 symbols fill the frontier, so the slow leg
    carries almost all SACK information. Leg 0, the fast leg, sends 4 000 acks/s with no ranges.
- **Report size.** Advertising acks average 460-990 B on leg 1 (the cross-leg skew of up to 100 ms leaves many
  received runs above the frontier). The size cap is 72 + 64·16 = 1 096 B
  (`SACK_DATAGRAM_BUDGET` = 1 155 B), which is 1 200 B on the wire.
- **Offered load vs window.** Leg 1 offers 0.3-3.9 MB/s. At lane RTT 55-150 ms that needs 30-400 kB in flight. The
  receiver's window on leg 1 starts at 14 kB, is held near 2·W_init while app-limited, and grows only once
  window-limited: 49 kB at 500 ms, 145 kB at 800 ms. Leg 0 (0.3 MB/s, R 18-35 ms, about 8 kB in flight) fits its
  23 kB window throughout.
- **Where the excess waits.** The return delay of advertising acks, FIFO-matched per (leg, `next_expected`), is
  26 ms with an idle lane, 63 ms mean (max 111) at 500 ms, and 96 ms at 550 ms.
  - Every advertising ack generated up to about 750 ms arrived. Later ones fall outside the seam's logging window,
    so nothing is shown beyond that.
  - No eviction was seen. There is no server control-lane eviction gauge in these logs, and the backlog (about
    150 kB) is far below quinn's 1 MiB datagram send buffer.
  - So the offered-minus-sent bytes queue in quinn's datagram send buffer.
  - After the data stops (900-1 050 ms), leg 1 drains 1.3-3.5 MB/s with no new acks, a backlog of about 150 kB.
  - The earlier `setdefault` matching (iw10-blockers §1) over-read the maxima at a stalled frontier (178/229 ms).
    The FIFO-matched figures replace them.
- **Lane RTT = the data sender's forward queue.** The receiver's smoothed RTT on leg 1 runs from 52 ms to 149 ms.
  That equals 50 ms of propagation plus the client-to-server backlog, which reaches 99.9 ms: the sim's 500 kB
  drop-tail at 40 Mbit/s. The receiver's QUIC ACKs ride the same FIFO as the data. The data sender's own RTT on leg 1
  reads the same (`cli rtt` 62-148 ms).
- **Positive control (I200; `lane-i200-k2000d3.txt`).** With a 200-packet receiver window, leg 1 runs app-limited
  1.00 throughout, with 21-175 kB in flight and lane RTT 53-74 ms. So the lane needs about 150 kB here; IW10 gives it
  24 kB at start. k = 2000 passes. The k = 2500 cell misses by 0.27 ms on the path-1 time threshold, the same knife
  edge iw10-blockers §1 found, and k = 3000 trips only the single-k witness at line 163.

### Why the fast leg is silent during the failure (I k = 2000: lost resend at 617 ms, next flight at 677 ms)

- Between 599 and 680 ms the sender dequeued 11 fresh batches from leg 0 and 45 from leg 1. Of the leg-1 batches,
  42 were stale (`ev=batch`).
- Leg 0's fresh batches all arrive by about 606 ms. After that leg 0 sends no SACK-bearing ack:
  - the frontier is stalled on k, so leg-0 acks advertise only through the shared 2 ms limiter;
  - leg-1 arrivals win that limiter.
- Leg-1 reports return 47-97 ms late. They are older than the leg-0 snapshot already folded (`V*`), so each one is
  rejected as stale.

## 2. quinn-proto 0.11.14 (step 2)

| arm | k | per-flight bounds (line 124) | gaps vs bounds (ms) |
|---|---|---|---|
| I | 2000 | **fail** | flight 2 (resend, leg 0): 60.0 vs 36.8 |
| I | 2500 | **fail** | flight 1 (resend, leg 0): 77.0 vs 44.5 |
| I | 3000 | **fail** | flight 1 (resend, leg 0): 53.0 vs 38.0 |
| Q14 | 2000 | hold | 26/36.2, 89/116.7, 116/125.9 (pt_resend 1) |
| Q14 | 2500 | hold | 127/136.2, 43/52.4, 44/52.1 |
| Q14 | 3000 | hold | 171/222.7, 17/31.2, 46/55.0 |

The Q14 rc=101 at k = 2500/3000 is the line-163 `pt > 0` witness, which a single-k run cannot sum (the full test sums
pt = 1 + 0 + 0).

**It passes, but the lane is not healthier.** Q14 k = 2500 (`lane-q14-k2500d3.txt`, `ret-other.txt`):
- Leg 1 runs app-limited 0.00 from 500 to 900 ms, with 89-132 kB in flight against a 91-134 kB window.
- Lane RTT is 57-147 ms, and the c>s backlog is 82-98 ms.
- Return delay is 58-59 ms at 550-600 ms. At Q14 k = 3000 it is 170-195 ms at 650-750 ms.

So the pass does not come from a faster lane. It comes from where the sample lands:

- **Q14 k = 2500:** after the lost resend (691 ms), only leg 1 reports, and its 27 batches are all fresh (no leg-0
  report is newer). The judge's leg-0 threshold reads 42.1 ms, inflated by a 24 ms forward queue on leg 0. So a
  43 ms gap passes a 52.4 ms bound.
- **Q14 k = 3000:** leg 0 does win the limiter (29 fresh leg-0 batches in 786-850 ms).
- **I k = 2000:** leg 0's threshold reads 26.8 ms, and leg 0 stops reporting.

The bump moves the timing. It is not the mechanism, and the hypothesis that ACKs ride behind leg-1 data is not
needed. The lane RTT is the forward queue on both versions, and the receiver's own `rtt` gauge already contains it.
The brief's conditional ("if they pass there, R_i must include the forward side's ACK delay") does not follow: R_i
must be the lane's measured RTT on both, and that measurand includes whatever ACK delay there is.

## 3. Provenance (step 3)

| item | value | provenance | ledger |
|---|---|---|---|
| `GAP_ACK_MIN_INTERVAL` | 2 ms, one timer shared by every leg | none. Introduced in cb66b934 (P10b, 2026-07-04) as "2ms rate limit", with no derivation. Paper §7.1 states it; §11.2 lists it as "none yet". | C08 UNDERIVED, PINNED(c2, c8) |
| `MAX_NACK_GAPS` | 20 gap runs acted on per report | none. Present since the first NACK code (628fdb1c, 2026-03-14) as "Maximum number of gap ranges in a WindowNack message". Not in the paper. | C02 UNDERIVED ("20 none (a report-size choice)") |
| `MAX_SACK_RANGES` | 64 | derived: (1 200 − 45 − 72)/16 (`SACK_DATAGRAM_BUDGET`, RFC 9000 §14 minimum datagram) | C02 clamp note (binds at c8) |
| one `WindowAck` per data datagram | per-message ack | ADR-0005 (2026-03, "Per-batch ACK (frequent, lightweight)", for echo RTT), carried by ack-merge (bb8ab286 / bdab7deb, 2026-08: one control datagram per data message instead of two). A design choice; no rate derivation. | no row |
| leg selection | the ack goes back on the leg the triggering datagram arrived on (`send_control_datagram(.., path_id, ..)` in the receiver's data arm). SACK ranges ride only acks that advance the frontier or win the shared 2 ms limiter. | implicit in ADR-0005 / ack-merge. Paper §7.1 states it only as the cause of stale reports ("Why it is needed"). | no row |
| 36.8 ms bound (sim_resend_rules) | `max(thr, first_report) + SLACK`, SLACK = 10 ms | the test header: SLACK "covers the receiver's gap-report cadence while data flows (2 ms) and the 1 ms sim step". So it assumes that a fresh, judgeable report arrives within about 7 ms of the return one-way delay after ripeness, on some leg: a 2 ms cadence and an unqueued lane. 36.8 = thr 26.8 ms (leg 0) + 10. | test assumption |

### Ledger finding (proposed text; ledger not edited)

Amend **C01** (per-path time threshold, already DISHONEST-INPUT), row 5 "measured in regime?", with this evidence
line:

> rec-resend-same-rules sim (2026-12-22, feedback-law; legs 40 Mbit at 5 and 25 ms one-way, 500 kB drop-tail): at
> IW10 the data sender's own Startup queue fills the 25 ms leg's 100 ms buffer. The leg-1 threshold then reads
> 122.9 ms on a 52 ms propagation RTT (cc-iw10-v4, k = 2000, original flight; max `ev=judge thr_us`). It reads
> 212.7 ms with quinn-proto 0.11.14 (k = 3000, original flight; `thr_us=212698`). Leg 0's threshold reads 42.1 ms on a 10 ms RTT (Q14
> k = 2500). The inflated threshold is what lets the 119 ms and 171 ms original-flight gaps pass their bounds, and
> it hides the feedback-lane delay from the test. Same defect class as the c8 dwell: the measurand includes a
> standing queue (here on the wire, not in quinn's send buffer).

Add a note to **C08**:

> The 2 ms limiter does not bound the feedback stream. It gates only the stalled-frontier advertise. The stream is
> one `WindowAck` per data datagram (about 4 000/s per leg at 40 Mbit). Every ack that advances the frontier carries
> the full SACK list (460-990 B average on the slow leg). The shared timer also hands the stalled-frontier reports to
> whichever leg's arrival comes first; under skew that is the slow leg, whose reports are then rejected as stale
> (feedback-law §1).

## 4. The law (step 4)

**Sentence.** Every live leg sends one full report (cumulative point, SACK list, counters, echo) per one-eighth of
that leg's own round trip, whenever the receiver's state has changed since that leg's last report. The leg the data
arrived on does not matter.

```text
   leg i sends a report at  t = max( t_change , t_last,i + R_i / n )     if the received set changed after t_last,i
   n = 1 / (kTimeThreshold − 1) = 8
```

t_change is the first data arrival, on any leg, after leg i's last report. So a report goes out at once if the gate
is open, and at the gate's opening if not. The second case is the trailing edge: an arrival held by the gate is
always reported, at most R_i/n later, with no further arrivals needed. Hence, on each leg:

```text
   f_i  =  min( a , n / R_i )          feedback bytes in flight on leg i  ≤  (n + 1) · s_max
```

| symbol | meaning | provenance |
|---|---|---|
| R_i | smoothed RTT of the receiver's own connection on leg i (`PathView::rtt`, quinn `rtt.get()`, net of quinn's ack-delay correction) | measured. It is the clock the lane's window is released on, so it is the honest R for the inequality. It contains the data sender's forward queue (§1: 52 → 149 ms on leg 1). Before the first sample: the handshake RTT, which quinn always has before data flows. |
| n | reports per lane round trip, 8 | cited: RFC 9002 §6.1.2 kTimeThreshold = 9/8, the judge's own constant (`mp_time_threshold_split`). Sampling every R/8 delays the judge by at most the margin its threshold already grants (argument below). **A new use of a cited constant**, not a new constant; the owner should confirm the reading. |
| s_max | 1 200 B on the wire (1 155 B datagram budget + 45 B QUIC overhead) | derived (`SACK_DATAGRAM_BUDGET`, RFC 9000 §14) |
| a | data-datagram arrival rate at the receiver, all legs | measured (it is the trigger, not a parameter) |
| t_last,i | time of leg i's last report | state, per leg |
| W_init | 12 000 B | cited (RFC 6928, paper `bbr_rs` table) |

**The checkable inequality.**
- Within any span of R_i the gate admits at most n + 1 reports, so (n + 1)·s_max = 9 × 1 200 = 10 800 B ≤ W_init
  = 12 000 B.
- It holds from the first packet, on every leg, at every R_i.
- The remaining 1 200 B cover the `Pong`s and bundled ACK frames. The held window (about 2·W_init while
  app-limited) doubles the room.

**Domain.** One-way transfer, ρ = 1, `[REQS] on=0` (the measured regime). The inequality assumes the reports are
the window's only load.
- **`RepairRequest`s** (the receiver's request law, Section 7.6) ride the same lane "at the gap-report cadence". If
  they are sent as separate datagrams they double the bound, and the inequality fails (2·10.8 kB > 12 kB). They
  must ride inside the report, or their bytes must count against the same (n + 1)·s_max budget. That is open.
- **Reverse data on the same connection** (a bidirectional tunnel): the window is then not app-limited and grows
  with that data. But reports queue behind it in quinn's buffer, and that delay is not bounded here. That is open.
- The stop rule carries a ρ < 1 row so the first case is at least seen.

**n: two bounds, and they agree.**
- *From the window:* (n + 1)·s_max ≤ W_init gives n ≤ 9. So n = 10 (W_init/s_max) is **not** an alternative: it
  allows 13.2 kB.
- *From the judge:* a hole on path p ripens at 9/8·S_p, where S_p is the sender's app-echo SRTT for path p. Reports
  form a pipeline. A report arriving at the sender after ripening still names the hole, because it is never filled
  while lost. So the judge waits at most one inter-arrival of reports after ripening: R_j/n + 1 ms (sim step) on
  the fastest reporting leg j. Since every leg reports on any arrival, j is the leg with the smallest R.
  - The added wait stays within the RFC's 1/8 margin iff min_j R_j ≤ S_p for every path p.
  - The lane RTT and the echo RTT measure the same loop from either end (§1: server ≈ client RTT on both legs), and
    the echo clock also contains the sender's dwell. So S_p ≥ R_p ≥ min_j R_j, and the argument holds.
  - **It breaks if a lane RTT reads above the echo RTT of a faster path with no lane of its own.** Every path has a
    lane, so that would need the lane's RTT to carry delay the data loop lacks, such as uncorrected ACK delay or a
    lane queued behind reverse data (the open domain case). Then the margin is exceeded by
    (min_j R_j − S_p)/n.
- **Flag:** the RFC states the 1/8 margin for reordering, not for sampling. n = 8 rests on reading it as the
  judge's tolerated detection slack. If the owner rejects that reading, the window still bounds n ≤ 9 and there is
  no other cited value; n would then be a new constant.

**Pacer.** The offered rate is at most (n + 1)·s_max/R_i. quinn paces at about 1.25·W/R_i with W ≥ W_init, so the
pacer never binds before the window does.

**Shape check.**
- Units: f_i in 1/s; the bound in bytes.
- Monotonicity: f_i is non-increasing in R_i, and the in-flight bound is constant in R_i. That is the point: the
  lane no longer grows with the forward queue it rides behind.
- **N = 1:** one leg, f = min(a, 8/R).
  - At R = 2 ms: at most 4 000 reports/s. Today: one ack per datagram, SACKs on every frontier advance, and a 2 ms
    gap report while stalled.
  - At R = 100 ms: 80 reports/s.
  - Absolute, a stalled hole with steady arrivals: reported every R/8 (today every 2 ms).
  - Absolute, a short burst of k datagrams at t = 0 on an idle leg: the first arrival reports at once. The rest
    report at R/8 (the trailing edge). Every datagram is covered by t ≤ R/8 + burst length, with no tail sweep
    needed.
- **N = 2:** each leg runs its own clock on the shared received set, so every live leg reports what any leg
  delivered. The fast leg can no longer go silent because the slow leg won a timer or advanced the frontier (§1).
  The cost is a duplicated report stream: Σ_i (n + 1)·s_max/R_i bytes/s, each leg inside its own window.
- δ, ρ, hint: not read. No branch, and no path-count branch: N enters only as "each leg has a clock".
- What it removes: `GAP_ACK_MIN_INTERVAL` (C08, unprovenanced), the merge-only/advertise split, the arrival-leg rule
  and the shared timer. Every report is a full report.

**Clamp and gauge.** The gate is a clamp on the arrival-driven stream: f_i = min(a, n/R_i).
- **Bind-fraction gauge:** per leg, the share of state changes whose report waited for the gate,
  `held_i / changes_i`, on `[DIAG]` beside R_i.
- It binds on essentially every loaded row. At 40 Mbit there are 8 000 arrivals/s against 8/R ≈ 50-450 reports/s
  per leg, a bind of about 0.95-0.99. It does not bind only where fewer than 8 datagrams arrive per lane round trip
  (idle, keepalive, trickle).
- **So the identity rows are only those**, and the law is a deliberate behaviour change everywhere else.
- A clamp that always binds makes its law a constant. Here the bound value is n/R_i, whose shape in R is the law's
  content. The gauge pair to read is (bind, R_i): R_i, not the bind, must be what moves f_i across rows.

**What the law changes downstream (predictions, all to be checked).**
- The sender's echo RTT samples fall from one per datagram to about 8 per R per leg. A report sent at an arrival
  echoes that arrival with no hold. A trailing-edge report echoes its latest arrival and holds it up to R_i/8. That
  sample over-reads, so it must carry its hold time (as QUIC's ack_delay does) or not be used as an RTT sample.
  This is a required part of the law's implementation, not a tuning choice.
- The store's SACK release (ADR-0060) lags by up to R_i/8 on the fastest leg. The store holds about 1/8 of a loop's
  worth more. Prediction: goodput SAME within the rail on every preset, and in-order delay up by at most
  min_j R_j/8.
- Lane bytes fall by one to two orders of magnitude at 40 Mbit; receiver CPU per bit falls.
- Detection: worst case thr + min_j R_j/8 + 1 ms after a flight while arrivals continue on any leg. Today it is
  thr + 2 ms, but only if the winning leg's lane is unqueued.
- `HOLE_NACK_REFRESH` and the tail sweep are untouched. They cover a hole with no arrivals at all (the k = 3000
  cell's 742-760 ms gap, where the sender emitted nothing).

**What it does not settle.**
- `MAX_NACK_GAPS` = 20 stays UNDERIVED (C02). With every report now full, the 20-run horizon decides which holes
  each report names.
- The inflated time threshold (C01) is unchanged. It still loosens the test's bound on queued legs.

### Paper draft (for §7.1, replacing "at most once per `GAP_ACK_MIN_INTERVAL` = 2 ms")

> **The feedback lane.** The receiver's reports travel as QUIC DATAGRAMs on its own connection of each leg, so its
> own window governs them. That window starts at W_init and, while the lane is app-limited, stays near 2·W_init.
> The lane's round trip R_i is the receiver's own RTT on that leg. Its QUIC ACKs return through the data sender's
> forward queue, so R_i includes that queue (sim: 52 → 149 ms on a 25 ms one-way leg under the data sender's
> Startup).
>
> The sentence: every live leg sends one full report per one-eighth of its own round trip, whenever the received
> set has changed since that leg's last report.
>
> ```text
>    leg i reports at  t = max( t_change , t_last,i + R_i / n ) ,       n = 1/(kTimeThreshold − 1) = 8
>    feedback in flight on leg i  ≤  (n + 1) · s_max  =  10 800 B  ≤  W_init
> ```
>
> The feedback in flight is bounded on any leg at any R_i, so the lane fits the window it starts with. A
> per-datagram ack stream does not fit, because its in-flight grows with the forward rate times R_i. On the
> rec-resend sim row it needed about 150 kB on the slow leg, and the excess waited up to 110 ms in quinn's datagram
> buffer, where the snapshot order rejected it as stale.
>
> n is the judge's own margin. A hole ripens at 9/8 of its path's SRTT, and reports from the fastest leg reach the
> sender every min_j R_j/8, so detection waits at most that margin again (min_j R_j ≤ S_p, since the echo clock
> contains the lane loop). The window caps n at W_init/s_max − 1 = 9. s_max = 1 200 B is the SACK datagram's wire
> budget (RFC 9000 §14).
>
> Every leg reports whatever any leg delivered, so no leg goes silent because of where the data arrived. A report
> sent at the gate's opening rather than at an arrival carries its hold time, and is not read as an RTT sample
> without it. The law reads no dial and no hint. Its gauges are the per-leg bind fraction and R_i.

§11.2: retire the `GAP_ACK_MIN_INTERVAL` row (replaced by n/R_i). §11.3: none new.

## 5. Stop rule for the sim screen (step 5; written before any run, no run made)

**Seam.** A never-merge branch off cc-iw10-v4. The law is behind a test-only env seam (`RWM_TEST_FBL=1`), so the
screen compares the law against IW10 without it on the same binary and seed. The seam is a test device; the law
ships always on, with no switch.

**Red test (registered).** sim_resend_rules auto, at the shipped seed 42, test unchanged (SLACK 10 ms), all six
cells (k = 2000/2500/3000 × drops 2/3) in one run.
- *Pass:* every per-flight bound at line 124 holds, and the summed packet-threshold witness is > 0.
- *Registered worst case per lost resend:* next flight ≤ thr + min_j R_j/8 + 1 ms, with R read from the receiver's
  lane RTT in the I logs at the resend:

| cell (I) | lost resend | thr | min_j R_j at the time | predicted gap ≤ | bound |
|---|---|---|---|---|---|
| k = 2000 | 617 ms, leg 0 | 26.8 ms | 17-32 ms (leg 0, 630-660 ms) | 31.8 ms | 36.8 ms |
| k = 2500 | 629 ms, leg 0 | 34.5 ms | 27-35 ms (leg 0) | 39.9 ms | 44.5 ms |
| k = 3000 | 711 ms, leg 0 | 28.0 ms | 17-19 ms (leg 0) | 31.4 ms | 38.0 ms |

- The k = 3000 row requires arrivals on some leg until ripening (about 739 ms). In I, leg-1 arrivals run to about
  741 ms and the sender emits nothing from 700 to 760 ms. If the law moves that stall earlier, the cell falls to
  the refresh timer, and that is a finding, not a SLACK change.
- **A miss of a registered row is reported as a miss. SLACK is not changed after the run.**

**Fresh seeds.** Seeds 101-106, k = 2000, drops 3:
- *Control first:* run IW10 without the law. Only the seeds where IW10 alone fails count.
- *Pass:* with the law, at least all-but-one of the counted seeds hold every bound. If fewer than 3 seeds are red
  without the law, add seeds 107+ until 3 are red. Do not judge on seeds that were never red.

**Its gauges must act (execution witnesses).**
- Per-leg report rate within ±20 % of 8/R_i wherever bind > 0.5.
- Leg-0 reports in every 50 ms bin while any leg delivers data. Today leg 0 sends no SACK-bearing ack in
  600-850 ms.
- The receiver's leg-1 controller reads app-limited ≥ 0.9 in 450-900 ms. Today: 0.00-0.52.
- FIFO-matched return delay p95 ≤ one-way + 10 ms on both legs. Today leg 1 reads up to 96 ms mean.
- Trailing-edge reports > 0 (the trailing edge executes), and every trailing-edge report carries its hold time.

Fail any of these and the law is not executing as derived: stop and diagnose, do not tune.

**Identity where it must not change.**
- `test_continuum_one_law_across_the_dial` and the visualizer gates are untouched (no model change).
- Golden fingerprints: not touched. This is an engine law; a model re-capture follows only if the model adopts it.
- sim_preset_identity: the one-hint-string invariant holds.
- The release binary changes (a deliberate law change: `binid: expected-change`).

**Off-Bulk rows (registered predictions; n = 6 per arm, fresh seeds).**

| row | prediction | broken rail |
|---|---|---|
| sim_resend_rules Realtime cell | same or faster detection | — |
| sim_truth low-loss law cell (Auto) | goodput SAME, duplicates ≤ IW10 + 10 % | goodput < 0.95× |
| sim_s06_nack (Realtime, paced) | repair latency ≤ IW10 + min R/8 | delay > 1.25× |
| two-leg 5/25 ms row, Auto and Realtime, 1 % loss | U(δ) SAME or WINS; leg-0 detection p50 ≤ IW10 | goodput < 0.95× or delay > 1.25× |
| one-leg 2 ms and 50 ms rows (N = 1, Auto) | goodput SAME; reports/s ≤ 9/R | as above |
| short-burst row (N = 1, 20 datagrams, then idle) | every datagram SACKed by R/8 + burst; 0 tail-sweep resends of delivered seqs | any delivered seq resent |
| ρ < 1 row with the request law on (`[REQS] on=1`) | report + request bytes in flight ≤ W_init (gauge); otherwise the open domain case is confirmed | in flight > W_init |
| Bulk row (control only, not the guard) | goodput SAME (store lag ≤ R/8) | goodput < 0.95× |

**Stop rule.**
1. A registered red-test row is missed, or the fresh-seed criterion fails. Stop: the law does not fix the defect
   as derived.
2. Any execution gauge misses its band. Stop: the mechanism is not what executes.
3. Any off-Bulk row breaks a rail. This is a TRADE for the owner, not a tuning step. Report it with the gauge that
   explains it, and do not change n.
4. All hold. Then the screen recommends VM time: one session, one change (this law on IW10), scored per CLAUDE.md
   with off-Bulk stages and their execution witnesses.

**No screen was run this round.** The design has open owner questions (the n = 8 reading, and the domain with
`RepairRequest`s), and the advisor advised against screening before the brief's premises are corrected.

## Open

- **Owner:** accept n = 8, which reads the judge's 1/8 margin as its tolerated detection slack. The window alone
  caps n at 9. If the reading is rejected, n is a new constant.
- **Design:** the domain beyond one-way ρ = 1 is open: `RepairRequest`s on the lane, and reverse data on the same
  connection.
- **Owner:** the law changes the ack clock on every row (no identity rows). Is that acceptable as the fix for an
  IW10 regression, or should IW10 wait for it as its own change? One change per VM session means the law is tested
  against main+IW10 alone.
- C01's inflated threshold hides lane delay from the test (ledger text above). The test's SLACK is a constant that
  the law makes derivable: min_j R_j/8 + 1 ms (the reports form a pipeline, so the return one-way delay does not add).
- Not measured: M (main, IW200) with this instrumentation. The blockers report gives its leg-1 return delay as
  26 ms. I200 is the equivalent control.

## Cleanup

Containers dc-fbli and dc-fblq, volumes dctarget-fbli and dctarget-fblq, worktree evidence\wt-fbl, and local branches
scratch-fbl-iw and scratch-fbl-q14 are removed. Data and diffs are kept under `evidence\release\feedback-law\`. Nothing was
pushed.
