# leg-liveness: when a leg is dead, how it comes back, and what it costs the store (derivation, formula first; 2026-12-03)

Roadmap node `rec-defect-leg-no-redial`. Host-side derivation: no engine code, no VM. Inputs:
`sim-c8-honest-inputs.md` §6.6 (the halving chain, `trace-excerpt.txt`), `full-store-holes.md` §5 (the first
lost-leg rows), `place-load-law.md` §8.1 and §9.1 (`outage3.out`: source collapses with the window full), the
round-1 full logs (`reg-rows-*.tgz`) and the round-2 slim extract (`r2-extract.txz`). Scripts and outputs are in
`leg-liveness/`.

## 0. Summary

**Status (second pass, after review of `f139aaaf`).** The verdict and the engine facts F1–F3 stand. The first
proposal (§1.2, §4.2–§4.4, §5, §6) is **superseded by §8**, the second design pass, and kept for the record.
**§8 is not ready to build:** it needs one owner decision (§8.7) and the acceptance of the session-binding ADR
(`docs/adr/0085-leg-rejoin-session-binding.md`, Proposed).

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
    not an independent test.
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
- **Either way, outages longer than 30 s need a re-dial:** a source of attempts that grows linearly in time.
- **First proposal (superseded by §8).** One mechanism and no new constant:
  - Each report tick (the existing 2 s cadence, which already runs the dead-path check), a leg that is dead at the
    dialling end gets a fresh QUIC connection on its own endpoint and path id. Any earlier attempt still
    pending is abandoned, so attempts stay one per tick rather than backing off.
  - The accepting end takes a new connection on the leg's endpoint as the same path, replacing the old one.
  - Revival stays as it is (the first arrival).
  - The store cap rule stays as it is (C counts live legs), so a dead leg stops costing store, and the re-dial
    bounds how long it stays dead.
  - The 6 s horizon stays for this candidate, so every row is identical to main up to its first death. It is
    recorded as ledger debt with the formula that would replace it (§4.3).
- **Cost (corrected in §8):** ≤ 1 200 B/s per dead leg (two Initials per 2 s attempt), about 9.6 kbit/s or 0.01 %
  of the 100 Mbit/s leg 0, which is the one that dies; zero on live legs.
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
| H = 6 s | **none**: `DEAD_PATH_TIMEOUT` (`net/mod.rs:500`) has a doc line and no derivation. Paper §5 (`fec-arq-model.md`:1593) cites it as "6 s without a `PathReport`", which is also inexact: data arrivals touch too. No ledger row (`law-ledger.yaml` has no `DEAD_PATH`, `REPORT_INTERVAL` or `QUIC_IDLE` entry). |
| T_rep = 2 s | `REPORT_INTERVAL` (`net/mod.rs:191`), "RTCP-style": cited by analogy, not derived. |
| reports and pings on live legs only | `report_tick_tx` (`net/tasks/report.rs`, `sched.live_paths()`) |
| revival | `Scheduler::touch_path_at` (`scheduler/mod.rs:396`) |
| idle close 30 s | `QUIC_IDLE_TIMEOUT` (`transport/quic.rs:224`) |
| `max(·, 1)` | a clamp, with no bind gauge (§1.4) |

Three engine facts follow from the code, independently of any link model:
- **(F1) Death propagates.** An end that marks leg i dead stops sending its `PathReport` and `Ping` on i. The
  peer's arrivals on i stop, so the peer marks i dead H + (0–2) s later even if its own direction works. In s209
  the server marks leg 0 dead at 48.1 s because client-to-server is silent, and the client follows at 52.1 s
  although server-to-client delivers every packet.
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

### 1.2 The proposed rule (formula first) — SUPERSEDED by §8

```
live_i(t)   ⇔  t − a_i(t) ≤ H                                   (unchanged)
redial_i(t_k) ⇔  ¬live_i(t_k)  ∧  dialler_i,   t_k = t₀ + k·T_rep      (new; abandons the attempt of t_(k−1) if pending)
accept_i    ⇔  a new connection arrives on leg i's endpoint  ∧  ¬dialler_i   (new: it replaces the old connection,
                                                                              lost or not)
revive_i    ⇔  an arrival on a dead leg i                        (unchanged)
C           =  clamp(value, floor, max(|{i : live_i}|, 1) · knee)   (unchanged)
```

**Why an attempt lives one tick.** A quinn connect retransmits its own Initial on its own doubling PTO (initial
RTT 333 ms, so about 1 s, then 2 s, …) until the 30 s idle timeout. If the rule waited for an attempt to finish,
it would bring back the log-τ attempt count it exists to escape. Abandoning a pending attempt at the next tick
keeps one fresh Initial per T_rep, plus at most one quinn retry within it (s ∈ {1, 2} datagrams per attempt).

Re-dial time after the leg can carry data again, for an attempt that is delivered with probability π per attempt:

```
T_back  ≤  T_rep · G(π) + T_hs,      G(π) ~ Geometric(π),  E[T_back] = T_rep/π + T_hs
T_hs    =  one handshake ≈ 1·RTT_i (+ quinn's initial PTO on a lost Initial)
```

In the sim chain the first attempt into a still-running run is always lost, because loss is decided by the state
before the step:

```
P(dead after k attempts) = (1 − q)^(k·s − 1)
```

The probe cost per dead leg, client to server:

```
B_probe  ≤  B_Initial / T_rep  =  1 200 B / 2 s  =  600 B/s  ≈  4.8 kbit/s        (0 on a live leg)
```

| symbol | provenance |
|---|---|
| T_rep | the existing report cadence; re-dial adds no constant. Its own provenance is debt (above). |
| dialler_i | the end that dialled the leg at start (the client today); a declared role, not a dial |
| B_Initial | RFC 9000 §14.1: a client Initial is padded to ≥ 1 200 B |
| π | measured: one minus the leg's loss probability for one datagram after the outage ends (per chain step in the sim; per skb on netem) |
| T_hs | RFC 9001 / quinn: one round trip to 1-RTT keys; quinn's initial RTT is 333 ms when no sample exists |

### 1.3 Shape checks

| check | today | proposed |
|---|---|---|
| **N = 1** | the only leg can be marked dead. Then `schedule()` returns nothing and n_live clamps to 1 (C keeps one pool's ceiling with cwnd_sum = 0). Revival only by a PTO before the 30 s idle close. A ≥ 30 s outage ends the session (`all_connections_lost`). | the same death rule, plus re-dial. The transfer resumes ≤ T_rep + T_hs after the outage ends. Not abandoning the only leg holds by arithmetic, since no other leg absorbs its traffic, so no `if N == 1` is needed. |
| **N = 2** | a dead leg halves the pooled ceiling (C = W → W/2) until an arrival that may never come: 26 of 40 round-2 halvings never returned. | same halving, bounded by T_back |
| **N = 3** | each dead leg removes one pool. The death of one leg cannot affect another's liveness (per-leg clocks). | same |
| **Continuity** | liveness is a per-leg state, not a dial. The rule reads no δ, ρ or hint (`check_dead_paths` takes a `Duration` only). No step across a preset. | same: re-dial and accept read only liveness, conn state and the tick. The source deny-list test should cover the new code. |
| **Monotonicity** | n_live non-increasing between arrivals | the same, and every dead leg is attempted again after a bounded time |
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
their traffic matches. Rows are therefore not independent, and a Poisson band on rows is too narrow (§5.3 uses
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

## 4. First proposal (§4.2–§4.4 SUPERSEDED by §8; §4.1 and §4.5 stand)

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
- **Both cases still need re-dial for an outage longer than 30 s.**
- Doubling H (6 → 12 s) removes only 1 − S(24.1)/S(τ_d) = 29–50 % of the sim's deaths. Each death avoided turns
  into a longer full-window source collapse, which works against the sentence's second clause.

**Input honesty:** a horizon read from the leg's measured burst statistic must read b̂ frozen at the silence's
start. The estimator's mean burst reads about 10³ after an outage lump (ledger, model-defect-ge-after-outage), so
a live-read b̂ would make the law read its own outage.

### 4.2 The fix: re-dial a dead leg on the report tick

- **Dialling end** (the client): at each report tick, for each leg with `¬live_i` and no attempt in flight, open
  a fresh QUIC connection from the leg's own endpoint to the same peer address, keeping the path id. On the first
  arrival, `touch_path_at` revives the leg as today, and the old connection is closed.
- **Accepting end** (the server): when a leg's connection is lost (`conn_lost`), or a new connection arrives on
  the leg's endpoint, accept it as the same path id. One endpoint per path already exists (`spawn_path`,
  `IoCmd::Accept`), and the symbol-size check in `add_path` applies unchanged.
- **Moving parts:** one trigger (dead at the dialler), one existing cadence (T_rep), and a re-connect on an
  existing endpoint. **The re-connect is not existing code:** a path's owner holds one connection for life (F3).
  No new constant, no N, δ, ρ or hint input.
- **Why it works where the horizon cannot:** a fresh connection starts with pto_count = 0 and an empty window, so
  its Initial is not blocked by the old connection's lost packets. Attempts then grow linearly in time (one per
  T_rep) instead of as log τ. In the sim, each attempt is at least one chain step:
  - P(still dead after k attempts) = 0.841^(k·s − 1): a median of 6 attempts (12 s) at s = 1;
  - 3 attempts (6 s) at s = 2, when quinn's Initial retry within the tick adds a step.
  - On a time-keyed outage, the leg is back ≤ T_rep + T_hs after the outage ends.
- **Cost (corrected):** ≤ 1 200 B/s per dead leg, client to server: two Initials per 2 s attempt when the first
  is lost, since quinn's initial PTO is about 1 s. That is ≤ 9.6 kbit/s, 0.01 % of the 100 Mbit/s leg 0, the one
  that dies. A completed handshake costs about 4–6 kB once. Nothing on live legs.
- **Control stream (closed):** the reliable stream carries only `PathReport` and `Ping` today, and both are
  periodic, so nothing lost with the old connection needs to be re-sent. ADR-0084's final floor is not on main
  yet; when it lands, it goes on a live leg.
- **What it leaves alone:** everything before the first death. A candidate's rows are therefore byte-identical to
  main's up to the first `marking inactive`, which makes the screen cheap (§5.3, P1).

### 4.3 The horizon: record it as debt, with the formula that would replace it

- Keep H = 6 s in the first candidate (one change at a time; the identity witness depends on it).
- Ledger row to add:
  - `DEAD_PATH_TIMEOUT` (6 s), verdict **UNDERIVED**;
  - sentence: §1;
  - two candidate replacements.
    - **ε-bounded**, where the leg's statistics allow one: H_i = PTO_i·(2^(m_i) − 1), with
      m_i = ⌈(ln ε/ln(1 − 1/b̂_i) + 1 − w_i)/2⌉ and b̂_i frozen at silence onset (§4.1 table).
    - **Cost-priced**, which also covers legs where no ε-bounded H exists below the idle close. With re-dial a
      false death costs at most T_back:

```
H_i  =  argmin_H  [ P_false(H) · T_back · r_i   +   P_true · H · c_hold,i ]
P_false(H) = a_i · S_i(H)   (§2.3, b̂ frozen at silence onset),   c_hold,i = the store held by a stalled leg per second (§4.5)
```

- Its inputs (c_hold above all) are not measured yet. It should not ship before they are.

### 4.4 The store cap and a dead leg

- **The cap rule is right as it stands:** C counts live legs, so a dead leg's pool is released ("stops costing
  store"). What was wrong is that the release was permanent; with re-dial it lasts T_back.
- **Held symbols must not be evicted by a death.** At ρ = 1 they are owed. Whether today's engine keeps them is
  **unverified**: §6.6 only shows O = C at the onset. A test must establish it (§8.5, T4).
- **"Stops costing store" exists only on the reliable branch.** The pooled cap is read where ρ = 1. At ρ < 1 a
  dead leg's cost is whatever the evicting store does; it is not derived here.
- The `max(n_live, 1)` clamp owes a bind gauge (§1.3).

### 4.5 Not a liveness defect: a stalled live leg holds the store (recommend a separate node)

- **What it looks like:** in every chain row, the 11.7–14 s before the death, and the whole of a silence that
  recovers before it, have leg 0 live, its packets stuck, the store window full of their generations, and the
  source collapsed. That is outage3's class (90 / 43 / 14 rows at 1 / 2 / 6 s) and most of the goodput the
  halving rows lose before the halving.
- **Neither re-dial nor any horizon shortens it.** Only an earlier, cheap death (H on the PTO scale, which
  re-dial makes affordable) or placement that stops feeding a leg whose acknowledgements stopped can.
- That is a store or placement law question, with its own derivation (FORMULA-FIRST).

## 5. Tests and the simulator screen (SUPERSEDED by §8.6)

### 5.1 A seam the tests need (sim-only, test-seams)

- **A time-keyed one-way blackout on one leg:** `SimNet` gets a per-server `Blackout` from virtual time t_b for
  D, keyed on time, not on a datagram ordinal.
  - Today's `Blackout` is NetState-wide and keyed on the n-th large datagram (`sim.rs:165`).
  - The GE chain is the sim's artefact. A time-keyed outage is the network event the sentence is about.
- **A visible liveness witness:** the sim child has no tracing subscriber, and `np_act` is not n_live. Add one
  `[LIVE]` line per report tick per leg with active, age = t − a_i, deaths, revivals, re-dial attempts and
  conn_lost.

### 5.2 Red-first tests (absolute, N = 1 and N = 2), `raptorpath/tests/sim_leg_liveness.rs`

Leg 0 throughout: the c8 leg 0 shape, with no GE loss. Assertions read `[LIVE]` and `[DIAG]`.

| id | N | event | assertion | red on main because |
|---|---|---|---|---|
| T1 | 1 | client→server blackout, D = 40 s from t = 5 s | the transfer completes; the first data arrival at the server is ≤ T_rep + 0.5 s after the blackout ends | quinn's idle close at 30 s ends the session (`all_connections_lost`) |
| T2 | 1 | D chosen from the row's measured t₁ so the next PTO after D lands ≥ 5 s past it (t₁ = 47 ms: D = 18 s, next PTO at 24.0 s) | the same 2.5 s bound | latency to the next PTO, ≥ 5 s by construction. T1 (D = 40 s) is the red anchor that needs no t₁. |
| T3 | 2 | D = 40 s on leg 0 | leg 0 is live again ≤ 2.5 s after the end; C is back at W ≤ 2.5 s + one tick after the end; leg 1 carries the transfer meanwhile | idle close; C stays at W/2 |
| T4 | 2 | D as T2 on leg 0 | the store holds every symbol placed on leg 0 until it is acked or repaired (no eviction on death); at most one re-dial attempt per T_rep, counted per leg; 0 attempts on leg 1 | latency, as T2 (the store and attempt counts pass on main and pin that) |
| T5 | 1, 2 | D = 3 s (below H) | no death, no re-dial, rows byte-identical to main | not red: the identity guard |
| T6 | 2 | unit, no sim: `Scheduler` with two paths, `check_dead_paths` after a silence > H on one | n_live = 1; the re-dial trigger fires for exactly that path on the next tick and on no live one; an arrival revives it and stops the trigger. At N = 1 the same, with the cap's `max(·,1)` bind counted | no trigger exists |

**Deny-list (corrected):** `rho_deny_list.rs` already walks all of `src` and covers ρ comparisons only.
Extending its path set does nothing. Hint and δ comparisons in the engine have no test (CLAUDE.md), and this
design adds none.

### 5.3 Simulator screen (registered before any row)

**Setup.**
- **Cell:** c8 sim as round 2 (`rows.sh`), static store; arm FW (`RWM_TEST_PLACE_WIN=152.6,95.4`) at
  W ∈ {256, 272, 288, 304}, where round 2's incidence was highest.
- **Seeds:** 301–350 (fresh: not 101–112, 201–224 or 42). 200 rows per binary.
- **Binaries:** main at the candidate's base, and the candidate (re-dial only, H unchanged).
- **Blackout rows:** T1–T4's blackout scenarios at N = 2 on the c8 cell, at D ∈ {20, 40} s, seeds 301–305,
  10 rows per binary.

**Witnesses** (a failing row is VOID):
- `[LIVE]` present on every tick.
- The candidate shows ≥ 1 re-dial attempt in every row with a death, and 0 attempts in rows without one.
- **Identity:** each candidate row's client `[DIAG]` lines are byte-identical to main's up to the first death;
  rows with no death are byte-identical throughout.
- A row whose binary sha is not its arm's is void.

**Void rules, applied blind:**
- NO_DATA (`[FS] outcome` ≠ client_ok, or the 120 s limit);
- a source stall `src = 0` for ≥ 2 s starting before t = 6 s (the seed-101 class);
- §5.3's static-store witness is NOT a void here: the halving is the readout.

**Predictions** (sources §2.3 and §3; FW's round-2 rate was 7 of 134 rows):

| id | readout | main | candidate |
|---|---|---|---|
| P1 | rows identical up to the first death | — | 200 / 200 (witness, not scored) |
| P2 | rows with a death (client `[LIVE]` deaths ≥ 1), and **seeds** with ≥ 1 such row (seeds are the independent unit) | rows 6–19 (trace-based closed form 0.028–0.069 per row × 200 = 6–14; round 2's FW at W 256–304: about 5 of 52, i.e. 19); seeds 3–15 of 50 (all of a seed's four cells dying together, to independent cells) | the same rows (identical up to the death) |
| P3 | deaths whose leg never returns before the row's end | 0.50–0.71 of P2 (round 2: 0.65) | ≤ 0.10 |
| P4 | dead dwell (death to revival), median over P2's deaths | ≥ 12 s or censored (revival only at the probe pairs about 0.3 s and about 12 s after the death: P = 0.29, then 0.21) | ≤ 12 s (6 attempts at s = 1); ≤ 6 s at s = 2 |
| P5 | blackout rows, D = 20 s: leg 0's revival after the end | 4–10 s (next PTO) | ≤ 2.5 s |
| P6 | blackout rows, D = 40 s | never (idle close) | ≤ 2.5 s |
| P7 | goodput of P2's rows, LATE mean | report only (the pre-death collapse, §4.5, is unchanged on both) | report only |

**Scoring:**
- **HOLDS:** every candidate cell inside its band.
- **REFUTED:** any candidate value outside its band with n ≥ 5 deaths (P3, P4) or ≥ 3 rows (P5, P6).
- **NOT SHOWN:** fewer.
- **Main-arm bands are the closed form's check:** if P2 on main falls outside 2–30 rows, or P3 outside 0.40–0.80, the
  closed form is REFUTED at that point, whatever the candidate does.

**Abort:** any identity failure before the first death means the candidate changed something else. Stop and
diagnose; no score.

**Budget:** host sim only, about 420 rows. No VM: on the VM the chain's survival is τ⁻², so deaths are about 100×
rarer, and a VM guard would need the time-keyed outage (netem) instead. That is a later stage, under the off-Bulk
guard rules.

## 6. Paper text (SUPERSEDED by §8.8)

> **Leg liveness.** A leg is live while its last arrival is younger than H. A leg that dies is re-dialled by its
> dialling end once per report interval until an arrival revives it. A loss run that takes a congestion-blocked
> sender's window leaves it only the transport's probe timeouts, which double, so a silence's evidence grows as
> log τ and its survival falls as τ^(2·ln(1−q)/ln 2) (τ^(−1/2) at a per-datagram run of 6.3; τ⁻² at netem's
> per-skb run of 2). At a per-skb run of 2, H = PTO·(2^m − 1) with m = ⌈(ln ε/ln(1 − q̂) + 1 − w)/2⌉ bounds
> false deaths at ε below the transport's idle timeout (0.7 s at ε = 10⁻³). At a per-datagram run of 6.3 no such
> horizon exists. In both, re-dial bounds a false death's cost at T_rep + T_hs and brings back legs lost to
> outages past the idle timeout, and the store's ceiling counts only live legs. H = 6 s is not derived (ledger:
> UNDERIVED).

## 8. Second design pass (supersedes §1.2, §4.2–§4.4, §5 and §6)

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

Each is answered below. Every rule reads only per-leg liveness, connection state and declared resources: no δ, ρ,
hint or path count.

### 8.1 The rules (formula first)

```
live_i(t)     ⇔  t − a_i(t) ≤ H                                         (unchanged; H = 6 s, ledger R10)
dead_i        ⇐  ¬live_i  ∨  conn_lost_i(g_i)                           (a lost connection is a death)
attempt_i(t_k) ⇔  dead_i ∧ dialler_i,   t_k = t_death,i + k·T_a           (one new attempt per T_a; attempts may overlap)
abandon(j)    ⇔  age_j ≥ L_i  ∧  no packet from the peer received on attempt j
a_i           ←  max(a_i, t_read)  when an end reads the peer's rejoin Handshake on leg i     (the revival source)
accept_i(c)   ⇔  token(c) = token_session  ∧  path_id(c) = i                (ADR-0085; else refuse, old connection untouched)
end_client    ⇔  t − max_i a_i(t) > T_end                                (replaces all_connections_lost)
C             =  clamp(value, floor, max(|{i : live_i}|, 1) · knee)       (unchanged, reliable branch)
```

with

```
T_a   =  B_att(L_i) / β                      attempt period from the declared probe budget β (B/s per dead leg)
L_i   =  max(T_a, 2 · srtt_i^pre)            attempt life without a reply (srtt frozen at the death)
B_att(L) = 1 200 B · (1 + 2·⌊log₂(L / PTO₀ + 1)⌋)     Initials one attempt sends with no reply; PTO₀ ≈ 1.0 s
T_hs  =  2 · RTT_i                           QUIC handshake (1 RTT) + the raptorpath Handshake exchange (1 RTT)
T_back ≤  T_a + T_hs                          from the moment leg i can carry data both ways to both ends live
```

| symbol | provenance |
|---|---|
| β | **declared resource bound** (owner): bytes per second a dead leg may spend on rejoin attempts. Outside the law, like the pool knee. |
| T_end | **declared** (owner): how long a client waits for a vanished peer. Today's implicit value is "every path's quinn idle-closed", i.e. 30 s of silence at the client on every path (F3). |
| PTO₀ | quinn: initial RTT 333 ms (`config/transport.rs:373`), rttvar 333/2 (`paths.rs:301`), so PTO = 333 + 4·166.5 ≈ 999 ms; 2 probes per PTO (`connection/mod.rs:1657`) |
| 1 200 B | RFC 9000 §14.1, a client Initial is padded to ≥ 1 200 B |
| 2·srtt_i^pre | a reply to an Initial takes one RTT, so an attempt must live at least that long to hear one; the factor 2 is margin for RTT growth across the outage (declared). srtt is frozen at the death, as b̂ must be (§4.1). |
| g_i | connection generation of leg i: `conn_lost` becomes per generation, cleared when a rejoin completes |
| token_session | ADR-0085 (Proposed) |

**At c8** (srtt about 10 ms, so L = T_a):
- At T_a = 2 s an attempt with no reply sends an Initial at 0 and two at about 1.0 s: 3 datagrams, 3 600 B. That
  is β = 1 800 B/s per dead leg (14.4 kbit/s, 0.014 % of the 100 Mbit/s leg 0).
- The first pass's 600 and 1 200 B/s both under-counted quinn's two probes per PTO.
- If the owner declares β = 1 200 B/s instead, T_a = 3 s.

### 8.2 (a) The revival source: the rejoin handshake is an arrival

- **What the handshake proves.** The raptorpath Handshake is read at each end over the new connection
  (`perform_handshake` at the client, `accept_handshake` at the server, `io_owner.rs:906`, `:932`).
  - The server's read proves client to server works at t_read.
  - The client's read proves server to client works at t_read.
  - That is exactly what an arrival means today (peer → me). So each end calls `touch_path_at(i, t_read)`, and
    the existing revival runs: active, Copa reset, in-flight zeroed.
- **After that, the existing rules carry it.** Reports, pings and placement resume on the now-live leg. No new
  message type, no Ping on the new connection.
- **T_back:**
  - Let t_e be the moment leg i can carry data both ways. The next attempt starts by t_e + T_a, or an attempt
    already in flight hears its retried Initial earlier.
  - The server reads at about +1.5 RTT, the client at about +2 RTT. So T_back ≤ T_a + 2·RTT_i.
  - Without this rule (the first proposal), the revival waited for a report from an end that had the leg live.
    That is up to 2·T_rep + T_hs when one end is still live, and never when both are dead.

### 8.3 (b) Identity: a rejoin is accepted only with the session's token

Drafted as **ADR-0085 (Proposed)**, `docs/adr/0085-leg-rejoin-session-binding.md`.
- **The token.**
  - The server draws a 128-bit token from the OS CSPRNG when it accepts the session's first path, and returns it
    in its Handshake.
  - The client sends it in every later Handshake.
  - A connection on leg i's endpoint replaces leg i's connection only if its token matches and its `path_id` = i.
  - Otherwise it is refused and closed, and the existing connection is untouched.
- **Wire change:** `Handshake` gains `session_token: [u8; 16]` (all-zero means "new session"), with a
  `PROTOCOL_VERSION` bump: v10 → v11, or v12 if ADR-0084's v11 lands first.
- **Exposure:** the token travels inside TLS.
  - With `--pin-cert` it is confidential.
  - Without it, an active man-in-the-middle on the first handshake can read it. That is the same exposure the
    tunnel's data has today.

### 8.4 (c) Session end and the three outage kinds at N = 1

- **Connection loss is a death and a re-dial trigger, not the session's end.** `conn_lost` becomes per
  generation. The client ends the session only when no leg has had an arrival for T_end. The server never ends
  on loss (unchanged); it keeps its endpoint accepting rejoins.
- **Owner decision (§8.7):** T_end.
  - T_end = 30 s keeps today's give-up time for a vanished peer and changes only revival.
  - A larger T_end lets an N = 1 tunnel ride out longer outages.
- Rules per outage kind (leg 0, N = 1, outage of length D ending at t_e):

| kind | who dies, when | attempts | back at |
|---|---|---|---|
| client→server only | server at H + (0–2) s; client 4–8 s later (F1) | client Initials lost until t_e | t_e + T_a + T_hs |
| server→client only | client at H (no reports); server about H after the client stops placing | Initials reach the server; its replies (≤ 3 × 1 200 B each, anti-amplification) are lost, so attempts are abandoned at age L with no reply | t_e + T_a + T_hs |
| two-way | both, at H and about H + T_rep | all lost until t_e | t_e + T_a + T_hs |

In all three, the session survives iff D + T_a + T_hs < T_end.

### 8.5 (d), (e) Abandonment and the attempt period

- **Abandon only an attempt that has heard nothing.**
  - An attempt that has received any packet from the peer is in progress, and runs to completion or to quinn's
    handshake timeout.
  - An attempt that has heard nothing is dropped at age L_i ≥ 2·srtt_i^pre, so a leg whose RTT exceeds T_a still
    gets an attempt that lives long enough to hear the reply.
  - Attempts overlap: at most ⌈L_i/T_a⌉ in flight. On a 3 s RTT leg, L = 6 s and up to 3 at T_a = 2 s.
- **The period has provenance.**
  - T_a = B_att(L)/β comes from a declared probe budget, not from T_rep.
  - The bound it buys is T_back ≤ T_a + 2·RTT.
  - An owner who prefers to declare the bound instead gets β = B_att/(T_back − 2·RTT).
- **In the sim chain**, each attempt is s = 3 chain steps (§8.1). The first step into a running run is always
  lost, so P(dead after k attempts) = (1 − q)^(3k − 1): a median of 2 attempts (4 s at T_a = 2 s).

### 8.6 Tests (red first, absolute) and the screen

**Seams (sim-only, test-seams):**
- a per-leg, per-direction, time-keyed blackout (client→server, server→client or both, from t_b for D);
- a per-leg RTT override;
- the `[LIVE]` line per tick per leg: active, age, deaths, revivals, attempts started, abandoned and completed,
  rejoin bytes, connection generation, conn_lost.

**Blackouts start at t_b = 20 s,** after LATE begins, so the src = 0-before-6 s void cannot take them.

**Main identity:** a main arm built with the seams and `[LIVE]` must print client `[DIAG]` lines byte-identical
to plain main on rows with no blackout; the seams only print.

| id | N | event | assertion | red on main / guards against |
|---|---|---|---|---|
| T1 | 1 | client→server D = 40 s, T_end = 120 s | the transfer completes; leg 0 live at both ends ≤ T_a + 2·RTT + one tick after t_e | session ends (idle close, `all_connections_lost`) |
| T1b | 1 | the same with T_end = 30 s | the client ends with reason "no arrival for T_end" at its last arrival + 30 s (± one tick) | pins the clean end |
| T2 | 1 | client→server, D from t₁ so that quinn's next PTO lands ≥ 5 s after t_e | the same bound | late PTO |
| T3 | 2 | client→server D = 40 s on leg 0 | leg 0 back within the bound; C back at W one tick later; leg 1 carries the transfer meanwhile | idle close; C stays at W/2 |
| T4 | 2 | client→server D = 20 s on leg 0 | **establishes** whether symbols placed on leg 0 stay held until acked or repaired (§4.4: unverified today); attempts ≤ ⌈(t_e − t_death)/T_a⌉ + 1 on leg 0, 0 on leg 1; rejoin bytes ≤ β·(t_e − t_death + T_a) | attempt budget |
| T5 | 1, 2 | D = 3 s (below H) | no death, no attempt; `[DIAG]` byte-identical to main | identity guard |
| T6 | 2 | unit, no sim | after a silence > H on one path: the trigger fires for exactly that path; a rejoin Handshake read touches it and stops the trigger; a refused token leaves the old connection and liveness untouched. At N = 1 the same, with the `max(·,1)` bind counted | no trigger, no touch |
| T7 | 1 | server→client D = 40 s, T_end = 120 s | as T1 | client idle-closes, the session ends |
| T8 | 1 | two-way D = 40 s, T_end = 120 s | as T1 | as T7 |
| T9 | 2 | leg 0 with RTT 3 s (T_hs = 6 s > T_a), client→server D = 40 s | leg 0 back ≤ T_a + 6 s + one tick after t_e | guards against "abandon each tick" (the first proposal never returns here) |
| T10 | 2 | a second client with the right symbol size and a wrong or zero token dials leg 0's endpoint mid-transfer | refused; leg 0's connection, liveness and goodput unchanged; refusal counted | guards against "replace on any new connection" |

**Off-Bulk stage:** T3 and T7 also run at Realtime (ρ = 0.99, a named point). The execution witness is repair
slots sent on leg 1 during the outage, which is non-zero; the dead leg's store at ρ < 1 is reported, not
predicted (§4.4).

**Screen (replaces §5.3; registered before any row).**
- **Cells, seeds and binaries:** as §5.3 (FW, W 256–304, seeds 301–350, 200 rows per binary), plus the T1–T10
  scenarios as rows.
- **Reads before any void:** P2–P4 are read from `[LIVE]` on every row, *before* the NO_DATA void. Death rows are
  the ones that reach the 120 s limit: 17 of round 2's censored silences end at 120 s. NO_DATA voids only P7.
- **P2:** rows with a death on main. Band **6–14** (the calibrated closed form at w = 4, 0.028–0.069 per row);
  report seeds with a death too.
  - Outside the band, the calibration is REFUTED at this cell.
  - Round 1 says it may over-predict, so a low count is the registered risk.
- **P3:** deaths that never return, counted only for deaths with ≥ 30 s of row left (others censored and
  excluded). Main 0.50–0.71; candidate ≤ 0.10.
- **P4:** median dead dwell. Main ≥ 12 s or censored; candidate ≤ 4 s (s = 3 from quinn, §8.5), REFUTED above
  6 s.
- **P5 and P6:** blackout rows. Candidate ≤ T_a + 2·RTT + one tick; main late or never.
- **P7, harm (scored):**
  - pairs by (W, seed);
  - rows with no death must be byte-identical (witness);
  - on death rows, the candidate's LATE goodput must be ≥ main's in at least half of the pairs, and its median
    paired change ≥ −5 %.
  - REFUTED otherwise, with ≥ 5 pairs.
- **P8, cost (scored):** rejoin bytes per dead-leg second ≤ β. REFUTED if exceeded on any row.
- **Scoring:** as §5.3.
- **Abort:** any identity failure, main+seams against main or candidate against main before the first death.

### 8.7 What blocks building (owner and design)

- **Owner calls:**
  - T_end: the session give-up time.
  - β, or the T_back target it buys.
  - Acceptance of ADR-0085 (wire change).
- **Design work that is engine code, not existing machinery:**
  - The path owner must return to its connect/accept loop for a new generation without dropping the path's view,
    queues or readers. Today it holds one connection for life (`io_owner.rs:1089`, `:1137`, `:1314`).
  - `conn_lost` must become per generation.
  - `all_connections_lost` must be replaced by the T_end rule.
- **The sim screen's natural-GE part rests on the open b̂ defect (§2.1).** If quinn's ProbeRtt window is fixed or
  replaced first, the natural chain nearly vanishes, and only the blackout rows test the design. Decide the
  order before registering the screen.

### 8.8 The paper sentence (paper §5, "Live paths"; FORMULA-FIRST: before any code)

> **Leg liveness.** Leg i is live while its last arrival is younger than H. A leg with no arrival for H, or whose
> transport connection is lost, is dead. A dead leg stops counting toward the store's ceiling (reliable branch),
> and its dialling end starts one rejoin attempt every T_a = B_att/β, where β is the declared probe budget. An
> attempt that has heard nothing is dropped after L_i = max(T_a, 2·srtt_i). The rejoin Handshake crosses the leg
> in both directions, so reading it is an arrival at each end. A leg that can carry data again is therefore live
> at both ends within T_a + 2·RTT_i. A rejoin is accepted only with the session's token. The client gives up
> when no leg has had an arrival for the declared T_end.
>
> The death horizon is not derived (H = 6 s; ledger R10). A loss run that takes a congestion-blocked sender's
> window leaves it only the transport's doubling probe timeouts, so a silence's evidence grows as log τ. Its
> survival then falls as τ^(2·ln(1−q)/ln 2): τ^(−1/2) at a per-datagram run of 6.3, τ⁻² at a per-skb run of 2.
> An ε-bounded horizon H = PTO·(2^m − 1), with m = ⌈(ln ε/ln(1 − q̂) + 1 − w)/2⌉, exists below the transport's
> idle timeout only for short runs. Re-dial is what makes a false death cheap.

### 8.9 Readiness

**Not ready to build.**
- The three blockers are answered on paper: the revival source (§8.2), identity (§8.3, ADR-0085) and session end
  (§8.4).
- Building still needs:
  - the owner's T_end and β;
  - ADR-0085 accepted;
  - the paper paragraph (§8.8) landed first, per FORMULA-FIRST.
- The path owner's reconnect loop is new transport code and needs its own short design review.
- The order relative to the b̂ defect affects the screen, not the build.

## 7. Files (`leg-liveness/`)

| file | what |
|---|---|
| `closed.py` → `closed.out` | the closed form (§2.3, §4.1) |
| `silence.py` → `silence.out`, `long.out` (V=1) | round-2 leg-0 silence survival from the slim extract (§3) |
| `stall_r1.py` → `stall_r1.out` | round-1 leg-0 quinn-stall survival from the full logs (§3) |
| `legfloor.py` → `legfloor.out`, `legfloor2.py` → `legfloor2.out` | reviewer's (Fable) floor census: per leg, floor entries, phases and values; per floor value, near-mark entries and stalls ≥ 6 s (§2.1). Run on the round-1 full logs `reg-rows-{F,FW,M,MW}` |
