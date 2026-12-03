# bbr_rs window hole: textbook control and oracle window — registration (2026-12-01, before any run)

Node `cc-defect-bbrrs-c2-goodput`. Simulator only (`cc_sim`, branch `bbrrs-std3`).
Follows the registered jitter sweep (14d8f42d, supported). No fix is proposed.

## Cells (both runs)

- The onset cells:
  - d = 5 ms with j ∈ {2, 3, 4} ms;
  - d = 20 ms with j ∈ {8, 12} ms.
  - c2 itself is d 5, j 3.
- Each at 20 and 100 Mbit/s.
- Netem limit 1000, bulk source, 32 s, seeds 1..=32, GE loss off and on (p 1.3 %, r 50 %).

Statistic: min over seeds and epochs (t ≥ 2 s) of fill/f, the same as in the sweep. Also
reported: the share of epochs with fill/f < 0.95, mean goodput, median owd, median W.

## Run 1: textbook BBR with an honest rate sample

**Variant `textbook`**, built from the existing switches plus what is missing:
- **Window:** v1, W = 2·b̂·m̂ + A, with A as Linux v6.6 computes it (`a_linux`).
- **Rate sample:** bbr_rs's per-flight sampler (D1), so b̂ is not over-read.
- **min_rtt filter, Linux v1:**
  - m̂ := r_e if r_e < m̂ (strict) or the 10 s filter expired;
  - r_e on the own event clock (D2).
- **ProbeRtt, Linux v1:**
  - entered when the filter expired;
  - cwnd = 4 packets;
  - held for max(200 ms, one round) after in-flight ≤ 4 packets;
  - m̂ takes the minimum sampled meanwhile (through the expiry rule above);
  - on exit, the filter stamp restarts.

**Question.** Does textbook BBR with an honest b̂ idle the same way as default bbr_rs?

**Predictions:**
- **Same onset:** the first idling j in each of the 4 (d, rate) rows equals default's from
  the sweep (5/100: 3; 5/20: 4; 20/100: 12; 20/20: 12), within one grid step, loss off
  and on. The reason is that the idle condition 2·m̂ + a ≥ R_ld is v1's own law, and
  `a_linux` moved a by ≤ 0.1 ms.
- **More starved epochs:** in idling cells the share of epochs with fill/f < 0.95 is at
  least 3× default's. Linux's 4-packet ProbeRtt samples sparse traffic, so m̂ returns to the
  jitter floor after every ProbeRtt, not only in epoch 1.
- **Lower goodput:** mean goodput is at least 1 % below default in every d = 5 ms idling
  cell, from the 4-packet ProbeRtt drains plus the extra starved epochs.

**Rule.** "Textbook idles the same way" is supported iff all 4 rows meet the onset
prediction (one-step tolerance), with loss off and on. Otherwise it is refuted.

## Run 2: oracle fixed window

**Variant `const_w`:** a test-only controller with a constant window W, no loss response,
and the same quinn pacer.

**The sweep:**
- W = k·L·R_ref, with k ∈ {0.8, 0.9, 1.0, 1.1, 1.25, 1.5, 2.0}.
- R_ref = 2·(d + j) is the declared per-cell loop bound (path parameters, not fitted).
- L is the link rate in quinn payload bytes per second.

**Question.** Is there a W with min fill/f ≥ 0.98 and median owd ≤ default's median owd in
the same cell + 3 ms? Default's owd comes from the sweep (sweep.txt), or from a rerun in this
run if the cells differ.

**Predictions:**
- **The fill threshold is met at k = 1.0 or 1.1** in every onset cell, loss off and on.
  Fill never reaches 0.98 at k = 0.8.
  - Reason: R_ld ≈ R_ref − 1.4 ms plus ACK delay, so L·R_ld ≈ 0.9–1.0·L·R_ref, and k = 1.1
    covers the jitter.
- **At the first passing k, median owd ≤ default's median owd.** Default runs W ≈ 1.5·L·R_ref
  (300 kB against 200 kB at c2), so a W at 1.0–1.1 holds less queue.
- **Verdict predicted: FEASIBLE** in all onset cells. The three red tests are jointly
  satisfiable, and the gap is an estimator problem. The first passing W becomes the target
  every candidate is scored against.
- **Rule.** The verdict for each cell is read from the data whatever the prediction says,
  and the prediction is scored as a separate line.
