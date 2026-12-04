# Our BBR stack against main and against requirements: registration (drafted 2026-12-03, registered 2026-12-04, before any row)

Roadmap nodes `cc-user-bbrrs-promotion` (owner call) and `perf-handoff-gate-cpu`. This drafts the next batched VM
sessions for **the stack** `bbr_rs` + the hand-off gate (arm S), with gate-cpu's F1 reported beside it. Why it is
scored this way: `bbr-scoring-audit.md`.

**How it is scored, in one paragraph.** S is scored against main by the off-Bulk form's rank-minp, under a clause set
v3 that repairs the two scoring defects the audit measured: c2 goodput is replaced by a free axis (rule 16), and CPU is
named as a trade with a band instead of a hidden fail. Realtime goodput is a named owner trade at S/B ≥ 0.95.
**The owner's PROMOTE rule (2026-12-04, §3.4) decides the default flip.**
Absolute clauses A1, A2 and A8 are scored on both arms. The permutation null is enumerated exactly. **Sessions 1 and
2 decide; session 3 is reported only.** **The default flip follows the owner's PROMOTE rule (§3.4, set 2026-12-04); any other price stays the owner's
call** (§9).

**Status: frozen for the rehearsal (2026-12-03).** The commit carrying this text is the registration commit, before
any scored row (measurement discipline, pre-registration protocol item 1). The rehearsal runs on it; a Fable review
runs in parallel. Any change after the rehearsal is an amendment, committed before session 1.
**Amended 2026-12-04, before any row (no rehearsal or scored row existed):**
- The owner set Realtime goodput S/B ≥ 0.95, confirmed the ≤ 1.12 CPU band and set the PROMOTE rule (§3.4).
- On Fable's review of `1bb3b7ac`:
  - the repair witness is per arm (§4);
  - `hand_bind` at P is a reading;
  - the §4 open points are settled;
  - PASS-AFTER-CONFIRMATION counts for PROMOTE only after a registered confirmation run (§3.4).
  - the scorer's pre-label reads are added (§4.1). Decisions in this draft are the coordinator's, on Fable's review of `73c59c95`; values marked
**reviewer-declared** or **coordinator-declared** were set after the stored rows had been read and are post hoc. The
drafter's own choices are labelled as such: wire overhead as G c2's free axis, the blind clauses reported, B′ as a
fifth interleaved arm.

**Why the seat calibration is not a precondition.** The A/A seat check (`aa-calibration-result.md`) found two
things. Identical seats differ at c8 by up to about 2.3 % client CPU, 6 % server CPU and 0.5–0.8 % goodput (slot- or
install-bound, unidentified). Monte Carlo noise decides borderline labels (aa5: 0.0323 at N_PERM 10 000 against
0.0489 exact). Every remedy in that check's decision table is built into this session:
- a fresh install of each arm's binary per group, into a randomly assigned slot;
- a randomised per-group arm order;
- the exact null;
- a same-binary arm in the decision sessions (B′ at G and at A c8).

So the calibration cannot change this design. It runs before the next batch.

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
`3d4d1455`). **B′**: a second install of the same BASE binary as its own seat (BASE2), at stage G and at A c8 (§2).

**Arms.**

| arm | env on its seat | role |
|---|---|---|
| B | BASE, none (quinn's BBR) | reference |
| B′ | BASE second seat, none | stage G and A c8: the same-binary A/A in session (reported, never decides) |
| Z | CAND, none | identity variant against B (the `gate-cpu` default-off merge); reported for the stack |
| **S** | CAND, `RWM_QUIC_CC=bbr_rs RWM_HOFF_GATE=1` | **scored** against B |
| F1 | CAND, S's env + `RWM_HOFF_TIMER_WANTED=1` | **reported** against S (gate-cpu is its own candidate; `reg-handoff-gate.md` §19.5: F1 "is not a default candidate") |
| R4 | CAND, `RWM_QUIC_CC=bbr_rs` (gate off) | stage R only, **reported**: no Realtime R4 row exists on current binaries (Realtime goodput diagnosis, `gate-realtime-goodput`) |

- **Batching rule** (CLAUDE.md; `guard-offbulk.md` §6.1): the stack's members are `bbr_rs` and the gate. The middle
  arm (`bbr_rs` alone, R4) is not run at Bulk or Auto: 69c1 G3, 69c2 C and 69b K measured it on this binary family,
  and the form allows a dropped prefix that the registration names. It runs at R only, reported. Only S is scored
  against main.

## 2. Stages, cells, arms

| stage | cells | hint, ρ, size | arms | session |
|---|---|---|---|---|
| G | c1s-400, c1d-400 (400 MB); c2-100, c8-100 (600 MB) | Bulk, ρ = 1 (plan 41d) | B, B′, Z, S, F1 | 1 |
| C | c1s-400, c1d-400 | Bulk, ρ = 1, 5 GB | B, S | 1 |
| A | c2-100, c8-100 | Auto, ρ = 1, 600 MB | c2: B, Z, S; c8: B, B′, Z, S | 2 |
| R | c2-100 | Realtime, ρ = 1, 100 MB | B, Z, S, R4 | 2 |
| P | c2-100 | Auto, paced to 70 Mbit/s, ρ = 1 | B, Z, S, F1 | 2 |
| L (extension, held) | c2-100 | Realtime ρ = 1, about 36 datagrams/s | B, S | 3 (reported) |
| M | c2-100 | Auto carrier, `RWM_DELTA=0.05` (β = 0.5), ρ = 1, 600 MB | B, Z, S | 3 (reported) |
| D (diagnostics off) | c2-100 Bulk 600 MB; c2-100 Realtime 100 MB | `RWM_DIAG`, `RWM_RDIAG`, `RWM_RTOBS` unset | B-off, S-off, F1-off | 3 (reported) |

- **Session 3 is reported only and is not part of the decision.** The label is computed from the session-1 and
  session-2 ledgers alone (`stack_score.py score G=… C=… A=… R=… P=…`); session 3's score text is printed beside it.
  M moved there because B′ at A c8 (+12 rows, 960 s) would have put session 2 at 16 940 s, over `LD_HARD` (16 200 s).
  M's rows therefore inform the owner but do not enter the core family.

- **n and order.** 12 + 12 per arm and cell (A c8 and R: 4 arms; G: 5), seeds 42 and 7, six groups each. Group g
  runs every arm once per cell. **The run order is the randomised per-group slot design** (the coordinator's change
  after the A/A seat check; it replaces both `plan69.table`'s cyclic rotation and the Williams rotation drafted
  earlier).
  - **Arm order** of block (stage, g, cell): `random.Random("stack-order:7071:<stage>:<g>:<cell>")` shuffles the
    stage's arms. The registered seed is `ORDER_SEED = 7071` (`plan_stack.py`).
  - **Binary slot:** before each group, the battery installs a fresh, sha-checked copy of every arm's seat binary
    into slot j of the session's tmpfs tree. j is the arm's place in `random.Random("stack-slot:7071:<stage>:<g>")`'s
    shuffle, a bijection per (stage, group). Each row runs from its slot and records it.
  - **Balance** is randomised, not constructed: the realised position and carry-over counts are printed per stage and
    cell (`test_plan_stack.py`) and are not asserted.
  - Existing plans' tables are untouched and pinned by hash.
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

`place41b_score.statistic_rank` / the off-Bulk family scorer, stratified within seed, one-sided (S worse), with the
**exact null**: every within-seed labelling is enumerated (853 776 per 12 + 12 pool). Monte Carlo (N_PERM 10 000)
stays the default of every older plan. Family p = 1 − Π(1 − F_pool(T)) over independently relabelled pools. **Clause set v3 needs its own status entry before any row** (§8), with these changes to v2 and
the form's §3.2 family:

| pool | clauses | change |
|---|---|---|
| G c1s, c1d | v2's goodput, `cpu_cli/GB`, `cpu_srv/GB`, `lag_E_cli`, `lag_E_srv` | CPU named as trade (below). **Proposal (mine, not a coordinator decision):** report the blind clauses (audit §1.4: c1d goodput, c1s `cpu_srv`) instead of scoring them |
| G c2 | **wire overhead** (`[TRUTH]` egress datagrams over all legs per source datagram the sender counted, `src`; the same reading as `offbulk_rows.wire_overhead`) in place of goodput; CPU; `inorder_delay_mean`; `lag_E_cli`, `lag_E_srv` | **rule 16**: main is 99.7–99.9 % busy at c2 (audit §2.2). Wire overhead is my choice of free axis (the form's choice at P); the coordinator decided only "a free axis". Dry run on stored rows [rows]: B 1.038–1.039 (cell medians, rows 1.035–1.074), G 1.035–1.036, R4 1.032; not pinned, and the stack reads lower (G/B ≈ 0.996). Proposal: `lag_E_srv` (blind) reported |
| G c8 | goodput (8–11 % headroom); CPU; `inorder_delay_mean`; `lag_E_cli`, `lag_E_srv` | proposal: `lag_E_cli` (blind) reported |
| A c2, R c2, M c2 | goodput, CPU, `inorder_delay_mean` (form §3.2) | CPU named as trade |
| P c2 | wire overhead, CPU, `inorder_delay_mean` (form §3.2) | CPU named as trade |
| A c8, L (held) | the form's veto pools, with T-loss not worse | unchanged |

- **Realtime c2 goodput is a named owner trade, "Realtime goodput, owner 2026-12-04"**: a lower band, S/B median
  ≥ 0.95. **The owner set 0.95 on 2026-12-04, before any row.** It replaced 0.98, which was item 17b's store-law
  default. The source arm is S, in the same stage.
  - It stays the 100 MB goodput clause. It is not switched to the datagram-count wire overhead, which would hide the
    loss.
  - Inside the band, a core family that fails only through it reads TRADE with the trade's name.
  - Below 0.95 the family's own rule stands (HOLD-CONFIRM, then FAIL once confirmed), with the line `named owner trade:
    Realtime goodput below 0.95`.
  - If it fails, the Realtime outcome is recorded as that named owner trade.
  - 69b read G/B 0.972 at rank-sum p < 0.0001 (`reg-handoff-gate.md` §18.1).
- **Stage R readings, reported on every arm** (Realtime goodput diagnosis):
  - source symbols sent and acked at 2 s and at 5 s;
  - the steady source rate over 5–11 s;
  - the whole-row coded share, start-up included. The older coded share reads t ≥ 5 s only (`stage69b.py`
    lines 77–81) and missed the start-up repair.
- **Trade clauses (form §3.4), extended to stage G:** every `cpu_cli/GB` and `cpu_srv/GB` clause of S, band
  **S/B median ≤ 1.12** per cell and end. Provenance: S06's registered server CPU flag (+12 %, VM batch 1) as the
  band, **coordinator-declared; the owner may override**. The source arm that exercises the mechanism is S itself in
  the same stage (never a cross-stage reference: audit §0.1).
  - **Resolution:** identical seats shift c8 `cpu_cli/GB` by up to 2.3 % and `cpu_srv/GB` by up to 6 % (aa5 / aa7).
  - Each trade ratio is printed `RESOLVED` when it lies farther than that from 1.12, and `EDGE` when within it.
    `place41b_score.GUARD_SETS["v3"]["trade_res"]` holds the values.
  - EDGE does not change the label. The owner reads it.
- **Label** (form §4.4 and §3.3): PASS; TRADE (family minus the CPU clauses p > 0.05, each CPU ratio inside ≤ 1.12;
  goes to the owner); HOLD-CONFIRM then FAIL or PASS-AFTER-CONFIRMATION; ABS-FAIL (§3.2); GUARD-BLIND.
  - The scorer prints `CALIBRATION-AFTER`: the calibration is not a precondition (see the top of this draft).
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

### 3.3 Requirement readings: cut

A3–A7 (b̂ against the link, busy, the in-order bound's decomposition, queue, CPU per GB as a requirement) are cut from
this session: they are not built. The CPU price is read through §3.1's trade band. In-order delay stays a scored
clause against B. An in-order requirement still waits for a paper derivation.

### 3.4 The owner's PROMOTE rule (owner decision, 2026-12-04, before any row)

The owner answered yes to: "If the next scored VM test shows at most +12 % CPU per GB, Realtime throughput at least
0.95 of main, every run finishing and no collapse, may our BBR plus the gate become the default without asking you
again?"

**PROMOTE** holds iff every one of these is true:
- sessions 1 and 2 read **PASS or TRADE**;
- every S/B CPU-per-GB median **wherever CPU is a trade clause** in sessions 1 and 2 is **≤ 1.12**. That is G's
  v3 trade clauses (`cpu_cli/GB` and `cpu_srv/GB` at all four cells, except c1s `cpu_srv/GB`, which is reported
  only) and both CPU clauses at A, R and P c2. A c8 and C carry no CPU trade clause;
- R c2 goodput S/B is **≥ 0.95**;
- **every S row finishes** (A1);
- **no S row collapses** (A2).

Then **the default flips to `bbr_rs` + gate without a further owner question**.

How it is read:
- **A CPU reading above 1.12 at any of these clauses means no auto-promotion.** It is reported to the owner.
- **EDGE readings:** a reading within the identical-seat shift of the cap (EDGE: `cpu_cli` 0.023, `cpu_srv` 0.06)
  counts as within the band only if its point estimate is ≤ 1.12. The scorer prints `PROMOTE-EDGE` for it.
- **Session 3** runs after session 2 and is reported only (L, M, DB, DR: the diagnostics-off CPU price). It never
  enters PROMOTE; the scorer prints a `SESSION-3 reported only` line.
- It reads the session-1 and session-2 stages only (G, C, A, R, P), never session 3.
- `stack_score.py` prints `PROMOTE yes` or `PROMOTE no (<reasons>)` beside `STACK-LABEL`.
- A HOLD-CONFIRM, FAIL, ABS-FAIL, NO VERDICT or GUARD-BLIND label is no PROMOTE.
- **Auto-promotion is for a complete record only.** NO VERDICT (an incomplete record, §4.1) is not a FAIL: the
  default does not flip, and the session goes to the owner with its readings.
- **PASS-AFTER-CONFIRMATION** counts for PROMOTE only if a confirmation run was run as registered and read PASS.
  - `stack_score.py` takes the confirmation result as input: `--confirm <stage>=<ledger>` for the family's argmin
    pool, and `--confirm-abs <stage>/<cell>=seen|clear` for a single A8 row.
  - With no confirmation given, a family p ≤ 0.05 or a single out-of-band A8 row reads HOLD-CONFIRM: no PROMOTE.

## 4. Execution witnesses (row voids; form §4.1)

| member | witness on every S row (F1 rows too) | void |
|---|---|---|
| `bbr_rs` | client echo `burst-robust BBR`; with DIAG, a `[QCC]` line with `qbw` on every active leg; `qrn` ≥ 2 per leg on rows ≥ 20 s | `VOID-WITNESS` |
| gate | `[GATES]` `RWM_HOFF_GATE=1`; with DIAG, `[HOFF]` `gate=on` and `hand_bind` > 0 at G c2 and c8, A, R and M (at P `hand_bind` is a reading: 69b P rows read 0.0011–0.0139, the gate nearly idle there) | `VOID-WITNESS`; `VOID-INERT`. `fs_over` > 0 is a STOP |
| F1 | `[GATES]` `RWM_HOFF_TIMER_WANTED=1`; with DIAG, `owner_timer_wakes` per GB of the end that prints `[HOFF]` (the server's if it prints, else the sender's; the stored rows print it on the sender) (its ACTS gauge, F1 against S, exact one-sided rank-sum at 0.05/k over G c2, G c8 and P) | `VOID-WITNESS` |
| B, B′, Z | stock echo `quinn congestion controller: BBR`; no gate token; Z prints `[HOFF]` `gate=off` (69c1 G3 Z rows) | `VOID-WITNESS` |
| off Bulk, every arm | repair sent and used: `cod` > 0 and `fill_coded` > 0 on every arm; `rr_med` > 0 on B, B′ and Z only | `VOID-NOREPAIR`, `VOID-NOREPAIR-RX` |
| every row | seat sha; hint and ρ echoes; pacer echo at P and L; `RWM_DELTA` echo at M; every clause field non-null | as form §4.1 |

- **Settled (registration, 2026-12-04):**
  - **The repair statistic:** `rr_med` is the median of the `rr=` field over the row's `[SPAN]` lines (the repair
    rate). The gate holds it at 0 on rows that still send and use repair: in 69b stage A, 12 of 12 gate rows read
    `rr_med` 0.000 with `cod` 2 715–7 000 and `fill_coded` 835–4 161. So `rr_med` > 0 is required on B, B′ and Z only.
    `cod` > 0 and `fill_coded` > 0 stay on every arm. Re-read on the stored 69b rows, this voids 0 gate rows at A
    (12 before) and 0 at R (1 before), and B and Z are unchanged.
  - **Where the F1 gauge is read:** the `[HOFF]` timer fields (`timer_wanted=1`, `owner_timer_wakes`) are read from the
    end that prints `[HOFF]`: the server's if it prints them, else the sender's (the perf client, where the stored rows
    print them). The table above says the same.
  - **B rows:** BASE prints `[HOFF] gate=off` under DIAG (main carries the gate). This is expected, not a void: "no gate
    token" means no `gate=on` and no `RWM_HOFF_GATE=1`.
  - **The repair witness** is checked on every arm off Bulk, as this table says (`rr_med` on B, B′ and Z only). The
    form's §4.1 checks it on BASE only.
  - **Stage-D rows are exempt** from the repair, tick-span and in-order witnesses: diagnostics are off.
  - **A8:** one S row out of band reads HOLD-CONFIRM until a registered confirmation run reads it again. Seen
    again, it is ABS-FAIL; not seen, it clears. Two or more rows read ABS-FAIL at once (form §5.2's single-row rule).
    A8 is read at G and C.
- **The gate's ACTS** is the absolute `hand_bind` > 0 on S, with Z's in-session `gate=off` reading as the zero
  reference at G c2 and c8, A, R and M (at P `hand_bind` is reported). No cross-session reference (audit §0.1). A member whose gauge reads silent
  makes the label GUARD-BLIND for that member.

### 4.1 Read by the scorer before any label (Fable's review of `1bb3b7ac`)

Each of these reads NO VERDICT (A1 and A2 read ABS-FAIL), so PROMOTE is no. NO VERDICT means the record is incomplete,
not that the stack failed: the session goes to the owner with its readings (§3.4).
- **The ledger against the plan.** Every decision stage's ledger must print `LD-BATTERY-DONE`. Every slot of
  `plan_stack.expect_slots` must have a row, and no slot may end in an unreplaced void. A cut or incomplete stage
  reads NO VERDICT: a single unreplaced void at A, R or P is enough.
- **A2's exposure witness at C.** Per cell, at least 3 of 12 completed S rows show a latched minimum (last
  `qmin_us` ≤ 500 µs on an active leg), and every active leg of every row shows `qrn` ≥ 2. Otherwise A2 tested
  nothing (NO VERDICT). The rule is `s69c_report`'s.
- **STOP** is read from the rows (`stop69`, `fs_over` > 0 on an S or F1 row), not only from the envelope's flag.
- **A held pool with fewer than 10 live S rows** (A c8) is unread: NO VERDICT.
- **A1 and A2 read every S row run,** superseded and voided ones included: a DNF or a collapse later replaced still
  counts. The scorer refuses two ledgers for one stage.
- **A, R or P missing** reads NO VERDICT.
- **`bin_sha`:** each row's `bin_sha` is compared with `plan_stack.PIN_SHA` on the host.
- **Empty pools:** a pool with no rows in a seed reads NO VERDICT; the exact null never runs on it.

## 5. Reported beside the label

- S/B, Z/B, F1/S, B′/B medians and rank-sum p per clause;
- **B′ against B on stage G**: the 41d cells' first same-binary interleaved A/A (clause set v2 and v3);
- Z against B as the identity variant (form §3.5, two-sided) for the `gate-cpu` default-off merge;
- B′ against B at A c8 (the off-Bulk A-stage clauses, exact null);
- R4 against B and S against R4 at stage R, and the stage-R readings of §3.1;
- the v2 rank-minp of S against B on stage G (the old statistic, for continuity).

## 6. Budget (form §7 row times; computed by `plan_stack.py`)

| session | piece | rows | per row (s) | seconds | basis |
|---|---|---|---|---|---|
| 1 | installs, parser test | | | 260 | plan 69a / 69b |
| 1 | G, 5 arms × 4 cells × 12 | 240 | 30.5 | 7 325 | 41d: 2 930 s per 96 rows (form §7) |
| 1 | C, 2 arms × 2 cells × 12 at 5 GB | 48 | 65 | 3 101 | 69c2 C: 3 101 s for exactly this layout |
| 1 | replacements, 2 stages | | | 1 200 | 600 s per stage |
| | **session 1 (decides), worst case** | 288 | | **11 886 (3.3 h)**; `LD_HARD` = launch + 4.5 h | |
| 2 | A, c2 3 arms + c8 4 arms, × 12 | 84 | 80 | 6 720 | form §7 (69b A read 59) |
| 2 | R, 4 arms × 12 | 48 | 30 | 1 440 | form §7 (69b RT read 15); R4 adds 360 s |
| 2 | P, 4 arms × 12 | 48 | 75 | 3 600 | form §7 (69b P read 64) |
| 2 | installs; replacements, 3 stages | | | 260 + 1 800 | |
| | **session 2 (decides), worst case** | 180 | | **13 820 (3.8 h)**; `LD_HARD` = launch + 4.5 h | |
| 3 | L, 2 arms × 12 | 24 | 75 | 1 800 | form §7 (69b L read 63) |
| 3 | M, 3 arms × 12 | 36 | 80 | 2 880 | form §7, as A |
| 3 | D, 3 arms × 2 cells × 12 | 72 | 30 RT, 60 Bulk | 1 080 + 2 160 | c2 Bulk 600 MB inferred from 41d's c2 rows |
| 3 | installs; replacements, 4 stages | | | 260 + 2 400 | |
| | **session 3 (reported), worst case** | 132 | | **10 580 (2.9 h)** | |
| (4) | confirmation of the argmin pool, if HOLD-CONFIRM | 24 | 80 | ≈ 2 200 | form §3.3 |

- **Stage start thresholds** (seconds left; the stage's budget + 600, never below 1 800):
  G 7 925, C 3 701, A 7 320, R 2 040, P 4 200, L 2 400, M 3 480, DB 2 760, DR 1 800.
  - `plan69.STAGE_MIN_S["c"]` (11 200 s) is not inherited: after G, C would never start.
- **The budget is in measured row times, not row bounds** (the form's §7 convention). At the battery's per-row bound
  (215 s × rows) the sessions would read 61 920 / 38 700 / 28 380 s. 69c2 registered its C at the row bound (10 320 s),
  so this draft's C (3 101 s, measured) departs from that.
- Plan 67's truncation rule applies: no stage starts with under 1 800 s left, and a cut stage reads no PASS.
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
  (69b), inside the 0.95 band.
  - Predicted: R c2 goodput is the argmin, and the core family reads **TRADE**, naming "Realtime goodput, owner
    2026-12-04".
  - **Combined predicted label: TRADE.** Predicted **PROMOTE yes**: every CPU trade clause is predicted inside 1.12 (above;
    P client the closest), and every stored S row completed. Thin spot: S at 5 GB has never run (A2 at C).
  - G is predicted TRADE: the exact null reads 69a G1 family p 2.0·10⁻⁵ and the family minus the CPU clauses
    0.959, post hoc.
- A1: every stored S row completed (G1, 69b). A2: R4 0 of 24 collapsed at 5 GB (69c2 C); S at 5 GB never ran.
  A8: S read 0.99–1.01 at A c8, B 1.20–3.22, so A c8 stays held.

- **F1 against S** (`reg-handoff-gate.md` §19.3–19.4 on `gate-cpu`): server `owner_timer_wakes` from about 60 k/GB to
  under 3 k/GB; c2 Bulk `cpu_srv/GB` F1/S about 0.95; client F1/S about 1.00 (client wakes stay at 35–55 k/GB);
  c1s `cpu_cli/GB` F1/B about 1.00–1.01.
- **B′ against B** (G and A c8): family p > 0.05 expected (one draw). CPU ratios are within the identical-seat shifts
  (c8 `cpu_cli` up to 2.3 %, `cpu_srv` up to 6 %); with fresh randomised slots, smaller is expected.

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
3. **Harness.** **Built (branch `stack-session`).**
   - **Built:**
     - `plan_stack.py`, `s_stack.py`, `stack_score.py` and the `loopdiag_stack.sh` envelope, with sessions
       `stack-1` (G, C), `stack-2` (A, R, P) and `stack-3` (L, M, DB, DR) and the rehearsal;
     - the arm tables, B′ at G and A c8, R4 at R, the seat strings and the stage-D echo smoke;
     - the randomised per-group order and slot installs;
     - the exact null;
     - v3 at G, and the off-Bulk core with A c8 and L held;
     - the CPU trade with its resolution print, and the named Realtime goodput trade;
     - A1, A2 and A8 under the §5.2 four-case rule;
     - the stage-R readings;
     - `RWM_HOFF_TIMER_WANTED` / `_FOLLOW` scrubbed;
     - stub cases.
   - **Cut, not built:** A3–A7 (§3.3).
4. **A paper derivation of an in-order bound** before an in-order requirement can be scored. Not required for this
   session.
5. A Fable review, in parallel with the rehearsal (coordinator's order).
6. A pointer in `docs/status.md` (§41e records v3; a pointer to this registration is still owed at registration). The roadmap moves with the result, in the coordinator's push.

## 9. Owner

- **The default flip** of `bbr_rs` + gate: **decided by the owner on 2026-12-04 through the PROMOTE rule (§3.4).** It
  flips without a further question when PROMOTE reads yes; otherwise it goes back to the owner.
- **The CPU price:** up to +12 % CPU per GB at Bulk (the trade band) for 8–37 × lower in-order delay at Bulk.
- **Realtime goodput:** −2.8 % (G/B 0.972) for in-order delay 117 → 32 ms. **Owner, 2026-12-04:** S/B ≥ 0.95,
  registered as the named owner trade. It replaced item 17b's 0.98.
- **The ≤ 1.12 CPU band:** confirmed by the owner's 2026-12-04 answer (at most +12 % CPU per GB).
- Pending items 2, 12, 13, 16 and 17b, unchanged.

Settled by the coordinator in this draft: F1 reported, not scored (O1); the stack scored against main under clause
set v3 with absolute clauses on both arms (O2); A3–A7 cut (O3, O4);
no F2 (O5); no separate calibration before this session: B′ at G and A c8, the randomised slot design and the exact
null instead (O6); session 3 reported only (O7).

## 10. Supplement (owner 2026-12-04)

The record of sessions 1 and 2 (pin `98840493`, scored at `706e3a59`) reads NO VERDICT for one reason: the A2
exposure witness at C c1s is NOT-EXPOSED, because the S row of seed 42, rep 4 shows `qrn < 2` on leg 0 (10 of 12
completed S rows latched). The owner decided to re-run that group once and to flip the default if the pre-check below
passes. This section is registered before the re-run and fixes how it is read.

- **What runs.** Stage C, seed 42, rep 4 (the plan's group index 6): every row of that group's slot set, every arm
  as in the original group, 4 rows (c1s B and S, c1d B and S, in the original group's arm order and binary slots).
  Same pin `98840493`, the same prebuilt BASE and CAND (sha-checked against `plan_stack.PIN_SHA`), fresh installs, a
  session of its own (token `stack-sup`, `LD_HARD` = launch + 1 h). It runs once.
- **Read rule.** SUPPLEMENT-PASS iff the new S row at c1s in that group is LIVE and finishes, its R2b (the max over
  active legs, as A2 reads it) is <= 0.25, and the exposure witness holds on that row exactly as `exposure_c` and §4
  define it: `qrn_last >= 2` on every active leg.
- **The session label is unchanged.** A1 and A2 for the session still count the original rows; the label stays
  NO VERDICT. The new rows are reported, not merged into the ledgers.
- **On SUPPLEMENT-PASS** the owner's decision applies: the default flips to `bbr_rs` plus the gate, recorded as an owner
  decision on a NO VERDICT record plus this supplement.
- **On anything else** (a void, a DNF, R2b > 0.25, `qrn < 2` on an active leg, a B row that does not finish) the
  readings go back to the owner. There is no further re-run without the owner.
