# Group G: the retention-selected seat branches (ledger G01–G04, G06–G12)

Read on `main` `5100bc6e` (2026-12-01). No engine run was made; every number below is from code reading,
from a stored document, or from arithmetic shown in place. Scratch: `ledger-plan\G-work\bitcount.py`
(lists the deny test's identifiers per line, for the per-site counts in each row's item 8; it is
line-based, so it over-counts where a name sits inside a multi-line string).
Not read: the guard registration on branch `adr84-guard-registration`, beyond a keyword search.

**After review (2026-12-01).** An independent review ran six engine sim cells in Docker (the `sim_slow_leg_bound`
child, seed 42, 6 MB, 2.5 % loss, two paths; logs `scratchpad\dk\out-greview\`, script
`scratchpad\G-review\run.sh`) and a model of the release count (`scratchpad\G-review\g02.py`). I re-read
the logs (`G-work\readcells.py`) and re-ran the model on the host; both agree with the review. Changed
claims below are struck through and kept, each with a note under this date. What changed:
- G01: the red test was green on `main`, two predictions were wrong at Auto, and the label is now PLAN;
- G02: two bounds were too tight;
- G03 and G12's refresh half: labels now PLAN; cells restated; G12's "always" was too strong;
- G09, G10, G11: their tests assumed one answer to the open receiver question, and are now conditional;
- 0.8 and Order step 2: bounds do exist for some sites, and the proposed bounding file needs an owner nod.

Every cell is one seed: its numbers are witnesses, not rates.

**Naming.** "Site C10" is ADR-0084 Amendment 1 item 4's site list (C1–C12). The ledger has its own rows
C10 and C11 (repair margin, repair debt). This file writes "site C10 (G10)" for the first kind.

## 0. Facts that hold for every row

**0.1 There is no ρ in the engine today.** Retention enters as the bool `window_reliable`
(`config.rs:326`, `unwrap_or(hint != Realtime)`); `contract_rho` is the literal 1.0
(`sender_policy.rs:616`). So:
- a ±2 % test on ρ cannot run on `main`. It waits on a numeric dial: `window_rho` (ADR-0084 Amendment 1
  item 1, frozen) or the lifetime T (three knobs, proposed);
- the test that is red **today** is a two-point routing test on the bool: the same arm must run with the
  flag true and false ("T-route" below).

**0.2 The nudge convention, once a dial exists.** ρ's preset points are 1 (Bulk, Auto) and 0.99 (Realtime,
declared in ADR-0084 decision 6). ρ·1.02 leaves the domain, so the nudge is on 1 − ρ, the quantity every
formula reads:

```text
   G_ρ  =  { 1 ,  1 − 1/(2·S_src) ,  1 − 0.01/1.02 ,  0.99 ,  1 − 0.0102 ,  0.97 }
   budgets ⌊(1 − ρ)·S_src⌋ at S_src = 12 147 (the Realtime N = 2 sim cell):   0, 0, 119, 121, 123, 364
```

- At ρ = 1 the end is one-sided: the test is **identity** against 1 − 1/(2·S_src), where the budget is 0
  on both sides (`rho-step-sites.md` §3 clause 5: sim trace byte-identical).
- At 0.99 the ±2 % points move the budget by at most 3 seqs of 12 147. A site observable may move by what
  3 give-ups can cause plus seed noise; a larger move is a step.
- Under three knobs the same test is T·{0.98, 0.99, 1, 1.01, 1.02} at T = 0.4 s, H likewise at its named
  value, and identity at T = ∞ and H = ∞ (`three-knobs.md` §4 "Nudge points", §2.10).

**0.3 Most sites are "one arm at every ρ".** The continuous form reads no ρ at all; the branch is deleted.
That is a retirement, not a blend, and its continuity test is the routing identity plus a source pin
(the site's function takes no bit). No interpolation is invented below.

**0.4 What "without an ADR-0084 site" means here.** Every G row is, by definition, a named item-4 site of
ADR-0084 Amendment 1, so no row is outside the ADR in the listing sense. The useful question is narrower,
and each row answers it:
- (a) does the rewrite need a mechanism the frozen build has not built: the store at every ρ (brief A1,
  A2), the pause at every ρ (A4, A5), the path map kept to `ack + 1` (A7), the verdict set V and its
  budget (B1), the floor and protocol v11, the count `G_rx`?
- (b) does it edit Amendment 3's `rho1-debt-exception` block (the deny test parses that block from the
  ADR file)?

Four rows need neither: **G01, G03, G04 and G12's refresh half.** They also read neither ρ nor T, so they
are the same change under ADR-0084 and under three knobs. But their Realtime behaviour change was accepted
by the owner inside the ADR-0084 process (2026-11-21), one day before the owner stopped that process
(roadmap `model-rho-step-sites`: "Nothing new builds on it until the owner reviews it"). So they are
marked **owner re-confirmation needed**, not "go".

**After review (2026-12-01).** "Free" means only "needs no unbuilt mechanism". It does not mean derived. The labels
were uneven (G02 was PLAN while G01 was DERIVED), so one rule now applies to all rows: a row is DERIVED
only if (a) its form is complete, (b) every symbol in it exists on `main`, and (c) it puts no constant
on a default path whose own ledger row reads UNDERIVED. G02 fails (b): its store does not exist below
ρ = 1. G01 (T = 0.15 and w_div = 1.0, K06 and K07), G03 (the packet threshold, C02) and G12's refresh half
(2, 25 ms, 100 ms, C07) fail (c). All four are PLAN. G04 stays "DERIVED (scope only)": its gate is off at
every preset, so it puts nothing on a default path. Relabelling G03 and G12's refresh half is my own
application of the rule; the review asked for G01 only.

**0.5 The answers for the receiver rows are stacked, and none is accepted.** For G09–G12:

| layer | date | says | status |
|---|---|---|---|
| ledger `fix_class` | Am. 1 first reading, 11-20 | a receiver budget `(1 − ρ)·frontier`; budgeted drop; `b(δ)·SRTT` | superseded by every layer below |
| R1, floor-only | `rho-step-sites.md` §1, 11-20 | no ρ and no give-up at the receiver; pass only below the sender's floor | owner: "not decided as final" (§8 answers) |
| Amendment 3 + design U | 11-21 | old arm stays, keyed on the bit, until a release rule `H_o = ω·d/δ` | accepted 11-21; ω not measured (`meas-disorder-price` is blocked) |
| `tail-and-hold.md` | 11-22 | count only floor passes; event rule E0 for the floor hold | awaiting owner |
| freeze | 11-22 | owner rejected the ADR as it stands | in force |
| three knobs L6 | 11-23 → 11-27 | `t_rel = min(t_detect + H, t_F + H_f)`, H declared at the receiver | Proposed; simulated: one path established, two paths open (§18) |

**0.6 Three knobs is a proposal** (`model-three-knobs`: in-progress; engine part gated on owner acceptance,
an ADR and the paper text, `three-knobs-proof-plan.md` §7.2). Under it ρ is deleted as an input
(`three-knobs.md` §6) and the flag's meaning is T = ∞. Two consequences for this group:
- "continuous in ρ" becomes "continuous in T (sender) and H (receiver)";
- T is resolved from (hint, kind of hand-over): an object gets T = ∞ at every hint (§13.3). Every existing
  Realtime test cell is an object transfer, so the rows' `reach: rho < 1 (Realtime default)` would shrink
  to datagram and tunnel streams at Realtime.

**0.7 The deny test** (`raptorpath/tests/rho_deny_list.rs`). It counts identifier occurrences per
(file, scope) and requires `tree == ACCEPTED + DEBT` exactly. Most scopes are shared by several sites, so
a rewrite usually **lowers a count and a ceiling**; a table row leaves only when its scope reaches 0.
Ceilings today: `DEBT_ROWS_MAX = 30`, `DEBT_COUNT_MAX = 90`, `EXCEPTION_ROWS_MAX = 13`. `ACCEPTED` rows must
map to a row of Amendment 3's block; shrinking that block edits an ADR that is under owner review.

**0.8 ~~No behaviour bound exists.~~ No per-site bound exists for the sender sites.** Every row's ledger `evidence` names a test in
`raptorpath/tests/rho1_debt_bounds.rs`, "owed with the ADR-0084 engine change". The file does not exist and
that change is frozen. ~~Today the sites are pinned by reader count only.~~ CLAUDE.md asks for "retire a site
or bound it with a test". A flag-based bounding file on `main` (the Amendment 1 item 4 shape: routing
witness at flag true and false, the step's observable recorded, an absolute bound where one exists) ~~is
tests only, builds on nothing frozen, and is the one action open for all eleven rows now.~~ Proposed name:
`raptorpath/tests/rho_step_bounds.rs`.

**After review (2026-12-01).** Both struck claims were wrong.
- **Two-point tests on the bool exist.** `net/delivery.rs` (`reliable_*` against
  `evict_full_channel_drops_and_never_holds`), `tests/reliable_delivery_hold.rs`, `net/reorder.rs`
  (`reliable_*` against `evict_policy_force_delivers_on_expiry`), `net/tests.rs:52–60` (the request scope)
  and `:259` (the hold), `sim_lost_tail.rs`, `sim_mixed_rho.rs`, `sim_shed_reach.rs`. They pin both arms
  of sites C6, C9, C10 and C11. **Missing:** a per-site bound for the sender sites C1–C4 and C7, and for
  C12.
- **The proposed file is not "tests only" and not free.**
  - `SenderPolicy` and `WindowDelivery` are `pub(crate)` and `mod sack` is private. So the G03 and G04
    predicates, the G10 delivery tests and the G02 property test are in-crate unit tests, not an
    integration file.
  - G09 needs per-writer pass counters and G01 a `dup_skipped ∧ primary = slow` counter: source changes.
  - In this document a bound of today's step is written for G02 and G11 only. The other "red today" tests
    are red-first tests of a rewrite, not bounds.
  - Three of them invert pins that exist: `net/tests.rs:60` (`!request_law_armed(false, false, true)`),
    `delivery.rs` `evict_full_channel_drops_and_never_holds`, `reorder.rs`
    `evict_policy_force_delivers_on_expiry`. The rewrite commit flips each pin; a parallel file would
    contradict them.
  - It is the frozen plan's step 9 under a new name. **It needs the owner's nod like any other step.**

**0.9 Settings for every flag-false sim cell named below (after review, 2026-12-01).** This applies to
the cells of G01, G02, G03, G06, G07, G09 and G12:
- `SIM_PACE_MBIT=20`. Unpaced, the flag-false sender served no gap in the stored cell (0 resends, 1 624
  holes passed by the receiver), so no site of this group is exercised.
- `SIM_SLOW_MBIT` wherever a slow leg is meant. `SIM_SLOW_DELAY_MS` alone does nothing
  (`tests/sim_support/mod.rs:219–220`).
- In the stored cells every flag-false run ended at the sim's time limit, not at completion, so counts
  are read at the end of the run, not at "done".

## Summary

| row (site) | newest cover | form | needs unbuilt ADR-0084 mechanism? | status |
|---|---|---|---|---|
| G01 (C1) placement | `rho-step-sites` C1; no knob | §5.7 law at every ρ; branch deleted | no | ~~DERIVED (scope only)~~ PLAN (after review); owner re-confirm; N ≥ 2 guard |
| G02 (C2) SACK release | `rho-step-sites` C2; three knobs L7 presumes it | release at every ρ, H from the sent counter | yes: store, pause | PLAN, ADR-0084 frozen |
| G03 (C3) `recov_mp` | `rho-step-sites` C3; no knob | hole law at every ρ; branch deleted | no | ~~DERIVED (scope only)~~ PLAN (after review); owner re-confirm; after G12 refresh |
| G04 (C4) `recov_sp` | `rho-step-sites` C4; no knob | as G03 at N = 1, gate off | no | DERIVED (scope only); no default change |
| G06 (C6) request arms | owner (a) 11-21; three knobs §10 step 5 | one per-seq rule for gaps and requests | yes: store, verdict or L2 | PLAN, frozen |
| G07 (C7) Copa feed | `rho-step-sites` C7 (corrected by Am. 2); no knob | credit net of passed seqs | yes: who passed what | PLAN, frozen |
| G08 (C8) corners | Am. 3 keeps the refusal; three knobs: H = 0 for one corner, T = ∞ for objects | refusal deleted | yes: floor on the out-of-order frontier; edits the block | PLAN, frozen |
| G09 (C9) reorder buffer | three knobs L6 (§2.6) | `min(t_detect + H, t_F + H_f)` | yes: floor; edits the block | PLAN, owner decision |
| G10 (C10) full channel | **nothing newer than R1**; three knobs silent | hold at every ρ (candidate) | yes: pause; edits the block | PLAN, owner question |
| G11 (C11) shed arm | three knobs deletes it (§6) | no local arm; H declared, H_f measured | yes; edits the block | PLAN, follows G09 |
| G12 (C12) hole timer | Am. 3 refresh half; three knobs models the refresh | `min(t_nack + refresh, t_req, release terms)` | refresh half: no; expiry half: yes | ~~refresh DERIVED (scope only)~~ refresh PLAN (after review); expiry PLAN |

---

## G01 placement split (site C1)

1. **Triage.** Root inputs: none from ρ. The law's own inputs are K05 (cost, depends on E15), K06
   (T = 0.15), K07 (w_div). Covered: `rho-step-sites.md` §2 C1, complete (reason for the split: none, a
   rollout scope from `4cf6b9b1`). Three knobs: no knob replaces it; the offline simulation's two-path
   model places first sends with a fixed φ = 0.5 and never runs this law (`three-knobs.md` §17.7), and two
   paths is its "open design problem" (§18). ADR-0084: item-4 site, so its commit sits in the frozen build,
   but it needs no unbuilt mechanism (0.4).
2. **Sentence and formula.** "Every source and repair symbol is placed by one continuous marginal-cost
   rule" (paper §5.7), at all four sites (source, correction, NACK resend, repair margin):

   ```text
   P(i)  ∝  exp( −(c_i − min_j c_j) / T ) ,    c_i  =  Ê_i/ref  +  w_bw(δ)·r_i  +  w_div·ρ_fate(s, i)
   ```

   Shape: a distribution over the N active paths, sum 1, dimensionless; N = 1 gives 1; N equal paths give
   1/N; falling in c_i. No ρ. The deleted arm is an argmin with a hard `available() > 0` filter
   (`scheduler/mod.rs:490–535`), which is a threshold the law does not have.
3. **Provenance.** Ê_i, r_i: measured (the in-flight count inside Ê under-reads, E15: the NACK resend and
   the repair margin, two of this row's four sites, are the uncharged senders). w_bw(δ): declared dial.
   ρ_fate: measured from `source_path_map`. T = 0.15: none (K06 UNDERIVED). w_div = 1.0: none (K07).
   Those debts belong to K05–K07; this row adds no symbol.
4. **Status: ~~DERIVED (scope only)~~ PLAN (after review, below)**: one arm, no ρ; the law's own constants stay K06's and K07's debt.
   What is left is measurement. Inputs exist on `main` with the flag false: the window's seqs are in
   `source_path_map` (pruned at `win_start`, `sender_phases.rs:1405`), and a NACK seq is clamped to the
   window. This disagrees with `rho-step-sites.md` §5, which stacks C1 after the path map is kept to
   `ack + 1`: that is needed only for seqs below the window, which `main` cannot serve below ρ = 1 anyway.
   **Prediction, written now,** for a Realtime N = 2 skewed cell with the flag false:
   - Bulk and Auto rows: identical (the kept arm);
   - ~~the primary placement share on the slow leg goes from 0 to the law's fixed point (> 0);~~
     (true only at the Realtime preset; wrong in sign at Auto, see the note below)
   - **on the wire, source symbols barely move at exactly N = 2 under the Realtime hint**: the hint-keyed
     duplicate (S08, `emit_source.rs:509`, `redundant_source_path`) already puts every source symbol on the
     other leg whenever that leg has cwnd room (stored, from a ρ = 1 cell: at c8 the slow leg takes 272k–591k hand-offs
     against 687–1 703 source placements, ledger S08 `regime`). Only symbols with primary = slow **and** a
     skipped duplicate ride the slow leg alone. The frozen guard registration predicts the rise from
     striping alone and does not mention the duplicate (keyword search of the branch: no hit). The frontier-delay rise the owner accepted ("up to the path skew,
     about 20 ms", `rho-step-sites.md` §8) is therefore predicted only for that share; a counter for it is
     owed (`dup_skipped ∧ primary = slow`);
   - ~~repairs and resends do move: their slow-leg share rises from 0.~~ (wrong: it starts at 100 % for
     coded symbols, see below)

   **After review (2026-12-01).** Stored sim cells, one seed each. Paced at 20 Mbit/s, slow leg 40 Mbit/s and
   30 ms, unless the row says otherwise. Counts are fast leg / slow leg.

   | cell | source first placements | coded symbols at the wire |
   |---|---|---|
   | Auto, flag false | 4 092 / 986 (19 %) | 0 / 466 |
   | Auto, flag false, slow leg 1 Mbit/s and 50 ms | 5 039 / 39 | 0 / 217 |
   | Auto, flag false, unpaced | 5 071 / 7 | 0 / 3 |
   | Auto, flag true (the law; last tick before completion, 4 617 of 5 078 placed) | 4 588 / 29 (0.6 %) | 129 / 243 |
   | Realtime, flag false (the preset) | 12 146 / 1 | 0 / 1 531 |
   | Realtime, flag true | 12 084 / 63 (0.5 %) | 400 / 744 |

   - **The pick is not "always the best leg".** It is an argmin over a state that moves. At Auto with the
     flag false it already puts 19 % of source on the slow leg and every coded symbol there. "From 0"
     holds for source only at the Realtime preset (1 of 12 147).
   - **Corrected predictions for this row alone, flag false, same cells.** The flag-true cells change
     every other site too, so these are orders of magnitude, not targets.
     - Realtime preset: source on the slow leg rises from 1 to the order of 63 of 12 147.
     - Auto with the flag false: source on the slow leg **falls**, from 19 % toward 0.6 %.
     - Coded symbols, both hints: from all on the slow leg to a split near 65 % slow.
     - Resends: the Auto flag-false cell sent 875, of which 799 were for seqs first placed on the slow leg
       and 76 for seqs first placed on the fast leg. The pick sends each to the other leg when that has
       room, so about 76 went to the slow leg (from the rule; not counted by destination). Under the law
       about half of the fast-origin resends go to the slow leg (the arithmetic below, fate term = 1).
   - **Post-hoc check of the formula against the flag-true cells** (idle legs, loss term left out; RTT
     22 ms and 62 ms from the stored `[DIAG]`): Ê/ref is 0.525 on the fast leg and 1.48 on the slow.
     Source: P(slow) = 1/(1 + e^(0.955/0.15)) = 0.17 %; stored 0.5–0.6 %. Coded, with the fate term near 1
     on the fast leg: P(slow) = 1/(1 + e^(−0.033/0.15)) = 0.55; stored 0.65. Same order; the gaps are the
     load and loss terms left out.
   - **Cause of the 19 %: not separated.** Two candidates: the pick's hard `available() > 0` filter, or
     its cost crossing through the loss term. Read over every active `[DIAG]` tick of the paced Auto flag-false
     cell (10 ticks; `scw` is the leg's scheduler cwnd, `p.cwnd`): the fast leg has room (`infl < scw`) on
     10 of 10, and its loss estimate is above the slow leg's on 5 of 10 (at t = 0.8 s: 1.4 % against
     0.33 %). That points at the cost, not the filter. Limits: ticks are samples, so a filter bind between
     ticks is not excluded; and at the Realtime preset the fast leg is the lossier one on 3 of 10 ticks
     while only 1 source symbol goes to the slow leg, so the hint's weights decide whether the loss term
     crosses. To separate them: a counter at the pick ("fast leg excluded by the filter" against
     "fast leg eligible, slow leg cheaper"), or the same cell at loss 0, where the loss terms are equal.
     Prediction: in the paced cell most of the 986 are by cost; at loss 0, paced, the slow-leg count falls
     to tens or fewer.
   - **Label: PLAN.** The scope argument is complete. But the rewrite puts T = 0.15 and w_div = 1.0 on the
     Realtime default, and neither has a provenance (K06, K07). Work, in order: K06 and K07, or an owner
     decision to extend them as shipped; the cause counter; the cells above with these predictions.
5. **Verify.**
   - ~~Red today, T-route: `c01_placement_law_at_every_rho`. Engine sim, `SIM_PATHS=2`, a slow leg
     (`SIM_SLOW_DELAY_MS`), `SIM_RELIABLE=false`, **Auto hint** (not Realtime: the duplicate masks the
     source site). Assert primary placements on the slow leg > 0 and repair placements on it > 0. Red now:
     both are 0 (argmin).~~
   - **After review (2026-12-01).** That test is **green on `main`**: 986 > 0 and 466 > 0. Replacements:
     - (a) In-crate and deterministic. At a frozen two-path scheduler state the pick returns the same leg
       on every call, while the law samples `place_probs`. With the flag false, 10 000 calls through each
       of the four sites must match `place_probs` within 3σ (0.2689 ± 0.013 at a cost gap of T). Red today:
       the share is exactly 0 or 1. It needs each site's choice lifted into a function, a source change.
     - (b) Engine sim, existing readout (`[BOUND] sent=`): coded symbols on the **fast** leg > 0 with the
       flag false. Red today in all four flag-false cells (0); 129 and 400 with the flag true.
     - (c) Reported, not asserted: source first placements per leg (`[C8CONV-S] sp=`).
     - Cell settings: `SIM_SLOW_MBIT` must be set, because `SIM_SLOW_DELAY_MS` does nothing without it
       (`tests/sim_support/mod.rs:219–220`); and `SIM_PACE_MBIT=20`, because the unpaced flag-false sender
       served no gap at all (0 resends, 1 624 holes passed by the receiver).
   - Absolute, on `place_probs` (no sampling): N = 1 gives 1.0 for source and repair in any state,
     `available() = 0` included; N = 2 equal costs gives (0.5, 0.5); a cost gap equal to T gives
     1/(1 + e) = 0.2689 on the dearer leg; a repair whose coverage rode leg A only, equal base costs,
     gives P(A) = 1/(1 + e^(1/0.15)) = 0.0013.
   - N = 1 identity: with one configured path the law and the pick return that path, ~~so the N = 1 sim
     trace is byte-identical before and after.~~ **After review (2026-12-01).** Plausible from the code; not shown
     by a run. Caveat found: the pick's fallback is path id 0
     (`unwrap_or(0)`), so with two configured paths, one down, and the live one at `available() = 0`, the
     pick can name the down path. The equality test must use one configured path.
   - ±2 %: the output is constant in ρ. T-route plus a source pin (no bit at the four call sites). In δ the
     continuity test is K05's.
   - Bind gauge: none in this row (the law's degenerate-argmin fallback is K05's).
   - Witness: per-leg primary and repair placement counts, both legs > 0, in the measured cell. c2 is a
     single-path cell and cannot witness this row.
6. **Falsifier.** In the Realtime N ≥ 2 guard cell the law reads worse than the pick beyond the registered
   bar (frontier delay p99 up by more than the skew, or goodput down): then the split had a reason after
   all and the row goes to the owner. Or the N = 1 trace differs.
7. **Cost and order.** Engine change, about 20 lines at four sites; VM guard with a Realtime N ≥ 2 stage
   and witnesses. The stage is **to be registered**: the frozen registration's skew cell (XK, `c2k20-100`,
   two legs with 20 ms skew, 12 + 12 interleaved rows) is the template, with arms main against main + this
   row, plus an Auto-hint arm with the flag false so the source site is visible. **After review (2026-12-01).**
   That arm shows the pick's own 19 %, not a zero; read it against the table in item 4. Needs the owner's
   re-confirmation (0.4). Honest pricing waits on E15 (through K05). Last of the four free rows.
8. **Deny test.** `net/emit_source.rs emit_source` 5 → 3 (lines 362, 795); `net/sender_phases.rs
   serve_gaps` 6 → 4 (lines 978, 1123). `DEBT_COUNT_MAX` 90 → 86. No table row leaves (A1, A2, A3 and B1
   share both scopes).

## G02 SACK release scope (site C2)

1. **Triage.** Root input: the store's scope. Release exists only where a store and a pause exist, and on
   `main` both are ρ = 1 only (`sender_policy.rs:628`, `mod.rs:1102`). Covered: `rho-step-sites.md` §2 C2,
   including a defect the rewrite would expose. Three knobs: no knob; L7's pause keeps `− |released|` at
   every T (§2.8) and L6's memory bound relies on it (§2.6), so the proposal presumes this rewrite.
   **ADR-0084 frozen**: needs the store at every ρ (A1) and the pause at every ρ (A4, A5).
2. **Sentence and formula.** "A SACKed seq leaves the outstanding count; its payload stays until the
   cumulative frontier passes it" (ADR-0060):

   ```text
   |released|  =  min( |S| ,  max( marks ,  |S ∩ [0,F)|  +  ( A − ((H_sent + 1 − F) − |S ∩ [F, H_sent]|) )⁺ ) )
                  ≤  |S ∩ (received ∪ passed)|
   ```

   Shape: a count, at most |S|; rising in A and in marks; no ρ, no N. The one change against today:
   `H_sent` is the highest seq **sent** (a counter), not the store's last key (`sack.rs:403`).
   Hand check of the defect: seqs 0..9 sent, the receiver holds only {9} (A = 1, F = 0), the sender has
   removed 9 from S. Last-key form: span 9, not_retained 0, released = 1, truth 0. With H_sent = 9: span
   10, not_retained 1, released = 0. A removal in the middle of S is already covered; only the tail is not.
   At ρ = 1 on `main` S is pruned as a prefix only, so `H_sent` equals the last key and nothing changes.
3. **Provenance.** S: the store (exists at ρ = 1 only; at every ρ it is ADR-0084 decision 2, unbuilt). F,
   A: measured, the newest report. marks: measured per-seq SACK marks. H_sent: a counter, new. "passed":
   depends on the receiver law, which is open (0.5).
4. **Status: PLAN.** The formula is complete, but it stands on an unbuilt store and an undecided receiver.
   Work once unfrozen: the engine sim, `sim_lost_tail` scenario, flag false. **Prediction now:**
   `released > 0` on some tick (today identically 0); ~~`released ≤ received_above` on every tick;~~ the
   outstanding high-water stays ≤ B + `emit_burst`; Bulk trace identical.
   **After review (2026-12-01).** `released ≤ received_above` is not an invariant. The gate reads the store
   (`net/mod.rs:2302–2308`) before the cumulative prune (`:3557`), so S can still hold seqs below F, and
   each counts as released. The per-tick bound is `released ≤ |S ∩ [0, F)| + received_above`. In the model
   the plain bound breaks in 5 517 of 20 000 random cases with nothing removed from S.
5. **Verify.**
   - Red today, on the pure function: `store_gate_released_bound_survives_a_verdicted_tail`. The property
     test of `net/tests.rs` with entries removed from S at random and at the tail; asserts ~~`released ≤
     |S ∩ received|`~~. Red through the last-key H (the hand check above). `main` cannot reach that state, so
     it is committed ignored with a roadmap reason.
   - **After review (2026-12-01).** The red result stands: hand check 1 (last key), 0 (H_sent), truth 0; in the
     model the last-key form exceeds the bound in 12 606 of 20 000 cases with tail removal, the H_sent form
     in 0. But the assertion must be `released ≤ |S ∩ (received ∪ [0, F))|`, the formula's own right-hand
     side. Against `|S ∩ received|` a **correct** implementation fails once the receiver passes seqs that
     are still in S (272 and 3 727 of 20 000 in the model's two pass cases). The test is in-crate
     (`mod sack` is private).
   - Bound for today's step (0.8): flag false gives `released ≡ 0`; flag true gives
     ~~`released ≤ received_above` per tick~~ `released ≤ |S ∩ [0, F)| + received_above` per tick.
   - Absolute: the two hand values above (1 wrong, 0 right); old and new functions equal on every input
     where the last key is H_sent.
   - ±2 %: the formula reads no ρ. On G_ρ: identity where the budget is 0; at 0.99 ± 2 % the per-tick
     bound holds in all three runs.
   - Bind gauges: the `min(|S|, ·)` clamp (predicted to bind never; a bind means the lower-bound proof is
     broken); the `( )⁺`; which term of the max wins.
   - Witness: `released > 0` with the flag false; `H_sent >` last key seen at least once.
6. **Falsifier.** Any tick with ~~`released > |S ∩ received|`~~ `released > |S ∩ (received ∪ [0, F))|`
   (after review, 2026-12-01) against the sim's own receiver set, or the outstanding high-water above
   B + burst.
7. **Cost and order.** Engine change inside the frozen build; nothing to do now except the ignored
   property test and the bound (after review, 2026-12-01: both need the owner's nod, 0.8). Waits on the
   store (ADR-0084 decision 2 or three knobs L7).
8. **Deny test.** `net/sender_policy.rs resolve` 10 → 9 (line 628); `net/mod.rs run_impl` (DEBT) 14 → 13
   (line 1102). `DEBT_COUNT_MAX` − 2.

## G03 multipath hole law scope (site C3)

1. **Triage.** Root inputs: none from ρ; the law's clocks are C01 (DISHONEST-INPUT, on E01 and E11) and
   its packet channel C02. Covered: `rho-step-sites.md` §2 C3 (reason: none; the stated one excludes
   generation only). Three knobs: no knob; the proposal uses "the engine's C3 hole law" as given
   (§13.1) and hands early reports at N ≥ 2 to it (§2.2). ADR-0084: item-4 site, no unbuilt mechanism.
2. **Sentence and formula.** "A gap seq is a hole once its live flight is older than 9/8 of its own
   path's clock, or 3 later same-path symbols are delivered" (ADR-0059):

   ```text
   fire(s)  ⇔  age_flight(s) ≥ 9/8 · max(srtt_p, ewma_p)   ∨   delivered_after_p(s) ≥ 3          N ≥ 2, every ρ
   ```

   Shape: per seq, on its own path's clock; time against time, count against count; no ρ. **A step in N
   remains and is not this row's:** at N = 1 the law is bypassed (`mp_hole_ripe` returns true,
   `recovery_laws.rs:231`) and the legacy gate `age ≥ srtt/2` runs (ledger C04).
3. **Provenance.** 9/8 and 3: cited (RFC 9002 §6.1.2, §6.1.1). Ages: measured. Clocks: measured, with
   C01's input debt.
4. **Status: ~~DERIVED (scope only)~~ PLAN (after review: the rule in 0.4; C02 reads UNDERIVED)**; the
   9/8, the 3 and the clocks stay C01's and C02's debt. Inputs
   exist on `main` with the flag false, inside the window: `nack_retx_at`, `retransmit_buffer`,
   `source_path_map`, and the per-path delivery evidence, which is folded from the gap reports
   themselves (`mp_ingest_evidence`, `sender_phases.rs:771`), not from the SACK channel that G02 gates.
   `rho-step-sites.md` conditions C3 on the path map kept to `ack + 1`; as in G01, that matters only below
   the window.
   **Prediction now,** engine sim, `SIM_PATHS=2`, skewed, flag false: `mpd_supp_law > 0` (today 0) and
   `mpd_supp_age` falls to 0; resends against gaps the scheduler created fall. The delivered share stays
   within noise at Realtime, because with its budget open the receiver passes a hole SRTT/2 after
   detection, before any resend can arrive (a resend needs about one RTT). The same flag also coalesces
   gap reports at every N (`take_gap_batch`, `sender_phases.rs:657`), so the N = 1 Realtime row can move.
   **After review (2026-12-01).** The cell must set `SIM_SLOW_MBIT` (the delay knob does nothing without it) and
   `SIM_PACE_MBIT=20` (unpaced, the flag-false sender served no gap). Stored cells, the `supp=` triple
   (cooldown / age gate / hole law):
   - flag false (the largest reading in each log): 1 271 / 1 382 / **0** at Auto, 28 / 38 / **0** at
     Realtime. The law's count is 0 today,
     as claimed.
   - flag true: 914 / 0 / 231 at Auto, 152 / 0 / 106 at Realtime.
   - At Auto with the flag false, 799 of 875 resends were for seqs first placed on the slow leg (986
     placements): the age gate fires on gaps the placement made, which is the law's target.
   - At the Realtime preset only 1 source symbol is placed on the slow leg and 8 resends are sent, so this
     row alone has little to suppress there. **Prediction restated:** large at Auto with the flag false
     (most of the 1 382 age suppressions and of the 799 slow-origin resends), small at the Realtime preset
     until G01 stripes source onto the slow leg.
5. **Verify.**
   - Red today, T-route: `SenderPolicy::resolve(reliable = false, gate on).recov_mp` is true (false now;
     after review, 2026-12-01: an in-crate unit test, `SenderPolicy` is `pub(crate)`);
     and `c03_hole_law_at_every_rho` on the sim cell above, `mpd_supp_law > 0`.
   - Absolute: srtt_p = 40 ms, ewma 30 ms gives a 45 ms threshold: 44.9 ms does not fire, 45.0 ms fires;
     3 delivered successors on the same path fire at any age, 2 do not. N = 1: no suppression by this law
     at either flag value. N = 2: both channels.
   - ±2 %: constant in ρ; T-route plus the source pin. It changes serving only, never a verdict.
   - Bind gauge: none in scope (the clocks' clamps are C01's).
   - Witness: `mpd_supp_law > 0` ~~and `mpd_fired_fast > 0`~~ with the flag false. After review
     (2026-12-01): the packet channel fired 15 times in the Auto flag-true cell and 0 times in the Realtime
     flag-true cell (`fast=` in `[DIAG]`). So `mpd_fired_fast > 0` is required in the Auto cell only; at
     Realtime it is reported, and a 0 there means the packet channel was not exercised, not that it works.
6. **Falsifier.** With the flag false at N = 2 the receiver's passed holes (`[SHED-R] holes`) rise against
   the age-gate arm beyond noise while resends do not fall: the suppression only delays real resends past
   the receiver's expiry.
7. **Cost and order.** Engine change, one conjunct; Realtime default change at N ≥ 2 and gap coalescing at
   N = 1, so a VM guard with Realtime N = 1 and N = 2 stages, **to be registered** (template: the frozen
   registration's X2 and XK cells and its witness "`supp … l` > 0"). Owner re-confirmation (0.4). **After G12's
   refresh half**: the law is suppression-only and its stated safety net is the receiver's re-advertise
   (`sender_phases.rs:910`), which today does not run below ρ = 1. Without it a suppressed hole with no
   arrivals behind it waits for the receiver's expiry. The ledger row's `depends_on` is empty.
8. **Deny test.** `net/sender_policy.rs resolve` − 1 (line 692). `DEBT_COUNT_MAX` − 1.

## G04 single-path hole law scope (site C4, gate default off)

1. **Triage.** As G03 at N = 1, behind `RWM_RECOV_SP` (default off). Covered: `rho-step-sites.md` §2 C4.
   Three knobs: no knob. No unbuilt mechanism.
2. **Sentence and formula.** "At N = 1 a gap seq with a live flight fires once the flight is 9/8 of the
   clock old":

   ```text
   fire(s)  ⇔  age_flight(s) ≥ 9/8 · max(srtt, ewma)          N = 1, gate on, every ρ
   ```

   Shape: time channel only (the packet channel is excluded at N = 1 by the gate's own note); no ρ.
3. **Provenance.** 9/8: cited (RFC 9002 §6.1.2). Clock: measured, C01's debt. The gate: an experiment
   switch, not a dial.
4. **Status: DERIVED (scope only).** No preset changes: the gate is off everywhere.
5. **Verify.**
   - Red today: `c04_recov_sp_scope_reads_no_rho`: `resolve(reliable = false, recov_sp gate on).recov_sp`
     is true, and the "single-path hole-law suppression ACTIVE" echo prints. Red now: false, no echo.
     After review (2026-12-01): an in-crate unit test (`SenderPolicy` is `pub(crate)`).
   - Absolute: gate off gives identical policy fields at both flag values (the default; today's digest).
     Gate on: srtt 40 ms gives 45 ms, as G03.
   - ±2 %: constant in ρ. Bind gauge: none. Witness: the echo, and `mpd_supp_law > 0` on a jittery N = 1
     sim cell with the gate on.
6. **Falsifier.** With the gate off, any sim trace differs before and after the change.
7. **Cost and order.** One conjunct; no guard stage needed beyond the identity (opt-in arm). The smallest
   row. It goes after G12's refresh half, like G03: the arm's stated safety net is that refresh. With the
   gate off by default nothing depends on the order, so this is tidiness, not a blocker. The release binary changes (`binid: expected-change`
   if that workflow covers the file).
8. **Deny test.** `net/sender_policy.rs resolve` − 1 (line 705). `DEBT_COUNT_MAX` − 1.

## G06 receiver request arms scope (site C6, gates default off)

1. **Triage.** Root input: none from ρ; the request law itself is ledger C12 (OK). Covered:
   `rho-step-sites.md` §2 C6 and the owner's answer (a), 2026-11-21: a requested seq is judged like a
   reported gap. Three knobs: no knob; its engine sketch keeps (a) with L2 in the verdict's place
   ("L2 at `serve_gaps`, the tail sweep and the request server (C6 (a))", §10 step 5), and after Revision 3
   the per-seq re-check is `s ≥ F_ann` (§17.1). **ADR-0084 frozen**: a request is served from the store
   (`mod.rs:1734–1738`; absent below ρ = 1 on `main`) and judged by a rule that is not built.
2. **Sentence and formula.** "One per-seq rule serves a seq, whether a gap report or a request named it":

   ```text
   request_law_armed  =  ¬generation ∧ gate ;        serve_request(s)  =  serve_gap(s)
   ```

   Shape: the scope reads no ρ; whatever dial the per-seq rule reads (the budget, or T through L2) reaches
   requests and gaps alike.
3. **Provenance.** gate: experiment switch. `serve_gap`'s rule: ADR-0084 §1.2 (frozen) or L2 (proposed).
   No symbol of its own.
4. **Status: PLAN.** Work once a per-seq rule exists: engine sim, flag false, arm (A) on, a hole that is
   past its give-up point when requested. **Prediction now:** the request is counted at the judging site
   and not served; no request is ever sent for a seq the receiver already passed (it left the open map,
   `succ.abandon_below`).
5. **Verify.**
   - Red today, T-route: `request_law_armed(false, false, true)` is true (false now, `sack.rs:36`).
     After review (2026-12-01): this is not a new test. It inverts the existing pin `net/tests.rs:60`
     ("the EVICT seat is out of scope"), which the rewrite commit flips.
   - Absolute: gates off gives no `RepairRequest` built at either flag value (today's default, identity).
   - ±2 %: inherits the per-seq rule's test; the scope itself is constant in ρ.
   - Bind gauge: none. Witness: requests judged > 0 and requests served > 0 with the flag false.
6. **Falsifier.** A requested seq is served after it was given up (a copy below the announced floor), or
   requests arrive for seqs below the receiver's frontier.
7. **Cost and order.** Engine change inside the frozen build; opt-in, no default moves. Waits on the store
   and on the per-seq rule.
8. **Deny test.** `net/sack.rs request_law_armed` 2 → 0, the row leaves (`DEBT_ROWS_MAX` 30 → 29);
   `net/mod.rs run_impl` − 2 (lines 1048, 1057); `net/mod.rs run_window_sender` 14 → 13 (line 1751).

## G07 Copa plain delivery feed scope (site C7, opt-in)

1. **Triage.** Root input: which seqs the receiver passed without delivering. Covered:
   `rho-step-sites.md` §2 C7 with its 2026-11-21 correction (subtract the *passed* seqs, not every
   verdict). Three knobs: no knob and no mention; under its floor ("below this the sender will not
   resend", §15.3) the term becomes the seqs below the announced floor that were never acknowledged.
   **ADR-0084 frozen**: today a pass by the receiver's expiry is not told to the sender at all, so the
   term cannot be formed on `main`.
2. **Sentence and formula.** "Credit as delivered only what the receiver delivered":

   ```text
   newly(ack)  =  ( [c, A_rx) ∪ SACK(ack) )  \  attributed  \  P ,        P = seqs passed undelivered
   ```

   Shape: a set of seqs; P = ∅ wherever nothing is passed (ρ = 1, or T = ∞), so it is today's set there;
   shrinking in P. A count (`G_rx`) cannot stand in for P: attribution is per seq and per path. The ledger
   row's `fix_class` ("net of give-up advances (G_rx passes)") reads as the count.
3. **Provenance.** c, A_rx, SACK: measured. P: no source on `main`; told floors (ADR-0084) or the
   protected floor (three knobs) would give it.
4. **Status: PLAN.** Engine sim with the feed on (`RWM_COPA_FEED=1`), flag false, a cell where holes are
   passed. **Prediction now:** credited seqs = delivered seqs exactly (over-credit 0); today's receiver
   arm, were the feed simply switched on, would over-credit by the number of expiry and force-drain
   passes.
5. **Verify.**
   - Red today, T-route: with the flag false and the feed requested, the "plain-mode Copa delivery feed
     ACTIVE" echo prints (absent now, `mod.rs:938`).
   - Absolute: P = ∅ at ρ = 1, asserted, and `newly` equals today's set on the stored ρ = 1 traces; in the
     passed-holes cell the feed's attributed set contains no passed seq.
   - ±2 %: `newly` reads ρ only through P; on G_ρ identity where the budget is 0, and at 0.99 ± 2 % the
     credited count differs by at most the difference in passes.
   - Bind gauge: none. Witness: feed samples > 0 and |P| > 0 in the same run.
6. **Falsifier.** Any passed seq in the attributed set, or a delivered seq missing from it beyond the
   stated under-count (a late fill of a passed seq).
7. **Cost and order.** Engine change inside the frozen build; opt-in. Waits on a told pass.
8. **Deny test.** `net/mod.rs run_impl` (DEBT) − 1 (line 938). `DEBT_COUNT_MAX` − 1.

## G08 object-corner refusal below ρ = 1 (site C8)

1. **Triage.** Root input: none; a config-time domain refusal (`config.rs:337`). Covered:
   `rho-step-sites.md` §2 C8; Amendment 3 keeps the refusal until the receiver is rewritten. Three knobs:
   the out-of-order corner **is** H = 0 and the flag goes (§2.6, §6); coded-only, generation and
   systematic are **not covered**. But §13.3 gives every object transfer T = ∞ at every hint, so at the
   named points the refused combination never arises; only an explicit finite T on an object would.
   **ADR-0084 frozen**, and an accepted exception row.
2. **Sentence and formula.** "Each corner is defined at every ρ; the floor passes holes on whichever
   frontier the stream has":

   ```text
   refusal set  =  ∅ ;        A_rx^ooo  =  min{ s ≥ A_rx^ooo : s ∉ received ∪ [0, F_rx) }    at  t_F + H_f
   ```

   Shape: generation and systematic keep no store and run no per-seq ARQ, so nothing there reads ρ;
   out-of-order and coded-only need the floor to move the out-of-order frontier.
3. **Provenance.** F_rx, t_F: the floor, unbuilt. H_f: not accepted (G09). Nothing measured.
4. **Status: PLAN.** After the receiver rows: (i) accept generation and systematic and show the decision
   trace equals the flag-true one; (ii) out-of-order with a lost last seq: the ack reaches S_src.
   **Prediction now:** (i) byte-identical traces; (ii) completes.
5. **Verify.**
   - Red today: `c08_generation_at_rho_below_1_is_accepted_and_rho_inert` (refused now) and
     `c08_ooo_floor_moves_the_ooo_frontier` (refused now, and no pass exists on that frontier).
   - Absolute: config accepts each corner at both anchors; the generation trace is equal at both.
   - ±2 %: nothing to nudge once the refusal is gone; under three knobs H = 0 is a one-sided end,
     checked by identity.
   - Witness: the corner's own echo with the flag false.
6. **Falsifier.** A corner run with the flag false loses a packet no counter reports (the full-channel
   drop of G10 reaches every corner today, which is why Amendment 3 kept the refusal).
7. **Cost and order.** Config and receiver change; after G09 and G10. Docs-only now: fix the ledger row
   (see Contradictions 3).
8. **Deny test.** `ACCEPTED config.rs resolve` 1 → 0 (line 337) and the block row
   `config.rs | check_window_rho` leaves (`EXCEPTION_ROWS_MAX` 13 → 12). The four runtime conjuncts
   (`mod.rs:632`, `:646`, `:647`, `:1206`) are counted under `DEBT net/mod.rs run_impl` (A9–A12), − 4.

## G09 receiver reorder buffer seat (site C9)

1. **Triage.** Root inputs: the receiver's own retention bit; the hold (S05, on E10); the constants 500
   (`reorder_max_size`) and 20 ms (`reorder_timeout_ms`), neither with a source. Covered: five stacked
   answers (0.5). Newest: three knobs L6, which deletes the buffer's two constructors, the expiry and the
   force-drain (§6). **ADR-0084 frozen**; five accepted exception rows.
2. **Sentence and formula.** Shipped: "at ρ = 1 never pass a hole; below it pass at the hold's expiry and
   force-drain above 500 entries". Two machines, no shared formula. The ledger's fix (a budget
   `(1 − ρ)·frontier`) is refuted in `rho-step-sites.md` §1.1: today's receiver budget never stops a
   give-up, and no receiver law can pass a lost tail (nothing is pending above it). Newest candidate
   (L6): "release a hole after the declared hold, or when the sender's floor has passed it":

   ```text
   t_rel(s)  =  min( t_detect(s) + H ,  t_F(s) + H_f ) ;        A_rx  =  min{ s : s ∉ received ∧ s ≥ F_rx }
   ```

   Shape: seconds; non-decreasing in H; H = 0 releases at detection (any order); H = ∞ is floor-only (R1);
   H = ∞ with no floor never releases (today's ρ = 1 buffer). No ρ, T or δ at the receiver. N enters only
   through H_f (0 on one FIFO path, about the skew at N = 2).
3. **Provenance.** H: declared, at the receiver. t_detect: measured. t_F: the floor's arrival; the floor
   is unbuilt and its wire form is open (Q15). **H_f: none accepted**: `floor-hold.md` (a 10 s window the
   owner objected to) or `tail-and-hold.md` form E0 (awaiting the owner). 500, 20 ms: none.
4. **Status: PLAN.** In order: (i) the owner's decision among the layers; (ii) the offline simulation
   (`tools/toy/toy2.py`, three-knob branches), where L6 on one path is already run: T = ∞ equals full
   delivery in all 21 cells, traces identical (`three-knobs.md` §18). Owed there: the two-path stage
   (`three-knobs-proof-plan.md` §5), and a cell in which the floor term fires: "released by the floor"
   read 0 at all six named points (§19, a defect finding). (iii) Then the engine sim: the matched Realtime
   cell of `sim_mixed_rho`. **Prediction now:** with H = ∞ and no floor, the receiver's script digest
   equals today's flag-true digest; ~~with the flag false no pass comes from an expiry or a force-drain.~~
   After review (2026-12-01): that last clause assumes the floor-only answer. Whatever the pick, no pass
   comes from a force-drain. Under the floor-only answer no pass comes from a local timer either. Under L6
   with a finite H, passes without a floor do occur, each at `t_detect + H`.
5. **Verify.**
   - ~~Red today, T-route: `ReorderBuffer` driven by one scripted push and drain sequence with no floor
     gives the same deliveries from both constructors (red: the evicting one passes at the timeout and
     above 500 entries). And `c09_receiver_passes_only_by_rule` on the sim cell: passes by expiry = passes
     by force-drain = 0, with every frontier writer counted separately and ungated (red: expiry passes).~~
   - **After review (2026-12-01).** Those two assertions assume the floor-only answer. Under L6 with a finite H
     the receiver does release on its own, at `t_detect + H`, so a correct L6 build fails both. The tests
     depend on the owner's pick:
     - **Whatever the pick:** no force-drain at any pending count. Red today (the evicting buffer drains
       above 500). It inverts the existing pin `count_bounded_policy_bounds_entries_not_bytes` in `reorder.rs`.
     - **Floor-only (R1, or L6 at H = ∞):** the two struck assertions, as written. Red today. They invert
       the existing pin `evict_policy_force_delivers_on_expiry`.
     - **L6 with a finite H:** every pass without a floor happens at `t_detect + H`, never earlier, and
       never timed by SRTT. This has no red-today form: the knob H does not exist on `main`. It is a
       build-time test.
     - The per-writer pass counts are a source change (0.8).
   - Absolute: H = ∞, no floor: 0 passes for any script (today's `new_reliable` tests, 200 pending). H = 0:
     nothing ever pending. H = 20 ms: a hole with an entry buffered at t₀ releases at t₀ + 20 ms. A floor
     at t_F with H_f = 5 ms releases at t_F + 5 ms when that is earlier.
   - ±2 %: H·{0.98 … 1.02} at H = 20 ms moves each release by at most 0.4 ms; the delivered order may
     differ only for fills landing inside that band. T nudges at 0.4 s reach the receiver only through
     t_F. Identity at H = ∞ and T = ∞; one-sided at H = 0.
   - Bind gauge: which term of the min fired (`rel_by_hold`, `rel_by_floor`); late fills of released holes.
   - Witness: `rel_by_hold > 0` in a finite-H cell and `rel_by_floor > 0` in a strict cell.
6. **Falsifier.** At T = ∞, H = ∞ the trace differs from today's ρ = 1 trace. Or on two paths strict
   order and on-time delivery cannot both be met. That second one is already observed in the offline
   simulation at T = 75 ms (2.0 % on time with the measured floor hold; 6.5 % filled late with none,
   §18), so L6 is not shown to close N = 2.
7. **Cost and order.** Engine and wire; nothing to build now. Owner decision first; then G11 and G12's
   expiry follow in the same change, and G08 after.
8. **Deny test.** `ACCEPTED net/receiver.rs run_receiver` 14 → 12 (lines 163, 164); the five
   `net/reorder.rs` rows leave (`ReorderBuffer` 1, `new_reliable` 2, `push_with_time` 1, `drain_expired`
   1, `oldest_deadline` 1); `DEBT net/reorder.rs new` 1 → 0, the row leaves. Five rows leave Amendment
   3's block.

## G10 delivery on a full consumer channel (site C10)

1. **Triage.** Root input: the receiver's bit (`delivery.rs:66`). Covered: `rho-step-sites.md` §2 C10
   says hold at every ρ; the owner left "the C10 hold at Realtime" open (§8). **Three knobs do not mention
   this site** (no hit for the channel, the hold or the drop in any three-knob document). **ADR-0084
   frozen**; three accepted exception rows.
2. **Sentence and formula.** Shipped: "ρ = 1 holds, ρ < 1 drops", and the drop is told to nobody and
   counted nowhere. Two one-formula candidates:

   ```text
   (i)   on Full:  hold ;   A_rx ≤ lowest_held                                   every ρ
   (ii)  on Full:  drop  ⇔  dropped + passed + 1 ≤ (1 − ρ)·frontier ,  else hold     needs ρ at the receiver
   ```

   - (ii) is the ledger's `fix_class`. It needs the sender's ρ at the receiver and a second decider on one
     budget, which R1 rejects; under three knobs there is no ρ to read.
   - (i) reads no dial. Its memory bound is the sender's: the stalled ack stops the source at the
     outstanding cap. That pause exists only at ρ = 1 on `main` (A4).
   - Composition of (i) with three knobs, **derived here, stated nowhere in the proposal**: a slow
     consumer stalls the ack, the source pauses, the intake ages, and L1 drops at the intake at age ≥ T.
     The loss is then taken by the one decider and counted (`intake_expired`). The cost: up to one cap of
     already-received data waits in the held queue and is delivered older than T, and the receiver cannot
     tell, since it does not know T.
3. **Provenance.** (i): no symbol. (ii): ρ at the receiver (none on the wire), frontier measured. The
   drop's reason on `main`: none ("as it always has", `780be2b1`).
4. **Status: PLAN.** An owner question (hold with late delivery, or a told drop), then: unit tests in
   `delivery.rs`; the offline simulation with a consumer slower than the link for 2 s at T = 0.4 s.
   **Prediction now** for (i): receiver drops 0; intake expiry at about (offered − consumer rate) × 2 s
   (the overload row of `three-knobs.md` §5 with the consumer as the capacity); held queue never above
   the cap; the oldest held unit is delivered up to cap ÷ consumer rate late.
5. **Verify.**
   - Red today, T-route: the existing `reliable_*` tests of `delivery.rs`, run with the flag false (red:
     packets are dropped).
   - **After review (2026-12-01).** That test presumes candidate (i). It inverts the existing pin
     `evict_full_channel_drops_and_never_holds`, and it is in-crate (`WindowDelivery` is `pub(crate)`);
     `tests/reliable_delivery_hold.rs` already covers the hold end to end at ρ = 1. Under candidate (ii)
     the test is different: every drop is counted and told, and drops stay within the budget; red today
     because the drop is counted nowhere. Neither test is written before the owner picks.
   - Absolute: on Full, 0 packets lost and `A_rx ≤ lowest_held` at both anchors; held ≤ cap. After
     review (2026-12-01): this is candidate (i)'s line. Under candidate (ii): drops counted = drops made,
     and drops plus passes ≤ ⌊(1 − ρ)·frontier⌋ at every tick; 0 drops at ρ = 1.
   - ±2 %: (i) is constant in ρ. Under three knobs, T·{0.98 … 1.02} moves only the intake expiry count.
   - Bind gauge: time share with a non-empty held queue. Witness: at least one Full event in the cell.
6. **Falsifier.** The held queue exceeds the cap (the stalled ack does not bound the sender). Or, for (i)
   at Realtime, delivered age at the consumer exceeds T for more than the predicted cap ÷ rate: then the
   hold breaks the lifetime's meaning and a told drop is needed.
7. **Cost and order.** Three lines of engine code, but it needs the pause at every ρ and the owner's
   answer. Docs-only now: record that three knobs has no law for this hop.
8. **Deny test.** `ACCEPTED net/receiver.rs run_receiver` − 1 (line 172); the three `net/delivery.rs` rows
   leave (`WindowDelivery` 1, `new` 2, `offer` 1). Three rows leave Amendment 3's block.

## G11 receiver shed hold arm (site C11)

1. **Triage.** The arm only; the hold's law and its measured pinning are ledger S05 (see `S.md`: PINNED at
   60 ms at c2, DEGENERATE at c8, input E10). Root input: the receiver's bit (`receiver.rs:183`,
   `recv_shed_on = ¬reliable ∧ in-order ∧ buffer ∧ gate`). Covered: stacked as G09. Three knobs delete
   `recv_shed_on` and `shed_recv_hold` (§6); what remains is the declared H and the floor hold H_f.
   **ADR-0084 frozen**; one accepted row (`shed_recv_hold`) plus ten of `run_receiver`'s occurrences.
2. **Sentence and formula.** Shipped: "below ρ = 1 the receiver gives up on its own after SRTT/2 while
   its loss budget lasts, else after 4·SRTT clamped to 60–300 ms; at ρ = 1 never". The arm was compiled
   out at ρ = 1 by fiat (ADR-0064 decision 3); a budget of 0 would have done it by formula. Newest
   candidate: no local arm at all; G09's expression is the whole receiver law. The ledger's `fix_class`
   ("SRTT/2 becomes b(δ)·SRTT") matches no newer layer: the paper's §11.3 row says the floor hold reads no
   δ, and three knobs make H a declared number.
3. **Provenance.** ½: b at Realtime, written as a constant. 4, 60 ms, 300 ms: none. ε̂_recv: measured, but
   the budget it feeds never stops a give-up (`shed.rs:58`: the other branch still expires). H: declared
   (proposed). H_f: none accepted.
4. **Status: PLAN.** Follows G09; no cell of its own. **Prediction now** for the bound of today's step
   (a hole under a pending entry, the sender silent): with the flag true no pass at any time (the hold is
   still computed there, `receiver.rs:1760`, but the ρ = 1 buffer ignores it); with the flag false a pass
   at SRTT/2 while the budget is open.
5. **Verify.**
   - Red today for "no local give-up", T-route: `c11_no_local_give_up_below_1`: flag false, a hole with
     entries above it, the sender silent; assert no pass at any multiple of SRTT/2 (red: it passes).
   - Absolute: the pass count by local expiry is 0 at both anchors.
   - **After review (2026-12-01).** Both lines above hold only under the floor-only answer (R1, or L6 at H = ∞),
     and they disagreed with item 6, which was written for L6. Per pick:
     - floor-only: test as above; falsifier: any pass without a floor;
     - L6 with a finite H: test: a pass at `t_detect + H`, the same at both anchors, and not at SRTT/2 nor
       at the 60–300 ms clamp; falsifier: item 6 as written.
   - ±2 %: as G09 (in H). Bind gauges: S05's `floor_frac`, `cap_frac`, `dial_frac` until the arm goes.
   - Witness: with the flag false, the "unified overload shedding ACTIVE at receiver" echo is absent after
     the change and present before.
6. **Falsifier.** After the change a hole is passed with no floor and before `t_detect + H`. (After
   review, 2026-12-01: this is the L6 form; under the floor-only answer it is "any pass without a floor".)
7. **Cost and order.** With G09, same commit group. Docs-only now.
8. **Deny test.** `ACCEPTED net/receiver.rs run_receiver` − 10 (lines 183 ×2, 187, 778, 788, 979, 1745,
   1752, 1762, 1768); `ACCEPTED net/shed.rs shed_recv_hold` 2 → 0, the row leaves. One row leaves
   Amendment 3's block.

## G12 receiver hole timer (site C12)

1. **Triage.** Two halves. **Refresh half:** root input is the clock of ledger C07 (`hole_nack_refresh`,
   DEGENERATE on one-way cells, on E10 and E01). Covered by Amendment 3 ("written without the bit") and
   kept by three knobs: its offline simulation re-sends the report every `clamp(2·srtt, 25 ms, 100 ms)`
   while holes are held, at every T (`three-knobs.md` §17.3). It needs no unbuilt mechanism and is **not**
   an exception row. **Expiry half:** it is G09's release term; frozen with it.
2. **Sentence and formula.** "Re-advertise a stalled hole on the refresh clock; release it by the
   receiver's one release rule":

   ```text
   deadline  =  min( t_nack + refresh(SRTT) ,  t_req ,  t_release )         every term at every ρ; absent = ∞
   refresh(SRTT)  =  clamp( 2·SRTT , 25 ms , 100 ms )
   ```

   `t_release` is today the buffer's `oldest_deadline()` (∞ on the ρ = 1 buffer), later G09's `t_rel`.
   Shape: seconds; a min of independent clocks; no ρ. When the timer fires, both actions run on their own
   terms: re-advertise if the refresh or request term is due, drain if the release term is due.
3. **Provenance.** 2, 25 ms, 100 ms: C07 (UNDERIVED). SRTT: E10. t_req: the request law (C12, off).
   t_release: G09.
4. **Status: refresh half ~~DERIVED (scope only)~~ PLAN (after review: the rule in 0.4; C07 reads
   UNDERIVED)**, the clock's constants stay C07's debt; **expiry half
   PLAN** (with G09). With the flag false the sender already turns a refresh ack's SACK ranges into a gap
   batch (`control_msg.rs:728–731`; only the release channel is missing), so the re-advertise is served,
   inside the window. What the refresh half changes on `main` with the flag false, by arithmetic on the
   two shipped durations (the two deadlines start at different instants, the last report against the
   entry's buffering time, so this is a prediction, not an identity): the hold is SRTT/2 with the budget open,
   and the refresh is at least 2·SRTT until its 100 ms cap, so the refresh comes first only when
   SRTT/2 > 100 ms, that is SRTT > 200 ms; with the budget spent the hold is clamp(4·SRTT, 60, 300) ms,
   always above the refresh (10 ms: 25 against 60; 40 ms: 80 against 160; 80 ms: 100 against 300), ~~so the
   refresh always comes first.~~ **Prediction now,** engine sim, flag false, a hole under a pending entry
   with the receiver's budget spent: at least one re-advertise before the pass; with the budget open and
   SRTT ≤ 200 ms, none (the trace is unchanged).
   **After review (2026-12-01).** "Always" was too strong. Every data-driven gap report resets the refresh clock
   (`receiver.rs:1994`), and in a flowing stream those come about every 2 ms. The refresh then never
   elapses and the hold's expiry, which runs from the entry's buffering time, fires first. So the refresh
   half changes behaviour only for a **quiet hole**: an entry above the hole, then no arrival for at least
   one refresh, **and** a spent budget or SRTT > 200 ms. In a flowing stream the trace is unchanged at
   either budget state. The prediction above holds for the quiet-hole fixture only.
5. **Verify.**
   - Red today, T-route: `c12_refresh_runs_below_1`: flag false, budget spent, a **quiet** hole (after
     review, 2026-12-01: one entry above it, then no arrival for at least one refresh); assert a SACK-bearing refresh `WindowAck` within refresh + one timer tick (red: none is sent).
   - Absolute: refresh is 25 ms at SRTT 10 ms, 80 ms at 40 ms, 100 ms at 80 ms and with no sample. With
     the flag true the deadline expression equals today's on every input (`t_release = ∞`).
   - ±2 %: constant in ρ; T-route plus the source pin (lines 734 and 860 read no bit).
   - Bind gauges: the clamp's floor and cap shares are C07's (the receiver `[QCLK]` line prints them).
   - Witness: refresh sends > 0 with the flag false. After review (2026-12-01): the cell must contain a
     quiet hole (a loss, one later arrival, then a source pause of at least one refresh, with the budget
     spent). In a cell without one the count is 0 and the stage witnesses nothing.
6. **Falsifier.** With the flag false and the budget open at SRTT ≤ 200 ms, the trace changes (the refresh
   fired where the arithmetic says it cannot). Or with the flag true any trace changes.
7. **Cost and order.** Refresh half: an engine change of one timer arm; a Realtime behaviour change only
   with a spent budget or SRTT > 200 ms (after review, 2026-12-01: and only at a quiet hole), so a
   Realtime guard stage with that witness, **to be registered**
   (a cell that spends the receiver's budget; the frozen registration's budget-exhaust cell is the
   template). Owner re-confirmation (0.4). **First of the four free rows.** Expiry half: with G09.
8. **Deny test.** `DEBT net/receiver.rs run_receiver` 2 → 0 (lines 734, 860), the row leaves
   (`DEBT_ROWS_MAX` − 1, `DEBT_COUNT_MAX` − 2). After G09–G12 only plumbing is left in the receiver
   (`run_receiver` 1, the parameter; `net/mod.rs run_impl` 3), and it leaves with the last reader.

---

## Contradictions with the ledger (and around it)

1. **`derivation: "none: no rho-continuous form exists yet"` on all eleven rows.** `rho-step-sites.md`
   (on `main` since 2026-11-20) gives every site a form with no ρ comparison, its reason check, a pin and
   a red-first test. The rows should cite it and say which layer it now sits under (0.5).
2. **`fix_class` of G09, G10, G11, G12 is Amendment 1's first reading** and is superseded: a receiver
   budget `(1 − ρ)·frontier` (G09), a budgeted drop (G10), `b(δ)·SRTT` (G11). `rho-step-sites.md` §1.1
   refutes the receiver budget, the paper's own §11.3 "receiver shed hold" row says the floor hold reads no
   δ, and three knobs make the hold a declared number.
3. **G08 says the runtime conjuncts are "deleted as redundant" and that there is "no runtime reader".**
   They are live on `main`: `net/mod.rs:632`, `:646`, `:647`, `:1206`, and the deny test counts them
   (`run_impl`, "A9–A12"). `check_window_rho` does not exist on `main` either; the refusal is inline in
   `config::resolve` at `:337`. The row describes the unbuilt branch state without saying so.
4. **`evidence` names bounding tests that do not exist** (`rho1_debt_bounds::c0x_*`), owed with a build
   that is frozen. ~~Read with `measured: no`, the steps are bounded by nothing but a reader count (0.8).~~
   **After review (2026-12-01).** Stronger on one side, weaker on the other. Stronger: the newest plan does not
   even owe most of them. `rho-step-sites.md` §5 first dropped the file ("the debt does not merge") and its
   re-cut owes it for C9–C11 only, so the `evidence` of G01–G07 and G12 cites tests no plan owes. Weaker:
   C6, C9, C10 and C11 do have two-point pins on the bool today (0.8). What is missing is a per-site bound
   for C1–C4, C7 and C12.
5. **`depends_on` is empty on every row.** At least: G03 and G04 on G12's refresh half; G11 and G12's
   expiry on G09; G08 on G09 and G10; G01 on K05 (and so E15); G02, G06 and G10 on a store and a pause at
   every ρ; G11 on S05.
6. **G01's "after a Realtime N = 2 battery".** At the Realtime hint with exactly two paths the duplicate
   send (S08) already puts every source symbol on both legs when the second has cwnd room. Such a battery
   reads the source site only through symbols whose duplicate was skipped. Code reading, not run. The
   same applies to `rho-step-sites.md`'s red-first test for C1 and to the "about 20 ms" rise the owner
   was told.
   **After review (2026-12-01).** The review's cells add: at the Realtime preset the pick puts 1 of 12 147 source
   symbols on the slow leg; at Auto with the flag false it puts 19 % there, so `rho-step-sites.md`'s "red
   today: everything goes to the best path" is true only at Realtime. The duplicate's masking is still
   code reading: no cell counted duplicates. The S08 figures quoted in G01 are from a ρ = 1 cell.
7. **G07's `fix_class` reads as a count** (`G_rx` passes); the derivation needs the per-seq set.
8. **`loc` drift** (the test pins counts, not lines): G01 356, 863, 973, 1118 → 362, 795, 978, 1123;
   G02 `mod.rs:1103` → 1102; G06 `mod.rs:1049`, 1058, 1752 → 1048, 1057, 1751; G08 `config.rs:304` → 337;
   G09 `reorder.rs:88`, 118, 182 → 90, 127, 200.
9. **Roadmap tags.** Two parked nodes cover the same sites (`model-rho-step-sites`: the derivation and the
   acceptance test; `model-fix-seat-rho-branches`: the ledger tags). And four nodes carry
   `ledger: C10, C11` or `C11` (`model-rho-step-sites`, `model-ordering-hold`, `rec-evict-blocker-unresolved`,
   `model-floor-hold`) where the text is about sites C10 and C11, that is G10 and G11. Ledger C10 and C11
   are the reactive repair margin and the repair debt. If that is a mix-up, `ledger_cover.py` counts those
   two rows as covered by nodes that do not address them. To check with the nodes' author.
   **After review (2026-12-01).** The tag mix-up is fixed on `main` (`d8e37557`: the tags moved to the repair
   margin and debt node). The remark on two parked nodes for the same sites stands.
10. **A step this group does not own:** the hole law is selected by path count (`mp_n_paths > 1`,
    `sender_phases.rs:770`, `:897`; `srtt/2` at N = 1 against `9/8·srtt` at N ≥ 2). G03 and G04 remove the ρ
    conjunct only. It sits with ledger C04.
11. **After review (2026-12-01).** **G02's `evidence` says "Delta O in [0, received_above]".** The step in the
    outstanding count is `|released|`, and that is bounded by `|S ∩ [0, F)| + received_above`, not by
    `received_above` (the gate is read before the cumulative prune; G02 item 4).

## Order of work

1. **Docs only, now:** the ledger corrections above (the coordinator's, not made here).
2. ~~**Tests only, now, nothing frozen touched:** `rho_step_bounds.rs` on the bool (0.8), one test per
   site; and G02's ignored property test. These make "recorded debt" a bounded step instead of a count.~~
   **After review (2026-12-01).** Not open now. It is the frozen plan's step 9 under another name, it needs
   in-crate tests and two counters, and three of its tests invert existing pins (0.8). What remains worth
   asking the owner for: per-site bounds for the sites that have none (C1–C4, C7, C12), and G02's ignored
   property test with the corrected bound.
3. **Owner questions, in this order:**
   - may the four free rows (G12 refresh, G04, G03, G01) be built outside the frozen ADR-0084 work, given
     that both ADR-0084 and three knobs keep them unchanged?
   - the receiver law (0.5): is three knobs L6 the answer for G09, G11 and G12's expiry?
   - G10: hold with late delivery, or a told drop? Three knobs has no law for this hop.
   - (after review, 2026-12-01) may the missing per-site bounds be written, although the plan that owed
     them is frozen?
   - (after review, 2026-12-01) G01 and G12's refresh half put constants with no provenance on the
     Realtime default (K06, K07, C07): derive those first, or extend them as shipped?
4. **If the free rows are released:** G12's refresh half (the safety net the next two name), then G04 (no
   default change), then G03, then G01, each with its red-first test; G12, G03 and G01 on a guard with
   Realtime stages and witnesses, registered first (CLAUDE.md, no Bulk-only guard). G01's pricing waits
   on E15.
5. **Everything else** (G02, G06, G07, G08, G09, G10, G11, G12's expiry) waits on the owner's review of
   ADR-0084 or on the three-knob decision. Nothing here proposes building on ADR-0084.
