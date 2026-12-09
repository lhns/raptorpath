# Stored sessions re-scored with GUARD-U (no VM time)

**Status:** report, 2026-12-09. The formulas are in paper §9.1; the code is `tools/l1/uscore.py` (form `offbulk-v3`, `guard-offbulk.md` §3.7).
Inputs are the stored ledgers of the sessions named below, and for one reading their per-row client logs. No row was run.

**How each was read.**
- The off-Bulk guard sessions ran through `offbulk_guard.py score` twice: once with their own registration (`offbulk-v2`), and once with the heading changed to `offbulk-v3`.
  - The v2 re-score reproduces the stored `GUARD-VERDICT` and `GUARD-FAMILY` p of every session.
- The stack sessions ran through `stack_score.py`, which reproduces the stored `CORE TRADE` on stages A, R, P.
  - Its core family was also scored under v3.
- The brake-dial session ran through `s_brake_dial.py score`, which now prints GUARD-U per stage.
- The knee session and rejoin-3 were read with `uscore.py rescore <base> <cand> <delta> <ledger>`.
- Pairs are (seed, rep) groups. A sign at a price counts only at an exact two-sided signed-rank p ≤ 0.05, so with 6 groups only a unanimous sign reaches it (p = 0.031).
- Rails are the CAND/BASE ratio of medians: goodput ≥ 0.95, delay ≤ 1.25. Delay is the row mean of the in-order delay unless marked p95.

## 1. Old verdict against GUARD-U

| session | old verdict (as stored) | stage: GUARD-U class (g ratio, d ratio, δ\*) | v3 verdict | changes? |
|---|---|---|---|---|
| cleanup CPU (`cpu_s`, identity) | IDENTICAL, family p 0.529 (25 clauses) | A c2 SAME (1.002, 0.984, none); A c8 SAME; R SAME (1.116, 1.084, 0.48); M SAME; P rails ok | IDENTICAL, as v2 (identity keeps both axes) | no |
| rejoin A+E (identity) | IDENTICAL, p 0.0855 | A c2, A c8, R, M all SAME; rails ok | IDENTICAL, as v2 | no |
| cleanup A (`cla`, identity) | IDENTICAL, p 0.222 | A c2 SAME; A c8 WINS-PARTIAL (1.005, 0.971); R SAME (1.028, 1.019, 16.0); M WINS-PARTIAL (1.001, 0.945) | IDENTICAL, as v2 | no |
| inflight-main (law) | HOLD-UNPREDICTED, p 0.794 | A c2 SAME; A c8 SAME; R DOMINATES on 5..500 (0.993, 0.921, 0.065); M SAME | HOLD-UNPREDICTED, p 0.774 (16) | no |
| stack sessions 1+2 (S vs B) | CORE TRADE (CPU and the owner's R goodput 0.95); label NO VERDICT | A c2 DOMINATES on 0.05..5 (1.173, 0.172, none); A c8 DOMINATES (veto); R DOMINATES on 5..500 (0.966, 0.292, 0.033; veto) | CORE TRADE (17 clauses) | no |
| stack session 2, R, Z vs B (reported) | reported | SAME (1.009, 1.010); p95: SAME (d 1.125) | reported | — |
| stack session 2, R, R4 vs B (reported) | reported | LOSES-PARTIAL (0.992, 1.149, p 0.052); p95: WORSE on 5..500, delay rail broken (1.419) | reported | — |
| stack session 3 (M, L) | CORE HOLD-CONFIRM (argmin L cpu_srv) | M DOMINATES on 0.005..0.5 (1.066, 0.159, none) | HOLD-CONFIRM (8 clauses) | no |
| brake-dial IA (S vs B, δ 0.5) | HOLDS | SAME (1.001, 1.033); P vs B SAME | — | no |
| brake-dial IR (δ 50) | HOLDS | SAME (1.002, 1.008) | — | no |
| brake-dial MA (δ 5) | WITNESS-HOLDS (merged) | WINS-PARTIAL (0.929, 0.871, δ\* 0.52), **goodput rail broken** | — | would be TRADE to the owner |
| brake-dial MR (δ 5) | WITNESS-HOLDS (merged) | LOSES-PARTIAL (1.053, 1.206, δ\* 0.28; dU at 5 −0.88, p 0.005) | — | would be HOLD-LADDER if it were a family argmin |
| brake-dial Irho (ρ < 1) | HOLDS | unread (no goodput, no delay) | — | — |
| **rejoin-3 R, S vs BL (δ 50)** | **REFUTED**: S/BL goodput 0.9765 < 0.98 | DOMINATES on 5..500 (0.977, 0.329, δ\* 0.025 [0.018, 0.030]); p95 the same (d 0.317); rails ok; GUARD-FLOOR 0.98 broken by 0.0035, implied δ 0.021 | — | **yes**: refuted on the 0.98 line, not on U or the rails |
| rejoin-3 R, M vs BL | (M/BL 0.9643 reported) | DOMINATES (0.964, 0.334, δ\* 0.038); p95 the same; floor broken by 0.0157 | — | — |
| rejoin-3 R, SL vs BL | reported | SAME (1.009, 1.107); p95 SAME (1.159) | — | — |
| rejoin outage stages (rj3 o1s o1v o2 o2s; rj4, rj5 o1v; the first rejoin session) | HOLDS | unread: the rows store no in-order delay | — | — |
| knee KA (Auto, 6 groups, against rN) | SHOWN (no decision) | r04 TRADE at 1.04, reads wins; r08 WINS-PARTIAL, dU +0.092; r12 WINS-PARTIAL (1.092, 0.931, no δ\*), dU +0.148; r02 delay rail broken (1.29) | — | — |
| knee KR (Realtime, 6 groups, against rN) | SHOWN | r12 SAME (1.118, 1.072, δ\* 1.655 [0.53, 26]), dU −3.32; r02 to r10 WORSE or LOSES-PARTIAL; r02, r04, r06 delay rail broken | — | — |
| knee AD (Auto, t64 base) | SHOWN | t1 TRADE at 0.52, reads ties, goodput rail broken (0.862); t1c02 SAME | — | — |

## 2. Findings

1. **Rejoin-3 stage R is the one verdict that changes.**
   - It was REFUTED on the registered 0.98 line (S/BL 0.9765, 4 of 12 groups at or above 0.98).
   - Under GUARD-U the new engine wins against the old at every price from 5 to 500, on the mean and on the tick p95 alike. In-order delay is cut to a third (98 → 32 ms median); goodput is 2.4 % lower.
   - It is inside the 0.95 goodput rail and the owner's L2 line. The 0.98 floor stays outside U and is broken by 0.0035.
   - The stage's 0.98 line was registered before the owner set the stack's Realtime goodput line at 0.95 (2026-12-04, `stack_score.py` REALTIME_GOODPUT). Whether 0.98 or 0.95 is the floor of record for this stage is the owner's call.
   - The break-even δ\* (0.025) and the implied δ (0.021) are about 2000 times below Realtime's 50.
   - The implied δ printed here is the break-even of CAND against BL. The note defines it as the slope of CAND's own curve at the floor, and no CAND ladder near the floor exists to read that slope.
2. **The brake-dial merge (MERGE-OK) would not have passed silently.**
   - MA (Auto carrier at δ = 5) bought 13 % delay with 7 % goodput: below the 0.95 goodput rail, so TRADE to the owner.
   - MR (Realtime carrier at δ = 5) loses at its own δ: +21 % delay for +5 % goodput, LOSES-PARTIAL, dU −0.88 at p 0.005.
   - Those stages were witness stages, not family pools, so the classes are what the v3 lines would have printed beside them.
3. **Envelope on the brake-dial ladder.** Points IA (δ 0.5) and MA (δ 5) on the Auto carrier, each build's best median U at price 0.5, whole-group bootstrap:
   - ΔU\* = −0.002 [−0.032, +0.028]: the candidate's curve is no better than main's at Auto's price.
   - At price 5: ΔU\* = +0.62 [+0.34, +0.98].
   - The two points have disjoint seeds, so each point's own groups are resampled, one draw per point shared by both builds.
   - The sim's +0.07 at 0.5 (`reg-brake-dial.md` §4) does not reproduce on the VM.
4. **The off-Bulk guard sessions do not move.** Every stored offbulk-v2 verdict is the same under v3.
   - Three of the four are identity sessions, which keep both axes under v3.
   - In the law session (inflight-main) the U clause takes the goodput and delay clauses' place, and the family p moves 0.794 → 0.774.
5. **The statistic matters for one arm.** R4 (bbr_rs alone) against main at Realtime reads LOSES-PARTIAL on the mean and WORSE with a broken delay rail on the tick p95. For S and M against BL the two statistics agree. The choice stays the owner's (pending item 11).
6. **The goodput rail is coarse at Realtime.** In the cleanup CPU session (a no-change claim) stage R reads goodput 1.116 as a ratio of medians against +3 % as a paired median. The rows spread 44–65 Mbit/s within an arm, so the 0.95 rail can break on noise there. Its A/A false-trade rate is owed (paper §9.1).

## 3. Where the design note does not reproduce

- **Example 1.** KR r12 against rN reproduces the note's Realtime example: dU −3.32 and δ\* 1.655 (the note: −3.3, ratio of medians 1.65).
  - The note's arithmetic on the rounded inputs (+12 % for +2.6 ms on 34.4) gives −3.53. `test_uscore.py` pins that value.
- **Example 2 is not a stored session.** No arm reads "−7 % goodput for −28 % delay".
  - The +0.092 the note attributes to KA r12 is KA **r08** against rN (+0.0922). KA r12 reads +0.148, with goodput up 9 % and delay down 7 %: dominance, not a trade.
  - The −7 % goodput matches the VM brake-dial MA (0.929), whose delay fell 13 %, not 28 %.
  - The example's arithmetic is right as stated, and the tests pin it (δ\* 0.221, dU +0.0917).
- **The note's sources are not on main.** Its §18 and §21 citations (`full-term-research.md`) and the readers `vm_paired.py` and `vm_breakeven.py` are not there either. `full-term-research.md` on main has four sections.
- **The note does not cover the identity variant.** Folding goodput and delay into U there would let a goodput-only move at R pass, since U at 50 is a delay test. v3 keeps both clauses two-sided in the identity variant (paper §9.1).
- **The note does not settle every routing case.** It routes no family failure on U whose class is DOMINATES, SAME, WINS-PARTIAL or TRADE-wins. v3 keeps HOLD-CONFIRM there. Mixed signs read TRADE before DOMINATES or WORSE.
- **The paired test is not named in the note.** v3 uses the exact two-sided Wilcoxon signed-rank test over (seed, rep) groups.
- **In s51 the pairing keeps half the CAND rows.** The GUARD-U line beside T2 pairs by (seed, rep), so of the two nudge arms it keeps one row per group and drops the other.
