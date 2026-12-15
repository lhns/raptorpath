# VM guard, session 2 of rel-oneway-gap: the off-Bulk core, `close=DEAD` on 0 rows (registration)

Status: **FROZEN with `reg-rel-oneway-gap.md`, tag `oneway-frozen`.** Companion to `reg-rel-oneway-gap.md` (session 1: the rejoin harness, session `rejoin-7`, stages O1s and O1s-hi). One change: the accepting end closes its dead leg generation with code DEAD (7) at its own death verdict (paper 5.12, ADR-0085 Amendment 3); a bug fix, always on, no switch.

## 0. What this session decides

The merge condition of `reg-rel-oneway-gap.md` section 3: **`close=DEAD` on 0 off-Bulk core rows.** The change acts only at an acceptor's death verdict; the off-Bulk core stages (Auto A, Realtime R, paced P, `RWM_DELTA=0.05` M) do not produce one, so a DEAD close on any of their rows is a false acceptor death and blocks the merge. The release gauge: the `[RJ]` readout's per-leg `dead_tx` (this end closed a generation DEAD) and `dead_rx` (this end read its own generation's loss as a DEAD close), both on every row of the candidate build; the baseline build prints neither field (a reading of 0 by construction). Commit `9a29a8bd` (`binid: expected-change`).

- **Arms.** B = main (pin at freeze); C = `oneway-main` plus the gauge commit (pin at freeze). 12 + 12 per cell, seeds 42 and 7, exact null.
- **Witness (scored, exact).** Row witness `dead-close` (`s_offbulk.dead_closes`, `offbulk_family`): the sum of `dead_tx` and `dead_rx` over legs, last `[RJ]` line of each end, on every live candidate row. Zero on every row reads `ZERO`; one row with a DEAD close reads `DEFECT-DIAGNOSE` (no confirmation run: diagnose the false death) and the guard's verdict is not a pass; a candidate cell whose rows cannot be read is `UNREAD` and `NO VERDICT`. B's rows are not read.
- **Reading rule.** The sum runs over every candidate row that has logs, a void or replaced row included (a false acceptor death on a row that was then replaced still happened). A slot whose final candidate row has no log reads `UNREAD` (never zero) and the guard reads `NO VERDICT`. The candidate's leg-death counter (`deaths`) is printed beside the DEAD count on every cell.
- **Merge rule (the owner's: merge unless refuted).** Only a refutation blocks: `DEFECT-DIAGNOSE` (a DEAD close on a core row), `FAIL` or `ABS-FAIL`. `GUARD-BLIND`, `NOT SHOWN` and the other unread readings are reported and do not block.
- **Positive control (a gate on the freeze, read from the rehearsal's smoke rows, not a clause):** the rehearsal's core smoke rows read `dead_tx = dead_rx = 0` through `s_offbulk.dead_closes`; the rejoin-7 rehearsal's M smoke row reads nonzero through the same function (the reader sees the counters when they exist); no core row's normal session end fires `dead_tx`.
- **Also scored, the form's own family** (U at the stage's delta, rails, CPU, T-loss): no regression, as for any change (the change should not move any of them).
- **Stages:** the core A, R, P, M. G (Bulk) is not run: Bulk rows reach no acceptor death either and the form's Bulk stage adds no reading to this witness (declared deviation, owner brief). One session, worst about 3.0 h.

## 1. Seats

| seat | build | arm |
|---|---|---|
| BASE | main `07856aea3c50f86c781d68926c3869652cc86df8` | B |
| CAND | `oneway-main` `436c412583d4b8a59138215197fd8f5880580710` (`rel-oneway-gap` plus main plus the gauge commit; later branch commits touch tools and tests only) | C |

- Engine diff against main: `transport/io_owner.rs` (the acceptor's DEAD close and its two counters), `transport/quic.rs` (the two `[RJ]` fields). No env switch.
- Seat strings (on the binary): CAND must hold `dead_tx:` (the `[RJ]` format piece); BASE must not.
- Env on every row: the form's (`RWM_GEN=0 RWM_DIAG=1 RWM_RTOBS=1 RWM_RDIAG=1`); the shipped default machine.

## 2. Prediction

Every candidate row reads `dead_tx=0 dead_rx=0` (a row with no leg death prints no `[RJ]` line at all, which reads 0). The family reads no move (U at A, R, M and the P rails SAME, T-loss in band, CPU +0.0 to +0.1 s/GB at most). Nothing else is predicted.

## 3. Budget

installs 260 s; A 48 x 80 = 3 840; R 24 x 30 = 720; P 24 x 75 = 1 800; M 24 x 80 = 1 920; replacements 4 x 600 = 2 400; worst about 10 940 s (3.04 h); `LD_HARD` launch + 4.0 h; rehearsal +12 600 s as the other single-change registrations.

## 4. Registration block (form 9.1)

## Off-Bulk guard (form: docs/derivations/guard-offbulk.md, offbulk-v3)
- Variant: law; change: rel-oneway-gap (the acceptor closes a dead leg generation DEAD, always on, no switch); fixes: rec-liveness-oneway-gap; ledger rows: none; default-off arm: no
- BASE: main 07856aea3c50f86c781d68926c3869652cc86df8; CAND: 436c412583d4b8a59138215197fd8f5880580710; engine tree: (at the rehearsal)
- Changed law: transport/io_owner.rs::IoCmd::Liveness (the accepting end's DEAD close, paper 5.12)
- Law gauge: none (the witness is the row reading dead_tx / dead_rx under Row witnesses)
- Row witnesses: dead-close
- Bounds in the closure: none
- Stages: core A, R, P, M
- Headroom (rule 16): not claimed
- Trade clauses: none
- Decision readouts: A/c2-100 coded_share=none inorder_delay=none goodput=none; A/c8-100 coded_share=none inorder_delay=none goodput=none; R/c2-100 coded_share=none inorder_delay=none goodput=none; P/c2-100 coded_share=none inorder_delay=none goodput=none; M/c2-100 coded_share=none inorder_delay=none goodput=none
- Absolute clauses: held cells at this date as the form; fixes an owed input? no
- Predictions: section 2
- Sessions: 1 = A, R, P, M (replacements 4, hard 4.0)
- Seat strings: BASE forbid dead_tx: | CAND need dead_tx:
- Seeds 42, 7 (confirmation 43, 8); 12 + 12 per cell; exact null
- null: exact
- order: randomised 5192
