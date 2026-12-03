# quinn-vm-overread: what quinn's stock-BBR over-read does to main on the VM (stored rows; 2026-12-03)

Node `cc-defect-quinn-bhat-vm-overread`, ledger K14. This is host-only work: stored VM rows under `docs/l1-raw`, no
VM time and no engine change. It builds on `quinn-bhat.md` §4 and §5.1. Scripts and outputs are in
`quinn-vm-overread/` (§7).

Every number carries a tag:
- **[rows]:** read from stored rows by a script here;
- **[code]:** from quinn's source as quoted in `quinn-bhat.md` §1;
- **[inferred]:** a step of reasoning that no row or code line shows directly.

## 0. Result

1. **Wire RTT, leg 0: the over-read sets it, as F1 says, in level and in slope.**
   - **Spread explained.** Within groups of same-seed repeats, the per-row ProbeRtt dip explains R² 0.73 of leg 0's
     wire-RTT spread on c8 (Spearman +0.93) and R² 0.80 on c2 (+0.95) [rows].
   - **Slope.** Selection-free within-group Theil–Sen slopes are 19.2 ms (c8) and 20.9 ms (c2) per 100 datagrams of
     b̂·m̂, against F1's 20 [rows].
   - **Window per datagram.** The window itself rises 1.975 [1.88, 2.01] datagrams per datagram (F1: 2) [rows].
   - **Level, no fitted constant.** The median of w₀ / (8/3 · D̄₀ / C₀) is 1.05 on both cells [rows].
   - **Why plain OLS reads about half.** OLS on all rows gives 10.9 (c8) and 14.9 (c2), half to three-quarters of F1.
     That is leverage: on c8 a single row carries 41 % of Sxx. Below X̄ = 1 000 datagrams OLS gives 18.3 and 21.0
     (§3.1) [rows].
   - **Leg 1 (c8) is not window-bound** (ratio 0.46) and its dip explains R² 0.07 [rows].
2. **In-order delay: nothing measurable on c2; on c8 an association that is not shown to be an effect.**
   - **c2:** R² 0.00 [rows]. This holds under a pinned store cap, which sets c2's in-order delay (§4.1).
   - **c8:** −80 ms per 100 datagrams, R² 0.23 [rows]. Two things keep it an association:
     - it is fragile: without the four rows with X_first ≥ 1 000 it is −45.5 [−95, +2], R² 0.03 [rows];
     - it does not replicate on the same cell in older sessions at cap 4096 (241 rows, Spearman +0.10) [rows].
3. **Goodput: no cost found.**
   - **c2:** at most +0.13 Mbit/s per within-group SD of the dip (≤ 0.2 %), on either proxy [rows].
   - **c8:** +0.24 Mbit/s per 100 datagrams (R² 0.17). That is fragile in the same way (+0.20 [−0.004, +0.40] below
     1 000) and does not replicate in older sessions [rows].
   - Both nulls hold under the pinned store cap (§4.1).
4. **Store occupancy cannot show it.** The occupancy median is pinned at the cap, so it is a degenerate reading.
   - This is ledger F01 (pooled store cap, PINNED) and node `store-defect-cap-constant`, not a new finding.
   - Bind fractions here: c8 Bulk 0.76, c2 Bulk 0.70, c2 Realtime 0.13 [rows].
5. **Clauses (§5): none is at risk from the dip at its measured lower bound.**
   - For in-order delay, the dip's measured share has a lower bound of 0, because the slope is not attributed.
   - Every wire-RTT clause clears even the total host spread.
   - **Twelve in-order clauses or readings sit within the total host spread of their statistic,** of which the dip's
     share is unknown:
     - ten on c8;
     - two on c2, both narrow ±1 % or directional readings.
   - **No gate verdict changes.**
   - **Two MISS labels are clause labels inside that row spread:** `bbrrs-c8-delay` C2 (B rows 3.8–5.3 s) and the
     s54b in-order prediction (B2048 4.8–5.6 s).

## 1. Rows and proxy

- **Pool.** Every client log under `docs/l1-raw` (loose, and members of `.tgz` read in memory) that says
  `quinn congestion controller: BBR (shipped default` [rows]:
  - 2 444 unique logs, with 11 duplicates skipped by hash;
  - 2 404 records: 24 logs have < 10 DIAG ticks, and 16 use pre-convention names, all c1s/c1d (`extract.err`).
- **Metrics per row (`extract.py`):**
  - leg wire RTT `w_i`: median `wrtt` over 6 s ≤ t ≤ last − 2 s;
  - in-order delay `io`: the scorer's whole-row mean (`threadp1_parse.inorder_delay`, as in `stage69b.py`);
  - goodput `mbps`: from the summary JSON;
  - store occupancy `occ`: median of `[DIAG] win=a/b`'s a, with its bind fraction a ≥ b;
  - leg 0's share of datagrams;
  - client tick lag, p50 and min (`[LAG]`).
  - `io` and `mbps` equal the 69b `P69ROW` values on all 72 matched rows; the worst relative gap is 7·10⁻¹⁶ [rows].
- **Proxy.** For each 10 s mark k, take the lowest leg-i `qcwnd` on ticks with |t − 10k| ≤ 0.6 s that sit below 0.6 ×
  the leg's median.
  - That is quinn's ProbeRtt window, D = 0.75 · b̂ · m̂ [code].
  - It is expressed as b̂·m̂ = D / 0.75 / 1 254 B, in datagrams.
  - **X_first** is the first mark (t ≈ 10 s), used for goodput and in-order delay.
  - **X̄** is the mean over marks, used for wire RTT.
  - **The dip is not fixed within a row: b̂ only rises.** Over the row the dip rises on 60 of 78 c2 rows and 40 of 96
    c8 rows, and falls on 4 of each [rows].
  - **Ranges (X̄) [rows]:**
    - c2 leg 0: 344–1 741 datagrams (median 607);
    - c8 leg 0: 328–2 196 (526);
    - c8 leg 1: 119–2 186 (548).
- **Anchor.** On `quinn-bhat`'s 36 rows of 69b and 70a c8 [rows]:
  - w₀ = qcwnd₀ / C₀ within 2 ms on 31 of 36 (`vm2.py`: 33 of 36 on t ∈ [10, 40]; the rest are within 2.2–15 ms);
  - per-mark b̂·m̂ is 300–1 219 datagrams;
  - per-row X̄ is 328–939 (`quinn-bhat`'s modal-dip reading: 342–973).
- **Groups.** A group is one session directory, cell, store, arm and seed.
  - Its rows share the binary, the environment and the client-side netem seeds.
  - The server-side netem seed is random per row: 97 of 97 c8 and 78 of 78 c2 rows differ (`truth2.out`) [rows].
  - Every fit is within-group, on groups with ≥ 2 rows; smoke and rehearsal rows are dropped.
- **Late set (headline):** the stock-quinn arms of 69a, 69b, 69c and 70a, with three exclusions:
  - 69b stages l and p are dropped: they use the BASEP binary with `RWM_PERF_RATE_MBIT` set;
  - **Realtime rows are dropped from the fits** (69b/rt and 69c1/d, 48 c2 rows): they are 100 MB transfers of about
    11.5 s, with at most one mark, read before the row's steady window [rows].
- **Hint mix of what remains (`ld.log` headers) [rows]:**
  - c2: Bulk 66 rows, Auto 12 (69b/a);
  - c8: Bulk 84, Auto 12.
- **Main arms:** B, BASE, Bon/Boff and P2048, i.e. the BASE binary or 70a's, with `arm_env=''`.
- **Breadth set:** every other session.
- **Out of scope:**
  - c1s/c1d: 849 rows of median length 5.0 s; most never reach a mark [rows];
  - c3-25: §3.3.

## 2. Formulas (before numbers)

**F1: wire RTT of a window-bound leg** [code; `quinn-bhat` §4–5.1]

```
w_i = W_i / C_i,   W_i = 2·b̂m̂ + h,   D_i = 0.75·b̂m̂     ⇒     w_i = (8/3·D_i + h) / C_i
```

- **Symbols:**
  - W_i: quinn's ProbeBw window (gain 2, `Q:bbr/mod.rs:275–336`);
  - D_i: its ProbeRtt window (gain 0.75, `:276`);
  - h: max ack height;
  - C_i: the netem rate.
- **Predictions:**
  - w_i / (8/3 · D̄_i / C_i) = 1 for h = 0;
  - dw₀/dX = 2 · 1 254 B / 12.5 MB/s = 20 ms per 100 datagrams;
  - dW/dX = 2 datagrams per datagram.
- **Scope:** a leg whose wire RTT is its window over its rate, i.e. whose queue nothing else bounds first.
  - **Hypothesis (not established):** the store cap is one such bound. On one leg, w ≤ cap · s / C (§3.1).
  - h is about 5 % of W (`quinn-bhat` §4) [rows].

**F2: goodput, null** [inferred]. A window at or above the BDP keeps the leg full whatever its excess, so
d mbps / dX = 0 on a window-bound leg.

**F3: in-order delay and occupancy: no law claimed here.**
- **c2:** F01 records the in-order delay as the store's standing queue, 1.49–1.60 × 2048 / λ_src. The Little ratio
  here, io / (occ / srate), has a median of 1.58 [rows].
- **c8:** the ratio is 10.9 [rows], against F01's 10–14 × "the old holes".
- The fitted lines below are measured descriptors (`analyze.py`), not laws.

**Estimator (`analyze.py`):**
- within-group OLS, with a 95 % group bootstrap (2 000);
- the reverse-fit bound;
- within-group Theil–Sen (the median of pairwise slopes inside groups);
- within-group R² and Spearman;
- a permutation p (X shuffled within groups);
- a refit with host-lag co-regressors (client tick lag p50 and min; on c8, leg 1's X̄).

## 3. Question 1: how much of the spread between repeats the dip explains

Late set, Bulk + Auto (`analyze.out`) [rows]. b is per 100 datagrams of b̂·m̂.

| cell | metric | X | n / groups | OLS b [95 %] | Theil–Sen | R² | R² (main) | Spearman | perm p | SD Y |
|---|---|---|---|---|---|---|---|---|---|---|
| c8 | w₀ ms | X̄₀ | 96 / 22 | +10.9 [+7.9, +18.5] | +19.2 | **0.73** | 0.72 | +0.93 | 0.0005 | 30.2 ms |
| c8 | w₁ ms | X̄₁ | 89 / 21 | +4.1 [−2.3, +7.1] | — | 0.07 | 0.19 | +0.23 | 0.07 | 39.3 ms |
| c8 | io ms | X_first₀ | 96 / 22 | −79.7 [−99.4, −30.5] | −80.3 | 0.23 | 0.34 | −0.29 | 0.0005 | 405 ms |
| c8 | goodput Mbit/s | X_first₀ | 96 / 22 | +0.24 [+0.11, +0.28] | +0.23 | 0.17 | 0.32 | +0.22 | 0.005 | 1.42 |
| c8 | occ slots | X_first₀ | 96 / 22 | +0.19 | — | 0.04 | — | +0.04 | 0.33 | 2.3 (range 0) |
| c2 | w₀ ms | X̄₀ | 78 / 16 | +14.9 [+10.9, +21.8] | +20.9 | **0.80** | 0.79 | +0.95 | 0.0005 | 35.9 ms |
| c2 | io ms | X_first₀ | 78 / 16 | −0.15 [−0.83, +0.32] | — | 0.00 | 0.00 | +0.08 | 0.70 | 8.0 ms |
| c2 | goodput Mbit/s | X_first₀ | 78 / 16 | +0.013 [−0.004, +0.029] | — | 0.04 | 0.06 | +0.23 | 0.11 | 0.17 |
| c2 | goodput Mbit/s | X̄₀ | 78 / 16 | +0.029 [+0.014, +0.061] | — | 0.14 | 0.21 | +0.45 | 0.001 | 0.17 |
| c2 | occ slots | X_first₀ | 78 / 16 | −0.02 | — | 0.00 | — | −0.03 | 0.61 | 1.0 (range 0) |

Bulk alone gives the same picture [rows]:
- c8 w₀ R² 0.73, c8 io −82 (R² 0.26);
- c2 w₀ R² 0.78, c2 io R² 0.00.

### 3.1 Wire RTT

- **F1 holds in slope.** The plain OLS slope is pulled down by leverage, not by the law [rows]:

  | fit | c8 | c2 |
  |---|---|---|
  | within-group Theil–Sen | 19.2 ms per 100 datagrams | 20.9 |
  | OLS on X̄ < 1 000 | 18.3 [16.8, 19.7], R² 0.94 | 21.0 [19.4, 22.3], R² 0.92 |
  | window-bound rows only (supporting; this selection is on the outcome) | 19.2 | 20.7 |
  | median qcwnd₀ on X̄ | 1.975 [1.88, 2.01] datagrams per datagram (F1: 2) | 2.07 [1.97, 2.18] |

- **The leverage rows are the largest dips, and their wire RTT stops short of F1** [rows]:
  - **c8:** 69a/g1 BASE s7 r2, X̄ 2 196 datagrams, w₀ 213 ms against F1's 441 ms. It carries 41 % of Sxx.
  - **c2:** 69a/g2 BASE s42 r1, X̄ 1 741, w₀ 205 ms against F1's 349 ms. It carries 38 % of Sxx.
- **Level, no fitted constant.** The median of w₀ / (8/3 · D̄ / C) is 1.05 on both cells. It is 1.06, 1.05 and 1.03 by
  X̄ tercile on c8 [rows], so c8 keeps a 3–9 % shortfall at the top of the range.
- **F1's scope bound: hypothesis, not established.** On one leg the store cap may bound the queue, w ≤ cap · 1 254 B / C:
  - the c2 outlier's 205 ms is exactly 2 048 × 1 254 B / 12.5 MB/s [rows];
  - in the c2 cap sweeps (s56, s60, s61), caps of 128–384 give cap · s / C = 13–39 ms, and w₀ is 15–37 ms [rows].
- **Misfits of that hypothesis** [rows]:
  - cap-2048 c2 rows reach 253 ms (s51b) against 205 ms;
  - Auto rows reach 216–233 ms;
  - on c8 (two legs) the bound is not reached: w₀ is at most 0.63 × cap · s / C₀.
- **Not the netem queue limit.** Leg 0's netem drop fraction is flat across dip quartiles:
  - c8: 2.45–2.52 % (quartile medians), with a range of 2.43–2.57 %;
  - c2: 2.46–2.54 %.
  - That matches the configured GE loss of 2.53 % (1.3 / 51.3), and it tracks the seed (s42 2.44 %, s7 2.53 % on c8),
    not the dip (`truth2.out`) [rows].
  - So no tail drops appear at the largest windows [rows].
- **Host speed does not explain it.** With the host-lag co-regressors the coefficient stays at +9.2 (c8) and +10.0
  (c2), on X_first [rows].
- **Leg 1 (c8) is not window-bound:** the median ratio is 0.46 and R² is 0.07 (0.19 on main arms) [rows].
- **Breadth.** Spearman of the demeaned pairs is +0.76 on c2 and +0.90 on c8. X there is heavy-tailed (within-group SD
  1 700–5 600 datagrams), so OLS is not used there [rows].

### 3.2 In-order delay

- **c2: none.** R² 0.00 [rows]. c2's in-order delay is the store's standing queue under a pinned cap (F01; §4.1), so
  this null holds under that cap only.
- **c8: an association, and a fragile one** [rows]:

  | fit | slope per 100 datagrams | 95 % interval | R² | other |
  |---|---|---|---|---|
  | all rows | −79.7 | [−99, −30] | 0.23 | Theil–Sen −80.3 |
  | without the four rows with X_first ≥ 1 000 | −45.5 | [−95, +2] | 0.03 | Theil–Sen −67.4; Spearman −0.16, perm p 0.12 |
  | with host-lag co-regressors and leg 1's dip | −73 | [−94, −1] | — | — |

### 3.3 Negative control and replication

- **c3-25 is a sign-only control** [rows]:
  - it is one session (s61): a store-floor sweep with caps 12–2 048, a single 20 Mbit/s leg, and a store-bound sender;
  - 132 rows; leg 0's window binds on none of them.
  - **Same sign as c8:** in-order delay falls with the dip (Spearman −0.40) and goodput rises (+0.48).
  - **But no magnitude:** the log-log slopes are −0.005 and +0.001, against c8's −0.131 and +0.016. The spread of ln X
    is 1.62 there against 0.28 on c8.
  - So c3 shows a sign shared without a binding window. It does not show that the c8 association is host-driven.
- **c8 breadth does not replicate it** [rows]. On the same cell in older sessions at cap 4 096 (rows > 20 s; 241 rows,
  70 groups):
  - in-order delay: Spearman +0.10, log-log +0.015;
  - goodput: Spearman −0.08.
- **Verdict: the c8 in-order and goodput associations are not shown to be effects of the over-read** [inferred]. Nothing
  here shows them to be host-driven either.

## 4. Question 3: goodput

- **c2: immaterial on either proxy** [rows]:
  - X_first: +0.013 [−0.004, +0.028] per 100 datagrams;
  - X̄: +0.029 [+0.014, +0.061], Spearman +0.45, perm p 0.002;
  - **bound:** the upper 95 % end × one within-group SD of the dip gives +0.07 and +0.13 Mbit/s, ≤ 0.2 % of 76–89 Mbit/s.
- **c8: no cost.**
  - +0.24 [+0.11, +0.28] per 100 datagrams on X_first, R² 0.17; main arms +0.28 [+0.22, +0.32] [rows].
  - Without the four rows with X_first ≥ 1 000: +0.20 [−0.004, +0.40], R² 0.04 [rows].
  - It does not replicate in breadth at cap 4 096 (§3.3) [rows].
  - At most a small gain, not attributed.
- **Scope.** Both nulls are measured under the pinned store cap (§4.1). With the cap off its ceiling, the over-read's
  queue would sit in front of a store that could follow it, and nothing here measures that [inferred].

### 4.1 Store occupancy: the existing F01 defect

- **The occupancy median sits at the cap.** The within-group range is 0 slots on c2 and c8 [rows].
- **Bind fraction** (share of ticks with `win` a ≥ b over 6 s ≤ t ≤ last − 2 s) [rows]:

  | cell | Bulk | Auto | Realtime |
  |---|---|---|---|
  | c8 | 0.76 (0.68–0.83) | 0.71 (0.67–0.78) | — |
  | c2 | 0.70 (0.62–0.78) | 0.55 (0.50–0.59) | 0.13 (0.00–0.36) |

  - The pooled c2 figure of 0.65 in the first version was a mixture of hints.
- **This is ledger F01** (pooled store cap; "PINNED(c8, c1s, c2 at every δ)") and node `store-defect-cap-constant`.
  The fractions above are added to F01's regime field.
- **A store reading through this median is degenerate** (MEASUREMENT DISCIPLINE 17–18) and cannot show the over-read.

## 5. Question 2: registered clauses on main's wire RTT or in-order delay

### 5.1 Rule (fixed before reading the margins)

- **σ, the spread of the clause's own statistic.** It is the SD of a median of n rows, from n draws of the pooled
  within-group log deviations (late set, rescaled by √(k / (k − 1)) for a group of k), taken by hint where the clause's
  hint is known.
  - **Ratios of two stock-quinn arms:** × √2.
  - **A `bbr_rs` arm** carries no draw.
- **The dip's share is a bracket.**
  - **σ_lo** is the dip component at the OLS elasticity, and is used only where the slope is attributed: wire RTT.
  - **For in-order delay σ_lo = 0**, because the slope is an association (§3.3).
  - **σ_tot** is all within-group host spread.
- **Classes:**
  - **at risk:** |margin| < 2 σ_lo;
  - **within host spread:** 2 σ_lo ≤ |margin| < 2 σ_tot. The dip's share of that spread is unknown.
- **41d resolution checks are out of the rule.** Their q95 and their tolerance both come from the same 12 BASE rows
  (tol = max(floor, half-range / median)), so the check is not dip-sensitive (`sig.out`, `sig2.out`) [rows]:
  - **c8:** P(q95 > tol) ≈ 0.11 under redraws, whether the spread is full, has the dip component removed, or is halved;
  - **c2:** the 5 % floor binds and P ≈ 0.01.

**σ (log), lo..tot (`analyze.out`) [rows]:**

| statistic | n = 1 | n = 3 | n = 6 | n = 12 |
|---|---|---|---|---|
| c8 in-order, Bulk | 0..10.0 % | 0..6.3 % | 0..4.3 % | 0..3.2 % |
| c8 in-order, Auto | 0..25.8 % | 0..14.3 % | 0..8.4 % | 0..5.7 % |
| c2 in-order, Bulk | 0..2.3 % | 0..1.5 % | 0..1.1 % | 0..0.8 % |
| c2 in-order, Auto | 0..2.7 % | 0..2.1 % | 0..1.5 % | 0..1.0 % |
| c8 w₀, Bulk | 22.0..23.3 % | 13.6..16.5 % | 8.9..11.4 % | 6.7..8.5 % |
| c2 w₀, Bulk (elasticity 0.85) | 24.1..25.6 % | 14.6..17.6 % | 9.6..11.7 % | 6.6..8.9 % |
| c8 w₁, Bulk | 2.7..14.9 % | 1.6..9.9 % | 1.1..7.1 % | 0.8..5.5 % |

- **The c8 Auto in-order σ is large** because one 69b/a B group has a within-group ln SD of 34.5 %. Pooled c8 σ_tot
  is 12.8 % with it and 9.7 % without it (`sig.out`) [rows].

**Caveats** [inferred]:
- For older sessions (vmb1, s54, s56, plan 68), the late set's σ is applied.
- The source-phase D (plan 70, `bbrrs-c8-delay`) and late-window means (s54b, s56) take the whole-row σ.

### 5.2 Clauses

The clauses come from a read-only sweep of the `reg-*.md`, registration and status docs and the scored files. Every
margin below was checked against its cited score line.

**At risk (|margin| < 2 σ_lo):** none.
- σ_lo is 0 for every in-order clause.
- Every wire-RTT clause has a margin above 2 σ_tot (see "Clear" below).

**Within host spread** (2 σ_lo ≤ |margin| < 2 σ_tot; the dip's share is unknown) [rows; margins from the cited lines]:

| clause (registered) | scored line | hint, n | margin | 2 σ_tot |
|---|---|---|---|---|
| 69c1 c8 Z/B in-order within ±1.1 % (`reg-bbrrs-alone.md:260`, reported prediction) | `bbrrs69c/69c1/g3/host-score.txt:314`, Z/B 1.034 | Bulk, 12 + 12 | −2.3 pp (outside) | 9.1 % |
| `bbrrs-c8-delay` §6 C2: main B rows 3.8–5.3 s, absolute per row (MISS) | `bbrrs-69c1-c8.md:36`, 3.71 s, 1 of 12 below | Bulk, per row | −2.4 % | 20.0 % |
| s54b in-order prediction: B2048 late mean 4.8–5.6 s (`p0-dwell-diag.md:489`; listed under Misses, `status.md:4205`) | `s54/rep54b-score.txt:32`, median 5.63 | Bulk, 6 | −0.5 % | 8.7 % |
| plan 70 A3: RP1536 − P1536 in 1.3–2.3 s (RP is `bbr_rs`) | `s70/score.txt:174`, 1.407 PASS EDGE | Bulk, 6 | +0.107 s = +3.7 % of P1536's 2.86 s | 8.7 % |
| `bbrrs-c8-delay` C1: R4/B 1.35–1.50 | `bbrrs-69c1-c8.md:28–54`, 1.430 | Bulk, 12 | +4.8 % (log) | 6.4 % |
| 69c1 c8 R4/B point 1.342 (`reg-bbrrs-alone.md:250`) | `host-score.txt:314`, 1.430 | Bulk, 12 | 6.4 % off the point | 6.4 % |
| s56 c8 late mean W1280 [0.34, 0.39] | `s56/rep56-score-vm.txt:279`, 0.370 IN | Bulk, 4 | +5.3 % | 10.2 % |
| s56 c8 late mean W768 [0.18, 0.26] | same line, 0.164 OUT | Bulk, 4 | −9.3 % | 10.2 % |
| plan 68 K8 c8 R4/BASE 1.30–1.60 (directional) | `hoff68/rep68/score.txt:50`, 1.454 | Bulk, 3 | +9.6 % | 12.6 % |
| 69b A c8 Z/B in-order ±25 % (`reg-handoff-gate.md:979`) | `hoff69/69b/a/score.txt:51`, diff −0.119 | Auto, 6 + 6 | +0.161 (log) | 23.9 % |
| 69c1 c2 Z/B in-order within ±1.1 % | `host-score.txt:308`, 1.016 | Bulk, 12 + 12 | −0.5 pp (outside) | 2.3 % |
| plan 68 K2 c2 R4/BASE 0.98–1.06 (directional, `reg-handoff-gate.md:94`) | `hoff68/rep68/score.txt:37`, 0.978 | Bulk, 3 | −0.2 % | 3.0 % |

- **The C2 row's dip is mid-range.** The row below 3.8 s has a dip of 519 datagrams, against 276–1 233 in its group
  (`c2row.out`) [rows].
- **The C2 and s54b MISS labels are labels inside the row spread.** No gate verdict rests on them.

**Clear** (|margin| ≥ 2 σ_tot):
- **41d x-margins:**
  - c8: +12.4 to +19.4 pp against 9.1 %;
  - c2: +3.2 to +5.3 pp against 2.3 %.
- **69c1 G3 R4/B c8 +43 %:** FAIL, at −29.9 pp from tolerance.
- **69b K R4/B > 1:** +0.294 (log).
- **69b A c2 Z/B ±25 %:** +0.215 (log).
- **Plan 70:**
  - A1 FAIL, −0.218;
  - A5 FAIL, −0.374;
  - P2048 control, +0.104;
  - P1024 control, +0.106.
- **s56:** W512 to W224, −0.38 to −0.45.
- **Wire-RTT ratio clauses:**
  - 69c1 R4/B ≤ 0.7: c2 0.223, log margin 1.14 against 2 σ_tot 17.7 %;
  - 69c1 R4/B ≤ 0.7, c8 slow leg: 0.356, log margin 0.68 against 11 %;
  - 48b CAND/BASE ≤ 0.3: c2 0.203, log margin 0.39;
  - 48b CAND/BASE ≤ 0.6: c8 leg 1 0.361.
- **s46c peak-wrtt witnesses:** −450 ms against a per-row σ_tot of about 25 %.

**Not clauses:**
- **The 48b BASE c2 wire RTT of 95–137 ms** (`status/48:296`) is the prediction table's context, not a clause.
- **s54b F1 to F6** are not in-order clauses. F1 is the old-holes falsifier.

**Not assessed:**
- **place38/41 lock-out counts.** These are per-row rtt ≥ 3 × wrtt tests with margins of ±1 row.
- **s51b family p-values.**

## 6. Consequences

- **K14, one effect:** the over-read sets leg 0's wire RTT per row by F1. It does so in slope (Theil–Sen 19–21 against
  20 ms per 100 datagrams) and in level (ratio 1.05), on both cells, until another bound stops the queue.
- **K14, the rest:**
  - c2 in-order delay and goodput show no measurable effect under the pinned store cap (F01);
  - c8 in-order delay and goodput are fragile associations that do not replicate;
  - store occupancy is F01's pinned reading.
- **The over-read persists on main.** It sets a per-row wire RTT spread of 22–23 % (σ_tot, one row) on leg 0.
- **Clauses:**
  - no wire-RTT clause is near its margin;
  - twelve in-order clauses or readings sit within host spread;
  - c8 in-order bands narrower than about ±9 % (n = 6, Bulk) or ±6.4 % (n = 12) are inside 2 σ_tot by construction.
- **Not done here:**
  - whether the store cap is F1's scope bound (§3.1; misfits listed);
  - the c8 shortfall of 3–9 % at the top of the dip range;
  - a store reading that is not pinned.

## 7. Files (`quinn-vm-overread/`)

| file | what |
|---|---|
| `survey.py` → `survey.out` | stock-quinn client logs per archive and cell; 2 444 unique |
| `extract.py` → `rows.jsonl`, `extract.err` | one record per row (§1) |
| `analyze.py` → `analyze.out` | fits, Theil–Sen and leverage, absolute law, σ by hint, confounder refit, store-cap hypothesis, c3 control and breadth replication, facts behind §1 (dip rises, ranges, Little ratios, anchor, P69ROW) |
| `truth.py` → `truth.json`; `truth2.py` → `truth2.out` | netem drops by dip quartile; server netem seeds (review scripts) |
| `sig.py` → `sig.out`; `sig2.py` → `sig2.out` | 41d resolution under redraws; σ variants (review scripts) |
| `c2row.py` → `c2row.out` | the 69c1 G3 c8 main rows behind clause C2 |

Run each script with `python -I`, from outside `docs/l1-raw`:

1. `extract.py <docs/l1-raw> > rows.jsonl`
2. `analyze.py rows.jsonl <docs/l1-raw>`
3. `truth.py <docs/l1-raw> rows.jsonl hoff69/69a/g1/diag-ld.tgz hoff69/69a/g2/diag-ld.tgz hoff69/69b/a/diag-ld.tgz hoff69/69b/k/diag-ld.tgz bbrrs69c/69c1/g3/diag-ld.tgz s70/run70a.tgz > truth.json`
4. `sig.py rows.jsonl 0.05`

The random seeds are fixed. `truth2.out` counts 97 c8 rows: it does not drop 70a's smoke row.
