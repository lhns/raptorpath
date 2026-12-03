# Group K (congestion, placement, substrate): K01–K12

Base read: main `5100bc6e`. Branch trees are named with their sha wherever a claim rests on one.
Docs and light Python only: no cargo, no VM, no repo write.
Scratch: `ledger-plan\K-work\` (`k_check.py`, `k_win.py`, `k_wire.py`, `k_rev.py`, each with its `.out`, and `k_pl.out`; `apply_review*.py` and `pre-review\` hold the revision and the text before it; `fetch\` = the
fetched BBR sources; `part1–3.md` = this file's pieces). Stored data read: the 48 c2/c8 sender logs of `docs/l1-raw/bbr48b/c2c8-diag-qcc.tgz`
(12 rows per cell and arm; BASE = quinn BBR on main, CAND = `bbr_rs` at `bbr48cand` `e5d7ffbd`, the
**round-1** code: 200 ms ProbeRtt, no one-round law, no app-limited fix). Ticks at t ≥ 12 s.
**Every number from those logs is post hoc.** Items marked **new** are unreviewed.
**No test was run.** Every "main reads …" beside a red test is from reading the code.

## After review (2026-12-01)

An independent review re-ran the numbers (`scratchpad\K-review\`, `rv1.py`–`rv8.py`, `eta\eta_s4.py`). Its points
are folded in below as dated notes; changed claims are struck through and kept. `K-work\k_rev.py` and
`k_pl.out` re-check the review's points 2, 4, 6, 7 and 8 on the same 48 rows: they hold, except the latch
delay (noted in K01). Point 1's `[ETA]` numbers are the review's; they are not re-run here (the `[ETA]` lines
are in `diag-ld-full.tgz`, confirmed).

What changed, in one screen:

| point | rows | change |
|---|---|---|
| the honest-count spare is two clamps (10 000/2 048 − 1 = 3.883), and only after the cwnd latches | chain, K04, K05 | "never binds" is withdrawn. Before the latch the honest-count spare is below 1 on 78 % (BASE) and 45 % (CAND) of ticks. The conclusion about the ratio form stands |
| the cwnd pin is absorbing | K01 | every c2 row latches at 10 000 once; share 1.000 from t = 30 s. The "c8 ratchet" is not shown |
| red tests | K01, K04, K05, K06, K07, K10, K11 | only K12's is a clean red-first test. The others are relabelled: a finding, a pin, or a spec for the build |
| the loss input | K05, K07 | ε̂ never reaches 1.0, so the dead-leg branch is unreachable; c2's loss is 0.0253, not 0.013; the engine's `pl=` reads 0 on 87 % of c2 ticks |
| the temperature | K06 | σ̂_e/ref is 0.008–0.020 at c2 under a full store. The spread comes from ref (32 ms against 207 ms), not from σ̂_e |
| the diversity formula | K07 | p_BB is a next-packet probability; the excess decays as 0.487^k with the lag. The formula as proposed over-prices |
| medians read as bounds | K09, K10, K11 | "within 1 %" is a median; A is a residual; 92 % is one tick |
| the floor against the cap | K03 | the retraction of the ledger's sentence is withdrawn |

## 0. Result in short

| row | status | next action | how it is verified |
|---|---|---|---|
| K01 | PLAN (delete by reader; nothing to derive for the kept law) | a pick between two replacement plans (W3's Ŵ, the gate's B and β); ledger gets `PINNED(c2)` | ~~red: `queue_floor_has_no_dc_gain` (a 30 s standing queue is not detected); bind gauge on MAX_CWND (0.78–0.81 at c2 today)~~ **After review (2026-12-01):** a finding, not a red test (any windowed floor fails that step); the pin is absorbing (1.000 from t = 30 s); `scw=` prints the per-leg cwnd on main |
| K02 | follows K01 (no law of its own) | none | its bounding test exists |
| K03 | PLAN (arm disposition, owner) | one ADR-0073 question for the Copa arms; the plain feed is ADR-0084 C7 (frozen) | ~~`floor ≤ cap` absolute test~~; deny test on the arms if deleted. **After review (2026-12-01):** the floor can exceed the cap between updates; the ledger was right |
| K04 | PLAN (the §6.8 predicate is on paper as proposed; two of its parts are argued; the build is the gate tree) | plan 69's stages P and A read it; then the G2 merge | ~~red on main: a refused first send must read spare = 0 (main reads 252–280)~~; `spare_bind` ≤ 0.05 at 70 % load. **After review (2026-12-01):** the tests are pins on the gate tree, not red tests on main |
| K05 | paper A.4: DERIVED (`paper-p2` §3.1). Load term and dead-leg clamp: PLAN | land A.4; red test on the clamp's step; the load term waits on E15, K11 and K01 | ~~red: the price must be monotone in ε̂ (today ε̂ = 1 is cheaper than ε̂ = 0.95)~~; per-tick `B/x` over echo − wire with a median in 0.75–1.25 on legs that hold a standing queue. **After review (2026-12-01):** the ε̂ = 1 branch is unreachable (a finding: dead code, unbounded burden); the load-term test is a spec for the build |
| K06 | PLAN | paper sentence first; the witness fix; then a c8 battery on honest inputs | ~~red: T must move with σ̂_e; anchors T = 0.0374 / 0.0554 at σ̂_e/ref = 0.048 / 0.071~~ **After review (2026-12-01):** that test only pins T to its own formula. The open item is which ref: σ̂_e/ref spreads 5× across row sets and 7× across c8's legs |
| K07 | PLAN (a one-line formula proposed here, **new**, unreviewed) | review the sentence; the arm reads ŵ; then an off-Bulk N = 2 battery | ~~anchors V = 0 (memoryless), 0.475 (c2 burst)~~; witness `cod > 0`. **After review (2026-12-01):** the formula needs a lag term first; the V = 0 test is green on the existing arm |
| K08 | PLAN: dissolves into the gate's admitted set | delete with the G2 merge or with the generation seat's disposition | deny test on the env read; admitted set = spare paths |
| K09 | collapse: DERIVED (paper §8.4 map). Bloat at c2/c8: PLAN (an identity plus an 8× over-read not yet split) | a gauge of quinn's b̂ and ack height, or the other worker's diff; then the registered R4-against-B guard (`reg-handoff-gate.md` §17.5) | `cc_sim` pins; collapse readout R2b; wire RTT = W/L |
| K10 | PLAN (two docs items, one gauge) | paper: `≤` is v1's own sign (checked here); transcribe W1r2 at the gate merge; gauge A | the tie test; an `A/W` gauge; the margin read on R̄₀, not `qsr`. **After review (2026-12-01):** the fitted A share is a residual, a lower bound at best |
| K11 | PLAN (rev 4 on paper as proposed; rev 5 argued) | plan 69 (running); paper §6.8 on main before the merge | `fs_over = 0`, `hand_bind`, `dgq full=` (exists) and `sp=`. **After review (2026-12-01):** the N-order point is a finding, not a test |
| K12 | PLAN | after plan 69: the bound test, then one estimator for both timer terms | red on the gate tree: a 3.1 ms sample reads 2.966 ms |

**The chain.** Every placement row reads Copa's window W or the engine's in-flight count I. Every substrate row
decides where the sender's queue sits. So the rows are one problem in two halves:

1. **W and I are both wrong, and fixing one does not help.** At c2, W = 10 000 (its clamp) on 78–81 % of ticks
   and I ≈ 35. ~~With I made honest (≈ 2 048) and W unchanged, the repair clamp reads spare ≈ 3.9 and still never
   binds, and placement's queue term reads 43 ms in both arms where the real wait is 95 and 185 ms (K04, K05).~~
   **After review (2026-12-01):** 3.883 is 10 000/2 048 − 1: two clamps, and only after the cwnd latches. In the 12–20 s
   window, before the latch, the honest-count spare is below 1 on 78 % (BASE) and 45 % (CAND) of ticks and 0 on
   25 % of BASE ticks (`k_rev.out`). So fixing I alone would make the clamp bind for a while and then stop for
   the rest of the row. The 43 ms is three pinned quantities (2 048/10 000 × the pinned echo). What stands: no
   choice of inputs makes the ratio form read the sentence (K04).
2. **The quantity those laws need is B, the datagrams waiting in quinn's queue.** Per tick, `B/x` over the
   measured wait (echo − wire) has a median of ~~0.94–1.07~~ 0.97–1.02 on every leg that holds a standing queue
   (K05). **After review (2026-12-01):** with the tick's own duration the spread tightens (p05–p95 0.88–1.12 at c2). It is a
   queue-accounting identity on a full store, not independent evidence. The hand-off gate (K11) is the law that
   bounds B and makes it visible. K04's predicate and K08's set come out of it; K05's load term can read it.
3. **Copa's controller (K01–K03) then has no reader left.** It gates nothing today.
4. **The substrate's floor is the honest one.** `bbr_rs`'s windowed minimum reads 0.92–1.03× the path floor
   (clocks.md, pooled), because it has a drain. **After review (2026-12-01):** per row the median is 0.80–1.13 (c2), 0.74–1.02 (c8
   leg 0) and 0.97–1.09 (leg 1); the lowest tick the review found is 0.62×. Honest on average, not tight. So K10 is also the source for any law that needs a wire floor, with the
   caveat that it is not the default substrate (K09 is, and its minimum reads 0.78×).

---

## K01: Copa app-echo cwnd law

1. **Triage.**
   - Root inputs: E03 (`min_rtt`), E04 (`max_bw`), E01 (the echo samples).
   - Covered: `raptorpath/docs/derivations/w3-per-leg-state.md` §1.3 (the reader table), §2 and §4 (replace
     the cwnd by Ŵ_i, delete the controller in step B5); `hint-keyed-continuous.md` §4.1 (the hint table is
     decided: m_q = 1 + q(δ), owner decision 10); status §44 item 4; `sender-queue-law.md` §2.4 (Copa's cwnd
     leaves the hand-off path under the gate). Nothing is left to derive for the law as kept.
   - Three knobs: does not model Copa's cwnd (Q22: "anchored at about BtlBw·RTprop; not modelled"). It does
     not replace the row; the gate and W3 make the controller readerless.
   - ADR-0084: not touched (the opt-in feed is K03's).
2. **Sentence and formula.** The sentence (§8.2, §8.3): *path i may hold one BDP in flight plus the standing
   queue the dial permits; the cwnd backs off when the queue exceeds that share.*

   ```text
   above  ⇔  w − f  >  (m_q − 1)·f + 2·j           w = window-min echo, f = P10 of the last 10 s of w, j = jitter
   c  ←  0.92·c (above)  |  1.5·c + 1 (ramp)  |  c + max(0.25·(b̂·m̂ − c), 2)
   c  ←  max( clamp(c, 8, 10 000) , min(0.85·b̂·m̂, 10 000) )
   ```

   Shape check. Units fine (symbols). Order 0 in N (per path). Three failures:
   - **No actuator.** The cwnd gates neither intake nor the wire, so "backs off" changes no queue. A
     controller without an actuator has no fixed point to check.
   - **The detector has no gain at rest (new).** f is a quantile of the detector's own signal. A queue held
     longer than the 10 s window enters f, so w − f → 0. A queue that grows by less than ×m_q per window is
     never detected: f(t) ≈ w(t − 9 s), so the tolerated path is `w(t) = m_q·w(t − 9 s) + 2j`, geometric, with
     no bound. This is E03's feedback failure (clocks.md §2) one level up. It holds for the decided
     m_q = 1 + q(δ) too (×1.05–1.10 per 9 s).
   - **In the measured regime the law is a constant.** Post hoc (`k_check.out`): `bdp = btlbw·rtp_us`
     exactly. At c2 the cwnd is 10 000 on 0.777 (BASE) and 0.813 (CAND) of ticks; the floor alone is ≥ 10 000
     on 0.44 / 0.68; the cwnd equals `min(10 000, 0.85·b̂·m̂)` within 1 % on 0.67 / 0.86.
   - At c8 it is not the floor: the summed cwnd equals the floor prediction on only 0.21 / 0.13 of ticks and
     sits ×1.14 / ×1.35 above it at the median (p95 ×7.3 / ×7.6). ~~The rest is the ratchet of the second bullet.~~
     **After review (2026-12-01):** the ratchet at c8 is not shown; what lifts the cwnd above the floor there is open.
     Both legs at the clamp together: 0.000 / 0.007 (the per-leg cwnd is not printed).
   - **After review (2026-12-01):** **the c2 pin is absorbing.** Every one of the 24 c2 rows latches at 10 000 once and
     stays: the share is 1.000 from t = 30 s (`k_rev.out`). The 0.78–0.81 above is the average over a window
     that includes the time before the latch. The review places the latch 9.8–10.3 s after the store first
     reaches 2 048, when `rtp_us` jumps to 120–193 ms (E03's window expiry times E04's over-read); a cruder cut
     here (first tick at 10 000 minus first tick at 2 048) reads 4.5–12.8 s. Not reconciled; the mechanism is
     the same.
3. **Provenance.**
   - m_q: decided; q(δ) cited (RFC 8289), b(δ) a declared dial.
   - 0.92, 1.5, +2: Copa-lite, untested. 0.85: one measurement. 0.25, 1.0: none.
   - P10, 10 s, the factor 2 on j: argued in code comments only.
   - 8 and 10 000: resource bounds with no stated provenance and ~~**no bind gauge**~~. **After review (2026-12-01):**
     `scw=` prints the per-leg cwnd on main since `c207e000` (2026-11-19, after these rows), so the bind share
     can be read; it is not printed as a share.
   - b̂, m̂: measured, dishonest (E04, E03).
4. **Status: PLAN.** The law is to be deleted, so the plan is the order of its readers (W3 §1.3):

   | default-on reader | successor A (W3) | successor B (gate) | waits on |
   |---|---|---|---|
   | placement queue term (I/W)·s | (I/Ŵ)·s | B/x (K05) | E15, K11 |
   | `spare_capacity` (repair clamp) | (Ŵ − I)/I | last-turn predicate (K04) | K11 |
   | `available() > 0` on the ρ < 1 picks | I < Ŵ | the gate's admission | **ADR-0084 C1, frozen** |
   | leak guard `I > W ⇒ I −= I/4` | I > Ŵ | deleted by E15's fix (`inflight-count.md` §6) | E15 |

   - **The two successors conflict, and this doc does not pick.** Ŵ_i = (1 + q(δ))·b̂_i·m̂_i is the store
     law's own term, so it inherits E03's map (slope above 1) and E04's over-read. B and β read quinn's
     pacer inputs and need the gate on.
   - **The coordinator's note (bbr_rs m̂ as the honest floor).** It would give Ŵ an honest m̂ (0.92–1.03× the
     floor, on the packet-build origin). It does not fix b̂ (E04, 6–19×), and it exists only under
     `RWM_QUIC_CC=bbr_rs`. So successor A needs K10 promoted and E04 fixed; successor B needs only K11.
   - **Prediction, written now, for the gate landing before K01's deletion** (c2, Bulk; reported only, and
     outside `reg-handoff-gate.md` §17's registration, whose cells plan 69 is running now): quinn's queue
     empties, Copa's `min_rtt` falls from ≈ 120–190 ms to ≈ 12 ms, and the floor falls to
     0.85·10.5·9 600·0.012 ≈ 1 030. The cwnd leaves its clamp (share at 10 000 below 0.1). With E15 fixed
     too, I ≈ 230 + 54 ≈ 284, so the shipped spare reads ≈ 2.6 on a saturated link and still does not bind.
5. **How to verify.**
   - **After review (2026-12-01):** **the next item is a finding, not a red test.** It is an open-loop step that any
     windowed floor fails, and it cannot be told from a path change: the gate tree's
     `bbr_rs_min_rtt_follows_a_path_rtt_rise` asserts the opposite response to the same samples. As clocks.md
     says for E03, the detector needs a queue-free observable beside the sample; no test on samples alone is
     right. Since the law is to be deleted, no test is owed for it.
   - ~~**Red today (a bound on known debt):**~~ `queue_floor_has_no_dc_gain`. Feed window minima of 10 ms for
     12 s, then 100 ms for 30 s. Assert `queue_above_target` is true at t = 40 s. By the code, main reads
     false from about t = 22 s, when the 100 ms entries pass 90 % of the history (not run).
   - Absolute, as decided: m_q = 1.05 / 1.0667 / 1.10 at δ = 50 / 0.5 / 0.005, ±2 % nudges within 2.5e-4
     (`hint-keyed-continuous.md` §4.1). N = 1 and N = 2: identical values (per path).
   - Bind gauges owed: the share of updates at MAX_CWND, at MIN_CWND, and with the floor above the dynamics
     (computable from `scw=` on rows after `c207e000`).
   - Execution witness: the `copa cwnd update` count per row, or the `[LEG]` gauge of W3 step A4.
   - After deletion: a source deny test that no default-path code reads `PathState::cwnd`.
6. **Falsifier.** A row where the cwnd's backoff changes any wire quantity (then it is an actuator and the
   deletion is wrong). Or the host test above passing on main (then the detector does see a standing queue).
7. **Cost and order.** Docs now (the ledger tag). The red test is engine tests only. Deletion is an engine
   change per reader, each with a guard that has off-Bulk stages. It waits on E15 and K11, and on the A/B pick.

## K02: Copa δ off the wire signal

1. **Triage.** No input of its own: a constant 0.5 inside K01's law. Covered by K01's fate and bounded by
   `copa_delta_is_half_at_every_hint_off_the_wire_signal`. Three knobs: no. ADR-0084: no.
2. **Sentence and formula.** Paper §8.2: δ(hint) prices the queue. Code: `δ_copa = 0.5` at every hint.
   Shape: the paper's δ spans four decades, the code's is flat. DIVERGENT by construction, and inert (K01 has
   no actuator).
3. **Provenance.** 0.5: Copa's default (cited, Arun and Balakrishnan 2018).
4. **Status: follows K01.** Nothing to derive. A kept Copa arm (K03) reads δ(hint) already.
5. **How to verify.** The bounding test exists. It goes with K01.
6. **Falsifier.** None of its own.
7. **Cost and order.** None until K01.

## K03: Copa wire-mode law and compete mode (opt-in)

1. **Triage.**
   - Root input: quinn's wire srtt (E05, OK), smoothed again; the floor is Copa's 10 s minimum of that signal.
   - Covered: status §44 item 4 and W3 step B5 (the arms go to the owner as one ADR-0073 question).
   - Three knobs: no.
   - **ADR-0084: the plain feed `RWM_COPA_FEED` is site C7 (frozen)** (`rho-step-sites.md` C7). The wire and
     compete arms are not ADR-0084 sites.
2. **Sentence and formula.** *Send at Copa's target rate 1/(δ·d_q); the standing queue settles at 1/δ packets.*

   ```text
   above ⇔ cwnd·δ·d_q > srtt ;   step = max(v/δ, 1) ;   cwnd ≤ b̂·m̂ + 2/δ ;   then cwnd ≥ 0.85·b̂·m̂
   compete: AIMD on 1/δ, keyed on quinn congestion events
   ```

   Shape check: it agrees with the cited law.
   - ~~**The ledger's "the floor can exceed the cap" is wrong.** Both read the same `bdp_anchor()` in one
     update (`path.rs:511`, then `:514`), and 0.85·bdp < bdp + 2/δ for every bdp > 0 and δ > 0.~~
     **After review (2026-12-01):** withdrawn. The cap is applied once per SRTT (inside `update_cwnd`), the floor on every ack
     (`clamp_cwnd_with_anchor`, `path.rs:514`, outside the per-SRTT branch; checked). So a rising anchor lifts
     the floor past the last cap between updates. And MIN_CWND = 8 exceeds the cap whenever bdp + 2/δ < 8. The
     ledger's sentence stands; only "at the instant of an update the floor is below the cap" is true.
   - What is true: the cap is `b̂·m̂ + 2/δ` on E04's over-read b̂, so it is far too loose to couple anything.
   - The floor stays honest only if something drains the queue. §8.2 item 4 argues the dither does; no row
     measures it.
3. **Provenance.** Cited (Copa). The velocity cap δ·10 000 and the 0.08·cwnd drain floor: argued in comments.
   Compete constants 0.1, 5, 4: cited (Copa §2.2). No bind gauges on the two caps.
4. **Status: PLAN.** Not a derivation task. The plan is the owner's disposition: delete with K01, or keep an
   arm that reads 1 + q(δ) and a floor from a substrate that drains. `bbr_rs` m̂ is such a floor under
   `RWM_QUIC_CC=bbr_rs`; under passthrough there is no BBR, so that arm would need its own drain.
   - **After review (2026-12-01):** the disposition has three more opt-in readers of Copa's cwnd to cover: `cc_pace`
     (on by default under `RWM_COPA_WIRE`, `gates.rs:354`, `net/mod.rs:2730–2767`), the Σ-cwnd store law
     (`sender_phases.rs:83–128`, under `RWM_COPA_FEED`) and the passthrough window (`control_msg.rs:373`,
     `:668`). W3 §1.3 lists them as "stays on Copa".
   - The MODE-SWITCH tag: compete mode switches on a measurement, not on a dial (the class of BBR's phases).
     The hint enters only as δ's base. The ledger tag should say so; it is still opt-in debt.
5. **How to verify.** If kept: ~~`anchor_floor_never_exceeds_coupling_cap` (absolute: bdp = 100, δ = 50 gives
   floor 85, cap 100.04)~~; bind gauges on both caps. **After review (2026-12-01):** that test would be red between updates. If the
   arm is kept, the owed test is the opposite bound: how far the floor may exceed the cap (anchor growth per
   SRTT), with a gauge of the share of acks where it does. If deleted: a deny test on the three env reads.
6. **Falsifier.** A wire-mode row where the 10 s floor rises under a standing queue (then the dither does not
   drain, and the arm needs a ProbeRtt).
7. **Cost and order.** Owner question first. No engine work until then.

## K04: spare capacity and the `active_paths` filter

1. **Triage.**
   - Root inputs: Copa's cwnd W (K01) and the in-flight count I (E15).
   - Covered: paper §6.8 (the last-turn predicate, revision 4), `sender-queue-law.md` §2.6 (the earlier B/β
     form), W3 step B2 ((Ŵ − I)/I), `rate-spare-clamp-verdict` (the DEGENERATE verdict), `reg-handoff-gate.md`
     §8, §13 (the predicate's measured bind curve) and §17 (plan 69's stages P and A).
   - **The ledger's fix direction is stale.** It cites `sender-queue-law.md` §2.6 "spare_i from B_i against
     β_i". Paper §6.8 revision 4 withdrew that form and the window form, and kept only the predicate.
   - Three knobs: its toy keeps the ratio form, `spare = (cwnd_sim − in_flight)/in_flight` with
     cwnd_sim = B and an honest count, and revision 5 adds `min(r, (spare − σ)⁺)`. So the toy's clamp and the
     engine's proposed clamp are two different laws for one sentence. Named here, not resolved.
   - **ADR-0084:** the `available() > 0` filter is read only by the ρ < 1 picks (`best_source_path`,
     `best_repair_path[_avoiding]`, `redundant_source_path`) and two gauges. Those picks are site C1 (frozen).
     The repair clamp is not an ADR-0084 site.
2. **Sentence and formula.** The sentence (paper §6.8, "the test any clamp must pass"): *spare is capacity
   the source is not using; repair may fill it and may not displace a first send.*

   ```text
   shipped:   spare_i = (W_i − I_i)/I_i  (+∞ at I_i = 0) ;   spare = min over live legs ;   r_eff = min(r_law, spare)
   §6.8:      spare_i = 0 if leg i refused a first send during the last completed producer turn, else +∞ ;
              spare = max over active legs ;   r_eff = min(r_law, spare)
   ```

   Shape check of the shipped form:
   - **Units.** A ratio of counts, compared with a rate per source. Fine.
   - **At the anchors it must read 0 on a saturated leg and ≥ r on a leg with headroom.** Post hoc at c2
     (saturated, store full on 99.7 % of lines): spare p50 280 (BASE) and 252 (CAND); below 1 on 0.005 and
     0.000 of ticks. ~~It never reads 0.~~
   - ~~**With I honest and W unchanged** (I := `sout` = 2 048 at c2): spare p50 3.88 in both arms. **E15's fix
     alone does not cure it.**~~
   - **After review (2026-12-01):** 3.883 is exactly 10 000/2 048 − 1: MAX_CWND over the store clamp. It holds only after
     the cwnd latches (K01). Before the latch, in the 12–20 s window, the honest-count spare is below 1 on
     0.776 (BASE) and 0.445 (CAND) of ticks and exactly 0 on 0.253 and 0.021 (`k_rev.out`; `k_check.out` already
     showed p05 0.022). So with E15 fixed the shipped clamp would bind early in a row and then release for
     good when the cwnd latches: wrong in both phases, for different reasons. "E15's fix alone does not cure
     it" stands in that sense; "never binds" does not.
   - **With W honest too** (W the substrate's window): the form reads ≈ 0 in loss recovery and the probing
     margin (1.1–1.8) in ProbeBw (§6.8, "the window form fails it"). So no choice of inputs makes the ratio
     implement the sentence. The defect is the form.
   - **Order in N.** The shipped min over legs lets one saturated leg zero repair on every leg. The sentence
     says repair has somewhere to go if any leg has room: a max. Post hoc at c8 BASE the min reads below 0.1 on
     at most 0.11 of ticks and below 1 on at most 0.22 (Bulk, r ≈ 0, so no effect on those rows); CAND 0.000.
     These are upper bounds: the per-leg cwnd is not printed, so the script takes each leg's W as its floor,
     which is a lower bound on W and matches the summed cwnd on only 13–21 % of c8 ticks.
   - The predicate passes the four anchor cases by construction (§6.8) and reads no dial.
3. **Provenance.** Shipped: W measured-dishonest (K01), I measured-dishonest (E15), min: none. Predicate:
   "refused a first send" is a measured state of the gate (K11); the latch on the last completed turn is
   derived (§6.8, "the latch"); max over legs is derived from the pooled intake. **Two symbols are still
   argued, not measured:** the self-limiting near capacity ("expected, not yet read by any row"), and the
   burst-with-headroom limit (whether β takes quinn's bucket term).
4. **Status: PLAN.** The predicate's core (reads 0 exactly when a first send waits) is derived in §6.8 as
   proposed. It is not called DERIVED here because two of its parts are argued (item 3) and its carrier, the
   gate (K11), is PLAN.
   - Stored, on the gate tree (not main): `spare_bind` 0.018 at 70 % load, 0.041 at 75 %, 0.18 at 80 %, 0.99
     saturated (68r, 68t). The onset between 75 and 80 % was predicted by arithmetic (about 78 %).
   - Plan 69 (running, registered in `reg-handoff-gate.md` §17): stage P asserts `spare_bind` ≤ 0.05 at 70 %
     and coded share within ±25 % of B's; stage A asserts G's coded share ≤ 0.3 × B's under saturation. No new
     numbers are written here for those cells.
   - Owed after plan 69: the 80–100 % curve's verdict (`rate-spare-clamp-verdict`, open) and a bursty cell
     with frames larger than β.
5. **How to verify.**
   - ~~**Red on main:** `spare_is_zero_when_a_first_send_waits`. One path, store open, a first send refused for
     lack of room. Assert the repair clamp reads 0. Main reads (10 000 − 35)/35 ≈ 285.~~
   - ~~**Red on main at N = 2:** one leg refusing, one leg dry. Assert the scheduler-wide spare is +∞ and the
     per-leg values are (0, +∞). Main's min reads the saturated leg's value for both.~~
   - **After review (2026-12-01):** both are ill-posed on main and green by definition on the gate tree. Main has no gate,
     so "a first send refused" has no state to set up, and 285 is a median of store-full ticks, not that
     state. They are **pins of the predicate on the gate tree** (the tests of `sender-queue-law.md` §7 cover
     them). What can be a red-first test on main is the form's N-shape alone, with W and I set by hand:
     two legs, (W, I) = (100, 100) and (100, 0); the sentence wants repair allowed (leg 1 is idle), and
     `Scheduler::spare_capacity` returns min(0, +∞) = 0. That is red on main by the code (not run).
   - N = 1 absolute: a turn that ends dry reads +∞; a turn that ends store-full leaves the value unchanged.
   - Dials: the predicate takes no δ and no ρ. The preset test is bit-identity of r_eff/r_law at
     δ = preset·{0.98, 1, 1.02} and at ρ ∈ {0.97, 0.99, 1}.
   - Bind gauge: `spare_bind` (exists on the gate tree). Execution witness: `hand_bind` > 0 and `cod` > 0 on
     the same row; a Bulk row cannot witness it (no repair slots).
6. **Falsifier.** `spare_bind` > 0.05 on a paced 70 % row (it binds with headroom). Or a saturated off-Bulk row
   where repair is sent while first sends are refused. Or the bursty cell showing repair cut on an idle link.
7. **Cost and order.** Engine change, already built behind `RWM_HOFF_GATE` on `gate-step2`. It ships with K11.
   The ρ < 1 filter waits on ADR-0084. Independent of E15.

## K05: placement cost

1. **Triage.**
   - Root inputs: I (E15), W (K01), s_i (E02), ŵ_i (E05), ε̂_i.
   - Covered: `paper-p2-placement-bbr.md` §1 and §3.1 (A.4's two stale lines and the dead S term; the text is
     ready), paper §5.7 (the wire base, its gauges, the cold price), `sender-queue-law.md` §2.7 (the load term
     under the gate, one line).
   - Three knobs: not touched.
   - ADR-0084: the law is the ρ = 1 arm of site C1 (the kept arm). No change to it is proposed there.
2. **Sentence and formula.** *The cost of leg i is the expected time for a symbol handed to it now to
   complete, in units of the fastest leg's RTT, plus the dial-weighted correction burden.*

   ```text
   c_i = E_i⁺/ref + w_bw(δ)·r_i + V_i ,   E_i = (I_i/W_i)·s_i + (½ + ε̂_i)·ŵ_i ,   r_i = ε̂_i/(1 − ε̂_i)  (10.0 at ε̂_i ≥ 1)
   ```

   Shape check (the paper lines themselves are checked in `paper-p2` §1.4; these three are added here):
   - **The load term does not measure the wait (new, post hoc).** At c2 the term reads 0.69 ms (BASE) and
     0.80 ms (CAND) at the median. The wait it stands for, echo − wire, is 95 and 185 ms.
     - With I honest and W unchanged it reads 42.6 ms **in both arms**: it does not follow the wait.
       **After review (2026-12-01):** 42.6 ms is three pinned quantities, 2 048/10 000 × the echo at n/x; it shows the pins,
       not a property of the form.
     - `B_i/x_i` (B = `hand − tx`, x = the tick's transmit rate) reads ~~88 and 204 ms~~ 94.1 and 185.2 ms at
       the median. **After review (2026-12-01):** `k_check.py` divided by the gap between `t=` stamps (printed to 0.1 s); the
       tick's own `us=` is the right divisor (`k_rev.py`). With it the ratio below reads 0.88 / 1.00 / 1.12
       (c2 BASE), 0.95 / 1.00 / 1.06 (c2 CAND), 0.88 / 1.00 / 1.11 and 0.60 / 0.97 / 1.46 (c8 CAND legs 0, 1).
     - Per tick, the ratio (B/x)/(echo − wire), on ticks with at least 20 ms of wait, p05 / p50 / p95:
       c2 0.74 / 1.01 / 1.28 (BASE) and 0.76 / 1.07 / 1.24 (CAND); c8 CAND leg 0 0.73 / 0.94 / 1.29 and
       leg 1 0.52 / 0.95 / 1.60; c8 BASE leg 0 0.08 / 0.98 / 1.89.
     - **One leg does not fit:** c8 BASE leg 1 (B ≈ 1 under quinn's BBR). On its 588 ticks with echo − wire
       ≥ 20 ms the ratio's median is 0. That wait is not in quinn's queue; §5.7 describes a stale echo on an
       under-filled leg there. So `B/x` is the wait wherever a queue exists, and echo − wire is not always a
       wait.
     - So the sentence's "time to drain what is ahead of this symbol" is `B_i/x_i`. This is identity I2 of
       `sender-queue-law.md` §2.1, read per tick here: right at the median, ~~±25–50 %~~ ±6–12 % per 250 ms
       tick at c2. **After review (2026-12-01):** on a full store this is queue accounting (the echo is the wire plus the queue
       ahead), so it confirms where the queue sits; it is not independent evidence for the price.
   - **After review (2026-12-01):** **the next bullet describes a branch that cannot run.** ε̂ is `tx_ewma_loss`
     (`estimator.rs:351`, gain 0.1). Fed only losses it converges to 0.9999999999999994 and never reaches 1.0
     (checked in floating point here), so `correction_rate()` never returns ∞ and the 10.0 is dead code. That
     is why `cold_r` = 0 on 31 807 lines. The live behaviour is an unbounded burden, r up to about 1.8e15.
     So the continuous form min(r, 10) is not a tidy-up: it changes behaviour for every ε̂ above 0.909.
   - ~~**The dead-leg clamp is not monotone.**~~ r → ∞ as ε̂ → 1⁻, then 10 at ε̂ = 1. At Auto a leg with
     ε̂ = 0.95 has burden 0.5·19 = 9.5, and a leg with ε̂ = 1 has 0.5·10 = 5. The leg that loses everything is
     the cheaper one. At Realtime w_bw = 0, so the clamp prices nothing: a dead leg costs 1.0·ŵ/ref more than
     a clean one, 0.13 % of placements at T = 0.15 and equal ŵ. (`cold_r` = 0 on 31 807 lines, so no row has
     reached it.)
   - **The loss term is first order.** ε̂·ŵ charges one extra round per loss. With independent losses the
     expected number is r_i = ε̂/(1 − ε̂). They agree within ~~1.3 % at c2 (ε̂ = 0.013)~~ 2.5 % at c2 and part at high loss
     (0.5 against 1.0 at ε̂ = 0.5). `(½ + r_i)·ŵ_i` would make the dead-leg price follow from the law at every
     δ. Noted as a pick for the coordinator; not derived as shipped.
   - **After review (2026-12-01):** **the loss input is dishonest too.** 0.013 is c2's Gilbert-Elliott transition
     probability. Its loss rate is p/(p + q) = 0.0253 (`plc` 0.025 on these rows). The engine's ε̂ (`pl=`) reads
     0 on 0.867 (BASE) and 0.866 (CAND) of c2 ticks, p95 0.005–0.006 (`k_pl.out`; status.md:282 records a
     3–5× under-read). So at c2 both loss terms of the price, ε̂·ŵ and w_bw·r, read about 0. The row needs
     the loss feed among its dishonest inputs.
3. **Provenance.** As `paper-p2` §1.2, with these changes:
   - I_i, W_i: measured, **dishonest** (E15, K01).
   - 10.0: a numeric guard for ε̂ = 1, no provenance. Its exact value is immaterial wherever w_bw > 0 (it
     prices a dead leg at 33 nats at Auto and 67 at Bulk) and it does nothing at Realtime.
   - 50 ms seed for s_i: no provenance; `RWM_COLD_PLACE` (off) replaces it with the best measured leg's value.
   - B_i, x_i (proposed): measured (`dgq hand`, `tx`; on main only under `RWM_DIAG`).
4. **Status.**
   - **Paper A.4: DERIVED** (`paper-p2` §3.1). It can land now.
   - **The clamp: PLAN, ~~small~~.** `r_i = min(ε̂_i/(1 − ε̂_i), 10)`, the continuous form §5.7 already names.
     **After review (2026-12-01):** not small: a behaviour change above ε̂ = 0.909 (today r is unbounded there). The honest
     options are to delete the dead branch and state the burden as unbounded, or to bound it and say why 10.
     A pick, with a guard if it is the second.
   - **The load term: PLAN.** Formula `E_i = B_i/x̂_i + (½ + ε̂_i)·ŵ_i`, with B_i·0 = 0 at idle whatever x̂ holds
     (the §5.7 idle constraint).
     - Open choice: x̂_i. Candidates: quinn's transmit rate over the last tick, or the pacer refill R_i/s the
       gate already reads. Under the gate B_i ≤ β_i = R_i·L_i/s, so the term is at most L_i ≈ 4–6 ms and the
       gate's admission does the water-filling. `sender-queue-law.md` §2.7 writes it (B_i/β_i)·s_i instead;
       the two differ by s_i/L_i, and only B/x is in seconds of wait. A pick for the coordinator.
     - Host cell first: `raptorpath/tests/sim_*` with two legs, one saturated behind a substrate window.
       **Prediction, written now:** with `B/x`, the slow leg's share at c8's shape stays within ±0.03 of its
       capacity share 0.167 under either substrate; with the shipped term under `bbr_rs` it over-offers the
       slow leg at each store step (the 0.24–0.49 s bursts of `sender-queue-law.md` §1.2).
     - VM: one stage in the gate lane after the G2 merge (c8, Bulk and Auto, 6 + 6 rows). Prediction: c8
       leg-1 `B` p95 falls below 2·β; goodput within ±1.5 %.
5. **How to verify.**
   - ~~**Red today:** `burden_is_monotone_in_loss`. Assert c_i(ε̂ = 1) ≥ c_i(ε̂ = 0.95) at Auto and Bulk. By the
     code, main's burden term reads 5 against 9.5 (Auto).~~ **After review (2026-12-01):** red only at ε̂ = 1.0 exactly, which the
     estimator cannot produce. Replace by a pin: `loss_ewma_never_reaches_one` (the 10.0 branch is
     unreachable), so the dead code is recorded until it is deleted.
   - **After review (2026-12-01):** the next test is a **spec for the build**, not a red test on main: it is anchored on the
     proposed form's own output and needs an input (B) that main's scheduler does not hold, so it would not
     compile there.
   - ~~**Red today:**~~ `load_term_reads_the_staged_wait`. A leg with 1 800 datagrams staged at 9 600/s must price
     187.5 ms of wait (± 2 %). Main's term reads I/W·s with I, W from the scheduler: 0.7 ms at the c2 state.
   - Absolute anchors (`paper-p2` §1.4): N = 1 gives P = 1; N = 2 with (10, 40) ms clean legs gives
     c = (0.5, 2.0) and P(0) = 0.99995.
   - δ: w_bw's ±2 % continuity is pinned (`scheduling_weights_are_the_dial_not_a_mode`); the new terms take
     no dial, so c_i − w_bw·r_i is bit-identical across δ.
   - Bind gauges: `cold_r=` (exists; it should count ε̂ ≥ 10/11 after the fix), `ref_fl=`, `w_cold=`,
     `cold_ge=`. Execution witness: `[ETA] site=sender` line count above 0 and `w_cold` below 1.
6. **Falsifier.** A leg that holds a **standing** queue (~~B above one batch~~ B above β for the whole tick) where the
   per-tick ratio's median is outside 0.75–1.25 (**After review (2026-12-01):** a transient queue does not count: c8 BASE leg 1 with
   B > 64 reads 2.76) (then the wait sits elsewhere, as c1d's unlocated 13–17 ms does). Or the host cell showing the slow leg's share moving by
   more than 0.03 under `B/x`.
7. **Cost and order.** A.4: docs, now. Clamp: a one-line engine change with a `binid: expected-change` line
   (the release binary changes; no measured row can see it). Load term: an engine law change, after E15's fix
   and with K11 (it needs B on the default path). `depends_on` should name K01 and K11 beside E15.

## K06: placement temperature T = 0.15

1. **Triage.**
   - Root inputs: the costs c_i (K05) and the dispersion σ̂_e of the ETA error (`net/eta.rs`).
   - Covered: paper §5.7 (the Luce/Gumbel identity), §9.8 and the §10 row of `RWM_PLACE_T_DERIVED`
     (INERT-AS-DERIVED at c7/c8; removed), ledger K06's 2026-12-01 evidence (the route question is settled:
     ref is the costs' divisor), nodes `place-fix-temperature` and `meas-defect-eta-witness`.
   - Three knobs: not touched. ADR-0084: not touched.
2. **Sentence and formula.** *Place each symbol on leg i with the probability that leg i is truly the cheapest,
   given the spread of the scheduler's own cost error.*

   ```text
   P(i) ∝ exp(−(c_i − min c)/T) ,   T = (√6/π)·σ̂_e/ref          shipped: T = 0.15
   ```

   Shape check.
   - Units: σ̂_e and ref in seconds, T dimensionless; T·ref is the error spread in seconds, so ref cancels.
   - N: P = 1 at N = 1 for any T. The law has no content below N = 2.
   - **The constant asserts σ̂_e = 0.192·ref at every cell.** Read on the law's route (ledger, not re-run
     here; these logs carry no `[ETA]` lines): 0.048 (c2), 0.071 (c8). ~~So T* = 0.037 and 0.055, and 0.15 is
     2.7–4.0× too hot there.~~ The older battery read 0.21–0.76 on another route.
   - **After review (2026-12-01):** **the factor depends on the row set, through ref.** `diag-ld-full.tgz` holds the same
     48 runs with `[ETA]` lines. The review's run of the validated `eta_s4` route on them gives σ̂_e/ref of
     0.008–0.020 at c2 (median 0.010, T* ≈ 0.008), 0.012–0.055 on c8's leg 0 and 0.045–0.21 on leg 1 (its
     numbers; not re-run here). σ̂_e itself is similar in both sets, 1.5–2.7 ms. ref is 32 ms on the gate rows
     the ledger read and 207 ms under a full store. So "2.7–4× too hot" holds only for a queue-free ref; on
     these rows it is about 19× at c2. The defect is not one factor: σ̂_e/ref spreads 5× across row sets and
     about 7× between c8's two legs.
   - **After review (2026-12-01):** **what that says about the form.** T·ref = (√6/π)·σ̂_e is in seconds and is the stable
     quantity (about 1.2–2.1 ms here). Dividing it by a ref that carries queue dwell is what moves. And one T
     for the scheduler cannot fit two legs whose σ̂_e/ref differ 7×: the §10 re-ask already asks for a per-leg
     scale. Both are readings of the review's numbers, not derivations.
   - **A hypothesis, not a finding: T may do a second job (new).** As σ̂_e → 0 the identity gives the argmin,
     and the argmin arm cut c7 goodput to 0.35–0.38× (§9.8). That battery ran at `5e6e3f5`, before ADR-0073,
     on the frozen-srtt base with its absorbing lock-out, so it is not evidence about the wire base.
     - Under quinn's BBR the load feedback reaches the price through ŵ (the network queue; §5.7, "Fixed
       point, c8"), so the costs do move with load there.
     - Under `bbr_rs` the queue sits in quinn's buffer, which neither ŵ nor the load term sees (K05: 0.8 ms
       against 185 ms). There the softmax's spread, not the costs, would set the split. This is the case the
       host cell below tests.
   - The derived arm's 0.78–0.85× at c1 was CPU (a sort per leg per placement) at N = 1, where the law is the
     identity. It is not evidence about the formula.
3. **Provenance.** √6/π: cited (McFadden 1974, the Gumbel scale). σ̂_e: measured, but **its instrument's own
   witness fails** on the stored logs (receiver dispersion above the sender's), and the round-trip error
   over-reads the forward error. ref: measured, includes queue dwell. 0.15: none. The "probability matching"
   objective itself: declared, not derived. An exploration floor: **named as without provenance** (the §10
   re-ask asks for one; none is stated).
4. **Status: PLAN.**
   - Docs first: §5.7's sentence "asserts σ̂_e ≈ 0.19·ref at every cell" is corrected.
   - Instrument: the witness σ_sender ≥ σ_recv must pass on a stored-format row before any reading counts.
   - Then K05's load term (E15, K11).
   - Host cell: `sim_*` with two legs, a known injected cost error, and a substrate that holds the queue in
     the sender (the `bbr_rs` shape; under a substrate that queues on the link the cell cannot separate the
     two jobs). **Prediction, written now:** with the `B/x` load term, the slow leg's share is within ±0.03
     of its capacity share for every T from 0 to 0.15 (the split does not need T); with the shipped load term
     the share falls toward 0 as T → 0.
   - VM, last: c8 and c1d at Bulk and Auto, T* against 0.15, 6 + 6 rows per cell. Prediction:
     INERT-AS-DERIVED on goodput (±1.5 %) and in-order delay (±25 %), cross-path wait share at or below the
     control's 5.9–6.5 %.
5. **How to verify.**
   - ~~**Red today:** `temperature_is_the_error_scale`. Assert T = 0.0374 ± 2 % at σ̂_e/ref = 0.048 and
     0.0554 ± 2 % at 0.071. Main returns 0.15 at both.~~ **After review (2026-12-01):** that only pins T to its own formula; it
     says nothing about whether the formula is right. It becomes the build's absolute pin once ref and the
     per-leg question are settled. The test that carries information is the host cell of item 4.
   - Absolute N = 2 anchor: Δc = 0.39 gives P(slow) = 0.069 at T = 0.15 ~~and 0.0009 at T = 0.0554~~.
   - The law takes no δ and no ρ: bit-identical across the presets ± 2 %.
   - Clamp: any floor on T (σ̂_e = 0 must not divide by zero) gets a bind gauge; predicted 0 off cold start.
   - Execution witness: `[ETA] site=sender` with n > 0 per leg, and the witness inequality on the row.
   - **After review (2026-12-01):** an owed reading before any build, on stored rows: σ̂_e in seconds per leg and per row,
     against ref, on both row sets. **Prediction, written now:** σ̂_e per leg is within 2× across the two row
     sets while ref moves 6×; if so the law is stated in seconds and ref leaves it.
6. **Falsifier.** The host cell on honest costs still losing goodput as T → 0 (then T has a job the load term
   does not do, and the sentence needs a second term with its own derivation). Or T* varying more than 2×
   between seeds of one cell (then σ̂_e is not a cell property and no constant or slow estimator can carry it).
7. **Cost and order.** Docs now. Host cell: tests only. The estimator on the estimator's cadence: an engine
   change. Waits on K05, hence on E15 and K11. Last in the chain.

## K07: diversity weight w_div = 1.0

1. **Triage.** Root inputs: fate_i (measured), the GE burst estimate p_BB,i, ε̂_i, a round time. Covered:
   paper §5.7 and §11.2 (the derived form and its two values), the arm `RWM_PLACE_WDIV_DERIVED` (built, off,
   never run). Three knobs: no. ADR-0084: no.
2. **Sentence and formula.** *A repair is priced like a source symbol, except that on the leg that carried the
   symbols it covers its loss probability is the burst's, not the leg's average* (**new** wording).

   ```text
   ε_eff,i = (1 − fate_i)·ε̂_i + fate_i·max(p_BB,i, ε̂_i)
   E_i^rep = (I/W)·s + (½ + ε_eff,i)·ŵ_i      ⇒      V_i = fate_i·(p_BB,i − ε̂_i)⁺·ŵ_i/ref
   shipped: V_i = 1.0·fate_i          arm: V_i = fate_i·(p_BB,i − ε̂_i)⁺·s_i/ref
   ```

   Shape check.
   - It is the base's own loss term with one probability replaced, so it carries the base's clock, ŵ_i. The
     arm multiplies by the echo s_i, which freezes on an idle leg (§11.2 already asks for ŵ).
   - Memoryless leg: p_BB = ε̂, V = 0. Shipped: 1.0 = 6.7 nats, a 0.13 % share for no reason.
   - c2's burst: p_BB − ε̂ = 0.475, so V = 0.475·ŵ_i/ref. The paper's 0.475 and 0.552 omit ŵ_i/ref (§5.7 says so).
   - **After review (2026-12-01):** **three corrections.**
     - c2 is p_BB = 0.5 and ε = 0.0253 (difference 0.475), not 0.488 and 0.013.
     - **p_BB is a next-packet probability.** A repair sent k packets after the symbol it covers shares its
       fate with excess (p_BB − ε)·λ^k, λ = 1 − p − q = 0.487 at c2: 0.475 at lag 0, about 0.03 at lag 5.
       The formula as written has no lag, so it over-prices every non-adjacent repair. The sentence needs
       "at the repair's lag"; the lag is known at placement (packets handed to leg i since the covered
       symbols).
     - ŵ_i/ref is 0.18 and 0.71 on the stored c8 CAND rows, not about 1, so V is smaller again there.
     - ε̂ is the dishonest input of K05 (0 on 87 % of c2 ticks), so (p_BB − ε̂)⁺ reads p_BB.
   - N = 1: no effect. Source symbols: fate = 0, no effect.
   - Both forms omit the probability that the repair is needed; so does the base's ε̂·ŵ, so the two terms stay
     in proportion.
3. **Provenance.** fate_i: measured. p_BB,i: measured by the GE estimator, whose input is per-batch counts
   with losses fed before receives (§11.3 divergence), so its honesty is unverified. ε̂_i, ŵ_i: measured.
   1.0: none.
4. **Status: PLAN.** The formula is proposed here and unreviewed; "one extra round per lost repair" is
   argued, and p_BB's input is unverified. So it is not DERIVED.
   - Docs: review the sentence against §5.7; if accepted it replaces the paper's V_i line.
   - Engine: the arm reads ŵ_i in place of s_i (one line, arm stays off).
   - VM: c8 at Auto and at δ = 50, arm on against off, 6 + 6 rows per stage. Bulk rows cannot see it.
     ~~**Prediction, written now:** the share of repairs placed on the covered leg rises from below 0.5 % to
     2–10 %; repairs per source and goodput within ±25 % and ±1.5 %; INERT-AS-DERIVED on delay.~~
     **After review (2026-12-01):** withdrawn. It assumed lag 0 and ŵ = ref. No prediction is written until the lag term is in
     the formula and the lag distribution of repairs is read from a stored off-Bulk row.
5. **How to verify.**
   - ~~**Red today:**~~ `diversity_vanishes_on_a_memoryless_leg`: p_BB = ε̂ = 0.02, fate = 1; assert V = 0. Main: 1.0.
     **After review (2026-12-01):** green on the existing arm (`RWM_PLACE_WDIV_DERIVED`), red only for the shipped default. It
     is a pin of the arm. A test that separates this proposal from the arm must differ in the clock (an idle
     leg with s_i frozen at 150 ms and ŵ_i = 3 ms: the arm prices 50× the proposal) and in the lag.
   - Absolute: ~~p_BB = 0.488, ε̂ = 0.013~~ p_BB = 0.5, ε̂ = 0.0253, fate = 1, lag 0, ŵ = ref gives V = 0.475; with ŵ = 4·ref, 1.90.
   - N = 2: fate = (1, 0) gives V = (0.475, 0). No δ or ρ enters: bit-identical across presets ± 2 %.
   - Clamps: the (·)⁺ gets a bind gauge (share of repair placements with p_BB < ε̂); the cold rule's gauge
     `cold_ge=` exists.
   - Execution witness: `cod` > 0 and a count of repair placements with fate > 0 and a valid GE estimate.
6. **Falsifier.** With the arm on, recovery-by-repair falls (more repairs lost together with what they
   cover) by more than the control's spread. Then the burst price is too low and the sentence's "one extra
   round" is wrong.
7. **Cost and order.** One-line arm edit, then VM. After K05's paper text; before K06. Needs off-Bulk N = 2
   stages, so it rides a battery that already has them.

## K08: repair spare near-tie band (opt-in)

1. **Triage.** Root input: `spare_capacity` (K04). Reach is narrower than the ledger says:
   `xpath_repair = generation && gates.xpath_repair` (`sender_policy.rs:676`), so it runs only in the
   generation seat, which has no disposition. Covered by §11.2 (derived form `max − z·σ̂_spare`, no estimator
   exists). Three knobs: no. ADR-0084: no.
2. **Sentence and formula.** *Send a repair on a path the source is not filling.*

   ```text
   shipped: pick uniformly among  spare_i ≥ min(0.8·max, max − 0.25)
   ```

   Shape check: a relative band and an absolute floor on a quantity that reads 250–280 at saturation (K04).
   With the predicate, spare_i ∈ {0, +∞}: the band is the set of legs that did not refuse a first send, and
   both constants drop out. That set is what the gate tree's `place_symbol_among` already uses for repairs
   (`paper-p2` §1.5: "repair: spare paths"), with the placement law on it.
3. **Provenance.** 0.8 and 0.25: none.
4. **Status: PLAN (delete).** Nothing to derive: the sentence is K04's predicate plus K05's law on the
   admitted set. Delete the function with the G2 merge, or earlier with the generation seat's disposition.
5. **How to verify.** A deny test on the `RWM_XPATH_REPAIR` read. The gate tree's test that repairs are
   placed only among legs with spare. The ledger records no row that executed this code.
6. **Falsifier.** A generation-seat cell where the uniform pick beats the placement law on the admitted set.
   Not measurable until the seat has a disposition.
7. **Cost and order.** A deletion with a `binid: expected-change` line. After K04.

## K09: quinn BBR (the default substrate)

The code diff between quinn's BBR and `bbr_rs` is another worker's. This block is the law only.

1. **Triage.**
   - Root inputs: quinn's lifetime `rtt.min()` (m̂_q), its delivery-rate filter (b̂_q) and its ack-height
     term (A_q). None is printed for quinn's BBR (`[QCC]` prints `-`), so only the window is observable.
   - Covered: paper §8.4 (the actuator, the clock, the loop map, the §47 collapse in one line); status §47,
     §48; `w1-who-limits.md`.
   - Three knobs: not touched. Its engine build depends on `bbr_rs` (`sender-queue-law.md`, short answer).
   - ADR-0084: no.
2. **Sentence and formula.** *The substrate keeps about one BDP on the wire plus its probing headroom.*

   ```text
   W  =  g_c·b̂·m̂ + A ,  g_c = 2                      quinn paces at 1.25·W/srtt, so W is the only actuator
   b̂′ =  min( L , (g_c·m̂·b̂ + A)/R̄₀ )                 the map (§8.4): b̂ → L iff g_c·m̂ + A/L ≥ R̄₀
   window-bound leg:   wire RTT  =  W/L ,   network standing queue  =  W/L − R̄₀
   ```

   Shape check. The form matches the sentence. The two inputs fail in opposite directions, by cell:
   - **Collapse, where m̂ is the larger error (c1s).** A latched m̂_q ≤ 82 µs on a 2 ms loop gives
     g_c·m̂ ≪ R̄₀, so b̂ contracts (§47, §48: share 0.81). Derived in the paper.
   - **Bloat, where the rate or ack-height over-read is the larger error (c2, c8).** Post hoc
     (`k_wire.out`): the third line holds ~~within 1 %~~ at the median on every window-bound leg (**After review (2026-12-01):** 0.99–1.01
     is the median of the per-tick ratio; 13–27 % of ticks are within 1 % and 68–95 % within 10 %, `k_rev.out`), and
     - c2 BASE: W = 0.97 / 1.39 / 2.17 MB (p05 / p50 / p95), W/L = 111 ms, wire RTT 112 ms, on a path whose
       floor is 8.7 ms. That is 8–17× the 125 kB BDP, about 100 ms of standing queue in the network.
     - c8 BASE leg 0: W/L 121 ms against wire RTT 108 ms. Leg 1: W/L 594 ms against 218 ms, so there the
       window does not bind (B ≈ 1; placement under-fills it).
     - With m̂_q = 0.78 × the floor (clocks.md), `2·m̂_q` is 13.6 ms. The other ≈ 97 ms of W/L is b̂_q/L above
       1 or A_q, about 8× together. They cannot be separated without a gauge.
   - **The map cannot produce the bloat.** It caps b̂ at L. A window 8–17× the BDP needs a sampler that reads
     above L, or A. So the bloat is observed and bounded here, not derived.
   - **The ledger's c2 regime ("over-reads 180–600 kB … and never binds") does not hold on these 12 rows at
     t ≥ 12 s.** The window is 2–8× larger than that range and it binds (B p50 934 behind it). The ledger's
     figure comes from `w1-who-limits.md` §2, on other sessions (status §43b, §47). That same row gives a
     wire RTT of 95–137 ms, which at 11–12.5 MB/s is 1.1–1.7 MB in flight, so it is hard to reconcile with a
     180–600 kB window there too.
3. **Provenance.** g_c = 2, the 10-round filter: cited (BBR v1). m̂_q a lifetime minimum of a stamp taken
   before the socket drain: measured-dishonest (§8.4, "the clock"). b̂_q, A_q: unmeasured here. 1.25: cited
   (RFC 9002 §7.7).
4. **Status: split.**
   - **Collapse: DERIVED** (paper §8.4: the map, the under-read tolerance, the c1s numbers).
   - **Bloat: PLAN.** What is established is the identity wire RTT = W/L and the size of the over-read (about
     8× at c2). Which input carries it is open. Next action: a gauge of quinn's `max_bandwidth` and
     `max_ack_height` (the `[QCC]` clone path reads `bbr_rs` only today), or the other worker's code diff.
     **Prediction, written now:** A_q/W is below 0.3 (as for `bbr_rs`), so b̂_q reads at least 5× L at c2.
   - The fix is not a derivation: it is the replacement, K10. Already registered
     (`reg-handoff-gate.md` §17.5): the plan-41d guard of R4 (`bbr_rs`, gate off) against B on the 69a
     binaries, with the collapse readout R2b on c1s and c1d. No new numbers here for those cells.
   - Until then, any law that reads quinn's window or wire RTT under the default reads 100 ms of its own
     queue at c2. That includes placement's ŵ (K05) by design, and β's R_i if the gate runs on quinn's BBR.
5. **How to verify.**
   - The defect's bounds are the `cc_sim` pins `quinn_bbr_window_collapses_under_stale_stamps` and
     `quinn_bbr_min_rtt_under_reads_under_stale_stamps`. They are on the gate tree, not on main: main has no
     bounding test for this row until the G2 merge.
   - **New, post hoc, and worth a pin on stored rows:** `wrtt·L/W` with a median within 0.9–1.1 on
     window-bound legs (**After review (2026-12-01):** a median, not every tick).
   - Anchors for the map: g_c·m̂ = 0.16 ms against R̄₀ = 2 ms contracts; 13.6 ms against 11 ms does not.
   - No dial enters (§8.4, "no mode switch"). N: per connection.
   - Bind gauge: none needed for the law; the R2b share is the collapse witness.
6. **Falsifier.** A window-bound quinn-BBR leg where the wire RTT is not W/L (then something else holds the
   queue). Or a c1s row with m̂_q above (R̄₀ − A/L)/2 that still collapses (then the map is wrong).
7. **Cost and order.** None of its own. It closes when K10 is promoted (`cc-bbrrs-promote`, blocked on the
   guard and the owner's call).

## K10: `bbr_rs`

Three trees, as `paper-p2` §2.1: main `5100bc6e` carries the pre-§48 port (strict `<`, lifetime minimum);
the §48b CAND is `e5d7ffbd` (round 1); the gate head is `43a70ae8` (`≤`, one-round ProbeRtt, app-limited fix).
The stored rows read here are round 1.

1. **Triage.**
   - Root inputs: its own ack clock (r_e), honest by the claim of §8.4; b̂ from the send-interval sampler.
   - Covered: paper §8.4 (law box, provenance table, stability map, tests); `paper-p2-placement-bbr.md` §2–§3
     (the sign, the three trees, the text deltas); `raptorpath/docs/derivations/w1-round2-probertt.md` (the
     one-round law and its cost formula C_R). The c2 goodput shortfall is node `cc-defect-bbrrs-c2-goodput`
     (another worker).
   - Three knobs: not touched; it is their prerequisite. ADR-0084: no.
2. **Sentence and formula.** As K09's, with honest inputs and a drain that keeps the floor honest:

   ```text
   m̂ ← r_e  if  r_e ≤ m̂  (not in ProbeRtt) ;   expired = a_e − t_m > 10 s  ⇒  ProbeRtt
   ProbeRtt:  W = 0.75·b̂·m̂ for R = 1 clean round ;  on exit m̂ ← min r_e over the round
   ProbeBw:   W = max(4 MTU, 2·b̂·m̂) + A
   cost per period P:   C_R = (R̄₀ − f·(b̂/L)·m̂_R)·(1 + T_clean/R̄₀)/P            (W1r2 §0)
   ```

   Shape check, post hoc on the round-1 rows (`k_check.out`, ProbeBw ticks only):
   - **The window is the model plus A.** W/(2·b̂·m̂) reads 1.33 at c2 and 1.30 / 1.14 on c8's legs (medians).
     So A is 25 %, 23 % and 12 % of the window at the median and 40 %, 48 % and 26 % at p95. **A has no gauge
     and its provenance is "the port's".** It is the largest unmeasured term in the row.
     **After review (2026-12-01):** that share is a residual, `window() − 2·b̂·m̂`, with b̂ and m̂ read from another line of the
     same tick. It is negative on 3.4 %, 5.7 % and 9.8 % of ticks, and `window()` is min(cwnd, recovery
     window) in recovery. Read it as a rough lower bound on A's share, not as A.
   - **Little on the wire holds:** `qsr` against W/b̂ reads 1.06, 1.05, 1.00; wire RTT against W/L reads
     1.00–1.01.
   - **After review (2026-12-01):** per row, the median of m̂ over the floor is 0.80–1.13 at c2, 0.74–1.02 on c8's leg 0 and
     0.97–1.09 on leg 1 (`k_rev.out`); the review's lowest tick is 0.62×. The pooled 0.92–1.03 hides that.
   - **The floor is honest and it moves.** m̂ reads 6.1 / 7.9 / 10.0 ms (p05 / p50 / p95) at c2 against a
     floor of 8.68 ms: a windowed minimum of a jittered loop is itself a random variable, about ±25 % here.
     W inherits that spread.
   - **The paper's margin gauge cannot read the margin (new).** §8.4 names `2·m̂/qsr` "the stability term".
     On a window-bound leg qsr = W/x, so the gauge reads 2·b̂·m̂/W times x/b̂: 0.71 at c2, 0.74 and 0.89 at
     c8, below 1 on every such leg whatever the true margin. The term in the map is 2·m̂/R̄₀, with R̄₀ the
     loop at zero queue. With R̄₀ = 10.2–11.8 ms (§43b) it is 1.33–1.54 at c2, inside §8.4's 1.1–1.8.
   - ProbeRtt occupancy 0.021 of c2 ticks, 0.013–0.015 at c8; W1r2 predicted 1.96 %. The window sits below
     the pipe (148 kB) on 0.022 of c2 ticks, so at 250 ms resolution ProbeRtt accounts for all of it.
3. **Provenance.** As §8.4's table, with two corrections:
   - **`≤` is cited, not a deviation (checked here from the sources).** Linux v4.9 `net/ipv4/tcp_bbr.c:707`:
     `(rs->rtt_us <= bbr->min_rtt_us || filter_expired)`. draft-cardwell-iccrg-bbr-congestion-control-00,
     `BBRUpdateRTprop()`: `packet.rtt <= BBR.RTprop or BBR.rtprop_expired`. Linux mainline
     `tcp_bbr.c:959–960`: `rs->rtt_us < bbr->min_rtt_us || (filter_expired && !rs->is_ack_delayed)`.
     So Linux 4.9 and the -00 draft are `≤`, and Linux master is `<` (v3's draft too, by W1r2's quote). The
     change point between 4.9 and master was not identified (the v6.6 fetch failed). `paper-p2` §2.2's "a
     deviation from both cited BBR versions" is wrong for v1 as first published. Its open item O2 is answered
     for 4.9 and master only. The code comment "v1 `bbr_update_min_rtt`" is right once it names the kernel
     version.
   - A: the port's, unmeasured. R = 1: declared. f = 0.75: the port's.
4. **Status: PLAN.**
   - Docs, now: the provenance cell for `≤` ("v1 as in Linux 4.9 and the -00 draft; mainline moved to `<`");
     the §8.4 box's sign and the W1r2 transcription land with the gate merge (`paper-p2` §3.3, §3.4), because
     main's code is still the strict lifetime form.
   - Docs, now: §8.4's gauge sentence reads "the margin is 2·m̂/R̄₀; `2·m̂/qsr` reads it only while the window
     does not bind".
   - Gauge owed: A and A/W on `[QCC]`. **Prediction:** A/W p50 0.1–0.3 on c2 and c8, as fitted above.
   - The c2 shortfall (R4/BASE 0.988, n = 3, not scored, on the gate head) is not attributed. The law's own
     account of it is C_R: 0.88–1.05 % with the 200 ms timer, and 0.13–0.23 % predicted for the one-round form
     (W1r2 §2's table). So on the gate head C_R leaves about 1 % unexplained. That is a pointer for the
     other worker, not a fit.
   - VM: the R4-against-B guard of §17.5 (registered).
5. **How to verify.**
   - Exists (gate tree): `tied_min_rtt_samples_keep_the_filter_fresh_under_le_and_would_fire_probe_rtt_under_lt`,
     `probe_rtt_fires_only_on_an_expired_min_filter`, `bbr_rs_min_rtt_never_reads_below_the_path`,
     `bbr_rs_min_rtt_follows_a_path_rtt_rise`.
   - ~~**Owed, red today on the gate tree:** `window_is_model_plus_gauged_ack_height`: on a scripted pair, assert
     `window() − max(4 MTU, 2·b̂·m̂)` equals the printed A exactly in ProbeBw. Red because A is not printed.~~
     **After review (2026-12-01):** red for a missing field, and false in recovery, where `window()` = min(cwnd, recovery
     window). Rewritten as a **spec for the gauge**: once A is published, assert on a scripted pair, in
     ProbeBw and outside recovery, that the controller's cwnd target equals max(4 MTU, 2·b̂·m̂) + A to the
     byte. Not red-first; a pin.
   - Anchors: b̂ = 12.5 MB/s, m̂ = 8 ms, A = 0 gives W = 200 000 B; ProbeRtt gives 75 000 B.
   - No dial enters; the source pin is that `bbr_rs.rs` names no hint, δ or ρ. N: per connection.
   - Clamps: 4 MTU (bind gauge owed; it binds only at call rates), the 10 s window (gauge: age of the sample
     that set m̂), the sampler's interval floor max(m̂, 1 ms).
   - Execution witness: `qm=` occupancy with R above 0 on rows longer than 10 s.
6. **Falsifier.** m̂ below the path floor minus jitter depth on any row (the claim r_e ≥ RTprop fails). Or a
   window-bound row where m̂ rises across consecutive ProbeRtt exits (the drain does not hold the ratchet).
   Or A/W above 0.5 at the median (then the "model" is mostly the unprovenanced term).
7. **Cost and order.** Docs now. The gauge: a `[QCC]` field on the gate tree after plan 69. Promotion: VM,
   then the owner. **For the coordinator's note:** laws that want this m̂ as their floor (E03 option (c),
   S01, the packing flush of `hint-keyed-continuous.md`, a kept Copa arm) get it only under
   `RWM_QUIC_CC=bbr_rs`, on the packet-build origin, and with a window-to-window spread that read ±25 % on
   the round-1 rows (where expiry installs a loaded sample; the gate head's one-round exit may read tighter,
   not checked). They need a `depends_on` edge on K10's promotion and a measured x₀ (clocks.md §1).

## K11: quinn datagram send buffer

1. **Triage.**
   - Root: no estimator. It is the queue every other row fails to see.
   - Covered: paper §6.8 (the hand-off reserve, revision 4, "proposed, not shipped"); `sender-queue-law.md`
     (derivation, gauges, tests §7, revision 5 in §10); `reg-handoff-gate.md` (plans 68–68v, the plan 69
     registration in §17).
   - Three knobs: the gate is what moves the queue into the intake where the three-knob wait limit can price
     it. Not replaced; a prerequisite.
   - **ADR-0084: not edited by the gate tree.** `poll_armed(tx_paused, gate_paused)` ORs the gate's own pause
     into the poll and leaves `tx_paused = reliable && …` (ledger F02, frozen) as it is. The gate's behaviour
     at ρ < 1 (a source pause where today there is none) is Q-S11: not run, plan only.
2. **Sentence and formula.** *Hand quinn no more than its pacer can send before the sender looks again.*

   ```text
   shipped:  B_i ← B_i + staged ;  while bytes(B_i) > 4 MiB: drop the oldest
   rev 4:    hand a first send to leg i  ⇔  B_i < β_i ,   β_i = 1.25·(cwnd_i/srtt_i)·L_i/s_i ,   L_i = τ̂_o + ℓ̂_o + τ̂_p + ℓ̂_p
   rev 5:    β_i = min( 1.25·(W_i/srtt_i)·L_i , (W_i − F_i)⁺ + 1.25·ẋ_i·L_i )/s_i        (proposed, not built)
   ```

   Shape check.
   - Rev 4: units datagrams; per leg; no dial; rises with cwnd and the waits, falls with srtt (§6.8 "Shape").
   - **The shipped bound has the wrong order in N (new).** It is 4 MiB per path, order 0. What can enter it is
     the pooled store, N·2 048 datagrams, order 1. At N = 1: 2 048 × 1 233 B = 2.5 MB, below 4 MiB, so it
     cannot bind. At N = 2: 5.05 MB, above it, so it can, when about 3 400 of the 4 096 sit on one leg.
   - Post hoc: `full` = 0 on 48 of 48 rows, so no drop happened. The least free space is 1.71–1.85 MB at c2,
     0.70 MB on c8 BASE and ~~**0.33 MB on c8 CAND: the buffer reached 92 % of its bound** (B max 3 134)~~.
     **After review (2026-12-01):** 92 % is one tick of one row, at t = 10.3 s (the store step, before this doc's own t ≥ 12 s
     window). The other c8 rows peak at 76–83 % (`k_rev.out`). The margin is real but it is a transient at
     the store step, not a standing level.
   - When it binds it drops the oldest datagram, which is the one the receiver's frontier is waiting for.
3. **Provenance.** 4 MiB: a resource bound with no stated provenance. Rev 4's symbols: §6.8's table (R_i
   cited RFC 9002 §7.7; the four latency terms measured). **Still assumed or argued:** rev 5's N on the ack
   clock and its growth term ("argued, the owner's call"); the bucket-capacity term for bursts ("this
   revision does not choose"); the §8.4 amendment that lets β read the window (accepted only behind a
   default-off arm, Q-S10).
4. **Status: PLAN.** Rev 4 is derived on paper as proposed, but two of its symbols are open choices, so it is
   not DERIVED by this brief's rule.
   - Plan 69 is running on `gate-step2` (= `handoff-gate` `43a70ae8` merged with main `3906ac6f`). Its
     predictions are registered in `reg-handoff-gate.md` §17.3 (G1 FAIL on CPU, G2 PASS, in-order delay G/B
     0.08–0.20 at c2 and 0.01–0.06 at c8). None is restated or changed here.
   - Rev 5 has evidence against it as drafted: `ack_bind` 0.89–0.93 on the bursty cells of 68t, where the
     gate already has the shortest tail. It stays a proposal.
   - **Order hazard (from F.md, repeated because it is this row's):** the gate empties quinn's queue, so
     Copa's `min_rtt` falls about tenfold at c2, the store cap leaves its pin and starts acting on over-read
     inputs, and Copa's cwnd leaves its clamp (K01's prediction). The gate ships with the store at N·P and
     `store_pin` gauged, or after F01.
   - Paper §6.8 must be on main before any merge (it is, as "proposed, not shipped").
5. **How to verify.**
   - On the gate tree: `fs_over` = 0 (the bound holds at admission), `hand_bind` > 0 (it executes),
     `reopen_i` ≤ L_i, `starve_i`, `tau_floor_bind`; the tests of `sender-queue-law.md` §7 and §10.
   - **On main today the clamp does have a gauge:** `dgq<i>[… full= … sp=]` under `RWM_DIAG`
     (`net/diag.rs:745–784`): `full` counts hand-offs that entered a byte-full queue (the eviction
     predicate), `sp` is the free space. The ledger's "no bind (drop) gauge on main" and `gauge: no` are wrong.
   - ~~**Red today, a bound on the debt:** `send_buffer_bound_scales_with_the_store`. Assert N·P·s ≤ the
     buffer bound at N = 1 and N = 2. Main: 2.53 MB ≤ 4.19 MB passes, 5.05 MB ≤ 4.19 MB fails.~~
     **After review (2026-12-01):** that is arithmetic on two constants and stays red under the gate, which does not change
     either. It is a **shape finding**, recorded with its gauge (`full=`, 0 on 48 rows). The test that the
     gate does turn green is the existing one: B_i ≤ β_i + exempt at admission (`fs_over` = 0).
   - Anchors for β (§6.8's size table): c2 ≈ 54, c8 ≈ 61 and ≈ 12, c1s ≈ 920.
   - Dials: β reads none; bit-identical across the presets ± 2 % and across ρ.
   - Execution witness: `gate=on` and `hand_bind` > 0 on every G row (§17.1).
6. **Falsifier.** The registered ones (§17.5). For the shape finding: a stored N = 2 row with `full` > 0 would
   promote it from a margin to a measured bind.
7. **Cost and order.** VM running. Then the G2 merge (default off), then the owner's call on the default.
   K04, K08 and K12 ride it. K05's load term needs it on the default path.

## K12: hand-off gate owner wait τ_o (gate tree `43a70ae8`, not on main)

The defect is in the ledger already. This block adds the formula, two findings and the plan.

1. **Triage.** Root input: the owner's republish-timer waits, through a cumulative histogram with two
   buckets per octave. Covered: `reg-handoff-gate.md` §11.2(b), §16; node `model-defect-tau-o-quantized`.
   Three knobs: no. ADR-0084: no.
2. **Sentence and formula.** *τ̂_o is the p99, over the last second, of how long the owner's republish timer
   really waited; L is a worst case, so the reading may not fall below that p99.*

   ```text
   bucket k = 2e + h  holds  [ 2^e·(1 + h/2) , 2^e·(1.5 + h/2) ) ns          (WorkHist::bucket)
   shipped reading:  2^((k+1)/2)   =  1.414·2^e  (h = 0) ,  2·2^e  (h = 1)    (WorkHist::upper_ns)
   true bucket top:  2^e·(3 + h)/2 =  1.5·2^e    (h = 0) ,  2·2^e  (h = 1)
   ```

   Shape check.
   - Even buckets report 5.7 % below their own top, so the reading can be below a sample it stands for.
   - **The same readout feeds ℓ̂_o** (`HistRoll` for both, `hoff_gate.rs:193–215`). The ledger names τ̂_o only.
   - **L mixes two statistics (new).** τ̂_p and ℓ̂_p are exact nearest-rank p99s over a 1 s roll of samples
     (`Roll::p99_s`). τ̂_o and ℓ̂_o are bucket edges. One sentence ("the realized p99"), two estimators.
   - **The edge fix does not cure the degeneracy.** The true top of bucket 42 is 3.146 ms, so on the 68v rows
     the fixed reading is 3.146 ms on 27 of 27 rows: still a constant. Only a finer estimator moves.
   - Sensitivity: ∂ln β/∂ln τ̂_o = τ̂_o/L ≈ 0.47 at L = 6.3 ms. A bucket 1.5× wide puts up to 24 % into β.
3. **Provenance.** The √2 spacing: none (it is the work histogram's gauge resolution, reused inside a law).
   The 1 s roll: declared. The 1 ms floor: cited (`VIEW_REFRESH`, tokio's timer resolution), with its gauge
   `tau_floor_bind`.
4. **Status: PLAN.**
   - Step 1 (after plan 69; the candidate is frozen for it): the bound test below, and the true top. This
     makes the reading conservative. It raises τ̂_o by 6 % on even buckets (β by about 3 %).
   - Step 2, a pick: (a) the owner keeps its own 1 s roll of timer waits (at most about 1 000 per second) and
     publishes the exact p99, the estimator τ̂_p already uses; or (b) finer buckets. (a) leaves one estimator
     in L. **Prediction, written now:** the exact τ̂_o reads within [2.10, 3.15) ms on the 68v cells and
     within ±0.7 ms of the same row's τ̂_p (2.0–3.7 ms p99, `q8_out.txt`), because both are the same runtime
     timer; against today's 2.966 ms, L moves by −0.87 to +0.18 ms and β by −14 % to +3 %.
   - No new VM stage: the reading rides the next gate-lane session as a reported field.
5. **How to verify.**
   - **Red today (gate tree):** `hist_p99_is_not_below_its_samples`. Record 100 waits of 3.1 ms. Assert the
     reading ≥ 3.1 ms. Today: 2.966 ms.
   - After step 2(a): 100 waits of 2.2 ms read 2.2 ms ± 1 µs (today 2.966; after step 1 alone 3.146).
   - N = 1 and N = 2: path 1's waits change no bit of path 0's τ̂_o (per-path histograms).
   - No dial enters; the deny-list test in `hoff_gate_tests` covers it.
   - Gauges: `tau_floor_bind` (exists); the count of distinct τ̂_o values per row (1 on every 68v row today;
     above 3 predicted after step 2).
   - Execution witness: `owner_timer_wakes` > 0 on the row.
6. **Falsifier.** After step 2(a), τ̂_o still takes one value on every row (then the wait really is constant
   and the quantizer was not what pinned it). Or τ̂_o and τ̂_p differing by more than 2× on one runtime.
7. **Cost and order.** A small engine change on the gate tree, after plan 69. Rides K11. Not on main.

---

## Order across the group

1. **Docs, now, no code.** A.4 (K05, `paper-p2` §3.1). The `≤` provenance and the margin-gauge sentence
   (K10). §5.7's temperature sentence (K06). The ledger and paper lines of the last section.
2. **Host tests, no behaviour** (each red today, recorded as a bound on known debt): K01's detector test,
   K05's two tests, K11's N-order test.
3. **Gate lane, after plan 69:** K12's bound test and estimator; the A gauge (K10); then the G2 merge brings
   K11, K04's predicate and K08's deletion to main default-off, with the W1r2 transcription.
4. **E15's fix** (after the freeze), then **K05's load term** on B/x.
5. **The A/B pick for Copa's readers** (W3's Ŵ or the gate's B, β), then K01–K03 deleted reader by reader.
6. **K07, then K06:** off-Bulk N = 2 batteries, last, on honest costs.
7. **K09 closes with K10's promotion** (the registered R4-against-B guard, then the owner).

## Where this contradicts the ledger, the paper or a derivation doc

1. **K01 lacks `PINNED(c2)`.** The cwnd sits at MAX_CWND on 0.78–0.81 of c2 ticks (threshold 0.5), ~~and the
   clamp has no gauge~~. At c8 "inflated by the anchor floor" covers only 13–21 % of ticks; ~~the rest is the
   detector's ratchet~~. **After review (2026-12-01):** the pin is absorbing (1.000 from t = 30 s on all 24 rows); `scw=` exists since
   `c207e000`; what lifts c8's cwnd above the floor is open.
2. ~~**K03: "the floor can exceed the cap" is false** (0.85·bdp < bdp + 2/δ, same anchor, same update).~~
   **After review (2026-12-01):** withdrawn; the ledger's sentence stands (the floor is applied per ack, the cap per SRTT).
3. **K04's reach and fix direction.**
   - `Scheduler::spare_capacity` filters on `p.active` only (`scheduler/mod.rs:568`), and `place_symbol`
     prices every live leg. The `available() > 0` filter runs only on the ρ < 1 picks (ADR-0084 C1) and two
     gauges. So "reach: default (repair cap, placement set)" is half right, and paper §11.3's row "placement
     picks and `spare_capacity()` keep the cwnd-saturation-filtered `active_paths()`" is stale.
   - The fix direction cites the B/β form that paper §6.8 revision 4 withdrew.
   - ~~E15's fix alone leaves spare ≈ 3.9 at saturated c2.~~ The row needs the form changed, not the input.
     **After review (2026-12-01):** with an honest count the ratio binds before the cwnd latches (below 1 on 45–78 % of ticks at
     12–20 s) and reads the constant 3.883 after it.
4. **K05 `depends_on: [E15]` is too short.** ~~With I honest the load term reads 43 ms in both arms against 95
   and 185 ms.~~ It needs K01 (W) and K11 (B) too. ~~And the dead-leg clamp is not just stepped: it is
   non-monotone, and it prices nothing at Realtime.~~ **After review (2026-12-01):** the dead-leg branch is unreachable (ε̂ stops
   at 0.9999999999999994), so the 10.0 is dead code and the live burden is unbounded; the ledger's `clamp:`
   line should say so. And ε̂ itself is a dishonest input (0 on 87 % of c2 ticks against 0.0253), for K05 and
   K07.
5. **K06 (a hypothesis, not a contradiction):** under a substrate that holds the queue in the sender, T may
   also carry the split between legs, because neither ŵ nor the load term sees that queue. If the host cell
   confirms it, K06 depends on K05's load term in substance. The c7 argmin result predates ADR-0073 and
   proves nothing about the wire base.
6. **K08's reach** is `RWM_XPATH_REPAIR` **and** the generation seat.
7. **K09's c2 regime** ("180–600 kB against 125 kB, never binds"): on the 12 bbr48b BASE rows at t ≥ 12 s
   the window is 0.97–2.17 MB and binds (wire RTT = W/L within 1 %, B p50 934). The ledger's figure is from
   other sessions (`w1-who-limits.md` §2). Also `derivation: cited` covers the collapse only; the bloat is
   not derived.
8a. **After review (2026-12-01):** **K06:** the ledger's "2.1–4.1× too hot" is true only on a queue-free ref; on the full-store
   rows it is about 19× at c2, with a 5× spread across row sets and 7× across c8's legs (the review's run).
   The row's verdict should name the spread, not a factor.
8. **K10 and `paper-p2` §2.2:** `≤` is the sign of Linux 4.9 and the -00 draft; master is `<`. So it is not
   "a deviation from both". Also §8.4's "loop margin 2·m̂/qsr" cannot read the margin on a window-bound leg.
9. **K11 `gauge: no` and "no bind (drop) gauge on main":** `dgq full=` and `sp=` exist under `RWM_DIAG`.
   New: the bound is order 0 in N against an order-1 store, and ~~c8 under `bbr_rs` came within 8 % of it~~
   one c8 row touched 92 % for one tick at the store step; the others peak at 76–83 %.
10. **K12** names τ̂_o only; ℓ̂_o reads the same edge. Its proposed fix (the true top) leaves the 68v reading a
    constant, 3.146 ms.
11. **Three knobs against paper §6.8:** the toy's repair clamp is the ratio form with an honest count; the
    engine's proposed clamp is the last-turn predicate. One sentence, two laws.
