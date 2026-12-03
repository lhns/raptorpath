# adr50-split-choice: wire ADR-0050's repair split, or supersede it

Status: DERIVATION and OWNER CHOICE, no code, no VM. Node `rate-adr50-split-unwired`. Part three of
one account: `rate-overprovision-fix.md` §1 gives the per-source identity `w = 1 + p + x + g`. This
doc is about x, the resends, and how they couple to p, the proactive repairs. Superseding an
Accepted ADR is the owner's call. Both options are below with costs and evidence, and the
recommendation is marked as such. Code at `f5b86db9` (identical under `raptorpath/src` to plan
69's BASE `3906ac6f`). Scripts in `docs/derivations/rate-overprovision-fix/`.

## 0. Answer in plain words

- **ADR-0050's split is half wired.**
  - The NACK half runs: `BudgetAllocator::compute` sets the per-period NACK cap (`net/mod.rs:3307–3333`).
    It sits at its floor of 10 on 70–97 % of ticks.
  - The proactive half, `proactive_rate()` (`control/fec_rate.rs:867`), has test callers only
    (`fec_rate/tests.rs:686–709`).
- **Wiring it as written does not fix the cost and breaks the dial.** The ADR's `total_budget` is the
  information-theoretic floor p/(1−p) + codec, 0.02–0.05 at c2, not the rate law's 0.19.
  - Subtracting the expected resends from it leaves 0–0.05 at every δ off Bulk. The δ dial then
    moves r only through the estimator's quantile, compressed into a few hundredths.
  - Subtracting them from the law's r instead is near inert in production, and it mixes two units.
- **The resend that follows a decode close is the measured double spend.** Without copies at c2 Auto:
  - decode closes 85 % of holes;
  - resends still run 0.97 per hole;
  - about 0.021 resends per source buy nothing, which is about 1.7 % of goodput at the wire-bound
    cell.
- **A decoder-state check in the NACK loop, alone, would cancel almost none of them.**
  - The resend fires at the first gap report: the N = 1 age gate never holds, and the budget floor
    of 10 never binds at about one resend per report.
  - That report predates the decode.
  - The later reports already omit decoded seqs.
  - What can cancel the resend is waiting for a covering repair: a count coupling, which is paper
    §4.13's ledger.
- **Recommendation (marked):** supersede Phase 3's rate split with that count coupling, in an ADR
  drafted below with Status: Proposed. The horizon for which a covering repair holds a resend back
  must be derived (priced by δ) before engine work.
- **Three-knobs adoption would not make this moot.** Its L5 leaves r unchanged and its L2 admits
  every resend at T = ∞. At finite T it adds a constraint: a held-back resend must still pass
  `a + ô < T`.

## 1. What ADR-0050 Phase 3 decides, and what runs

**The sentence** (ADR-0050, Phase 3): "`BudgetAllocator` splits total repair budget … NACK and
proactive FEC share a coordinated budget (no double-spending)."

```text
   total      =  p_upper/(1 − p_upper) + codec          (0 if p_upper < 10⁻¹⁰)
   nack_exp   =  min( nack_rate·(1 − ε_rx)² ,  total )
   proactive  =  max( 0 ,  total − nack_exp )
   nack_cap   =  total − proactive  ( = nack_exp )
   claim:  proactive + nack ≤ total ≤ spare_capacity
```

| symbol | in production | provenance |
|---|---|---|
| p_upper | `predictive_loss_upper(1 − t_tail)` of the worst path (`net/mod.rs:3314`) | E07 (BOCD) |
| codec | the backend's codec overhead (`ctrl.codec_overhead()`) | declared per backend |
| nack_rate | `current_loss·0.5` (`net/mod.rs:3317`), with current_loss = the worst path's `loss_rate()` (`channel_set.rs:65`) | the 0.5 has none; loss_rate() is E06's per-ack EWMA (DISHONEST-INPUT, Addendum 4) |
| (1 − ε_rx)² | `nack_effectiveness()` | declared (ADR-0050 Phase 1); its NackAck feed was never built (liveness audit, wiring) |

**Wired:**
- `nack_cap` → `cached_nack_budget = (nack_cap·sources_this_period − spent).max(10)`
  (`net/mod.rs:3319–3333`).
- It reads `nbud=10` on 84 % of `[DIAG]` ticks pooled over the c2 and c8 sweep rows
  (`rate-overprovision.md` §9.4) and 70–97 % per cell in the audit: floor-pinned (ledger C09).

**Unwired:**
- `proactive_rate()` has no production caller (`fec_rate.rs:866`: "Test-only consumers").
- The rate law never subtracts the NACK channel.

**The claim against measurement.** At c2 Auto without copies (VM batch 1 Stage A S2, 12 rows;
`sa_read.out`, `margin.out`):

```text
   total  =  p_u/(1 − p_u) + codec ,   p_u = predictive_loss_upper(1 − t_tail),  t_tail = 10⁻⁵ at Auto
   plu ≤ p_u ≤ 2.59·plu      (the BOCD averages per-run-length quantiles mean_l + Φ⁻¹(c)·sd_l, so
                              p_u − m̄ = (Φ⁻¹(1 − 10⁻⁵)/Φ⁻¹(0.95))·(plu − m̄) = 2.59·(plu − m̄), with m̄ ≥ 0)
   total  ∈  [0.020, 0.054] + codec     (at plu's p50 0.0197; p_u itself is not printed)
   spent  =  p + x + g  =  0.180 + 0.0245 + 0.0039  =  0.208 per source
```

So "proactive + nack ≤ total" fails by 4–10× at c2. At c8 (plu p50 0.0233, so total
0.024–0.065) the spend is 0.272, which is 4–11×. ADR-0050's conservation property holds nowhere
it is measured. The rate law
(ADR-0050's own Phase 2 and its hint → tail section) is what sizes p, and Phase 3's budget does not
bound it.

**ADR-0050 contradicts itself.** Its hint section makes the tail target "the entire control
mechanism" and has Realtime buy more FEC. Its Phase 3 caps all repair at the floor ε/(1−ε), which
leaves no room for any tail margin. No reading wires both.

## 2. The double spend, measured, and why a fire-time check cannot see it

| c2 Auto S2 (no copies), per source | value | source |
|---|---|---|
| holes detected | 0.0253 | `[SUCC] det` |
| closed by decode | 0.854 of holes (0.0216) | `[SUCC] rep_n/det` |
| closed by resend | 0.146 of holes (0.0037) | `[SUCC] orig_n/det` |
| resends sent | 0.0245 (0.967 per hole) | `[DIAG] retx` |
| resends that closed nothing | ≈ 0.021 (an upper bound: includes re-fires for lost resends) | retx − orig |
| decode-closed hole p50 / resend-closed hole p50 | 7.7 ms / 229 ms | `[SUCC]` |
| received repairs that added no rank | 0.877 | `[RFA] rep_redundant/rep_n` |

- **Saving if each of those resends were cancelled.** x drops from 0.0245 to about 0.004, so w goes
  from 1.208 to 1.188 and goodput rises by 1.7 % (76.4 → about 77.7 Mbit/s) at the wire-bound cell.
  That is above c2's 1 % goodput resolution, so it is measurable. Status §39's "cannot help
  measurably" was a bound at the Bulk corner, on a September binary at about 2 Mbit/s, n = 4. This
  no-copy Auto reading is the off-Bulk cell §39's addendum said was owed.
- **At c8 it differs.** Decode closes 0.42 of (multi-path) holes, decode p50 is 295 ms against
  262 ms for resends, and resends run 0.33 per hole. Decoding there is not faster than ARQ, so the
  saving is smaller and the deferral cost larger: NEEDS-MORE (§7).

**Timeline at c2** (code read, `serve_gaps`):
1. The receiver reports a gap within about 2 ms of the next arrival (`receiver.rs:1954–1957`).
2. The sender serves the judged gaps of that report (`sender_phases.rs:790`).
3. At N = 1 the only gates are:
   - the per-seq cooldown, which applies after a first resend;
   - the age gate, age ≥ srtt/2 from the original send (`recovery_laws.rs:266`), which never
     suppresses (C04; `mpr supp=` cooldown/age/law reads 275 442/0/0 on c2 S2 s42 r1, and age is
     0 on every S2 row);
   - the per-report budget, which is not reached at 1.06 resends per report against a floor of 10.
   So the resend fires on the first report.
4. The covering repair decodes the hole about 8 ms later at the receiver, and the next report omits
   it (`receiver.rs:1482`, decoded seqs enter `received_seqs`).
5. A "decoder-state check" at fire time reads the sender's newest view. That view is the report
   being served, which still lists the hole. **It cannot cancel what has not yet been decoded.**
   Seqs served on a later report are already filtered, because later reports omit decoded seqs.
6. Predicted effect of the check alone at c2: under 1 % of resends cancelled. That is the
   INERT-AS-DERIVED pattern, so it is not offered as an option.

What can cancel the resend is holding it back while a repair that covers the hole is on its way.
That is a count of live coverage against missing degrees of freedom, which is paper §4.13's
coupling.

## 3. The options, side by side

### Option A1: wire Phase 3 as written (proactive = total − nack_exp replaces r_anchor)

```text
   r_anchor  :=  max( 0 ,  p_u/(1−p_u) + codec − nack_rate·(1−ε_rx)² ) ,   p_u = predictive_loss_upper(1 − t_tail(δ))
```

- **Value at c2.** With production's nack_rate = 0.5·loss_rate(), which prints 0 on 82 % of c2
  ticks, r_anchor ≈ p_u/(1−p_u) + codec ≈ 0.02–0.05 on most ticks at Auto. With an honest nack_rate
  (the measured resends, 0.0245), r_anchor ≈ 0–0.03.
- **Shape.** δ enters only through the BOCD quantile's confidence 1 − t_tail(δ). Across Auto →
  Realtime (t_tail 10⁻⁵ → 10⁻⁷) that moves p_u from at most 2.59·plu to at most 3.16·plu, with no
  window term and no channel model. The dial's whole off-Bulk range is compressed into about
  0.02–0.06 at c2, and its size is set by the posterior's spread (E07), not by the tail-target
  arithmetic of §4.2.
  - The window and burst terms the paper derives (§4.2–4.4) are gone.
  - The FORMULA-FIRST defect is that the law no longer matches the hint section of the same ADR,
    nor the paper.
- **It feeds back on itself.** Less proactive repair means more resends, so nack_rate rises and
  proactive falls further. The fixed point is proactive = 0.
- **Predicted at c2 Auto, no copies:**
  - p 0.00–0.05 at δ = 0.5 and 0.00–0.07 at δ = 50;
  - holes closed by decode 0.05–0.40 (the Bulk H-B to I3 range of the copy-era sweep);
  - resend-closed holes p50 about 230 ms for most holes;
  - goodput 84–90 Mbit/s (no-copy Bulk reads 90.2, VM batch 1 G2);
  - P(late) 0.015–0.024 per source.
- **Cost.** It removes most of the latency the rate law buys (85 % of holes about 220 ms sooner) at
  every δ, Realtime included. And it swaps the paper's derived law for an estimator quantile.

### Option A2: wire the subtraction against the law's r

```text
   r  :=  max( 0 ,  r(β) − nack_rate·(1−ε_rx)² )
```

- **Inert in production.** nack_rate = 0.5·loss_rate() ≈ 0 on 82 % of ticks and ≤ 0.002 on the
  rest, so r moves by ≤ 1 %.
- **With an honest nack_rate** (0.023), r falls 0.188 → 0.165 (−12 %) at c2.
- **The units do not match.** r's margin buys lateness (P(late) ≤ t_tail). A resend delivers late by
  definition, so the expected resend count is not a substitute for that margin. The subtraction has
  no derivation, and its size depends on E06's dishonest EWMA.
- It leaves the double spend (§2) untouched: resends still fire for decoded holes.

### Option B (recommended): supersede Phase 3 with a count coupling (paper §4.13)

**The sentence:** "a hole is resent only while its missing degrees of freedom exceed the live
corrections that cover it". §4.13's reactive term, in its window-fungible form:

```text
   resend hole h at a decision instant   ⇔   k_c(h)  >  a_c(h)
   k_c   =  holes of h's component minus coded rows the receiver holds over them   (sender's bound: the reported holes)
   a_c   =  live corrections whose span covers h's component, each counted in one component only
   live  =  sent, not reflected by an ack/SACK, and younger than the coupling horizon h_c
```

| symbol | provenance |
|---|---|
| k_c | receiver state. The sender's honest upper bound is the hole count of the report; the exact value needs `RepairRequest (a, m, k)`'s k (§4.13), sent today only by the refuted request law |
| a_c | sender state: the spans of the repairs it emitted (`generate_repair_range` start and length), resends in `nack_retx_at`, the acks |
| h_c | **§4.13 declares** 9/8·max(SRTT_p, EWMA_p), the shipped per-path threshold. **The δ-priced horizon is owed** (below) |
| "counted once" | correction of §4.13's text: a repair whose span meets several components is one DoF, not one per component |

- **What it does at c2.** Nearly every hole has live covering repairs at its first report: about 40
  repairs cover each source over its 23 ms in the trailing span (A* ≈ 213 at r = 0.19). So the resend is
  held back. 85 % of holes decode and leave the reports. The other 15 % are resent when coverage
  expires (h_c after the last covering repair).
- **The saving:** up to 0.021 resends per source, so +1.4 to +1.7 % goodput at c2.
- **The cost:** the 15 % of holes that do not decode close about h_c later. With §4.13's declared h_c
  that is ≈ 296 ms (9/8 × 263 ms dwell-inclusive srtt), against 229 ms today, so about 525 ms.
  - Whether that is worth one resend per hole is δ's question. A horizon priced by the dial, the
    smallest h_c at which the expected resend saving equals δ times the expected delay of the
    undecoded share, is the derivation owed before engine work.
  - The measured decode-close distribution (p50 7.7 ms, p90 213 ms at c2) is that law's input.
  - With an h_c of 15–20 ms the saving would be somewhat over half of the decode closes, and the
    delay cost would stay within the resend's own spread. That is inferred from the p50 and p90
    alone; the distribution between them is not printed.
- **At Bulk:** r = 0, so a_c = 0 and every hole is resent, exactly today's behaviour. At ρ < 1 the
  shed law's hole set feeds k_c, so ρ composes. No branch on δ, ρ or a hint.

**Shape checks (Option B).**
- **Units:** k_c and a_c are counts of degrees of freedom; h_c is a time.
- **Order in N:** a_c counts live corrections over a component whatever path carried them, so the
  count is N-free. N enters through the per-path liveness 9/8·max(SRTT_p, EWMA_p): a repair on a
  slow leg stays live longer.
- **Absolute values** for a host fixture. One component of k = 3 reported holes, 2 live covering
  repairs, all younger than h_c:
  - **N = 1:** one resend (of the oldest hole), against today's 3.
  - **N = 2:** the same 3 holes with one covering repair on each leg. Still one resend while both
    are live. Once the fast leg's repair expires (h_c,fast) it is two, until the slow leg's expires.
  - **Bulk (r = 0):** 3 at both N, today's count.
- **Monotonicity:** resends are non-increasing in a_c, so non-increasing in r.
- **Continuity in δ:** a_c is a count of repairs the bank emitted at rate r(β(δ)), which is
  continuous. So the expected resends per source over a seeded stream are continuous in δ, though
  each decision is an integer. The ±2 % preset test is on that expectation: on a seeded host trace
  at Bulk, Auto and Realtime, resends per source at δ·(1 ± 0.02) against δ, with no step above the
  slope bound. At Bulk it is exactly today's, since r = 0 on both sides of 0.005·0.98 and β clamps.
- **ρ:** composes through the hole set; no ρ read.
- **Also retired** (node 2, `repair-debt-accounting.md`): the margin `ceil(retx·ε)` (C10) becomes r
  accrued per resend into the bank, and the report subtraction `debt −= nacked·r` (C11) is replaced
  by a_c.

| | A1 (as written) | A2 (subtract from r) | B (count, recommended) |
|---|---|---|---|
| δ dial off Bulk | compressed into 0.02–0.06, set by the BOCD quantile | unchanged | unchanged |
| double spend (0.021 per source at c2) | removed by removing the repair | unchanged | removed for decoded holes |
| c2 goodput | 86–90 | 76–78 | 77.5–78 at today's r |
| hole latency | 85 % of holes about 220 ms later | unchanged | 15 % of holes about h_c later |
| new state | none | none | live-coverage set per component; optionally the receiver's k |
| derivation owed | none (but defective by FORMULA-FIRST) | the unit mismatch has none | the δ-priced horizon h_c |
| ADR | ADR-0050 as is | ADR-0050 reinterpreted (needs an amendment anyway) | a superseding ADR (draft below) |

## 4. Recommendation (marked as such)

**Recommended: Option B.**
- It is the only option that removes the measured double spend without removing the protection that
  produces the decode closes.
- It keeps the δ dial intact, and its form is already in the paper (§4.13) with provenance.
- A1 replaces the paper's derived law with an estimator quantile, and A2 has no derivation and is
  inert in production.
- **The pick is the owner's**, because it supersedes an Accepted ADR's Phase 3. The ADR's other
  phases are untouched: BOCD, the spare gate, codec weighting, and the hint → tail mapping, which
  belongs to the tail-target sweep (`rate-overprovision-fix.md` §9.2).

**If the owner prefers not to supersede now:**
- amend ADR-0050 so Phase 3 reads "not implemented on the proactive leg";
- delete `proactive_rate()` and its three tests;
- record the double spend as a ledger finding.
That is the measurement-discipline rule for an accepted ADR without a non-test call site
(`meas-guard-bulk-blind` notes).

## 5. Superseding ADR draft

> **ADR-00NN: Proactive and reactive repair are coupled by a count, not a rate split**
>
> **Status:** Proposed (owner decision pending). Supersedes ADR-0050 Phase 3 ("Joint FEC/NACK
> Budget Allocation"). The rest of ADR-0050 is unchanged.
>
> **Context.** ADR-0050 Phase 3 decided `proactive = total − nack_expected`, with total = p/(1−p) +
> codec. The proactive half was never wired; `proactive_rate()` has test callers only. The NACK half
> sets a per-period cap that sits at its floor of 10 on 70–97 % of ticks. Measured at c2 Auto
> without copies, the sender spends 0.208 repairs per source against a "total" of 0.02–0.05, so the
> conservation property never held. Decode closes 85 % of holes, and the resend still fires 0.97
> times per hole, because it fires on the first gap report, before the decode. Wiring Phase 3 as
> written would replace the derived rate law with the information-theoretic floor plus a posterior
> quantile, which compresses the δ dial off Bulk into a few hundredths. Subtracting the expected resends from the rate law's r has no derivation, since the
> two buy different things.
>
> **Decision.**
> 1. Phase 3's rate split is withdrawn. `BudgetAllocator::proactive_rate()` is deleted. The NACK
>    cap keeps its current computation until its own ledger row (C09) is judged; this ADR does not
>    change it.
> 2. The reactive plane resends a hole only while its component's missing degrees of freedom exceed
>    the live corrections that cover it (paper §4.13, the window-fungible form: each live repair
>    counts once). Live means sent, unreflected, and younger than the coupling horizon h_c.
> 3. h_c is derived in the paper before the code: priced by δ against the measured decode-close
>    distribution, continuous in δ, with no hint or ρ input. Until then, §4.13's declared
>    9/8·max(SRTT_p, EWMA_p) is the only admissible value, and it ships only behind a default-off
>    arm.
> 4. The margin `ceil(retx·ε)` and both repair-debt subtractions are retired into the proactive bank
>    (`repair-debt-accounting.md`): a resend accrues r like a source.
>
> **Consequences.**
> - At Bulk nothing changes (r = 0, so a_c = 0).
> - At Auto at c2, up to 0.021 resends per source are saved (+1.4 to +1.7 % goodput predicted). The
>   holes that do not decode close up to h_c later.
> - At c8, decoding is not faster than the resend (295 against 262 ms p50), so the gain there needs
>   the δ-priced h_c and a measurement.
> - The engine gains per-component coverage state at the sender.
> - Paper §4.13 changes from a model statement to the engine's law, and §11.3's "feedback leg" row
>   closes when it ships.
> - The wasm model needs the same coupling or a bounding test.
> - The off-Bulk guard rule applies: no merge on a Bulk-only guard, because Bulk cannot see the
>   coupling.

## 6. What three-knobs adoption would make moot

- **Not moot: the split or the coupling.** Three-knobs L5 leaves the engine's r unchanged (§2.5).
  L2 resends any unresolved seq with `a(s) + ô < T`, so at T = ∞ (today's ρ = 1) it admits every
  resend B would hold back. The double spend is the same under three-knobs.
- **New interaction at finite T.** A resend held back by B must still satisfy L2 when it finally
  fires. So h_c ≤ T − ô − a(s) per seq, a bound read from measured state with no threshold on δ.
  Under three-knobs, B's held-back resends get their verdict on L2's own timer.
- **Moot under three-knobs:**
  - the ρ-side terms around this node: the 1 − ρ shed budget and its
    `residual_loss_after_fec(loss_rate(), …)` (S04; three-knobs §6 deletes it);
  - the P_arq(ρ) and c_loss(ρ) terms in `rate-overprovision.md` §6's fractile candidate, which
    become P_arq(T).
- **B″'s net clamp** (`min(r, (spare − σ)⁺)`) changes r_eff, so it changes what the bank accrues
  and what a_c counts. It is identical at T = ∞.
- **Three-knobs is not adopted** (owner decision pending). Nothing here waits on it.

## 7. Registered prediction

**For Option B with §4.13's declared h_c, behind a default-off arm.**
- **Cell:** c2-100 Auto, 600 MB, no-copy main against main plus the arm, 6 + 6 interleaved, after
  plan 69's engine freeze.
- **Witness:** an `nack_held=` count (resends held back by live coverage) > 0 on every arm row, else
  `VOID-INERT`.
- **Predicted:**
  - resends per source 0.002–0.008 (today 0.0245);
  - holes closed by decode ≥ 0.85 (unchanged or higher);
  - goodput +1.0 to +2.0 %;
  - resend-closed hole p50 400–600 ms (today 229);
  - `[SUCC]` p90 over all holes within +100 ms of today's 213 ms (the undecoded share is 15 %);
  - in-order mean within ±20 % (the store sets it).
- **Rules:**
  - The prediction holds if resends fall below 0.010 and goodput rises ≥ +1.0 %.
  - Resends ≥ 0.015 with the witness firing refutes the coverage premise (A1 of
    `rate-overprovision.md` §3.3), for example if covering repairs are themselves lost in the same
    burst.
- **At c8:** NEEDS-MORE (a δ-priced h_c and a reading). Registered direction only: resends fall
  less than at c2, and hole-close p90 rises.

**For Option A1 (if the owner picks it), the same cell:**
- p 0.00–0.05 at δ = 0.5 and 0.00–0.07 at δ = 50, so the difference between them is ≤ 0.04 (the
  compression signature);
- goodput 84–90 Mbit/s;
- decode share ≤ 0.40.
A difference above 0.06 refutes the compression reading.

## 8. Proposed ledger text

- **New row (proposed id R10; the coordinator assigns):**
  - name: "ADR-0050 Phase 3 repair split (BudgetAllocator)"
  - area: rate. reach: default.
  - loc: "control/fec_rate.rs:833–878 (proactive_rate :867, test callers fec_rate/tests.rs:686–709);
    NACK half net/mod.rs:3307–3333"
  - formula: "total = p/(1−p) + codec; nack_exp = min(nack_rate·(1−ε_rx)², total); proactive =
    (total − nack_exp)⁺; nack_cap = nack_exp; nack_rate = 0.5·loss_rate() in production"
  - paper: "absent (ADR-0050 only); §4.13 is the derived coupling"
  - derivation: "none for nack_rate's 0.5; total = the IT floor contradicts the same ADR's tail-target
    mechanism"
  - regime: "proactive half unwired. Conservation claim fails: spend 0.208 against total 0.020–0.054
    per source (c2 Auto S2; p_u bracketed from plu), 0.272 against 0.024–0.065 (c8). NACK half floor-pinned (C09)"
  - verdicts: [DIVERGENT, UNDERIVED, DISHONEST-INPUT]. Proactive leg: code against an Accepted ADR.
    Inputs: E06's per-ack EWMA.
  - fix_class: "owner: supersede Phase 3 (`adr50-split-choice.md` §5, Proposed) or amend it to 'not
    implemented'"
- **C09, evidence add:** "nack_cap per period floored at MAX_NACK_REPAIRS_PER_NACK = 10
  (`net/mod.rs:3332`) on 84 % of [DIAG] ticks pooled over c2 and c8 (70–97 % per cell in the audit); resends per report 1.06 (c2 Auto
  S2), so the per-report cap never binds there. PINNED(c2, c8: floor 10) proposed."
- **New finding line for C11 / C04 (resend timing):** "At N = 1 the resend fires on the first gap
  report: age gate never holds (C04), per-report cap unreached. With no copies at c2 Auto, 85 % of
  holes close by decode about 8 ms later and resends still run 0.97 per hole, about 0.021 per source
  wasted. A decoder-state check at fire time cannot see a decode that follows the report. The
  coupling is a count with a horizon (§4.13)."
- **R02:** `rate-overprovision.md` §5's DIVERGENT proposal for "ADR-0050's unwired NACK credit"
  moves to R10 (as R02's 2026-12-01 note already says).

## 9. Proposed paper text

**§4.13 (exists), replace "A live proactive repair whose span meets a reported component counts in
that component's a_c" with:**

> A live proactive repair whose span meets a reported component counts once, in the oldest
> component it meets that is still short. One repair is one degree of freedom, wherever its span
> reaches. A correction is live until the coupling horizon h_c. §7.1's threshold 9/8·max(SRTT_p,
> EWMA_p) is the declared placeholder. The derived h_c prices one resend symbol against δ times the
> expected delay of the holes that do not decode within h_c, read from the measured decode-close
> distribution. On main the reactive plane fires on the first gap report, before the decode, so at
> c2 Auto without copies 85 % of holes decode and 0.97 resends per hole are still sent.

**§11.3 (exists), new row:** "ADR-0050 Phase 3 split | `proactive = total − nack_expected`,
total = p/(1−p) + codec | proactive half test-only; NACK half floored at 10; measured spend 4–11× the
'total' | superseded by §4.13's count (pending owner)".

## 10. Node close

- **The node's "done when"** is ledger verdicts plus either wiring or a superseding ADR.
- **This doc supplies:**
  - the verdict text (§8: R10 new, C09 and the timing line);
  - the superseding ADR draft (§5, Proposed);
  - the wiring option costed against it (§3).
- **It closes when:**
  - the owner picks (B recommended);
  - the ledger lands;
  - the ADR is accepted into `docs/adr/` (if B), or ADR-0050 gets its "not implemented" amendment
    (if neither is wired).
- **Engine work (if B)** waits on the δ-priced h_c derivation, paper first, and on plan 69's freeze.
  It ships with node 2's accounting in one off-Bulk guard.
