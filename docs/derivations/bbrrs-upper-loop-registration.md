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
