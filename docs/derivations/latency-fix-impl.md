# The latency fix: one registration and implementation brief (ADR-0092 + ADR-0093)

**What this is.** Release 0.1 waits until latency under saturating load is fixed (owner). The fix is two laws registered and merged as **one change**, because neither fixes latency alone:
- **The window cap alone** (ADR-0093) moves the queue from the wire into the TUN intake, which has no law. On the unlimited rows that made ping worse (intake 590–655 ms, ping p50 726–885 ms against main's 481–758).
- **The intake law alone** (ADR-0092) never fires at capacity, because the wire takes the queue. On the held rows H23/H24, ping p50 was 276–422 ms with the intake empty.

**Status: step 0 first, and step 0 is predicted to stop.** The cap's steady-state form is stable only where (5/4)·m̂ + W_min/L ≥ R̄₀. The stored c2 rows read a margin of 0.52–0.87, below 1 on every row group (§4.1). So the c2 screen (§4.1) runs on the existing diag seam before anything here is built. If it contracts, as predicted, the cap needs a derived loop-excess term first, and the per-regime trade goes to the owner.

This brief is for a Sonnet worker (implementation, §1–§3) and for the coordinator who runs the sessions (§4). The design is settled; do not reopen it. A miss is a miss: report it, do not tune.

**Read first.**
- CLAUDE.md: the no-mode-switch invariant, FORMULA-FIRST LAWS, and the process rules. This is a law change: no env switch, no off path, never stacked with another change.
- Paper `docs/fec-arq-model.md`:
  - §6.8, "The δ seat: the intake's sojourn law", the authority for the intake law;
  - §8.4, "The probe-margin cap", the authority for the window cap.
- `docs/adr/0092-intake-sojourn-law.md` and `docs/adr/0093-window-probe-margin-cap.md`.
- `docs/derivations/intake-sojourn-impl.md`. Its §0–§3 are the intake law's file-level spec and stay in force. Its §5 (registration) is replaced by §4 here, and its T5/T5d by §2 here.
- Evidence in `docs/derivations/latency-fix/`:
  - `window-diagnosis.md`, the cap's VM arms;
  - `delay-residual.md`, where the delay sits;
  - `rows/`, per-row summaries;
  - `m2cap.py` with `m2cap-*.tsv`, the interval re-read.

## 0. The two laws (copy each into its code's doc comment, verbatim)

**The intake law** (paper §6.8; unchanged from `intake-sojourn-impl.md` §0):

```text
   R          =  max_{i ∈ live} RTprop_i
   target(δ)  =  q(δ) · R                       q = codel_setpoint_q(pol.delta_b)
   interval   =  R  +  L̂                         L̂ = max_{i ∈ live} hg.terms(i).l_s()
   s(p)       =  t_deq(p) − t_read(p)
   RFC 8289 §5.5–5.6 dequeue state machine; above ⇔ s > target ∧ bytes queued after p > M (largest packet seen)
   signal: ECT(0) | ECT(1) | CE → mark CE;  anything else → drop
   cold: no signal;  live set empty after an anchor: R holds;  fresh per attach
```

**The window cap** (paper §8.4). Sentence: in steady state a path's window holds what its measured delivery rate needs for one round at BBR's up-probe gain, plus the fewest packets an ACK clock needs. While the measured rate still grows, the gain rises continuously toward Startup's.

```text
   W_i   =  min( W_i^v1 ,  C_i )                                   every mode (Startup, Drain, ProbeBw, ProbeRtt, recovery)
   C_i   =  g(θ_i) · b̂_i · m̂_i  +  W_min                            b̂ = max_bandwidth estimate, m̂ = min_rtt, W_min = min_cwnd = 4 MTU
   g(θ)  =  5/4  +  θ · (2/ln 2 − 5/4)
   θ_i   =  clamp( (b̂_i(r) / b̂_i(r−1) − 1) / (1/4) , 0 , 1 )       at each round start; 1 while b̂_i(r−1) has no sample
   no cap while b̂_i or m̂_i has no sample (W_i = W_i^v1)
```

Hard rules (both laws):
- **No dial reads in the cap.** It reads no δ, ρ or hint. No `if` on a mode selects its expression: the min applies in every mode.
- **No new constants.** 5/4 (ProbeBw up-probe gain), 2/ln 2 (`K_STARTUP_GAIN`, already in `bbr_rs.rs`), the 1/4 growth threshold (v1 `bbr_full_bw_thresh` − 1) and 4 MTU (`calculate_min_window`) are all cited in paper §8.4. Name each in a comment with its citation.
- **The clamp on θ is a continuous function, not a branch.** Write it as `((ratio − 1.0) * 4.0).clamp(0.0, 1.0)`. The "no sample" cases are presence tests on the inputs, the same as the intake law's cold rule.

## 1. Files

**Intake law.** Exactly `intake-sojourn-impl.md` §1 (items 1–7) and §3 (the `[INTAKE]` gauge). It is unchanged except that T5 and T5d follow §2 here.

**Window cap.** Files: `raptorpath/src/transport/bbr_rs.rs`, plus the `[QCC]` printer in `net/diag.rs`.
- **State.** Per controller: `bw_at_round_start: Option<u64>` (b̂ at the last round start), `theta: f64`, and gauge counters.
  - At each round start (where `update_round` sets `round_start`), compute θ from the current b̂ against `bw_at_round_start`, then store the current b̂.
- **The cap.** `fn probe_cap(&self) -> Option<u64>` returns `None` with no b̂ or no m̂ sample. Otherwise it returns `(g(θ) · b̂ · m̂) + min_cwnd`, with b̂ in bytes/s, m̂ in µs and the same integer arithmetic as `get_target_cwnd`.
- **Where it applies.** `window()` returns `min(today's value, probe_cap())` on every path through it, ProbeRtt and recovery included.
  - Keep `self.cwnd` itself unchanged. The cap acts on what quinn reads. The model's own state machine (Startup growth, Drain exit, ProbeBw) keeps running on its own cwnd. Startup's exit test then sees quinn window-blocked rounds, which are no longer app-limited.
  - quinn's pacer (1.25·window()/srtt) and the hand-off gate's β read the capped value through `window()`. That is intended.
- **Release expression.** Main's `get_target_cwnd` comment warns that local reordering changes `.text`. This change alters the binary anyway (`binid: expected-change`), so write the cap plainly.
- **Gauge, `[QCC]` per path.** Add these tokens:
  - `qcap=` C_i in bytes, or `-` before the first sample;
  - `qth=` θ;
  - `qcb=` (events with window() == C_i and quinn's app_limited false) / events since the last line;
  - `qcf=` the share of cap evaluations with min_cwnd > g·b̂·m̂;
  - `qcold=` the share of events with no cap;
  - `qthp=` the share of round starts with θ > 0.
  - Remove the diag branch's `qcapn` third count. It sampled in_flight after the event's acks and read 0 (`window-diagnosis.md` §4.3).
  - Add the tokens to `gauge_reachability`.

## 2. Tests (red first; show each failing before its code)

### 2.1 T5, the closed-loop test (`tests/intake_law_closed_loop.rs`, as built on `intake-closed-loop` 000c968c)

**As built.**
- The source is one CUBIC inner flow (RFC 9438), ACK-clocked and **unpaced**, with a 60 ms test-side ACK delay line.
- Two bbr_rs legs carry loss and 1 ms jitter: `SIM_LEG0=20,21,1,0.005,1196000` and `SIM_LEG1=10,43,1,0.01,1196000`.
- Each run sends 160 s of bulk and scores 150 s. The seeds are Auto 1/2/3 plus Realtime and Bulk at seed 1. The capacity reference is an unresponsive feed (`SIM_INNER=capacity`).
- The test is `#[ignore]`, red on main by design.
- Red record:
  - RTT p50 1345/1353/1396 ms against base50 83 ms;
  - intake p50 1081–1139 ms;
  - residual (RTT − intake, by send window) 283–288 ms;
  - goodput 28.7–29.1 against C_sim 28.2 Mbit/s.

**Restated (review MF1).** Today's (A) asserts RTT p50 ≤ base50 + 25 ms. That cannot go green with both laws. The cap-only arm in this harness (`window-diagnosis.md` §4.4, seed 1) split its RTT as base 83 + intake 1162 + wire 25 (slow leg) + hold/other 46 ms. The hold is the receiver's reorder and ARQ wait, which neither law controls. (A) becomes three clauses, each with its provenance:

| clause | asserts (per run, scored window) | provenance |
|---|---|---|
| (A1) the intake | intake sojourn p50, by dequeue window (the harness's own stamps), ≤ target_cfg + 10 ms | the law: standing sojourn near target, plus one 5 ms turn on each side (L̂'s cold floor is 2 ms, the turn 5 ms) |
| (A2) the wire | per path, the harness's wire-queue p50 ≤ (5/4·1.1 − 1)·RTprop_cfg,i + 4·1 196·8/rate_i: **17.7 ms (leg 0), 36.1 ms (leg 1)** | the cap's bound, paper §8.4, with K10's over-read allowed at 1.1× (the VM read b̂/L ≤ 1.11 under the cap) |
| (A3) the total | RTT p50 ≤ base50 + (A1 bound) + (A2 bound, slow leg) + 60 ms ≈ base50 + 112 ms; RTT p99 ≤ base99 + target_cfg + interval_cfg + 112 ms | the hold allowance is **measured, not derived**, and not a law term. Rule (third review, T5): the maximum over all five cells on main (the same split, `[T5] split`) of the hold/other p50, rounded up to the next 5 ms. Main, `intake-law-build` 4bf1de9d, release: Auto seeds 1/2/3 read 89.4 / 87.4 / 82.3 ms, Bulk 77.5 ms, Realtime −32.0 ms (an artefact: the worst path's wire-queue p50 is not the path that carries the Realtime flow, so the subtraction over-counts). The maximum, 89.4, gives **90 ms** (`HOLD_US`). The earlier 60 ms came from one seed of the cap-only arm (46 ms) and is withdrawn. It keeps T5 a guard that the queues are gone (main reads +1 262 ms). Commit 2 reports the hold again with the law present; a hold that differs from main's by more than 10 ms is reported beside the clause |
| (B) goodput | in-order delivered rate ≥ 0.95 × C_sim | unchanged. The derived expectation is **on the bar**: with ε = target_cfg/R_in ≈ 5.7/150 ≈ 0.038, one CUBIC cycle gives u ≥ 0.946 (paper §6.8; the convex probe past K adds a little). If (B) fails, stop and report C_sim, the utilisation, R_in, the cwnd trace and `sig/ep`. Do not change q, the cap's gain or the bar |
| (W1), (W2) | as `intake-sojourn-impl.md` §2 T5 | wiring |
| (C1) the cap acts | on each leg, `[QCC]` `qcb` > 0.5 over the scored window, and Startup share < 0.1 after t = 10 s | executes witness |

**What is green after each commit.**

| after | (A1) | (A2) | (A3) | (B) | (W1)/(W2) | (C1) |
|---|---|---|---|---|---|---|
| commit 1 (exists) + 1b | red | red (wire 46.7 / 91.6 ms) | red | green | absent | absent |
| commit 2 (intake law) | green | red | red | at risk (R_in ≈ 250 ms with the wire and hold uncapped, so ε ≈ 0.023 and u ≥ 0.94) | green | absent |
| commit 3 (cap) | green | green | green | on the edge (u ≥ 0.946) | green | green |

Commit 3 removes `#[ignore]` and adds `--test intake_law_closed_loop` to CI's `sim` job. Report its wall time; do not cut seeds or duration.

### 2.2 T5d, the leg-death step (same file; review MF3)

`cubic`, Auto, seed 1. Two leg pairs: the T5 legs (20 / 43 ms, a 2× step) and an asymmetric pair (`SIM_LEG0=20,5,1,0.005,…`, `SIM_LEG1=10,40,1,0.01,…`, about an 8× step). Kill the slow leg, then separately the fast leg, at t = 40 s for the rest of the run (`SIM_BLACKOUT<i>=both;40;200`). Read `ev=intake_r` and `ev=intake_sig`. Let t_d be the instant R changes or the engine drops the leg, I_old and I_new the intervals in force before and after, and c_d the count at t_d.
- **The leg is dropped.** t_d − 40 s ≤ H + T_rep = 8 s (`DEAD_PATH_TIMEOUT` 6 s plus one `REPORT_INTERVAL` of 2 s, paper §5.12), and the test fails if no t_d is seen. The rig dropped a dark leg after 6.6–7.0 s. Report the value.
- **R follows the live set.** Slow-leg death: R takes the fast leg's RTprop within one 5 ms refresh of t_d. Fast-leg death: R does not change.
- **The bound the expression gives** (paper §6.8). Signals N in (t_d, t_d + I_old] satisfy N ≤ 1 + (I_old/I_new)·√(c_d + N). The first signal after t_d is not earlier than the drop_next carried from before t_d.
- **No oscillation.** Successive entries to the dropping state in (t_d, t_d + 3 s] are at least one interval in force apart.
- **From the test side** (these fail if the halved target starves the flow). Over (t_d + 5 s, end), the source's RTT p50 ≤ base50_survivor + (A1 bound) + the survivor's (A2) bound + 60 ms. base50_survivor is base50 when the slow leg dies (base50 = the 60 ms ACK line + the fast leg's delay, so the fast leg sets it) and base50 + (d_slow − d_fast) when the fast leg dies (in-order delivery now waits for the slow leg), with d the configured one-way delays. The hold allowance is the one measured above, and applies to the two-leg state only: on one surviving path there is no cross-path reorder wait, so the survivor's bound carries no hold term. The delivered rate is ≥ 0.9 × the surviving leg's capacity reference, an unresponsive feed on that leg alone (same harness, `SIM_INNER=capacity`).

### 2.3 The cap's tests (commit 3; `bbr_rs.rs` unit and `transport/cc_sim.rs`)

| id | asserts |
|---|---|
| C-T1 absolute | b̂ = 2 500 000 B/s, m̂ = 41 000 µs, MTU 1 200 (W_min = 4 800 B). θ = 0: C = 132 925 B. θ = 1: C = 300 552 B. A growth ratio of 1.125 gives θ = 0.5 and C = 216 739 B (±1 B). Ratios 1.30 and 0.90 give θ = 1 and θ = 0. No b̂ sample or no m̂ sample: `None`, and window() equals today's |
| C-T2 Lipschitz in θ | over growth ratios 0.9–1.4 in steps of 0.001, \|ΔC\| ≤ 4·(2/ln 2 − 5/4)·b̂·m̂·\|Δratio\| + 1 B (no step anywhere, including 1.0 and 1.25) |
| C-T3 N | two controllers with different (b̂, m̂) each give their own C. At N = 1 and N = 2 the expressions are the single-path ones |
| C-T4 no dial | `hint_deny_list` and `rho_deny_list` have no new rows. The sim's per-path `[QCC]` qcap traces are byte-identical across Realtime, Auto and Bulk and at ρ < 1 on one scenario (the cap reads none of them) |
| C-T5 held source, red first | cc_sim, one 20 Mbit/s 40 ms path, an application paced at 1.05 × the link. **Red on main:** W ≥ 4 BDP and Startup ≥ 0.9 of events over 5–30 s. **Green:** window() ≤ C on every event, Startup exits (`qsx` ≥ 1) by t = 5 s, and wire queue p50 ≤ 0.25·m̂ + W_min/L + 2 ms |
| C-T6 ramp after idle, red on the steady-state form | cc_sim, the same path. Run 10 s at one 1 200 B datagram per 100 ms, then saturating. Time from the step to delivered ≥ 0.9 × L must be ≤ 6 round trips. Show it red with θ held at 0 (the arm-C form: the recursion y′ = (m̂/R̄₀)(5/4·y + W_min) gives about 9 rounds), then green (about 4). Record both in the commit message |
| C-T7 loop margin at c2 (the screen as a test, §4.1) | added only if the screen passes, as its regression test |

**Host identity on underload rows.**
- **Commits 1b and 2: byte identity.** Every existing identity output stays byte-equal (`sim_preset_identity`, `sim_gate_identity`, `sim_hint_identity`, `sim_cross_os`, `sim_rt_identity`, the decision pins, `perf_loopback`), with no capture. MemTun is a Blocking source, so the intake law cannot reach them.
- **Commit 3: byte identity cannot hold, and is not claimed.** quinn's pacer paces at 1.25·window()/srtt, so capping the window changes packet timing on every bbr_rs row, including rows where the cap never binds.
  - The claim is **outcome identity on underload cells**. A cell is underload by its offered load, ≤ 0.75 of the configured link (from the scenario), never by the cap's own gauge: where μ < 1 the cap binds on underload cells too. On those cells the outcome line (completion, delivered bytes, repair and loss counts) is equal, and virtual time is within ±2 % of the base.
  - On the rig, U1, U2 and S1 hold §4.3's identity clauses.
  - Run the identity files base against candidate. List every moved cell with its `qcb` and `qth`. An underload cell whose outcome moves is a defect: report it, do not re-capture. Saturated cells may move; report them.
- `sim_determinism`, `formula_agreement` and the visualizer gates stay green on every commit. The model carries no substrate window (`raptorpath-wasm`, `-core` and `-math` have no cwnd, BBR or congestion code; `-core` is `lib.rs` only), so no model-side bounding test is owed.

## 3. Commits (one branch, in this order; each names its gauge)

**Only after §4.1 passes.** Start the branch `latency-fix` from `github/intake-closed-loop` (000c968c: main 16f7c7ff + the merged intake gauge + commit 1). Merge `law-intake-delta-seat` (docs only) into it first. If §4.1 stops, none of this is built. The intake law alone (commit 2) is not a substitute: it never fires while the wire takes the queue.

1. **Commit 1, the closed-loop test, red.** It exists (000c968c). Gauge: the `[T5]` lines.
1b. **T5 restated, still red** (§2.1's table; tools only, no engine).
   - The test now carries (A1)–(A3) and (C1) as clauses. Absent clauses print `absent`.
   - Add the soak rig rows §4.3 needs to `tools/soak/intake_rows.sh`: the H ladder and `qsamp.py` from `intake-diag2` (tools only); `S4` (path 0 only, unlimited); `O2` (path 1 dark 30 s from t = 40 s); `HINT` and `ECN=1` row options.
   - Put the failing lines in the message.
2. **Commit 2, the intake law** (`intake-sojourn-impl.md` §1, T1–T4, T6–T9; T5's (W1)/(W2); T5d).
   - Gauge `[INTAKE]`: `dropping` is the bind, `sig/ep` the prediction.
   - Message: `binid: expected-change intake sojourn law (ADR-0092)`, plus T5's state after it (§2.1).
3. **Commit 3, the window cap** (§1, C-T1 to C-T6; T5 un-ignored and in CI).
   - Gauge `[QCC]`: `qcap`, `qth`, `qcb` (the bind), `qcf`, `qthp`.
   - Message: `binid: expected-change window probe-margin cap (ADR-0093)`, the moved identity cells, and T5 green.
- **Roadmap with each push.** Nodes `rel-law-intake-delta-seat` and `rel-law-window-cap` (state and notes). Run `python tools/roadmap/build.py` and `python tools/roadmap/check.py`.
- **Cargo** runs only in Docker, on your own fresh cargo volume, which you delete afterwards.
- No merge. Push only if your brief allows it.

## 4. Proof route and registration (coordinator)

Run in this order. Each step gates the next.

### 4.1 Step 0: the c2 loop-margin screen (host, before anything is built)

**Why.** Paper §8.4's map keeps the link only if (5/4)·m̂ + W_min/L ≥ R̄₀.
- **Measured on the stored rows.** The c2-100 P-stage rows are paced to 70 %, so they carry no standing queue of the window's own. Over 29 row groups in 13 sessions they read R̄₀/m̂ (`qsr_us`/`qrt_us`) = 1.48–2.51, so the margin μ(5/4) = 0.52–0.87, **below 1 on every group** (`latency-fix/margin-p.tsv`).
- c8 has no P stage, so its slow leg is unread.
- The soak rig holds the condition (R̄₀/m̂ 1.01–1.08, no jitter), which is why arm C cost nothing there. The regime variable is R̄₀/m̂, which grows with jitter over delay and with ACK delay.
- Where μ < 1 the window contracts toward W_min/(R̄₀ − 5/4·m̂): about 3–16 Mbit/s at c2. Whether K10's over-read in the max filter holds b̂ up is not derivable, so it takes a run.

**What.** The steady-state form already exists as a test seam: `RWM_WD_CAP=1` on the diag branch `window-diag` (c8ecd985, never merged). Run it against the same branch with the seam off. No commit of this change is needed.
- The engine sim's saturated c2 cells: `C2 = "100,5,3,0.0253,1500000,2"` as in `sim_preset_identity`, Auto and Realtime, N = 1 and 2, seeds 1–3, run long enough for a ProbeRtt (≥ 25 s).
- A c8-like two-leg cell and a c1 cell.
- Read: the delivered rate after the first ProbeRtt exit, `qbw`/L, and μ = (5/4·`qrt_us` + W_min/`qbw`)/`qsr_us`.

**Registered rule (fixed now).**
- **Score after a ProbeRtt exit.** The map is path-dependent (paper §8.4): a cap that ramps from cold can still contract after a b̂ dip. Each run must show at least one ProbeRtt exit (`[QCC]` `qm=R`, then not R). The ratio is read over the window after the first exit; a run without one is not scored.
- **PASS:** delivered(cap)/delivered(no cap) ≥ 0.95 on every cell and seed. The build (§3, commits 1b–3) may start.
- **STOP:** any cell below 0.95. Nothing is built and no VM time is spent. The cap's design returns for a loop-excess term (R̄₀ − m̂ read where the queue is known empty), with its own derivation: a loop time read under load contains the cap's own queue. A larger constant gain is not admissible. The owner gets the per-regime trade with this table and the screen's numbers.
- **Registered prediction: STOP** on the c2 cells (μ < 1 on every stored row). PASS would mean the max filter's over-read holds b̂ at the link. It would be reported as that, with `qbw`/L.

### 4.2 The sim closed loop

T5 green on commit 3 (§2.1), in CI's `sim` job, on all five runs. T5d green.

### 4.3 The kernel-TUN rig (VM, `tools/soak/intake_rows.sh`, soak topology)

**Arms and statistics.**
- Arms: main (the merge base) and the branch (commit 3), interleaved row by row, **n = 6 per arm**.
- Row lengths: 120 s on two paths, 90 s on one path, 150 s for the outage rows. Do not cut n or shorten rows.
- Hygiene, statistics and the contended-run rule are `intake-sojourn-impl.md` §5.1–§5.2:
  - goodput: median of 6 against median of 6;
  - ping: per-run p50/p95/max/loss, row = median over runs.
- **The input band (replaces `intake-sojourn-impl.md` §5.1's).** Per run, `rtp_min_us` and `rtp_max_us` p50 over the all-legs-up windows must lie within [0.98, 1.25] × (2·delay_i + 1 196·8/rate_i), the configured propagation plus one packet's serialization. A run outside the band is reported, and its delay prediction is not scored.
  - The upper edge is set from the law's sensitivity: at 1.25× the Auto target on R = 82 ms rises by 1.4 ms and the interval by 20 ms, which is below every delay bar's resolution. Beyond it, the over-read means a queue in Copa's clock (E03), not a sizing error.
  - The capped arm read 1.02–1.15 on two-path rows (`rows/wd-C*.tsv`); main reads up to 3.7× on saturated rows.
  - Configured values: 40.96 / 80.96 ms on the two-path rows, 10.96 / 80.96 ms on AS, 44.8 ms on LR.
- **Budget.** 21 rows × 12 runs × about 3.5 min is about 15 h. Split it into sessions of ≤ 5 h on the same two binaries, each scored only on its own rows. Order: identity and saturated first, then the ladder, then the reported rows.

**Base values.**
- "idle" is the row's own pre-load ping p50, the pings before iperf starts (≈ 42–43 ms on the soak paths).
- The cap's wire bound per path is (5/4·1.1 − 1)·RTprop + W_min/L: ≈ 17 ms on p0 (40 ms, 20 Mbit/s) and ≈ 34 ms on p1 (80 ms, 10 Mbit/s).

**Rows and predictions (branch, both laws present).** Each prediction comes with its derived budget. "C" values are the cap-only VM arm (n = 2) in `latency-fix/rows/`.

| row | load | prediction (scored unless marked) | derived budget / evidence | witnesses |
|---|---|---|---|---|
| U1, U2, S1 | 9M, 18M, 6M (p0) | identity: `sig = 0`, `dropping = 0`; ping p50 within ±10 ms of main; goodput ≥ 0.99 × offered | C: U2 ping 63–65 against main 63–65 | `smin` p50 < `tgt_us`; `qcb` low (app-limited) |
| H20–H24 | held 20–24M, below the capped tunnel's capacity (≈ 24.7) | **ping p50 ≤ idle + 50 ms**; goodput ≥ 0.95 × main | C: 75–88 ms (H24: 86–88 by `summary.tsv`, 92–94 by the loaded-window reading of `window-diagnosis.md`). **H24 sits on the bar**: a miss there is likely and reads the cap's wire term plus the hold at 0.95 load | Startup share on p0 < 0.1 after 10 s; netem p50 ≤ the wire bound; intake `sig` ≈ 0 |
| H25–H27 | held 25–27M, at and above capacity | **ping p50 ≤ 120 ms**; goodput ≥ 0.95 × main | as D4 | as D4 |
| D4, R1 (= DL, the server's intake), AS, S4 | unlimited (R1 a download; AS p0 at 5 ms; S4 p0 only) | **ping p50 ≤ 120 ms; goodput ≥ 0.95 × main** | **Delay:** under the cap alone, inner srtt minus intake sojourn read 103–127 ms on D4/R1/H25–H27 at p50. With the intake near target (≈ 5–15 ms), ping p50 is ≈ 110–140 ms at capacity. The law holds the flow at u ≈ 0.95 of capacity for part of each cycle, where H24-like delays (86–94 ms) apply, so the expected range is 95–140 ms. **The 120 ms bar sits inside it; P(miss) ≈ 0.5.** S4 (one path, no reorder): 60–90 ms. AS: no capped reading, hold unknown. **Goodput:** u(ε)·C_cap/G_main = 0.96–1.01 (paper §6.8); the bar is 0.95 | `sig > 0`, `dropping > 0`; `sig/ep` median ≤ 2 and mean ≤ 3 (n(k), paper §6.8); `smin` p50 ≤ `tgt_us`; `soj` p50 ≤ `tgt_us` + `lhat_us`; `chan_full = 0`; netem p50 ≤ the wire bound; `qcb` > 0.5; `r_us` within the input band |
| RT, BK | D4 at `HINT=realtime` / `bulk` | ping p50 ≤ 120 ms; goodput ≥ 0.95 × main at the same hint | as D4 | absolute per preset: `tgt_us` = q(δ)·`r_us` (0.050, 0.100), `smin` p50 ≤ that `tgt_us`. The δ ordering of `soj` p50 is reported, and **declared unresolvable on this rig** (MD18): the targets differ by 1.4–2.7 ms, below the run-to-run spread of `soj` p50 |
| LR | p0 only at 2 Mbit/s, unlimited | **input band** (above): [43.9, 56.0] ms on 2·20 ms + 4.8 ms of serialization; the idle reading was 46.3–46.6, inside it (review MF4: the old band on 2·delay alone put every LR run out). Ping p50 ≤ idle + 50 ms. `soj` p50 ≤ `tgt_us` + `lhat_us` + 2·T_pkt and `smin` p50 ≤ `tgt_us` + 2·T_pkt. Goodput median(branch) ≥ **0.85** × median(main), a bar wider than main's own spread (1.24–1.40, min/median 0.90), fixed now | **Delay:** main's first 20 s (pings 0.2–2.2 s with the intake empty) was the wire under a window of about 48 BDP (2·W_init on a 10 kB BDP). The cap bounds the wire at (0.25–0.375)·46 + 19 ms (W_min at 2 Mbit/s) ≈ 31–36 ms; the intake bound adds ≤ 23 ms. The bounds sum to 54–59 ms, above the bar; the expected value is idle + 25–40 ms. The floor W_min dominates the cap here (`qcf` ≈ 1): this is its row | `nostarve` > 0; `qcf` reported; `chan_full = 0` |
| first second | D4, R1, U2 (iperf's first interval) | **reported, not scored**: median(branch) / median(main) | the tunnel side is derived: θ reaches 0.9 BDP in about 4 path rounds against 9 for the steady-state form, 0.90–0.93 against 0.63–0.80 of capacity over the first second (paper §8.4). What reaches the inner flow depends on its own slow start, which is not derived. Arm C's steady-state form read 0.3–0.6 of main | `qthp` > 0 in the first second; `qth` = 0 after 10 s on ≥ 0.9 of round starts |
| O1 (p0 dark 30 s at 40 s), O2 (p1 dark) | 18M | reported: ping p95 < 400 ms, max < 1.5 s | main O1: p95 1 401 ms, max 7.7 s | O2: `r_us` steps to ≈ 41 ms after the engine drops p1; T5d's bound on `sig` |
| E1 | D4, client `tcp_ecn=1` | reported: `mark > 0`, `drop` only on Not-ECT (ping); inner TcpRetransSegs < 10 % of main's | | |

**The interval, re-read at overload (review MF2).** On D4, R1 and H25–H27, compute k = (inner srtt − intake sojourn, same second) / `ivl_us` at **p50**, plus term 1 (`[DIAG]` `wrtt − rtp` p50, max over live paths), with `m2cap.py`.
- Under the cap alone, k p50 was 1.14–1.42 and term 1 small, so n(k) = 2.
- The rule in `intake-sojourn-impl.md` §5.3 is applied as written.
- A k p50 > 1.71 (n = 3) on a scored row reads the interval further below the inner round trip than registered, and it is reported with the `sig/ep` reading.

**How a delay miss is read (MF1).** Per run, split ping p50 into four parts: idle, the matched intake sojourn, the netem queue per path (`qsamp`), and the receiver hold (`[LAT]` R).
- **The laws' clauses pass, the total misses.** If the intake clause (`soj` p50 ≤ `tgt_us` + `lhat_us`) and the wire clause (netem p50 ≤ the bound) both hold while the ping bar misses, both laws did their part. The residual is the reorder hold, roadmap `place-defect-reorder-hold-at-capacity`. The release target is then still unmet, and that goes to the owner with the split.
- **A law's clause misses.** If the intake or the wire clause misses, that law missed.

**The bar.** Pass needs four things:
- every scored row meets its predictions;
- U1, U2, S1 hold identity;
- the witnesses show (`sig/ep`, `qcb`, the input band);
- no row's goodput breaks 0.95 × main (LR: 0.85).

### 4.4 The off-Bulk core VM session (offbulk-v3: A, R, P, M)

A window change moves every perf row; the intake law cannot be seen there (MemTun is Blocking). So this session scores the cap.
- **Form.** `guard-offbulk.md` §3.7, offbulk-v3, law variant, commit 3 against main. Scored with GUARD-U and the rails (goodput ≥ 0.95, in-order delay ≤ 1.25, as CAND/BASE medians). **SAME or better merges.**
- **Readout directions to register.**
  - goodput: this session runs only if §4.1 passed, and then registers what the screen read. At its registered prediction (STOP) it does not run. If it runs after a PASS whose c2 ratio was ≥ 0.95 on every cell, it registers `none`. A broken rail is `TRADE`, which goes to the owner.
  - wire RTT `down` at every cell:
    - c2 leg 0: 6–7 ms above RTprop → ≤ 0.25·m̂ + W_min/L ≈ 3 ms;
    - c8 leg 1: 0.88 RTprop (≈ 43 ms) → ≈ 13 ms.
  - in-order delay `down` at c8 (leg 1's queue), `none` at c2.
  - coded share `none`.
- **Witnesses.** `qcb` > 0.5 on A rows; `qth` = 0 on ≥ 0.9 of round starts after 10 s; `qcf` ≈ 0 (100 Mbit/s).
- **P (paced to 70 %).** The source is below the link, but b̂ does not read 0.7·L. With a 70 Mbit/s source it stays a fresh link reading near 1.1·C_q on 4 of 6 rows (ledger E04), and ratchets on the others. So C ≈ 1.375·L·m̂ + W_min against the needed 0.7·L·R̄₀, a margin of 1.96·m̂/R̄₀ ≈ 0.78–1.32 at the measured R̄₀/m̂ of 1.48–2.51. Where it falls below 1 the cap throttles the paced source: goodput is `down` on those rows. Register the per-row expectation from the screen's μ.

### 4.5 What blocks what

§4.1 gates the build and every session after it (predicted: STOP). §4.2 gates §4.3 and §4.4, which may run in either order on the same binaries. The merge needs §4.3's bar, §4.4's SAME-or-better, and the owner's acceptance of ADR-0092 and ADR-0093.

## 5. Not part of this change (separate fix branches; roadmap nodes only)

These are bugs in the window's inputs. Each gets its own red test and gauge, and none is stacked with this change (CLAUDE.md: never stack a fix with a law change). Under the cap they matter less, because the cap bounds W in every mode.
- `cc-defect-bbrrs-startup-window` (K17): Startup's `acked_bytes < init_cwnd` clause with a 240 kB initial window holds W at 2·W_init = 4.8 BDP. Linux uses `delivered < TCP_INIT_CWND` (10 packets).
- `cc-defect-bbrrs-startup-excess-acked`: Startup's target adds `excess_acked`. v1 adds the aggregation term only after the pipe is full; Chromium's `enable_ack_aggregation_during_startup` defaults off.
- `cc-fix-bbrrs-k2min`: the two-flight min sample removed b̂'s over-read on the VM (b̂/L 0.98–1.08), but failed its registered sim rule (`bbrrs-overread-cause.md` §6.4) and two cc_sim tests. It needs a fresh registration.
- `place-defect-reorder-hold-at-capacity`: the reorder hold on unlimited rows under the cap (R 43–45 ms, holes 32–34 ms). This is its own finding: placement or reordering with the wire queue gone.

## 6. What to report

- The head of each commit.
- Each test's red line, then its green line: T5 per §2.1's table, T5d, and C-T5/C-T6 with both forms.
- T5's per-run clauses, `sig/ep`, utilisation and wall time.
- The moved identity cells with `qcb`/`qth`.
- The §4.1 screen table and its verdict.
- Anything in this brief that the code proved false, with evidence, instead of a workaround.
