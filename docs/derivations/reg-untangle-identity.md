# VM guard: the untangle stack, identity variant (registration, FROZEN 2026-12-14, tag `untangle-frozen`)

**Status: FROZEN (2026-12-14), tag `untangle-frozen`.** No VM contact before it; any change from here is an
amendment committed before the session. Form:
`guard-offbulk.md` (offbulk-v2 block, identity variant §3.5). The registered block is the last section; the sections
above it are the prose it cites.

## 0. Short answer

- **Change.** The untangle stack: U1-U7 (finished and dead env switches removed, today's defaults kept), the merge
  with main, D2 (Copa substrate option, ADR-0087) and D1 (the generation stack, ADR-0087). It claims **no behaviour
  change at any default**: every removed arm was off (or its switch fixed at its default) on main.
- **Arms.** BASE = main `f22abdf1592564dc10f93c2621c2316b358ad62e` (the head after the loss-feed local-drop fix,
  merged into `untangle-final` as `988dadca`), CAND = the stack head
  `untangle-final` `988dadca03733c379ca7f235b4a8cdd9ec28bc5e` (the engine tree; the frozen tag adds only tools/l1 and docs on top, `git diff 988dadca
  untangle-frozen -- raptorpath*` is empty). Two arms, 12 + 12 per cell, seeds 42 and 7, form defaults otherwise.
- **Verdicts.** `IDENTICAL` / `NOT-IDENTICAL` by §3.5: the form's family, every clause **two-sided**, plus coded share,
  except the two CPU clauses, which are **one-sided** (§2); each named law gauge two-sided per stage-cell (p > 0.05/k).
  Absolute clauses and the §4.4 precedence unchanged.
- **Stages.** G (41d, Bulk) and the core A (c2, c8), R, P, M, plus the **reported** registration stage BL (§3).
- **Host witness (required beside the rows, §3.5).** The sim decision-trace identity of every step, fresh build
  volumes, `scratchpad/uid/idrun.sh` (sim_full_store 150 rows at three hints, sim_rejoin, sim_cross_os, sim_mixed_rho,
  sim_preset_identity at every named point with ρ both ways, N = 1 and 2, lossy and saturated c2, and the BL machine
  across the same matrix):
  - per step: main `919c0e5c` against the stack merge `untangle-main`: 1 476 files, 0 differences; `untangle-main` +
    BL cells against D2: 1 602 files, 1 difference (the known nondeterministic `sim_rejoin` p47630 row, node
    `infra-defect-sim-same-tick-order`); D2 against D1: 1 602 files, 0 differences.
  - **of record:** BASE `f22abdf1` (+ the stack's `sim_preset_identity` BL cells, test only) against `untangle-final`
    `988dadca`: 1 602 files, 1 difference, the same `sim_rejoin` row. Spec: the union of the per-step specs (47
    `[GATES]` tokens with their defaults, 17 removed echo lines, 4 column substitutions).
  - **What the witness is.** The sim's seeded `select!` poll order depends on the arm count, and D2 deleted one arm
    (the `RWM_CC_PACE` wake). The host runs compare main against CAND plus one never-armed placeholder in that slot
    (identity-proof variant, not shipped). CAND as shipped differs from main's sim traces in poll order only: every
    `sim_full_store` trace differs without the placeholder and is byte-identical with it. On the VM there is no
    seeded poll order.

## 1. Seats and pins

| seat | build | arm |
|---|---|---|
| BASE | main `f22abdf1592564dc10f93c2621c2316b358ad62e` | B |
| CAND | `untangle-final` `988dadca03733c379ca7f235b4a8cdd9ec28bc5e` (engine tree of `untangle-frozen`) | C |

- Release binary: changed by design (`binid: expected-change` on every engine commit of the stack).
- Seat strings (registered in the block, each a contiguous literal of main's `[GATES]` format string in
  `raptorpath/src/gates.rs`, checked against main `f22abdf1` and absent from the engine source of `untangle-final`):
  both need `RWM_STORE_PATH_POOL=`; BASE needs and CAND forbids `RWM_COPA_FEED=`, `RWM_THREE_TERM=`, `RWM_GEN_PIPE=`
  and `RWM_GEN=`. The strings are checked on the rehearsal's binaries; a seat that disagrees aborts `ABORT-SEAT`.
- Env: the form's (`RWM_GEN=0 RWM_DIAG=1 RWM_RTOBS=1 RWM_RDIAG=1`). `RWM_GEN=0` never reaches either binary
  (`perf_rwm_c.sh` unsets it; on CAND it is an accepted no-op and the wrapper passes no generation flag). Every removed
  switch name stays on the scrub list, so no row inherits one.
- The rows' text differs by design: CAND's `[GATES]` line lacks the removed tokens and its `[DIAG]` lines the removed
  ` cmp=` and `| ANCHOR sent=.. fill=..` columns. No row parser reads either (checked on the stack's sim logs and on
  stub rows that apply the same normalisation, `fixtures/offbulk/untangle_cand_transform.json`).

## 2. The CPU reading, registered before any row

The identity family is two-sided and the rows run under DIAG. CAND deletes branches, gauges and `[GATES]` tokens, so
CAND can be **cheaper**: a two-sided CPU clause could read `NOT-IDENTICAL` in CAND's favour while every decision is
unchanged.

- **Decision (coordinator).** The CPU rule is carried by the block's `One-sided clauses: cpu_cli/GB, cpu_srv/GB (C worse)`:
  those two clauses are scored one-sided, inside the otherwise two-sided family. CAND worse (one-sided rank-sum,
  CAND/BASE median above 1, at the family's level) fails; a CPU gain does **not** read `NOT-IDENTICAL`. Every other
  clause, coded share and each law gauge stays two-sided. Owner precedent: the rejoin guard ruling of 2026-12-05.
- A CPU move in BASE's favour is therefore a failure and goes back for bisection: D1 and D2 first (largest), then the
  U-steps. Any outcome, coded-share or gauge clause outside is `NOT-IDENTICAL` as the form says.

## 3. The BL-machine pool (reported)

After D1 the gate-off sender's only reader is the BL machine (`RWM_QUIC_CC=bbr RWM_HOFF_GATE=0`); D2 edited the
`RWM_QUIC_CC` selection and the ack paths it runs. No core stage runs it (`MACHINE=new`).

- **Stage BL** (a registration stage, `plan_offbulk.py` token `obBL`, last of session 1). R's cell (c2, Realtime, ρ = 1,
  100 MB, `RWM_PERF_TIMEOUT_S=150`, diagnostics on) with `RWM_QUIC_CC=bbr RWM_HOFF_GATE=0` on **both** arms B and C,
  12 + 12, the form's seeds, its own randomised order. The arm env is the table's, so it rides after the battery's
  scrub like every arm env. Realtime is where the gate matters most (ADR-0086).
- **Reading.** `GUARD-BL`: the identity family's clauses of R (goodput, both CPU per GB, in-order delay) and coded share,
  **all two-sided**, C over B medians and exact p, each line marked `(reported)`. It never enters the family, the ACTS
  count or the verdict, and a short BL pool is printed (`rows=n+n`), not a missing stage.
- **Row witness.** `[HOFF] gate=off` on the row and the client echo `quinn congestion controller: BBR (RWM_QUIC_CC=bbr`
  (plus the machine witness on both ends, which reads the arm env). A row without them is a `VOID-WITNESS`, replaced
  once like any machine witness. The gate-on witnesses of the other stages do not apply to BL.
- **Alternative** (reviewer's choice): the same pool at A c2 (600 MB, 24 × 80 s = 1 920 s); it does not fit in the
  core session's worst case and would take its own session.

## 4. Budget

| piece | seconds |
|---|---|
| installs | 260 |
| G (41d, 96 rows) | 2 930 |
| A 48 rows × 80 | 3 840 |
| R 24 × 30 | 720 |
| P 24 × 75 | 1 800 |
| M 24 × 80 | 1 920 |
| BL 24 × 30 | 720 |
| replacements 5 × 600 | 3 000 |
| **worst case** | **15 190 (4.22 h)**; `LD_HARD` = launch + 4.75 h (17 100 s), inside the 5 h cap |

(`plan_offbulk.py budget` of this file; the form's own core figure is 15 000 s with 4 replacements.)

## 5. Settled at freeze (coordinator, 2026-12-14)

- Pins: BASE main `f22abdf1`, CAND `988dadca` (engine tree of `untangle-frozen`); the host identity of record is §0.
- The BL pool runs at R's cell in session 1 (reported).
- CPU is one-sided (§2), carried by the block's `One-sided clauses`; the order seed is 7620.
- Launch from the frozen tree's `tools/l1`: main's `perf_rwm_c.sh` passes a generation flag CAND refuses.

## Off-Bulk guard (form: docs/derivations/guard-offbulk.md, offbulk-v2)
- Variant: identity; change: untangle (U1-U7, D2, D1: the finished and dead env switches, the Copa substrate option and the generation stack removed, every default kept); fixes: none; ledger rows: none; default-off arm: no
- BASE: main f22abdf1592564dc10f93c2621c2316b358ad62e; CAND: 988dadca03733c379ca7f235b4a8cdd9ec28bc5e; engine tree: (at the rehearsal)
- Stages: core A, R, P, M; registration stage BL (R's cell, the BL machine on both arms)
- One-sided clauses: cpu_cli/GB, cpu_srv/GB (C worse)
- Trade clauses: none
- Predictions: every family clause CAND/BASE median 1.00 (identity), the two CPU clauses at or below 1.00, no gauge moved, coded share unmoved; the BL pool the same, reported (sections 2 and 3)
- Sessions: 1 = G, A, R, P, M, BL (replacements 5, hard 4.75)
- Seat strings: BASE need RWM_STORE_PATH_POOL=,RWM_COPA_FEED=,RWM_THREE_TERM=,RWM_GEN_PIPE=,RWM_GEN= | CAND need RWM_STORE_PATH_POOL= forbid RWM_COPA_FEED=,RWM_THREE_TERM=,RWM_GEN_PIPE=,RWM_GEN=
- Seeds 42, 7 (confirmation 43, 8); 12 + 12 per cell; exact null
- null: exact
- order: randomised 7620
