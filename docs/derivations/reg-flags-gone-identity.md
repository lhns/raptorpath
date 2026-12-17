# VM guard: the experiment switches and the BL machine removed, identity variant (registration, DRAFT, freeze tag `flags-gone-frozen`)

**Status: DRAFT until the freeze tag `flags-gone-frozen`.** No VM contact before it; any change from here is an amendment
committed before the session. Form: `guard-offbulk.md` (offbulk-v3, identity variant 3.5), after the shape of
`reg-untangle-identity.md`. The registered block is the last section; the sections above it are the prose it cites.

## 0. Short answer

- **Change.** Branches `flags-a` and `flags-bl`, merged with main as `flags-main`: the remaining env behaviour switches
  are gone (`RWM_PLACE_WDIV_DERIVED`, `RWM_EMIT_BATCH`, `RWM_COMPLETION_EXPOSURE`, `RWM_HOFF_TIMER_WANTED`,
  `RWM_HOFF_TIMER_FOLLOW`, `RWM_RATE_TSEND`, the `RWM_BBR_PROBERTT_ROUNDS` knob; the store, burst and temperature knobs
  are test seams that a release build never reads), and the old-engine comparison machine is deleted (`RWM_QUIC_CC`
  alternatives, `RWM_HOFF_GATE=0`; owner-accepted, ADR-0091). It claims **no behaviour change at any default**: every
  removed arm was off, or its switch fixed at its default, on main.
- **Arms.** BASE = main `2137c9c381fe4828a617c353cb67e0f50d7399e7`, CAND = `flags-main`
  `505b46c0ddb0f674bddb38392de3bae18c0ab9bc` (the engine tree; the frozen tag adds only tools/l1 and docs on top).
  Two arms, 12 + 12 per cell, seeds 42 and 7, form defaults otherwise.
- **Verdict.** `IDENTICAL` / `NOT-IDENTICAL` by 3.5: the form's family, every clause **two-sided**, plus coded share,
  except the two CPU clauses, which are **one-sided** (CAND worse), as `reg-untangle-identity.md` section 2 ruled
  (CAND deletes branches and `[GATES]` tokens and can only be cheaper). Each named law gauge two-sided per stage-cell.
- **U at delta.** The harness prints `GUARD-U` per scored stage-cell (A c2 delta 0.5, A c8, R c2 delta 50, M c2
  delta 0.05; P is a rail, no U). Registered reading, beside the verdict: every class is **SAME or better** (SAME, WINS,
  DOMINATES); TRADE or REGRESSION at any cell is a finding that fails the change. `decides=no` in the printed lines:
  U does not enter the family p, and this reading is the registration's, not the scorer's.
- **Stages.** G (41d, Bulk) and the core A (c2, c8), R, P, M. **No BL stage:** the BL machine is what this change
  removes, so there is no seat that could run it (`RWM_QUIC_CC=bbr RWM_HOFF_GATE=0` is ignored by CAND), and the
  untangle registration's BL pool is dropped, not carried. The `obBL` plan code stays in `tools/l1` unused; it is not
  in this registration's `Stages` or `Sessions` line.
- **Host witness (done, beside the rows, 3.5).** Sim decision-trace identity, `scratchpad/fid/cmp-a.txt` and
  `cmp-bl.txt` (the `flags-a` step and the `flags-bl` step): 1 413 files compared, 0 failures, 150 `sim_full_store`
  rows per side, trace sha count 429 on both sides.

## 1. Seats and pins

| seat | build | arm |
|---|---|---|
| BASE | main `2137c9c381fe4828a617c353cb67e0f50d7399e7` | B |
| CAND | `flags-main` `505b46c0ddb0f674bddb38392de3bae18c0ab9bc` | C |

- Release binary: changed by design (`binid: expected-change` on the engine commits of both branches).
- Seat strings, each a contiguous literal of main's `[GATES]` format string (`raptorpath/src/gates.rs`), checked
  against main `2137c9c3` and absent from the engine source of `flags-main`: both need `RWM_STORE_PATH_POOL=`; BASE
  needs and CAND forbids `RWM_PLACE_WDIV_DERIVED=`, `RWM_EMIT_BATCH=`, `RWM_COMPLETION_EXPOSURE=`, `RWM_HOFF_GATE=`,
  `RWM_HOFF_TIMER_WANTED=`, `RWM_HOFF_TIMER_FOLLOW=`. A seat that disagrees aborts `ABORT-SEAT`.
- Env: the form's. No arm env. Every removed switch name stays on the scrub list.
- Rows' text differs by design: CAND's `[GATES]` line lacks the removed tokens. The machine witness reads CAND's
  hand-off gate from its controller echo (`machine_witness.py`, `new` plans); no row parser reads the tokens
  (stub rows with the same normalisation, `fixtures/offbulk/flags_gone_cand_transform.json`).

## 2. The CPU reading

As `reg-untangle-identity.md` section 2: `One-sided clauses: cpu_cli/GB, cpu_srv/GB (C worse)`. A CPU gain does not
read `NOT-IDENTICAL`; CAND worse fails and goes back for bisection (`flags-a` first, then `flags-bl`).

## 3. Predictions

Every family clause CAND/BASE median 1.00, the two CPU clauses at or below 1.00, no gauge moved, coded share unmoved,
`GUARD-U` SAME at every scored cell (a bounded move in CAND's favour reads WINS and passes). Absolute clauses and the
4.4 precedence unchanged. Merge rule: IDENTICAL and U at SAME or better.

## 4. Budget

| piece | seconds |
|---|---|
| installs | 260 |
| G (41d, 96 rows) | 2 930 |
| A 48 rows x 80 | 3 840 |
| R 24 x 30 | 720 |
| P 24 x 75 | 1 800 |
| M 24 x 80 | 1 920 |
| replacements 5 x 600 | 3 000 |
| **worst case** | **14 470 (4.02 h)**; `LD_HARD` = launch + 4.5 h (16 200 s), inside the 5 h cap |

(`plan_offbulk.py budget` of this file.)

## 5. Settled at freeze

- Pins as in section 1; order seed 8140; CPU one-sided; no BL stage (coordinator, 2026-12-17).
- Launch from the frozen tree's `tools/l1`.

## Off-Bulk guard (form: docs/derivations/guard-offbulk.md, offbulk-v3)
- Variant: identity; change: flags-gone (the remaining env behaviour switches and the BL comparison machine removed, ADR-0091; every default kept); fixes: none; ledger rows: none; default-off arm: no
- BASE: main 2137c9c381fe4828a617c353cb67e0f50d7399e7; CAND: 505b46c0ddb0f674bddb38392de3bae18c0ab9bc; engine tree: (at the rehearsal)
- Stages: core A, R, P, M
- One-sided clauses: cpu_cli/GB, cpu_srv/GB (C worse)
- Trade clauses: none
- Predictions: section 3
- Sessions: 1 = G, A, R, P, M (replacements 5, hard 4.5)
- Seat strings: BASE need RWM_STORE_PATH_POOL=,RWM_PLACE_WDIV_DERIVED=,RWM_EMIT_BATCH=,RWM_COMPLETION_EXPOSURE=,RWM_HOFF_GATE=,RWM_HOFF_TIMER_WANTED=,RWM_HOFF_TIMER_FOLLOW= | CAND need RWM_STORE_PATH_POOL= forbid RWM_PLACE_WDIV_DERIVED=,RWM_EMIT_BATCH=,RWM_COMPLETION_EXPOSURE=,RWM_HOFF_GATE=,RWM_HOFF_TIMER_WANTED=,RWM_HOFF_TIMER_FOLLOW=
- Seeds 42, 7 (confirmation 43, 8); 12 + 12 per cell; exact null
- null: exact
- order: randomised 8140
