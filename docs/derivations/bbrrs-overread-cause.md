# bbrrs-overread-cause: why our BBR's b̂ reads above the link (registered 2026-12-03 before any scored row; results, post-hoc and verdict appended)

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
only (`smoke.log`), run on the pre-registration snapshot `29b111c5` (different default seed and witness
counting, not the grid's commit); it also printed `sets` (rate samples), about 100× fewer on the return-jitter
arms than on the rest, seen before the grid: `unit` 1.00000, f 0.977, truth-map misses 0, stalls firing. Grid: one container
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

## 6. Post-hoc results (§5, scored once; `posthoc.log`, `posthoc-score.out`, `posthoc.out`)

**What ran.** §5 at `12843cec` (pushed before its rows): one container, default then k2 then k2min, seeds
601–608, 208 runs per variant; then the forced suites, `c2_stale_collapse_readouts`, and the release build.
**Identity:** the default rerun's 144 registered `OR` lines equal `grid.log` byte for byte, so the post-hoc
witness reads the same runs.

### 6.1 The R′ witness: the excess is all timing [sim]

| arm | over-reading samples | tf′ > 1.005 | sf′ > 1.005 | median sf′ | median tf′ | forward rise R′ − S | post fall R′ − A |
|---|---|---|---|---|---|---|---|
| c2_ret | 23 729 | 1.000 | 0.000 | 0.991 | 1.044 | 1.10 ms | 1.11 ms |
| c2_both | 28 696 | 1.000 | 0.000 | 0.992 | 1.038 | 1.06 ms | 1.07 ms |
| c2w_both (±4 ms) | 18 520 | 1.000 | 0.000 | 0.990 | 1.050 | 1.30 ms | 1.35 ms |
| al_ba_both | 4 527 | 1.000 | 0.000 | 0.990 | 1.048 | 1.14 ms | 1.16 ms |
| c2_snd05 / snd10 | 1 747 / 4 349 | 1.000 | 0.000 | 1.000 | 1.006 | 0.17 / 0.33 ms | 0.12 / 0.15 ms |

- **Prediction held** (sf′ ≤ 1.005, tf′ share ≥ 0.8). The registered witness's sf excess was its send-tick map
  (the −0.419 ms `lag` = 4 packets), not bytes outside the span: with R′, B never exceeds what the bottleneck
  carried (sf′ < 1 on every over-reading sample), so no second mechanism is needed. Caveat: R′ over-runs at the end, which biases sf′ low and tf′ high, and
  with ρ/C = sf′·tf′ the two shares are one fact; the honest statement is the bracket, median sf between 0.991
  (R′) and 1.019 (registered map), with §2 giving ≤ 1.
- R′ over-states tf at the end (§5.1), the registered map under-states it at the start: the two bracket it, and
  with either one the over-reading samples are those with a forward rise and a post fall of about 1.1 ms on a
  span of about 22 ms, ±3 ms return jitter, as §2.1's m / (R − m) says (1.1 / (22 − 1.1) = 0.053 per extreme
  sample; the filter's median reads +0.047–0.051).
- The rise and the fall are equal in size: one event (compressed ACKs from the return FIFO) makes both, since the
  ack-clocked sender answers a compressed ACK batch with a burst [inferred from the equal sizes].
- **Mechanism: supported [sim]** for c2's return-path jitter by the post-hoc witness; the registered verdict
  stays PARTIAL. A clean confirmation would restrict samples to send ticks carrying exactly one datagram,
  where the registered map is exact (not run).

### 6.2 c1s app-limited: NOT REPRODUCED [sim]

c1_al_none +0.0019; sender stalls +0.0021 (0.25 ms), +0.0018 (0.5 ms); receiver stalls +0.0028 (0.1 ms),
+0.0020 (0.25 ms), +0.0026 (0.5 ms). No arm over-reads (no over-reading sample at all), predictions missed
(rcv025 ≥ +0.03). With the source at 0.9 C the stalls do not produce a forward rise with a post fall in the same
sample. **The VM's c1s over-read (+0.069, J = 0) is not explained by any host-noise model tried**: sender or
receiver stalls, saturated or app-limited, 0.1–0.5 ms. Untested candidates [inferred]: quinn's send stamps are
the per-poll `now` while a_e is the runtime clock (two clocks in one sample: S on one, A on the other); GSO/GRO
batching (netem charges and delays a GSO skb as one unit). Open.


Note: c1_al_snd025 and c1_al_snd050 delivered 0.85 and 0.81 × C, not 0.90: the stalled client skips source
chunks. The null stands (b̂ still at +0.002).

### 6.3 The ratchet needs only the return path [sim]

al_ba_ret (forward 0, return ±3 ms) rises +0.001, +0.011, +0.021, +0.054, +0.022, +0.033, +0.055, +0.007
(≥ 0.03 in 3 of 8; prediction 4 of 8, missed by one); al_ba_fwd ≤ +0.003. The rise does not need forward jitter;
it is the same timing term admitted raise-only. Like al_ba_both it is not monotone (3–8 falls per seed).

### 6.4 The correction, k2 and k2min [sim] (`variants.py posthoc.log` → `variants.out`)

| arm | o default | o k2 | o k2min | k2min / default | util default / k2min | idle epochs default / k2min |
|---|---|---|---|---|---|---|
| c2_both | +0.0474 | +0.0362 | **+0.0272** | 0.57 | 0.9982 / 0.9981 | 0/32 / 0/32 |
| c2_ret | +0.0510 | +0.0353 | +0.0271 | 0.53 | 0.9985 / 0.9985 | 0/32 / 0/32 |
| c2w_both (±4 ms) | +0.0536 | +0.0381 | +0.0279 | 0.52 | 0.9967 / 0.9975 | 2/32 / 2/32 |
| al_ba_both | +0.0751 | +0.0404 | +0.0277 | 0.37 | (app-limited) | — |
| c2_snd10 | +0.0075 | +0.0041 | +0.0018 | — | 0.9990 / 0.9990 | 0/32 / 0/32 |
| every J = 0 arm (c2, c1, c1 app-limited) | +0.0005 … +0.0038 | −0.0001 … +0.0022 | −0.0001 … +0.0015 | — | unchanged | unchanged |

Ratchet (rise per seed, al_ba_both): default ≥ 0.03 in 4/8; k2 0/8 (max +0.025); k2min 0/8 (max +0.026).
al_ba_ret: 3/8, 1/8, 0/8.

- **k2 does not show the 1/K shape:** it removes 24–31 % at c2 (predicted 35–65 % of the excess left, i.e. a
  ≈ 50 % cut). Doubling R does not halve the extreme m / (R − m): over two flights the forward rise and the post
  fall reach further [inferred].
- **k2min misses the registered rule by 0.07:** o(c2_both) is 0.57 × default (rule ≤ 0.5). Every other clause
  holds: no under-read on any J = 0 arm (min −0.0001), util −0.0001 on c2_both, C2W idle epochs 2/32 both,
  W/BDP 2.46 → 2.25 on c2_both. **By the rule, no VM candidate.**
- k2min removes 43–48 % of the over-read at c2, nearly all of the sender-stall term, and the ratchet in this sim
  (0/8), with no util or idle-epoch cost (loss off, n = 8); but it is a statistical thinning, not a fix: the raise-only admission that makes
  the ratchet is unchanged, and the remaining +0.027 is the same timing term.

### 6.5 Suites, collapse readout, release identity (`suites.log`)

- `OR_FORCE_VAR=k2`: `transport::bbr_rs` 23 passed, `transport::cc_sim` 13 passed.
- `OR_FORCE_VAR=k2min`: `transport::bbr_rs` 23 passed; **`transport::cc_sim` 11 passed, 2 failed** (both pass on
  the same commit unforced):
  - `quinn_bbr_with_the_per_flight_sampler_reads_the_link_on_a_1ms_grid` (stock quinn plus our sampler, 1 ms
    grid): b̂'s minimum over [2, 12] s reads 0.419 × link against the gate's 0.5 (default 0.539; median 1.042
    against 1.081). An under-read of the min of two samples on the coarse grid.
  - `probe_rtt_min_does_not_ratchet_up_under_jitter` (T6): m̂ at the ProbeRtt exits [11.35, 9.2, 8.6, 11.3, 11.25,
    11.85] ms, last three 1.75 ms above the first three (gate 1.0 ms). Default reads [11.65, 12.35, 10.3, 8.0,
    8.85, 11.75], inside the same range; the gate compares means of three noisy exits, so this reads as the
    gate's noise rather than a ratchet [inferred], but it is a red gate.
- `c2_stale_collapse_readouts` (its `default` row, payload unit): b̂/link 1.054 → 1.024 with k2min (1.050 → 1.020
  planted), share(W < 0.5 BDP) 0 in both.
- **Release binary** (`cargo build --release --locked --bin raptorpath`, fresh target volume each, same paths):
  head `12843cec` `aef91a56…c87c2f2` (reproduced on two volumes), base `1d3b4cd8` `9c60865d…62fa0621`. `.text` and
  `.rodata` are identical; the binaries differ in **3 bytes of `.data.rel.ro`**, read as panic-location line numbers in
  `bbr_rs.rs` shifted by the inserted `cfg(test)` lines [inferred: not decoded]. No instruction or constant differs, so behaviour is
  unchanged, but §3.1's "unchanged by construction" was wrong about the bytes. The commit carries ADR-0082's
  `binid: expected-change` line. (An earlier base build on the head's
  target volume reused the head's artefacts, since `git archive` stamps sources with the commit time, and was
  discarded.)

**k2min fails its registered rule twice** (0.57 > 0.5; two red default-suite gates). **No VM candidate from the
correction.**

## 7. What it says

### 7.1 Cause [sim, code]

```text
ρ/C = sf × tf ,  sf = (B/C)/R ≤ 1 ,  tf = R / (R − m) ,  m = min(Δfwd, −Δpost)
b̂/C − 1 = the 10-round extreme of m/(R − m)
```

The per-flight sample over-reads only where, across the sample, the forward delay rose and the
post-receiver delay fell; the excess is the smaller of the two over the span. In `cc_sim`, return-path jitter
alone gives +0.051 at c2 (both directions +0.047, forward only +0.001, none +0.002), and the over-reading
samples carry a forward rise and a post fall of about 1.1 ms each on a 22 ms span, with no bytes outside the span
(sf′ < 1). One event makes both: the return FIFO compresses ACKs, and the ack-clocked sender answers with a burst
[inferred]. Host stalls of 0.1–1 ms add ≤ +0.006 (sender) and ≤ +0.002 (receiver), saturated or app-limited.

This is about half of the VM's c2 reading (sim +0.047–0.054 at ±3–4 ms, loss off; VM +0.088–0.095 on c2-type
legs, which carry GE loss, so the comparison crosses a loss difference the sim did not model) and nothing of c1s
(VM +0.069 at J = 0, sim ≤ +0.003 in every model tried). Both remainders are open.

### 7.2 The ratchet [sim, code]

Under a 0.91 C source with return jitter, the same timing term is admitted raise-only (B:406–411) and the filter
ages only on admission, so b̂ climbs: +0.03 to +0.09 in 4 of 8 seeds over 26 s (al_ba_both), 3 of 8 with return
jitter alone, never without return jitter. It is not monotone (falls on 3–13 reads per seed: non-app-limited
samples still arrive at 0.91 C).

### 7.3 Correction

There is no exact correction without a receiver clock: m is not observable from the sender (S and A give only
Δfwd + Δpost). The two-flight min (k2min) removes 43–48 % of the excess at c2, the sim's ratchet, and the
sender-stall term, with no util, idle-epoch or J = 0 cost (loss off, n = 8); but it misses its registered rule
(0.57 × default against ≤ 0.5) and turns two default-suite gates red (a 1 ms-grid lower bound, and T6's noisy
ratchet gate). It is not proposed. k2 (two flights alone) removes 24–31 %, not the 1/K the bound suggested.

### 7.4 K15 (start-up hold) [code]

No effect. The held start-up window is St1's `acked_bytes < init_cwnd` clause (B:1673): the window grows by every
acked byte until one initial window has been acked, so it reaches 2 × init_cwnd whatever b̂ reads; b̂ enters
Start-up only through T(2.885) = 2.885 · b̂ · m̂, which stays below the held window on the AL rows
(`bbrrs-vs-reference.md` §3.4 item 5). In ProbeBw the window is T(2) + A ∝ b̂, so the over-read inflates the
gate's β (∝ cwnd) by the same +5–9 %, and k2min would cut that by about half; that is not the hold.

## 8. Proposals (for the coordinator; the roadmap and ledger are not edited here)

**K10 verdict proposal: DEFECT (rate input); the headroom question is not settled.** b̂ reads C·(1 + extreme m/(R − m)): a timing artefact of
max-filtered ack-span samples, not a property of the link, and under raise-only admission it climbs while
app-limited (+0.03 to +0.09 in 26 s, not monotone). Removing 43–48 % of it (k2min; loss off, n = 8, util and
idle epochs only) changed neither util nor idle epochs on c2 and C2W (W/BDP 2.46 → 2.25 on c2_both), but k2min
also turned two gates red, one on the window path (T6), so "the window does not need it" is not shown. Any headroom the window wants belongs in
its own term (A, the cwnd gain), stated, not in the rate. The fix is not found: k2min is the best tried and is
not proposed (§7.3).

**Proposed node text (`cc-defect-bbrrs-bhat-overread`):** "Our BBR's rate estimate over-reads where the ACK
return path's delay varies. A rate sample reads high when, across it, the forward delay rose and the return delay
fell; the 10-round max keeps the extreme. In the simulator return jitter alone gives +5 % at c2 and forward
jitter none; under an app-limited source the same term is admitted raise-only and ratchets. It explains about
half of the VM's +9 % at c2 and none of c1s's +7 % at J = 0 (host stalls do not reproduce it). A two-flight
min removes 43–48 % with no util or idle-epoch cost but misses its rule and reddens two gates; no fix is proposed. Ledger
K10: DEFECT (rate input)." State: measured; outcome: mechanism found (partial: VM remainder open).

**VM candidate for the next batched session (gauge-only; no binary change; needs two `lib.sh` scenarios, a
harness change):** `RWM_QUIC_CC=bbr_rs`, Bulk, reading `[QCC]` qbw against C_q per leg:

| cell | netem | rows | sim prediction |
|---|---|---|---|
| c2 (both directions ±3 ms) | as today | 6 | +0.09 (the VM's own) |
| c2-fwdj (jitter on `cli` only) | data direction ±3 ms, ACK direction 0 | 6 | ≈ the J = 0 cell |
| c2-retj (jitter on `srv` only) | data 0, ACK direction ±3 ms | 6 | ≈ c2 |
| c2r10 (exists: c2 with J = 0) | no jitter | 6 | the host-noise floor at c2 |

Bands: the return path carries it if fwdj reads within 0.01 of c2r10 and retj ≥ c2 − 0.015. It answers, on the VM, whether the return path carries all of c2's +0.09 (retj ≈ c2, fwdj ≈ c2r10), and gives
c2's J-independent floor to set beside c1s's +0.069. Off-Bulk stages are not needed: no engine change is
guarded. If c2r10 reads well above 0 (as c1s does), the next step is the c1s remainder: the two-clock sample
(quinn's per-poll send stamps against the runtime ack clock) and GSO/GRO batching, untested here.

## 9. Files (`bbrrs-overread-cause/`)

| file | what |
|---|---|
| `score.py` | the registered scorer (§3.3–3.5) |
| `smoke.log`, `grid.log`, `score.out` | the registered smoke, grid (`80a8e028`) and its score |
| `posthoc.log` | §5's rows (`12843cec`): default (the 144 registered rows reproduced, plus the new arms), k2, k2min |
| `posthoc-score.out` | `score.py posthoc.log` for default, k2, k2min |
| `posthoc.py`, `posthoc.out` | the R′ witness (§6.1) |
| `variants.py`, `variants.out` | default vs k2 vs k2min and §5.4's rule (§6.4) |
| `suites.log` | forced suites, the collapse readout, the head release sha, and the rerun of the two red gates |

Harness: `overread_arms` in `raptorpath/src/transport/cc_sim.rs` (`#[ignore]`):
`OR_VAR=<default|k2|k2min> OR_ARMS=<prefixes> BBRGP_THREADS=12 cargo test --release -p raptorpath --lib
transport::cc_sim::overread_arms -- --ignored --nocapture`.
