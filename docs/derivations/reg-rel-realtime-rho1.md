# VM guard: Realtime defaults to rho = 1 (rel-realtime-rho1-default), registration DRAFT

**Status: FROZEN, tag `realtime-rho1-frozen` (2026-12-15).** Pins: BASE main `887087a1b728a2fb2acf928743d65ce2e99b239c`; CAND `rr-main` engine commit `1e0873e17fd443815076783d7a35812a0cdcd4e3` (the branch `rel-realtime-rho1` 59ac8b31 merged with that main; the engine diff against main is the branch's own, line for line; later commits touch tools and docs only). Order seed 3517. A carry onto the main of the merge date is owed if main has moved in the engine since.

Form: `guard-offbulk.md` **offbulk-v3** (U at the stage's δ, §3.7), two arms, one candidate. One change per VM session (CLAUDE.md): this branch changes only the Realtime preset's ρ default (ADR-0090); no law term, constant or wire change. Roadmap nodes `rel-realtime-rho1-default`, `rate-hint-rho-default`.

## 0. Short answer

- **Arms.** B = main (pin at the freeze); C = branch `rel-realtime-rho1`. 12 + 12 per cell, seeds 42 and 7, rotated interleave, exact null, as the form.
- **The change.** At the Realtime hint with no ρ flag, B resolves `window_reliable = false` (ρ < 1, the evicting seat) and C resolves `true` (ρ = 1). Bulk and Auto resolve ρ = 1 on both arms, so every Bulk and Auto row is an identity (the sim rows are byte-identical: `sim_preset_identity` and the Bulk and Auto cells of `sim_hint_identity` set ρ explicitly and do not move).
- **The owner already accepted the trade** (2026-12-14): on long outages Realtime delays data instead of dropping it. So a broken delay rail is **reported, not a block**. The **merge condition is: no stall on C and every C run completes** (client exit 0, all bytes delivered, inside the row's timeout). Nothing else blocks.
- **Scored with GUARD-U at δ = 50** (the Realtime stage price, `plan_offbulk.stage_price`) and the rails (goodput C/B median ≥ 0.95, in-order delay ≤ 1.25). A `TRADE` or `BROKEN-<axes>` reading is routed to the owner as a report; it does not hold the merge. B's ρ < 1 delay is not defined where B drops late data (§41d item 3), so the delay rail may read `unread`; that too is reported.
- **Budget.** Registered worst case 2.9 h (§5), `LD_HARD` = launch + 4.5 h, under the 5 h cap.

## 1. Seats

| seat | build | arm |
|---|---|---|
| BASE | main (pin at the freeze) | B |
| CAND | branch `rel-realtime-rho1` (pin at the freeze) | C |

- Engine diff against main: `config.rs` `resolve` (`window_reliable` defaults to `true` at every hint; one `tracing::warn!` when it is set to `false`), nothing else in `raptorpath/src` but two doc comments in `main.rs`. The release binary differs (`binid: expected-change` on the commit).
- **No ρ flag on either arm at the Realtime stages.** The default is the thing under test. `RWM_C_RELIABLE` is scrubbed from the row env and `perf_rwm_c.sh` must not add `--window-reliable` on these stages (it does so under its default `RWM_C_RELIABLE=1`; the stage env sets `RWM_C_RELIABLE=0` on both arms so the default decides). The form's `VOID-RHO` witness (`window_reliable: true` on both ends) is replaced by the arm-specific witness of §3.
- Env on every row: the form's (`RWM_GEN=0 RWM_DIAG=1 RWM_RTOBS=1 RWM_RDIAG=1`); the shipped default machine (bbr_rs and the gate); every default-off arm scrubbed. `RWM_GEN` is only the form's diagnostic echo: the generation stack is deleted (ADR-0087).

## 2. Stages and cells

| stage | cell | hint | arms | n | what it reads |
|---|---|---|---|---|---|
| R2 | c2-100, 100 MB, `RWM_PERF_TIMEOUT_S=150` | Realtime, no ρ flag | B, C | 12 + 12 | one path: the default's effect on goodput, in-order delay and completion |
| R8 | c8-100 (two legs), 100 MB, `RWM_PERF_TIMEOUT_S=150` | Realtime, no ρ flag | B, C | 12 + 12 | two paths with unequal legs: the stall class of `rec-mixed-rho-stall` and `rec-evict-blocker-unresolved` |
| ~~OUT~~ | dropped at the freeze (see below) | | | | |

- **OUT is dropped** (decided at the freeze, by the coordinator's rule: drop OUT if the harness cannot run Realtime without edits). `plan_rejoin.py`'s outage stages run the Auto hint on the rejoin seats (`STAGE_HINT` o1s / o1v `auto`) and a Realtime survival stage would need new tables, seats and scorer clauses; and the blackout duration under T_end cannot be pinned (`net/mod.rs` of main defines no such constant: the session-ending all-path outage limit is not a named value there). The owner's trade on long outages is therefore not exercised on the VM here; ADR-0090 and the unit tests carry it. The stages are R2 (harness stage R, c2-100) and R8 (harness stage Q, c8-100).
- No Bulk or Auto stage (41d's G, A, P, M) runs: ρ = 1 on both arms there, so they are identities that could only show noise. "Bulk and Auto unchanged" is checked by the sim identity (§4), not by VM time.

## 3. Witnesses and predictions

**Row witnesses.**

| witness | reading | arm | void |
|---|---|---|---|
| seat | binary sha equals the seat's pin; must-string for C: the warning text `partial delivery` exists in the binary (the only new string), B: absent | both | `VOID-SEAT` |
| hint | both ends' pipe echo names Realtime | both | `VOID-WITNESS` |
| **ρ executes (the gauge)** | the `perf configuration` line each end prints after `config::resolve`: `window_reliable: false` on **B**, `window_reliable: true` on **C**, on both ends | both | `VOID-RHO` (a row on the wrong side is a harness fault, replaced once; the arm's expected value is the witness that the preset change ran) |
| repair sent | sender's last `[DIAG]` `cod` > 0 | BASE | `VOID-NOREPAIR` |
| no warning on the default | C's logs hold no `partial delivery` line | C | `VOID-WITNESS` |
| clause fields | every family field non-null | both | `VOID-WITNESS` |

**Predictions** (registered before any row; the direction of each reading on C against B).

| reading | cells | prediction | decides |
|---|---|---|---|
| `window_reliable` echo | all | B false, C true on every row | witness above |
| completion (client exit 0, all bytes) | R2, R8, OUT | **C completes on every row.** B may DNF or deliver less (ρ < 1 stalls are known); B DNFs are a reported reading (BASE-DEATH), never a clause or a void | **the merge condition**: any C row that does not complete, or any stall on C, is a finding and blocks |
| goodput | R2, R8 | none to small down: C retains and resends instead of evicting (the eviction seat's goodput is not charged for resent holes) | readout; the rail ≥ 0.95 is reported |
| in-order delay mean and p99 | R2, R8 | up at C where B skipped holes; at OUT, C delays the outage's data by about the blackout (20 s) where B dropped it | reported; the rail ≤ 1.25 may break and does not block (owner accepted) |
| delivered fraction | OUT | B < 1 (what the outage ate), C = 1 | readout; C ≠ 1 is the stall finding above |
| U at δ = 50 | R2, R8 | class free: `TRADE`, `LOSES-PARTIAL` or `SAME` are all acceptable readings | reported; does not hold the merge |
| client and server CPU per GB | R2, R8 | within the family's d80 | the family, reported |
| retransmits (`retx`) | R2, R8, OUT | up on C | readout |

**Scoring.** `offbulk_guard.py score` on the offbulk-v3 family with the pools R2 and R8 scored and OUT reported (n = 6 + 6 cannot resolve a family clause). The verdict table of §4.4 applies to the mechanical reading, with these registered overrides for this change only, each cited to the owner decision of 2026-12-14:
- **The only merge condition is the owner's: no stall and every run completes.** Any C row that stalls or does not complete (client exit non-zero, bytes missing, timeout) is a finding and blocks.
- Everything else is reported, not a block: `TRADE`, `HOLD-LADDER`, `BROKEN-<axes>`, `HOLD-UNPREDICTED`, `ABS-FAIL` on fed/truth, a family p, CPU. The ladder session is not run. A `VOID-*` row is replaced once (cap 4 per stage); a stage that is still void after replacement is rerun, not scored.

## 4. Host checks that already ran on the branch (not VM time)

- Unit tests (`config.rs`): every preset resolves ρ = 1 by default (`test_window_reliable_is_the_rho_preset_and_an_independent_dial`); `window_reliable = false` is still settable at every hint and warns once, the default is silent (`rho_below_1_is_settable_and_warns_the_default_is_silent`).
- `hint_deny_list` (allowed ceiling 16 to 14, hint debt unchanged at 8) and `rho_deny_list` (no growth).
- Sim identity, measured (not asserted): `sim_preset_identity` and `sim_rt_identity` trace and log directories diffed between main and the branch; the result is in the branch report. Those cells set ρ explicitly, so they do not move; the Realtime tests that relied on the preset ρ < 1 now set it explicitly (no golden file exists for them).

## 5. Budget (under 5 h)

Row lengths are the form's: R2 and R8 at the 150 s timeout with a typical 25 to 60 s; OUT about 130 s.

| part | rows | worst seconds |
|---|---|---|
| R2 | 24 | 24 x 150 = 3 600 |
| R8 | 24 | 24 x 150 = 3 600 |
| replaced slots (cap 4 per stage) | 12 | 1 800 |
| seat checks, rehearsal | | 1 400 |
| **worst case** | | **10 400 s = 2.9 h** (OUT dropped) |

Typical about 1.6 h. `LD_HARD` = launch + 4.5 h; Extensions and a confirmation run go in their own session, if a HOLD requires one.

## 6. Owner lines this registration cannot decide

- Whether Realtime's in-order delay regression under loss (a broken delay rail) is acceptable beyond what ADR-0090 records: the owner accepted the delay-for-drop trade on 2026-12-14, so it is reported only.
- Whether the experimental ρ < 1 setting needs a command-line spelling: only the TOML key `window_reliable = false` sets it today (the CLI flag can only set `true`).

## 7. Registration block (form 9.1)

Harness notes. Realtime rows carry no rho flag on either arm: the `Arm env` line sets `RWM_C_RELIABLE=0` on both arms (perf's `--window-reliable` is then not passed), and the new row witness `rho-default` (`plan_offbulk.witness_problems`) reads `window_reliable` from the `perf configuration` line at both ends: false on B, true on C, else `VOID-RHO`. The stage list is the harness's `core R, Q` (R = R2, Q = R8) through the core override (a declared deviation: A, P, M do not run). The merge rule is the host script `c2_merge.py` (L3: every C row completes); the other promotion lines are reported.

## Off-Bulk guard (form: docs/derivations/guard-offbulk.md, offbulk-v3)
- Variant: law; change: rel-realtime-rho1-default (Realtime resolves rho = 1 at the preset, always on, ADR-0090); fixes: rate-hint-rho-default; ledger rows: none; default-off arm: no
- BASE: main 887087a1b728a2fb2acf928743d65ce2e99b239c; CAND: 1e0873e17fd443815076783d7a35812a0cdcd4e3; engine tree: (at the rehearsal)
- Changed law: config.rs::resolve (window_reliable defaults to true at every hint)
- Law gauge: none (the witness is the row's window_reliable echo, under Row witnesses)
- Row witnesses: rho-default
- Arm env: B RWM_C_RELIABLE=0 | C RWM_C_RELIABLE=0
- Bounds in the closure: none
- Stages: core R, Q
- Headroom (rule 16): not claimed
- Trade clauses: none
- Decision readouts: R/c2-100 coded_share=none inorder_delay=none goodput=none; Q/c8-100 coded_share=none inorder_delay=none goodput=none
- Absolute clauses: held cells at this date as the form; fixes an owed input? no
- Predictions: section 3
- Sessions: 1 = R, Q (replacements 4, hard 4.5)
- Seat strings: BASE forbid partial delivery | CAND need partial delivery
- Seeds 42, 7 (confirmation 43, 8); 12 + 12 per cell; exact null
- null: exact
- order: randomised 3517
