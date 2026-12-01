# repair-debt-accounting: what the proactive bank owes, continuous in rate

Status: DERIVATION, no code, no VM. Node `rate-defect-lowrate-cancel`; its verdict is in the ledger
(C11 DEGENERATE(Realtime low rate)). This doc is the debt-accounting derivation that stayed open,
plus C10's margin. Part two of one account: §1 of `rate-overprovision-fix.md` gives the per-source
wire identity `w = 1 + p + x + g`. This doc is the map from the rate law's r to p, and the margin g.
Code at `f5b86db9` (identical under `raptorpath/src` to plan 69's BASE `3906ac6f`). Scripts in
`docs/derivations/rate-overprovision-fix/`.

## 0. Answer in plain words

- **The shipped debt emits about ⌊m·r⌋ repairs per cumulative-ack cycle**, where m is the number of
  sources sent between two ack advances. The ack subtraction removes whatever fraction was not yet
  emitted, and the floor at 0 forgives the rest.
  - At 36 sources/s against an 11 ms RTT, m < 1/r, so it emits nothing.
  - At c2 Auto it emits about 75–95 % of the accrued r.
  - This is the "per ack cycle" quantity defect that paper §3.3 says was fixed, come back through
    the subtraction.
- **The paper, the model and the bank's own sentence say "r per source sent".** Paper §3.3
  ("TaperBudget … the wire consumes r as computed"), §4.13's anchor 2 ("Emission is r(β) per
  source"), and the wasm model (`debt += r` per source, no ack subtraction) all say so.
- **The derived accounting is one expression with no ack subtraction:**
  `D ← min(D + r_eff, max(r_eff·W, 1))` per source or resend sent, and `D ← D − 1` per proactive
  repair. Its emission is r_eff per send at every rate. An ack advance is credited against nothing
  in the bank. The window cap, which shrinks with the window, is the only bound.
- **A second sentence is defensible** (§2, U): "each source owes the taper mass that falls before
  its acknowledgement" (§3.3's other sentence). It is also continuous, and gives r·q per source at
  LR instead of r. The coordinator picks; S is recommended (§5).
- **At low rate the fixed accounting buys little.** An LR slot's trailing span holds one member, the
  previous source. A slot therefore closes a hole only when that source was lost (about ε = 2.5 % of
  slots), and only about one RTT (11 ms) before its resend would. Covering the in-flight newest source
  would also save the 28 ms detection wait. That is a span-law finding (§4), and the price of the
  0.45 per source the law asks for at Realtime is δ's question (`rate-overprovision-fix.md` §4).
- **C10's margin `ceil(retx·ε)` is an indicator, not a law.** Its formula value is ≤ 0.1 per report
  and the ceil rounds it to 1 on every report where the per-ack EWMA is nonzero: 0.96 of reports at
  LR, 0.17 at c2, 0.07 at c8. The derived replacement is r accrued per resend into the same bank
  (§4.13).

## 1. The expression the code implements

```text
   per source sent:            D ← D + r_eff                         emit_source.rs:748
                               while D ≥ 1 ∧ W > 0:  D ← D − 1, send one proactive repair     :751–752
   per gap report served:      D ← max(0, D − nacked·r)              sender_phases.rs:1176–1177
   per cumulative-ack advance: D ← max(0, D − newly_acked·r)         sender_phases.rs:1332–1333
```

- r_eff is the spare-clamped cadenced rate (`emit_source.rs:580`) after `RWM_MIN_R` and the
  generation floors (both off by default).
- The sentence the code states at the ack site is "ACK'd symbols no longer need proactive coverage"
  (`:1283`). At the report site it is "NACK'd symbols are handled reactively now" (`:1167`).
- **The ack-advance site is in no register.** Paper §11.2 lists only the report site ("debt
  reduction `repair_debt −= nacked·r` … a proxy"), and §4.13 names only that one as what the ledger
  replaces.

**What it emits.** Take the c2 or LR steady state, where each advance acknowledges at least the
sources sent since the previous one (a ≥ m).
- After the advance D = max(0, frac − a·r) = 0, because the residual frac < 1 is at most m·r ≤ a·r.
  Each cycle therefore starts at 0.
- So per cycle the bank emits ⌊m·r⌋, and per source

```text
   p_code(m, r)  =  E[ ⌊m·r⌋ ] / E[m]   ≈   r − 1/(2·m̄)   (m̄·r ≫ 1),      =  0   (m̄·r < 1, m deterministic)
```

**Shape against the no-mode-switch rule.**
- At fixed m, `⌊m·r(δ)⌋` is a step function of r. r(δ) is continuous in δ, so the delivered repair
  steps in δ at every r = k/m.
  - At m = 3: zero repair for r < 1/3, then one per three sources.
  - At m ≈ 1 (LR): zero for every r < 1.
- The steps are smoothed only by the spread of m across cycles.
- It is also a step in the send rate against the RTT (m ≈ λ·T_ack), with no declared threshold.
- So the accounting turns a continuous law into a rate-keyed on/off behaviour. That is the
  mode-switch pattern, created by arithmetic rather than by a branch.

**Readings.**
- **LR** (plan 68r, Realtime ρ = 1, 36 sym/s, 9 rows; `lr_read.out`):
  - rr p50 0.425–0.48;
  - debt p50 0.02–0.04, max 0.21–0.33, never 1;
  - m̄ ≈ λ·RTT = 36 × 0.0113 = 0.41;
  - p = 0 on all 9 rows, so cod (0.021–0.025 per source) is entirely margin.
- **c2 Auto S2** (VM batch 1, no copies, 12 rows; `rr_vs_cons.out`): pslot per source 0.179–0.193
  against the source-weighted rr 0.190–0.251, so 75–95 % of accrued r is emitted. The proxy weights
  0.5 s rr samples by sources, so it is a bracket only. It is consistent with 1/(2·m̄) at m̄ ≈ 9
  sources per advance and r̄ 0.23. That m̄ is inferred; the advance count is not printed.
- **c8 Auto S2:** 87–103 %. c8's cumulative ack stalls for long periods, so m̄ is large.

## 2. The two sentences, side by side

**S: "r is repair per source sent."**

```text
   D ← min( D + r_eff ,  max(r_eff·W, 1) )     per source or resend sent
   D ← D − 1                                    per proactive repair sent (while D ≥ 1 ∧ W > 0)
   no other operation on D
```

**U: "each source owes the taper mass that falls before its acknowledgement"** (§3.3: τ(t) = r·q·(1−q)^t, "once a symbol is acknowledged its taper stops").

```text
   D ← D + r_eff                                per source sent
   D ← D − Σ_{s acked now} r_s·(1 − q)^(j_s + 1)  per cumulative-ack advance      (no floor at 0)
   D ← D − 1                                    per proactive repair sent
   ⇒ owed per source  =  r·(1 − (1 − q)^(j + 1)) ,   j = sources sent after s before its ack
```

| | S | U | code today |
|---|---|---|---|
| source in the paper | §3.3 TaperBudget ("the wire consumes r as computed"); §4.13 bank and anchor 2 | §3.3 taper ("its taper stops" at the ack) | neither; the ack site is unregistered |
| wasm model | matches (`debt += r` per source, `raptorpath-wasm/src/lib.rs:2524`, cap 8.0) | no | diverges, with no bounding test |
| per-source emission at LR (j = 0) | r ≈ 0.45 | r·q ≈ 0.23 (q ≈ 0.51 from σ² = 2B − 1 ≈ 2.9, paper §2.4) | 0 |
| at c2 Auto (j ≫ 1/q) | r | r·(1 − (1−q)^(j+1)) → r | r − 1/(2m̄), 75–95 % of r |
| i.i.d. channel (q = 1) | r | r (identical to S) | as above |
| continuity | linear in r; no term in λ or RTT | continuous in j, q, r; j is a measured count (no threshold) | steps in r(δ) and in m |
| extra state | none | the offset j_s per acknowledged source (the sender has the send order; j_s = seq distance to the newest sent at the ack) | — |
| floor at 0 | not needed (only −1 steps, taken at D ≥ 1) | must go: D < 0 is credit for repairs sent ahead of the ack | the floor is what forgives |

**What the ack advance should be credited against:**
- **Why the subtraction exists, and why S drops it.** It came in with ADR-0037's fractional repair
  accumulator (d8925b4f, 2026-03-18; then `newly_acked × loss × REPAIR_FACTOR`), with the stated
  reason "ACK'd symbols no longer need proactive coverage". That is true of the symbol and false of
  the share: repair is window-fungible, so a share not yet emitted when its source is acknowledged
  still covers the sources that remain in flight. The reason was never derived against the
  per-source sentence of §3.3; S answers it by moving the bound to the bank cap (live W).
- **Under S: nothing in the bank.** Repairs are window-fungible (§3.3, premise A1 of
  `rate-overprovision.md` §3.3). A source acknowledged before its share went out passes that share
  to the sources still in the window. The only legitimate bound is the bank cap, which reads the
  live window W and so shrinks when the window does.
- **Under U: the acknowledged sources' unexpired taper tail,** `r·(1−q)^(j+1)` each, which is what
  §3.3's truncation removes. Never the whole r.
- **The report subtraction (`nacked·r`) goes under both.** Its job, not double-covering a hole that
  ARQ will serve, belongs to the reactive term's count a_c (§4.13; node 3,
  `adr50-split-choice.md`).

## 3. The limit where the inter-send time exceeds the RTT

At 36 sources/s, sources are 27.8 ms apart against an 11.3 ms RTT, so m̄ = λ·T_ack ≈ 0.41 < 1.
- **S:** emits r per source. The bank crosses 1 every ⌈1/r⌉ or ⌊1/r⌋ sources. With W = 18 and
  r = 0.45 the cap max(r·W, 1) = 8.1 is inert: it binds only when W < 1 + 1/r = 3.2.
- **U:** emits r·q ≈ 0.23 per source.
- **Code:** 0.

Neither sentence has a low-rate branch, and neither compares 1/λ with the RTT. The difference
between S and U is the burst memory q, a measured input.

## 4. What an LR slot covers (span law, ledger S02 / S03)

- **The trailing span** is `[max(ws, end − A*), end)` with `end = newest + 1 − Δ`
  (`emit_source.rs`, the slot body after `:751`).
- **At LR**, A* = ceil(rate·d) = 1 and Δ = ceil(rate·jitter) = 1 on all 1 051 `[SPAN]` lines of the
  nine LR rows (`a_star=Some(1) delta=Some(1)`). So the span is {newest − 1}, the previous source.
- **The previous source was sent 27.8 ms before the slot fires.** Either it arrived, and was
  acknowledged about 11 ms after its send, so the slot adds nothing for it. Or it was lost, and the
  receiver detected the hole when the newest source arrived.
  - In the lost case the slot travels with the newest source and decodes the hole on arrival. The
    resend fires only when that gap report reaches the sender, so the slot beats it by about one RTT.
  - **So an LR slot closes a hole with probability ≈ ε(1 − ε) ≈ 0.024 and saves ≈ RTT ≈ 11 ms when
    it does.**
  - A slot over the in-flight newest source (the leading-window form, which the trailing span's
    jitter guard Δ replaced) has the same ε yield. It saves more, though: detection waits for the
    next source, 27.8 ms, then the RTT. So it saves about 39 ms.
- **In general,** the yield per slot is the chance that the span holds an unrecovered loss when the
  slot lands, and the saving is how much earlier than the resend it lands. A span member j sources
  back has been detected lost (if lost) when j·(1/λ) exceeds the detection time. Its resend is then
  already on the way when j/λ exceeds detection + RTT:

```text
   saving per decoded hole  ≈  clamp( T_detect + RTT − j/λ ,  0 , T_detect + RTT )     LR: j = 1 → ≈ RTT ;   c2: j ≪ λ·RTT → the full T_detect + RTT
```

- So at low rate the trailing span is the low-value placement. That is **a finding for the span rows**
  (A* and Δ, ledger S02 / S03): at λ·RTT < Δ the jitter guard excludes the only member whose loss is
  not yet detected. It is listed for those rows, not derived here.
- **What changes under S at LR:** p goes from 0 to about 0.45 per source. The slots close about
  0.45 × 0.024 ≈ 0.011 holes per source (about 45 % of the losses) about 11 ms early. Whether that
  is worth 45 % overhead is δ's price at Realtime, the same open question as
  `rate-overprovision-fix.md` §4. The accounting's job is only that the law's r reaches the wire.

**The law's own inputs at LR are also off** (for `rate-overprovision-fix.md` §5):
- plu reads 0.070–0.083 against a wire truth of 0.025;
- W = 18 counts about 17 acknowledged keep-behind members, against a live set of about 1.
- So the r ≈ 0.45 the bank cannot emit is itself inflated. With an honest ε̂ of 0.025 at W = 18 and
  σ² 2.9, the core term gives about 0.31.

## 5. Recommendation (marked as such), costs and shape

**Recommendation: S.**
- It is the sentence the paper's bank, its §4.13 anchor and the model already state. It needs no new
  state, and it makes `p = r_eff` an identity that a test can pin.
- U is coherent, but it adds the taper's burst memory to the accounting. That memory is already the
  rate law's business: the mass and burst terms read the same channel.

| | S | U |
|---|---|---|
| c2 Auto, today's r | p rises to ≈ accrued r: +0.00 to +0.06 per source; goodput −0 to −4 % at the wire-bound cell (§1 identity) **unless the rate fix lands with or before it** | the same at c2 (j ≫ 1/q) |
| c8 Auto | +0.00 to +0.03 | the same |
| LR, today's span law | +0.45 per source; closes ≈ 0.011 holes per source about 11 ms early (§4) | +0.23 per source; ≈ 0.0055 holes per source |
| LR, newest-source span | the same count; saves ≈ 39 ms per decoded hole (r inflated by E07) | the same, at 0.23 |

**Cap.** `max(r_eff·W, 1)` is §4.13's bound (provenance: paper §4.13, "a bank is needed"; the 1 is
one repair symbol, the unit of D).
- It binds only if W < 1 + 1/r_eff, or when a closed turn or W = 0 blocks emission. Under the gate
  the accrual is already r_eff = 0 in a closed turn (`hoff_gate::r_eff` before `+=`), so nothing is
  banked there.
- **Bind gauge:** `bank_cap=` counts accruals where the cap lowered D. Predicted 0 at c2, c8 and LR
  (W ≥ 18).
- The wasm model's cap of 8.0 (`lib.rs:2524`) has no provenance and becomes `max(r·W, 1)`. That is a
  deliberate model change with a `GOLDEN_CAPTURE=1` re-capture.

**Shape checks.**
- **Units:** D in repair symbols; r per source.
- **Order in N: none.** One bank per sender, so N enters only through r (the worst path's) and W.
- **Absolute values** for the test fixture: 2 000 sources at r = 0.437 (a non-integer product), with
  a cumulative advance every m sources (`debt_fixture.py`, run: `debt_fixture.out`). q = 0.51 is
  taken from the netem channel's σ²_skb 2.90 via σ² = 2B − 1; it is not an engine reading.

| m (sources per advance) | code (today) | S | U (q = 0.51) |
|---|---|---|---|
| 1 (LR) | 0 | 874 | 445 |
| 3 | 666 | 874 | 627 |
| 10 | 800 | 874 | 790 |

  The closed forms hold: code = (n/m)·⌊m·r⌋, and S = ⌊n·r⌋.
  - **N = 1 and N = 2:** identical. The bank and the cumulative ack are sender-global, so the path a
    source takes does not enter. At N = 2 with one source per path in flight, the m = 1 row applies:
    874 / 874 / 445.
- **Monotonicity:** p non-decreasing in r, and exactly linear under S.
- **Continuity in δ:** p = r_eff(δ), so p inherits r's continuity. The ±2 % preset test applies to
  the emitted count: at Bulk, Auto and Realtime, `p(δ·(1 ± 0.02))` against `p(δ)` with no step
  above r's own slope bound, at m = 1, 3 and 10, on a host fixture.
  - It is red today: at m = 3 and 3 000 sources, r = 0.330 emits 0 and r = 0.3366 (+2 %) emits
    1 000.
  - S emits 990 and 1 009 at those two rates (`debt_fixture.out`).
- **ρ:** not read. ρ composes as before, through the shed law's hole set.
- **Tests (red first):**
  - `debt_emits_r_per_source_at_every_ack_rate`: the fixture above at N = 1 and N = 2, red today
    red today with 0 against 874 at m = 1;
  - `debt_has_no_step_in_delta` (the ±2 % gate);
  - a bounding test for the model-vs-engine divergence until the engine change lands: engine p over
    model p ≤ 1 and ≥ 1 − 1/(2 m̄ r) at m̄ r ≥ 2.

## 6. C10: the margin `ceil(retransmitted × ε)`

**The sentence** (`sender_phases.rs:1108`): "extra repairs proportional to loss rate".

```text
   g_report  =  ceil( retransmitted_in_this_report × max_i loss_rate_i )          sender_phases.rs:1111–1117
```

| symbol | provenance |
|---|---|
| retransmitted | count of this report's resends |
| loss_rate() | E06's per-ack unweighted EWMA (status §51 Addendum 4: DISHONEST-INPUT as a per-datagram probability); not plu |
| ceil | none: "a step, not a law" (paper §11.2) |

**Bind gauge** (`margin.out`; margin = cod − pslot, firing gap reports = `mpr rep`):

| cell | margin per firing report | resends per report | formula value per report | ceil binds |
|---|---|---|---|---|
| LR (9 rows) | 0.96 [0.91–0.96] | 1.00 | ≈ 0.1 (α = 0.1 × one lost of one sent, read just after the loss ack) | on ≈ all margin reports: 1 against ≈ 0.1 |
| c2 Auto S2 | 0.17 [0.16–0.19] | 1.06 | < 0.1 (EWMA ≤ 0.09 after a burst) | on ≈ all margin reports |
| c8 Auto S2 | 0.07 [0.06–0.10] | 0.57 | < 0.1 | on ≈ all margin reports |

- So `g_report = 1{loss_rate > 0 at the report}` on every measured cell. The margin is the indicator
  that the per-ack EWMA has not yet decayed below zero.
- At LR the EWMA was just bumped by the loss the report announces, so it reads 1 on 96 % of reports.
  At c2 the EWMA prints 0 on 82–86 % of ticks (Addendum 4), which fits 0.17.
- This is the H-B margin share (0.0038 per source at c2 Bulk) seen from the report side.
- **The gauge to add:** `mgn=` (margin repairs) and `mgn_up=` (reports where 0 < retx·ε < 1, so the
  ceil rounded up). Predicted mgn_up/reports-with-margin ≥ 0.95 at LR, c2 and c8 Auto.

**The derived replacement** is §4.13's: a resend accrues r_eff into the bank like a source, which
is the "or resend sent" in S above.
- It is continuous in r and 0 at Bulk (r = 0).
- It costs r·x per source instead of the indicator: 0.0245 × 0.19 = 0.0047 at c2 against today's
  0.0039, and 0.45 × 0.024 = 0.011 at LR against 0.0227.

**Verdict proposal:**
- **UNDERIVED** (as now);
- **DISHONEST-INPUT** (E06's per-ack EWMA);
- **PINNED(LR, c2 and c8 Auto: the ceil turns a value ≤ 0.1 into 1; the margin is the two-valued
  indicator 1{loss_rate > 0})**. The criterion is `law-ledger.md` §1, "a two-valued floor/cap law
  … is PINNED", the T_cut usage. The ceil acts as a floor of 1 on any positive value.
  - The measured part is the margin per report (≤ 1 at about one resend per report). That the
    formula value is ≤ 0.1 is inferred from α = 0.1, since ε is not printed per report.
  - So the tag rests on that inference until `mgn_up=` exists, which the coordinator may prefer to
    wait for.

## 7. Registered prediction

### 7.1 Plan 69 stage L (current accounting on both arms; engine frozen until 69b ends)

- **Seat:** BASE-P and CAND, both at `3906ac6f`'s accounting.
- **Cell:** 68r's LR cell, 6 + 6 rows (`reg-handoff-gate.md` §17.2).
- **Predicted on every row of both arms:**
  - `pslot=` 0;
  - `[SPAN]` debt max < 0.5;
  - cod per source 0.019–0.028;
  - margin per firing gap report ≥ 0.85;
  - resends per report 0.9–1.1;
  - rr p50 0.40–0.50.
- **Rule:** any row with pslot > 0 or debt max ≥ 1 refutes §1's "the floor zeroes every cycle at
  m̄ < 1/r". Then the accounting derivation is re-read before any engine change.
- These are pre-data predictions for stage L. Stage L's own witness (§17.5: repairs per source
  within the A/A tolerance of B's, and B max ≤ 2) is unchanged by them.

### 7.2 Under the derived accounting S (a later row, after the engine freeze)

- **Seat:** main plus the S accounting (no ack or report subtraction, resends accruing, margin
  deleted), with a `GOLDEN_CAPTURE=1` re-capture.
- **Cells:** LR, and c2-100 / c8-100 Auto, 6 rows each, in a session that also carries the rate
  fix's arm if it is ready.
- **Gauge (both seats):**
  - `acc=`, the cumulative Σ r_eff accrued into the bank, printed beside `pslot=`;
  - `adv=`, the cumulative-ack advance count, which gives m̄ = src/adv.
  On the BASE seat `1 − pslot/acc` is today's forgiveness. Predicted there: ≈ 1.0 at LR,
  0.05–0.25 at c2 and within 1/(2·m̄·r̄) ± 0.05, 0.00–0.13 at c8.
- **Predicted (S seat):**
  - **LR with today's span law:**
    - pslot / acc ∈ [0.97, 1.0], so pslot per source 0.40–0.50;
    - `fill_coded` per proactive slot 0.012–0.035 (≈ ε(1 − ε), §4), so 0.005–0.017 holes per source
      closed by decode (about 20–70 % of losses);
    - decode-closed holes close 5–20 ms sooner than resend-closed ones (about one RTT).
    Rule: fill per slot in [0.008, 0.045] holds §4. Below 0.005, the slot does not reach the lost
    previous source in time. Above 0.06, the span covers more than one member.
  - **c2 and c8 Auto:**
    - pslot / acc ∈ [0.97, 1.0] (today's proxy reads 0.75–0.95 at c2);
    - `bank_cap` 0;
    - c2 goodput −0 to −4 % at today's r.
  - **N = 1 and N = 2 host fixture (§5):** exactly 874 at both N (m = 1, r = 0.437, n = 2 000).

## 8. Proposed ledger text

- **C11:**
  - loc stays.
  - formula: "debt += r_eff per source; −1 per proactive repair (while ≥ 1); −nacked·r per report and
    −newly_acked·r per ack advance, floored at 0 ⇒ emission ⌊m·r⌋ per ack cycle (m = sources between
    advances): r − 1/(2m̄) at m̄r ≫ 1, 0 at m̄r < 1".
  - derivation: "none; the ack-advance site is in no paper register; the paper's bank (§3.3, §4.13)
    and the wasm model emit r per source".
  - Add the verdict **DIVERGENT**: code against paper §3.3 / §4.13 and the wasm model, unbounded, no
    test.
  - modeswitch column (a note, not the tag; `law-ledger.md` §1 reserves MODE-SWITCH for a hint,
    `reliable`/ρ or a δ/ρ threshold): "no branch. The floor-0 subtraction makes the emitted count step
    in r(δ) at r = k/m (m = 3: 0 → 1/3 per source over +2 % in r), and at m ≈ 1 it is 0 for every
    r < 1. That is a behaviour step across dial positions (CLAUDE.md)".
  - Keep UNDERIVED and both DEGENERATE tags.
  - fix_class: "derived accounting S (`repair-debt-accounting.md` §2): no ack or report subtraction,
    resends accrue, cap max(r·W, 1)".
  - evidence add: "c2 Auto S2: 75–95 % of accrued r emitted (0.5 s proxy, bracket only)".
- **C10:**
  - regime: "margin per firing report 0.96 (LR), 0.17 (c2 Auto S2), 0.07 (c8 Auto S2), against a
    formula value ≤ 0.1: the output is 1{loss_rate > 0}".
  - verdicts: [UNDERIVED, DISHONEST-INPUT, "PINNED(LR, c2, c8 Auto: ceil rounds ≤ 0.1 to 1)"].
  - fix_class: "replaced by r accrued per resend into the bank (§4.13; `repair-debt-accounting.md`
    §6)".
- **S02 / S03 (span law), new evidence line:** "At λ·RTT < Δ (LR: 0.41 against Δ = 1, A* = 1 on all
  1 051 `[SPAN]` lines) the trailing span is {newest − 1}. A slot then decodes only a lost previous
  source (yield ≈ ε), about one RTT before its resend. The jitter guard excludes the newest source,
  whose loss is not yet detected and whose decode would save detection + RTT (≈ 39 ms against
  11 ms). A finding on the span law's value at low rate; verdict owed."
- **M-row (wasm):** "the model's debt cap 8.0 (`raptorpath-wasm/src/lib.rs:2524`) has no
  provenance; the engine's ack-advance subtraction has no model counterpart and no bounding test."

## 9. Proposed paper text

**§3.3 (exists), replace the "Taper budget" paragraph's last sentence:**

> The shipped emitter banks `owed += r` per source symbol (`TaperBudget`). The repair debt it grants
> into is then reduced by `newly_acked·r` at every cumulative-ack advance and floored at 0. Together
> these emit ⌊m·r⌋ repairs per ack cycle of m sources: r − 1/(2m̄) per source at high rate, and 0
> wherever a source is acknowledged before the next is sent (m̄·r < 1). That is the per-ack-cycle
> defect this paragraph used to call fixed. The derived accounting
> `D ← min(D + r, max(r·W, 1))` per source or resend sent, `D ← D − 1` per repair, with no other
> operation on D, emits r per send at every rate (`repair-debt-accounting.md`).

**§4.13 (exists), after anchor 2:** "On main the anchor does not hold. The ack-advance and report
subtractions make Ω = B emit ⌊m·r⌋ per ack cycle, not r per source (§3.3)."

**§11.2 (exists), new row:** "debt reduction per ack advance `repair_debt −= newly_acked·r`
(`sender_phases.rs:1332`) | no derivation; with the floor at 0 it forgives the unsent fraction every
cycle and zeroes the proactive plane at m̄·r < 1 | replaced by the bank of §3.3/§4.13 with no
subtraction".

**§5.3 (exists), one sentence:** "At λ·RTT < Δ the trailing span holds only the previous source. A
slot there can decode it only when it was lost, and about one RTT before its resend. The jitter
guard excludes the one member whose loss is not yet detected (ledger S02/S03)."

## 10. Node close

- **The node is already closed** on its ledger verdict.
- **The derivation it left open now has a candidate**, S recommended over U. The coordinator picks
  with the advisor.
- **C10 has its gauge readings and a verdict proposal.**
- **The derivation closes when:**
  - the pick is made;
  - §8's ledger text lands;
  - §9's paper text is accepted (formula first).
- **The engine change waits for:**
  - plan 69's freeze to end;
  - the rate fix at c2 (§5's cost row), so the two ship in one guard with an off-Bulk stage
    (`meas-guard-bulk-blind`).
- **The span-law finding at low rate (§4)** does not block the accounting. It decides how much the
  LR repair is worth, which is the span rows' business.
- **§7.1 is registered for stage L** and needs no change to plan 69.
