# Three knobs (lifetime T, delay price δ, order hold H): recovered state, 2026-12-24

Read-only recovery. Nothing was built, run, branched or committed. Sources (all read with `git show`):
- `docs/derivations/three-knobs.md` (§1–§19; identical on github/main and on the last tag);
- `docs/derivations/three-knobs-revision4.md`: main holds §1–§14 (2 684 lines, last commit `074330d3`); the
  full text, §1–§15.19 (5 207 lines), exists only on tag `archive/q34-utility` = `4776053a` (2026-12-01, NOT merged);
- `docs/derivations/three-knobs-proof-plan.md` (main);
- roadmap notes of the eight nodes named in the brief plus `model-defect-stale-backlog-high-delta`,
  `model-fix-drain-backlog`, `model-fix-drain-evidence-lag`, `model-sender-queue-law`,
  `place-defect-tunnel-wide-order` (github/main `e8e5649a`, `docs/roadmap/nodes.yaml`);
- ADR-0084 (+ Am. 1–3), ADR-0086, ADR-0090, CLAUDE.md, `raptorpath/tests/rho_deny_list.rs`,
  `raptorpath/tests/hint_deny_list.rs` (main); branch `per-flow-order` `99a1d3c3` (local, worktree evidence\wt-pfo; ADR-0096
  Proposed, paper §3.8).

Tags and branches: `archive/three-knobs-{dband,q24,r8sim,neg}`, `archive/q34-utility`, `archive/toy-stage3e`,
`archive/viz-three-knobs` (github); `origin/three-knobs-rev4`, `origin/three-knobs-rev5` (merged to main 1123d0a7 and
5c8bb0fd). There is no live `three-knobs` branch on github.

---

## 0. Read first: the baseline moved under every verdict below

The derivation stops on 2026-12-01. Main changed since then in four ways that touch every old-vs-new word:

1. **Hand-off gate is the default** (ADR-0086, Accepted, merged 2026-12-08; ADR-0091). The derivation's "no-queue
   Realtime arm" is the gated sender at ρ < 1. On main today that is only the experimental `window_reliable = false`
   seat, not the default. §15.12 ("the engine is the engine-queue arm") is stale.
2. **Realtime is ρ = 1 with a source pause** (ADR-0090, 2026-12-14). Main's default Realtime is neither toy Realtime
   arm (stored / engine-queue / no-queue), against which "7 of 8", "at least as good as both Realtime arms" and the
   δ band were scored.
   - Its closest toy analog is the never-give-up strict arm (C3/S5 at T = ∞, H = ∞, the Bulk-identity arm), with no
     gate modelled.
   - Rows against that analog exist (§2, marked **NGU**). No registered row compares a finite-T build against a ρ = 1
     sender with the gate.
3. **Entrance limiter** (ADR-0094, merged 1511fc60): per-flow DRR++ queues with CoDel at the TUN intake. No toy
   cell has it. Whether the three-knob intake rule (dequeue expiry, wait limit) and the entrance's CoDel govern the
   same queue is unverified and open for slice (c).
4. **Per-flow order** (ADR-0096 Proposed, branch `per-flow-order`, wire v13): the first slice of this design per the
   owner (2026-12-25). Not in any toy cell either.

Also: ADR-0084's engine change was never built (frozen since 2026-11-22). Main has no `WindowFloor`, no
`passed_undelivered` (v11 went to the session token, v12 to the PSK), and no `rho1_debt_bit`; the pre-ADR-0084
shed (`shed_allowed`, `shed_deadline_us`, `shed_recv_hold`, `net/shed.rs`) is still there but dormant by default
since every preset is ρ = 1.

---

## 1. The laws as last revised

Two layers. Layer A is the last ADOPTED composite (build B″, Revision 5): merged to main as docs and simulation
only, `074330d3` (branch three-knobs-rev5), merge `5c8bb0fd`, 2026-11-27. Layer B is the unadopted candidate tail,
which exists only on `archive/q34-utility` `4776053a`.

### 1A. The adopted composite (B″)

| law | sentence | formula | where |
|---|---|---|---|
| L1 sending bound | Nothing for s is staged once s has outlived T (intake included). | stage payload for s ⇒ a(s) < T, a = now − t_h(s); t_h stamped at intake admission | three-knobs.md §2.1 |
| L2 resend worth | A resend goes only if it can arrive before T. | resend s ⇔ s unresolved ∧ a(s) + ô < T; ô = srtt − RTprop/2 (resend path) | §2.2, ô per §17.1 |
| Protected floor (replaces the verdict) | The sender tells the receiver, on its data, below which seq it will not resend. | protected(s,t) ⇔ max(t, last_send(s) + d(s)) − t_h(s) + ô < T; d(s) = c = max(srtt, 10 ms) if resent, else min(srtt_path(s), P_reach(s)); F = running max of min{s ≥ A_known : unresolved ∧ s ∉ V ∧ protected}; no copy of s once F > s announced (re-checked before each copy); F carried on every data datagram (Q15(a)) | §15.3, §17.1 |
| Ack timeout R | The time after which an unacknowledged send is overdue. | R = srtt + max(4·rttvar, g) + ack_delay_max | §13 (RFC 6298 §2, RFC 9002 §6.2.1) |
| Dequeue rule + wait limit (R5) | Give the oldest unit's slot to a younger one when it can no longer arrive in time, or when the overload has outlasted the δ-priced bet. | with a younger unit waiting: expire head u ⇔ a(u) + R ≥ T ∨ a(u) ≥ w; w = (c⁺/x̄)/max(1, y); y = δ·t_ov/(c⁺ + x̄·ô); c⁺ = max(T − R, 0); x̄ = max(λ̂/μ̂, 1); μ̂ = D̂ (max over last 10 qualifying rounds of source datagrams newly reported per round) | rev4 §13.2, §13.3, §14.3 (R5), §3.2 |
| Net repair clamp | Repair only into capacity the intake is not shedding for. | r_eff = min(r, (spare − σ)⁺), spare = (cwnd − in_flight)/in_flight, σ = n_shed(8·srtt)/n_first(8·srtt) | rev4 §3.3, §14.2 |
| Floor repeat | Repeat the floor only when the receiver may not know it. | send ⇔ ∃ s ∈ [A_known, F_ann): unresolved ∧ loss_ev(s) ∧ rx_ord < carry_ord(s) ∧ now ≥ t_newest_carrier(s) + R; loss_ev ⇔ ord(last send of s) < rx_ord ∨ now ≥ t_newest_send + R | rev4 §10.3, §10.7 |
| Resend eligibility (timer) | A timer may resend a seq only once its last send is overdue. | blocker deadline = max(last_send(b) + max(P, R), last_fire + P); P = clamp(2·srtt, 25 ms, 100 ms); P_reach(b) = max(P, R) | rev4 §11.2 (Q17: own guarded engine change) |
| Brake | The outstanding count falls only on receiver feedback. | pause ⇔ (hi + 1 − A_rx − \|released\|) ≥ B ∨ cwnd_full (ADR-0084 dec. 3, unamended) | §13.1 |
| L6 receiver release | Release a hole at the earlier of its hold and the floor pass. | t_rel(s) = min(t_detect(s) + H, t_F(s) + H_f); late fill of a released s delivered at once, counted | §2.6 |
| L4 span, L5 rate | Unchanged; T reaches the span only through the floor. | A* = clamp(⌈rate·b(δ)·RTT⌉, 1, W); r(β(δ)) unchanged in the engine | §2.4, §2.5 |
| L3 reported share | The share is a report, never a promise. | share_any, share_T (estimate) | §2.3 |
| T by hand-over kind | T belongs to what is handed over, not to the hint. | object: ∞ at every hint; datagram/tunnel packet: ∞ at Bulk/Auto, 0.4 s at Realtime | §13.3 |

**Withdrawn on the way (do not build):** the per-seq verdict timer at t_h + T − ô (D1, §13.1/§15.1); verdicted seqs
out of the outstanding count (L7's −|V| term, Q6 answered no); the R probe for the open tail (D2, §15.1, Q13
withdrawn); the feedback-only verdict (unreachable under the protected floor, kept only as ablation S5v, §17.2); the
last copy with each verdict (Q4 default "no copy"); the cooldown on first resends (§17.1); build B's t_ov² wait
limit (§3.1, superseded by §13.3); R1's ramp min(1, 2/(1 + y)) (replaced by R5).

### 1B. Candidate tail after B″ (none adopted)

| id | sentence | formula | status | commit |
|---|---|---|---|---|
| R6 | The ramp on U's unlinearised log delay. | (rev4 §15.2) | **refuted**: δ-elasticity 1 + c/(x̄ô) unbounded, fails ±2 % gate | three-knobs-dband `ce9d603d` |
| R7′ | Kelly ramp at U's secant odds, onset one round late. | w = (c⁺/x̄)/max(1, y), y = δ·(t_ov − R)⁺·S, S = ln(1 + c⁺/(x̄ô))/c⁺ | candidate; secant odds a designer choice (§15.13.7) | `f188abd1`, corrected `e11379cf` |
| R8 | R7′ at the onset maximising U summed over Gott survival. | w = (c⁺/x̄)/max(1, (1 + 1/κ)·δ·(t_ov − R)⁺·S)^κ, κ = 1 | "best continuous candidate, not a solution" (§15.14.5) | `0207d952`, sim `ca11cb2b` |
| R9 | One wait law across x̂ = 1 (harmonic of Gott age and clearing time). | y = δ·H·S, H = h_e·a·x̂/(a·x̂ + h_e·(1 − x̂)⁺), h_e = (t_e − R)⁺ | "does not stand as the candidate law" (§15.18.1) | `7c1ce85e` |
| MIN-a / SUM-a | The head's own drain bet (band a), horizon min(h_e, t_c) or summed over Gott. | H_min = h_e·a·x̂/max(a·x̂, h_e·(1 − x̂)⁺); shed ⇔ gain − δ·ln(T/(a + ô)) ≥ 1 | "No form is proposed as the law" (§15.18.4); law rounds stopped by rule (b) (§15.19.5) | `db99efdf`, `15c073f9`, `4776053a` |
| U_N (score, not law) | Score every handed unit; a unit not delivered by T is charged delay T. | U_N = ln(n_T/N) − δ·(1/N)·Σ ln min(d_i, T) | "U_N does not become the paper's objective; §7.4 stays" (coordinator with Fable, §15.17) | `aba37f12` |

Last revision overall: `archive/q34-utility` `4776053a` (§15.19.5). Its conclusion: stop wait-law rounds; the
remaining drain loss is the rate estimator's evidence lag (D̂'s 10 rounds), node `model-fix-drain-evidence-lag`.

---

## 2. Stages: what held, what failed, and where it ran

**Engine or VM: NONE of it ever ran in the engine or on a VM.** Evidence:
- `git grep` for `lifetime_s|hold_s|intake_expired` finds nothing in `raptorpath/src`, `raptorpath-core` or `raptorpath-math` on main, on q34-utility or on viz-three-knobs.
- Proof plan §7.2: "No row anywhere exercises a finite T (§13.3)". The off-Bulk guard rows (Stage A, Stage R, R-call, R-CL and R-OV) were never built.
- Node `model-three-knobs-proof-rest`: "Green also needs an engine build and a scored real-network test".

Everything was run in the offline Python toy (`tools/toy/toy2.py`; Docker `toyneg:py311` from 3e on) or in the
fluid predictor. The L0 wasm model also has it: `raptorpath-wasm/src/knobs.rs` and
`raptorpath-visualizer/knobs-visualizer.html` are on main as a PROPOSAL page since `40f481a1`, checked against the
toy's vectors, with no engine behaviour.

The baseline arm is noted per row. Rows marked **Rt-stored** or **Rt-eq** used "today's Realtime" at ρ < 1, which is
not main's Realtime any more (§0).

| stage (commit) | held | failed / invalid | baseline |
|---|---|---|---|
| 3 (`39efa6a3`) | T = ∞ float-identical to ρ = 1 (144/144); outage shares as predicted (40 % mid-stream at T = 0.4) | positive control failed, so continuity is not shown; crossover shift; overload cell invalid; new defect D1 (the verdict timer fires on data in flight) | C1 today's receiver |
| 3b (`d0ce4f9d`) | D1 fixed (0 verdicts on delivered data in 1 326 runs); OV 0.815 at H = 0; crossover follows the path | never-give-up link baselines invalid (resend storm artefact); strict-order overload 0.087; new defect D2 (the R probe is serial, so T = ∞ never finishes) | invalid |
| 3c (`02eda90b`) | T = ∞ equals full delivery (288/288), all runs finish; strict overload fixed (0.801 against 0.087) | floor commitment broken (143 copies below the floor); feedback verdict never fired; smoothness control failed; the CL +65-point gain is run geometry | C3 |
| 3d (`e17b4c64`, re-baselined `c155f7f7`) | one path established in sim: commitment held in 5 628 runs; CL-long recovery 0.4 s ≈ 0 against 6.7–7.8 s; floor law fixes strict order under overload (82.8 % against 6.8 %) | **two paths open** (P2: T = 75 ms strict gives 2 % on time with the measured H_f, or 91.5 % with 6.5 % late fills); cold-start RTT seed (105 late fills); S5v liveness gap; RTT sampling bug (fixed in the re-baseline) | ADR-0084 sender + R0e |
| viz §19 (`82416cf7`) | lifetime sweep shows no step (the step is the simulator's own) | R in effect a constant (rttvar → 0, g binds 77–97 %); ô undershoots a persistent queue; gauges `span_cut_by_V` and `rel_by_floor` never moved; repair untested at the call point | — |
| proof-s1 (`f42d4b4e`) | deciding row passed, repair off: on time 71 % against 68.6 %, recovery 4.4 against 4.8 s | gain not isolated (recorded as a misprediction) | ADR-0084 at its one share |
| 3e (`fd77697a`) | CL-long UNDETERMINED (better at ρ 0.95/0.98, equivalent at best); RT passes (vacuously) | OV FAILS against today's Realtime (delay p50 0.39 s, intake standing queue) | Rt-stored, ADR-0084 |
| Rev 4 sizing (§9) | engine-queue arm reads 16 % on time vs 80 % new | K-OV floor repeats take 25 % of the link (fixed by §10, §11) | Rt-eq |
| confirm3e (`eee0d664`, §12) | 7 of 8 cases equivalent or better | video overload (δ 0.005) −2.35 points on time (refund premise refuted) | Rt-stored, Rt-eq, ADR-0084 |
| B′ confirm13 (`cf22cb43`) | video overload equivalent; long overload dominates; K-OV 0.719 | mid-price cell δ 0.1: 26 ms slower (law finding, mostly prediction error, §13.9); OV-long-q item 2 refuted | Rt-stored |
| recount (`46d76096`) | 7 of 8 holds against the no-queue arm alone | mid-price cells read worse; the 7-of-8 cell mapping was inferred | no-queue (≈ gated engine) |
| **B″ Rev 5 (`15da19c6`, `074330d3`)** | at least as good as both Realtime arms in all 8 cells and both mid-price cells | worse on delay for 0.005 < δ < 0.078 (OV-long-c at 0.05: −0.053 s, as predicted); CL recovery 12.73 against 11.84 s at T = 1.3 | Rt-stored, Rt-eq |
| R6 (`ce9d603d`) | closes OV-long-c on one row | fails the ±2 % gate (1.7× to 5.5× elasticity); false overload sheds the backlog | no-queue |
| R7′/R8 fluid (`f188abd1`, `e118afe9`) | R7′ closes 3 of 4 blockers | band still open below δ ≈ 0.044 (R7′) or 0.022 (R8); no law in the family ties below δ ≈ 0.0155 | no-queue |
| r8sim (`ca11cb2b`) | every scored prediction held (R8 dominates at 0.05, ties at 0.022) | R8 and R7′ lose share in overloads ending at 6–10 s; no build at least as good everywhere | no-queue |
| neg (`b2a2625f`, `14d945e4`) | below the edge every prediction held; every build dominates the engine-queue arm (9/9) | worse than the gated engine below 0.022; false reading at δ 50 sheds the stale backlog; B″ seed 3 out of bound | no-queue, Rt-eq |
| q34 U_N (`0e746db5`, `9b3e655f`, `f335d0a4`) | | every build LOSES the δ 50 / δ 20 drain at T = 2 and T = 0.4 under U_N (receivers matched); wins under §7.4 p95 with losses at T (sign set by the old arm's 7.5 % loss crossing 5 %) | no-queue |
| SWEEP / R9 / STEP4 (`7c1ce85e`–`b083f018`) | R9 identity in 66 of 74 configurations | R9 never sheds below δ ≈ 0.5; costs 0.9 s of recovery at T = 0.4; review: does not stand | no-queue |
| V derived horizons (`15c073f9`) | MIN-a and SUM-a remove 86–92 % of the T = 2 drain loss at δ 2–20 | nothing helps at T = 0.4; none ties the old design | no-queue, RH0 |
| O oracle (`4776053a`) | LAG0 (true rate from the outage's end) recovers all the headroom, so rule (b): stop law rounds | the one-cut bound premise failed; the bound above LAG0 is unmeasured | no-queue, RH0 |

**The trade against main's closest analog (NGU = never give up, strict order; toy, one path, no gate):**
- **3d/re-baseline CL-long** (capacity-limited, 1.5 s outage):
  - T = 0.4 recovers to on time within the 0.1 s resolution, against 6.7–7.8 s for NGU;
  - delivered at all is 94.1 % against 100 %;
  - within 0.4 s it is 94.1 % against 55.4 %.
- **Rev 5 §14.7, sustained overload:** share −0.19 against Bulk/ADR-0084 for on time +0.80. NGU's on time is 0 by
  construction under a fixed-rate source above capacity.
- **3d P2, two paths at T = 0.4:** matches NGU except about 105 late fills in the first 0.1 s (the cold-start seed).

This is the trade now facing the owner. Note that it is set mostly by T itself, not by the wait law.

---

## 3. Open defects and what is untested

**Open defects:**
**Which named point each defect touches.** No named point has a finite T with δ in 0.005–0.078, so the δ band lies
off every preset. It bites only an application that states its own T at such a δ.

The one finite-T named point (Realtime datagram, T = 0.4, δ = 50) is hit by four defects:
- the stale-backlog drain (and there U_N and §7.4 disagree in sign);
- R5's onset of 8.3 ms, inside one round R ≈ 104 ms (Q34's false-alarm exposure; R7′ would move it to 109 ms);
- the cold-start seed;
- the two-path floor questions.

The 75 ms P2 case is a stress cell, not a named point.

- **δ band** (`model-defect-three-knobs-delta-band`, state next). B″ is slower than the no-queue sender (gated, ρ < 1;
  not main's default, §0) for 0.005 < δ < 0.078. Two things narrow it but do not close it:
  - R7′ moves the band to < 0.044, R8 to < 0.022;
  - §15.14.3 proves no slope-κ law with a U-and-Gott onset ties below δ ≈ 0.0155, because the edge scales with the
    cell length.

  Closing it needs one of two owner moves:
  - accept the band;
  - declare a different forecast or valuation (Q24 proper).

  The band comes from the priced band's onset and ramp, which rest on choices (§5): the flow reading Q24 and the
  Kelly ramp Q33.
- **Stale backlog at high δ** (`model-defect-stale-backlog-high-delta`, parked). In the outage drain the builds keep
  a backlog up to T old, because x̂ < 1 and the wait law never starts. Under U_N they lose at δ 20 and 50, at both T.
  No law was adopted (`model-fix-drain-backlog`). The cause is placed in the estimator's 10-round evidence lag
  (`model-fix-drain-evidence-lag`, parked, toy only).
- **Two paths: the floor and the hold.** These problems are open:
  - **P2, measured.** At T = 75 ms strict order trades on-time delivery against late fills (2 % against 91.5 % with
    6.5 % late).
  - **Header-carried floor on two paths.** It rides one path's datagram; the floor repeat law was "not predicted"
    for two paths (rev4 §10.3).
  - **H_f is undecided.** floor-hold W = 10 s was rejected by the owner; tail-and-hold E0 is unconfirmed, and E0
    releases about half the skips early on a reordering path.

  Stage 3f (proof plan §5) was never run.
- **Cold-start seed.** The kInitialRtt of 333 ms causes 105 late fills at T = 0.4 s on P2. The fix (OQ8) is
  registered, not run.
- **R is in effect a constant** (§19: the g floor binds in 77–97 % of ticks). Ledger verdict owed.
- **ô undershoots a persistent queue** (§19; Q18 is an assumption).
- **Sweep cap.** clamp(2·srtt, 25, 100 ms) bound 100 % in stage 3 and binds in K-L10b and K-OV. It is a defect
  finding with a ledger verdict owed (Q13 was withdrawn; Q17 is open as its own guarded change).
- **Q34 edge.** A false x̂ > 1 lasting past the onset sheds a headroom backlog. It is bounded only by μ̂'s margin and
  by short episodes.
- **Gauges never moved:** `span_cut_by_V` and `rel_by_floor` at the six named points (§19).
- **Gate window W_gate = 1.5·BDP (Q31)** is undecided. Build B dropped the gate, and main's hand-off gate is a
  different law (ADR-0086).
- **New mismatch found in this recovery.** The `per-flow-order` paper §3.8 (pinned at `99a1d3c3`; the branch is
  unpushed and still moving) gives the H form
  `t_rel(p) = max(t_avail(p), min(t_rel(f_p, k_p − 1), t_avail(p) + H))` and says it "replaces F's role". L6 keeps the
  floor term `t_F + H_f`. Without that term, at finite T and H = ∞ a given-up predecessor never releases, so the flow
  stalls. The two must be reconciled before slice (b) or (c): the per-flow form needs F's pass in the min.

**Untested (no row anywhere):**
- the engine and the VM (any of it);
- two paths (3f);
- the robustness biases and smoothness (§6);
- the finite-T Realtime tunnel datagram stream (R-call, R-CL, R-OV);
- the TCP-in-tunnel inner reaction to finite T or finite H (`meas-disorder-price` harness ready, never run);
- the engine source of σ (intake sheds), D̂ (the BtlBw anchor has no app-limited flag, Q26) and rx_ord (Q14);
- interaction with the entrance limiter's CoDel and with ρ = 1 Realtime's source pause;
- per-flow H.

---

## 4. Wire fields

| need | form | status on main | relation to the per-flow stamp (f u16, k u64; v13) |
|---|---|---|---|
| T | none: sender only | — | none |
| H | none: receiver only | — | H applies per flow, so the receiver needs each packet's flow and its predecessor: exactly (f, k). That is what makes per-flow order the first slice. k reveals a gap within a flow (t_detect for the flow) |
| protected floor F (finite T only) | header field on every data datagram (Q15(a), "8 bytes or a smaller delta from the batch's own seq"), or a standalone `WindowFloor` ≤ 1 per 2 ms (Q15(b)) | **absent**: ADR-0084's v11 `WindowFloor` was never built (v11 went to the session token, v12 to the PSK) | F is tunnel-wide, per seq, and needs its own version bump after v13. Whether it costs MTU is unverified (a per-datagram field is not the per-packet framing). **Open coupling:** `docs/results/order-hold.md` §3 says the receiver cannot attribute a missing seq to a flow, so a seq floor passing holes may re-couple flows at finite T. How F's pass maps onto per-flow release must be derived |
| rx_ord: the largest send ordinal received, echoed in the report (Q14) | the floor repeat's knowledge test; RACK-style evidence | **unverified**: `WindowAck.echo_send_timestamp_us` and `SymbolBatch.path_seq`/`batch_seq` are candidate sources; rev4 §10.3 says QUIC acks carry it, and whether raptorpath's report does is open | independent |
| share_any at the receiver | the sender's count of handed-over units ("one counter") | absent; report only, could stay sender-side | none |
| share_T estimate | none (send stamp + min offset) | — | none |

Placement recommendation: put the floor and rx_ord in slice (c). They are inert at T = ∞, but a header field changes
bytes, so it cannot sit in an identity slice.

---

## 5. Constants and clamps under the 12-23 owner rule

Kinds:
- **P:** provenance (measured / cited derivation / declared dial / resource bound);
- **D:** recorded engine debt carried as-is;
- **X:** no provenance under the rule (choice, borrowed, library default, back-solved).

Audited per use.

Reading applied: FORMULA-FIRST counts "cited (with the reference)" as provenance, but the 12-23 rule excludes "a
value inherited from a library or a default nobody derived". So a cited number that is a protocol's tuning default
(RFC 6298's K = 4, kInitialRtt, BBR's 10 rounds) is marked X. A cited model (Gott's prior) is marked cited, because
its use as the forecast is itself the Q24 choice. The owner should confirm this reading.

| item | used in | kind | note |
|---|---|---|---|
| 4 in R (RFC 6298 K) | R as an ack timeout | X (cited value, never derived; a library default) | also idle: g binds 77–97 % (§19) |
| R, re-used as the dequeue margin (one-way bound) | §13.2 | X (borrowed by units) | argued as "one-way ≤ RTT ≤ R" (a bound, so arguably P) |
| R, re-used as R7′'s "one round" | §15.13.3 | X (owner choice named in the doc) | |
| R, re-used as the floor repeat's overdue test and the eligibility max(P, R) | §10.7, §11.2 | P (its own meaning: overdue) | |
| g = 1 ms (kGranularity) / toy tick | R | P (resource bound) | |
| ack_delay_max = GAP_ACK_MIN_INTERVAL 2 ms | R | D | engine constant, no derivation found |
| kInitialRtt 333 ms seed | R, ô before the first sample | X (RFC default) | causes the cold-start defect |
| ô = srtt − RTprop/2 | L2, protected | declared assumption (Q18) | measured wrong under a persistent queue (§19) |
| RTprop window 10 s | ô | D (paper §6.1) | |
| W_COST_RATIO = 1 (median bar) | L2's original derivation | X (borrowed from `late.rs`) | the bar is now just ô |
| P = clamp(2·srtt, 25 ms, 100 ms) | blocker/tail sweep, floor repeat clock, P_reach in protected() | D with a 100 % bind finding | the brief's example; no provenance for 2, 25 or 100 |
| cooldown c = max(srtt, 10 ms) | protected d(s) | D (`NACK_RETX_COOLDOWN_FLOOR_US`) | |
| resend budget 10 per 5 ms × multiplier | modelled for fairness | D | |
| hole refresh clamp(2·srtt_rx, 25, 100 ms) | modelled | D | |
| D̂ window: 10 rounds | μ̂, x̂, t_ov, t_e | X (Cardwell 2016, a library default) | it is the evidence lag the oracle round blamed (§15.19.5) |
| λ̂ and σ windows 8·srtt | wait law, net clamp | X (borrowed from `rate_hat`) | |
| Gott's prior | onset/ramp | cited (Gott 1993), as a forecast choice | |
| flow reading of U (Q24) | s_b, t₁ | X (labelled a choice) | |
| Kelly ramp 1/max(1, y) (Q33) | w | X (labelled a choice) | |
| secant odds S (R7′) | y | X (designer choice, §15.13.7) | |
| κ = 1 (R8) | onset | X (designer choice) | |
| harmonic horizon (R9) | H | X | rejected |
| c⁺ = max(T − R, 0), x̄ = max(x, 1), max(1, y), (t_ov − R)⁺ | wait law | structural (no value); gauged as `den_bind`, `ov_frac`, `onset_bind`, `age_bind` | the 0 and 1 are not free numbers |
| φ = 2⁻⁵³ in S | R7′ | P (shown not to reach the output) | |
| B = clamp((1 + q(δ))·Σbw·RTprop, floor, N·knee), knee 2048 | brake / memory at T = ∞ | D, PINNED (F01) | carried as a defect |
| q(δ) = (b + 1)/30 and b ∈ [½, 2] | span, B | D | |
| W_gate = 1.5·BDP | gate (Q31) | X (RWM_INFL_BDP, "no derivation in the paper") | |
| cwnd_sim = B | toy clamp model | X (modelling choice) | |
| T = 0.4 s (Realtime, datagram) | named point | cited (ITU-T G.114, summary page only, "not checked") | a value only the owner can declare |
| H = 0 (Realtime), H = ∞ (Bulk/Auto) | named points | declared defaults, never confirmed | owner |
| T = 2 s video | example | the owner's example, not a hint | |
| τ = 0.4 s readout bar | scoring | X (OQ5 default, never signed) | |
| θ = L0 − max(0.02, 3·sd0); windows 0.5 s / 0.1 s | recovery readout | X | |
| T_bar = max(1/units, 0.05·(1 − share_ref)); 5 % / 0.1 s for times | pass rule | X | |
| stop rule (b) "at least half" | §15.19.3 | X | |
| U_N's aggregation | score | X (a choice; review) | |
| §7.4's p95 | paper score | D | fails P3, P5 and P6 (§15.16.11) |
| ±2 % nudges | tests | P (CLAUDE.md gate, owner-declared) | |

**Verdict.** No part of the wait law is clean under the rule as applied.
- The free band (shed above c/x̄, rev4 §13.1) is derived from the fluid bill, but its inputs carry X items: c⁺ uses
  R as a margin, and x̄ uses the 10-round D̂.
- The priced band adds X choices on top: the onset (Q24 flow or summed reading), the ramp (Kelly, Q33), the odds
  (secant) and the round (R).
- The free band reads no δ, so the pre-onset rows already show it. The R8 fluid table at δ = 0.005 (p50 −0.162 s
  against the no-queue arm at T = 0.4) is in effect the free band's reading, and it would hold at every δ. This is an
  inference from the fluid table, not a run.

**No form closes without the owner declaring the Q24 forecast or valuation** (and confirming the cited-default
reading above). The sweep cap, the 10-round D̂ window and the R constant are debts the whole design leans on,
L2 and the protected floor included.

---

## 6. T and H at the named points

| point | T | H | declared by |
|---|---|---|---|
| Bulk | ∞ | ∞ | derivation default (§4, "bit-identical"); owner never confirmed |
| Auto | ∞ | ∞ | the same |
| Realtime, object (perf, native API) | ∞ | — | derivation §13.3 (Q10 default "to be confirmed by the owner") |
| Realtime, datagram / tunnel packet | **0.4 s** | **0** | derivation §4, §13.3 (G.114; Q5 default H = 0); owner never confirmed |
| Object API (`window_out_of_order` today) | ∞ | 0 | derivation §4 |
| buffered video (not a hint) | 2 s | 0 | the owner's example |

The owner's only statements are the proposal itself (2026-11-23), "i think this is actually good", 12-25's "order
only within a stream, per the order knob", and "work it out and get it in if it is really better". The owner said
"i wont sign off anything" (2026-11-25): OQ1–OQ10 ran on their defaults. **No named-point value is owner-declared.**

The tunnel at Bulk/Auto with finite H (≈ 1 s, owner-accepted in principle for after long outages, `rho-step-sites`
§8) waits on `meas-disorder-price`.

---

## 7. What changes if it ships

- **ADRs.** A new ADR "three application knobs" (proof plan §7.2):
  - it supersedes ADR-0084 decisions 3 (only if L7 returned; Rev 1 kept dec. 3 unamended), 5 and 6, Am. 1 item 1,
    Am. 2 decision 1 (the last copy) and Am. 3's exception and fallback;
  - it amends ADR-0084 decision 1 (the floor means "below this the sender will not resend", Q15);
  - it amends ADR-0064 (ρ leaves the triangle as a dial and returns as the reported share);
  - it supersedes ADR-0090 in part (ρ as "an independent dial");
  - it interacts with ADR-0096 (per-flow H) and ADR-0094 (the entrance intake).
- **ADR-0090 reversal: yes, at the Realtime tunnel point.** ADR-0090's consequence reads "On a long outage Realtime
  delays data … instead of dropping it". The owner accepted that trade for 0.1. A finite Realtime T for datagrams
  drops after T, which reverses it there. That needs an owner decision recorded in the new ADR.
  - At T = ∞ (objects, Bulk, Auto) nothing reverses.
  - Note: ADR-0090 still names ρ = 1 at every preset, and the three-knob design deletes ρ as an input, so the
    ADR-0090 text is superseded in form at every point.
- **CLAUDE.md** (owner's text):
  - "ρ is the retention contract — an INDEPENDENT dial of the triangle … must compose with δ everywhere";
  - "the (δ, ρ, r) triangle";
  - the hints "NAMED POINTS on the dials";
  - the enforcement list (ρ gates).

  All need rewording to (T, δ, H). The deny rules would extend to T and H: no comparison of `lifetime_s` or
  `hold_s` with a literal, and no `is_infinite` or `is_finite`.
- **`rho_deny_list.rs`.** It parses ADR-0084's `rho1-debt-exception` block and asserts `!rows.is_empty()` and
  `rows.len() <= EXCEPTION_ROWS_MAX`. The L6 build deletes every row (C9–C11 go). The test therefore fails on an
  empty block, and must be rewritten in the same commit (the exception list goes to zero and the ρ scan stays). If
  ρ is deleted entirely, the test becomes a T and H deny test.
- **`hint_deny_list.rs`.** The (hint, kind) → T map and the hint → H defaults are new `preset` rows.
  `ALLOWED_COUNT_MAX` = 14 is "lower with the table, never raise (growing … needs an owner decision recorded in an
  ADR)". So the new ADR must authorise raising it, unless the ρ preset rows the design deletes free room. ADR-0090
  already retired those, so none are free. The `hint_deny_list` DELTA list does not change (δ keeps its jobs).
- **Other gates.** Visualizer gates (`test_visualizer*.mjs`, `knob_deny.rs` already on main for the proposal page);
  `raptorpath-core` ±2 % and N = 1/2 tests for each new core fn (resend_admissible, intake_expired, protected, w);
  binid (the release binary changes in (b) and (c)).

---

## 8. "Really better": what was registered

- **The proof plan's pass rule** (§1.3, `three-knobs-proof-plan.md`):
  - nowhere "shown worse" on `share_by_τ` or recovery time at matched delivered share (F1 curves);
  - "shown better" somewhere;
  - all gates hold;
  - T = ∞ identity.

  It was never signed: the owner said "i wont sign off anything", so it ran on its defaults.
- **Later toy verdicts** read dominance: delivered and on time not worse beyond the bar, and delay p50 not worse
  (rev4 §3.1, §12.3).
- **§15.16 introduced U_N.** It charges a unit not delivered by T as delay T, a delivered-share clause through
  ln(n_T/N) and min(d, T).
  - It was explicitly NOT adopted as the objective (§15.17).
  - The paper's §7.4 score (ln g − δ·ln p95) reads the opposite sign in the same drain.
- **The current VM scoring** (evidence\brief-common.md): U = ln(goodput) − δ·ln(delay) at the preset δ, with a goodput
  rail at 0.95×.
  - It has no delivered-share or lost-unit clause.
  - Loss enters only through measured goodput, which for TCP-in-tunnel includes the inner retransmits a finite T
    would cause.
  - The rail constants (0.95, and d_max's 1.25 and 0.95) were not audited here (`docs/results/delay-rail.md` was not
    read).
- **So "really better" is not registered.** No form closes without the owner declaring X, where **X = how a unit not
  delivered by its lifetime T is scored** (U_N's charge at T, §7.4's p95 with losses at T, or goodput only). Choosing
  it after reading violates the fairness rule.
- **No-rate queue and fast-link speed: the three knobs touch neither at Bulk or Auto.**
  - T = H = ∞ is the identity there, and no law raises throughput.
  - The no-rate queue's largest seat is the wire, the bottleneck queue owned by the CC window (`docs/results/seatmap.md`).
    rev4 §15.18.1 item 5 says the link queue "is a part that no wait law reaches".
  - At a finite Realtime T the wait law bounds only the sender's own intake queue.
  - The with-rate ping rise (`place-defect-tunnel-wide-order`) is removed by ADR-0096's per-flow order at H = ∞
    already, not by finite H or by T. Finite H changes only how long a flow waits on its own lost packet.

---

## 9. Slice plan (Fable's three slices), with owner values flagged

Prerequisite for all slices: paper section + ADR first (FORMULA-FIRST, proof plan §7.2 steps 2–3), on top of
`per-flow-order`.

### (a) Machinery at T = ∞, H = ∞, identical to main

- **Code.**
  - config: `lifetime_s` and `hold_s`, "inf" accepted, domain errors as in the `RWM_DELTA` precedent. Both default
    to ∞ at EVERY hint and read no hint in this slice. Any hint-keyed default adds `preset` rows and trips
    `hint_deny_list` (ALLOWED_COUNT_MAX 14) inside the identity slice;
  - intake hand-over stamp t_h carried in the store entry, unused (`emit_source.rs`, entrance or framing);
  - `raptorpath-core` pure fns: `resend_admissible(a, ô, T)`, `intake_expired(a, T)`, `protected(...)`, the wait cap
    w(...) and `release_at(...)` per L6;
  - plumbing to the call sites, with every result inert by IEEE arithmetic (T = ∞ gives `a + ô < ∞` true and
    w = ∞);
  - deny tests extended to T and H.
- **Not in (a):** any header field. The floor and rx_ord change bytes.
- **Tests:**
  - core ±2 % at T = 0.4, an absolute test at N = 1 and N = 2, and the T = ∞ identity;
  - T = 1e6 trace-identical to T = ∞;
  - `sim_lost_tail` and `sim_shed_reach` decision traces byte-identical;
  - decision pins;
  - binid: an identical `.text`/`.rodata` is impossible if code is added, so the commit carries a
    `binid: expected-change` line, and "identical" means the sim_cross_os decision traces, the decision pins, the
    host ns bench and a §41c guard (g41c);
  - config domain tests.
- **Open in (a):** what happens to the `window_reliable = false` (ρ < 1) seat. It is still on main as an
  experimental dial with the old shed. The design deletes ρ as an input, so (a) must say whether the seat stays
  beside T (then T and ρ coexist) or leaves.
- **VM rows:** a §41c identity guard, Bulk + Auto + Realtime at c2/c8 (Realtime is ρ = 1 now, so it is also
  T = ∞). It must read SAME. CLAUDE.md "no engine merge on a Bulk-only guard" is satisfied by off-Bulk identity
  rows with execution witnesses that the new fns ran and returned inert.
- **Owner value:** none.

### (b) H finite (receiver only)

- **Code.**
  - L6 at the receiver per flow on the v13 stamp: `net/flow_order.rs` (branch), `net/reorder.rs`, `receiver.rs`,
    `delivery.rs`;
  - reconcile §3.8 with L6: keep the floor/frontier term in the min (§3);
  - gauges `rel_by_hold`, `rel_by_floor`, ooo per delivered, late fills.
  - With T = ∞ no floor exists, so t_rel = min(per-flow predecessor, t_detect + H) and the frontier.
- **Tests:**
  - H = ∞ identical to the per-flow-order slice;
  - H = 0 = any order within the flow;
  - continuity of t_rel in H;
  - N = 2 with skew (a slow-path packet passed at H);
  - the deny test on `hold_s`.
- **VM rows:**
  - ping beside a forwarded download, with and without a rate, H ∈ {0, small, ∞}, N = 1 and 2;
  - inner TCP goodput and retransmits (the forwarded-sender rig), which is the `meas-disorder-price` question.
- **Owner value:** H at Realtime and at Bulk/Auto. The derivation defaults (Realtime 0, Bulk/Auto ∞) were never
  confirmed. A finite tunnel H needs the TCP-in-tunnel result first.

### (c) T finite (sender + wire)

Under the one-change-per-VM-session rule, (c) is several sessions, in this order: (c1) the wire floor and rx_ord,
inert at T = ∞; (c2) L1, L2 and the protected floor; (c3) the intake dequeue rule and the wait law; (c4) the net
repair clamp. The Realtime preset flip to T = 0.4 s is its own session, never stacked with a law change. The code
below is the union.

- **Code.**
  - the wire floor (protected F per datagram, Q15(a)) and rx_ord in the report (Q14): a protocol bump after v13 and
    an MTU cut;
  - L1 at the intake;
  - L2 at every resend site (`serve_gaps`, the tail sweep, the request arm);
  - the protected floor with the re-check before each copy;
  - the dequeue rule and the wait law;
  - the net repair clamp with an engine source for σ;
  - the floor repeat (§10.7);
  - deletion of `shed_allowed`, `shed_deadline_us`, the budget refresh, `shed_recv_hold` and `recv_shed_on`;
  - the `rho_deny_list` rewrite;
  - gauges: `intake_expired`, `l2_fail`, `ô ≥ T`, `onset_bind`, `net_bind`, `floor_bind`, `skip_below_floor`,
    `late_floor`.
- **Separate guarded changes** (not bundled, one change per VM session): eligibility max(P, R) (Q17, which moves
  Bulk resend timing); the sweep cap's ledger verdict.
- **Tests:**
  - L1 absolute (no payload staged at a ≥ T);
  - the commitment absolute (no copy below an announced F);
  - T = ∞ identity again;
  - the floor-repeat red tests (equal-stamp burst);
  - the S5v-gap liveness test;
  - the cold-start test;
  - N = 2 floor tests (open design: the header floor on two paths).
- **VM rows** (proof plan §7.2, none exist):
  - R-call: a Realtime tunnel datagram stream at T = 0.4 through a 1.5 s outage;
  - R-CL: the same on a capacity-limited link;
  - R-OV: above capacity;
  - each against main's ρ = 1 Realtime;
  - off-Bulk witnesses that the floor passed something, the dequeue rule fired and the wait limit acted;
  - Bulk/Auto identity rows.
- **Owner values:**
  - **(i)** T at Realtime for tunnel packets (0.4 s is G.114's planning limit; this reverses ADR-0090 at that
    point);
  - **(ii)** the Q24 forecast/valuation. No wait-law form closes without it (§5);
  - **(iii)** X, the score for a unit not delivered by T, registered before any (c) row;
  - **(iv)** whether requirement 2 (identity at headroom) stands. It is the design's own choice with no ADR, and the
    drain loss at high δ comes from it.
- Q31 (the gate window) is replaced by main's hand-off gate. Verify that the gate and the wait law compose before
  registering.

### Before any VM time

A sim-truth screen (L0 or `sim_*`) of each slice's identity and gauges. No more toy law rounds (the owner's plan).
