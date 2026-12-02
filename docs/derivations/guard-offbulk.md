# The off-Bulk merge guard: the standard form (design)

Roadmap node `meas-guard-bulk-blind`. Design only: nothing here is built or run, and no number in it is new. It defines the guard every engine law change passes **in addition to** the Bulk guard (plan 41d, clause set v2), so that each registration instantiates one form instead of inventing its own stages.

Precedents it is built from, each cited where used:
- VM batch 1 guard 2, the S06 deletion (`vm-batch-1-registration.md` §4; rows in `docs/l1-raw/vmb1/sa`, `r1`): stages A (Auto, scored on goodput, rank-minp 12 v 12) and R1 (Realtime ρ = 1, completion), with precondition and outcome witnesses.
- Plan 69b (`reg-handoff-gate.md` §17.2, §17.5, §18; rows in `docs/l1-raw/hoff69/69b`): stages A, RT, L and P, reported against median tolerances at 6 + 6 (12 + 12 on RT).
- Validation-gaps plan gate 8 ("absolute clauses and off-Bulk stages in the merge guard") and gate 4's merge rule (`validation-gaps-plan.md` §3; node `infra-gate-merge-rule`).
- The S06 deletion plan, where the gap was found (`s06-delete-plan.md` §"merge gate" item 2: the 41d rows run `hint=bulk`, rr = 0, so Stage G cannot see a repair-path change).

## 0. Short answer

- **Stages.** Three always: **A** (Auto, c2 and c8, 600 MB, ρ = 1), **R** (Realtime, c2, 100 MB, ρ = 1) and **P** (Auto paced to 70 % of the link, c2). Three more when the changed law reaches them, chosen by a fixed rule (§2.2): **L** (low rate), **E** (evicting, ρ < 1, paced) and **C** (preset continuity, ±2 % in δ).
- **Arms.** CAND against BASE, **12 + 12 per cell**, seeds 42 and 7 (6 + 6 each), interleaved in rotated groups in one session.
- **Statistic.** **Rank-minp, one-sided (CAND worse), over a fixed clause family**: goodput, `cpu_cli/GB`, `cpu_srv/GB` and in-order delay mean at every scored (stage, cell). N_PERM 10 000, seed 4141, PASS iff p > 0.05. Median tolerances are printed beside it as effect sizes and decide nothing. The reasons are in §3.
- **Witnesses on every stage.** The repair was sent (sender `cod` > 0, rr > 0) and was used at the receiver (`fill_coded` > 0). The changed law's own gauge prints, is not pinned, and moves against BASE in its registered direction. **A guard with no off-Bulk stage in which the law acts reads `GUARD-BLIND` and does not merge.**
- **Absolute clauses on both arms.** Fed loss over wire truth per row and leg in [0.90, 1.10] (gate 2's band). A CAND row out of band is a FAIL, whatever BASE reads. Where BASE is out of band too, the cell reads `NEEDS-MORE-<node>` under gate 2's owed-list rule. **Today that holds c8 Auto out of every PASS** (main reads 1.20–3.22 there, ledger E06). In-flight count over store outstanding is printed `UNBANDED` (c2 only), except in the guard of the change that fixes it.
- **Budget.** The core (41d G plus A, R and P) fits one session on the rehearsal's binaries: about 2.6 h typical, registered worst case 12 600 s, `LD_HARD` = launch + 4 h. Extensions go in a second session when they do not fit.
- **Harness.** The tables, seats, row witnesses, rank-minp and budget guard exist on `harness69` (`1c225470`, not on main). Missing: an off-Bulk family scorer, a generic law-gauge witness, the receiver witness and truth ratios in the scorer (`truth_check.py` does not exist yet), and the machine-readable guard file that gate 4's check reads (§8).

## 1. What the guard answers, and what it does not

- **The question:** does the change regress any delivered outcome where the repair path runs (goodput, CPU per GB, in-order delay), and did the change actually run there?
- **It is not a no-change guard.** A law change is meant to move something. The law's own gauge must move (§4.3). An outcome clause the law is meant to move in the worse direction is registered by name, with a direction and a band, before any row (a trade clause, §3.4). The S06 precedent: AS scored goodput only, while c2 and c8 client CPU per GB rose 15.6 % and 20.9 % (rank p 0.0001, `vmb1/sa/score.txt`). That rise reached the owner as a flag, not as a clause. In this form it is a scored clause, and S06 would have read `TRADE` (§9.1).
- **Bulk stays.** Plan 41d's stage G runs unchanged beside this guard, as the check that Bulk did not regress. Bulk rows send no repair, so Bulk rows are never a source for a repair-path limit or prediction (the node's rule, from VM batch 1's c8 hold limit set on H-B).
- **The ρ < 1 lost tail, ADR-0084's verdicts and the tunnel** are not covered by the core. ρ < 1 is stage E, the tunnel has its own stage T pattern (`vm-batch-1-registration.md` §3.3), and the registration names either when the change reaches it.

## 2. Stages and cells

### 2.1 The core (always run)

| stage | cell, hint, size | what it exercises | precedent |
|---|---|---|---|
| **A** | c2-100 and c8-100, Auto, ρ = 1, 600 MB, `RWM_PERF_TIMEOUT_S=200` | the repair path on a saturated link: proactive slots, the rate law's anchor term, NACK and decode closes, multi-path placement at c8 | VM batch 1 stage A, plan 69b A |
| **R** | c2-100, Realtime, ρ = 1 (`--window-reliable` on both ends), 100 MB, `RWM_PERF_TIMEOUT_S=150` | the late-is-fine term (β > 0) and the delay-bound repair | VM batch 1 R1, plan 64 stage R, plan 69b RT |
| **P** | c2-100, Auto, paced to 70 % of the link (`RWM_PERF_RATE_MBIT`, plan 68's PC cell), ρ = 1 (`perf_rwm_c.sh`'s default `RWM_C_RELIABLE=1`; the battery scrubs the variable, and PC sets nothing) | the repair path with headroom. Saturated Auto mixes the law with a standing queue: plan 69's gate cut B's coded share to 0.03 of itself at A, because that repair was useless (§18.1) | plan 69b P, 68r PC |

- **Why P is core.** A and R both saturate the link, so a law whose effect depends on spare capacity (the spare clamp, the rate law off saturation) is unread without P. P costs 30 min.
- **The pacer is on main.** It came in with the `gate-step2` merge (`e0cc044e`; `perf.rs` prints `offered-load pacing ACTIVE`), so P, L and E run on BASE = main. No BASE-P seat is needed any more (plan 69 needed one).
- **Headroom (rule 16).** The registration states each cell's shaped capacity and BASE's stored utilisation. A cell under 5 % headroom drops its goodput clause, and that drop is written into the registration before any row. At A c2 the stored rows show room: B read 76 Mbit/s where G reached 89 on the same cell (§18.1). R's headroom has no stored reading above B's, so its registration states it.

### 2.2 Extensions (run when the changed law reaches them)

The rule is mechanical, so that no registration can skip a stage by argument. A stage is required when the changed function reads that stage's input, or when a law does that reads its output (ledger `depends_on`) or combines with it in one decision (a `min`/`max` at the call site):

| stage | cell | required when the changed law reads | precedent |
|---|---|---|---|
| **L** | c2, Realtime ρ = 1, about 36 datagrams/s (68r's LR) | the per-ack or per-cycle repair accounting at low rate (the debt floor, m̄ < 1/r) | plan 69b L, `repair-debt-accounting.md` |
| **E** | c2, Realtime, evicting (no `--window-reliable`), paced 35 Mbit/s | ρ, the give-up or the eviction path, or ADR-0084's verdicts | VM batch 1 R2 (with R2-HOLD and its test-seams twins) |
| **C** | §51's T1 exactly, on CAND only: at each preset P ∈ {Bulk, Auto, Realtime}, P/1.02 against P·1.02 on the Auto carrier (`RWM_DELTA`), 6 v 6, c2 (c8 too when the law acts there) | δ, or the law is one of `raptorpath-core`'s (CLAUDE.md: every function taking δ carries the ±2 % continuity test) | §51 block 51's T1 (`s51-design.md` §4, `s51_score.py`) |

- **E** is VM batch 1's R2 exactly (`vm-batch-1-registration.md` §4.4): 6 + 6 paced evicting rows plus 6 + 6 test-seams twins. Its test is R2-HOLD: exact one-sided rank-sums on the unresolved blockers U and `oldest_unchanged_max`, where p ≤ 0.05 holds the merge until it is read. Delivered fraction and CPU are reported only, since no stored spread exists to score them from. In-order delay is undefined at ρ < 1 (§41d item 3). E is not in the min-p family.
- **C** is a step test, not a comparison with BASE. It is T1's two-sided rank-minp per preset family (4 clauses), and it FAILs at P iff the family p ≤ 0.05/3, under §51's wording rule: "no step above d80 = x %", never "continuous". DNFs do not enter it.
- **ρ has no L1 nudge.** ρ = 1 is a named point (`--window-reliable`), and no harness sets ρ as a number. A ρ-reading law's continuity therefore rests on its core unit tests (CLAUDE.md), and the registration says so. It also gets E.
- **A stage the rule does not require** may still run as reported only. It never enters the family.

## 3. The scored statistic

### 3.1 Decision: rank-minp over a fixed family

**Rank-minp, one-sided (CAND worse), over the clause family of §3.2**: `place41b_score.statistic_rank`, stratified within seed, N_PERM 10 000, RNG seed 4141. **PASS iff p > 0.05.** The median tolerances of plan 69 (§17.5) are printed beside it as effect sizes (`TOL` lines) and decide nothing.

Reasons, from the stored rows:
1. **Tolerances on medians missed real shifts, both ways.** Plan 69b's RT Z/B in-order delay read 0.863 and coded share 0.936. Each has rank-sum p 0.0002, and both printed `inside` against ±25 % (§18.2). The same stage's G/B goodput read 0.972 with rank-sum p < 0.0001, outside ±1.5 %, and no line printed it: the tolerance existed only for the Z pair (§18.1).
2. **A ±25 % delay band sits inside one arm's own spread at c8.** c8 Auto B in-order delay ranged 1 035–2 639 ms over 6 rows (`hoff69/69b/a/score.txt`). A band on medians at that spread has no stated false-alarm rate and no stated power.
3. **A median hides a row.** L's B max printed `inside` on the median while one of 6 G rows read 5 against the limit of 4 (§18.4).
4. **At 12 + 12 the rank statistic resolves far below the tolerances.** VM batch 1's realised d80 on S1's half-splits was c2 goodput 0.13 % and c8 1.1 % (`vmb1/sa/score.txt`). The ±1.5 % goodput tolerance is ten times c2's resolution.
5. **The record already chose it.** Gate 8's threshold row (`validation-gaps-plan.md` §3b) and node `meas-gate-guard-absolute` say the comparison keeps rank-minp, calibrated on identical runs. 41d uses the same machinery, so one statistic covers both guards.

### 3.2 The family (fixed by this form, not by the registration)

Per scored (stage, cell): goodput, `cpu_cli/GB`, `cpu_srv/GB` and `inorder_delay_mean`. The core gives 4 (stage, cell) pools × 4 = **16 clauses**: A c2, A c8, R c2 and P c2.
- **Today 12 are scoreable.** A c8 reads `NEEDS-MORE-rate-defect-loss-feed-local-drops` (§5.2) until E06 is fixed. Its four clauses are computed and printed, and kept out of the family.
- **Extensions:** L adds the same four. E and C carry their own tests, R2-HOLD and T1 (§2.2), outside the family.
- **`lag_E` is not in the off-Bulk family.** 41d carries it on the Bulk cells, and no off-Bulk row has a stored reading to judge it from.
- **CPU stays in.** Precedent: S06's CPU cost rode outside AS. So did the G2 arms-off build's CPU: its Bulk CPU family alone read p = 0.026, and its RT rows read cpu_srv/GB +14 % against B, with only median tolerances there (§18.2). A guard blind to CPU merges those costs silently.
- **DNF:** 41d's worst-rank rule. A CAND crash (`NO_DATA`, `VOID-RC`) is a finding, never replaced (VM batch 1's rule).

### 3.3 n per arm and false-fail rate

- **12 + 12 per cell**, seeds 42 and 7, 6 + 6 each, in rotated groups (`plan69.table`'s rotation: each group runs every arm once per cell, the order rotated by group and cell index).
  - That is 41d's n. It is the n at which rank-minp's A/A false-alarm rate was measured (§41c: 4.0–5.6 %), and the n of VM batch 1's scored AS.
  - Plan 69b's 6 + 6 was reported only. §51's in-session A/A at 6 v 6 resolved c2 goodput 1 %, CPU 8 % and delay 12 %, and c8 goodput 3 %, CPU 12 % and delay 50 %. That is too coarse for a no-regression verdict.
- **Two tests, 0.05 each.** A no-effect change faces 41d and this guard, so its combined false-fail rate is at most 1 − 0.95² ≈ 9.8 %. The level is kept at 0.05 per guard, as in VM batch 1 (G2, AS and R1 each at 0.05). A FAIL goes to diagnosis with its argmin clause; nothing is re-run to read a PASS.
- **Off-Bulk calibration is owed, not shown.** §41c's A/A was measured on Bulk cells. The permutation null is exact under within-seed exchangeability, so 5 % is the design rate. But no off-Bulk A/A has been run.
  - **Before the first guard on this form:** a real-split A/A over the stored 12-row arms, scored with the family's scorer. Sources: `vmb1/sa` S1 and S2, `vmb1/r1` S1 and S2, `hoff69/69b/rt` B and Z.
  - The splits are 6 v 6 within seed, so the check is uniformity of p, not the 12 v 12 rate itself.
  - Until it is done, the label prints `CALIBRATION-OWED` beside the verdict.

### 3.4 Trade clauses

- The registration may name family clauses that the change is meant to move in the worse direction, each with its source and a band on CAND/BASE.
  - Example: S06's client CPU per GB at Auto, band ≤ 1.25, source the audit's cost reading.
  - The source must be an arm that exercises the mechanism: never a Bulk arm for a repair law.
- A FAIL whose argmin clauses at p ≤ 0.05 are all trade clauses, each inside its band, reads **`TRADE`**. It goes to the owner with the clauses it buys, and it never merges without the owner's word (plan 69's §17.5 CPU-for-delay route).
- A trade clause outside its band, or any other failing clause, reads `FAIL`.
- A clause cannot be removed from the family, only named as a trade.

## 4. Witnesses, per stage

Precondition witnesses make a row a void (`VOID-*`), replaced once, with at most 4 replaced slots per stage (41d's cap; more reads `NO VERDICT`). Stage witnesses decide whether the stage counts.

### 4.1 Row witnesses (both arms unless marked)

| witness | reading | void | source |
|---|---|---|---|
| seat | binary sha equals the seat's pin; the must and must-not strings | `VOID-SEAT` / ABORT-SEAT | `plan69.SEATS`, `s69_score.sha_problems` |
| hint | both ends' pipe echo names the stage's hint | `VOID-WITNESS` | `place38_parse.make_row` |
| ρ | `window_reliable: true` on both ends (A, R, P, L); absent on E | `VOID-RHO` | `s67_score.window_reliable`; plan 69 checked it on RT and L only, so A and P are new |
| pacer | `offered-load pacing ACTIVE` with the stage's token (P, L, E) | `VOID-WITNESS` | `s69_score.row_of` |
| repair sent | sender's last `[DIAG]` `cod` > 0, and `[SPAN]` median rr > 0 | `VOID-NOREPAIR` | `s69_score.reading` (`cod`), `s67_score.readings` (rr) |
| repair used (rule 6) | receiver `[RFA] fill_coded` > 0 | `VOID-NOREPAIR-RX` | `s67_score.readings` (`rcv`) |
| law executes (CAND) | the registered gauge token prints, and reads its registered "ran" condition (e.g. > 0) | `VOID-INERT` | new: generic form of `hand_bind` > 0 |
| law absent (BASE) | BASE carries none of CAND's new tokens, when the change adds a gauge | `VOID-WITNESS` | VM batch 1 A1's seat witness |
| clause fields | every family field non-null | `VOID-WITNESS` | `s69_score.null_clause_fields` |

- **Repair witnesses do not apply to a hint that sends none.** At P with headroom and at L, `cod` may legitimately be small. The witness is `cod` > 0 summed over the row, not per tick. Plan 69b L read cod per source 0.022–0.028 on every row.
- **`fill_coded` > 0 holds on the stored rows** of plan 69b (every arm): A 835–39 993 (c2 and c8 together), L 2–10 per row (thin), RT 4 291–5 018, P 9 359–10 286. On L the witness is near its floor, so a registration that needs L states the expected count.
- **`VOID-INERT` applies on every off-Bulk stage.** Plan 69 registered it for g1 and A only, so stage L ran with `hand_bind` 0.000 on 6 of 6 G rows and nothing voided them (§18.4). Under this form, those rows would have been voided, and L would read `INERT` (§4.3).

### 4.2 Pinned law (rule 18)

When the changed law has a clamp, the registration names its bind gauge. Examples: the `[SPAN] rlaw=` bound shares, where `sat` is r_sat's bind fraction, and `spare_bind`. On each stage the CAND rows' post-boot bind share is classed with gate 7's rule (`validation-gaps-plan.md` §3, gate 5 seeds, and §3b): PIN when every row is ≥ 0.5, moving when every row is below, MIXED otherwise.
- A PIN stage is not a witness stage (§4.3).
- Its clauses are still scored for no-regression: the outcome comparison does not rest on the law's shape.
- It is reported as a defect finding with its own ledger verdict, never as a footnote.

### 4.3 Stage witness: the law acts

On each stage, the changed law's gauge compares CAND against BASE: an exact one-sided rank-sum (`s67_score.exact_mw_p`) in the registered direction, at p ≤ 0.05.
- **When BASE cannot print the gauge**, the registration names a BASE-side reading of the same quantity. Example: S06's `taper=` and `cod` on BASE, against `pslot=` and `taper=0` on CAND.
- **When no BASE reading exists**, the stage reads `ACTS-UNREAD`. It can still score, but it cannot be the witness stage.

| stage reads | meaning | counts as the off-Bulk witness |
|---|---|---|
| `ACTS` | executes on every live CAND row, not PIN, moved at p ≤ 0.05 | yes |
| `INERT` | executes but does not move: `INERT-AS-DERIVED` in the taxonomy | no |
| `PIN` | the law's clamp binds (§4.2) | no |
| `BLIND` | more than half of the stage's CAND rows void as `VOID-INERT` | no |
| `ACTS-UNREAD` | no BASE reading to compare | no |

**The guard needs at least one core or required-extension stage reading `ACTS`.** Otherwise the verdict is `GUARD-BLIND`, which does not merge, whatever p reads. That is the node's rule: an inert or never-fires reading needs a witness that its precondition held.

## 5. Absolute clauses (gate 8, on both arms)

A differential guard passes a defect present on both arms. Today's formula defects were all of that kind (`validation-gaps-plan.md` §0, cause 1). These clauses compare each arm with a truth independent of the engine.

### 5.1 The clauses

| clause | reading, per row and leg | band | where | source of the fields |
|---|---|---|---|---|
| **T-loss** | fed loss (`[DIAG] p<i> plc=`, last value) over the harness's per-datagram wire loss (`[TRUTH] leg=<i> loss=`, rule 19) | [0.90, 1.10], per row, never per median (gate 2) | every stage | `lib.sh` `truth_line`; reader `hoff69/post/evict.py` |
| **T-count** | the in-flight count over store outstanding `sout=` | `UNBANDED`, printed only | c2 only: at c8, `sout=` is the whole store (`inflight-count.md` §4) | the `[DIAG]` count; `ifd=` after the E15 fix |
| **T-complete** | at R: every CAND row whose witnesses hold completes wherever every BASE row completes | absolute | R, and E at its own clause | `s67_score.score_r1` (VM batch 1 R1) |

### 5.2 How they decide

- **CAND out of band where BASE is in band** reads `ABS-FAIL`, a FAIL of the guard whatever p reads.
- **Both arms out of band in a class on the owed list** (`tools/l1/truth_owed.txt`, gate 2: an open node and a date) reads `NEEDS-MORE-<node>` for that cell. Its clauses are printed and kept out of the family, and no PASS is drawn from that cell.
  - Gate 2's one exception: the guard of the change that fixes that input is scored on the ratio itself. CAND must read in band on every row and leg.
- **Both arms out of band in a class not on the list** is a new defect finding on main. The cell reads `NEEDS-MORE-<new node>` until the node exists.
- **BASE out of band, CAND in band** (plan 69's G at c8 Auto: G 0.99–1.01, B 1.20–3.22): the cell still reads `NEEDS-MORE-<node>`. Its outcome clauses compare CAND with a BASE whose loss feed is dishonest, so part of any gain is BASE's defect. The one exception is gate 2's: when the change is that input's fix, the ratio is scored on CAND, and the cell's clauses enter the family.

**Today's consequence: c8 Auto is out of every PASS.**
- Main reads fed/truth 1.20–3.22 on c8 Auto leg 0 (plan 69b B, 6 of 6 rows, `post/evict-a.out`; ledger E06, node `rate-defect-loss-feed-local-drops`).
- So stage A's c8 cell reads `NEEDS-MORE-rate-defect-loss-feed-local-drops` until that fix lands.
- **A placement-law change** is the hard case. Its effect needs more than one path, and c2 is single-path. Its only multi-path stage is c8, so it has no `ACTS`-eligible stage and cannot merge before E06's fix. That follows from gate 2's rule as reviewed. It is listed for the owner (§10).

## 6. Arms and seats

- **CAND against BASE.** BASE = main at the merge base of CAND, pinned by commit, built by the rehearsal. CAND = the branch head. This is plan 69's seat model: the rehearsal builds and records the shas, and the session installs them (67g's pattern).
- **A default-off arm** runs three arms per off-Bulk cell: B (BASE), Z (CAND arm off, the scored merge question) and G (CAND arm on, reported). This is plan 69's pattern, and the arm-off witnesses are plan 69's (§17.1).
  - The stage's law witness (§4.3) is read on G. Z's question is identity, and Z cannot move the law.
  - Making the arm the default is a separate registration, scored G against B.
  - This is the third label gate 4 asks for: a default-off merge is labelled as one.
- **Env:** `RWM_GEN=0 RWM_DIAG=1`, plus 41d's `RWM_RTOBS=1 RWM_RDIAG=1` on every row. Every arm env is on the battery's `env -u` scrub list.
- **DIAG costs belong to the row.** G2's arms-off build cost CPU under DIAG at RT (§18.2). When a CPU clause flags on a build whose only CPU difference is DIAG-gated, the registration may attribute it only with a trace-identity check (plan 69's 28-of-28 Realtime traces) and the owner's word. It never turns the clause green.

## 7. Budget against the five-hour cap

The figures are measured row times, plus registered allowances.

| piece | rows | per row | seconds | basis |
|---|---|---|---|---|
| installs, parser test, tools reuse | | | 260 | plan 69a/69b |
| G (plan 41d, Bulk) | 96 | | 2 930 | 67g 2 926 / 2 932; 69a 2 887 / 2 914 |
| A, c2 + c8 | 48 | 80 | 3 840 | VM batch 1's estimate; plan 69b A read 59 (2 138 s for 36) |
| R, c2 | 24 | 30 | 720 | plan 69b RT read 15 (535 s for 36); plan 69's registered figure |
| P, c2 | 24 | 75 | 1 800 | plan 69b P read 64 (766 s for 12) |
| **core, typical** | 192 | | **9 550 ≈ 2.65 h** | |
| replacements, one run per stage (≤ 4 slots, 10 min) | | | 2 400 | plan 69's allowance |
| **core, registered worst case** | | | **12 600 (3.5 h)**; `LD_HARD` = launch + 4 h | under the 5 h cap |
| L | 24 | 75 | 1 800 | plan 69b L read 63 |
| E, plus its test-seams twins | 12 + 12 | 65 | 1 560 | VM batch 1 R2 (block E rows about 62 s) |
| C, per cell | 36 (CAND only: 3 presets × 2 nudges × 6) | 80 | 2 880 | as A; §51 ran 76 rows per cell |
| default-off: a third arm on every off-Bulk cell, plus a second 41d stage | +48 off-Bulk, +96 G | | +6 110 | 24 × 80 + 12 × 30 + 12 × 75 + 2 930 |
| rehearsal (own session) | one row per (stage, arm) | | about 4 500 | plan 69's registered rehearsal figure |

**Session rule.** One session runs G plus the core. When the core's worst case plus the required extensions exceeds 4 h, the extensions run in a second session with its own `LD_HARD`, on the same installed binaries. The guard's label waits for both. A default-off change always takes two sessions: the core's worst case plus 6 110 s exceeds the 5 h cap. Plan 67's truncation rules apply: a stage with under 1 800 s left is not started, and a cut stage is scored at the n it reached and reads no PASS.

## 8. The stored guard file (what gate 4's check reads)

The scorer writes `docs/l1-raw/<plan>/guard.txt`. Lines are fixed and greppable, one fact per line, and values are never `-` unless the reading is absent:

```
GUARD-FORM offbulk-v1 registration=<docs path>@<commit>
GUARD-SEAT BASE commit=<40 hex> bin_sha=<64 hex>
GUARD-SEAT CAND commit=<40 hex> bin_sha=<64 hex>
GUARD-STAGE G hint=bulk live=<n>/<N> verdict=<PASS|FAIL|...> p=<p>
GUARD-STAGE <A|R|P|L|E|C> cell=<cell> hint=<hint> live=<cand>/<N>+<base>/<N> repair_tx=<ok|fail> repair_rx=<ok|fail> law=<token> law_reads=<ACTS|INERT|PIN|BLIND|ACTS-UNREAD> law_p=<p> truth=<IN-BAND|ABS-FAIL|NEEDS-MORE-<node>|UNBANDED> scored=<yes|no>
GUARD-ABS <T-loss|T-count|T-complete> stage=<s> cell=<c> base=<min..max> cand=<min..max> band=<lo..hi|UNBANDED> verdict=<...>
GUARD-FAMILY clauses=<k> p=<p> argmin=<stage/cell/clause> trade=<none|clause list> calibration=<SHOWN <path>|OWED>
GUARD-VERDICT <PASS|TRADE|FAIL|GUARD-BLIND|NEEDS-MORE-<node>|UNSCOREABLE|NO VERDICT|TRUNCATED> default_off=<yes|no> cand=<40 hex> base=<40 hex>
```

- **For gate 4,** a law fix needs a `guard: <path>` commit line naming such a file. The file must carry `GUARD-FORM offbulk-v1`, `GUARD-VERDICT PASS` (or `TRADE` with an owner line in the merge commit), and `cand=` equal to a commit in the pushed range or an ancestor whose `raptorpath/` tree equals the head's. It must also carry at least one off-Bulk `GUARD-STAGE` line with `law_reads=ACTS` and `scored=yes`.
- **The host re-score** of the saved run directory is the label of record, as in plan 69 (§17.4). The VM's own file sits beside it, and the two must agree exactly.

## 9. Registration template

A registration of a law change copies this block, fills every field, and commits it before VM contact (protocol item 1). Anything not listed takes this form's default.

```
## Off-Bulk guard (form: docs/derivations/guard-offbulk.md, offbulk-v1)
- Change: <branch> <commit>; fixes: <node-id>; ledger rows: <ids>; default-off arm: <no | env token>
- BASE: main <commit> (merge base); CAND: <commit>
- Changed law: <file::fn>; formula in the paper at <section> (CLAUDE.md formula-first)
- Law gauge: token <name=>; "ran" condition <e.g. > 0>; direction CAND vs BASE <up|down>;
  BASE reading <same token | proxy: ...>; clamp bind gauge <token | none>
- Stages: core A, R, P; extensions required by section 2.2: <L|E|C|none>, each with the ledger input that requires it
- Headroom (rule 16): per cell, shaped capacity and BASE's stored utilisation <source rows>; clauses dropped: <none | ...>
- Trade clauses: <none | stage/cell/clause, band, source arm and rows (never a Bulk arm for repair)>
- Absolute clauses: owed classes at this date <from truth_owed.txt>; cells reading NEEDS-MORE: <e.g. A c8, E06>;
  is this change the fix of an owed input? <no | node, then the ratio is scored on CAND>
- Predictions: per family clause, CAND/BASE median with its source arm; law gauge expected value per stage
- Budget: rows per stage from section 7; worst case <s>; LD_HARD <offset>; sessions <1 | 2>
- Seeds 42, 7; 12 + 12 per cell; N_PERM 10 000; seed 4141; PASS iff p > 0.05 and section 4.3 and section 5 hold
```

### 9.1 Dry run on two changes

**S06 (VM batch 1 guard 2).**
- **Law gauge:** `pslot=` on CAND with `taper=0`. The BASE reading is `taper=` > 0 (the copies). Direction: copies down, coded up. A reads `ACTS` (taper 59 k → 0 at c2; cod 41 k → 96 k).
- **Extensions:** E is required, since the slot site sheds under eviction. R2 was E.
- **Outcome:** the family flags c2 and c8 client CPU per GB (+15.6 %, +20.9 %, p 0.0001). The c8 delay gain (5.7 → 1.3 s) is not a family clause (one-sided). Without T-loss, that reads `FAIL`, or `TRADE` if CPU had been registered as one.
- **T-loss:** reads `ABS-FAIL` at c8. The no-copy CAND read fed/truth 1.26–2.12 on leg 0 on 12 of 12 rows, where the copy arms read 1.00 (gate 2's seed, `plc_rows.out`). `ABS-FAIL` overrides both, so the verdict is `FAIL`. The form would have caught E06 at the merge, which batch 1's guard did not.
- **Per-change additions:** none needed. The gauge, the BASE proxy and E come from the template's fields.

**E15, the honest in-flight count (`model-fix-inflight-count`).**
- **Law gauge:** `ifd=`, `lgc=`, `swp=` (CAND only). The BASE reading is the same count against `sout=`.
- **T-count is the fixed input:** gate 2's exception applies, so it is scored. BASE red (about 35 against about 2 000 at c2), CAND inside the band the registration takes from gate 6's sim floor: count ≥ the datagrams on the link.
- **Extensions:** C is required by §2.2's rule. The count feeds the repair clamp's spare (K04), and the call site takes `flat_rate = window_rate.min(spare)` (`net/emit_source.rs:574-580`), where `window_rate` is the δ-reading rate law. The node asks for the same ("off-Bulk and preset-continuity stages").
- **The readers (K04, K05) act at c8.** That is placement, so §5.2's c8 hold applies. The guard's `ACTS` stage is A c2 on T-count, and K04 and K05 move to their own guards after E06.
- **Per-change additions:** none, beyond naming T-count as the fixed input, which the template asks for.

## 10. What exists and what is missing

Harness pieces on `harness69` `1c225470`. That branch is plan 69's harness and is **not on main** (39 commits ahead). Against main, its `tools/l1` adds `plan68.py`, `plan69.py`, `s68_report.py`, `s69_score.py`, `s69_report.py` and `loopdiag_p69.sh`, with their tests (`test_harness68.py`, `test_s68.py`, `test_plan69.py`). It modifies 27 shared files (and lacks main's `test_export_readset.py`), among them `loopdiag_battery.sh`, `loopdiag_run_all.sh`, `place38_parse.py` and `s67_score.py`. The P and L cell codes and pacer tokens come from `plan68.py`, which is not on main either.

| need | implemented by | state |
|---|---|---|
| seats from the rehearsal, sha pins, ABORT-SEAT strings | `loopdiag_p69.sh` §0b–3, `plan69.SEATS` / `PIN_PREFIX` | exists (plan-69-specific constants) |
| stage tables, rotated interleave, cell spec per hint, pacer and ρ env | `plan69.table`, `cell_spec`, `armspec`, `STAGE_*`, `ARM_ENV` | exists; stage set hard-coded to K, A, RT, L, P |
| 41d stage G with seats rebound | `loopdiag_battery.sh` `LD_PLAN=41d`, `s69_score.score69g` | exists |
| row parse, hint, ρ, pacer, sha, `VOID-NOREPAIR` | `s69_score.row_of`, `witness_problems` | exists; `VOID-NOREPAIR` on stage A only, `VOID-INERT` on g1 and A only |
| rr, `fill_coded`, `[SUCC]`, `rlaw=` / `rsat=` | `s67_score.readings` | exists (on main too) |
| rank-minp over clause pools | `place41b_score.statistic_rank`, `s67_score.rank_minp_mc` / `rank_minp_exact`, `exact_mw_p` | exists; pools keyed by cell, so A c2, R c2 and P c2 collide |
| completion clause | `s67_score.score_r1` | exists |
| budget guard, truncation, stop sidecars, host re-score | `plan69.BUDGET_S`, `loopdiag_run_all.sh`, `s69_score.stops_line` | exists |
| median tolerances as effect sizes | `s69_report.tolerances` | exists; prints Z pairs only on A and RT |
| **off-Bulk family scorer** | none | **missing:** pools keyed by (stage, cell), the §3.2 family, trade clauses, `GUARD-FAMILY` |
| **generic law gauge witness** (executes, acts, PIN) | none (`hand_bind`, `taper`/`pslot` are per-plan) | **missing:** a token, condition and direction from the registration; `l1common.field` reads the token |
| **receiver repair witness** as a void | reading exists (`fill_coded`) | **missing** as `VOID-NOREPAIR-RX` |
| **T-loss in the scorer** | `hoff69/post/evict.py` (post-data script) | **missing:** `tools/l1/truth_check.py` and `truth_owed.txt` (gate 2, `meas-gate-truth-ratios`); the both-arm rule of §5.2 (`meas-gate-guard-absolute`) |
| **T-count** | `inflight-count.md` (branch `inflight-diag`) reading | **missing**; `UNBANDED` until gate 6 |
| **guard file** (§8) | none | **missing**; gate 4's reader is `infra-gate-merge-rule` |
| **registration-driven plan module** | `plan69.py` per plan | **missing:** `plan_offbulk.py` reading the §9 block (seats, CAND env, extensions, gauge) |
| **off-Bulk A/A calibration** | the stored 12-row arms (§3.3) | **missing**, one script and one run on stored rows |
| stage C | `s51_score.py` T1, `plan51.py` | exists for §51's seats; needs a CAND-only table |
| stage E with twins | `s67_score` R2, `loopdiag_p67.sh` | exists for plan 67's seats |

### 10.1 Harness template

The shape the missing `plan_offbulk.py` takes. It is the `plan69.py` pattern with the stage set made data. It is kept here, not in `tools/l1`, because the modules it reuses (`plan69`, `s69_score`) are not on main.

```python
# plan_offbulk.py: the off-Bulk guard (docs/derivations/guard-offbulk.md, offbulk-v1); one registration = one REG dict
FORM = "offbulk-v1"
CORE = ("a", "r", "p")
EXT = ("l", "e", "c")
STAGE_CELLS = {"a": (C2, C8), "r": (C2,), "p": (C2,), "l": (C2,), "e": (C2,), "c": (C2,)}
STAGE_HINT = {"a": "auto", "r": "realtime", "p": "auto", "l": "realtime", "e": "realtime", "c": "auto"}
STAGE_RHO1 = {"a": True, "r": True, "p": True, "l": True, "e": False, "c": True}      # E is the evicting stage
STAGE_PACE = {"p": "PC", "l": "LR", "e": "PM"}                                       # plan 68 / plan 67 cell codes for RWM_PERF_RATE_MBIT
FAMILY = ("goodput", "cpu_cli/GB", "cpu_srv/GB", "inorder_delay_mean")               # E: delivered fraction + cpu; C: s51 T1
N_GROUPS = 12                                                                        # 12 + 12 per cell, seeds 42 / 7 alternating

REG = {      # filled from the registration's section 9 block, committed before VM contact
    "plan": "<id>", "base_commit": "<40 hex>", "cand_commit": "<40 hex>", "default_off": None,   # or the arm's env token
    "extensions": (),                                                                # from section 2.2, each with its ledger input
    "law": {"token": "<name>=", "ran": "> 0", "direction": "up", "base_proxy": None, "bind": None},
    "trade": (),                                                                     # (stage, cell, clause, band_hi, source)
    "fixes_input": None,                                                             # e.g. "T-count" for E15
    "drop_goodput": (),                                                              # (stage, cell) under 5 % headroom
}

def arms(reg):
    return ("B", "Z", "G") if reg["default_off"] else ("B", "C")

def stages(reg):
    return CORE + tuple(reg["extensions"])

def witness_problems(stage, cell, arm, w, reg):
    out = []
    if w["cod"] is None or w["cod"] <= 0 or not (w["rr_med"] or 0) > 0:
        out.append(("VOID-NOREPAIR", "repair not sent"))
    if not (w["fill_coded"] or 0) > 0:
        out.append(("VOID-NOREPAIR-RX", "repair not used at the receiver (rule 6)"))
    if arm in ("C", "G") and not law_ran(w, reg["law"]):
        out.append(("VOID-INERT", "changed law's gauge did not run"))
    if STAGE_RHO1[stage] and not (w["wr_cli"] and w["wr_srv"]):
        out.append(("VOID-RHO", "window_reliable missing"))
    if stage in STAGE_PACE and not w["pace_ok"]:
        out.append(("VOID-WITNESS", "pacer echo"))
    return out

# scorer: statistic_rank over pools keyed (stage, cell), FAMILY minus NEEDS-MORE cells and drop_goodput;
# law_reads per stage (section 4.3) by exact_mw_p; T-loss per row and leg (section 5); then the section 8 lines.
```

## 11. Open, for the coordinator and the owner

1. **The c8 hold (§5.2).** Under gate 2's rule as reviewed, no placement-law change can merge before `rate-defect-loss-feed-local-drops` is fixed. The alternative is to let c8 Auto clauses that do not read fed loss score. The guard's outcome clauses (goodput, CPU, delay) read no engine input, but gate 2 says "no guard PASS is drawn from such a row". That is the owner's call. This form follows gate 2 as written.
2. **Level.** The level is 0.05 per guard (about 9.8 % combined with 41d for a no-effect change). Splitting it to 0.025 each would cost power on the Bulk guard, whose calibration is at 0.05. Kept as the precedent, and stated.
3. **Off-Bulk calibration** (§3.3) before the first guard on this form.
4. **Stage C's cost** (36 rows per cell) falls on every δ-reading law and on what composes with one. If that proves too dear, a host-sim continuity test may stand in, but only once the sim is trusted on that law (gate 6).
