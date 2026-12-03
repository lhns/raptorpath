# Group S: span, shed, emission (ledger rows S01 to S10)

Base read: main `a3aecd6e`. Docs only; nothing in the repo was changed. Scripts and their outputs are in
`ledger-plan\S-work\` (`span_read.py`, `shed_read.py`, `taper_port.py`, each with its `.out`).
Every number marked **post-hoc** is a formula check on stored logs, not a scored run:
- stage A of VM batch 1, `docs/l1-raw/vmb1/sa-diag-ld.tgz` (Auto, ρ = 1, c2 and c8, arms B0 / S1 / S2, 60 rows);
- block E of §51, `docs/l1-raw/s51e/s51e-session.tgz` (paced Realtime, ρ < 1, 12 rows, copy-era binary).

**After review (2026-12-01).** An independent review re-read this file against the stored logs; its scripts
were re-run here and their outputs are in `S-work\review\`. Each row below carries a dated note; changed
claims are struck through, not removed. Three things apply to the whole file:
- **More data sets than the two named above.** (3) Plan 68r's low-rate rows,
  `docs/l1-raw/hoff68r/rep68r/diag-ld` (Realtime, ρ = 1, 36 sym/s, 9 rows): every "36 sym/s" or "LR" number
  here is quoted from `repair-debt-accounting.md` and was not re-read. (4) Stage R1 of VM batch 1 (c2-100,
  named Realtime, ρ = 1, 30 rows) and the c8 rows of §51 block 51 (`docs/l1-raw/s51b`), read by the review.
- **Block E ran a binary with two shed sites and the copy branch** (slot site and NACK site). Main has one
  site. Its shed and copy counts describe that binary.
- **No test named here was run.** "Red today" is a reading of the code, except the S10 port. Three of the
  red tests assumed the answer they were meant to test (S01, S02, S03); the notes say which.

~~**Status rule used (a settled ambiguity).** DERIVED means every symbol of the formula has provenance and the
sentence and formula agree in shape; an open owner pick goes under item 7. PLAN means a symbol, a shape or an
input still needs data or a decision that changes the formula.~~

**Status rule, after review (2026-12-01).** The old rule's two clauses collided: S05 was PLAN for an owner
pick while S08 and S10 were DERIVED with the same kind of pick. The rule now:
- **DERIVED**: nothing stands between the formula and the ledger. Only S06.
- **PLAN (formula stands, pick pending)**: one formula is complete with provenance, and what is missing is an
  owner or coordinator decision. S04, S08, S10, and the fallback half of S09.
- **PLAN**: a symbol, an input, a shape or the choice between candidate formulas still needs data or a
  derivation. S01, S02, S03, S05, S07, and the τ_h half of S09.

**Line numbers.** ~~The ledger's `emit_source.rs` lines are about 48 lines stale.~~ After review: the
48-line drift holds for S01–S04 and S08 only. S10's grant site moved 6 lines, S07's constant is still at `:51`,
S05 and S09 cite other files and are current, and S06's site no longer exists. Current sites: D `:615–634`,
A* `:621–622`, Δ `:623–625`, shed budget `:635–641`, duplicate `:509`, grant call `:580–592`, debt `:748–752`.

**Shared first step for S01, S02, S03 (zero behaviour change).** The span block is inline in `emit_source`, so
no pure-law test can reach it (paper §5.3 says so). Move it to one function,
`span_params(rate, rtt, b, jitter, wsize) → (D, A*, Δ)`, proven by the decision pins and an identical release
binary. Every red test below is written against that function plus one wiring test each.

---

## S01 span deadline D

1. **Triage.**
   - Root inputs: E01 (app-echo EWMA, used as "rtprop"), E03 (no honest RTprop exists: Copa's live `rtp_us`
     reads a median 6.5–20× its own row minimum on stage A, post-hoc), the path pick (worst-ε path, not the
     largest RTprop), the 50 ms constructor seed.
   - Covered: paper §5.3 / §5.6 / A.4 hold the formula; `tail-and-hold.md` §3.1–§3.2 lists the three input
     divergences and their owed tests; `sim_d_frozen.rs` bounds the refresh (D is refreshed only on a source
     send). Nothing derives which clock the span job needs.
   - Three knobs: D as a give-up age is deleted (L2: `a + ô ≥ T`). D in the span law is kept as `b(δ)·RTT`.
   - ADR-0084 frozen for the shed half (decision 7: refresh at the verdict sites, log `D_rtprop / D_ewma`).
2. **Sentence and formula.** "The recovery budget is b(δ) round trips of the slowest live path's propagation time."

   ```text
   D  =  b(δ) · RTprop ,    RTprop = max over live paths of the windowed-min wire RTT ;   D = 0 before the first sample
   ```

   - The printed `min(·, 2·RTprop)` is inert: b is clamped to [½, 2], so it never binds below b = 2
     (three-knobs §2.4). It goes as a zero-behaviour-change commit.
   - Shape: seconds; no N term (a max over paths, so N = 1 and N = 2 with equal legs agree); increasing in b,
     so non-increasing in δ; linear in RTprop.
   - Anchors at RTprop = 20 ms: Realtime 10 ms, Auto 20 ms, Bulk 40 ms.
   - Engine today: `D = b·est.rtt()` of the worst-ε path. It agrees with the sentence only when there is no
     standing queue and no sender dwell.
   - After review: the sentence above is the paper's. Item 4 leaves open whether the span job should read
     this clock, so everything below that reads "must be RTprop" is conditional on that pick.
3. **Provenance.** b(δ): derived (§5.4), δ a declared dial. RTprop: measured, but no estimator on main
   measures it (E03). The 2: derived in the paper, inert. The engine's 50 ms seed: none.
4. **Status: PLAN.** The paper's form is complete; what is open is ADR-0084 decision 7's question, EWMA
   against RTprop, and for the span job it is a real derivation question:
   - for the give-up job the clock must not grow with the sender's own queue (else more queue relaxes the
     deadline), so RTprop is right;
   - for the span job at ρ = 1 the natural horizon is "how long until the resend would arrive", which is the
     feedback loop time, queue included.
   - **Stored-log fit, done here (post-hoc).** `D_ewma / D_rtprop`, RTprop taken as each path's row-minimum
     `rtp_us` (the start-up sample; ~~10–11 ms at c2, 38–41 ms at c8, which match the cells' 2 × one-way delay~~):
     ~~median 22–24 at c2 Auto, 15–27 at c8 Auto~~, range 3.8–62. After review: those were medians of row
     medians. Per row the minimum `rtp_us` is 6.7–13.9 ms at c2 and 31.9–47.2 ms at c8, and the row-median
     ratio is 17.8–36.4 at c2 and 13.3–39.0 at c8. The numerator is the top-level `rtt=`, the largest
     `est.rtt()` over paths (`diag.rs:544`), not the worst-ε path's that the engine's D reads; the two are
     the same path only when the lossier leg is also the slower one. On the ten paced rows of block E it is
     1.3–2.2 (EWMA 11–15 ms against `rtp_us` 6–11 ms, mid-row). So the two clocks nearly agree when the path
     is not saturated and differ by more than an order of magnitude on every bulk cell.
   - **VM stage that decides it** (after E03's estimator exists): c2-100 and c8-100, Auto and δ = 50 as a
     number, ρ = 1, arms `D = b·EWMA` (main) against `D = b·RTprop`, 6 + 6 interleaved.
     **Prediction now:** at c2 Auto A* falls from 201 to ~~89–98~~ about 55–110 across rows (after review:
     the RTprop minimum spreads 6.7–13.9 ms) (S02); the decode-closed hole share stays
     within resolution of 0.85 and its close time within resolution of 7.7 ms p50; goodput within d80. At c8
     nothing moves: A* stays at W (365–397 ≥ 201). At δ = 50, c2: A* about 44.
     Basis, weak: the paper's Φ gives 5.1σ at a 90-symbol span against 7.6σ at 201 (r 0.18, ε 0.026,
     σ² 2.9), and `pfec-continuous.md` records that Φ form as failing. `[SPAN] pfec=` cannot test this: it
     reads W, never A*.
5. **Verify.**
   - ~~Red today: `d_reads_rtprop` (one high sample then low ones: D at Auto must equal the minimum, today it
     is the EWMA; this inverts `span_deadline_reads_the_ewma_rtt_not_rtprop`);~~ After review: this test
     assumes the open answer. It is owed with the pick, not before; until then the existing source pin is
     the bound. The two that hold under either clock stay: `d_is_zero_before_the_first_sample` (today 25 ms at Realtime); `d_path_input_divergence_is_bounded`
     (N = 2, fast leg lossier, 10 and 50 ms: engine / paper = 0.2 exactly today, must be 1).
   - Absolute: the anchors above at N = 1; N = 2 with legs 10 and 50 ms gives 25 / 50 / 100 ms.
   - ±2 %: `|D(f·δ_p) − D(δ_p)| ≤ 0.0031·D(δ_p)` for f ∈ {0.98, 1.02} at each preset (b moves 0.50152 / 0.5 /
     0.5, 1.00305 / 1 / 0.99702, 2 / 2 / 1.99405).
   - Bind gauge: the b clamp is already on `[DCAP] b=`; a strict-bind counter on the 2·RTprop min must read 0
     until the term is deleted.
   - Witness: print `D=` at every ρ (today only under `shed_on`), on an off-Bulk row with `pslot > 0`.
6. **Falsifier.** With `D = b·RTprop`: decode-closed share at c2 Auto falls by more than resolution, or
   in-order delay rises. Then the span job needs the loop clock and the paper's one D splits into two.
7. **Cost and order.** Docs first (the clock sentence for the span job). Engine change waits on E03 (the
   estimator) and E01. The shed half is ADR-0084 frozen. Then one VM stage.

**After review (2026-12-01).** Status unchanged: PLAN.
- The ratio stands in kind (an order of magnitude on saturated cells, 1.3–2.2 on paced rows) but the quoted
  medians hid the row spread; the corrected figures are in item 4.
- At c8 the ratio compares the largest EWMA over paths with the largest row-minimum RTprop, which is the
  paper's pick of path. The engine's own pick (worst-ε) is not reconstructed from the logs.
- The A* prediction for the RTprop arm widens to about 55–110 at c2 Auto.
- Of the three red tests, one assumed RTprop is the answer and moves behind the pick. The seed test and the
  path-pick bound do not depend on the clock and stay.

---

## S02 span width A*

1. **Triage.** Root inputs: D (S01), the send-rate anchor (E12), W (R07). Covered by paper §5.3; the bind is
   in `liveness-audit.md` (PIN) but not in the ledger row. Three knobs keeps it (L4). Not an ADR-0084 site.
2. **Sentence and formula.** "The span is the symbols sent within the recovery budget, never more than the window."

   ```text
   A*  =  clamp( ⌈rate · D⌉ , 1 , W )
   ```

   - Shape: symbols/s × s = symbols; linear in the sender's aggregate rate and in D; no N² term (one anchor
     per sender, one D).
   - **The clamp binds by construction on half the dial.** R07 sets `W* ≤ W_lat = send_rate · est.rtt()`
     (`derive_window`, latency budget = one RTT), and `⌈rate·D⌉ = b · rate · est.rtt()`. So for b ≥ 1
     (δ ≤ δ_Auto) `A*_raw ≥ W_lat ≥ W*` whenever the two rate readings agree and `W_lat ≥ 16` (the window's
     own floor), and A* is the constant W. After review: this is algebra only. No stored row witnesses it,
     because the realised window 201 comes from the sender's head-side cap, not from `derive_window`; what
     the rows show is `rate·D` above that cap. The identity also holds under any clock the two laws share:
     it breaks only if S01 moves to RTprop while R07 keeps the EWMA. The law can act only for b < W / (rate·RTT), or at low rate
     (rate·RTT < 16, as on the 36 sym/s rows: A* = 1 against W = 18).
   - Anchors at rate 8 000 sym/s, RTprop 11 ms, W = 201: Realtime 44, Auto 88, Bulk 176. With today's input
     (EWMA 250 ms at c2): 1 000 / 2 000 / 4 000, all clamped to 201.
3. **Provenance.** rate: measured (E12, a windowed max, so an upper envelope: on block E PM it reads
   ~~9 800–12 500 against a paced 8 545 sym/s~~ 9 661–16 893 over all PM `[SPAN]` lines against 8 855 sym/s
   sent, after review; the struck range came from four sampled lines). D: S01. W: R07 (PINNED at its cap). The floor 1: structural.
4. **Status: ~~DERIVED~~ PLAN** (after review: D is S01's open input, and the fix depends on which clocks
   S01 and R07 end on). ~~(the formula stands; the new result is the structural bind)~~ Post-hoc readings:
   - stage A, Auto: the reconstructed `⌈ar·b·rtt⌉ ≥ wsize` on 1.000 of `[SPAN]` lines in all 60 rows (t ≥ 2 s;
     6 757 lines); raw `rate·D` is 2 090–2 120 at c2 and 6 160–10 900 at c8, ~~10–54 × W~~ (medians; after
     review: the smallest per-line ratio is 1.8, taken with the smallest per-path RTT of the two
     bracketing ticks). (The printed fields
     give 0.90–0.98, but `a_star` is cached and `wsize` is live, so that fraction mixes two instants.)
     This is a reconstruction from printed inputs: there is no bind counter yet.
   - With the row-minimum RTprop: 89–98 at c2 (medians; about 55–110 across rows after review; below W on
     0.992 of lines), 365–397 at c8 (never below W).
   - After review, stage R1 (named Realtime, ρ = 1, b = ½, c2, 30 rows): the reconstruction holds on 590 of
     590 lines, smallest ratio 2.2. So on saturated cells the clamp binds at Realtime too; the law is free
     only on the paced rows.
   - block E, Realtime ρ < 1 paced: `a_star < wsize` on 1.000 of lines (6 at PL, 76–78 at PM), and
     `a_star = ⌈ar·b·rtt⌉` to a median error of 0.000 (PL) and 0.04–0.05 (PM). The formula is wired as written.
   - The printed `a_star` exceeds `wsize` on 0.84–0.92 of stage A lines: the cached value was clamped against
     an older, larger window (S07). Harmless, because the span start is clamped to the window again.
5. **Verify.**
   - ~~Red today (wiring, engine sim, N = 1, Auto, saturated source): `a_star < wsize` on at least half of the
     refreshes once S01 reads RTprop; today it reads `≥ wsize` on about all of them.~~ After review: not a
     test of this law. It goes green only if S01 moves to RTprop and R07 keeps the EWMA; if both move, the
     clamp binds again. What can be asserted now is the pure function's absolute values (next line) and the
     bind gauge.
   - Absolute on the pure function: the anchors above; N = 2 with rates 8 000 + 1 000 and RTprop 11 / 47 ms
     gives ⌈9 000·0.047·b⌉ = 212 / 423 / 846, clamped to 201 at every preset.
   - ±2 %: `|A*(f·δ_p) − A*(δ_p)| ≤ 0.0031·A* + 1`.
   - Bind gauge (new): `astar_w=` = fraction of refreshes with `⌈rate·D⌉ ≥ W`, and `astar_1=` for the floor.
   - Witness: `pslot > 0` on the same off-Bulk row (a_star prints on Bulk rows where no slot fires).
6. **Falsifier.** A row where `astar_w < 0.5` at Auto on today's input, or `a_star ≠ ⌈ar·b·rtt⌉` beyond the
   print skew on a row where the clamp is free.
7. **Cost and order.** Ledger now: record "pinned at W at c2 and c8 Auto ~~, reconstructed 1.000, structural
   for b ≥ 1~~ and at c2 named Realtime (ρ = 1), reconstructed on 6 757 + 590 lines, no bind counter yet" (the ledger's own rule keeps the PINNED tag for a gauged clamp, so the
   tag follows the `astar_w=` diag commit). The fix follows S01 and R07. Owner pick, not blocking: read the
   count exactly from the sender's own send stamps ("seqs sent in the last D") instead of `rate·D`, which
   removes E12 and the ceil from this law.

**After review (2026-12-01).** Status changed: DERIVED to PLAN.
- The pin holds and is wider than stated: 6 757 of 6 757 Auto lines and 590 of 590 named-Realtime lines
  (stage R1), also when the smallest per-path RTT is used. "10–54 × W" were medians; the smallest per-line
  ratio is 1.8 (Auto) and 2.2 (Realtime).
- The structural argument (b ≥ 1 and R07's window) is algebra with no witness: the stored window is the
  head-side cap. It is kept as the reason the clamp would still bind after the cap is lifted, not as a reading.
- `ar` over-reads more than stated: 9 661–16 893 against 8 855 sym/s sent on block E PM.
- The red wiring test is withdrawn. It tested the pair "S01 on RTprop, R07 on the EWMA", not this law.
- Next action stays: the bind gauge, then the ledger line. The formula's fate is S01's and R07's.

---

## S03 trailing offset Δ

1. **Triage.** Root input: the jitter reading. No derivation doc covers Δ; `repair-debt-accounting.md` §4 adds
   the low-rate finding; `floor-hold.md` defines the quantity this law actually needs. Three knobs: untouched.
   Not an ADR-0084 site, but candidate (a) below needs a receiver-to-sender field (wire v11 is frozen with it).
2. **Sentence and formula.** "Every member of the span has landed, or is lost, when the repair lands."
   A member sent at t_s with delay d_s is behind a repair sent at t_r with delay d_r iff
   `t_r − t_s < d_s − d_r`. So the guard is a time, the largest lateness of an earlier-sent packet behind a
   later-sent one, on any pair of paths:

   ```text
   end  =  newest seq with  send_time ≤ now − L ,    L = sup ( d_member − d_repair )⁺     (RFC 4737 late time; floor-hold's ℓ)
   shipped:   Δ = clamp( ⌈rate · J⌉ , 1 , 64 ) ,   J = RFC 3550 jitter of the sender's own receive side
   ```

   The shipped formula fails the shape check four ways:
   - **Wrong quantity.** J is delay variation, not reordering. `tools/l1/lib.sh:174` records that netem never
     reorders in any L1 cell (every cell sets `rate`; 0 out of order in 100 000). On one FIFO path L = 0 at any J.
     After review: this stands, but its size was overstated. On an in-order path the arrival gap cannot be
     negative, so `D ≥ −1/λ` and, with mean 0, `E|D| ≤ 2/λ`: **λ·J ≤ 2 in the mean**. So `⌈rate·J⌉` is 1 to
     about 4 on any one FIFO path, whatever the jitter amplitude.
   - **No N term.** At N = 2 L holds the one-way skew between the member's path and the repair's path. c8:
     15 ms from propagation alone (5 against 20 ms), so `rate·L` ≥ 138 symbols at 9 200 sym/s, above the cap
     and near W; with the slow leg's queue (wrtt 542 against 103 ms) it is beyond W.
   - **Wrong direction** (the ledger's finding): the reverse-path J, 0 on one-way runs, so Δ = 1 on 1.000 of
     ~~8 000+~~ 8 019 of 8 019 lines (post-hoc, both data sets; count from the review).
   - **Quantised.** The ceil and the floor 1 turn any guard into at least one inter-send time: 27.8 ms at
     36 sym/s, where the excluded newest source is the only member whose loss is not yet detected.
   - Also: when `end ≤ start` the code codes over the whole leading window instead of an empty span
     (`emit_source.rs:773–782`), a step in the span as Δ approaches the window.
3. **Provenance.** rate: E12. J: measured, wrong direction and wrong kind. Floor 1: called structural, but it
   is the quantisation above. **Cap 64: none.** After review: on one FIFO path the cap can never bind
   (λ·J ≤ 2), so it has no provenance and, in L1, no regime either. L: measured at the receiver (floor-hold §2), not built.
4. **Status: PLAN.**
   - ~~**The ledger's fix class would make it worse.** Reading the peer's forward J gives up to
     Δ = ⌈8 000 × 2 ms⌉ ≈ 16–17 at c2 and up to about 31–37 with the c3 leg's J, on paths that never
     reorder. (An upper estimate: uniform ±3 and ±5 ms give E|D| = 2 and 3.3 ms before the cell's FIFO
     queue smooths it; J is not printed, so this is not a reading.) The cap would bind once
     J > 64 / rate ≈ 7–8 ms.~~
   - **After review: the ledger's fix class would be inert at c2, not worse.** The 2 ms was netem without
     `rate`, where the path does reorder (326 108 of 400 000 out of order in the review's model, λ·J = 15.9).
     With `rate`, as every L1 cell runs: λ·J is 0.4–0.9 at c2 (1.7–2.5 with bursts of 16), so Δ stays 1–3.
     c8 is mixed, because the formula multiplies the sender's whole rate by one leg's J: with the slow leg at
     its usual 1 800–2 020 datagrams/s, Δ ≤ about 10; 31–37 only while that leg is nearly idle (below
     500 datagrams/s on 0–15 % of intervals). These are model figures (`review\fifo_j.out`,
     `review\c8rate.out`); J itself is still not printed.
   - **The better reason to re-scope the fix:** a jitter guard is blind in L1 (no cell reorders, and λ·J ≤ 2
     keeps it at the floor), and a per-path J cannot see the cross-path skew, which is the only lateness
     these cells have.
   - **Engine-sim cell** (`raptorpath/tests/sim_*`, `--features sim,test-seams`; the sim link has jitter that
     never reorders): paced Auto, ρ = 1, jitter 4 ms, (i) N = 1, (ii) N = 2 with path 1 slow as in
     `sim_slow_leg_bound.rs`; arms Δ ∈ {0, 1, 64}. New test-seams counter: per proactive repair at arrival,
     the number of span members neither received nor lost yet.
     ~~**Prediction now:** (i) 0 in-flight members at every Δ, including 0;~~ After review: arm (i) cannot
     fail. The sim link is FIFO by construction (`src/sim.rs:30–32`), so it is a harness check, not evidence;
     a one-path test of the guard needs a link that reorders (a sim option, or netem without `rate`).
     **Prediction that can fail:** (ii) at least one in-flight member
     on ≥ 0.9 of fast-path repairs at Δ = 1 and at Δ = 64, provided the slow leg carries at least 2 % of the
     sources (about 3 slow members inside the skew window of a 201-symbol span). So ~~on one path the guard
     buys nothing and~~ on two paths the cap cannot buy the sentence.
   - That cell then decides between: (a) L from the receiver's late-time sampler (exact, needs a field);
     (b) the sender's own per-path wire RTTs, `L(p → p′) = ((RTT_p − RTT_p′)/2)⁺`, no wire change, assumes
     symmetric paths; (c) no guard, if a repair that waits for an in-flight member costs nothing at ρ = 1.
   - No stored-log fit is possible: neither J nor arrival order is printed.
5. **Verify.**
   - ~~Red today: `span_includes_the_newest_source_on_a_fifo_path` (N = 1 sim: `end = newest + 1`; today
     `newest`);~~ After review: this assumes candidate (c) or a zero guard is the answer; it is owed with
     the pick. Red today and independent of the pick: `guard_covers_the_path_skew_at_n2` (members on the slow path are outside any fast-path
     repair's span, or the counter above reads 0).
   - Absolute: N = 1, any J: L = 0. N = 2, one-way 5 and 20 ms: L = 15 ms for a slow member and a fast
     repair, 0 for the reverse.
   - No δ or ρ input, so no preset test; a source pin that the function takes neither.
   - Bind gauges: `delta_floor=`, `delta_cap=` fractions and `J=` on `[SPAN]` for the shipped form.
   - Witness: `pslot > 0` and the in-flight counter non-zero in arm (ii).
6. **Falsifier.** ~~In-flight members at arrival on the N = 1 FIFO cell at Δ = 0; or,~~ (after review: cannot
   happen on a FIFO sim link) At N = 2, decode-closed share and close time that do not move between Δ = 1
   and a guard equal to the skew. For the λ·J ≤ 2 bound: a printed `J=` on a one-path L1 row with
   `rate·J` above about 4.
7. **Cost and order.** Sim cell and counters: tests only, release binary unchanged. Then paper §5.3 text, then
   the engine change with an off-Bulk guard. Waits on nothing; candidate (a) waits on the frozen wire v11.

**After review (2026-12-01).** Status unchanged: PLAN.
- Withdrawn: "the jitter fix would make it worse" and its 16–17 and 31–37 figures; the sim arm (i) as
  evidence; the FIFO red test as red-first.
- Corrected: on one in-order path λ·J ≤ 2, so the forward-jitter fix leaves Δ at 1–3 at c2. The fix is
  inert there, and the cap 64 cannot bind on one FIFO path.
- Kept: the floor binds on 8 019 of 8 019 lines; per-path FIFO, so the one-path guard has nothing to guard;
  the N = 2 skew (≥ 138 symbols at c8 from propagation alone) that no per-path J sees; the low-rate
  quantisation (27.8 ms at 36 sym/s); 64 without provenance; the empty-span step at
  `emit_source.rs:773–782`.
- The re-scope of `rate-delta-jitter-fix` stands, for a different reason: the guard it would feed is blind
  in every L1 cell and cannot see cross-path skew. It is not harmful, so it is not urgent.

---

## S04 shed budget

1. **Triage.** Root inputs: E06 (per-ack loss EWMA), R03 (the P_fec cut), S01, S02. Covered: paper §5.6 was
   rewritten by ADR-0084 and no longer has the engine's shape; `evict-verdict-law.md`, `liveness-audit.md`
   item 4. Three knobs deletes it (§6: the count budget and `residual_loss_after_fec` go; L2 decides).
   **ADR-0084 frozen.**
2. **Sentence and formula.** Paper (ADR-0084): "abandonment, counted where it happens plus the verdicts not
   yet resolved, stays within the declared 1 − ρ of the source."

   ```text
   shed  ⇔  age > D(δ)   ∧   Ab + 1  ≤  (1 − ρ) · src_total
   shipped:  shed  ⇔  age > D   ∧   shed_total + 1  ≤  R(t) · src_total ,   R(t) = ε̂(t)·(1 − P_fec(r, ε̂, A*, σ²))
   ```

   - Paper form, shape: counts against counts; continuous in ρ; 0 at ρ = 1 by formula; no N term.
   - Shipped form, shape: a cumulative count against an instantaneous fraction times a cumulative count. It
     reads no ρ. When R(t) moves, it is not a bound: it opens wide while ε̂ is non-zero and closes when the
     EWMA decays.
   - **Post-hoc, block E (10 paced rows):** `bud=0.0000` on 104–117 of 120 `[SPAN]` samples per row (max
     0.0025–0.027 on the rest); final shed / source 0.0033–0.0053; refusals 11–15 × sheds. So "bud = 0 yet
     shed > 0" (liveness audit) is not a print-precision effect: ~~the budget is open on 2.5–13 % of the 0.5 s
     samples, and a shed needs it open.~~ That it is open exactly while E06 is non-zero is inferred, not printed.
   - After review: the 2.5–13 % is a floor set by the gauge's resolution, not the open fraction. `[DIAG]`
     prints the same gauge (246 more samples per row). Over both, the shed count rose in 60–152 intervals per
     paced row, and `bud` read 0 at both ends of 44–141 of them. So most openings fall between two samples.
     That a shed needs the budget open is from the code (`shed_allowed`), not from these logs.
   - After review: these counts are block E's binary, which shed at two sites (the slot site, deleted since,
     and the NACK site). Main has one, so main's counts may differ; the shape finding does not depend on the
     site.
   - Since ADR-0079 the only call site is the NACK path (`sender_phases.rs:853`).
3. **Provenance.** Paper form: ρ declared; Ab, src_total counters; D from S01. Shipped form: ε̂ is E06
   (dishonest as a probability), P_fec carries R03's cut, r is the spare-capped live rate, A* is S02.
4. **Status: ~~DERIVED~~ PLAN (formula stands, pick pending)** (in the paper, by ADR-0084; the pick is the
   owner's ADR-0084 review or the three-knobs decision). Engine: **ADR-0084 frozen**, no build proposed;
   three knobs would delete the law.
5. **Verify.**
   - What can land now (tests only, no ADR-0084 build): the bound `shed_budget_tracks_the_loss_ewma` on the
     budget's wiring (the fraction handed to `shed_allowed` is 0 at ε̂ = 0 whatever was shed before, and
     ε̂·(1 − P_fec) when ε̂ > 0, with no ρ in it).
   - The red test is owed with whichever build declares an allowance (ADR-0084's `window_rho`, or three
     knobs). `shed_allowed` itself already takes a fraction and passes at 0.01 (`net/tests.rs:212–215`);
     what is wrong is the fraction wired into it, and main has no numeric ρ to wire.
     `shed_share_stays_within_one_minus_rho`: ρ = 0.99, a loss spike with ε̂ = 0.1 and P_fec = 0; the
     shipped wiring admits 0.1·src, ten times 1 − ρ.
   - Absolute (paper form, on that build): ρ = 1 admits 0 at any age; ρ = 0.99 with src_total 10 000 admits
     exactly 100.
   - ±2 % on 1 − ρ at Realtime's 0.99: the admitted count moves by ≤ 2 % + 1.
   - Gauge: `bud=` exists; add the open fraction (`bud > 0` share of evaluations).
   - Witness: a ρ < 1 row with `shed_nack > 0`.
6. **Falsifier.** A ρ < 1 row where `bud` is non-zero on most samples and shed / source stays at or below
   its time mean: then the shipped form does act as a held fraction.
7. **Cost and order.** Docs: the ledger's paper column ("same shape") is stale. Engine waits on the owner's
   ADR-0084 review or the three-knobs decision.

**After review (2026-12-01).** Status relabelled: PLAN (formula stands, pick pending).
- The shape finding stands: a cumulative count against a fraction that is 0 on most samples.
- "Open on 2.5–13 % of samples" is withdrawn as a measure of how long the budget is open; the gauge is too
  coarse (most shed increments sit between two zero readings). The open-fraction gauge in item 5 is what
  would measure it.
- The counts belong to a binary with two shed sites; a main-era ρ < 1 row with `shed_nack > 0` is still owed.

---

## S05 receiver shed hold

1. **Triage.** Root input: E10 (the srtt the receiver borrows; the 50 ms seed on one-way rows). Three
   candidates are already on record, so no fourth is derived here:
   - paper §5.6 / §11.3: `b(δ)·SRTT` for the expiry;
   - `floor-hold.md` (merged, parked): H = windowed max of the RFC 4737 late time, for the floor pass, no δ;
   - three knobs L6: `t_rel = min(t_detect + H, t_F + H_f)`, H declared; `shed_recv_hold` deleted.
   **ADR-0084 frozen** (row C11).
2. **Sentence and formula.** Shipped sentence: "hold a hole for the δ horizon while the give-up budget lasts,
   else for two ARQ rounds."

   ```text
   H  =  srtt/2                          if  shed_on ∧ holes_given_up < ε̂_recv · frontier
      =  clamp( 4·srtt , 60 ms , 300 ms )   otherwise
   ```

   - Shape: two laws behind one predicate; the ½ is b at Realtime written as a constant; the output steps by
     the ratio 8 (or more, at the floor) when the budget predicate flips.
   - **Post-hoc, block E (all 12 rows):** `dial_frac` 0.096–0.154 on the ten paced rows and 0.043–0.051 on
     the two overdriven ones; the other branch sits on its 60 ms floor on 1.000 of its evaluations. The mean
     hold 52–58 ms is the mix of about 6 ms and 60 ms ~~(0.1119 × 6.2 + 0.8881 × 60 = 54.0, the printed mean
     on PM s42 r1)~~ (after review: that check is near-vacuous, the 6.2 ms was solved from the same mean).
   - ~~**The two ends of one deadline disagree, in both directions.** Paced rows: the sender's D is 5–7 ms
     while the receiver holds 60 ms on 85–90 % of evaluations (about 9×). Overdriven rows: the sender's D is
     110–120 ms (b × an EWMA of 223–671 ms) while the receiver never holds more than 60 ms.~~
   - After review, what the rows support:
     - **Paced rows.** The 9× compares the sender's D (4–8 ms) with the receiver's budget-closed branch. On
       the dial branch the receiver holds srtt/2, under 7.5 ms, the same order as D. What stands is that the
       premise in `shed.rs` ("the receiver gives up at the δ horizon") is false on 85–90 % of evaluations,
       where the receiver holds 60 ms instead. These are marginal shares: the logs do not pair a sender
       verdict with the receiver's branch at that instant.
     - **Overdriven rows.** Real: D ranges 73–460 ms over the row while the receiver never holds more than
       60 ms. The struck "110–120 ms = b × 223–671 ms" paired a median D with RTTs from other instants.
3. **Provenance.** srtt: E10 (seed-prone). ½: b(Realtime) by seat. 4, 60, 300: none. ε̂_recv: receiver loss
   estimate.
4. **Status: PLAN.** The work is the owner's pick among the three candidates, after the three-knobs decision
   and the ADR-0084 review. Owed measurement either way: a `[SHEDH]` line on a two-way (tunnel) row.
   **Prediction now** for that row: with the stored receiver srtt of 128–131 ms, 4·srtt is 512–524 ms, so
   the clamped branch sits on its 300 ms cap: cap_frac ≈ 1, mean hold 300 ms (a third pinned regime).
5. **Verify.**
   - Bounded today by `shed_recv_hold_delta_dial_and_legacy_fallback`.
   - Red today for any one-expression candidate: `recv_hold_has_no_step_at_the_budget_predicate` (srtt
     12 ms: 6 ms against 60 ms across one give-up).
   - Absolute: srtt 80 ms gives 40 ms on the dial branch and 300 ms (cap) on the other; srtt 10 ms gives 60 ms.
   - ±2 %: applies once the hold reads δ (candidate 1); today it reads none.
   - Bind gauges exist (`floor_frac`, `cap_frac`, `dial_frac`). Witness: `dial_frac > 0` on a ρ < 1 row.
6. **Falsifier.** For the prediction: a tunnel row whose `[SHEDH]` reads cap_frac well below 1.
7. **Cost and order.** Docs only now. Input first (E10), then the pick; engine frozen with ADR-0084.

**After review (2026-12-01).** Status unchanged: PLAN (a choice between three candidate formulas).
- "Disagree in both directions" is half supported and is narrowed as above: one direction on the overdriven
  rows (sender D far above the receiver's hold), and on the paced rows a false premise on 85–90 % of
  evaluations, not a measured 9× disagreement per verdict.
- The mean-hold arithmetic is dropped as a check.
- Addition for the ledger: seat E is partly read, not unread. `[SHEDH]` prints on 12 of 12 block E server
  logs (dial_frac 0.043–0.154, floor_frac 1.000). What is still not read there is the receiver's srtt
  input (E10's line), so the row's "seat E stays on the owed list" should name only that.

---

## S06 taper copy decision (P_lost)

1. **Triage.** **Dead on main.** ADR-0079 deleted the copy branch; the deletion is merged (roadmap
   `rate-s06-plost-derivation`: done). `emit_source.rs:755–760`: every proactive slot is coded. Paper §3.2
   records the removed law and why. The ledger row still describes it as live. Not replaced by three knobs
   (already gone). Its shed call site went with it (ADR-0079 Amendment 1).
2. **Sentence and formula.** "Proactive slots are coded; retransmission is reactive only."

   ```text
   copies per proactive slot  =  0      (every δ, ρ, N)
   ```

   P_lost stays in the paper as the single-send posterior; no engine decision reads it.
3. **Provenance.** Nothing to provenance.
4. **Status: DERIVED** (closed by deletion). No S06′ work.
5. **Verify.** Already in place: `tests/s06_no_copy.rs`, `tests/sim_s06_nack.rs` (red on the copying tree),
   the wasm bound `model_retransmit_is_reactive_and_bounded`. Post-hoc witness: `taper=0`, `plost=0` and
   `pslot > 0` on 24 of 24 S2 rows of stage A (pslot / source 0.184 at c2, 0.246 at c8).
6. **Falsifier.** `taper > 0` or `plost > 0` on any row of a binary after the merge.
7. **Cost and order.** Docs only: close the row (fix class delete), drop S06 from E01's consumer list, and
   fix the stale header comment in `emit_source.rs:20–22` with the next engine commit that touches the file.

**After review (2026-12-01).** Status unchanged: DERIVED, the only row so labelled without reservation.
The review re-read the witness: `taper=0`, `plost=0`, `pslot>0` on 24 of 24 stage A S2 rows and on 12 of 12
stage R1 S2 rows (named Realtime, pslot / source 0.194–0.259).

---

## S07 taper-cache staleness 50 ms

1. **Triage.** No input row. No derivation doc; `burst-bound.md` §9 lists "refresh at each burst start" as
   part of T's engine work. Three knobs and ADR-0084: untouched. It also caches D and the shed budget (S01,
   S04) and the grant (S10).
2. **Sentence and formula.** "The span and taper math is recomputed whenever one of its inputs can have changed."

   ```text
   shipped:    recompute  ⇔  ¬batching  ∨  ¬cached  ∨  cache_syms ≥ burst bound  ∨  age > 50 ms
   candidate:  recompute  ⇔  first symbol of a burst
   ```

   - Why the candidate matches the sentence: inside a burst the loop reads no ack, report or timer
     (`burst-bound.md` §0), so every ack-clocked input (RTT, ε̂, jitter, cwnd) is constant. Only the sender's
     own counters move (in-flight, window size, the anchor, the taper phase), by at most one burst.
   - The shipped rule counts symbols across bursts. Mean burst depth is 12–27 symbols (post-hoc), so one
     cache entry spans 2–5 bursts and the acks between them.
   - Shape: staleness in time is `min(64/λ, 50 ms)`. At 8 000–9 200 sym/s that is 7–8 ms (the code comment
     says about 3 ms); the 50 ms can bind only below 1 280 sym/s.
3. **Provenance.** 64: F03 (declared, sweep registered). **50 ms: none.** The candidate has no constant.
4. **Status: PLAN.** Two readings are missing:
   - **The refresh-cause tally** (the gauge the paper's §11.2 row asks for): `tc=first:/count:/age:/off:`.
     **Prediction now:** on stage-A-like rows count ≥ 0.99 and age ≤ 0.01 (only start-up and tail ticks,
     where src reads 212–1 127 sym/s); on Realtime and ρ < 1 rows `off:` = 1.000 (batching is out of scope
     there, S09). So the 50 ms never acts in any measured cell.
     The cell, no VM: the engine sim, N = 1, Auto, ρ = 1, the source paced either side of 1 280 sym/s
     (`SIM_PACE_MBIT` 6 and 24 at 1 200-byte symbols: 625 and 2 500 sym/s). Predicted: age share ≈ 1 at the
     low rate (64 symbols take 102 ms) and ≈ 0 at the high one (26 ms).
   - **The host ns bench** for the candidate: it refreshes once per 12–27 symbols instead of once per 64,
     2.4–5.2 × more often. The rate mix itself stays behind its own cadence cache.
5. **Verify.**
   - Red today: `taper_cache_never_outlives_a_burst` (two bursts of 10 symbols with an ack between them that
     changes the RTT: the second burst must see the new D; today it reuses the cached one).
   - Absolute: with the candidate, refreshes = bursts exactly; staleness of `spare` inside a burst of b
     symbols is bounded by `(c − i)/i − (c − i − b)/(i + b)`.
   - No δ or ρ input.
   - Bind gauge: the tally above is the bind fraction of both the count rule and the age rule.
   - Witness: `eb_bursts > 0` on the row (batching on), `pslot > 0` for the repair half.
6. **Falsifier.** An age share above 0.05 on a saturated row; or a bench that shows the per-burst refresh
   costs more than the batching saves.
7. **Cost and order.** Gauge: one diag commit. Engine change: with T (S09's node), behind gate-step2; it
   changes the binary and needs an off-Bulk guard because it moves the repair path.

**After review (2026-12-01).** Status unchanged: PLAN. The review raised nothing against this row.
- Burst depth per row is 11.9–28.2 on stage A (the "12–27" above are arm medians).
- Stage R1 (named Realtime, ρ = 1): `eb_bursts = 0` on 30 of 30 rows. That witnesses the scope bit (S09),
  and so that the tally would read `off:` there; it is not a reading of the tally.
- The red test is by reading, not run, like every other in this file.

---

## S08 Realtime duplicate source send

1. **Triage.** A hint equality (`emit_source.rs:509`). One input: `redundant_source_path` keeps only paths
   with `available() > 0`, which reads the in-flight count (E15), so the c8 readings are on today's
   under-reading count. Fully covered by `hint-keyed-continuous.md` §4.2 (formula, shape, tests, registered
   block). Three knobs: "unaffected, a
   recorded hint debt". The deletion must ship with or after ADR-0084 C1 (placement at every ρ), so the
   build is **ADR-0084 frozen**.
2. **Sentence and formula.** "Every redundant symbol is repair, priced by the rate law and placed by the
   placement law; the engine sends no unpriced copies."

   ```text
   n_dup(δ)  =  0      (duplicates per source symbol, every δ, ρ, N)
   ```

   Shape: constant, so continuous through every preset and equal at N = 1 and N = 2 (inert at N = 1 already).
3. **Provenance.** Nothing to provenance; the shipped site has none.
4. **Status: ~~DERIVED~~ PLAN (formula stands, pick pending).** Open owner pick: accept the deletion, and
   with it the loss of the incidental in-order delay at c8 named Realtime (1.7 s to 5.5–6.4 s at ρ = 1).
5. **Verify** (from the doc).
   - Red today: N = 2 engine-sim test counting first sends per path at named Realtime and at Auto with
     `RWM_DELTA=50`, equal ρ: per-path counts equal, total wire first sends = source count.
   - Absolute and ±2 %: duplicate count exactly 0 at δ_p·{0.98, 1, 1.02}.
   - Deny test: `redundant_source_path` has no production caller; the hint deny list (§4.6 of the doc).
   - Witness: an N ≥ 2 row (c8 or the N = 2 sim). c2 rows are vacuous: the alternative path is `None`.
6. **Falsifier.** At c8 named Realtime, ρ = 1, after the deletion: consumed r stays near 0.005 instead of
   about 0.25, or the slow leg's truth loss stays above 0.06.
7. **Cost and order.** The red test can land ignored now (tests only). Engine: frozen behind C1, and behind
   the owner questions the node already lists (after plan 69b). Then the registered block "hint-continuity".

**After review (2026-12-01).** Status relabelled: PLAN (formula stands, pick pending). Same kind of pick as
S05's and S10's, so the same label.
- Reading added from the review's script on §51 block 51 (`review\s08.out`; c8, named Realtime, ρ = 1, six
  rows): the slow leg takes 272 001–590 989 hand-offs for 1 214 576 sources, so at most 0.22–0.49 copies
  per source, with rr about 0. The ledger's formula "send every source symbol twice" overstates what ships:
  the copy goes out only while the other path shows `available() > 0`, on today's in-flight count (E15).
  Copies are not counted directly; this is hand-offs on the slow leg, which also carry its few originals
  and resends.

---

## S09 packing and batching scope

1. **Triage.** No input: a hint equality and the `reliable` bool (`sender_policy.rs:678`, `:737`). Fully
   covered by `hint-keyed-continuous.md` §4.3 with `burst-bound.md`. Three knobs: unaffected. The ρ conjunct
   of `emit_batch_on` is ADR-0084 item C5: **that conjunct is frozen**; the packing half and the
   `¬use_packing` conjunct are not ADR-0084 sites.
2. **Sentence and formula.** "The packer emits a symbol as soon as no further packet fits, and otherwise
   holds a partly filled symbol at most the sender hold allowance. The sender batches at every point of the dial."

   ```text
   packing:   emit  ⇔  cap − len < 3   ∨   ( pending ∧ t − t_first_push ≥ τ_h(δ) ) ,    τ_h(δ) = q(δ) · RTprop_min
   batching:  on at every δ ;  burst bound 64 (declared) until  τ_b(δ) = τ_h(δ)  can be read
   ```

   Shape: τ_h in seconds, a minimum over paths (no N term), decreasing in δ, no ρ. Full-size packets leave
   at once, so the L1 cells' wire is unchanged.
3. **Provenance.** 3 bytes: definitional (the smallest framed packet). ~~q(δ): cited (RFC 8289, the shipped
   `codel_setpoint_q`).~~ After review, q(δ): RFC 8289 gives only the band, a target of 5–10 % of the
   interval. The affine map of that band onto δ, `q = (b(δ) + 1)/30`, is a declared interpolation, and
   using a queue setpoint as a packer or burst hold is an analogy with no derivation. RTprop_min: measured, no honest estimator yet (E03); τ_h = 0 is the same formula's
   cold-start value. 64: F03, declared. The shipped 1 ms flush and the hint bit: none.
4. **Status: ~~DERIVED~~ split after review.**
   - **Fallback half: PLAN (formula stands, pick pending).** Emit on full with no hold (τ_h = 0), and
     batching on at every δ with the declared 64. No δ enters, so it is trivially continuous. Pick: the
     owner's acceptance of the Realtime changes.
   - **τ_h(δ) and τ_b(δ) half: PLAN.** It waits on an honest RTprop (E03) and on provenance for the map and
     for the use of q(δ) as a hold (item 3).
   ~~Open owner pick: recommended order is "retire the scope bit on 64 first, then replace 64 by τ_b".~~
5. **Verify** (from the doc).
   - Red today: `packer_emits_when_full` (a full symbol waits for the next push or 1 ms).
   - `packer_hold_is_tau_h` on a synthetic train; `eb_bursts > 0` at named Realtime and at Auto with
     `RWM_DELTA=50`, equal depths.
   - Absolute: q = 0.05 / 0.0667 / 0.10 at the presets; τ_h at RTprop_min 10.4 ms = 0.52 / 0.69 / 1.04 ms.
   - ±2 %: `|τ_h(f·δ_p) − τ_h(δ_p)| ≤ 0.004·τ_h(δ_p)`; packets per symbol on a fixed train differ by at most
     one packet in any symbol.
   - Gauge: `pk_end=full:/hold:/burst:` and `pk_pkts`; predicted `full:` ≥ 0.999 on L1 rows.
   - Source pin: no `use_packing`, no `ProtocolHint` comparison in `sender_policy.rs`.
   - Witness: `eb_bursts > 0` on a Realtime row; a small-packet cell for `hold:` (no L1 cell has one).
6. **Falsifier.** T2 Realtime still FAILs after the change; or any `hold:` end on a full-size L1 row.
7. **Cost and order.** Packing with τ_h = 0: an engine change that needs no input fix, queued behind
   gate-step2 (same lines as the hand-off gate). Batching at Realtime at ρ = 1: same build. Batching below
   ρ = 1: frozen with C5. τ_h > 0 and τ_b wait on E03.

**After review (2026-12-01).** Status split: only the fallback half has a formula that stands.
- The absolute values and the ±2 % bound in item 5 for τ_h belong to the PLAN half. They test the map
  `q(δ)·RTprop_min`, whose provenance is open, so they are not red-first tests of a derived law yet.
- For the fallback half the tests are `packer_emits_when_full`, `eb_bursts > 0` at named Realtime with
  depths equal to Auto at `RWM_DELTA=50`, and the source pin.
- Witness of today's scope bit, from the review: `eb_bursts = 0` on 30 of 30 named-Realtime rows of stage R1,
  against `eb_bursts > 0` on 60 of 60 Auto rows of stage A.

---

## S10 proactive repair emission (the grant and the debt)

1. **Triage.** Root inputs: r (R01), spare (K04, on the in-flight count E15), W (R07), q (E08, inert here).
   Covered, under another row's name: `repair-debt-accounting.md` (filed under C11) is this row's
   derivation; `pfec-oracle-spec.md` E1 / E2; `rate-overprovision-fix.md` §1 for the wire identity. Three
   knobs: L5 leaves r and its emission unchanged (B″'s net clamp changes r_eff only). Not an ADR-0084 site.
2. **Sentence and formula.** ~~"Repair is r per source sent: the wire consumes r as computed."~~
   After review, the sentence did not match the formula under it (r against r_eff, sources against sources
   and resends). The formula implements: "Every symbol the sender first-sends or resends earns r_eff of one
   repair, r_eff being the rate law's r capped by the path headroom." Paper §3.3 states only "r per
   source"; the resend term is C10's replacement and the cap is K04's clamp, each with its own row.

   ```text
   D  ←  min( D + r_eff , max(r_eff · W, 1) )     per source or resend sent ,   r_eff = min(r, spare⁺)
   D  ←  D − 1                                     per proactive repair sent (while D ≥ 1 ∧ W > 0)
   no other operation on D            ⇒  | repairs sent over n sends  −  n · r_eff |  <  1      (after review; was "= ⌊n·r_eff⌋", which f64 misses by 1)
   ```

   What ships instead is two stages:
   - **The grant** (`TaperBudget::accrue`) is the identity. The call passes `rate = min(r, spare)` and the
     same spare, so `grant = rate` and `owed` returns to 0 for any q and phase. Port check here: 200 000
     random calls, grant ≠ rate on 0. Its unit tests bank budget with `spare = 0` at `rate = r`, a call the
     production site cannot make.
   - **The debt** then subtracts `newly_acked·r` at every cumulative-ack advance and `nacked·r` at every
     report, floored at 0 (`sender_phases.rs:1177`, `:1333`). That emits ⌊m·r⌋ per ack cycle of m sources.
   - Shape of the shipped pair: a step function of r(δ) at r = k/m, and 0 wherever m·r < 1. Shape of the
     derived form: linear in r, no term in the send rate or the RTT, ~~no N (one bank per sender)~~. After
     review: N does enter, through r_eff = min(r, the smallest spare over active paths) and through the
     worst-ε path's r. The bank is one per sender; its input is not N-free.
3. **Provenance.** r: the rate law (its own rows). spare: measured cwnd and in-flight; the count under-reads
   today (E15). W: the live window. The 1: one repair symbol, the unit of D. The cap `max(r·W, 1)`: paper
   §4.13. The shipped q default 0.5, its [0.01, 1] clamp and the 1.0 cap: unprovenanced, and inert.
4. **Status: ~~DERIVED~~ PLAN (formula stands, pick pending)** (accounting S of `repair-debt-accounting.md`
   §2; the pick is S against U). Checked here on a port:
   2 000 sources at r = 0.437 give 0 / 666 / 800 today at m = 1 / 3 / 10 and 874 under S at every m.
   After review: that fixture is knife-edge (2 000 × 0.437 = 874 exactly). In f64 the same loop gives
   ⌊n·r⌋ − 1 at r = 0.3, 0.1 and 0.7 (599, 199, 1 399). Fixture to use: r = 0.4373, n·r = 874.6; the port
   gives 0 / 666 / 800 today and 874 under S, and the assertion is `|emitted − n·r| < 1`.
   Post-hoc: `owed=0.00` on every one of 6 757 stage A `[SPAN]` lines; pslot / source 0.184 (c2) and 0.246
   (c8) on the no-copy rows, so the ledger's "r ~ 0 on every measured cell" is stale.
5. **Verify.**
   - Red today: `debt_emits_r_per_source_at_every_ack_rate` (~~874 at m = 1, 3 and 10~~ `|emitted − 874.6| < 1`
     at r = 0.4373 and m = 1, 3 and 10; today 0 / 666 / 800)~~, at N = 1 and N = 2 (identical by
     construction)~~.
   - After review, the N = 2 test was vacuous. Replacement: two paths with spare 4.0 and 0.2513 at
     r = 0.4373 must emit `|emitted − 502.6| < 1` over 2 000 sends (r_eff is the smaller spare), and 874.6
     when both spares are 4.0.
   - After review, a seam first (zero behaviour change): the debt arithmetic is inline in two files
     (`emit_source.rs:748–752`, `sender_phases.rs:1177` and `:1333`), so no test can call it. Move the three
     operations into one type the sender owns, proven by the decision pins and an identical release binary.
   - ~~±2 % (red today): `debt_has_no_step_in_delta`: m = 3, 3 000 sources, r = 0.330 against 0.3366 gives
     0 against 1 000 today, 990 against 1 009 under S.~~ After review: that nudges r, not δ at a preset. It
     shows that the step exists in r (it sits at r = k/m, anywhere on the dial). The test owed is on δ:
     a fixed synthetic estimator, r(δ) from the rate law, δ swept across the dial and through
     δ_p·{0.98, 1, 1.02}, asserting `|emitted(δ′) − emitted(δ)| ≤ n·|r(δ′) − r(δ)| + 1` for neighbours. It
     is red today only where a neighbour pair straddles k/m, so the fixture must be built to straddle one.
   - Grant: K0 (`k0_r_zero_and_grant_is_rate`, branch pfec-oracle) pins grant = rate until the stage is deleted.
   - Bind gauges (new): `bank_cap=` (predicted 0 at W ≥ 18); `spare_bind=` = share of refreshes with
     `spare < r`. **Prediction now:** about 0 at c2 after the ramp today; after E15's fix it binds on up to
     17–35 % of c2 lines during the cwnd ramp and not after it (spare ≈ 4.0 against r ≈ 0.2;
     `inflight-count.md` §6, §9).
   - Witness: `acc=` (Σ r_eff accrued) beside `pslot=`, with `pslot / acc ∈ [0.97, 1.0]` on an off-Bulk row
     (today's proxy reads 0.75–0.95 at c2 and 0 at the 36 sym/s rows).
6. **Falsifier.** `repair-debt-accounting.md` §7.1 on plan 69 stage L: any low-rate row with `pslot > 0` or
   debt max ≥ 1 refutes "the floor zeroes every cycle". Under S: `pslot / acc < 0.97`, or `bank_cap > 0` at
   c2 / c8.
7. **Cost and order.** Open picks (coordinator / owner): S against U (the taper-truncated form, r·q per
   source at low rate); and delete `TaperBudget`'s shape with paper A.2's raw density, or keep the shape
   behind a call site that can bank.
   Docs first: paper §3.3 / §4.13 / §11.2 text is drafted in the doc's §9; retire A.2's density line. Engine change after plan 69's freeze, in one guard with the rate fix (R02 / R04), because S
   alone costs 0 to 4 % goodput at c2 at today's r. The spare clamp's reading waits on E15 and K04. The wasm
   debt cap 8.0 moves to `max(r·W, 1)` with a `GOLDEN_CAPTURE=1` re-capture.

**After review (2026-12-01).** Status relabelled: PLAN (formula stands, pick pending).
- Confirmed by the review: the grant identity and the debt arithmetic (0 / 666 / 800 against 874).
- Corrected: the fixture (a non-integer product and a tolerance of 1, not an exact floor); the sentence
  (r_eff per first send or resend); "no N" (N enters through r_eff); the N = 2 test; the ±2 % test, which
  must move δ.
- Added: a seam for the debt arithmetic before any test; and a contradiction in the paper itself: §3.3
  (line 580) still says the per-ack-cycle quantity defect "is fixed", while the ack subtraction brings it
  back.
- Stage R1 reading from the review (named Realtime, ρ = 1, no-copy rows): pslot / (rr × source) is 0.66–0.98,
  against 0.74–0.93 at c2 Auto and 0.81–0.96 at c8 Auto. Same bracket-only proxy as before.

---

## Order across the group

1. Ledger text now (docs only): close S06; record S02's reconstructed pin at W; correct S10's regime and
   point it at `repair-debt-accounting.md`; replace S03's fix class (and re-scope roadmap node
   `rate-delta-jitter-fix`, state `next`, which would build it); mark S04's paper column as a different
   shape; refresh the `emit_source.rs` line numbers.
2. Tests and gauges that leave the release binary alone: the `span_params` extraction, the S03 sim cell, the
   ignored red tests of S08 / S10, the S04 bound.
3. Diag commits: `D=` at every ρ, `astar_w=`, `J=` and the Δ bind fractions, the S07 tally, `acc=`,
   `bank_cap=`, `spare_bind=`.
4. Engine, after plan 69's freeze: S10 with the rate fix; S09's packing half behind gate-step2.
5. Waiting on inputs: S01 and S02 on E03; S07's rule on S09's build; S10's clamp on E15.
6. Frozen with ADR-0084 or waiting on the three-knobs decision: S04, S05, S08, the ρ conjunct of S09, the
   shed half of S01.

**After review (2026-12-01).** Changes to the order:
- Item 1: S02's ledger line also names c2 named Realtime; S03's fix class is re-scoped as "blind in L1 and
  blind to cross-path skew", not as harmful; add paper §3.3's "is fixed" and S05's partly-read seat E.
- Item 2: add the debt-arithmetic seam (S10) beside the `span_params` extraction. The S03 sim cell keeps
  only its N = 2 arm as evidence. The red tests that assumed their answer (S01 `d_reads_rtprop`, S02's
  wiring test, S03's FIFO test) are not landed before their picks.
- Labels: DERIVED is S06 only. S04, S08, S10 and S09's fallback half are "formula stands, pick pending".
  S01, S02, S03, S05, S07 and S09's τ_h half are PLAN.
