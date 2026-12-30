# iw10-blockers: cc-iw10-v4 CI red + cold start (2026-12-22, host/Docker only)

Arms: M = main 50ed8ac9, I = cc-iw10-v4 0dd74cfc (both quinn-proto 0.11.19). Docker rust:1-slim-bookworm, `--cfg tokio_unstable`,
CI's `cargo test` profile, fresh target volumes (deleted). Test-only scratch knobs and seams, never pushed; diffs kept as
`evidence\release\iw10-blockers\scratch-iw.diff` and `scratch-main.diff`. Data: `evidence\release\iw10-blockers\` (sweep-ibi, sweep-ibm,
trace-ibi3, trace-ibm3, trace-ibi4). No test bound, seed or k was changed.

## Verdicts

1. **sim_resend_rules: a real regression, but in the feedback lane, not in the data sender's resend path.** Under IW10 the
   receiver's gap-report lane on the slow leg is held by its own 10-packet initial window. Reports on that leg then arrive
   up to 110 ms late, so the snapshot-order law rejects them as stale. The data sender judges nothing about k for 48-65 ms.
   Giving only the receiver side a 200-packet initial window removes the effect.
2. **sim_shed_reach: the brief's premise is wrong. This is not the rlt1 stall, and not a regression.** The test fails
   exactly when the transfer completes (`client_ok` at about 2.6 s). It reads the frontier from the last periodic `[DIAG]`
   tick, which in a completing run comes before the tail. Completion rate: M 3/25, I 6/25 (Fisher p about 0.46).
3. **Cold start: the per-row 3 s miss is noise at n = 6.** Two VM sessions agree on a small lean on H21/H22, about 5-10 %
   at 3 s, gone by 10 s.

## 1. sim_resend_rules `a_lost_resend_is_redetected_like_an_original_auto`

### All three k cells (`RS_K` runs one k per test run, so an early failure hides nothing)

| arm | k | result (line 123 = per-flight bound) |
|---|---|---|
| M | 2000 | all bounds hold (gaps 63/61/60 ms vs bounds 73/103/71 ms); rc 101 only at line 162, the summed `pt > 0` witness, which the single-k knob breaks (this cell's pt is 0; the full test sums pt = 0+1+2) |
| M | 2500, 3000 | pass (pt 1, 2) |
| I | 2000 | **fail**: flight 2 (resend, path 0, 605 ms) -> next 665 ms: 60.0 ms vs bound 36.8 ms |
| I | 2500 | **fail**: flight 1 (resend, path 0, 617 ms) -> 694 ms: 77.0 vs 44.5 ms |
| I | 3000 | **fail**: flight 1 (resend, path 0, 711 ms) -> 764 ms: 53.0 vs 38.0 ms |

So IW10 fails all three cells (CI showed only the first, because the test stops at its first failing assertion). Every
failure is a lost resend on the fast leg (path 0). pt_resend is 0 in every I cell.

### The 60 ms (I, k = 2000, drops = 3; `trace-ibi3/rs/auto_k2000_d3.log`)

- **Not a window-blocked data sender.** Sources keep leaving on both paths (`ev=src`, 5 ms bins 600-620 ms: 50/41, 20/38,
  18/38, 18/37 on p0/p1). Data keeps arriving at the receiver on both legs, about 20 symbols per 5 ms on each.
- **Not a PTO wait.** The flight at 665 ms is a judge firing on a gap report (`ev=judge ... time=1 ... t_us=665000`).
- **Not the 20-gap cap.** k = 2000 is the receiver's frontier (`ev=frontier next=2000` at 636 ms), so it is the first gap
  of every report (`ev=gapack ... ne=2000`).
- **What happens:**
  - Until 617 ms, reports arrive on path 0 every 2 ms and are judged (`ev=batch path=0 stale=0`). The time threshold for
    k's flight at 605 ms is 26.8 ms, so k ripens at about 632 ms.
  - From 615 ms the receiver sends its advertising acks on path 1. It sends a gap report on the leg the triggering data
    arrived on, with one 2 ms rate limit shared by both legs, and path-1 arrivals win the slot (`ev=rxack` p0/p1 per 5 ms:
    0/3, 0/2, 0/3, ...).
  - Path-1 reports arrive late. Return delay, receiver generation to sender arrival, matched by `ne` (`ev=rxack` against
    `ev=gapack`):

    | report generated at | return delay |
    |---|---|
    | 468-504 ms | 26 ms |
    | 507 ms | 35 ms |
    | 511 ms | 57 ms |
    | 514 ms | 88 ms |
    | 517-531 ms | 99-110 ms |
    | 685 ms | 26 ms again; it rises again from 739 ms |

    On M the path-1 return delay is 26 ms throughout.
  - So the reports arriving between 602 and 662 ms carry `ne` = 1898..2000, older than the snapshot `V*` folded from the
    path-0 reports. Every one is `ev=batch path=1 stale=1`, and `judged_gaps` returns nothing (`net/snapver.rs`
    snapshot-order law, `sender_phases.rs:307`).
  - Neither loss channel judges k from 617 to 665 ms. The first fresh path-1 report (665 ms) finds the flight ripe and
    resends.
- **The other two cells show the same report silence after the lost resend:** k = 2500, 629 -> 694 ms (65 ms); k = 3000,
  711 -> 764 ms (53 ms). M's silences are at most 28 ms (`evidence\release\iw10-blockers\` logs; summary in this section's data).

### Why the path-1 report lane is late: the receiver's own 10-packet window

- **The lane is cwnd- or pacer-limited on I and not on M.** Report RTT on path 1 (`rtt_us` of `ev=gapack`) is 154-175 ms
  on I at 600-660 ms, against 52 ms on M. The receiver-side `[HOFF]` (server, path 1) reads `app_limited=0.375`, `win`
  331 kB at t = 1.0 s on I (path 0: `win=23341`, about 2·W_init). On M both paths read `app_limited=1.000` and `win` about
  479 kB.
- **Experiment.** I tree plus a scratch env that gives only the server (receiver) connection a 200-packet initial window
  (`SCRATCH_SRV_IW=200`; `scratch-iw.diff`, `trace-ibi4`). Witness: server `win` 479 kB on both paths, `app_limited=1.000`,
  and path-1 return delay 26.0 ms mean and max over 958 reports. Results:
  - k = 2000 passes every bound, pt = 2.
  - k = 3000 passes every bound (rc 101 is the single-k witness at line 162 again).
  - k = 2500 misses by 0.27 ms: flight 2 on path 1, 90.0 vs 89.7 ms. In that cell the path-1 time threshold is inflated
    to about 80 ms by the sender's own Startup queue on path 1, and the miss comes from a 22 ms report silence
    (719 -> 741 ms) of the kind M also has (20-28 ms). That is the knife edge the test header already describes, not this
    mechanism.
- **The quinn-proto half is a hypothesis, not tested.** The brief reports IW10 passing on 0.11.14. On 0.11.19 the data
  sender's QUIC ACK frames for the receiver's packets ride in its data packets, at most once per RTT + max_ack_delay, so
  they wait behind path 1's forward queue. That would slow the clock that releases the receiver lane's 24 kB window. I did
  not build IW10 on 0.11.14.
- **A second effect the bound hides.** Path-1 queueing inflates the time threshold: the original flight's 119 ms gap
  passes its 132.9 ms bound only because thr read 122.9 ms on a 52 ms path.

### Verdict and fix proposal (not built)

This is a real regression of IW10 + 0.11.19 on the multipath feedback loop, not a window-size-specific expectation of the
test. The data sender is not blocked. The receiver's report stream is an app-limited sender held at about 2·W_init by the
IW10 law, `held W = max(2·W_init − one ACK event, T(2.885))`, and its reports outlive the snapshot order. The test's
derivation states the assumption that breaks: SLACK covers "the receiver's gap-report cadence while data flows (2 ms)".
That holds only if the lane carrying the reports is not itself queued.

Each fix touches a law, so each is formula-first and an owner decision, not a fix branch:

- **(a) Placement law for gap reports.** Send the gap report on the live leg with the smallest return delay, or on both
  legs, instead of the arrival leg. One continuous rule, no mode bit.
- **(b) Give the report lane its own W_init reading.** For example, size the receiver connection's initial window from
  the report rate it must carry. This is a new law term needing a paper derivation.
- **(c) Bound the report stream's offered rate.** For example, the per-message ack merge and 64-range SACK size, so that
  it stays under 2·W_init per RTT.

(a) is the smallest and does not touch the W_init law. Each needs a red test first: the I tree at k = 2000/2500/3000 is one
already.

## 2. sim_shed_reach `frontier_passes_every_shed_paced`: 25-seed sweep (seeds 42, 1..24)

Method: `SR_SEED` overrides `paced()`'s seed and `SR_OUT` keeps the log; otherwise the test is as shipped. Per-seed lines
are in `sweep-ibm/sr-summary.txt` and `sweep-ibi/sr-summary.txt`.

| arm | test fails | outcome of failing seeds | outcome of passing seeds |
|---|---|---|---|
| M | 3/25 (seeds 2, 19, 23) | `client_ok` at 2.6-3.6 s | `virtual_limit` (40 s), frontier = src = 12147 |
| I | 6/25 (seeds 42, 3, 9, 22, 23, 24) | `client_ok` at about 2.6 s | `virtual_limit`, frontier = src |

- **The failure signature is completion, not a stall.** In every failing run the object completes, and the assertion's
  `final_cum_ack` (12040, 12042, 11991, ...) is the data sender's last `[DIAG]` tick. On I seed 42 that tick is t = 2.5 s
  with `infl=115`, and the run ends at 2.59 s, before the next tick. The sender's final books are fully resolved:
  `[ACCT] ... final=1` reads S_sent 12147 = A 11341 + H 234 + E 572, O_serv 0. Every shed seq up to the tick had been
  passed ("0 never passed" on seed 42).
- **The passing runs are the ones that never complete.** The ρ < 1 object misses a chunk, the run idles to the 40 s limit,
  and the frontier is long past every hole.
- **So the earlier reading** ("frontier stopped at 12 040, virtual_limit, rec-evict-blocker-unresolved") does not match
  this data: the default seed now completes on I and stalls on M. It is not the bump-flips stall signature (frozen cum,
  infl 0, run to the limit).
- **Rate.** 3/25 vs 6/25 completions differ by no more than the draw (Fisher p about 0.46), so this is not a regression.
  IW10 changed which seeds complete.
- **The test defect, for the owner (not changed here).** The assertion reads a periodic sample that is cut off when the run
  ends by completing. It should read the frontier at the end, for example `[ACCT-RX]` final or `[ACCT] final=1`
  A + H + E = S_sent. Alternatively, a completion should count as frontier passed, since `perf::server` acks only a fully
  received object.

## 3. Cold start (from `iw10-v4-vm2/cells-core.tsv`; scripts `iw10-blockers/cold.py`, `cold2.py`)

First 3 s goodput, per pass I/M, with I > M count and a sign-flip permutation p (n = 6). M CV is main's pass-to-pass
spread. MvM is the range of main-vs-main ratios over every 3-vs-3 split of main's own passes.

| row | per pass I/M | I>M | ratio of means | perm p | M CV | MvM |
|---|---|---|---|---|---|---|
| U2 | 1.05 .96 1.12 1.02 1.56 .95 | 4/6 | 1.077 | 0.28 | 0.19 | 0.76-1.15 |
| H20 | 1.05 .69 .96 1.02 1.45 1.02 | 4/6 | 0.997 | 0.72 | 0.20 | 0.77-1.21 |
| H21 | .94 .96 1.05 .92 .53 1.12 | 2/6 | 0.909 | 0.47 | 0.08 | 0.94-1.16 |
| H22 | .73 .96 1.14 .77 .79 .86 | 1/6 | 0.863 | 0.09 | 0.10 | 0.92-1.16 |
| H23 | .98 .98 .93 1.26 .94 1.12 | 2/6 | 1.024 | 0.62 | 0.14 | 0.88-1.21 |
| H24 | .86 1.00 1.31 1.28 1.00 .85 | 3/6 | 1.028 | 0.69 | 0.15 | 0.81-1.22 |
| D4 | 1.68 1.23 1.00 2.00 .83 1.43 | 4/6 | 1.230 | 0.12 | 0.39 | 0.55-1.52 |
| R1 | .74 1.37 .58 1.24 .92 .71 | 2/6 | 0.883 | 0.38 | 0.17 | 0.85-1.28 |
| all | | 22/48 (sign p 0.67) | geo 1.006 | | | |

- **Other windows.** First 1 s: 18 up / 25 down / 5 ties (sign p 0.36), geometric mean 0.939. First 10 s: 28/48 up, 1.027.
  Arm order within a pass has no effect (26/48, 1.036).
- **No single row is significant.** The best is H22 at p 0.09, and with 8 rows about one row at p ≤ 0.1 is chance.
  - H21's 0.909 rests on one pass at 0.53; without it the row reads about 1.00.
  - R1's 0.883 lies inside main's own split range.
  - H22's 0.863 sits just below main's range.
- **Pooled, the 3 s figure is flat** (1.006): the pooled clause holds.
- **Across both VM sessions (iw10-vm1 on 0.11.14 and this one), H21 and H22 lean down at 3 s.** Each has 2 up / 9 down /
  1 tie (sign p about 0.065 each; 4/22 together, p about 0.004 before multiplicity). Other rows change sign between
  sessions. First 1 s leans down in both sessions (vm1 12/23, v4 18/25).
- **Verdict.** At n = 6 the per-row miss cannot be told from noise. A small real cost of about 5-10 % at 3 s on H21/H22
  is plausible: IW10 has slower first rounds than the old 200-packet burst, and the cost is gone by 10 s (H21 0.976,
  H22 0.950). Resolving 5 % per row would need about n ≥ 15 per row at main's CV of 0.08-0.10. Whether the 0.95 per-row
  3 s clause is the right gate is the owner's call.

## Cleanup
Containers dc-ib*, volumes dctarget-ibi and dctarget-ibm, worktrees evidence\wt-ibi and evidence\wt-ibm, and local branches
scratch-ib-iw and scratch-ib-main are removed. Nothing was pushed or committed.
