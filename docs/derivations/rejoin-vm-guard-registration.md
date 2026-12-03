# Leg-rejoin VM guard: draft registration (2026-12-03, DRAFT, not registered)

Question: does the rejoin build (`rejoin-build`, ADR-0085, wire v11) leave every non-death behaviour of the engine as main has it, and does it do on the VM what the host sim says it does after a leg dies? Form: `guard-offbulk.md` (offbulk-v2) section 3.5 (the identity variant: every clause two-sided) for the core stages, the registered 41d rule for the Bulk stage, `vm-batch-1-registration.md` 3.3 for stage T, and, new here, three outage stages whose predictions are **absolute per-row clauses** (`leg-liveness.md` 8.6's vocabulary: HOLDS / REFUTED / NOT SHOWN). The design is `leg-rejoin-owner-loop.md` 7.1 and 7.2; the host evidence is its 7.1. Nothing below is registered until the owner signs the pins of section 9.

## 1. Binaries and seats

- **B** = main at the registration commit (`github/main`, pin `B_SHA`, filled at the rehearsal): v10, no `[RJ]` line.
- **S** = the candidate: `rejoin-build` at the registration commit (pin `S_SHA`): v11, prints `[RJ]`.
- **X** = the padded-v10 control, **a build item**: `github/main` plus the Handshake padding of the sim's control arm (`pad_a: [u8;16]`, `pad_b: [u8;32]`, the `protocol.rs` and `io_owner.rs` hunks of `f3998268`), nothing else. The sim's control also set `max_early_data_size = 0` in `sim.rs`; the VM build has no early data, so that hunk is left out. X exists to attribute a core-stage `NOT-IDENTICAL` of S against B to the +48 B Handshake (ADR-0085 5.2, where the padded v10 matched commit 4 on Bulk 200/200 and Realtime 199/200). It is built by the rehearsal, sha-pinned (`X_SHA`), and run only on the core stages and G1 (it has no rejoin, so the outage stages would read it as B).
- Seats: equal-length paths under the guard's shm tree, `install -m 0755 -o root -g root`, sha checked, identity strings as the seat plans list them (`S` must carry the `[RJ]` readout format, `B` and `X` must not). Two seats that are one binary are `ABORT-BUILD`.

## 2. Sessions

The guard is **four sessions**, each under the five-hour cap, none longer than its own `LD_HARD`. Core budgets are `guard-offbulk.md` section 7's measured row times, with three arms because X is a reported middle arm (6.1 of that form: "three arms cost as a default-off change").

| session | plan | content | rows | worst case | `LD_HARD` |
|---|---|---|---|---|---|
| R: rehearsal (own session) | the core plans' and `rejoin-1`'s `LD_REHEARSE=1` | one smoke row per (stage, arm); installs; the draws and pins recorded (`BINSHA.txt`, `AMENDMENT-*.txt`) | about 40 | 4 500 s (core, as registered in section 7) + 1 500 s (`rejoin-1`) = **6 000 s (1.7 h)** | launch + 2.5 h |
| 1 | the off-Bulk guard, identity variant | G1 (plan 41d, Bulk) B / S, and X / B reported; stage T (B0 and S1 seats plus the two mixed-version refusal rows) | 2 x 96 + 20 + 16 commands | 2 x 2 930 + 260 + 1 200 + 1 200 = **8 520 s (2.4 h)** | launch + 3 h |
| 2 | the off-Bulk guard, identity variant | core A, R, P, M, three arms (B, X, S), 12 + 12 + 12 per cell | 72 + 36 + 36 + 36 | 12 420 + 260 + 2 400 = **15 080 s (4.2 h)** | launch + 4.5 h |
| 3 | `rejoin-1` (the outage stages) | O2, O2s, O1s (sections 4 to 6) | 54 | 4 950 + 260 + 600 = **5 810 s (1.6 h)**; with its rehearsal 7 310 s (**2.0 h**) | launch + 3 h |

Session 3 with its own rehearsal is the new harness's budget: **7 310 s (2.0 h), under the 5 h cap by 3 h**, so it can ride any VM lease that has two spare hours. Sessions 1 and 2 are the existing form unchanged; the registration adds no row to them. The label waits for all four (guard-offbulk 7, "session rule"). Plan 67's truncation rules apply everywhere: a stage with under `max(1 800, its seconds + 600)` left is not started (`ABORT-BUDGET`, rc 8), a cut stage reads `TRUNCATED` (rc 7) and no PASS.

## 3. The core stages and G1 (sessions 1 and 2): the identity variant

Cells, hints, sizes, seeds and orders are those of `guard-offbulk.md` 2.1 (A, R, P, M) and the registered 41d (G1) with arm S in the candidate seat. Scored: **S against B, every clause two-sided**, plus coded share per scored pool (3.5), with the held-cell vetoes, the confirmation rule and the absolute clauses of the form unchanged. Reported: X against B and S against X with the same statistic, which never decide.

- **Prediction: IDENTICAL.** Rows without a death run main's engine: the owner's loop reads no clock before a death (the two reads run only while a leg is dead or a rejoin is pending), `[RJ]` is silent until the first rejoin event, and the only wire difference is the +48 B Handshake.
- **The witness that rejoin is idle** (a new absolute clause of this registration, read on every S row of every core stage): `deaths = 0` in the row's `[RJ]` (the line is absent or reads zero), `refused = 0`, no attempt. A row that prints a death is **not void**: it is read, reported, and the stage reads `NOT-IDENTICAL` if the row's goodput clause fails, but a death on the VM (0 in 474 stock-quinn c8 rows) is also a finding of its own.
- **Attribution.** A scored `NOT-IDENTICAL` of S against B is read through X: if X against B fails the same clause, the +48 B Handshake carries it (and the guard's label names the wire change, not the rejoin); if only S fails it, the rejoin carries it. The registration states this before any row; no second session is needed for it.
- **G1** is the registered 41d clause set (`vm-batch-1-registration.md` 3.1); G1 PASS iff p > 0.05.
- **T** (`vm-batch-1-registration.md` 3.3): transfer rows c2, hints `auto` and `realtime`, seats B and S, 5 x 100 MB per (seat, hint), seed 42. Two claims, scored separately. (1) every S transfer completes wherever B's does, `TUNPIPE` with the given hint at both ends, and `refused = 0` in the `[RJ]` of every S invocation. (2) the **mixed-version rows are refused**: B as client against S as server, and S as client against B as server, one command each: neither tunnel comes up, the v11 end logs the refusal, and its `refused >= 1` (`[RJ]` when printed, else the `refused handshake` log line). A mixed pair that carries a transfer REFUTES T.

## 4. The outage stages (session 3): common design

- **The blackout** is a time-keyed netem blackout (`blackout_inject.py`, hooked into `perf_rwm_c.sh` as `RWM_BLACKOUT=<leg>:<dir>:<onset_s>:<dur_s>`): onset = **transfer start** (the warm-up JSON line, as the path-event injector of plan 46) + `onset_s`; `loss 100 %` on the named egress for `dur_s`, then the full netem line restored with `tc qdisc change`. The injector stamps wall time and the `[DIAG]` axis (`[BLACKOUT]` lines), so each row reads its own onset and end. `t_b` = onset 20 s after transfer start; `t_e = t_b + D`.
- **Arms:** S (scored) and B (reported). X is not run: it has no rejoin.
- **Row length (must outlast t_b + D + recovery):** paced at 6 Mbit/s (`RWM_PERF_RATE_MBIT`), the object holds data for 110 s (O2) or 75 s (O2s, O1s), with `RWM_PERF_TIMEOUT_S >= 200`. The return is read from the rows' tail: at least 30 s after `t_e` at O2 (`t_b + D + 30 = 90 s`) and 20 s at O2s and O1s.
- **Readout.** The release-visible `[RJ]` line on both ends: per leg `gen`, `deaths`, `attempts`, `abandoned`, `rj_bytes`, `swaps`, `swap_live`, `incomings`, `drained`, `unread_dropped`, then `refused`. B prints none; its legs are read from `[DIAG]` (`np_act`, `win=len/cap`, `cum=`).
- **Void rules** (a void row is replaced under the guard's replacement cap, at most 4 slots and 10 minutes per stage; a stage short of its minimum valid rows reads NOT SHOWN): `VOID-NO-OUTAGE` (the `[BLACKOUT]` on/off stamps are missing or rc != 0, or the end the direction names saw no death: S `[RJ]` `deaths >= 1` on the leg within `t_b + H + 2 ticks`, both arms `[DIAG] np_act` below `np` at that end), `VOID-SHORT` (the transfer finished before `t_b + D + 20 s`, so the return cannot be read), `VOID-STALL` (a source stall `src = 0` of >= 2 s that starts before `t_b`), `VOID-SHA` (the row's binary is not its arm's), `VOID-HARNESS` (the injector aborted, the tunnel was lost).
- **Scoring.** Per stage: **HOLDS** iff every valid S row satisfies every clause of that stage and the stage has its minimum valid rows; **REFUTED** iff any valid S row violates one (the report prints the row's `[RJ]` and `[DIAG]` trace, and the clause); else **NOT SHOWN**, naming the clause or count short. The session's label follows `guard-offbulk.md` 4.4 (REFUTED if any stage is, else NOT SHOWN if any is, else HOLDS). B rows are reported, never scored.

## 5. Predictions, per stage (registered before any row)

Symbols: `T_a = 2 s`, `H = 6 s`, `T_rep = 2 s` (the report tick), `RTT_0` the cell's leg-0 round trip from the scenario table, `T_back_bound = T_a + 2 RTT_0 + 0.5 s`, one `[DIAG]` tick of read tolerance included.

| stage | cell, blackout | n (S / B) | valid rows needed | S clauses (every one, on every valid row) |
|---|---|---|---|---|
| **O2** | c8, realtime, rho = 1 (`--window-reliable` at both ends); leg 0, c2s, `t_b = 20 s`, `D = 40 s` | 12 / 6 | 10 | (1) **return:** the client and the server (each end that saw leg 0 die) are back (`gen >= 1`, `swaps >= 1`, `np_act` restored) within `T_back_bound` of `t_e`; (2) **repair witness:** the cumulative coded symbols strictly increase between (the client's death verdict + 2 s) and (`t_e` - 2 s); (3) **cap:** the store cap is back to >= 95 % of its pre-outage median within `T_rep` + 1 tick of the return; (4) **bytes:** the client's `rj_bytes` over the episode <= `3 600 B x ceil(d / T_a) + 6 000 B`; (5) `refused = 0`; (6) the transfer completes |
| O2, rho = 0.99 | as O2 at rho 0.99 | 6 / 6 | reported | clauses (1), (2), (4), (5) are scored as at rho 1 when the rows exist; **clause (3) is reported, not predicted** (below rho 1 the dead leg's store is another quantity); (6) is reported (Realtime at rho < 1 stalls on a lost tail, `rec-evict-blocker-unresolved`) |
| **O2s** | c8, realtime, rho = 1; leg 0, c2s, `t_b = 20 s`, `D = 12 s` (H < D < T_end) | 6 / 6 | 5 | the accept-first cell, `leg-liveness.md` 8.1 "Return time per side": the server dwell (its death verdict to its return) lies in `[H - 2 ticks, H + 3 T_rep + 2 RTT_0]` (the sim read 6.4 s), the client dwell is `<= T_a + 2 RTT_0 + 2 ticks` (the sim read 2.0 s); both are printed next to `H + delta_tick + 2 RTT_0`; the session survives and the transfer completes; `refused = 0` |
| **O1s** | c2-100 single leg, `auto` (completion), leg 0 once c2s and once s2c; `t_b = 20 s`, `D = 12 s` | 6 / 3 per direction | 5 per direction | the session does not end and the transfer completes; the end that died is back within `T_back_bound` of `t_e` (the sim read 18 ms and 67 ms); no engine-ended session (`summary` present, rc 0); `refused = 0` |

What each prediction rests on: the return bound is `T_back` of `leg-liveness.md` 8.1 (sim: 25 of 25 scenario rows within 2.3 s; the server's side of N = 2 is 2.1 s because it returns at the client's first completed attempt after `t_e`); the repair witness is `sim_rejoin`'s T3-RT (5 728 to 9 021 coded symbols while leg 0 is dead); the cap clause at rho = 1 is T3's (`the cap recovers`); the byte bound is P8 (sim: 0 of 14 episodes over); O2s' dwell is the formula of 8.1 (sim 6.4 s and 2.0 s); O1s is T1 / T7 at D = 12 (sim 18 ms, 67 ms). **What would refute:** a valid S row that returns late (a leg that stays dead across `t_e + T_back_bound` is the one defect the whole build exists to fix); a leg that returns but with no repair slots sent while it was dead (the repair path does not reach the live leg); a rejoin byte count above the bound (the dialler spends more than 1 800 B/s); an O2s server dwell above `H + 3 T_rep + 2 RTT_0` (the client's own verdict is later than the derivation says, so some wait is unmodelled); a session that ends at N = 1 for D < T_end.

**Known limits, stated before the rows:** (i) the VM has had 0 natural leg deaths in 474 stock-quinn c8 rows, so the stages test the rejoin on a forced outage, not on how often a leg dies there; (ii) `[RJ]` is the owner's own view, so a return is read at the end that printed it; (iii) B's return time is `[DIAG]`-derived and coarser; (iv) Realtime at N = 1 does not complete on main either, so completion is asserted at O1s (`auto`) only.

## 6. Execution witnesses (a row fails these and is void, not scored)

The injector's `[BLACKOUT] on` and `off` stamps (rc 0) on every outage row, the death at the named end (above), the source-stall check, the binary sha equal to the arm's (`BINSHA.txt` at the rehearsal), `[GATES]` identical for both arms, and the stage's `[RJ]` line present on every S row that saw a death. A stage whose valid S rows never saw the leg die is **GUARD-BLIND**, not HOLDS.

## 7. Budget, session 3 (`rejoin-1`)

| piece | rows | per row (s) | seconds | basis |
|---|---|---|---|---|
| installs, parser tests, tools reuse | | | 260 | guard-offbulk 7 |
| O2 (S 12 + S 6 + B 6) | 24 | 100 | 2 400 | 90 s tail + transfer start + teardown |
| O2s (S 6 + B 6) | 12 | 85 | 1 020 | 75 s of data + teardown |
| O1s (S 12 + B 6) | 18 | 85 | 1 530 | as O2s |
| replacements (4 slots, 10 minutes) | | | 600 | the form |
| **session 3, worst case** | 54 | | **5 810 (1.6 h)**; `LD_HARD` = launch + 3 h | |
| rehearsal of `rejoin-1` (one row per stage, arm, cell: 9 rows, installs, smoke checks) | 9 | 100 | 1 500 | |
| **session 3 with its rehearsal** | | | **7 310 (2.0 h)** | under the 5 h cap |

## 8. Abort classes and rehearsal

`ABORT-SEAT`, `ABORT-BUILD`, `ABORT-TESTS`, `ABORT-SMOKE`, `ABORT-BUDGET` (rc 8), `ABORT-SEAM` (the blackout seam did not execute at the rehearsal: the smoke row must show the on/off stamps, the death and the return), `ABORT-REHEARSAL-RJ` (a launch needs the rehearsal's run dir and every stage's `REHEARSAL-PASS`), `ABORT-SCORE`; `TRUNCATED` (rc 7). The rehearsal smokes every stage: the install witness, the wire sampler's null check, `[GATES]`, `[BLACKOUT]` stamps, `[RJ]` present on S and absent on B, a return inside the bound on the smoke row; and it runs the injector against the real `tc` once with a one-second blackout on an idle namespace pair (the part the stub cannot cover: netns, tc).

## 9. Harness, pins and status

- **New files** (tools/l1, branch `rejoin-harness`, merged into `rejoin-build` before the registration): `blackout_inject.py`, the `topo_dual.sh blackout` verb, the `RWM_BLACKOUT` hook in `perf_rwm_c.sh`, `plan_rejoin.py`, `s_rejoin.py`, `loopdiag_rejoin.sh` (the `RJ=1` envelope sourced by `loopdiag_run_all.sh`), the stub rows and the tests (`test_blackout_inject.py`, `test_plan_rejoin.py`, `test_s_rejoin.py`, and the `rejoin-1` cases of `test_stubrun.py`, every path in `harness_paths.py`). They pass in Docker; what the stubs cannot run (netns, `tc`, the VM) is covered by the stubs' contract and by the rehearsal's real-`tc` check (section 8).
- **Pins to fill at the rehearsal, before any scored row:** `B_SHA`, `S_SHA`, `X_SHA`, the tools-manifest hash, the realised draws; the registration commit.
- **Build items before the rehearsal:** the X build (section 1), the harness merge.
- **Status:** DRAFT for review. No VM contact has occurred. Open for review: whether the cap clause (3) at rho = 1 should carry a tolerance wider than 95 % given the sim's 5 % cap noise; whether O1s should add the Realtime row as reported (it stalls on main as well).
