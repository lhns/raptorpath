# bbr-scoring-audit: is the scoring or the gate wrong for our BBR? (2026-12-03, stored rows only)

Owner question: is our scoring, or the hand-off gate, wrong for `bbr_rs`? Two scored guards failed:
- `bbr_rs` alone (69c1 G3, `reg-bbrrs-alone.md` §14–15): FAIL p 0.0017;
- `bbr_rs` plus the gate (69a G1, `reg-handoff-gate.md` §18.1): FAIL p 0.0009.

Both are "no worse than main" tests: rank-minp over clause set v2's 22 clauses, one-sided, PASS iff p > 0.05.

Docs and host Python only: no engine change, no VM, no new rows. Every number is read from rows already committed and
already scored, so everything here is **post hoc**. Tags: [rows] read from committed rows by the scripts below;
[code] read from source; [inferred] a reading of measured numbers that the rows do not establish on their own.

Scripts and outputs (`bbr-scoring-audit/`; run from the repo root with `python -I`):

| script | output | what |
|---|---|---|
| `noise.py` | `noise.out` | §1: clause set v2 on every stored pair of identical or decision-identical arms, with the registered scorer |
| `busy.py` | `busy.out` | §2: link busy fraction per leg on the c2 and c8 guard rows (measurement-discipline rule 16) |
| `absolute.py` | `absolute.out` | `reg-bbr-stack-promotion.md` §7: its draft absolute criteria read on every stored stage (Bulk, Auto, paced, Realtime, low rate) |

**Scorer.** `tools/l1/place41b_score.py` on main. Its git blob is `4e533e41`, identical at `harness69c` `b93c019e`
(the 69c scorer of record) [code]. `noise.py` calls its `Pool`, `rank_scores`, `statistic_rank` and `resolution`
unchanged. It adds two things: the null distribution of the labelling min-p, to print each pair's critical min-p, and
median ratios. **It reproduces the three registered labels exactly**: G1 p 0.0009, G2 p 0.0728 and G3 p 0.0017, with
every clause p and x equal to `host-score.txt` [rows].

## 0. Answer

1. **The failures are not noise, but the CPU half of G1's is within reach of drift.** Every clause that carries G1's
   or G3's FAIL sits at p 0.0001, below its pair's critical min-p (0.0030–0.0031) [rows].
   - The non-CPU failing clauses (c2 and c8 goodput, c8 in-order delay) are never approached by identical arms
     (worst p 0.014–0.054).
   - The CPU clauses are: non-interleaved same-binary pairs reach p 0.0001–0.0009 on c1s, c2 and c8 CPU (G2's B
     against G3's B: c2 `cpu_cli` 1.065, `cpu_srv` 1.097). Interleaved pairs reach them only once (69a Z/B c2
     `cpu_cli`, p 0.0041 in the 12-clause family) [rows].
2. **But the test answers a different question from the owner's.** Three defects of the scoring, each measured:
   - **No margin.** The gate tests whether the candidate is worse at all, not whether it is worse by more than the
     clause's tolerance. c2 goodput fails G1 at −0.52 % and flags in G3 at −0.29 %, against a tolerance of 1.4 % [rows].
     Main's c2 rows are so tight (q95 |x| 0.0012–0.0033) that any loss of a few tenths of a per cent reads p 0.0001.
   - **A throughput clause at the link ceiling.** At c2 main keeps the bottleneck 99.7–99.9 % busy [rows, `busy.out`].
     The headroom is 0.1–0.3 %, under rule 16's 5 % (`measurement-discipline.md` 16: "the same check applies to
     no-regression clauses"). Main fills the link by holding about 100 ms of standing queue with an over-reading
     controller (§2).
   - **A reference that carries recorded defects.** Main's c8 in-order delay (4.3 s) is a hole backlog under a pinned
     store. Main's c2 goodput is a bufferbloat artefact. Main collapses on 6 of 24 long c1 rows, two of them DNFs,
     but no scored clause can see that (§2.3).
3. **The CPU clauses cannot tell instrument cost from noise at the 2–3 % level.**
   - A decision-identical build (Z, both arms off) flags c2 `cpu_cli/GB` at +2.6 % (p 0.0045) in 69a. Restricted to
     the 12 long-cell clauses, it would FAIL (family p 0.039) [rows].
   - The same build reads +0.6 % in 69c1, so the excess did not replicate.
   - The same binary drifts 3–5 % in CPU between two stages of one session and up to 10 % between sessions [rows].
4. **With a margin, the stack's guard (G1) would PASS** [rows, `noise.out` MARGIN]. Each candidate value was moved
   toward better by its clause's tolerance and rescored with the same scorer:
   - G1 reads family p 0.208. Its smallest clause is c1s `cpu_cli/GB` at p 0.0162, above the critical min-p 0.0035.
     G1's CPU medians exceed their tolerances by only 0.9–1.8 points (c1s +3.4 % against 2.4 %; c2 +8.1 % and +7.2 %
     against 6.3 %), and the B arm's own spread at those clauses (q95 |x| 2.0–3.4 %) covers that.
   - The gate's CPU price is real (owner republish timer, `reg-handoff-gate.md` §19.1) and F1 targets it. The guard
     with a margin cannot resolve it from noise; a diagnostics-off pair can.
   - A decision-identical pair (G2, Z against B) reads family p 1.000 with the margin.
5. **`bbr_rs` alone (G3) still FAILS with the margin:** family p 0.0015, on c8 in-order delay alone (+43 % against a
   tolerance of 13 %; p 0.0001, BELOW 0.0033) [rows]. Main's own 4.3 s there is the engine defect
   `rec-defect-full-store-holes`, which our BBR amplifies [rows]. Under an absolute delay bound, both arms fail it
   (`absolute.out`: B and R4 0/12 rows inside 165 ms, the stack 12/12).
6. **What would answer the owner's question** is a scored test of the stack against absolute requirements, with
   ratio-to-main reported beside it. `reg-bbr-stack-promotion.md` drafts it. Which numbers bind is the owner's call.

## 1. Noise audit (task 1)

### 1.1 Pairs, graded

| pair | arms | interleaved | binary | n per cell | cells |
|---|---|---|---|---|---|
| 69a G2 | B vs Z | yes | other binary, decision-identical (Z = CAND `cae42aff` with both arms off) | 12 + 12 | c1s, c1d, c2, c8 |
| 69c1 G3 Z | B vs Z | yes | as above | 12 + 12 | c2, c8 |
| 69b A | B vs Z | yes | as above, Auto | 6 + 6 | c2, c8 |
| 69b RT | B vs Z | yes | as above, Realtime ρ = 1 | 12 + 12 | c2 |
| 69c1 D | Boff vs Zoff, Bon vs Zon | yes | as above, Realtime, diagnostics off / on | 12 + 12 | c2 |
| 69a G1 B vs G2 B | B vs B | **no** (consecutive stages of one session) | same binary `dd0655d1` | 12 + 12 | all four |
| 69a G1 B / G2 B vs 69c1 G3 B | B vs B | **no** (other session) | same binary | 12 + 12 | all four |
| 69a G2 Z vs 69c1 G3 Z | Z vs Z | **no** (other session) | same binary `cae42aff` | 12 + 12 | c2, c8 |

- **No interleaved same-binary 12 + 12 pair exists on the v2 cells.** The only true A/A of this test is §41c's
  offline acceptance: 4.0–5.6 % false alarm over real and fresh splits of one arm, computed on c1 cells only, with
  the earlier clause set (v1, 26 clauses) and split-based (`docs/status/41c-the-merge-guard-rank-minp-12-12.md`). The off-Bulk form already lists that calibration as owed
  (`guard-offbulk.md` §3.3, the two-seat session).
- **Z is a different binary**, decision-identical by the sim trace identity (28 of 28 traces;
  `reg-handoff-gate.md` §18.3). A CPU gap between Z and B can therefore be a real cost of the instruments, not noise.
- **Non-interleaved same-binary pairs confound drift with the label.** They show what drift does to the test. They
  do not measure its false-alarm rate.
- **Random half-splits of one arm are the permutation group itself** (`guard-offbulk.md` §3.3), so they are not used
  as a false-fail rate. They appear only as the scorer's RESOLUTION (q95 |x|) in §1.4.

### 1.2 "Would FAIL", defined before reading

- **FAIL** means the pair's family p ≤ 0.05. The gate fails a pair exactly then.
- **BELOW** marks a clause whose p is at or below the pair's critical min-p, the 5 % point of the scorer's own null
  distribution of the labelling min-p. One clause BELOW is sufficient for the family to FAIL.
  - The critical min-p is 0.0030–0.0031 for 22 clauses, 0.0052–0.0072 for 12 and 0.0099–0.0226 for 6.
- **flag** marks an unadjusted clause p ≤ 0.05, reported only. With 22 clauses about one flag per pair is expected by
  chance.
- **Orientation.** Same-binary pairs are scored both ways round. Z-against-B pairs are also scored with the labels
  reversed (Z as the reference), because noise has no direction.

### 1.3 Per clause: identical-arm ratio, p, tolerance, verdict

Ratios are CAND/BASE medians, with Z or the later sample as CAND. The p column is one-sided (that arm worse); the
reversed p is in `noise.out`. "tol" is the §21 tolerance the scorer prints. For goodput and CPU it is fixed per cell;
for `lag_E` and in-order delay it is the B arm's own half-range over its median, so it varies by session.

The "worst identical-arm p" column is the lowest p over the Bulk-cell pairs, either orientation: G2, G3's Z and the four same-binary pairs. The off-Bulk pairs (69b A and RT, 69c1 D) are in the family table below.

The last two columns give the failing guards' readings for comparison, written as ratio (p).

| cell | clause | tol | 69a G2 Z/B (p) | 69c1 Z/B (p) | worst identical-arm p, either side (pair) | identical arms FAIL? | G1 G/B (p) | G3 R4/B (p) |
|---|---|---|---|---|---|---|---|---|
| c1s | goodput | 0.049 | 1.016 (0.83) | – | 0.050 (G1B v G2B rev) | no | 1.075 (1.00) | 1.056 (1.00) |
| c1s | cpu_cli/GB | 0.024 | 1.016 (**0.0105**) | – | **0.0009 BELOW** (G2B v G3B) | **yes, non-interleaved** | **1.034 (0.0001)** | 0.997 (0.31) |
| c1s | cpu_srv/GB | 0.024 | 1.010 (0.33) | – | 0.021 (G1B v G2B rev) | no | 0.986 (0.83) | 1.001 (0.75) |
| c1s | lag_E_cli | 0.56–0.98 | 1.060 (0.43) | – | 0.010 (G1B v G2B rev) | no | 1.007 (0.61) | 0.913 (0.79) |
| c1s | lag_E_srv | 0.25–0.65 | 1.012 (0.60) | – | 0.013 (G1B v G2B rev) | no | 0.855 (0.92) | 0.823 (0.82) |
| c1d | goodput | 0.056 | 0.965 (0.20) | – | 0.038 (G1B v G2B rev) | no, but **blind** (§1.4) | 1.011 (0.88) | 1.052 (0.88) |
| c1d | cpu_cli/GB | 0.065 | 1.007 (0.10) | – | 0.028 | no | 1.035 (0.06) | 1.016 (0.18) |
| c1d | cpu_srv/GB | 0.065 | 1.004 (0.12) | – | 0.006 (G1B v G2B rev) | no | 1.006 (0.30) | 0.997 (0.28) |
| c1d | lag_E_cli | 0.30–1.01 | 1.095 (0.17) | – | 0.12 | no | 1.142 (0.57) | 1.089 (0.17) |
| c1d | lag_E_srv | 0.61–0.91 | 1.144 (0.23) | – | 0.23 | no | 0.972 (0.31) | 0.909 (0.86) |
| c2 | goodput | 0.014 | 0.999 (0.17) | 1.001 (0.73) | 0.054 (G2B v G3B) | no | **0.9948 (0.0001)** | 0.9971 (0.0049) |
| c2 | cpu_cli/GB | 0.063 | 1.026 (**0.0045**; **0.0041 BELOW** in the 12-clause family) | 1.006 (0.17) | **0.0001 BELOW** (G2B v G3B) | **yes: interleaved Z (12-clause family p 0.039), and non-interleaved** | **1.081 (0.0001)** | 0.997 (0.66) |
| c2 | cpu_srv/GB | 0.063 | 1.028 (0.048) | 1.005 (0.60) | **0.0003 BELOW** (G2B v G3B) | **yes, non-interleaved** | **1.072 (0.0001)** | 0.991 (0.74) |
| c2 | lag_E_cli | 0.26–0.36 | 0.935 (0.69) | 1.018 (0.30) | 0.17 | no | 1.064 (0.39) | 0.715 (1.00) |
| c2 | lag_E_srv | 0.26–0.48 | 0.875 (0.39) | 1.127 (**0.0072**) | **0.0072** (G3 Z) | no at 22 clauses (0.0072 > 0.0052 at 12), but **blind** (§1.4) | 1.157 (0.44) | 0.903 (0.73) |
| c2 | inorder_delay_mean | 0.050–0.052 | 1.007 (0.10) | 1.016 (0.13) | 0.10 | no | 0.127 (1.00) | 1.017 (0.026) |
| c8 | goodput | 0.040 | 1.011 (0.97; rev 0.037) | 1.005 (0.72) | 0.014 (Z v Z) | no | 1.081 (1.00) | **0.973 (0.0001)** |
| c8 | cpu_cli/GB | 0.116 | 1.013 (0.14) | 1.004 (0.53) | **0.0005 BELOW** (G2B v G3B), **0.0018 BELOW** (G1B v G2B rev) | **yes, non-interleaved** | **1.087 (0.0001)** | 1.030 (0.0066) |
| c8 | cpu_srv/GB | 0.116 | 1.014 (0.14) | 1.017 (0.25) | **0.0003 BELOW** (Z v Z) | **yes, non-interleaved** | 0.841 (1.00) | 1.033 (0.061) |
| c8 | lag_E_cli | 0.22–0.39 | 1.007 (0.48) | 1.060 (0.52) | 0.0098 (Z v Z) | no, but **blind** in G3's B (§1.4) | 0.892 (0.99) | 1.189 (0.084) |
| c8 | lag_E_srv | 0.22–0.41 | 1.170 (0.31) | 0.949 (0.82) | 0.19 | no | 0.940 (0.42) | 1.244 (0.086) |
| c8 | inorder_delay_mean | 0.13–0.22 | 1.007 (0.70) | 1.034 (0.12) | 0.053 (Z v Z) | no | 0.027 (1.00) | **1.430 (0.0001)** |

**Family p of each pair** [rows, `noise.out`]:

| pair | clauses | family p | reversed | reads |
|---|---|---|---|---|
| 69a G2, B vs Z (registered) | 22 | 0.0728 | – | PASS, near the line; argmin c2 `cpu_cli/GB` |
| 69a G2, c2 + c8 only | 12 | **0.0394** | 0.287 | **FAIL** on c2 `cpu_cli/GB` (0.0041 < 0.0055) |
| 69c1 G3, B vs Z | 12 | 0.0657 | 0.841 | PASS, near the line; argmin c2 `lag_E_srv` (a blind clause) |
| 69b A, B vs Z (6 + 6) | 12 | 0.201 | 0.054 | PASS |
| 69b RT, B vs Z | 6 | **0.0004** | **0.0010** | **FAIL** both ways: CPU +8 % / +14 % under DIAG, and in-order delay 0.863 (reversed) |
| 69c1 D, Boff vs Zoff | 6 (3 read) | 0.745 | 0.475 | PASS. `lag_E` and in-order delay are absent with diagnostics off, and the scorer fills them neutral |
| 69c1 D, Bon vs Zon | 6 | 0.801 | 0.845 | PASS: 69b RT's CPU excess did not replicate |
| G1's B vs G2's B (same session) | 22 | 0.851 | **0.0287** | **FAIL** one way, on CPU: G1's B ran 3–5 % above G2's on every CPU clause |
| G1's B vs G3's B (other session) | 22 | 0.092 | 0.845 | PASS |
| G2's B vs G3's B (other session) | 22 | **0.0019** | 0.998 | **FAIL**: CPU +2.5 to +9.7 % |
| G2's Z vs G3's Z (other session) | 12 | **0.0024** | 0.962 | **FAIL**: CPU +3.9 to +7.3 %, c8 goodput 0.983 |

### 1.4 Clauses that cannot judge

A clause cannot judge when identical arms fail it, or when the session's own B rows cannot resolve its tolerance
(RESOLUTION q95 |x| > tol, read on each of the three 12-row B samples: 69a G1, 69a G2 and 69c1 G3).

| clause | reason | evidence [rows] |
|---|---|---|
| **cpu_cli/GB and cpu_srv/GB at c1s, c2 and c8** (c1d CPU is never BELOW, worst p 0.006) | identical or decision-identical arms fail them | interleaved Z/B c2 `cpu_cli` +2.6 % at p 0.0041–0.0045 (69a), but +0.6 % in 69c1. Same binary across stages of one session: 3–5 % (G1's B vs G2's B, p 0.0018–0.006). Across sessions: up to +9.7 %, at p 0.0001–0.0005. RT Z/B under DIAG +8 % / +14 % at p ≤ 0.0002 (69b), 1.025 / 0.985 in 69c1 D. In-session CPU differences of 2–3 % between builds that take the same decisions are therefore not separable from instrument cost or within-session drift. They sit far below the tolerances (2.4 % c1s, 6.3 % c2, 11.6 % c8) but well inside the clause's p-resolution. |
| **lag_E_srv at c2; lag_E_cli at c8** | blind | q95 > tol at c2 `lag_E_srv` in 2 of 3 B samples (0.272 > 0.262, 0.304 > 0.284). At c8 `lag_E_cli` in 1 of 3 (0.381 > 0.311). c2 `lag_E_srv` is also the argmin of 69c1's Z/B pair (p 0.0072). §41c already states that the `lag_E` clauses are "nearly blind" |
| **c1d goodput** | blind | q95 > tol in 2 of 3 B samples (0.124 and 0.081 against 0.056). `reg-bbrrs-alone.md` §0.4 says the same |
| **c1s cpu_srv/GB** | blind | q95 > tol in 2 of 3 B samples (0.040 and 0.031 against 0.024) |
| **c2 goodput** | **judges "different" exactly; cannot judge "worse by a margin that matters"** | identical arms never flag it (p ≥ 0.17 interleaved, ≥ 0.054 across sessions), and the B rows resolve 0.12–0.33 %. But main sits at the link ceiling (busy 0.997–0.999, §2), so rule 16 forbids a throughput clause there, and the clause fires at 0.3–0.5 %, a quarter to a third of its own tolerance |

**Clauses that judge cleanly on this evidence:** in-order delay at c2 and c8 (identical-arm ratios 1.007–1.034,
p ≥ 0.05), c8 goodput (identical-arm p ≥ 0.014, never BELOW; but see §2 for what sets main's value) and c1s goodput.

**Not separable here** [inferred]: whether 69a's Z/B CPU excess (+1.3 to +2.8 % on all 8 CPU clauses, the CPU family
at p 0.026 in `post/minp_family-g2.out`) is the DIAG counters' real cost or session drift. It did not replicate in
69c1 (Z/B 1.004–1.017 at c2 and c8). Both readings are consistent with the drift measured above.

## 2. Reference audit (task 2)

### 2.1 What sets main's number on each failing clause

| guard | clause | reading | x against tol | what sets main's number | class |
|---|---|---|---|---|---|
| G1 | c1s cpu_cli/GB | 1.034 (p 0.0001) | beyond (3.4 % > 2.4 %) | Main's ordinary per-GB work, no defect. G's excess is the owner republish timer, which keeps firing at c1s although the gate almost never closes there (`hand_bind` median 0.0001) [rows, `reg-handoff-gate.md` §18.1]. F1 is predicted to remove it (§19.3: c1s 1.034 → about 1.00–1.01) [inferred] | gate CPU |
| G1 | c2 goodput | 0.9948 (p 0.0001) | inside (0.52 % < 1.4 %) | Main fills the link: busy 0.9971 (G1's B), 0.998–0.999 elsewhere [rows, `busy.out`]. It does so with a window 8–13 × BDP that keeps netem's 1 000-packet queue full (wrtt 107.5 ms against R4's 24.0 ms) [rows, `bbrrs-c2-goodput.md` §0, `reg-bbrrs-alone.md` §15]. Leg 0's wire RTT equals qcwnd / C, set by quinn's over-reading b̂ (R² 0.80 on c2) [inferred, `quinn-vm-overread.md` §0]. G's busy is 0.9945: 0.26 % more idle link [rows] | controller (main's over-read, at the ceiling) |
| G1 | c2 cpu_cli/GB, cpu_srv/GB | 1.081, 1.072 (p 0.0001) | beyond (> 6.3 %) | Main: ordinary work. G: timer wakes, all of the server's excess and at most 65 % of the client's; the rest is the gate's per-turn and per-send work [rows, `reg-handoff-gate.md` §19.1] | gate CPU |
| G1 | c8 cpu_cli/GB | 1.087 (p 0.0001) | inside (< 11.6 %) | Main's c8 CPU includes its reorder work on a 4.4 s backlog (its server CPU is the higher one: G/B `cpu_srv` 0.841). c8 is not clean for CPU: G's row is 5.6 s shorter [rows, §19.1] | gate CPU + `bbr_rs` |
| G3 | c8 goodput | 0.973 (p 0.0001) | inside (2.7 % < 4 %) | Main's links are busy only 0.89–0.92 over the row [rows, `busy.out`]. Most of R4's extra transfer time is the drain after the last new symbol, which starts with more open holes [rows, `bbrrs-69c1-c8.md`]. B's own tail moved 0.86 s between stage K and G3 on the same binary [rows, roadmap `cc-defect-bbrrs-c8-goodput`]. Hole excess under a pinned store [inferred] | cap / hole wait |
| G3 | c8 inorder_delay_mean | 1.430 (p 0.0001) | beyond (43 % > 13 %) | Main's 4.3 s is a standing out-of-order backlog. The store cap is pinned on 73–87 % of ticks and the SACK prefix sits at its 64-range cap on 96–98 % of reports, on every B and R4 row [rows, `bbrrs-69c1-c8.md` §2]. 97–100 % of D, and of the difference, is hole wait (H is a residual: D − E on the slower leg) [rows + inferred, `bbrrs-c8-delay.md` §0]. The room model's step (R4/B 1.43 predicted, 1.430 read) is **not confirmed**: plan 70a read ROOM-REFUTED (`docs/l1-raw/s70/score.txt`) [rows]. `c8-delay-law.md` reads, post hoc, that our BBR's in-flight is controller-set (flat at about 1 600) while main's is store-set through its slow leg [inferred] | cap / hole wait (engine defect `rec-defect-full-store-holes`), amplified by the controller |
| G3 | c8 cpu_cli/GB | 1.030 (p 0.0066, not BELOW) | inside | Main: ordinary work. R4: `bbr_rs`'s own per-packet cost (bench 1.59 × quinn, `docs/l1-raw/bench69`). Z/B 1.004 here, so about +2.6 % is `bbr_rs` [rows] | controller CPU |
| G3 | c2 goodput | 0.997 (p 0.0049, not BELOW) | inside | as G1's c2 goodput. R4 busy 0.9944 against B's 0.9980 [rows]. R4's idle comes when m̂ sits near the jitter floor [rows, `bbrrs-c2-goodput.md` §1–2] | controller (main at the ceiling) |
| G3 | c2 inorder_delay_mean | 1.017 (p 0.026, not BELOW) | inside | Main's c2 in-order delay is set under a pinned store (c2 Bulk bind fraction 0.70) [rows, `quinn-vm-overread.md` §4.1]. R4/Z 1.001, so the excess comes with the binary, not with BBR [inferred, `reg-bbrrs-alone.md` §15] | cap |

**Main's recorded controller defects beside these** [rows]:
- **K14:** quinn's b̂ over-reads at least 2.1 × on c8 leg 0, and leg 0's wire RTT is set by it (`quinn-bhat.md` §0, `quinn-vm-overread.md` §0).
- **Latched minimum on long c1 rows:** quinn's m̂ = 0 µs on 14 of 24 c1d and 4 of 12 c1s path-rows of 69c2's 5 GB rows. The ProbeRtt target then becomes the constant `init_cwnd` (`quinn-stamp-main.md` §0 B).
- Neither is shown to cost main goodput on the guard rows.

**Reading** [inferred]: of the ten clause readings that carry or flag the two FAILs:
- five compare against a main value set by a recorded defect: c2 goodput ×2 (an over-reading controller at the link ceiling), c8 delay and c8 goodput (a pinned store with hole backlog), c2 delay (a pinned store);
- five are CPU (G1 c1s, c2 ×2, c8; G3 c8), where main's value is not defective and the candidate's cost is real.

### 2.2 Rule 16 at c2 and c8

`busy.out` [rows]: busy is netem's `Sent` bytes on the client egress over the shaped rate and the row time, median
[min–max] over 12 rows.

| session | cell | B | candidate | Z |
|---|---|---|---|---|
| 69a G1 | c2 | 0.9971 [0.9946–0.9994] | G 0.9945 | – |
| 69a G2 | c2 | 0.9985 | – | 0.9979 |
| 69c1 G3 | c2 | 0.9980 | R4 0.9944 | 0.9987 |
| 69a G1 | c8 legs 0 / 1 | 0.923 / 0.891 | G 0.993 / 0.990 | – |
| 69c1 G3 | c8 legs 0 / 1 | 0.909 / 0.892 | R4 0.882 / 0.883 | 0.916 / 0.890 |

- At c2 the headroom above main is 0.1–0.5 %. Rule 16: "Below 5 % headroom, write no throughput target for that
  cell; score a free axis … The same check applies to no-regression clauses."
- **The c2 goodput clause of clause set v2 breaks rule 16 as written.** Rule 16 entered `measurement-discipline.md`
  on 2026-11-12 (`f6224fa9`); §41d's entry in `docs/status.md`, accepted the next day, keeps c2 goodput and records no
  headroom check for it.
- At c8 there is 8–11 % headroom, which the gate uses (G/B goodput 1.081).

### 2.3 Main's DNFs and collapse: in the min-p or beside it?

**Beside it.**
- [rows] G1 and G3 are 96/96 LIVE with "worst-ranked rows: none" (`host-score.txt` of each). Main's collapse and its
  two DNFs are in 69c2's 5 GB stage C (B collapses on 6 of 24 c1 rows, R4 on 0; `69c2/c/host-score.txt`).
- [rows + code] Stage C is a witness and a ladder input, not a family clause. The guard's c1 rows are 400 MB and end
  at about 4 s. Quinn's first ProbeRtt fires at about 10 s (`reg-bbrrs-alone.md` §0.2), so the scored rows cannot
  contain the collapse.
- [code] Had a main DNF been in a pool, `rank_scores` gives a DNF or crash row the worst rank (+inf) on every clause of
  its cell (`place41b_score.py`, `rank_scores`). That raises the candidate's clause p at that cell only. The gate's
  statistic is the minimum clause p over all cells (`statistic_rank`), so a main DNF at c1s cannot offset a c8 failure.
- [rows] The 5 GB c1s goodput gain (R4/B 1.144) is not in the family either. The §48 ladder reads stage C at step 1
  (NOT-CONTROLLED) and at the tail clause, but step 2 (PROMOTE-ELIGIBLE) requires G3 PASS. So the collapse can only
  stop a promotion, never earn one.

## 3. What follows (recommendations, not applied)

1. **Score the promotion against absolute requirements, with ratio-to-main reported.** Draft:
   `reg-bbr-stack-promotion.md`. Its thresholds carry one-line provenance; those without provenance are marked
   OWNER-DECLARES.
2. **If the no-regression guard stays for engine merges** (its job, `guard-offbulk.md` §1), the owner may want:
   - a margin per clause (an equivalence test at the §21 tolerance), so significance alone cannot fail a clause.
     Post hoc on the stored rows it turns G1 to PASS (p 0.208) and keeps G3's FAIL (p 0.0015) (§0.4–0.5);
   - rule 16 applied to c2 goodput, replacing it with a free axis such as link idle time or wire overhead;
   - the blind clauses (§1.4) dropped or reported.

   Each changes a registered statistic: a new status entry, registered before any row.
3. **Run the two-seat A/A session** that `guard-offbulk.md` §3.3 lists as owed. On the 41d cells as well, since no
   interleaved same-binary 12 + 12 pair exists (§1.1).
4. **CPU at the 2–3 % level needs a DIAG-off pair** (stage D's form) or the host bench, not the guard rows.

## 4. Limits

- Post hoc throughout. The "would FAIL" rule (§1.2) was fixed before `noise.py` ran, but after the registered scores
  had been read.
- The margin rescoring (§0.4–0.5) was designed after G1's and G3's clause readings were known. It shifts each
  candidate value by the session's §21 tolerance, an equivalence-style reading the registered gate does not use.
- Z is not the same binary as B. The only interleaved same-binary evidence is §41c's offline acceptance.
- The cross-session and cross-stage pairs are not interleaved. They show drift, not the false-alarm rate.
- The busy fraction counts every byte netem sent (repair and resends included) and divides by a row time that
  includes setup, so it reads slightly low.
