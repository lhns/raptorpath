# Our BBR stack against main and against requirements: draft registration (2026-12-03, DRAFT, not registered)

Roadmap nodes `cc-user-bbrrs-promotion` (owner call) and `perf-handoff-gate-cpu`. This drafts the next batched VM
sessions for **the stack** `bbr_rs` + the hand-off gate (arm S), with gate-cpu's F1 reported beside it. Why it is
scored this way: `bbr-scoring-audit.md`.

**How it is scored, in one paragraph.** S is scored against main by the off-Bulk form's rank-minp, under a clause set
v3 that repairs the two scoring defects the audit measured: c2 goodput is replaced by a free axis (rule 16), and CPU is
named as a trade with a band instead of a hidden fail. Absolute clauses A1, A2 and A8 are scored on both arms. The
requirement readings A3–A7 are reported with their predictions; they never decide the label. **Promotion, the
default flip and every price below stay the owner's call** (§9).

**Status: draft.** It is not a registration and no VM contact follows it. It becomes one after the owed work of §8,
including the clause set v3 status entry, and its own commit before any row (measurement discipline, pre-registration
protocol item 1). Decisions in this draft are the coordinator's, on Fable's review of `73c59c95`; values marked
**reviewer-declared** or **coordinator-declared** were set after the stored rows had been read and are post hoc. The
drafter's own choices are labelled as such: wire overhead as G c2's free axis, the blind clauses reported, B′ as a
fifth interleaved arm, the 5-arm rotation, and P before M in session 2.

**Rows read when the thresholds were written.** No new row exists. Every stored row through plan 70a had been read,
including 69a G1 and 69b's G arm (S on an older binary).

## 1. Seats, members, arms

**CAND binary: `gate-cpu-up`** (`84417565`, `gate-cpu` merged with main `1d3b4cd8`). **Pinned** (harness
`plan_stack.PIN_SHA`, branch `stack-session`): release binary sha256 `ab8a051c…dfd5ee7`, built in Docker (rustc
1.100.1). Main moved 16 commits since `1d3b4cd8`, and its only engine change is `transport/cc_sim.rs`
(`#[cfg(test)]`). Main builds the identical binary at `1d3b4cd8` and at `48b687e8` (`9357557f…434071b5`), so
`gate-cpu-up` was not re-merged: a merge would change no engine byte. The `cpuprof_reachability` share failure seen
once under heavy load (enc share 1.565 at 0.25 cores) passed 6 of 6 in Docker on `84417565`. That share is wall time
inside the seam over process CPU (`net/cpuprof.rs` §1), so contention inflates it, and `gate-cpu` touches neither
the gauge nor its seams. It is a load artefact, not a gauge defect.
- It builds:
  - (a) the gate's gauges behind `RWM_DIAG`, with the writer-grouped counter layout;
  - (c) `is_granted`;
  - **F1** behind `RWM_HOFF_TIMER_WANTED`, default off;
  - **F2** behind `RWM_HOFF_TIMER_FOLLOW`, default off. **Not run** (coordinator: no F2).
- (a) and (c) change default-path code (`binid: expected-change`). Z prices them, and Z against B is the form's
  identity variant, so `gate-cpu` can merge default-off from the same session.
- No VM guard has run on it.

**BASE.** Main at the CAND's merge base, pinned by sha: `9357557f9d0e847a3e6e41a5eb230882a7f8a3f57b68fb1582e31c63434071b5`
(the same binary at `1d3b4cd8` and `48b687e8`). The launch installs it and B′'s seat (BASE2) from that one artefact.
The envelope refuses BASE2 ≠ BASE and still refuses BASE = CAND. Main now carries the perf client's
pacer knob (`RWM_PERF_RATE_MBIT`, `gates.rs`), so no BASE-P seat is needed at P and L (69b's P and L ran BASE-P
`3d4d1455`). **B′**: a second install of the same BASE binary as its own seat, on stage G only (§2).

**Arms.**

| arm | env on its seat | role |
|---|---|---|
| B | BASE, none (quinn's BBR) | reference |
| B′ | BASE second seat, none | stage G only: the same-binary A/A on the 41d cells (reported, never decides) |
| Z | CAND, none | identity variant against B (the `gate-cpu` default-off merge); reported for the stack |
| **S** | CAND, `RWM_QUIC_CC=bbr_rs RWM_HOFF_GATE=1` | **scored** against B |
| F1 | CAND, S's env + `RWM_HOFF_TIMER_WANTED=1` | **reported** against S (gate-cpu is its own candidate; `reg-handoff-gate.md` §19.5: F1 "is not a default candidate") |

- **Batching rule** (CLAUDE.md; `guard-offbulk.md` §6.1): the stack's members are `bbr_rs` and the gate. The middle
  arm (`bbr_rs` alone, R4) is not run: 69c1 G3, 69c2 C and 69b K measured it on this binary family, and the form
  allows a dropped prefix that the registration names. Only S is scored against main.

## 2. Stages, cells, arms

| stage | cells | hint, ρ, size | arms | session |
|---|---|---|---|---|
| G | c1s-400, c1d-400 (400 MB); c2-100, c8-100 (600 MB) | Bulk, ρ = 1 (plan 41d) | B, B′, Z, S, F1 | 1 |
| C | c1s-400, c1d-400 | Bulk, ρ = 1, 5 GB | B, S | 1 |
| A | c2-100, c8-100 | Auto, ρ = 1, 600 MB | B, Z, S | 2 |
| R | c2-100 | Realtime, ρ = 1, 100 MB | B, Z, S | 2 |
| P | c2-100 | Auto, paced to 70 Mbit/s, ρ = 1 | B, Z, S, F1 | 2 |
| M | c2-100 | Auto carrier, `RWM_DELTA=0.05` (β = 0.5), ρ = 1, 600 MB | B, Z, S | 2 |
| L (extension, held) | c2-100 | Realtime ρ = 1, about 36 datagrams/s | B, S | 3 |
| D (diagnostics off) | c2-100 Bulk 600 MB; c2-100 Realtime 100 MB | `RWM_DIAG`, `RWM_RDIAG`, `RWM_RTOBS` unset | B-off, S-off, F1-off | 3 |

- **n and order.** 12 + 12 per arm and cell, seeds 42 and 7, six groups each. Group g runs every arm once per cell.
  **Coordinator's change (after the A/A seat check, `aa-calibration-result.md` §6):** the order inside each (group,
  cell) block is a **Williams sequence**, not `plan69.table`'s cyclic rotation. The cyclic rotation always puts the
  same arm behind each arm, which confounds carry-over from the previous row with the arm.
  - **Construction:** base 0, 1, n−1, 2, n−2, …; sequence i adds i mod n; for odd n the reversed sequences are added
    (2n sequences). Block (g, ci) takes sequence (g + ci) mod their number.
  - **n = 3** (A, R, M, D) **and n = 4** (P): position and first-order carry-over within blocks are exactly
    balanced. At n = 3 each arm takes each position 4 times and each ordered pair occurs 4 times; at n = 4, 3 and 3.
  - **G (n = 5):** its 10 sequences do not divide the registered 12 groups, so G is near-balanced: position and
    ordered-pair counts are 2 or 3 per cell.
  - **Why G keeps 12 groups:** 20 groups would add 160 rows (about 4 880 s), putting session 1 at about 16 770 s,
    over `LD_HARD`.
  - **C and L** keep `pair_table`'s B, S / S, B alternation, which is the n = 2 Williams design.
  - **Not balanced:** carry-over across block boundaries (the previous block's last row, often another cell), which
    is printed by `test_plan_stack.py`.
  - **Rows and budget are unchanged.** Existing plans' tables are untouched and pinned by hash.
  - Confirmation seeds 43 and 8.
- **Off-Bulk stages carry execution witnesses (§4).** CLAUDE.md: no engine merge on a Bulk-only guard.
- **Held cells** (form §5.3): A c8 (E06) and L. They veto and never supply ACTS.
- **F1 rows.** At G, P and D, where F1's ACTS gauge (owner timer wakes per GB) and its CPU price can be read in the
  same stage as S. F1 acts at β < 1 too (§19.5 B3); P is the core stage where it is cheapest to add.
- **Stage D's witnesses.** The `bbr_rs` echo (`burst-robust BBR`, `transport/quic.rs`) and the `[GATES]` line (which
  carries `RWM_HOFF_GATE` and, on `gate-cpu-up`, `RWM_HOFF_TIMER_WANTED`) are `info!` lines, not behind `RWM_DIAG`
  [code], so they print with diagnostics off and **no on-twins are needed**. A stored 69c1 D diagnostics-off row
  (`c2-100@def-Boff-s42-r1-a1`) prints both the `[GATES]` line and the controller echo [rows]. The acting witnesses (`hand_bind`, timer
  wakes) are `[HOFF]` lines and are absent with diagnostics off; they are read on the same arms at G c2 and R. The
  rehearsal must show both echoes on a diagnostics-off row, or stage D aborts (ABORT-SMOKE, as 69c1 D).

## 3. What is scored

### 3.1 The family: rank-minp, S against B, clause set v3

`place41b_score.statistic_rank` / the off-Bulk family scorer, stratified within seed, N_PERM 10 000, RNG seed 4141,
one-sided (S worse). **Clause set v3 needs its own status entry before any row** (§8), with these changes to v2 and
the form's §3.2 family:

| pool | clauses | change |
|---|---|---|
| G c1s, c1d | v2's goodput, `cpu_cli/GB`, `cpu_srv/GB`, `lag_E_cli`, `lag_E_srv` | CPU named as trade (below). **Proposal (mine, not a coordinator decision):** report the blind clauses (audit §1.4: c1d goodput, c1s `cpu_srv`) instead of scoring them |
| G c2 | **wire overhead** (`[TRUTH]` egress datagrams over all legs per source datagram the sender counted, `src`; the same reading as `offbulk_rows.wire_overhead`) in place of goodput; CPU; `inorder_delay_mean`; `lag_E_cli`, `lag_E_srv` | **rule 16**: main is 99.7–99.9 % busy at c2 (audit §2.2). Wire overhead is my choice of free axis (the form's choice at P); the coordinator decided only "a free axis". Dry run on stored rows [rows]: B 1.038–1.039 (cell medians, rows 1.035–1.074), G 1.035–1.036, R4 1.032; not pinned, and the stack reads lower (G/B ≈ 0.996). Proposal: `lag_E_srv` (blind) reported |
| G c8 | goodput (8–11 % headroom); CPU; `inorder_delay_mean`; `lag_E_cli`, `lag_E_srv` | proposal: `lag_E_cli` (blind) reported |
| A c2, R c2, M c2 | goodput, CPU, `inorder_delay_mean` (form §3.2) | CPU named as trade |
| P c2 | wire overhead, CPU, `inorder_delay_mean` (form §3.2) | CPU named as trade |
| A c8, L (held) | the form's veto pools, with T-loss not worse | unchanged |

- **Realtime c2 goodput is a family clause** (form §3.2). 69b read G/B 0.972 at rank-sum p < 0.0001
  (`reg-handoff-gate.md` §18.1). Whether that price is accepted is an owner item (§9); this draft does not name it a
  trade.
- **Trade clauses (form §3.4), extended to stage G:** every `cpu_cli/GB` and `cpu_srv/GB` clause of S, band
  **S/B median ≤ 1.12** per cell and end. Provenance: S06's registered server CPU flag (+12 %, VM batch 1) as the
  band, **coordinator-declared; the owner may override**. The source arm that exercises the mechanism is S itself in
  the same stage (never a cross-stage reference: audit §0.1).
- **Label** (form §4.4 and §3.3): PASS; TRADE (family minus the CPU clauses p > 0.05, each CPU ratio inside ≤ 1.12;
  goes to the owner); HOLD-CONFIRM then FAIL or PASS-AFTER-CONFIRMATION; ABS-FAIL (§3.2); GUARD-BLIND;
  `CALIBRATION-OWED` printed until the two-seat A/A is read.
- **How G and the core combine.** G's v3 family and the core family are separate tests, each at 0.05 (form §3.3:
  "41d, this family and C each fail at 0.05"). The stack's label is the worse of the two, in the form's precedence
  (§4.4): FAIL or ABS-FAIL if either reads it; TRADE if either reads TRADE and neither fails; PASS only if both pass.
- **In-order delay stays scored against B** in every pool where it is a clause.

### 3.2 Absolute clauses, scored on both arms (form §5)

| id | requirement | clause | threshold | provenance |
|---|---|---|---|---|
| A1 | no unfinished rows | every row completes: no DNF, no crash (`VOID-RC`, `NO_DATA`) | T-complete: every S row completes wherever every B row completes; an S crash is a finding, never replaced | ρ = 1 is full delivery (paper §5.1); form §5.1 T-complete; §41c `CAND-UNSTABLE` |
| A2 | no collapse | R2b per row, the max over active legs (`bbr48_score.py`) | per cell: median ≤ 0.05 and no row > 0.25, at C (5 GB) and G c2, c8; exposure witnesses at C (latched minimum on ≥ 3 of 12 rows; `qrn` ≥ 2 on every leg) | status §48 step 1; `reg-bbrrs-alone.md` §4–5 (registered) |
| A8 | honest loss feed | T-loss: fed over harness wire loss, per leg | [0.90, 1.10] per row where the leg lost ≥ 1 000 datagrams, else pooled; decides as form §5.2 | `validation-gaps-plan.md` gate 2; form §5.1–5.2 |

**When B fails an absolute clause** (form §5.2's rule, applied to A1 and A2 as to A8):
- S fails where B passes: `ABS-FAIL`.
- B fails where S passes: a finding on main, and the cell's comparison is **held** (it vetoes, never supplies ACTS).
  S must still meet the clause in its own right.
- Both fail: a defect finding on both; the cell is held under a node.
- Predicted at C: B fails A2 again (69c2: B collapsed on 6 of 24 rows, 2 DNFs, the latched-minimum defect of
  `quinn-stamp-main.md`), S meets it, so C reads held with S's A2 PASS beside it.

### 3.3 Requirement readings: reported with predictions, never deciding

| id | requirement | reading | reference line printed beside it | provenance |
|---|---|---|---|---|
| A3 | the estimator reads the link | b̂ per leg in C_q units (`store-inputs-bbrrs.md` §3: C_q = (R/8)·U/W, quinn's bytes), raw b̂/(R/8) beside it | none: attributed to the open defect `cc-defect-bbrrs-bhat-overread` (store-inputs: OVER-READ on 18 of 18 c2 Bulk path-rows, b̂/C_q p50 1.089) | not scored: a known defect with its own node |
| A4 | the link is used | busy per leg (netem `Sent` × 8 / shaped rate / row seconds), with goodput and goodput/busy beside it | **X = 0.95 per row** at G c2, c8, A, R, M | rule 16's 5 % headroom (`measurement-discipline.md` 16). **Reviewer-declared, post hoc**: the stored stack's lowest rows read 0.974–0.978 |
| A5 | bounded in-order delay | `inorder_delay_mean` with its decomposition (D, E, W, R_top; `a5_alt.py`) | none until the paper derives the bound (§3.4) | formula-first (CLAUDE.md): no bound ships without its derivation in the paper |
| A6 | bounded queue | per leg, the row median of `wrtt` and of quinn's send queue B = `dgq` hand − tx | **S's cell median ≤ the highest stored R4 row median per leg**: `wrtt` c2 28 ms, c8 26 and 95 ms. Off Bulk reported | `reg-bbrrs-alone.md` §9.2's registered default ("no more queue than R4 holds today"); the quantifier is **reviewer-declared, post hoc** (a per-row test against R4's own median fails by construction). The host queue is covered by the gate's `fs_over` STOP (§4). W/R_top is logged as a finding: 1.5–1.8 for the stack at Bulk, so the stack holds 0.5–0.8 R_top of wire queue |
| A7 | CPU per GB | S/B per cell and end, in-session (the trade band of §3.1); diagnostics-off S/B at D | ≤ 1.12 (as §3.1) | no absolute budget: CPU cannot be compared across stages or sessions (audit §0.1) |

### 3.4 Why A5 is reported only (Fable's decomposition, `a5_alt.out` [rows])

The first draft's bound, D ≤ (1 + b(δ))·(1 + q(δ))·R_top, failed the stored stack wherever b < 2 and at c1. The
decomposition shows why the formula, not the stack, is the suspect:
- **The stack's loop is about 2 × R_top at every δ** (E/R_top 1.97–2.16 at Bulk and Auto, 1.70 at Realtime), while
  the bound's multiplier shrinks with b: 3.3 × R_top at Bulk, 2.13 at Auto, 1.575 at Realtime. A bound below the
  loop the sender actually runs cannot be met by any controller that keeps a queue.
- **q(δ) is the store's standing-queue term** (paper §6.1, the store cap's (1 + q)·Σ bw·RTprop), not a delivery-delay
  term. Using it as one is a composition the paper does not make.
- **The recovery deadline uses `est.rtt()`** (paper §5.3: D = min(b·RTT, 2·RTT), RTT = est.rtt(); the sender's D
  uses the loss estimator's smoothed RTT), which is the loaded RTT, not R_top.
- **The host term** from §6.8's hand-off law is about 8 ms at c2, but the wire queue (W − R_top: 8 ms at c2, 40 ms on
  c8's slow leg) dominates it.
- D − E for the stack is 3–31 ms (0.12–0.47 × E). **The coordinator rules out scoring D − E ≤ b·E** here as well:
  it too would be a bound without a paper derivation.

So A5 is printed, the in-order delay clause stays scored against B, and an in-order requirement waits for a paper
derivation (owed, §8).

## 4. Execution witnesses (row voids; form §4.1)

| member | witness on every S row (F1 rows too) | void |
|---|---|---|
| `bbr_rs` | client echo `burst-robust BBR`; with DIAG, a `[QCC]` line with `qbw` on every active leg; `qrn` ≥ 2 per leg on rows ≥ 20 s | `VOID-WITNESS` |
| gate | `[GATES]` `RWM_HOFF_GATE=1`; with DIAG, `[HOFF]` `gate=on` and `hand_bind` > 0 at G c2 and c8, A, R and M | `VOID-WITNESS`; `VOID-INERT`. `fs_over` > 0 is a STOP |
| F1 | `[GATES]` `RWM_HOFF_TIMER_WANTED=1`; with DIAG, server `owner_timer_wakes` per GB (its ACTS gauge, F1 against S, exact one-sided rank-sum at 0.05/k over G c2, G c8 and P) | `VOID-WITNESS` |
| B, B′, Z | stock echo `quinn congestion controller: BBR`; no gate token; Z prints `[HOFF]` `gate=off` (69c1 G3 Z rows) | `VOID-WITNESS` |
| off Bulk, every arm | repair sent and used (`cod` > 0, rr > 0, `fill_coded` > 0) | `VOID-NOREPAIR`, `VOID-NOREPAIR-RX` |
| every row | seat sha; hint and ρ echoes; pacer echo at P and L; `RWM_DELTA` echo at M; every clause field non-null | as form §4.1 |

- **As built (`s_stack.py`), to settle at review:**
  - **Where the gauge is read:** the `[HOFF]` timer fields (`timer_wanted=1`, `owner_timer_wakes`) are read from the
    sending end's log (the perf client), where `[HOFF]` prints. The F1 row above says "server"; one of the two is wrong.
  - **B rows:** BASE prints `[HOFF] gate=off` under DIAG (main carries the gate). This is expected, not a void: "no gate
    token" means no `gate=on` and no `RWM_HOFF_GATE=1`.
  - **The repair witness** is checked on every arm off Bulk, as this table says. The form's §4.1 checks it on BASE only.
  - **Stage-D rows are exempt** from the repair, tick-span and in-order witnesses: diagnostics are off.
  - **A8:** one S row out of band reads HOLD-CONFIRM, two or more ABS-FAIL (form §5.2's single-row rule). A8 is read
    at G and C.
- **The gate's ACTS** is the absolute `hand_bind` > 0 on S, with Z's in-session `gate=off` reading as the zero
  reference at G c2 and c8, A, R, P and M. No cross-session reference (audit §0.1). A member whose gauge reads silent
  makes the label GUARD-BLIND for that member.

## 5. Reported beside the label

- S/B, Z/B, F1/S, B′/B medians and rank-sum p per clause;
- **B′ against B on stage G**: the 41d cells' first same-binary interleaved A/A (clause set v2 and v3). Read with the
  off-Bulk two-seat A/A (`offbulk-2`, running) when that lands;
- Z against B as the identity variant (form §3.5, two-sided) for the `gate-cpu` default-off merge;
- A3–A7 on every arm, with §7's predictions;
- the v2 rank-minp of S against B on stage G (the old statistic, for continuity).

## 6. Budget (form §7 row times; verified against `plan69` tables)

| session | piece | rows | per row (s) | seconds | basis |
|---|---|---|---|---|---|
| 1 | installs, parser test | | | 260 | plan 69a / 69b |
| 1 | G, 5 arms × 4 cells × 12 | 240 | 30.5 | 7 325 | 41d: 2 930 s per 96 rows (form §7). B′ is 48 of these rows, 1 465 s; the coordinator budgeted it at 2 930 s (a 41d stage), which this layout leaves as margin |
| 1 | C, 2 arms × 2 cells × 12 at 5 GB | 48 | 65 | 3 101 | 69c2 C: 3 101 s for exactly this layout |
| 1 | replacements, 2 stages | | | 1 200 | plan 69's allowance, 600 s per stage |
| | **session 1, worst case** | 288 | | **11 886 (3.3 h)**; `LD_HARD` = launch + 4.5 h | |
| 2 | A, 3 arms × 2 cells × 12 | 72 | 80 | 5 760 | form §7 (69b A read 59) |
| 2 | R, 3 arms × 12 | 36 | 30 | 1 080 | form §7 (69b RT read 15) |
| 2 | P, 4 arms × 12 | 48 | 75 | 3 600 | form §7 (69b P read 64) |
| 2 | M, 3 arms × 12 | 36 | 80 | 2 880 | form §7, as A |
| 2 | installs; replacements, 4 stages | | | 260 + 2 400 | form §7 |
| | **session 2, worst case** | 192 | | **15 980 (4.4 h)**; `LD_HARD` = launch + 4.5 h (16 200), under the 5 h cap. Typical from measured row times ≈ 12 600 | the form's default-off session 2 (15 080) plus F1's 12 P rows (900) |
| 3 | L, 2 arms × 12 | 24 | 75 | 1 800 | form §7 (69b L read 63) |
| 3 | D, 3 arms × 2 cells × 12 | 72 | 30 RT, 60 Bulk | 1 080 + 2 160 | form §7's stage-D figure for RT; c2 Bulk 600 MB rows [inferred from 41d's c2 rows, timeout 200 s] |
| 3 | installs; replacements, 3 stages | | | 260 + 1 800 | |
| | **session 3, worst case** | 96 | | **7 100 (2.0 h)** | |
| (4) | confirmation of the argmin pool, if HOLD-CONFIRM | 24 | 80 | ≈ 2 200 | form §3.3 |

- **Stage start thresholds** (as built; `plan_stack.py`): the stage's budgeted seconds + 600, never below 1 800.
  - Seconds left at start: G 7 925, C 3 701, A 6 360, R 1 800, P 4 200, M 3 480, L 2 400, DB 2 760, DR 1 800.
  - `plan69.STAGE_MIN_S["c"]` (11 200 s, 69c2's row bound) is not inherited: after G it would never start.
- **The budget is in measured row times, not row bounds** (the form's §7 convention). At the battery's per-row bound
  (215 s × rows) the sessions would read 61 920 / 41 280 / 20 640 s, and at the cell timeouts 57 600 / 30 600 /
  14 400 s. 69c2 registered its C at the row bound (10 320 s), so this draft's C (3 101 s, measured) departs from
  that.
- Session 2's worst case leaves 220 s under `LD_HARD`. Plan 67's truncation rule applies (no stage started with under
  1 800 s left; a cut stage reads no PASS). Run P before M so the stage with F1's rows is not the one cut.
- Plus the rehearsal, about 4 500 s, in its own session. Never shorten rows or cut n (CLAUDE.md).

## 7. Predictions (registered with the clauses; from stored rows, post hoc for this draft)

Sources: 69a G1 and 69b's G arm (S on the older binary `cae42aff`), R4 where no G row exists
(`bbr-scoring-audit/absolute.out`, `a5_alt.out` [rows]). In 69b P and L, B is BASE-P `3d4d1455`, not main.

**Family (§3.1).**
- Stage G: the CPU trade clauses read c1s +3.4 %, c2 +8.1 % / +7.2 %, c8 +8.7 % in G1, all inside ≤ 1.12. Without CPU
  and c2 goodput, G1's other 13 non-CPU clauses read p 0.975 (`reg-handoff-gate.md` §18.1). Predicted: **TRADE** at
  G (wire overhead at c2 predicted G/B ≈ 0.996, better). Thin spot: 69b K's c8 `cpu_cli` G/B read 1.111 against
  the 1.12 band (G1 1.087).
- Off-Bulk CPU against the 1.12 band (69b, 6 + 6 rows except RT, under DIAG; P's B is BASE-P): A c2 0.69 / 0.78, A c8
  0.72 / 0.71, RT c2 0.97 / 0.95, P c2 1.08 / 1.02 (client / server G/B). Predicted inside; P client the closest.
  RT's Z/B read +8 % / +14 % in 69b under DIAG and 1.025 / 0.985 in 69c1 D, so Z/B at R is the one CPU reading
  that may exceed 1.12 (it scores in the identity variant, not the stack's trade).
- Core: A goodput G/B 1.175 (c2) and 1.208 (c8); RT in-order delay G/B 0.274; **RT goodput G/B 0.972 at p < 0.0001**
  (69b). Predicted: R c2 goodput is the argmin, so the core family reads **HOLD-CONFIRM, then FAIL** unless the owner
  names it a trade before registration (§9). **Combined predicted label: FAIL** (core), or TRADE if the owner names
  Realtime goodput a trade.
- A1: every stored S row completed (G1, 69b). A2: R4 0 of 24 collapsed at 5 GB (69c2 C); S at 5 GB never ran.
  A8: S read 0.99–1.01 at A c8, B 1.20–3.22, so A c8 stays held.

**Requirement readings (§3.3).**

| reading | Bulk c2 | Bulk c8 | Auto c2 / c8 | Realtime c2 | P / L | c1 (R4, 5 GB) |
|---|---|---|---|---|---|---|
| A3 raw b̂/(R/8) | 1.047–1.061 | 1.048–1.063 / 1.033–1.040 | 1.052–1.059 / 1.053–1.059, 1.032–1.040 | 1.025–1.053 | pacer-bound | 1.02–1.05 c1s; 0.94–1.00 c1d |
| A4 busy (X 0.95) | 0.978–0.997 | 0.989–0.995 / 0.988–0.991 | 0.990–0.996 / 0.987–0.995 | 0.974–0.995 | pacer-bound | receiver-bound (0.38–0.90), not read |
| A5 D, ms (B) | 41–49 (323–360) | 109–145 (3 101–5 189) | 46–56 (270–291) / 114–141 (1 035–2 639) | 27–37 (110–124) | 19–21 / 9–12 (B the same) | 18–21 c1s, 28–41 c1d |
| A6 `wrtt` cell median (limit) | 24 (28) | 24–25 (26) / 90–92 (95) | 26 / 24, 91 (reported) | 20 (reported) | 16 / 10 | not read |
| W/R_top | 1.50–1.53 | 1.80–1.83 (slow leg) | 1.59 / 1.82 | 1.28 | 1.00 / 0.62 | – |

- Predicted: **A4 met** on every row at the scored cells (lowest stored 0.974). **A6 met** at c2 and c8 against the
  stored-R4-maximum quantifier (c8 slow leg 90–92 against 95: thin). Main reads A4 below 0.95 on c8 rows (0.86–0.95)
  and its `wrtt` medians are 3–5.5 × the stack's.
- **F1 against S** (`reg-handoff-gate.md` §19.3–19.4 on `gate-cpu`): server `owner_timer_wakes` from about 60 k/GB to
  under 3 k/GB; c2 Bulk `cpu_srv/GB` F1/S about 0.95; client F1/S about 1.00 (client wakes stay at 35–55 k/GB);
  c1s `cpu_cli/GB` F1/B about 1.00–1.01.
- **B′ against B:** family p > 0.05 expected (one draw); CPU ratios within 0.98–1.02 (the within-stage spread of
  `order.out`).

## 8. Owed before VM contact

1. **Clause set v3 status entry** (§3.1): wire overhead at G c2, CPU trade clauses at G, blind clauses reported, the
   ≤ 1.12 band. Registered before any row; it changes a registered statistic.
   - **Done (branch `stack-session`):** `docs/status.md` §41e, and `place41b_score.score_v3` with `test_guard_v3.py`.
   - v2 still reproduces G1 0.0009 and G3 0.0017, and the stored host scores re-print byte-identically.
   - Post hoc: G1 reads TRADE under v3, and G3 still FAILs.
2. `gate-cpu-up` brought to main at registration, with its tests and `sim_gate_identity`; BASE and CAND shas pinned
   in the rehearsal; B′ installed as its own seat from the same artefact.
   - **Done:** shas pinned (§1), and B′ installed as seat BASE2 with a named duplicate-sha exception.
   - **Not re-merged:** binary-identical (§1). Its tests ran on the merge (CI and binid green).
3. **Harness.** **Built (branch `stack-session`), except A3–A7.**
   - **Built:**
     - `plan_stack.py`, `s_stack.py`, `stack_score.py` and the `loopdiag_stack.sh` envelope, with sessions
       `stack-1` (G, C), `stack-2` (A, R, P, M) and `stack-3` (L, DB, DR) and the rehearsal;
     - the arm tables, the seat strings and the stage-D echo smoke;
     - v3 at G, and the off-Bulk core with A c8 and L held;
     - A1, A2 and A8 under the §5.2 four-case rule;
     - `RWM_HOFF_TIMER_WANTED` / `_FOLLOW` scrubbed;
     - stub cases.
   - **Not built:** A3–A7 as row fields. The scorer prints `A3-A7 NOT-BUILT`.
   - **Original list** (on `harness69c` and `harness-offbulk`; form §10's missing pieces): the arm tables (B′, Z, S, F1),
   v3's wire overhead at G, the trade rule at G, A3–A7 as row fields (C_q, busy, R_top, per-leg `wrtt` and B), D's
   diagnostics-off arms and echo checks, `RWM_HOFF_TIMER_WANTED` and `RWM_HOFF_TIMER_FOLLOW` on the `env -u` scrub
   list (§19.3, owed).
4. **A paper derivation of an in-order bound** before A5 can be scored (§3.4). Not required for this session.
5. Two independent harness reviews and a Fable review of the registration.
6. A pointer in `docs/status.md` (§41e records v3; a pointer to this registration is still owed at registration). The roadmap moves with the result, in the coordinator's push.

## 9. Owner (listed, not decided here)

- **The default flip** of `bbr_rs` + gate, whatever the label reads.
- **The CPU price:** up to +12 % CPU per GB at Bulk (the trade band) for 8–37 × lower in-order delay at Bulk.
- **Realtime goodput:** −2.8 % (G/B 0.972) for in-order delay 117 → 32 ms. Pending-decisions item 17b's point is
  0.98; Fable would accept ≥ 0.95. Naming it a trade with a band must happen before registration.
- **The ≤ 1.12 CPU band** (coordinator-declared from S06's server flag; the owner may override).
- **A4's X = 0.95 and A6's quantifier** (reviewer-declared, post hoc).
- Pending items 2, 12, 13, 16 and 17b, unchanged.

Settled by the coordinator in this draft: F1 reported, not scored (O1); the stack scored against main under clause
set v3 with absolute clauses on both arms (O2); the queue bound is the registered §9.2 default (O3); A5 reported (O4);
no F2 (O5); no separate A/A before this session, B′ on stage G instead and the off-Bulk A/A read when it lands (O6).
