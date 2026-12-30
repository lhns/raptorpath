# Order hold H = 0 at Realtime: why the inner TCP loses 20 % at 100+50 (diagnosis, 2026-12-26)

Finding explained: `ohold-vm2.md`, Realtime H cell: inner-TCP goodput 21.27 -> 17.32 Mbit/s with the same retransmit
count, while at 20+10 goodput rose 2 % with 13.6x the retransmits. Arms: main 97c7de1b and `order-hold` 1b2b74ff,
built fresh on each VM (git archive, sha256 of the tar checked on both ends, `--release --locked`, fresh target dir):
A = 8ab60861..., B = a13e67b5... on both VM1 and VM2 (identical on the two VMs; they differ from the proof's VM2 hashes
because the build directory differs).

## The mechanism (one sentence)

With H = 0, an inner-TCP **retransmission** (sent late, so it carries a fresh TCP timestamp) is delivered before the
**original segments** of the same flow that are still on the slower path; the receiver's PAWS check (RFC 7323 §5.3,
Linux `tcp_paws_discard`, 1 ms slack) then sees those originals as older than `ts_recent` and **discards them as
duplicates**, so they become real losses; each batch of such losses starts a new recovery episode above the previous
one's `high_seq`, each episode cuts CUBIC's ssthresh to 0.7x, and the chain runs 6-12 episodes in about 1-2 s until
the window is too small to have anything in flight on the slow path (cwnd about 40 segments), followed by slow CUBIC
regrowth from the collapsed W_max.

It is not Linux's reordering handling: the sender had already adapted (`reordering` at its 300 maximum throughout),
and with timestamps off the same H = 0 binary runs **25 % faster than main**. It is not an engine cost: no engine
thread is above 14 % of a core in any arm.

## Evidence

### 1. Existing proof data (VM2 run-h, run-s; scripts in `otd/` of the evidence archive)

| (H cell, 28/28 rows) | A | B | note |
|---|---|---|---|
| goodput Mbit/s | 21.27 | 17.32 | |
| mean snd_cwnd (iperf, segments) | 514 | 265 | B is cwnd-limited at half the window |
| mean RTT ms | 90.1 | 63.3 | B's RTT is lower (no hold wait) |
| cwnd/RTT Mbit/s | 21.4 | 15.6 | = goodput: the sender is cwnd-limited, never rwnd-limited (snd_wnd >> cwnd in every row) |
| deep collapses / row (cwnd < 0.3 x its 5 s max) | 0 | 4.9 (to ~42 segments) | at S: A 0, B 0.21 |
| fraction of seconds with cwnd < 60 kB | 0 | 0.28 | |
| TCPSackRecovery / row | 17.5 | 59.8 | 3.4x the episodes for the same retransmit count |
| undone (Partial+Full) | 0.9 | 22.6 | so 37 effective cuts vs 17 |
| receiver PAWSEstab (data segments discarded) | 0 | 510 | A never has one |
| sender PAWSEstab (ACKs discarded) | 0 | 5182 | reverse-path ACKs reordered too |
| genuine retransmits (retx - DSACK segs) | 760 | 623, of which PAWS 510 | A's genuine losses are client TUN-ring drops (rpath0 TX dropped 765/row; B 87) |
| receiver ACKs sent (TcpOutSegs rp-sa) | 263 851 | 120 558 | ACK flood refuted: TCPAckCompressed x43 halves the ACKs |
| per-second rate when not collapsed | 23-35 | 35-48 | B's machine is faster when the window is intact |

Before a deep collapse B's window peaks at the same size as A's cuts (median 587 vs 602 segments), with a normal RTT
(median max 64.5 ms): the trigger is an ordinary loss at the same window as main, not an overshoot. The difference is
what one loss leads to: one 0.75x cut on A, a cascade to 0.10x on B.

"Retransmits unchanged" was a coincidence of composition: A's ~780 are TUN-ring drops at its sawtooth peaks, B's ~830
are ~200 spurious (DSACKed) plus ~510 PAWS discards plus a few ring drops.

Gauge shape (coordinator item 1c): at H the data receiver's `flow_ahead` is 16x `flow_late` (540 k vs 33 k; 72 % of
received packets pass a gap), at S 1.0x. That cost is not visible as CPU (section 3).

### 2. The cascade, 10 Hz (VM1 row p1-B0; `ss -tin` on the sender, TcpExt of both ends)

```
t= 38.95 cwnd=730  ssth=719 rec=19 retr=1/708  paws_rcv=304
t= 39.08 cwnd=572  ssth=503 rec=20 retr=20/747 paws_rcv=349
t= 39.21 cwnd=489  ssth=352 rec=21 retr=6/786  paws_rcv=378
t= 39.34 cwnd=333  ssth=246 rec=22 retr=18/843 paws_rcv=414
t= 39.48 cwnd=230  ssth=172 rec=23 retr=8/881  paws_rcv=446
t= 39.74 cwnd=120  ssth=120 rec=24             paws_rcv=471
t= 39.88 cwnd= 84  ssth= 84 rec=25 retr=3/902  paws_rcv=474
t= 40.01 cwnd= 59  ssth= 59 rec=26             paws_rcv=475
t= 40.14 cwnd= 41  ssth= 41 rec=27 retr=2/906  paws_rcv=478   (reordering=300 throughout; no RTO)
```

Nine recovery episodes in 1.2 s, ssthresh x0.7 each, and the receiver's PAWS discards rise in step with the
retransmissions; when the flight is too small to have originals on the slow path, the PAWS count stops and so does the
chain. Over all 8 VM2 B0 rows: 4.75 chains of >= 4 consecutive episodes per row (A, An, Bg: 0), and **3134 of the 3543
receiver PAWS discards (88 %) fall inside those chains**.

### 3. Diagnostic sessions (100+50 Realtime, D4 + content 600 pps, 120 s, `--diag 1`, as the proof)

Arms: A main; B0 order-hold at its named point (H = 0); Binf the same binary with `order_hold_s = inf` (config file);
Ar / B0r with `--rate-limit 70.6` (reg-ring's Realtime value at H); Bn / An = B0 / A with `net.ipv4.tcp_timestamps = 0`
in both app namespaces (the PAWS test: no timestamps, no PAWS); Bg = B with `order_hold_s = 0.02` (the links' one-way
delay gap, 40 - 20 ms). Arm order rotated every pass. Rig: `intake_rows.sh` copy with three env hooks (timestamps,
config file, 10 Hz sampler), nothing else changed (`otd/intake_rows_diag.sh`).

**VM2** (where the proof ran; 8 passes x 5 arms, 40 rows, all rc=0; VM2 was used as a second VM because the timestamps
arm on VM1 left no main-with-timestamps-off control in VM1's arm budget, and the proof's own VM is where the effect was
measured). Paired by pass, 95 % (t, 7 df):

| arm | goodput (geo) | Δln gp vs A | deep/row | PAWS rcv/row | recoveries / net cuts | content d_p50 / d_mean / d_p95 ms |
|---|---|---|---|---|---|---|
| A (H = ∞) | 21.16 | 0 | 0 | 0 | 17.9 / 17.0 | 27.9 / 39.1 / 108 |
| An (A, no TS) | 20.77 | -0.018 ± 0.089 | 0 | 0 | 17.5 / 15.0 | 27.9 / 47.9 / 86 |
| **B0 (H = 0)** | **17.07** | **-0.215 ± 0.101** | **4.1** | **443** | 51.9 / 33.1 | **23.5** / 44.7 / 175 |
| **Bn (H = 0, no TS)** | **26.47** | **+0.224 ± 0.136** | 0.2 | 0 | 45.8 / 16.0 | **23.4 / 38.3 / 43** |
| Bg (H = 20 ms) | 20.99 | -0.008 ± 0.129 | 0.6 | 11.5 | 23.1 / 14.4 | 27.1 / 65.8 / 220 |

- B0 reproduces the proof's loss (-0.215 vs the proof's -0.223).
- Turning timestamps off removes the whole loss and more (Bn +0.224), while doing nothing to main (An -0.018): the
  cost is PAWS, and only on the H = 0 machine. Bn still enters many recovery episodes (spurious, undone: 45.8 entered,
  16.0 net) but has no PAWS losses to keep a chain going.
- A 20 ms hold also removes the loss (Bg: PAWS 443 -> 11.5, deep 4.1 -> 0.6) but gives back the delay win (d_p50 27.1,
  main's 27.9).

**VM1** (72 rows, all rc=0; A, B0, Binf, Ar, B0r, Bn, 12 passes each; paired by pass, 95 % t, 11 df; `otd/an.py`,
`paired.py`, `content.py`, `cpu.py`, `extra.py` on `evidence\release\ohold-tcp-diag\vm1\`). Counters are per-row means:

| arm (n = 12) | goodput Mbit/s (geo) | Δln gp vs A | deep/row | PAWS rcv/row | recoveries / net cuts | content d_p50 / d_mean / d_p95 ms | Δln d_mean vs A |
|---|---|---|---|---|---|---|---|
| A (main) | 27.2 | 0 | 0 | 0 | 16.5 / 16.3 | 24.1 / 28.0 / 42.5 | 0 |
| B0 (H = 0) | 24.4 | **-0.108 ± 0.085** | **5.1** | **1104** | 69.4 / 48.4 | 22.3 / 23.6 / 31.4 | -0.172 ± 0.003 |
| Binf (order_hold_s = inf) | 27.3 | +0.005 ± 0.019 | 0 | 0 | 16.6 / 16.5 | 24.1 / 28.0 / 42.5 | +0.002 ± 0.004 |
| Ar (A, rate 70.6) | 27.5 | +0.010 ± 0.024 | 0 | 0 | 17.1 / 16.8 | 24.0 / 27.8 / 42.4 | -0.006 ± 0.008 |
| B0r (B0, rate 70.6) | 23.6 | -0.142 ± 0.037 | 5.1 | 964 | 66.4 / 45.8 | 22.3 / 23.4 / 29.6 | -0.177 ± 0.004 |
| Bn (H = 0, no TS) | 46.5 | **+0.538 ± 0.086** | 0.1 | 0 | 49.9 / 12.9 | 22.3 / 23.7 / 37.3 | -0.164 ± 0.005 |

Agreement with VM2: same sign and mechanism on every arm; sizes differ. B0 loses (VM1 -0.108 ± 0.085, x0.90; VM2 -0.215 ±
0.101), with 5.1 / 4.1 deep collapses and 1104 / 443 PAWS drops per row; Bn removes it and goes far above main (VM1 +0.538,
x1.71; VM2 +0.224); Binf = A (identity: the H machinery at H = inf costs nothing); the rate limit does not remove the B0
loss (B0r -0.142, PAWS 964) and does nothing to A, so the kernel ring is not the seat of the cascade. The VM1 B0 loss is
half the VM2 one and its interval reaches zero (-0.108 ± 0.085), so B0's goodput loss is established on VM2 and only
"consistent" on VM1; the Bn gain and the PAWS counts are not in doubt on either. The delay result does not replicate
across VMs: content d_mean / d_p95 fall under H = 0 on VM1 (Δln d_mean -0.17, p95 42.5 -> 31.4), but on VM2 d_mean is flat
for B0 (-0.004 ± 0.255) and d_p95 rises 108 -> 175.

Extra gauges (`otd/extra.py`; ring drops = client `rpath0` TX dropped from counters.txt; spurious = DSACKed segments;
PAWS = receiver PAWSEstab; other = retx - DSACK - PAWS, the genuine non-PAWS retransmits; per row; Δln d_mean paired vs A,
95 %; VM2 n = 8, Bg/An/Bn paired on the passes they share with A):

| arm | VM | goodput Mbit/s | Δln d_mean | d_p95 ms | ring drops | inner retx | spurious | PAWS | other |
|---|---|---|---|---|---|---|---|---|---|
| A | VM1 | 27.2 | 0 | 42.5 | 858 | 854 | 0 | 0 | 854 |
| B0 | VM1 | 24.6 | -0.172 ± 0.003 | 31.4 | 181 | 1717 | 337 | 1104 | 276 |
| Binf | VM1 | 27.3 | +0.002 ± 0.004 | 42.5 | 1001 | 994 | 0 | 0 | 994 |
| Ar | VM1 | 27.5 | -0.006 ± 0.008 | 42.4 | 1062 | 1056 | 0 | 0 | 1055 |
| B0r | VM1 | 23.6 | -0.177 ± 0.004 | 29.6 | 112 | 1459 | 297 | 964 | 198 |
| Bn | VM1 | 46.9 | -0.164 ± 0.005 | 37.3 | 58 | 273 | 198 | 0 | 75 |
| A | VM2 | 21.2 | 0 | 108.0 | 625 | 624 | 1 | 0 | 623 |
| An | VM2 | 20.8 | +0.219 ± 0.352 | 86.4 | 515 | 538 | 15 | 0 | 522 |
| B0 | VM2 | 17.3 | -0.004 ± 0.255 | 174.8 | 9 | 668 | 190 | 443 | 35 |
| Bn | VM2 | 27.1 | -0.005 ± 0.364 | 43.1 | 0 | 335 | 308 | 0 | 27 |
| Bg | VM2 | 21.2 | +0.340 ± 0.612 | 220.1 | 252 | 567 | 284 | 12 | 271 |

(Arithmetic-mean goodput in this table, geometric in the first. VM2's d_mean interval is wide because 120 s means carry
heavy tails; read d_p50 and d_p95 there.)

Ring question (does main's ~780 ring drops shrink under H = 0 without PAWS?): yes, on both VMs. Main's genuine losses are
its ring drops (VM1 858 of 854 retx, VM2 625 of 624). Under Bn they fall to 58 (VM1, -93 %) and 0 (VM2) while the window
is not smaller than main's (mean cwnd VM1 674 vs 554 segments; VM2 425 vs 516 with 27 vs 21 Mbit/s). B0 also has few
ring drops (181, 9) but its window is half main's, so Bn is the clean read. The 70.6 rate limit does not change main's
ring drops (Ar 1062 vs 858). So in-order release is part of what keeps the Realtime fast-link flow off the 500-slot
ring (main's drops happen at its sawtooth peaks, H = 0 stops them). Not isolated: the release pattern itself versus the
different ACK clock under H = 0; no row separates the two.

CPU (cputh, both engines, all rows): the busiest engine thread is 11-14 % of a core in every arm on both VMs (VM2:
A 13.0 / 11.6, B0 12.2 / 11.1, Bn 14.2 / 12.7, client / server); nothing is CPU-bound and B0 does not cost more CPU per
byte than A. Outcome A of the coordinator's stop rule (an engine-side cost) is refuted.

### 4. Why 20+10 does not show it

At S the same discards happen (562 PAWS per row) but do not chain: per genuine retransmission S has 0.18 PAWS discards,
H 0.82 (run-s / run-h counters). Below 1 a chain dies after one step; near 1 it keeps going until the window is tiny.
And S is link-limited with a standing queue (RTT 128 vs min 54 ms, so about half the window is queue): the episodes
that do cut are absorbed by the queue, and most S episodes are spurious and undone (FullUndo 25, PartialUndo 338 of 370).
At H the links are idle (B's RTT 63 vs min 46), the flow is purely cwnd-limited, and every cut is a goodput cut.
Not measured directly: why the branching is lower at S. The likely reading is that the 20+10 queues shrink the paths'
delay gap the placement sees, so a retransmission overtakes fewer originals; this session did not sample per-path
delay, so it stays a reading.

### 5. Side notes

- **σ and content loss (coordinator item 5).** Against P5 ("unchanged"), content `lost` falls with H = 0 on every VM:
  proof S 30.1 -> 2.4, H 18.8 -> 1.4; here A 14.1, B0 3.1, Bn 1.1, Bg 4.9. Some of main's content "loss" sits in the
  hold (packets held behind a gap past the content receiver's end); not traced further here.
- **Bn's goodput above main** shows what the H = 0 machine gives a TCP that does not discard overtaken data: lower RTT
  (no hold wait) and no cascade. That is the size of the price PAWS imposes, not a proposal to change endpoints.
- The kernel ring is not the seat: with `--rate-limit 70.6` the B0 loss stays (VM1 table).

## What form a fix takes

The cascade needs exactly one thing from the tunnel: a later packet of a flow delivered before an earlier packet of
the same flow that is still on its way. H = 0 does that by definition for every packet on the slower path, and any
H shorter than the overtake window (the paths' delay gap, plus a repair's delay for a lost one) still does it for
part of them. The release law (paper §3.8.1) has no other term that could prevent it without reading the inner
protocol, and reading it (holding only TCP, or rewriting TCP timestamps) is the per-traffic-type switch the brief
excludes. So no engine form closes this: **the cost belongs to the owner-declared value H_Realtime = 0 s**.

The owner's curve, measured at 100+50 Realtime on VM2 (n = 8, paired with main):

| H | inner-TCP goodput vs main | content d_p50 | PAWS discards / row |
|---|---|---|---|
| 0 (today's Realtime point) | -19 % (Δln -0.215 ± 0.101) | 23.5 ms (main 27.9) | 443 |
| 0.02 s (the links' delay gap) | -1 % (Δln -0.008 ± 0.129, SAME) | 27.1 ms | 11.5 |
| ∞ (main) | 0 | 27.9 ms | 0 |

The value the owner would reconsider is **Realtime H = 0 s**: at 0 the Realtime point buys a 4.4 ms lower content
median (-16 %) for a 19 % loss of any inner TCP with timestamps (Linux default) on a multipath 100+50 link; at the
delay gap it buys nothing on the median. This is the measurement `meas-disorder-price` asked for, for inner TCP: the
price of a released-then-filled hole is not a constant ω per hole but a cascade that grows with the overtake window,
so the ω law (H_o = ω·d/δ, `ordering-hold.md`) would need its ω measured on this cascade, not assumed small from RACK
(`ordering-hold.md` §1's "the measured ω may be small" is refuted for timestamped TCP).

## Files

- Data: `evidence\release\ohold-tcp-diag\vm2\` (40 rows), `evidence\release\ohold-tcp-diag\vm1\` (72 rows): iperf.json, counters.txt,
  10 Hz `fast-snd.txt` / `fast-rcv.txt`, cputh, content.txt, [CTLD]/[ORDER] lines, ARM (arm, sha256, env/args).
  Scrubbed (grep for VM user, host, IP, home, owner name: 0 hits).
- Scripts: `otd/` (driver.sh, driver2.sh, intake_rows_diag.sh, an.py, paired.py, content.py, cpu.py, win.py, mine.py,
  series.py, episodes.py, ctr.py, dev.py, corr.py).
