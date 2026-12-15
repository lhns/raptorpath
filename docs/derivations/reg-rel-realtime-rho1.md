# VM guard: Realtime defaults to rho = 1 (rel-realtime-rho1-default), registration DRAFT

**Status: DRAFT (2026-12-15). Not frozen, not launched, no VM touched.** Pins (main sha, engine tree sha, binary shas), the rehearsal line and the final budget are filled at the freeze; any change after the freeze is an amendment committed before the session.

Form: `guard-offbulk.md` **offbulk-v3** (U at the stage's δ, §3.7), two arms, one candidate. One change per VM session (CLAUDE.md): this branch changes only the Realtime preset's ρ default (ADR-0089); no law term, constant or wire change. Roadmap nodes `rel-realtime-rho1-default`, `rate-hint-rho-default`.

## 0. Short answer

- **Arms.** B = main (pin at the freeze); C = branch `rel-realtime-rho1`. 12 + 12 per cell, seeds 42 and 7, rotated interleave, exact null, as the form.
- **The change.** At the Realtime hint with no ρ flag, B resolves `window_reliable = false` (ρ < 1, the evicting seat) and C resolves `true` (ρ = 1). Bulk and Auto resolve ρ = 1 on both arms, so every Bulk and Auto row is an identity (the sim rows are byte-identical: `sim_preset_identity` and the Bulk and Auto cells of `sim_hint_identity` set ρ explicitly and do not move).
- **The owner already accepted the trade** (2026-12-14): on long outages Realtime delays data instead of dropping it. So a broken delay rail is **reported, not a block**. The **merge condition is: no stall on C and every C run completes** (client exit 0, all bytes delivered, inside the row's timeout). Nothing else blocks.
- **Scored with GUARD-U at δ = 50** (the Realtime stage price, `plan_offbulk.stage_price`) and the rails (goodput C/B median ≥ 0.95, in-order delay ≤ 1.25). A `TRADE` or `BROKEN-<axes>` reading is routed to the owner as a report; it does not hold the merge. B's ρ < 1 delay is not defined where B drops late data (§41d item 3), so the delay rail may read `unread`; that too is reported.
- **Budget.** Registered worst case 3.3 h (§5), `LD_HARD` = launch + 4.5 h, under the 5 h cap.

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
| OUT | c2-100 single leg, Realtime, no ρ flag, paced `RWM_PERF_RATE_MBIT=6`, object sized to 90 s of data, `RWM_BLACKOUT=0:both:20:20` (one 20 s blackout of the only leg, onset 20 s plus the stage's jitter) | Realtime | B, C | 6 + 6 | the owner's trade made visible: B drops what the outage ate, C delays it |

- OUT uses the harness that exists: `RWM_BLACKOUT=<leg>:<dir>:<onset_s>:<dur_s>` in `perf_rwm_c.sh` and the outage plans of `plan_rejoin.py` (O1v is the precedent: c2-100 single leg, survival stage). The duration must stay below the client-side all-path outage limit that ends the session (T_end, ADR-0088); the freeze reads that value from `net/mod.rs` and pins the blackout under it, so the row tests data delay and delivery, not session replacement. The exact onset, duration and object size are copied from `plan_rejoin.py` O1v at the freeze; if the stage cannot take the Realtime hint without editing the plan, OUT is dropped and reported as not run (the form lets a stage the harness cannot run go as reported-only). It is the only part of the registration that needs harness work.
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
| OUT | 12 | 12 x 135 = 1 620 |
| replaced slots (cap 4 per stage) | 12 | 1 800 |
| seat checks, rehearsal | | 1 400 |
| **worst case** | | **12 020 s = 3.3 h** |

Typical about 1.6 h. `LD_HARD` = launch + 4.5 h; Extensions and a confirmation run go in their own session, if a HOLD requires one.

## 6. Owner lines this registration cannot decide

- Whether Realtime's in-order delay regression under loss (a broken delay rail) is acceptable beyond what ADR-0089 records: the owner accepted the delay-for-drop trade on 2026-12-14, so it is reported only.
- Whether the experimental ρ < 1 setting needs a command-line spelling: only the TOML key `window_reliable = false` sets it today (the CLI flag can only set `true`).
