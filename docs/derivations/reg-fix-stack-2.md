# VM guard: fix-stack-2, three bug fixes stacked on main (registration, 2026-12-09)

Bug fixes are branches, not switches (CLAUDE.md, owner 2026-12-09; `guard-offbulk.md` §6.1 amendment). Three fix branches are stacked into one candidate and tested against main in one session; each shows its own gauge. Form: `guard-offbulk.md` (offbulk-v2), law variant, **two arms (B, C), no S-1 arm**, batch members as in `batch2-registration.md` §12 with the gauge read on C alone.

**Status: FROZEN (2026-12-09), tag `fix-stack-2-frozen`.** No VM contact before it. Any change from here is an amendment committed before the session.

## 0. Short answer

- **Arms.** B = main `84330dcb1cb856d943813cbc7dcfa5022c8654b4`; C = branch `fix-stack-2`, engine tip `0b2995c993fc61aa96a901257a6c79085d15e9c8` (one commit per fix, switches and off paths deleted, gauges kept; `fix-stack-1` is the same tree in one commit, superseded). 12 + 12 per cell, seeds 42 and 7, exact null, order `randomised 7717`.
- **The bar** (CLAUDE.md): each fix's test that fails without it, its gauge firing on the VM rows (or the label "not exercised on the VM; the host test is the evidence"), and no regression against main. The host numbers below are readouts, not gates.
- **Scored:** the form's family, one-sided (C worse), over A c2, A c8 (a veto if held), R, P, M; the three gauges are witnesses, per member (ACTS at the member's listed cells or reported silent). Decision readouts (coded share, in-order delay) are registered **none** for every cell: a move reads `HOLD-UNPREDICTED`.
- **Stages:** G (41d, Bulk), core A (c2, c8), R, P, M. The ledger closure of the three fixes (K10, S07, S09: `guard_stages.py --start K10,S07,S09`) reads no δ, ρ or eviction, so there is no extension stage. One session, worst **14 470 s (4.0 h)**, `LD_HARD` launch + 4.5 h.
- **If a member is dropped** after a failure, the remainder is a new tree and needs its own check (CLAUDE.md: the tree that merges is the tree that was tested).

## 1. Seats and pins

| seat | build | arm |
|---|---|---|
| BASE | main `84330dcb1cb856d943813cbc7dcfa5022c8654b4` (engine tree unchanged since `fa631e0d`; later main commits are docs and roadmap) | B |
| CAND | branch `fix-stack-2` (`0b2995c993fc61aa96a901257a6c79085d15e9c8`, 4 commits on main: the gauges, then one commit per fix) | C |

- Release binary: changed by design (`binid: expected-change` lines on the fix commits).
- Seat strings: CAND must print `qwa=`, `qnfs=`, `tpc=`; BASE must print none of them (the gauges land with the fixes; BASE reads 0 by construction).
- Env on every row: the form's (`RWM_GEN=0 RWM_DIAG=1 RWM_RTOBS=1 RWM_RDIAG=1`); the shipped default machine; the five old switch names stay scrubbed (they no longer exist on C; BASE still reads them, so no row inherits one).

## 2. The three fixes

| fix | defect | red test (fails without it) | gauge, where | readers |
|---|---|---|---|---|
| **QWIN publish order** (`io_owner.rs`, `RouteProbe::on_end_acks`) | the probe published `window()` before the inner controller's `on_end_acks`, so the gate read the window of the previous ack batch. VM evidence: `reg-handoff-gate.md` §11.2(c), GBU r1: the gate read 18.2 kB while quinn's window was 5.8 kB (β about 19 against about 6); the gate "stayed closed, and was right to" (§11.5): a stale read, damage not shown | `io_owner::tests::qwin_is_the_window_the_end_acks_just_set` (main's own `qwin_is_published_before_the_inner_end_acks_by_default` asserts the old 10 000, this asserts 20 000) | `qwa=<moved>/<ends>` on `[HOFF]`: ack ends whose inner call moved the window, and all ack ends | the hand-off gate's β and admission (`hoff_gate`) |
| **ProbeRtt plateau test** (`bbr_rs.rs`, `on_end_acks`) | Startup's full-bandwidth (plateau) test ran on ProbeRtt's own rounds, whose window is the ProbeRtt window: flat bandwidth there ended Startup straight to ProbeBw with no Drain (reference rule: BBR marks ProbeRtt app-limited, `bbrrs-vs-reference.md` P4, St3) | `bbr_rs::tests::probe_rtt_rounds_do_not_set_full_bandwidth_and_startup_resumes` (state planted by hand; main's `without_probe_rtt_nofull_flat_probe_rtt_rounds_end_startup` asserted the defect) | `qnfs=<n>` on `[QCC]`: ProbeRtt round starts whose test was skipped | the controller's mode, hence its window and pacing |
| **Taper-cache refresh** (`emit_burst.rs`, `taper_recompute_for`) | the refresh followed `emit_batch_on` (ρ = 1, reliable, uncoded), so at ρ < 1 below the Realtime end the taper/span math recomputed per symbol while at ρ = 1 it refreshed on count and age: a cadence that stepped at ρ = 1 (ledger S09, a ρ-keyed reader). The `RWM_EMIT_BATCH` gate still means per symbol | `sender_fixes_tests::the_taper_refresh_does_not_step_at_rho_below_one` | `tpc=<moved>/<calls>` on `[DIAG]`: refresh decisions that differ from the old rule | the repair rate and the shed deadline (cached up to `emit_burst` symbols / 50 ms) |

## 3. Host readouts (not gates; `scratchpad/cpuid`, host only)

Sim `sim_full_store`, c8-like, W256, switch on against off in fresh volumes.

| fix | where it bites | numbers |
|---|---|---|
| QWIN | decisions differ on every row at every hint (the witness `qwa` 358-395 of 23 000 ack ends at Bulk and Auto, 6 400-6 800 of 102 000 at Realtime) | Auto, 25 seeds: goodput 96.399 to 96.585 Mbit/s (+0.19 %, +1.2 se, permutation p 0.25); in-order delay mean +0.95 % (p 0.45), p95 +2.2 % (p 0.26). Realtime, 25 seeds: delay mean +0.30 % (p 0.43), p95 -0.37 % (p 0.98). The earlier +0.55 % at 10 seeds did not hold. `qwin == qcwnd` per tick: Auto 3 856/3 856 off, 3 839/3 840 on; Realtime 5 987/6 501 (92.1 %) off, 6 442/6 492 (99.2 %) on; the 700 ms ack-stall cell reads 63/63 equal on both arms (0.3 s ticks: it does not discriminate) |
| ProbeRtt plateau | never, in the sim: the old rule set the flag inside ProbeRtt on 0 of 20 rows (Bulk and Auto, 10 seeds each) although the new rule skipped 6-15 tests per row (`qnfs`) and ProbeRtt was entered 3-7 times per row | c.log identical on 20 of 20 rows. The sim's legs stay in Startup (its b-hat is one packet per ms), so the defect is reproduced by the unit test only |
| Taper refresh | ρ < 1 with a turn quantum above 1: `tpc` differ/calls 69 000/78 800 (δ 5), 77 700/78 900 (0.5), 77 800/79 000 (0.05), 77 900/79 100 (0.005), 31 800/32 300 (Auto hint); 0/78 900 at the Realtime hint (quantum 1) and 0 at every ρ = 1 cell | completion on/off 0.9992-1.0009 on loss-free 40 MB cells. No stage here runs at ρ < 1, so **this fix is not exercised on the VM rows** (`tpc` moved reads 0 at every A, R, P, M cell); the host test and these cells are the evidence |

## 4. Clauses and predictions

| reading | cells | prediction | decides |
|---|---|---|---|
| `qwa=` field 1 (moved ack ends), C only, BASE reads 0; ran condition `present` | A c2, R, M, P | at least 100 per row (0.5-15 % of the ack ends; the sim reads 1.6 % at Bulk and Auto, 6.5 % at Realtime; the VM ack-event count is not stored, so the absolute figure is a scaling guess) | member ACTS (witness); silent on every listed cell reads `GUARD-BLIND-qwin-after`, reported as "not exercised on the VM" |
| `qnfs=`, C only; ran condition `present` | **P**, R (not A or M: those legs leave Startup within 0.8-3.8 s) | 10 to 90 per row on about 10 of 12 P rows (the stored main P rows are still in Startup at 10 s on 10 of 12, and 7 show a ProbeRtt entered from Startup; ProbeRtt lasts about 0.25 s and a round 15-25 ms, so 10-30 per ProbeRtt); 0 on rows that left Startup early and at A and M; a few R rows may read above 0 | the same; a 0 on every P row reads "not exercised on the VM; the host unit test is the evidence". The fix is predicted to change the mode on 1 to 3 of 12 P rows (Startup after ProbeRtt where main drops to ProbeBw) |
| `tpc=` field 1 (moved), C only | none (ρ = 1 at every stage) | 0. **Not exercised on the VM rows.** The cell that exercises it (c2, Realtime, ρ < 1 (`RWM_C_RELIABLE=0`), `RWM_DELTA=5`, turn 8; predicted `tpc` share 1 - 1/8 = 0.875 of about 200 000 calls) needs a new 24-row stage in the harness and goes to an extension session | registered `cells none`; reported |
| family (form §3.2: goodput, CPU, in-order delay at A c2, R, M; P wire overhead; A c8 a veto if held, else scored), one-sided | A, R, P, M | no regression | the family p as the form |
| decision readouts: coded share, in-order delay, two-sided | A c2, A c8, R, P, M | none | `HOLD-UNPREDICTED` on a move |

Further registered readings (reported with the rows, from `docs/` expectations of 2026-12-09; not family clauses):
- **No regression means** goodput within about 0.5 % at A and M and about 2 % at c8 and R; in-order delay within 6 to 14 %; CPU within 5 to 20 % (the d80 of the four stored guard sessions). Nothing finer is resolvable at 12 + 12.
- **QWIN:** goodput at A c2 and M: up or none, at most +1 % (host +0.19 % at 25 seeds, not significant); `hand_bind` two-sided and `fs_over` = 0 on every row; the gate sees a window rise one ack batch sooner, so delay at A and M is the thing that could get worse.
- **b-hat (`qbw`) against main's over-read baseline.** b-hat already reads 1.15 to 1.24 times the link on main's stored P rows (row maxima 14.4 to 15.5 MB/s against 12.5 MB/s; 14.3 to 15.0 at A), so it is scored against that baseline, not against the link. The ProbeRtt fix keeps an app-limited leg in Startup longer, which feeds ledger K10's ratchet: the row maximum of `qbw` at P is compared C against B one-sided (C larger is worse) by rank-sum on the host after the session; the harness has no `qbw` clause, so this is a registered post-session readout, not a verdict line. Wire overhead and in-order delay at P are in the family; time in Startup per row is a two-sided readout.
- **U at delta:** expected class `SAME` at every stage for all three (`SAME` or `WINS-PARTIAL` at A and M for QWIN); a `TRADE` or `WORSE` line is a finding.
- c2's path RTT is about 10 ms (5 ms one way, 3 ms jitter), which sets the ProbeRtt round count above.

## 5. Stages and budget (form §7 row times; n and row lengths unchanged)

| piece | seconds |
|---|---|
| installs | 260 |
| G (41d) | 2 930 |
| A (c2, c8): 48 × 80 | 3 840 |
| R: 24 × 30 | 720 |
| P: 24 × 75 | 1 800 |
| M: 24 × 80 | 1 920 |
| replacements, 5 × 600 | 3 000 |
| **session, worst** | **14 470 (4.0 h)**, `LD_HARD` launch + 4.5 h |

Rehearsal: builds both seats on the VM, smokes every stage; worst case 9 340 s; `LD_HARD` launch + 12 600 s (measured on VM2: parser tests 638 s, seat builds 1 579 s, tools tests 6 300-8 049 s, six smokes about 750 s; `reg-cleanup-cpu.md` amendment 1).

## 6. Registration block (form §9.1; parsed by `plan_offbulk.py`; the fixture `tools/l1/fixtures/offbulk/fix_stack_1_reg.md` is this block verbatim)

```
## Off-Bulk guard (form: docs/derivations/guard-offbulk.md, offbulk-v2)
- Variant: law; change: fix-stack-2 (three bug fixes, always on, their switches deleted); fixes: none; ledger rows: K10,S07,S09; default-off arm: no
- BASE: main 84330dcb1cb856d943813cbc7dcfa5022c8654b4; CAND: 0b2995c993fc61aa96a901257a6c79085d15e9c8; engine tree: (at the rehearsal)
- Arms: B, C
- Batch members: qwin-after: token qwa= field 1 ran present direction none on C cells A/c2-100, R/c2-100, M/c2-100, P/c2-100 | probertt-nofull: token qnfs= ran present direction none on C cells P/c2-100, R/c2-100 | taper-cadence: token tpc= field 1 ran present direction none on C cells none
- Changed law: transport/io_owner.rs::RouteProbe::on_end_acks (the qwin publish order); transport/bbr_rs.rs::BbrRs::on_end_acks (the plateau test in ProbeRtt); net/emit_burst.rs::taper_recompute_for (the taper-cache refresh)
- Bounds in the closure: none
- Stages: core A, R, P, M
- Headroom (rule 16): batch 1 section 8 (A c2 24 %, A c8 26 %, R c2 31 %); re-read on the session's B rows
- Trade clauses: none
- Decision readouts: A/c2-100 coded_share=none inorder_delay=none; A/c8-100 coded_share=none inorder_delay=none; R/c2-100 coded_share=none inorder_delay=none; P/c2-100 coded_share=none inorder_delay=none; M/c2-100 coded_share=none inorder_delay=none
- Absolute clauses: held cells at this date A/c8-100 (E06) if its rows read out of band (else scored); fixes an owed input? none
- Predictions: section 4
- Sessions: 1 = G, A, R, P, M (replacements 5, hard 4.5)
- Seat strings: BASE forbid qwa=,qnfs=,tpc= | CAND need qwa=,qnfs=,tpc=
- Seeds 42, 7 (confirmation 43, 8); 12 + 12 per cell; exact null
- null: exact
- order: randomised 7717
```

## 7. Known limits

- The host cells for the taper fix are loss-free ρ < 1 cells; the fix's cost effect (fewer recomputes) is a CPU effect that no stage here reads at ρ < 1.
- A stack hides attribution: a regression is split by testing the single branches (the three fix commits of `fix-stack-2` are separable, one fix each).
- FATE_SPAN and IDLE_RESTART are not in this stack (FATE_SPAN waits for the paper's covered set; IDLE_RESTART runs alone, branch `fix-idle-restart`, on VM1).
- Attribution: the four commits are separable (`git cherry-pick` of the gauge commit plus one fix commit gives a single-fix tree); a regression is split by testing those trees.

## 9. Amendment 1 (2026-12-09, harness only; tag `fix-stack-2-frozen-a1`)

Engine, seats and binaries are unchanged (BASE `84330dcb`, CAND `0b2995c9`, shas of the rehearsal's binaries). `tools/l1` and the docs change; no engine source file does. The only file under `raptorpath/` that differs from the frozen tag is the test `tests/sim_gate_turn_size.rs` (A1 read as a ten-seed median, `turn-size-full-reading.md` §3.1, CI-only; carried by branch `fix-stack-3`). [Wording corrected after the tag was pushed: the tag's text said "nothing under `raptorpath*/`".]

1. **The confirmation session could not start.** `offbulk-c` with `order: randomised`: the `plan` verb of `plan_offbulk.py` built the grouped table without the confirmation flag (48 rows, seeds 42 and 7, both cells) while `count` read the confirmation's 24, so the battery aborted before any row (`ABORT-PLAN69 table has 48 rows (plan69.py count disagrees)`, session `stkc`, 17:46Z, no row ran). The fix passes `LD_OB_CONFIRM` to the grouped plan (commit `041122fc`), with a test that `plan` equals `count` (24 rows, seeds 43 and 8, c2-100, arms B and C). The tools tests rerun for the confirmation (the manifest changed, so the rehearsal's record is not reused).
2. **Why a confirmation is run.** Session `stks` read `GUARD-ABS T-loss stage=A cell=c2-100 cand=0.999..1.169` (one CAND row, seed 7 rep 6) and `GUARD-VERDICT HOLD-CONFIRM`.
3. **A reading artefact, stated before the confirmation's rows.** The T-loss data-loss method subtracts the quinn buffer's evictions `dgev0` read from the last `[DIAG]` tick (`truth_check.py` `_evictions`). `dgev0` is not cumulative: on that row it runs 80-200 on every tick and reads 2 006 on the final tick (t = 54.7 s), so the method subtracted 2 006 datagrams that had been counted as wire loss, giving `tdata_lost` 11 611 where client `tx_dg` + `ctrl_dg` minus server `rx_dg` is 13 617, the harness truth, with fed/truth 1.0005. Stored A c2 rows of the cleanup-a, sender-CPU and this session: `dgev0` at most 316 on every other row (B and C, 12 + 12 rows each session). The method is not changed here (it is a harness defect for its own node); the confirmation reports each row's final-tick `dgev0` beside its T-loss reading, and a CAND reading out of band is read against that value.
4. **Confirmation (form §3.3).** Stage A, cell c2-100 only, arms B and C, seeds 43 and 8, 12 + 12 rows (24 rows), the rehearsal's binaries by sha, one session (`offbulk-c`).
