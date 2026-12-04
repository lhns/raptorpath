# Common brief: derive the defective laws of one ledger group

Repo: <repo> (READ-ONLY for you: no git commands that write, no edits there). Read CLAUDE.md first (no mode switch on hint/δ/ρ; formula first in the paper; every clamp a bind gauge; absolute tests at anchors; ±2 % preset continuity; N = 1 and N = 2 tests). Then docs/measurement-discipline.md rules 1, 17, 18.

Sources: docs/derivations/law-ledger.yaml (your rows: formula, paper, derivation, regime, clamp, inputs, modeswitch, verdicts, measured, gauge, fix_class, depends_on), the paper docs/fec-arq-model.md, docs/derivations/*.md (many rows already have a derivation doc: read it before deriving anything; today's batch: rate-overprovision-fix.md, repair-debt-accounting.md, adr50-split-choice.md, burst-bound.md, perleg-clock-paper.md, hint-keyed-continuous.md, paper-p2-placement-bbr.md, base-duplicates.md), engine code under raptorpath/src, stored VM ledgers under docs/l1-raw/.

Premises corrected today (do not repeat the old ones):
- E15: the engine's in-flight count under-reads because the SACK-gap retransmit and NACK repair margin are not charged (branch inflight-diag, docs/derivations/inflight-count.md on that branch: `git show github/inflight-diag:docs/derivations/inflight-count.md`). c2 is a SINGLE-path cell; "c2" names the netem profile.
- The three-knob proposal (three-knobs.md, three-knobs-revision4.md on main) may replace some ρ/δ machinery; say so per row where it does, but derive the shipped law anyway unless it is truly dead.
- ADR-0084's build work is frozen by the owner; for rows that touch an ADR-0084 site, derive and plan, mark "ADR-0084 frozen", do not propose building on it.

For EACH of your rows return, in your output file, this fixed block:
1. **Triage:** root input(s); already covered by a derivation doc (which, how far); replaced by three knobs? frozen by ADR-0084?
2. **Sentence and formula:** the sentence the law must implement, and the formula on its own line; a SHAPE check (order in N, units, monotonicity, behaviour at the anchors) that the sentence and the formula agree.
3. **Provenance per symbol:** measured (which sweep/log), cited (reference), declared dial, or resource bound. Any symbol without one is named as such.
4. **Status: DERIVED or PLAN.** DERIVED only if the derivation is complete here. Otherwise PLAN naming the exact work: the simulation cell (tools/toy, cc_sim, or the engine sim in raptorpath/tests/sim_*), the stored-log fit (which files, which statistic), or the VM stage (cell, arms, n), each with its PREDICTION written now.
5. **How to verify correctness:** a test that FAILS on today's code (say what it asserts and why it is red now); absolute values at the anchor points; ±2 % continuity through the preset points if it takes δ or ρ; a bind gauge per clamp; an execution witness (proof the code path runs in the measured cell).
6. **Falsifier:** what result would show the formula wrong.
7. **Cost and order:** docs-only / engine change / VM; what input fix it waits on (by row id).

You may run code to check numbers: Python on the host for light analysis of stored logs; anything heavy (cargo, simulations) in Docker only (`docker` works; for Rust use <scratchpad>/dk/dcargo.sh, read it first, MSYS_NO_PATHCONV=1, refs must be pushed; delete your dctarget volume after). Never touch the VM. No new data runs that score anything; checks of a formula against stored data are fine and are labelled post-hoc.

Write ONLY to your output file <scratchpad>\ledger-plan\<group>.md (plus scratch scripts in a sibling folder ledger-plan\<group>-work\). No git commits, no ledger or nodes.yaml edits. Plain words, short. Report to me: per row one line (DERIVED / PLAN, the next action, the verification), plus anything you found that contradicts the ledger.
