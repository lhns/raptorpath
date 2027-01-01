# path-stall: why a light flow loses packets during a single-path outage (diagnosis, fix D1, design D2; 2027-01-01)

Owner decision 2027-01-01: fix the path-failure stall before 0.3.0, then re-soak. The 0.3.0 soak's Realtime leg
failed clause 2: path-0 outage 1 of 5 (at +1200 s) gave a 4.1 s ping gap (limit 3 s; v0.2.0 2.3 s max).

## 0. Summary

- **What the soak saw.** Traffic moved to path 1 at +1.3 s (ping RTT 45 → 85 ms). Replies continued to +4.3 s,
  icmp_seq 1206-1208 (sent +5.25, +6.25, +7.25 s) were lost, replies resumed at +8.4 s. These are three lost
  pings, not one silence. The RTT of every reply in the outage stays at 84-88 ms, so nothing queued.
- **Mechanism (measured in the sim, §2).** The stalled-leg term (paper §5.7) prices a dark leg out of placement
  once its oldest charge is older than τ_i. The in-flight expiry sweep then empties the dark leg's charge log, and
  the leg prices at its base again. At its base it is the cheapest leg, so it takes nearly every first send for
  about τ_i + (E_1 − E_0), about 100-280 ms. Then it drops out again. The paper designs this as the probe that
  sees the leg's return without a death. Every packet of that run is lost with the leg. At Realtime's λ = 124 the
  resends arrive late and are given up (345 give-ups in the cell). At λ = ∞ they arrive late but arrive. The
  runs stop at the dead-path verdict, about +7.3 s (H_dead = 6 s plus the tick phase).
- **D1, a bug (fixed on `fix-path-stall`).** With `RWM_DIAG=1` the `[DIAG]` tick also swept active legs every
  0.25 s, so the probe ran every 0.25-0.5 s instead of every T_rep = 2 s. The soak runs with `RWM_DIAG=1`
  (`tools/soak/soak.sh`), and so does every sim and VM row. A loss pattern with a 0.5 s period aliases with a
  1 Hz ping: a ping whose phase falls in the runs loses every ping until the death. Sim, soak legs, Realtime: the
  1 Hz gap reached 8.0-9.0 s, with 21-35 of 50 ping phases over 3 s (seeds 1-6). A diagnosis gate must not change
  behaviour, so the fix removes that expiry. With it, the trace with diag on is byte-identical to the trace with
  diag off.
- **D2, a law question (not built, §5).** After D1 the designed probe still costs a light flow one run per T_rep:
  42-47 of the probe's 1 000 packets over a 20 s outage at Realtime, with a 1 Hz gap of 2.0-3.04 s (1 of 300
  seed × phase readings over 3 s). Removing that cost changes what a_i reads, which is a law change. The design
  is in §5. It needs its own VM proof.
- **Not the cause.** The order hold (H = 0 at Realtime: no hold) and the ICMP payload: the probe is plain UDP and
  shows the same pattern. The 6 s dead-path horizon is not the cause either. It sets how long the probing lasts
  (it ends at the death), not the loss.

## 1. The soak's timeline (`release/soak030/realtime`, `ping.log`, `events.tsv`)

| | time from outage start | reading |
|---|---|---|
| outage_start path 0 | 0 | events.tsv 1798761148.414 |
| icmp 1201 | +0.38 s reply | 135 ms (in flight at the cut) |
| icmp 1202-1205 | +1.3 to +4.3 s | 84-87 ms (path 1) |
| icmp 1206-1208 | sent +5.25, +6.25, +7.25 s | lost |
| icmp 1209 | +8.43 s reply | 85.9 ms |
| client `[DIAG]` np_act 2 → 1 | ≈ +5.8 s | the coordinator's reading (diag logs not copied) |

The soak's Auto leg peaked at 1.4 s in the same run. v0.2.0's Realtime (λ = ∞, same rig, diag on) peaked at
2.3 s.

## 2. Reproduction (host, deterministic sim)

`raptorpath/tests/sim_path_stall.rs`. The soak's legs (20 Mbit/s, 21 ms, 0.5 % and 10 Mbit/s, 43 ms, 1 %, as in
`intake_law_closed_loop.rs`). The inner CUBIC download, the 1 Mbit/s flow and the 20 ms UDP probe
(`sim_support/inner.rs`). Both ends resolved as the tunnel (`SIM_TUNNEL`: λ and H of the hint's named point).
Leg 0 dark both ways from bulk ≈ 15.5 s for 20 s. `[INGAP]` reads the probe across bulk 15-35 s:

- `lost`: probes never echoed;
- `runs`: each run of at least 5 lost probes, as start:count;
- `hz1_max_us` and `hz1_over3`: the soak's own statistic. The probe is read at 1 Hz once per phase of its 20 ms
  grid (50 phases). These are the longest echo gap and the number of phases above the soak's 3 s limit.

| arm | seeds | lost / 1 000 | 1 Hz gap max | phases > 3 s |
|---|---|---|---|---|
| main, Realtime, `RWM_DIAG=1` (the soak's setting) | 1-6 | 146-174 | 8.0-9.0 s | 21-35 of 50 |
| main, Realtime, `RWM_DIAG=0` (a plain run) | 1-6 | 42-47 | 2.0-3.04 s | 0, 0, 0, 0, 1, 0 |
| main, Realtime, `RWM_DIAG=1`, λ = ∞ | 1-3 | 0 | 1.23-1.37 s | 0 |
| main, Auto, `RWM_DIAG=1` | 1-3 | 0 | 1.71-1.93 s | 0 |
| **fix D1**, Realtime, `RWM_DIAG=1` | 1-6 | 42-47 (identical to the diag-off row, seed by seed) | 2.0-3.04 s | 0, 0, 0, 0, 1, 0 |
| **fix D1**, Auto, `RWM_DIAG=1` | 1-3 | 0 | 1.74-2.12 s | 0 |

Realtime seed 1, main with diag: runs at 15.40, 15.76, 16.02, 16.26, 16.52, 17.04, 17.54, … 22.58 s, a 0.25-0.5 s
period. With diag off or with the fix: runs at 15.40, 16.62, 18.62, 20.62 and 20.78 s, a 2 s period (the report
tick). Leg 0's client-to-server data datagrams in the link trace (`STALL_TRACE=1`, per 100 ms) come in bursts at
exactly the run starts (16.0: 16, 16.5: 8, 17.0: 3, …) and stop at about 22.9 s. That is the death.

The first run (15.40 s, 8-9 probes) is in every arm. It is the onset: the packets already on the leg when it went
dark, plus τ_0 + (E_1 − E_0) before the term binds.

## 3. D1: the diagnosis-gated sweep (bug fix, no law term)

The sentence the code now keeps: "the in-flight expiry sweep runs on the report tick, T_rep = 2 s, in every run;
a diagnosis gate only reads". No formula changes. The stalled-leg term, its τ_i and the sweep horizon
max(4·srtt, 250 ms) are untouched. The change deletes one call: `p.expire_in_flight()` on the active legs
inside `net/diag.rs`'s per-path block. That block now only reads `in_flight`.

- **What it changes.** Only runs with `RWM_DIAG=1`, and in them only a sweep that found an active leg with a
  charge older than the sweep horizon. Before the outage that released nothing: the dark-leg cell's leg-0
  `swp=…/m<mass>` is 0 on both senders until the cut. A plain run is unchanged (the code ran only under the
  gate).
- **The release binary changes** (the diag block is compiled in); `binid: expected-change` in the commit.
- **Test that fails on main:** `sim_path_stall::diag_does_not_move_the_outage_cell`. The Realtime outage cell
  is run with `RWM_DIAG=1` and `=0`, and the link traces must be byte-identical. On main the first difference is
  at trace line 39 360 (probe lost 162 with diag, 43 without). On the fix they are identical.
- **Tests that leaned on the diag sweep.** `sim_truth`'s IFD-ID cells at N = 1 used a 700 ms ack stall. Only
  the 0.25 s diag sweep reliably caught it, and with the report-tick sweep their swept mass read 0 (the
  identity held, but its sweep term went unwitnessed). The stall is now `REPORT_INTERVAL` + the sweep's 250 ms
  floor, so a report tick sweeps inside it at any phase. That stall fills the window, and `np_act < np` also
  reads a cwnd-full tick. So the test's reset exclusion now needs the path out of `np_act` for the 6 s death
  horizon before a reset can have happened. All 81 ticks are evaluated, 0 violations, and the swept mass is
  392-434.
- **Identity elsewhere.** `sim_preset_identity` (15 cells, every hint, N = 1, 2, diag on and off) and 45 s rows
  of the §2 cell with no outage (Realtime and Auto, seeds 1-2, plus a Gilbert-Elliott leg): trace hashes equal on
  main and the fix. The rest of CI's sim list passes.
- **Paper:** §5.7's probe paragraph is corrected. The probe period is T_rep in every run. The cost is not "about
  τ_i of the leg's share": the dark leg takes nearly every first send for τ_i + (E_j − E_i).

## 4. The VM guard D1 needs (registered here, not run)

Bug-fix bar (CLAUDE.md): the failing test (§3), the gauge firing on the VM rows, no regression against main. The
fix acts only where a diag tick swept a leg with old charges, which on these rows means a dark leg. So the
stages are the outage cell (the clause) and the off-Bulk core as an identity check.

- **Arms.** B = github main `56d1d1d5` (= RC `df7ca01e` in code). C = `fix-path-stall`. Both run with
  `RWM_DIAG=1`, as every VM row and the soak do.
- **Stage O (the clause), off-Bulk.** The soak's cell: p0 20 Mbit/s, 20 ms, 0.5 %; p1 10 Mbit/s, 40 ms, 1 %;
  held 18 Mbit/s TCP, 1 Hz ping, 600 pps content row. Path 0 is cut both ways for 30 s, 12 outages per arm per
  hint (Realtime and Auto, onset jitter U[0, 1) s so the ping phase varies). Rows carry their full length; do not
  shorten.
  - **Witness (gauge), C:** leg 0's `[DIAG]` `swp=<floor>/<calls>/m<mass>` over the outage until the death. Calls
    advance at the report tick only, at most one per T_rep per sender (sim: leg 0 swept 0.5/s). B: about 4/s
    (sim main: 31 calls in 7.8 s on one sender, mass 12 → 156 released slots). A C row whose calls advance
    faster than 1/T_rep reads the fix as not executing.
  - **Clause (C against B, one-sided):** per hint, lost pings and lost content-row packets inside the
    path-0 outage windows, C ≤ B. Predicted at Realtime: C about a quarter of B (sim 42-47 against 146-174
    probes of 1 000). Predicted at Auto: 0 on both arms. `[GIVEUP]` counts are reported.
  - **Reported, not a clause:** the 1 Hz ping gap per outage against the soak's 3 s limit. The sim predicts C at
    2.0-3.04 s at Realtime and B up to 8-9 s. An absolute "≤ 3 s on every outage" would be finer than main's own
    spread: the older soaks had 3.1 s and 3.8 s before λ existed, and v0.2.0 Auto reached 2.9 s. D1 explains none
    of those. Time to the death verdict is predicted unchanged.
  - **Link to the soak (owed):** the soak-to-sim link is a sim reading only. The soak's diag logs were not
    copied, and in the soak four pings survived before three were lost. The confirming read is the 0.3.0 soak
    client's `[DIAG]` leg-0 `swp=` calls and mass and its `[GIVEUP]` lines across +0 to +9 s of the +1200 s
    outage: calls about every 0.25-0.5 s with mass rising, and give-ups in the runs.
- **No regression: the off-Bulk core (form `guard-offbulk.md`, identity variant), stages A (c2, c8), R, P, M at
  their registered n, two-sided.** Predicted SAME, but not guaranteed IDENTICAL. On the host, main and C give
  byte-identical traces on `sim_preset_identity` (15 cells), and on 45 s rows of the §2 cell without an outage
  (Realtime and Auto, seeds 1-2) and with a Gilbert-Elliott leg 0 (2 %, mean run 8). They differ wherever an
  active leg holds a charge older than max(4·srtt, 250 ms) at a diag tick. `sim_truth`'s 0.7 s ack-stall cell
  is one such case: swept mass [134, 155] on main against [189, 79] on C at N = 2. So the core can move on rows
  with ack stalls. Every earlier VM row ran at the 0.25 s sweep cadence, and C's rows are the first at the
  plain-run cadence.
- One change per VM session: D1 alone. D2 is not stacked on it.

## 5. D2: the probe's cost (a law change: design only, not built)

**Where the shape is wrong.** The term's sentence is "a symbol placed on leg i completes no sooner than the leg
confirms what it already holds". The code reads a_i off the budget log (`in_flight_log`). The expiry sweep, a
budget backstop for charges whose evidence never came, pops a charge the leg never confirmed. Then a_i reads a
younger charge, or none, though the leg has confirmed nothing. The paper uses that reset as the probe that sees
the leg's return. So the probe's packets are user packets, and they are lost with the leg.

**Sentence (unchanged) and the one form that keeps it with no user packet as the probe:**

"A symbol placed on leg i completes no sooner than the leg confirms what it already holds; what it holds is every
datagram sent on it since its last confirmation, the report tick's liveness ping included, and only a
confirmation (never an expiry) removes one."

```text
   E_i  ⊇  (a_i − τ_i)⁺                                   (unchanged term, unchanged τ_i)
   a_i  =  t − u_i ,  0 when nothing is held
   u_i  =  send time of the oldest datagram sent on leg i after c_i: a data charge, or an unanswered Ping
   c_i  =  the newest confirmation on leg i: the charge time of the newest charge the ack arm released
           (the WindowAck's per-path count passed it), or the send stamp t_p a Pong on leg i echoes
```

| symbol | provenance |
|---|---|
| a_i, u_i | measured: the charge log as today, plus the report tick's Ping (already sent on every live leg every T_rep, `report.rs`) as a held item. The expiry sweep keeps releasing in_flight (budget) and no longer moves u_i |
| c_i | measured: the ack arm's release (today's pop) and the Pong's echo stamp. The Pong is sent today (`control_msg.rs`) and dropped unread at the control fast path |
| τ_i | unchanged (§5.7: the tail-sweep clock per leg; its 2 and 25 ms stay inherited debt) |
| T_rep | unchanged, existing (REPORT_INTERVAL). It now sets the return latency, as today it sets the probe period |

**Shape.** Seconds, per leg, order 1 in N. No δ, λ, H, hint or path-count input. Continuous and non-decreasing
in a_i. On a leg whose releases keep pace and whose Pong returns within τ_i it prices as today: a release moves
c_i, so u_i is the oldest outstanding charge, and a held Ping younger than τ_i adds nothing. At idle nothing is held, so a_i = 0 and the leg cannot be locked out. On a dark leg a_i
grows from the cut until the leg confirms something: its placement mass falls smoothly as exp(−a_i/(T·ref)),
with no sweep reset and no threshold. The return is seen by the first Pong after the leg heals, within T_rep +
RTT_i, with no user packet spent on the probe. The term still reads no death: the death horizon is untouched.

**Prediction (sim cell of §2, then VM).** Realtime loses only the onset run: about 8-9 of 1 000 probes against
42-47 after D1. The 1 Hz gap is at most about the λ = ∞ arm's 1.2-1.4 s. After a short outage (leg back before
the death), the leg carries again within T_rep + RTT_0 of the heal, where today it carries within one sweep
period. That is at most T_rep later and is the price.

**Why it is not built here.** It changes what a_i reads, and the paper's §5.7 probe paragraph, so it is a law
change with its own formula-first review and its own VM proof (one change per session). It also reads a Pong
the sender ignores today. Open for the owner: whether D2 is wanted before 0.3.0 or after it. If D1's re-soak
passes clause 2, D2 is not needed for the release.
