# ADR-0086: bbr_rs and the hand-off gate are the default

## Status: Accepted (owner decision 2026-12-04; supplement passed; merged alone 2026-12-08, owner decision)

The owner decided to flip the default if the supplement passes. The supplement is a re-run of one group of 4 rows
(stage C, seed 42, rep 4: c1s and c1d, arms B and S). The pass rule is `docs/derivations/reg-bbr-stack-promotion.md`
§10 on branch `stack-session`: the S row at c1s is live, finishes, has R2b <= 0.25 and holds the exposure witness
(`qrn_last >= 2` on every active leg). Anything else goes back to the owner.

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

**Evidence scope.**
- Every scored stage is ρ = 1. The gate gives ρ < 1 an intake bound (back-pressure where the legacy sender evicted);
  that behaviour has sim evidence only (`sim_lost_tail`, `sim_gate_turn_size`), no VM row.
- Session 3 did run and is reported only. Diagnostics-off CPU at Bulk (stage D medians, S against B, s/GB): client
  35.98 against 34.09 (+5.5 %), server 41.92 against 40.97 (+2.3 %). Stages L and M are reported only.
- The default path is the S arm's: the sim traces of the new default with no env are byte-identical to the candidate
  with the S env.

## Decision

Make exactly the S arm's settings the defaults:
- `RWM_QUIC_CC` unset selects `bbr_rs`; `RWM_HOFF_GATE` unset is on.
- Each switch stays an override: `RWM_QUIC_CC=bbr` and `RWM_HOFF_GATE=0` select the legacy behaviour (the legacy arm).
- Nothing reads a hint, δ or ρ: the controller and the gate are one machine for every dial position (CLAUDE.md,
  no-mode-switch invariant). F1 and F2 (`RWM_HOFF_TIMER_WANTED`, `RWM_HOFF_TIMER_FOLLOW`) stay default off; they were not
  part of S.
- The `[GATES]` line prints `RWM_HOFF_GATE=1` by default. tools/l1 plans declare their machine (legacy for every plan
  that exists today) and a row whose `[GATES]` or controller echo disagrees is void.

## Consequences

Recorded conditions the owner accepted:
- **Realtime goodput −3.4 %** (S/B 0.9664). This is recorded no-mode-switch debt, not only a trade: the gate's spare
  predicate is latched per producer turn and the turn size is set by `use_packing` and `emit_batch_on`, which switch on
  the hint and on ρ, so the spare test binds at 0.020 at Realtime and 0.990 at Auto on the same link. A step across
  the Auto/Realtime point is a defect even though each side is individually correct (CLAUDE.md). Node
  `cc-defect-gate-spare-turn-size`; bounded by `sim_gate_turn_size::spare_bind_follows_turn_size_not_hint`, which pins
  the bind to the turn size, not the hint, and is re-pinned when the debt is fixed.
- **CPU up to +9.5 % per GB at Bulk with diagnostics on**; with diagnostics off, client +5.5 % and server +2.3 %
  (above). The owner's band is <= 1.12.
- **A new loss-feed class at the 400 Mbit c1 cells**, present on both arms.
- **`bbr_rs` and the gate go together.** `bbr_rs` without the gate over-reads loss at Realtime on 7 of 12 rows. The pair
  exists in one place: a generation-mode sender (`window_generation_coding = true`) resolves with the gate off
  (`SenderPolicy::resolve`), so it runs `bbr_rs` without it. This is a recorded condition, pinned by
  `generation_mode_runs_bbr_rs_without_the_gate`. Making generation mode take the gate, or the legacy controller, is
  a separate decision.
- **The legacy override stays** (`RWM_QUIC_CC=bbr RWM_HOFF_GATE=0`) as the comparison arm. The release binary changes
  (`binid: expected-change`).
- **Harnesses say which machine they measure.** `tools/l1/loopdiag_battery.sh` has a per-plan machine table (an unlisted
  plan aborts), `tail_matrix.sh` and `tun_bulk.sh` have an explicit `legacy` arm, and `default` means the binary's own
  default. Sim tests whose pinned numbers were calibrated on quinn BBR without the gate say `legacy_default()`.
- **Known limit at merge: a one-way outage at N = 1 can drop the session** (owner accepted 2026-12-08, merging the flip
  ahead of leg rejoin). With a full window and no ACKs, `bbr_rs`'s honest window fills and quinn's PTO probes back off;
  if the next probe lands after the peer's 30 s idle timeout the session ends. Sim: a c2s outage of about 20-30 s dies
  (stock BBR's 16.8 MB Startup window never fills). VM (rejoin guard sessions B and rejoin-3, stage O1v, 27 s): the
  flip without rejoin completed 5 of 6 rows and dropped 1 (`rjres/rj3`, B s859: died 45.2 s after the onset), with
  0.4-2.7 s to spare on the others. Leg rejoin (ADR-0085) removes it: every rejoin row completed. Tracked on
  `rec-fix-leg-rejoin`.
- **Known limit at merge: the store cap steps to 128 when the last live leg dies** (N = 1), so the gate counts
  `fs_over` on those rows. A path-count-selected step; the fix (the cap holds its last value, paper §6.1) is commit
  630e78b4 on branch `rejoin-fix2` and ships with rejoin.
