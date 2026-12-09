# VM guard: a lost resend is judged by the same per-path rule as an original (rec-resend-same-rules), registration

Bug-fix branch (CLAUDE.md, 2026-12-09: bug fixes are fix branches without switches, tested against main, then merged). Form: `guard-offbulk.md` (offbulk-v2), law variant, one candidate, as `reg-inflight-main.md`. Node `rec-resend-same-rules`; paper §7.1, A.6; owner requirement 2026-12-08.
Status: tag `resend-frozen` (a2f1dcc7) was superseded by `resend-frozen-a1` and then `resend-frozen-a2` (a2: the test of the same condition; the gauge's `ran` condition is `present`, after the first rehearsal's smoke aborted on VOID-INERT); the harness and the arms are unchanged.

## 0. Short answer

- **Arms.** B = main `c35ba0db` (a resend at N >= 2 is excluded from the packet threshold and gated by the pooled-SRTT cooldown); C = branch `resend-rsf`: the fix `91a1606c` plus the release witness `rsf=` (`7d6b9a92`). Only C against B; 12 + 12 per cell, seeds 42 and 7, exact null, order `randomised 7315`. N = 1 (the c2 cells) is unchanged by construction; the c2 stages are the no-regression check.
- **Scored:** the gauge `rsf=` acting at the N = 2 cells (ACTS); the family as a no-regression check; the owner's merge rule (§4): merge unless refuted, four promotion lines. The fix claims no outcome move on the VM's rho = 1 cells (§2).
- **N = 2 stages (this registration's addition):** A c8 (Auto, rho = 1; already in the core) and a new stage Q (Realtime, c8-100, rho = 1, 100 MB), plus the core A, R, P, M and G.
- **Budget:** session worst 15 790 s (4.39 h), `LD_HARD` launch + 4.75 h (17 100 s); rehearsal as `reg-inflight-main.md` (`LD_HARD` launch + 12 600 s).

## 1. Seats

| seat | build | arm |
|---|---|---|
| BASE | main `c35ba0dbb38d7f9c0ebf4ba0d509be0e4514afe3` | B |
| CAND | branch `resend-rsf`, engine commit `7d6b9a92...` (main + `91a1606c` + the witness; the commits after it on the branch touch `tools/l1`, `raptorpath/tests` and docs only; the release binary is that of the engine commit) | C |

- Engine diff against main: `raptorpath/src/net/{emit_source,mod,recovery_laws,sender_phases}.rs` (the fix: `flight_order`, `nack_retx_at` carries m_f, the cooldown gates the N = 1 arms only) and `diag.rs` (the witness). Commit lines: `binid: expected-change`. The release binary differs by design; no env switch.
- Seat strings: CAND must print `rsf=` (on the sender `[DIAG]` line); BASE must not. Built on the VM in fresh target dirs by the rehearsal.
- Env on every row: `RWM_GEN=0 RWM_DIAG=1 RWM_RTOBS=1 RWM_RDIAG=1`; the shipped default machine; every default-off arm scrubbed. No other switch on any row.

## 2. The change, the witness, the prediction

The change (paper §7.1): a gap seq's live flight (the last resend, else the original) is lost once >= 3 delivered path-p source seqs lie above its m_f (the highest source seq emitted when it left; an original's is its own seq); the per-seq cooldown no longer gates the per-path law at N >= 2. Main excluded resends from the packet threshold and held a resend one pooled SRTT.

**Release witness.** `[TSEAM]` lines exist only with `--features test-seams` and are not printed in the release binary. The release witness is the new counter `rsf=<n>` on the sender's `[DIAG]` line (RWM_DIAG, appended last): the cumulative packet-threshold firings whose live flight is a resend (`nack_retx_at` holds the seq). `mpr[... fast=N ...]` (`mpd_fired_fast`, existing) counts the same channel for originals and resends together. B has no `rsf=`: its value is 0 by construction (the old law never judges a resend by the packet threshold). The sim test (`sim_resend_rules`, Realtime cell) asserts `rsf` is at least the resend firings judged on k.

| reading | cells | prediction | decides |
|---|---|---|---|
| `rsf=` (last `[DIAG]` tick, the row's cumulative count), C against B (B reads 0 by construction), one-sided up, ACTS at p <= 0.05/k, k = 2; "ran" = the token printed (a value of 0 is a valid reading: a smoke row or an N = 1 row has no lost resend) | A c8, Q c8 | **a count above 0 on most C rows** where a resend is lost on a two-path leg; the sim's own record: the packet threshold fired for a resend once in the targeted test, and on the VM's rows the lost-resend rate is the cell's loss rate times the resend share (a few per row at c8's 2.7 % / 4.1 % leg loss) | ACTS; without it `GUARD-BLIND` (reported, not a refutation) |
| the family (form §3.2: A c2, A c8, R, M goodput, both CPUs, in-order delay; P wire overhead; Q as R) | all | no regression; N = 1 cells unchanged | the family p, one-sided, as the form |
| decision readouts (coded share, in-order delay; two-sided at 0.05/k) | A c8, Q c8: none; the c2 cells: none | none claimed | `HOLD-UNPREDICTED` on a move (reported, not a refutation) |
| absolute clauses (T-loss, T-complete, A1, A2, A8) | all | in band | as the form |

- **Outcome magnitude, from the node's sim record** (legs 5 and 25 ms one way, rho = 1, two-path targeted lost-resend test): the lost resend on the fast leg Auto 81 -> 17 ms; Realtime 130 -> 76 ms (slow leg) and 76 -> 14 ms (fast leg). In the sim identity rows (`sim_full_store` c8 two-leg W256/W304, seeds 301-325) completion time moves by Bulk median +0.01 s (range -0.27..+0.33 s), Auto -0.09 s (-0.89..+0.96 s), retx +0.2 % / +0.5 %; Realtime rows are identical (every row ends at the 120 s limit in both arms). Those are per-lost-resend latencies and an identity spread, not a VM goodput prediction: **no VM outcome is claimed**; a move is a finding read by the owner.
- **rho < 1 is not covered** (the node's note: no test seam suppresses proactive repair; unpaced rho < 1 cells give a seq up before any resend). It is not claimed here.

## 3. Stages and cells (form §2; n and row lengths unchanged)

| stage | cell | arms | n | session |
|---|---|---|---|---|
| G | plan 41d (Bulk: c1s-400, c1d-400, c2-100, c8-100) | B, C | 12 per cell | 1 |
| A | c2-100, c8-100, Auto, rho = 1, 600 MB, timeout 200 s | B, C | 12 | 1 |
| R | c2-100, Realtime, rho = 1, 100 MB, timeout 150 s | B, C | 12 | 1 |
| Q | c8-100, Realtime, rho = 1, 100 MB, timeout 150 s (two legs) | B, C | 12 | 1 |
| P | c2-100, Auto, paced 70 Mbit/s, rho = 1 | B, C | 12 | 1 |
| M | c2-100, `RWM_DELTA=0.05`, rho = 1, 600 MB | B, C | 12 | 1 |

No extension (E, C): the fix does not touch rho < 1 or the presets' continuity.

## 4. Merge rule and promotion lines (owner, 2026-12-09: merge unless refuted)

Host side `tools/l1/c2_merge.py` (the same script as `reg-c2-probertt-nofull.md`, generalised: its `A R P M` ledgers plus `Q`) prints `PROMOTION L1..L4` and `MERGE-RULE`: L1 client CPU per GB median C/B at every scored cell <= 1.12; L2 Realtime goodput median C/B at R c2 and Q c8 >= 0.95; L3 every C row completes; L4 no C row below 0.5 x B's median goodput at its cell. MERGE iff no line is REFUTED and the guard verdict is not `FAIL`, `ABS-FAIL` or `HOLD-CONFIRM`; `GUARD-BLIND`, `HOLD-UNPREDICTED`, `NEEDS-MORE` and unread readings are reported, not blocking.

## 5. Budget (form §7 row times)

| piece | rows | seconds |
|---|---|---|
| installs | | 260 |
| G (plan 41d) | 96 | 2 930 |
| A: 48 x 80 | 48 | 3 840 |
| R: 24 x 30 | 24 | 720 |
| Q: 24 x 30 | 24 | 720 |
| P: 24 x 75 | 24 | 1 800 |
| M: 24 x 80 | 24 | 1 920 |
| replacements (6 stages x 600) | | 3 600 |
| **session, worst** | 264 | **15 790 (4.39 h)**, `LD_HARD` launch + 4.75 h |

## 6. Launch (VM worker)

As `reg-c2-probertt-nofull.md` §7 with this document as `LD_OB_REG`, pins `c35ba0db` and the engine commit above, session `LD_HARD` launch + 17 100 s, rehearsal `LD_HARD` launch + 12 600 s; no `RWM_*` env. Host: `offbulk_guard.py score` over the run dir with `--g`, then `c2_merge.py`.

## 7. Registration block (form §9.1)

## Off-Bulk guard (form: docs/derivations/guard-offbulk.md, offbulk-v2)
- Variant: law; change: resend-same-rules; fixes: rec-resend-same-rules; ledger rows: none; default-off arm: no
- BASE: main c35ba0dbb38d7f9c0ebf4ba0d509be0e4514afe3; CAND: 7d6b9a926fa9d9b942dd369739a97ff416dcd477; engine tree: (at the rehearsal)
- Changed law: net/sender_phases.rs::serve_gaps (a resend judged by the per-path packet threshold, paper 7.1)
- Law gauge: token rsf= ran present direction up; ACTS cells A/c8-100, Q/c8-100; BASE reading if the law is new 0
- Bounds in the closure: none
- Stages: core A, R, P, M, Q
- Headroom (rule 16): not claimed (no outcome moves by design)
- Trade clauses: none
- Decision readouts: A/c2-100 coded_share=none inorder_delay=none; A/c8-100 coded_share=none inorder_delay=none; R/c2-100 coded_share=none inorder_delay=none; Q/c8-100 coded_share=none inorder_delay=none; P/c2-100 coded_share=none inorder_delay=none; M/c2-100 coded_share=none inorder_delay=none
- Absolute clauses: held cells at this date A/c8-100 (E06) if its rows read out of band (else scored); fixes an owed input? none
- Predictions: section 2
- Sessions: 1 = G, A, R, Q, P, M (replacements 6, hard 4.75)
- Seat strings: BASE forbid rsf= | CAND need rsf=
- Seeds 42, 7 (confirmation 43, 8); 12 + 12 per cell; exact null
- null: exact
- order: randomised 7315

## 8. Known limits and owed

- A c8 may read as a held veto if its loss feed reads out of band (E06); then it supplies no ACTS and the gauge reads from Q alone.
- Owed before the merge (the coordinator's): the paper §7.1 text is on the branch; the ledger rows C04 (N = 1 cooldown) and C05 (retired at N >= 2); the roadmap move.
