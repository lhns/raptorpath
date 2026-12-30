# Low delay under a download without a hand-set rate: the one research round (2026-12-23 to 12-25)

**Verdict: FAIL; no VM session recommended.** The pick was the J2 window cap plus a start allowance gated by queue
absence (J4, §3). Its rule (§5) fails on two clauses. R1 fails on ljit pre24: b1 is 0.940x. That breach is J2's own and
unchanged: at the restart b̂/L is 0.004, the cap is 8.4-9.0 kB under J2 and 8.4-11.2 kB under J4, and b1 matches to
within 1 %. Q4 fails on one loss row by 0.01 ms, against an oracle recorded on an older tree; R1 carries the FAIL. The start clause is VOID: the
sim restarts cold, and it does not reproduce the VM's J2 cost. What does hold: J4 keeps J2's queue within Q4 on 44 of 45
saturated rows, and equals J2 on the over-capacity held row. The round's finding is that the start
needs the cap's *level* at the restart to be independent of b̂. The one gate tried that lifts the level (J5, which opens the
window) read worse than J2 at n = 10. That is not separated from noise (§4 item 4).

Owner, 2026-12-23: one time-boxed round, two days. One design, one sim screen, at most one VM session (the VM part is
the coordinator's, after this report). Host and Docker only here. Screen branch `lowdelay-screen` on github, never
merged: main `b0986909` + `cap-law-3-screen` merged (the J2/J3 seams, the closed-loop HyStart harness) + the change
below. Data and scripts: `evidence\ld\`.

## 1. The pick

What the history says each route still lacks:

| route | best evidence | what kills it inside this box |
|---|---|---|
| **Entrance rate from the one-way delay** (mean excess, a sample-count-aware margin) | the floor is honest in T5 (36/36 rows); the per-window mean excess tracks the wire queue (0.70-1.33) | a 1/√n margin fixes only G4'-2. Three failures stand by formula and are untouched by it: the floor absorbs a queue it never sees empty (creep J/H), a phantom excess collapses the rate through d (drift, route step), a dark path is not followed. No law arm has ever run. A VM session needs the ≤ 0.1 s report, i.e. ADR-0095's wire change |
| entrance rate from the in-tunnel sojourn S (L2-L6) | L5 works at Auto/Bulk | collapses at Realtime (the drain budget is T(δ)); dead by the no-mode-switch rule |
| **Window cap J2 + a start allowance that does not wait for growth** (picked) | VM2, no rate: ping p50 0.51-0.57x on H23/H24, 0.71-0.94x on D4/R1/P24/J rows, no rail broken (g ≥ 0.973), auto WINS, realtime DOMINATES (`cap-j2-vm2.md`) | its one blocker: the first seconds of a download, Realtime b1 0.50-0.55x, b3 0.60-0.74x; Auto pooled b1 0.89x |
| J3 (θ over k = 3 rounds) | fixes the open-loop ljit lag | failed Q4 (steady queue) by holding the floor; its start fix was not shown |
| floor keyed on "still in Startup" / app-limited | constant-free | the held-source trap: main at Realtime is in Startup 0.98-1.00 of the time, so the floor would un-cap H22-H24 |
| BBR pacer through the vendored quinn hook (ADR-0075) | the textbook brake | a rebase of a quinn fork plus a first measurement: weeks, not two days |

The cap is the only route with a rate-free VM win, an existing seam and harness, and one named blocker. The entrance
route would need a design, a wire change and two unresolved formula defects before a VM row. So this round spends its
one design on the cap's start.

## 2. The diagnosis the form rests on

J2's rate term, once θ reads 0, gives a path a window of b̂·(R̂ + (g_p − 1)·m̂) + W_min. A source that doubles every
round needs a window of twice the last round's delivery, 2·b̂·R̄₀. With R̂ ≈ R̄₀ ≈ m̂ that is 1.25·b̂·m̂ against
2·b̂·m̂: **ProbeBw's gain cannot carry a doubling source, by formula.** The excess waits at the entrance, the inner
TCP's round trip rises, and HyStart's 6 ms delay test ends its slow start early (`cap-law-3.md` §1a: every start exit
on the VM is HyStart's delay test, J2 halves the Realtime exit window). J2 gave Startup's gain only while θ saw b̂
grow 25 % in a round; the cap's own throttle holds the growth under that (§1d of `cap-law-3.md`), so θ falls to 0
exactly when the allowance is needed. J3 read growth over three rounds and still waited for growth; it also held a
jump for three rounds in steady state and failed Q4.

What is not true at a restart: a queue on the path. The cap's throttle puts its excess at the entrance, not on the
wire. So the path's own loop tells, at every round including the trickle before the restart, whether the probe room
the cap allows is in use. That is the signal this form uses instead of growth.

## 3. The law (J4), formula first

**Sentence.** A path's window holds what its measured delivery rate needs for one drained loop plus a probe margin.
The margin is Startup's while the path's last round showed none of the queue that ProbeBw's margin allows, and falls
linearly to ProbeBw's as the round's mean loop rises through that margin. Everything else is J2.

```text
   C_i  = max( b̂_i·(R̂_i + (g(φ_i) − 1)·m̂_i) ,  θ_i·W_s ) + W_min           (J2 with θ → φ in the gain only)
   g(φ) = g_p + φ·(g_s − g_p)
   φ_i  = clamp( 1 − (r̄_i − R̄_d,i) / ((g_p − 1)·m̂_i) , 0 , 1 )             set at each round start
   r̄_i  = mean of r_e over the round that just ended                       (held through a round with no sample)
   R̄_d,i = mean of r_e over the latest drained round (the round that sets R̂; an app-limited round only raises it)
   no R̂ yet: J2's cold margin g_s·m̂ (φ unused)
```

| symbol | provenance |
|---|---|
| b̂, m̂, R̂, θ, W_s = 2·init_cwnd, W_min | J2 (`cap-law-2.md` §1; paper draft on `cap-law-derivation`), unchanged |
| g_p = 5/4 | cited: BBR ProbeBw up-probe gain, the cap's existing margin |
| g_s = 2/ln 2 | cited: BBR Startup gain, "the smallest gain that lets the sending rate double each round" (BBR draft, Startup); already J2's cold margin |
| r_e | measured: bbr_rs's per-ACK-event loop time (a_e − max s_k), the input R̂ and m̂ already read |
| r̄ (mean over a round) | measured; the round is the controller's own clock (no new time scale) |
| R̄_d | measured: the same drained round as R̂, its mean instead of its max, under R̂'s app-limited rule |
| (g_p − 1)·m̂ | not a new constant: the queue time ProbeBw's margin adds over the drained loop, i.e. the room the cap itself allows; φ reads the share of it left unused |
| clamp | bind fractions reported per row (shares of events at φ = 1 and φ = 0) |

**Shape check (before any number).**
- No δ, ρ or hint; no latch; memory one round; continuous and non-increasing in r̄. Units: seconds over seconds.
  Order in N as J2 (per path).
- **Bound at the cap's fixed point.** With the cap binding and the pipe full, the round's loop is
  r̄ = R̂ + (g − 1)·m̂ + W_min/L + (b̂/L − 1)·(…), so r̄ − R̄_d ≥ (R̂ − R̄_d) + (g_p − 1)·m̂ + W_min/L > (g_p − 1)·m̂
  (R̂ is the max of the round whose mean is R̄_d). So φ = 0 there, and J4 = J2 at every saturated steady state,
  by formula (on paper; the VM's R̂ over-read, R̂/m̂ 1.28-2.06, is untested here).
- **Approach.** While φ > 0 the cap allows a loop up to R̂ + (g(φ) − 1)·m̂ + W_min/L, which is above the φ = 0 point,
  so a slowly growing source passes to φ = 0 before the cap binds: the steady queue is J2's. A source that surges
  faster than one round can overshoot it by at most (g_s − g_p)·b̂·m̂ for one round.
- **Restart.** The trickle's rounds carry no queue, so φ ≈ 1 before the restart (no waiting). The cap is then
  b̂·(R̂ + (g_s − 1)·m̂) + W_min ≥ 2·b̂·R̄₀ whenever R̄₀ ≤ (R̂ + 1.885·m̂)/2, which holds for R̂ ≥ R̄₀ ≥ m̂: a doubling
  source is never window-bound while the path shows no queue.
- **Held sources.** Below capacity: no queue, φ = 1, the cap sits at about J's cold level and binds nothing the
  source sends (equal goodput and delay by construction). Above capacity (the VM's H23/H24): the queue raises r̄,
  φ → 0, J4 = J2.
- **What it does not fix:** the restart cap is still built on the stale b̂ (0.04-0.12 of the link). It now grows
  2.9x a round instead of 1.25x. If the first round's own flight is what trips HyStart, J4 does not help; that is
  what the screen's start rows test.

## 4. Tuning (seeds 601-610, not scored; before the rule)

Two tuning runs of the closed-loop start rows (`cap_start_inner`, 10 seeds per cell, `evidence\ld\tune-cs.log`,
`tune2-cs.log`, logs in `tune-logs\`, `tune2-logs\`; scorer `evidence\ld\score_e.py`). What they showed:

1. **The sim's restart is cold.** In the scored run R̂ exists at the restart in 5 of 180 J4 runs at Realtime and 15 of
   180 at Auto (`p0_qrh`). It is cold in every S run; the warm runs are J runs. The cause is traced in one w24 log
   (`tune2-logs/realtime-w24-S-jcap2-601.log`): p0 is in Startup on all 315 `[QCC]` ticks, and `qrh=0` throughout.
   Even in 4 s of bulk, the closed-loop inner CUBIC never fills the path, so bbr_rs never reaches Drain and never
   runs a ProbeRtt round. On the cold branch J4 never reads φ, so **J4 = J2 run for run on every S row** (identical b1, exit, cap).
   The VM had R̂ at every load start (a ProbeRtt in the ping phase). A warm pre-phase added for this round (`w24`: 4 s of
   bulk, then the trickle) did not help: still 0 of 20 S runs warm. So the sim cannot put J4 where the VM put J2.
2. **The cold branch tests J4's premise anyway, and it fails.** The cold cap is max(g_s·b̂·m̂, θ·W_s) + W_min: Startup's
   gain on the stale b̂, which is the level J4 gives a warm restart at φ = 1 (1.1-1.4x of it at the VM's R̂/m̂). On Auto
   S-R1 it reads b1 0.63x base, b3 0.60x, 5 of 10 early HyStart exits (base 0), at 24-40 segments, 222-328 ms in, with
   a p0 restart cap of 32-40 kB. So the gain on a stale b̂ is not enough; the cap's level at the restart is.
   **Correction after the scored run (§6):** at n = 30 on the scored seeds Auto S-R1 reads J2/base b1 1.09, so this
   n = 10 cost was seed noise. The level-not-gain point is carried by the open-loop ramp row instead (§6, (c)).
3. **Where φ does act (J rows, R̂ appears during the run), J4 is worse than J2**: J-P24 Realtime b1 0.74 vs 0.89, Auto
   0.88 vs 1.10; J-R1 Auto 0.71 vs 0.82 (n = 10, per-seed noise not separated).
4. **The advisor's floor variant** J5 = J2 with the floor gated by max(θ, φ) once R̂ exists (cap ≥ W_s at a warm
   restart) was checked on paper (floor-governed fixed point W/BDP = 5s/(1+4s) < 5/4, so the rate term governs a
   saturated steady state) and in the same tuning run. It is identical to J2 where cold, and lower where it acts
   (Realtime J-P24 b1 0.66, J-R1 0.81 vs J2 0.89 / 1.60; Auto J-P24 0.82 vs 1.10). That is n = 10, which §6 shows can be
   noise, so J5 is **not separated from noise**. The mechanism (the open window lets the start burst onto the wire, and
   HyStart reads that queue) is an untraced inference. Dropped; not screened.
5. **The harness does not reproduce the VM blocker:** Realtime J2/base b1 is 1.29-1.36 here against 0.50-0.55 on the
   VM; Auto S-R1 is 0.63 here against 1.14 on the VM.

## 5. The stop rule (written 2026-12-23 after tuning, before any scored row; frozen)

Form under test: J4 exactly as §3 (seam `RWM_WD_JCAP4=1`, `lowdelay-screen` `7c0ed76f`). Arms: base/default, jcap2
(control, re-run on this tree), jcap4 (scored). Seeds: 701-716 (a), 701-708 (c, d), 701-730 (e). No tuning, no
re-run.

- **(a)** cc_sim round 4, 46 rows, t ≥ 2 s, oracle `rhs/r4-co.log`. R1: goodput ≥ 0.95 x default on every row.
  Q1-Q3 as `cap-law-2-rule.md`. **Q4 against J2** (verbatim from `cap-law-3-rule.md`): on every saturated row
  q2(J4) ≤ 1.10 x q2(J2) + 0.25 ms and jbw(J4) ≥ jbw(J2) − 0.05. Executes: as round 3 (R̂ present ≥ 80 % of events,
  jbw ≥ 0.2).
- **(c)** `cap_ramp` c2/soak/ljit x cold/idle12/pre24: b1, b3 ≥ 0.95 x default on every row.
- **(d)** `cap_held` AL90, AL50, AL105: H1 goodput ≥ 0.95 x default, H2 owd ≤ default + 0.25 ms; **H3 (AL105, the
  over-capacity held row): owd(J4) ≤ owd(J2) + 0.25 ms and W/BDP(J4) ≤ 1.10 x J2's.**
- **(e)** start rows, P24/R1/W24 x S/J x Realtime/Auto, 30 seeds per cell. Scored only if both hold, else VOID for the
  start claim (reported; the VM is then its only judge):
  - executes: R̂ and R̄_d present at the restart (`p0_qrh > 0`) in ≥ 50 % of J4 runs per hint;
  - reproduction: J2/base pooled b3 ≤ 0.92 at Realtime on the same seeds.
  If scored: E1 J4/base pooled b1 ≥ 0.95 and b3 ≥ 0.97 per hint; E2 early exits (≤ 40 segments) J4 ≤ base + 2 per hint.
- (b) (engine S0 cells) is dropped from this round for time; its J2 numbers stand from round 2-3.
- **FAIL** = any R1, Q1-Q4, H1-H3 breach, or E1/E2 if scored. **PASS** needs (e) scored and passed: a screen in which
  the start claim is void cannot recommend a VM session for a change whose only purpose is the start.

**Registered predictions.** (a): Q4 holds (J4 = J2 at every saturated fixed point, §3); φ = 0 share ≥ 0.9 on saturated
rows. (c): as J2 (cold and idle rows), pre24 ≥ J2. (d): AL90/AL50 equal to main; AL105 equal to J2. (e): VOID by
executes (tuning: 0-10 % warm on S), and if scored, E1 fails at Auto (tuning §4 item 2).

## 6. Results (scored seeds; `evidence\ld\scored\`; branch `lowdelay-screen` `7c0ed76f`, Docker, LTO off)

| clause | result |
|---|---|
| (a) R1, Q1-Q3 (45 saturated rows of 46) | pass: goodput ratio ≥ 0.95 on every row, 0 breaches (`co-score-jcap4.txt`) |
| (a) **Q4 vs J2** | **FAIL on 1 of 45 rows**. On 20/0/100 with loss, q2 is 7.86 → 8.91 ms against a bound of 8.90; jbw is 0.980 → 0.931 against 0.930. On the other 44 rows q2(J4)/q2(J2) is 0.93-1.18 (median 0.99) (`q4-score.txt`) |
| (c) R1 ramp | **FAIL on ljit pre24**: b1 0.940, b3 0.981. J2 reads the same on the same seeds, 0.940 / 0.981 (per seed J4 ≈ J2 to 1 %). At the restart, b̂/L is 0.004 and φ is 1 on 5 of 8 seeds. The cap at the restart (`at_start cap=`) is 8.4-9.0 kB under J2 and 8.4-11.2 kB under J4; φ moved it on 3 seeds. Every other ramp row is ≥ 0.968 (`ramp.log`) |
| (d) H1-H3 | pass. AL90 and AL50: goodput 1.0000, owd equal to main. **AL105** (held source over capacity): J4 equals J2 (owd 12.46 vs 12.57 ms, W/BDP 1.95 vs 1.96, φ = 0 on 99.7 % of events). Main reads 17.14 ms there (`held.log`) |
| (e) start rows, 1 080 runs | **VOID** under both conditions. Executes: R̂ present at the restart in 3 % (Realtime) and 8 % (Auto) of J4 runs, against a bar of 50 %. Reproduction: J2/base b3 is 1.25 at Realtime, against a bar of ≤ 0.92. One Auto run read `na` (S-P24, seed 712) (`e-score.txt`) |

Verdict by §5: **FAIL**. The R1 breach and the Q4 breach are each enough, and the start claim is void.

Other readings:
- **Predictions.** Q4 "holds" was missed by one row. The fixed-point argument assumes the loop never drains. φ = 0 holds
  on 0.95-1.00 of events without loss and 0.56-0.99 with loss; the inference is that loss recovery drains the loop.
  "AL105 equal to J2" held. "(e) VOID" held.
- **Held rows below capacity: J4 gives back part of J2's window cut.** W/BDP J4 vs J2 is 2.90 vs 2.16 on AL90 and
  2.25 vs 1.54 on AL50 (main 3.84). φ is about 0.85 there, as designed. The sim cannot fail on delay there, because
  main's held queue is about 0.
- **Where φ acts in the start rows, J4 tends to sit below J2.** This happens on the J rows, where R̂ appears during the
  run. Pooled b1: Realtime J-R1 1.07 against J2's 1.24; Auto J-R1 0.98 against 1.14; Auto J-P24 1.04 against 1.16.
  Per-seed signs (J4 > J2 / J4 < J2 / equal, n = 30): Realtime p24 10/15/5, r1 8/18/4, w24 6/13/11; Auto p24 13/15/2,
  r1 10/20/0, w24 15/14/1. A lean, not a separation. The mechanism is not traced.
- **The sim's J2 is faster than base at every start cell** (b1 1.09-1.42). The VM read 0.50-0.55 at Realtime. This
  harness cannot judge the cap's start-up cost in either direction.

## 7. Recommendation: no VM session

A VM session tests one change against main. J4 has no evidence of fixing the start, which is its only purpose:
- the sim cannot exercise it;
- where it acts, it is slightly worse than J2;
- the ramp breach shows that its lever (the margin on b̂) cannot lift a restart cap of 8-11 kB.

Its steady state is J2's, and the VM already measured J2. So a session would spend 13+ h to learn what the rows above
predict. No registration draft is attached.

For the owner, if the cap is reopened after this box:
- **What is indicated.** Queue absence works as a constant-free signal that the probe room is unused. It reads 0 on
  0.95-1.00 of events on lossless saturated rows and 0.997 on the held source over capacity. Behaviour under the VM's
  R̂ over-read is untested.
- **What the start needs.** The restart cap must not depend on b̂: the level matters, not the gain (the ramp breach).
  Opening the window instead may cost the start through the wire queue (§4 item 4, unseparated). The data points to the pacer and window seat, not the cap formula. Two routes
  were not tried:
  - pacing from the model window while the cap applies to cwnd only (a quinn-side change, `cap-law-3.md` §3d);
  - main's own Startup kept until the first warm round (a mode-like latch, rejected before).
  Both are design decisions for the owner.
- **The measurement gap is the real blocker.** No host rig reproduces the VM's start cost. The VM run of
  2026-12-21 had R̂ at every load start; the sim has it at 3-8 %. Any next cap round should first build a start
  rig that is red on main + J2: many short VM starts, with the HyStart exit window as the read (roadmap note,
  2026-12-21).

Declared deviations: row set (b) was dropped for time (in the rule), and one Auto run that read `na` was excluded
from its pooled cell. The rule's frozen copy (not kept; the rule text is reproduced in this write-up) was saved before the scored
launch.

Branch `lowdelay-screen` (github, never merge) carries the seams jcap4 and jcap5 (§4 item 4), the `w24` pre-phase,
the AL105 row and the gauges. Scorers and logs are in `evidence\ld\`.
