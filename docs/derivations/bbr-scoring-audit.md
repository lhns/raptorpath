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
| `absolute.py` | `absolute.out` | `reg-bbr-stack-promotion.md` §7: its requirement readings on every stored stage (Bulk, Auto, paced, Realtime, low rate) |
| `margin_sens.py` | `margin_sens.out` | §0.4: the margin rescoring at 0.25–1.00 × tol, at B's q95, and on one clause class only (reviewer's script, copied with a header line) |
| `order.py` | `order.out` | §0.1: CPU per GB, each arm's first against its second half inside one stage (reviewer's script) |
| `a5_alt.py` | `a5_alt.out` | registration §3: in-order delay decomposed against the echo RTT E, the wire RTT W and the queue-free loop top R_top (reviewer's script) |

**Scorer.** `tools/l1/place41b_score.py` on main. Its git blob is `4e533e41`, identical at `harness69c` `b93c019e`
(the 69c scorer of record) [code]. `noise.py` calls its `Pool`, `rank_scores`, `statistic_rank` and `resolution`
unchanged. It adds two things: the null distribution of the labelling min-p, to print each pair's critical min-p, and
median ratios. **It reproduces the three registered labels exactly**: G1 p 0.0009, G2 p 0.0728 and G3 p 0.0017, with
every clause p and x equal to `host-score.txt` [rows].

## 0. Answer

1. **The failures are not noise.** Every clause that carries G1's or G3's FAIL sits at p 0.0001, below its pair's
   critical min-p (0.0030–0.0031) [rows].
   - The non-CPU failing clauses (c2 and c8 goodput, c8 in-order delay) are never approached by identical arms
     (worst p 0.014–0.054).
   - **CPU cannot be compared across stages or sessions.** Same-binary pairs from different stages reach p
     0.0001–0.0009 on c1s, c2 and c8 CPU (G2's B against G3's B: c2 `cpu_cli` 1.065, `cpu_srv` 1.097). That is a
     between-stage offset, not within-stage noise: inside one stage, an arm's first half against its second half
     reads 0.977–1.020 (client) and 0.983–1.027 (server), with one outlier (G1 c8 B server 1.061). Both first stages
     (69a G1, 69c1 G3) read above the one second stage (69a G2), on B and Z alike [rows, `order.out`].
   - **There is no evidence that the registered, interleaved contrast false-alarms on CPU.** The one interleaved
     flag (69a Z/B c2 `cpu_cli` +2.6 %, p 0.0045) is discussed in item 3.
2. **The test answers a narrower question than the owner's**, in three measured ways:
   - **No margin.** The gate asks whether the candidate is worse at all, not whether it is worse by more than a
     tolerance. c2 goodput fails G1 at −0.52 % and flags in G3 at −0.29 % [rows]. That is the form's deliberate
     choice: `guard-offbulk.md` §3.1 gives five reasons (median tolerances missed real shifts both ways; a ±25 %
     band sits inside one arm's spread at c8; a median hides a row; at 12 + 12 the rank statistic resolves far
     below the tolerances; the record chose rank-minp). Those reasons hold for an engine-merge guard. They do not
     make a significance test the answer to "is this good enough to promote", which needs requirements (item 6).
   - **A throughput clause at the link ceiling.** At c2 main keeps the bottleneck 99.7–99.9 % busy [rows,
     `busy.out`]: 0.1–0.3 % headroom against rule 16's 5 %. Rule 16, including "the same check applies to
     no-regression clauses", has been in `measurement-discipline.md` since `cddb43aa` (2026-09-27, then at
     `raptorpath/docs/`; verified with `git show`), before §41d was accepted. This is the direct link to G1's label: all five of G1's failing readings sat inside their registered
     bands (`reg-handoff-gate.md` §18.1), and the registered CPU-for-delay route to the owner (§17.5) was closed by
     c2 goodput (a non-CPU failing clause) and by c1s goodput reading above its band (1.075 against 0.97–1.03).
   - **A reference that carries recorded defects.** Main's c8 in-order delay (4.3 s) is a hole backlog under a pinned
     store. Main collapses on 6 of 24 long c1 rows, two of them DNFs, and no scored clause can see that (§2.3).
     That main's c2 goodput rides on its over-reading controller is [inferred] (§2.1).
3. **The CPU clauses are sensitive to real instrument cost at 2–3 %.** The arms-off build (Z) flags c2 `cpu_cli/GB`
   at +2.6 % (p 0.0045) in 69a. Restricted to the 12 long-cell clauses (a family nobody registered) it would read p
   0.039. Z's counter cost under DIAG was a named risk before the rows (`reg-handoff-gate.md` G2 prediction:
   `HoffCounters` on under `RWM_DIAG`; §17.3), so this is the test detecting a plausible real cost, not a false alarm. It
   did not replicate in 69c1 (+0.6 %) [rows].
4. **A margin changes G1's label only at the full tolerance, and that is a trade statement, not a noise statement.**
   Each candidate value moved toward better by a multiple of its clause's tolerance and rescored with the same
   scorer [rows, `margin_sens.out`]:

   | margin | G1 (bbr_rs + gate) family p | G3 (bbr_rs alone) family p |
   |---|---|---|
   | none (registered) | 0.0009 | 0.0017 |
   | 0.25 × tol | 0.0014 | – |
   | 0.50 × tol | 0.0013 | 0.0012 |
   | 0.75 × tol | 0.042 (FAIL) | – |
   | 1.00 × tol | 0.208 | 0.0015 |
   | B's own q95 \|x\| per clause | 0.0015 | 0.0017 |
   | tol on CPU clauses only | 0.0012 (c2 goodput) | – |
   | tol on goodput only | 0.0011 (CPU) | – |

   - The §21 tolerances are fixed constants (`tools/l1/place38_parse.py` `S3_REL`: CPU 2.4 % c1s, 6.3 % c2, 11.6 %
     c8), three to five times the session's own CPU resolution of 2–3.5 %. A margin at the session's resolution
     keeps G1 failing (p 0.0015).
   - So "G1 passes at 1.00 × tol" says: the gate's CPU price (c2 +7–8 %, c8 +8.7 %) is no larger than an old noise
     figure. It is a price for the owner to accept or refuse (8–37 × lower in-order delay at Bulk), not noise.
   - A decision-identical pair (G2, Z against B) reads family p 1.000 at 1.00 × tol.
5. **`bbr_rs` alone (G3) fails at every margin**, on c8 in-order delay (+43 % against a tolerance of 13 %; p 0.0001
   at every row of the table) [rows]. Main's own 4.3 s there is the engine defect `rec-defect-full-store-holes`,
   which our BBR amplifies.
6. **What would answer the owner's question** is the stack scored against main with the scoring defects of item 2
   repaired (rule 16 applied, CPU named as a trade with a band), absolute clauses on both arms, and requirement
   readings reported beside it. `reg-bbr-stack-promotion.md` drafts it. Which prices are acceptable is the owner's
   call.

## 1. Noise audit (task 1)

### 1.1 Pairs, graded

| pair | arms | interleaved | binary | n per cell | cells |
|---|---|---|---|---|---|
| 69a G2 | B vs Z | yes | other binary, decision-identical (Z = CAND `cae42aff` with both arms off) | 12 + 12 | c1s, c1d, c2, c8 |
| 69c1 G3 Z | B vs Z | yes | as above | 12 + 12 | c2, c8 |
| 69b A | B vs Z | yes | as above, Auto | 6 + 6 | c2, c8 |
| 69b RT | B vs Z | yes | sim-trace-identical only: on the VM Z's decisions differ (in-order delay 0.863 and coded share 0.936, p 0.0002; quinn's send queue 154 against 11 datagrams; `reg-handoff-gate.md` §18.2) | 12 + 12 | c2 |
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

| cell | clause | tol | 69a G2 Z/B (p) | 69c1 Z/B (p) | worst identical-arm p, either side (pair) | identical arms FAIL? (CPU: across stages only) | G1 G/B (p) | G3 R4/B (p) |
|---|---|---|---|---|---|---|---|---|
| c1s | goodput | 0.049 | 1.016 (0.83) | – | 0.050 (G1B v G2B rev) | no | 1.075 (1.00) | 1.056 (1.00) |
| c1s | cpu_cli/GB | 0.024 | 1.016 (**0.0105**) | – | **0.0009 BELOW** (G2B v G3B) | across stages only: a between-stage offset | **1.034 (0.0001)** | 0.997 (0.31) |
| c1s | cpu_srv/GB | 0.024 | 1.010 (0.33) | – | 0.021 (G1B v G2B rev) | no | 0.986 (0.83) | 1.001 (0.75) |
| c1s | lag_E_cli | 0.56–0.98 | 1.060 (0.43) | – | 0.010 (G1B v G2B rev) | no | 1.007 (0.61) | 0.913 (0.79) |
| c1s | lag_E_srv | 0.25–0.65 | 1.012 (0.60) | – | 0.013 (G1B v G2B rev) | no | 0.855 (0.92) | 0.823 (0.82) |
| c1d | goodput | 0.056 | 0.965 (0.20) | – | 0.038 (G1B v G2B rev) | no, but **blind** (§1.4) | 1.011 (0.88) | 1.052 (0.88) |
| c1d | cpu_cli/GB | 0.065 | 1.007 (0.10) | – | 0.028 | no | 1.035 (0.06) | 1.016 (0.18) |
| c1d | cpu_srv/GB | 0.065 | 1.004 (0.12) | – | 0.006 (G1B v G2B rev) | no | 1.006 (0.30) | 0.997 (0.28) |
| c1d | lag_E_cli | 0.30–1.01 | 1.095 (0.17) | – | 0.12 | no | 1.142 (0.57) | 1.089 (0.17) |
| c1d | lag_E_srv | 0.61–0.91 | 1.144 (0.23) | – | 0.23 | no | 0.972 (0.31) | 0.909 (0.86) |
| c2 | goodput | 0.014 | 0.999 (0.17) | 1.001 (0.73) | 0.054 (G2B v G3B) | no | **0.9948 (0.0001)** | 0.9971 (0.0049) |
| c2 | cpu_cli/GB | 0.063 | 1.026 (**0.0045**; **0.0041 BELOW** in the 12-clause family) | 1.006 (0.17) | **0.0001 BELOW** (G2B v G3B) | interleaved Z flags (a named counter-cost risk; 12-clause family p 0.039, not registered; not replicated in 69c1); across stages a between-stage offset | **1.081 (0.0001)** | 0.997 (0.66) |
| c2 | cpu_srv/GB | 0.063 | 1.028 (0.048) | 1.005 (0.60) | **0.0003 BELOW** (G2B v G3B) | across stages only: a between-stage offset | **1.072 (0.0001)** | 0.991 (0.74) |
| c2 | lag_E_cli | 0.26–0.36 | 0.935 (0.69) | 1.018 (0.30) | 0.17 | no | 1.064 (0.39) | 0.715 (1.00) |
| c2 | lag_E_srv | 0.26–0.48 | 0.875 (0.39) | 1.127 (**0.0072**) | **0.0072** (G3 Z) | no at 22 clauses (0.0072 > 0.0052 at 12), but **blind** (§1.4) | 1.157 (0.44) | 0.903 (0.73) |
| c2 | inorder_delay_mean | 0.050–0.052 | 1.007 (0.10) | 1.016 (0.13) | 0.10 | no | 0.127 (1.00) | 1.017 (0.026) |
| c8 | goodput | 0.040 | 1.011 (0.97; rev 0.037) | 1.005 (0.72) | 0.014 (Z v Z) | no | 1.081 (1.00) | **0.973 (0.0001)** |
| c8 | cpu_cli/GB | 0.116 | 1.013 (0.14) | 1.004 (0.53) | **0.0005 BELOW** (G2B v G3B), **0.0018 BELOW** (G1B v G2B rev) | across stages only: a between-stage offset | **1.087 (0.0001)** | 1.030 (0.0066) |
| c8 | cpu_srv/GB | 0.116 | 1.014 (0.14) | 1.017 (0.25) | **0.0003 BELOW** (Z v Z) | across stages only: a between-stage offset | 0.841 (1.00) | 1.033 (0.061) |
| c8 | lag_E_cli | 0.22–0.39 | 1.007 (0.48) | 1.060 (0.52) | 0.0098 (Z v Z) | no, but **blind** in G3's B (§1.4) | 0.892 (0.99) | 1.189 (0.084) |
| c8 | lag_E_srv | 0.22–0.41 | 1.170 (0.31) | 0.949 (0.82) | 0.19 | no | 0.940 (0.42) | 1.244 (0.086) |
| c8 | inorder_delay_mean | 0.13–0.22 | 1.007 (0.70) | 1.034 (0.12) | 0.053 (Z v Z) | no | 0.027 (1.00) | **1.430 (0.0001)** |

**Family p of each pair** [rows, `noise.out`]:

| pair | clauses | family p | reversed | reads |
|---|---|---|---|---|
| 69a G2, B vs Z (registered) | 22 | 0.0728 | – | PASS, near the line; argmin c2 `cpu_cli/GB` |
| 69a G2, c2 + c8 only (not a registered family) | 12 | **0.0394** | 0.287 | would FAIL on c2 `cpu_cli/GB` (0.0041 < 0.0055); a named risk (Z's counters under DIAG), so a real cost is a live reading |
| 69c1 G3, B vs Z | 12 | 0.0657 | 0.841 | PASS, near the line; argmin c2 `lag_E_srv` (a blind clause) |
| 69b A, B vs Z (6 + 6) | 12 | 0.201 | 0.054 | PASS |
| 69b RT, B vs Z | 6 | **0.0004** | **0.0010** | **FAIL** both ways: CPU +8 % / +14 % under DIAG, and in-order delay 0.863 (reversed) |
| 69c1 D, Boff vs Zoff | 6 (3 read) | 0.745 | 0.475 | PASS. `lag_E` and in-order delay are absent with diagnostics off, and the scorer fills them neutral |
| 69c1 D, Bon vs Zon | 6 | 0.801 | 0.845 | PASS: 69b RT's CPU excess did not replicate |
| G1's B vs G2's B (same session) | 22 | 0.851 | **0.0287** | between-stage offset: G1's B (first stage) ran 3–5 % above G2's (second stage) on every CPU clause |
| G1's B vs G3's B (other session) | 22 | 0.092 | 0.845 | PASS |
| G2's B vs G3's B (other session) | 22 | **0.0019** | 0.998 | between-stage offset: CPU +2.5 to +9.7 % |
| G2's Z vs G3's Z (other session) | 12 | **0.0024** | 0.962 | between-stage offset: CPU +3.9 to +7.3 %, c8 goodput 0.983 |

### 1.4 Clauses that cannot judge

A clause cannot judge when identical arms fail it, or when the session's own B rows cannot resolve its tolerance
(RESOLUTION q95 |x| > tol, read on each of the three 12-row B samples: 69a G1, 69a G2 and 69c1 G3).

| clause | reason | evidence [rows] |
|---|---|---|
| **cpu_cli/GB and cpu_srv/GB, across stages or sessions** (c1d CPU is never BELOW, worst p 0.006) | a between-stage offset | same binary across stages of one session: 3–5 % (G1's B vs G2's B, p 0.0018–0.006); across sessions up to +9.7 %, p 0.0001–0.0005. Within a stage, first half against second half: 0.977–1.020 client, 0.983–1.027 server, one outlier 1.061 (`order.out`). **Inside one stage, interleaved, the clause judges**: the one interleaved flag (69a Z/B c2 `cpu_cli` +2.6 %) was a named risk and did not replicate (+0.6 % in 69c1); RT Z/B +8 % / +14 % under DIAG (69b) read 1.025 / 0.985 in 69c1 D. A CPU reference from another stage or session is not usable |
| **lag_E_srv at c2; lag_E_cli at c8** | blind | q95 > tol at c2 `lag_E_srv` in 2 of 3 B samples (0.272 > 0.262, 0.304 > 0.284). At c8 `lag_E_cli` in 1 of 3 (0.381 > 0.311). c2 `lag_E_srv` is also the argmin of 69c1's Z/B pair (p 0.0072). §41c already states that the `lag_E` clauses are "nearly blind" |
| **c1d goodput** | blind | q95 > tol in 2 of 3 B samples (0.124 and 0.081 against 0.056). `reg-bbrrs-alone.md` §0.4 says the same |
| **c1s cpu_srv/GB** | blind | q95 > tol in 2 of 3 B samples (0.040 and 0.031 against 0.024) |
| **c2 goodput** | **judges "different" exactly; cannot judge "worse by a margin that matters"** | identical arms never flag it (p ≥ 0.17 interleaved, ≥ 0.054 across sessions), and the B rows resolve 0.12–0.33 %. But main sits at the link ceiling (busy 0.997–0.999, §2), so rule 16 forbids a throughput clause there, and the clause fires at 0.3–0.5 %, a quarter to a third of its own tolerance |

**Clauses that judge cleanly on this evidence:** in-order delay at c2 and c8 (identical-arm ratios 1.007–1.034,
p ≥ 0.05), c8 goodput (identical-arm p ≥ 0.014, never BELOW; but see §2 for what sets main's value) and c1s goodput.

**Not separable here** [inferred]: whether 69a's Z/B CPU excess (+1.3 to +2.8 % on all 8 CPU clauses, the CPU family
at p 0.026 in `post/minp_family-g2.out`) is the DIAG counters' real cost, which was a named risk, or a
within-session effect. It did not replicate in 69c1 (Z/B 1.004–1.017 at c2 and c8).

## 2. Reference audit (task 2)

### 2.1 What sets main's number on each failing clause

| guard | clause | reading | x against tol | what sets main's number | class |
|---|---|---|---|---|---|
| G1 | c1s cpu_cli/GB | 1.034 (p 0.0001) | beyond (3.4 % > 2.4 %) | Main's ordinary per-GB work, no defect. G's excess is the owner republish timer, which keeps firing at c1s although the gate almost never closes there (`hand_bind` median 0.0001) [rows, `reg-handoff-gate.md` §18.1]. F1 is predicted to remove it (§19.3: c1s 1.034 → about 1.00–1.01) [inferred] | gate CPU |
| G1 | c2 goodput | 0.9948 (p 0.0001) | inside (0.52 % < 1.4 %) | Main fills the link: busy 0.9971 (G1's B), 0.998–0.999 elsewhere [rows, `busy.out`]. It does so with a window 8–13 × BDP that keeps netem's 1 000-packet queue full (wrtt 107.5 ms against R4's 24.0 ms) [rows, `bbrrs-c2-goodput.md` §0, `reg-bbrrs-alone.md` §15]. That this queue is a defect of main's controller is [inferred]: K14's measured over-read is on c8 leg 0 (`quinn-bhat.md`), and on c2 the wire RTT follows the ProbeRtt dip at the window law's slope (`quinn-vm-overread.md` §0). G's busy is 0.9945: 0.26 % more idle link [rows] | controller (main's over-read, at the ceiling) |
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

**Reading.** Seven readings sit below their pair's critical min-p (G1's five, G3's c8 goodput and c8 delay):
- three compare against a main value set by a recorded or inferred defect: G3's c8 delay and c8 goodput (pinned
  store with hole backlog, recorded) and G1's c2 goodput (main at the link ceiling with a standing queue; that the
  queue is a controller defect is [inferred]);
- **G1 fails on four CPU clauses against a sound reference.** Main's CPU per GB is ordinary work; the candidate's
  cost is real (`reg-handoff-gate.md` §19.1).
- The three flagged readings that are not below (G3 c2 goodput, c2 delay, c8 CPU) decide nothing.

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
- **The c2 goodput clause of clause set v2 breaks rule 16 as written.** Rule 16, with its no-regression sentence,
  has been in `measurement-discipline.md` since `cddb43aa` (2026-09-27, then at `raptorpath/docs/`), before §41d was accepted; §41d's entry in
  `docs/status.md` keeps c2 goodput and records no headroom check for it.
- **It decided G1's route.** All five of G1's failing readings sat inside their registered bands
  (`reg-handoff-gate.md` §18.1). The registered CPU-for-delay route to the owner (§17.5: a FAIL carried only by CPU
  clauses, every goodput clause inside its band) was closed by c2 goodput, and also by c1s goodput reading above its
  band (1.075 against 0.97–1.03). Without the c2 goodput clause the 13 other non-CPU clauses read p 0.975 (§18.1).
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

1. **Score the promotion against main with the scoring defects repaired, absolute clauses on both arms, and
   requirement readings reported.** Draft: `reg-bbr-stack-promotion.md` (clause set v3: wire overhead in place of
   c2 goodput, CPU as a trade with a band; A1, A2, A8 scored; A3–A7 reported).
2. **If the no-regression guard stays for engine merges** (its job, `guard-offbulk.md` §1), the owner may want:
   - CPU named as trade clauses with a band (`guard-offbulk.md` §3.4) at stage G too, rather than a margin: the
     §21 tolerances are fixed constants far above the session resolution, so a margin at them turns a price into a
     PASS (§0.4). The form's five reasons for rank-minp without margins stand for the merge guard;
   - rule 16 applied to c2 goodput, replacing it with a free axis such as wire overhead (link idle time would be
     goodput renamed);
   - the blind clauses (§1.4) dropped or reported.

   Each changes a registered statistic: a new status entry, registered before any row.
3. **Read the two-seat A/A** (`guard-offbulk.md` §3.3) when it lands, and add a second BASE seat on stage G, since no
   interleaved same-binary 12 + 12 pair exists on the 41d cells (§1.1).
4. **Never compare CPU across stages or sessions** (§0.1).
5. **CPU at the 2–3 % level needs a DIAG-off pair** (stage D's form) or the host bench, not the guard rows.

## 4. Limits

- Post hoc throughout. The "would FAIL" rule (§1.2) was fixed before `noise.py` ran, but after the registered scores
  had been read.
- The margin rescoring (§0.4–0.5) was designed after G1's and G3's clause readings were known. It shifts each
  candidate value by a multiple of the §21 tolerance, an equivalence-style reading the registered gate does not use.
  `margin_sens.py`, `order.py` and `a5_alt.py` are the reviewer's scripts (Fable, review of `73c59c95`), copied with a
  header line and rerun here; their outputs match the reviewer's.
- Z is not the same binary as B. The only interleaved same-binary evidence is §41c's offline acceptance.
- The cross-session and cross-stage pairs are not interleaved. They show a between-stage offset, not the false-alarm
  rate of the interleaved contrast.
- The busy fraction counts every byte netem sent (repair and resends included) and divides by a row time that
  includes setup, so it reads slightly low.
