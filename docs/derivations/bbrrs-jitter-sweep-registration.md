# bbr_rs window hole: jitter sweep — registration (2026-12-01, before any sweep run)

Node `cc-defect-bbrrs-c2-goodput`. Simulator only (`cc_sim`, branch `bbrrs-std`). No fix is
proposed; this sweep asks whether the c2 hole is a jitter-to-delay ratio effect, and where
on that axis the real paths sit.

## The condition under test

The ProbeBw window W = 2·b̂·m̂ + A keeps a backlogged link busy only if

    2·m̂ + a ≥ R_ld,   a = A/b̂

where R_ld is the loop time a backlogged flow sees with an empty queue.

For a FIFO with order-kept per-direction delay d ± j (uniform):
- m̂ at its worst (the floor the handshake samples can reach) is 2·(d − j) + ε_m;
- R_ld is about 2·(d + j) − δ.

Constants fitted on the c2 runs (d 5 ms, j 3 ms, 100 Mbit/s):
- ε_m ≈ 1.0 ms (floor reading 4.9–5.05 ms against 2·(d − j) = 4 ms);
- δ ≈ 1.4 ms (hole-epoch loop 14.6 ms against 2·(d + j) = 16 ms);
- a = 3.3 ms at 100 Mbit/s and 5.5 ms at 20 Mbit/s (round 2, median A/b̂).

At 20 Mbit/s ε_m is taken as 1.5 ms, adding serialisation at 0.52 ms per 1300 B datagram.

A hole at the worst seed therefore needs

    j > j* = (2·d + 2·ε_m + a + δ) / 6

As d grows, j*/d → 1/3.

**Assumption:** a, ε_m and δ do not change with d or j. If they do (A grows with the size
of the delay swing, for example), the measured a per cell is reported and the prediction is
recomputed post hoc, labelled as such.

## Cells

- d = 5 ms with j ∈ {0, 0.5, 1, 2, 3, 4} ms.
- d = 20 ms with the same j/d ratios, j ∈ {0, 2, 4, 8, 12, 16} ms.
- Each at 20 and 100 Mbit/s.
- Netem limit 1000, bulk source, 32 s, seeds 1..=32, GE loss off and on (p 1.3 %, r 50 %).
- Controllers: default `bbr_rs` and quinn's BBR.

## Statistic

For each cell: the minimum over seeds and epochs (epochs as in round 2, t ≥ 2 s) of
fill/f, where f is the payload ceiling (1279/wire size). A cell **idles** iff that minimum
is < 0.95.

## Predictions (registered now)

| d | rate | j* | idles at (bbr_rs, loss off) |
|---|---|---|---|
| 5 ms | 100 Mbit/s | (10 + 2 + 3.3 + 1.4)/6 = **2.8 ms** | j = 3, 4; not j ≤ 2 |
| 5 ms | 20 Mbit/s | (10 + 3 + 5.5 + 1.4)/6 = **3.3 ms** | j = 4 only |
| 20 ms | 100 Mbit/s | (40 + 2 + 3.3 + 1.4)/6 = **7.8 ms** | j = 12, 16; j = 8 is borderline, predicted not to idle |
| 20 ms | 20 Mbit/s | (40 + 3 + 5.5 + 1.4)/6 = **8.3 ms** | j = 12, 16 |

Further predictions:
- **Loss on:** the same j* within one grid step. Where both loss settings idle, the minimum
  fill/f with loss on is lower than with loss off (recovery binds add to the deficit).
- **Depth in idling cells:** min fill/f ≈ (2·(2·(d − j) + ε_m) + a)/(2·(d + j) − δ), less
  b̂'s decay. At d 5, j 3, 100 Mbit/s that is 0.91, against the measured 0.83.
- **Quinn's BBR idles in no cell** (its b̂ over-read keeps W far above L·R_ld).
- **j = 0 never idles** for either controller.

## Refutation

The hypothesis "the hole is set by j/d through 2·m̂ + a ≥ R_ld" is refuted if either holds:
- in two or more of the four (d, rate) rows the first idling j differs from the prediction
  by more than one grid step;
- any j = 0 cell idles for bbr_rs.

It is supported if all four rows land within one grid step.

## Where real paths sit (read after the run, not predicted here)

The c2 cell (d 5 ms, j 3 ms, j/d 0.6) is above 1/3. The c8 slow leg (d 20 ms, j 5 ms,
j/d 0.25) is below j* ≈ 8 ms. On the claimed boundary, c1s, which has no jitter, never
idles.
