# A delivery price in U: λ (owner 2026-12-25), 2026-12-24

Read-only: no build, no VM, no branch, no commit. Sources are named inline. Paths are repo-relative, or evidence\… for the
evidence archive. Numbers come from `python` one-liners on the anchors quoted in each section.

## Verdict

**No form closes without the owner declaring X: how U aggregates delay over units.**
- **The two candidates:**
  - the arithmetic mean of per-unit delay;
  - the mean of ln d (q34's U_N reading).
- **Why it is undeclared.**
  - The guards score a time average of in-order delay on 250 ms ticks (offbulk-v3, paper §9.1).
  - The release rows score a probe's ping p50 (`evidence\release\tput-vm1\agg2.py`).
  - Neither is a per-unit aggregation.
  - `docs/owner/pending-decisions.md` item 11 (mean against p95) is the sibling question, still open.
- **X decides whether the give-up falls out of δ or needs a preset row.**

| X | what it forces | value the owner then declares |
|---|---|---|
| **mean of ln d** | **One λ for all three points. δ alone separates them.** On the stored geometries any λ ∈ [16.2, 42) gives three results: Realtime refuses first resends; Auto's give-up age exceeds the engine's u64 µs clock (1.8·10¹³ s), so Auto is the identity; Bulk's m overflows to +∞ in f64. No preset row is added, and `hint_deny_list` does not grow | one number, λ. Any value in the band behaves the same on unqueued paths (§4, degeneracy) |
| **arithmetic mean** | **No single λ.** Realtime allowing loss needs λ < 61.5 on soak (< 99 on a symmetric unqueued path), and Auto keeping its stored 30 s outages needs λ ≥ 229. Any finite λ also gives Auto the finite lifetime (3 + 2λ)·d̄, which ADR-0090 and "T stays infinite" exclude. So λ = (λ_RT, ∞, ∞) becomes a `preset` row like H, and λ_RT = 50·(m − 1) − 1 is giveup-rule's m in another unit | λ_RT. Every λ_RT in [0, 61.5) behaves the same on soak |

**The form, for either X.**

```text
   resend s (judged lost by the per-path flight test)   ⇔   d(s) ≤ m · d̄          otherwise: give s up (sender verdict, WindowFloor)
   arithmetic:   m = 1 + (1 + λ)/δ                       mean of ln:   m = e^((1 + λ)/δ)    (d̄ then the flow's geometric mean)
   d(s)  = a(s) + ô_p                                     age since hand-over + one-way delay of the resend's path
```

The form covers resends only (place 3). First copies and the unsent backlog stay with placement and the entrance
(§2.3).

**The owner's unit question.**
- **δ is dimensionless.** It is an elasticity: the percent of throughput that one percent of delay is worth (Copa,
  paper §8.2).
- **λ is dimensionless.** It is the percent of throughput that one percent of delivered share is worth, on top of
  the 1 that throughput already carries.
- **Derived quantities.** m is a ratio. T* = m·d̄ is a lifetime in seconds, relative to the path. The delivered
  share σ is reported, never promised.
- **What λ replaces.** It replaces ρ, T and m as the third price. H stays beside it, and r stays derived.

**What "falls out" means here.**
- **With the mean of ln d, it falls out of δ** the way the queue law does: one declared λ, no row per point.
- **With the arithmetic mean, it does not.** λ_RT is m relabelled, and declaring it is the per-point switch the owner
  rejected, priced.
- **Either way, on unqueued paths it acts as "Realtime does not resend".** It differs from a switch on a queued path.
  - At m = 2 a Realtime resend passes once the flow's standing queue q reaches owd + gap.
  - In general a resend passes when q ≥ ((3 − m)·owd + gap)/(m − 1).
- **Objection 2.4 (inner TCP) is not answered by λ under either X.** λ at Realtime is the owner's statement that
  Realtime content tolerates loss.

## 1. History: was a delivery term tried, and why it stopped

**Roadmap** (`docs/roadmap/nodes.yaml`):
- `model-three-knobs` (in progress) says "U has no delivered-share clause". Its open owner value is "how a unit not
  delivered by T is scored".
- `meas-s51b-rho` says it "may become moot if the three-knob model replaces ρ".
- `model-skip-rule-efficiency` is parked.
- No node holds a delivery price as a dial.

**Around 12-01: yes, through T, not as its own price.** Sources: tag `archive/q34-utility` = `4776053a`, and
`docs/derivations/three-knobs-revision4.md` §15.16–§15.19 (unmerged).
- **§15.16.1:** U_run = ln(n_T/N) − δ·mean ln d_i. Its share clause is ln(n_T/N), with weight 1.
- **§15.16.6:** the selection defect: "dropping slow units raises U", +4.5 on seed 30 at δ = 50.
- **§15.16.7, U_N:**

  ```text
     U_N = ln(n_T/N) − δ·(1/N)·Σ ln min(d_i, T)
  ```

  - A unit not delivered by T is charged T.
  - So a lost unit costs 1/n_T + δ·ln(T/d)/N. That is this note's form with **λ_eff = δ·ln(T/d)**: the price came
    from the lifetime.
  - At T = ∞ any loss scores −∞.
- **Why it stopped.**
  - §15.17 is quoted as "Decision this section works under (coordinator, with Fable). U_N does not become the paper's
    objective, and §7.4 stays as it is." That was not an owner ruling, and item 11 is still open.
  - §15.19.5 then stopped the law rounds on the drain: "rule (b) holds: LAG0 recovers all of the measured headroom …
    the cause lies in the estimator" (D̂'s evidence lag).
  - So the delivery clause was set aside without an owner and was never refuted.

**Paper.**
- **§7.5 already carries this price.** "λ·owed·overrun of the δ allowance … which one models the machine is the value
  of λ, which measurement has not supplied."
- **The symbol is taken twice.** §6.1 uses λ for the offered rate, and three-knobs uses λ̂ for the arrival rate. So in
  the paper the price takes the free symbol ψ (zero uses in `docs/fec-arq-model.md`), and §7.5's λ becomes ψ.

**`raptorpath/src/net/late.rs`.**
- `request_bar(δ) = c/(W_COST_RATIO + c)`, with W_COST_RATIO = 1 the "declared unit ratio" of late-repair cost to
  false-repair cost.
- It prices a repair, not delivery, so it is not a source for λ.
- Its c_L = P_arq(ρ, r)·δ/d carries ρ and has to be restated (§3).

## 2. The marginal, re-derived

### 2.1 U and the per-unit marginal

```text
   U  =  ln g  −  δ·D  +  λ·ln σ         g delivered bytes/s,  σ = n/N,  D = ln d̄ (arithmetic) or mean ln d_i (X)
```

Delivering s at delay d, against giving it up, with c_slot the U-value of the slot the copy uses (§2.2):

```text
   arithmetic:   ΔU = (1/n)·[(1 − c_slot) + λ − δ·(d − d̄)/d̄]     ⇒  d ≤ d̄·(1 + (1 + λ − c_slot)/δ)
   mean of ln:   ΔU = (1/n)·[(1 − c_slot) + λ − δ·ln(d/d_g)]      ⇒  d ≤ d_g·e^((1 + λ − c_slot)/δ)
```

- The two forms agree to first order where (1 + λ)/δ is small, which is Realtime.
- They part at Auto and Bulk. That gap is the whole of the verdict's table.

**Collinearity.**
- **Paced content.** For paced (application-limited) content, ln g = ln σ + const. So the rule reads only (1 + λ)/δ.
  At one δ, λ and m are one number.
- **Elastic content (inner TCP).** The tunnel's σ stays 1, so the λ term cannot see it.
- **The rows.** Every stored Realtime VM row is elastic content. So λ cannot be observed on today's rows (§2.5).

### 2.2 Spare capacity against a full link

The 1 in (1 + λ) is a gain only if the copy's slot was free.

| link state | c_slot | provenance |
|---|---|---|
| spare capacity | 0 | the slot was idle |
| full, elastic source (window refills the slot) | 1 | the slot would have carried a fresh unit; delivered count unchanged |
| backlog of an app-limited source | δ·W_q/d̄ | each unit behind is one slot later (q34 §15.16.5/§15.16.9's drain term) |

**What the form keeps.** It keeps c_slot = 0, the assumption "displaces nothing" from giveup-rule §1.
- **Full link.** The term moves m by at most 1/δ, which is 0.02 at Realtime. At λ = ∞ it moves nothing.
- **Backlog.** Here the term is not bounded, and it is not closed.
  - A gauge is required: the share of verdicts taken with a non-empty hand-off backlog.
  - The term can only add refusals.
  - It brings back q34's x̂ → 1 step and its forecast problem.

### 2.3 Scope: resends only, and what that costs

**Why not first copies.** Applying the rule to first copies with a pooled anchor is not closed, for three reasons:
- **It latches (N = 2).** On the soak links (one-way 20 / 40 ms, 2 : 1 split) dropping the slow path lowers d̄ from
  28 to 21 ms, and the slow path's ratio rises from 1.54 to 2.05.
  - For m in (1.54, 2.05), "use path 1" and "drop path 1" are both self-consistent.
  - To avoid the latch on soak, the arithmetic form needs λ ≥ 51.4 and the mean of ln needs λ ≥ 34.8. Both bounds
    are back-solved from one rig.
- **It is a second law on the entrance queue.** a(u) includes the intake wait, so the same form expires unsent units
  at age m·d̄ − ô_p: about 35 ms on path 0 and 13 ms on path 1 at m = 2. That puts a second law on the CoDel queue
  (giveup-rule §3).
- **It is a second decider.** `place_costs` already decides first copies, and d̄ reads P_p, which the refusals would
  move.

**Why resends.** The per-unit marginal is valid only where the decisions it takes leave d̄ unmoved, that is, where
their share of units goes to 0.
- Resends are 0.35–0.57 % of source symbols on the stored Realtime rows (giveup-rule §4), so they satisfy it.
- A whole path's first copies (one third of units) do not. That is why they latch.
- So the scope is the linearisation's own domain. It is not a carve-out by packet kind.

**Cost.**
- U's λ is not applied to first copies or to the intake backlog.
- Those stay priced by placement (w_bw, E_i) and the entrance (q(δ)), which do not read λ (§3: recorded
  inconsistencies).
- Place 2 at a finite λ stays open.

### 2.4 One statistic for the law and the score

**The per-unit delay.** It is d_i = t_deliver − t_h: from the entrance's fd-read stamp (`tun/mod.rs` `read_packet`)
to the receiver's egress. Both the law and the score aggregate it by X, per content flow.

| | score (content row) | law (sender) |
|---|---|---|
| units | every delivered packet of the flow, resends included | the flow's first copies |
| d_i | exact: per-packet stamps, both ends on one VM clock | q(u) + ô_p + h, with q(u) = t_send1 − t_h measured exactly, ô_p = srtt_p − RTprop_p/2 (declared ½ split, Q18 debt), h = the order hold (0 at H = 0) |
| horizon | the row | the flow's life: a cumulative aggregate from its first packet (no window constant; for one flow per row this is the row) |

**Two divergences, each bounded by a gauge on the content row.**
1. **The split error.** Gauge: the law's d̄ over the score's first-copy aggregate, per row.
   - At m ∈ {1, ∞} it decided nothing.
   - At a finite m it decides. The N = 1 and N = 2 absolute tests (CLAUDE.md) are needed before shipping.
2. **First copies only.** Gauge: (n_resent/n)·(aggregate of resent units over first-copy units − 1).
   - It goes to 0 as the resend share goes to 0, which is the same limit §2.3's domain needs.
   - It also keeps the anchor from ratcheting on its own late copies (giveup-rule §1).

**Open: flow identity.** The entrance's flow key is a salted hash into 1 024 queues with no flow end. A cumulative
aggregate per bucket therefore spans every flow that shares it.

### 2.5 What the scoring needs

**Today's rows cannot see λ.**
- The probe's ping p50 is flat in one unit's delay (q34 §15.16.11, P3 and P6).
- TCP goodput holds σ = 1.

**What the score needs.**
- **A paced UDP content row,** the proof plan's never-built R-call. It carries per-packet sequence numbers and send
  stamps.
- **Per row it reads:**
  - σ = distinct received / sent;
  - g = delivered bytes / s;
  - D under X, over delivered packets.
- **The score.** u = ln g − δ·D + λ·ln σ, paired as in offbulk-v3.
  - At λ = ∞ the scorer takes 0·∞ = 0. Both arms then have σ = 1, so u is today's.
  - The engine never forms this product.
- **The rails.** The 0.95 goodput rail stays as an owner constraint, and the ping p50 stays as a readout.
- **Two more rows.** An inner-TCP Realtime stop row is required, and so is a both-path Realtime outage.

### 2.6 Objects

**Pieces of an object.** If the share is counted in application units, a piece given up out of a K-piece object costs
about K·(1 + λ). That gives m = 1 + K·(1 + λ)/δ.
- Large objects are effectively never given up: at K ≈ 8·10⁵, m is about 8·10⁵.
- Small objects are: at K = 10 and λ = 49, m = 11, about 0.3 s at d̄ = 28 ms. So a small object fails on a short
  outage.

**So "objects never give up" (giveup-rule) does not fall out.**
- It needs a declared λ = ∞ for objects.
- That is a property of the hand-over (the native API and perf), not of the hint.
- It is an owner value, open. It belongs in the same ADR.

## 3. The four objections and the shipped δ-priced laws

| objection (giveup-rule) | with λ | resolved? |
|---|---|---|
| 2.2 slow-path first copies refused | out of scope (§2.3). Under the pooled anchor it latches | by scope. The cost: λ does not reach first copies |
| 2.3 Auto on the ARQ edge | λ = 0, arithmetic: m_A = 3, the edge. Mean of ln: 7.39. λ ≥ 16.2 (ln) or λ_A = ∞ (arithmetic): never an issue | yes, either X |
| 2.3 Bulk inside outages | λ = 0, arithmetic: m_B = 201, about 13 s at 66 ms. Mean of ln with λ > 2.55: +∞. Arithmetic with λ_B = ∞: never | yes, either X |
| 2.4 content that resends | σ stays 1, so λ cannot see it. The inner resend arrives later and cuts the window | **no.** It goes into λ's declaration. Stop row |

**The shipped laws.** U counts each unit once, so λ cannot double-count in U. What it can do is leave two laws
pricing one event, an unrecovered loss, at different prices. The U price of a hole is:

```text
   c_miss(δ, λ)  =  min( δ·(m_arq − 1) , 1 + λ )        resend and be late, or give up; m_arq measured. At λ = ∞: δ·(m_arq − 1)
```

The form given is the arithmetic one.

| law | prices an unrecovered unit as | at a finite λ | verdict |
|---|---|---|---|
| t_tail(δ) = base·δ_auto/δ (§4.1; ζ: "a late symbol costs 100× more at Realtime") | late only | a Realtime miss is given up, so it costs 1 + λ | **Conflict, not a double count.** The rate law buys FEC against a lateness that no longer happens. A t_tail on c_miss is an **open candidate, not derived**. base = 10⁻⁵ stays unprovenanced. ζ is a ratio of late prices and must not be read as λ |
| w_bw(δ) (§5.7), 0 at Realtime | path loss free; lateness carried in E_i | a residual loss costs 1 + λ | **Conflict.** w_bw has no derivation from U. Recorded debt; a test must bound it |
| request bar; c_L = P_arq(ρ, r)·δ/d (§7.6) | late, with ρ | ρ goes | restate on c_miss. Identical at λ = ∞ |
| D(δ) (§5.6, `shed.rs`; dormant at ρ = 1) | a give-up age from δ alone | replaced by m·d̄ | two deciders if both are kept. **Delete D as a give-up age.** The span law's D stays |
| Copa δ (§8.2) | none (a queue law) | — | no conflict |
| entrance q(δ), κ(δ) (§6.9) | a congestion signal | drops at a non-responsive flow are share losses priced without λ | **Open**, a pricing gap |
| §3.5 P(lost) = 1 − ρ; §4.10 (t_tail, ρ, r) | ρ as a promise | σ reported | rewrite on (t_tail, ψ, r) |

## 4. Provenance and reach (for whichever X the owner declares)

| symbol | provenance |
|---|---|
| δ | declared dial, unchanged |
| λ (ψ in the paper) | **declared**, dimensionless. Mean of ln d: one value. Arithmetic: (λ_RT, ∞, ∞). Objects: ∞ (§2.6, owner) |
| 1 | derived: the unit's throughput, with a free slot (§2.2) |
| m | derived from U's per-unit marginal under X (§2.1) |
| a(s), q, ô_p, h, d̄ | §2.4 |
| the flight test, the sites | unchanged from giveup-rule §1: `serve_gaps`, the tail sweep and the request arm, with the verdict taken only when the hole law would fire. Never on a raw gap report |

**At λ = ∞, m = ∞.** Arithmetic gives that exactly. The mean of ln gives it by f64 overflow at Bulk, and at Auto as
an age beyond the u64 clock. Either way `x ≤ m·d̄` needs no branch.
- The ±2 % tests run on μ = 1/(1 + λ).
- Under the mean of ln d they also run on δ through every preset. m is continuous in δ: at λ = 30, δ = 5 gives
  m = 493.

**Degeneracy (a formula-first finding, owed a ledger verdict).** On unqueued paths the rule reads λ only through
which resends pass. On the soak geometry the bands are:

| reading | no resend | path-0 resends pass | path-1 resends pass |
|---|---|---|---|
| arithmetic, d̄ = 28 ms | λ < 61.5 | 61.5 ≤ λ < 179.6 | λ ≥ 179.6 |
| mean of ln, d_g = 26.7 ms | λ < 42.0 | 42.0 ≤ λ < 75.4 | λ ≥ 75.4 |

- Inside a band, λ moves only the age at which stale resends are cut, and only on queued paths.
- Gauge: the share of verdicts with d(s) within ±2 % of m·d̄.

**Reach.**
- **Paper.**
  - §1.2 and §2.1: the triangle becomes (δ, ψ) plus H.
  - §3.5, §4.1, §4.10, §5.1, §5.6 (deleted as a give-up), §5.7 (w_bw debt), §6.1 (stall(δ, ρ); the λ clash), §6.4,
    §7.5 (λ → ψ), §7.6.
  - §8.2: U gains ψ·ln σ.
  - §9.1: X, the content row and ψ.
  - §11.2, §11.3, Appendix A.
- **ADRs.**
  - A new ADR, which states X, ψ, the objects' value and the WindowFloor.
  - It supersedes ADR-0090 at the Realtime tunnel point, and ADR-0064's ρ dial and its decision 3.
  - It revives ADR-0084's `WindowFloor` without the budget. ADR-0084 is frozen, so the new ADR carries it.
  - ADR-0094's delivered counter becomes exact through the verdict set.
  - It feeds ADR-0096's F.
- **CLAUDE.md.**
  - Line 6: "(δ, ρ, r) triangle".
  - Line 22: "ρ is the retention contract — an INDEPENDENT dial…" becomes ψ.
  - The forbidden example `reliable = (ρ ≥ 1)` gains `(ψ = ∞)`.
  - The rho_deny_list paragraph.
- **Gates.**
  - `raptorpath/tests/rho_deny_list.rs`: re-keyed to ψ, or retired.
  - `hint_deny_list.rs`: unchanged under the mean of ln d. Under the arithmetic mean, the preset row raises
    ALLOWED_COUNT_MAX, which the ADR authorises.
  - `test_visualizer.mjs`: ±2 % on μ.
  - `test_continuum_one_law_across_the_dial`.
  - raptorpath-core: N = 1 and N = 2 absolute tests (split error, slow-path resend), and the backlog gauge.
- **Roadmap.**
  - `model-three-knobs`: T becomes T* = m·d̄.
  - `meas-s51b-rho`: moot.
  - `model-skip-rule-efficiency`.
  - The `rec-*` nodes, as in giveup-rule §6.
  - pending-decisions item 11.

## 5. The readings, computed

**Anchors.**
- Auto's stored outage rows have in-order delay 65 ms (H = ∞, `entr-outage-vm2`) and outages of up to 30 s, so they
  need m_A ≥ 461.5.
- Realtime "no first resend" needs m_RT < 3 on a symmetric unqueued path, and m_RT < 2.25 (arithmetic) or < 2.36
  (geometric) on soak.

| single λ | m: Realtime / Auto / Bulk, arithmetic | m: Realtime / Auto / Bulk, mean of ln |
|---|---|---|
| 0 | 1.02 / **3 (ARQ edge)** / 201 (13 s at 66 ms) | 1.02 / 7.39 / 7·10⁸⁶ |
| 16.2 | 1.34 / 35.4 / 3 441 | 1.41 / beyond the u64 clock / +∞ |
| 30 | 1.62 / 63 / 6 201 | 1.86 / 8.4·10²⁶ / +∞ |
| 42 | 1.86 / 87 / 8 601 | 2.36 / 2·10³⁷ / +∞ |
| 99 | 3.00 / 201 / 20 001 | 7.39 / 7·10⁸⁶ / +∞ |
| 229.25 | 5.6 / 461.5 / 46 051 | 100 / ≈10²⁰⁰ / +∞ |

- **Arithmetic.** No λ satisfies both "Realtime allows loss" (λ < 61.5 / 99) and "Auto keeps its outages"
  (λ ≥ 229.25). Hence the preset row.
- **Mean of ln.**
  - λ ∈ [16.2, 42) satisfies both on soak, and λ ∈ [16.2, 53.9) on a symmetric unqueued path.
  - The 16.2 lower bound is the u64 clock at a 20 ms anchor, so Auto is an identity at any representable age.
  - The 30 s rows alone need only λ ≥ 2.07.
  - With λ in U, the selection defect of §15.16.6 becomes the priced trade: dropping a unit raises U only if
    δ·ln(d/d_g) > 1 + λ.

## 6. Open

- **X**, the owner's declaration.
- **The value under X.** Under the mean of ln d, one λ in a band that behaves the same throughout. Under the
  arithmetic mean, λ_RT.
- **Objects:** λ = ∞ by hand-over kind (§2.6).
- **Place 2** (the unsent backlog) and first copies at a finite λ: q34's x̂ → 1 step, the latch and the second
  decider.
- **The backlog term c_slot at place 3:** gauged, not bounded.
- **The conflicts:** t_tail (candidate only), w_bw, and the entrance's drops at non-responsive flows.
- **The ½ split in ô** now decides at a finite m: N = 1 and N = 2 tests.
- **Flow identity** for the cumulative anchor (hash buckets with no flow end).
- **Rows:** paced-UDP content, an inner-TCP Realtime stop row, a both-path Realtime outage. None exists.
- **WindowFloor at N = 2** (giveup-rule §5 caveat).
