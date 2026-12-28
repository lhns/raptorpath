# Window cap, round 3 (J3): fixing J2's Realtime start-up cost (2026-12-21)

The owner's ruling (2026-12-21): J2 does not ship with its Realtime start-up cost, and the fix comes before merge.
Host and Docker only. This round has four parts:
- the diagnosis, from the VM2 logs (`cap-j2-vm2/`);
- the fix, written formula first;
- the stop rule, written before any screened row: `docs/results/cap-law-3-rule.md`;
- the sim screen on `cap-law-3-screen`, never merged.

The scripts are in `cl3/`, and the screen data is in `cl3/tune/` and `cl3/scored/`.

## 1. Diagnosis: why Realtime pays and Auto does not

### 1a. What ends the start: the inner TCP's HyStart, and no loss

The cost follows one quantity: the inner TCP sender's cwnd when its slow start ends. b1 tracks it cell by cell.
Every start cell has 0 retransmits in its first seconds. On every start row and arm, the kernel counters
(`counters.txt`, the sender namespace) show `TcpExtTCPHystartDelayDetect` = 1 and train detection = 0. So Linux
CUBIC's HyStart delay test ends slow start. It fires when the minimum RTT of a round's first 8 ACKs exceeds the
flow's minimum by clamp(min/8, 4, 16 ms), which is about 6 ms here.

HyStart exit cwnd, in segments, over 6 passes (`cl3/hystart.txt`):

| preset | row | J2: median segs (kB) | M: median segs (kB) | exits ≤ 40 segs, J2 / M |
|---|---|---|---|---|
| realtime | S-P24 | 50 (23) | 136 (62) | 3 / 1 |
| realtime | S-R1 | 134 (61) | 329 (150) | 1 / 0 |
| realtime | S-D4 | 138 (63) | 252 (115) | 1 / 1 |
| realtime | J-P24 | 85 (39) | 72 (33) | 2 / 3 |
| auto | S-P24 | 91 (104) | 92 (105) | 0 / 0 |
| auto | S-R1 | 93 (106) | 90 (104) | 0 / 1 |
| auto | J-P24 | 88 (101) | 54 (62) | 1 / 0 |

- **On S at Realtime, J2 halves the exit:** 23-63 kB against 62-150 kB.
- **On S at Auto, both arms exit at the same place:** about 90 segments, 104 kB, roughly one p0 BDP (100 kB). That
  is the natural exit, where the pipe is full and the queue starts.
- **On J rows, main exits early as often as J2.** netem's ±8 ms jitter alone trips the 6 ms delay test. That is a
  main-side exposure, the same with or without the cap (§1e).

### 1b. The Realtime-specific shape: 456-byte segments

Realtime runs symbol 512, so the TUN MTU is 508 (`tun-link.txt`, `perf.rs` `chunk_payload_len`) and the inner MSS
is 456 B. Auto's MTU is 1196 and its MSS is 1144 (`ss.txt`). Slow start counts segments, so the two presets start
differently:

| | Realtime | Auto |
|---|---|---|
| initial window (10 segments) | 4.6 kB | 11.4 kB |
| HyStart arms at 16 segments | 7.3 kB | 18 kB |
| doublings to reach one p0 BDP | 4.4 | 3.1 |

At the same cap, Realtime's inner flow therefore spends about 1.5 more rounds in HyStart's armed zone below the
pipe. A delay rise of about 6 ms costs it 2.5 times fewer bytes.

The stale rate estimate is also lower at Realtime. At the P24 restart b̂/L is 0.036-0.041 at Realtime against
0.08-0.12 at Auto (the trickle's opening burst is paced and framed differently). So J2's cap at the restart is
0.11 path BDP at Realtime against 0.17-0.21 at Auto (`cells.tsv` `capr`, corrected tick).

### 1c. Which cap term binds, and for how long

Event-weighted, from the cumulative counters per tick (`cl3/cumwin.txt`):
- floor = Δqj2[0]/Δev, the share of events where θ·W_s is the larger term;
- θ = Δqj2[1]/Δev;
- bind = Δqcapb/Δqcapt.

These are p0 means over 6 J2 cells. Windows are in engine time from tb, the first sender tick with src > 300 sym/s.

| window after tb | Realtime S-P24: floor / θ / bind | Realtime S-R1 | Auto S-P24 | Auto S-R1 |
|---|---|---|---|---|
| −0.6-0 s (restart) | 0.01 / 0.01 / 1.00 | 0.09 / 0.09 / 0.91 | 0.07 / 0.07 / 0.93 | 0.30 / 0.28 / 0.69 |
| 0-0.5 s | 0.62 / 0.40 / 0.72 | 0.61 / 0.51 / 0.60 | 0.58 / 0.49 / 0.62 | 0.63 / 0.54 / 0.64 |
| 0.5-1 s | 0.41 / 0.23 / 0.91 | 0.24 / 0.18 / 0.95 | 0.11 / 0.11 / 0.98 | 0.09 / 0.06 / 1.00 |
| 1-3 s | 0.13 / 0.08 / 0.99 | 0.02 / 0.03 / 0.98 | 0.00 / 0.02 / 0.94 | 0.02 / 0.03 / 0.99 |

- **At the restart, the rate term binds** (b̂·(R̂ + m̂/4) + W_min with a stale b̂): 10-25 kB on p0 at Realtime
  P24, 0.11 BDP. θ = 0, because the trickle's rounds measured no growth.
- **For the first half second, the floor wins on 0.6 of the events.** θ reaches 1 for single rounds, because the
  first bulk round grows b̂ three-fold, and then drops back to 0 on the next round. Tick traces (`cl3/firstopen.py`)
  show the pattern on both presets: the cap is 485 kB for one tick, then 24-60 kB at Realtime and 80-166 kB at Auto.
- **From 0.5 s the rate term binds almost always** (bind 0.91-1.00), with θ at 0.1-0.2. Median cap over the first
  second (`cl3/restart.tsv`): 0.42-0.58 BDP at Realtime against 1.03-1.13 at Auto.
- **The rate term binds until b̂ reaches the link.** b̂ on p0 reaches 0.9 L after 3.7-5.1 s at Realtime with J2,
  against 2.6-2.8 s for M. At Auto both arms take 0.8-2.1 s.

So the cap's terms behave the same way at both presets. What differs is where the inner flow sits when the rate
term takes over:
- At Auto the cap after the first second sits at about one BDP, which is where the inner flow exits anyway.
- At Realtime it sits at 0.4-0.6 BDP, the queue the excess builds trips HyStart's 6 ms test, and slow start
  ends at 30-60 segments.
- After that, CUBIC's own growth takes 3-10 s to reach the link. That is the b3 and b10 deficit: 0.60 / 0.74 on
  b3 and 0.94-0.96 by b10.

### 1d. The cause in the form

The rate term at θ = 0 lets b̂ grow by at most (R̂ + (g_p − 1)·m̂ + W_min/L)/R̄ per tunnel round. A slow-start
source wants to double every one of *its* rounds. The inner TCP's round is the tunnel loop plus its own ACK path:
50-60 ms, plus queue, against p0's 40-45 ms. Measured on M's unthrottled start, b̂ grows about 1.3 times per
tunnel round (4.4 times per 0.25 s tick). That is right at J2's θ threshold of g_f = 1.25 per round. Once the cap
throttles the flow slightly, growth falls below 1.25, θ reads 0, the cap falls to the rate term, and the throttle
deepens. It is a positive feedback loop, and the J2 trace shows it: θ 0.50, 0, 0.08, 0, 0.03 while b̂ climbs.

**J2 transcribed main's full-pipe test k times stricter.** Main stays in Startup while b̂ grows by g_f within
k = 3 rounds (`check_if_full_bw_reached`: growth against the b̂ at the last 25 % jump, three flat rounds to exit).
J2's θ asks for g_f in every single round.

### 1e. Main's own exposure (a separate finding, not J2's delta)

Main at Realtime exits early too, though less often:
- 1 of 6 S-P24 cells exits at 30 segments; 3 of 6 J-P24 cells exit at 29-34;
- on J rows the jitter alone exceeds HyStart's 6 ms delay test;
- at the restart main also paces from the stale b̂: in Startup, quinn paces at 1.25 × window/srtt and the window
  is ≥ W_s, so main's start is not window-bound, but HyStart still sees the path mix (p1's +40 ms) and the jitter.

This is why Realtime's b1 is bimodal on both arms: per-pass J/M ratios run 0.2-2.0. A mean b1 ratio at n = 6
cannot decide a start-up clause, so the VM clauses in the rule add the HyStart exit cwnd and a count of early
exits.

### 1f. Why the sim missed it

- **`cap_ramp`'s bulk source is open-loop** (`sc.bulk_until`: an infinite backlog). It fills any window at once, so
  b̂ grows at the controller's pace, θ reads that growth correctly, and a one-round lag costs one loop (0.93 on
  ljit pre24). A closed-loop source is different:
  - its growth per tunnel round depends on its own RTT;
  - the cap's throttle feeds back into that growth;
  - its slow start ends for good on a 6 ms delay rise.

  So on the VM the same lag and the drop-back cost the inner flow's whole slow start.
- **The sim's packets are 1200 B**, with an MTU floor of 1350. Realtime's 456 B segments are not modelled.
- **The engine sim has a closed-loop CUBIC** (`SIM_INNER`), but without HyStart: it leaves slow start only on loss.
  Round 3 adds Linux HyStart, MSS by hint and a pre-phase to it (§3).
- **quinn's pacer is modelled in `cc_sim`** (it is quinn's own), so it is not part of the miss.

## 2. The fix (formula first)

**The sentence.** The start allowance holds while the measured rate has grown by Startup's growth target within
Startup's own window of rounds, read at every ACK. It fades as that growth stops.

    C_i = max( b̂_i·(R̂_i + (g(θ_i) − 1)·m̂_i) ,  θ_i·W_s ) + W_min                    (J2, unchanged)

    θ_i = clamp( (b̂_i / b̂_i(r − k) − 1) / (g_f − 1), 0, 1 ),  read on every ACK event   (J3)

| symbol | provenance |
|---|---|
| b̂_i | measured: the live max-filter estimate at the event (`qbw`) |
| b̂_i(r − k) | measured: b̂ at the start of the round k rounds back. With fewer rounds the oldest start is used, and θ = 1 before the first round (J2's rule) |
| k = 3 | cited: main's `K_ROUND_TRIPS_WITHOUT_GROWTH_BEFORE_EXITING_STARTUP`, BBR's full-pipe window. BBR waits three rounds so that a plateau imposed by something other than the bottleneck is not read as a full pipe. Here the plateau comes from the source's own ACK clock |
| g_f = 5/4 | cited: main's `K_STARTUP_GROWTH_TARGET` (unchanged from J2) |
| read per ACK | no constant: b̂ is updated per ACK, and θ is a function of b̂ |

**Shape check** (before any number):
- θ is still a clamp of a linear map of growth, so it is continuous and monotone in b̂. No δ, ρ or hint is read,
  and there is no mode and no new constant.
- **Steady state** (b̂ flat): θ → 0 within k rounds, as main's exit takes k flat rounds. After a lone b̂ jump of
  x < 25 %, θ = (x − 1)/(g_f − 1) is held for k rounds instead of 1. Round 2's θ > 0 share (about 9 % of events)
  becomes up to about 3 times that, at the same magnitude. That is a steady-state risk, so the rule carries a Q4
  clause against J2.
- **Restart:** the first ACK whose delivery-rate sample lifts b̂ by 25 % over the trickle's b̂ sets θ = 1 inside the
  round. That removes J2's one-round lag, the ljit pre24 cause.
- **Ramp:** a source that grows 1.3 times per tunnel round shows 2.2 times over 3 rounds, so θ = 1 with a wide
  margin. A throttled ramp at 1.05 per round still reads θ = 0.64, so the floor is ≥ 0.64·W_s = 310 kB, about
  3 BDP on S p0. The feedback is broken: the cap stays open unless growth over 3 rounds is genuinely below 25 %.
- **Units and order in N:** the same as J2.

**Advisor consultation and the candidates weighed:**
- **θ per ACK alone:** removes the lag, but between two inner bursts the cap is the same as J2's, so the drop-back
  remains (§1c). It is part of J3, not the whole fix.
- **An allowance keyed on "b̂ is stale"** (time since a non-app-limited refresh): this needs a time scale, which is
  a new constant. Its constant-free form, where app-limited rounds do not update θ (main's
  `check_if_full_bw_reached` skips them), risks a trap:
  - on held sources most cap-bound events are app-limited (VM bindw 0.08-0.24 against bind 0.53-0.78);
  - main at Realtime stays in Startup 0.98-1.00 of the time;
  - so θ could stick at 1 and leave the 485 kB floor on exactly where the cap's Realtime benefit was measured
    (d 0.52-0.57 on S-H22-H24).

  Rejected.
- **"Never below the uncapped window until the first post-restart round delivers":** a latch, so a state bit. It
  carries the same un-capping risk. Rejected.

## 0. Verdict: FAIL by the rule (Q4). No VM session.

All scored rows were run as registered: seeds 501-516 / 501-508 / 501-506 / 501-503, at commit `1106a366`. The
rule and the form did not change after the first scored row.

Data is in `cl3/scored/`:
- `co.log` with `co-score-jcap3.txt` and `q4-score.txt`;
- `ramp.log` with `ramp-score-jcap{2,3}.txt`;
- `held.log` with `held-score-jcap{2,3}.txt`;
- `s0.log` with `s0-score.txt`;
- `cs.log` with `e-score.txt`.

`score_q4.py` was checked first on two known inputs. With round 2's J2 copied as J3 it reports 0 breaches; with
5 ms added to that copy's owd it reports 46 breaches.

| clause | result |
|---|---|
| **Q4 (a)**, steady state against J2 | **FAIL on 4 of 44 saturated rows**, all 20 Mbit/s with d 5 ms and jitter. Queue on 5/1/20 off: q2 5.87 against the bound 1.10 × 5.06 + 0.25 = 5.82 ms. Bind share falls on 5/2/20 on (0.667 → 0.615), 5/3/20 off (0.977 → 0.634) and 5/4/20 off (0.921 → 0.684). Over all rows q2(J3)/q2(J2) is 0.87-1.16, median 1.01 |
| **Q4 (b)** | **FAIL on c8_auto_n2**: wire queue 9.9 ms against the bound 1.10 × 8.3 + 0.25 = 9.4 ms. Both clean seeds exceed it: 502 reads 8.9 against 7.7, 503 reads 10.8 against 9.0. The four c2 cells pass (5.6-5.9 against 5.3-5.6 ms) |
| R1, goodput | pass: (a) 0.999-1.004; (b) 0.994-0.999 L; (d) 1.0000 |
| R1, ramp (c) | pass: every cell ≥ 0.95. pre24 ljit b1 is 0.957 and b3 0.987, where J2 breached again on the same seeds at 0.934 |
| Q1-Q3 (a) | pass: q2/q_form 0.66-1.20, 0 breaches |
| Q-b (b) | pass: J3 wire queue 5.6-9.9 ms against base's 15.0-24.6 |
| H (d) | pass: AL90 / AL50 goodput 1.0000, owd equal to main (7.97 / 7.30 ms), W/BDP 2.16 / 1.59 |
| E (e) | pass, weak: Realtime b1 1.34 and b3 1.49 × base, Auto 1.29 and 1.40; early exits 1 against 2 and 4 against 5. On the scored seeds J2 shows no cost either, so this harness does not separate J2 from base at n = 6 |
| executes | all hold. (a) has no void row. (c) pre24: θ > 0 at 12-52 ms, inside the 100 ms bound. (b) capbind 0.70-0.88. (d) capbind ≥ 0.95 |

**The failure is the risk the rule registered.** Holding a b̂ jump for k = 3 rounds raises the steady-state floor
on the jittered 20 Mbit/s, d 5 ms rows:
- floor share up to 0.105, against J2's 0.031;
- θ > 0 on 0.24-0.26 of events, against 0.09;
- mean θ up to 0.037, against 0.010.

There the floor θ·W_s, not the rate term, governs on a visible share of events. So the cap binds less, and on one
row the queue grows. The same holds on the c8 engine cell.

Outside the start, J3 is no better than J2, and on these rows it is worse. Its start benefit is shown only by an
open-loop sim (ljit pre24 passes where J2 fails) and by a closed-loop harness that cannot tell J2 from base.

**Infrastructure note.** c8_auto_n2 seed 501 failed at 4.3 s in all three arms, base included: the engine ended
with "connection refused". That is a harness failure, not an arm effect. c8 was scored on 502-503.

**By the rule, the FAIL ends the cap for 0.2 unless the owner reopens it.** If the owner reopens, these are the
options the data points to; I have not tested them:
- **A shorter memory than k = 3.** Any memory beyond one round on these rows trades steady-state bind for start
  room.
- **A restart allowance that does not wait for growth.** This carries the held-source risk set out in §2.
- **Accepting J2 with its Realtime start cost.** The owner has already ruled this out.

The diagnosis in §1 stands, with two corrections:
- HyStart fires in the first 0.2-0.7 s, so the cost lies in the first rounds plus the drop-back, not after
  0.5 s alone;
- the §3b pacer idea is not supported (`pace=0%`; quinn's 10-MTU minimum burst).

## 3. Screen

**UPDATE: §3b-3c below are superseded.** Rule addendum B withdrew the tuning stop. On the scored seeds 501-506,
(e) PASSES E1 and E2. jcap3/base:
- Realtime b1 1.34, b3 1.49, early exits 1 (base 2);
- Auto b1 1.29, b3 1.40, early exits 4 (base 5).

On the same seeds jcap2 shows no cost (Realtime S-R1 has one `na` run), so the harness does not separate J2 from
base at n = 6. Data: `cl3/scored/e-score.txt`.

The pacer mechanism in §3b is NOT supported:
- DIAG `wait[pace=0%]` in both arms;
- quinn's pacer has a 10-MTU minimum burst.

Treat it as an open hypothesis. Rows (a)-(d) were launched on 2026-12-21, in containers dc-cl3-co and dc-cl3-rh,
with output in `dk5/out-cl3-{co,rh}`.

### Original tuning-stage text (superseded)

The rule was frozen before any row (`docs/results/cap-law-3-rule.md`).

**Harness.** On `cap-law-3-screen` (commits `95dec6b1`-`1106a366`):
- seam `RWM_WD_JCAP3` / `Rev "jcap3"`;
- `transport::bbr_rs` passes 32/32: the 29 old tests and 3 new θ_J3 unit tests;
- `inner.rs` gained Linux HyStart (both detectors), `SIM_INNER_PLEN` and `SIM_INNER_PRE=p24|r1`;
- new ignored test `tests/cap_start_inner.rs`;
- the jcap3 arms in `cap_ramp`, `cap_held`, `c2_round4` and `sim_s0_screen`.

Tuning ran on seeds 361-362 only (`cl3/tune/cs-sorted.log`, `cs-logs/`, `ramp.log`).

### 3a. Reproduction precondition: met

Link S, P24 and R1 pooled, 4 runs per arm:

| | base | jcap2 | jcap3 |
|---|---|---|---|
| Realtime b1, sum of runs | 1.99 MB | 1.39 MB (**0.70**) | 1.21 MB (**0.61**) |
| Realtime early exits (≤ 40 segments) | 0 | 1 | 1 |
| Auto b1, sum of runs | 3.43 MB | 3.56 MB (1.04) | 2.61 MB (0.76) |

- jcap2's ratio at Realtime is 0.70, within the rule's ≤ 0.85, and it has one more early exit than base.
- jcap2's ratio at Auto is 1.04, within the rule's ≥ 0.90.

So the closed-loop harness reproduces the VM: J2 costs Realtime's start and not Auto's. Every exit in all 48 runs
is HyStart's delay test, as on the VM.

### 3b. J3 does not fix it

- **At Realtime it is worse than J2:** b1 0.61 against J2's 0.70.
- **At Auto it costs where J2 did not:** S-P24 seed 361 exits at 24 segments, 224 ms in, with b1 0.27 × base.
- **On the jittered link J3 equals J2 on most runs:** J-P24 Realtime 361 exits at 24 segments in both arms.

The trace of Realtime S-R1 seed 361 (`cs-logs/realtime-r1-S-jcap3-361.log`; the start is at engine t ≈ 29.5 s)
shows why:
- At the start the cap is 20 kB on p0 and 9 kB on p1, with θ = 0.
- HyStart fires 225 ms in, at cwnd 24 (12 kB). That flight is below the cap, so **the window was not what
  delayed it.**
- θ_J3 then reaches 1 (cap 485 kB at t = 29.9), but the inner flow has already left slow start. b̂ goes flat, and
  θ is back to 0 by t = 30.2.
- Base on the same seed has the same pre-start b̂ (121 kB/s). Its window is 479 kB, and it exits at 72 segments.

The remaining difference between the arms is quinn's pacer, which paces at 1.25 × window/srtt (`pacing.rs`,
`optimal_capacity`). With the window capped at 20 kB, the restart flight is paced at about 0.6 MB/s. Twelve kB
spread over about 20 ms is more than HyStart's 6 ms threshold. Main's window is ≥ W_s in Startup, so its pacer
does not bind. This mechanism comes from one trace, not a test. It is the advisor's pacer check, and it fits every
J3 early exit (224-230 ms, before b̂ can show growth).

So **any cap that is a few packets at the restart and opens only on measured growth is at least one loop late.**
HyStart judges the restart flight's first rounds, so a θ read faster or over more rounds cannot reach them.
The diagnosis in §1 was right about the drop-back after the first second, but at the restart itself the binding
element is the pacer reading the capped window.

### 3c. Verdict: STOP, no VM session

By the rule, the (e) rows would FAIL E1 at both hints:
- tuning gives b1 jcap3/base of 0.61 (Realtime) and 0.76 (Auto) against the 0.95 bar;
- the clause has no tune-and-rerun exit;
- spending about 4 h of scored rows (a)-(d) on a form whose own target clause has already failed in tuning would
  only add rows to a FAIL.

The scored rows were not run. **J3 is not ready for the VM.** Per the rule, the cap for 0.2 ends here unless the
owner reopens it.

The `cap_ramp` pre24 tuning (open-loop source) ran on 2 seeds:
- J3 passed the ljit/c2 lag: c2 θ > 0 at 9-16 ms against J2's 21-27 and default's 53;
- b1 is 0.97-0.98 × default at c2 and 0.95-0.97 at ljit (equal to J2).

This is the open-loop sim agreeing with the change. It is not evidence for the closed-loop start.

### 3d. What a reopen would have to decide (owner)

The restart needs the window, and through it the pacer, to stay at least at main's Startup level until the flow
has shown its rate. That has to be decided without waiting for growth.

The only constant-free signal that b̂ has not measured the path is the one main uses: Startup's full-pipe test,
which skips app-limited rounds. Keyed on it, the floor would be on at the restart. That risks the held-source trap
of §2 (main at Realtime stays in Startup 0.98-1.00 of the time), which would un-cap exactly the rows where J2's
Realtime benefit was measured.

Separating the pacer from the cap (pacing from the model window, the cap on cwnd only) would need a quinn-side
change. It would also leave the restart burst unpaced into the cap. Both are design decisions, not tuning.

Main's own exposure (§1e) stands either way:
- at Realtime, main's start exits HyStart at 29-34 segments in 4 of 18 start cells;
- on the jittered rows, netem's ±8 ms alone trips the test.
