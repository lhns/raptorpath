# Group C: recovery decision (C01 C02 C04 C05 C06 C07 C08 C09 C10 C11 C13)

Base: main `a3aecd6e`. No engine, ledger or roadmap edit. Every reading from stored logs below is
**post hoc** (a check of a formula against data that already existed), never a score.
Scratch scripts and their per-row extracts: `ledger-plan\C-work\` (`scan.py`, `agg.py`, `rvar.py`,
`check2.py`; `lr.tsv`, `c2.tsv`, `c8.tsv`, `sa.tsv`). The tarballs were unpacked there to read
them and the unpacked logs removed afterwards (three tarballs; the scripts re-run after unpacking).

Stored rows read:
- **LR**: `docs/l1-raw/hoff68r/rep68r/diag-ld/*LR*` (9 rows; Realtime, 36 datagrams/s, c2 profile, one path).
- **block 51**: `docs/l1-raw/s51b/full/b51c2-full.tgz`, `b51c8-full.tgz` (80 + 80 rows; HB = Bulk, HA = Auto, HR = Realtime).
- **VM batch 1 stage A**: `docs/l1-raw/vmb1/sa-diag-ld.tgz` (90 rows; B0, S1, S2).

**After review (2026-12-01).** An independent review checked this file against the code and the
same logs (its scripts and extracts: `scratchpad\review-C`). The file is revised in place. A claim
that changed is ~~struck through~~ and kept, and each row that changed ends with an "After review
(2026-12-01)" note. Two things hold for every count below: the "80 + 80 block-51 rows" pool 14 arms
(AM, AP, BM, BP, HA, HB, HR, I1–I4, NA, RM, RP) and include the smoke rows, and "c2 Bulk / Auto /
Realtime" always means the arms HB / HA / HR only.

**A naming trap.** In `three-knobs.md`, `rho-step-sites.md`, `adr84-engine-brief.md` and
`skip-rule-efficiency.md`, "C3, C4, C8, C9–C11, C12" are the paper's §11.3 debt rows (ledger G03,
G04, G08–G12), not ledger rows C03–C12. "L6 replaces C9–C11" says nothing about ledger C09–C11. The
triage below was done from code sites, not from the ids.

## Summary

| row | status | what is open | waits on |
|---|---|---|---|
| C01 | DERIVED (`perleg-clock-paper.md` §2) | ~~picks A2 and R1/R2; R2 is ADR-0084 frozen, R1 adds a ρ step~~ | ~~the owner's R1/R2 ruling;~~ E11 (same change); store fix for the input's size |
| C04 | DERIVED (same doc; replaced by C01 at N = 1 plus branch A) | ~~same picks~~ | C01 |
| C05 | DERIVED (same doc; dominated, kept one session) | `supp_dom` counter, then delete | C01 |
| C02 | PLAN | two truncation gauges; the 20 has no provenance; the domain condition is `store-law.md` §3.4 | F01 (store law); C01 branch A |
| C06 | PLAN | ~~one ack-timeout formula per leg;~~ it is the detector at low rate | C01 (shares θ and t_live), E11 |
| C07 | PLAN | ~~the receiver's own measurand (a resend-closed age stream, which does not exist yet);~~ the ρ-selected caller is ADR-0084 frozen | F01; G12 |
| C08 | PLAN (paper) | two cost formulas, a PINNED tag, a reverse-load gauge | nothing (docs); the load falls with F01 |
| C09 | PLAN | the period budget reads 0 on 2–17 % of ticks and 3–12 % of reports are discarded; the cap is an absolute count | E15, and a gate that reads the count |
| C10 | DERIVED (`repair-debt-accounting.md` §6) | S/U pick; `mgn_up=` gauge | C11, E06, plan 69 freeze |
| C11 | DERIVED (`repair-debt-accounting.md` §1–§5) | S/U pick | R01 (rate fix at c2), plan 69 freeze |
| C13 | PLAN (delete; nothing left to derive) | the law has no reader on main | nothing; the paper's T_cut text goes with three-knobs L5 |

**After review (2026-12-01): what changed in this table.**

| row | status now | what is open now | waits on |
|---|---|---|---|
| C01, C04, C05 | DERIVED in the derivation doc; **the text is not in the paper yet** (§7.1 still says "At one path the law does not suppress at all") | no pick is left: R1 is not allowed, A2 is the doc's default, g is kept by ruling | the paper text (can land now); the engine change waits on the ADR-0084 freeze, since only R2 is admissible |
| C06 | PLAN, **candidate withdrawn in part**: the c + 4·v term does not stand | what is left is C01's θ evaluated on a timer, with a ceiling; the low-rate detector has no derived clock | C01's engine change (so the ADR-0084 freeze); a rate-invariant dispersion estimator for the low-rate case |
| C07 | PLAN, **candidate withdrawn**: R as the input is not justified | which quantity the refresh reads; E10 stays a prerequisite | F01; E10 (ships together, node `rec-fix-refresh-clock`); G12 |
| C09 | PLAN | as before, with the observable and one falsifier corrected | E15, and a gate that reads the count |
| C10, C11 | DERIVED | S is already the paper's bank line (§4.13); the open question is whether the engine follows it | R01, plan 69 freeze |
| C13 | PLAN (delete) | the delete list was incomplete | nothing |

---

## C01: per-path time threshold

1. **Triage.**
   - Root inputs: E11 (the pool, max over legs) and the clock `max(SRTT_j, EWMA_j)`.
   - Covered by `perleg-clock-paper.md`, complete: law (§2), unclocked flights (§3), ρ arming (§4),
     shape checks and red tests (§5), registered prediction (§6), paper text (§7), ledger text (§8).
   - Three knobs: not replaced. L2 (`a(s) + ô < T`) is a second condition on the same detection.
   - ADR-0084: pick R2 edits `recov_mp = gates.recov_mp && reliable && !generation`
     (`net/sender_policy.rs:692`), which is §11.3 C3 / ledger G03. **ADR-0084 frozen**: R2 is not to
     be built. R1 is not a free fallback: it extends a ρ-selected arm to every single-path cell, a ρ
     step at N = 1 that does not exist today (§4 of the doc; CLAUDE.md forbids copying that pattern).
     ~~So the paper text and the host tests can proceed, and the engine change waits on the owner's
     R1/R2 ruling either way.~~ (see the note below)
2. **Sentence and formula.** A reported hole is lost when its live flight has been out 9/8 of its own
   path's loop clock, floored at g, or when 3 later symbols of its original path are known delivered.

   ```text
   c_j = max(SRTT_j, EWMA_j) ;   θ(s) = max(9/8 · c_{p(s)}, g) ;   lost(s) ⇔ t_live unknown ∨ now − t_live(s) ≥ θ(s) ∨ fast(s)
   ```

   Shape: µs against µs; order N⁰ (a flight on j reads only c_j); monotone in c_j; anchors
   c = 206 ms → 231 750 µs, (20, 200) ms → 22 500 / 225 000 µs, unclocked (A2) → 11 250 µs. Sentence
   and formula agree.
3. **Provenance.** t_live, p(s), SRTT_j, EWMA_j: measured (engine stamps and echo). 9/8: cited
   (RFC 9002 §6.1.2). **g = 10 ms: no provenance**, kept by ruling; the derived value is 1 ms
   (`TIMER_GRANULARITY_US`), its own later arm.
4. **Status: DERIVED.** ~~Picks owed: A1/A2/A3 for an unclocked leg (A2 recommended), R1/R2 for ρ.~~
5. **Verify.** Red-first host tests 1–7 of `perleg-clock-paper.md` §5.
   - Red on main today: test 1 (N-continuity: the decision for a flight on j must be bit-identical
     with and without a second idle path; main runs the age gate at N = 1) and test 2 (locality:
     moving path i's clock must not move j's cooldown; main reads the pool).
   - Absolute anchors: test 3. Dial continuity: test 7 (bit-identical at δ = preset · {0.98, 1, 1.02};
     under R2 also bit-identical at ρ ∈ {0.97, 0.99, 1}; ~~under R1 the C3/C4 bound tests extended to
     N = 1, which record the ρ step instead of removing it~~).
   - Bind gauge for the floor: `pf=` (exists; 0 at c2 and c8, 1.2–17 % at c1d, 0–7 % at c1s).
   - Witness: `mpr … supp=…/…/law > 0` at N ≥ 2, `fast > 0` at c2 after branch A.
6. **Falsifier.** `supp_dom ≠ 0` on any row; c8 p0 re-fire interval not shorter than main's; `y`
   (young fires) at c1d above main's row range.
7. **Cost and order.** Paper text and host tests now. Then, ~~after the owner's R1/R2 ruling,~~ an engine
   change with a `binid: expected-change` line, and guard v2 plus the off-Bulk and ρ < 1 stages of
   §6. Ships with E11, C04, C05. Its input stays inflated by the sender's standing queue until the
   store fix (F01, E03, E04).

**After review (2026-12-01), C01.**
- **"DERIVED" means derived in `perleg-clock-paper.md`, not in the paper.** §7.1 of
  `fec-arq-model.md` still carries the old block and the sentence "At one path the law does not
  suppress at all". Under FORMULA-FIRST the law is not shippable until §7 of the derivation doc
  lands in the paper. That is a docs step and can be done now.
- **No pick is left.** R1 is not allowed: it copies a ρ-selected arm onto every single-path cell.
  A2 is already the doc's default for an unclocked leg. g = 10 ms is kept by ruling. So the only
  admissible arming is R2, and **the engine change waits on the ADR-0084 freeze ending**, not on a
  ruling between two options.
- **A naming slip of my own.** "The C3/C4 bound tests" in item 5 are the paper's §11.3 rows C3 and
  C4, which are ledger G03 and G04 (`rho1_debt_bounds::c03_recov_mp_steps_only_at_rho_1`,
  `c04_recov_sp_steps_only_at_rho_1`), not ledger C03 and C04. With R1 out, that clause is moot.

## C04: legacy age gate srtt/2 (the N = 1 law)

1. **Triage.** Root input: E11's pool against an age from the original send. Covered by
   `perleg-clock-paper.md` §1, §2, §7.4. Three knobs: no. ADR-0084: as C01 (the gate stays wherever
   the law is not armed; under R1 that is every ρ < 1 cell).
2. **Sentence and formula.** There is no separate N = 1 law. C01's rule runs at every path count, and
   at one path the packet threshold answers a hole at its first report, because the report's SACK
   ranges carry the later deliveries (branch A).

   ```text
   today:  ripe ⇔ now − t_orig ≥ SRTT_pool / 2          replaced by:  lost(s) of C01, no N term
   ```

   Shape of today's law: it steps at N = 1 → 2, and it reads the original's send time, so after one
   retransmit it is always ripe. Measured: it never suppressed (`supp=…/0/…` on 48/48 single-path
   rows; on the 9 LR rows `supp=1–3/0/0`).
3. **Provenance.** 1/2: none (pre-RFC). The replacement adds no symbol.
4. **Status: DERIVED** (as a deletion ~~at ρ = 1~~; after review: at every ρ, with C01's R2, once
   the ADR-0084 freeze ends. Its text is not in the paper yet either).
5. **Verify.** Test 4 of §5 (a single-path drive where the top gap of the first report has ≥ 3
   delivered seqs above it must fire through `fast` on that report; red on main, `fast = 0` on every
   single-path row). Witness on the VM: `fast/fired` at c2 in 0.85–0.94.
6. **Falsifier.** `fast/fired < 0.8` at c2: the SACK hand-off is not executing (branch B).
7. **Cost and order.** Same change as C01. The paper correction (§11.2 says "runs only when per-path
   detection is off"; it is the N = 1 law) can land now, docs only.

## C05: per-sequence retransmit cooldown

1. **Triage.** Root input: E11. Covered by `perleg-clock-paper.md` §2 (dominance) and §6. Three
   knobs: no. ADR-0084: only through C01's arming.
2. **Sentence and formula.** A sequence is not resent while its last resend may still be in flight on
   that resend's own path.

   ```text
   resend s only if  now − t_retx(s) ≥ max(c_k, g) ,   k = path of the last retransmit
   ```

   Shape: N⁰; θ(s) = max(9/8·c_k, g) ≥ max(c_k, g) from the same record, so wherever C01 is armed the
   cooldown can only suppress what C01 already suppresses. It is then a dominated gate, not a law.
3. **Provenance.** c_k measured; g as C01 (none).
4. **Status: DERIVED** (kept for one measured session, then deleted from the armed branch).
5. **Verify.** Test 6 (dominance over a randomized drive, `supp_dom = 0`), test 2 (locality, red on
   main). Bind counter `supp_dom` with `supp_cool > 0` on the same row as its witness.
   After review (2026-12-01): test 6 is also red on main at N ≥ 2. The cooldown reads the pool and
   the threshold reads the flight's own leg, so on the fast leg the cooldown suppresses seqs the law
   has already ripened.
6. **Falsifier.** Any `supp_dom > 0`.
7. **Cost and order.** With C01. Where the law is not armed (generation seat, `RWM_RECOV_MP_LAW=0`~~,
   ρ < 1 under R1~~) the cooldown is the only re-fire limiter and stays.

---

## C02: packet threshold 3 and the 20-gap report horizon

1. **Triage.**
   - Root inputs: the store size (F01), which sets how many hole runs are open, and the report's
     capacity.
   - Covered in part by `store-law.md` §3.4 (the coupling of store size and horizon, as a domain
     condition, with measured H' per horizon) and by `dup-diag.md` / paper §7.1 for stale reports
     (C03, on main). Not covered: a derivation or verdict for the two literals 20 and 64.
   - Three knobs: no. ADR-0084: no.
   - Owner rulings (node `rec-leverb-guard`): lever B (a 64-gap sender horizon) is a workaround and
     stays parked; "C02's 20-gap literal is answered after the store law, from a horizon bind gauge".
     This plan does not propose lever B.
2. **Sentence and formula.**
   - Sentence (packet threshold): an original is lost once 3 later symbols of its own path are known
     delivered.
   - Sentence (horizon): every loss hole is listed to the sender before its time threshold ripens.
     (A reorder hole that is hidden for its short life costs nothing; it heals by itself.)

   ```text
   fast(s)   ⇔  #{ q > s : q delivered, path_orig(q) = path_orig(s) } ≥ 3
   visible   =  the G oldest open hole runs ,   G = min(G_snd, G_wire) = min(20, 64)
   G_wire    =  ⌊(1155 − 72 − 48) / 16⌋ = 64 ranges, so 64 gap runs at a stalled frontier
   domain    :  ε_run · P  ≤  κ · G        (open loss runs against the horizon; store-law §3.4)
   ```

   - Shape check, and it fails. The demand ε_run·P is runs per symbol times symbols in transit: it
     grows linearly with rate, with transit time and with the path count. G is a fixed count per
     report, per connection. So the sentence holds only below a transit
     P_h = κ·G/ε_run. Measured at c8: P_h(20) ∈ (1.9 k, 2.5 k) with ε_run ≈ 4.5·10⁻³, so
     κ = 0.43–0.56; the pool on main holds 4 096.
   - Outside the domain the law is DEGENERATE: p0 holes reach it at ≈ 3.5 s age (ledger).
   - Packet threshold shape: N⁰, a count. Its detection delay is (3 − 1)/λ_path: 0.2 ms at 10 k
     symbols/s, 56 ms at LR.
3. **Provenance.**
   - 3: cited (RFC 9002 §6.1.1). On these cells it is not measurable: every cell sets netem `rate`,
     so no leg reorders (measurement-discipline rule 19) and any k ≥ 1 gives zero spurious fires.
   - G_wire = 64: a resource bound (one control datagram; RFC 9000 §14's 1 200-byte minimum less
     45 header, 72 base, 48 margin; `net/sack.rs:491-525`).
   - **G_snd = 20: no provenance** ("a report-size choice").
   - ε_run: measured (the `[TRUTH]` loss and burst length per leg). P: measured (`win`, `srel`).
   - κ: measured at one cell only (c8, §54b); not derived.
4. **Status: PLAN.**
   - **(a) Gauges, host only.** One truncation counter per clamp: `gtrunc=` in `sack_to_gaps` (reports
     cut at 20 with ranges left) and `strunc=` in `received_sack_ranges` (reports cut at 64 with runs
     left). Main has neither; `[SACKI] ranges/reports` is the only proxy for the 64.
     After review (2026-12-01): the first counter already exists. Commit `103482c7` (the store-law
     B-1 gauge) has `[SLAWC] gaptrunc` / `gaptrunc_frac`, with a test and a parser; the E-tree rows
     read `gaptrunc=0` with it. It is in main's history but not in main's tree today (`git grep
     gaptrunc` on HEAD is empty). Reuse it; only the 64-range counter is new.
   - **(b) Stored-log reading, done here (post hoc).** `[SACKI] ranges/reports`, median [row range]:
     c2 Bulk 4.1 [3.9–4.1], c2 Auto 4.6 [3.7–4.9], c2 Realtime 4.4 [3.9–4.7]; **c8 Bulk 63.6
     [62.6–63.7], c8 Auto 63.5 [63.0–63.8]**, c8 Realtime 11.1 [7.9–17.3]; LR 1.0. So the 64 binds on
     essentially every c8 Bulk and Auto report, and never at c2 or LR.
   - **(c) Engine-sim cell** (`raptorpath/tests/sim_*`, `--features sim,test-seams`): two legs
     100 Mbit/5 ms and 20 Mbit/20 ms, independent loss 0.34 % and 1.0 % (c8's loss-run rates; the sim
     has no burst loss yet), pool 4 096 against 640. Readouts: the new counters and `[HOLD]`
     (`age_p90_us`, `ripe_frac`: the hole's age at its first report). Prediction now: at pool 4 096
     `gtrunc/reports` ≥ 0.9 and first-report age p90 > 1 s; at pool 640 first-report age p90 < 100 ms
     with `gtrunc/reports` still ≥ 0.2 (store-law §6 reads visibility 0.30 at W = 1 280: truncation
     alone is not the harm, old holes are).
   - **(d) VM reading, inside the store-law session (no arm of its own):** on the store-law arm at c8
     and c2, Bulk and Auto, read `gtrunc/reports`, `strunc/reports`, `[SACKI] ranges/reports`, old
     holes (`[RANK]`) and `[HOLD] ripe_frac`. Prediction now, c8: old holes ≈ 0; p0 `ripe_frac` ≤ 0.2
     (0.98 at pool 2 048 against 0.13 at pool 640 today); `[SACKI] ranges/reports` < 40;
     `gtrunc/reports` still ≥ 0.2, from short-lived reorder runs. The decider is the one the owner
     named, the bind gauge: if old holes stay at 0, the 20 truncates only holes that heal by
     themselves, and its value is a declared report-work bound with a gauge. Whether it then stays 20
     or becomes the wire's 64 is the owner's parked question (lever B); this plan runs no 64 arm.
5. **Verify.**
   - Red by construction today: a gauge-reachability test for `gtrunc=` and `strunc=` (the counters
     do not exist).
   - Predicted red, not yet shown: an engine-sim test at the c8-like cell, pool 4 096, asserting "p90
     age of a loss hole at its first report ≤ θ". A hole behind 20 older loss runs is not listed.
   - Absolute: `sack_to_gaps` on more than 20 isolated ranges above a stalled frontier returns the 20
     oldest runs (~~pinned today, `net/tests.rs:1441-1446`~~; after review: that test pins only the
     list's length, 20. That the 20 are the oldest is read from the code, not pinned). `MAX_SACK_RANGES = 64` is pinned
     (`window_ack_sack_size_fits_the_control_datagram`).
   - N = 1 and N = 2: the domain inequality with one leg and with two equal legs (demand doubles, G
     does not).
   - Witness: `fast > 0` (c8: 9–178 per Bulk row, 6 356–17 070 per Realtime row; 0 on every c2 and LR
     row, which is C04).
6. **Falsifier.** Under the store law old holes still accumulate at c8 (p0 `ripe_frac` > 0.5): then
   the horizon binds inside the law's domain and κ·G/ε_run is wrong. Or `gtrunc ≈ 0` on main's c8
   rows: then the 3.5 s ages have another cause.
7. **Cost and order.** (a) and (c) host only; (d) rides the store-law VM session. Waits on F01
   (store law) by owner ruling, and on C01's branch A, which changes this law's evidence source: the
   delivered set D then comes from the SACK ranges, not from intervals re-inferred from at most 20
   gaps.

---

## C06: tail-sweep timeout

1. **Triage.**
   - Root inputs: E11 (pooled clock) and the clamp [25, 100] ms.
   - No derivation doc. `perleg-clock-paper.md` leaves it out ("until C06 has a derivation"). The
     paper (§7.4) records the earlier `SRTT + k·σ` clocks as failed, for three reasons: α was priced
     from the tail-loss target (k = 316), σ̂ was unstable across c8 reps, and only 0.59 % of fires
     were timer-driven.
   - Three knobs: not replaced. It sets the detection age a₁ that L2 reads.
   - ADR-0084: no.
   - The ledger's fix direction, "derive from self-heal lateness F", does not fit: a flight with no
     successor has no later arrival to be late against, and F is empty at one path (§11.2 says so).
     The roadmap's done criterion (`rec-recovery-timeouts`: "on the store law's hold time H") does
     not fit either: H prices waiting for a self-heal (§7.3), and the tail sweep waits for an
     acknowledgement, not for a self-heal.
2. **Sentence and formula.** The comment at the constant states the sentence: the timeout "must sit
   above the ack arrival time". So: the oldest unacknowledged flight is re-presented when its
   acknowledgement is overdue on its own path.

   ```text
   today:      T = clamp(2 · SRTT_pool, 25 ms, 100 ms)                           from the last activity
   candidate:  T(s) = max( 9/8 · c_{p(s)} ,  c_{p(s)} + 4 · v_{p(s)} ,  g )      from t_live(s)
   ```

   **After review (2026-12-01): the `c + 4·v` term is withdrawn.** See the note at the end of this
   row. The struck bullets below rested on it.

   - Shape check of today's formula: it fails its own sentence. Where the loop exceeds 100 ms the
     timeout sits below the ack arrival time. Post hoc: loop 207 ms (c2 Bulk), 247 ms (c2 Auto),
     180–319 ms (c8 p0), 177–2 268 ms (c8 p1), against T = 100 ms on every row
     (`w_us_p95 = 100 000` on 160/160 block-51 rows and 90/90 stage-A rows). The timer then expires
     6.8–8.9 times per second at c2 and 8.0–9.3 at c8 for the whole run (block 51), and only 3.1–28 %
     (c2) and 0–2.9 % (c8) of expiries fire; the rest are suppressed downstream. It is a 100 ms poll,
     not a timeout.
   - Where the rate is low the timer is the detector, not a backstop. LR, 9/9 rows: the timer causes
     73–85 % of all fires (`[FCAUSE] timer_frac`), because the next symbol comes 27.8 ms later and the
     sweep fires at 25 ms. There T sits on its **floor**: `w_us` p05 = p50 = 25 000 µs on 9/9 rows
     (p95 25 000 on 8, 25 044 on one), against 2·SRTT = 22.5–22.9 ms.
   - Candidate shape: µs; N⁰ (reads only the flight's leg); monotone in c and v; the max keeps it at
     or above C01's θ, so the sweep is never suppressed by the time threshold and never polls.
   - ~~The candidate is the `SRTT + k·σ` family again, and says so. What differs: k = 4 is cited, not
     priced from the contract; the deviation is RFC 6298's mean deviation, not the variance EWMA that
     was unstable; and the claim is narrow. It is predicted inert at c2 and c8 (apart from ending
     the 100 ms poll) and to move only where the timer is the detector, which no earlier battery
     measured.~~
   - ~~Anchors: LR (c 11.3 ms, v 1.6 ms) → 17.7 ms; c2 Bulk (207, 0.5) → 232.9 ms; c8 p1 Bulk
     (223, 2.0) → 250.9 ms; cold leg → g.~~
3. **Provenance.**
   - c_j: measured (as C01). 9/8: cited (RFC 9002 §6.1.2).
   - ~~4 and the mean-deviation form: cited (RFC 6298 §2, RFC 9002 §6.2.1 PTO). Not priced from the
     contract; that was the Cantelli arm's error.~~
   - v_j: the engine's `rvar_us` gauge (RFC 6298 RTTVAR, `scheduler/copa.rs:975`), **today a gauge
     only**. ~~Post hoc it is stable across rows of one arm: 0.4–0.6 ms on the 13 c2 Bulk and Auto
     rows, 0.2–0.3 ms on the 7 c2 Realtime rows, 1.5–1.7 ms on the 9 LR rows, 0.8–2.3 ms on c8 p1.
     `[QCLK] sigma_us_mean` is less stable at c8 (3.5–12.0 ms within one Bulk arm).~~ The estimator
     needs its own ledger row before it gates anything.
   - g: none (as C01).
   - 2, 25 ms, 100 ms (today): none.
4. **Status: PLAN.**
   - ~~**Component bench first** (`tests/recovery_bench.rs`, the pure law): the candidate against
     today's at (c, v) from the anchors above.~~
   - ~~**Engine-sim cell:** one path, 10 ms RTT, 2.5 % loss, 36 symbols/s (LR) and 9 500 symbols/s
     (c2-like). Prediction now, LR: timer share of fires stays ≥ 0.7; the mean age of a fired hole
     (`[DIAG] mpr … age=`, 24–28 ms on the LR ticks today; `[SUCC]` cannot see a hole the sweep
     closes before the receiver detects it) falls to 17–19 ms; spurious resends ≤ 1 per 200 sources.
     c2-like: timer expiries fall from ≈ 7.5/s to < 0.5/s; fires, goodput and in-order delay
     unchanged.~~
   - ~~**VM stage** (only if the sim holds): 68r's LR cell, base against candidate, 6 + 6 rows,
     Realtime ρ = 1, plus a c2 Auto guard leg. Prediction: `w_us_p50` and `mpr … age=` 17–19 ms at
     LR; receiver duplicates inside base's row range. **Inert at c2 and c8** on every scored column:
     this is the INERT-AS-DERIVED outcome there, stated now.~~
   - After review (2026-12-01): the plan that replaces these three is in the note below.
5. **Verify.**
   - Red by construction today: "T(s) ≥ c_{p(s)}" (the comment's own bound) at c = 206 ms. Main
     returns 100 000 µs, and `net/tests.rs:1090` pins that value.
   - Red by construction today: locality, "a slower second leg does not move the timeout of a flight
     on the first" (main reads the pool, `net/mod.rs:2797-2800`).
   - ~~Absolute anchors as listed;~~ N = 1 and N = 2 with clocks (20, 200) ms ~~and v = 0~~: 22 500 and
     225 000 µs per leg, and the first is unchanged when the second leg is removed.
   - It reads no δ or ρ: the ±2 % test is bit-identity at the presets.
   - Bind gauges: floor-g bind fraction, ~~and which of the three max terms wins,~~ in `[QCLK]`. Today's
     clamp gauge already reads "always bound" (100 ms at c2 and c8, 25 ms at LR).
   - Witness: `[FCAUSE] timer > 0` and `sweeps > 0` in the cell (LR: 38–45 per row).
6. **Falsifier.** ~~At LR the spurious-resend rate rises above 1/16 of timer fires (RACK's budget, the
   paper's own bar), or the hole age does not fall: then c + 4v is not the ack-arrival quantile on
   this loop.~~ At c2 or c8 any scored column moves beyond A/A: then the sweep was doing more than
   polling.
7. **Cost and order.** Engine change plus VM, small. After C01 (it shares θ, t_live and the per-leg
   clock) and with E11. ~~It does not wait on the store law, contrary to the roadmap node.~~

**After review (2026-12-01), C06.**
- **The deviation term fails my own falsifier before any run.** At LR the candidate T moves between
  12.8 and 29.1 ms from tick to tick on the stored rows (`c06_review.py`, the 9 LR rows): v is an
  EWMA of gain 1/4, about four samples, fed 36 times a second. The c2 profile's netem delay is 5 ms
  ± 3 ms each way, so the RTT spans about 5–17 ms around a mean of 11.3 ms (stored minimum
  5.1–5.8 ms). A T that dips to 13 ms fires on acknowledgements that are merely late.
  - The review's two-way jitter model gives about 20–33 spurious timer fires per 2 160-source row,
    against 38–45 true ones. My own smaller model (`c06_review.py`: RTT = 1.3 + U[2, 8] + U[2, 8] ms,
    SRTT gain 1/8, deviation gain 1/4, 200 seeds) gives 5–13 (p10–p90). Today's fixed 25 ms gives 0
    in both.
  - My falsifier was "above 1/16 of timer fires", about 2.6 per row. My prediction was "≤ 1 per
    200 sources", 10.8 per row. They contradict each other, and either model breaks the falsifier.
- **"Not the unstable variance EWMA" was a reduction artefact.** `rvar_us` and `sig_us` are fed at
  one site, from the same deviation, at the same gain (`scheduler/copa.rs:963-978`); they track each
  other within 15–25 % by tick median. I compared medians of `rvar_us` with `[QCLK] sigma_us_mean`,
  which is a mean of a max over paths, and on arm BM, which I mislabelled Bulk.
- **Rate invariance, the paper's own bar (§7.4), is not shown.** v reads 0.22 / 0.48 / 0.52 / 1.6 ms
  across c2 Realtime / Bulk / Auto / LR on the same netem profile. `s06-plost-resend.md:240-246`
  already records the objection: neither a stand-in nor `rvar_us` is the dispersion a send-to-report
  clock needs.
- **At c2 and c8 the candidate was never more than C01's θ on a timer.** There 4·v is far below c/8,
  so T = 9/8·c: inert trivially, not as a finding.
- **The anchors held for today's inflated store only**, and I dropped half of the constant's own
  sentence. Its comment gives an upper bound too: the timeout must sit "below the receiver's reorder
  hold (60 ms floor) plus the inner-TCP RTO (~200 ms)". With loops of 207–2 268 ms, 9/8·c is above
  that bound on every c2 and c8 row today.
- **What still stands** (measured, post hoc): the 100 ms cap sits below the loop at c2 and c8, so
  the timer expires 6.8–9.3 times a second and is a poll; the input is the pool, so a slow leg
  moves a fast leg's timeout; at LR the timer causes 73–85 % of fires and sits on its 25 ms floor;
  and that floor is what keeps LR at 0 spurious fires.
- **Revised plan.**
  1. One clock, no new term: the tail timer is the instant C01's θ(s) ripens for the oldest
     unacknowledged flight, `t_live(s) + θ(s)`, per leg, **with a ceiling**. The ceiling's sentence is
     the comment's (the consumer's own retransmit timer); its value has no provenance yet and needs
     one, plus a bind gauge. Predicted now: bind fraction 1.0 at c2 and c8 on today's main (the loop
     is above any such ceiling), falling only with the store fix. So this part waits on C01's engine
     change (the ADR-0084 freeze) and reads honestly only after F01.
  2. The low-rate detector stays open. The measurand is an upper quantile of the ack loop on the
     flight's leg. No estimator on record meets §7.4's rate-invariance bar, and 9/8·c alone is far
     too tight there (my model: about 630 spurious per row). Until one exists the 25 ms floor stays,
     recorded as PINNED(LR: floor) with "0 spurious at LR" as its measured merit and no derivation.
  3. Any stage carries a ρ < 1 row. The sweep runs at every non-generation seat: the retransmit
     buffer is filled there (`net/emit_source.rs:504`).
- **Tests that survive:** locality (red by construction on main), and "T(s) ≥ c_{p(s)} wherever the
  ceiling does not bind" (red on main at c = 206 ms).
- **Status stays PLAN**, narrower than written. The summary's "does not wait on the store law" is
  withdrawn.

## C07: receiver hole refresh

1. **Triage.**
   - Root inputs: E10 (the receiver's SRTT) and the clamp [25, 100] ms.
   - No derivation doc. Node `rec-fix-refresh-clock` is blocked on the store fix.
   - ADR-0084: the caller is ρ-selected (`net/receiver.rs:734`, `if recv_window_reliable`: refresh at
     ρ = 1, hold expiry below). That is §11.3 C12 / ledger G12. **ADR-0084 frozen** for the caller.
   - Three knobs: L6 replaces the expiry half (the hold). The refresh itself stays: an open hole must
     be re-advertised at every T.
2. **Sentence and formula.** While no data arrives, the receiver repeats its hole list when the
   repair it last asked for is overdue.

   ```text
   today:      refresh = clamp(2 · SRTT_recv, 25 ms, 100 ms) ;  100 ms with no sample
   candidate:  refresh = max( R̄ + 4 · V_R ,  g ) ,   R = age at fill of a hole closed by a resend, from its first report
   ```

   **After review (2026-12-01): the candidate is withdrawn.** See the note at the end of this row.

   - It fires only when the gap-ack cadence has stopped: at the end of a burst, or when the sender
     is paused on a full store. Post hoc, fires caused by the refresh per row (`[FCAUSE] gap_refresh`):
     c2 0–10, LR 0–1, **c8 Bulk and Auto 30–790**, c8 Realtime 0–31. So it matters at c8 on main only,
     which is the store defect's cell.
   - Shape check of today's formula: its input is not the quantity the sentence needs. At c2 the
     receiver's SRTT is ~~measured,~~ 7.5–14.8 ms (after review: one latched value per row, see the
     note), a network round trip, while the repair loop is
     197–246 ms (`[SUCC] orig_p50`; at one path 99–100 % of the holes a source arrival closes are
     closed by a resend, `rtx_n/orig_n`). The clamp's floor then sets the output: exactly 25 000 µs on
     52/80 block-51 c2 rows and at most 29.6 ms on the rest (p05 = p95 within each row). At c8 the
     input is the 50 ms seed and the output 100 000 µs on 73/80 rows; the other 7 are Realtime rows
     at 71–99 ms.
   - ~~Candidate shape: µs; N⁰ if R is kept per original path; monotone; reads a quantity the receiver
     observes itself, so E10's seed drops out.~~
3. **Provenance.**
   - R: measurable at the receiver, **but no stream exists for it at two paths.** `[SUCC] orig_*` is
     "closed by a source arrival", which at two paths is mostly reorder self-heal: `rtx_n/orig_n` is
     0.05–0.08 at c8 Bulk, 0.29–0.48 at c8 Auto, 0.92–0.95 at c8 Realtime. R needs a
     resend-closed age stream (the receiver knows a retransmit by its flag, as `rtx_n` shows).
   - 4: cited (RFC 6298). g: none. The cold value (no closed hole yet): **none**; today's 100 ms has
     no provenance either.
   - 2, 25 ms, 100 ms (today): none. The refresh-floor lift found nothing below 25 ms at 3/3 cells
     (paper §10), so a shorter cadence is measured worthless there.
4. **Status: PLAN.**
   - **Stored-log fit, done here (post hoc), one path only:** R p50 197 ms (c2 Bulk), 229–246 ms (c2
     Auto), 115 ms (c2 Realtime), 10.2–13.3 ms (LR). ~~The candidate would read about 5–10× today's
     value at c2 and 0.5–0.7× at LR.~~ **No c8 figure:** the stored logs print no resend-closed age at
     two paths (see item 3), so the c8 value is unknown until that stream exists.
   - **Gauge first:** the resend-closed age stream (p50, mean and mean deviation, per original path).
   - ~~**Engine-sim cell:** one path, lose the last 3 symbols of a burst and the first gap ack.
     Prediction now: recovery completes at about R̄ + refresh after the loss on both arms; the
     candidate sends 1 refresh per repair loop where today sends 8–9 (c2-like loop 200 ms, 25 ms
     cadence).~~
   - **VM stage:** with the store-law session (c8, Bulk and Auto, 6 + 6). Prediction now: under the
     store law `gap_refresh` fires fall below 30 per row on both arms~~, and the candidate is inert on
     every scored column~~. On today's main at c8 a longer refresh would lengthen the stalls it now
     ends, which is why it must not ship before the store fix.
5. **Verify.**
   - Red by construction today: "refresh ≥ the measured repair loop" at R = 200 ms with a receiver
     SRTT of 11 ms: `hole_nack_refresh` returns 25 ms, and it has no argument that could carry R.
   - ~~Absolute: R̄ = 200 ms, V = 5 ms → 220 ms; cold → the declared cold value; N = 1 and N = 2 with
     per-path R of (20, 200) ms.~~
   - No δ or ρ in the formula: bit-identity at the presets. The ρ-selected caller keeps its G12 bound
     test.
   - Bind gauge: floor-g and cold-value bind fractions in `[QCLK] site=receiver` (exists; today it
     shows the clamp bound on every row read).
   - Witness: `[FCAUSE] gap_refresh > 0`.
6. **Falsifier.** ~~In the sim, a stalled hole whose resend was lost recovers later under the candidate
   than under 25 ms by more than one repair loop; or~~ `gap_refresh` stays high at c8 under the store
   law (then the refresh is not only a stall artefact).
7. **Cost and order.** Engine change plus VM. Waits on F01 (store law). ~~E10 is no longer a
   prerequisite if R replaces SRTT_recv; that is a design choice for the coordinator, since the
   ledger and the node both say "E10 first".~~

**After review (2026-12-01), C07.**
- **Dropping E10 is not justified, and the R candidate is withdrawn.** Five reasons:
  1. *Cold start.* R is undefined until a resend has closed a hole, and the refresh is what gets
     the first stalled hole closed. The candidate needs the very value it lacks, and I gave the cold
     value no provenance.
  2. *Self-reference.* R contains the refresh interval whenever a first resend is lost. With loop L
     and loss ε, R̄ ≈ L + ε·refresh and the mean deviation ≈ 2ε(1 − ε)·refresh, so
     refresh = R̄ + 4·V_R solves to L / (1 − 9ε + 8ε²). That diverges at ε = 12.5 %, and I gave no
     fixed-point argument and no ceiling.
  3. *No stream where it matters.* c8 is the only cell where the refresh causes fires (30–790 per
     row), and no stored log prints a resend-closed age at two paths.
  4. *The node ships E10 and C07 together* (`rec-fix-refresh-clock`), and nothing here shows that
     order is wrong.
  5. *The c1 CPU clause.* §55 Erratum 1 and the node record that at c1 a shorter refresh lands where
     the CPU clause is tightest. My plan had no c1 stage.
- **What stands.** Even an honest receiver SRTT leaves the law on its clamp. A network round trip of
  about 11 ms gives 2·SRTT = 22 ms, below the 25 ms floor, while the repair loop at c2 is
  197–246 ms. So the input the formula names is the wrong quantity for its sentence at one path,
  whether or not E10 is fixed.
- **Correction to "measured".** At c2 the receiver's SRTT is not a live measurement. It is frozen at
  one value on 80/80 c2 rows (the row's refresh equals exactly twice the mean SRTT over 70–220 k
  evaluations, e.g. 29 552 = 2 × 14 776). That is E10's latched-sample defect, at c2 as well as c8.
- **Revised plan.** Keep the order E10 then C07, after F01. What is owed before any formula: which
  quantity the refresh reads (the data sender's per-leg loop published to the receiver, or a
  receiver-side age), with a fixed-point argument, a ceiling with provenance, a cold value with
  provenance, and stages at c8 and c1. The resend-closed age stream is still worth adding as a
  gauge, since without it none of this can be checked at two paths. Status stays PLAN.

## C08: gap-report minimum interval, 2 ms

1. **Triage.** Root input: none (a constant). No derivation doc (`sampler-design.md` is the store
   law's sampler, not this one). Three knobs: no. ADR-0084: no.
2. **Sentence and formula.** While the frontier is stalled, the receiver sends its hole list at most
   once per Δ. The constant has two costs, and neither is written anywhere:

   ```text
   added detection delay per hole   ≤  Δ                        (a hole exposed just after a report waits for the next)
   reverse SACK load                =  8 · 16 · n̄ · ρ_rep       bit/s ,   n̄ ≤ 64
   ρ_rep                            =  stalled-frontier reports (≤ 1/Δ)  +  frontier advances per second (not limited by Δ)
   ```

   - The range list is built on every advertising ack, and
     `advertise = cumulative_advanced || gap_report_due` (`net/sack.rs:482-489`,
     `net/receiver.rs:1955-1998`). So Δ limits only the stalled arm. The advance arm scales with the
     ack rate, and Δ alone gives the load no ceiling: c2 Bulk reads 534–553 reports per second,
     above 1/Δ = 500.
   - The 72-byte base is not counted: with ack merge (default on) an ack goes out per data message
     whatever Δ is.
   - Shape: the delay is bounded by Δ at any rate. The stalled arm's load, 8·16·n̄/Δ ≤ 4.1 Mbit/s,
     has no rate term, so it is the same on a 1 Mbit and a 1 Gbit link.
   - Post hoc (block 51): reports 412–574 per second at c2 and c8. SACK load 0.19–0.33 Mbit/s at c2
     (n̄ ≈ 4), **3.7–3.9 Mbit/s at c8 Bulk and Auto** (n̄ = 62–64: both clamps bound), 0.57–1.1 Mbit/s
     at c8 Realtime, about 0 at LR. `[SACKI] reports` is the sender's drain count of SACK-bearing
     acks, after ack loss and a depth-16 channel that drops when full, so these are lower bounds on
     what the receiver sent. At c8 it is up to 19 % of the 20 Mbit leg's capacity if carried there.
3. **Provenance.** Δ = 2 ms: **none**. 16 bytes per range and 64: resource bounds (wire format, one
   datagram). n̄: measured (`[SACKI]`).
4. **Status: PLAN (paper).**
   - Record Δ in §7.1 and §11.2 as a declared bound with the two formulas above and the measured
     load. Add the PINNED tag (see "Ledger contradictions").
   - Add a reverse-load readout: bytes of SACK ranges sent per second, beside `[LATE] sampler_bind`.
   - Prediction now, for the store-law session: n̄ at c8 falls below 20 and the SACK load below
     1.3 Mbit/s with Δ unchanged. A sweep of Δ is not proposed: the refresh-floor lift already found
     nothing below the floor, and the delay bound Δ is 20 % of the smallest threshold g and under 2 %
     of every measured loop.
5. **Verify.**
   - Host test, absolute: a stalled frontier with arrivals every 0.1 ms for 100 ms yields 50 ± 1
     gap-bearing acks, and each new hole is listed within Δ of the arrival that exposed it. Green
     today (it pins the stalled arm's two formulas).
   - Red today: none for the law itself; the defect is that the costs are unrecorded and the tag is
     missing. Red by construction: a gauge-reachability test for the new load readout.
   - Bind gauge: `sampler_bind` (exists): 0.98–1.0 on the c2 rows, 0.88–1.0 at c8, 0.0 on 9/9 LR
     rows.
6. **Falsifier.** A cell where the detection delay added by Δ exceeds Δ, or where the SACK load
   exceeds 8·16·64·(1/Δ + advances per second).
7. **Cost and order.** Docs plus one readout. No dependency. Its measured cost is a consequence of
   the store defect (n̄ = 64), so it falls with F01.

## C09: NACK repair throttle

1. **Triage.**
   - Root inputs: E06 (the per-ack loss EWMA), an E01-class rising-RTT signal, and seven constants.
   - No derivation doc. `adr50-split-choice.md` §1 covers the `nack_cap` half (ADR-0050's budget,
     floor-pinned) and proposes to supersede Phase 3. Node `rec-fix-nack-throttle`: gauge first.
   - Three knobs: no. ADR-0084: no.
   - E15 touches it: resends are not charged to the in-flight count and bypass `cwnd_full`
     (`sender_phases.rs:1070`), so this throttle is today the only bound on resends.
2. **Sentence and formula.** Three rules stacked, each with its own sentence:

   ```text
   per report:   resends ≤ round(10 · m) ,   m: ×0.5 when loss and RTT both rose for 2 periods, +0.1 when both flat, ≥ 0.1 when idle
   per period:   resends per 5 ms ≤ max( nack_cap · sources_this_period − spent ,  10 )
   drop:         a report arriving with either allowance at 0 is discarded whole
   ```

   - Shape check, and it fails. The sentence behind `nack_cap` is a share of the source rate
     (ADR-0050: "proactive + nack ≤ total", per source). The floor that actually sets the output is
     an absolute count per wall-clock period: 10 per 5 ms, or 2 000 resends per second, at any link
     rate. A reliable flow needs ε/(1 − ε) resends per source. So the floor is ample at c2
     (≈ 250 resends/s needed) and too small once ε·λ_src > 2 000 per second, for example 2.6 % loss
     above about 77 k symbols/s. The law has no rate term where its sentence has one.
   - Order in N: none; one budget per sender, so the per-path allowance falls as 1/N.
3. **Provenance.** 10 (per report and as the floor), 5 ms, 1.1, 0.001, 1 ms, 2, 0.5, 0.1 (step and
   idle floor), and the 0.5 in `nack_rate = loss · 0.5`: **none**. `nack_cap`: ADR-0050, which
   `adr50-split-choice.md` §1 shows contradicting its own tail-target section.
4. **Status: PLAN.**
   - **Stored-log reading, done here (post hoc). A gauge already exists:** `[DIAG] gapdrop=` counts
     reports discarded whole because an allowance was 0 (`sender_phases.rs:664-667`), and `nbud=` is
     the remaining period budget.
     - Reports discarded, `gapdrop/(rep + gapdrop)`: c2 Bulk 5.1–5.6 %, c2 Auto 3.3–3.6 %, c2
       Realtime 6.1–6.8 %; c8 Bulk 4.0–5.3 %, c8 Auto 4.3–5.7 %, c8 Realtime 6.6–12.5 %; over all 160
       block-51 rows 2.9–6.8 % (c2) and 4.0–12.5 % (c8); LR 0.
     - Share of `[DIAG]` ticks printing `nbud=0`: c2 2.0–10.4 %, c8 5.7–17 %. Row by row the two
       shares are of one size and move together loosely (discard share over `nbud=0` share: median
       0.83 at c2, 0.49 at c8; correlation 0.72 and 0.45 over 80 rows each). So a spent period budget
       is enough to explain the drops. A multiplier at 0 is not shown and not ruled out.
     - `nbud=10` on 59–94 % of ticks (the floor, as the audit read).
     - What this cannot separate: the per-report cap from the period budget, and m < 1 from m = 1.
   - **Gauges to add:** `m` (the multiplier's time at < 1 and at 0), the per-report break count, and
     `nbud0` as a bind fraction per report, not per printed tick.
   - **Engine-sim cell:** one path, 2.6 % independent loss (the sim has no burst loss yet), at 10 k
     and at 100 k symbols/s. Prediction now: at 10 k symbols/s under 0.5 % of reports are discarded
     (1.3 losses per 5 ms period cannot spend 10; the stored 3–12 % then comes from loss bursts, mean
     length 10 at c2); at 100 k symbols/s resend demand (≈ 2 600/s) exceeds the floor's 2 000/s, ~~the
     open-hole count grows without bound and the store pins~~ (after review: see the note for the
     observable).
   - **Then the law.** The derived form is one admission rule for every datagram: a resend is
     charged to its path's in-flight count like a source (E15's fix) and admitted by the same window
     as a source. The throttle is deleted only when a gate reads the honest count. Today nothing
     does (the brake is off by default and `cwnd_full` exists only under it), so deleting the
     throttle now would leave resends unbounded. That dependency is the plan's order.
5. **Verify.**
   - Red by construction today: reachability tests for the new gauges (they do not exist).
   - Red by construction once the budget is a pure function: scale-freeness, "the allowed resend
     share per source is the same at 10 k and at 100 k symbols/s". The floor `.max(10)` takes no rate
     argument, so main gives 0.2 against 0.02 whenever the raw term is below 10.
   - ~~Predicted red, not yet shown: liveness under high rate, "at ε = 2.6 % and 100 k symbols/s the
     oldest hole's age stays bounded" in the engine sim.~~
   - Absolute: m = 1 → 10 per report; five halvings → 0; idle → 1. ~~Already pinned
     (`net/tests.rs:3642-3650`); they pin the code, not a derivation.~~ After review: that test pins
     only "suppressed and active → 0" and "idle → at least 1". The other two values are read from
     the code, not pinned.
   - It reads no δ or ρ. N = 1 and N = 2 at equal per-leg rate: the same resend share per source
     (today it halves, since the count is per sender).
   - Bind gauges: as listed. Witness: `gapdrop > 0` and `retx > 0` on the row.
6. **Falsifier.** ~~In the 100 k symbols/s cell the hole backlog stays bounded: then the raw
   `nack_cap · sources` term lifts the budget above the floor often enough, and the absolute-count
   reading is wrong.~~ In the 10 k cell more than 2 % of reports are discarded under independent loss:
   then bursts are not what spends the budget. Or with the throttle removed in a cell where resends
   are window-charged, loss or delay worsens: then the throttle does a job the window does not.
7. **Cost and order.** Gauges and the sim: host only, now. The engine change waits on E15
   (in-flight count, branch `inflight-diag`) and on a gate that reads it, and ships with ADR-0050's
   successor (row R10, proposed in `adr50-split-choice.md` §8, not yet in the ledger).

**After review (2026-12-01), C09.**
- **The first falsifier was near impossible, so it tested nothing.** The raw term is
  `nack_cap = min(0.5·ε̂·eff, total)` (`control/fec_rate.rs:855-857`), at most half of the
  ε/(1 − ε) a reliable flow needs. It cannot lift the budget to the demand at any rate. Two more
  facts I missed: the period counters reset only on an ack advance of at least 10 seqs
  (`net/sender_phases.rs:1396-1399`), and margin repairs (C10) spend the same budget as resends.
- **"Open holes grow without bound" is ill-posed.** The store back-pressures the intake, so the
  backlog cannot grow freely. The observable is the source rate: it saturates where the resend need
  meets the cap, λ·ε/(1 − ε) = 2 000 per second, so near 2 000·(1 − ε)/ε ≈ 75 k symbols/s at
  ε = 2.6 %, with `nbud=0` on most ticks. **Corrected sim prediction:** offered 100 k symbols/s at
  2.6 % loss delivers 70–80 k with `nbud=0` on over half the ticks; offered 50 k is not limited.
  **Corrected falsifier:** the 100 k cell delivers the offered rate with `nbud=0` rare.
- **A dropped report costs at most one refresh** (5 ms): the next report re-lists the holes and the
  budget is refilled to at least 10 by then. So the stored 3–12 % of reports discarded is a bind
  fraction with a small, bounded cost at these cells, not a measured harm.
- **Existing work I did not cite.**
  - Commit `103482c7` already has `[SLAWC] c09rep` / `c09bind` / `c09_frac` (the per-report cap's
    bind fraction) with a test and a parser. The liveness audit's `c09_frac 0.063` on the E rows
    comes from it. It is in main's history but not in main's tree today. So of the gauges I asked
    for, the per-report break count exists; the multiplier's time below 1 and the budget-zero share
    per report are still new.
  - `three-knobs.md` §15.4 states the same budget formula from the code, and the toy carries it as
    `resend_brake = "engine"` (10 resends per 5 ms window) in every link cell. So a toy cell for the
    saturation prediction exists (`tools/toy`), cheaper than the engine sim.
- **What stands:** the shape defect (an absolute count where the sentence is a share), the stored
  bind readings, and the order (E15 and a gate that reads the count before any deletion).

---

## C10: reactive repair margin ceil(retx · ε)

1. **Triage.** Root input: E06 (`loss_rate()`, per-ack EWMA). Covered by
   `repair-debt-accounting.md` §6, with gauge readings and a verdict proposal. Three knobs: no
   (L5 leaves the rate law alone; the "C10" in three-knobs is §11.3's row). ADR-0084: no. E15: the
   margin is one of the two uncharged recovery senders (`sender_phases.rs:1139`, charge only under
   `RWM_CHARGE_RECOVERY`).
2. **Sentence and formula.** "Extra repairs proportional to loss rate" (the code's comment).

   ```text
   today:        g_report = ceil( retransmitted · max_i ε_i )           = 1{ε > 0} on every measured cell
   replacement:  a resend accrues r_eff into the bank, like a source     (C11's S: "per source or resend sent")
   ```

   Shape of today's formula: the sentence says proportional, the ceil makes it a two-valued
   indicator (margin per firing report 0.96 at LR, 0.17 at c2 Auto, 0.07 at c8 Auto, against a
   formula value ≤ 0.1). The replacement is linear in r, 0 at Bulk, continuous in δ through r.
3. **Provenance.** ceil: none ("a step, not a law", §11.2). ε: E06, DISHONEST-INPUT. Replacement:
   r_eff is the rate law's output (R01); no new symbol.
4. **Status: DERIVED** (as a replacement, §6 of the doc). Owed: ~~the S/U pick it shares with C11, and~~
   the `mgn=` / `mgn_up=` gauge before the PINNED tag is written. After review (2026-12-01): see
   C11's note on S and U.
5. **Verify.** As C11 (the fixture counts resends as sends). Red today: "margin per report is
   continuous in ε": 0 at ε = 0 and 1 at any ε > 0. Bind gauge: `mgn_up/reports` predicted ≥ 0.95 at
   LR, c2 and c8 Auto. Witness: `cod − pslot > 0`.
6. **Falsifier.** `mgn_up/reports` < 0.5 where margin fires: then the formula value is often ≥ 1 and
   the indicator reading is wrong.
7. **Cost and order.** With C11's engine change. Cost at c2: 0.0047 per source against today's
   0.0039; at LR 0.011 against 0.0227.

## C11: repair debt reduction

1. **Triage.** Root input: R01 (the rate r the bank accrues). Covered by
   `repair-debt-accounting.md` §1–§5 and §7–§9, complete. Three knobs: no. ADR-0084: no.
2. **Sentence and formula.** r is repair per source sent, at every send rate.

   ```text
   today:    D += r per source ; D −= nacked·r per report ; D −= newly_acked·r per ack advance ; floor 0   ⇒  ⌊m·r⌋ per ack cycle
   derived:  D ← min(D + r_eff, max(r_eff · W, 1)) per source or resend sent ;  D ← D − 1 per proactive repair ;  nothing else   (S)
   ```

   Shape of today's formula: it emits r − 1/(2m̄) per source at m̄·r ≫ 1 and 0 at m̄·r < 1, a step in
   r(δ) at every r = k/m and a step in send rate against RTT. S is linear in r with no rate or RTT
   term. Anchors (2 000 sources, r = 0.437): code 0 / 666 / 800 at m = 1 / 3 / 10; S 874 at every m.
3. **Provenance.** r_eff: derived (rate law). W: measured (live window). The 1 in the cap: one repair
   symbol, the unit of D. Under U, q: measured burst memory.
4. **Status: DERIVED.** ~~Owed: the S/U pick (S recommended there).~~
5. **Verify.** Red today: `debt_emits_r_per_source_at_every_ack_rate` (0 against 874 at m = 1) and
   `debt_has_no_step_in_delta` (at m = 3, r = 0.330 emits 0 and r = 0.3366 emits 1 000 of 3 000).
   N = 1 and N = 2: 874 at both. Bind gauge: `bank_cap=` predicted 0. Witness: `pslot > 0` at LR
   (0 on 9/9 rows today). Model-versus-engine bound until the change lands: engine p over model p in
   [1 − 1/(2m̄r), 1].
6. **Falsifier.** A stage-L row with `pslot > 0` or debt max ≥ 1 on today's accounting (refutes §1's
   reading). Under S: `pslot/acc` outside [0.97, 1.0].
7. **Cost and order.** Engine change with a `GOLDEN_CAPTURE=1` re-capture for the model's cap
   (8.0 → max(r·W, 1)). Waits on plan 69's freeze and on the rate fix at c2 (R01), since S raises c2
   Auto repair by up to 0.06 per source at today's r.

**After review (2026-12-01), C10 and C11.**
- **S is not one of two open sentences. It is already the paper's bank line.** §4.13
  (`fec-arq-model.md:1227-1228`) reads `B ← min(B + r(β), max(r(β)·W, 1))` per source symbol or
  copy sent, and `B ← B − 1` per proactive repair. So the engine diverges from a formula the paper
  already states, and the question is whether the engine follows the paper (S) or the paper is
  amended to U. "S/U pick owed" understated that.
- **The 874 anchor is S's.** U gives 445 at m = 1 on the same fixture (r = 0.437, 2 000 sources,
  q = 0.51). The red tests in item 5 are written against S and change with an amendment to U.
- Neither row's text beyond §4.13's bank line is in the paper yet (§3.3's "Taper budget" sentence
  and the §11.2 row of `repair-debt-accounting.md` §9 are proposals).

---

## C13: T_cut give-up horizon (wasm model)

1. **Triage.**
   - **The row's site no longer exists on main.** Commit `c42331e9` (2026-11-14, on main) removed the
     sim's `find_t_cut` call and the `max(·, 2·RTT)` floor and put the give-up law (ii) in its place.
     That law is ledger row M04, and the ρ page's sim still runs it
     (`raptorpath-wasm/src/lib.rs:2561-2575`, `get_giveup_budget`). The knobs page's sim uses the
     declared lifetime T instead (`knobs::intake_expired` and friends).
   - What is left: `raptorpath-math::find_t_cut` (`lib.rs:1289`), called by the three triangle
     solvers (`:1346`, `:1353`, `:1367`), which put it in `ThreeVarResult.t_cut`. The page's triangle
     panel reads r, δ and ρ and never reads `tCut` (`interactive-visualizer.html:3090-3097`). The
     knobs page omits the panel. No engine caller.
   - So the function's output reaches no decision and no display. Truly dead.
   - Three knobs: deletes T_cut outright (L5: T is declared, §4.10 keeps the model form with T in ρ's
     seat). ADR-0084: no.
2. **Sentence and formula.** For the record only:

   ```text
   T_cut = min{ t ∈ [0, 10·W] : 1 − ε(1 − P_fec)(1 − P_arq(t)) ≥ ρ }
   ```

   It fails its sentence ("the age at which retention stops") four ways, as
   `skip-rule-efficiency.md` §3.4 lists: its unit is taper offsets in symbols, not seconds; it models
   ARQ with the taper's correction count and has no round trips; the search cap 10·W has no
   provenance; and it branches on ρ ≥ 1.
3. **Provenance.** 10 (search cap): none. Everything else is model input.
4. **Status: PLAN (delete; nothing to derive).**
   - Delete `find_t_cut`, `p_recovered_within`, `compute_buffer_max`, the `t_cut` and `buffer_max`
     fields, the wasm export and JS glue, and `test_find_t_cut_monotone_in_rho`.
   - Rename what still says "T_cut give-up" while testing law (ii): `test_visualizer.mjs:258`,
     `:296`, `:308`, `test_visualizer_ui.mjs:348`, `build_visualizer.sh:275` and the page comment at
     `interactive-visualizer.html:2763`.
   - After review (2026-12-01), the list was incomplete. Also in the same change:
     - **`tools/ci/mutants-baseline.txt`: 63 entries** name `find_t_cut`, `p_recovered_within` or
       `compute_buffer_max`. `mutants_compare.py` exits 1 on stale entries, so they go with the
       functions.
     - **The JS glue on the knobs page** (`knobs-visualizer.html:2045` and the three solver wrappers),
       not only on the ρ page.
   - Paper: §3.5 (`:616-617`), §4.10 (`:1077-1104`), §6 (`:1473-1482`) and A.3 (`:5251`) still state
     T_cut as the model's give-up age. Either mark them "model form, no code" now, or replace them
     with L5's `(t_tail, T) → r` when three knobs is adopted. The owner picks.
5. **Verify.** `build_visualizer.sh` green with goldens unchanged (the removed fields have no
   reader); `grep find_t_cut` empty ~~and `grep T_cut` empty outside the paper and the derivation
   docs~~ (after review: that check fails as written, because `raptorpath-wasm/src/lib.rs:4723-4750`
   uses "T_cut" for the general form of give-up law (ii) in a test that stays); the mutants compare
   green after the baseline edit; the release binary identical (`binid.yml`; an
   unused `pub fn` in `raptorpath-math` should not reach the binary, and the workflow confirms it).
6. **Falsifier.** A golden fingerprint or a page readout moves: then something read the fields.
7. **Cost and order.** Model-crate cleanup plus docs. No dependency. The ledger lists
   `depends_on: [R03]` and `ships_with: [M04]`; neither holds for what is left.

---

## Ledger contradictions found

1. **C13 is stale.** `loc` (`raptorpath-wasm/src/lib.rs:1397-1420`), `reach` ("UI at ρ < 1") and
   the PINNED verdict describe a site removed on 2026-11-14 (`c42331e9`). `find_t_cut` has no reader
   left. `visualizer-drift-2026-11.md` still lists W14 as "defect (still present)"; that line is
   stale too.
2. **CLAUDE.md's scope rule** says `find_t_cut`'s cap "keeps a bounding test until it is fixed". The
   only test is ordinal (`test_find_t_cut_monotone_in_rho`, six ρ values at one cell). No bounding
   test exists. After review (2026-12-01): the mutants baseline confirms it, with surviving
   `find_t_cut` mutants listed in `tools/ci/mutants-baseline.txt`.
3. **C09 `gauge: "no"` and `measured: "no"`.** `[DIAG] gapdrop=` and `nbud=` are C09 gauges and sit in
   every stored row. They read 2.9–12.5 % of reports discarded whole and `nbud=0` on 2–17 % of ticks
   at c2 and c8. ~~Liveness-audit item 6 ("nothing shows starvation") did not read `gapdrop`.~~
   After review (2026-12-01): only the "gauge: no" part is a contradiction. A discarded report costs
   at most one 5 ms refresh, so these readings show the budget binding, not starvation; the audit's
   "nothing shows starvation" stands. The `[SLAWC] c09bind` counter of `103482c7` is a third gauge.
4. **The liveness audit files `gapdrop` under C02** ("20-gap horizon live (`gapdrop` p50 385–867)").
   `gapdrop` counts reports dropped for a spent repair budget (`sender_phases.rs:664-667`). It is
   not a horizon gauge. Main has no counter for the 20-gap truncation.
5. **C06 is tagged PINNED(c8) only.** Post hoc it is at its 100 ms cap at c2 too (`w_us_p95 =
   100 000` on 80/80 block-51 c2 rows and 60/60 stage-A c2 rows; p05 as well on 64/80), and at its 25 ms
   **floor** on 9/9 LR rows, where the timer causes 73–85 % of fires. The liveness audit's E reading
   (25.6–31.2 ms, "EX") sits on or near the same floor.
6. **C06's `evidence` says "3–8 fires per run".** That holds for fires at c8 (0–12 per row). The
   timer itself expires 361–572 times per row at c2 and c8 (`sweeps=`, 6.8–9.3 per second), and at
   c2 it causes 12–137 fires per row.
7. ~~**C07 "DEGENERATE(all one-way cells)".** At c2 the input is measured (7.5–14.8 ms) and the law
   sits on its 25 ms floor (52/80 rows exactly, the rest ≤ 29.6 ms); at LR likewise (9.1–12.9 ms,
   floor on 8/9 rows). The seed reading holds for c8 Bulk and Auto only (c8 Realtime reads 36–49 ms,
   latched). The liveness audit already has the c2 floor; the ledger row does not.~~
   After review (2026-12-01): **wrong for c2, withdrawn.** The receiver's SRTT at c2 is frozen at
   one value on 80/80 rows, so the input is degenerate there too and the ledger's tag holds. What
   remains is narrower: the degenerate value is the 50 ms seed only at c8 Bulk and Auto; at c2 and
   LR it is one latched sample of 7.5–14.8 ms, which puts the output on the 25 ms floor, not on the
   100 ms the ledger's `regime` line describes.
8. **C08 has no PINNED tag.** `sampler_bind` is 0.98–1.0 on the c2 rows and 0.88–1.0 at c8, above the
   ledger's own 0.5 threshold. It is 0.0 on 9/9 LR rows, so the tag is PINNED(c2, c8, E), not all
   cells.
9. **C02 `depends_on: []`.** The owner's ruling (node `rec-leverb-guard`) makes it wait on the store
   law, and `store-law.md` §3.4 shows why. It should list F01.
10. **C01 `fix_class` ("wire clock; age from the wire send") and `depends_on: [E01, E11]`** were
    withdrawn by status §55 Erratum 1: the app-echo loop is the right measurand for these clocks.
    The dependency is E11, plus the store fix for the loop's size.
11. ~~**C11 lacks DIVERGENT**, which `repair-debt-accounting.md` §8 proposes (code against paper §3.3 /
    §4.13 and the wasm model, no bounding test). Not yet in the ledger.~~ After review (2026-12-01):
    this is an open proposal of that doc, not a contradiction in the ledger. Listed here by mistake.
12. **Stale `loc` lines.** `recovery_laws.rs`: `legacy_age_ripe` is `:266` (ledger `:222`),
    `retx_cooldown_us` `:317` (`:273`), `tail_sweep_timeout_us` `:331` (`:287`), `hole_nack_refresh`
    `:340` (`:296`). `net/mod.rs`: `MAX_NACK_GAPS` `:225`, `GAP_ACK_MIN_INTERVAL` `:236`,
    `TAIL_SWEEP_*` `:250-251`, budget refresh `:3270-3337`. `sack.rs:522` is `MAX_SACK_RANGES`.

## Not covered by any ledger row (seen while reading)

- **`rvar_us`** (RFC 6298 RTTVAR per path) and **`[SUCC]` resolution ages** are gauges today. C06 and
  C07's candidates would make them inputs; each then needs its own estimator row.
- **The base ack load.** With ack merge one control datagram goes back per data message (c8 Auto
  s42 r1: 624 k control frames in 58 s, `[CTLD]`). Its cost is in no row; C08 covers only the SACK
  ranges on top.
