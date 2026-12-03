# leg-liveness: when a leg is dead, how it comes back, and what it costs the store (derivation, formula first; 2026-12-03)

Roadmap node `rec-defect-leg-no-redial`. Host-side derivation: no engine code, no VM. Inputs:
`sim-c8-honest-inputs.md` §6.6 (the halving chain, `trace-excerpt.txt`), `full-store-holes.md` §5 (the first
lost-leg rows), `place-load-law.md` §8.1 and §9.1 (`outage3.out`: source collapses with the window full), the
round-1 full logs (`reg-rows-*.tgz`) and the round-2 slim extract (`r2-extract.txz`). Scripts and outputs are in
`leg-liveness/`.

## 0. Summary

- **Verdict: DEFECT, engine.** Today a leg is declared dead by a 6 s constant with no provenance. Once both ends
  have declared it dead, the only traffic that can bring it back is quinn's own probe timeout (PTO), which doubles
  each time. After quinn's 30 s idle close nothing brings it back. So any one-way outage longer than 30 s loses
  the leg for the rest of the session, on any network. Shorter outages come back late: up to the outage length
  again, because that is where the next doubled probe lands.
- **The simulator's halving rate is the same chain met at its worst.** The sim steps its loss chain once per
  datagram, and a sender blocked behind a lost window sends only PTO pairs. In time τ that is about 2·log₂(τ/PTO)
  attempts, so a loss run outlasts τ with probability ∝ τ^(−1/2).
  - **Prediction from the trace alone** (no fit): 28–69 lost legs in round 2's 4 612 ProbeRtt marks; 40 were
    observed.
  - In round 1 the same band is 6–15 and 3 were observed, below it: round 1's start rate is lower, for a reason
    not shown.
  - The survival *shape* matches the measured silences from 1 s to 20 s in both rounds.
- **In the sim, no death horizon can fix this alone.** The number of attempts grows only as log τ, so a horizon
  that bounds false deaths at any useful ε lies hours beyond quinn's idle close. Doubling the horizon removes
  only 29–50 % of the deaths.
- **On netem-like statistics a horizon does exist.** At a per-skb run of 2, a PTO-scaled horizon of 0.7 s
  (ε = 10⁻³) to 24 s (ε = 10⁻⁶) bounds false deaths (§4.1).
- **Either way, outages longer than 30 s need a re-dial:** a source of attempts that grows linearly in time.
- **Proposal (fewest moving parts).** One mechanism and no new constant:
  - Each report tick (the existing 2 s cadence, which already runs the dead-path check), a leg that is dead at the
    dialling end gets a fresh QUIC connection on its own endpoint and path id. Any earlier attempt still
    pending is abandoned, so attempts stay one per tick rather than backing off.
  - The accepting end takes a new connection on the leg's endpoint as the same path, replacing the old one.
  - Revival stays as it is (the first arrival).
  - The store cap rule stays as it is (C counts live legs), so a dead leg stops costing store, and the re-dial
    bounds how long it stays dead.
  - The 6 s horizon stays for this candidate, so every row is identical to main up to its first death. It is
    recorded as ledger debt with the formula that would replace it (§4.3).
- **Cost:** at most one padded Initial (≥ 1 200 B) per 2 s per dead leg, about 5 kbit/s; zero on live legs.
- **Not fixed by any liveness change:** the 1–12 s source collapse *before* a death (outage3's class, 43 rows at
  ≥ 2 s). A leg stalled behind lost packets holds the store window while it is still live. That is a separate
  defect (§4.5).
- **Corrections to §6.6:**
  - The ProbeRtt window is 0.75·b̂·RTT_min, clamped below at 4·MTU, not 4·MTU (§2.1).
  - Round 2's five "leg 1" rows, and round 1's F W 320 s107 and F W 384 s108, are leg-0 chains: leg 0 stalls at
    a 10 s mark 11.8–14.0 s before each onset (§3.4).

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
  - So the engine cannot add attempts on the existing connection. That its 2 s `Ping` waits in the stream and
    rides the next PTO is *inferred* from packet sizes and timing (the 155 B and 272 B probes in the s209 trace).
    So is the reading of the early 30–36 B pairs as ACK replies to the server's PTOs. No frame was decoded.
- **(F3) After the idle close, nothing.** Quinn closes a connection 30 s after it last heard from the peer, and
  nothing re-dials (the node's title). The runtime add/remove path machinery exists (`net/tasks/path_cmd.rs`,
  `QuicTransport::add_path` / `remove_path`), but only the HTTP API drives it.

### 1.2 The proposed rule (formula first)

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
| conn_lost_i | quinn's connection state (`QuicPath::view.conn_lost()`, already read by `all_connections_lost`) |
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
  - Why quinn's max-bandwidth filter reads about a tenth of the carried rate is not explained here.
- Leg 1's 5 400 B is the 4 × MTU clamp (MTU 1 350).
- At 1 253 B per datagram, that is w = 4–6 datagrams in flight.
- ProbeRtt is entered on the 10 s min-RTT timer (`:212`). It lasts ≥ 200 ms plus a round start (`:245`), so it
  ends only on an acknowledgement.

### 2.2 The chain, with its times read off the trace (FW W 256 s209; s221 the same within 0.1 s)

| offset from the first lost datagram (40.444 s) | what | client→server datagrams lost so far |
|---|---|---|
| 0 – 16 ms | the rest of the floor window, plus two sent on the last acks | 4 |
| t₁(2ʲ − 1), t₁ = 47 ms: 0.063, 0.157, 0.345, 0.721, 1.473, 2.976, 5.982 s | probe pairs (PTOs, and ACK replies to the server's own PTOs) | +2 each → 18 |
| 7.67 s (48.113 s) | the server's report tick: silent > 6 s → **server marks leg 0 dead**, stops its reports (F1) | 18 |
| 11.69 s (52.134 s) | the client's tick: last report (46.105 s) > 6 s old → **client marks leg 0 dead**, n_live = 1, C = W/2 | 18 |
| 11.994, 24.017 s | two more probe pairs, both lost | 22 |
| 30.0 s (70.45 s) | quinn idle close on leg 0 (F3) | — |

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
| w = 4 | measured: 4 datagrams per round at the floor in both traced rows (§2.1 explains 4–6) |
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
- Fitted (one parameter) from the measured ≥ 1 s silence rate of the same rows (§3.2): a = 0.215 in round 2
  (N_f = 53) and 0.117 in round 1 (N_f = 29).
  - **This fit is not a prediction.** The ≥ 1 s count includes the death rows, so agreement with it is §3.2's
    shape check restated.
  - Rounds 1 and 2 run the same four base arms, so the lower start rate in round 1 is **unexplained**.

| set | marks | **prediction from the trace** (a = 0.16–0.28) | one-parameter fit (a fitted at 1 s) | observed |
|---|---|---|---|---|
| round 2, static W ≤ 448 (996 rows) | 4 612 | **28–69** | 37–52 (a = 0.215) | **40** halvings (§6.6) |
| round 1, static W ≤ 448, near-mark stalls (224 rows) | 1 027 | **6–15** (observed below the band) | 5–6 (a = 0.117) | **3** halvings; 6 silences ≥ 12 s, 3 of them recovering at 12.7–14.3 s, just past the client's tick |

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

| τ | model S(τ)/S(1 s) (sim chain) | round 2, all silences (148 at 1 s) | round 1, near-mark (18 at 1 s) | VM-like q = 0.5 |
|---|---|---|---|---|
| 2 s | 0.71 | 107 → 0.72 | 14 → 0.78 | 0.25 |
| 4 s | 0.50 | 81 → 0.55 | 10 → 0.56 | 0.063 |
| 6 s | 0.35–0.50 | 65 → 0.44 | 9 → 0.50 | 0.016 |
| 8 s | 0.35 | 52 → 0.35 | 9 → 0.50 | 0.016 |
| 12 s | 0.25–0.35 | 47 → 0.32 | 6 → 0.33 | 0.004 |
| 14 s | 0.25 | 43 → 0.29 | 4 → 0.22 | 0.004 |
| 20 s | 0.25 | 35 → 0.24 | 2 → 0.11 | 0.004 |

- **The power law holds over 1–20 s in both datasets.** It is the per-datagram chain met by a sender whose
  attempts grow as log τ.
- **The last column is the same law at netem's per-skb run of about 2.** It is steep (τ⁻²): a ≥ 12 s silence is
  about 100× rarer relative to a ≥ 1 s one. That fits the VM showing the floor state (10 ticks in 5 rows) but no
  death.

### 3.3 outage3's collapses are the same chain, recovering

- **Signature: mostly this chain.** outage3 counts 90 / 43 / 14 rows at ≥ 1 / 2 / 6 s. At ≥ 2 s, 33 have leg 0
  alone silent.
- **Durations: the closed form does NOT match outage3.**
  - outage3 drops rows that halved, so the model must be conditioned on not dying:
    (S(6) − S_d)/(S(2) − S_d) = 0 (12 s class) to 0.23 (14 s class) (`closed.out`).
  - Observed ≥ 6 s / ≥ 2 s: 14/43 = 0.33, or 12/33 = 0.36 on the L0 signature alone. Above the model.
- **A likely reason, not shown:** outage3 times a *source* collapse (src below half its median), not quinn's
  stall. The collapse starts after the stall and ends at a revival or a halving, and its 6 s is not the stall's
  6 s.
- **So this set supports the mechanism (leg 0 alone), not the survival law.** It is not counted as a check of
  §2.3.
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

## 4. Proposal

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
- **Moving parts:** one trigger (dead at the dialler), one existing cadence (T_rep), one transport operation
  (re-connect on an existing endpoint). No new constant, no N, δ, ρ or hint input.
- **Why it works where the horizon cannot:** a fresh connection starts with pto_count = 0 and an empty window, so
  its Initial is not blocked by the old connection's lost packets. Attempts then grow linearly in time (one per
  T_rep) instead of as log τ. In the sim, each attempt is at least one chain step:
  - P(still dead after k attempts) = 0.841^(k·s − 1): a median of 6 attempts (12 s) at s = 1;
  - 3 attempts (6 s) at s = 2, when quinn's Initial retry within the tick adds a step.
  - On a time-keyed outage, the leg is back ≤ T_rep + T_hs after the outage ends.
- **Cost:** ≤ 600 B/s per dead leg, client to server (≤ 4.8 kbit/s: 0.024 % of the 20 Mbit/s leg). A completed
  handshake costs about 4–6 kB once. Nothing on live legs.
- **Open:** a re-dial drops whatever sat unacknowledged on the old connection's reliable control stream (reports,
  pings, the final floor; `fec-arq-model.md`:1588). Whether anything there must be re-sent on the new connection
  is not checked here.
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
- **Held symbols must not be evicted by a death.** At ρ = 1 they are owed. The death changes the ceiling, not
  the contents; this is today's behaviour, and a test should pin it (T4).
- The `max(n_live, 1)` clamp owes a bind gauge (§1.3).

### 4.5 Not a liveness defect: a stalled live leg holds the store (recommend a separate node)

- **What it looks like:** in every chain row, the 11.7–14 s before the death, and the whole of a silence that
  recovers before it, have leg 0 live, its packets stuck, the store window full of their generations, and the
  source collapsed. That is outage3's class (90 / 43 / 14 rows at 1 / 2 / 6 s) and most of the goodput the
  halving rows lose before the halving.
- **Neither re-dial nor any horizon shortens it.** Only an earlier, cheap death (H on the PTO scale, which
  re-dial makes affordable) or placement that stops feeding a leg whose acknowledgements stopped can.
- That is a store or placement law question, with its own derivation (FORMULA-FIRST).

## 5. Tests and the simulator screen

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

**Deny-list:** the new liveness code reads no δ, ρ or hint. Extend `rho_deny_list.rs`'s path set to the
re-dial site.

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

## 6. Paper text this needs (§5, next to "Live paths"; for the owner)

> **Leg liveness.** A leg is live while its last arrival is younger than H. A leg that dies is re-dialled by its
> dialling end once per report interval until an arrival revives it. A loss run that takes a congestion-blocked
> sender's window leaves it only the transport's probe timeouts, which double, so a silence's evidence grows as
> log τ and its survival falls as τ^(2·ln(1−q)/ln 2) (τ^(−1/2) at a per-datagram run of 6.3; τ⁻² at netem's
> per-skb run of 2). At a per-skb run of 2, H = PTO·(2^m − 1) with m = ⌈(ln ε/ln(1 − q̂) + 1 − w)/2⌉ bounds
> false deaths at ε below the transport's idle timeout (0.7 s at ε = 10⁻³). At a per-datagram run of 6.3 no such
> horizon exists. In both, re-dial bounds a false death's cost at T_rep + T_hs and brings back legs lost to
> outages past the idle timeout, and the store's ceiling counts only live legs. H = 6 s is not derived (ledger:
> UNDERIVED).

## 7. Files (`leg-liveness/`)

| file | what |
|---|---|
| `closed.py` → `closed.out` | the closed form (§2.3, §4.1) |
| `silence.py` → `silence.out`, `long.out` (V=1) | round-2 leg-0 silence survival from the slim extract (§3) |
| `stall_r1.py` → `stall_r1.out` | round-1 leg-0 quinn-stall survival from the full logs (§3) |
