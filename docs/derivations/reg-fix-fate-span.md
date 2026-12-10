# VM guard: fix-fate-span, a repair's fate set is its covered set (registration, 2026-12-10)

Bug fixes are branches, not switches (CLAUDE.md, owner 2026-12-09). Form: `guard-offbulk.md` (offbulk-v2), law variant, one candidate, two arms (B, C), as `reg-resend-same-rules.md`. Paper §5.7 ("The covered set"), §5.3 and §3.3 corrected on the branch before the code.

**Status: FROZEN, tag `fate-frozen`.** No VM contact before it. Any change from here is an amendment committed before the session.

## 0. Short answer

- **Arms.** B = main `7c363c1ad03e11cada469ef8612232ed312c02c4`; C = branch `fix-fate-span`, engine commit `46cedc707bd1c67c3098343e199330c5df18c37c` (main's engine tree + the paper commit + the red test + the fix; main `7c363c1a` differs from the fix's parent `d3ca5184` by a roadmap commit only, so the engine trees are identical; the commits after the engine commit touch docs and `tools/l1` only). 12 + 12 per cell, seeds 42 and 7, exact null.
- **The bar** (CLAUDE.md, bug fixes): the test that fails without the fix (`sender_fixes_tests::the_fate_set_is_the_support_of_the_repairs_equation`, red on main), its gauge `fsp=` firing on the VM rows where it can act, and no regression against main. No outcome move is claimed.
- **Where it acts:** N ≥ 2 and ρ = 1 only (the reliable placement branch reads the fate set; at N = 1 the placement has one path). So the ACTS cells are **Q c8** (Realtime, c8-100, ρ = 1, the stage added by the resend guard) and **A c8** (Auto, weak: Auto sends little repair). The c2 cells are the no-regression check.
- **Stages:** G, core A, R, P, M plus Q. One session, worst **15 790 s (4.39 h)**, `LD_HARD` launch + 4.75 h.

## 1. The change

Paper §5.7: a repair is the equation `Σ_{s ∈ C} a_s·x_s`, C = `[start, start + count)` from its own header, every coefficient non-zero; C is the covered set and `fate_i = |{s ∈ C : path(s) = i}| / |C|`. Main read the whole coding window `[F, sent)` as the fate set of every correction-slot repair, while a span-law repair (§5.3) is coded over the trailing span `[max(F, e − A*), e)`, e = sent − Δ. The window dilutes the share of the path that carried the span's recent run, so the repair was steered less off the path whose burst would take it down with the losses it repairs. The fix reads C. w_div = 1.0 is unchanged (the paper puts it at about twice the derived weight; open).

- Engine diff against main: `net/{emit_source,mod,diag,sender_policy}.rs`, `gates.rs` (switch `RWM_FATE_SPAN` and the whole-window reading deleted). Commit line `binid: expected-change`. No env switch on either arm.
- Reached at the correction slot (`emit_source`, taper repair). The NACK repair margin (`serve_gaps`) codes over the whole window and reads the window: unchanged, already its covered set.

## 2. The gauge, the prediction, what could get worse

**Gauge.** `fsp=<moved>/<repairs>` on the sender `[DIAG]` line (appended before `tpc=`), always printed on C: repairs that reached the fate set, and those whose covered set is not the whole window (the repairs whose fate set main got wrong). B prints no `fsp=` (main prints it only with its switch on), so B reads 0 by construction. `fsp` counts at N = 1 too, where the placement cannot move: a c2 count is not a witness; ACTS is read at the c8 cells only. The harness reads the token's first field (moved).

| reading | cells | prediction | decides |
|---|---|---|---|
| `fsp=` field 1 (moved), C only; ran `present` | Q c8, A c8 | Q: above 0 on most rows, and moved/repairs ≥ 0.9 once the window exceeds A* + Δ (stored host sim logs with the switch on: moved = repairs on every row that sent repair, e.g. 8 237/8 237, 4 900/4 900, 1 848/1 848). A c8: may read 0 on many rows (stored guards read `base_repair=fail` at A c8; Auto's coded share is small) | ACTS; silent at both reads `GUARD-BLIND`, reported as "not exercised on the VM; the host test is the evidence" |
| the family (form §3.2; Q as R), one-sided (C worse) | A c2, A c8, R, Q, P, M | no regression | the family p, as the form |
| decision readouts (coded share, in-order delay), two-sided | every cell | none | `HOLD-UNPREDICTED` on a move |
| absolute clauses (T-loss, T-complete, A1, A2, A8) | all | in band | as the form |

- **No regression means** (d80 of four stored guard sessions, `expectations.md` §1): goodput within about 0.5 % at A c2 and M, about 2 % at c8 and R/Q; in-order delay within 6 to 14 %; CPU within 5 to 20 %. Nothing finer is resolvable at 12 + 12.
- **Could get worse:** harder steering. The correct set concentrates fate (0.5 → 1.0 in the unit case) under a w_div about twice the derived weight; a fate difference of 0.15 is one e-fold of the softmax (T = 0.15). Where one leg carries a run, the repair moves to the other leg, which may be the slower or lossier one. Read at Q c8 and A c8: goodput and in-order delay one-sided, T-loss not worse.
- **Post-session readout (host, not a verdict line):** repair share per leg at Q c8 and A c8, C against B, two-sided. The harness has no clause for it.
- **Host evidence (not a gate):** sim screen `sw-screen` 123d20f3, W256, seeds 301-310: decisions differ on every Auto row; Auto goodput 96.35 against 96.20 Mbit/s (+0.16 %, 0.6 se), per-arm cv 0.60 %; Bulk rows identical (Bulk sends no repair slot). No Realtime goodput reading in that harness.

## 3. Stages and budget (form §7 row times; n and row lengths unchanged)

| stage | cell | rows | seconds |
|---|---|---|---|
| installs | | | 260 |
| G | plan 41d (Bulk) | 96 | 2 930 |
| A | c2-100, c8-100, Auto, ρ = 1: 48 × 80 | 48 | 3 840 |
| R | c2-100, Realtime, ρ = 1: 24 × 30 | 24 | 720 |
| Q | c8-100, Realtime, ρ = 1, 100 MB, 150 s: 24 × 30 | 24 | 720 |
| P | c2-100, paced 70 Mbit/s: 24 × 75 | 24 | 1 800 |
| M | c2-100, `RWM_DELTA=0.05`: 24 × 80 | 24 | 1 920 |
| replacements, 6 × 600 | | | 3 600 |
| **session, worst** | | 264 | **15 790 (4.39 h)**, `LD_HARD` launch + 4.75 h |

No extension stage: the fix reads no δ, ρ or eviction beyond the existing reliable branch (ledger G01, unchanged).

## 3.1 Launch (VM worker)

As `reg-resend-same-rules.md` §6: `LD_PLAN=offbulk-1`, this document's tools/l1 copy `fixtures/offbulk/fate_span_reg.md` as `LD_OB_REG`, pins `7c363c1a...` (BASE) and `46cedc70...` (CAND), rehearsal `LD_HARD` launch + 12 600 s, session `LD_HARD` launch + 17 100 s; no `RWM_*` env on any launch. Host: `offbulk_guard.py score` over the run dir with `--g`.

## 4. Registration block (form §9.1; draft)

## Off-Bulk guard (form: docs/derivations/guard-offbulk.md, offbulk-v2)
- Variant: law; change: fix-fate-span (the repair's fate set is its covered set, always on, switch deleted); fixes: none; ledger rows: none; default-off arm: no
- BASE: main 7c363c1ad03e11cada469ef8612232ed312c02c4; CAND: 46cedc707bd1c67c3098343e199330c5df18c37c; engine tree: (at the rehearsal)
- Changed law: net/emit_source.rs::emit_source and net/mod.rs::repair_fate_set_into (the fate set of the correction slot, paper 5.7)
- Law gauge: token fsp= ran present direction up; ACTS cells Q/c8-100, A/c8-100; BASE reading if the law is new 0
- Bounds in the closure: none
- Stages: core A, R, P, M, Q
- Headroom (rule 16): not claimed (no outcome move by design)
- Trade clauses: none
- Decision readouts: A/c2-100 coded_share=none inorder_delay=none; A/c8-100 coded_share=none inorder_delay=none; R/c2-100 coded_share=none inorder_delay=none; Q/c8-100 coded_share=none inorder_delay=none; P/c2-100 coded_share=none inorder_delay=none; M/c2-100 coded_share=none inorder_delay=none
- Absolute clauses: held cells at this date A/c8-100 (E06) if its rows read out of band (else scored); fixes an owed input? none
- Predictions: section 2
- Sessions: 1 = G, A, R, Q, P, M (replacements 6, hard 4.75)
- Seat strings: BASE need RWM_FATE_SPAN | CAND need fsp= forbid RWM_FATE_SPAN
- Seeds 42, 7 (confirmation 43, 8); 12 + 12 per cell; exact null
- null: exact
- order: randomised 7880

## 5. Known limits and open before the freeze

- **Seat strings.** Main's binary holds the ` fsp=` format piece (printed only with its switch on), so `fsp=` cannot tell the seats apart; the switch name `RWM_FATE_SPAN` does (main holds it, C does not).
- A c8 may read as a held veto (E06); then ACTS reads from Q alone.
- The VM's repair count at Q c8 is not in any stored gauge; the ≥ 0.9 share is from the sim, the absolute count is not predicted.
- Pins: BASE `7c363c1a...`, CAND `46cedc70...`, order seed 7880 (drawn at the freeze); the tools tests rerun at the rehearsal.
