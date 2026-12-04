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

## 4. Result [sim] (scored once; `bbrrs-ack-batch/ack.log`, `ack.py ack.log` → `ack.out`)

**What ran.** `5e86b26e` (pushed before any row), one container, 12 threads, 96 runs (the `c1_none` prefix again
picked up `c1_none_g10`, unscored), 600 s. Release binary built from `raptorpath/`:
`9357557f9d0e847a3e6e41a5eb230882a7f8a3f57b68fb1582e31c63434071b5`, equal to main's (`bbrrs-stamp-gap.md` §4).
The shadow pin read 0 mismatches in every row. The burst arms draw no random numbers, so their six seeds are
identical (n = 6 rows, one trajectory); the held-poll arms vary by seed.

| arm | o (range) | o − baseline | b̂/C min / p5 | one-way delay p5 / p50 / p95 ms | m̂ ms | W/BDP | util | ackb batches / holds | band |
|---|---|---|---|---|---|---|---|---|---|
| c1_none | +0.0005 | — | 1.0005 / 1.0005 | 3.15 / 3.18 / 3.20 | 2.10 | 2.13 | 1.0000 | 0 / 0 | — |
| c1_al_none | +0.0019 | — | 1.0005 / 1.0019 | 1.05 / 1.46 / 1.88 | 2.10 | 2.13 | 0.9017 | 0 / 0 | — |
| c2_none | +0.0019 | — | 0.9990 / 0.9991 | 15.44 / 15.58 / 15.78 | 10.20 | 2.07 | 0.9991 | 0 / 0 | — |
| ackb_c1_k02 | +0.0011 | +0.0006 | 1.0011 / 1.0011 | 3.16 / 3.20 / 3.25 | 2.10 | 2.16 | 1.0000 | 99946 / 0 | held |
| ackb_c1_k04 | +0.0021 | +0.0016 | 1.0021 / 1.0021 | 3.17 / 3.26 / 3.35 | 2.10 | 2.21 | 1.0000 | 49972 / 0 | missed (low) |
| ackb_c1_k08 | +0.0021 | +0.0016 | 1.0021 / 1.0021 | 3.18 / 3.36 / 3.54 | 2.10 | 2.31 | 1.0000 | 24985 / 0 | missed (low) |
| ackb_c1_k16 | +0.0005 | +0.0000 | 1.0005 / 1.0005 | 3.79 / 4.15 / 4.51 | 2.40 | 2.81 | 1.0000 | 12493 / 0 | missed (low) |
| ackh_c1_P025 | +0.0010 (+0.0010…+0.0013) | +0.0005 | 1.0000 / 1.0005 | 3.41 / 3.62 / 3.71 | 2.10 | 2.35 | 1.0000 | 3600 / 3672 | missed (low) |
| ackh_c1_P100 | +0.0014 (+0.0014…+0.0015) | +0.0009 | 1.0003 / 1.0008 | 4.15 / 5.04 / 5.66 | 2.10 | 3.11 | 1.0000 | 2830 / 2888 | missed (low) |
| ackh_c1_P200 | +0.0012 (+0.0011…+0.0012) | +0.0007 | 1.0004 / 1.0008 | 5.22 / 6.94 / 8.41 | 2.10 | 4.11 | 1.0000 | 2186 / 2229 | missed (low) |
| ackb_c1al_k04 | +0.0021 | +0.0002 | 1.0021 / 1.0021 | 1.05 / 1.46 / 1.88 | 2.10 | 2.21 | 0.9017 | 46041 / 0 | held |
| ackb_c1al_k16 | +0.0005 | −0.0014 | 1.0005 / 1.0005 | 1.05 / 1.46 / 1.88 | 2.15 | 2.55 | 0.9018 | 11511 / 0 | held |
| ackh_c1al_P100 | +0.0020 (+0.0017…+0.0026) | +0.0001 | 1.0010 / 1.0020 | 1.05 / 1.46 / 1.88 | 2.10 | 2.58 | 0.9019 | 2830 / 2888 | held |
| ackb_c2_k08 | +0.0100 | +0.0081 | 1.0099 / 1.0100 | 15.59 / 16.11 / 16.63 | 10.20 | 2.19 | 0.9989 | 28958 / 0 | held (lower edge) |
| ackh_c2_P100 | +0.0078 | +0.0059 | 1.0034 / 1.0056 | 16.27 / 17.43 / 17.68 | 10.20 | 2.27 | 0.9990 | 9026 / 9212 | missed (low) |

**Scored:**
- **The batching executed** (witness): k = 2 delivered about 10 000 batches a second at c1, i.e. one ACK per
  ≈ 50 µs as inferred in §2; holds started 220–370 times a second at c1 (p = 0.02 per tick, fewer the longer each hold).
- **o, saturated c1: prediction missed low in 6 of 7 arms.** The largest reads +0.0021 (k = 4 and 8); the
  bound and band of §2 assumed the rise would match the fall, and it did not. The per-sample witness says so
  directly: on every c1 arm no sample read above C (`ORW over=0`), and tf ≤ 1.001, where the c2 arms show
  1 280–2 449 over-reading samples. The fall is supplied; the forward rise in the same sample is not.
- **Why no rise at c1** [inferred from the W/BDP, util and delay columns]: the c1 sender is pacing-limited
  with about one BDP of window to spare (W/BDP ≥ 2.1), so a hold of up to 2 ms does not stop it, and the release
  frees window the sender was not waiting on: no release burst, no queue step behind it. Long holds do grow the
  queue (one-way delay p50 +1.9 ms at P = 1 ms, +3.8 ms at 2 ms; W/BDP to 4.1), but as a standing rise, not
  inside one sample against the fall. At c2 the window binds and the pairing appears, as at c2 with return
  jitter (`bbrrs-overread-cause.md` §6.1), but only to +0.008–0.010.
- **App-limited: held** (≤ +0.0021): the 0.9 C source never fills the window, as predicted.
- **Rule: NOT REPRODUCED.** No saturated c1 arm with k ≤ 16 or P ≤ 2 ms comes near +0.07. **No VM GRO or
  ACK-poll gauge is proposed for b̂.**
- **What remains for c1s's +0.07** [inferred]: the sim has now ruled out, one at a time and at J = 0, host
  stalls, a uniform poll grid, a stamp-to-wire gap and ACK-path batching; each either supplies no post-receiver
  fall, or supplies it with no forward rise in the same sample. An over-read at c1s needs both together, so the
  VM row needs a mechanism that couples them (for instance a forward path that releases in bursts while ACKs
  are batched), or a window-limited c1s sender, which these sim rows are not. The cheaper next step is to read
  the identity's terms on the VM instead of guessing a further sim arm: per-sample sf, tf and the post-receiver
  fall on c1s (the `ORW` witness, gauge-only, on the stack session), which says which of the two halves the VM
  supplies.
