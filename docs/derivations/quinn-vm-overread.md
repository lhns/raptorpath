# quinn-vm-overread: what quinn's stock-BBR over-read does to main on the VM (stored rows; 2026-12-03)

Node `cc-defect-quinn-bhat-vm-overread`, ledger K14. Host only: stored VM rows under `docs/l1-raw`. No VM, no
engine change. Builds on `quinn-bhat.md` §4 and §5.1. Scripts and outputs are in `quinn-vm-overread/` (§7).

Tags: **[rows]** read from stored rows by a script here; **[code]** from quinn's source as quoted in
`quinn-bhat.md` §1; **[inferred]** a step of reasoning that no row or code line shows directly.

## 0. Result

1. **Wire RTT, leg 0: an effect, by law and by rows.**
   - **Spread explained.** Of the within-group spread between repeats, the dip level explains R² 0.73 on c8
     (Spearman +0.93; 96 rows, 22 groups) and R² 0.43 on c2 (Spearman +0.71; 94 rows, 21 groups) [rows].
   - **Level, no fitted constant.** w₀ / (8/3 · D̄₀ / C₀) has a median of 1.05 on c8 (p10–p90 0.99–1.12) and
     1.05 on c2 (0.90–1.16) [rows].
   - **Robust to host lag.** The coefficient survives the host-lag co-regressors: c8 +9.5 → +9.2 ms per 100
     datagrams [rows].
   - **Leg 1 (c8) is not window-bound** (ratio median 0.46). Its dip explains R² 0.07 [rows].
2. **In-order delay: c2 none; c8 a negative association that is not shown to be an effect.**
   - **c2:** R² 0.01; slope −0.29 ms per 100 datagrams [−1.0, +0.3] [rows].
   - **c8:** R² 0.23 (main arms 0.34); −80 ms per 100 datagrams [−99, −31] [rows].
   - **Why c8 is not an effect:**
     - with host lag and leg 1's dip as co-regressors the slope is −73 [−94, −0.1] [rows];
     - on the negative control c3-25, where leg 0's window never binds, a higher dip also goes with lower in-order
       delay (Spearman −0.41) and higher goodput (R² 0.36) [rows];
     - so the dip also stands for something about the host that the window does not carry [inferred].
3. **Goodput: no cost found.**
   - **c2:** bounded at ≤ 0.2 % per within-group SD of the dip [rows].
   - **c8:** +0.24 Mbit/s per 100 datagrams [+0.11, +0.28] on X_first (R² 0.17), about +0.6 % per SD [rows].
     With co-regressors the interval reaches 0 ([−0.02, +0.30]), and c3 shows the same sign [rows]. So it is an
     association, and it is a gain, not a cost.
4. **Store occupancy cannot show it.** The median is pinned at the cap: the median within-group range is 0 slots
   on c2 and c8. The cap binds on 0.75 of c8 ticks and 0.65 of c2 ticks [rows]. That is a degenerate metric
   (§4.1).
5. **Clauses.** Rule (§5.1): a margin below 2 σ, with σ the dip's share of the clause statistic. It is taken as
   a bracket from the attenuated OLS slope (lower) to all within-group host spread (upper).
   - **At risk at the lower bound, eight clauses or readings, all on in-order delay** [rows; §5.2]:
     - c8:
       - 69c1 Z/B within ±1.1 %;
       - `bbrrs-c8-delay` C2, B rows 3.8–5.3 s;
       - s54b F1, B2048 late mean 4.8–5.6 s;
       - the 41d resolution checks (q95 against tol) of vmb1 G1, vmb1 G2, 69a G2 and 69c1 G3;
     - c2: the plan 68 K2 directional reading, R4/BASE 0.98–1.06.
   - **At risk at the upper bound only** (within host spread, dip share unknown): 16 more. One of them is the 48b c2
     BASE wire-RTT band (95–137 ms).
   - **No verdict flips on the dip alone, and no wire-RTT ratio clause is at risk** [rows; §5.2].

## 1. Rows and proxy

- **Pool.** Every client log under `docs/l1-raw` (loose, and members of `.tgz` read in memory) that says
  `quinn congestion controller: BBR (shipped default`.
  - 2 444 unique logs (11 duplicates skipped by hash) and 2 404 records [rows].
  - 24 logs have < 10 DIAG ticks, and 16 use pre-convention names, all c1s/c1d (`extract.err`) [rows].
- **Metrics per row (`extract.py`).**
  - **Leg wire RTT `w_i`:** median `wrtt` over 6 s ≤ t ≤ last − 2 s.
  - **In-order delay `io`:** the scorer's whole-row mean, `threadp1_parse.inorder_delay` as in `stage69b.py`.
  - **Goodput `mbps`:** from the run's summary JSON.
  - **Store occupancy `occ`:** median of `[DIAG] win=a/b`'s a, with the bind fraction a ≥ b.
  - **Leg 0's share of datagrams.**
  - **Host lag:** the client runtime's 10 ms tick lag p50 and min (`drv.out` `[LAG]`).
  - **Check.** `io` and `mbps` equal the 69b `P69ROW` values on all 72 matched rows (worst relative gap
    7·10⁻¹⁶) [rows].
- **Proxy.**
  - **What is read:** per 10 s mark k, the lowest leg-i `qcwnd` on ticks with |t − 10k| ≤ 0.6 s below 0.6 × the
    leg's median.
  - **What it is:** quinn's ProbeRtt window, D = 0.75 · b̂ · m̂ [code].
  - **Unit:** b̂·m̂ = D / 0.75 / 1 254 B, in datagrams (`quinn-bhat`'s unit).
  - **X_first:** the first mark (t ≈ 10 s). It is set before most of the row runs, so a slow row cannot raise it
    by living longer. Used for goodput and in-order delay.
  - **X̄:** the mean over marks: the level the window had through the row. Used for wire RTT.
  - **The level is not fixed within a row.** b̂ only rises. Of rows with ≥ 2 marks, the dip rises over the row on
    60 of 78 c2 rows and 40 of 96 c8 rows, and falls on 4 of each [rows]. `quinn-bhat` §5.1's "one level per row"
    is a first approximation.
  - **Range (late set, X̄):**
    - c2 leg 0: 166–2 042 datagrams (median 607);
    - c8 leg 0: 328–2 196 (526);
    - c8 leg 1: 119–2 186 (548) [rows].
- **Anchor reproduced** on `quinn-bhat`'s 36 rows of 69b and 70a c8:
  - w₀ = qcwnd₀ / C₀ within 2 ms on 31 of 36 rows, against `vm2.py`'s 33 of 36 on t ∈ [10, 40]. The other rows
    are within 2.2–15 ms; the difference is the tick window [rows];
  - b̂·m̂ 314–973 datagrams [rows].
- **Comparison.** A group is one session directory, cell, store, arm and seed. Its rows share the binary, the
  environment and the netem seeds, so its repeats differ by host timing.
  - **Fits:** every fit is within-group (X and Y demeaned per group), on groups with ≥ 2 rows. Smoke and rehearsal
    rows are dropped.
  - **Headline set ("late"):** 69a, 69b, 69c and 70a stock-quinn arms. 69b stages l and p are dropped: they run
    the BASEP binary with `RWM_PERF_RATE_MBIT` set (`ld.log` headers).
  - **Main arms:** B, BASE, Bon/Boff and P2048. That is the BASE binary, or 70a's, with `arm_env=''`.
  - **Breadth:** every other session.
- **Out of scope.**
  - **c1s/c1d:** 849 rows, median length 5.0 s. Most never reach the 10 s ProbeRtt mark [rows].
  - **c3-25:** leg 0's window binds on 0 of 144 rows; the cap binds on 0.86 of ticks [rows]. It is used as the
    negative control (§3.3).

## 2. Formulas (before numbers)

**F1, wire RTT of a window-bound leg** [code; `quinn-bhat` §4–5.1]. The symbols:
- W_i is quinn's ProbeBw window (gain 2, `Q:bbr/mod.rs:275–336`);
- D_i is its ProbeRtt window (gain 0.75, `:276`);
- h is the max ack height;
- C_i is the netem rate (the row's `QDISC` line).

```
w_i = W_i / C_i,   W_i = 2·b̂m̂ + h,   D_i = 0.75·b̂m̂     ⇒     w_i = (8/3·D_i + h) / C_i
```

- **Predictions:**
  - with h = 0, w_i / (8/3 · D̄_i / C_i) = 1;
  - within a group, dw₀/dX = 2 · 1 254 B / 12.5 MB/s = **20 ms per 100 datagrams** on a 100 Mbit/s leg;
  - the elasticity d ln w / d ln X = 1.
- **Scope:** F1 applies only where the leg is window-bound, that is wire RTT = qcwnd / C (§1's test).
- **Ack height:** `quinn-bhat` §4's ProbeBw/ProbeRtt ratio of 2.82, against 8/3 = 2.67, puts h at about 5 % of W
  [rows].

**F2, goodput: the null** [inferred]. A window at or above the BDP keeps the leg full whatever its excess, so
**d mbps / dX = 0** on a window-bound leg. A non-zero slope needs a second path, such as the leg split, the stalls,
or a host property that the dip also reads.

**F3, in-order delay and occupancy: no law.**
- **Little's law does not close here.** io = occ / (source symbol rate) gives io / (occ / srate) with a median of
  1.51 on c2 and 10.7 on c8 [rows]. The scorer's in-order delay counts time before the store as well.
- **The fitted lines are descriptors, not laws.** The within-group lines and elasticities fitted below are
  measured descriptors (provenance: `analyze.py`), not laws (CLAUDE.md, FORMULA-FIRST).

**Estimator** (`analyze.py`):
- **Slope:** within-group OLS b, with a 95 % group bootstrap (2 000).
- **Bracket:** the reverse-fit bound, 1 / slope of X on Y. The dip is a tick-sampled reading, so OLS is
  attenuated; the reverse fit is the other end of the errors-in-variables bracket.
- **Fit quality:** within-group R² and Spearman.
- **Permutation p:** X shuffled within groups, 2 000 times.
- **Spread:** the pooled within-group SD of Y.
- **Host-speed confounders:** a refit adds client tick lag (p50, min) and, on c8, leg 1's X̄ as co-regressors,
  on the same rows.

## 3. Question 1: share of the between-repeat spread explained by the dip

Late set, within-group (`analyze.out`) [rows]. b is per 100 datagrams of b̂·m̂. "SD Y" is the pooled within-group
SD. "R² (main)" is the late set restricted to main arms.

| cell | metric | X | n / groups | b [95 %] | reverse bound | R² | R² (main) | Spearman | perm p | SD Y |
|---|---|---|---|---|---|---|---|---|---|---|
| c8 | w₀ ms | X̄₀ | 96 / 22 | +10.9 [+7.9, +18.5] | +15.0 | **0.73** | 0.72 | +0.93 | 0.0005 | 30.2 ms |
| c8 | w₁ ms | X̄₁ | 89 / 21 | +4.1 [−2.2, +6.9] | +60 | 0.07 | 0.19 | +0.23 | 0.07 | 39.3 ms |
| c8 | io ms | X_first₀ | 96 / 22 | −79.7 [−98.7, −31.4] | −353 | 0.23 | 0.34 | −0.29 | 0.0005 | 405 ms |
| c8 | goodput Mbit/s | X_first₀ | 96 / 22 | +0.24 [+0.11, +0.28] | +1.42 | 0.17 | 0.32 | +0.22 | 0.004 | 1.42 |
| c8 | occ slots | X_first₀ | 96 / 22 | +0.19 | — | 0.04 | 0.04 | +0.04 | 0.35 | 2.3 (range 0) |
| c8 | leg-0 share | X_first₀ | 96 / 22 | +0.0003 | — | 0.12 | 0.17 | +0.49 | 0.05 | 0.0019 |
| c2 | w₀ ms | X̄₀ | 94 / 21 | +9.2 [+4.4, +15.9] | +21.3 | **0.43** | 0.50 | +0.71 | 0.0005 | 33.9 ms |
| c2 | io ms | X_first₀ | 94 / 21 | −0.29 [−1.01, +0.29] | — | 0.01 | 0.00 | +0.06 | 0.55 | 9.1 ms |
| c2 | goodput Mbit/s | X_first₀ | 94 / 21 | +0.018 [−0.006, +0.043] | — | 0.02 | 0.06 | +0.23 | 0.29 | 0.32 |
| c2 | occ slots | X_first₀ | 94 / 21 | −4.5 [−17.0, +4.8] | — | 0.02 | 0.01 | −0.04 | 0.65 | 85 (range 0) |

### 3.1 Wire RTT

- **Level: the law holds without a fitted constant.** w / (8/3 · D̄ / C) on leg 0 has a median of 1.05 on c8
  (p10–p90 0.99–1.12, 96 rows) and 1.05 on c2 (0.90–1.16, 96 rows). Leg 0 is window-bound on 88 of 96 c8 rows
  and 92 of 126 c2 rows [rows].
- **Slope: shallower than F1 predicts.** Within a group, w₀ rises 9–11 ms per 100 datagrams (bracket up to 15–21)
  against F1's 20. The elasticity is 0.75 on c8 and 0.43 on c2, against 1 [rows].
  - [inferred] Larger windows add less RTT than F1 predicts. The cause is open.
  - **Not the cause:** netem's `limit 1000` (in skbs; GSO 3–6 datagrams per skb). That is about 0.35–0.7 s at
    100 Mbit/s, and it does not bind at 200 ms [inferred].
- **Not host speed.** Adding the host-lag co-regressors (and leg 1's dip) leaves the coefficient at +9.2 [+7.2,
  +16.4] on c8 and +6.5 [+3.0, +10.4] on c2 (X_first) [rows].
- **Leg 1 (c8)** is not window-bound: w₁ / (8/3 · D̄₁ / C₁) has a median of 0.46 [rows]. Its dip explains
  R² 0.07 (main arms 0.19).
- **Breadth (older sessions).**
  - Spearman of the demeaned pairs is +0.76 (c2) and +0.90 (c8) [rows].
  - X there is heavy-tailed (within-group SD 1 700–5 600 datagrams, against 240–260 in the late set). OLS and R²
    there are dominated by a few rows and are not used [rows].

### 3.2 In-order delay

- **c2: none.** R² 0.00–0.01; the c2 in-order delay moves 9.1 ms (SD) between repeats while w₀ moves 34 ms [rows].
- **c8: −80 ms per 100 datagrams, R² 0.23.** Main arms: −83 [−102, −37], R² 0.34 [rows].
  - With co-regressors it is −73 [−94, −0.1]; lag p50 +0.47 ms per µs; leg 1's dip −26 ms per 100 [rows].
  - The interval almost reaches 0.
- **Leg-0 share.** It rises with the dip (Spearman +0.49; +0.03 pp per 100 datagrams) [rows]. It moves by about
  0.1 pp, too little to carry the in-order change [inferred].

### 3.3 Negative control: c3-25

Leg 0's window never binds on c3-25 (0 of 144 rows), so F1 gives the window no path to goodput or in-order delay
there. Yet, within-group (breadth set; 107 rows, 41 groups) [rows]:
- goodput rises with the dip: R² 0.36, Spearman +0.52, perm p 0.001;
- in-order delay falls with it: Spearman −0.41, perm p 0.003.

Both survive the host-lag co-regressors [rows]. The signs match c8's.

[inferred] The dip is a host poll-gap extreme (`quinn-bhat` §1). It also stands for some host property that the
tick-lag columns do not capture. c8's in-order and goodput associations therefore cannot be read as the
over-read's effect. c3 is an older engine, so the control is suggestive, not exact.

## 4. Question 3: goodput

- **c2: immaterial, with a bound.**
  - The upper 95 % end is +0.043 Mbit/s per 100 datagrams [rows].
  - Across one within-group SD of the dip (263 datagrams) that is at most +0.11 Mbit/s, ≤ 0.2 % of 76–89 Mbit/s
    [rows].
  - The reverse-fit bound (+0.82 per 100) is not informative at R² 0.02.
  - F2's null holds within its interval.
- **c8: no cost; a small positive association, not attributed.**
  - **Slope:** +0.24 [+0.11, +0.28] per 100 datagrams on X_first (R² 0.17). On main arms +0.28 [+0.22, +0.31]
    (R² 0.32) [rows].
  - **Size:** +0.6 to +0.8 Mbit/s per within-group SD (0.6–0.8 % of 98–100 Mbit/s) [rows].
  - **With co-regressors:** +0.23 [−0.02, +0.30] [rows].
  - **Control:** c3 shows the same sign without a binding window (§3.3).
- **Materiality.**
  - At n = 6 the dip-attributable SD of a c8 goodput median is 0.21–0.64 % (§5.1). The guards' goodput tolerances
    are 1.5 % (`TOL69`, `hoff69/69b/a/score.txt`) and 4.0 % (41d c8, `vmb1/g1/score.txt`) [rows].
  - **No goodput clause is in scope of this note's risk rule** (it covers wire RTT and in-order delay only).

### 4.1 Store occupancy: a pinned metric (defect finding, not a footnote)

- **The median sits at the cap.**
  - c8: the cap binds on 0.75 of ticks (p10–p90 0.70–0.80) and the median within-group range is 0 slots;
  - c2: 0.65 of ticks (p10 0.07, p90 0.73), range 0;
  - c3-25: 0.86 [rows].
- **Consequence:** this median cannot show the over-read, so it is no evidence that the store is unaffected.
- **Required by CLAUDE.md** (FORMULA-FIRST, MEASUREMENT DISCIPLINE 17–18): a store reading taken through this
  median is degenerate over this range and needs a ledger verdict. The cap's bind fraction is the gauge to report
  beside any store reading.

## 5. Question 2: registered clauses on main's wire RTT or in-order delay

### 5.1 Rule (fixed before the margins were read)

- **σ is the SD of the clause's own statistic** (a median of n rows), from n draws of the pooled within-group
  deviations, late set (`analyze.py`, log space). Deviations from a group mean of k rows are rescaled by √(k/(k−1)).
- **The dip's share is a bracket:**
  - σ_lo uses the OLS elasticity (attenuated, so it is a lower bound);
  - σ_hi uses the reverse-fit elasticity, capped at σ_tot, the total within-group (host) spread of the statistic.
  - For in-order delay, σ_hi = σ_tot.
- **Ratio clauses:** when both arms run stock quinn (Z/B, S/B, an A/A split), σ is multiplied by √2. A `bbr_rs`
  arm carries no draw.
- **Classes:**
  - **at risk (lower):** |margin| < 2 σ_lo. The dip alone, at its smallest estimate, spans the margin;
  - **at risk (upper):** 2 σ_lo ≤ |margin| < 2 σ_tot. The margin is inside the host spread, of which the dip is an
    unknown share between σ_lo and σ_tot.
- **41d resolution checks:** these compare the q95 of |x| (relative difference of medians over 400 splits of 12
  BASE rows) with a tolerance. The margin tol − q95 is classed against x's σ for 6 v 6 [inferred: the split size],
  that is √2 · σ(n = 6).

**σ in log space, as lower..total (late set) [rows]:**

| statistic | n = 1 | n = 3 | n = 4 | n = 6 | n = 12 |
|---|---|---|---|---|---|
| c8 in-order delay | 4.3..12.8 % | 2.6..7.0 % | 2.1..5.6 % | 1.7..4.7 % | 1.2..3.5 % |
| c2 in-order delay | 0.5..6.1 % | 0.3..2.5 % | 0.3..2.0 % | 0.2..1.4 % | 0.2..1.0 % |
| c8 w₀ | 21.7..23.2 % | 13.7..16.2 % | 11.2..12.8 % | 9.1..11.2 % | 6.8..8.6 % |
| c2 w₀ | 15.6..26.2 % | 8.8..17.2 % | 7.2..14.3 % | 5.7..11.9 % | 3.9..8.7 % |
| c8 w₁ | 2.6..14.6 % | 1.6..9.6 % | 1.2..8.0 % | 1.0..6.7 % | 0.8..5.1 % |

**Caveats:**
- **Older sessions.** For clauses scored there (vmb1, s54, s56, s64, plan 68), the late set's σ is applied
  [inferred].
- **Other statistics.** For the source-phase D (plan 70, `bbrrs-c8-delay`) and the late-window mean (s54b, s56),
  the σ of the whole-row mean stands in [inferred].

### 5.2 Clauses

**Sources.** The clause list comes from a read-only sweep of the `reg-*.md`, registration and status docs, and of
the scored files. Every at-risk margin below was checked against its score line, cited.

**At risk (lower)** [rows; margins from the cited lines]:

| clause (registered) | scored line | n | margin | 2 σ_lo .. 2 σ_tot |
|---|---|---|---|---|
| 69c1 c8 Z/B in-order within ±1.1 % (`reg-bbrrs-alone.md:260`, reported prediction) | `bbrrs69c/69c1/g3/host-score.txt:314` Z/B = 1.034 | 12 + 12 | −2.3 pp (outside) | 3.4 .. 9.9 % |
| `bbrrs-c8-delay` §6 C2, main B rows 3.8–5.3 s, absolute per row (MISS) | `bbrrs-69c1-c8.md:36`, 3.71 s, 1 of 12 below | per row | −2.4 % | 8.7 .. 25.6 % |
| s54b F1, B2048 late mean 4.8–5.6 s (`p0-dwell-diag.md:489`, MISS) | `s54/rep54b-score.txt:32`, median 5.63 | 6 | −0.5 % | 3.5 .. 9.3 % |
| 41d resolution, vmb1 G1 c8 (`vm-batch-1-registration.md:119`) | `vmb1/g1/score.txt:39`, q95 0.1193 against tol 0.1413 | 6 v 6 | +2.2 pp | 4.9 .. 13.2 % |
| 41d resolution, vmb1 G2 c8 (already "cannot see") | `vmb1/g2/score.txt:39`, 0.1416 against 0.1196 | 6 v 6 | −2.2 pp | 4.9 .. 13.2 % |
| 41d resolution, 69a G2 c8 (`reg-handoff-gate.md:935`) | `hoff69/69a/g2/score.txt:39`, 0.1042 against 0.1439 | 6 v 6 | +4.0 pp | 4.9 .. 13.2 % |
| 41d resolution, 69c1 G3 c8 (`reg-bbrrs-alone.md:119`) | `bbrrs69c/69c1/g3/score.txt:39`, 0.1252 against 0.1316 | 6 v 6 | +0.6 pp | 4.9 .. 13.2 % |
| plan 68 K2 c2 R4/BASE in-order 0.98–1.06 (`reg-handoff-gate.md:94`, "directional readings, not tests") | `hoff68/rep68/score.txt:37`, 0.978 | 3 (BASE only) | −0.2 % | 0.7 .. 5.0 % |

The C2 row is the one row below 3.8 s. Its own dip is mid-range: 519 datagrams, against 276–1 233 in its group
(`c2row.out`) [rows]. So the dip does not explain that particular miss. It only shows that a per-row band this
close cannot resolve the draw.

**At risk (upper)** (inside host spread; the dip's share is unknown):

| clause | line | margin | 2 σ_lo .. 2 σ_tot |
|---|---|---|---|
| plan 70 A3, RP1536 − P1536 in 1.3–2.3 s (`reg-c8-store-place.md`; RP is `bbr_rs`) | `s70/score.txt:174`, 1.407 PASS EDGE | +0.107 s = +3.7 % of P1536's 2.86 s | 3.5 .. 9.3 % |
| `bbrrs-c8-delay` C1, R4/B 1.35–1.50 | `bbrrs-69c1-c8.md:28–54`, 1.430 | +4.8 % (log) | 2.4 .. 7.0 % |
| 69c1 c8 R4/B, point 1.342 (`reg-bbrrs-alone.md:250`) | `host-score.txt:314`, 1.430 | 6.4 % off the point | 2.4 .. 7.0 % |
| s56 c8 late mean, W1280 [0.34, 0.39] (n = 4) | `s56/rep56-score-vm.txt:279`, 0.370 IN | +5.3 % | 4.2 .. 11.2 % |
| s56 c8 late mean, W768 [0.18, 0.26] | same, 0.164 OUT | −9.3 % | 4.2 .. 11.2 % |
| plan 68 K8 c8 R4/BASE 1.30–1.60 (n = 3, directional) | `hoff68/rep68/score.txt:50`, 1.454 | +9.6 % | 5.2 .. 14.0 % |
| 41d resolution, s54 c8 | `s54/guard-score.txt:39`, 0.0543 against 0.1534 | +9.9 pp | 4.9 .. 13.2 % |
| 41d resolution, s64 c8 | `s64/guard-score-vm.txt:39`, 0.0997 against 0.1946 | +9.5 pp | 4.9 .. 13.2 % |
| 41d resolution c2 (2 σ = 0.6 .. 3.8 %): vmb1 G1, s54, s64, 69a G1, 69a G2, 69c1 G3 | `score.txt:33` in each | +2.6, +3.4, +2.0, +3.2, +3.5, +2.9 pp | 0.6 .. 3.8 % |
| 69c1 c2 Z/B in-order within ±1.1 % | `host-score.txt:308`, 1.016 | −0.5 pp | 0.45 .. 2.8 % |
| 48b BASE c2 wire RTT 95–137 ms (`status/48:296`) | `bbr48b/run/bbr48/score.txt:282`, 108.5 ms | +13.5 ms = 12.4 % | 7.9 .. 17.4 % |

**Not at risk** (|margin| ≥ 2 σ_tot):

- **41d x margins, c8** (vmb1 G1, s54, s64, 69a G2): +12.4 to +19.4 pp, against 2 σ_tot = 9.9 % at 12 v 12.
- **41d resolution, 69a G1 c8:** +13.9 pp, against 13.2 %.
- **69c1 G3 R4/B c8 (FAIL):** +43 %, at −29.9 pp from tolerance. The verdict does not hang on the dip.
- **69b A c8 Z/B ±25 %:** +0.161 log, against 13.2 %.
- **69b K R4/B > 1:** +0.294 log.
- **Plan 70 A1 (FAIL, −0.218 log), A5 (FAIL, −0.374), P2048 control (+0.104) and P1024 control (+0.106):**
  2 σ_tot = 9.3 %.
- **s56 W512, W320, W224:** −0.38 to −0.45 log.
- **s54b F2–F6.**
- **c2 in-order x and band clauses** (69a, 69b, 69c TOL69 and BAND69; 41d c2 x margins; s65 HL; s51b c2).
- **Every wire-RTT ratio clause:**
  - 69c1 R4/B ≤ 0.7: c2 0.223, c8 slow leg 0.356;
  - 48b CAND/BASE: c2 ≤ 0.3 at 0.203; c8 leg 1 ≤ 0.6 at 0.361;
  - each has a log margin of 0.39 or more.
- **s46c peak-wrtt witnesses:** −450 ms.

**Not assessed:**
- **place38/41 lock-out counts.** The test is rtt ≥ 3 × wrtt per row, and the margins are ±1 row. Its per-row dip
  sensitivity was not modelled.
- **s51b family p-values.** They do not convert to a margin. The dip's σ_tot at 6 v 6 (6.6 % on c8) is far below
  s51b's A/A d80 of 50 % (`s51b/c8/score-vm.txt`).

## 6. Consequences

- **For K14.**
  - **An effect:** the over-read sets leg 0's wire RTT per row by F1, in level (c8 R² 0.73, c2 0.43).
  - **No effect:** nothing measurable on c2 in-order delay or c2 goodput.
  - **Associations only:** on c8, in-order delay and goodput move with the dip, but a negative control and a
    co-regressor refit do not let either be attributed to the window.
  - **Not readable:** store occupancy is pinned at the cap.
- **Clauses.** Eight in-order clauses or readings sit within the dip's own draw at its lower bound, all c8 except
  plan 68 K2; 16 more sit within host spread.
  - **Narrow bands are unresolvable by construction:** any future c8 band on main's in-order delay narrower than
    about ±3.5 % (n = 6) or ±2.4 % (n = 12) is below 2 σ_lo.
  - **41d resolution checks on c8 already sit inside it** on four sessions.
- **Not done here:**
  - why the window term is sublinear (§3.1);
  - what host property the dip shares with c3's and c8's rate (§3.3);
  - a store reading that is not pinned.

## 7. Files (`quinn-vm-overread/`)

| file | what |
|---|---|
| `survey.py` → `survey.out` | stock-quinn client logs per archive and cell; 2 444 unique |
| `extract.py` → `rows.jsonl`, `extract.err` | one record per row (§1) |
| `analyze.py` → `analyze.out` | within-group fits, absolute law check, σ tables, confounder refit, c3 control, anchor |
| `c2row.py` → `c2row.out` | the 69c1 G3 c8 main rows behind clause C2 |

**Running.** Use `python -I`, from a directory outside `docs/l1-raw`:
1. `extract.py <docs/l1-raw> > rows.jsonl`;
2. `analyze.py rows.jsonl`.

The random seed is fixed (`random.seed(1)`).
