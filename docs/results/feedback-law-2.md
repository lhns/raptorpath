# feedback-law-2: the feedback lane as state, drained by the lane's own window (2026-12-22)

Host/Docker only, no VM, nothing merged. Base: github main 245bb987. Read with `docs/results/feedback-law.md` (the
measurements and the rejected R_i/8 form). Sections 1-5 were written and registered BEFORE any run; section 6 holds
the screen.

## 1. Check 1: the hook ("this leg's queue is empty", per leg, no threshold)

**Per leg = per connection: yes.**
- `QuicTransport::spawn_path` (transport/quic.rs ~217) builds one endpoint, one owner and one quinn connection per
  path id.
- Every datagram for leg i goes through that owner's `send_one` -> `conn.send_datagram` (io_owner.rs ~3550).
- So quinn's datagram queue is per leg.

**The reading exists and has no threshold.** The sender's hand-off gate (paper §6.8, net/hoff_gate.rs) already reads,
per path view:

```text
   Q_i = staged_i − tx_i − dropped_i − quinn_discards_i
```

- `HoffGauge::read_decision(view).backlog()`.
- `staged` is counted at `TxBatch::stage` on every lane, control included, so it covers this turn's unflushed batch
  and the owner channel.
- `tx` is quinn's `frame_tx.datagram`, published by the owner.
- `dropped` and `quinn_discards` are the owner's counts.
- These are the counters that close the gate's balance (`handed = tx + discards`).
- `Q_i = 0` means that nothing staged on leg i is still waiting: not in the engine, the owner channel or quinn's queue.
  It is an equality on integers, not a threshold.
- `drop_log::quinn_queue_empty` (space + META ≥ cap; quinn-proto 0.11.19 reads cap − 32 when empty) is the same fact
  read off quinn alone. Q_i also covers the engine-side stages, so it is the reading to use.

**Freshness.** `tx` is published at the owner's full snapshot:
- every `VIEW_REFRESH` = 1 ms while the owner is dirty;
- plus the republish rule (`hoff_gate::owner_republishes`: armed while handed − dropped > tx at publish, and it
  counts ctrl datagrams).

So a drained queue is visible at most one `VIEW_REFRESH` after it drains. That latency is a term of the law (L_i,
below), not a hidden one.

**Empty is a level, not an event.** The receiver must look again after the drain when a report is held and no
arrival comes (the transfer tail, a short burst).
- The seam re-checks at every receiver event: each data arrival, and each timer arm.
- It also arms the receiver's reserved, never-armed `deficit_deadline` arm (receiver.rs ~456) at now + `VIEW_REFRESH`
  while a slot is held on a non-empty leg. That is the period of the reading it waits on, a cited period
  (`TIMER_FLOOR_S`/`poll_1ms`, the same one the sender gate floors its timer terms at), not a new constant.
- Reusing that arm keeps the `select!` arm count, and so tokio's seeded poll order. With the seam off the arm stays
  `None`.

**Domain limit (stated, not built).** Q_i counts every datagram on the connection.
- In the measured regime (one-way transfer), the receiver's connection carries only control datagrams. There
  Q_i = 0 is exactly "no report of this leg is still queued".
- In a bidirectional tunnel, reverse data shares quinn's FIFO. Under reverse load Q_i may seldom read 0, and reports
  would starve.
- The predicate that generalizes is "the last report handed on leg i has been transmitted": quinn's FIFO index of
  that report ≤ tx_i + discards_i. It needs the owner to publish the `handed` count at its last control hand-off (one
  atomic). It is required before this ships beyond one-way, and it is not built here.

## 2. Check 2: the worst report gap from the formula (registered before any run)

**Rate.** One report per leg is held. It is handed when Q_i = 0 and the state has changed, and quinn sends it when
the window admits it:

```text
   f_i  =  min( c ,  1/L_i ,  W_i / (s̄_i · R_i) )
```

| symbol | meaning |
|---|---|
| c | state-change rate (data arrivals on any leg, plus the timer re-advertisements) |
| L_i | the hand-off loop: stage, flush at the receiver's wait, owner, quinn, the tx publish (≤ `VIEW_REFRESH`), the receiver's next look (≤ 1 ms sim step or the `VIEW_REFRESH` poll). In the sim, L ≤ 2 ms. |
| W_i, R_i | the lane controller's window and the lane's smoothed RTT |
| s̄_i | mean report size on the wire, ≤ s_max = 1 200 B |

**Judge's wait.** A hole ripens at thr. Reports form a pipeline (each one arriving after ripening still names an
unfilled hole), so the next flight leaves at most one inter-report interval of the fastest reporting leg j after
ripening, plus the sim step:

```text
   Δ(f) = gap(f) − thr(f)  ≤  G_j + 1 ms ,      G_j = max( L_j , s_max · R_j / W_j )
```

The fastest leg is leg 0 here, with R_0 ≤ 35 ms in the I logs at the resends (feedback-law §5 table).

**The lane's smallest window.**
- bbr_rs `min_cwnd` = 4 · MTU, at least 4 · 1 350 = 5 400 B (ADR-0055 floor; `calculate_min_window`).
- ProbeRtt uses 0.75 · BDP target, floored at `min_cwnd`. Recovery is floored at `min_cwnd`.
- In a 1 s test run none of these is reachable: ProbeRtt needs the 10 s min-RTT expiry, recovery needs reverse loss
  (none in the sim), and Startup never lowers cwnd.
- So the expected window is W_init (held near it while app-limited), and `min_cwnd` is the formula's worst case.

**Registered per k cell (Δ ≤, ms; thr from the I logs for the IW10 absolutes; bound = thr + SLACK 10 ms):**

| arm | window | G_0 = max(L, 1.2 kB·R_0/W) | Δ ≤ (expected) | Δ ≤ (worst, `min_cwnd` 5.4 kB) |
|---|---|---|---|---|
| main | W_init 240 kB | max(2, 0.18) = 2 | 3.0 | 8.8 |
| IW10 | W_init 12 kB | max(2, 3.5) = 3.5 | 4.5 | 8.8 |

| cell | thr (I) | IW10 expected gap ≤ | IW10 worst gap ≤ | bound |
|---|---|---|---|---|
| k = 2000 | 26.8 | 31.3 | 35.6 | 36.8 |
| k = 2500 | 34.5 | 39.0 | 43.3 | 44.5 |
| k = 3000 | 28.0 (R_0 ≤ 19) | 31.0 | 33.2 | 38.0 |

- **Every cell passes on both arms**, and even the worst case fits SLACK = 10 ms.
- **The worst case is a knife edge:** 1.2 ms of margin at k = 2000 and k = 2500 if the lane ever sat at `min_cwnd`
  with R_0 = 35 ms. A miss there is a finding about the test's bound. The bound assumes a 2 ms cadence on an unqueued
  lane, and the law's own term is s_max·R_j/W_j + L_j + 1 ms. It is not a reason for a knob.
- **The prediction requires arrivals on some leg until ripening.** If the sender emits nothing between the flight and
  ripening (the k = 3000 cell's 700-760 ms silence in I), no state changes. The next report is then the hole-refresh
  timer's (25-100 ms), and the cell misses. That is a finding about where the trailing report is, not a SLACK change.
- **thr itself will move,** because the echo sample stream changes (check 3). So Δ, not the absolute gap, is what is
  registered.
- **Scored arms.** Against main, this test passes today, so the vs-main score is gauges plus no regression. The IW10
  rows are a diagnostic arm on the same binary: a scratch env sets the initial window to 10 packets on both ends,
  equivalent to cc-iw10-v4's 5769d7b4. They are registered here for the later IW10-on-top stack and are not scored
  against main.

## 3. Check 3: echo RTT and the wire format

**Today.** The per-datagram ack echoes the arriving batch's `send_timestamp_us` in the same receiver turn. The hold
is the staging/flush latency only.

**The form's echo rule.**
- A report is assembled at its hand-off.
- If that hand-off happens while the receiver processes an arrival on the report's own leg, it echoes that arrival's
  `send_timestamp_us`. The hold is the same as today's.
- Otherwise (a cross-leg arrival, a timer, the drain poll) it carries `echo_send_timestamp_us = 0`.

**Echo 0 is the existing "no RTT sample" sentinel.** Every reader already handles it:
- `on_window_ack` skips the RTT update, the `[ETA]` keying and the monitoring RTT on 0 (control_msg.rs ~446, ~518);
- `NOW_US_MIN_BASE` keeps real stamps non-zero (net/mod.rs ~403);
- the only other reader is the `[FCAUSE]` label (`GapRefresh` vs `GapData`), and `sender_phases.rs ~359` treats both
  alike.

The counters ride every report: leg i's own `PathBatchTracker` totals. They are cumulative sums, so a coarser cadence
loses nothing.

**No WindowAck field changes, and no field changes meaning.**
- An echoed value is always a genuine send stamp of a datagram that arrived on that leg in that turn.
- The rejected alternative, shifting the echo by the hold, would break `[ETA]`'s key and is a wire-semantics change.
  It is not done.

**Cost.** Fewer RTT samples: at most f_i per leg, and only the share whose hand-off coincides with an own-leg
arrival.
- Gauge: echo-bearing reports per leg.
- If a window-bound lane yields zero echo samples, that is a finding: the sender's per-path SRTT would freeze.

## 4. Check 4: overhead (registered before any run)

Reverse bytes over forward bytes on leg i:

```text
   ρ_rev,i  =  f_i · s̄_i  /  (a_i · s_d)        s_d ≈ 1.3 kB data datagram, a_i = leg i's data arrivals/s
```

**Sim (L ≈ 2 ms, a_i ≈ 3 800/s at 40 Mbit):**
- f_i ≤ 500/s with s̄ 0.5-1.0 kB, so ρ_rev 5-10 % per leg.
- Main today (feedback-law §1, I): leg 0 about 7 % (209 kB of 72 B acks), leg 1 about 25 % (738 kB of SACK-bearing
  acks).
- Prediction: leg 1 falls, and **leg 0 rises** (every report is now full; today leg 0 sends 72 B acks).

**Hosts (L of tens of µs).**
- The 1/L term no longer binds. Where the window does not bind either (main's 240 kB lane), f_i → c = the all-leg
  arrival rate, and ρ_rev → N · s̄/s_d, about 75-150 % at N = 2.
- Where the window binds, the lane runs window-limited, and BBR then probes its window up. **The only bound on reverse
  bytes is the reverse path's capacity.**
- So **the form needs a separate need-side ceiling on reverse bytes.** That is an owner question (section 5, Open). It
  is not added here. The sim under-reads this because its 1 ms step caps the drain.

**The sender's depth-16 gap channels** (`sack_tx`, `nack_tx`, `try_send`): the 2 ms limiter was part of their
protection.
- Prediction: SACK-bearing reports at the sender ≤ 2/L ≈ 1 000/s in total, against up to 4 000/s on leg 1 today.
- Gauge: `try_send` Full counts on both channels, the form against main. The form must not exceed main.

## 5. The law (paper form) and the stop rule

**Sentence.** A loss report is state, not a stream.
- Each live leg holds at most one report, the newest.
- The leg hands it to the transport only when nothing it handed earlier is still queued on that leg.
- The report is assembled at hand-off from the receiver's current state: cumulative point, full SACK list,
  `received_above`, that leg's counters, and an echo only when the hand-off coincides with an arrival on that leg.

```text
   leg i hands a report at event t   ⇔   changed_i(t) ∧ Q_i(t) = 0
   Q_i = staged_i − tx_i − dropped_i − quinn_discards_i
   ⇒  f_i = min( c , 1/L_i , W_i / (s̄_i · R_i) ) ;   report bytes in flight on leg i ≤ W_i
```

| symbol | provenance |
|---|---|
| changed_i | state: set on every data arrival (any leg) and by the timer re-advertisements (hole refresh, hold-expiry unwedge, retry wake); cleared at hand-off |
| Q_i | measured: the sender gate's B_i counters (paper §6.8), integer, no threshold |
| c | measured (the trigger, not a parameter) |
| L_i | measured: the hand-off loop; its floor is the owner's publish period `VIEW_REFRESH` (cited, `poll_1ms`) |
| W_i, R_i | measured: the lane's own controller (bbr_rs) and quinn's smoothed RTT on leg i |
| s̄_i | measured, ≤ s_max = 1 200 B (derived: `SACK_DATAGRAM_BUDGET`, RFC 9000 §14) |

No constant is chosen, and none is borrowed.

**The inequality.** At most one report is queued per leg. Everything beyond it in flight was admitted by quinn's
window, so in-flight ≤ W_i at any W_init (10 or 200 packets), any R_i and any arrival rate. There is no stale
backlog: a report is never older than one queue drain at hand-off.

**Shape check.**
- Units: f_i in 1/s, and every term is 1/s.
- Monotonicity: f_i is non-increasing in R_i and in s̄_i, and non-decreasing in W_i. The lane no longer grows with the
  forward queue it rides behind.
- **N = 1:** f = min(c, 1/L, W/(s̄R)).
  - A stalled hole with steady arrivals is re-reported once per drain.
  - Burst of k datagrams on an idle leg: the first arrival finds Q = 0 and is reported at once. The rest are covered
    by the report handed when that one leaves the queue, at most L later or one window admission. The drain poll
    covers it with no further arrival, so no tail sweep is needed for delivered seqs.
- **N = 2:** each leg has its own slot over the shared received set. No arrival-leg rule and no shared timer, so the
  fast leg cannot go silent because the slow leg won a limiter (feedback-law §1). The cost is a duplicated report
  stream, each inside its own window.
- δ, ρ, hint: none is read. There is no branch on them, and no path-count branch: N enters only as "each live leg has
  a slot".

**What it removes.**
- `GAP_ACK_MIN_INTERVAL` (C08).
- The merge-only/advertise split (`window_ack_emission`).
- The per-datagram ack and the arrival-leg rule.
- The direct timer broadcasts that bypassed any bound: they now mark the slots changed.

**Clamp and bind gauge.**
- Per leg, `held_i / changes_i` is the share of change events that found the slot already held (Q_i > 0 or a report
  pending), reported with which term bound: window (lane in-flight ≈ W, from `ccend`) or loop (else).
- It will bind on almost every loaded event, because c ≫ f. The law's content is that the bound value moves with W_i,
  R_i and L_i, all measured. So the pair to read is (bind, f_i against min(1/L, W/(s̄R))), not the bind alone.

**Domain.**
- One-way transfers (section 1).
- The bidirectional predicate is named and not built.
- `RepairRequest`s do not exist on main: `request_arm = false` (net/mod.rs:1533), and `on_repair_request` counts and
  drops. **The brief's "ρ < 1 row with repair requests on" cannot be run.** The ρ < 1 row runs without them.
- Reverse bytes need a ceiling on hosts (section 4): open, for the owner.

### Paper draft (§7.1, replacing "at most once per `GAP_ACK_MIN_INTERVAL` = 2 ms")

> **The feedback lane.** A loss report is state: only the newest matters. Each live leg holds at most one report and
> hands it to its QUIC connection only when nothing it handed earlier is still queued there
> (Q_i = staged − tx − dropped − discards = 0, the sender gate's own counters, §6.8). The report is assembled at
> hand-off from the receiver's current state. Its echo is the send stamp of an arrival on that leg in the same turn,
> or 0 (no RTT sample).
>
> ```text
>    leg i hands a report  ⇔  the state changed ∧ Q_i = 0 ;    f_i = min(c, 1/L_i, W_i/(s̄_i R_i))
> ```
>
> The lane's rate is set by its own drain: the hand-off loop L_i or the lane's congestion window W_i over its round
> trip R_i. Its bytes in flight never exceed W_i, at any initial window. A per-datagram ack stream does not fit: on
> the rec-resend sim row it needed about 150 kB on the slow leg, and the excess waited up to 110 ms in quinn's queue,
> where the snapshot order rejected it as stale. Every leg reports what any leg delivered. The fastest leg bounds the
> judge's added wait at max(L_j, s_max·R_j/W_j). The law reads no dial and no hint. Its gauges are the per-leg bind
> fraction, the binding term and the echo-bearing share.

§11.2: retire the `GAP_ACK_MIN_INTERVAL` row. §11.3: new open rows: the reverse-bytes ceiling, and the
bidirectional queue predicate.

### Stop rule for the sim screen (registered before any run)

**Seam.** A never-merge branch `seam-fbl2-state` off github main 245bb987.
- The form sits behind a test-seams env (`RWM_TEST_FBL2=1`); off, the code path is main's. The law would ship always
  on, with no switch.
- The scratch instrumentation from feedback-law (`scratch-iw.diff`, `[FBL]` events, sim TX `q_us`) is applied.
- The IW10 diagnostic arm is a scratch env `SCRATCH_IW=10` (both ends).
- Arms on one binary: **M** (main), **F** (the form), and diagnostic **I** (IW10) and **FI** (form + IW10).

**Rows, in order. The scored arm is F vs M.**

1. **Red/regression test.** sim_resend_rules, test unchanged (seed 42, SLACK 10 ms, all 6 cells), M and F.
   - Pass: F holds every per-flight bound and pt > 0.
   - Registered: Δ ≤ 3.0 ms on every lost flight (G_0 read from the same run), and ≤ 8.8 ms whatever the window.
   - I and FI are diagnostic: the IW10 table above.
2. **Fresh seeds.** k = 2000, drops 3, seeds 101-106 (`RS_SEED` added to the test on the seam only), arms M, F, I
   and FI.
   - Pass: F has no failing seed where M passes.
   - Diagnostic: FI holds on every seed where I fails.
3. **Execution witnesses** (rows 1-2; fail any of them = stop and diagnose, do not tune):
   - (a) every leg hands reports in every 50 ms bin while data arrives on any leg;
   - (b) the receiver's lane in-flight ≤ its window at every `ccend` (by construction; a violation is a bug);
   - (c) reports per leg > 0 with echo, on both legs;
   - (d) bind fraction and the binding term are reported per leg;
   - (e) reverse/forward bytes per leg within the registered 5-10 % (sim), leg 0 up and leg 1 down vs M;
   - (f) sender `sack_tx`/`nack_tx` Full counts, F ≤ M.
4. **Off-Bulk rows, F vs M, fresh seeds 201-206.**
   - Score: U = ln(goodput) − δ·ln(delay) at the preset's δ.
   - Broken rail: goodput < 0.95× or delay > 1.25× (median over seeds). A broken rail is a TRADE for the owner,
     reported with its gauge, never tuned.

   | row | prediction |
   |---|---|
   | two legs 5/25 ms, 40 Mbit, 1 % loss, Auto, ρ = 1, unpaced 6 MB | completion time SAME (≤ 1.05×) |
   | the same, Realtime, ρ < 1, paced 20 Mbit (no requests: they do not exist) | in-order delay p50 ≤ M + 2 ms, goodput SAME |
   | N = 1, 2 ms and 50 ms one-way, Auto, 1 % loss, unpaced | completion time SAME |
   | short burst, N = 1, 24 kB (20 datagrams), ρ = 1, 10 ms one-way | completes; completion ≤ M + L; sender resends 0 (no loss) |
   | Bulk control, two legs, 1 % loss (control only, not the guard) | completion time SAME |

5. **Identity and other gates with F on.** sim_preset_identity (one hint string), sim_s06_nack (Realtime, paced) and
   sim_truth `lossy_paced_count_covers_the_link_off_bulk` must pass. The visualizer gates, the golden fingerprints and
   `test_continuum_one_law_across_the_dial` are untouched: no model change.

**Stop rule.**
1. F fails a bound in row 1 or 2 where M passes. Stop: the law does not hold as derived.
2. An execution witness fails. Stop: the mechanism is not what executes.
3. A Δ above its registered value, with every bound held, is reported as a miss of the prediction. A bound miss in
   the I/FI diagnostic arm at the `min_cwnd` knife edge is a finding about the test's SLACK.
4. An off-Bulk rail breaks. That is a TRADE for the owner, not a tuning step.
5. Everything holds. The screen then recommends the next step: this law alone against main on the VM (one change,
   off-Bulk stages with these witnesses), after the owner answers the reverse-bytes ceiling question. IW10 goes on
   top later.

## 6. Screen status (handed back while the screen was still running)

- **Seam.** Branch `seam-fbl2-state`, 68247d6d plus a port-base commit, off github main 245bb987. Local only, not
  pushed. Worktree `evidence\wt-fbl2`.
- **Run.** It builds clean. The screen runs in container `dc-fbl2` (volume `dctarget-fbl2`), with script
  `evidence\fbl2\run.sh`, writing to `evidence\dk5\out-fbl2\`:
  - `summary.txt` gets one rc per row, then ALLDONE;
  - `rs-<arm>-k<k>-d<d>.txt`, with logs and traces under `rs-<arm>/`;
  - `rss-<arm>-s<seed>.txt`;
  - `row-<name>-<arm>.txt`, with logs and traces under `rows/`;
  - `id-*.txt`.
- **Not scored yet.** No result is claimed.
- **Scoring tools:**
  - `python evidence\fbl2\an.py <cell.log> <cell.trace> <cell.txt>`: per-flight Δ against the registered value, leg-0 hand
    interval, W0/R0, and witnesses (a), (b), (c), (d), (e), (f).
  - `python evidence\fbl2\rows.py evidence\dk5\out-fbl2`: F against M medians, ΔU and the rails.
- **Cleanup after scoring:** `docker rm -f dc-fbl2; docker volume rm dctarget-fbl2`, then
  `git worktree remove evidence\wt-fbl2` and delete the branch `seam-fbl2-state`.

## 7. Scored (2026-12-22, host only; sections 1-6 unchanged)

**Verdict: STOP (stop rule 1).**
- Row 1 registers "F holds every per-flight bound **and pt > 0**". The test sums pt over its six cells.
  - M sums to pt = 5, so it passes.
  - F sums to pt = 0, so it fails, although every per-flight bound holds.
- The packet threshold never judges a resend lost under F, in any of 12 runs (6 cells at seed 42, 6 fresh seeds).
  - M fires in 8 of those 12 runs.
  - `rsf=` reads 0 in every F run. M k3000 d3 reads `rsf=2`.
- So the resend half of the packet-threshold channel does not execute under the form. Diagnose it; do not tune.
- Gap in the rule: clause 1 says "fails a bound", and witnesses (a)-(f) do not list pt. Read as row 1's registered
  pass condition, pt > 0 stops the screen. The rule is not changed here.

**Sources.**
- Outputs: `evidence\dk5\out-fbl2\` (kept).
- Readouts: `evidence\fbl2\score-rs.txt`, `score-rss.txt` and `score-rows.txt`, from `an.py` and `rows.py`.
- `evidence\fbl2\dthr.py` computes Δ = gap − thr with the test's own thr window, because `an.py` prints
  gap − max(thr, first_report).

### Cell classification (every rc=101 read from its .txt)

| run | M | F | I | FI |
|---|---|---|---|---|
| seed 42, k2000 d2/d3 | witness only (pt 0) | witness only | witness only (d2); bound miss f2 60.0 > 36.8 ms (d3) | witness only |
| seed 42, k2500 d2/d3 | pass (pt 1) | witness only | bound miss f1 77.0 > 44.5 ms | bound miss f0 (path 1 original) 74.0 > 73.1 ms |
| seed 42, k3000 d2/d3 | pass (pt 1/2) | witness only | bound miss f1 53.0 > 38.0 ms | witness only |
| fresh seeds 101-106 | 101/104 witness only; **105 bound miss f0 55.0 > 45.8 ms**; 102/103/106 pass | all 6 witness only | 101 pass; 102-106 witness only | 101-105 witness only; 106 pass |
| summed pt (seed 42 / fresh) | 5 / 6 | **0 / 0** | 2 / 1 | 0 / 1 |

### Row 1 and row 2: Δ = gap − thr against the registration

**F, seed 42, lost flights.**
- Δ: 0.5, 0.6, 4.6 (k2000 f2); 3.6 (k2500 f1), 0.6; 0.1, 0.6, 0.6 ms.
  - Two flights miss the registered Δ ≤ 3.0 ms (clause 3, a prediction miss).
  - All are within the worst case of 8.8 ms.
- The leg-0 hand interval around every flight was 1.0 ms, and W0 ≥ 300 kB.
  - So the lane's cadence does not explain 4.6 or 3.6 ms; the formula's G_0 is 2 ms.
  - Open: what holds the next flight 3-4 ms after ripening.

**F, fresh seeds.**
- Flights that ripen on thr: Δ ≤ 0.8 ms.
- The originals in s103, s104 and s105 are report-bound (gap = first report).
  - Their Δthr is 8.2, 15.9 and 9.3 ms, so s104 and s105 exceed 8.8 ms against thr.
  - The bound held: k was named only at gap, after ripening, which is outside §2's pipeline premise ("a report after
    ripening still names the hole").
  - M has the same report-bound originals, with Δthr 19.2-27.1 ms.
- Row 2 pass ("no failing seed where M passes") holds on bounds: F 6/6, M 5/6.

**M.** Every ripening-bound flight has Δ ≤ 1.2 ms. The registered Δ ≤ 3.0 ms holds outside the report-bound
originals (19.5-27.1 ms) and the s105 miss.

**IW10 diagnostic arm.** Δ, not the absolute gap, was registered.
- FI path-0 flights: Δ 0.2 (k2000) and 4.2 (k2500, k3000), within the 4.5 ms expected.
  - Their thr moved to 35.8 ms, against 26.8-34.5 in I, as §2 said it would. So the absolute gaps (36-40 ms) exceed
    the table's absolute values.
- **FI k2500 f0 is a bound miss with Δ = 10.9 ms** (the original on path 1, 74.0 vs 73.1 ms).
  - W0 was 34 kB, nowhere near `min_cwnd`, so this is **not** the knife-edge clause. It is a registered-prediction
    miss (> 8.8 ms) in the diagnostic arm.
- "FI holds where I fails":
  - At seed 42 it holds at every flight where I misses.
  - On fresh seeds, I has no bound miss, so the condition is vacuous.

### Execution witnesses (F)

- **(a) holds.**
  - The only "data bins without a hand" are bins 0-1, which hold only the 1 350 B padded handshake datagrams (first
    data and first hand at 148 ms).
  - FI k3000 d3 and FI s106 bin 21 is after completion: the last hands carry ne = 5078 = `S_sent`, and the sim ends
    at 1.066-1.075 s.
- **(b) holds.**
  - F: in-flight never reached the window (min margin 236 kB).
  - FI: margin ≥ 0.9 kB.
  - Side finding on main+IW10 (I s102): leg-0 window minimum 9 786 B, and in-flight 17 kB above the window at a
    `ccend`.
- **(c) holds on F.**
  - Leg 0 echoes 10-11 % of its hands, leg 1 88-90 %.
  - FI s101, s102 and s105 have **2 echo-bearing reports on leg 1 in the whole run**. That is the §3 freeze risk,
    seen in the diagnostic arm.
- **(d) was not emitted.** There is no `[FBL2] ev=sum` in any log, and `fbl2=` is empty in every `[ROW]` line.
  - The exit flush that prints it does not run when the runtime drops the task.
  - Reconstruction, labelled as such: hands come at the 1 ms loop period (hand interval 1.0 ms), and the lane is never
    near W. So the binding term on F is the loop, not the window.
  - The bind fraction is not available.
- **(e) holds.**
  - Reverse control bytes / forward bytes on F, leg 0 / leg 1: 7.3-7.5 % / 8.0-8.3 %.
  - The same on M: 6.6-7.3 % / 22.5-25.5 %.
  - So leg 0 is up and leg 1 is down, both within 5-10 %.
  - F hands 745 per leg against M's 2 400-2 760 control datagrams; the mean report is 363-371 B against 82-91 B
    and 283-320 B on M.
- **(f) holds.** `sack`/`nack` Full is 0 on M and F, in every cell and row.
  - The main+IW10 arm I shows nack Full = 16 in three cells.

### Off-Bulk rows: F vs M, seeds 201-206 (medians)

F executed in every F row (`[FBL2] on=1` and hands present; none in M).

| row | completion F/M | goodput | delay p50 | ΔU | registered | result |
|---|---|---|---|---|---|---|
| two-auto (Auto, ρ = 1) | 0.927× | 1.079× | 1.131× (62.0 vs 54.9 ms) | +0.014 | SAME ≤ 1.05× | holds (faster); rail ok |
| two-rt (Realtime, ρ < 1, paced) | n/a | **unscorable** | 33.9 vs 30.8 ms (+3.1) | −4.8 (δ = 50) | p50 ≤ M + 2 ms | **miss** on medians; rail ok (1.10×) |
| one2 (N = 1, 2 ms) | 1.018× | 0.982× | 1.072× | −0.053 | SAME | holds |
| one50 (N = 1, 50 ms) | 1.002× | 0.998× | 0.825× | +0.094 | SAME | holds |
| burst (24 kB) | 0.115 s = 0.115 s | = | n/a | n/a | completes, ≤ M + L, 0 resends | holds (retx 0 both) |
| bulk control | 0.957× | 1.045× | 0.898× | +0.045 | SAME | holds |

- **No rail breaks.** `rows.py` printed "rail ok" on NaN for two-rt and burst; both are scored by hand above.
- **two-rt goodput cannot be scored.**
  - All 12 runs end `virtual_limit` at 30 s, and `good_mbit = 3.331` is the fixed bytes over the 30 s limit on both
    arms.
  - Its delay medians differ by +3.1 ms. Paired per seed, F − M is −6.1, +5.0, +6.6, −4.6, −6.1, +7.5 ms: three of
    each sign, paired median +0.2 ms.
  - So the miss is within seed noise, but it is reported as a miss.
- **Gauge (not a rail): sender retransmissions** rise sharply under F.
  - two-auto: median 240 vs 74.
  - bulk: 480 vs 63.5.
  - one50: 65 vs 52.5; one2 is flat.
  - Unexplained; a spurious-resend count is the next gauge to read.

### Row 5: identity and other gates with F on

- **sim_s06_nack: pass.** F was on through the inherited env.
- **sim_preset_identity: not run.** The test returns at once without `PRESET_SIM` (0.00 s), so the screen did not
  exercise it. **Unscored.**
- **sim_truth `lossy_paced_count_covers_the_link_off_bulk`: unscored, and not an F failure.**
  - The seam's scratch instrumentation appends ` q_us=…` after the fate on every sim `TX` line.
  - The test counts link drops with `ends_with(" drop_loss")`, so it reads 0 drops ("the link dropped only 0").
  - Evidence: a lossy M row trace has 50 lines with `drop_loss q_us=` and 0 that end with `drop_loss`. This seam
    binary would fail the same way on M.

### What the rule cannot score as run

- **The two-rt row's goodput rail**: no run completes on either arm.
- **Row 5's preset identity**: the gate did not run.
- **Row 5's sim_truth gate**: the parser is broken by the scratch instrumentation.
- **Witness (d)**: the gauge was never printed.

### Next

1. Diagnose why the packet threshold never fires on a resend under the form, in the seed-42 and fresh-seed F logs.
   - `rsf=0` everywhere. Every F resend on path 0 is judged by the time threshold with Δ ≈ 0.
   - A candidate to check, not a conclusion: which reports reach the sender's packet-threshold reader after a resend,
     given that leg-0 reports mostly carry echo 0 and are handed at the 1 ms drain look.
2. Fix the instrumentation gaps before any re-screen:
   - emit `ev=sum` from a drop guard;
   - run preset identity with `PRESET_SIM=1`;
   - make sim_truth's drop match tolerate `q_us=`, or move `q_us` before the fate.

**Branch.** `seam-fbl2-state` (1dd57b08) is pushed to github as never-merge. The local branch, worktree, container
`dc-fbl2` and volume `dctarget-fbl2` are removed.
