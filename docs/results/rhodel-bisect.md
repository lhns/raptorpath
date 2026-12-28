# Result: bisect of the rt2 Realtime delay effect (registration `reg-rhodel-bisect.md`, FROZEN 2026-12-28T03:24Z, rule unchanged)

Session: VM1, `BUILD-DONE`, `SMOKE-OK` 04:50Z, `s1 rc=0` 08:23Z, `CHAIN-DONE`. 72 scored rows (36 per block, 12 per arm), all `rc=0 ARMWIT=ok`, 0 VOID.
Rows: `rhodel-bisect\run\` (scrubbed, 0 grep hits). Scorer `bisect\score.py`; extra gauges `bisect\ana\agg.py` (inner TCP, client log lines, netem backlog, CPU threads).
Arms: A = main `f8e4e0e2`; B1 = A + the tick-format `[GIVEUP-L]` gauge (`6ea5b370`); B2 = A + the rho < 1 seat deletion (`a2254d5f`).

## Verdict: H1 holds. B1 (the gauge commit) carries the content-delay effect in both blocks; B2 (the deletion) is an identity.

Per the frozen table: block 2 B1 outside and positive, B2 inside -> "H1 holds"; block 1 resolves in the same direction (B1 outside, B2 inside; B1 - A = +0.059 against rt2's whole +0.041).
Reading for the coordinator: the seat deletion 0555c6da is cleared as an identity at Realtime H. The delay difference of `rho-seat-delete` against main is
the removal of main's per-entry diag writes in `serve_gaps` (what 2e41ae81 replaced by one line per tick), a `--diag 1` measurement artefact of main, not a seat cost.
Follow-up (own change and registration): why per-entry writes keep the client out of the high-queue state (leading candidate: the stale-entry walk in `serve_gaps`).

VM-state check: A block 2 d_mean 28.0 ms (ln 3.330) against rt2's A 29.2 ms (ln 3.376): consistent.

## Block 2 (named point, no config), n = 12 per arm, band95 = max(own, registered)

| metric | A | B1 | B2 | B1-A | B2-A | B1-B2 |
|---|---|---|---|---|---|---|
| content ln d_mean | 3.3295 | 3.9239 | 3.3383 | +0.594 (band 0.163, OUT) | +0.009 (in) | +0.586 (OUT) |
| d_mean ms | 28.0 | 52.0 | 28.2 | +24.1 (band 7.7, OUT) | +0.2 (band 1.6, in) | +23.8 OUT |
| d_p95 ms | 47.1 | 127.9 | 44.9 | +80.7 (band 21.0, OUT) | -2.3 (band 3.0, in) | OUT |
| reorder (pkts) | 6705 | 16456 | 6934 | +9752 (band 2813, OUT) | +230 (in) | OUT |
| lost | 0.17 | 1.17 | 0.00 | +1.0 (band 0.75, OUT) | in | OUT |
| content ln gp | 3.934 | 4.159 | 3.989 | +0.225 (band 0.135, OUT) | +0.055 (in) | +0.170 OUT |
| inner TCP goodput Mbit/s (sd) | 52.0 (9.7) | 64.4 (7.3) | 54.5 (7.8) | +12.4 | +2.5 | +9.9 |
| sigma | 1.0000 | 1.0000 | 1.0000 | 0 | 0 | 0 (degenerate, saturated, no information) |

Gauges (mean per arm; B1 predicted: A_x +25 ms, walk ~10x):

| gauge | A | B1 | B2 |
|---|---|---|---|
| receiver A_x p0 / p1 ms | 8.5 / 5.1 | 28.5 / 27.3 (+20 / +22) | 8.2 / 3.9 |
| symbols on p1 (n) | 216 k | 368 k | 231 k |
| client gap seqs walked (`mpr seqs=`, M) | 3.5 | 24.6 (7.0x A) | 3.0 |
| netem backlog kB rpc0 / rpc1 / rps0 / rps1 | 192 / 82 / 38 / 65 | 337 / 129 / 82 / 160 | 207 / 90 / 41 / 68 |
| zero-goodput s per row | 7.2 | 3.6 | 6.7 |
| client log lines per row (per-seq give-up lines; `[DIAG]` ~554 in all arms) | 1.11 M (1.10 M) | 7.1 k (466 tick lines) | 1.23 M (1.23 M) |
| CPU, threads jiffies window client / server total | 11.9 k / 11.8 k | 15.3 k / 18.0 k (+29% / +53%) | 12.8 k / 12.6 k |
| CPU max worker client / server | 1614 / 1531 | 1975 / 2176 | 1733 / 1562 |
| CPU tun read+write client / server | 1068 / 1714 | 1458 / 2679 | 1144 / 1845 |

B1's extra delay sits where rt2 put it: in the receiver's A_x on both paths with a deeper netem queue on every qdisc (rpc0 +76%, rps1 +146%). B1 also carries more throughput
(inner TCP +24%, content gp +0.22 ln) and more CPU: it is the deeper-queue, higher-throughput state. It is not a pure delay loss; the U/rail reading is for the coordinator (B1 vs A is outside the Realtime delay rail, 1.81x against 1.129x; B2 vs A is SAME).

## Block 1 (order_hold_s = inf), n = 12 per arm

| metric | A | B1 | B2 | B1-A | B2-A | B1-B2 |
|---|---|---|---|---|---|---|
| content ln d_mean | 3.5609 | 3.6202 | 3.5549 | +0.059 (band 0.034, OUT) | -0.006 (band 0.027, in) | +0.065 (OUT) |
| d_mean ms | 35.2 | 37.4 | 35.0 | +2.2 (band 1.3, OUT) | -0.2 (in) | OUT |
| d_p95 ms | 54.8 | 63.9 | 53.6 | +9.1 (band 5.4, OUT) | -1.2 (in) | OUT |
| reorder | 0 | 0 | 0 | 0 | 0 | 0 |
| content ln gp | 4.166 | 4.177 | 4.139 | +0.012 (band 0.038, in) | -0.027 (in) | +0.039 (band 0.038, marginal OUT) |
| inner TCP Mbit/s | 64.5 | 65.2 | 62.8 | +0.7 | -1.7 | +2.5 |
| lost | 2.7 | 3.8 | 3.0 | in | in | in |

Gauges: A_x p0 / p1 ms 9.9 / 6.5, 11.4 / 9.3, 9.6 / 6.2 (A, B1, B2); walked 4.3 M, 6.4 M, 3.9 M; netem backlog kB (rpc0/rpc1/rps0/rps1) A 251/108/46/78, B1 268/119/53/94, B2 240/108/47/82;
zero-goodput s 0 in all; PAWSEstab 0 (witness); client lines per row A 1.07 M, B1 7.2 k, B2 0.98 M; CPU client / server A 13.1 k / 12.9 k, B1 13.1 k / 13.3 k, B2 12.8 k / 12.6 k (no CPU effect at H = inf).
Block 1 resolved (one commit, B1, carries more than 0.027 of rt2's +0.041; observed +0.059). The effect is smaller at H = inf, as in rt2; gauges move with B1 in the same direction.

## Open
- The 10 s delay time course (`ana\ts.py`) was not rerun for this verdict; the arm gap is already visible in A_x, netem backlog and gap-seq counts.
- Mechanism of why per-entry writes (A, B2) keep the receiver out of the deep-queue state is not decided here (candidate: stale-entry walk in `serve_gaps`, which makes the client slow enough in A/B2 to act as a pacer; B1's 7.0x gap-seq walk and +29%/+53% CPU suggest B1 runs the machine faster, not slower). Own change and registration.
