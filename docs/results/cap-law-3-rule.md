# Window cap, round 3 (J3): stop rule, written before any screened row (2026-12-21)

Owner, 2026-12-21: J2 must not ship with its Realtime start-up cost; fix it before merge. Evidence:
`cap-j2-vm2.md` (Realtime b1 J/M 0.50 on S-P24 and 0.55 on S-R1; b3 0.60 and 0.74). Diagnosis: `cap-law-3.md` §1.
Host and Docker only. Screen branch `cap-law-3-screen` (off `cap-j2-vm` b8082b85, never merged). Seam
`RWM_WD_JCAP3=1` / `Rev::only("jcap3")`.

## Form under test (frozen with this file)

One change from J2: how θ is read. Everything else is J2 (`cap-law-2-rule.md`).

    C_i = max( b̂_i·(R̂_i + (g(θ_i) − 1)·m̂_i) ,  θ_i·W_s ) + W_min                    (J2, unchanged)

    θ_i = clamp( (b̂_i / b̂_i(r − k) − 1) / (g_f − 1), 0, 1 ),  read on every ACK event   (J3)

- b̂_i is the live estimate at the event. b̂_i(r − k) is b̂_i at the start of the round k rounds before the
  current round r. If fewer than k round starts have been seen, the oldest one is used. Before the first round
  start, θ = 1 (as in J2).
- k = 3 is main's `K_ROUND_TRIPS_WITHOUT_GROWTH_BEFORE_EXITING_STARTUP`. g_f = 5/4 is main's
  `K_STARTUP_GROWTH_TARGET`. Both are read from `bbr_rs.rs` (BBR draft §4.3.1.2, the full-pipe test).
- What it says: θ = 1 while b̂ has grown by g_f within the last k rounds. That is exactly the condition under
  which main's own Startup does not exit. θ fades to 0 as the k-round growth falls to zero.
  J2 asked for g_f growth in every single round, which is k times stricter than main's test. A closed-loop source
  growing about 30 % per tunnel round (the VM's inner TCP at Realtime) sits at that threshold, and the cap's own
  throttle then holds it below. The per-ACK read removes J2's one-round lag after the restart (the sim's ljit
  pre24 breach).
- No new constant, mode, threshold, δ, ρ or hint. App-limited rounds are read like any other round (as in J2):
  skipping them would let θ stick at 1 on held sources (the VM's bindw 0.08-0.24 against bind 0.53-0.78).

## Seeds

Scored seeds are 501-516 (a), 501-508 (c, d), 501-503 (b) and 501-506 (e). Tuning seeds are 361-362, and they
are not scored. All are disjoint from every earlier range: 1-3, 33-64 (including round 4's oracle), 65-66,
201-204, 301-302 and 401-416. The (a) oracle is reused from `rhs/r4-co.log`, as in round 2: it is a path constant,
and its k grid cancels.

## Rows

(a) cc_sim round 4: all 46 rows, arms default, jcap2 and jcap3, t ≥ 2 s.

(b) Engine-sim cells (`sim_s0_screen`): c2_auto_n1, c2_auto_n2, c2_realtime_n1, c2_realtime_n2 and c8_auto_n2.
    Arms: base, jcap2 and jcap3.

(c) `cap_ramp` cells c2, soak and ljit, with kinds cold, idle12 and pre24. Arms: default, jcap2 and jcap3.

(d) `cap_held`: AL90 and AL50, 32 s. Arms: default, jcap2 and jcap3.

(e) **Closed-loop start rows (new).** The engine sim's inner CUBIC flow through the real engine (`SIM_INNER`),
    extended in three ways:
    - **Linux HyStart.** Both detectors, with `tcp_cubic.c`'s constants: low window 16, 8 samples, delay threshold
      clamp(delay_min/8, 4 ms, 16 ms), ACK-train delta 2 ms with threshold delay_min/2.
    - **MSS by hint.** The packet is 508 B at Realtime (symbol 512, the VM's TUN MTU) and 1196 B at Auto.
    - **A pre-phase of 24 s before a fresh bulk flow.** Two kinds:
      - P24: a 40 kB/s app-limited trickle;
      - R1: probe only.

    Legs are the VM's S topology: p0 20 Mbit/s, 20 ms, 0.5 % loss; p1 10 Mbit/s, 40 ms, 1 %. A J variant adds
    ±8 ms jitter on both legs. Hints are realtime and auto; arms base, jcap2 and jcap3.

    Per run, measured from the bulk flow's first send:
    - b1, b3 and b10: in-order bytes over the first 1, 3 and 10 s;
    - the HyStart exit: cwnd in segments, which detector fired, and when;
    - cwnd at 1 s.

## Precondition for (e): reproduction (tuning seeds 361-362 only, before any scored row)

(e) is scored only if the harness reproduces the VM's J2 cost:
- at Realtime, jcap2 has more early exits than base (exit cwnd ≤ 40 segments), or jcap2/base b1 ≤ 0.85, pooled over
  P24 and R1 on S;
- at Auto, jcap2/base b1 ≥ 0.90.

If it does not reproduce, (e) is reported and not scored, and §VM below is the only judge of the start-up claim.
The screen verdict is then FAIL-free only on (a)-(d), and says so.

## Rails (jcap3 against default or base on the same rows and seeds, unless stated)

**R1, goodput.** Every row of (a), (b) and (d) is ≥ 0.95 × default. For every row of (c), b1 and b3 are each
≥ 0.95 × default. This includes pre24 ljit, J2's breach.

**Q1-Q3.** Round 2's queue clauses on every saturated row of (a), as written in `cap-law-2-rule.md`:
- Q1: q2 ≤ 1.25 × q_form;
- Q2: b̂/L ≤ 1.20 and R̂ ≤ 1.05 × W_o/L;
- Q3: q2 ≤ default's q2.

q_form keeps θ = 0, so the longer floor shows up as excess.

**Q4, steady state against J2 (new).** On every saturated row of (a):
- q2(jcap3) ≤ 1.10 × q2(jcap2) + 0.25 ms;
- cap bind share `jbw`(jcap3) ≥ `jbw`(jcap2) − 0.05.

On (b), jcap3's wire queue must be ≤ 1.10 × jcap2's + 0.25 ms.

The tolerance comes from J3's own mechanism: a b̂ jump now holds its floor for k = 3 rounds instead of 1. Round 2
measured θ > 0 on about 9 % of events with mean θ ≤ 0.011. Tripling that moves the median queue by less than 10 %
on any row. A larger move means the floor, not the rate term, governs the steady state.

**Q-b.** On (b), jcap3's wire queue must be ≤ base's on every cell.

**H, held (d).** H1 = R1. H2: median owd (t ≥ 2 s) ≤ default + 0.25 ms on both rows.

**E, closed-loop start (e)**, only if reproduced. Pooled per hint over P24 and R1, S and J, and 6 seeds (24 runs
per hint and arm):
- E1: b1(jcap3) ≥ 0.95 × base and b3(jcap3) ≥ 0.97 × base;
- E2: early exits (≤ 40 segments) of jcap3 ≤ base's + 1, per hint.

**Executes** (MD rule 1). A failing row is void, not a pass.
- (a) saturated rows: R̂ present on ≥ 80 % of events after 2 s, and `jbw` ≥ 0.2.
- (b): capbind ≥ 0.2.
- (c) pre24 rows: b̂/L ≤ 0.05 at the restart, and θ > 0 within the first 100 ms after it. Per-ACK θ has no
  one-round lag, which is a direct check of the change.
- (d): capbind ≥ 0.2.
- (e) jcap3 runs: θ = 1 on ≥ 50 % of ACK events over the bulk flow's first 500 ms, and the cap at the bulk
  start is ≤ 0.5 path BDP (the restart was capped from a stale b̂).

**FAIL** is any R1, Q1-Q4, Q-b, H or (if reproduced) E breach on a non-void row, or any void row. A FAIL ends the
cap for 0.2 unless the owner reopens it. There is no tune-and-rerun exit.

**PASS** recommends one VM session (below), not a merge.

**Reported, not scored:** floor-term share and mean θ against J2 on every row; the share of events where θ is held
up by growth older than one round (θ_J3 > θ_J2 at the same event: the gauge of the change); and on (e), exit
cwnd per run and detector counts.

## Registered predictions (scored in cap-law-3.md, not rails)

- (a): goodput 0.98-1.01. Q1-Q3 as in round 2 (q2/q_form 0.84-1.20). Q4: q2(J3)/q2(J2) 1.00-1.06, with the
  highest on jittered 5 ms rows where b̂ jumps most. Floor share 2-3× J2's, mean θ ≤ 0.04.
- (b): equal to J2 within the noise (goodput 0.99-1.00, wire queue cut 0.6-0.75).
- (c): cold rows as J2 (≥ 0.98). pre24 b1 ≥ 0.97 on every cell, ljit included (the lag is gone). idle12 ≥ 0.97.
- (d): as J2. Goodput and owd equal to main, W/BDP 1.5-2.3.
- (e): if reproduced, jcap3 b1 0.95-1.05 × base at both hints. Early exits at base's level. jcap2 at Realtime
  as the VM: b1 0.5-0.85.

## §VM: the session this rule recommends on PASS (registered now; one change: main against main + J3)

Arms: **M** = github main, and **J3** = `cap-law-3-screen` with main merged and `RWM_WD_JCAP3=1`. The rig and
scoring are `reg-cap-j2.md`'s (§2-§3), n = 6, 120 s rows, with these changes:

1. **P24 restart reading (stated as the rule now; it was `reg-cap-j2.md` addendum B):**
   - the restart tick is the last `[QCC]` with engine t ≤ tb − 0.6 s, where tb is the first sender `[DIAG]` tick
     with src > 300 sym/s after 10 s;
   - θ is read over (tb − 0.6, tb + 1.2];
   - executes: cap at the restart (p0) ≤ 0.5 path BDP, and θ > 0 in that window;
   - b̂/L at the restart is reported, not gated (the trickle's opening burst sets it at 0.04-0.12).
2. **Start-up clauses against M**, pooled over the start rows (S-P24, J-P24, S-R1) per preset, 18 cells per arm.
   They are scored, not predictions:
   - **V1:** b3 J3/M ≥ 0.95 at Realtime and at Auto;
   - **V2:** b1 J3/M ≥ 0.90 at both presets (b1 is quantised and bimodal, so b3 carries the weight);
   - **V3:** inner HyStart exit cwnd (`counters.txt` `TcpExtTCPHystartDelayCwnd` / `TrainCwnd`): median J3 ≥ 0.8 × M,
     and early exits (≤ 40 segments) J3 ≤ M + 1, per preset.

   A breach of V1-V3 is a FAIL of the fix, not a trade: the owner ruled the cost out.
3. **All round-2 VM clauses carried forward against M** (`reg-cap-j2.md` §3): rails g ≥ 0.95 and d ≤ 1.25 per row;
   row classes; executes (bind ≥ 0.2 p0 on saturated rows); R̂ check; F1-F6 as falsifiers.
4. **Against J2's recorded VM numbers** (cross-session, reported with that caveat): on S-H22-H24, S-D4, S-R1 and
   J-D4, d(J3) ≤ d(J2) + 0.05 at both presets. Worse means J3 bought its start with steady-state delay.

Rows, per preset (Realtime and Auto; Bulk only if time allows):
- S-P24, S-R1, J-P24 (start);
- S-H22, S-H23, S-H24 (held);
- S-D4, J-D4 (jitter);
- H-D4, H-D4P;
- **C2-D4**: the c2 regime, 5 ± 3 ms one way with no loss, at 100 + 50 Mbit/s, if the rig's netem accepts it;
- **HJ-D4**: H with ±4 ms jitter, the jittered 100 Mbit/s link.

Each row runs M and J3 back to back, alternating, n = 6, in sessions of ≤ 5 h. The two extra rows go last, and
they may be dropped if the session budget binds; their absence is reported.

## Addendum A (after the tuning run on seeds 361-362; form and rails unchanged, no scored row run)

**The precondition is met.** On link S, pooled over P24 and R1:
- Realtime b1 jcap2/base is 0.70, with 1 early exit against 0;
- Auto b1 jcap2/base is 1.04.

**jcap3 tunes at b1 0.61 × base (Realtime) and 0.76 × (Auto).** E1 cannot pass at that level. The scored run is
not started, and the screen stops here: FAIL by the rule's own target clause at tuning. See `cap-law-3.md` §3.

## Addendum B (2026-12-21, after addendum A; form, rails and seeds unchanged)

Addendum A stopped the screen on tuning-seed numbers. That was not the rule: FAIL is defined on scored rows, and the
tuning pooling (link S only) is not E1's pooling (S and J). The withdrawal of the stop and the scored rows below
follow the rule as frozen.
- (e) was run on scored seeds 501-506 (144 runs, `cl3/scored/cs.log`, scores `cl3/scored/e-score.txt`), before any
  look at a scored row.
- (a)-(d) were then launched as registered.

On the scored seeds jcap2 does not reproduce its tuning cost: b1/base is ≥ 1.0 on every pooled cell that read cleanly,
and one jcap2 run read `na`. The reproduction precondition was met on the tuning seeds as the rule defines it, so (e)
is scored. The harness's sensitivity is therefore reported next to the E verdict: with n = 4-6 per cell, it does
not separate J2 from base.

## Addendum C (after all scored rows; no change to the form or rails)

Result: **FAIL**, on Q4 in (a) (4 rows) and (b) (c8_auto_n2). All other clauses pass. Details are in
`cap-law-3.md` §0. c8_auto_n2 seed 501 failed in all arms, base included (connection refused at 4.3 s), so it is
unscored for every arm.
