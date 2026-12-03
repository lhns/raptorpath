# bbrrs-ack-batch: can ACK-path batching make c1s's +0.07 at J = 0? (registered 2026-12-03, before any row)

Question (`cc-defect-bbrrs-bhat-overread`, c1s remainder): b̂ reads 1.069 × C_q at c1s with J = 0 on the VM.
In `cc_sim`, host stalls, a uniform poll grid and a stamp-to-wire gap all stay ≤ +0.004
(`bbrrs-overread-cause.md` §4, §6.2, §10; `bbrrs-stamp-gap.md` §4). By the identity, an over-read at J = 0
needs a **fall in the post-receiver delay** across a sample, and none of those arms supplies one. Batching on
the ACK path does: GRO coalescing ACK datagrams at the client, or the client's endpoint driver holding received
datagrams through a long poll while the connection keeps sending.

Tags as in `bbrrs-overread-cause.md`. `S:` = `raptorpath/src/transport/cc_sim.rs`.

## 1. The models [code]

`Ovr.ack_batch` (default `None`: every existing arm unchanged; own RNG stream `ack_rng`):
- **Burst k (GRO-like):** ACK datagrams reaching the client are held until k are waiting, or the oldest has
  waited 1 ms (the flush cap, declared, so a slow ACK stream is not held without bound); then all held datagrams
  reach the connection in the same client poll. k = 2, 4, 8, 16.
- **Held poll P:** per 50 µs client tick, with probability p = 0.02 (the stall arms' rate), the receive path stops
  for P: datagrams arriving meanwhile are delivered together at its end. Sending, pacing and timers go on. P =
  0.25, 1, 2 ms. **This is what separates it from the sender-stall arms**, where the client also stopped sending:
  there S grew by the stall as A did, which cancelled (`bbrrs-overread-cause.md` §2.2).

Witness per run: `ackb=<deliveries of more than one held datagram>/<held polls started>`.

## 2. What the identity predicts (formula first)

```text
ρ/C = sf × tf ,  tf = R / (R − m) ,  m = min(Δfwd, −Δpost) ,  b̂/C ≤ the window's extreme of tf
post_x = a_x − arr_x  gains the hold h_x of x's ACK:   Δpost = (h_k − h_j) + (the batching-free Δpost)
```

- **Burst k:** a burst's first ACK waits for the k − 1 behind it, its last waits 0. With ACKs δ apart, a sample
  starting on a burst's first ACK and ending on another burst's last ACK has a post fall of up to
  F = (k − 1)·δ. δ ≈ 50 µs at c1 (the server's 50 µs poll sends about one ACK per tick while data arrives every
  10.5 µs) [inferred; the witness counts check it], ≈ 100–200 µs at c2.
- **Held poll P:** the ACK that arrived first in the hold waits P, the last about 0: F ≤ P.
- **The rise:** the fall over-reads only up to the forward rise in the same sample (m = min). While the ACKs are
  held the window fills and the sender stops; at release the freed window goes out as a burst at the pacing rate,
  so the queue, and the forward delay, rise behind it: the same pairing as c2's compressed ACKs (§6.1 there,
  rise ≈ fall).
- **Bound on o** with R ≈ 4 ms at c1 (one RTT with the standing queue: m̂ 2.1 ms, one-way delay 3.2 ms) and
  R ≈ 22 ms at c2:

| arm | F | bound F / (R − F) | predicted o (0.3–1 × bound when saturated) |
|---|---|---|---|
| ackb_c1_k02 / k04 / k08 / k16 | 50 / 150 / 350 / 750 µs | 0.013 / 0.039 / 0.096 / 0.23 | ≤ 0.013 / 0.012–0.039 / 0.029–0.096 / 0.07–0.23 |
| ackh_c1_P025 / P100 / P200 | 0.25 / 1 / 2 ms | 0.067 / 0.33 / 1.0 | 0.02–0.067 / 0.10–0.33 / ≥ 0.10 |
| ackb_c2_k08 | ≈ 0.7–1.4 ms | 0.03–0.07 | 0.01–0.07 |
| ackh_c2_P100 | 1 ms | 0.048 | 0.014–0.048 |
| app-limited c1 (ackb_c1al_k04, k16; ackh_c1al_P100) | as above | as above | ≤ +0.02: the 0.9 C source does not fill the window, so a release triggers no burst and no rise |

- The registered c1 baselines (gap-free, batching-free) read +0.0005 (c1_none), +0.0019 (c1_al_none), c2_none
  +0.0019.

## 3. Arms, readouts, rule

Seeds 601–606 (n = 6), `bbr_rs` default, J = 0, loss off. c1: 1 Gbit/s, D 1 ms, 10 s; c1 app-limited: bulk to
2 s, then 0.9 C in 1 ms chunks; c2: 100 Mbit/s, D 5 ms, 32 s. Readouts per run as `bbrrs-overread-cause.md`
§3.3 and §10: o, p95, **b̂/C min and p5, one-way delay p5/p50/p95, m̂, W/BDP**, util, the shadow pin, `ackb`.
Baselines rerun on the same commit: c1_none, c1_al_none, c2_none.

**Plausible, declared:** k ≤ 16 (GRO coalesces up to 64 segments per flow, but only what one NAPI poll finds,
so large k needs interrupt coalescing on the VM's virtio NIC, unknown here); P ≤ 2 ms (endpoint polls ≥ 1 ms
on some rows, `quinn-stamp-main.md` §1.3).

**Rule:** if some saturated c1 arm with a plausible k or P reads o ≥ +0.07, ACK-path batching can carry c1s's
remainder: **propose the VM gauge** for the stack session, ACK datagrams per client endpoint poll and GRO segment
counts at the client (gauge-only). Otherwise **NOT REPRODUCED**, and say what remains.

**Release binary:** all changes are in `cc_sim.rs` (a `cfg(test)` module); the release sha must equal main's.
