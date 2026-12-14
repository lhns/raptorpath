# VM guard: the untangle stack, identity variant (registration DRAFT, 2026-12-14)

**Status: DRAFT, not frozen.** Coordinator review pending; no VM contact before it is frozen. Form:
`guard-offbulk.md` (offbulk-v3 heading, identity variant §3.5).

## 0. Short answer

- **Change.** The untangle stack: U1-U7 (finished and dead env switches removed, today's defaults kept), the merge
  with main, D2 (Copa substrate option, ADR-0087) and D1 (the generation stack, ADR-0087). It claims **no behaviour
  change at any default**: every removed arm was off (or its switch fixed at its default) on main.
- **Arms.** BASE = main (pin at freeze); CAND = the stack head `untangle-d1` (pin at freeze). Two arms, 12 + 12 per
  cell, seeds 42 and 7, form defaults otherwise.
- **Verdicts.** `IDENTICAL` / `NOT-IDENTICAL` by §3.5: the form's family, every clause **two-sided**, plus coded share;
  each named law gauge two-sided per stage-cell (p > 0.05/k). Absolute clauses and the §4.4 precedence unchanged.
- **Stages.** G (41d, Bulk) and the core A (c2, c8), R, P, M, plus one **reported** BL-machine pool (§3).
- **Host witness (required beside the rows, §3.5).** The sim decision-trace identity of every step, fresh build
  volumes, `scratchpad/uid/idrun.sh` (sim_full_store 150 rows at three hints, sim_rejoin, sim_cross_os, sim_mixed_rho,
  sim_preset_identity at every named point with ρ both ways, N = 1 and 2, lossy and saturated c2, and the BL machine
  across the same matrix):
  - main against the stack merge `untangle-main`: 1 476 files, 0 differences after the declared normalisation;
  - `untangle-main` + BL cells against D2's placeholder variant: 1 602 files, 1 difference, the known
    nondeterministic `sim_rejoin` row (node `infra-defect-sim-same-tick-order`);
  - D1 against its parent: <to fill>.

## 1. Seats and pins

| seat | build | arm |
|---|---|---|
| BASE | main `<sha at freeze>` | B |
| CAND | `untangle-d1` `<sha at freeze>` | C |

- Release binary: changed by design (`binid: expected-change` on every engine commit of the stack).
- Seat strings: both need `[GATES] RWM_STORE_PATH_POOL=` and `[HOFF] t=`. CAND forbids the removed tokens
  `RWM_COPA_FEED=`, `RWM_GEN=` and `RWM_THREE_TERM=` on `[GATES]`; BASE needs them.
- Env: the form's (`RWM_GEN=0 RWM_DIAG=1 RWM_RTOBS=1 RWM_RDIAG=1`). `RWM_GEN=0` never reaches either binary
  (`perf_rwm_c.sh` unsets it; on CAND it is an accepted no-op and the wrapper passes no generation flag). Every removed
  switch name stays on the scrub list, so no row inherits one.

## 2. The CPU reading, registered before any row

The identity family is two-sided and the rows run under DIAG. CAND deletes branches, gauges and `[GATES]` tokens, so
CAND can be **cheaper**: a CPU clause can read `NOT-IDENTICAL` in CAND's favour while every decision is unchanged.

- **Decision.** A `NOT-IDENTICAL` that is carried only by CPU clauses moving in CAND's favour (CAND/BASE median < 1,
  the argmin pool's CPU clauses), with every outcome clause, coded share and law gauge inside, is **reported, not
  blocking**. CPU is then judged by the one-sided promotion line instead: CAND no worse than BASE (one-sided rank-sum,
  CAND worse, at p ≤ 0.05 fails). Owner precedent: the rejoin guard ruling of 2026-12-05.
- A CPU move in BASE's favour, or any outcome, coded-share or gauge clause outside, is `NOT-IDENTICAL` as the form
  says, and goes back for bisection: D1 and D2 first (largest), then the U-steps.

## 3. The BL-machine pool (reported)

After D1 the gate-off sender's only reader is the BL machine (`RWM_QUIC_CC=bbr RWM_HOFF_GATE=0`); D2 edited the
`RWM_QUIC_CC` selection and the ack paths it runs. No core stage runs it (`MACHINE=new`).

- **Cell.** R's cell (c2, Realtime, ρ = 1, 100 MB, `RWM_PERF_TIMEOUT_S=150`) with `RWM_QUIC_CC=bbr RWM_HOFF_GATE=0`
  on both arms, 12 + 12, the form's seeds. Realtime is where the gate matters most (ADR-0086).
- **Reading.** The identity family, two-sided, reported only (it never enters the scored family or the verdict).
  Its witness is `[HOFF] gate=off` and the quinn controller echo `quinn congestion controller: BBR (RWM_QUIC_CC=bbr` on every row.
- **Alternative** (reviewer's choice): the same pool at A c2 (600 MB, 24 × 80 s = 1 920 s); it does not fit in the
  core session's worst case and would take its own session.

## 4. Budget

| piece | seconds |
|---|---|
| core, registered worst case (form §7) | 15 000 |
| BL pool at R's cell, 24 rows × 30 s | 720 |
| **worst case** | **15 720 (4.4 h)**; `LD_HARD` = launch + 4.5 h |

## 5. Open for review

- The pins; the D1 host identity line.
- Whether the BL pool runs at R (this draft) or A c2 in its own session.
- Whether the CPU rule in §2 needs the owner's line again for a stacked candidate (the 2026-12-05 ruling was for one
  change).
