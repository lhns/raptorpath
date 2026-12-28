# Release-burst seat (roadmap perf-defect-tun-ring-drops), 2026-12-26

**Answer in one line:** the client TUN TX drops are not caused by release bursts. They happen because the engine's
TUN reader stops draining the kernel ring for tens of ms while it fills. At every cell, a reader draining steadily
at its own measured rate would have kept the ring below 500. The seat is the reader's drain, the owner
`docs/direction.md` already names for "ring and reader".

## Setup

- **Branch `seat-release-burst`** (github, not merged):
  - 119f3209 and 53139091 add the `[RBURST]` gauge (`raptorpath/src/net/rburst.rs`). Per ms it logs the TUN reader
    and writer counts and their longest await. It also logs the receiver's release events with packets, bytes,
    trigger, the age of the oldest released packet, and a size x age histogram per second.
  - 70ee6565 and ba5916b7 add the rig: `intake_rows.sh --rburst 1`, `--config`, and `tools/soak/ring_sampler.py`.
    The sampler runs in both tunnel namespaces at about 1.9 kHz. It reads the rpath0 qdisc sent packets over
    netlink (GSO segments: the ring's arrivals), the TUN tx_packets (the engine's reads; the engine's own count
    agrees within 12 of 877 407), tx_dropped, the writes, and the occupancy = arrivals - reads - drops. The rig also
    takes 10 Hz `ss` at both ends and `/proc/stat` at 1 Hz. `tools/soak/release_burst.py` analyses a row.
- **Arming:** only with `RWM_DIAG` and `RWM_RBURST` on a kernel TUN.
- **Identity:**
  - `sim_rt_identity` (8 logs) and `sim_preset_identity` (27 traces) are `cmp`-equal to base 377e15ae, with no
    `[RBURST]` line in any of them.
  - Lib tests: 871 passed, 2 failed. The failures are the known rcvbuf host tests. `rho_deny_list` and
    `hint_deny_list` pass.
  - The release binary cannot be byte-identical, since the code is compiled in. It is behaviour-identical when
    unarmed: every site is a branch on a local `Option`. The one exception is the H = 0 unordered path, which does two
    integer additions per packet. No binid-trigger file is touched.
- **Binary and build:** b93915ac… on VM1 and VM2. Each was built fresh from a git archive of 53139091, with the tar's
  sha256 checked on both ends, `--release --locked` and a fresh target dir.
- **Sessions:** one per VM, each under 5 h (`timeout 17400` plus an on-VM waiter). Rows were 120 s with `--diag 1`.
  Both VMs ran the same cell list with rotated order. VM1 completed 95 rows and VM2 87, all rc = 0. The hard stop
  ended VM1 before p7-RH-c and VM2 before p6-BHfq-D4.
- **Cells** (S = 20+10, H = 100+50):
  - Auto S, Auto H, Bulk S, Bulk H, Realtime H (H = 0, today's named point), and RHinf (Realtime H with
    `order_hold_s = inf`, the lead's condition).
  - Each cell runs as D4 and as D4 + content 600 pps.
  - Q3 arms, D4 only: BHfq and RHinffq (`--src-fq 1`, which paces the inner sender).
  - BHns: Bulk H without the instrument, to measure the instrument's own effect.
- **n:** 5-7 rows per cell, row type and VM, so 11-13 per cell and row type.
  - The unit for the correlations is the drop episode: client ring drops merged while they are closer than one
    path-0 RTT (40 ms, the rig's 2 x 20 ms).
  - The H cells give 340-380 episodes each, so an AUC carries a standard error of about 0.02-0.03.
  - Two VMs give the replication.
- **Prediction:** written before the run, in `release-burst/prediction.md`.

## Per-cell results

The full table is `release-burst/cells.txt` (from `agg.py`). Each entry gives the VM1 value, then the VM2 value.
Ring drops are counted in the loaded window, excluding the first 5 s; the `counters.txt` whole-row count is in brackets.

| cell (D4) | goodput Mbit/s | ring drops | episodes/row | occ p99 / max | server release event p99 / p999 / max (pkts) | rho(size, age) | reader stall % | ring peak if reader steady |
|---|---|---|---|---|---|---|---|---|
| Auto S | 21.8 / 21.6 | 78 / 166 | 1.8 / 1.5 | 42-99 / 498 | 32 / 256 / 932 | 0.93 | 47 / 73 | 170 / 90 |
| Auto H | 73.8 / 58.3 | 1651 / 1676 | 15.5 / 16.2 | 243-309 / 502 | 32 / 128 / 1312 | 0.86 | 50 / 67 | 259 / 215 |
| Bulk S | 20.4 / 19.6 | 1230 / 1236 | 14 / 13.7 | 106-230 / 500 | 16 / 256 / 982 | 0.98 | 40 / 75 | 190 / 110 |
| Bulk H | 44.6 / 40.0 | 584 / 719 | 15 / 15.8 | 268-306 / 500 | 32 / 256 / 896 | 0.90 | 27 / 61 | 224 / 154 |
| Realtime H (H = 0) | 24.6 / 19.8 | 0 / 0 (150 / 6) | 0 | 59-71 / 463 | 1 / 2 / 26 | 0 | 45 / 66 | 159 / 169 |
| RHinf (H = inf) | 27.1 / 22.7 | 646 / 762 | 14.3 / 12.7 | 234-271 / 500 | 64 / 128 / 613 | 0.96 | 27 / 58 | 190 / 162 |
| BHfq (paced) | 88.9 / 76.3 | 1513 / 1981 | 6.8 / 10.6 | 65-259 / 541 | 16 / 512 / 3471 | 0.98 | 34 / 53 | 403 / 251 |
| RHinffq (paced) | 48.0 / 34.4 | 0 / 0 | 0 | 48-75 / 449 | 64 / 128 / 1026 | 0.80 | 39 / 56 | 235 / 170 |
| BHns (no instrument) | 44.5 / 38.2 | (636 / 742) | - | - | - | - | - | - |

- The content rows (`c`) match their D4 rows within row spread on every cell.
- Reader stall % = the share of ms in which the ring never emptied and the reader took nothing.
- Ring peak if reader steady = the same per-ms arrivals against a reader that drains every ms at its own p99 per-ms
  rate in that row (72-129 packets/ms). That is a rate the reader demonstrably reaches, so the column needs no constant.

**Instrument perturbation (BHns against BH, D4):** goodput 44.5 / 38.2 against 44.6 / 40.0, and whole-row ring drops
636 / 742 against 617 / 761. Both are within the row spread, so the samplers and `[RBURST]` do not change what they
measure. Host CPU was 41-55 % busy and steal was 0.2-7 %.

## Q1: release burst size, TUN backlog, drops and their timing

- **Release bursts exist.**
  - At Auto, Bulk and RHinf (all H = inf), the receiver releases up to 600-1300 packets in one event; p999 is 128-512.
  - At Realtime H = 0 an event is 1-2 packets (max 26).
- **The ring (500) fills to the drop point in every dropping cell.** Occupancy at a drop ms is p50 485-487 and the
  maximum is 500. The p99 over loaded ms is 230-310 at H, so the ring is often half full.
- **Drops do not follow large release events.** I compared the largest server (data) release event in the 10-100 ms
  before an episode start with control times (no drop within +-100 ms):

  | | Auto H | Bulk H | RHinf | Bulk S |
  |---|---|---|---|---|
  | AUC, largest server release before an episode | 0.52-0.70 | 0.39-0.58 | 0.51-0.61 | 0.42-0.50 |
  | AUC, client (ACK) release in the 5 ms before | 0.57-0.74 | 0.46-0.52 | 0.51-0.58 | 0.53-0.58 |

  The server's total released packets rise only x1.6-2.1 at 40-70 ms before an episode, about one reverse trip (a
  weak ACK-clock trace, not a trigger).
- **What does precede every episode:** the ACKs written into the client kernel in the 5 ms before (AUC 0.94-1.00), and
  the sender's arrivals at the ring (AUC 0.95-1.00).
  - These are ACK-clocked runs, not line-rate bursts: in the 20 ms before an episode, 470-620 packets arrive, about
    30 packets/ms, 2-3x the mean rate.
  - With `--src-fq` the ACK relation disappears (AUC 0.54-0.59) and Bulk still drops. The sender's burstiness is
    therefore not necessary for the drops.

## Q2: does burst size grow with gap lifetime?

**Yes.**
- Release-event size against the age of the oldest released packet has Spearman rho 0.86-0.98 in every H = inf cell
  (0.93-0.98 at S).
- The median size climbs with the age bucket, from 1 packet at < 1 ms to 32-128 packets at 32-128 ms ages.
- So the burst is roughly the flow's packet rate times the gap's lifetime, as predicted (P4).
- It is not what drops packets (Q1).

## Q3: another cause, the reader pace

**Yes, and it binds.**
- **The reader falls behind.** In the 20 ms before an episode the reader takes a median 27-157 packets against
  470-620 arrivals.
- **It stops entirely.** In 27-75 % of the ms where the ring holds packets, nothing is read. The longest such stall
  per row has a median of 26-77 ms.
- **Its own await is long while data waits.** `read().await` lasts a median 10-22 ms around episodes against 4-20 ms
  at control (AUC 0.52-0.95, highest at Bulk S, 0.87-0.88). The p99 await while the ring is non-empty is 8-97 ms.
- **The writer stalls too.** Its `write_all` waits up to 50-260 ms. So both TUN tasks wait on the async runtime with
  their fd ready.
- **A prompt reader would not drop.** Against the same arrivals, a reader draining at its own p99 rate would peak at
  90-403 packets in every cell, below 500 everywhere, the paced Bulk arm included (251-403).
- **What makes a drop:** the sender (ACK-clocked, or paced) briefly offers about 30 packets/ms while the reader is
  stalled.
- **Realtime H = 0:** the reader stalls just as often (45-67 %), but this cell's offered runs are thinner, so nothing
  overflows. Two readings fit and these rows do not separate them: the smaller H = 0 window (the PAWS cascade of
  `ohold-tcp-diag.md`), or the absence of in-order release.
- **Other candidate causes, ruled out:**
  - The receiving application: `rwnd_limited` is 0-0.1 % and Recv-Q is far below the receive buffer.
  - The reader channel: `[INTAKE] chan_full` = 0 in every row.
  - CPU: no engine thread is busy (earlier cputh) and steal is low (0.2 % on VM1, 6-7 % on VM2, while VM1 shows the
    same stalls).
  - The qdisc: `tc` backlog is 0, so it is blind to this ring, which is the tun driver's own 500-slot queue behind it.
- **Prediction check:**
  - Refuted: P3 (release → drop) and P6 (S cells as a no-drop control; Bulk S drops 1230 per row).
  - Confirmed: P1 (arrivals) and P2 (ACK writes).
  - Confirmed, but not binding: P4 and P5.

## The seat, and what a fix would change

The seat is the kernel TUN reader's drain on the sending side.
- The reader is a tokio task (`tun/linux/mod.rs`, `tokio::io::split` of the `tun` crate's `AsyncFd` device).
- It is not run for tens of ms while the 500-slot kernel ring holds packets.
- The drops are what the ring does while it waits.
- Not separated: whether the wake arrives late or the woken task waits for a worker.

**One form of fix, with nothing to declare:** drain the kernel TUN off the async runtime.
- Give the reader its own OS thread doing blocking `read()` into the existing channel. Do the same for the writer.
  The Windows backend already does this with `spawn_blocking`.
- Provenance: the requirement is "the ring drains whenever it holds a packet". A blocking read returns as soon as the
  kernel queues one. The reader then runs at its measured 72-339 packets/ms, which the counterfactual shows keeps
  every cell below the ring.
- It adds no law term, constant, clamp or switch. It needs no ring size: 500 stays, recorded as debt and now
  non-binding.
- Under CLAUDE.md it is a fix branch, not a law change. Its gauge is this one: the reader stall % and ring drops
  should fall to near 0, with BHns-style rows as the regression check.
- Its VM guard needs the off-Bulk stages (Auto H, RHinf) as well as Bulk.
- What it should move: the goodput of Auto H, Bulk S/H and RHinf. The ring was these flows' main loss signal, so their
  cwnd sawtooth tracked the drops.

## Files

- `release-burst/vm1/`, `release-burst/vm2/`: driver.log, `vmN.jsonl` (one analysis line per row), and `rows.tgz`
  (rburst-*, ring-*, ss10-*, iperf.json, counters.txt, intake-client.log, stat.txt, cputh-*, meta.txt, ARM).
  Scrubbed: VM user, hosts, IPs and home paths give 0 hits.
- `release-burst/cells.txt` (per-cell table), `agg.py`, `prediction.md`.
- Scripts in `evidence\rb\`: driver.sh, chain.sh, wait.sh, build.sh, an.py (= `tools/soak/release_burst.py` on the branch).
