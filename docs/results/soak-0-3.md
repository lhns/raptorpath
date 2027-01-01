# Release soak 0.3.0 against the v0.2.0 baseline (VM1, 2026-12-31 / 2027-01-01)

Rule: `docs/results/reg-soak-0-3.md` (registered before the run). Baseline: `docs/results/soak-v020-baseline.md`. Binary: release-candidate `df7ca01e` (branch `release-0.3.0`), `raptorpath 0.3.0`, sha256 `1e9e5c273ac2...` (the Realtime leg's `meta.txt` and `score.txt` carry the same hash and `[DPRICE] lambda=124` at Realtime, `lambda=inf` at Auto). Command: `soak.sh --legs auto,realtime --duration 14400 --content-udp 600`, chain start 2026-12-31T21:27:26Z, `soak exit rc=1` 2027-01-01T01:37:54Z, CHAIN-DONE (rc=1 is the scorer's FAIL, not a crash; both processes alive at the end of both legs, no panic).

Valid run by the rule: same schedule as the baseline (7200 s per leg, 5 single-path outages, 2 both-path outages, 1 client restart, 12 content segments), host CPU pressure max 3.2 % (Auto) and 8.0 % (Realtime, mean 5.3 %), no harness fault. One run, one verdict.

Data: `raptorpath-evidence/release/soak-0-3/` (`auto/`, `realtime/` with score, events, samples, flows, ping, pressure, iperf-sat, state; `score.txt`, `legs.log`, `driver.log`, `chain.log`; reading and analysis notes `auto-reading.md`, `memory-analysis.md`; helper scripts in `memtools/`). Server, client and diag logs and the content payloads were not copied. Baseline `ping.log` was not kept, so baseline gaps are the values in `soak-v020-baseline.md`.

## Verdict by the frozen rule

**FAIL.** Blocks the release; goes to the owner.

1. **Clause 2 (single-path outage ping gap), Realtime leg: FAIL.** Path-0 outage 1 of 5: gap 4.1 s against the 3 s limit (baseline passed, max 2.3 s). Detail below.
2. **Auto leg, RSS item 3 (tail growth), read literally:** server +0.22 % and client#2 +0.02 % in the last fault-free interval against the baseline's +0.00 %. The rule lists "RSS still rising in the final fault-free interval" as FAIL and gives no tolerance. The rise is one 64 KiB step in the server (+6729 s) and one 4 KiB step in client#2, nothing in the last 470 s (`auto-reading.md`, `memory-analysis.md` section 1); the owner decides whether that is a block.

**WORSE** (listed for the owner, none blocks by itself): Auto server RSS plateau and scorer growth; Realtime server RSS plateau and client#1 maximum; Realtime content delivered share (overall and outside the fault windows); the Realtime held-load row (not in the frozen table, reported below).

## Clause table, Auto leg (scorer: FAIL on clause 9 only)

| # | clause | 0.3.0 | baseline | reading |
|---|---|---|---|---|
| 1 | hint, pids, alive, restored | PASS, [DPRICE] lambda=inf | PASS | same |
| 2 | single-path gap (limit 3 s) | 1.3, 1.1, 1.3, 1.2, 1.4 s (max 1.4) | max 2.9 | BETTER |
| 3 | both-path recover (5 s) | 0.4, 0.7 s | 0.5, 1.1 | BETTER |
| 4 | client restart (10 s) | 1.4 s | 1.4 | SAME |
| 5 | short flows | 716/716, p50 2.85, p99 5.72 s | 715/715, 3.80, 7.14 | BETTER |
| 6 | content produced data | PASS | PASS | same |
| 7 | content share (overall / outside faults), reorder | 99.53 % / 100 %, 0 | 99.53 % / 100 %, 0 | SAME |
| 8 | content delay p50 / p95 | 107 / 243 ms | 130 / 313 | BETTER |
| 9 | RSS | see below | | |

Auto RSS (`auto-reading.md`): fds 15->15 holds. Item 2 plateau: server 27.99 MiB vs 25.0 WORSE (+3.0), client#2 25.50 vs 25.6 SAME, client#1 max 19.89 vs 21.0 BETTER. Item 3 tail: server +0.22 % and client#2 +0.02 % vs +0.00 %, exceeds (FAIL on the literal reading, see above). Item 4 scorer growth: server +69.2 % vs +40.1 % WORSE, client#2 +75.1 % vs +82.0 % BETTER. ERROR lines 17, 4 distinct (new variant `e=Reset`, 1x client), all "uni stream accept error"; listed, no gate.

## Clause table, Realtime leg (scorer: FAIL on clauses 2 and 9)

| # | clause | 0.3.0 | baseline | reading |
|---|---|---|---|---|
| 1 | hint, pids, alive, restored | PASS (Realtime/Realtime, [DPRICE] lambda=124) | PASS | same |
| 2 | single-path gap (limit 3 s) | **4.1**, 1.0, 1.1, 2.0, 2.0 s (path 0,1,0,1,0; max 4.1) | 2.3, 1.2, 1.8, 1.1, 2.2 (max 2.3) | **FAIL** (clause the baseline passed) |
| 3 | both-path recover (5 s) | 0.2, 0.3 s | 0.4, 0.6 | BETTER |
| 4 | client restart (10 s) | 1.4 s | 1.4 | SAME |
| 5b | short flows (TCP cost, not a clause) | 716/716, p50 1.38 s, p99 6.09 s (max 19.67) | 716/716, 3.91, 9.85 (max 28.07) | BETTER |
| 6 | content produced data | PASS | PASS | same |
| 7 | content delivered share, overall | 99.49 % (4239972/4261778, 622 refused, 0 duplicates) | 99.80 % | WORSE |
| 7 | content share outside fault windows | 99.99 % | 100.00 % | WORSE |
| 7 | reorder | 18.225 % (772724) | 0 | intended: Realtime releases each packet as it arrives (H = 0, ADR-0097); reported, not judged |
| 8 | content delay p50 / p95 (all) | 29 / 71 ms | 89 / 256 | BETTER |
| 8 | outside fault windows p50 / p95 | 29 / 70 ms | 89 / 223 | BETTER |
| 9 | RSS | scorer FAIL; see below | scorer FAIL | WORSE (items 2), tail holds |

Other INFO rows (no baseline comparison in the rule): held load received outside fault windows **12.6 Mbit/s (70 % of its 18 Mbit/s)** against 17.8 (99 %) in the baseline, a 29 % drop of the TCP cost inside Realtime (short flows are faster, the held flow gets less); under the rule's 5b this is reported as a change of the known limit "TCP inside Realtime" for the owner, not a block. Ping under the held load p50 52 / p95 104 ms; under saturation p50 82 / p95 155 (baseline 112 / 153). ERROR lines 16, 3 distinct (same message family). Resources: server CPU mean 48.5 % (baseline 44.6), rss max 40.8 MiB (23.5); client 47.5 % (45.0), rss max 34.5 (21.2).

## Clause 2, Realtime: the 4.1 s gap

Outage 1 of 5, path 0 (the 20 Mbit, 20 ms path), at +1200 s from `run_start` (1798761148.4 to 1798761178.4, 30 s). Ping timeline (1 s interval, `ping.log`):

| t after the outage start | event |
|---|---|
| -1 to +4.3 s | replies continue; RTT moves from ~50 ms to ~85 ms at +1.3 s (traffic is on path 1, whose RTT is ~80 ms); reply at +4.3 s is icmp_seq 1205 |
| +4.3 to +8.4 s | **no reply**: icmp_seq 1206, 1207, 1208 lost, 4.1 s gap |
| +8.4 s | icmp_seq 1209 answered (85.9 ms); replies every second from then on |

The client's `[DIAG]` line shows `np_act` dropping from 2 to 1 at client time 1252.2 s, about +5.8 s after the outage start, and the delivered goodput climbing back from 0.2 to 3.4 Mbit/s over the next 1 to 2 s. So the stall sits between the path-0 outage and the engine dropping the dead path; the gap ends when traffic runs on path 1 alone. The other four single-path outages: path 1 at +2400 s no gap over 1.5 s (1.0 s = ping interval), path 0 at +3600 s same (1.1 s), path 1 at +4800 s one 2.0 s gap at +0 to +2 s, path 0 at +6000 s two adjacent 2.0 s gaps (+0.6 to +4.7 s). RTT after the outage ends: median 47 to 70 ms, max 105 to 138 ms, no later stall.

Against history: v0.2.0 Realtime max 2.3 s and Auto max 2.9 s in the baseline; soak-02 (v0.2.0 engine, 4 h) had one 3.8 s single-path gap in eleven (path 0, fourth outage, 3.1 s in 0.1.0), and `docs/known-limits.md` states "a path failure can stall traffic for up to about 4 s" (1.2 to 2.6 s with an outage in eleven at 3.1 to 3.8 s). The 4.1 s here is a path-0 first-outage gap, just above that recorded tail (3.8 s), in 1 of 5 Realtime outages; the Auto leg of the same run had a max of 1.4 s in 5. It is the "path-failure stall" item under "After 0.3" in `docs/direction.md`. One run: this shows that the known tail can occur in a 5-outage Realtime leg and exceed the limit; it does not show that 0.3 made the stall worse (Auto is better, Realtime's other four gaps are 1.0 to 2.0 s, at or below the baseline's values). The rule does not allow a rerun to average it away; a rerun is allowed only when traced to the harness, and nothing in `events.tsv`, `pressure.tsv` (CPU some max 8.0 %) or the schedule points to one.

## Clause 9 (RSS), Realtime

Scorer row: FAIL, client#2 +28.9 % (13.5 -> 17.4 MiB), server -16.1 % (37.1 -> 31.1 MiB), client#1 not measurable, fds 15->15. Baseline under the same rule: server +44.2 %, client#2 +47.1 %, fds 15->15. The baseline also failed this clause, so it is judged by the four comparisons of the rule.

| item | process | 0.3.0 | baseline | reading |
|---|---|---|---|---|
| fd rule | all | 15->15 | 15->15 | holds |
| 2 plateau (median last 30 min) | server | 31.08 MiB | 23.5 | **WORSE** (+7.6) |
| | client#2 | 17.44 | 20.8 | BETTER |
| | client#1 (max sampled) | 34.5 | 19.1 | **WORSE** |
| 3 tail growth, last fault-free 1170 s (n = 115, first 6 vs last 6) | server | 31.08 -> 31.08, +0.00 % | +0.02 % | holds |
| | client#2 | 17.44 -> 17.44, +0.02 % | +0.04 % | holds |
| 4 scorer growth | server | -16.1 % | +44.2 % | BETTER |
| | client#2 | +28.9 % | +47.1 % | BETTER |

(`tailrss.py` run on both runs; last fault end +6078 s, `run_end` +7248 s in both.)

So Realtime RSS is WORSE (items 2), not FAIL: the tail is flat (item 3 holds) and the fd rule holds.

Shape (`samples.tsv`, 10 s samples; `memtools/rt_traj.py`): the server sat at 14-15 MiB to +2400 s, then **rose to 40.4 MiB within 11 s of the second single-path outage's start** (path 1 at +2400 s; client#1 16.0 -> 34.5 MiB at the same moment), held 40.8 MiB to the client kill at +3240 s, fell to 37.1 MiB (+3244 s) and 31.1 MiB (+3515 s), and stayed at 31.1 MiB for the last 3700 s. Client#2 (started at +3240 s) rose 11.7 -> 14.8 MiB by +3900 s, stepped +1.2 MiB at +4800 s (path-1 outage) and +1.2 MiB at +5414 s (second both-path outage) to 17.4, flat after. Steps table at both-path outages (`steps.py`, MiB, medians 60 s before / [end+60, +120] s after):

| role | k | 0.3.0 before | after | step | baseline before | after | step |
|---|---|---|---|---|---|---|---|
| server | 1 | 15.24 | 14.99 | -0.25 | 16.17 | 16.67 | +0.50 |
| server | 2 | 31.08 | 31.08 | +0.00 | 23.48 | 23.48 | +0.00 |
| client | 1 | 14.98 | 16.02 | +1.04 | 18.00 | 18.04 | +0.03 |
| client | 2 | 16.25 | 17.36 | +1.11 | 15.74 | 20.47 | +4.73 |

The server's and client#1's high-water is therefore not at a both-path outage in this leg: it is a one-time 25 MiB (server) and 18 MiB (client#1) rise at a single-path-1 outage, at once in both processes and released only partly (server 40.8 -> 31.1 after the client restart). Every both-path step is small (at most +1.1 MiB). The baseline Realtime leg had its step at the second both-path outage. Whether the +25 MiB at the path-1 outage repeats (a ratchet) or is a bounded first-fault high-water mark cannot be settled by one leg; the rule's escalation is the leak-test schedule (`soak.sh --hint auto --duration 7200 --both-only 600`, and a single-path-outage variant for this event), at the owner's call. Bound by structure: the receiver buffers are capped by the in-flight ceiling N x knee = 4096 symbols (`memory-analysis.md` section 3), so 25 MiB in 11 s is within what a both-dark or path-loss burst can park, but that analysis was done for Auto's both-path case and was not repeated for this Realtime event.

## Memory analysis summary (Auto, host reading; `memory-analysis.md`)

Reported only; it changes no verdict above. `tailrss.py` treats both runs alike (same schedule to the second, same sample cadence, same tail window of 1160 s and n = 115). The Auto server tail +0.22 % is one +64 KiB step; v0.2.0's own recorded spread already includes a 164 KiB step (soak-02 client#2, +0.80 %). The Auto plateau excess (+3.0 MiB, server only) is bounded by the n = 1 baseline; with soak-02 vs soak-03 (same binary) differing by 1.5 MiB in the server, it is not shown inside or outside v0.2.0's spread. Both-path steps move between outages within one binary (leak leg 1: -1.07 to +5.52 MiB across 11 identical outages). The new 0.3 structures (per-flow order, delivery price ledger, TUN drain threads) are all bounded by the same in-flight ceiling or by fixed sizes; none was found that could hold +3 MiB unbounded.

## What goes to the owner

- FAIL, Realtime clause 2: 4.1 s single-path gap (1 of 5, the first, path 0), limit 3 s; the known "path-failure stall" tail (3.8 s in soak-02), not a regression in Auto (max 1.4 s). Decision: block the 0.3.0 release on it, or release with the known limit restated (known-limits: "up to about 4 s" becomes "up to about 4 s, 4.1 s seen").
- FAIL by the literal rule, Auto RSS item 3 (+0.22 % against +0.00 %, one 64 KiB step); the owner's call whether a block.
- WORSE list: Auto server plateau 27.99 vs 25.0 MiB and scorer growth +69.2 % vs +40.1 %; Realtime server plateau 31.08 vs 23.5 and client#1 max 34.5 vs 19.1 (one +25 MiB event at the path-1 outage, +2400 s); Realtime content share 99.49 % vs 99.80 % (99.99 % vs 100.00 % outside fault windows, consistent with the delivery price giving up late resends); Realtime held load 12.6 vs 17.8 Mbit/s.
- BETTER: Auto gaps 1.4 vs 2.9 s, recoveries, short flows, content delay both legs (Realtime p50 29 vs 89 ms), Realtime short flows p50 1.38 vs 3.91 s.
- The rule's escalation for WORSE RSS is the leak-test schedule on the candidate; not run here.
