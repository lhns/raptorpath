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
