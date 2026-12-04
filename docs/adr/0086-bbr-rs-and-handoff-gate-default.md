# ADR-0086: bbr_rs and the hand-off gate are the default

## Status: Proposed — merges on SUPPLEMENT-PASS

The owner decided on 2026-12-04 to flip the default if the pending one-row VM supplement passes (re-run of the stage C
group that carried the exposure witness at c1s). This branch is prepared, not merged; the verdict is not in.

## Context

Roadmap nodes `cc-user-bbrrs-promotion` and `perf-handoff-gate-cpu`. The stack session
(`docs/derivations/reg-bbr-stack-promotion.md`) ran arm S (`RWM_QUIC_CC=bbr_rs RWM_HOFF_GATE=1`) on the candidate binary
`gate-cpu-up` (84417565, release sha256 `ab8a051c625c459574b0dd930ad4433179b6a96d352b483c4b3350089dfd5ee7`) against main:
468 rows, scored NO VERDICT on the exposure witness only (at stage C, cell c1s). The owner's four lines were met, with
figures:
- CPU at most 1.0948 per GB;
- Realtime goodput 0.9664 of main (line: 0.95);
- 120 of 120 rows finished, against 1 DNF on main;
- collapse maximum 0.0047, against 4 of 24 rows above 0.25 on main.

The owner's decision: re-run the group, flip on pass.

## Decision

Make exactly the S arm's settings the defaults:
- `RWM_QUIC_CC` unset selects `bbr_rs`; `RWM_HOFF_GATE` unset is on.
- Each switch stays an override: `RWM_QUIC_CC=bbr` and `RWM_HOFF_GATE=0` select the legacy behaviour (the legacy arm).
- Nothing reads a hint, δ or ρ: the controller and the gate are one machine for every dial position (CLAUDE.md,
  no-mode-switch invariant). F1 and F2 (`RWM_HOFF_TIMER_WANTED`, `RWM_HOFF_TIMER_FOLLOW`) stay default off; they were not
  part of S.
- The `[GATES]` line prints `RWM_HOFF_GATE=1` by default. tools/l1 arms that mean "main's default" now pin the legacy
  values explicitly.
- Identity: the new default with no env behaves exactly like the candidate with the S env (sim traces, decision pin).

## Consequences

Recorded conditions the owner accepted:
- **Realtime goodput trade of about −3.4 %** (S/B 0.9664), cause node `cc-defect-gate-spare-turn-size`.
- **CPU up to +9.5 % per GB at Bulk with diagnostics on** (band ≤ 1.12 was confirmed by the owner).
- **A new loss-feed class at the 400 Mbit c1 cells**, present on both arms.
- **`bbr_rs` and the gate go together.** `bbr_rs` without the gate over-reads loss at Realtime on 7 of 12 rows, so
  `RWM_QUIC_CC=bbr_rs RWM_HOFF_GATE=0` is a measured-bad combination, kept only as an override.
- **The legacy override stays** (`RWM_QUIC_CC=bbr RWM_HOFF_GATE=0`) as the comparison arm; the release binary changes
  (`binid: expected-change`).
- Harness arms that meant "main default" must be explicit from now on (`tools/l1/loopdiag_battery.sh`,
  `tools/l1/tail_matrix.sh`).
