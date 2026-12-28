# λ prerequisites: what the resend test and the floor need before they land (2026-12-24)

Read-only: no build, no VM, no branch, no commit. Read on main `ae53154a` and branch `per-flow-order` (`1c82ccb2`).
Paths are repo-relative, or `evidence\…` for the evidence archive. Sources: `delivery-price.md` (DP),
`giveup-rule.md` (GR), roadmap `model-three-knobs` (route note 2026-12-25).

**Settled before this note, and not reopened.**
- Aggregation is the **arithmetic mean**, so m = 1 + (1+λ)/δ. The geometric reading was withdrawn (`model-three-knobs`).
  DP's verdict, "X undeclared", is superseded.
- λ has one value per named point.
- λ v1 is only the resend test plus the WindowFloor.
- The one owner value left is Realtime's λ. It is asked later, with the measured curve from the content row (route step 4).

Every answer below is one form. Where a form needs an owner value, the value is named.

---

## 1. Which delay d, and d̄ in the engine

### 1.1 d is fixed by the score, not by Copa

**The three readings of Copa's d.** Paper §4.9 (`docs/fec-arq-model.md` ~1109–1147, table row at 1128) lists them:
- Copa's operating delay, D_arq/d ≈ 1.03;
- a propagation-scale reference, ≈ 2.2;
- the measured repair delivery delay.

None of them is λ's d. Copa [Copa2018, §8.2] is cited only for the **form** U = ln g − δ·ln d.

**The VM score has two delay statistics today.**

| statistic | where | unit | origin → end | aggregation |
|---|---|---|---|---|
| offbulk-v3 d (paper §9.1) | `tools/l1/threadp1_parse.py:143` `inorder_delay` | tunnel source seq | first source send → tunnel cumulative in-order ack | row mean of 250 ms tick samples (a time average, not a per-unit mean) |
| content row | `evidence\wt-content\tools\soak\content_stream.py` (uncommitted) | application packet of one paced UDP flow | application send stamp → application receive, CLOCK_MONOTONIC on one host | computes both `u_ln` and `u_arith` |

**λ's d is the content row's.** It is the per-packet end-to-end delay:

```text
   d(u)  =  t_recv,app(u) − t_send,app(u)          first arrival of u counts; u delivered
   U     =  ln g − δ·ln( (1/n)·Σ_u d(u) ) + λ·ln σ  = content_stream.py's u_arith
```

- **The row must score `u_arith`.** The module docstring (line 12) still reads "D = mean ln d". It must be corrected to
  the arithmetic mean before the λ sweep. Otherwise the scored U and the law's m disagree.
- **offbulk-v3's d stays the score for the non-λ rails.** It cannot see a give-up: tick sampling, a tunnel seq, and an
  origin at first send, which excludes intake.

### 1.2 The unit the law judges

**The law judges a source seq, not a packet.** One symbol packs several packets (`SymbolPacker`). Resends, the store
and V are per seq.

**The seq test is the sum of its packets' marginals.** This is within DP §2.1's linearisation, the per-unit marginal.
The score is per flow, so each packet is priced against its own flow's anchor d̄_f, with weight 1/n_f (U_f's per-unit
marginal):

```text
   resend s  ⇔  Σ_{f ∈ s} (k_f(s)/n_f) · [ 1 − μ·δ·(d_f(s) − d̄_f)/d̄_f ]  ≥  0         μ = 1/(1+λ)
   single-flow s (the common case: at 512 B a 498 B packet fills a symbol):   d_f(s) ≤ m·d̄_f ,  m = 1 + (1+λ)/δ
```

- k_f(s) is the number of flow-f packets in s.
- d_f(s) uses the mean hand-over stamp of those packets. Under the arithmetic mean that is exact within the
  linearisation.

### 1.3 d̄: no estimator exists in the engine

**What the engine holds today, and what it lacks.**

| input | on main | status |
|---|---|---|
| t_h per packet | `tun/entrance.rs` `Item { pkt, t_read }`. `tun/mod.rs:348–366` `read_packet` returns `Bytes` only: t_read is consumed by the sojourn gauge and dropped | **missing per seq** |
| t_send1 per seq | `net/emit_source.rs:85` `retransmit_buffer: SeqRing<(send_time_us, path_id)>` | present |
| srtt_p | `scheduler/path.rs:530` `srtt()` (Copa EWMA of the application-echo RTT, dwell-inclusive; ledger C01 DISHONEST-INPUT) | present, recorded debt |
| RTprop_p | `scheduler/path.rs:910` `min_rtt()` (Copa windowed min; `None` in warm-up) | present |
| a mean delay | none. `[LAT]` (`net/lat.rs`) and `[ETA]` (`net/eta.rs`) are gauges, and `E_i` (`path.rs:374`) is a per-path forecast that no decision keeps | **missing** |

**The estimator (one form).** It is kept per flow stamp f (v13), over first copies, cumulative over f's life in the
session:

```text
   d̂₁(u)  =  (t_send1(s_u) − t_read(u))  +  ô_{p1(s_u)}           at u's first send
   ô_p    =  srtt_measured_p − RTprop_p/2                           RTprop_p = min_rtt_p; a send with either unmeasured is left out of (Σ, n)
   d̄_f    =  Σ_{u ∈ f} d̂₁(u) / n_f
   d_f(s) =  (now − t̄_{h,f}(s)) + ô_{p'}      t̄_{h,f}(s) = mean t_read of s's flow-f packets;  p' = nack_path (sender_phases.rs ~491, picked right after the flight test)
   a flow with n_f = 0 contributes no term; an empty sum is 0 ≥ 0, so s is resent (today's behaviour)
```

| symbol | provenance |
|---|---|
| t_read, t_send1 | measured on one sender clock (exact) |
| ô_p | srtt and RTprop measured; the ½ split is declared (three-knobs Q18 debt); C01's dwell-inclusive srtt is inherited. `srtt_measured()` (`path.rs:547`), not `srtt()`: a cumulative mean would keep the estimator's seed forever |
| first copies only | the linearisation's domain (DP §2.3). It also stops the anchor ratcheting on its own late copies |
| per flow f | the score reads one flow's d (content row), and the stop row is another flow. One tunnel λ, δ prices each flow's U |
| cumulative, no window | no constant. For a row that is one flow it is the row's mean |
| hold h excluded | exact at H = 0. Realtime is the only preset with finite λ, and H = 0 there (owner, `92b4bb13`). At an application-set H > 0 with finite λ, d̄_f under-reads by the flow's mean hold |

**Why not tunnel-wide: the two anchors differ by about 2× on stored Realtime rate rows.**
- **Download-dominated.** The tunnel in-order delay was 58–68 ms before the cut (GR §4, `entr-outage-vm2`, H = ∞).
- **The probe.** Its RTT is 49.7–50.5 ms, so its one-way delay is about 25 ms plus an e.hold of 10.7–14.1 ms
  (`seatmap.md`).
- **The cost.** A packet-weighted tunnel d̄ is the download's delay. Its intake wait and standing queue would move λ's
  band edges by that factor.
- **What survives.** DP's edges (pooled one-way 28 ms, an unqueued paced flow) belong to the per-flow anchor of the
  content flow.

**Divergences.** Each is bounded by a gauge on the content row; none is fixed in v1.
- **The law against the score.** Per row, compare the law's d̄_f for the content flow with the content row's `d_mean`
  (the ô split, the srtt dwell).
- **Flow identity.** f is a salted bucket with no flow end (ADR-0096 decision 1). Colliding flows share one anchor,
  which is safe: they already share one stage FIFO. A long session reuses f across successive flows: the anchor spans
  them. On the soak this is a known limit, reported, not windowed.

**Engine work d̄ needs.** These are prerequisites, not λ's law.
1. `read_packet` returns `(Bytes, t_read)`. Memory devices (`Rx::Blocking`) stamp at the channel receive.
2. The packer carries, per symbol, (f, Σ t_read, k_f) for each flow in it.
3. The `retransmit_buffer` value carries that list.
4. `emit_source` keeps (Σ_f, n_f) per f at the first send. That is at most 65 536 pairs, beside ADR-0096's u64 per f.

At λ = ∞ none of these is read by a decision (§2.2).

## 2. The ρ = 1 seat: λ replaces ρ < 1; it does not repair it

### 2.1 The give-up is built on the shipped ρ = 1 machinery (yes)

| piece | on main | λ's use |
|---|---|---|
| sent store | `sent_store` is drained by acks only (`net/sender_phases.rs:821` `prune_below(ack+1)`) | unchanged. A given-up seq leaves when the receiver's cumulative ack passes F. "Removal by ack only" survives |
| source pause | `net/mod.rs:2015` `tx_paused = reliable && store_len >= effective_store_cap` | unchanged. It is safe with give-ups only because the floor moves the ack (F02's own note: "safe at rho < 1 only together with the verdict floor") |
| reliable reorder buffer | `ReorderBuffer::new_reliable` (`net/reorder.rs:57`): no expiry, no force-drain | **one new seat-free method**, `pass_below(F)`: `drain_expired`'s body (`reorder.rs:179–212`) with k = F − 1 and no `reliable` read |
| receiver frontier | `net/receiver.rs:379` `next_expected = max(next_expected, dseq+1)` | on WindowFloor, `next_expected = max(next_expected, F)`, then the next WindowAck carries it |
| late copy below F | `reorder.rs:94–101`: `seq < next_deliver_seq` is delivered at once (late fill) | delivered, if dedup has not seen it. It is counted as `late_fill` (§3) |
| per-flow release | `per-flow-order` `flow_order.rs` `on_frontier` (the expiry give-up arm); ADR-0096: F counts given-up seqs | `pass_below` output goes through the same arm. No change |
| wire | `per-flow-order` reserves `ControlMessage::WindowFloor { floor: u64 }` in v13, ignored on receive (`net/control_msg.rs`) | a receive rule only. No v14 |
| verdict site | `serve_gaps` is the only resend site. The tail sweep feeds it (`net/mod.rs:2373–2382`, `FireCause::Timer`). `RepairRequest` asks for coded spans, not copies (`control_msg.rs:112`) | one site (§3) |

### 2.2 The λ = ∞ identity, with no branch

The engine form is §1.2's sum, written in μ = 1/(1+λ). Every d̄_f in a term is greater than 0 (n_f > 0 and ô > 0), so
no ∞·0 arises:

- At λ = ∞, μ = 0, so every term is k_f/n_f > 0 and every judged-lost hole resends.
- So V = ∅. Then F = min{s ≥ A_rx : s ∉ V} = A_rx, and the floor is never sent: it is sent only while F > A_rx.
- No `is_finite` and no branch on λ.

**The identity proof.**
- The decision pins and the sim preset traces must be byte-identical.
- The binary changes: `binid: expected-change` for the new state of §1.3.

### 2.3 Order of commits

1. λ lands at ∞ beside the ρ < 1 seat. At μ = 0 λ takes no verdict, so the seat still has one decider, the shed.
2. The seat deletion, in its own commit, which is an identity at every preset (all ρ = 1, ADR-0090).
3. The Realtime λ flip. With finite λ and ρ < 1 together there would be two deciders, so the flip comes only after
   the deletion.

### 2.4 What deleting the ρ < 1 seat removes

**Engine.**
- **The flag.** `window_reliable`, all `BIT` names (`rho_deny_list.rs:65–74`) and their plumbing. The CLI and TOML
  keys stay as tombstones (ADR-0084 Amendment 1 item 6 pattern). `PARTIAL_DELIVERY_WARNING` (`config.rs:269`) goes.
- **The shed.**
  - `shed_armed`, `shed_allowed`, `shed_deadline_us` as a give-up age, `shed_seqs`, the 1 − ρ budget, and the shed
    caller of `residual_loss_after_fec` (ledger R03's shed reach);
  - `shed_recv_hold` and `recv_shed_on`.
- **The seat arms.**
  - placement G01 (`place_symbol` stays at every point);
  - the evicting `ReorderBuffer` (expiry, force-drain, C9);
  - the full-channel drop (C10);
  - the rest of the seat rows: G01–G04 and G06–G12. The ledger has no G05; C5 extends S09.
- **The store gate's scope.** F02's `reliable &&` in `tx_paused`, and `plain_dyn_cap`'s, go. The gate then exists at
  every point. That retires F02 (MODE-SWITCH(live)) by deletion.

**`raptorpath/tests/rho_deny_list.rs`.**
- **What goes.**
  - `ACCEPTED`: 12 rows, 30 occurrences, Amendment 3's exception block, which the test parses from ADR-0084.
  - `DEBT`: 29 rows, 80 occurrences.
  - Both ceilings.
- **What it becomes.** BIT names are forbidden outright. Form (a) is re-keyed to λ: `delivery_price` and
  `mu_delivery` may be compared only inside `net/shed.rs::resend_worth`, the law of §4.
- **What stays.** `RHO_DEBT` (`late.rs` `lstar_us`) is ρ̂_heal, not retention. It stays until it is renamed
  `rho_heal`.
- **Same commit as the ADR.** The test parses ADR-0084, so the test change and the superseding ADR go in one commit.

**ADRs.**
- **The new λ ADR supersedes:**
  - ADR-0084: frozen by the owner on 2026-11-22. Its WindowFloor comes back without the budget, G_rx or
    `passed_undelivered`;
  - ADR-0064 decision 3 (δ-honest shedding) and its ρ dial;
  - ADR-0090 at the Realtime point only, once λ_RT is finite.

**Ledger.** These rows are retired as "deleted with the seat":
- F02, S04 (shed budget), S05 (receiver shed hold), M04's engine half, G01–G04 and G06–G12;
- S01 (D) is re-scoped to the span law only.

**Tests.**
- **They use the evicting seat explicitly, so they are deleted or re-keyed to λ:**
  - `account_rho_below_1`, `s06_reactive`, `sim_account_clean_link`, `sim_cross_os`, `sim_d_frozen`,
    `sim_gate_tracedump`, `sim_mixed_rho`, `sim_rt_identity`, `sim_shed_reach`, the ρ < 1 cells of
    `sim_preset_identity` and `sim_lost_tail`;
  - `tests/common/loopback.rs`'s `reliable: false` arm.
- **The other ~10 files only pass `--window-reliable`.** That is plumbing, so they lose the flag and nothing else.

**Docs.**
- **CLAUDE.md:**
  - line 6, the "(δ, ρ, r) triangle";
  - the ρ bullet ("ρ is the retention contract …"), which becomes λ;
  - the forbidden example gains `(λ = ∞)`;
  - the `rho_deny_list` paragraph.
- **Paper:** §3.5, §4.10, §5.1, §5.6, §6.1's ρ term, §6.4, §11.3 rows C1–C12.

**Roadmap.**
- **Moot:**
  - `meas-s51b-rho` (its own note);
  - `model-rho-step-sites` and `model-fix-seat-rho-branches`;
  - `rec-mixed-rho-stall`, `rec-defect-shedh-frozen`, `rate-shed-budget-rho`;
  - `model-floor-hold`. A sender-side verdict after the flight test needs no receiver hold.
- **Dissolves:** `rec-defect-deadline-hold-mismatch` (one decider).
- **Gets its fix:** `rec-evict-blocker-unresolved`, which gets the floor with repeat, without the budget.

## 3. The two-path floor

### 3.1 The property

**Notation.**

| symbol | meaning |
|---|---|
| C(s) | the copies of s, each with path p(c) and send time t_c |
| A(t) | the seqs the sender knows delivered: cumulative ack, max-merged over paths, plus SACK |
| J_p(c, t) | path p's own flight test has fired on c by t: the time threshold on p's own clock, or the packet threshold with ≥ 3 p-path seqs sent after c delivered (`sender_phases.rs:440–451`) |
| V(t), t_v(s) | the verdict set, and the instant s entered it |
| F(t) | the floor last sent by t |

**P (sender safety, absolute, checked at every floor emission):**

```text
   ∀t, ∀s < F(t):   s ∈ A(t)   ∨   ( s ∈ V(t)  ∧  ∀c ∈ C(s) with t_c ≤ t_v(s):  J_{p(c)}(c, t_v(s)) )
   and   F is non-decreasing,   F(t) ≤ hi(t) + 1
```

**P_truth (on the wire).** No copy of s < F(t) sent before t arrives after t.
- It is absolute on FIFO per-path links with stationary delay, where the packet threshold is exact.
- Elsewhere the time threshold can fire on a copy still in flight: it is `9/8·srtt` against a growing queue, or a
  lagging srtt.
- There it is bounded by the gauge `late_fill`: arrivals below the receiver's floor, per verdict.
- Such a copy is still delivered (§2.1), so the cost is order within a flow, and that is nothing at H = 0.

### 3.2 The floor rule that satisfies it

```text
   V gains s  only at serve_gaps, after the live flight's own-path test has fired (time_ripe ∨ fast),
              after nack_path is picked, when §1.2's sum is < 0; s leaves retransmit_buffer and nack_retx_at
   skip       serve_gaps skips s ∈ V at the loop head (as `shed_seqs.contains` does today, :376); V is pruned below the ack
   F(t)  =  min{ s ≥ A_rx(t) : s ∉ V(t) }          A_rx = the greatest next_expected over all paths' acks
   send F  when it advances, and on each ack whose next_expected < F
   repeat     the tail timer is armed while  retransmit_buffer ≠ ∅  ∨  F > A_rx ;  on a fire with F > A_rx it resends F
```

**Liveness (L).** If any path delivers control datagrams, then A_rx eventually reaches F, even when every floor
datagram before then is lost.

**Why the arming and the skip are needed.**
- **Without the arming term:** the timer on main arms only while `retransmit_buffer` is non-empty (`net/mod.rs:2195`,
  fire at `:2372`). A lost tail that is wholly given up empties it, so the floor would never repeat. That is the ρ < 1
  stall of `rec-evict-blocker-unresolved` again.
- **Without the skip:** a seq in V named by a later gap report reaches the `None => true` arm and is resent.

**Why P holds.**
- A resend fires only after its predecessor's live flight was judged lost. So when the newest copy is judged, every
  earlier copy was judged too (induction over the copies).

**The arms, case by case.**
- **On main the shed check sits before the flight test** (`sender_phases.rs:376–404`, against `440–453`). So the
  verdict must move after it. Otherwise a fast-path gap report gives up a slow-path first copy still in flight. That
  is GR §1's N = 2 case.
- **N = 1 arm:** the cooldown plus `legacy_age_ripe` (`:478`), which is ledger C04 debt. On one FIFO path that age
  test plays J's role, so P holds with J defined as that arm's test.
- **`None => true`** (`:446`): no live flight is recorded, so s is not in `retransmit_buffer` or `nack_retx_at`. s is
  then already acked, or it is in V and the skip removes it. V entry requires a `retransmit_buffer` entry, so this arm
  never adds to V.
- **The tail sweep** routes through `serve_gaps` (`FireCause::Timer`) and the same per-seq loop. The flight test at
  `:440` is not keyed on the cause.
- **A coded repair is not a copy.** That holds for `RepairRequest`, read only at the handler: `control_msg.rs:112`
  forwards it to a consumer or drops it, and `req_want` holds coded spans. If a repair decodes s after F, that is a
  late fill, and it is harmless.
- **A hole passed with no data** never reaches `on_frontier` itself (`per-flow-order` `flow_order.rs:74`). The later
  symbols drained by `pass_below` do, and `on_frontier` releases their packets unconditionally. So a flow is not held
  on a given-up k. This is the same path `drain_expired` uses today.

### 3.3 The property test (raptorpath sim, `test-seams`)

**Seams.** `on_verdict(s, t, judged: [(copy, path)])` and `on_floor(F, t)`.

**Cells.**
- N = 1;
- N = 2 on the soak geometry: one-way 20 / 40 ms, a 2 : 1 split;
- N = 2 asymmetric and jittered.

**Assertions.**
1. P at every `on_floor`.
2. **Red first:** a variant that takes the verdict before the flight test, as on main, fails at N = 2.
3. `late_fill = 0` on the N = 1 FIFO, stationary cells.
4. **L on a lost-tail cell.** The last k seqs are lost, the first j floor datagrams are dropped, and `next_expected`
   must reach F. Red first: without the timer's `F > A_rx` term it stalls.
5. At μ = 0: no `on_floor` at all, and traces byte-identical to main.

**`late_fill` at N = 2 is reported, not asserted to be 0.** It is the flight test's spurious rate turned into verdicts:
in a no-resend band, every spurious judgment becomes a give-up.
- The roadmap records that main's two-leg rows already exceed RFC 8985's 1/16 spurious budget.
- It also records that the evidence-membership fix sends about 2.2× source retransmissions on asymmetric lossy
  Realtime (`rec-defect-evidence-watermark`, `rec-law-feedback-lane`).
- So an assertion of 0 at N = 2 may be red on main's own judge. `late_fill` is printed beside the spurious-resend
  count on every N = 2 cell.

These are also the CLAUDE.md N = 1 and N = 2 absolute tests for the law.

## 4. Presets: hint → (δ, λ, H) in one place

### 4.1 Where the hint resolves today

The one place is `ProtocolHint::tail_loss_scale`, `control/fec_rate.rs:70`. It is the only variant match: ζ ∈ {0.01, 1,
100}. δ = δ_auto/ζ is formed by `scheduler/copa.rs:33` `hint_delta_price` and read only through `net/store_cap.rs:321`
`delta_price`, where `RWM_DELTA` overrides it. Ledger D01 is OK. The ρ default reads no hint (`config.rs:362`,
ADR-0090).

### 4.2 The map

That one match returns the named point:

```text
   ProtocolHint::named_point(self) -> (ζ, λ, H)
     Realtime → (0.01, λ_RT, 0)      λ_RT = ∞ at landing; the finite value is the owner's (route step 4)
     Auto     → (1,    ∞,    ∞)
     Bulk     → (100,  ∞,    ∞)
   tail_loss_scale(self) = self.named_point().0
```

- λ and H get config and CLI overrides in `config::resolve`, as independent dials, the same way `RWM_DELTA` overrides
  δ. That reads the point through the function and adds no variant token and no hint comparison.
- H = 0 at Realtime and ∞ elsewhere is the owner's (`92b4bb13`).

### 4.3 The deny list's counting, confirmed

`raptorpath/tests/hint_deny_list.rs:90–115`.
- **How it counts.** It counts variant tokens per (file, enclosing fn). Preset rows sum to exactly 14 =
  `ALLOWED_COUNT_MAX`, and the debt to 6 = `DEBT_COUNT_MAX`. There is no headroom.
- **The preset map does not grow it.** The new match keeps three tokens in one scope. Its row changes scope name only:
  `tail_loss_scale` becomes `named_point`, still 3 and still `preset`. The row is edited in the same commit.

**The law is a separate disclosure.**
- **When the scanner counts it.** Form (d) counts a comparison only if an operand holds a `DELTA` identifier
  (`hint_deny_list.rs:121–157`).
- **The precedent.** The shipped Copa queue law hoists its δ-priced level into a local (`copa.rs:708` `dq_target`), so
  it carries no row.
- **One form.** λ's test is written as `net/shed.rs::resend_worth(mu_delivery, delta_price, terms) -> bool` (it
  replaces `shed_allowed`; `terms` = §1.2's (k_f, n_f, d_f, d̄_f)), with `delta_price` in the comparison.
  - It is therefore one `law` row: "δ inside a law's own comparison … listed by name so the owner sees it".
  - `ALLOWED_COUNT_MAX` goes 14 → 15. The λ ADR authorises it, as the file's header requires.
  - Hiding it in a local would satisfy the scan but defeat the list's purpose.

## 5. One price for an unrecovered loss

**The price.** It is already in the paper: §4.9's L_pro prices a residual loss at its ARQ lateness, δ·D_arq/d. The
resend test picks the cheaper of "resend late" and "give up", so the one price is:

```text
   c_miss(δ, λ)  =  min( δ·D_arq/d̄ ,  1 + λ )          = min(δ·(m_arq − 1), 1 + λ);  at λ = ∞:  δ·D_arq/d̄ (today's)
```

In time units this is min(D_arq, (m − 1)·d̄): the lateness capped at the give-up line.

| law (ledger) | form at λ = ∞ | v1 (finite λ) | ledger verdict and bounding test |
|---|---|---|---|
| t_tail(δ) = clamp(base·ζ(δ), 10⁻⁹, 0.1), ζ = δ_auto/δ (§4.1, D06 OK) | unchanged. ζ = δ_auto/δ is exactly the ratio c_miss(δ_auto, ∞)/c_miss(δ, ∞), since m_arq cancels | **reads no λ** | D06 gains DIVERGENT(finite λ): "prices a miss as lateness; the machine charges min(δ(m_arq−1), 1+λ)". **Proposed one-price form (not derived; paper first, its own change):** t_tail(δ, λ) = base·c_miss(δ_auto, ∞)/c_miss(δ, λ), identical at λ = ∞. **Test:** over a (δ, λ, m_arq) grid, v1 equals the one-price form at λ = ∞ and is never looser at finite λ. The divergence is one-sided: more FEC, never less. base = 10⁻⁵ stays unprovenanced (recorded) |
| E_i's loss term plus w_bw(δ)·r_i (§5.7, D05 OK) | E_i = (in_flight/cwnd)·srtt + (½ + ε)·wire (`path.rs:377`). ε·wire is the ARQ lateness, already the λ = ∞ price. w_bw·r_i has no derivation from U | **reads no λ** | D05 gains UNDERIVED (w_bw·r_i not from U) and DIVERGENT(finite λ). **Proposed one-price form (not derived; paper first):** E_i's loss term is ε_i·min(wire_i, (1+λ)·d̄/δ), identical at λ = ∞. **Test:** placement output identical at λ = ∞, and the v1/one-price ratio of the loss term reported on the content row |
| request bar, c_L = P_arq(ρ, r)·δ/d (§7.6; `net/late.rs:100`) | the code already reads c = δ/δ_auto with no ρ. `lstar_us` feeds no decision: it is read only by `[LATE]` and `[REQ]` prints (`late.rs:281`, `recv_block.rs:101`) | **no change** | It is a gauge, not a decision, so it takes no ledger row. At the seat deletion the paper drops P_arq(ρ, r) (≡ 1). If it ever decides, its domain cap becomes ℓ + d ≤ m·d̄, identical at λ = ∞ |
| D(δ) = min(b(δ)·RTprop, 2·RTprop) as a give-up age (§5.6; `shed.rs:30`, S01) | dormant at every preset (`shed_on = !reliable`) | **deleted as a give-up age** at the seat deletion. `resend_worth` replaces `shed_allowed` at the same site, moved after the flight test | S01 is re-scoped to the span law's D (A*), which stays. `contract_stall_s` (`store_cap.rs:365`, `(1−ρ)·D + ρ·17/8·SRTT`, store law default off) becomes exactly 17/8·SRTT, its ρ = 1 term |
| Copa δ (§8.2), entrance q(δ) and κ(δ) (§6.9) | queue laws | none | no conflict. The entrance's drops at non-responsive flows are share losses with no λ price: a DP §3 pricing gap, recorded, outside v1 |

## 6. The degenerate range: draft ledger row

Arithmetic reading, unqueued paths. The bands are DP §4, re-computed there from the soak geometry.

```yaml
- id: <coordinator: next free id; recovery rows are C>
  rank: <coordinator>
  priority: <coordinator>
  name: resend test (delivery price lambda; give-up via WindowFloor)
  area: recovery
  reach: every seq judged lost at serve_gaps; acts only where lambda < inf (Realtime once lambda_RT is declared)
  loc: net/shed.rs resend_worth (planned; replaces shed_allowed); site net/sender_phases.rs serve_gaps, after the flight test
  formula: 'resend s iff sum_f (k_f/n_f)*(1 - mu*delta*(d_f(s) - dbar_f)/dbar_f) >= 0, mu = 1/(1+lambda); one flow: d_f(s) <= (1 + (1+lambda)/delta)*dbar_f'
  paper: '§8.2 U gains lambda ln sigma; give-up section (new); DP §2.1 marginal'
  derivation: U's per-unit marginal under the arithmetic mean (delivery-price.md §2.1); first copies excluded (linearisation domain)
  regime: >
    DEGENERATE on unqueued paths. A lost unit's first resend lands at q + RTT_p + gap + owd_p', a
    geometric constant per path, so the outcome is piecewise-constant in lambda with N+1 bands.
    Soak, unqueued paced flow (one-way 20/40 ms, dbar_f 28 ms): lambda < 61.5 no resend; [61.5, 179.6) path-0 resends
    pass; >= 179.6 all pass. Symmetric unqueued path: lambda < 99 no resend. Inside a band lambda
    moves only the cut age m*dbar - o-hat, and only where a standing queue or an outage stretches
    d(s).
  clamp: none (m unbounded; lambda = inf is mu = 0)
  inputs: dbar_f (cumulative per-flow first-copy estimate, §1.3; o-hat's 1/2 split Q18 and srtt C01 inherited)
  modeswitch: none (one formula in mu, no branch on lambda, delta or hint)
  verdicts: ['DEGENERATE(unqueued paths: N+1 bands in lambda)']
  measured: 'no'
  gauge: verdicts per row (executes witness); edge share (verdicts with d(s) within ±2 % of m*dbar); late_fill per verdict
  fix_class: >
    Not a fix target: the shape is inherent to any resend price on a fixed-delay path. Rule 18
    consequence: no mechanism verdict on lambda is drawn from unqueued rows. A lambda sweep there
    measures only band membership, and every lambda inside a band is one arm. The Realtime lambda
    question goes to the owner as a choice of band, with the queued-row curve beside it. The
    sweep (route step 4) must include rows with a standing queue (rate-limited content rows) and
    an outage, where m*dbar moves continuously with lambda, and it reports the edge share on every
    row.
  depends_on: []
  ships_with: [WindowFloor receive rule (pass_below)]
  evidence: delivery-price.md §4 and §5 band tables; giveup-rule.md §2.3 (first resend at the ARQ edge)
```

No threshold is attached to the edge share. It is reported, per rule 18, not compared against a bound.

## 7. The model (raptorpath-wasm): convert, do not bound

**What the model already holds on main, in one `Simulation`.**
- **The ρ give-up block** (`raptorpath-wasm/src/lib.rs:2554–2585`): age > D(δ) ∧ budget min(1 − ρ, R), the M04 row.
- **The three-knob state:**
  - hand-over stamps `h_seq`;
  - ô = `knobs::one_way_fwd(srtt, rtprop)` (`lib.rs:965`), the same srtt − RTprop/2 split;
  - a floor (`update_floor`);
  - L2 `knobs::resend_admissible(t, age, x) = age + x < t`;
  - a FIFO leg with a queue (`link.rs` `leg_send`; the default queue is inert).

**λ v1 is L2 with t = T* = m(δ, λ)·d̄ for a single-flow seq.** Its shape is L2's, but the model does not reuse L2: it calls
the same `resend_worth` (μ form) as the engine, so the strict `<` and the ∞·0 case of `age + x < m·d̄` never arise. So the model holds every input of the decision: t_h, ô, d̄ from its own
first-copy delays, and a queue, which shows the continuous part of §6. That meets CLAUDE.md's "shared only when the
model holds all its inputs".

**ADR scope (one form): convert.**
1. **At the λ landing (λ = ∞):** a bounding test pins the identity. The model at ρ = 1 and λ = ∞ gives up 0 at every
   preset. That already holds at ρ = 1 (M04 evidence).
2. **Before the Realtime λ flip:** the model's give-up block is replaced by L2 at T* in the same `Simulation`.
   - L1 and `dequeue_expired` stay at T = ∞, because λ v1 has no intake scope.
   - The model's floor becomes the verdict-set floor of §3.2, in place of `protected`'s timer form.
   - It is one deliberate model change, with a `GOLDEN_CAPTURE=1` re-capture.
   - `resend_worth` moves to `raptorpath-core` as class A, with:
     - ±2 % tests on μ and on δ through every preset (one-sided at μ = 0);
     - N = 1 and N = 2 absolute tests;
     - an executes witness.
3. **The visualizer gates gain ±2 % on μ at Realtime,** on a queued page geometry. On the default unqueued page, λ is a
   band step (§6).
   - At the λ = ∞ points (μ = 0), a multiplicative nudge is vacuous. They get a one-sided test instead: μ = 0 against
     the largest μ at which m·d̄ still exceeds the cell's largest d(s), read off the run itself, so no constant is
     added. Identical behaviour is required.

**Why not bound instead.** After the seat deletion the engine has no ρ, so a bounding test would bound a divergence
against a machine that no longer exists.

**Page work.** The UI work on the knobs page belongs to roadmap `model-viz-three-knobs`, which is owner-touched and
blocked. The ADR names it as the carrier and does not change its state.

---

## Open (none of these blocks λ landing at ∞)

- **λ_RT.** The owner's value, asked with the content-row curve, as a band (§6).
- **Paper symbol.** §6.1 already uses λ for the offered rate, and §7.5 uses λ for an overrun price. DP proposes ψ in
  the paper. That is a notation call for the coordinator.
- **The one-price forms of t_tail and E_i (§5).** Each is its own law change, paper first, after v1.
- **Content row.**
  - The docstring's D must be fixed to the arithmetic mean.
  - Whether VM content rows are one tunnel session each sets the horizon of the cumulative d̄ (§1.3).
- **Brief.** `brief-common.md` still names main as 730db880. Main is now ae53154a.
