# quinn-proto 0.11.19 bump: VM2 session result (2026-12-21)

Registration: `docs/results/reg-quinn-bump.md` (written before the first scored row, unchanged). Data, scripts and per-session
tables: `evidence\release\quinn-bump-vm2\` (scrubbed: user, host and home path replaced; grep for them prints 0). All arms of
every comparison ran on VM2 only.

## Verdict

**Merge class: SAME on auto; DOMINATES on realtime by the rule (one unpredicted row, SH23); no rail broken; no row LOSES.
Outage: the bump removes the PTO stall at D = 2 and 4 s, as predicted; at D = 8 s it does not show a gain (see below).
rho < 1: no collapse on either arm.** Nothing here is a TRADE.

## Arms

- M = github main `cf1d2bfb` (engine tree identical to `09747aec`), sha256 `3698d1393a77...` (the same sha as the
  previous VM2 session's main seat, so the build reproduces); binary embeds quinn-proto-0.11.14.
- B = `dep-quinn-proto-0.11.19` `0791ed77`, sha256 `0b7140bf9a7f...`; binary embeds quinn-proto-0.11.19.
- Both built on VM2 in fresh target dirs with `--locked` (`vm-meta.txt`). Every cell: the arm shas read back from the
  scored cells are exactly these two (`agg-s*.md`, "arm witness").
- Sessions (each far under 5 h, on-VM timeout 17400 + waiter): s1 = outage + rho < 1 + O1 (64 cells), s2 = core auto
  (48), s3 = core realtime (48), plus the unscored 4-cell smoke (deleted from the score). No ABORT in any driver log.

## (a) One-way server->client outage (n = 4 per arm, auto), `agg-s1.md`, `outage.tsv`

Stall = restore to first data-size arrival at the server (s).

| row | arm | mean | max | per cell |
|---|---|---|---|---|
| OW2 | M | 0.857 | 1.249 | 1.25 0.75 0.19 1.25 |
| OW2 | B | 0.202 | 0.382 | 0.38 0.13 0.28 0.02 |
| OW4 | M | 0.946 | 1.574 | 1.57 0.81 0.91 0.49 |
| OW4 | B | 0.089 | 0.129 | 0.03 0.12 0.09 0.13 |
| OW8 | M | 0.177 | 0.282 | 0.11 0.28 0.28 0.04 |
| OW8 | B | 0.278 | 0.596 | 0.04 0.29 0.60 0.19 |

- Prediction (B below M at OW4 and OW8; B max <= 1.3 s everywhere; B stall does not grow with D): B max is 0.60 s, never
  above 2.0 s, no growth with D. OW2 and OW4 hold clearly: M's PTO stall (0.49-1.57 s, n_after_1s often 0) is gone in B
  (0.02-0.38 s). Main's OW4 mean here is 0.95 s, below the earlier 1.67 s (n = 3 there, phase-dependent).
- **OW8 does not support the "B below M" half of the prediction**: M 0.177 against B 0.278 (one B cell 0.60 s). At 8 s
  dark both arms kill the leg and rejoin in every cell (rejoin `[RJ]` lines, deaths >= 1), so the resume goes through the
  rejoin machinery and not through quinn's PTO/ACK path; the ACK-bundling fix does not apply there. n = 4 cannot separate
  0.18 from 0.28. Reported as a falsifier of the registered OW8 line, not as a regression (goodput 20.36 vs 20.09 Mbit/s,
  all cells resumed within 0.6 s).
- Goodput over the 120 s rows is unchanged (OW2 21.19/20.91, OW4 20.62/20.64).

## (b) Core rows, n = 6 per arm, S topology (`agg-s2.md`, `agg-s3.md`)

| preset | row | goodput M / B | g | ping p50 M / B | d | dU>0 | rails | class |
|---|---|---|---|---|---|---|---|---|
| auto | U2 | 17.76 / 17.74 | 0.999 | 72 / 72 | 0.997 | 3/6 | ok | SAME |
| auto | H23 | 22.27 / 22.39 | 1.005 | 220 / 209 | 0.950 | 3/6 | ok | SAME |
| auto | D4 | 21.36 / 21.29 | 0.997 | 225 / 234 | 1.039 | 2/6 | ok | SAME |
| auto | R1 | 21.24 / 21.51 | 1.013 | 224 / 229 | 1.026 | 3/6 | ok | SAME |
| realtime | U2 | 16.97 / 17.11 | 1.009 | 77 / 76 | 0.990 | 3/6 | ok | SAME |
| realtime | H23 | 17.10 / 16.89 | 0.988 | 161 / 123 | 0.765 | 5/6 | ok | **DOMINATES** |
| realtime | D4 | 16.03 / 16.44 | 1.026 | 101 / 100 | 0.992 | 4/6 | ok | SAME |
| realtime | R1 | 15.83 / 16.23 | 1.025 | 98 / 98 | 1.009 | 3/6 | ok | SAME |

Preset verdicts by the registered rule: auto SAME, realtime DOMINATES. All rails intact (goodput >= 0.95x, ping <= 1.25x).
Prediction (SAME everywhere) holds on 7 of 8 rows. Realtime H23 is the one miss in the favourable direction; it is driven
by ping scatter, not a mechanism I can name: realtime H23 pings are 90-201 ms on B and 112-187 ms on M with no ordering
by pass (pass 5 reverses it), and the dU sign test 5/6 is carried by large dU values from a ping-dominated delta of 50.
Treat it as noise-limited, not as a bump benefit; auto H23 (same row, d 0.95) does not repeat it.
b1/b3 (first second): auto b1 B/M 0.90 (U2), 0.91, 0.72, 1.19 (the pre-existing first-second spread of this rig; reported only).

Drop-log witness: on all 8 core rows `[HOFF] qdisc`, `ld`, `ldr` are 0 on both arms. As registered this means "no
spurious drops" and is not an execution witness for the eviction replay. The witness is row O1 (below).

## (c) rho < 1 (`--window-reliable=false` on both ends, n = 4 per arm; warning "window_reliable = false, rho < 1" present in both logs)

| preset | row | goodput per cell M | B | g | d | collapsed M / B |
|---|---|---|---|---|---|---|
| auto N=2 | D4 | 16.8 16.5 19.0 18.5 | 19.5 16.6 19.6 16.0 | 1.014 | 1.002 | 0/4, 0/4 |
| auto N=2 | R1 | 16.8 16.9 17.1 18.4 | 17.0 16.3 15.9 18.5 | 0.977 | 0.934 | 0/4, 0/4 |
| realtime N=2 | D4 | 13.8 13.3 14.2 13.1 | 12.5 13.6 13.9 14.0 | 0.990 | 0.979 | 0/4, 0/4 |
| realtime N=1 (LR, 2 Mbit/s) | LR | 1.2 x4 | 1.2 1.3 1.2 1.2 | 1.030 | 0.941 | 0/4, 0/4 |

No cell of either arm collapsed (no run of >= 10 s near-zero intervals, none below half the M median). The two sim flips
(`auto_rlt1_n2_c2`, `realtime_rlt1_n1_c2`, 60 s limit) are NOT reproduced on this rig: the VM links are not the c2 (5 ms)
regime, so this neither confirms nor refutes the sim reading; it shows the rho < 1 rows on the 20+10 soak topology and the
2 Mbit/s single path behave the same on both arms (falsifier not met). The rig cannot set c2's 5 ms regime or N = 1 at
100 Mbit/s; the owner reading of the two flips remains open.

## (d) Drop-log witness, O1 (path 0 dark both ways 30 s, auto, n = 4 per arm)

Sum over cells, client / server: M qdisc 1470 / 1954, ld 1458 / 1954, ldr 0 / 0; B qdisc 1362 / 1694, ld 1356 / 1693,
ldr 0 / 0. The eviction gauge fires on both arms and the drop log tracks it to within 0.1-0.8 % with ldr = 0 on the bump:
the drop-log accounting executes on 0.11.19 on real hardware (matches the in-repo stress). Goodput not scored.

## Open

- OW8: stall not better under the bump (rejoin-dominated); n = 4.
- Realtime H23 DOMINATES is unpredicted and noise-shaped; no mechanism claimed.
- The two rho < 1 sim flips stay unread on VM (rig cannot form those cells).
- Not run: Bulk preset, H and jitter links (not in the registration).
- VM2 left idle: no raptorpath, no rp-* netns, no lock, `~/qb` removed (root-owned files removed with sudo).
