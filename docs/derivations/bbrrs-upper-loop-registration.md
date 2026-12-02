# bbr_rs window hole: a loop upper bound for the ProbeBw window — registration (2026-12-02, before any run)

Node `cc-fix-bbrrs-loaded-floor`. Simulator only (`cc_sim`), branch `bbrrs-std5` from
`bbrrs-std4` (d100abf0). Every candidate is a `#[cfg(test)]` switch in `Rev`; the shipped
code path does not change. Background: the diagnosis (§6b, §7b, §13, §14), the sweep
registration (14d8f42d) and the control/oracle registration (ca55c3de).

Why a fix round: `reg-bbrrs-alone.md` §9 point 6 allows one when the oracle shows headroom.
It does: the constant window W = k·L·2(d + j), k = 1.0–1.1, fills every one of the 20 cells
(min epoch fill/f ≥ 0.98) at about half of default's one-way delay.

## 1. The requirement and why v1 misses it

**Sentence.** A backlogged link stays busy iff the window holds the bytes of the loop at
the link rate with the bottleneck queue empty, plus the ACK-aggregation slack:

    W ≥ L·R_ld + A                                            (1)

R_ld is the send-to-releasing-ACK time with no standing queue; on an order-kept FIFO with
per-direction jitter ±j it approaches 2(d + j). The oracle confirms (1): k = 1.0–1.1 of
L·2(d + j) fills, k = 0.8 never does.

**v1 reads (1) with an assumed loop bound.** v1's W = 2·b̂·m̂ + A is b̂·R_v1 + A with
R_v1 = 2·m̂: the cwnd gain 2 is the loop allowance above the minimum (Linux
`bbr_cwnd_gain`, "to handle delayed/stretched ACKs"). The hole is exactly R_ld > 2·m̂ + A/b̂
(§6b). The default is too small where m̂ sits at the jitter floor (2(d − j) + ε) and too
large elsewhere (m̂ = m̃, 7–12 ms at c2, gives R_v1 ≈ 22 ms against R_ld ≈ 15 ms): both
from building an upper bound out of a minimum.

**The fix is an estimator, not a gain:** replace the assumed bound 2·m̂ by a measured upper
bound R̂ of the empty-queue loop.

## 2. The estimator: the drained round

A *drained round* is the span (P_d, E] that ProbeRtt already defines: P_d is the largest
sent packet number at the first event with in-flight at or below the drained window, E is
the largest sent packet number once a packet past P_d is acked; every packet in (P_d, E]
was sent at the drained window. The drained window is ≤ T(1) = b̂·m̂ ≤ L·R_ld (m̂ ≤ R_ld by
the min filter's own claim, §8.4), so the bottleneck queue the round's packets see is
empty up to the jitter's own head-of-line delay. **No standing queue can feed a sample
taken in it.**

There are two drained rounds:
- **ProbeRtt's**, once per 10 s filter period (window f·T(1), unchanged);
- **Drain's, new:** Drain already runs at W = T(1) and exits at in-flight ≤ T(1). The
  candidates hold Drain for one more clean round (P_d at that exit moment, E as above),
  still at W = T(1), and enter ProbeBw at its end. This is the epoch-1 source; without it
  every default hole (all in epoch 1, §7b) has no measurement before the first ProbeRtt at
  10 s. Cost: one loop time at fill ≈ T(1)/(L·R_ld) ≈ 0.3–1.0, i.e. ≤ 16 ms per connection
  at c2. (Variant `ub_rep_open` below measures the round without the hold, to price it.)

Per drained round the controller keeps three accumulators over the r_e samples of events
after P_d (the same samples m̃ is taken from): max, sum and count.

    R_max    = max r_e over the latest drained round                          (2a)
    R_mirror = 2·mean r_e − min r_e over the latest drained round              (2b)

R̂ is replaced (not max-accumulated) at the end of each drained round with a sample; a round
with none keeps the previous R̂. Before the first drained round, R̂ := 2·m̂ (v1's bound).
Replacement means the estimate cannot ratchet: each period's value comes from one fresh
drained round.

**(2a) is the direct upper bound;** it is the fewest moving parts (one running max, the
twin of m̃'s running min). Risk: a maximum over few samples is not an upper bound. The
20 Mbit/s d = 5 ms cells have T(1) ≈ 4–20 packets per drained round, i.e. 2–10 ACK events;
5/4/20M and 20/12/20M are where an under-read would show. The per-round event count is a
gauge (§5).

**(2b) is the outlier-robust alternative** with no constant: for a delay distribution
symmetric about its mean, 2·mean − min is the top of its support (uniform: exact). It
trades the max's single-outlier sensitivity for a model assumption: the sum of two
uniform per-direction jitters is symmetric, but head-of-line delay skews the loop time
upward, so (2b) is predicted to over-read by up to that skew. A quantile (p90, p95) was
considered and rejected: its level is a new constant with no provenance.

## 3. Three window forms (which matches the sentence)

All three keep v1's growth clamp `min(·, W + acked)` and touch only the ProbeBw target
(`rev_target`); Startup, Drain's T(1), the ProbeRtt window and the recovery floor T(1)
still read m̂.

    ub_rep:  W = min( b̂·R̂ + A,               W + acked )                    (3a)
    ub_max:  W = min( b̂·max(2·m̂, R̂) + A,     W + acked )   = 2·b̂·max(m̂, R̂/2) + A
    ub_sum:  W = min( b̂·(m̂ + max(m̂, R̂)) + A, W + acked )

- **(3a) is the sentence (1) with R_ld read as its measured upper bound.** It replaces
  v1's assumed bound; it does not stack on it.
- **ub_max** is (1) where v1 is short and v1 elsewhere. It never sits below default, so by
  construction its window and owd are ≥ default's in every epoch: it cannot meet "owd ≤
  default". Registered as the conservative form.
- **ub_sum** keeps one m̂ as "headroom" on top of an upper bound that already includes
  the loop's excess over m̂: the excess is counted twice. It does not match the sentence;
  registered because the brief names it.

Symbols (provenance):
- b̂: D1 sampler's max filter, measured (b̂ ≈ L, §7b).
- m̂: v1 10 s min filter, cited (`tcp_bbr.c`), unchanged.
- A: the port's 10-round ack-height max (v1 `extra_acked` analogue), cited; unchanged.
- r_e: the event clock loop sample (paper §8.4), cited.
- R̂: measured, (2a) or (2b) over the drained round defined above. Its window (one round
  per 10 s period) reuses `MIN_RTT_WINDOW` and ProbeRtt's round; Drain's extra round reuses
  the same (P_d, E] definition. The 2 in (2b) is the mirror of a symmetric distribution,
  not a tuned gain.
- No new constant.

**Shape check.** Linear in b̂ and in the time term (order 1 in each), units bytes,
monotone non-decreasing in b̂, R̂, A (and m̂ for ub_max/ub_sum; (3a) does not read m̂ in
ProbeBw). No δ/ρ, hint or path-count input (class A). Continuous: no comparison selects a
code path; the only state branch is "no drained round yet → R̂ = 2·m̂", an initialisation.

**Numbers before the run** (c2 100M, R_ref = 16 ms, L = 12.21 MB/s payload, A/b̂ ≈ 3.3 ms,
default's ProbeBw m̂ ≈ 10.8 ms from its median W 304 kB = L·(2m̂ + A/b̂), R̂_max ≈ 0.95–1.0
R_ref; oracle W_or = 195 kB loss off (k 1.0), 215 kB loss on (k 1.1)):

| form | W/L ms | W kB | W / W_or (off / on) | owd vs default |
|---|---|---|---|---|
| ub_rep (2a) | 18.5–19.3 | 226–236 | 1.16–1.21 / 1.05–1.10 | below (≈ 10–12 ms against 17) |
| ub_max | ≥ 24.9 (= default) | ≥ 304 | ≥ 1.56 / ≥ 1.41 | ≥ default by construction |
| ub_sum | ≈ 30 | ≈ 367 | ≈ 1.88 / 1.71 | above |

At d = 20, j = 12, 100M (R_ref 64 ms, A/b̂ ≈ 8.9 ms, default 1 134 kB = 93 ms): ub_rep ≈
70–73 ms = 1.09–1.14 × W_or (782 kB at k 1.0).

## 4. Variants run

| name | form | R̂ | Drain round held |
|---|---|---|---|
| `ub_rep` | (3a) | R_max | yes |
| `ub_max` | ub_max | R_max | yes |
| `ub_sum` | ub_sum | R_max | yes |
| `ub_mirror` | (3a) | R_mirror | yes |
| `ub_rep_open` (diagnostic) | (3a) | R_max | no: measured over the first ProbeBw round after Drain's exit, samples after P_d only |

Plus `default` in the same binary (must reproduce `full.log`'s default CO lines exactly:
the switches are inert at `Rev::default()`). The oracle rows are reused from `full.log`
(ca55c3de/d100abf0; `Cc::ConstW` is not touched).

If a candidate fails only a loss-on readout through the recovery window (bound share
gauge), a dated amendment may add one variant with the recovery floor read as b̂·R̂ before
its run. Any other change to a derivation after this commit is a dated amendment committed
before the scored run.

## 5. Cells, readouts, statistic

**Cells:** the control/oracle cells: d = 5 ms with j ∈ {2, 3, 4}; d = 20 ms with j ∈ {8, 12};
20 and 100 Mbit/s; loss off and on (GE p 1.3 %, r 50 %); limit 1000; bulk; 32 s; seeds
1..=32: 10 (d, j, rate) cells × 2 loss settings = 20 rows, the rows of the oracle run.

**Per row, per variant:** min epoch fill/f over all epochs ≥ 0.5 s at t ≥ 2 s (`minall`,
the sweep's statistic; `minfull`, epochs ≥ 5 s, printed beside it), mean goodput, min
goodput, median one-way delay (median over runs of the run median), median W (same),
median W of the last epoch, all against the oracle (first passing k: its W0 and owd from
score.out) and default.

**Gauges:**
- R̂ per drained round (ms) and its event count n (median and min per row);
- R̂ / R_ref (median per row);
- bind share: ProbeBw window computations where the new term exceeds v1's (b̂·R̂ > T(2)
  for ub_rep/ub_mirror; b̂·R̂ > 2·b̂·m̂ for ub_max; R̂ > m̂ for ub_sum);
- ratchet: per run, last-epoch median W over second-epoch median W, and last R̂ over the
  second; median per row.

**Red tests** (each per variant): planted floor (`floor_run`, fill/f ≥ 0.98, with its
witnesses); every epoch fills, seed 2, loss on; every epoch fills, seed 23, loss on (both
`every_epoch_fills`, 100 Mbit/s, with its backlog witness). The planted-floor run also
prints the bind share as its executes witness: the plant touches m̂, not R̂, so (3a)
must bind there.

**Collapse:** `c2_collapse_readouts` (c1 stale stamps: hold PASS, R2b) and
`c2_stale_collapse_readouts` (c2 stale + burst, planted and not: share(W < 0.5 BDP &
backlog) ≤ 0.05, median b̂ ≤ 1.1 × link), plus the default (non-ignored) `cc_sim` and
`bbr_rs` suites green.

## 6. Acceptance (per candidate; all must hold)

1. fill/f ≥ 0.98 on all three red tests.
2. Median owd ≤ default's median owd in every one of the 20 rows.
3. Collapse: hold PASS and R2b 0 at c1; STALEC2 share ≤ 0.05 and b̂ ≤ 1.1 × link, planted and
   not; default suites green.
4. No standing-queue ratchet: in every row, the median W and the median last-epoch W are
   ≤ 1.5 × W_or.
5. No new constant without provenance (§3 lists them; checked against the diff).

Scored beside acceptance, not part of it: min epoch fill/f ≥ 0.98 in every row (oracle
parity), mean/min goodput against default and oracle.

## 7. Predictions (scored as separate lines; the verdict is read from the data)

- **ub_rep meets acceptance.** Min fill/f ≥ 0.98 on the three red tests; owd below default
  in all 20 rows (≈ 0.55–0.75 × default); W 1.05–1.25 × W_or. Oracle parity (min fill/f ≥
  0.98) in ≥ 16 of 20 rows; the misses, if any, in the 20 Mbit/s d = 5 rows (few samples
  per drained round; median n ≤ 10 there).
- **ub_max fails 2** (owd ≥ default) and fails 4 in the d = 5, 100M rows (W ≥ 1.5 × W_or),
  while passing 1.
- **ub_sum fails 2 and 4** everywhere.
- **ub_mirror** reads R̂ above R_max (R̂/R_ref 1.0–1.3 at 100M) and meets 1–3; 4 holds.
- **ub_rep_open** fills epoch 1 too (in-flight there is ≤ T(2) + A, and a hole epoch has
  T(2) + A < L·R_ld, so the round it measures is queue-free exactly where it matters) but
  its epoch-1 W is larger in non-hole runs (queue-fed R̂ once, replaced at 10 s).
- **Bind share** on the planted-floor run ≥ 0.9 for ub_rep.
- **Default reproduces** full.log's default lines exactly.

## Amendment 1 (2026-12-02, before the scored run): which samples a drained round holds

A smoke run of the red tests (`out-ub5q`, code 936986ea) read R̂ = 40.2 ms on the c2
planted-floor run (R_ref 16 ms), and W = 564 kB, 2.9 × W_or. The per-sample dump
(`BBRGP_UBDBG`, out-ub5d) shows why: §2 took "the r_e samples of events after P_d", as m̃
does, but the events between the drain moment and the first ACK of a packet past P_d ack
packets sent **before** the drain moment, which carry the pre-drain queue. In Drain's round
they read 36.5–40.2 ms (57 of 87 events); the events acking packets past P_d read
12.5–15.9 ms. ProbeRtt's round shows the same split (43.3–45.6 ms, then 7.8–14.8 ms). For a
minimum the queued samples are harmless; for a maximum they are the whole reading.

**Correction:** a drained round's samples are the events that ack a packet past P_d
(`max_acked_packet_number > P_d`), i.e. exactly the packets of (P_d, E] that the
definition says were sent at the drained window. Nothing else in §2–§7 changes; m̃ is
untouched. The registration's acceptance, cells and predictions stand as written.

## 8. Result (2026-12-02; code 72b1adbc, scored after amendment 1)

Runs: `c2_control_oracle` with `BBRGP_RUN=3`, 6 variants × 20 rows × 32 seeds = 3 840 runs
(4 220 s, 14 threads, Docker `rust:1-slim-bookworm`). Oracle rows reused from `full.log`
(d100abf0). Scorer `tools/bbrgp/score5.py`, its output `bbrrs-upper-loop-score.txt` (beside this
doc); raw CO lines in the session scratchpad (`dk5/out-ub5r/co.log`), not committed.

**Default is inert under the switches:** 640 of 640 default runs are identical to
`full.log` (goodput, owd, W, every epoch fill).

### Summary over the 20 rows

| variant | min fill/f, all epochs / epochs ≥ 5 s | rows with min fill/f ≥ 0.98 (≥ 5 s epochs) | min goodput 100M / 20M | owd / default | max(W, last-epoch W) / W_or | rows > 1.5 |
|---|---|---|---|---|---|---|
| default | 0.303 / 0.303 | 10 | 72.71 / 18.47 | 1 | 1.38–1.75 | 14 |
| **ub_rep** | 0.910 / **0.985** | **20** | **96.61 / 19.34** | **0.59–0.99** | 1.06–**1.501** | **1 (1.501)** |
| ub_max | 0.965 / 0.985 | 20 | 96.59 / 19.35 | 0.90–1.07 | 1.42–1.76 | 14 |
| ub_sum | 0.831 / 0.995 | 20 | 96.54 / 19.30 | 1.22–1.46 | 1.68–2.06 | 20 |
| ub_mirror | 0.959 / 0.988 | 20 | 96.64 / 19.35 | 0.69–1.03 | 1.17–1.53 | 1 |
| ub_rep_open | 0.959 / 0.985 | 20 | 96.56 / 19.37 | 0.59–0.98 | 1.06–1.51 | 1 |

The oracle's own min goodput is 96.44–97.68 (100M) and 19.23–19.55 (20M). ub_rep's mean
goodput equals or exceeds default's in every row (+0.00 to +2.6 Mbit/s; the gain is the
hole rows).

**ub_rep per row** (owd ms against default; W / W_or):

| d j rate | owd off / on (default) | W/W_or off / on |
|---|---|---|
| 5 2 20 | 13.9 / 13.6 (18.5 / 18.2) | 1.32 / 1.32 |
| 5 2 100 | 11.1 / 10.8 (17.2 / 16.9) | 1.27 / 1.16 |
| 5 3 20 | 16.4 / 16.0 (19.9 / 18.7) | 1.33 / 1.34 |
| 5 3 100 | 13.0 / 12.7 (17.4 / 16.7) | 1.28 / 1.18 |
| 5 4 20 | 19.4 / 18.5 (19.5 / 20.2) | **1.501** / 1.35 |
| 5 4 100 | 14.8 / 14.2 (17.6 / 16.7) | 1.28 / 1.17 |
| 20 8 20 | 46.2 / 44.5 (68.6 / 68.1) | 1.29 / 1.18 |
| 20 8 100 | 37.3 / 36.0 (63.0 / 59.7) | 1.16 / 1.06 |
| 20 12 20 | 52.9 / 51.5 (70.4 / 68.2) | 1.29 / 1.18 |
| 20 12 100 | 43.0 / 41.5 (60.8 / 58.2) | 1.16 / 1.06 |

Gauges (ub_rep): R̂/R_ref median 0.96–1.04 in every row; per-round event count median
25–116 at 100M, 7–26 at 20M, minimum 2–5 in the 20M d = 5 rows. Ratchet: last over
second epoch median W 0.98–1.05, last over second R̂ 0.98–1.07 (no drift). Bind share
(b̂·R̂ > T(2)), row median: 0.31–0.63 in 5/3/20 and both 5/4 rate rows; 0 elsewhere
(5/2, 5/3/100 and every d = 20 row), where W sits below v1's.

### Red tests and collapse (smoke run `out-ub5r`, same code)

| test | default | ub_rep, ub_max, ub_sum, ub_mirror, ub_rep_open |
|---|---|---|
| planted floor fill/f | 0.803 RED | 0.9997 all (bind 1.000, R̂ 15.85 ms, 15.26 mirror; medW 246–317 kB) |
| seed 2 loss on, min epoch fill/f | 0.774 RED | 0.9967–0.9978 all GREEN |
| seed 23 loss on | 0.9983 | 0.9966–0.9976 all GREEN |
| c1 collapse (hold / R2b) | PASS / 0, medW 534 kB | PASS / 0 all; ub_rep medW 271 kB, minW 263 kB (BDP 250 kB) |
| c2 stale + burst share, b̂/link | 0 / 1.05 | 0 / 1.03–1.07 all, planted and not |

Default suites (936986ea, and again at the result commit with the same outcome): `cargo test --release -p raptorpath --lib transport::` 61 passed, 2 failed;
the 2 are `rcvbuf` socket tests that need an 8 MB `SO_RCVBUF` the container's
`rmem_max` does not grant (environment, not cc). All `cc_sim` and `bbr_rs` tests pass.

### Acceptance (§6), per candidate

| item | ub_rep | ub_max | ub_sum | ub_mirror | ub_rep_open |
|---|---|---|---|---|---|
| 1 red tests | PASS | PASS | PASS | PASS | PASS |
| 2 owd ≤ default, 20 rows | PASS | FAIL (13 rows) | FAIL (20) | FAIL (5/4/20 off) | PASS |
| 3 collapse | PASS | PASS | PASS | PASS | PASS |
| 4 W ≤ 1.5 W_or, 20 rows | **FAIL by 0.1 % in 1 row** (5/4/20 off: 1.5014 median, 1.5005 last epoch) | FAIL (14) | FAIL (20) | FAIL (1.53) | FAIL (1.51) |
| 5 no new constant | PASS | PASS | PASS | PASS | PASS |

**Verdict as registered: no candidate meets acceptance.** ub_rep misses item 4 in one of
20 rows by 0.1 % of the bound (W_or there is k = 1.0; default reads 1.52 in the same row,
and ub_rep's W is the lowest of every variant there). Read on the formula: at 20 Mbit/s,
d 5, j 4 the window is b̂·(R̂ + A/b̂) with R̂ ≈ 0.97·R_ref = 17.5 ms and A/b̂ ≈ 5.5 ms
(§13: A grows at low rate), so W/W_or ≈ 1.3–1.5 comes from A, which the candidate does
not touch, not from R̂. The miss is not a ratchet by the ratchet gauges. Whether item 4
reads "≤ 1.5" strictly at the third decimal is an owner ruling; this document does not
re-score it.

### Predictions (§7)

| prediction | read |
|---|---|
| ub_rep meets acceptance | **refuted** (item 4, one row, 1.5014) |
| ub_rep owd 0.55–0.75 × default | partly: inside in 9 of 20 rows (5/2/100, 5/2/20 on, 20/8, 20/12/100); 0.75–0.86 in 8 rows; 0.92–0.99 at 5/4/20 |
| ub_rep W 1.05–1.25 × W_or | partly: inside in 10 of 20 rows; 1.27–1.29 in 4 rows; 1.32–1.50 in 6 (20M d = 5, 20/12/20 off) |
| oracle parity in ≥ 16 rows | 13 on all epochs (misses: < 2 s tail epochs after the last ProbeRtt, mostly d = 20, plus one 5/4/20 seed); 20 of 20 on epochs ≥ 5 s |
| misses where n ≤ 10 per round | partly: the one ≥ 5 s miss (5/4/20 on, seed 16, 0.985) has R̂ 8.6–11.1 ms from 2–4 events, as predicted |
| ub_max fails 2, fails 4 at d5 100M | held |
| ub_sum fails 2 and 4 everywhere | held |
| ub_mirror R̂/R_ref 1.0–1.3 at 100M, meets 1–3 | R̂ held (1.03–1.15); **refuted** on 2 (owd 1.03 × default at 5/4/20 off) |
| ub_rep_open fills epoch 1 | held; its larger epoch-1 W in non-hole runs does not show in the medians (not read separately) |
| planted-floor bind ≥ 0.9 | held (1.000) |
| default reproduces full.log | held (640/640) |

### Readings

- **The estimator works.** A maximum of r_e over the packets of a drained round reads
  0.96–1.04 R_ref in every row and closes every registered hole, including all three red
  tests, at 59–99 % of default's one-way delay, with no drift over the run.
- **The window form decides the delay.** Only the replace form (3a) keeps owd below
  default everywhere; the max form keeps default's queue, the sum form adds one BDP.
- **The Drain hold is not needed for the numbers:** ub_rep_open reads the same as ub_rep
  within noise (it fails item 4 by 0.7 %). The hold is still what makes the epoch-1 round
  drained by construction rather than by the hole's own arithmetic (§7's argument), so it
  is kept in the proposal below; its cost is one loop at T(1).
- **What remains above the oracle is A.** At 100M ub_rep sits at 1.06–1.29 × W_or; at 20M
  d = 5 at 1.32–1.50, where A/b̂ (5.5 ms) is a third of R_ref. A is cited v1 slack and was
  not a candidate here.
- **Not scored:** j = 0, low-j and c1-type cells. At c1 ub_rep's window is ≈ 1.08 BDP
  (default 2.1), so it departs from v1 on jitter-free paths; that needs its own cells.
- **Few-sample risk is real but small:** 20M d = 5 drained rounds hold 2–10 events; one
  epoch in 640 runs at 20M loss-on read 0.985.

## 9. Draft for the owner (contingent on the item-4 ruling; not a passing proposal)

The brief asks for the paper text and port plan only if a candidate meets acceptance.
None does as registered. The draft below is ub_rep's, so the owner can rule on item 4
with the text in hand; it is not to be merged into the paper unless item 4 is ruled met
or the bound is re-registered.

### 9.1 Proposed paper text (docs/fec-arq-model.md §8.4, after "Loop stability")

*The loop the window must hold (the jitter hole).* The loop-stability map above gives
b̂ → L iff g·m̂ + A/L ≥ R̄₀. With g = 2 the window reads v1's assumed loop bound 2·m̂.
On an order-kept jittered path the loaded loop is about 2(d + j) while m̂ reads the floor
2(d − j) + ε, so the bound fails once j/d ≳ 0.5 (sweep 14d8f42d: every row idles at
j/d ≥ 0.6, none at ≤ 0.4), and textbook v1 with an honest b̂ idles the same way
(ca55c3de). A constant window k·L·2(d + j), k = 1.0–1.1, fills every cell at about half of
default's delay. So the window needs an upper bound on the empty-queue loop, not a
multiple of its minimum.

```text
   drained round  (P_d, E]:  P_d = largest sent at the first event with F ≤ drained window,
                             E = largest sent once a packet past P_d is acked;
                             drained window = T(g_r) in ProbeRtt, T(1) in Drain (held one round)
   R̂  =  max r_e over the events of the latest drained round that ack a packet past P_d
         (kept if the round had none; 2·m̂ before the first round)
   ProbeBw :  W ← min( b̂·R̂ + A ,  W + a )
```

| symbol | value | provenance |
|---|---|---|
| R̂ | max r_e over one drained round | derived: in-flight ≤ T(1) = b̂·m̂ ≤ L·R_ld, so no standing queue feeds a sample; the max of the loop samples is an upper bound on the empty-queue loop. Measured 0.96–1.04 × 2(d + j) (bbrrs-std5 §8) |
| drained window, round | ProbeRtt's (P_d, E]; Drain held one round at T(1) | the port's ProbeRtt round, reused; Drain's hold derived (epoch 1 has no ProbeRtt for W_m = 10 s) |
| b̂, A, a, r_e | as above | unchanged |

- **Shape:** linear in b̂ and R̂, bytes, monotone; reads no δ, ρ or hint; no new constant.
  m̂ keeps its roles (Startup, Drain, ProbeRtt window, recovery floor, sampler guard).
- **Stability:** b̂ → L iff R̂ + A/L ≥ R̄₀. R̂ is a drained-round maximum and R̄₀ the
  loaded loop's mean at zero queue; on the simulator's paths R̂ ≥ R̄₀ held (R̂ ≈ 2(d + j)),
  but the simulator has no host or ACK delay, so this is unverified where those dominate
  R̄₀ (c1).
- **No ratchet:** R̂ is replaced, not accumulated, once per filter period.
- **Known limits:** (o) not scored at j = 0, low j or c1-type paths: at c1 (stale-stamp
  scenario) ub_rep runs W ≈ 1.08 BDP (271 kB against 250 kB; default 534 kB), i.e. it
  is not v1 on a jitter-free path, and the loop-stability paragraph says a window near
  one BDP decays under any unmodelled delay; the next registration needs j = 0, low-j
  and c1 cells; (i) a round with few ACK events (T(1) of a few packets) can under-read
  R̂ (20M d = 5: 2–10 events, one epoch at 0.985 fill); (ii) R̂ is refreshed only per
  ProbeRtt, so a path RTT rise is followed at W_m, as m̂ is; (iii) A still adds
  1.3–1.5 × at 20 Mbit/s.
- **Gauges:** `qru_us=` R̂, `qrn=` the last round's event count, and the bind share of
  b̂·R̂ over T(2).

### 9.2 Engine port plan (bbr_rs.rs, arm `RWM_QUIC_CC=bbr_rs` only; no default change)

1. Paper first: §9.1 into `docs/fec-arq-model.md` §8.4 (FORMULA-FIRST), with the ledger
   verdict on m̃-as-loop-time (§2.2 of the diagnosis) recorded as retired by R̂.
2. Code (one commit, behaviour change on the `bbr_rs` arm only; the release binary
   changes only in `bbr_rs`, so `binid: expected-change bbr_rs ProbeBw window reads
   R̂`):
   - three accumulators (max, count; sum only if the mirror is ever wanted) plus R̂ in
     `BbrRs`, filled in `maybe_enter_or_exit_probe_rtt` after P_d where
     `max_acked_packet_number > P_d`, finished where m̃ is applied;
   - Drain held one round: `maybe_exit_startup_or_drain` sets P_d at F ≤ T(1), exits on
     the round's end (same E rule);
   - `calculate_cwnd`'s ProbeBw arm: `target = bw·R̂ + A` (R̂ = 2·m̂ until set);
   - `[QCC]` gauge fields `qru_us`, `qrn`, and the bind share.
3. Tests: promote `bbr_rs_c2_window_fills_the_link_with_a_jitter_floor_m_hat` and the two
   loss-on epoch tests (seeds 2, 23) to always-on; a unit test that a drained round's
   R̂ ignores events acking packets ≤ P_d (the amendment-1 defect); an absolute pin
   R̂/R_ref ∈ [0.9, 1.1] at c2; the existing collapse and ratchet tests unchanged.
4. Guard: an engine change on the `bbr_rs` arm, so off-Bulk stages with execution
   witnesses (`qru_us` printed and set, and W = b̂·R̂ + A read back from `[QCC]`; the bind
   share is 0 on a median c2 run, so it is not a witness), batched with the other `bbr_rs`
   fixes per the VM batching rule; no default flip.
