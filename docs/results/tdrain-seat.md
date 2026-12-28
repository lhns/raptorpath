# The 100+50 second seat under the TUN-drain fix: what the existing data says (host only), 2026-12-26

Input: `tdrain-vm.md`, rows `tdrain-vm1/` (Auto, Bulk) and `tdrain-vm2/` (Realtime), 210 rows, A = main fdc8755d,
B = `fix-tun-blocking-drain` 0eedeab2.
Tools (new, `evidence\tdseat\`): `mine.py` writes per-row values to `rows.json` and per-cell means; `episodes.py` reads the
loss structure from iperf's 1 s intervals. Cell means below are over all rows (Auto H n = 20, Bulk H n = 12 per arm).

## Answer in brief

1. **Q1, where the drops are.**
   - Still the client `rpath0` TX ring, the same counter. Inner retransmits equal it (Auto H B 2438 vs 2442 per row;
     server ring 0).
   - The reader thread is not busy: `tun-read` uses 9.8 % of a core at Auto H and 8.5 % at Bulk H, and at most 16.5 %
     in any 1 s sample of any row. That is about 9 µs per packet, so the thread can take about 100 packets/ms, the same order as
     main's measured 72-339.
   - A full reader channel cannot cause the drops (arithmetic below). The P4 "chan_full = 0" of `tdrain-vm.md` covered
     only the last 100 ms of each row.
   - What is left is either bursts faster than any reader (more than 500 packets arriving within a few ms) or
     ms-scale stalls of the thread. The scorer's "single thread saturated by competition" form is refuted at the 1 s
     scale. The ms scale is not in the copied data.
2. **Q2, where the extra delay is.**
   - The content stream's extra delay (Auto H +61 ms) equals the inner flow's round-trip rise (+62 ms), so it sits in
     the forward direction.
   - The reader channel holds less than 1 ms of it at p50.
   - It sits downstream: stage, wire, in-order hold or inject. The copied files cannot separate these.
   - The signature is the known one, "removing a brake moves the backlog to the next seat": a weaker loss signal at
     the ring, a doubled window, a longer queue downstream, and no other drop point.
3. **Q3, with a rate set.** The existing data cannot answer this. The ring-raise rows with a rate (ring-vm1, ring-rl)
   predict yes at Auto (drops 0, delay x1.000) and a U win at Bulk with the delay in the entrance. But they removed
   the drops with a 4096 ring; the fix keeps 500.

**Next, one form:** run `reg-tdrain-seat.md`, one VM1 session, about 5 h in two chained parts, scripts ready, not
launched. It uses the same two binaries and a rig-only instrument (ring sampler, per-thread schedstat, seat trace of
the content stream).

## Q1 evidence

| cell (per row means) | A drops | B drops | inner rtx A / B | loss-seconds/row A / B | rtx per loss-second A / B | cwnd before loss (pkts) A / B | tun-read % core (mean / largest 1 s sample, row average) | B max flight (pkts) |
|---|---|---|---|---|---|---|---|---|
| Auto H | 1709 | 2442 | 1691 / 2438 | 14.8 / 9.8 | 115 / 258 | 861 / 1957 | 9.8 / 12.8 | 3202 |
| Bulk H | 798 | 1566 | 790 / 1561 | 15.9 / 12.2 | 50 / 128 | 545 / 1242 | 8.5 / 12.2 | 2660 |
| Auto S | 121 | 0 | 140 / 24 | n/a | 9 / 2 | 583 / 568 | 4.0 / 6.1 | 1012 |
| Bulk S | 1052 | 0 | 1029 / 30 | n/a | 73 / 2 | 662 / 805 | 4.3 / 6.1 | 1385 |

- **Same counter, same loss.**
  - `drops.txt` is the client `rpath0` TX dropped: the tun driver's 500-slot ring, behind an fq_codel qdisc that never
    holds a packet (`ring-rl.md`).
  - Inner retransmits equal it within 0.3 %, so the ring is still the inner flow's only loss point. The entrance drops
    nothing here, since rtx - drops is about 0.
- **The drop count is not comparable across arms as a rate.**
  - B has fewer loss events (loss-seconds per row 14.8 -> 9.8 at Auto H, 15.9 -> 12.2 at Bulk H).
  - Each event drops 2.2-2.6x more, tracking the window: cwnd at the loss x2.27 and x2.28.
  - So the inner flow now loses less often, at twice the window, and each overflow is deeper. That fits overflows whose
    size scales with the sender's burst.
- **The reader thread is not saturated.**
  - `tun-read` uses 9.8 % / 8.5 % of a core on average on average. Its largest 1 s sample averages 12.8 % / 12.2 % over the rows and
    reaches 15.8 % / 16.5 % in the worst row, at about 10 800 packets/s.
  - The busiest worker uses 21 % / 14 %. The whole client process uses about 1.5 cores of 10.
  - CPU pressure (PSI "some", system-wide, per row) rises 5.1 -> 9.4 s at Auto H and 3.3 -> 5.0 s at Bulk H. That is
    3-6 % of the row: real but small.
  - The per-row correlation of drops with PSI is weak (0.43 Auto H B, 0.28 Bulk H B).
- **The reader channel cannot be the drop cause (arithmetic, no gauge needed).**
  - A ring drop with the reader blocked in `blocking_send` needs the 4096-slot channel full plus 500 in the ring. That
    is at least 4596 un-acked packets of the inner flow ahead of the engine.
  - B's largest inner window in any row is 3202 packets at Auto H and 2660 at Bulk H (iperf `max_snd_cwnd` / 1134 B
    MSS). The content stream adds well under 200.
  - The channel sojourn agrees: `[INTAKE]` cumulative p50/p95/p99 is 0.78 / 12.9 / 24.6 ms at Auto H B and
    0.18 / 3.6 / 8.1 ms at Bulk H B.
  - Correction for `tdrain-vm.md` P4: `score.py` read `chan_full` from the last `[INTAKE]` line, which is the last
    100 ms window. `intake_gauge.rs` prints per-window deltas, and the denominators of a full main log vary (1, 4, 15,
    59, 60). So "P4 holds" was not measured. The conclusion stands on the arithmetic above.
- **What the data cannot show.** Bursts against stalls is a ms-scale question. The rig samples CPU at 1 Hz, and the
  tdrain rows carry no ring sampler.
  - Main's counterfactual (`release-burst-seat.md`): a reader at its own p99 rate would have peaked at 259 (Auto H) and
    224 (Bulk H) packets.
  - Scaled by the doubled window (x2.1-2.3) that is about 540-600 and 470-520, around the 500-slot ring. So bursts
    over the ring are plausible at Auto H and marginal at Bulk H.
  - Main also showed single-ms arrivals of up to 359 packets (GSO segments enqueued at once).
  - The registration's ring sampler and schedstat decide it, by a rule with no constant:
    - did the reader read in every ms before the episodes;
    - if not, was its run-queue wait per drop second at least the ring's fill time at the measured arrival rate.

## Q2 evidence

| cell (means) | content d_mean A -> B (ms) | inner RTT p50 A -> B (ms) | reader channel sojourn p50 / p95 / p99, A -> B (ms) | server data released by the frontier (share) A -> B |
|---|---|---|---|---|
| Auto H | 43.8 -> 104.6 (+60.8) | 84.0 -> 145.6 (+61.6) | 0.94/4.2/8.1 -> 0.78/12.9/24.6 | 25 % -> 46 % |
| Bulk H | 39.7 -> 57.4 (+17.7) | 82.6 -> 105.8 (+23.2) | 0.61/2.1/4.7 -> 0.18/3.6/8.1 | 20 % -> 27 % |
| Auto S | 158.7 -> 156.3 | 207 -> 200 | 0.70/46/83 -> 0.44/46/81 | 30 % -> 30 % |
| Bulk S | 168.7 -> 167.1 | 236 -> 260 | 1.1/53/95 -> 13.4/107/176 | 24 % -> 19 % |

- **Forward direction.**
  - The content stream runs client -> server, the download's direction. Its one-way rise equals the inner flow's
    round-trip rise, within 1 ms at Auto H.
  - So the ACK direction adds about nothing, and the extra queue is on the forward path.
- **Not the ring, reader or channel.**
  - The channel's p50 fell. Its p95/p99 rose by 9-16 ms, but that is the tail of a few packets, not the +61 ms mean.
  - The ring's own sojourn has no gauge. With a prompt reader it is at most 500 packets, about 50 ms at 10 packets/ms,
    and only while full. Main's seat map put ring + reader at 0.7-1.2 ms.
- **Downstream seats (not separated here).** Stage, packer/hand-off, wire (quinn and netem), in-order hold and inject
  remain.
  - One partial pointer: the server releases 46 % of the data packets by the frontier in B against 25 % in A
    (`[CTLD]` `flow_frontier` / (early + frontier), Auto H). More data waits in the in-order hold.
  - Whether the content flow's own packets wait there is not in the data.
  - Analogue only, not a measurement of this change: the ring-raise seat map (`direction.md`, 100+50 Auto, no rate,
    the same intervention by size) put its +148 ms rise in wire +83, hold +48 and inject +12.
- **Is it the known brake-to-next-seat move? Yes, in its signature.**
  - The reader's stalls were the inner flow's brake.
  - Without them, the window doubles, the queue it adds forms downstream, and the ring stays the drop point because
    no downstream seat drops: the entrance has no rate.
  - The magnitudes match ring 4096 without a rate in ring-vm1 (H none Auto: g 1.225, d 2.70; here g 1.23, d 2.38).
  - At the S links the reader channel already holds tens of ms in both arms, and the fix leaves delay unchanged there.
    At Bulk S, B's channel sojourn rises (p50 1 -> 13 ms) while the content delay stays flat.

## Q3

- **The existing data has no rate rows for this change.**
- **The anchors for the registered prediction** are the same intervention by ring size, with the rate set by the same
  rule:
  - ring-vm1, H with rate: Auto g 1.067, d 1.000, B drops 0 (DOMINATES); Bulk g 1.725, d 1.373, B drops 0 (WINS, the
    delay in the entrance).
  - ring-rl: Auto ping 73 -> 74 ms, Bulk 80 -> 106 ms with the entrance sojourn 4 -> 42 ms.
- **The open point** is whether a 500-slot ring under a rate-bounded window still sees bursts above 500.
- **Expected:** main's peaks at about the same window were 224-259, so B drops about 0 and Q3 = yes at both cells.

## The seat, as far as the data goes

- **Drops:** the client TUN ring (500). The reader is no longer saturated, the channel is excluded, and the ms
  mechanism (burst over the ring, or thread not run) is undecided.
- **Delay:** forward path, downstream of the reader channel. It is the backlog the no-rate configuration lets the
  doubled window build. Which downstream seat is open.

## What comes next (one form)

- **Run `reg-tdrain-seat.md`** (draft, for the coordinator to freeze). VM1, A/B = the tdrain binaries (sha256 checked).
- **Cells:** Auto H with `--rate-limit 85.7` (n = 21 per arm, scored for Q3; sized so the null goodput band, 0.050, is below the rail, 0.0513) and without (n = 6, seat read-out); Bulk
  H with `--rate-limit 66.9` (n = 12, scored) and without (n = 6).
- **Rates:** 0.95 x the candidate build's (B's) unlimited goodput in tdrain-vm1 (90.18 / 70.43). This is the 0.2
  README rule, which the earlier ring work applied to its own candidate.
  - A deviation from the brief: its literal 88/92 would sit at 0.98x / 1.31x of today's tunnel speed. At Bulk that is
    above 1.0, where the limiter barely binds (ring-rl's Bulk 92 row was backlogged 1 s of 95).
- **Instrument:** rig-only branch `tdseat-rig` 30bcd511, pushed to github. It holds the release-burst ring sampler
  cherry-picked unchanged, a per-thread schedstat sampler, and the content port in the existing `[SEAT]` trace. No
  engine change, so no identity run is needed: the binaries are the scored proof's.
- **Perturbation control:** tdrain-vm1's own no-rate rows.
- **Outcome to form, registered:**
  - Burst over the ring: the ring's size against the sender's burst is the seat. Its owner is the reader's drain,
    which cannot absorb a sub-ms burst, so the bound comes back to the ring's size.
  - Thread not run, with the run-queue wait rising: CPU placement of the reader.
  - Q3 yes: the fix is clean behind a set rate.
  - The delay seat from the map: wire -> the window bound; hold -> placement (`direction.md` step 5 owners).

## Files

- `reg-tdrain-seat.md`: the registration (draft).
- `evidence\tdseat\`:
  - Session scripts: `driver.sh`, `chain.sh`, `wait.sh`, `setup.sh`, `stage.sh`.
  - Rig tree: `R.tar` (sha256 `4533c2d7…ea4553`).
  - `smoke_check.py`: the smoke gate before the freeze.
  - Host read-out: `q.py`, tested on a release-burst row.
  - This analysis: `mine.py`, `episodes.py`, `rows.json`.
  - `dry/`: the analyzer dry-run, showing that `release_burst.py` runs with empty `[RBURST]` logs.
- Branch `tdseat-rig` (github): 8d176151, 806b47ce (cherry-picks of 70ee6565 and ba5916b7), 30bcd511.
