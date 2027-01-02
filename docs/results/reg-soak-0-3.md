# Release soak 0.3: verdict rule (written before any soak run)

Status: registered 2026-12-30, before the first soak run of the 0.3 release candidate. It adds no clause, no constant and no clamp to `tools/soak/score.py`. Every number below is either a scorer constant (source named) or a reading of the v0.2.0 baseline run (`docs/results/soak-v020-baseline.md`, data `soak-v020-baseline/run/`), so "no worse" is measured against a recorded run and not against a new bound.

## Run

- Candidate: the release commit (branch `release-0.3.0` after change (c) and the proof, version 0.3.0, CI green on the exact tree); release binary built as CI builds it; `raptorpath --version` and sha256 recorded in the write-up.
- Command, identical to the baseline except the binary: `tools/soak/soak.sh --legs auto,realtime --duration 14400 --content-udp 600` on VM1, scorer from the release commit (the first-complete-fault-cycle RSS baseline is already in it). Same schedule as the baseline: per leg 7200 s, 5 single-path outages (30 s), 2 both-path outages (20 s), 1 client SIGKILL + restart, 600 pps content row (12 segments), held 18 Mbit/s load, 120 s saturation. A run with a different schedule, a failed harness (`soak exit rc=2`, no `run_end`) or a host under CPU pressure that the pressure INFO row shows is not a verdict: rerun it, say so.
- One run is one verdict. A rerun after a "worse" or FAIL reading is not a second chance to average; it is allowed only when the reading is traced to the harness (as with the 2026-12-22 flow-loop bug), and both runs are reported.
- The baseline is re-scored with the same `score.py` at the release commit, from its recorded data, and the table in the write-up is printed from that re-score where data exist (`ping.log`, content segments and iperf logs were not copied, so those rows use the values in `soak-v020-baseline.md`).

## Two kinds of reading

- **FAIL**: a scorer clause fails, or a clause that the baseline passed fails. Blocks the release; goes to the owner.
- **WORSE**: every clause passes (or the clause is one the baseline also failed, RSS only) but a compared value lies outside the baseline's recorded values for the same leg. Does not block by itself; goes to the owner as one list with both numbers, before tagging. Nothing is rounded or given a tolerance: a tolerance is a constant without provenance.
- **SAME or BETTER**: inside the baseline's recorded range or better.

The verdict is "no worse than the v0.2.0 baseline" when no clause FAILs that the baseline passed and the RSS comparison below holds. Any WORSE row is listed even then.

## Per clause

Thresholds: scorer constants, provenance `docs/derivations/reg-rel-soak.md` §4 (3 s, 5 s, 10 s, 99 %, 20 %, fd slack) unless stated. Baseline values per leg (Auto / Realtime) from `soak-v020-baseline.md`.

| # | clause (score.py) | gate (FAIL when) | comparison (WORSE when) | baseline values |
|---|---|---|---|---|
| 1 | hint reached the engine; sampled pids are the engine; no panic and both alive at the end; routes and resolv.conf restored | any FAIL (reg-rel-soak §4.1, 4.7) | not compared, pass or fail | all PASS in both legs |
| 2 | single-path outage: ping gap | any gap over 3 s (§4.2, the acceptance test of the intake law, not to be relaxed) | the leg's largest gap above the baseline's largest of the same leg | Auto 1.6, 1.3, 2.9, 1.3, 2.3 s (max 2.9); Realtime 2.3, 1.2, 1.8, 1.1, 2.2 s (max 2.3) |
| 3 | both-paths outage: carries again | first reply later than 5 s after restore (§4.3) | any value above the baseline's largest of the same leg | Auto 0.5, 1.1 s; Realtime 0.4, 0.6 s |
| 4 | client restart: carries again | later than 10 s after the restart (§4.4) | above the baseline's value | 1.4 s, both legs |
| 5 | short flows, Auto leg | complete rate under 99 % (§4.5) | any incomplete flow (baseline 100 %), or p50 or p99 above the baseline's | 715/715, p50 3.80 s, p99 7.14 s |
| 5b | short flows, Realtime leg: the TCP cost, not a clause (owner 2026-12-27, `score.py` docstring) | none | completion under 100 %, or p50 or p99 above the baseline's: reported as a change of the known limit "TCP inside Realtime", for the owner; not a block | 716/716, p50 3.91 s, p99 9.85 s |
| 6 | content row produced data | no segment produced data | not compared | PASS (12 segments) |
| 7 | content delivered share (INFO row; no clause) | none | overall share below the baseline's of the same leg, or any loss outside the fault windows (baseline 100 %) | Auto 99.53 %, Realtime 99.80 %; outside fault windows 100 % both |
| 8 | content one-way delay (INFO row; no clause) | none | p50 or p95 above the baseline's of the same leg, read on the same field of the row | Auto 130 / 313 ms, Realtime 89 / 256 ms |
| 9 | RSS growth and fd stability | see below | see below | see below |

Notes on 7 and 8. They are INFO in the scorer, so there is no gate and nothing new is made one; the comparison is the baseline's own numbers. Reorder is reported and not judged: the baseline had 0, and at Realtime 0.3 releases each packet as it arrives (H = 0, ADR-0097), so a nonzero Realtime reorder is the intended behaviour and is printed beside the share. Auto reorder above 0 is WORSE (baseline 0, H = infinity there as before). ERROR lines: the baseline had 16/17, all uni-stream accept errors at session end; a new distinct ERROR message is listed (no gate, as in the scorer).

## RSS (clause 9)

Why not the raw clause alone. The baseline FAILs the 20 % clause in both legs, also under the first-complete-fault-cycle baseline (Auto server +40.1 %, client#2 +82.0 %; Realtime server +44.2 %, client#2 +47.1 %; client#1 not measurable in both), because RSS steps up at each both-path outage (+1800 s and +5400 s of each leg) and the leg holds only two of them (`leak-test.md`: on main with 11 outages the steps shrink to 0 and RSS plateaus, a bounded high-water mark, not a ratchet; one binary, 11 outages). The clause and its 20 % stay as they are, printed and gated by the scorer; it is not weakened, rescaled or re-based for this run. Because the baseline fails it for the same cause, the release verdict reads the clause together with three comparisons, all against the baseline's recorded numbers and all computed from `samples.tsv` with the scorer's own functions (AVG_N = 6, medians):

1. **Clause result.** If the scorer's RSS row PASSes in a leg, that leg is SAME or BETTER on RSS and 2 and 3 are reported only. If it FAILs, the leg is judged on 2 and 3 and on the fd part (a failing fd rule, `fds a->b` in the FAIL text, is a FAIL, never excused by the comparison: baseline fds 15->15).
2. **Plateau, per process: median RSS of the last 30 min of the leg is no higher than the baseline's of the same leg and role.** Baseline: Auto server 25.0 MiB, client#2 25.6; Realtime server 23.5, client#2 20.8. The plateau is the level the process settles at, so it answers "how much memory does the machine keep" without the baseline-point question. Client#1 (killed at about +3240 s, not measurable under the first-cycle rule) is compared on its maximum sampled RSS: baseline Auto 21.0 MiB, Realtime 19.1.
3. **Step pattern: flat after the last fault.** From 10 s after the last fault's end to `run_end` (baseline: about 1170 s, Auto and Realtime), the median of the first 6 samples against the median of the last 6 of each incarnation must show growth no larger than the baseline's tail growth: +0.00 % (Auto server, client#2), +0.02 % (Realtime server), +0.04 % (Realtime client#2). In words: RSS rises only at fault windows and not between them, as in the baseline. The baseline figures come from a throwaway helper over `samples.tsv` and `events.tsv` (scratchpad `release/tailrss.py`, the scorer's `incarnations` and `med_at`); the write-up reruns it on both runs and prints the numbers.
4. **Growth under the scorer's first-cycle rule, per process, no higher than the baseline's under the same rule** (Auto server +40.1 %, client#2 +82.0 %; Realtime server +44.2 %, client#2 +47.1 %; client#2's baseline is its own start, so it counts its warm-up in both runs and the comparison is like for like). This is the same figure the scorer prints; the 20 % clause is its limit and the baseline value is the "no worse" bound where that limit is exceeded in both.

Verdict on RSS: SAME or BETTER when the clause passes, or fails with 2, 3 and 4 holding for every process and the fd rule intact. WORSE when 2 or 4 is exceeded: the list for the owner carries the steps table (per both-path outage and role, medians 60 s before and [end+60, +120] s after, `evidence/leak/steps.py`) beside the baseline's, and the escalation, if the owner wants it, is the leak-test schedule on the candidate (`soak.sh --hint auto --duration 7200 --both-only 600`, 11 both-path outages, with and without the content row), whose reading rule is in `docs/results/leak-test.md` (steps shrink to 0 and plateau reached = bounded). FAIL when 3 fails (RSS still rising in the final fault-free interval: the evidence of a leak the baseline did not show) or the fd rule fails.

## What is not claimed

- One run against one baseline run, each leg with 5 single-path outages: a value inside the baseline's range is "no worse than what the baseline showed", not a statistical equivalence. The baseline's own spread across runs is known only from soak-02 and soak-03 (single-path gaps 1.2-2.2 s with one 3.8 s tail in soak-02); a candidate gap between 2.9 s and 3 s is WORSE but passing.
- The 20 % limit, AVG_N, the 600 s fault spacing and the 3/5/10 s windows keep their recorded provenance state (`reg-rel-soak.md` §4; the 20 % limit and AVG_N are recorded debt, UNDERIVED, not new). This rule makes no number from the candidate's own run into a bound.
- The soak is a regression check of the real kernel tunnel under faults. It says nothing about the proof's cells; the proof verdict (`reg-triangle-proof.md`) and this verdict are independent and both go into CHANGELOG 0.3.0.

## Addendum 2027-01-02: the verdict rule for the re-soak (written before any re-soak row)

Status: registered 2027-01-02, before the re-soak of the release candidate that carries the path-stall fix (branch `fix-path-stall`, merged to main). The first soak (`soak-0-3.md`, candidate df7ca01e) stands as recorded. The owner's decision is in `docs/direction.md`, "Owner decision on the 0.3.0 re-soak rule (2027-01-02)": the re-soak passes if every check v0.2.0 passed still passes, file descriptors stay flat, and the memory tail is within v0.2.0's own recorded tails. This addendum adds no scorer clause; the three changed readings below are taken from recorded data, and nothing in them is a bound made from the re-soak's own run.

Run: same command, schedule and scorer as above (`tools/soak/soak.sh --legs auto,realtime --duration 14400 --content-udp 600` on VM1, scorer from the candidate tree), one run, one verdict. The first-soak rules for a valid run and for reruns (harness fault only) hold.

### FAIL (blocks; goes to the owner)

A clause that v0.2.0's baseline passed now fails, or a fd or tail reading outside v0.2.0's record:

1. Clause 1 (hint reached the engine, sampled pids, no panic, both alive, routes and resolv.conf restored), in either leg.
2. Clause 2, a single-path outage ping gap over 3 s, in either leg (baseline max 2.9 s Auto, 2.3 s Realtime).
3. Clause 3, both-path recovery over 5 s; clause 4, client restart recovery over 10 s.
4. Clause 5 (Auto short flows under 99 % complete); clause 6 (content row produced no data). Realtime 5b stays a report (TCP cost), as in the frozen rule.
5. Any crash or panic (no `run_end`, a dead process, a panic line).
6. File descriptors not flat: the scorer's fd rule (`fds a->b`, a != b beyond its slack). Baseline: 15->15 in both legs.
7. Memory tail above v0.2.0's largest recorded tail: in any process, the growth of the median of the first 6 against the last 6 samples of its final fault-free interval (from 10 s after the last fault's end to `run_end`, n = 6 each end, `release/tailrss.py` with the scorer's `incarnations` and `med_at`) is above **+0.80 %**. Source of the bound: the largest final-fault-free-interval growth of any recorded v0.2.0 run, soak-02 client#2, +0.80 % (21.44 -> 21.61 MiB, three steps of 176 KiB in all, the largest +164 KiB, n = 113, tail 1160 s). It was recomputed for this addendum from `raptorpath-evidence/release/soak-02-vm2/{events,samples}.tsv` with the scorer's functions (the same definitions as `memtools/spread.py`). The other v0.2.0 tails: soak-02 server +0.02 %, soak-03 +0.00 % (both), baseline Auto +0.00 % (both processes), baseline Realtime +0.02 % / +0.04 % (`soak-v020-baseline/run`). The first 0.3 soak read Auto server +0.22 %, client#2 +0.02 %, Realtime +0.00 % / +0.02 % (`soak-0-3.md`). The owner declared the bound (direction.md); its provenance is v0.2.0's own largest recorded tail, stated here, and it is not rounded or given a margin.

### ACCEPTED AS DESIGNED (reported with the number; not a block)

Each is listed in `docs/known-limits.md` (2027-01-02) and reported in the re-soak write-up with its number next to the baseline's:

- **Realtime content delivered share below the baseline's.** Baseline 99.80 % overall, 100.00 % outside fault windows (`soak-v020-baseline.md`); first soak 99.49 % / 99.99 % (`soak-0-3.md`). Source: the delivery price, Realtime's λ = 124 (ADR-0099) gives up late resends. Reorder at Realtime above 0 is intended (H = 0, ADR-0097) and is reported, not judged. Auto share and reorder stay as the frozen rule (below the baseline's, or any reorder above 0, is WORSE).
- **Memory plateaus above the baseline's** (item 2 of the RSS rule; baseline Auto server 25.0 MiB, Realtime server 23.5, client#1 max 21.0 / 19.1). Bounded, by the leak test of the soaked binary: the plateau settles at 20.9 MiB (content) and 15.4 (no content) on 11 both-path outages, flat after the last fault (`soak-0-3.md`, "Leak test"; data `raptorpath-evidence/release/soak-0-3/leak/`). The scorer-growth item 4 of the RSS rule is reported with the same reading. The RSS tail (item 3) is NOT covered by this acceptance: it is FAIL item 7. The fd rule is NOT covered either.
- **TCP held inside Realtime below the baseline's.** The held 18 Mbit/s flow outside fault windows: baseline 17.8 Mbit/s (99 %), first soak 12.6 (70 %) (`soak-0-3.md`); on the forwarded rig 17.4 -> 11.8 Mbit/s, 68 % of v0.2.0's (`rt-tcp-seats.md`, arm M against V). Source: the price of λ = 124 and H = 0, which together hold the cost (`rt-tcp-seats.md`, Reading 2; removing both recovers 96 %). The Realtime short-flow row (5b) stays reported.

### Everything else

As the frozen rule above: WORSE rows are listed for the owner with both numbers and do not block by themselves, SAME and BETTER are reported. The re-soak reading is printed beside the first soak's and the baseline's.

### Scoring commands (run from the candidate tree, data copied to `raptorpath-evidence/release/soak-0-3-resoak/`)

- `python tools/soak/score.py` per leg, as the soak driver ran it (its `score.txt`).
- Tail and plateau: `python tailrss.py <run dir>` (`release/tailrss.py`: scorer `read_events`, `read_samples`, `incarnations`, `med_at`; tail from last fault end + 10 s), and `memtools/spread.py <tools/soak> <leg dirs>` for plateau, max and steps.
- fds: the scorer's RSS/fd row and `samples.tsv`.
