# The off-Bulk merge guard: the standard form (design)

Roadmap node `meas-guard-bulk-blind`. Design only: nothing here is built or run. The numbers are read from stored rows, and each is cited. The form defines the guard every engine change passes **in addition to** the Bulk guard (plan 41d, clause set v2), so that each registration instantiates one form instead of inventing its own stages. It has two variants:
- **law change:** the change is meant to move something;
- **identity:** a zero-behaviour change, such as an ADR-0077 step, a refactor or a default-off arm with the arm off.

Precedents it is built from, each cited where used:
- VM batch 1 guard 2, the S06 deletion (`vm-batch-1-registration.md` §4; rows in `docs/l1-raw/vmb1/sa`, `r1`): stages A (Auto, scored on goodput, rank-minp 12 v 12) and R1 (Realtime ρ = 1, completion), with precondition and outcome witnesses.
- Plan 69b (`reg-handoff-gate.md` §17.2, §17.5, §18; rows in `docs/l1-raw/hoff69/69b`): stages A, RT, L and P, reported against median tolerances at 6 + 6 (12 + 12 on RT).
- Validation-gaps plan gate 8 ("absolute clauses and off-Bulk stages in the merge guard") and gate 4's merge rule (`validation-gaps-plan.md` §3; node `infra-gate-merge-rule`).
- The S06 deletion plan, where the gap was found (`s06-delete-plan.md` §"merge gate" item 2: the 41d rows run `hint=bulk`, rr = 0, so Stage G cannot see a repair-path change).

**Revision 2 (2026-12-02), after an independent review of `41c82be6`.** The review's scripts re-read the stored rows. The coordinator decided the c8 rule (§5.3); it is not an owner call, since no ADR reserves it. This revision makes these changes:
- c8 Auto clauses become a veto, with a fed/truth not-worse clause (§5.3).
- An identity variant is added, with the plan-69 Z/B dry run (§3.5, §9.3).
- Stage R's β is corrected, and a mid-dial stage M is added (§2.1).
- The A/A design is replaced (§3.3).
- L is held on T-loss, and T-loss gets a loss-count floor (§5).
- Paced cells score wire overhead, not goodput (§3.2).
- Verdicts become mechanical, with a precedence table (§4.4).
- The stage rule becomes a script over ledger fields (§2.2).
- A confirmation run is added, and the false-fail rate is stated (§3.3).
- Also: coded share and a two-sided delay check, per-clause d80, tree equality and a CI re-score for gate 4, ACTS multiplicity control, symmetric `VOID-INERT`, a repair witness that cannot void a law that correctly zeroes useless repair, T-count banded in E15's guard, and pinned-bound detection beyond the self-declared gauge.

**Revision 3 (2026-12-02), after a delta review of `81c42564`.** Six contradictions in the verdict logic were removed:
- B1: GUARD-BLIND applies to the law variant only.
- B2: the gauge-first route is a bounded exemption (§3.6), not the identity variant.
- B3: T-loss not worse has one path.
- B4: a BLIND pool stays in the family with its rows live.
- B5: a banded T-count is an absolute clause.
- B6: how a HOLD exits.

Also corrected: the node id for L, the `flat_rate` line, the E15 closure, the S06 c8 statement and the order of HOLD-CONFIRM after the trade rule. The known limits are now stated (§4.5).

## 0. Short answer

- **Stages.**
  - Four always, called the core: **A** (Auto, c2 and c8, 600 MB, ρ = 1), **R** (Realtime, c2, 100 MB, ρ = 1), **P** (Auto paced to 70 % of the link, c2) and **M** (mid-dial: the Auto carrier at `RWM_DELTA=0.05`, β = 0.5, c2).
  - Three more when the change reaches them, written into the guard file by a script over ledger fields (§2.2): **L** (low rate), **E** (evicting, ρ < 1) and **C** (preset continuity, §51's T1).
- **Arms.** CAND against BASE, **12 + 12 per cell**, seeds 42 and 7, rotated interleave, one session.
- **Statistic.**
  - Law change: **rank-minp, one-sided (CAND worse), over a fixed clause family**. N_PERM 10 000, seed 4141. FAIL needs family p ≤ 0.05 **and** a pre-registered confirmation run of the argmin pool at p ≤ 0.05.
  - Identity variant: the same family **two-sided**, plus coded share.
  - In both: median tolerances and per-clause d80 are printed beside p and decide nothing.
- **Witnesses.**
  - BASE rows: repair was sent and used. CAND's repair is an outcome, so a law that correctly zeroes useless repair is not voided.
  - Every row: the changed law's gauge runs. The gauge is the post-bound value the decision used, and from now on it lands on main first so both arms print it.
  - Per stage the gauge reads ACTS, INERT, PIN, BLIND or held. ACTS is tested at p ≤ 0.05/k over the k eligible stage-cells. **Without an ACTS stage the guard reads `GUARD-BLIND` and does not merge.**
- **Absolute clauses on both arms.**
  - Fed loss over wire truth must be in [0.90, 1.10]. That is per row when the row lost ≥ 1 000 datagrams, else pooled per arm.
  - **Two cells are held today:** c8 Auto (main 1.20–3.22, E06) and L (1.10–1.48 on 12 of 12 rows, both arms, undiagnosed).
  - A held cell gives no PASS and no ACTS. Its outcome clauses stay in the family as a one-sided veto, together with a clause that CAND's fed/truth is not worse than BASE's.
  - The cost: the seven open placement nodes cannot merge until `rate-defect-loss-feed-local-drops` lands.
- **Verdicts are mechanical**, by one precedence table (§4.4): `ABS-FAIL` > `FAIL` > `HOLD` > `NO VERDICT` > `NEEDS-MORE` > `GUARD-BLIND` > `TRADE` > `PASS`. `NEEDS-MORE` and `GUARD-BLIND` apply to the law variant only. A HOLD exits only by a new registration, or by an owner line for `HOLD-UNPREDICTED`.
- **Gauge-only commits** have their own bounded exemption (§3.6): sim trace identity at every hint and ρ < 1, the Bulk 41d guard, and a diagnostics-off CPU check.
- **False-fail rate.** A no-effect change faces 41d, this family and, where required, C. That is about 14 % before confirmation, and up to 19 % with C at c8 too. E's R2-HOLD adds holds, not fails. With the confirmation run, the off-Bulk family's share drops to about 0.05 × 0.05.
- **Budget.** The 41d G stage plus the core: about 11 470 s typical, registered worst case 15 000 s, `LD_HARD` = launch + 4.5 h. Extensions and the confirmation run go in their own sessions.
- **Harness.** The tables, seats, row witnesses, rank-minp and budget guard exist on `harness69` (`1c225470`, not on main). The family scorer, the generic gauge witness, `truth_check.py`, the stage script and the guard file are missing (§10).

## 1. What the guard answers, and what it does not

- **The question (law change):** does the change regress any delivered outcome where the repair path runs, did the change actually run there, and is each arm's loss feed honest?
- **The question (identity):** do both arms take the same decisions and pay the same costs off Bulk?
- **A law change is not a no-change guard.** The law's own gauge must move (§4.3). An outcome clause the law is meant to move in the worse direction is registered before any row as a trade clause (§3.4). Precedent: VM batch 1's AS scored goodput only, while c2 and c8 client CPU per GB rose 15.6 % and 20.9 % (rank p 0.0001, `vmb1/sa/score.txt`). That rise reached the owner as a flag, not as a clause; here it is a clause.
- **Bulk stays.** Plan 41d's stage G runs unchanged, as the check that Bulk did not regress. Bulk rows send no repair, so a Bulk arm is never the source of a repair-path limit or prediction (the node's rule, from VM batch 1's c8 hold limit set on H-B).
- **The tunnel** has its own stage T pattern (`vm-batch-1-registration.md` §3.3). The registration adds it when the change reaches `cmd_run`.

## 2. Stages and cells

### 2.1 The core (always run)

| stage | cell, hint, size | what it exercises | precedent |
|---|---|---|---|
| **A** | c2-100 and c8-100, Auto, ρ = 1, 600 MB, `RWM_PERF_TIMEOUT_S=200` | the repair path on a saturated link: proactive slots, the rate law's anchor term (β = 0), NACK and decode closes, multi-path placement at c8 | VM batch 1 stage A, plan 69b A |
| **R** | c2-100, Realtime, ρ = 1 (`--window-reliable` on both ends), 100 MB, `RWM_PERF_TIMEOUT_S=150` | the anchor term at the Realtime price, and the delay-bound repair. **β is exactly 0 here**, as at Auto (`control/fec_rate.rs:99`; `raptorpath-math` `bulkness_of_delta` clamps), so R does not read the late-is-fine term | VM batch 1 R1, plan 64 stage R, plan 69b RT |
| **P** | c2-100, Auto, paced to 70 % of the link (`RWM_PERF_RATE_MBIT`, plan 68's PC cell), ρ = 1 (`perf_rwm_c.sh`'s default `RWM_C_RELIABLE=1`: the battery scrubs the variable, and PC sets nothing) | the repair path with headroom. Saturated Auto mixes the law with a standing queue: plan 69's gate cut B's coded share to 0.03 of itself at A, because that repair was useless (§18.1) | plan 69b P, 68r PC |
| **M** | c2-100, Auto carrier, `RWM_DELTA=0.05`, ρ = 1, 600 MB | the blend r(β) = (1 − β)·r_anchor + β·r_late-is-fine at **β = 0.5**: (log 0.5 − log 0.05)/(log 0.5 − log 0.005), with `DELTA_AUTO` 0.5 and `DELTA_BULK` 0.005 (`raptorpath-math`). This is the only core stage where the late-is-fine term carries weight with repair on | §51's I3 point (`plan51.py`: "the r battery's MID point"), run there at 4 rows per cell |

- **Why P is core.** A, R and M saturate the link. A law whose effect depends on spare capacity (the spare clamp, the rate law off saturation) is unread without P.
- **Why M is core.** Bulk (β = 1) sends no repair, and A and R sit at β = 0. Without M, no scored stage reads the late-is-fine term or the blend, the dial's one continuous law (CLAUDE.md).
- **The pacer is on main.** It came in with the `gate-step2` merge (`e0cc044e`; `perf.rs` prints `offered-load pacing ACTIVE`). So P, L and E run on BASE = main.
- **Headroom (rule 16).** The registration states each cell's shaped capacity and BASE's stored utilisation. At P and L the pacer fixes goodput, so goodput is not a clause there (§3.2). At A c2 the stored rows show room: B read 76 Mbit/s where G reached 89 on the same cell (§18.1). R and M state theirs.

### 2.2 Extensions, chosen by a script

The rule must not be an argument a registration makes. So the extension stages are computed by `tools/l1/guard_stages.py` (missing, §10) from the law ledger, and written into the guard file (`GUARD-STAGES`, §8).

- **Start set:** the ledger rows the registration names, plus every row whose `loc` names a changed `file::fn`. This needs gate 3's `file::fn` loc form (`infra-gate-ledger-claims`).
- **Closure:** the rows that list a start row in `depends_on` (its readers), and their readers. **Depth 2.**
  - Depth 2 is what the E15 case needs: E15 → K04 (the spare) → the repair cap `flat_rate = window_rate.min(spare)` (`net/emit_source.rs:633`), which reads the δ-reading rate law.
  - The stated depth can only grow by an amendment to this form.
- **Mapping:** each row gets a new ledger field `reads:` (proposed; gate 12's `units:` is the precedent), a subset of {`delta`, `rho`, `eviction`, `low-rate-accounting`, `multipath`, `tunnel`}. It names what the row's decision depends on, including through a `min`/`max` at its call site.
- **Required stages** are the union over the closure:

| `reads:` | adds | stage cell | precedent |
|---|---|---|---|
| `low-rate-accounting` | **L** | c2, Realtime ρ = 1, about 36 datagrams/s (68r's LR) | plan 69b L, `repair-debt-accounting.md` |
| `rho`, `eviction` | **E** | c2, Realtime, evicting (no `--window-reliable`), paced 35 Mbit/s | VM batch 1 R2 with its test-seams twins |
| `delta` | **C** | §51's T1 on CAND only: at each preset P ∈ {Bulk, Auto, Realtime}, P/1.02 against P·1.02 on the Auto carrier, 6 v 6, c2, and c8 when `multipath` is also read | §51 block 51's T1 (`s51-design.md` §4, `s51_score.py`) |
| `tunnel` | **T** | VM batch 1 stage T | `vm-batch-1-registration.md` §3.3 |

- **E** is VM batch 1's R2 exactly (`vm-batch-1-registration.md` §4.4): 6 + 6 paced evicting rows plus 6 + 6 test-seams twins.
  - Its test is R2-HOLD: exact one-sided rank-sums on the unresolved blockers U and on `oldest_unchanged_max`. p ≤ 0.05 on either holds the merge until the rows are read.
  - Delivered fraction and CPU are reported only, since no stored spread exists to score them from.
  - In-order delay is undefined at ρ < 1 (§41d item 3).
- **C** is T1: two-sided rank-minp per preset family (4 clauses), FAIL at P iff family p ≤ 0.05/3, under §51's wording rule ("no step above d80 = x %", never "continuous"). DNFs do not enter it.
- **ρ has no L1 nudge.** ρ = 1 is a named point (`--window-reliable`), and no harness sets ρ as a number. A `rho`-reading law's continuity rests on its core unit tests (CLAUDE.md), and the registration says so.
- **A stage the script does not require** may still run, as reported only. It never enters the family or the ACTS count.
- **Until `reads:` and the `file::fn` loc form exist,** the registration writes the closure and the `reads:` sets by hand, and gate 1's reviewer re-derives them. That is a stated interim, not the form.

## 3. The scored statistic

### 3.1 Decision: rank-minp over a fixed family

**Rank-minp over the clause family of §3.2**: `place41b_score.statistic_rank`, stratified within seed, N_PERM 10 000, RNG seed 4141. It is one-sided (CAND worse) for a law change and two-sided for the identity variant (§3.5).

Beside each clause's p, the scorer prints:
- the clause's realised **d80**, from the BASE rows' half-splits (`place41b_score` session resolution; `vmb1/sa/score.txt` prints the same reading);
- the median tolerances of plan 69 (§17.5) as effect sizes.

Neither decides anything.

Reasons, from the stored rows:
1. **Tolerances on medians missed real shifts, both ways.** Plan 69b's RT Z/B in-order delay read 0.863 and coded share 0.936. Each has rank-sum p 0.0002, and both printed `inside` against ±25 % (§18.2). The same stage's G/B goodput read 0.972 with rank-sum p < 0.0001, outside ±1.5 %, and no line printed it: the tolerance existed only for the Z pair (§18.1).
2. **A ±25 % delay band sits inside one arm's own spread at c8.** c8 Auto B in-order delay ranged 1 035–2 639 ms over 6 rows (`hoff69/69b/a/score.txt`).
3. **A median hides a row.** L's B max printed `inside` on the median while one of 6 G rows read 5 against the limit of 4 (§18.4).
4. **At 12 + 12 the rank statistic resolves far below the tolerances.** VM batch 1's realised d80 on S1's half-splits was c2 goodput 0.13 % and c8 1.1 %. The ±1.5 % goodput tolerance is ten times c2's resolution.
5. **The record already chose it.** Gate 8's threshold row (`validation-gaps-plan.md` §3b) and node `meas-gate-guard-absolute` keep rank-minp. 41d uses the same machinery.

### 3.2 The family (fixed by this form, not by the registration)

| pool (stage, cell) | clauses | role |
|---|---|---|
| A c2, R c2, M c2 | goodput, `cpu_cli/GB`, `cpu_srv/GB`, `inorder_delay_mean` | scored |
| P c2 | **wire overhead** (`[TRUTH]` egress datagrams per delivered source datagram), `cpu_cli/GB`, `cpu_srv/GB`, `inorder_delay_mean` | scored |
| A c8 (held, §5.3) | the four of A, plus **T-loss not worse**: per row, the max over legs of \|ln(fed/truth)\|, one-sided (CAND larger is worse) | veto |
| L (when required; held, §5.3) | wire overhead, both CPUs, delay, plus T-loss not worse | veto |

- **That is 21 clauses in the core today:** 4 × 4 scored plus 5 veto.
- **A veto pool's clauses count fully in the min-p.** A regression there FAILs the guard. But a held cell can never supply ACTS or support a PASS on its own, since PASS also needs an ACTS stage (§4.3).
- **Paced cells score no goodput.** Goodput measures the pacer there: P read 69.945–69.982 Mbit/s on every stored row, and L 0.1420 (plan 69b). Wire overhead is the free axis (rule 16) that the repair law moves. Coded share would also be free, but its "worse" direction depends on the law.
- **CPU stays in.** S06's CPU cost rode outside AS. The arms-off build of plan 69 read RT cpu_cli/GB and cpu_srv/GB +8 % and +14 % against B under DIAG, at rank p 0.0001 (§9.3).
- **`lag_E` stays with 41d** on the Bulk cells. No off-Bulk row has a stored reading to judge it from.
- **DNF:** 41d's worst-rank rule. A CAND crash (`NO_DATA`, `VOID-RC`) is a finding and is never replaced (VM batch 1's rule).
- **Decision readouts, two-sided, both variants:** coded share and `inorder_delay_mean`, per scored pool, by exact two-sided rank-sum at p ≤ 0.05/k (k = the scored pools).
  - In the law variant, a move the registration did not predict in direction reads **`HOLD-UNPREDICTED`**. Plan 69's RT Z/B delay 0.863 at p 0.0002 is the case: an improvement still says the decisions differ.
  - In the identity variant both readouts are family clauses (§3.5).

### 3.3 n per arm, false-fail rate, confirmation and calibration

- **12 + 12 per cell**, seeds 42 and 7, 6 + 6 each, in rotated groups (`plan69.table`: each group runs every arm once per cell, the order rotated by group and cell index).
  - That is 41d's n, the n at which §41c measured rank-minp's A/A false-alarm rate (4.0–5.6 % on Bulk cells), and VM batch 1's AS n.
  - Plan 69b's 6 + 6 was reported only. §51's 6 v 6 resolution (c2 goodput 1 %, CPU 8 %, delay 12 %; c8 3 %, 12 %, 50 %) is too coarse for a no-regression verdict.
- **The false-fail rate of a no-effect change, before confirmation:**
  - 41d, this family and C each fail at 0.05: 1 − 0.95³ ≈ 14 % with C on c2.
  - With C on c8 too (four tests): 1 − 0.95⁴ ≈ 19 %.
  - E's R2-HOLD (two tests at 0.05) adds holds, up to about 10 %. They are read, not failed.
  - Without C or E it is 1 − 0.95² ≈ 10 %.
- **The confirmation run (pre-registered by this form).** The trade rule (§3.4) is evaluated first. A family p ≤ 0.05 that is not a `TRADE` reads `HOLD-CONFIRM`. Then:
  - One fresh run of the **argmin pool** alone, 12 + 12, seeds 43 and 8, in its own session on the same installed binaries, scored on that pool's clauses with the same statistic.
  - **FAIL iff its p ≤ 0.05.** Otherwise the label is `PASS-AFTER-CONFIRMATION`, which prints both p values. The same rule applies to a C step at its preset.
  - Under the null, the off-Bulk family's false fail drops to about 0.05 × 0.05. That includes an argmin on T-loss not worse at a held cell: a confirmed FAIL whose argmin is that clause is labelled `ABS-FAIL` (§4.4). It is one family clause, so it adds nothing to the false-fail figures above.
  - The cost is power against a regression confined to a pool other than the argmin. That is accepted, because the argmin pool is where the evidence is.
  - 41d keeps its own rule, with no confirmation, as registered.
- **Off-Bulk calibration: owed, not shown.**
  - **Within-arm random splits cannot fail.** Splitting an arm 3 v 3 within seed and relabelling over the same splits is the permutation group itself. The reviewer's run of all 400 such splits of plan 69b's RT B rows (`fam.py`) gives a share at p ≤ 0.05 of 0.0225, with 12 distinct p values. That is the test's own grain, not a calibration.
  - **The check of record:** a same-binary two-seat session. BASE is installed as two seats, interleaved as BASE and CAND, under this form's core tables. Its family p is the A/A reading, and one session is one draw. It is run once before the first guard on this form, and again after any change to the tables.
  - **Meanwhile, on stored rows:** pre-specified structured splits that can fail, because they align with drift and order. These are rotation position (the arm's first against its second half of positions in the group), and first against second half of the session. Sources: `vmb1/sa` S1 and S2, `vmb1/r1` S1 and S2, `hoff69/69b/rt` B and Z. **No 12-row P or M arm exists yet** (plan 69b P is 6 + 6; M has never run at 12).
  - Until the two-seat session is done, the label prints `CALIBRATION-OWED` beside the verdict.

### 3.4 Trade clauses

- **Registration.** The registration may name family clauses that the change is meant to move in the worse direction. Each gets a band on CAND/BASE medians and a source.
  - The source must be an arm that exercises the mechanism, never a Bulk arm for a repair law.
  - Example: S06's client CPU per GB at Auto, band ≤ 1.25.
- **`TRADE` iff both hold:**
  - the family minus the trade clauses reads p > 0.05;
  - each trade clause's CAND/BASE median is inside its band.
- **Otherwise the trade clauses stay in the family** and the normal rule applies. A clause cannot be removed from the family, only named as a trade.
- **`TRADE` goes to the owner** with the clauses it buys, and it never merges without the owner's word (plan 69's §17.5 CPU-for-delay route).

### 3.5 The identity variant

For a change that claims no behaviour change: an ADR-0077 step, a refactor, or a default-off arm with the arm off (plan 69's Z).
- **Family:** the §3.2 pools with every clause **two-sided**, plus coded share per scored pool. Same statistic and confirmation.
- **Gauge:** each named law gauge runs on both arms (`VOID-INERT` symmetric), and its two-sided rank-sum per stage-cell reads p > 0.05/k. A moved gauge reads `NOT-IDENTICAL`.
- **Witness:** the host decision-trace identity, as plan 69's 28 of 28 Realtime traces. It is required beside the L1 rows and is not replaced by them.
- **Verdicts:** `IDENTICAL` (in place of PASS) or `NOT-IDENTICAL` (in place of FAIL). The absolute clauses and the precedence table apply unchanged.
- **DIAG costs.** A CPU difference that only DIAG-gated code can cause is still `NOT-IDENTICAL`: the guard rows run under DIAG, and the guard cannot see what a user would run. The way out is upstream: **a gauge or counter that CAND adds lands on main first, in its own commit, through §3.6's exemption**, so BASE prints and pays the same token. A trace identity plus the owner's word can attribute such a difference, but it never turns the clause green.

### 3.6 The gauge-only exemption (coordinator's decision, 2026-12-02)

**Scope.** A commit that only adds a gauge or a counter: no decision path changes, and everything it adds runs behind `RWM_DIAG` or behind a default-off arm. The exemption is bounded to that.

**It merges on three things.**
1. **Host decision-trace identity in the sim.** At Bulk, Auto, Realtime and ρ < 1, each with diagnostics on and with diagnostics off, the traces equal main's byte for byte. That is plan 69's 28-of-28 check widened to ρ < 1, the case plan 69's `sim_cross_os` set had and its Realtime ρ = 1 check lacked.
2. **The Bulk 41d guard.**
3. **A diagnostics-off CPU check.** It takes the form of plan 69c's stage D (`reg-bbrrs-alone.md` §6), on c2 Realtime: B-off against CAND-off, 12 + 12, with the cost reported. If its trigger reads FIRED (r − 1 > max(0.03, q) on a CPU clause), the commit is not exempt and takes the full guard.

**This is the only route through which an engine commit merges on the Bulk guard.** It does not break the no-Bulk-only rule: the rule exists because Bulk rows cannot see a repair-path change. Here the off-Bulk decisions are covered by the sim trace identity at every hint and at ρ < 1, which is stronger than an L1 comparison for a change that claims no decision differs. Diagnostics-off CPU is covered by item 3.

What the exemption cannot cover goes to the full guard: a CPU cost under diagnostics on (the guard env) shows up in later guards on both arms, which is the point of landing the gauge first. A trace difference at any hint ends the exemption.

### 3.7 Form offbulk-v3: U at the stage's δ (owner, 2026-12-09)

The formulas, their provenance and the classes are in the paper, §9.1 ("Scoring a change on the goodput/delay trade"); `tools/l1/uscore.py` computes them for every scorer. A registration chooses the form by its heading (`offbulk-v2` or `offbulk-v3`); a v2 registration scores exactly as before, with GUARD-U printed as a report (`decides=no`).
- **Family.** In the law variant's scored pools A, R, M the clause `U@δ` (u = ln g − δ·ln d, lower is worse; δ = 0.5, 50, 0.05 from `plan_offbulk.stage_price`) replaces goodput and `inorder_delay_mean`. P, L and the veto pools keep their clauses (U's paced form is a proposal), and so does the identity variant (§3.5: each axis two-sided; U at 50 cannot see a goodput-only move). Each such pool loses one clause: the law variant's 16 scored core clauses become 13.
- **Readouts.** Goodput joins coded share and in-order delay as a two-sided readout; the registration predicts its direction (`goodput=up|down|none`), and an unpredicted move is `HOLD-UNPREDICTED`.
- **Rails.** At every scored pool the CAND/BASE median of goodput must be ≥ 0.95 and of in-order delay ≤ 1.25 (paced pools included; their goodput is the pacer's). A broken rail is `TRADE` (to the owner) when nothing above it fires. These rails replace §3.4's hand-registered goodput and delay bands: a v3 registration that names goodput or in-order delay as a trade clause at a scored A, R or M pool is refused (a veto pool keeps those clauses, and a trade on them).
- **Routing.** Family p ≤ 0.05 with `U@δ` as the argmin and class `TRADE … loses|ties` or `LOSES-PARTIAL` is `HOLD-LADDER`; any other class keeps `HOLD-CONFIRM`. `HOLD-LADDER` exits by the session paper §9.1 pre-registers: `offbulk_guard.py score … --ladder <p of the stage's point again>,<δ′>,<U p at δ′>,<yes|no rails kept>`; p > 0.05 → `PASS-AFTER-CONFIRMATION`; reproduced with the δ′ run at p > 0.05 and the rails kept → `TRADE`; otherwise `FAIL`. δ′ is the CAND ladder point (or the log interpolation between two) with the highest median U at the stage's price.
- **Floors outside U.** L1–L4 are unchanged. GUARD-FLOOR prints the Realtime 0.98 floor's bind and implied δ against BL; this guard has no BL arm, so it reads `unread`.
- **Pairing.** Groups are (seed, rep): this guard's rotated two-seed groups pair rows of one group and seed, weaker than the one-seed-per-group pairing of the brake-dial and knee plans.

## 4. Witnesses and verdicts

Precondition witnesses make a row a void (`VOID-*`). A void row is replaced once, with at most 4 replaced slots per stage (41d's cap). Stage witnesses decide what a stage counts for.

### 4.1 Row witnesses

| witness | reading | arm | void | source |
|---|---|---|---|---|
| seat | binary sha equals the seat's pin; the must and must-not strings | both | `VOID-SEAT` / ABORT-SEAT | `plan69.SEATS`, `s69_score.sha_problems` |
| hint | both ends' pipe echo names the stage's hint; `RWM_DELTA` echo on M and C | both | `VOID-WITNESS` | `place38_parse.make_row`; `plan51.py` wiring witness |
| ρ | `window_reliable: true` on both ends (A, R, P, M, L); absent on E | both | `VOID-RHO` | `s67_score.window_reliable`; plan 69 checked it on RT and L only |
| pacer | `offered-load pacing ACTIVE` with the stage's token (P, L, E) | both | `VOID-WITNESS` | `s69_score.row_of` |
| repair sent | sender's last `[DIAG]` `cod` > 0, and `[SPAN]` median rr > 0 | **BASE** | `VOID-NOREPAIR` | `s69_score.reading`, `s67_score.readings` |
| repair used (rule 6) | receiver `[RFA] fill_coded` > 0 | **BASE** | `VOID-NOREPAIR-RX` | `s67_score.readings` (`rcv`) |
| law executes | the registered gauge prints and reads its "ran" condition (e.g. > 0) | **both** | `VOID-INERT` | new: generic form of `hand_bind` > 0 |
| clause fields | every family field non-null | both | `VOID-WITNESS` | `s69_score.null_clause_fields` |

- **Repair witnesses are BASE's precondition.** They show the stage is a regime where main sends and uses repair. On CAND, `cod`, rr and `fill_coded` are outcomes, printed and read by §3.2's coded-share readout. A law that correctly stops useless repair is not voided: plan 69's gate cut coded share to 0.03 of B's at A, and that was the gate acting.
- **The repair witnesses hold on the stored rows** of plan 69b (all arms):
  - `fill_coded`: A 835–39 993 (c2 and c8 together), RT 4 291–5 018, P 9 359–10 286, and L only 2–10 per row;
  - cod per source on L: 0.022–0.031.

  L's witness sits near its floor, so a registration that needs L states the expected count.
- **`VOID-INERT` is symmetric.** The gauge lands on main first (§3.5), so BASE rows print it too.
  - In the law variant, BASE's "ran" condition is the old law's.
  - When the change creates a law main lacks, the registration names BASE's reading of the same quantity (S06: `taper=` and `cod`).
- **`VOID-INERT` applies on every off-Bulk stage.** Plan 69 registered it for g1 and A only, so stage L ran with `hand_bind` 0.000 on 6 of 6 G rows and nothing voided them (§18.4). Under this form those rows void, the replacements void again, and L reads `BLIND` (§4.3).

### 4.2 Pinned law (rule 18): beyond the self-declared gauge

The law gauge must be the **post-bound value the decision used**: the rate as granted, the window as sent, the slot as filled. It is never the law's raw output.
- A post-bound value that moves against BASE shows that no bound pinned it, including a second cap the registration did not know about. R07's `wsize = 201` was set by a head-side cap and not by the law's own clip (`validation-gaps-plan.md` gate 5).
- Every bound in the closure's ledger `clamp` fields that has a bind gauge is read, and classed per stage-cell on post-boot ticks by gate 7's rule: PIN when every CAND row is ≥ 0.5, moving when every row is below, MIXED otherwise.
- A bound without a bind gauge is listed `BIND-UNREAD` in the guard file.
- A PIN stage-cell reads `PIN` (§4.3). Its outcome clauses still score, and it is reported as a defect finding with its own ledger verdict.

### 4.3 Stage witness: the law acts

Per stage-cell that is not held, the law gauge is compared CAND against BASE: an exact one-sided rank-sum (`s67_score.exact_mw_p`) in the registered direction. **ACTS needs p ≤ 0.05/k,** where k is the number of eligible stage-cells (scored, not held) in the guard. That is Bonferroni, so the guard's chance of one spurious ACTS stays at or below 0.05.

| stage-cell reads | condition, in this order | counts as the off-Bulk witness |
|---|---|---|
| `HELD-<node>` | a held cell (§5.3) | no |
| `BLIND` | `VOID-INERT` voids exceed the stage's replacement cap, or a replacement voids `VOID-INERT` again. The stage reads BLIND, not `NO VERDICT`, when that is the cause. Its rows stay live for the outcome clauses, so the pool stays in the family and is not skipped by row 4 of §4.4 | no |
| `PIN` | a bound in the closure binds (§4.2). PIN is checked before ACTS: rule 18 draws no mechanism verdict from a pinned stage, even when the post-bound gauge moves on the unpinned ticks | no |
| `ACTS` | executes on every live row, moved at p ≤ 0.05/k | yes |
| `INERT` | executes, not moved (`INERT-AS-DERIVED`) | no |

**In the law variant, the guard needs at least one `ACTS` stage-cell among the core and the required extensions.** Without one, it reads `GUARD-BLIND` (or `NEEDS-MORE`, §4.4). That is the node's rule: an inert or never-fires reading needs a witness that its precondition held. A law that legitimately does not execute at one stage (`BLIND` there) can still pass with `ACTS` elsewhere, and the BLIND pool's outcome clauses still score. The identity variant needs no `ACTS` and reaches `IDENTICAL` by §3.5's rules.

**`VOID-INERT` rows of a BLIND stage** are kept live for the outcome clauses (they are not counted against the replacement cap once the stage reads BLIND). They still void for the gauge comparison.

### 4.4 Verdict precedence

The scorer evaluates every row of this table and prints the first that fires as `GUARD-VERDICT`. All the others print as their own lines.

| order | verdict | fires when |
|---|---|---|
| 1 | `ABS-FAIL` | a CAND T-loss reading out of band, confirmed, in a cell where BASE is in band (§5.2); a banded T-count out of band on CAND (E15's guard, §5.1); T-complete fails; or a confirmed family FAIL whose argmin is T-loss not worse (§3.3) |
| 2 | `FAIL` / `NOT-IDENTICAL` | family p ≤ 0.05, not a `TRADE`, confirmed (§3.3); or C fails at a preset, confirmed; or the identity gauge moved |
| 3 | `HOLD-<reason>` | `HOLD-CONFIRM` (a FAIL or a T-loss ABS-FAIL whose confirmation run is pending), `HOLD-LADDER` (offbulk-v3: a U failure the class routes to the ladder, §3.7), `HOLD-UNPREDICTED` (§3.2), R2-HOLD fired, or a below-floor style hold a registration names |
| 4 | `NO VERDICT` / `UNSCOREABLE` / `TRUNCATED` | replacement cap exceeded for a reason other than `VOID-INERT`; fewer than 10 live rows per arm in a scored pool; a cut stage |
| 5 | `NEEDS-MORE-<node>` | law variant only: no `ACTS` stage-cell, and the law gauge moved at a held cell (p ≤ 0.05/k there) |
| 6 | `GUARD-BLIND` | law variant only: no `ACTS` stage-cell otherwise |
| 7 | `TRADE` | §3.4's two conditions; in offbulk-v3 also a broken rail or the ladder's TRADE exit (§3.7) |
| 8 | `PASS` / `IDENTICAL` / `PASS-AFTER-CONFIRMATION` | family p > 0.05 (or the confirmation cleared it), at least one `ACTS` (the identity variant needs none), no line above fired |

`CALIBRATION-OWED` prints beside any verdict until §3.3's two-seat session exists.

**How a HOLD exits.** A HOLD is not a verdict to wait out, and it never turns into PASS by itself.
- `HOLD-CONFIRM` exits by the confirmation run (§3.3), which this form pre-registers. `HOLD-LADDER` exits by the ladder session (§3.7), also pre-registered.
- Every other HOLD exits by **a new registration**, which reads the held rows (or runs new ones) under its own committed outcome set.
- `HOLD-UNPREDICTED` may instead exit by **an owner line in the merge commit**, as for `TRADE`. The direction was not predicted, but the owner may accept the decision change.
- Gate 4 accepts a `HOLD-UNPREDICTED` guard file only with that owner line. It accepts any other HOLD only through the new registration's own guard file.

### 4.5 Known limits

- **`HOLD-UNPREDICTED` fires often under the null.** Two readouts (coded share and delay), each Bonferroni at 0.05/k over k pools, give about 2 × 0.05 ≈ 10 % for a change that does nothing, when the registration predicts "none". A registration that predicts a direction where it has one lowers that. The owner-line exit (§4.4) exists because of this rate.
- **One two-seat session is one draw.** Its family p ≤ 0.05 shows a structural confound in the tables (position, drift), to be fixed before any guard. Its p > 0.05 shows no gross confound, not that the rate is 5 %. The rate itself needs repeated sessions, which are not budgeted.
- **T-loss confirmation** makes a single out-of-band row a hold, not a fail. A defect that shows on one row in twelve can pass if the fresh rows miss it. The per-row band is the reason the single row is read at all (gate 2: "per row, not per median").
- **PIN before ACTS** (§4.3) can make a law that acts on its unpinned ticks read PIN. That is rule 18's choice, and the bind gauge is printed beside it.
- **The stage script is only as good as `reads:`.** A missing entry drops a required stage silently. Gate 1's reviewer re-derives the `reads:` sets of the closure rows.

## 5. Absolute clauses (gate 8, on both arms)

A differential guard passes a defect present on both arms. Today's formula defects were all of that kind (`validation-gaps-plan.md` §0, cause 1). These clauses compare each arm with a truth independent of the engine.

### 5.1 The clauses

| clause | reading | band and floor | where | fields |
|---|---|---|---|---|
| **T-loss** | fed loss (`[DIAG] p<i> plc=`, last value) over the harness's per-datagram wire loss (`[TRUTH] leg=<i> loss=`, rule 19), per leg | [0.90, 1.10] (gate 2). **Per row when the row's leg lost ≥ 1 000 datagrams** (3/√1 000 ≈ 9.5 %, the band's half-width at 3σ of a Poisson count); else pooled over the arm's rows of the cell (Σ fed·handed over Σ lost); pooled under 1 000 reads `UNREAD-LOWCOUNT` | every stage | `lib.sh` `truth_line`; readers `hoff69/post/evict.py` and the reviewer's `tloss.py` |
| **T-loss not worse** | per row, the max over legs of \|ln(fed/truth)\|, one-sided rank-sum, CAND larger is worse | a family clause at held cells (§3.2) | held cells | as above |
| **T-count** | the in-flight count over store outstanding `sout=` on flat-outstanding tick pairs (`inflight-count.md` §4: consecutive lines with the count above 100 and `sout` moved by 20 or less) | `UNBANDED`, printed, in every guard but one. **In the E15 fix's guard it is the fixed input and is banded:** per-row median in [0.90, 1.10], registered there before data. It is post hoc until gate 6's sim cell confirms it, and BASE is expected near 0.02 (about 35 against about 2 000) | c2 only (at c8 `sout=` is the whole store) | the `[DIAG]` count; `ifd=` from the E15 fix |
| **T-complete** | every CAND row whose witnesses hold completes wherever every BASE row completes | absolute | R, M, and E at its own test | `s67_score.score_r1` (VM batch 1 R1) |

**The floor, on the stored rows:**
- plan 69b RT legs lost 3 384–4 146 and P 13 900–14 985 per row, so the per-row band applies;
- L rows lost 101–104, so L is read pooled: 12 rows give about 1 220.

### 5.2 How they decide

- **CAND out of band where BASE is in band:** `ABS-FAIL`, whatever p reads. The quantifier is **any CAND row** (or the pooled reading under the floor), with every BASE row of the cell in band. A single row reads `HOLD-CONFIRM` first. The confirmation run of that pool (§3.3) must show at least one CAND row out of band again, else the reading is reported and clears.
- **Both out of band in a class on the owed list** (`tools/l1/truth_owed.txt`, gate 2: an open node and a date): the cell is **held** (§5.3).
- **Both out of band in a class not on the list:** a new defect finding on main. The cell is held under a proposed node until the node exists.
- **BASE out of band, CAND in band:** the cell is held as well. Its comparison is against a BASE whose loss feed is dishonest, so part of any gain is BASE's defect. Plan 69's G at c8 Auto is the case: G read 0.99–1.01, B 1.20–3.22.
- **Gate 2's one exception, in all three cases:** in the guard of the change that fixes that input, the ratio is scored on CAND (in band on every row and leg, or pooled under the floor). The cell is then not held, and it can supply ACTS.

### 5.3 Held cells (coordinator's decision, 2026-12-02)

A held cell runs and scores, with three rules:
- **No PASS and no ACTS from it.** It is never the witness stage, and a PASS needs an `ACTS` elsewhere.
- **Its outcome clauses stay in the family as a one-sided veto,** together with **T-loss not worse**. A CAND that regresses there, or makes the eviction excess worse, FAILs (`ABS-FAIL` for the truth clause). It does not read `NEEDS-MORE`.
- **The gauge is printed.** A law that moves only at a held cell reads `NEEDS-MORE-<node>` (§4.4).
- **A veto needs CAND rows.** A held cell whose CAND arm has fewer than 10 live rows (L run as reported, or cut) prints its veto clauses as `UNREAD` and leaves them out of the family. It is never read as a pass.
- **`UNREAD-LOWCOUNT` is treated as held.** A cell whose pooled T-loss count is under the floor on either arm has an unproven loss feed, so it takes the held rules: no ACTS, veto clauses only, and the label names `UNREAD-LOWCOUNT`.

**Held today:**

| cell | stored reading | node |
|---|---|---|
| A c8 | main reads fed/truth 1.20–3.22 on leg 0, 6 of 6 rows (plan 69b B, `post/evict-a.out`; ledger E06) | `rate-defect-loss-feed-local-drops` |
| L | fed/truth 1.10–1.48 on 12 of 12 rows, both arms (B 1.142–1.481, G 1.101–1.452; pooled median about 1.25, beyond the pooled count's noise); undiagnosed | `rate-defect-loss-feed-low-rate` (state next) |

**The cost of the c8 hold:**
- Placement is a multi-path law, c2 is single-path, and c8 is held. So no placement change can supply ACTS until `rate-defect-loss-feed-local-drops` lands, and every placement change reads `NEEDS-MORE` or `GUARD-BLIND`.
- That holds the seven open placement nodes: `place-wdiv`, `place-defect-slow-leg-horizon`, `place-per-leg-relocate`, `place-per-leg-impl`, `place-fix-temperature`, `place-fix-load-term` and `place-vm-below-floor-gauge`.
- The ledger's K04 and K05 readers of E15 wait the same way (§9.2).

## 6. Arms and seats

- **CAND against BASE.** BASE = main at the merge base of CAND, pinned by commit, built by the rehearsal. CAND = the branch head. This is plan 69's seat model: the rehearsal builds and records the shas, and the session installs them (67g's pattern).
- **A default-off arm** runs three arms per off-Bulk cell: B (BASE), Z (CAND arm off) and G (CAND arm on, reported).
  - The merge question is the identity variant on Z against B (§3.5).
  - The law is read on G against B, and gauges on G.
  - Making the arm the default is its own law-variant registration, G against B.
  - This is the third label gate 4 asks for: `default_off=yes` in the guard file.
- **Twin seats for seam knobs (flags gone, 2026-12-15).** `RWM_STORE`, `RWM_STORE_PATH_POOL`, `RWM_EMIT_BURST` and `RWM_PLACE_T` are read only in `--features test-seams` builds; a release seat ignores them (its `[GATES]` token prints the constant). Store, burst and temperature arms run on test-seams twin seats (`plan_offbulk.TWIN_SEAT_OF`) on both sides, and their scorer compares the echoed value with the arm.
- **The §41c guard on the shipped machine.** The plan id `41c` stays `legacy` (quinn BBR, no gate; history). The plan id `g41c` runs the same battery as plan `41c` on the `new` machine (the shipped bbr_rs with the hand-off gate, no pin) and is the id engine changes use; it measures the shipped machine, not the BL machine the old id pinned. `legacy` plans need a seat built from the archive tag `archive/bl-machine`, since the BL machine left the engine (flags gone, ADR-0090).
- **BL is not offered for new registrations (flags gone, 2026-12-15).** The off-Bulk guard's BL stage (`plan_offbulk.py`, plan id `obBL`) stays parseable so frozen registrations can still be read, but a new registration names no BL arm: the BL machine (quinn BBR, no hand-off gate) is not in the engine, and its rows void on the machine witness unless the seat is built from `archive/bl-machine`.
- **Env:** `RWM_GEN=0 RWM_DIAG=1`, plus 41d's `RWM_RTOBS=1 RWM_RDIAG=1` on every row. Every arm env is on the battery's `env -u` scrub list. `RWM_DELTA` is set on M and C only, and scrubbed elsewhere.
- **Gauges land on main first.** A change that needs a new gauge puts it on main in its own commit, with its own Bulk guard or a release-binary identity (binid), before the law change's guard. BASE then prints the same token, and its cost is on both arms.

### 6.1 One change per session (owner rule, 2026-12-08; replaces the 2026-12-02 batching rule)

**Amendment (owner, 2026-12-09):** bug fixes are fix branches without a switch (CLAUDE.md, "Bug fixes are branches, not switches"). A fix is tested as CAND = main + the fix against BASE = main, never as a default-off arm to flip later; several fix branches may share one session as a stacked candidate, each showing its own gauge. Laws, presets and other behaviour changes keep the one-change rule below.

CLAUDE.md: "**One change per VM session** (owner, 2026-12-08; replaces the 2026-12-02 batching rule). Plan rework, not VM time, is the bottleneck: a bundle turns each surprise into a full re-run. Each session tests one change against main and scores only what that change should move; the rest is reported. The change shows its own gauge acting and carries its registered prediction; the stages are its needs (`docs/derivations/guard-offbulk.md`). Use the shorter routes where they apply (gauge-only and identity variants, conditional stages, the sim truth check as a screen before VM time). Never shorten rows or cut n to save time: 4 s rows cannot show the collapse, and n = 3 reported a 1.2 % loss that n = 6 did not reproduce."

- **Arms.** CAND against BASE = main (two arms), or §6's three arms for a default-off change. No stacked candidates and no S−1 arm.
- **Scored:** what the change should move, by its registration (its gauge, §4.3; its predicted outcome clauses; for the identity variant, §3.5). The form's family still runs as the no-regression check; everything else is reported.
- **Stages:** the change's own (§2.2's script on its ledger rows), at full n and the form's row lengths.
- **Branches:** each change is a thin stack of its own engine commits on main, with its registration, so it rebases when main moves.
- **Superseded:** the batch rule's batch 1 (`batch1-vm-guard-registration.md`) and batch 2 (`batch2-registration.md`) are kept as records; their members are now separate changes (`vm-guards-after-flip.md`).

## 7. Budget against the five-hour cap

The figures are measured row times, plus registered allowances.

| piece | rows | per row (s) | seconds | basis |
|---|---|---|---|---|
| installs, parser test, tools reuse | | | 260 | plan 69a/69b |
| G (plan 41d, Bulk) | 96 | | 2 930 | 67g 2 926 / 2 932; 69a 2 887 / 2 914 |
| A, c2 + c8 | 48 | 80 | 3 840 | VM batch 1's estimate; plan 69b A read 59 (2 138 s for 36) |
| R, c2 | 24 | 30 | 720 | plan 69b RT read 15 (535 s for 36) |
| P, c2 | 24 | 75 | 1 800 | plan 69b P read 64 (766 s for 12) |
| M, c2 | 24 | 80 | 1 920 | as A |
| **core, typical** | 216 | | **11 470 ≈ 3.2 h** | |
| replacements, one run per stage (≤ 4 slots, 10 min) | | | 3 000 | plan 69's allowance, five stages |
| **core, registered worst case** | | | **15 000 (4.2 h)**; `LD_HARD` = launch + 4.5 h (VM batch 1 session 3's offset) | under the 5 h cap |
| confirmation run (own session) | 24 | 80 | 1 920 + installs | §3.3 |
| L | 24 | 75 | 1 800 | plan 69b L read 63 |
| E, plus its test-seams twins | 12 + 12 | 65 | 1 560 | VM batch 1 R2 (block E rows about 62 s) |
| C, per cell | 36 (CAND only: 3 presets × 2 nudges × 6) | 80 | 2 880 | as A; §51 ran 76 rows per cell |
| T | 4 invocations (2 seats × 2 hints × 5 transfers) + 16 refusal commands | | about 1 200 | VM batch 1 §6.4 (≈ 20 min) |
| gauge-only exemption, stage D | 24 (B-off, CAND-off) | 30 | 720 | plan 69c stage D's cell (RT rows read 15 s) |
| default-off: a third arm on every off-Bulk cell, plus a second 41d stage | +60 off-Bulk, +96 G | | +7 070 | 24 × 80 + 12 × 30 + 12 × 75 + 12 × 80 + 2 930 |
| two-seat A/A (once, §3.3) | as the core without G | | about 8 500 | 260 + 3 840 + 720 + 1 800 + 1 920 |
| rehearsal (own session) | one row per (stage, arm) | | about 4 500 | plan 69's registered rehearsal figure |

**Session rule.**
- One session runs G plus the core.
- Extensions run in a second session with their own `LD_HARD`, on the same installed binaries. The confirmation run, when needed, takes a further session. The guard's label waits for all of them.
- A default-off change always takes two sessions (the core worst case plus 7 070 s exceeds the 5 h cap):
  - session 1: both 41d stages (G vs B and Z vs B), 2 × 2 930 + 260 installs + 1 200 replacements, about 7 300 s worst case, `LD_HARD` = launch + 3 h;
  - session 2: the core with three arms, A 72 × 80 + R 36 × 30 + P 36 × 75 + M 36 × 80 = 12 420 s, plus 260 installs and 2 400 replacements, about 15 100 s worst case, `LD_HARD` = launch + 4.5 h.
- Plan 67's truncation rules apply: a stage with under 1 800 s left is not started, and a cut stage is scored at the n it reached and reads no PASS.

## 8. The stored guard file (what gate 4's check reads)

The scorer writes `docs/l1-raw/<plan>/guard.txt` from the run directory that is committed beside it. The lines are fixed and greppable, one fact per line:

```
GUARD-FORM offbulk-v2 variant=<law|identity> registration=<docs path>@<commit>
GUARD-SEAT BASE commit=<40 hex> bin_sha=<64 hex>
GUARD-SEAT CAND commit=<40 hex> bin_sha=<64 hex> engine_tree=<sha256 over the git tree shas of raptorpath/, raptorpath-math/, raptorpath-core/, gf256/, Cargo.lock and the root Cargo.toml (profiles)>
GUARD-STAGES required=<A,R,P,M[,L][,E][,C][,T]> closure=<ledger ids> depth=2 script=<guard_stages.py blob sha>
GUARD-STAGE G hint=bulk live=<n>/<N> verdict=<...> p=<p>
GUARD-STAGE <stage> cell=<cell> hint=<hint> delta=<v|preset> live=<cand>/<N>+<base>/<N> base_repair=<ok|fail> law=<token> law_reads=<ACTS|INERT|PIN|BLIND|HELD-<node>> law_p=<p> k=<k> truth=<IN-BAND|ABS-FAIL|HELD-<node>|UNREAD-LOWCOUNT> role=<scored|veto|reported>
GUARD-BIND <bound> stage=<s> cell=<c> class=<PIN|MIXED|moving|BIND-UNREAD>
GUARD-CLAUSE <stage>/<cell>/<clause> p=<p> d80=<x> cand_base=<median ratio> sided=<one|two>
GUARD-ABS <T-loss|T-loss-not-worse|T-count|T-complete> stage=<s> cell=<c> base=<min..max> cand=<min..max> band=<lo..hi|UNBANDED> verdict=<...>
GUARD-U stage=<s> cell=<c> delta=<δ> groups=<n> read=<n> dlng=<x> dlnd=<x> dU=<x> p=<p> dstar=<x|none> boot=<lo>..<hi> undef=<n> wins=<below|above|every|never|tie> margin=x<r> band=<lo>..<hi> signs=<±0>/<±0>/<±0> p_band=<p>/<p> class=<TRADE at=<δ*> reads=<wins|loses|ties>|DOMINATES on=<lo>..<hi>|WORSE on=<lo>..<hi>|WINS-PARTIAL|LOSES-PARTIAL|SAME> rails=<ok|unread|BROKEN-<axes>> g=<ratio> d=<ratio> role=<scored|veto> decides=<yes|no>
GUARD-RAIL stage=<P|L> cell=<c> g=<ratio> d=<ratio> rails=<...> role=<...> decides=<yes|no> (paced: ...)
GUARD-FLOOR stage=R cell=<c> floor=0.98 <bl=unread bind=unread implied_delta=unread | s_over_bl=<x> bind=<x> holds=<yes|no> d_over_bl=<x> implied_delta=<x>>
GUARD-LADDER state=<pending|cleared|trade|fail> argmin=<stage/cell/U@δ> p=<p> dprime=<δ′> dprime_p=<p> rails=<kept|broken|->
GUARD-READOUT <coded_share|inorder_delay|goodput> <stage>/<cell> p2=<p> predicted=<up|down|none> verdict=<ok|HOLD-UNPREDICTED>
GUARD-FAMILY clauses=<k> p=<p> argmin=<stage/cell/clause> trade=<none|clause list> confirm=<none|pending|p=<p>> calibration=<SHOWN <path>|OWED>
GUARD-VERDICT <verdict of section 4.4> default_off=<yes|no> cand=<40 hex> base=<40 hex>
```

- **Gate 4 reads it this way.** A law fix's range needs a `guard: <path>` commit line naming such a file, and the file must carry:
  - `GUARD-FORM offbulk-v2` or `offbulk-v3`;
  - `GUARD-VERDICT` `PASS`, `PASS-AFTER-CONFIRMATION` or `IDENTICAL`; or `TRADE` or `HOLD-UNPREDICTED` with an owner line in the merge commit;
  - at least one `GUARD-STAGE` line off Bulk with `law_reads=ACTS` and `role=scored` (the identity variant needs none).
  - A gauge-only commit (§3.6) instead names its trace-identity record, its 41d guard file and its stage-D CPU file, with `exempt: gauge-only` on the commit line.
- **The candidate is tied by tree equality, not by ancestry.** The file's `engine_tree` must equal the same digest at the pushed head. The digest covers every input of the release binary: `raptorpath/`, `raptorpath-math/`, `raptorpath-core/`, the vendored `gf256/`, `Cargo.lock` and the root `Cargo.toml`, whose release profile (`lto`, `codegen-units`) shapes the bytes. Then a rebase or a docs-only commit after the guard keeps it valid, and any engine byte after it does not.
- **CI re-scores the file.** The run directory (ledgers and the per-row logs archive) is committed with it. CI runs the scorer on it and requires byte equality with the committed `guard.txt`, the pattern of `pinned_summary.json`.
- **The host re-score is the label of record,** as in plan 69 (§17.4). The VM's own file sits beside it, and the two must agree exactly.

## 9. Registration template and dry runs

### 9.1 Template

A registration copies this block, fills every field and commits it before VM contact (protocol item 1). Anything not listed takes this form's default.

```
## Off-Bulk guard (form: docs/derivations/guard-offbulk.md, offbulk-v2)
- Variant: <law | identity>; change: <branch> <commit>; fixes: <node-id>; ledger rows: <ids>; default-off arm: <no | env token>
- BASE: main <commit> (merge base); CAND: <commit>; engine tree: <sha>
- Changed law: <file::fn>; formula in the paper at <section> (CLAUDE.md formula-first)
- Law gauge: token <name=> (post-bound value, on main since <commit>); "ran" condition <...> on each arm;
  direction CAND vs BASE <up|down> (identity: none); BASE reading if the law is new <...>
- Bounds in the closure: <ledger clamp entries and their bind gauges | BIND-UNREAD>
- Stages: core A, R, P, M; extensions from guard_stages.py <output, or the hand-written closure and reads: sets until the script exists>
- Headroom (rule 16): per cell, shaped capacity and BASE's stored utilisation <rows>
- Trade clauses: <none | stage/cell/clause, band, source arm and rows (never a Bulk arm for repair)>
- Decision readouts: predicted direction of coded share and in-order delay per scored pool <up|down|none>
- Absolute clauses: held cells at this date <A c8 (E06), L (rate-defect-loss-feed-low-rate)>; fixes an owed input? <no | node: the ratio is scored on CAND>
- Predictions: per family clause, CAND/BASE median with its source arm; the gauge's expected value per stage-cell
- Budget: rows per stage from section 7; worst case <s>; LD_HARD <offset>; sessions <n>
- Seeds 42, 7 (confirmation 43, 8); 12 + 12 per cell; N_PERM 10 000; seed 4141
```

### 9.2 Dry runs, law variant

**S06 (VM batch 1 guard 2).**
- **Gauge:** `pslot=` with `taper=0` on CAND. BASE's reading is `taper=` > 0 (the copies). A c2 moves: taper 59 k → 0, cod 41 k → 96 k (`vmb1/sa/score.txt`). So A c2 reads `ACTS`. In batch 1's era A c8 was not held: BASE (S1, with copies) read fed/truth 1.00 there, so the c8 cell was scored. Today's main reads 1.20–3.22 at c8 because S06 merged, which is what makes c8 held now.
- **Extensions:** E (the slot site sheds under eviction), as R2 was. M and P had no rows in batch 1.
- **Family:** c2 client CPU per GB +15.6 % (p 0.0001) flags, and c8 client CPU +20.9 % (p 0.0001) flags as a scored clause.
- **T-loss:** the no-copy CAND read fed/truth 1.26–2.12 on c8 leg 0 on 12 of 12 rows, where the copy arms read 1.00 (gate 2's seed). The c8 BASE was in band, so this is `ABS-FAIL` (12 of 12 rows, so the confirmation run is a formality).
- **Verdict:** `ABS-FAIL` (precedence 1). The form would have caught E06 at the merge, which batch 1's guard did not. Without the truth clause it would read `FAIL`, or `TRADE` had CPU been registered as one.
- **Per-change additions:** none.

**E15, the honest in-flight count (`model-fix-inflight-count`).**
- **Gauge:** `ifd=` (the count as charged, post-bound). It lands on main first per §6, with `lgc=` and `swp=`. The direction is up.
- **Absolute:** T-count is the fixed input, so it is banded and scored on CAND (§5.1). BASE is expected red, near 0.02, and CAND in [0.90, 1.10].
- **Closure (from `law-ledger.yaml` `depends_on`):** E15's readers are K04 and K05 at depth 1. At depth 2 come K08 (from K04), and K06, K07 and G01 (from K05).
- **Extensions:**
  - **C:** δ enters through K04's own `reads:`. Its call site takes `flat_rate = window_rate.min(spare)` (`net/emit_source.rs:633`), where `window_rate` is the δ-reading rate law.
  - **C at c8 too:** K05 (placement) reads `multipath`.
  - **E:** G01 is a live ρ switch (its `modeswitch`: on main, the `window_reliable` flag selects the placement split), so it reads `rho`.
  - This matches the node's "off-Bulk and preset-continuity stages" and adds E, which the node did not name.
- **ACTS:** A c2 and M c2 (the count's direction). The placement effect at c8 waits on E06 (§5.3).
- **Per-change additions:** none, beyond naming T-count as the fixed input, which the template asks for.

### 9.3 Dry run, identity variant: plan 69's Z against B (merged as `e0cc044e`)

Read from plan 69b's stored rows with the reviewer's `fam.py` (re-run unchanged for this revision). The rows are 6 + 6 on A and 12 + 12 on RT, and P and M have no Z rows:

| pools | clauses | family p (one-sided, CAND worse) | lowest clauses |
|---|---|---|---|
| R c2 | 4 | 0.0002 | RT cpu_cli/GB 0.0001, cpu_srv/GB 0.0001 |
| A c2 + R c2 | 8 | 0.0003 | the same two |
| A c2 + A c8 + R c2 | 12 | 0.0003 | the same two; A c8 goodput 0.0192 |
| A c2 + A c8 | 8 | 0.0706 | A c8 goodput 0.0183 |

- **The verdict would have been `NOT-IDENTICAL`,** carried by RT client and server CPU (+8 %, +14 % under DIAG; §18.2). The two-sided decision readouts flag too: RT in-order delay 0.863 and coded share 0.936, both p 0.0002.
- **What the form would have done:** no merge on the guard. The arms-off build would go back for the counters that run under `RWM_DIAG` (`io_owner.rs:447`, `diag || hoff_gate`) to land on main first (§3.5). Then the identity guard re-runs. The trace identity (28 of 28) and the owner's word could attribute the cost, but not clear it.
- **The registered §17.5 rule merged it.** Its tolerances read every Z/B median inside. That is the gap this form closes.

## 10. What exists and what is missing

Harness pieces on `harness69` `1c225470`, plan 69's harness, **not on main** (39 commits ahead):
- Against main, its `tools/l1` adds `plan68.py`, `plan69.py`, `s68_report.py`, `s69_score.py`, `s69_report.py` and `loopdiag_p69.sh`, with their tests (`test_harness68.py`, `test_s68.py`, `test_plan69.py`).
- It modifies 27 shared files, among them `loopdiag_battery.sh`, `loopdiag_run_all.sh`, `place38_parse.py` and `s67_score.py`, and it lacks main's `test_export_readset.py`.
- The P and L cell codes and pacer tokens come from `plan68.py`, which is not on main either.

| need | implemented by | state |
|---|---|---|
| seats from the rehearsal, sha pins, ABORT-SEAT strings | `loopdiag_p69.sh` §0b–3, `plan69.SEATS` / `PIN_PREFIX` | exists (plan-69 constants) |
| stage tables, rotated interleave, cell spec per hint, pacer and ρ env | `plan69.table`, `cell_spec`, `armspec`, `STAGE_*`, `ARM_ENV`; M's `RWM_DELTA` from `plan51.armspec` | exists; stage set hard-coded |
| 41d stage G with seats rebound | `loopdiag_battery.sh` `LD_PLAN=41d`, `s69_score.score69g` | exists |
| row parse, hint, ρ, pacer, sha, `VOID-NOREPAIR` | `s69_score.row_of`, `witness_problems` | exists; `VOID-NOREPAIR` on A only and on CAND too (this form: BASE only); `VOID-INERT` on G rows of g1 and A only |
| rr, `fill_coded`, `[SUCC]`, `rlaw=` / `rsat=` | `s67_score.readings` | exists (on main) |
| rank-minp over clause pools | `place41b_score.statistic_rank`, `s67_score.rank_minp_mc` / `rank_minp_exact`, `exact_mw_p` | exists (on main); one-sided only; pools keyed by cell, so A c2, R c2, P c2 and M c2 collide |
| d80 per clause | `place41b_score` session resolution; `s67_score` half-split q95 | exists |
| completion clause | `s67_score.score_r1` | exists (on main) |
| T1 (stage C), R2 (stage E) | `s51_score.py`, `plan51.py`; `s67_score` R2, `loopdiag_p67.sh` | exist for their own seats; need the CAND-only and form tables |
| budget guard, truncation, stop sidecars, host re-score | `plan69.BUDGET_S`, `loopdiag_run_all.sh`, `s69_score.stops_line` | exists |
| **family scorer** | none | **missing:** pools keyed by (stage, cell), veto pools, the two-sided variant, trade rule, confirmation, the §4.4 precedence |
| **generic law gauge witness**, ACTS with k, bind classes | none (`hand_bind`, `taper`/`pslot` are per-plan) | **missing:** token, condition and direction from the registration; `l1common.field` reads the token |
| **T-loss with the floor, T-loss not worse** | `hoff69/post/evict.py`, the reviewer's `tloss.py` (post-data scripts) | **missing:** `tools/l1/truth_check.py` and `truth_owed.txt` (gate 2, `meas-gate-truth-ratios`); the both-arm rules (`meas-gate-guard-absolute`) |
| **T-count** | `inflight-count.md` (branch `inflight-diag`) | **missing** |
| **wire overhead** | `[TRUTH] egress_dgrams` per leg (`lib.sh`) | **missing** as a row field |
| **stage script** | none | **missing:** `tools/l1/guard_stages.py`, the ledger `reads:` field, gate 3's `file::fn` loc form |
| **guard file and CI re-score** | none | **missing**; gate 4's reader is `infra-gate-merge-rule` |
| **registration-driven plan module** | `plan69.py` per plan | **missing:** `plan_offbulk.py` reading the §9.1 block |
| **two-seat A/A**, structured splits | the stored 12-row arms (§3.3) | **missing** |

### 10.1 Harness template

The shape the missing `plan_offbulk.py` takes: the `plan69.py` pattern with the stage set made data. It is kept here, not in `tools/l1`, because the modules it reuses (`plan69`, `s69_score`, `plan68`) are not on main.

```python
# plan_offbulk.py: the off-Bulk guard (docs/derivations/guard-offbulk.md, offbulk-v2); one registration = one REG dict
FORM = "offbulk-v2"
CORE = ("a", "r", "p", "m")
EXT = ("l", "e", "c", "t")                                                           # chosen by guard_stages.py, never by hand
STAGE_CELLS = {"a": (C2, C8), "r": (C2,), "p": (C2,), "m": (C2,), "l": (C2,), "e": (C2,), "c": (C2,)}
STAGE_HINT = {"a": "auto", "r": "realtime", "p": "auto", "m": "auto", "l": "realtime", "e": "realtime", "c": "auto"}
STAGE_DELTA = {"m": "0.05"}                                                          # beta = 0.5; C takes plan51's nudges
STAGE_RHO1 = {"a": True, "r": True, "p": True, "m": True, "l": True, "e": False, "c": True}
STAGE_PACE = {"p": "PC", "l": "LR", "e": "PM"}                                       # plan 68 / plan 67 cell codes for RWM_PERF_RATE_MBIT
OUTCOME = {"default": ("goodput", "cpu_cli/GB", "cpu_srv/GB", "inorder_delay_mean"),
           "paced": ("wire_overhead", "cpu_cli/GB", "cpu_srv/GB", "inorder_delay_mean")}  # p and l: the pacer sets goodput
HELD = {(C8, "a"): "rate-defect-loss-feed-local-drops", (C2, "l"): "rate-defect-loss-feed-low-rate"}  # from truth_owed.txt at registration
N_GROUPS = 12                                                                        # 12 + 12 per cell, seeds 42 / 7; confirmation 43 / 8

REG = {      # filled from the registration's section 9.1 block, committed before VM contact
    "plan": "<id>", "variant": "law", "base_commit": "<40 hex>", "cand_commit": "<40 hex>", "default_off": None,
    "extensions": (),                                                                # guard_stages.py output
    "law": {"token": "<name>=", "ran": "> 0", "direction": "up", "base_reading": None, "bounds": ()},
    "trade": (),                                                                     # (stage, cell, clause, band_hi, source)
    "readouts": {},                                                                  # (stage, cell) -> predicted direction of coded share / delay
    "fixes_input": None,                                                             # e.g. "T-count" for E15
}

def arms(reg):
    return ("B", "Z", "G") if reg["default_off"] else ("B", "C")

def witness_problems(stage, cell, arm, w, reg):
    out = []
    if arm == "B" and (not (w["cod"] or 0) > 0 or not (w["rr_med"] or 0) > 0):
        out.append(("VOID-NOREPAIR", "BASE sent no repair: not a repair regime"))
    if arm == "B" and not (w["fill_coded"] or 0) > 0:
        out.append(("VOID-NOREPAIR-RX", "BASE's repair was not used at the receiver (rule 6)"))
    if not law_ran(w, reg["law"], arm):                                              # both arms: the gauge is on main first
        out.append(("VOID-INERT", "the law gauge did not run"))
    if STAGE_RHO1[stage] and not (w["wr_cli"] and w["wr_srv"]):
        out.append(("VOID-RHO", "window_reliable missing"))
    if stage in STAGE_PACE and not w["pace_ok"]:
        out.append(("VOID-WITNESS", "pacer echo"))
    if stage in STAGE_DELTA and w["delta_echo"] != STAGE_DELTA[stage]:
        out.append(("VOID-WITNESS", "RWM_DELTA echo"))
    return out

# scorer: statistic_rank over pools keyed (stage, cell) (one-sided, or two-sided for the identity variant), veto pools from HELD
# with T-loss-not-worse; law_reads per stage-cell by exact_mw_p at 0.05 / k; T-loss with the 1 000-loss floor; the section 4.4
# precedence; then the section 8 lines, re-scored in CI from the committed run directory.
```

## 11. Open

1. **Off-Bulk calibration** (§3.3): the two-seat A/A session before the first guard on this form.
2. **New ledger work the form rests on:** the `reads:` field on every row (§2.2), gate 3's `file::fn` loc form, and L's fed/truth defect (`rate-defect-loss-feed-low-rate`, state next, undiagnosed: 12 of 12 rows at 1.10–1.48 on both arms).
3. **Stage C's cost** (36 rows per cell) falls on every change whose closure reads δ. A host-sim continuity test may stand in only once the sim is trusted on that law (gate 6).
4. **The seven placement nodes** stay held until `rate-defect-loss-feed-local-drops` lands (§5.3). That is decided, and it is stated here so the queue can be ordered by it.
