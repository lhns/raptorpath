# clocks: E01, E03, E11 derived as one set

Group `clocks`, ledger rows E01 (app-echo RTT EWMA), E03 (Copa min_rtt), E11 (pooled recovery srtt).
Docs and light Python only. No engine change, no cargo, no VM. Code line numbers are on main `b6e52b84`
(the ledger's base is `cbe2be3f`, so its `loc` lines have drifted).

Scripts and outputs: `ledger-plan\clocks-work\scripts\` (`clocks_check.py`, `clocks_check_c1.py`,
`floor_check.py`, `minfloor_loop.py`, `ewma_anchor.py`, each with its `.out`). Stored data read: `docs/l1-raw/bbr48b/c2c8-diag-qcc.tgz` (c2 and c8,
12 rows per arm, BASE = quinn BBR, CAND = `bbr_rs` branch build `e5d7ffbd`) and the c1 rows of
`bbr48b/diag-ld-full.tgz`. **Every number from those logs is post hoc.**
~~Two results are new here and unreviewed: E01's sample-rate finding and E03's closed-loop map.~~

**Revised 2026-12-01 after an independent review** (its scripts: `scratchpad\review-clocks`; re-run here, outputs in
`clocks-work\review-runs\`; every number of the review reproduced). Each row carries an "After review" note.
Withdrawn text is struck through and left in place. Added scripts: `ewma_anchor2.py`, `depth_fit.py` (with
`.out`); added data: `docs/l1-raw/s56/rep56-diag-ld.tgz` (the static-pool sweep, post hoc like the rest).
In short: E01's finding stands as a measured fact but not as a provenance gap, and its first formula and test
were wrong; E03's map stands only where the rate over-reads, its "not fixed by fixing E04" is unproven, and
its lower branch was mis-stated; E11 stands, with one step that does not need the frozen site.

## 0. Result in short

| row | status | next action | how it is verified |
|---|---|---|---|
| E01 | verdict split DERIVED (already ruled, §55 Erratum 1); ~~a new shape defect found, PLAN~~ a measured fact (the clock remembers 7.5 samples), an open question in the RFCs it cites, PLAN | docs: ledger and paper name the clock per consumer. Then an observation-only gauge of a rate-invariant smoothed clock beside today's | ~~red test: the smoothed value must not depend on the sample rate (today it does, by 100×)~~ a test bounded against RFC 6298's own one-sample-per-round-trip sequence (E01 item 5) |
| E03 | PLAN | ~~a closed-loop host test of the min filter inside the cap law (prediction below)~~ the same host test, wired through `bdp_anchor`, with predictions per rate model; the statistic waits on M1; ships with F01 and E04 | ~~red test: a queue standing longer than 10 s must not raise the floor (today it does)~~ that test is red for a missing input, not for the map; the test that decides the design is a route increase while the store is at cap (E03 item 5) |
| E11 | DERIVED on paper (`perleg-clock-paper.md`); engine step blocked, except the cooldown re-key (E11, after review) | ~~none buildable now~~ the one-rule arming sits on an ADR-0084 site (frozen); a per-leg cooldown at every ρ does not | red tests 1, 2 of that doc (N-continuity, locality), `supp_dom = 0` |

**The one idea.** A clock is an origin and a statistic. Two origins exist (the placement stamp, quinn's
packet build) and three statistics matter (smoothed, queue-free floor, dispersion). The ledger's E01 defect is
not the estimator: it is that consumers which need the floor read the smoothed value, and that one consumer
set reads a max over paths. E03's defect is different in kind: under the shipped cap law, a windowed minimum of the loop
that this law fills has no stable honest fixed point (§2, E03). *(After review: shown where the rate
over-reads and on legs whose queue does not drain within the window; not shown for an honest rate.)*

## 1. The set of clocks

**Decomposition** of one echo sample on path j (the report returns on j):

```text
   e_j  =  τ_j  +  W_j  +  x_j
           pre-wire dwell     wire round trip      the rest: receiver ingest, report wait, sender ingest
           (quinn send        (quinn's clock:
            buffer, pacer)     propagation + network queue)
```

Post-hoc check per `[DIAG]` tick, τ by Little (`(hand − tx)/tx rate`), median of per-row medians of
`e − W − τ` (`clocks_check.out`): c2 0.4 / −2.9 ms (BASE / `bbr_rs`), c8 −1.3 / 3.2 ms (p0) and 4.0 / 3.1 ms
(p1), c1s 2.7 / 3.7 ms, **c1d 13.5–17 ms** (unlocated, as wire-clock §2.2 found). wire-clock §2.2's c2
residuals (7 and 33 ms) are differences of medians; ~~per tick they are ≈ 0.~~ *After review: ≈ 0 holds for the
median only. Per tick the residual spreads −27 / +26 ms (p05 / p95) at c2 quinn-BBR and −44 / +43 ms under
`bbr_rs`; |residual| ≤ 4 ms on 2–42 % of ticks (`review-runs\rev.out`). The identity is a statement about
medians; tick to tick, W and τ trade against each other (W is smoothed, τ is a Little estimate over 0.25 s).*

**The clocks** (per path j, never pooled):

| name | origin | statistic | physical quantity | honest estimator today |
|---|---|---|---|---|
| **L_j**, loop clock | placement stamp | smoothed | time from placing a symbol on j to ingesting the report that shows it; holds the sender's own queue | `est.rtt()` of path j (E01), with the §2 caveat (it is the latest sample, not a smoothed one) |
| l_j | placement | latest sample | same, one sample | not exposed; `est.rtt()` is within its own memory of it: a time constant of 7.5 samples, 0.09 ms (c1s) to 4.5 ms (c8 slow leg) |
| v_j | placement | dispersion at a time lag | spread of the loop over one loop | none in a law. `tlag_us` (paper §7.4's σ̂_Δ(τ)) is a gauge and missed its stability bar; `sig_us` is per-sample, so not it |
| **F_j**, loop floor | placement | queue-free | the loop with no queue anywhere; "RTprop" on the store's own clock | **none on main.** Truth reference: §60's floor arms (c2 8.68 ms; c8 8.79 / 37.36 ms) |
| **W_j**, wire clock | packet build | smoothed | network round trip with the network queue, without the sender's buffer | quinn's smoothed path RTT, the `wire_rtt` mirror (E05, verdict OK); W^rx on the receiving endpoint |
| P_j, wire floor | packet build | queue-free | propagation | `bbr_rs` m̂ on branch `bbrrs-r3/r4` only (10 s window with ProbeRtt). Main's `bbr_rs.rs:736` and quinn BBR install quinn's lifetime `rtt.min()`, which latches low and never expires |

Relations: `L = τ + W + x`; `F = P + x₀` (x₀ the echo-minus-wire offset at zero load); own queue time `= L − F`.

**Three checks that pick the clock for a law** (the shape check, before any number):

1. **Age test.** A clock compared against an age must start at the age's origin and be the age's own path.
   Every sender-side age runs from the placement or retransmit stamp, so those laws read L of the flight's path.
2. **Count test.** A clock multiplied by a rate into a count must sit on the clock that releases that count.
   The store counts seqs from placement to "reported received", so its floor is F (placement origin), not P.
   quinn's window counts packets from packet build to ACK, so its floor is P.
3. **Feedback test.** A statistic that the reading law's own actuator moves may not push the actuator the
   same way. L fails it for any law that sizes a queue; a windowed minimum fails it too (E03) *(after review:
   on a leg whose queue does not drain within the window)*.

Post hoc, the floors on the two origins agree within about 1–2 ms on the measured cells: c2 `bbr_rs` m̂ 7.8 ms
against F 8.68; c8 8.3 / 39.4 against 8.79 / 37.36; c1d echo 10 s minimum 2.8 ms against a 2–3 ms wire RTT
(different sessions and binaries, so the gap is a bound on x₀, not a measurement of it). So **c1d separates
L from W (21 ms against 2 ms), not F from P**: its 13–17 ms is an at-load term that drains within 10 s.

## 2. The rows

### E01: app-echo RTT EWMA (`est.rtt()`)

1. **Triage.**
   - Root input: echo samples `now − echo_send_timestamp_us`, credited to the path the `WindowAck` arrived on
     (`control_msg.rs:291–298`, `:504–572`). The echo key is the placement stamp, the same stamp the ages use.
   - Covered: status §55 Erratum 1 (the verdict split by consumer), `wire-clock.md` on tag
     `archive/wire-clock-derive` (§1–§2, the measurand), `raptorpath/docs/derivations/w3-per-leg-state.md` §1.2
     (the duplicate E02; one `LegState.s`, built on `perleg-phase-a`). None covers the sample-rate finding below.
   - Three knobs: not replaced. Its R (`srtt + max(4·rttvar, g) + ack_delay_max`) and ô (`srtt − RTprop/2`)
     read this same clock and F; it samples per RFC 6298 with Karn's rule, which the engine does not.
   - ADR-0084: not touched.
2. **Sentence and formula.** The sentence: *L_j is the smoothed loop of path j: the average, over about the
   last eight loops, of the time from placing a symbol on j to ingesting the report that echoes it.*

   ```text
   shipped:      s ← s + (e − s)/8                        per sample; the first sample replaces the 50 ms seed
   first draft:  s ← s + (1 − (7/8)^(Δt/s))·(e − s)       WITHDRAWN after review: 7–15 % off RFC 6298 in a step
   after review: s ← s + (1 − (7/8)^(Δt/e))·(e − s)       Δt = time since the previous sample, e = this sample
   ```

   Shape check.
   - Units: seconds, both. Order in N: 0, both (per path).
   - **Order in the sample rate λ_e: the shipped memory is ~~8/λ_e~~ 7.49/λ_e seconds (the time constant,
     1/ln(8/7) samples), order −1; the sentence needs order 0.**
     Measured (`sig_us=…/n` counts samples at the feed site): 8 170 /s at c2, 1 650 /s on c8's slow leg,
     46 000 /s at c1d, 80 000 /s at c1s. ~~So the memory is 0.98 ms at c2 and 0.1 ms at c1s~~ So the time
     constant is 0.09 ms at c1s, 0.16 ms at c1d, 0.92 ms at c2 and **4.5 ms on c8's slow leg**:
     **0.004–0.02 of one loop** on every stored row, ~~where the citation implies eight loops~~ where one
     sample per round trip would give 7.5 loops.
   - ~~The second form is the first at one sample per loop (Δt = s gives a gain of exactly 1/8). While s is
     constant, k samples inside one loop compose to exactly the same 7/8 decay per loop; while s moves (s is
     in the exponent) the values at 10 and at 10 000 samples per second agree within 1 % (`ewma_anchor.out`).
     After an idle gap Δt ≫ s the gain goes to 1, consistent with owner decision 4 (reseed on revival).~~
     *After review:* the first draft agreed with itself across sample rates but not with RFC 6298: +10 % in an
     up-step and +15 % in a down-step (`ewma_anchor2.out`). With the **sample** in the exponent, k samples
     spaced Δt inside one round trip e compose to exactly 7/8, so the form reproduces RFC 6298's
     one-sample-per-round-trip sequence at any sample rate (error 0.0 % at 10 /s and at 1 000 /s, both steps).
     Three properties to know before anyone builds it:
     - **After idle the gain is above 1/8** (`1 − (7/8)^(Δt/e)`). One 2 s outlier after a 5 s gap takes s from
       20 to 582 ms, and it is back within 1 % after 1.19 s (RFC at one sample per round trip: 267.5 ms and
       1.08 s; shipped: 267.5 ms and 54 samples, or 69 counted from the full 1.98 s amplitude as the review does). The first draft read 2 000 ms and was still at 70 ms after
       15 s. So "reseed after idle" is a risk as well as a feature; the test in item 5 bounds it.
     - **It weights short loops more**, as one sample per round trip does: a loop alternating 100 / 300 ms
       settles at 150 ms, not at the time-mean 200 ms.
     - It reads no dial, no N and no other path.
   - Consequence: C01's `max(SRTT_j, EWMA_j)` is two copies of ~~the latest sample~~ a 7.5-sample average.
     ~~What is missing from RFC 9002's `max(smoothed, latest)` is the **smoothed** term, not the latest one
     (Erratum 1 read it the other way round).~~ *After review: withdrawn.* RFC 9002 §5.1 and §5.3 apply the
     same unscaled 1/8 per ACK frame and say of it: "doing so might result in inadequate history in
     smoothed_rtt and rttvar. Ensuring that RTT estimates retain sufficient history is an open research
     question." So the engine's term is RFC 9002's smoothed term as specified; Erratum 1's reading (a
     duplicate where RFC 9002 has `latest`) stands. The paper already found the per-sample effect for σ
     (§7.4, "Dispersion": a lag of one sample is a lag of 1/rate seconds) but not for SRTT.
3. **Provenance.**
   - `e`: measured (echo, origin checked in code by Erratum 1 and `perleg-clock-paper.md` §2).
   - gain 1/8: cited, RFC 6298 §2. For many samples per round trip the texts are (all three checked):
     RFC 6298 §3, "when multiple samples are taken per RTT, the alpha and beta defined in Section 2 may keep
     an inadequate RTT history. A method for changing these constants is currently an open research
     question"; RFC 9002 §5.1, the same caution with the 1/8 kept per ACK frame; RFC 7323 Appendix G, one
     answer (alpha' = alpha / ExpectedSamples). ~~The shipped use has no provenance at 10³–10⁵ samples per
     second.~~ *After review:* the shipped use follows RFC 9002's practice, so the gain is cited; what has no
     provenance is the claim that this clock is "smoothed over round trips".
   - Δt: measured. `(7/8)`: the same citation. The sample in the exponent: derived (it is what makes the
     form equal RFC 6298's sequence), checked in `ewma_anchor2.out`.
   - seed 50 ms (`estimator.rs:281`): a constructor constant, replaced by the first sample **only under the
     default `RWM_MSTAR_ANCHOR=1`**; with the gate off the first sample is blended into the 50 ms (w3 §1.2).
     It has no provenance and needs none if no law reads it; E10 does read it (ledger, DEGENERATE). Gauge
     owed: reads before the first sample.
4. **Status.**
   - **Verdict split: DERIVED** (Erratum 1, completed in §3 below). L_j is honest for age-origin laws and
     dishonest wherever a floor is needed. It is also inflated by the store defect: an honest reading of a
     defective plant.
   - **Sample-rate form: ~~formula DERIVED here~~ a candidate form (after review: it answers a question the
     cited RFCs leave open, so it is a proposal, not a derivation of what the law must be); whether it matters
     is PLAN.**
     - Step 1, engine, observation only (rides `place-per-leg-relocate`): compute `s8` (the sentence's form)
       and keep the newest sample `l` beside `s`; print `s8/s` on `[LEG]`; count, read-only like `mp_thr_pure`,
       the C01 judgements whose outcome differs under `9/8·max(s8, l)`.
     - **Prediction, written now.** c2 and c1s: fewer than 1 % of time-channel judgements differ (the loop is
       steady inside a row). c8: per leg, ~~10–35 %~~ 6–27 % of ticks have `s8 > 9/8·s`, so the threshold is
       higher there and the differing judgements are ~~all "not ripe yet"; none turns ripe earlier, because
       `max(s8, l) ≥ l`~~ mostly "not ripe yet". *After review: "none earlier" is not strict.* `s8 < s/1.125`
       on 6–46 % of ticks; there `max(s8, l)` reads l, and l equals today's s only to within the filter's
       7.5-sample lag, so a judgement can turn ripe earlier by that lag. The gauge counts both directions.
       Post-hoc proxy behind the bands (0.25 s ticks of the logged EWMA, coarse), for the after-review form
       (`ewma_anchor2.out`): share of ticks with `s8/s > 1.125` is 0.000 / 0.002 at c2, 0.12 / 0.22 at c8
       quinn-BBR p0 / p1, 0.06 / 0.27 under `bbr_rs`; share below 1/1.125 is 0.06 / 0.08, 0.22 / 0.46,
       0.09 / 0.34. ~~0.000 / 0.008 at c2, 0.14 / 0.34 at c8 quinn-BBR p0 / p1, 0.10 / 0.35 under `bbr_rs`
       (`floor_check.out`)~~ (those were the first draft's form).
     - Step 2 only if step 1 shows more than 1 % differing judgements at c8: a registered arm (guard v2 cells
       c2 and c8 at 600 MB plus the off-Bulk Auto stage, 6 + 6 rows). Predicted: duplicates and
       retransmits/GB at or below main's row range, `y` (young fires) below it.
5. **How to verify.**
   - ~~**Red today:** `smoothed_loop_is_rate_invariant`. The loop steps 100 → 200 ms at t = 0. Drive it once
     with a sample every 100 ms and once with a sample every 1 ms. Assert, for both drives, at wall times
     0.2 / 0.8 / 1.6 s: **121.4 / 155.6 / 176.6 ms, each ± 1 %** (the form's values, `ewma_anchor.out`; the two
     drives differ by at most 0.9 ms). Today the drives read 123.4 against 200.0 ms at 0.2 s.~~
     *After review: withdrawn.* Those anchors were the proposed form's own outputs, so the test pinned the
     code to the model (the store-cap lesson in CLAUDE.md). The reference must come from outside the form.
   - **Red today, rewritten:** `smoothed_loop_matches_rfc6298_at_any_sample_rate`. The reference is RFC 6298
     §2 run at one sample per true round trip, computed in the test from the RFC's two lines, not from the
     engine's function. Each case is driven twice (a sample every 100 ms and every 1 ms); both drives must sit
     within ± 1 % of the reference **and** of each other, at wall times 0.2 / 0.8 / 1.6 s:
     - up-step 100 → 200 ms: **112.50 / 141.38 / 165.64 ms**. Main's 1 ms drive reads 200.00 at all three
       (+78 %); the first draft's form reads 121.4 / 155.6 / 176.6 (+10 %) and is red too.
     - down-step 200 → 100 ms: **176.56 / 134.36 / 111.81 ms**. Main's 1 ms drive reads 100.00 (−43 %); the
       first draft's form reads 125.0 at 1.6 s (+15 %).
     - outlier after idle: steady 20 ms, a 5 s gap, one 2 s sample, then 20 ms samples every 1 ms. Bound: s
       is within 1 % of 20 ms by t = 1.5 s (the RFC sequence needs 1.08 s; the after-review form 1.19 s; the
       first draft's form is at 1 868 / 1 341 / 686 / 70 ms at 1 / 5 / 10 / 15 s and fails; main passes in
       54 samples). The size of the first excursion (582 ms against RFC's 267.5 ms) is reported, not bounded:
       it is the price of counting idle time, an owner call if the form is ever built.
   - Absolute anchors: a constant 206 ms loop reads 206 000 µs at any rate (exact). N = 1: one path at 20 ms reads
     20 000 µs. N = 2: (20, 200) ms read 20 000 / 200 000 µs, and feeding path 1 changes no bit of path 0.
   - Dials: the clock takes no δ and no ρ. The preset test is bit-identity at δ = preset·{0.98, 1, 1.02}.
   - Clamps: none. Gauges: cold reads (before the first sample) per path; `s8/s`; judgements that differ,
     counted separately for "later" and "earlier".
   - Execution witness: `sig_us=…/n > 0` per path on the row (counted at the feed site).
6. **Falsifier.** For the split: a cell where an age-origin law does better on W than on L. c1d already
   rejects it post hoc (wire-clock §4.1: a wire threshold sits on its floor and ripens 94–99.8 % self-healing
   holes). For the rate form: step 1 reads under 1 % differing judgements at c8. Then the per-sample gain
   costs nothing, the code stays, and only the citation changes ("the clock is the latest sample").
7. **Cost and order.** Docs now (ledger verdict text, paper §2.1 names L, F, W; rename the variable `rtprop`
   at `emit_source.rs:615`). Step 1 is an observation-only engine change. It waits on nothing. L's inflation
   itself waits on the store fix (F01 with E03, E04).

**After review (2026-12-01), E01.** The row stands with four corrections.
- *The formula.* The first draft's form (s in the exponent) is withdrawn: it is 7–15 % off RFC 6298 in a step
  and latches an outlier after idle for 15 s. The form with the sample in the exponent reproduces RFC 6298
  exactly at any sample rate; it is a candidate, not a derived law.
- *The test.* The red test now bounds both drives against RFC 6298's own sequence and adds a down-step and
  an outlier-after-idle case. Its earlier anchors were the form's own outputs.
- *The numbers.* The memory is a time constant of 7.49 samples: 0.09 ms at c1s up to 4.5 ms on c8's slow leg
  ("0.1–1 ms" was wrong for that leg). The seed claim holds only under the default `RWM_MSTAR_ANCHOR=1`.
  "None turns ripe earlier" was not strict.
- *The provenance.* RFC 6298 §3 and RFC 9002 §5.1 both name short history under many samples per round trip
  an open research question, and RFC 9002 keeps the unscaled 1/8. So E01's gain is cited and matches the RFC
  that C01 cites; the UNDERIVED verdict proposed for it in §5 is withdrawn. What remains is a measured fact
  the ledger should carry (the clock is a 7.5-sample average) and the gauge that says whether it costs
  anything.

### E03: Copa min_rtt (RTprop)

1. **Triage.**
   - Root input: the same echo samples, through a 10 s windowed minimum (`copa.rs:1000–1008`, window `:641`).
   - Covered: measured in `p0-dwell-diag.md` §2.1 and §4; the store law's need restated as a time law in
     `store-law-state.md` §1 (the floor F̂ "has no engine source"; candidate C stands);
     `sampler-design.md` (minimum against median, owner question O1, decided by M1, `m1-plan.md`, not run);
     wire-clock §6.3 (the store's floor is not a recovery clock). ~~No doc states the fixed-point result below.~~
     *After review: wrong.* `store-law.md` §3.3 already derives the drift of a windowed-minimum anchor
     (16–24 ms/min at c2 and c8, 2–4 ms/min at c1d), and its candidate table already says of the min-filtered
     loop time that "the allowance 0.1·Tmin < S, so the map is below 1 at every cap". The ledger's E03 row
     already records that this candidate INFLATES and lists the wire floors.
   - Three knobs: not replaced. It reads RTprop in ô and in the datagram gate, and its Q18 records the same
     limit ("a windowed minimum under a standing queue reads the queue").
   - ADR-0084: not touched.
2. **Sentence and formula.** The sentence: *F_j is the loop a symbol on path j takes with no queue anywhere,
   on the placement clock; it does not move when the sender's own queue moves.*

   ```text
   shipped:   F̂_j  =  min{ e_j(t) : t > now − 10 s }
   ```

   Shape check. Each sample is `e = F + Q(t)` with Q ≥ 0, so `F̂ = F + min_window Q − j`, j the depth of the
   jitter's low tail. It equals F only if the queue empties once per window and there is no jitter. Now close
   the loop with the shipped law that reads it (F01, `cap = (1 + q(δ))·Σ b̂·F̂`), one store-bound path,
   b̂ = κ·b. (This is the shipped multiplicative cap only. The time law of `store-law-state.md` is another
   update with its own uniqueness condition and is not covered.)

   ```text
   loop      =  cap / b                         (Little: the store's population over the link rate)
   F̂_{k+1}  =  (1 + q)·κ·F̂_k  −  j             (one step per 10 s window turnover)
   ```

   The map's slope is (1 + q)·κ > 1, so its fixed point `j / ((1 + q)κ − 1)` is unstable. There are two outcomes
   and neither is the sentence:
   - **`F̂ > j / ((1+q)κ − 1)`: geometric growth to the clamp**, ×(1 + q)κ per window. With an exact rate
     (κ = 1) and no jitter this is ×1.10 per 10 s at Bulk and ×1.05 at Realtime: slow, but unbounded.
   - **Otherwise: collapse onto F − j**, where the cap is `(1 + q)(1 − j/F)` of one BDP. At c2's shape
     (F 10 ms, j 3 ms) that is 0.77 BDP: the store starves the link. ~~This is the ledger's "with honest inputs
     the law undershoots" (F01), derived.~~ *After review: it is not.* The map above scripts the rate. In the
     engine the rate is inside the loop: `max_bw` is a 10 s windowed max of the delivered rate
     (`copa.rs:746 record_delivery`, evicted in `expire_old_samples`), and the cap reads the product
     `bdp_anchor = max_bw·min_rtt` (`copa.rs:1458`). A cap below one BDP lowers the delivered rate, the max
     follows one window later, and the cap falls again: 0.77 → 0.59 → 0.46 → 0.21 BDP at 9 / 11 / 21 / 51 s
     and the floor of 10 symbols by 101 s (`review-runs\e03_rev.out`, "delivered"). That collapse to the
     floor is what the ledger records (F01: 41 → 10 in 3 s on the send-interval sampler), and `store-law.md`
     gives its cause as the law's target, T* = (1 + q)·RTprop below the loop's own floor T₀, not the estimator.

   `minfloor_loop.out` (a 40-line fluid model of exactly these three lines) reproduces both branches. With
   c2's measured κ = 6 it jumps at the first window turnover (t ≈ 10–11 s) and sits at the clamp 2048 from
   then on with F̂ = 205 ms. Stored, post hoc:
   - c2 (this session's bbr48b rows, clamp 2048): `rtp_us` 190 ms, echo 206 ms = 2048 over the link rate;
   - c8 (§53, clamp 4096, `p0-dwell-diag.md` §2.1): the jump at t = 10.3–10.5 s on 30/30 rows, ×2.4–5, and the
     cap first at 4096 on that same tick on 22/30 rows.
   - Order in N: 0 per path, fine. Units fine. **Monotone in the store cap where the sentence needs slope 0**:
     this is the feedback test failing, at every δ~~, and with honest rate inputs too. So E03 is not fixed by
     fixing E04.~~ *After review: unproven.* The map holds the depth j constant. On stored rows the window
     minimum sits a share a = 1 − rtp/echo below the loop (0.08 at c2, 0.32–0.45 at c8 p0, 0.81 at c1s, 0.87
     at c1d; `review-runs\tail2.out`), and a proportional depth changes the slope to (1 + q)·κ·(1 − a).
     The discriminating fit, done here post hoc on the static-pool sweep §56 (the cap is a constant there,
     Bulk, 3–4 rows per arm; `depth_fit.out`), `gap = loop − window minimum = j₀ + a₁·loop`:

     | leg | pools per path | fit | window minimum over F̂ (§60) | store full, share of ticks |
     |---|---|---|---|---|
     | c2 | 128 … 2048 | 6.9 ms + 0.048·loop (nearly constant depth) | 1.07 (P128), 1.16, 1.35 (P192), 1.83, 3.16, 22.0 (P2048) | 0.6–0.97 |
     | c8 p0 | 80 … 640 | −0.9 ms + 0.472·loop (proportional depth) | 1.06 (P80), 1.26, 1.52, 2.45 (P256), 3.82, 5.61 (P640) | 0.67–0.85 |
     | c8 p1 | 80 … 640 | the minimum stays at the floor | 0.86–0.99 at every pool | same pool |
     | c1s | 384 … 2048 | the minimum stays at the floor (2.7–3.6 ms) | — | 0.20–0.48 |

     With the fitted depth the map is `F̂' = (1 + q)·κ·(1 − a₁)·F̂ − j₀`. At κ = 1 its slope is 1.047 at c2 Bulk
     (growth only from F̂ above about 147 ms; a start at 9 ms contracts), 0.9996 at c2 Realtime and 0.58 at
     c8 p0: **with an honest rate the stored depths predict the collapse branch, not growth to the clamp.**
     Growth from the start value needs κ above about 1.7 at both cells; the stored κ is 6–19, which is why
     every stored row runs to the clamp. So:
     - "E03 is not fixed by fixing E04" is **unproven** in the sense first written (a runaway with an honest
       rate). With an honest rate the pair collapses instead, and that is F01's target defect.
     - What the fit does show: on a store-bound leg the shipped minimum over-reads at a static cap of about
       the law's honest size too (c2 P192 1.35×, c8 p0 P256 2.45×), and reads within 7 % only below the knee
       (P128, P80). It reads the floor on legs whose queue drains within 10 s (c8 p1, c1s).
     - **Scope of the verdict:** the map needs a store that is full; at c1 it is full on 6 % (c1d) to 35–48 %
       (c1s) of ticks, and there the shipped minimum is honest (2.8–3.6 ms).
   - What a correct estimator must have (BBR's own answer; cited and checked:
     draft-cardwell-iccrg-bbr-congestion-control-00 §4.1.2.2, "Measuring two-way propagation delay requires
     in-flight to be at or below BDP", and §4.3.5, ProbeRTT: 4 packets for at least 200 ms every 10 s,
     "roughly 2 percent"): the minimum is taken only over samples known to be queue-free. Either an actuator drains once per window, or
     the sample class is selected by a measured state (store occupancy below the queue-free count, boot,
     after idle):

     ```text
     F̂_j  =  stat{ e_j(t) : t in window , queue-free(t) }          stat and the class are the open choices
     ```
3. **Provenance.**
   - `e`: measured. Window 10 s: cited (BBR's RTpropFilterLen, same draft), but the citation includes the
     ProbeRTT drain the engine does not have, so the constant is cited for a different estimator.
   - `min`: no provenance under jitter (`sampler-design.md`: "no minimum anchors the floor"; E13 is the same
     defect on a lifetime window).
   - In the closed-loop map: `q(δ)` declared dial (RFC 8289 seat, `store_cap.rs:130`); κ measured (E04, 6–19×);
     j measured per cell (§60 floors against netem's nominal); `loop = cap/b` derived (Little, checked within
     1–3 % on §54b in `store-law.md` §1).
   - `stat` and the queue-free class: **named as without provenance.** M1 supplies the first.
4. **Status: PLAN.**
   - **Host test cell (no VM, written first):** the closed loop above in the engine's own types: a pure
     test that feeds `pooled_store_cap` (`net/store_cap.rs:76`) from a `CopaState` (`scheduler/copa.rs:382`,
     `min_rtt()` `:1555`) on a scripted single-path link. `raptorpath/tests/store_cap_bench.rs` is the
     precedent for driving the cap laws alone (rule 14); only its header was read here. **Prediction, written now:** with an exact rate and J = 0, F̂ multiplies by 1 + q(δ) per
     10 s at every δ (Bulk 1.10, Auto 1.067, Realtime 1.05) until the clamp binds; with j = 3 ms on F = 10 ms it
     sits at 7 ms and the cap at 0.77 (Bulk) or 0.73 (Realtime) of one BDP; with κ ≥ 1.5 it is at the clamp
     by about 100 s. No setting holds `cap = (1 + q)·b·F` for 300 s.
     *After review: the cell has two variants and the prediction above belongs to the second only.*
     - **Wiring variant (the one that counts, rule 1):** the script feeds the `CopaState` both streams,
       `record_delivery` with honest delivery batches and `record_rtt` with the loop, and the cap reads
       `bdp_anchor` through `store_cap_pool_inputs` (`channel_set.rs:113`, which takes the scheduler, so the
       cell builds a one-path scheduler), as the seat does. The delivered rate is then inside the
       loop. Predictions (Bulk / Realtime, F 10 ms): J = 0 grows as above (the link stays busy, so the rate
       holds); j = 3 ms **collapses to the cap floor of 10 symbols**: 0.77 / 0.73 BDP at 9 s, 0.59 / 0.54 at
       11 s, 0.46 / 0.40 at 21 s, 0.21 / 0.16 at 51 s, the floor by 101 s. Bypassing `bdp_anchor` would skip
       the wiring under test.
     - **Formula variant (rule 17, the unclamped expression apart):** the rate is scripted at κ·b. This is
       the first prediction: rest at 0.77 / 0.73 BDP for j = 3 ms, the clamp by about 100 s for κ ≥ 1.5.
     Neither variant holds `cap = (1 + q)·b·F` for 300 s.
   - **Stored-log fit (done here, post hoc)** for the candidates, ratio to §60's F̂ per tick (`floor_check.out`):

     | candidate | c2 | c8 p0 | c8 p1 | exists |
     |---|---|---|---|---|
     | Copa `min_rtt` (shipped) | median 21.8–21.9×, above 1.25·F̂ on 92–93 % of ticks (100 % after t = 12 s) | 11.1× (quinn BBR), 8.9× (`bbr_rs`), 90–95 % | 1.09× / 3.4×, 26 % / 65 % | main |
     | `bbr_rs` m̂ (wire, windowed, ProbeRtt) | 0.92×, above 1.25·F̂ on 0.9 % | 0.92×, 0.7 % | 1.03×, 1.1 % | branch only; not the default substrate |
     | quinn lifetime `rtt.min()` | 0.78× | 0.79× | 0.98× | main, never expires |

     The wire rows sit on another origin and another session, so their 8 % low reading mixes x₀ with jitter
     depth; it is not an error rate. What the table does show: an estimator with a drain reads the floor at
     load, and the shipped one does not.
   - **VM: M1** as planned in `m1-plan.md` (8 rows and a smoke, about 1 h, tools only). Its registered
     prediction is its own (g at the Realtime knee in [0.84, 1.06] at c2 and c3). It picks `stat`.
   - **Then the design choice (owner or coordinator):** the queue-free class. (a) Store-state selection
     (candidate C, boot-set, cannot follow a later path change); (b) a store drain once per window (BBR's
     cost, about 2 %); (c) the wire floor from a substrate that drains (`bbr_rs` m̂) plus a measured x₀.
     (c) waits on K09/K10; (a) and (b) do not. *After review:* the route-increase test in item 5 is red for
     (a) by construction, so (a) alone cannot be the answer; the choice is between a drain and a wire floor
     that drains. The unsolved part of every option is the classifier (when is a sample queue-free), not the
     filter.
5. **How to verify.**
   - The tests fix the estimator's interface: it takes each sample **with a queue-free observable** (for
     example the store's occupancy against the queue-free count). Samples alone cannot tell a standing queue
     from a path change. Which observable, and the statistic, stay open (item 4).
   - **Red today:** `floor_ignores_a_standing_queue`. Samples of 10 ms marked queue-free for 2 s, then 100 ms
     marked queued for 30 s. Assert 10 000 µs ± 2 % at t = 25 s. Main has no such input and reads 100 000 µs
     from t = 12 s. *After review, what this test is:* it is red because the window expires and because the
     queue-free input does not exist. It does not test the map, and with oracle marks any filter passes it.
     It pins the interface, nothing more.
   - Its twin, so "hold forever" cannot pass: samples marked queue-free step 10 → 40 ms; assert 40 000 µs
     within one window. *After review: this one passes on main (40 ms at t = 12.0 s, `review-runs\e03_rev.out`).
     It is a guard, not a red test.*
   - **Added after review, the test that decides the design:** `floor_follows_a_route_increase_at_cap`. The
     store is at its cap throughout, so no sample is ever queue-free; the path's floor steps 10 → 40 ms and
     the samples read floor + 90 ms. Assert 40 000 µs ± 25 % within two windows of the step. Main reads
     130 ms (red). An estimator that only selects queue-free samples keeps 10 ms for ever and sets the cap to
     a quarter of one BDP (red). Only a drain, or a wire floor from a substrate that drains, turns it green.
   - Closed loop (the host cell, wiring variant): `cap/(b·F)` stays within ±2 % of 1 + q(δ) for 300 s at
     J ∈ {0, 3 ms}.
   - Absolute anchors: N = 1, F = 10 ms reads 10 000 µs; N = 2, (10, 40) ms read 10 000 / 40 000 µs with
     either path loaded or idle.
   - ~~δ: the estimator takes no dial; the closed-loop test repeats at preset·{0.98, 1, 1.02} and asserts F̂
     bit-identical across them (today the fixed point moves with q(δ)).~~ *After review: dropped as vacuous.*
     The estimator takes no dial; the δ test belongs to its reader (F01: `cap = (1 + q(δ))·b·F`, absolute at
     the presets and continuous at ±2 %).
   - Clamps: the 10 s window. Gauges: age of the sample that set the floor; share of windows with no
     queue-free sample; F01's `pin` (exists) must fall below 0.5 at c2 and c8.
   - Execution witness: `rtp_us` with `est=Y` on the row, and a count of queue-free samples per window above 0.
6. **Falsifier.** The host cell holds `cap = (1 + q)·b·F` for 300 s on the shipped filter at any (J, δ): then
   the map above is wrong. Or a stored store-bound row whose fast-leg `rtp_us` returns to within 25 % of §60's floor
   after t = 12 s: none among the 48 c2 and c8 rows read here (above 1.25·F̂ on 100 % of those ticks on
   48/48 rows, both substrates; post hoc).
7. **Cost and order.** Host tests: engine tests only, no behaviour. The estimator: an engine law change with
   a battery, shipped with F01 and E04 (the ledger's `ships_with`), after M1. It does not wait on E01 or E11.

**After review (2026-12-01), E03.** The row stands in part.
- *Stands:* the shipped minimum over-reads the floor on every store-bound leg read (9–22× at the clamp;
  1.35× and 2.45× at an honest-size static cap), and with the stored rate over-read the loop runs to the
  clamp at the first window turnover.
- *Withdrawn:* "not fixed by fixing E04" as a runaway with an honest rate (the fitted depths predict
  collapse there, and the collapse is F01's target defect); "the lower branch is the ledger's undershoot,
  derived" (the rate is inside the loop, so the cap goes to its floor, not to 0.77 BDP); "no doc states
  this" (`store-law.md` has both the drift and the map-below-1 result); the δ test.
- *Scoped:* the map needs a full store. At c1, and on c8's slow leg, the queue drains within the window and
  the shipped minimum reads the floor.
- *Tests:* the standing-queue test pins an interface and is red for a missing input; its twin is a guard
  that passes today; the added route-increase-at-cap test is the one that separates the designs.
- *Host cell:* two variants with different predictions, the wiring one through `bdp_anchor`.

### E11: pooled recovery srtt

1. **Triage.**
   - Root input: E01 per path, then a max over live paths (`recovery_laws.rs:311`; readers
     `sender_phases.rs:703–713`, `net/mod.rs:2798`).
   - Covered in full: `perleg-clock-paper.md` (sentence, formula, provenance table, seven red-first tests,
     registered predictions, paper and ledger text), on wire-clock §3.4 and Erratum 1. Nothing is re-derived
     here.
   - Three knobs: it replaces the pool's last legitimate reader, the tail-sweep period (C06), by R per
     flight (Q13, Q17: "eligibility max(P, R)").
   - **ADR-0084 frozen.** The one-rule arming at every ρ (the doc's R2) edits ADR-0084 Amendment 1's site
     (`sender_policy.rs:692`, `recov_mp = gates.recov_mp && reliable && !generation`). The alternative R1
     extends a ρ-selected branch and the roadmap note rules it out. So the engine step is derived and planned,
     not proposed for building.
2. **Sentence and formula.** *A law that waits on a set S of outstanding flights is clocked by the slowest
   leg holding one of them; a law that judges one seq is clocked by that seq's own leg.*

   ```text
   c(S)     =  max{ c_j : j holds a flight of S } ,     c_j = max(SRTT_j, EWMA_j)
   per seq:    c({s}) = c_p(s)                          (time threshold, cooldown)
   shipped:    c = max over every live path             (S ignored)
   ```

   Shape check: order 0 in N for both, but the shipped form is not local. Adding or idling another path
   changes a seq's clock; the sentence forbids it. N = 1: identical. N = 2 at (20, 200) ms: a flight on the
   fast leg is clocked at 200 ms shipped, 20 ms by the sentence. Stored: the pool reads 257–542 ms at c8 where
   p0's own clock is 204–351 ms (ledger; wire-clock §2.2).
3. **Provenance.** `c_j`: measured (E01); it inherits E01's gain finding (both terms are the latest
   sample), which changes no number in `perleg-clock-paper.md`. The max: none for a per-seq law (the defect); cited for a law that
   waits on every flight (RFC 9002 §6.2.1, the PTO analog), over the legs holding them. The 10 ms fallback is
   the floor g: underived, kept by ruling, bind gauge `pf=`.
4. **Status: DERIVED** for the per-seq readers (paper text drafted, `perleg-clock-paper.md` §7).
   **PLAN, blocked,** for the engine step (ADR-0084). **PLAN** for the pool's last reader: C06 needs
   `T = max_{j holds a tail flight}(L_j + max(4·v_j, g))` (wire-clock §3.7) or three knobs' R, and both need
   an honest v_j (E09), which no estimator supplies. Registered predictions stand in `perleg-clock-paper.md`
   §6: `supp_dom = 0` on every row with `supp_cool > 0` as its witness; c8 p0 re-fire interval −40 to −70 ms;
   c2 `fast/fired` 0.85–0.94.
5. **How to verify.** That doc's tests, red on main: locality (perturb path i, path j's threshold and
   cooldown do not change; red for the cooldown), N-continuity (a second idle path changes no decision; red at
   N = 1 → 2). Anchors: 231 750 µs at N = 1 (c = 206 ms); 22 500 / 225 000 µs at N = 2. Dial test: the decision
   is bit-identical at δ preset ±2 % and at ρ ∈ {0.97, 0.99, 1}. Gauges: `pf=` for g, `supp_dom` for the
   cooldown, a cold or unclocked judgement count. Witness: `supp_cool > 0`, `fast > 0` at c2.
6. **Falsifier.** A non-zero `supp_dom`; a c8 p0 re-fire interval that does not shorten; duplicates or
   retransmits/GB above main's row range at c8.
7. **Cost and order.** Engine change with guard v2, its off-Bulk Auto stage and a ρ < 1 stage. Waits on
   ADR-0084's thaw. Independent of E03. C06 waits on E09.

**After review (2026-12-01), E11.** The row stands. One addition, for the coordinator to weigh: the locality
test (test 2) can go green without the frozen site. The cooldown is computed once per `serve_gaps` call
(`sender_phases.rs:713`), outside the armed branch, so re-keying it per leg (`max(c_k, g)`, k the retransmit's
leg) applies at every ρ and every N, edits no line of `sender_policy.rs:692` and adds no ρ branch. Its cost is
a ρ < 1 stage at c8: below ρ = 1 the age gate is always ripe after one retransmit, so the cooldown is the only
re-fire limiter there and the re-key changes behaviour (`perleg-clock-paper.md` §2 and §4; a Realtime c2 row
cannot see it, since at N = 1 the pool is the leg). C04's one-rule arming stays blocked.

## 3. Every dependent row and the clock it should read

"Settled by" says who decided: E1 = status §55 Erratum 1, WC = wire-clock (section), PL = `perleg-clock-paper.md`,
SL = `store-law-state.md`, **here** = proposed in this doc by the three checks, not yet ruled.

**Direct on E01 (13 rows).**

| row | reads today | should read | settled by | note |
|---|---|---|---|---|
| E02 Copa srtt | second EWMA of the same samples | nothing: delete, one `s` per leg | w3 §1.2, A1 | built on `perleg-phase-a` |
| E09 RTTVAR stand-ins | 0.1 or 0.125 × `est.rtt()` | v_j: spread of L_j at a time lag | here | no honest estimator; `sig_us` is per-sample (paper §7.4 found it unstable), `tlag_us` missed its bar |
| E10 receiver srtt | its own sender's seed, 50 ms | W^rx_j, the receiving endpoint's quinn RTT | WC §3.5 | the output stays clamped until the store fix (`rec-fix-refresh-clock`, blocked) |
| E11 pooled srtt | max over live paths of L | L of the seq's own leg | E1, PL | above |
| E12 SendRateAnchor | L in the bucket and window | F, the clock of the D it multiplies (S01) | E1 names it a floor reader; the pairing with D is here | UNDERIVED, paper first |
| R02 controller_rate | L of the worst-ε path | L (count test: symbols placed during one feedback loop) | here | honest clock, inflated plant; the law itself is UNDERIVED |
| R04 r_saturation | 1.5·L | L (an ARQ repair takes a report loop plus a forward trip) | here | as R02 |
| R07 W* and keep-behind | L × rate | F | E1 | owner call paper-recon Q1/Q2 first |
| S01 span deadline D | `min(b·L, 2·L)`, L named `rtprop` | F (paper §5.3 writes RTprop) | E1 for "a floor, not L"; the placement origin is proposed here | three knobs deletes the shed use (L2: `a + ô ≥ T`, ô = L − F/2 reads both clocks) and keeps the span use |
| S06 taper P_lost | L and 0.1·L of the worst-ε path | nothing on main | here | the copy branch is gone from `emit_source.rs` on main (ADR-0079); the row is dead. If the form returns: L and v of the flight's own leg (age test) |
| C01 time threshold | `9/8·max(SRTT_j, EWMA_j)` | `9/8·max(L_j, l_j)` | E1, PL | today both terms are one 7.5-sample average, which is RFC 9002's smoothed term as specified (E01, after review) |
| C07 receiver refresh | `clamp(2·E10, 25, 100 ms)` | W^rx_j, then its clamps derived | WC §3.5 | rides E10 |
| C09 NACK throttle | **Copa min_rtt (E03), not E01** (`channel_set.rs:65–70`, `net/mod.rs:3278`) | W_j of the judged path if the rule survives | WC §3.6 | gauge first (`rec-fix-nack-throttle`); do not swap the input before it |

**On E11 (4 rows).**

| row | reads today | should read | settled by | note |
|---|---|---|---|---|
| C01 | pooled fallback for a flight with no snapshot | g (the doc's A2 pick) | PL §3 | pick pending |
| C04 N = 1 age gate | pool / 2 | nothing: C01 at every N | E1, PL | **ADR-0084 frozen** (R2) |
| C05 cooldown | `max(pool, 10 ms)` | `max(L_k, g)`, k the retransmit's leg; delete once `supp_dom = 0` | E1, PL | |
| C06 tail sweep | `clamp(2·pool, 25, 100 ms)` | `max_{j holds a tail flight}(L_j + max(4·v_j, g))` | WC §3.7 (shape only) | three knobs replaces it by R (Q13); pinned at 100 ms at c8 today |

**On E03 (4 rows).**

| row | reads today | should read | settled by | note |
|---|---|---|---|---|
| F01 store cap | Σ b̂·`min_rtt` | F_j on the placement clock, inside the time law (no rate) | SL §1, count test | ships with E03, E04 |
| F05 pipeline depth M* | max over live of `min_rtt` | F | here | opt-in seat; its disposition first |
| S01 | (lists E03; the code reads L) | F | E1 | above |
| K01 Copa app-echo law | windowed min and P10 of the echo | F and L if kept; W − P in wire mode | here | ledger: delete or reduce (§44 item 4) |

**Readers with no `depends_on` edge in the ledger** (found by grep on main; one line each; after review:
R05, K04 and K06 do reach these clocks through E09, E15 and K05, so for them the edge is indirect, not
missing):
R08 rate cadence `min(5 ms, L/4)`: L, fine as is. R05 χ: L and v. E15/K04 in-flight expiry `max(4·SRTT, 250 ms)`:
L_j. K05/K06 placement: s_i is E02, so L_j, and the base is W_j. E14 boot brake: reads E03 at each window close.
G11 receiver shed hold `SRTT/2`: E10's class (three knobs deletes it). `[ETA]` gauge (`control_msg.rs:595`): F.
The generation seat's `react_cap` and rate (`net/mod.rs:2950`, `:2750`): L, through `channel_max_srtt_us`.

## 4. Order

1. **Docs, now:** name L, F, W in paper §2.1 and the ledger; E01's verdict text per §3; fix the four ledger
   lines in §5. No code.
2. **Host tests, no behaviour:** E01's test against the RFC sequence; E03's standing-queue test (red for a
   missing input), its guard twin (green today), the route-increase-at-cap test (red) and the closed-loop
   cell in both variants. The red ones are recorded as bounds on known debt until the fixes land.
3. **Observation only:** `s8`, `l` and the differing-judgement count on `[LEG]` (with `place-per-leg-relocate`).
4. **E03's estimator:** M1, then the queue-free class decision (a drain or a wire floor that drains), then
   the law change with F01 and E04.
4a. **Optional, outside the freeze:** E11's per-leg cooldown at every ρ, with a Realtime c8 stage.
5. **E11 / C01 / C04 / C05:** as `perleg-clock-paper.md`, when ADR-0084 thaws.
6. **After the store fix:** L deflates; only then are E10/C07 and C06 measurable off their clamps.

## 5. Where this contradicts the ledger (and one archived doc)

1. **`fix_class` of E11, C01, C05 still says "wire clock"** ("age from the wire send"). §55 Erratum 1 withdrew
   that: these laws keep the echo clock, per leg. E01's `inputs` line still lists E11, C01, C04, C05, C06
   among the dishonest readers. ~~S01's "read RTprop from a wire clock" should read "from the loop floor F"
   (count and age tests: its age runs from the placement stamp).~~ *After review:* Erratum 1 says only that
   S01 needs a floor and not L. That the floor should sit on the placement origin and not on the wire is this
   doc's proposal (age test), not a contradiction of the ledger.
2. **C09 does not read E01.** It reads Copa `min_rtt` of the worst-ε path (E03). Its `depends_on` should be
   E03, and "a growing sender queue reads as congestion" is wrong in mechanism: a 10 s minimum almost never
   rises by 1 ms in two consecutive 5 ms periods, so the halving branch is probably dormant (wire-clock §3.6).
3. **E02 "equals est.rtt() bit for bit"** conflicts with w3 §1.2: the two differ in rounding, on revival, in
   the seed and under `RWM_COPA_WIRE`.
4. ~~**E01's derivation "cited (RFC 6298 gain 1/8)" does not hold at the shipped sample rate** (new, §2): the
   clock remembers 0.1–1 ms. E01 earns UNDERIVED for its gain, and C01's "duplicate EWMA instead of RFC
   latest" should read "no smoothed term".~~ *After review: withdrawn as a contradiction.* The gain is cited
   and RFC 9002 uses it the same way; both RFCs call the short history an open question. What the ledger
   lacks is the measured fact: the clock's time constant is 7.5 samples, 0.09 ms (c1s) to 4.5 ms (c8 slow
   leg), so "SRTT" and "latest" are nearly one number here.
5. ~~**E03 is not an input defect that an input swap fixes.** The ledger's `fix_class` lists candidate sources;
   the closed-loop map says that under the shipped cap law a windowed minimum of the loop either runs to the
   clamp or starves the link, with honest rate inputs too (BBR's draft names the same drift, §4.3.5). The fix is a queue-free sample class, which is a law with its own
   derivation.~~ *After review: overstated, withdrawn as a contradiction.* The ledger's `fix_class` already
   lists the wire floors and records that the echo-loop minimum INFLATES, and `store-law.md` already derives
   the drift. What this doc adds to the row is the §56 depth fit (the over-read at an honest-size static
   cap, the legs where the minimum is honest) and the route-increase test.
6. **S06 is dead on main** (ADR-0079 removed the copy branch); the row still carries a fix plan and two
   clock edges.
7. **Missing edges:** R08, ~~R05, K04,~~ K05, ~~K06,~~ E14, E15, G11 read these clocks and have no `depends_on` on
   E01, E02 or E03. *After review:* R05, K04 and K06 are reached through E09, E15 and K05, so the claim is weak
   for them; it holds for R08 (verdict OK, so cosmetic), K05 (`s_i = E02`), E14 (reads `min_rtt`), E15 (its
   expiry reads SRTT) and G11.
8. **wire-clock §2.2 (archived):** its c2 residuals of 7 and 33 ms are differences of medians. ~~Per tick the
   residual is 0.4 and −2.9 ms, so the echo is the wire plus quinn's buffer at c2 and c8 within about 4 ms.~~
   *After review:* that holds for the median only (0.4 and −2.9 ms); per tick the spread is −27 / +26 ms at
   c2 quinn-BBR and −44 / +43 ms under `bbr_rs` (p05 / p95). So the point against wire-clock is the smaller
   one: a median residual near zero, not a tick-level identity. The c1d residual is real in the median too
   (13.5–17 ms; p25 4.7–9.4 ms).
