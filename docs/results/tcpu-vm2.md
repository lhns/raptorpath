# tcpu: scheduling seat or drain-loop seat? (result, VM2, B = fix-tun-blocking-drain 0eedeab2)

Registration: `reg-tcpu.md` (frozen 2026-12-27 16:09 UTC, rule unchanged). Data: `tcpu-vm2/` (50 rows; Auto 36, Bulk 14; scrubbed).
Raw analyzer output: `auto.out`, `bulk2.out`. Analyzer: `../tcpu/tcpu_an.py`; table script `../tcpu/tab.py`.
Session: chain s1 rc=0, CHAIN-DONE 19:49 UTC, run1 DRIVER-DONE; binary sha256 a800967a...51f2 on all 50 rows.

## Verdict (registered rule, as written)

| Cell | primary rows | primary episodes | sched | drain | verdict |
|---|---|---|---|---|---|
| Auto H 85.7 | 5 of 36 | 4 | 2 | 2 | TIE, UNDER-POWERED (4 of 30) |
| Bulk H 66.9 | 5 of 14 | 19 | 6 | 13 | DRAIN (13 of 19), UNDER-POWERED (19 of 30) |

Session verdict: none closes. Neither cell reaches the 30 primary episodes the rule requires; no rows were added (rule). Bulk leans drain, Auto is a tie on 4 episodes.
The cause is the stall split: 31 of 36 Auto rows and 9 of 14 Bulk rows have at least one zero-goodput second in the loaded window (median 4 s Auto, 5 s Bulk, max 27 s),
so VM2 spent most rows in the saturated regime the registration excluded. Row goodput was median 62.8 (Auto, rate 85.7) and 51.0 (Bulk, rate 66.9) Mbit/s, min 45.0 / 44.3.
This is a predicted risk of the smoke (section 5), larger than the 1-in-2 stall rate used to size n.

## Witnesses
All 50 rows pass: tun_read_tid found, trace overrun/dropped events 0, clock drift under 1 ms (about 2-17 us), sched.txt covers the loaded window,
sampler median samples/s >= 1000 (about 1120-1170), tun-read in client witness. Void rows: 0. `chan_full` = 0 on every row (no episode flagged).
Missed sampler ms share in the loaded window: median 0.17 (Auto), 0.14 (Bulk); "missed ms in the a6 window" is reported per episode below/in the out files.

## Wait distribution of tun-read (per-row medians, loaded window)
| Cell | wait p50 | wait p99.9 | wait max | drops/row (median) |
|---|---|---|---|---|
| Auto | 81 us | 10.2 ms | 44.9 ms | 18 |
| Bulk | 76.5 us | 9.7 ms | 55.8 ms | 130.5 |

(prediction P1 said "most waits tens of us": confirmed for p50; but the tail is ms-scale and drops sit in it.)

## Primary episodes (rows with zero zero-goodput seconds)
Columns: row, drops, fill_ms, W_e ms, longest sleep ms, on-CPU ms in window, missed sampler ms in a6 window, class.

### Auto H 85.7 (4 episodes)
| row | drops | fill_ms | W_e | sleep | run | missed | class |
|---|---|---|---|---|---|---|---|
| pass29 | 206 | 7.83 | 0.00 | 9.15 | 0.00 | 2 | drain |
| pass35 | 32 | 7.04 | 7.30 | 0.62 | 0.08 | 2 | sched |
| pass35 | 79 | 28.04 | 7.11 | 0.00 | 10.03 | 1 | drain |
| pass35 | 82 | 9.49 | 10.51 | 0.00 | 0.12 | 2 | sched |

### Bulk H 66.9 (19 episodes)
| row | drops | fill_ms | W_e | sleep | run | missed | class |
|---|---|---|---|---|---|---|---|
| pass37 | 25 | 12.40 | 6.53 | 0.00 | 5.54 | 1 | drain |
| pass37 | 61 | 4.98 | 3.71 | 0.04 | 1.64 | 0 | drain |
| pass38 | 57 | 5.95 | 5.28 | 1.07 | 0.78 | 0 | drain |
| pass38 | 36 | 9.15 | 8.78 | 0.16 | 1.23 | 2 | drain |
| pass38 | 81 | 10.56 | 5.79 | 1.47 | 3.66 | 5 | drain |
| pass38 | 20 | 12.88 | 8.35 | 2.81 | 0.95 | 0 | drain |
| pass38 | 80 | 5.65 | 7.13 | 0.12 | 0.41 | 0 | sched |
| pass40 | 35 | 11.11 | 13.00 | 0.00 | 0.74 | 3 | sched |
| pass40 | 111 | 7.87 | 9.19 | 0.00 | 0.80 | 0 | sched |
| pass40 | 25 | 10.79 | 10.71 | 1.44 | 0.29 | 2 | drain |
| pass40 | 56 | 11.63 | 14.02 | 0.00 | 0.75 | 2 | sched |
| pass43 | 319 | 8.52 | 5.65 | 0.00 | 1.34 | 0 | drain |
| pass43 | 119 | 7.46 | 141.24 | 0.00 | 0.00 | 5 | sched |
| pass43 | 9 | 9.20 | 7.75 | 0.89 | 1.64 | 2 | drain |
| pass43 | 3 | 15.96 | 9.76 | 38.36 | 1.10 | 2 | drain |
| pass45 | 9 | 17.24 | 7.35 | 0.79 | 5.44 | 0 | drain |
| pass45 | 42 | 12.71 | 7.95 | 2.43 | 2.47 | 1 | drain |
| pass45 | 35 | 9.04 | 10.83 | 0.00 | 0.00 | 0 | sched |
| pass45 | 71 | 12.50 | 7.72 | 1.61 | 0.37 | 1 | drain |

Drop-weighted share in the scheduling class: Auto 114/399 (29 %), Bulk 436/1194 (37 %).

## Secondary episodes (stall rows; outside the verdict)
| Cell | episodes | sched | drain | drops in sched | fill_ms p50 | W_e p50 |
|---|---|---|---|---|---|---|
| Auto | 24 | 5 | 19 | 259/1201 | 9.6 | 8.1 |
| Bulk | 20 | 6 | 14 | 667/1136 | 10.9 | 8.9 |

Pooled with primary (not the rule): Auto 7 sched / 21 drain of 28; Bulk 12 sched / 27 drain of 39. Same direction as the primary, still not the registered measure.

## What the data says beyond the class counts (read-out, not the rule)
- Under the frozen rule the fill_ms are long here (median ~10 ms, 5-28 ms), because VM2 at these rates delivers only ~50 packets/ms into the ring, not the 5-6 ms of tdseat's VM1.
  With a 10 ms fill the threshold is high; the reader's waits are close to it: median W_e/fill is 0.79 (Auto) and 0.83 (Bulk), 86 % / 95 % of episodes have W_e >= half the fill time.
  So "drain" by the rule is mostly "the reader waited a long time, just not quite as long as the ring took to fill". The registration's binary reading (reader waited >= fill: yes/no) is therefore knife-edge on this VM, and the P2 read-out (reader mostly on-CPU or asleep in the window) does NOT hold: in the drain class the reader was mostly in a run-queue wait of 5-9 ms.
- A ms-scale wait of tun-read is present in almost every drop episode (p99.9 about 10 ms per row, max 45-56 ms), which is a scheduling signature. It is at the same time too short in most episodes to clear the registered bar alone. The two readings (CPU contention plus a loop that does not catch up after a wait) are not separated by this rule.
- VM2 under load is saturated (CPU 97-99 % in stall rows per the smoke), so this is a measurement of a CPU-starved machine; VM1 (tdseat) had no stalls. The seat question for VM1-like conditions is not answered here.

## Implication for the fix (per the registered mapping)
- The registered rule gives no verdict (both cells under-powered). By its text neither SCHED_FIFO at sched_get_priority_min nor "read until EAGAIN with a non-blocking fd" is closed by this session.
- Direction only: Bulk is 13/19 drain (primary) and 27/39 drain pooled, so the drain loop is favored; but the waits in drain-class episodes are 0.6-1.0 of the fill time, so a drain-loop fix alone (no scheduling help) would leave episodes whose wait is only slightly under the fill time. Both forms are still live.
- To power a verdict: a clean-row regime is needed (VM1, or VM2 without the stalls), 30+ primary episodes per cell. Rows are not added in this session per the rule; a new registration would be needed.

## Analyzer changes (tcpu_an.py)
- Added the registered witnesses that were missing: a row is void on trace overrun/dropped events, clock drift >= 1 ms, sched.txt not covering the loaded window, sampler median < 1000 samples/s, or no tun-read in the client witness; it also prints `samples_per_s_median`. No row was voided.
- Per-episode output sanity-checked on the data: fill_ms 1.6-28 ms (the 1.6 ms is the 404-drop stall-start episode in pass1, secondary), W_e and episode counts plausible, episodes counted once (merged by the 40 ms gap).
- Not changed: class, window, definitions.

## Clean-up
VM2: `~/tcpu` removed; no raptorpath, no iperf, no rp-* netns, tracing instances empty.
