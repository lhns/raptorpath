# bbrrs-overread-cause: why our BBR's b̂ reads above the link (registration 2026-12-03, before any scored row)

Question (`cc-defect-bbrrs-bhat-overread`, ledger K10): on the VM `bbr_rs`'s b̂ reads 1.07–1.09 × C_q on
saturated legs, 1.07 at c1s with J = 0, and ratchets to 1.17–1.22 while app-limited
(`store-inputs-bbrrs.md` §6.3, §7.2). A reviewer proposed a mechanism (§7.2 there): the ack span carries a
falling return delay or host ack-timing noise. This document checks it in `cc_sim`, derives a correction if it
holds, and proposes a K10 verdict.

Tags: **[code]** read from code, **[sim]** measured in `cc_sim`, **[inferred]** an interpretation not tested here.
`B:` = `raptorpath/src/transport/bbr_rs.rs`, `S:` = `raptorpath/src/transport/cc_sim.rs`, both at this branch's
base `1d3b4cd8` unless a line says otherwise.

## 1. The unit (step 1, settled before any arm)

- **cc_sim's link counts quinn's packet bytes [code].** `Netem::enqueue` serialises `pkt.data.len()` at `rate`
  (S:119–134), and `pkt.data` is the buffer `poll_transmit` filled (S:223–235), one packet per datagram
  (`max_datagrams = 1`). `bbr_rs` counts the `bytes` quinn hands `on_sent`/`on_ack`, the same packet's size.
  So in `cc_sim` the link rate C is already in C_q's unit (quinn's bytes per second). On the VM, C_q divides
  netem's 42 B of L2/L3/L4 header out of netem's rate (`store-inputs-bbrrs.md` §3); in `cc_sim` there is none to
  divide out.
- **The r4 baseline 1.0235 is the payload factor.** Round 4's `bl` divided b̂ by the payload rate `rate × f`,
  f = payload / wire ≈ 0.977 (`bbrrs-upper-loop-r4-registration.md` item 4; `bbrrs-vs-reference.md` §2.4 on
  branch `bbrrs-vs-reference` at `ab1a9f95`). 1.0235 × 0.977 = 1.000. On the wire unit the honest jitter-free
  reading is 1.000, as that branch measured (C2J0: 1.002 for `full`).
- **Comparison base, fixed here:** o = b̂ / C − 1 with C the link rate in quinn's bytes (sim) and C_q (VM). The
  VM's 1.07–1.09 compares with the sim's o directly; the sim's honest baseline is o = 0, not 0.0235.
- **Witness [sim], registered:** per run, `unit` = Σ bytes the controller was told were sent / Σ client datagram
  bytes handed to the link (predicted ∈ [0.995, 1.000]: ack-only datagrams are not handed to the controller), and
  `f` = longest datagram payload / most common wire datagram size (predicted 0.975–0.980).

## 2. The mechanism, derived (formula first)

### 2.1 The sample as an identity

The sampler (B:383–411) forms, for an acked packet k whose send record was taken after the ACK event at a_j:

```text
S = s_k − s_j            send span: k's send stamp minus the send stamp of the last packet acked at a_j (rec.first_sent_time)
A = a_k − a_j            ack span: the ACK event clocks (rec.delivered_time = a_j)
B = delivered(a_k) − delivered(a_j)
ρ = B / max(S, A)        admitted iff max(S, A) ≥ max(m̂, 1 ms), and (not app-limited, or ρ > b̂)
```

Let arr_x be packet x's arrival at the receiver, fwd_x = arr_x − s_x (forward delay, queue included) and
post_x = a_x − arr_x (everything after the receiver got x: the ACK's wait at the receiver, the return link, the
sender's processing). Then, exactly:

```text
S = R − Δfwd ,   A = R + Δpost ,   R = arr_k − arr_j ,   Δfwd = fwd_k − fwd_j ,   Δpost = post_k − post_j

ρ / C  =  (B / C) / R   ×   R / (R + max(−Δfwd, Δpost))
          service factor sf     timing factor tf
```

- **sf ≤ 1** whenever the B bytes crossed the bottleneck inside R, which holds in order and without loss
  (R ≥ B/C, with equality while the bottleneck is busy). sf > 1 would mean B counts bytes the span did not carry
  (the per-packet sampler's frame edges, V1 in `bbrrs-vs-reference.md` §1.1), not timing.
- **tf > 1 iff Δfwd > 0 and Δpost < 0**: the forward delay rose across the sample AND the post-receiver delay
  fell. The excess is

  ```text
  tf − 1 = m / (R − m) ,   m = min(Δfwd, −Δpost)
  ```

- The reviewer's form ρ/C ≤ T/(T − Δ) is the A side alone (Δ = −Δpost). The send span adds the second condition:
  the fall in the return path only counts up to the rise in the forward path. A sender that is not sending above
  C over the span (Δfwd ≤ 0, the queue did not grow) cannot over-read, whatever the ACKs do.
- b̂ is the 10-round max of admitted ρ, so its excess is the upper extreme of m / (R − m) over the samples of
  10 rounds [code: B:117–139].

### 2.2 What each arm puts into Δfwd and Δpost [code: S:119–134]

`cc_sim`'s link is netem's rule: leave = max(t + d, t_tail) + t_pkt, jitter drawn into d, FIFO. The jitter
is applied **before** the rate limiter.

- **Forward jitter** enters fwd only (the receiver's arrival spacing is never below one serialisation). It can
  supply a forward rise, never a post fall. With a standing queue it is absorbed (t + d < t_tail). Prediction:
  forward-only jitter alone does not over-read.
- **Return jitter** enters post only. On the FIFO return link an ACK delayed by a large draw holds the ones
  behind it, so post falls in steps up to the range 2J. It supplies the fall; the rise comes from the queue's
  own growth (ack-clocked sending after compressed ACKs is a burst) [inferred].
- **Poll grid** (50 µs) enters post by ≤ one tick at each end: a jitter-free floor of up to tick / R.
- **Receiver stalls** (the receiver does nothing for L, then ACKs everything): the ACK's largest packet arrived
  within one inter-arrival of the stall's end while the bottleneck is busy, so post of the packets the sample
  starts and ends on changes by ≤ one inter-arrival. Prediction: little over-read while saturated.
- **Sender stalls** (the sender does nothing for L, then handles every ACK on the true clock): post_j grows by
  the stall, but k is sent after it, so with a standing queue fwd_k falls by the same L (its arrival is set by
  the queue, not its send time) and S grows by L. A stall therefore shifts both conditions: an over-read needs
  Δfwd > L and Δpost < L where the stall-free run needed > 0 and < 0. Prediction: little over-read.
  **This disagrees with the reviewer's "host noise gives the same term"**; the arms decide.

## 3. Registration (committed and pushed before any scored row)

### 3.1 Instrument

`cc_sim` (`#[cfg(test)]` module, `transport/mod.rs:11–12`), new test `overread_arms` (`#[ignore]`). Changes, all
test-only:
- `S:` `Ovr` (per scenario, default = the scenario as before): return-link jitter separate from the forward
  link's; sender and receiver stall processes (per 50 µs poll, probability p = 0.02, length L ~ U(0, L_max]);
  the bulk source's start; the witness switch. Existing scenarios are unchanged (the stall RNG is drawn only
  when a stall process is on).
- `B:` a `cfg(test)` sample sink: every admitted sample with ρ ≥ 0.98 × the filter before it is logged with
  its (a_j, a_k, s_j, s_k, B, ρ, filter, app-limited); and a `cfg(test)` count of bytes handed to `on_sent`.
  No line outside `cfg(test)` changes: the release binary is unchanged by construction.

Every run: one path, bulk source (except the ratchet arms), limit 1 000 packets, loss off, `bbr_rs` as shipped
(`Rev::default()`). Seeds **601–608** (n = 8; fresh: earlier `cc_sim` rounds used 1–64, 201–232, 33–64 and
999, and 401–424 went to `reg-gate-static-screen`). **Reproducibility caveat:** the gain-cycle RNG is OS-seeded
(B:845–846), so a seed fixes the link and the stalls, not the whole run.

### 3.2 Arms

| arm | link | forward J | return J | noise | dur | role |
|---|---|---|---|---|---|---|
| c2_none | 100 Mbit/s, D 5 ms | 0 | 0 | — | 32 s | baseline |
| c2_fwd | same | 3 ms | 0 | — | 32 s | forward jitter only |
| c2_ret | same | 0 | 3 ms | — | 32 s | return jitter only |
| c2_both | same | 3 ms | 3 ms | — | 32 s | c2 as the VM runs it |
| c2_snd05, c2_snd10 | same | 0 | 0 | sender stalls, L_max 0.5 / 1.0 ms | 32 s | host noise, sender (dose) |
| c2_rcv05, c2_rcv10 | same | 0 | 0 | receiver stalls, L_max 0.5 / 1.0 ms | 32 s | host noise, receiver (dose) |
| c1_none | 1 Gbit/s, D 1 ms | 0 | 0 | — | 10 s | c1s-like baseline |
| c1_none_g10 | same, **10 µs poll grid** | 0 | 0 | — | 10 s | the grid's own share |
| c1_snd010, c1_snd025 | same | 0 | 0 | sender stalls, L_max 0.1 / 0.25 ms | 10 s | host noise at c1s |
| c1_rcv010, c1_rcv025 | same | 0 | 0 | receiver stalls, L_max 0.1 / 0.25 ms | 10 s | host noise at c1s |
| al_ba_both | c2 | 3 | 3 | bulk 0–6 s, then a 0.91 C source | 32 s | ratchet |
| al_ba_fwd | c2 | 3 | 0 | as al_ba_both | 32 s | ratchet control (no post fall) |
| al_ba_none | c2 | 0 | 0 | as al_ba_both | 32 s | ratchet control |
| al_ab_both | c2 | 3 | 3 | 0.91 C source 0–16 s, then bulk | 32 s | the brief's order; Start-up may hold (reported) |

The 0.91 C source supplies 0.91 × C × 0.977 payload bytes/s in 1 ms chunks (the 69b p ratio, d = 0.91 × C_q).

### 3.3 Readouts (per run; `OR`, `ORW`, `ORA` lines; scorer `bbrrs-overread-cause/score.py`)

- **o** = median over 1 ms reads at t ≥ 2 s outside Start-up of b̂ / C, minus 1; **p95** the same reads' p95;
  m̂ median; W / BDP (BDP = C × 2D); `util` = wire bytes delivered / (C × span) over [2 s, end]; idle epochs =
  epochs between ProbeRtt episodes (≥ 0.5 s, from 2 s) with wire fill < 0.95; `su` = Start-up share of reads.
- **Witness (`ORW`)**, over logged samples at t ≥ 2 s that are not app-limited, read against the link's truth
  (each client datagram's arrival at the server by its send tick; each ACK datagram's server arrival watermark,
  server send time and client arrival by the client's processing tick; packets sharing a tick are read by the
  last one): n; the over-reading samples (ρ/C > 1.005) and how many of them have tf > 1.005, both signs
  (Δfwd > 0 > Δpost) and sf > 1.005; medians of ρ/C, sf, tf, R; over the over-reading samples with tf > 1.005,
  the median excess, the median tf − 1, and the median fall from the start ACK to the end ACK of each post
  component: `lag` (later arrivals the ACK waited for), `hold` (receiver: largest arrival to ACK send),
  `ret` (return link), `proc` (client: arrival to processing).
- **Ratchet (`ORA`)**: b̂/C median over the last 1 s of the saturated phase (`b_sat`), over the first and last
  1 s of the app-limited phase, its max over the phase; the count of 1 ms reads where b̂ fell during the
  app-limited phase; d/C over it; the app-limited witness counters (stamped sends, bubbles, rejected samples)
  over it; Start-up share in it.
- **Arm statistic:** the median over seeds of each run's value. Differences between arms are of these medians.

### 3.4 Predictions (from §2; written before any row)

| arm | o predicted | why |
|---|---|---|
| c2_none | −0.005 … +0.010 | grid floor ≤ tick/R (bbrref C2J0: 0.002) |
| c2_fwd | −0.005 … +0.010, and \|o_fwd − o_none\| ≤ 0.010 | forward jitter enters fwd only |
| c2_ret | +0.02 … +0.08, and o_ret ≥ o_both − 0.015 | return jitter supplies the fall |
| c2_both | +0.03 … +0.07 | bbrref C2: 0.046 |
| c2_snd05, c2_snd10 | o − o_none ≤ 0.010 | §2.2: a sender stall lengthens S as it shortens A (reviewer: ≈ L_max/(R − L_max) > 0.02) |
| c2_rcv05, c2_rcv10 | o − o_none ≤ 0.010 | busy bottleneck: the largest-acked hold is ≤ one inter-arrival |
| c1_none | −0.005 … +0.030 | grid floor 50 µs / R with R ≈ 2–4 ms |
| c1_none_g10 | ≤ o(c1_none) and ≤ 0.010 | a 5× finer grid |
| c1_snd010, c1_snd025 | o − o(c1_none) ≤ 0.020 | as c2_snd |
| c1_rcv010, c1_rcv025 | o − o(c1_none) ≤ 0.010 | as c2_rcv |

- **Unit:** `unit` ∈ [0.995, 1.000] and f ∈ [0.975, 0.980] in every run.
- **Witness:** in every arm with o ≥ 0.02, ≥ 0.8 of the over-reading samples have tf > 1.005, the median sf ≤
  1.005, and in c2_ret and c2_both `ret` is the largest median fall.
- **Ratchet:** al_ba_both: b̂ at the end of the app-limited phase ≥ b_sat + 0.03 in ≥ 4 of 8 seeds, with b̂
  falling on few reads; al_ba_fwd and al_ba_none: ≤ b_sat + 0.01 in ≥ 7 of 8 seeds (no post fall, so an
  app-limited sample at ≈ 0.91 C cannot pass b̂). al_ab_both: reported only (Start-up held 16/16 in
  `bbrrs-vs-reference`'s AL90).

### 3.5 Decision rule

- **Return-path mechanism CONFIRMED [sim]** if all of: (a) |o_fwd − o_none| ≤ 0.010; (b) o_ret ≥ 0.02 and
  o_ret ≥ o_both − 0.015; (c) the witness rule above holds in c2_ret and c2_both.
- **REFUTED** if o_fwd − o_none > 0.02, or o_ret < 0.01, or in c2_both fewer than half of the over-reading
  samples have tf > 1.005 (the residual dominates).
- **PARTIAL** otherwise, reported per clause.
- **Host noise (c1s, J = 0 on the VM):** **REPRODUCED** if some c1 noise arm with L_max ≤ 0.25 ms reads
  o − o(c1_none) ≥ 0.05 (the VM's 0.069 minus a grid floor); **NOT REPRODUCED** otherwise, and the VM's c1s
  over-read stays open with the stall models named as tested.
- **Ratchet CONFIRMED [sim]** if the ratchet prediction above holds; otherwise reported per arm.
- The smoke (seed 999, every arm, witnesses only: `unit`, f, stall counts, Start-up share, sample counts and
  truth-map misses) runs before the grid; the grid runs on the same commit.

### 3.6 After the verdict (step 4, registered separately before any variant row)

If the mechanism holds, a correction is derived as a formula (each symbol with provenance; no δ/ρ/hint branch;
continuous), committed with its predicted effect, and only then run as a `cfg(test)` `Rev` variant on the same
arms, the `bbr_rs` and `cc_sim` default suites (with the variant forced on), and the c2 window/collapse tests.
Readouts for it: o on every arm, under-read on the J = 0 arms, `util` and idle epochs on c2_both and on c2 with
±4 ms (C2W), where idling appears.

## 4. Result (scored once as registered; `bbrrs-overread-cause/score.out`)

**What ran.** Registration and harness at `80a8e028` (pushed before any row). Smoke: seed 999, every arm, witnesses
only (`smoke.log`): `unit` 1.00000, f 0.977, truth-map misses 0, stalls firing. Grid: one container
(`rust:1-slim-bookworm`, 12 threads), 144 runs, 599 s, `grid.log`; `score.py grid.log` → `score.out`. No run was
voided or rerun. One scorer fix after the grid: it now skips the `OR jobs=`/`OR wall=` header lines, which carry no
arm (it crashed on them); no statistic changed. **The J = 0 arms are byte-identical across seeds** (nothing random
enters them; the gain cycle is inert, `bbrrs-vs-reference.md` B2), so they are effectively n = 1.
`transport::bbr_rs` 23 passed and `transport::cc_sim` 13 passed (35 ignored) on the harness commit's snapshot.

### 4.1 Readouts [sim] (median over 8 seeds; range of o)

| arm | o | o range | p95 b̂/C | m̂ ms | W/BDP | util | over-reading samples: tf share / sf share / median sf | largest median post fall |
|---|---|---|---|---|---|---|---|---|
| c2_none | +0.0019 | — | 1.0020 | 10.2 | 2.07 | 0.9991 | none | — |
| c2_fwd | +0.0007 | +0.0001…+0.0011 | 1.0017 | 10.1 | 2.06 | 0.9986 | none | — |
| c2_ret | **+0.0510** | +0.0453…+0.0564 | 1.0725 | 9.2 | 2.27 | 0.9985 | 0.617 / 0.685 / 1.0188 | ret +1.14 ms (lag −0.42) |
| c2_both | **+0.0474** | +0.0414…+0.0498 | 1.0669 | 10.0 | 2.46 | 0.9982 | 0.594 / 0.673 / 1.0158 | ret +1.10 ms (lag −0.42) |
| c2_snd05 / snd10 | +0.0052 / +0.0075 | | 1.008 / 1.009 | 10.2 | 2.13 / 2.19 | 0.9990 | 0.14 / 0.11 tf share | proc +0.10 / +0.15 ms |
| c2_rcv05 / rcv10 | +0.0030 / +0.0038 | | 1.004 / 1.005 | 10.2 | 2.12 / 2.18 | 0.9990 | none | — |
| c1_none | +0.0005 | — | 1.0005 | 2.10 | 2.13 | 1.0000 | none | — |
| c1_none_g10 | +0.0011 | — | 1.0011 | 2.02 | 2.04 | 1.0000 | none | — |
| c1_snd010 / snd025 | +0.0016 / +0.0008 | | ≤ 1.0021 | 2.10 | 2.18 / 2.26 | 1.0000 | none | — |
| c1_rcv010 / rcv025 | +0.0016 / +0.0008 | | ≤ 1.0021 | 2.10 | 2.18 / 2.26 | 1.0000 | none | — |

Ratchet (`ORA`), b̂/C at the end of the 0.91 C phase minus at the end of the saturated phase, per seed:

| arm | rise per seed | d/C in the phase |
|---|---|---|
| al_ba_both | +0.019, +0.050, +0.093, −0.016, +0.014, +0.048, −0.012, +0.093 (≥ 0.03 in 4/8); b̂ fell on 3–13 reads per seed | 0.915 |
| al_ba_fwd | +0.001 … +0.003 | 0.914 |
| al_ba_none | 0.000 (8/8) | 0.915 |
| al_ab_both | Start-up held through the 0.91 C phase (share 0.998, b̂ 0.96–0.97 × C); after the switch to bulk 1.04–1.09 | 0.909 |

### 4.2 Verdicts (as registered)

- **Unit: settled.** `unit` = 1.00000 and f = 0.977 in every run: the controller's bytes are the link's bytes, and
  the r4 baseline 1.0235 is 1/f. Sim o and VM o (on C_q) are the same quantity.
- **Mechanism: PARTIAL.** (a) forward-only = none (|Δo| 0.0012) ✓; (b) return-only +0.051 ≥ both − 0.015 ✓;
  (c) the witness failed: only 0.59–0.62 of the over-reading samples carry the excess in the registered timing
  factor (rule ≥ 0.8), and their median service factor is 1.016–1.019 (rule ≤ 1.005). `ret` is the largest fall
  in both arms ✓. So the over-read needs return-path delay variation and nothing on the forward path; the
  per-sample split is not yet shown (§5.1).
- **Host noise at c1: NOT REPRODUCED.** No stall model over-reads at c1 (o ≤ +0.0016 against the VM's +0.069), and
  at c2 the sender stall adds ≤ +0.006 and the receiver stall ≤ +0.002, as §2.2 predicted against the reviewer's
  "same term". The VM's c1s over-read is not explained by these models while the link is saturated.
- **Ratchet: CONFIRMED** by the rule (al_ba_both ≥ 0.03 in 4/8; controls ≤ 0.003 in 8/8). It is not monotone:
  b̂ fell on 3–13 reads per seed and two seeds ended below their saturated value. The arms show the rise needs
  return-path variation; they do not split raise-only admission from the empty queue no longer absorbing forward
  jitter (§5.3).

### 4.3 Predictions scored

Held: every o band in §3.4 (c2_none, c2_fwd, c2_ret, c2_both, all stall arms at c2 and c1, c1_none); unit and f;
`ret` as the largest fall. Missed: c1_none_g10 reads +0.0011, above c1_none's +0.0005 (its ≤ 0.010 bound held);
the witness clause (above); al_ba_both's b̂ is not monotone.

**Scope.** The sim reproduces +0.047–0.051 at c2 from return-path jitter alone, about half of the VM's +0.09. The
rest of c2's VM excess and all of c1s's are open.

## 5. Post hoc, and the correction (registered here, before any row of it)

Everything in this section is outside §3's registered set. It is written and pushed before its rows run.

### 5.1 A witness that reads R without the send-tick map

`lag` falls by −0.419 ms in c2_ret, c2_both and al_ab_both alike: 4 × 1 309 B / C. At R ≈ 22 ms that is
0.019, the median sf − 1. So the service-factor excess looks like the registered witness's map, which reads a
send tick by its **last** datagram: after compressed ACKs the sender sends bursts in one tick, so a packet
mid-burst is read as arriving a few packets late, which shortens R at the start. **R′** reads the receiver span
between the largest arrivals the two ACKs carry, R′ = srv_arr_max(a_k) − srv_arr_max(a_j): exact at the start,
too long at the end when k is not its frame's largest (so it over-states tf; the two witnesses bracket it).

- **Prediction:** over the over-reading samples in c2_ret and c2_both, median sf′ = (B/C)/R′ ≤ 1.005 and the
  share with tf′ = R′ / max(S, A) > 1.005 ≥ 0.8.
- **If sf′ stays ≈ 1.019**, B counts about four packets the span did not carry: a second mechanism (per-packet
  sampling at frame edges), which a longer span would not fix.
- **Identity of the rerun:** the default rerun's `OR` fields must equal `grid.log` per seed (the edits are
  witness-only and new arms).

### 5.2 c1s is app-limited on the VM: a new hypothesis

`store-inputs-bbrrs/alcheck.out`: on every c1s path-row about 38 000–44 000 samples per s are rejected as
app-limited (≈ 0.4–0.5 of the acked packets at 1 Gbit/s), on every LATE tick [rows]. d/C_q is not checked here.
§2.2's "little over-read" for receiver stalls assumed a busy bottleneck (the largest acked arrived just before the
ACK). Under an app-limited, bursty source the arrivals are sparse, so a stall can hold the start ACK's largest
packet for up to L, while the 1 ms source bursts supply forward rises; and app-limited samples are admitted
raise-only.

Arms (c1 link, bulk to 2 s, then 0.9 C in 1 ms chunks, 10 s; readouts at t ≥ 2 s): c1_al_none, c1_al_snd025,
c1_al_snd050, c1_al_rcv010, c1_al_rcv025, c1_al_rcv050.
- **Predictions:** c1_al_none o ≤ 0.01; c1_al_rcv025 o − o(c1_al_none) ≥ 0.03, rising with L (rcv010 < rcv025 <
  rcv050); sender stalls ≤ 0.02 above c1_al_none.
- **Rule:** **REPRODUCED (app-limited host noise)** if a receiver or sender arm with L_max ≤ 0.25 ms reads
  o − o(c1_al_none) ≥ 0.05; the 0.5 ms arms are the dose check, not the rule.

### 5.3 Splitting the ratchet

`al_ba_ret` (forward 0, return ±3 ms; as al_ba_both otherwise). **Prediction:** rises ≥ 0.03 in ≥ 4/8 like
al_ba_both, so the return-path fall plus raise-only admission suffices and forward jitter is not needed.

### 5.4 The correction (formula first)

The over-read is the upper extreme, over every admitted sample in 10 rounds, of m / (R − m) with
m = min(Δfwd, −Δpost) bounded by the return path's delay range, not by R. Two levers follow from the formula:
lengthen R, and require more than one late start ACK.

```text
ρ_K  = B_K / max(S_K, A_K)      the sample over K chained flights: its start is the start of the
                                previous flight's sample (rec(j).start for the packet j acked at a_j)
ρ    = min(ρ_1, ρ_2)            k2min (the candidate)
ρ    = ρ_2                      k2 (the 1/K check)
e_2  ≈ m_2 / (R_2 − m_2),  R_2 ≈ 2 R_1        so k2 roughly halves the excess
```

| symbol | provenance |
|---|---|
| B_K, S_K, A_K | the sampler's own quantities (B:383–402), over K flights; the chain is one stored start per send record |
| K = 2 | **declared**: the smallest K for which an over-read of the min needs two start ACKs, one flight apart, both late with the forward path rising; and for which the bound halves |
| min | declared: a min of two samples over-reads only if both do |
| guard, filter, app-limited rule | unchanged (the guard reads the one-flight interval; the app-limited bit is k's own, so a two-flight span across a phase change is not flagged) |

No δ, ρ (retention) or hint enters, no threshold: ρ is continuous in every input. It is a `cfg(test)` `Rev`
switch (`k2`, `k2min`); `OR_FORCE_VAR=k2|k2min` turns it on in every controller a test builds, so the default
suites run under it. The release binary must stay identical (sha at base `1d3b4cd8` against the head).

**Predictions (variant against default on the same arms, seeds 601–608):**
- k2: o(c2_both) and o(c2_ret) ∈ [0.35, 0.65] × default (the 1/K shape);
- k2min: o(c2_both) ≤ 0.5 × default; o on every J = 0 arm ≥ −0.010 (no under-read beyond 1 %);
- util on c2_both ≥ default − 0.005; idle epochs on c2w_both (±4 ms) ≤ default + 3 of all epochs;
- al_ba_both under k2min: rise ≥ 0.03 in ≤ 2 of 8;
- `transport::bbr_rs` (23) and `transport::cc_sim` (13) default suites pass with `OR_FORCE_VAR` = k2 and k2min;
  `c2_stale_collapse_readouts` reported for default and k2min.
- **Rule: k2min is the VM candidate** if its o(c2_both) ≤ 0.5 × default, every J = 0 arm ≥ −0.010, util and
  idle hold as above and the suites pass; otherwise no candidate, and the K10 verdict rests on §4 alone.
- k2min thins the ratchet's admissions; it does not remove the raise-only rule that causes it.
