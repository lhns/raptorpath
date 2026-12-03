# quinn-vm-overread: what quinn's stock-BBR over-read does to main on the VM (stored rows; 2026-12-03)

Node `cc-defect-quinn-bhat-vm-overread`, ledger K14. Host only: stored VM rows under `docs/l1-raw`. No VM, no
engine change. Builds on `quinn-bhat.md` §4 and §5.1. Scripts and outputs are in `quinn-vm-overread/` (§7).

Tags: **[rows]** read from stored rows by a script here; **[code]** from quinn's source as quoted in
`quinn-bhat.md` §1; **[inferred]** a step of reasoning that no row or code line shows directly.

## 0. Result

1. **Wire RTT, leg 0: the dip level explains most of the spread between repeats on c8, about half on c2.**
   - **c8:** within-group R² 0.73, Spearman +0.93 (96 rows, 22 groups) [rows].
   - **c2:** R² 0.43, Spearman +0.69 (106 rows, 25 groups) [rows].
   - **The law holds in level with no fitted constant:** w₀ / (8/3 · D̄₀ / C₀) has a median of 1.05 on c8
     (p10–p90 0.99–1.12) [rows].
   - **Leg 1 (c8) is not window-bound** (ratio median 0.46). Its dip explains R² 0.07 [rows].
2. **In-order delay: nothing on c2, a material negative effect on c8.**
   - **c2:** R² 0.00, slope −0.3 ms per 100 datagrams [−1.0, +0.3] [rows].
   - **c8:** R² 0.23 (main arms 0.34), slope −80 ms per 100 datagrams [−99, −34] [rows]. **A higher dip
     lowers in-order delay** by 3.7 % per row (one within-group SD of the dip) [rows].
3. **Store occupancy has no spread to explain.**
   - The median sits at the cap: the median within-group range is 0 slots on c2 and c8.
   - The cap binds on 0.75 of c8 ticks and 0.56 of c2 ticks [rows]. That is a pinned metric (§4.4).
4. **Goodput: immaterial on c2, a small gain on c8.**
   - **c2:** +0.03 Mbit/s per 100 datagrams [−0.005, +0.065], at most 0.16 Mbit/s (0.2 %) across one
     within-group SD of the dip [rows].
   - **c8:** +0.28 Mbit/s per 100 datagrams [+0.18, +0.34] (R² 0.22), about +0.7 Mbit/s (0.7 %) per SD
     [rows].
   - **Direction: a higher over-read gains rate.** It does not cost it.
5. **Clauses at risk** by the rule fixed in §5.1 (margin below twice the dip-only SD of the clause statistic):
   - **Wire RTT:** none of the wire-RTT clauses.
   - **In-order delay, four c8 clauses or readings and one c2 directional reading.** Each sits within the dip's
     own draw:
     - 69c1 c8 Z/B within ±1.1 %;
     - `bbrrs-c8-delay` C2, "B rows 3.8–5.3 s";
     - s54b F1, B2048 late mean 4.8–5.6 s;
     - plan 68 K2 c2 R4/BASE, 0.98–1.06 (a directional reading).
   - **One near clause:** plan 70 A3, RP1536 − P1536 ≥ 1.3 s, at 2.5 σ.
   - **No verdict changes on the dip alone.** Every one of them is a band or a point that the dip's own
     draw makes unresolvable.

## 1. Rows and proxy

- **Pool.** Every client log under `docs/l1-raw` (loose, and members of `.tgz` read in memory) that says
  `quinn congestion controller: BBR (shipped default`.
  - 2 444 unique logs, with 11 duplicates skipped by hash. 2 404 records; 24 logs have < 10 DIAG ticks, and 16
    use pre-convention names (all c1s/c1d) (`extract.err`) [rows].
- **Metrics per row (`extract.py`).**
  - leg wire RTT `w_i`: median `wrtt` over 6 s ≤ t ≤ last − 2 s;
  - in-order delay `io`: the scorer's whole-row mean, `threadp1_parse.inorder_delay` as in `stage69b.py`;
  - goodput `mbps`: the run's summary JSON;
  - store occupancy `occ`: median of `[DIAG] win=a/b`'s a, with the bind fraction a ≥ b;
  - leg 0's share of datagrams.
  - **Check.** `io` and `mbps` equal the 69b `P69ROW` values on all 72 matched rows (worst relative gap
    7·10⁻¹⁶) [rows].
- **Proxy.** Per 10 s mark k, the lowest leg-i `qcwnd` on ticks with |t − 10k| ≤ 0.6 s below 0.6 × the leg's
  median. That is quinn's ProbeRtt window D = 0.75 · b̂ · m̂ [code]. It is expressed as b̂·m̂ = D / 0.75 / 1 254 B
  datagrams, `quinn-bhat`'s unit.
  - **X_first:** the first mark (t ≈ 10 s). It is set before most of the row runs, so a slow row cannot raise
    it by living longer. Used for goodput and in-order delay.
  - **X̄:** the mean over marks: the level the window had through the row. Used for wire RTT.
  - **The level is not fixed within a row.** b̂ only rises, so the dip rises over the row on 62 of 84 c2 rows
    and 40 of 96 c8 rows with ≥ 2 marks; it falls on 8 and 4 [rows]. `quinn-bhat` §5.1's "one level per row"
    is a first approximation.
  - **Range** (late set, X̄): c2 leg 0 166–2 042 datagrams (median 589); c8 leg 0 328–2 196 (526); c8 leg 1
    119–2 186 (548) [rows].
- **Anchor reproduced.** On `quinn-bhat`'s 69b/70a c8 rows (the smoke row excluded):
  - w₀ = qcwnd₀ / C₀ within 2 ms on 32 of 37 rows (`vm2.py`: 33 of 36 on t ∈ [10, 40]). The other five are
    within 2.2–15 ms [rows];
  - b̂·m̂ 314–973 datagrams [rows].
- **Comparison.** A group is one session directory, cell, store, arm and seed: the same binary, environment
  and netem seeds, so its repeats differ by host timing.
  - Every fit is within-group, with X and Y demeaned per group, on groups with ≥ 2 rows. Smoke and rehearsal
    rows are dropped.
  - **Headline set ("late"):** 69a, 69b, 69c and 70a, stock-quinn arms. Main arms are B, BASE, Bon/Boff and P2048
    (BASE binary or 70a's, `arm_env=''` in the `ld.log` headers).
  - **Breadth:** every other session.
- **Out of scope.**
  - **c1s/c1d:** 849 rows with median length 5.0 s; most never reach the 10 s ProbeRtt mark [rows].
  - **c3-25:** leg 0's window binds on 0 of 144 rows; the cap binds on 0.86 of ticks [rows].

## 2. Formulas (before numbers)

**F1, wire RTT of a window-bound leg** [code; `quinn-bhat` §4–5.1]. Each symbol:
- W_i, quinn's ProbeBw window (gain 2, `Q:bbr/mod.rs:275–336`);
- D_i, its ProbeRtt window (gain 0.75, `:276`);
- h, max ack height;
- C_i, the netem rate (the row's `QDISC` line).

```
w_i = W_i / C_i,   W_i = 2·b̂m̂ + h,   D_i = 0.75·b̂m̂     ⇒     w_i = (8/3·D_i + h) / C_i
```

- **Predictions:**
  - with h = 0, w_i / (8/3 · D̄_i / C_i) = 1;
  - within a group, dw₀/dX = 2 · 1 254 B / 12.5 MB/s = **20 ms per 100 datagrams** on a 100 Mbit/s leg;
  - the elasticity d ln w / d ln X is 1.
- **Scope:** only where the leg is window-bound, that is wire RTT = qcwnd / C (§1's binding test).
- `quinn-bhat` §4's ProbeBw/ProbeRtt ratio of 2.82, against 8/3 = 2.67, puts h at about 5 % of W [rows].

**F2, goodput, the null** [inferred]. If the window is ≥ the BDP, the leg stays full whatever the window's excess.
- So **d mbps / dX = 0** on a window-bound leg. A non-zero slope means the excess window changes something else,
  such as the leg split or the stalls.

**F3, in-order delay and occupancy: no law is claimed.**
- **Little's law does not close.** io = occ / (source symbol rate) fails on these rows: the ratio
  io / (occ / srate) has a median of 1.51 on c2 and 10.7 on c8 (late set) [rows]. The scorer's in-order delay
  counts time before the store as well.
- **What is fitted instead:** a within-group line and an elasticity, as measured descriptors only. They carry
  provenance "measured, `analyze.py`" and are not laws (CLAUDE.md, FORMULA-FIRST).

**Estimator** (`analyze.py`). It reports:
- the within-group OLS slope b with a 95 % group-bootstrap interval (2 000);
- the reverse-fit bound (1 / slope of X on Y), the other end of the errors-in-variables bracket;
- the within-group R² and Spearman;
- a permutation p, with X shuffled within groups (2 000);
- the pooled within-group SD of Y.

## 3. Question 1: share of the between-repeat spread explained by the dip

Late set, within-group (`analyze.out`) [rows]. b is per 100 datagrams of b̂·m̂. "SD Y" is the pooled within-group
SD. "R² (main)" is the late set restricted to main arms.

| cell | metric | X | n / groups | b [95 %] | reverse bound | R² | R² (main) | Spearman | perm p | SD Y |
|---|---|---|---|---|---|---|---|---|---|---|
| c8 | w₀ ms | X̄₀ | 96 / 22 | +10.9 [+8.0, +18.5] | +15.0 | **0.73** | 0.72 | +0.93 | 0.0005 | 30.2 ms |
| c8 | w₁ ms | X̄₁ | 89 / 21 | +4.1 [−2.2, +7.0] | +60 | 0.07 | 0.19 | +0.23 | 0.07 | 39.3 ms |
| c8 | io ms | X_first₀ | 96 / 22 | −79.7 [−98.6, −33.8] | −353 | **0.23** | 0.34 | −0.29 | 0.0005 | 405 ms |
| c8 | goodput Mbit/s | X_first₀ | 96 / 22 | +0.24 [+0.11, +0.28] | +1.42 | 0.17 | 0.32 | +0.22 | 0.004 | 1.42 |
| c8 | occ slots | X_first₀ | 96 / 22 | +0.19 | — | 0.04 | 0.04 | +0.04 | 0.36 | 2.3 (range 0) |
| c8 | leg-0 share | X_first₀ | 96 / 22 | +0.0003 | — | 0.12 | 0.17 | +0.49 | 0.05 | 0.0019 |
| c2 | w₀ ms | X̄₀ | 106 / 25 | +9.2 [+4.2, +15.8] | +21.3 | **0.43** | 0.50 | +0.69 | 0.0005 | 32.1 ms |
| c2 | io ms | X_first₀ | 105 / 25 | −0.28 [−0.99, +0.28] | — | 0.01 | 0.00 | +0.08 | 0.58 | 8.7 ms |
| c2 | goodput Mbit/s | X_first₀ | 105 / 25 | +0.018 [−0.005, +0.045] | — | 0.02 | 0.05 | +0.20 | 0.29 | 0.31 |
| c2 | occ slots | X_first₀ | 105 / 25 | −4.4 [−16.7, +4.6] | — | 0.02 | 0.01 | −0.00 | 0.63 | 82 (range 0) |

### 3.1 Wire RTT

- **Level: the law holds without a fitted constant.**
  - w / (8/3 · D̄ / C) has a median of 1.05 on c8 leg 0 (p10–p90 0.99–1.12, 96 rows) [rows].
  - On c2 the median is 1.04, but p10 is 0.37: leg 0 binds on 92 of 138 rows [rows].
- **Slope: shallower than F1.** Within a group w₀ rises 10–11 ms per 100 datagrams (bracket up to 15) against
  F1's 20. The elasticity is 0.75 on c8 and 0.41 on c2, against 1 [rows].
  - **Larger windows add less RTT than F1 predicts.** On c8 the absolute ratio is near 1 at the median, so
    [inferred] the shortfall sits at the top of the range.
  - **Candidate, not shown:** a queue cap in front of the window. netem's `limit 1000` counts skbs. With GSO 3–6
    datagrams per skb, that is about 0.3–0.6 s at 100 Mbit/s, which is not binding at 200 ms. The cause is open.
- **Leg 1 (c8)** is not window-bound: w₁ / (8/3 · D̄₁ / C₁) has a median of 0.46 [rows]. Its dip explains R² 0.07
  (main arms 0.19), so most of leg 1's spread comes from elsewhere.
- **Breadth** (older sessions: 328 c2 and 338 c8 rows with X̄):
  - Spearman of the demeaned pairs is +0.76 on c2 and +0.90 on c8 [rows];
  - their X distribution is heavy-tailed (within-group SD 3 000–5 600 datagrams, against 240 in the late set), so
    OLS and R² there are dominated by a few rows and are not used [rows];
  - the rank association is the same.

### 3.2 In-order delay

- **c2: none.** R² 0.00–0.01 [rows]. The c2 in-order delay moves 8.7 ms (SD) between repeats while leg 0's wire
  RTT moves 32 ms. [inferred] The scorer's delay on c2 is not set by leg 0's queue.
- **c8: negative and material.** −80 ms per 100 datagrams (main arms −83 [−103, −40]); elasticity −0.13 to
  −0.17; R² 0.23 (0.34 on main arms) [rows]. Per row, the dip-only SD of ln io is 3.7 % (§5) [rows].
- **Mechanism (not shown):** leg 0's share of datagrams rises with the dip (Spearman +0.49, +0.03 pp per 100
  datagrams) [rows]. [inferred] A larger leg-0 window takes slightly more off the 20 Mbit/s leg, whose
  head-of-line holes dominate c8's 1.5–4.8 s in-order delay. The share moves by about 0.1 pp, so this is a
  candidate, not an account.

## 4. Question 3: goodput

- **c2: immaterial, with a bound.**
  - The upper 95 % end is +0.065 Mbit/s per 100 datagrams. Across one within-group SD of the dip (251 datagrams)
    that is at most +0.16 Mbit/s, 0.2 % of 76–89 Mbit/s [rows].
  - The reverse-fit bound (+0.82 per 100) is not informative at R² 0.02.
  - F2's null holds within its interval.
- **c8: a small gain, not a cost.**
  - +0.24 to +0.28 Mbit/s per 100 datagrams, interval [+0.11, +0.34]; main arms +0.28 [+0.22, +0.31]; R² 0.17–0.35
    [rows].
  - Per within-group SD of the dip (240–300 datagrams): +0.7 to +0.8 Mbit/s, 0.7–0.8 % of 98–100 Mbit/s [rows].
  - F2's null is rejected on c8. That is consistent with the share shift of §3.2 [inferred].
- **Materiality.**
  - On c2 the effect sits below every goodput tolerance in use (±1.5 %, `TOL69`) [rows; `hoff69/69b/a/score.txt`].
  - On c8 a per-row effect of about 0.8 % is about half of a 1.5 % tolerance. For a median of 6 rows it is
    0.15 Mbit/s (0.19 %) [rows].
  - **No goodput clause is at risk from the dip.**

### 4.1 Store occupancy: a pinned metric (defect finding, not a footnote)

- **The median occupancy is at the cap.**
  - c8: the cap binds on 0.75 of ticks (p10–p90 0.70–0.80) and the median within-group range is 0 slots;
  - c2: 0.56 of ticks (main arms 0.62), range 0;
  - c3-25: 0.86 [rows].
- **What that means:** the median cannot show the over-read. It is not evidence that the store is unaffected.
- **Required next step:** by CLAUDE.md (FORMULA-FIRST, MEASUREMENT DISCIPLINE 17–18), a store law measured through
  this median is degenerate over this range and needs a ledger verdict. The cap's bind fraction is the gauge to
  report beside any store reading.

## 5. Question 2: registered clauses on main's wire RTT or in-order delay

### 5.1 Rule (fixed before reading the margins)

- **Dip-only SD of the clause's own statistic, σ_dip.** For a median of n rows, n rows of the dip component are
  drawn from the pooled within-group distribution (late set, `analyze.py`): e · (ln X − group mean) in log space,
  or b · (X − group mean) in units.
- **Ratio clauses:** when both arms run stock quinn (Z/B, S2/S1), the variance doubles (× √2). A `bbr_rs` arm
  carries no draw.
- **At risk:** |margin| < 2 σ_dip in the clause's own units, for log or relative margins. **Near:** between 2 and
  3 σ_dip.

**σ_dip (late set) [rows]:**

| statistic | n = 1 (per row) | n = 3–4 | n = 6 | n = 12 |
|---|---|---|---|---|
| c8 in-order delay (log) | 3.7 % | 1.8 % | 1.5 % | 1.1 % |
| c2 in-order delay (log) | 0.30 % | 0.15 % | 0.12 % | 0.08 % |
| c8 w₀ (log) | 19.5 % | 9.7 % | 7.9 % | 5.8 % |
| c2 w₀ (log) | 12.4 % | 5.7 % | 4.4 % | 3.0 % |
| c8 w₁ (log) | 2.3 % | 1.0 % | 0.9 % | 0.7 % |

**Caveats:**
- **Older sessions.** For clauses scored there (s54, s56, place38/41), σ from the late set is applied [inferred].
- **Other statistics.** For the source-phase D (plan 70, `bbrrs-c8-delay`) and the late-window mean (s54b, s56),
  σ of the whole-row mean is used as a stand-in [inferred]. These statistics weight the same rows' delay
  differently.

### 5.2 Clauses

The clause list comes from a read-only sweep of `reg-*.md`, the registration and status docs, and the scored files
(`score.txt`, `host-score.txt`, `guard-score*.txt`). Margins for every at-risk clause were checked against the
score lines, cited.

**At risk** (|margin| < 2 σ_dip):

| clause (registered) | scored line | n | margin | 2 σ_dip | note |
|---|---|---|---|---|---|
| 69c1 c8 Z/B in-order within ±1.1 % (`reg-bbrrs-alone.md:260`, reported prediction) | `bbrrs69c/69c1/g3/host-score.txt:314` Z/B = 1.034 | 12 + 12 | −2.3 pp (outside) | 3.1 % (√2 · 1.08 %) | The band's half-width (1.1 %) is below σ_dip alone (1.5 %), so it cannot be resolved |
| `bbrrs-c8-delay` §6 C2: main B rows 3.8–5.3 s, absolute per row (`bbrrs-69c1-c8.md:36`, MISS) | 3.71 s, 1 of 12 rows below 3.8 | per row | −0.09 s (−2.4 %) | 7.4 % (0.28 s) | The miss is inside one row's dip draw. That row's own dip is mid-range (519 datagrams, against 276–1 233 in its group; `c2row.out`), so the dip does not explain this particular miss |
| s54b F1: B2048 late mean 4.8–5.6 s (`p0-dwell-diag.md:489`, MISS) | `s54/rep54b-score.txt:32`, median 5.63 | 6 | −0.03 s (−0.5 %) | 3.0 % | The miss is 0.3 σ_dip |
| plan 68 K2 c2 R4/BASE in-order 0.98–1.06 (`reg-handoff-gate.md:94`, "directional readings, not tests") | `hoff68/rep68/score.txt:23` (0.978) | 3 | −0.2 % | 0.35 % (n = 3, BASE only) | A directional reading |

**Near** (2–3 σ_dip):

| clause | line | margin | σ_dip |
|---|---|---|---|
| plan 70 A3: RP1536 − P1536 in 1.3–2.3 s (`reg-c8-store-place.md`) | `s70/score.txt`, 1.407 PASS EDGE | +0.107 s | about 43 ms (1.5 % of P1536's 2.86 s; RP is `bbr_rs`): 2.5 σ |

**Not at risk** (|margin| ≥ 3 σ_dip). Each entry gives margin, then σ_dip.

- **41d guard rank-minp, c8 in-order** (vmb1 G1, s54, s64, 69a G2): x-margins to tolerance +12.4 to +19.4 pp;
  σ_dip 1.5 %. The tests are on p, but the dip adds only about 1.5 % relative to each arm's median.
- **69c1 G3 R4/B c8 +43.0 % (A14, FAIL):** −29.9 pp outside, far beyond the dip; the verdict does not hang on it.
- **69b A c8 Z/B ±25 % (B4):** +0.161 log; σ_dip 2.1 %.
- **69b K R4/B > 1 (B8):** +0.294 log; σ_dip 1.5 %.
- **69c1 R4/B point 1.342 (B9):** observed 1.430, 6.4 % off the point; σ_dip 1.1 %. The dip does not explain the
  miss.
- **`bbrrs-c8-delay` C1 R4/B 1.35–1.50:** +0.048 log; σ_dip 1.1 %.
- **Plan 70 A1 (FAIL by −0.218 log), A5 (FAIL, −0.374), controls P2048 (+0.104) and P1024 (+0.106):** σ_dip 1.5 %.
- **s56 c8 late-mean bands, n = 4.**
  - W1280: +0.053 log;
  - W768: −0.093;
  - the rest: −0.38 to −0.45;
  - σ_dip 1.8 %. W1280 sits at 2.9 σ, at the edge of near.
- **s54b F2–F6:** +0.36 to +1.04 s on 0.35–1.37 s.
- **Wire-RTT ratios:**
  - 69c1 R4/B ≤ 0.7: c2 0.223, c8 slow leg 0.356;
  - 48b CAND/BASE: c2 ≤ 0.3 at 0.203; c8 leg 1 ≤ 0.6 at 0.361;
  - log margins of +0.39 or more against σ_dip ≤ 3 %.
- **48b BASE c2 wire RTT 95–137 ms (D4):** 108.5 ms, +13.5 ms against 2 σ_dip = 6.6 ms (n = 12, 3.0 %). Not at
  risk, though the margin is 4 σ.
- **s46c peak-wrtt witnesses:** −450 ms against a per-row σ of about 40 ms.
- **All c2 in-order clauses** (69a/69b/69c TOL69 and BAND69, s65 HL, s51b c2, 41d c2): σ_dip ≤ 0.35 %. The c2
  in-order delay does not carry the over-read.

**Not assessed:**
- **place38/41 lock-out counts.** The LOCKED test is rtt ≥ 3 × wrtt per row, with margins of ±1 row. Its dip
  sensitivity per row was not modelled.
- **s51b family p-values.** Not convertible to a margin. The dip's σ (2.1 % on a 6 v 6 ratio) is far below
  s51b's own A/A d80 of 50 % on c8 (`s51b/c8/score-vm.txt`).

## 6. Consequences

- **For K14:** the over-read's effect is now measured.
  - It sets leg 0's wire RTT per row (c8 R² 0.73, c2 0.43), by F1 in level.
  - It lowers c8 in-order delay (R² 0.23–0.34, 3.7 % per row) and raises c8 goodput slightly (+0.7 %).
  - It does nothing measurable on c2 in-order delay or goodput.
  - Store occupancy is pinned at the cap and cannot show it.
- **The direction matters for the remedy.** On c8 a larger over-read is mildly *better* for main's rate and
  in-order delay, so lowering b̂ toward the link (the `bbr_rs` track) is not expected to help those two by
  itself. It would shorten leg 0's queue.
- **Clauses:** five c8 in-order clauses or readings are within twice the dip's own draw; four are listed in §5.2
  as at risk and one as near. Any future c8 band on main's in-order delay narrower than about ±3 % (n = 6) or ±2 %
  (n = 12) is below 2 σ_dip by construction. Wire-RTT clauses scored so far have margins of 4 σ or more.

**Not done here:**
- **Why the window term is sublinear** (§3.1).
- **The c8 in-order mechanism** (§3.2). The leg-0 share is a candidate, not an account.
- **A store reading that is not pinned,** for example the occupancy below the cap, or quinn's send queue.

## 7. Files (`quinn-vm-overread/`)

| file | what |
|---|---|
| `survey.py` → `survey.out` | stock-quinn client logs per archive and cell; 2 444 unique |
| `extract.py` → `rows.jsonl`, `extract.err` | one record per row (§1) |
| `analyze.py` → `analyze.out` | the within-group fits, the absolute law check, σ_dip tables |
| `c2row.py` → `c2row.out` | the 69c1 G3 c8 main rows behind clause C2 |

Run with `python -I`, from a directory outside `docs/l1-raw`:
- `extract.py <docs/l1-raw> > rows.jsonl`;
- then `analyze.py rows.jsonl`.

The seed is fixed: `random.seed(1)`.
