# Release soak 0.3.0, re-soak of the release candidate with the path-stall fix (VM1, 2027-01-02)

Rule: `docs/results/reg-soak-0-3.md` including its "Addendum 2027-01-02" (the re-soak rule, registered before this run; owner decision in `docs/direction.md`). Baseline: `docs/results/soak-v020-baseline.md`. First soak: `docs/results/soak-0-3.md` (candidate `df7ca01e`, which stands as recorded).

Binary: release candidate `release-0.3.0` at `6f12b6af` (CI `ci` and `binid` green on it), built on VM1 from that tree, `raptorpath 0.3.0`, sha256 `fa78d55c476b...fb43` (full hash in both legs' `meta.txt`; `[DPRICE] lambda=inf` at Auto, `lambda=124` at Realtime in the score witnesses). Command: `soak.sh --legs auto,realtime --duration 14400 --content-udp 600`, chain start 2027-01-02T03:25:47Z, `soak exit rc=1` 07:36:11Z, CHAIN-DONE (rc=1 is the scorer's FAIL on the raw RSS clause, not a crash).

Valid run by the rule: same schedule as the baseline (per leg 7200 s, 5 single-path outages, 2 both-path outages, 1 client restart, 12 content segments, held 18 Mbit/s load, 120 s saturation); host CPU pressure max 3.4 % (Auto) and 7.3 % (Realtime); no harness fault; both processes alive at the end of both legs, no panic. One run, one verdict.

Data: `raptorpath-evidence/release/soak-0-3-resoak/` (`auto/`, `realtime/` with score, events, samples, flows, ping, pressure, iperf-sat; `score.txt`, `legs.log`, `chain.log`, `tail-spread.txt`, helper scripts in `memtools/`). Server, client and diag logs and the content payloads were not copied (16 ERROR lines per leg, 3 distinct, all "uni stream accept error", same family as the baseline's; no panic line).

## Verdict by the addendum

**PASS.** No FAIL item of the addendum holds:

1. Clause 1 passes in both legs. 2. Clause 2: every single-path gap is at most 2.2 s (limit 3 s). 3. Clause 3 (0.7 s and 0.3 s at most, limit 5 s) and clause 4 (1.4 s, limit 10 s). 4. Clause 5 (Auto 717/717, 100 %) and clause 6 pass; Realtime 5b is 716/716. 5. No crash, panic or dead process, `run_end` present. 6. File descriptors 15 -> 15 in every process of both legs. 7. Memory tail: the largest final fault-free tail growth is +0.18 % (Auto server), against the bound +0.80 %.

The scorer's own RESULT line is FAIL in both legs, on "RSS growth and fd stability" alone, because the 20 % growth clause fails as it did in the v0.2.0 baseline; the addendum does not count that raw clause (the fd half and the tail decide). Every other scorer line passes.

ACCEPTED AS DESIGNED, each with its number below: Realtime content share below the baseline's; memory plateaus above the baseline's (Realtime); Realtime held TCP below the baseline's.

## Clause table, Auto leg

| # | clause | re-soak | first soak | baseline | reading |
|---|---|---|---|---|---|
| 1 | hint, pids, alive, restored | PASS, lambda=inf | PASS | PASS | same |
| 2 | single-path gap (limit 3 s) | 1.2, 1.1, 1.1, 1.1, 2.2 s (max 2.2) | max 1.4 | max 2.9 | BETTER than baseline |
| 3 | both-path recover (5 s) | 0.5, 0.7 s | 0.4, 0.7 | 0.5, 1.1 | BETTER |
| 4 | client restart (10 s) | 1.4 s | 1.4 | 1.4 | SAME |
| 5 | short flows | 717/717, p50 2.86 s, p99 5.58 s | 716/716, 2.85, 5.72 | 715/715, 3.80, 7.14 | BETTER |
| 6 | content produced data | PASS | PASS | PASS | same |
| 7 | content share overall / outside faults; reorder | 99.56 % / 100.00 %; 0 | 99.53 % / 100 %; 0 | 99.53 % / 100 %; 0 | SAME or BETTER |
| 8 | content delay p50 / p95 | 107 / 252 ms | 107 / 243 | 130 / 313 | BETTER |
| 9 | fds | 15 -> 15 | 15 -> 15 | 15 -> 15 | holds |

Held 18 Mbit/s load outside fault windows: 17.9 Mbit/s (100 %). Resources: server CPU mean 36.5 %, RSS max 24.0 MiB; client CPU mean 39.2 %, RSS max 21.3 MiB.

## Clause table, Realtime leg

| # | clause | re-soak | first soak | baseline | reading |
|---|---|---|---|---|---|
| 1 | hint, pids, alive, restored | PASS, lambda=124 | PASS | PASS | same |
| 2 | single-path gap (limit 3 s) | 2.0, 2.0, 2.1, 1.1, 1.3 s (max 2.1) | 4.1 (FAIL), 1.0, 1.1, 2.0, 2.0 | 2.3, 1.2, 1.8, 1.1, 2.2 (max 2.3) | BETTER than baseline; the first soak's 4.1 s does not recur |
| 3 | both-path recover (5 s) | 0.2, 0.3 s | 0.2, 0.3 | 0.4, 0.6 | BETTER |
| 4 | client restart (10 s) | 1.4 s | 1.4 | 1.4 | SAME |
| 5b | short flows (TCP cost, not a clause) | 716/716, p50 1.32 s, p99 5.09 s | 716/716, 1.38, 6.09 | 716/716, 3.91, 9.85 | BETTER |
| 6 | content produced data | PASS | PASS | PASS | same |
| 7 | content share overall / outside faults | 99.43 % / 99.99 % | 99.49 % / 99.99 % | 99.80 % / 100.00 % | below baseline, ACCEPTED (delivery price lambda = 124) |
| 7 | reorder | 18.088 % (766 461) | 18.225 % | 0 | intended (H = 0, ADR-0097), reported |
| 8 | content delay p50 / p95 | 28 / 71 ms | 29 / 71 | 89 / 256 | BETTER |
| 9 | fds | 15 -> 15 | 15 -> 15 | 15 -> 15 | holds |

Realtime single-path gaps, explicitly: all five at most 2.1 s, none near the 3 s limit; baseline 1.1-2.3 s. The 4.1 s gap of the first soak (candidate `df7ca01e`, before the path-stall fix) did not occur in this run; 10 single-path outages in the two legs of the re-soak ranged 1.1-2.2 s. One run of five per leg: this shows the gap is back inside the baseline's range, not that the tail is gone (soak-02's 3.8 s was one in eleven).

Held 18 Mbit/s load outside fault windows: 12.5 Mbit/s (69 % of its rate), baseline 17.8 (99 %), first soak 12.6 (70 %): ACCEPTED (price of lambda = 124 with H = 0, `docs/results/rt-tcp-seats.md`). Against Auto in the same run: flow time p50 0.46x, p99 0.91x, held-load goodput 0.69x. Ping under the held load p50 52 / p95 103 ms; under saturation p50 74 / p95 139 (baseline 112 / 153). Resources: server CPU mean 47.5 %, RSS max 38.3 MiB (baseline 23.5); client CPU 46.9 %, RSS max 28.9 MiB.

## Memory (clause 9)

Raw scorer clause (first-complete-fault-cycle baseline, 20 % limit): FAIL in both legs, as in the baseline: Auto server +36.7 %, client#2 +39.2 %; Realtime server +67.9 %, client#2 +116.7 %; client#1 not measurable. Baseline under the same rule: Auto +40.1 % / +82.0 %, Realtime +44.2 % / +47.1 %. Not a FAIL under the addendum.

| item | process | re-soak | baseline | first soak | reading |
|---|---|---|---|---|---|
| fd rule | all | 15 -> 15 | 15 -> 15 | 15 -> 15 | holds |
| tail growth (final fault-free 1170 s, n = 115, first 6 vs last 6; FAIL above +0.80 %) | Auto server | 23.99 -> 24.04 MiB, **+0.18 %** | +0.00 % | +0.22 % | inside the bound |
| | Auto client#2 | 20.39 -> 20.39, +0.00 % | +0.00 % | +0.02 % | inside |
| | Realtime server | 38.25 -> 38.25, +0.00 % | +0.02 % | +0.00 % | inside |
| | Realtime client#2 | 28.92 -> 28.92, +0.01 % | +0.04 % | +0.02 % | inside |
| plateau (median last 30 min) | Auto server | 24.04 MiB | 25.0 | 27.99 | below the baseline |
| | Auto client#2 | 20.39 | 25.6 | 25.50 | below |
| | Auto client#1 (max) | 19.57 | 21.0 | 19.89 | below |
| | Realtime server | 38.25 | 23.5 | 31.08 | above: ACCEPTED |
| | Realtime client#2 | 28.92 | 20.8 | 17.44 | above: ACCEPTED |
| | Realtime client#1 (max) | 22.99 | 19.1 | 34.5 | above: ACCEPTED |
| scorer growth | Auto server / client#2 | +36.7 % / +39.2 % | +40.1 % / +82.0 % | +69.2 % / +75.1 % | at or below baseline |
| | Realtime server / client#2 | +67.9 % / +116.7 % | +44.2 % / +47.1 % | -16.1 % / +28.9 % | above: ACCEPTED (plateau reading) |

Last fault end +6078 s, `run_end` +7248 s in both legs (`tail-spread.txt`, from `tailrss.py` and `memtools/spread.py`, the scorer's `incarnations` and `med_at`). The Auto server tail is one step of about 50 KiB; the bound +0.80 % is v0.2.0's own largest recorded tail (soak-02 client#2).

Shape (`samples.tsv`, medians per 600 s, MiB). Auto server 15.6 to 15.9 until +1800 s, 17.8 to +5400 s, then 24.0 to the end (the step is at the second both-path outage); client#2 15.0 to 15.7, 20.9 after +5400 s, 20.4 from +6000 s. Realtime server 14.4 to +600 s, 20.6 at +1200 s (path-0 outage), 25.0 then 22.9 (+2400 s path-1 outage and the client kill), 38.2 from +4800 s (path-1 outage), flat to the end; client#2 13.9, 15.5, 27.8 at +4800 s, 28.9 flat. So Realtime memory rises in steps at single-path outages (three of the five: +6, +4 and +15 MiB on the server), not at both-path outages (steps 0.01 MiB there), not at the last single-path outage (+6000 s, no step), and not in the tail. The first soak showed one +25 MiB step at its first path-1 outage. The leak test (first soak) covered both-path outages and Auto only; a single-path-outage leak schedule at Realtime has not been run. The tail criterion is met, the plateau is above the baseline's (accepted), and whether the Realtime high-water stops rising with more single-path outages is open (below).

## What goes to the owner

Nothing blocks. For the record:

- ACCEPTED, with numbers: Realtime content share 99.43 % overall / 99.99 % outside faults (baseline 99.80 / 100.00); Realtime held TCP 12.5 Mbit/s, 69 % (baseline 17.8); Realtime memory plateau server 38.3, client#2 28.9 MiB (baseline 23.5, 20.8) with scorer growth +67.9 % / +116.7 %.
- Open, not a block: the Realtime high-water rose at three of five single-path outages in this run (server 14 -> 38 MiB) and not at the last; no single-path leak schedule exists, so "bounded" for Realtime rests on the flat tail and on the last outage showing no step.
- BETTER than the baseline: Auto plateaus and growth, all outage gaps, recoveries, short flows in both legs, content delay in both legs.
