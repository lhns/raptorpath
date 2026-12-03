# bbrrs-stamp-gap: can a stamp-to-wire gap make c1s's +0.07 at J = 0? (registered 2026-12-03, before any row)

Question (`cc-defect-bbrrs-bhat-overread`, c1s remainder): on the VM `bbr_rs`'s b̂ reads 1.069 × C_q at c1s with
J = 0 (`store-inputs-bbrrs.md` §6.3). In `cc_sim` no host-stall model and no uniform poll grid reproduces it
(`bbrrs-overread-cause.md` §4, §6.2, §10: c1 ≤ +0.003). quinn stamps a poll's datagrams with the poll's `now`,
and they reach the wire later, by however long the rest of the poll and the socket write take. This screen adds
that gap.

Tags: **[code]**, **[sim]**, **[inferred]** as in `bbrrs-overread-cause.md`. `S:` = `raptorpath/src/transport/cc_sim.rs`.

## 1. The model [code]

Per client poll at τ that sends anything, one draw g ~ U(0, L]; the poll's datagrams enter the link at
t_wire = max(τ + g, the previous poll's t_wire), so the wire order stays the stamp order (the gap is the same
thread's write finishing later, not reordering). The controller and quinn see the stamp τ (`on_sent`'s `now`);
`wire_sent` keeps τ, so the one-way delay printed is stamp → server arrival, the identity's fwd. The draws use
their own RNG stream (`gap_rng`), so a stall arm crossed with a gap keeps its stall sequence. With
`stamp_gap = None` no draw happens: every existing arm is unchanged.

**L, the dial's scale (from the VM):** c1 driver poll gaps 230–620 µs (the coordinator's reading of the deep
gauge rows); endpoint-driver polls ≥ 1 ms on some rows (`quinn-stamp-main.md` §1.3: c8 ≥ 1 ms on 60 of 114
path-rows, ≥ 2 ms on 27, max 8.2 ms). **Plausible L, declared: ≤ 2 ms.**

## 2. What the identity predicts (formula first)

From `bbrrs-overread-cause.md` §2.1 (accounting identity; s = the stamp):

```text
ρ/C = sf × tf ,  tf = R / (R − m) ,  m = min(Δfwd, −Δpost) ,  S = R − Δfwd ,  A = R + Δpost
with the gap:   fwd_x = g_x + (wire → arrival)_x    so   Δfwd gains g_k − g_j ;   Δpost is untouched
```

- The gap enters **fwd only**, like forward jitter, and it is uncorrelated with the post-receiver delay. It can
  supply the rise (g_k > g_j), never the fall. An over-read still needs −Δpost > 0, and at J = 0 the post
  delay varies only by the client's poll (one 50 µs tick) and, in the stall arms, by the sender stall
  (≤ 0.25 ms). So the bound on the excess is what the gap-free arms already have: ≤ 50 µs / (R − 50 µs) ≈ 0.025
  without stalls, ≤ 0.25 / (2.1 − 0.25) ≈ 0.14 with them, and those arms read +0.0005 and +0.0008.
- **Saturated:** the standing queue (W/BDP ≈ 2.1 at c1, ≈ 2.3 ms of queue) absorbs a gap ≤ L: arrivals are set by
  the queue tail, so R and the arrivals barely move. Prediction: no effect.
- **App-limited** (empty queue): the gap reaches the arrivals. A sample with g_j > g_k has R < S, A ≈ R, so
  ρ = B/S, the send rate; one with g_j < g_k has ρ = B/R < B/S. Neither exceeds the send rate, which is the 0.9 C
  source. Prediction: no over-read.
- So the identity predicts that **no forward-side stamp noise can make c1s's over-read at J = 0**; what is left
  must make a post-receiver fall: batching on the ACK path (GSO/GRO receive batching, the client handling a
  batch of ACKs in one poll).

## 3. Arms, readouts, predictions, rule

`cc_sim`, c1 link (1 Gbit/s, D 1 ms, J = 0), 10 s, `bbr_rs` default, seeds 601–606 (n = 6), readouts as
`bbrrs-overread-cause.md` §3.3 and §10 (o, p95, b̂/C min and p5, one-way delay p5/p50/p95, m̂, W/BDP, util,
the shadow pin):

| arm | L | also | baseline (same commit) |
|---|---|---|---|
| gap_c1_L0250, _L0620, _L1000, _L2000 | 250, 620, 1000, 2000 µs | — | c1_none |
| gap_c1s_L0250 … _L2000 | same | sender stall p 0.02, L_max 0.25 ms | c1_snd025 |
| gap_c1al_L0620, _L2000 | 620, 2000 µs | bulk to 2 s, then a 0.9 C source in 1 ms chunks | c1_al_none |

**Predictions:** every gap arm within +0.010 of its baseline; o ≤ +0.010 everywhere; b̂/C min ≥ 0.99 in the
saturated arms; the one-way delay p50 changes by ≤ 0.1 ms in the saturated arms (the queue absorbs the gap) and
grows by at least L/2 in the app-limited arms (the max() chain adds to the mean); the shadow pin 0 mismatches.

**Rule:** if some arm with L ≤ 2 ms reads o ≥ +0.07, the gap can carry c1s's remainder: **propose the VM gauge**
(the runtime's own clock minus quinn's stamp at `on_sent`, per send, riding the stack session). Otherwise **NOT
REPRODUCED**: the stamp gap is ruled out as the cause, and what remains is a post-receiver fall at J = 0, i.e.
GSO/GRO receive batching on the ACK path.

**Release binary:** all changes are in `cc_sim.rs` (a `cfg(test)` module); the release sha must equal main's,
checked by building both from `raptorpath/`.

## 4. Result [sim] (scored once; `bbrrs-stamp-gap/gap.log`, `gap.py gap.log` → `gap.out`)

**What ran.** `61fb522d` (pushed before any row), one container, 12 threads, 84 runs (the `c1_none` prefix also
picked up `c1_none_g10`, unscored), 665 s. Release binary built from `raptorpath/`:
`9357557f9d0e847a3e6e41a5eb230882a7f8a3f57b68fb1582e31c63434071b5`, equal to base `1d3b4cd8` and to main's code
at `4c8702ae` (`bbrrs-overread-cause.md` §6.6). The shadow pin read 0 mismatches in every row.

| arm | o (range) | o − baseline | b̂/C min / p5 | one-way delay p5 / p50 / p95 ms (p50 − baseline) | m̂ ms | W/BDP | util |
|---|---|---|---|---|---|---|---|
| c1_none | +0.0005 | — | 1.0005 / 1.0005 | 3.15 / 3.18 / 3.20 | 2.10 | 2.13 | 1.0000 |
| gap_c1_L0250 | +0.0009 (+0.0003…+0.0016) | +0.0004 | 1.0010 / 1.0010 | 3.30 / 3.33 / 3.35 (+0.15) | 2.17 | 2.21 | 1.0000 |
| gap_c1_L0620 | +0.0008 (+0.0000…+0.0020) | +0.0003 | 1.0008 / 1.0008 | 3.41 / 3.43 / 3.45 (+0.25) | 2.23 | 2.25 | 1.0000 |
| gap_c1_L1000 | +0.0005 (+0.0000…+0.0017) | +0.0000 | 1.0005 / 1.0005 | 4.01 / 4.03 / 4.05 (+0.85) | 2.52 | 2.55 | 1.0000 |
| gap_c1_L2000 | +0.0011 (+0.0000…+0.0018) | +0.0006 | 1.0011 / 1.0011 | 4.31 / 4.33 / 4.36 (+1.15) | 2.67 | 2.71 | 1.0000 |
| c1_snd025 | +0.0008 | — | 1.0000 / 1.0000 | 3.40 / 3.45 / 3.64 | 2.10 | 2.26 | 1.0000 |
| gap_c1s_L0250 | +0.0010 | +0.0002 | 1.0002 / 1.0005 | 3.60 / 3.64 / 3.81 (+0.19) | 2.20 | 2.36 | 1.0000 |
| gap_c1s_L0620 | +0.0011 | +0.0003 | 1.0001 / 1.0002 | 3.75 / 3.81 / 3.99 (+0.36) | 2.27 | 2.45 | 1.0000 |
| gap_c1s_L1000 | +0.0008 | +0.0000 | 1.0002 / 1.0005 | 4.25 / 4.30 / 4.46 (+0.86) | 2.52 | 2.69 | 1.0000 |
| gap_c1s_L2000 | +0.0009 | +0.0001 | 1.0002 / 1.0003 | 5.05 / 5.11 / 5.29 (+1.66) | 2.92 | 3.09 | 1.0000 |
| c1_al_none | +0.0019 | — | 1.0005 / 1.0019 | 1.05 / 1.46 / 1.88 | 2.10 | 2.13 | 0.9017 |
| gap_c1al_L0620 | +0.0033 | +0.0014 | 1.0008 / 1.0026 | 1.38 / 1.85 / 2.35 (+0.39) | 2.10 | 2.14 | 0.9017 |
| gap_c1al_L2000 | +0.0025 | +0.0006 | 1.0011 / 1.0024 | 2.35 / 2.99 / 3.62 (+1.53) | 2.52 | 2.56 | 0.9016 |

**Scored:**
- **o: prediction held everywhere.** The largest gap arm reads +0.0033 (gap_c1al_L0620); the largest rise over
  its baseline is +0.0014 (prediction ≤ +0.010). No under-read (b̂/C minimum ≥ 1.0001).
- **One-way delay, saturated: prediction missed** (≤ 0.1 ms predicted; +0.15 to +1.66 ms read). The queue does
  not absorb the gap, because the controller's m̂ is read from the stamps and so includes it (2.10 → 2.67 ms at
  L = 2 ms): the window T = 2·b̂·m̂ grows with it, and the queue grows with the window (W/BDP 2.13 → 2.71)
  [inferred from the m̂ and W/BDP columns]. The gap moves m̂ and the queue, not b̂. App-limited: +0.39 and
  +1.53 ms, at least L/2 as predicted.
- **Rule: NOT REPRODUCED.** No arm with L ≤ 2 ms comes near +0.07, alone, with the sender stall, or under the
  app-limited source. The identity's reading holds: a stamp-to-wire gap enters the forward delay only, and at
  J = 0 nothing supplies the post-receiver fall an over-read needs. **No VM stamp gauge is proposed for b̂.**
- **What remains for c1s's +0.07** [inferred]: a post-receiver fall at J = 0 on the VM, i.e. batching on the ACK
  path: GRO on the client coalescing ACK datagrams, and the client's endpoint driver handling a batch of ACKs in
  one poll after a long poll (`quinn-stamp-main.md`: endpoint polls ≥ 1 ms on some rows). Next step: an
  ACK-path batching arm in `cc_sim` (ACKs released to the client in bursts of k or after a held poll), with
  the same identity prediction (it supplies the fall; the rise comes from the ack-clocked burst, as at c2).
