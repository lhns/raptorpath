# leg-liveness: when a leg is dead, how it comes back, and what it costs the store (derivation, formula first; 2026-12-03)

Roadmap node `rec-defect-leg-no-redial`. Host-side derivation: no engine code, no VM. Inputs:
`sim-c8-honest-inputs.md` §6.6 (the halving chain, `trace-excerpt.txt`), `full-store-holes.md` §5 (the first
lost-leg rows), `place-load-law.md` §8.1 and §9.1 (`outage3.out`: source collapses with the window full), the
round-1 full logs (`reg-rows-*.tgz`) and the round-2 slim extract (`r2-extract.txz`). Scripts and outputs are in
`leg-liveness/`.

## 0. Summary

**Status (fourth pass, after reviews of `26338961` and `ccb87ab8`).** The verdict and the engine facts F1–F3 stand. The first
proposal (old §1.2, §4.2–§4.4, §5, §6) is deleted; git keeps it (`f139aaaf`). §8 is the design. **It is not
ready to build** until ADR-0085 (Proposed) is accepted (the paper paragraph, §8.8, has landed as paper §5.12, per
FORMULA-FIRST, §8.9), and the path owner's reconnect loop has had its own short review. T_a = 2 s and T_end (the negotiated
QUIC idle timeout, 30 s by default) are declared by the coordinator under the owner's delegation, with Fable review (2026-12-03).

**Fifth pass (2026-12-03, coordinator decisions after Fable's review of `0d566a09`; these override the text
below where they differ):**
- **T_end** is the client's own declared `quic_idle_timeout` (30 s default), not the negotiated value: quinn keeps
  the negotiated one private, and only the client reads T_end. No Handshake field.
- **One close rule:** every loss or close of the current generation other than PATH_REMOVED and SESSION_END is a
  death (REPLACED, REFUSED, ABANDONED and quinn's implicit 0 included).
- **SESSION_END at the server** ends every leg as PATH_REMOVED does (no death, no rejoin accepted); the server
  process stays up with its one session and keeps draining and refusing new connections. The client ends.
- **Liveness and attempts are split** (paper §5.12): `live_i` is the scheduler's flag (placement, the cap);
  `attempt_i ⇐ ¬live_i ∨ lost_i(g_i)`. No transport → scheduler signal exists, so a lost generation keeps
  receiving placement until H. The first death is the first instant `attempt_i` holds.
- **Cadences:** `end_client` is checked on the report tick, so it fires within T_end + T_rep (T1b's tolerance is
  one report tick). T_back holds on a loss-free leg after t_e, plus the lag until the sender applies the stamp.
- **P8** gains a lower bound: ≥ 1 200 B client→server per attempt started.
- **The death-rate material (§2–§4) is a simulator result.** quinn's b̂ is one packet per gap between ACK
  events, so on the sim's 1 ms clock it reads about 10 Mbit/s, and the 4–6 datagram ProbeRtt window (w) is a
  sim artifact (`docs/derivations/quinn-bhat.md`). VM windows are 256–729 datagrams and the death chain is
  absent there (0 leg deaths in 474 stock-quinn c8 VM rows, about 13 expected at the sim's rate; 2026-12-03). The rejoin design does not rest on it: F1–F3 are
  engine facts, and any one-way outage longer than the 30 s idle close still loses a leg on any network.

- **Verdict: DEFECT, engine.** Today a leg is declared dead by a 6 s constant with no provenance. Once both ends
  have declared it dead, the only traffic that can bring it back is quinn's own probe timeout (PTO), which doubles
  each time.
  - **Only the end that hears nothing** idle-closes its connection 30 s later. In s209 that is the server at
    70.452 s; the client still sends a PTO at 88.506 s and would close at about 97 s.
  - Nothing ever re-dials, so any one-way outage longer than 30 s loses the leg for the rest of the session, on
    any network.
  - Shorter outages come back late: up to the outage length again, because that is where the next doubled probe
    lands.
- **The simulator's halving rate is the same chain met at its worst.** The sim steps its loss chain once per
  datagram, and a sender blocked behind a lost window sends only PTO pairs. In time τ that is about 2·log₂(τ/PTO)
  attempts, so a loss run outlasts τ with probability ∝ τ^(−1/2).
  - **Calibrated on two round-2 death rows:** w, t₁, N_f and τ_d are read from s209 and s221, and seed 209
    carries 7 of round 2's 40 halving rows.
  - That calibration gives 28–68 lost legs in round 2's 4 612 ProbeRtt marks; 40 were observed. Consistent, but
    not an independent test. The one-parameter fit at 1 s gives 37–52.
  - **It over-predicts round 1:** 6–15 against 3 observed. Poisson P(X ≤ 3) is 0.15 at the low end and 0.0002 at
    the high end.
  - The survival *shape* matches the measured silences from 1 s to about 14 s in both rounds (§3.2; the long end
    is dominated by censored rows).
  - **The result rests on b̂ ≈ 10 Mbit/s** (open defect, §2.1). At a ProbeRtt window of the true BDP, w ≈ 37 and
    the death probability per run falls to about 2·10⁻⁴: the chain would all but vanish.
- **In the sim, no death horizon can fix this alone.** The number of attempts grows only as log τ, so a horizon
  that bounds false deaths at any useful ε lies hours beyond quinn's idle close. Doubling the horizon removes
  only 29–50 % of the deaths.
- **On netem-like statistics a horizon does exist.** At a per-skb run of 2, a PTO-scaled horizon of 0.7 s
  (ε = 10⁻³) to 24 s (ε = 10⁻⁶) bounds false deaths (§4.1).
- **Either way, a dead leg needs a source of attempts that grows linearly in time.**
- **The design (§8):**
  - The dialling end makes one rejoin attempt at a time, a fresh QUIC connection on the leg's endpoint and path id,
    every T_a = 2 s (declared).
  - An attempt is abandoned T_a after the last packet it heard; the bound holds while the leg's RTT < T_a.
  - A verified rejoin Handshake read is an arrival at each end, which revives the leg.
  - A rejoin is accepted only with an exporter-bound proof of the session's token (ADR-0085).
  - A deliberate close (PATH_REMOVED, SESSION_END) ends a leg; every other loss or close of the current
    generation means death and re-dial.
  - The client ends the session after T_end with no arrival on any leg. T_end is the client's own declared
    `quic_idle_timeout` (QUIC_IDLE_TIMEOUT made a config option, today's 30 s default). The server keeps one
    session per process, as today, and stays up after SESSION_END.
  - The store cap rule stays (C counts live legs). A death evicts nothing from the store (§8.6, T4).
- **Cost:** ≤ 1 800 B/s per dead leg, client to server (three 1 200 B Initials per 2 s attempt, because quinn's
  first PTO falls at about 1 s and sends two probes), about 14.4 kbit/s or 0.014 % of the 100 Mbit/s leg 0. The
  server's replies add up to 3× that by anti-amplification. Zero on live legs.
- **At the default T_end = 30 s, outages longer than 30 s are fixed only at N ≥ 2** (another leg keeps arrivals
  coming) or with the option raised. At N = 1 the session still ends, now cleanly (§8.4).
- **Not fixed by any liveness change:** the 1–12 s source collapse *before* a death (outage3's class, 43 rows at
  ≥ 2 s). A leg stalled behind lost packets holds the store window while it is still live. That is a separate
  defect (§4.5).
- **Corrections to §6.6:**
  - The ProbeRtt window is 0.75·b̂·RTT_min, clamped below at 4·MTU, not 4·MTU (§2.1).
  - Round 2's five "leg 1" rows, and round 1's F W 320 s107 and F W 384 s108, are leg-0 chains: leg 0 stalls at
    a 10 s mark 11.5–14.0 s before each onset (§3.4). An erratum pointer is added in §6.6.
- **Ledger:** row R10 added (`DEAD_PATH_TIMEOUT`, UNDERIVED).

## 1. The sentence and the formulas

**The sentence liveness must implement.**
- A leg that can carry data is not abandoned for lack of arrivals it never had a chance to produce.
- A leg that cannot carry data stops costing store.
- A leg that was declared dead comes back within a bounded time once it can carry data again.

The third clause is implied by the first two. A death is a decision taken on evidence that grows only while
attempts are made, so without attempts after the death the first clause is broken permanently.

### 1.1 Today's rule (engine at `24efbd9e`)

```
live_i(t)  ⇔  t − a_i(t) ≤ H,   checked at t ∈ {t₀ + k·T_rep}            H = 6 s, T_rep = 2 s
a_i(t)     =  the latest arrival on leg i (any data or control message; touch_path_at)
revive_i   ⇔  an arrival on a dead leg i                                  (no other path back)
C          =  clamp(value, floor, max(|{i : live_i}|, 1) · knee)         (store_cap.rs, sender_phases.rs:107)
```

| symbol | provenance |
|---|---|
| H = 6 s | **none**: `DEAD_PATH_TIMEOUT` (`net/mod.rs:500`) has a doc line and no derivation. Paper §5 (`fec-arq-model.md`:1593) cited it as "6 s without a `PathReport`", which is also inexact: data arrivals touch too (corrected with paper §5.12). No ledger row (`law-ledger.yaml` has no `DEAD_PATH`, `REPORT_INTERVAL` or `QUIC_IDLE` entry). |
| T_rep = 2 s | `REPORT_INTERVAL` (`net/mod.rs:191`), "RTCP-style": cited by analogy, not derived. |
| reports and pings on live legs only | `report_tick_tx` (`net/tasks/report.rs`, `sched.live_paths()`) |
| revival | `Scheduler::touch_path_at` (`scheduler/mod.rs:396`) |
| idle close 30 s | `QUIC_IDLE_TIMEOUT` (`transport/quic.rs:224`) |
| `max(·, 1)` | a clamp, with no bind gauge (§1.3) |

Three engine facts follow from the code, independently of any link model:
- **(F1) Death propagates.** An end that marks leg i dead stops sending its `PathReport` and `Ping` on i. The
  peer's arrivals on i stop, so the peer marks i dead H + (0–2) s later even if its own direction works. In s209
  the server marks leg 0 dead at 48.1 s because client-to-server is silent, and the client follows at 52.1 s
  although server-to-client delivers every packet.
  *Observation (sim, rejoin-build, 2026-12-05): at an outage D = 2H the client's survival depends on what the congestion controller sends into the dead direction.* O1s c2s, N = 1, `auto`, blackout 20 s + D, seed 301: the server dies at 26.04 s and stops its reports (F1), the client's last arrival is at 24.04 s, so the client's liveness runs out at its first check after 30.04 s, about 32.0 s, which is exactly t_e at D = 12 = 2H. With stock BBR quinn keeps sending c2s datagrams into the dead window (about 38 per second), the first one after the blackout reaches the server at 32.002 s and the answer lands before the client's check (margin about 40 ms): only the server dies, with no swap. With `RWM_QUIC_CC=bbr_rs` (with or without the hand-off gate: the gate alone changes nothing) the c2s tx counter freezes from about 29 s, the server hears nothing at 32.0, and the client declares the leg dead and swaps. The freeze is the congestion window filling: with no acks from the dead direction quinn's bytes in flight reach `bbr_rs`'s model-sized window (479 KB, against 16.8 MB stock), and quinn holds ack-eliciting sends at `in_flight + bytes >= window` (quinn-proto `connection/mod.rs:596-611`; PTO probes bypass). Nothing collapses (bandwidth estimate constant, window back at 479 KB within 0.5 s of `t_e`, transmit counters equal to stock within about 1 % after 1 s). The earlier reading "flight 0" was a stale gauge (`hoff.qinfl` is written only on an ack end). The same cell at D = 8 s gives the same outcome under all three env variants and seeds 301-303 (server dies once at 26.04 s, active again within 0.03 s of t_e, no swap; the client's last-arrival age is 4.02 s at its first post-outage arrival, margin 1.98 s to H; server margin 1.96 s from its death verdict to t_e); D = 10 already fails under bbr_rs on 3 of 3 seeds (the server swaps), D = 12 and 14 fail with both ends swapping. The VM guard's O1s c2s cell is therefore D = 8 s (`rejoin-vm-guard-registration.md` section 5).
- **(F2) A dead leg has no application traffic.** Revival needs an arrival, so it rides only on what quinn still
  sends: PTO probes at t₁·(2ʲ − 1) after the stall (RFC 9002 §6.2.1; quinn-proto `connection/mod.rs:1807`,
  backoff 2^pto_count). While the window is full of lost packets, everything else is blocked:
  - congestion control blocks every ack-eliciting packet except PTO probes (`connection/mod.rs:596`);
  - `pto_count` resets only on an acknowledgement (`:1533`).
  - quinn also suppresses ACK-only packets while data is pending and the window is full (`connection/mod.rs:544–549`
    marks the packet ack-eliciting, so `:606–612` blocks it).
  - So the engine cannot add attempts on the existing connection. That its 2 s `Ping` waits in the stream and
    rides the next PTO is *inferred* from packet sizes and timing (the 155 B and 272 B probes in the s209 trace);
    no frame was decoded.
- **(F3) After the idle close, nothing.** Each end's quinn closes 30 s after *that end* last heard the peer. In a
  one-way outage that is only the end that hears nothing: the server at 70.452 s in s209, while the client still
  PTOs at 88.506 s and would close at about 97 s. Nothing re-dials (the node's title).
  - The runtime add/remove path machinery (`net/tasks/path_cmd.rs`) is driven only by the HTTP API.
  - It allocates a *new* path id; it does not re-connect one. A path's owner holds one connection for life: it
    connects or accepts once, serves, and ends (`transport/io_owner.rs:1089`, `:1137`, `:1314`).

### 1.2 The proposed rule

Deleted (the first proposal's re-dial on the report tick; git keeps it at `f139aaaf`). The rule is §8.1.

### 1.3 Shape checks

| check | today | §8 |
|---|---|---|
| **N = 1** | the only leg can be marked dead. Then `schedule()` returns nothing and n_live clamps to 1 (C keeps one pool's ceiling with cwnd_sum = 0). Revival only by a PTO before the 30 s idle close. A ≥ 30 s outage ends the session (`all_connections_lost`). | the same death rule, plus rejoin attempts. The transfer resumes ≤ T_a + 2·RTT after the outage ends (RTT < T_a), if that is before T_end. Not abandoning the only leg holds by arithmetic, since no other leg absorbs its traffic, so no `if N == 1` is needed. |
| **N = 2** | a dead leg halves the pooled ceiling (C = W → W/2) until an arrival that may never come: 26 of 40 round-2 halvings never returned. | same halving, bounded by T_back; the session cannot reach T_end while the other leg delivers |
| **N = 3** | each dead leg removes one pool. The death of one leg cannot affect another's liveness (per-leg clocks). | same; attempts, pending slots and generations are per leg |
| **Continuity** | liveness is a per-leg state, not a dial. The rule reads no δ, ρ or hint (`check_dead_paths` takes a `Duration` only). No step across a preset. | the same: attempts, abandonment, acceptance and session end read only liveness, connection state, the leg's frozen srtt and declared constants. The close-kind split (§8.4) is on the transport's error variant, not on a dial. |
| **Monotonicity** | n_live non-increasing between arrivals | the same, and every dead leg is attempted again within T_a |
| **Clamp** | `max(n_live, 1)` binds when every leg is dead. No gauge. | owes a bind-fraction gauge (CLAUDE.md FORMULA-FIRST): count of report ticks with n_live = 0 |

## 2. Why 6 s on the report tick with arrival-only revival produces the halving

### 2.1 The ProbeRtt window (corrects §6.6's "4 × MTU, not explained")

quinn-proto 0.11.14 `bbr/mod.rs:275` gives the window during ProbeRtt:

```
cwnd_ProbeRtt = max(0.75 · b̂ · RTT_min, 4 · MTU)        (PROBE_RTT_BASED_ON_BDP = true; calculate_min_window = 4·MTU)
```

- The formula is read from code. The decomposition below is a **fit**: leg 0's floors 5 701, 6 651 and 7 602 B
  equal 0.75 × 1 267 B/ms × 6, 7 and 8 ms.
  - That implies b̂ ≈ 10 Mbit/s, on a leg that `place-load-law.md` §8.2 has carrying 9 533 sym/s (about
    95 Mbit/s).
  - Why quinn's max-bandwidth filter reads about a tenth of the carried rate is not explained here. **This is an
    open defect, and the result rests on it.** At the true BDP (0.75 × about 98 Mbit/s × 6 ms) the ProbeRtt window
    would be w ≈ 37 datagrams, and S at the client's death would be about 2·10⁻⁴ instead of 0.05.
  - Leg 1 shows no near-mark stalls, and its floor entries are spread over all phases (`legfloor.out`).
- Leg 1's 5 400 B is the 4 × MTU clamp (MTU 1 350).
- At 1 253 B per datagram, that is w = 4–6 datagrams in flight. Round-1 near-mark floor entries
  (`legfloor2.out`): 5 701 B (4.5 datagrams) 24 %, about 6 650 B (5.3) about 40 %, about 7 600 B (6.1) about
  14 %. So w = 4 is the low end.
- **The long stalls go against (1 − q)^w.** 5 of the 8 round-1 near-mark stalls of ≥ 6 s sit at the 7 602 B
  floor, which only 10 % of entries reach. A larger window should make a covering run *less* likely; this is
  noted, not explained.
- ProbeRtt is entered on the 10 s min-RTT timer (`:212`). It lasts ≥ 200 ms plus a round start (`:245`), so it
  ends only on an acknowledgement.

### 2.2 The chain, with its times read off the trace (FW W 256 s209; s221 the same within 0.1 s)

| offset from the first lost datagram (40.444 s) | what | client→server datagrams lost so far |
|---|---|---|
| 0 – 16 ms | the rest of the floor window, plus two sent on the last acks | 4 |
| t₁(2ʲ − 1), t₁ = 47 ms: 0.063, 0.157, 0.345, 0.721, 1.473, 2.976, 5.982 s | client datagram pairs (PTO probes; what the first few small pairs carry is not decoded) | +2 each → 18 |
| 7.67 s (48.113 s) | the server's report tick: silent > 6 s → **server marks leg 0 dead**, stops its reports (F1) | 18 |
| 11.69 s (52.134 s) | the client's tick: last report (46.105 s) > 6 s old → **client marks leg 0 dead**, n_live = 1, C = W/2 | 18 |
| 11.994, 24.017 s | two more probe pairs, both lost | 22 |
| 30.0 s (70.45 s) | quinn idle close on leg 0 at the **server** (F3); the client PTOs again at 88.5 s | — |

**The 12.0 s and 14.0 s onset classes** (27 and 5 rows) are the two ends' tick phases. The server ticks at .113
and the client at .134. The client dies at the first tick at least 6 s after the server's last report, which
falls 12.0 or 14.0 s after the stall depending on where the last report sits. The 14 s class also needs the pair
at 11.99 s to be lost (n = 20).

### 2.3 Closed form (`leg-liveness/closed.py` → `closed.out`)

Per-datagram Gilbert-Elliott (`sim.rs` `Burst::GilbertElliott`, loss in Bad before the step). c8 leg 0:
stationary loss L = 0.0253 and mean run 6.3 (`sim_full_store.rs:54`), so

```
q = 1/6.3 = 0.1587          p = q·L/(1 − L) = 0.00412
```

A run that starts at a datagram of the floor window, while the sender is window-limited at the floor, outlasts
τ with probability

```
S(τ)  =  (1 − q)^(n(τ) − 1),     n(τ) = w + 2·m(τ),     m(τ) = ⌊log₂(τ/t₁ + 1)⌋
      ≈  S₀ · τ^(2·ln(1 − q)/ln 2)  =  S₀ · τ^(−0.499)
```

| symbol | provenance |
|---|---|
| q, p | the sim's declared link (`sim_full_store.rs:54`), from the stored c8 `[TRUTH]` (`full-store-holes.md`) |
| w = 4 | measured: 4 datagrams per round at the floor in both traced rows. It is the low end of round 1's floors (§2.1); at w = 5 and 6 the trace-based band is 23–58 and 20–48 (`closed.out`) |
| t₁ = 47 ms | measured: the probe offsets in `trace-excerpt.txt` fit t₁(2ʲ − 1) to ±16 ms; quinn's PTO base srtt + 4·rttvar + max_ack_delay (`paths.rs:325`, `connection/mod.rs:1895`) |
| 2 per round | quinn sends 2 loss probes per PTO (`connection/mod.rs:1657`) |

Per 10 s mark, a loss run starts during the floor phase with rate

```
a = N_f · p · (1 − L)          N_f = datagrams sent at the floor per ProbeRtt
λ_death = a · S(τ_d),    τ_d ∈ [11.7, 14] s → n = 18 or 20,   S = 0.0530 or 0.0375
```

**N_f is the one input not read from code.**
- Measured on the trace: about 40 (s221) and about 70 (s209) datagrams at the floor before the run, so
  a = 0.16–0.28.
- Both are truncated (counted only up to the run's start) and selected (both rows died), so they are a
  calibration, not a measurement of the typical floor episode.
- Fitted (one parameter) from the measured ≥ 1 s silence rate of the same rows (§3.2): a = 0.215 in round 2
  (N_f = 53) and 0.117 in round 1 (N_f = 29).
  - **This fit is not a prediction.** The ≥ 1 s count includes the death rows, so agreement with it is §3.2's
    shape check restated.
  - Rounds 1 and 2 run the same four base arms, so the lower start rate in round 1 is **unexplained**.
  - Like for like (near-mark ≥ 1 s silences): round 2 120/4 612 = 0.026, round 1 18/1 027 = 0.0175, a ratio
    of 1.5. The one-parameter fit for round 2 uses all 148 silences, which is why it reads 1.8.
  - With the fit, w cancels: the same 1 s count fixes the band at 37–52 for w = 4–6.

| set | marks | **calibrated on s209/s221** (a = 0.16–0.28, w = 4) | one-parameter fit (a fitted at 1 s) | observed |
|---|---|---|---|---|
| round 2, static W ≤ 448 (996 rows) | 4 612 | **28–68** (consistent) | 37–52 (a = 0.215) | **40** halvings (§6.6) |
| round 1, static W ≤ 448 (224 rows) | 1 027 | **6–15** (over-predicts; Poisson P(≤ 3) = 0.15 to 0.0002) | 5–6 (a = 0.117) | **3** halvings; 6 silences ≥ 12 s, 3 of them recovering at 12.7–14.3 s, just past the client's tick |

**Row counts.** §6.6's 288 round-1 rows include the W 2048 and dynamic cells. The 224 here are the static
W ≤ 448 rows; all 3 round-1 halvings are among them.

**Seeds cluster.** s209 carries 7 of the 40 halving rows, because rows of one seed share the loss stream wherever
their traffic matches. Rows are therefore not independent, and a Poisson band on rows is too narrow (§8.6 counts
seeds).

**Revival before the idle close.** After the client's death, one or two more pairs fall before quinn closes at
30 s:

```
P(never returns | death) = S(29.9 s)/S(τ_d) = 0.50–0.71
```

Observed: 26 of 40 halvings never return (0.65; `halving3.out`, some censored by the row's end).

## 3. Checks against the data

### 3.1 Datasets

- **Round 2:** 996 static rows, slim extract. `leg-liveness/silence.py` → `silence.out` and `long.out`.
  - Leg-0 silence is a run of ticks with leg 0's per-tick placement (`[C8CONV-S] p0:sp` delta) below 15 % of the
    row's upper-quartile delta, at t ≥ 6 s.
  - This is the scheduler's placement, not quinn's sends. In a dying row the scheduler places a trickle
    (≤ 77/tick against about 2 400) on the stalled leg until the client's death, so the gauge sees the stall from
    its first tick in most rows (FW W 256 s209: from 40.25 s), but from the death in a few (§3.4).
  - Censored: the silence reaches the row's end.
- **Round 1:** 224 static rows, full logs. `leg-liveness/stall_r1.py` → `stall_r1.out`.
  - The gauge is quinn's own cumulative sent count on leg 0 (`qlp=` second field) growing by ≤ 4 per tick while
    `qcwnd` sits at the floor: only PTO pairs leave.
  - This is the direct gauge of the blocked sender. Only near-mark counts are used: seed 101's start-up source
    stall (5.8 s) falls off-mark and stays in the all-rows column of `stall_r1.out`.
- **outage3 (`place-load-law.md` §9.1):** 928 goodput-valid round-2 rows, LATE source collapses with the window
  still full, so rows that already halved are excluded.

### 3.2 Shape: survival in τ (independent of N_f)

| τ | model S(τ)/S(1 s) (sim chain, `closed.out`) | round 2, all silences (148 at 1 s; 28 censored) | round 1, near-mark (18 at 1 s) | VM-like q = 0.5 |
|---|---|---|---|---|
| 2 s | 0.708 | 107 → 0.72 | 14 → 0.78 | 0.25 |
| 4 s | 0.501 | 81 → 0.55 | 10 → 0.56 | 0.063 |
| 6 s | 0.354 | 65 → 0.44 | 9 → 0.50 | 0.016 |
| 8 s | 0.354 | 52 → 0.35 | 9 → 0.50 | 0.016 |
| 12 s | 0.251 | 47 → 0.32 | 6 → 0.33 | 0.0039 |
| 14 s | 0.251 | 43 → 0.29 | 4 → 0.22 | 0.0039 |
| 20 s | 0.251 | 35 → 0.24 | 2 → 0.11 | 0.0039 |

- **The power law holds over 1–14 s in both datasets.** It is the per-datagram chain met by a sender whose
  attempts grow as log τ.
- **Censoring:** 28 of round 2's 148 silences reach the row's end (26 of the 35 at ≥ 20 s), so the long end of the
  round-2 column is mostly deaths that never returned. It reads the death, not the chain's survival.
- **The last column is the same law at netem's per-skb run of about 2.** It is steep (τ⁻²): a ≥ 12 s silence is
  about 250× rarer relative to a ≥ 1 s one.
  - The VM's stored rows show the floor state (10 ticks in 5 rows) and no "marking inactive" line.
  - That is not evidence of no death: those logs may not carry the warning (§6.6).

### 3.3 outage3's collapses are the same chain, recovering

- **Signature: mostly this chain.** outage3 counts 90 / 43 / 14 rows at ≥ 1 / 2 / 6 s. At ≥ 2 s, 33 have leg 0
  alone silent.
- **Durations: probably a threshold alias, not a miss.**
  - outage3 drops rows that halved, so the model must be conditioned on not dying.
  - A stall that recovers at the 5.98 s pair reads "≥ 6 s" on 0.25 s ticks, so outage3's ≥ 6 s is S at n = 16
    or 18, not 18 alone.
  - Conditioned on no death, the model then gives 0.23–0.41 for ≥ 6 s / ≥ 2 s (`closed.out`, alias lines).
  - Observed: 14/43 = 0.33, or 12/33 = 0.36 on the L0 signature alone. Inside the band.
  - outage3 also times a *source* collapse, not quinn's stall. So this is consistency, not a test of §2.3.
- **The death horizon does not reach them.** Rows that come back before the client's tick (FWX W 304 s203:
  silent about 6 s from about 41 s, `place-load-law.md` §8.1) never die, so the horizon does not act on them.
- **Their cost is the source collapse, not a death.** Stuck leg-0 symbols hold the window, so the source stops
  (M W 224 s202: both legs place 0 from 13.0 to 24.5 s, then leg 1 alone after the death). See §4.5.

### 3.4 Attribution of the "leg 1" rows (corrects §6.6's tally)

`lostpath3.py` takes the latest floor entry on either leg. Leg 1's floor (5 400 B) recurs during the collapse, so
the script prints leg 1 for rows whose stall is on leg 0. Read directly:

| row | leg-0 stall start | onset | gap |
|---|---|---|---|
| M W 224 s202 (round 2) | 10.5 s (p0 placement 2 495 → 57) | 24.0 s | 13.5 s |
| M W 256 s202 | 10.5 s | 24.0 s | 13.5 s |
| MW W 224 s210 | 30.5 s | 44.2 s | 13.7 s |
| FW W 256 s204 | 20.5 s (p0 ≈ 100/tick) | 32.2 s | 11.7 s |
| FWX W 288 s201 | 40.5 s | 52.0 s | 11.5 s |
| F W 320 s107 (round 1, quinn gauge) | 10.2 s | 24.2 s | 14.0 s |
| F W 384 s108 (round 1, quinn gauge) | 30.5 s | 44.2 s | 13.7 s |

**Corrected tally.**
- Round 2: 37 of 40 rows are leg-0 stalls at a 10 k + 0.2 s mark (27 + 5 + these 5).
- The 3 off the grid:
  - M W 320 s206 is a low-rate row with leg 0 near its floor throughout.
  - MWT60 W 448 s206 shows its stall at 24.8 s.
  - FWXT30 W 288 s206 has a source stall from t = 6 s.
- Round 1: 3 of 3 are leg-0 stalls.

## 4. The horizon, and a stalled live leg

### 4.1 Why the horizon alone cannot satisfy the sentence

A death horizon that bounds the false-death probability at ε on a leg whose sender is blocked needs

```
(1 − q̂)^(w + 2·m(H) − 1) ≤ ε   ⇒   H ≥ t₁ · (2^((ln ε/ln(1 − q̂) + 1 − w)/2) − 1)
```

| statistics | ε = 10⁻³ | ε = 10⁻⁶ |
|---|---|---|
| sim chain, q̂ = 1/6.3 | m = 19, H ≈ 6.8 h | m = 39, H ≈ 800 y |
| netem-like, q̂ = 0.5 (VM runs of about 2 skbs) | m = 4, H = 0.7 s | m = 9, H = 24 s |

(`closed.out`; H = t₁(2^m − 1), t₁ = 47 ms, w = 4.)

- **In the sim chain** no derived H below quinn's idle close is safe.
- **On netem-like statistics** a PTO-scaled horizon exists and is short: 0.7 s at ε = 10⁻³, 24 s at ε = 10⁻⁶.
  That is the "death horizon tied to the leg's RTT and loss-run statistics" the node asks for, at
  H_i = PTO_i·(2^(m_i) − 1).
- **Both cases still need rejoin attempts for an outage longer than 30 s (§8).**
- Doubling H (6 → 12 s) removes only 1 − S(24.1)/S(τ_d) = 29–50 % of the sim's deaths. Each death avoided turns
  into a longer full-window source collapse, which works against the sentence's second clause.

**Input honesty:** a horizon read from the leg's measured burst statistic must read b̂ frozen at the silence's
start. The estimator's mean burst reads about 10³ after an outage lump (ledger, model-defect-ge-after-outage), so
a live-read b̂ would make the law read its own outage.

### 4.2–4.4 (deleted)

The first proposal's re-dial, horizon-debt and store sections are deleted; git keeps them at `f139aaaf`. The
horizon's candidate replacements are now in §8.7, and the store's treatment of a dead leg in §8.6 (T4).

### 4.5 Not a liveness defect: a stalled live leg holds the store (recommend a separate node)

- **What it looks like:** in every chain row, the 11.7–14 s before the death, and the whole of a silence that
  recovers before it, have leg 0 live, its packets stuck, the store window full of their generations, and the
  source collapsed. That is outage3's class (90 / 43 / 14 rows at 1 / 2 / 6 s) and most of the goodput the
  halving rows lose before the halving.
- **Neither re-dial nor any horizon shortens it.** Only an earlier, cheap death (H on the PTO scale, which
  re-dial makes affordable) or placement that stops feeding a leg whose acknowledgements stopped can.
- That is a store or placement law question, with its own derivation (FORMULA-FIRST).

## 5, 6. (deleted)

The first proposal's tests, screen and paper text are deleted; git keeps them at `f139aaaf`. They are replaced by
§8.6 (tests and the screen, self-contained) and §8.8 (the paper paragraph).

## 8. The design (supersedes the first proposal)

The review of `f139aaaf` found three blockers in the first proposal and four gaps:
- **(a) Nothing revives a re-dialled leg.**
  - A fresh connection carries no backlog.
  - Reports, pings and placement go only to live legs (`report_tick_tx`, `schedule()`), and `Pong` is a no-op
    (`net/tasks/control_fastpath.rs:27`).
  - So nothing would reach `touch_path_at` at either end.
- **(b) "Replace the old connection" has no identity check.**
  - `accept()` checks only the symbol size (`io_owner.rs:1136–1146`).
  - Server certificate pinning is optional, and the client is not authenticated.
  - Any host that reaches the endpoint could displace a live leg.
- **(c) The session ends anyway.**
  - `all_connections_lost` ends the client (`net/mod.rs:1360`) once every path's connection is lost.
  - `conn_lost` is a `OnceLock` that is never cleared (`io_owner.rs:422`).
- **(d) Abandoning a "pending" attempt each tick never brings back a leg whose handshake takes longer than a tick.**
- **(e) The attempt period borrowed T_rep by analogy.**
- **(f) The screen spec had scoring and void errors.**

The review of `26338961` settled the open values (T_a = 2 s, T_end = the negotiated idle timeout), dropped the
probe-budget law (below), and added the deliberate close. The review of `ccb87ab8` dropped the srtt term from the
attempt limit (L = T_a), kept the server at one session per process, defined T_end as the negotiated idle timeout,
turned early data off and deferred address validation.

Every rule reads only per-leg liveness, connection state and declared constants: no δ, ρ, hint, path count or
RTT estimate.

### 8.1 The rules (formula first)

```
live_i(t)      ⇔  t − a_i(t) ≤ H                                        (unchanged; H = 6 s, ledger R10)
dead_i         ⇐  ¬live_i  ∨  lost_i(g_i)                                (lost: any loss or close of the current generation but PATH_REMOVED, SESSION_END; paper §5.12 calls dead_i attempt_i)
ended_i        ⇐  closed_i(g_i, PATH_REMOVED | SESSION_END)              (a deliberate close ends the leg: no death, no attempt; §8.4)
start_i(t)     ⇔  dead_i ∧ ¬ended_i ∧ dialler_i ∧ no attempt pending on i ∧ t − s_last,i ≥ T_a
abandon_j(t)   ⇔  t − max(s_j, r_j) ≥ T_a                                (s_j: start; r_j: last packet heard on attempt j, or none)
a_i            ←  max(a_i, t_read)   when an end reads a Handshake on leg i that passes ADR-0085's check
accept_i(c)    ⇔  proof(c) verifies against token_session ∧ path_id(c) = i   (a newer connection for leg i displaces a pending one)
end_client     ⇔  t − max_i a_i(t) > T_end                               (replaces all_connections_lost; the server keeps one session per process)
C              =  clamp(value, floor, max(|{i : live_i}|, 1) · knee)     (unchanged)
```

with

```
T_a     =  2 s                                     declared; also the attempt silence limit
T_end   =  the client's declared quic_idle_timeout           (fifth pass; quinn closes at min of both ends' values, RFC 9000 §10.1)
T_back  ≤  T_a + 2 · RTT_i                         valid while RTT_i < T_a
B_dead  =  1 200 B · (1 + 2·⌊log₂(T_a/PTO₀ + 1)⌋) / T_a  =  1 800 B/s      long-run client bytes per dead-leg second
```

| symbol | provenance |
|---|---|
| T_a = 2 s | **Declared by the coordinator** under the owner's delegation, with Fable review (2026-12-03). Its cost is a consequence, scored by P8 (§8.6). An attempt hears a reply only if the leg's RTT < T_a, so that is the bound's range of validity, pinned by T9. |
| T_end | **Declared by the coordinator** under the owner's delegation, with Fable review (2026-12-03): the negotiated QUIC idle timeout, the minimum of the two ends' `max_idle_timeout` (RFC 9000 §10.1). Each end sets its own from `QUIC_IDLE_TIMEOUT` (`transport/quic.rs:224`, today a constant), made a config option with today's 30 s default. Quinn closes the old connection at the same value, so the connection and the session expire together. Tests set 120 s at both ends through the option, not through a seam. |
| PTO₀ ≈ 1.0 s | quinn: initial RTT 333 ms (`config/transport.rs:373`), rttvar 333/2 (`paths.rs:301`), so PTO = 333 + 4·166.5 ≈ 999 ms, then doubling; 2 probes per PTO (`connection/mod.rs:1657`) |
| 1 200 B | RFC 9000 §14.1, a client Initial is padded to ≥ 1 200 B |
| 2·RTT^post | QUIC handshake (1 RTT) plus the raptorpath Handshake exchange (1 RTT) |
| g_i | connection generation of leg i: `conn_lost` and the close kind become per generation |
| token_session, proof | ADR-0085 (Proposed): HMAC of the token over the new connection's TLS exporter |

**Why the period is declared, not derived.** The second pass derived T_a = B_att(L)/β from a declared byte
budget β. That law does not work: B_att(L)/L is a sawtooth in L (quinn's PTO steps), so a given β has several
solutions (four at β = 1 200 B/s), T_a = 3 s gives 2 000 B/s, not 1 200, and L_i = max(T_a, …) made T_a depend on
itself. The period is declared, and the byte rate is reported against the bound it implies.

*Superseded in part (2026-12-08, `leg-rejoin-owner-loop.md` §3.9, paper §5.12): an abandoned attempt also sends a
padded close-only Initial at its release, so the cold-start cost was 4 datagrams per attempt, 2 400 B/s; and PTO₀
now comes from the leg (3·rtt0), so B_dead = 1 200 B·(2 + 2·⌊log₂(T_a/PTO₀ + 1)⌋)/T_a, measured by `[RJ]` `hs_tx`.*

**What it costs.** An attempt that hears nothing sends an Initial at 0 and two at quinn's first PTO (about 1.0 s),
then is abandoned at 2 s: 3 600 B per 2 s. So B_dead = 1 800 B/s on any leg: 14.4 kbit/s, 0.014 % of the 100 Mbit/s leg 0. The
server's replies to an unvalidated address are bounded by quinn's anti-amplification at 3× the bytes received:
≤ 5 400 B/s server to client at c8 while attempts go unanswered. The attempt that completes also costs one full
handshake each way (about 4–6 kB, an estimate from the first pass, not measured; the screen allows 6 000 B per
completed rejoin and reports the real size), and once the client's address is validated the 3× limit no longer
applies to it. These are long-run rates: the first attempt starts at the death, so over a short dwell d the
client sends 3 600 B · ⌈d/T_a⌉, which is above 1 800·d (2 400 B/s at d = 1.5 s).

**A cheaper later option (not this round).** Abandoning an attempt before quinn's first PTO sends one Initial per
attempt (600 B/s at T_a = 2 s). It needs a limit below PTO₀, so quinn's `initial_rtt` must be set explicitly for the
attempt rather than left at the 333 ms default; otherwise the limit is tied to a quinn constant.

**One attempt at a time.** There is no overlap: a new attempt starts only when none is pending and T_a has passed
since the last start, so attempts start every T_a while nothing is heard. An attempt that hears a packet keeps
running while the peer keeps answering; one that then stalls mid-handshake is abandoned T_a after the last packet
it heard (`max(s_j, r_j)` above), so a stalled handshake cannot hold the slot.

**Why no RTT term.** The third pass made the limit max(T_a, 4·srtt^pre), with srtt frozen at the death, to cover
legs whose RTT exceeds T_a. That added a clamp that binds on every measured row, a margin with no provenance and a
frozen-estimator input, for legs no deployment runs (RTT ≥ 2 s). It is dropped: the bound is stated as valid while
RTT < T_a, and T9 pins the edge. With it the question of where the frozen srtt is read is moot.

**The server's pending slot follows the client's clock.** The server keeps one pending rejoin handshake per leg
(ADR-0085), and a newer connection for the same leg displaces it. Without that, a server→client outage (T7) would
break the bound: the server hears the attempt's Initials at about s + 1 s, the client hears nothing and abandons at
s + 2 s, and the next attempt would find the slot still held until about s + 3 s. The client also closes an
abandoned attempt (code ABANDONED); that close is best effort, since it is usually lost in the outage itself. If
it does arrive on the server's current generation (an attempt the server had already accepted), it is a death. On a
leg that reorders, a delayed Initial of an abandoned attempt can displace the newer attempt once, which costs one
more T_a; on a FIFO leg it arrives first and is displaced in turn.

**T_back.** Let t_e be the moment leg i can carry data both ways. An attempt pending at t_e is abandoned by
t_e + T_a (or hears its retried Initial sooner), and the next starts by t_e + T_a. Its Initial is answered after
RTT < T_a, the QUIC handshake completes, and each end reads the other's Handshake within 2·RTT. That read is an
arrival (§8.2), so both ends are live by t_e + T_a + 2·RTT. At c8 that is 2.02 s.

**Return time per side (accept-first).** The leg's two ends do not die together. The end that dies first stops
sending on the leg (a dead leg gets no placement), so the other end's last arrival is the first end's verdict
time and its own verdict follows H later (plus the phase of its report tick). Only the client dials, so:

```
d_dial    ≤  T_a + 2·RTT_i                      the client: its verdict to its revival (T_back), median 2 attempts
d_accept  ≈  H + δ_tick + 2·RTT_i               the server, when it died first: its verdict to the client's first completed attempt
          0 ≤ δ_tick < T_rep                    the phase between the two ends' report ticks
```

At c8 (RTT 87 ms) d_accept ≈ 6.2 s and d_dial ≈ 1.75-4 s. A pooled median over both ends' deaths is a mixture of the
two clusters and is not a prediction of either; a screen reads the two sides separately. The measured sim rows
agree: every client death is 6.02 s after the server's death on the same leg. The extra H is accepted for this round
(decision, 2026-12-03: no wire signal tells the dialler earlier); the owner may buy it down later with a
SESSION-token-bound "I am dead" datagram, which is a wire change and not this round's. The `[LIVE]` cadence is 2 s
(it samples a leg's death and revival to the tick), so a dwell read from it carries up to one tick of quantization at
each end.

**In the sim chain** an attempt of T_a = 2 s is s = 3 chain steps (the three Initials). The first step into a
running run is always lost, so P(dead after k attempts) = (1 − q)^(3k − 1): a median of 2 attempts (4 s).

### 8.2 (a) The revival source: any verified Handshake read is an arrival

- **The rule has no rejoin-versus-initial branch.** An end that reads a Handshake on leg i that passes ADR-0085's
  check stamps a_i ← max(a_i, t_read):
  - the server's read proves client to server works at t_read;
  - the client's read proves server to client works at t_read.
  - That is what an arrival means today (peer → me), so the existing revival runs: active, Copa reset, in-flight
    zeroed.
- **It must be the verified read.** An unverified Handshake would let any host that reaches the endpoint revive a
  dead leg (raising the store cap onto a leg that cannot carry data) and hold the session open past T_end. Proof
  first, stamp second; a refused Handshake touches nothing (T10).
- **At the session's first Handshake the stamp is a no-op.** The path's `last_report` is seeded to `now` when the
  path is added (`scheduler/path.rs:138`), after the Handshake was read, and `touch_path_at` only moves forward
  (`scheduler/mod.rs:398`). So rows without a death stay byte-identical (the screen's identity witness).
  **Correction (`leg-rejoin-owner-loop.md` §5.3):** true for runtime paths only. Initial paths are added to the
  scheduler before their handshake (`net/mod.rs:749–763`), so the first verified read moves `last_report` forward
  by the handshake's wait; harmless wherever an arrival precedes the first dead-path check.
- **After the revival, the existing rules carry it.** Reports, pings and placement resume on the now-live leg. No
  new message type, no Ping on the new connection.

### 8.3 (b) Identity: a rejoin is accepted only with proof of the session's token

ADR-0085 (Proposed), `docs/adr/0085-leg-rejoin-session-binding.md`:
- The server draws a 128-bit token from the OS CSPRNG when it accepts the session's first path, and returns it in
  that Handshake. The token is never sent again.
- A later Handshake carries a proof instead: HMAC-SHA256 keyed by the token over the new connection's TLS exporter
  (RFC 5705 / RFC 8446 §7.5; quinn's `Connection::export_keying_material`), with the direction and `path_id` in
  the context. The server answers with its own proof, so the client's read is verified too.
- Compares are constant-time. The server's `max_early_data_size` is set to 0, so 0-RTT is refused at the TLS
  layer (quinn's default server config accepts early data, and `sim.rs:815` mirrors that default; both change).
  One pending rejoin per leg at the server: a newer connection for the leg displaces it, and it is released on a
  failed proof or T_a after the last packet heard on it.
- Address validation (quinn's `Incoming::retry`) is deferred and named in the ADR as the available hardening.
- Wire change in its own `PROTOCOL_VERSION` bump, independent of ADR-0084 (frozen): main's version + 1 at merge,
  v11 if it lands first (ADR-0085, Protocol version). The ADR states the unpinned-mode exposure.

### 8.4 (c) Session end, deliberate close and the outage kinds

- **A lost connection is a death and starts attempts, not the session's end.** `conn_lost` becomes per generation
  and records the error variant, not a string (`set_conn_lost`, `io_owner.rs:469`).
- **The client ends the session when no leg has had an arrival for T_end**, its own declared idle timeout,
  checked on the report tick. This replaces `all_connections_lost`.
- **The server keeps today's behaviour:** one session per process. It never frees a session for a new
  unauthenticated client, so a restarted client stays refused, as today (T13).
- **A deliberate close ends a leg; every other loss or close of the current generation means death.**
  - The deliberate closes are a path removal (`conn.close(b"path removed")`, `io_owner.rs:1530`) and the end of a
    transfer (`ControlMessage::Shutdown`, sent at `net/mod.rs:3090`, only logged at `control_msg.rs:119`).
  - Today every close uses application code 0 (`io_owner.rs:852`), and `Shutdown` is an unreliable datagram. So
    the rule keys on the QUIC close the peer receives, with distinct application codes: PATH_REMOVED ends leg i;
    SESSION_END ends every leg at both ends; the client ends, the server stays up and refuses new sessions.
  - The rule applies to the leg's **current generation** g_i only. A close of a superseded generation (the server
    closing g after accepting g + 1, code REPLACED) is ignored. A close of an attempt (code REFUSED: a wrong
    proof, or a restarted server with no session) abandons that attempt and nothing else; attempts go on until
    T_end.
  - **If the close frame is lost**, the peer hears silence: the leg dies at H, its attempts get no answer or a
    REFUSED, and the client ends at T_end. The fallback is bounded by T_end.
- Rules per outage kind (leg 0, N = 1, outage of length D ending at t_e):

| kind | who dies, when | attempts | back at |
|---|---|---|---|
| client→server only | server at H + (0–2) s; client 4–8 s later (F1) | client Initials lost until t_e | ≤ t_e + T_a + 2·RTT |
| server→client only | client at H (no reports); server about H after the client stops placing | Initials reach the server; its replies (≤ 3× the bytes received) are lost, so each attempt is abandoned at T_a with nothing heard | the same |
| two-way | both, at H and about H + T_rep | all lost until t_e | the same |

At N = 1 the session survives iff D + T_a + 2·RTT < T_end (measured from the last arrival). At the default
T_end = 30 s an outage longer than about 28 s still ends an N = 1 session, now cleanly and at a known time; at
N ≥ 2 the other leg's arrivals keep the session alive, so any outage of one leg is bounded by T_back.

### 8.5 (d), (e) Abandonment and the period

Both are now in §8.1: one attempt at a time; abandonment T_a after the last packet heard (or the start); a
declared T_a with its cost as a scored consequence, valid while RTT < T_a.

### 8.6 Tests (red first, absolute) and the screen

**Seams (sim-only, test-seams):**
- a per-leg, per-direction, time-keyed blackout (client→server, server→client or both, from t_b for D);
- a per-leg RTT override (for the edge row T9);
- the `[LIVE]` line per tick per leg: active, age, deaths, revivals, attempts started, abandoned and completed,
  refusals, rejoin bytes per direction, connection generation, the last close kind, and an `evicted_at_death`
  counter.

T_end is set through its config option at both ends (§8.1), not a seam. The option lands on main first, by itself, with no
behaviour change at its 30 s default. "Red on main" below means main with that option.

**Blackouts start at t_b = 20 s,** after LATE begins, so the src = 0-before-6 s void cannot take them.

**Main identity:** a main arm built with the seams and `[LIVE]` must print client `[DIAG]` lines byte-identical
to plain main on rows with no blackout; the seams only print.

Leg 0 throughout is the c8 leg 0 shape with no GE loss (t₁ = 47 ms); assertions read `[LIVE]` and `[DIAG]`.

| id | N | event | assertion | red on main / guards against |
|---|---|---|---|---|
| T1 | 1 | client→server D = 40 s, T_end = 120 s | the transfer completes and its bytes are exact; leg 0 live at both ends ≤ T_a + 2·RTT + one tick (2.3 s) after t_e | back only at quinn's next PTO after t_e (48.1 s after the stall: 8.1 s late) |
| T1b | 1 | the same with the default T_end = 30 s | the client ends with "no arrival for T_end" within one report tick after its last arrival + 30 s; no attempt after that; the server keeps its session | pins the clean end |
| T2 | 1 | client→server, D from t₁ so that quinn's next PTO lands ≥ 5 s after t_e; default T_end | the T1 bound | late PTO |
| T3 | 2 | client→server D = 40 s on leg 0, default T_end | leg 0 back within the bound; C back at W one tick later; leg 1 carries the transfer meanwhile | idle close; C stays at W/2 |
| T4 | 2 | client→server D = 20 s on leg 0, ρ = 1 | **a death evicts nothing** (below): `evicted_at_death` = 0, and the transfer's bytes are exact; attempts ≤ ⌈(t_e − t_death)/T_a⌉ + 1 on leg 0, 0 on leg 1; client rejoin bytes ≤ 3 600 B · ⌈(t_e − t_death)/T_a + 1⌉ + 6 000 B (three Initials per attempt that hears nothing, plus one completed handshake) | the store half passes on main and pins it; the attempt half is red (no attempts) |
| T5 | 1, 2 | D = 3 s (below H) | no death, no attempt; `[DIAG]` byte-identical to main | identity guard |
| T6 | 2 | unit, no sim | after a silence > H on one path: exactly that path starts attempts; a verified Handshake read touches it and stops them; a refused proof leaves the old connection and liveness untouched. At N = 1 the same, with the `max(·,1)` bind counted | no trigger, no touch |
| T7 | 1 | server→client D = 40 s, T_end = 120 s | as T1 | as T1 |
| T8 | 1 | two-way D = 40 s, T_end = 120 s | as T1 | as T1 |
| T9 | 2 | leg 0's RTT set to 2.5 s (> T_a) at the outage's end, client→server D = 40 s | leg 0 stays dead: every attempt abandoned with nothing heard, one pending at a time, ≤ 1 800 B/s; the session lives on leg 1 | pins the bound's edge (valid while RTT < T_a) |
| T10 | 2 | a second client with the right symbol size and a wrong, zero or replayed proof dials leg 0's endpoint mid-transfer | refused (REFUSED close); leg 0's connection, liveness and goodput unchanged; refusal counted; a replayed proof from another connection fails (exporter binding) | guards against "replace on any new connection" |
| T11 | 2, 1 | N = 2: the client removes leg 0 through the path API mid-transfer. N = 1: the transfer ends normally | N = 2: the server ends leg 0 at once (PATH_REMOVED), with no death and no attempt; leg 1 carries on. N = 1: the client ends at the SESSION_END close, not T_end later; the server ends every leg (no death), stays up and refuses a later zero-proof client; no attempt | guards against re-dialling a removed leg or a finished session |
| T13 | 1 | the client process is killed mid-transfer; a new client (zero token) is started 5 s later, and another at the killed client's last arrival + T_end + 2 s | both are refused (REFUSED) and exit: the server keeps one session per process, as today. Nothing re-dials on a fresh client's behalf | pins today's behaviour: the server never hands its session to an unauthenticated client |

**Correction, 2026-12-03 (commit 3 sim, `raptorpath/tests/sim_rejoin.rs`): which rows are red on main.**
- The table's "red on main" for T1, T2, T7 and T8 (N = 1) does not hold. On main the engine keeps sending
  on a sole dead leg, so the first datagram after the outage is an arrival: for outages of 30 to 50 s the leg is
  back 20 to 67 ms after the outage ends (client about 67 ms, server about 20 ms), not at quinn's next PTO.
  T1, T2, T7 and T8 are therefore green guards, to keep passing once rejoin lands. They are not defect tests.
- The N = 1 red rows are T1b (the clean end at T_end) and T11 (the normal end is not a death at the server).
- At N = 2 the dead leg gets nothing (the scheduler sends only on the live leg) and never returns on main:
  T3 is red, as designed.
- T7 (server to client): the server never dies, because it keeps hearing the client's acks on the leg. Only the
  client dies and returns, so T7 asserts the client's side alone.
- T3's "cap back at W one tick after the return" is written but unproven: the leg never returns on main, so the
  test is red at the earlier assertion.

**What a death does to the store (T4's one outcome).**
- A death clears `active` and the stats flag, nothing else (`scheduler/mod.rs:419–430`,
  `net/tasks/report.rs:161–166`).
- The store is pruned only on the cumulative ack: "The sent-data store is drained by acks only — this is the
  whole retention contract" (`sender_phases.rs:1415–1417`).
- `win=` in `[DIAG]` is not the raw store length. With `RWM_STORE_SACK_RELEASE` on (the default,
  `net/mod.rs:1096`), diag's `store_len` is outstanding = retained − SACK-released (`net/mod.rs:2307–2314`). It
  is the raw length only with the gate off.
- So at the onset the cap falls to one pool (C = W/2), TUN reads pause until outstanding < C, and leg 1's acks and
  SACK releases drain it: at about 2 000 sym/s the 128-symbol drop fits one 250 ms tick (s209: 256/256 at 52.0 s,
  128/128 at 52.2 s). The symbols placed on leg 0 stay retained until acked.
- T4 asserts that outcome at ρ = 1. The repair route for leg 0's lost symbols is not asserted, only that they are
  delivered (exact bytes).
- **The cap's statement is ρ = 1 only.** The pooled cap is read only through `tx_paused = reliable && (store_len ≥ C ∨ …)`
  (`net/mod.rs:2477`, in `run_window_sender`). That is an existing ρ-selected branch, counted in
  `rho_deny_list.rs`'s pinned ceiling for `run_window_sender` (14 sites; which of its labels covers this one is
  not checked here). It is existing debt, not new design. At ρ < 1 a dead leg's store cost is whatever the evicting store does;
  it is not derived.

**Off-Bulk stage:** T3 and T7 also run at Realtime (ρ = 0.99, a named point). The execution witness is repair
slots sent on leg 1 during the outage, which is non-zero; the dead leg's store at ρ < 1 is reported, not
predicted.

**Deny-list:** `rho_deny_list.rs` already walks all of `src` and covers ρ comparisons only. Hint and δ
comparisons in the engine have no test (CLAUDE.md); this design adds none.

**Screen (registered before any row).**
- **Cells:** c8 sim as round 2 (`rows.sh`), static store; arm FW (`RWM_TEST_PLACE_WIN=152.6,95.4`) at
  W ∈ {256, 272, 288, 304}, where round 2's incidence was highest.
- **Seeds:** 301–350 (fresh: not 101–112, 201–224 or 42). 200 rows per binary.
- **Binaries:** main at the candidate's base, main with the seams, and the candidate. A row whose binary sha is
  not its arm's is void.
- **Scenario rows:** T1–T11 and T13's sim scenarios on the c8 cell at seeds 301–305, 10 rows per binary each where the
  scenario has a main arm.
- **Witnesses** (a failing row is VOID): `[LIVE]` on every tick; the candidate shows ≥ 1 attempt in every row
  with a death and 0 in rows without one.
- **Reads before any void:** P2–P4 and P8 are read from `[LIVE]` on every row, *before* the NO_DATA void. Death
  rows are the ones that reach the 120 s limit: 17 of round 2's censored silences end at 120 s. NO_DATA
  (`[FS] outcome` ≠ client_ok, or the 120 s limit) voids only P7.
- **Void, applied blind:** a source stall `src = 0` for ≥ 2 s starting before t = 6 s (the seed-101 class). The
  halving is the readout, not a void.

| id | readout | main | candidate | scored |
|---|---|---|---|---|
| P1 | candidate rows byte-identical to main up to the first death; rows with no death identical throughout | — | 200 / 200 | witness: any failure aborts |
| P2 | rows with a death; also seeds with ≥ 1 death row (seeds are the independent unit) | **6–19 rows**: the low side is the calibrated closed form (0.028–0.069 per row → 6–14), the high side round 2's rate on this cell (FW, W 256–304: 5 of 52 rows → 19 per 200). Seeds 3–15 of 50 | the same rows (identical up to the death) | main outside 6–19: the calibration is REFUTED at this cell. Round 1 says it may over-predict, so a low count is the registered risk. |
| P3 | share of deaths that never return, counting deaths with ≥ 30 s of row left (the rest censored); seeds reported | 0.50–0.71 per death (round 2: 0.65) | ≤ 0.10 | one-sided 95 % Clopper–Pearson bounds, n = deaths. Candidate HOLDS if its upper bound < 0.50 (it separates from main's band; 0 of 6 gives 0.39); REFUTED if its lower bound > 0.10; else NOT SHOWN. Main REFUTES the closed form if its upper bound < 0.50 or its lower bound > 0.71. Deaths of one seed share a loss stream, so these bounds are too narrow; the seed counts are reported beside them, and a main refutation carried by one seed is read as NOT SHOWN. At these counts "≤ 0.10" itself cannot be shown (0 of 10 still allows 0.26). n < 5 deaths: NOT SHOWN. |
| P4 | median dead dwell (death to revival) | ≥ 12 s or censored | ≤ 4 s (2 attempts, §8.1) | REFUTED above 6 s; ≥ 5 deaths, else NOT SHOWN. **Read per side from 2026-12-03** (§8.1 "Return time per side"): the registered 4 s is the dialling end's `d_dial`; the accepting end's is `H + δ_tick + 2·RTT` ≈ 6.2 s. The pooled median above was registered before that derivation and is scored as registered (REFUTED), with the per-side numbers beside it |
| P5, P6 | scenario rows T1–T3, T7, T8 (c8): revival after t_e | late (next PTO) or never | ≤ 2.3 s | REFUTED on any row above; ≥ 3 rows, else NOT SHOWN |
| P7 | harm: LATE goodput, paired by (W, seed), on death rows | — | ≥ main's in at least half the pairs, median paired change ≥ −5 % | REFUTED otherwise; ≥ 5 pairs, else NOT SHOWN |
| P8 | rejoin bytes per dead-leg episode (dwell d, from death to revival or row end), c8 rows (L = T_a) | — | client→server ≤ 3 600 B · ⌈d/T_a⌉ + 6 000 B per completed rejoin (long run 1 800 B/s) and ≥ 1 200 B per attempt started (read from the sim trace for attempts that never reach 1-RTT); server→client before the address is validated ≤ 3× the client bytes received (anti-amplification), and reported in full | REFUTED if the client bound is exceeded on any row; the server's total is reported |

**Scoring:** HOLDS when every scored prediction holds; REFUTED when any is refuted; otherwise NOT SHOWN, naming
the predictions short of their minimum count. Main-arm outcomes (P2, P3) score the closed form, independently of
the candidate.

**Abort:** any identity failure (main + seams against main, or the candidate against main before the first death)
means something else changed. Stop and diagnose; no score.

**Budget:** host sim only, about 450 rows. No VM: on the VM the chain's survival is τ⁻², so deaths are about 100×
rarer, and a VM guard would need the time-keyed outage (netem) instead. That is a later stage, under the off-Bulk
guard rules.

### 8.7 What blocks building, and what stays debt

- **Owner:** acceptance of ADR-0085 (wire change in its own bump, not gated on ADR-0084).
- **Paper first:** §8.8 lands in the paper before any code (FORMULA-FIRST). Done: paper §5.12.
- **Engine code, not existing machinery:**
  - The path owner must return to its connect/accept loop for a new generation without dropping the path's view,
    queues or readers. Today it holds one connection for life (`io_owner.rs:1089`, `:1137`, `:1314`). It needs
    its own short design review.
  - `conn_lost` becomes per generation and records the close kind; closes get distinct application codes.
  - `all_connections_lost` is replaced by the client's T_end rule; `QUIC_IDLE_TIMEOUT` becomes a config option
    (first, alone); the server's `max_early_data_size` is set to 0 (`transport/quic.rs` and `sim.rs:815`).
- **The sim screen's natural-GE part rests on the open b̂ defect (§2.1).** If quinn's ProbeRtt window is fixed
  first, the natural chain nearly vanishes, and only the scenario rows test the design. Decide the order before
  registering the screen.
- **The horizon stays debt (ledger R10).** H = 6 s stays, so every row is identical to main up to its first
  death. Two candidate replacements, neither ready:
  - **ε-bounded**, where the leg's statistics allow one: H_i = PTO_i·(2^(m_i) − 1), with
    m_i = ⌈(ln ε/ln(1 − 1/b̂_i) + 1 − w_i)/2⌉ and b̂_i frozen at silence onset (§4.1 table).
  - **Cost-priced**, which also covers legs where no ε-bounded H exists below the idle close. With rejoin a false
    death costs at most T_back:

```
H_i  =  argmin_H  [ P_false(H) · T_back · r_i   +   P_true · H · c_hold,i ]
P_false(H) = a_i · S_i(H)   (§2.3, b̂ frozen at silence onset),   c_hold,i = the store held by a stalled leg per second (§4.5)
```

  Its inputs (c_hold above all) are not measured, so it does not ship before they are.

### 8.8 The paper paragraph (landed as paper §5.12, "Leg liveness", with its formula block and provenance tables; FORMULA-FIRST: before any code)

> **Leg liveness.** Leg i is live while its last arrival is younger than H. A leg with no arrival for H, or whose
> transport connection times out, is reset or fails, is dead; a leg its peer closes deliberately is ended, not
> dead. The store's ceiling counts live legs on the reliable branch (§11.3); what a dead leg costs the store at
> ρ < 1 is not derived. The dialling end of a dead leg keeps one rejoin attempt pending at a time and starts one
> every T_a (declared, 2 s); an attempt is dropped T_a after the last packet it heard. Any Handshake read whose
> proof of the session's token verifies is an arrival, and a Handshake crosses the leg in both directions, so a
> leg that can carry data again is live at both ends within T_a + 2·RTT_i, valid while RTT_i < T_a. The client
> gives up when no leg has had an arrival for T_end, the negotiated transport idle timeout (30 s by default).
>
> The death horizon is not derived (H = 6 s; ledger R10). A loss run that takes a congestion-blocked sender's
> window leaves it only the transport's doubling probe timeouts, so a silence's evidence grows as log τ. Its
> survival then falls as τ^(2·ln(1−q)/ln 2): τ^(−1/2) at a per-datagram run of 6.3, τ⁻² at a per-skb run of 2.
> An ε-bounded horizon H = PTO·(2^m − 1), with m = ⌈(ln ε/ln(1 − q̂) + 1 − w)/2⌉, exists below the transport's
> idle timeout only for short runs. Rejoin is what makes a false death cheap.

### 8.9 Readiness

**Not ready to build.**
- Every blocker the two reviews raised has an answer on paper: revival (§8.2), identity (§8.3, ADR-0085), session
  end and deliberate close (§8.4), abandonment and period (§8.1), RTT range (valid while RTT < T_a, T9).
- Building still needs:
  - ADR-0085 accepted;
  - the paper paragraph (§8.8) landed first: done, paper §5.12;
  - a short design review of the path owner's reconnect loop (new transport code): designed in
    `leg-rejoin-owner-loop.md`, review pending.
- The coordinator's reading (2026-12-03): the doc and ADR merge (Proposed); build-ready once those three are done.
- The order relative to the b̂ defect affects the screen, not the build.

## 7. Files (`leg-liveness/`)

| file | what |
|---|---|
| `closed.py` → `closed.out` | the closed form (§2.3, §4.1) |
| `silence.py` → `silence.out`, `long.out` (V=1) | round-2 leg-0 silence survival from the slim extract (§3) |
| `stall_r1.py` → `stall_r1.out` | round-1 leg-0 quinn-stall survival from the full logs (§3) |
| `legfloor.py` → `legfloor.out`, `legfloor2.py` → `legfloor2.out` | reviewer's (Fable) floor census: per leg, floor entries, phases and values; per floor value, near-mark entries and stalls ≥ 6 s (§2.1). Run on the round-1 full logs `reg-rows-{F,FW,M,MW}` |
