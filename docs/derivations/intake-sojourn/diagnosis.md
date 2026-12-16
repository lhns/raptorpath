> **Superseded in part (2026-12-15).** This is the diagnosis as written, kept as evidence. Its §4 law is superseded by paper §6.8, "The δ seat: the intake's sojourn law", and ADR-0092: L̂ moved from the target into the interval (RFC 8289 §4.3), and the interval drops its + target term. Its §5 call ("not a blocker") was overtaken by the release decision to treat this as a 0.1 blocker. The raw rows (`runs.tgz`) stay in the session scratchpad and are not committed.

# Standing queue under the soak load: where it sits and why

Diagnosis only, nothing merged. Binary: main `415f9af5`, release build. Rows marked `diag` use the same tree plus a
gauge-only patch (`standing-queue-data/tunq-diag.patch`). It adds two things to `tun/linux/mod.rs`: a `[TUNQ]` line
with the intake channel's depth (max/mean per second), and `SQ_TUNCHAN` to set that channel's capacity (default 4096,
the shipped value). Topology: soak.sh's (two netns, two veths). p0 is 20 Mbit/s, 20 ms, 0.5 %; p1 is 10 Mbit/s,
40 ms, 1 %; netem limit is 1000 on every egress. Hint auto, PSK, RWM_DIAG=1. Load: iperf3 TCP from client to
server, plus a 5 Hz ping. Container: privileged, `--cpuset-cpus 12-19` (nproc 8, `cpu.max` = max, so no cgroup CPU
limit). Host load average was 9-11 on 20 cores (other sessions' containers were running). Raw data, scripts and the
table generator are in `standing-queue-data/`.

## 1. Measurements

Idle ping through the tunnel: 42 ms minimum. Retx = inner TcpRetransSegs. TUN drop = client rpath0 TX dropped.
TUNQ = depth of the TUN to engine channel (packets). B = HOFF `B` (datagrams staged in quinn not yet sent).
β and L are the hand-off gate's bound and loop latency. Pin = share of DIAG lines whose store cap reads its 4096
ceiling. CPU = client process, % of one core.

| row | paths | offered | ping p50/p95/max ms | goodput Mb/s | retx | TUN drop | TUNQ p50/max | B0,B1 | β0 | L0 ms | hand_bind0 | pin | CPU |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| R1 (stock) | 2 | 18M | 94/135/205 | 18.0 | 0 | 0 | – | 1,0 | 143 | 8.7 | 0.02 | 0 | – |
| R1b | 2 | 18M | 89/130/233 | 18.0 | 0 | 0 | 100/114 | 1,0 | 76 | 7.2 | 0.04 | 0 | 48 |
| D1 | 2 | 9M (30 %) | 62/124/196 | 9.0 | 0 | 0 | 64/113 | 0,0 | 85 | 7.1 | 0.04 | 0 | 27 |
| D3 | 2 | 27M (90 %) | 589/898/1166 | 24.3 | 2228 | 2226 | 1041/1664 | 29,14 | 31 | 7.2 | 0.65 | 0.52 | 109 |
| D4 | 2 | unlimited | 391/941/1148 | 22.7 | 2074 | 2072 | 396/2342 | 22,11 | 47 | 7.9 | 0.42 | 0.42 | 118 |
| O1: p1 out 30 s | 2 | 18M | 90/126/185 | 18.0 | 0 | 0 | 98/114 | 1,0 | 76 | 7.3 | 0.05 | 0 | 46 |
| O0: p0 out 30 s | 2 | 18M | 237/1401/**7658** | 18.0 | 1590 | 1589 | 191/1746 | 187,25 | 112 | 21 | 0.31 | 0.43 | 56 |
| D2 (contended) | 2 | 18M | 577/1380/2421 | 11.1 | 2277 | 2275 | 201/776 | 261,172 | 840 | **230** | 0.07 | 0.96 | 24 |
| S1 | 1 (p0) | 6M (30 %) | 136/292/544 | 6.0 | 0 | 0 | 77/115 | | | | | | 15 |
| S2 | 1 | 12M (60 %) | 67/110/157 | 12.0 | 0 | 0 | 89/113 | | | | | | 45 |
| S3 | 1 | 18M (90 %) | 936/1086/1262 | 16.6 | 3 | 0 | 1601/1749 | | | | | | 78 |
| S4 | 1 | unlimited | 706/1314/1626 | 16.7 | 1778 | 1775 | 1280/2541 | | | | | | 65 |

Interventions, all 2 paths with unlimited TCP (the overloaded state). Only the intake buffers change:

| row | TUN channel | rpath0 txqueuelen | ping p50/p95 ms | goodput | retx |
|---|---|---|---|---|---|
| I0 | 4096 (shipped) | 500 (default) | 517/913 | 23.7 | 1854 |
| I1 | 64 | 500 | 248/475 | 22.0 | 755 |
| I3 | 64 | 2000 | 715/987 | 24.3 | 570 |
| I2 | 64 | 50 | 53/87 | **7.0** | 358 |

Further readings:
- The rpath0 qdisc is fq_codel with ECN, at the kernel default. In every row it showed backlog 0 and dropped 0.
  The tun driver tail-drops at its own ring (txqueuelen) and never stops the qdisc, so the kernel's AQM never runs.
  Rpath0 TX drops equal inner TCP retransmits in every row (2275/2277, 2226/2228, ...). They are the inner flow's
  only loss signal.
- Netem backlog stayed 0-60 packets in every row; no netem drops beyond the configured random loss. Our sender does
  not overrun the link.
- No UDP rcvbuf or sndbuf errors; socket queues near 0. The receiver side holds no standing queue.
- Tunnel goodput capacity at Auto: about 23-24 Mbit/s on 2 paths (30 Mbit/s raw), and about 16.7 Mbit/s on p0
  alone (20 Mbit/s raw).
- CPU: the engine uses at most about 1.2 cores at saturation, and no thread is pinned. Engine CPU is not the limit.

## 2. Where the queue sits, and why

**(b) is ruled out.** Netem backlog stays small, and the hand-off gate holds quinn's queue at B ≈ β, a few tens of
datagrams (hand_bind 0.4-0.65 under overload).

**(a) holds, but only as a condition.** 18 Mbit/s is below the tunnel's capacity: R1, R1b and O1 stay at
89-94 ms p50 with 0 retransmits, against +45-50 ms over idle from the 80 ms path and the reordering. The queue
appears only when the offered TCP load exceeds the about 23 Mbit/s capacity (D3, D4, I0), or the about 17 Mbit/s
capacity on one path (S3, S4, O0 during the outage). Two things make the soak's "18 Mbit/s" an overload:
1. **Path-0 outages.** p1 alone carries only a few Mbit/s of goodput. O0 delivered 0-3 Mbit/s while p0 was down.
2. **iperf3 `-b` throttles on the cumulative average.** After any stall it sends 21-40 Mbit/s until it has caught
   up (O0: 25-30 Mbit/s for more than 60 s after the outage). So the soak's "60 % load" becomes a saturating flow
   after every fault.

**The queue: the TUN intake, which is sized in packets and has no AQM.** Under overload, the hand-off gate pauses
intake (§6.8, working as designed, `wait[paused]` 20-35 %). The store gate never pauses: its cap sits at the 4096
ceiling. The waiting units then sit:
1. in the userspace TUN to engine mpsc channel, `mpsc::channel::<Bytes>(4096)` in `raptorpath/src/tun/linux/mod.rs`,
   from ADR-0011 ("larger channel capacities to reduce stalls"). Measured depth 1000-2500 packets. 4096 × 1196 B is
   39 Mbit: 1.7 s at 23 Mbit/s and 3.9 s at the 10 Mbit/s of p1 alone;
2. in the kernel tun ring behind it (txqueuelen 500, tail drop).

Inner CUBIC fills this buffer until the ring tail-drops a burst, so its standing level is set by the buffer sizes,
not by any law. Budget check, D3: 1041 packets × 1196 B × 8 / 24.3 Mbit/s = 0.41 s; plus the ring when full, up to
0.20 s; plus the base RTT of about 60-90 ms. That gives 0.6-0.7 s against a measured p50 of 589 ms. S3: 1601
packets / 16.6 Mbit/s = 0.92 s against a measured 936 ms.

**Proof by intervention.** Ping p50 follows the intake buffer size and nothing else: 517 ms (4096+500), 248 ms
(64+500), 715 ms (64+2000). The O0 ping gaps of 2-7.7 s are this buffer draining at p1's rate. The fourth row shows
that a constant cannot fix it: at 64+50 the RTT drops to 53 ms, but goodput falls to 7 Mbit/s, because a tail-drop
buffer that small starves CUBIC. The bound has to be in time, not in packets.

**(c) is not the cause, but host contention is a second way in.** The container has no cgroup CPU limit and the
engine uses at most about 1.2 cores. D2, however, ran with the identical config as R1b and took the bad branch: an
earlier, interrupted D2 attempt with the same binary was healthy. In D2 the hand-off gate's measured loop latency
was L ≈ 100-250 ms (τ_o up to 95 ms, ℓ_p 40-93 ms), against 5-12 ms in every other row. That is host scheduling
delay. β = R·L/s scaled with it to 400-1500 datagrams, so the gate never bound, the queue moved into quinn's 4 MB
datagram buffer (B 260/170), the inner TCP's RTT reached about 1 s, and the paths ran at under half their rate. It
is the same defect: an unpriced queue upstream of the wire. Here it sits one stage lower, and its size is set by a
measured latency instead of a constant. Host load average was 9-11 throughout these runs, and soak.sh does not pin
CPUs, so some of the soak's numbers may come through this branch.

**Side finding (gauge, not cause).** In O0, the 750 datagrams quinn held on p0 when it went dark stay in B for p0
until the path rejoins (`B=750/750/750`, hand_bind 0). The gate then sends nothing to p0, which is correct while the
path is dark, but it means B is not reset on path loss.

## 3. Defect class against the paper and the law

- **Paper §6.8 already names it as open:** "Open: the δ seat. Where δ sits for the queue that now waits in the
  sender is open." The same section, under ρ < 1, says units "wait in the source's queue (the TUN channel, then the
  kernel's tail drop)". At ρ = 1 the soak shows exactly that queue with no law on it. So this is a **missing law (an
  unpriced queue)**, not a bug in a shipped one.
- **The 4096 has no provenance in the paper's ledger.** The constants table lists the inbound and sender channels
  (ADR-0011's 4096 *datagrams*) but not the TUN intake channel. ADR-0011's own long-term plan was
  `capacity = throughput·rtt·2`, which was never derived or built. The comment above `tx_paused` in `net/mod.rs`
  says "the inner flow sees the growing TUN queue and slows down (flow control)". It does not: the inner flow sees
  only tail drop after 4096 + 500 packets, and the kernel's fq_codel never engages.
- **The store law is pinned at its ceiling under overload** (cap = N·knee = 4096 on 42-96 % of lines in D2, D3, D4,
  I0 and O0; btlbw over-read up to 5-8× in D2). Under the formula-first rule this is a degenerate-law finding that
  needs a ledger verdict (see `bbrrs-overread-cause.md` and ledger F01). It does not cause this queue (the hand-off
  gate is the binding pause), but it means the store cannot serve as the δ seat as shipped.
- **The hand-off reserve has no δ term,** and its L input imports host scheduling delay one to one into queued
  time (D2).
- The paper's queue target m_q(δ) = 1 + q(δ), with q(Auto) = (b(1)+1)/30 ≈ 0.067, says the standing queue should
  be about 7 % of RTprop: about 3 ms on p0 and 5 ms on p1. The measured intake queue is 0.4-4 s, roughly 100-1000×
  over the paper's own setpoint, and it runs on an unlawed buffer.

## 4. Proposed fix: a law change, the intake's δ seat

Formula first. Sojourn-time AQM at the TUN intake (CoDel, RFC 8289), with its setpoint taken from the paper's own
q(δ):

```
  target(δ)  =  L̂  +  q(δ) · min_i RTprop_i          q(δ) = (b(δ)+1)/30   (paper §6.1, m_q = 1+q)
  interval   =  max_i RTprop_i  +  target(δ)
  at dequeue: a packet's sojourn s = now − t_read(TUN)
     if min s over the last interval > target: drop (or mark CE if the inner packet is ECT), spacing interval/√count
```

Provenance:
- **q(δ):** cited and already shipped. RFC 8289 §3.2, 5-10 % of RTT from Kleinrock power maximisation, paper §6.1.
- **RTprop_i:** measured (the per-path RTprop, `rtp_us`).
- **L̂:** measured. It is the hand-off law's own loop latency (§6.8), the time a unit waits at the intake for one
  hand-off turn even with no standing queue. It is additive so the AQM never fires on the machine's own turn,
  including under host contention (D2's L).
- **interval:** cited. RFC 8289 §4.3 sets it from the worst-case RTT of the flows through the queue; an inner flow's
  RTT through the tunnel is at least the slowest live path's RTprop.
- **The control law (√count spacing, min-sojourn test):** cited, RFC 8289 §5.
- **CE marking:** RFC 3168. ECN-capable inner traffic is marked, not dropped.

Shape check:
- Units are seconds throughout.
- It is continuous and monotone in δ through q(δ) and b(δ): no hint, δ threshold or mode bit is read.
- ρ: the drop happens before admission (no sequence number assigned), so ρ (the retention of admitted data) is
  untouched and the law is the same at every ρ.
- At ρ < 1 it composes with three-knobs L1 (the lifetime T bound at the intake) as the earlier of the two.
- It has no clamp. L̂'s 1 ms floor is already gauged by `tau_floor_bind`.
- It is order 1 in the path count N (min and max over paths).
- The 4096 channel then becomes a resource bound outside the law, with a bind gauge. It should never bind, so it
  should be reported (`[TUNQ]`).

Prediction to register. At D3 and D4 (2 paths, saturating TCP): ping p50 ≤ base + 2·target + one turn, which is
under 120 ms. Goodput within 5 % of today's 23-24 Mbit/s: CoDel keeps utilisation, unlike I2's fixed 50-packet
buffer. Inner retransmits stay of the same order, or near 0 with ECN.

Class: a **law change**, not a bug-fix branch. It adds a law term and reads the dial. It needs the paper section
first (filling §6.8's "Open: the δ seat"), the formula review, then the engine change with the CLAUDE.md
continuity and preset tests, and a VM guard with off-Bulk stages under the one-change rule. Shrinking the channel
alone (I1: 517 → 248 ms) is not a clean fix branch either: it changes a constant, and it leaves a packet-sized
500-packet tail drop. It could be an interim stopgap if the owner wants one, but it is not the fix.

Smaller follow-ups:
- **Soak harness (tools only):** replace `iperf3 -b` with a rate that does not catch up (`--fq-rate 18M`, which TCP
  internal pacing honours), so "60 %" stays 60 % after a fault. Pin the soak container's CPUs and record
  `/proc/pressure/cpu`.
- **Ledger:** a verdict row for the store cap pinned at N·knee under overload, and one for the hand-off reserve
  importing host latency (D2).
- **Gauge:** reset or recount B_i when a path goes dark (O0).

## 5. Release 0.1: known-limits, not a blocker

At a held 60 % load the VPN does **not** show half-second pings. It shows 89-94 ms p50 against 42 ms idle, with
0 retransmits (R1, R1b, D1, S2, O1). The half-second-plus pings happen when TCP saturates the tunnel: any bulk
download, a path failure that drops capacity below the offered load, or the soak's iperf catch-up. That is classic
bufferbloat at a tail-drop bottleneck. The same link without the tunnel, with netem's 1000-packet buffer, would show
0.5-1 s too. What is ours is the size of the buffer: up to 4096 + 500 packets, so 4-8 s while a path is down. That
belongs in known-limits for 0.1:

> **Latency under saturating load.** A TCP flow that fills the tunnel builds a standing queue at the tunnel's
> intake: about 0.4-0.9 s at full rate on two paths, and several seconds while one path is down and the other is
> slow. Interactive traffic sharing the tunnel waits behind it. The intake has no time-based bound yet (paper §6.8,
> "the δ seat"). Node: *(new) `law-intake-delta-seat`*.

Also re-score the soak with a non-catch-up load before reading its latency numbers. If the owner's bar for 0.1 is
"usable while downloading", this becomes a blocker, and the fix is the law change in §4.
