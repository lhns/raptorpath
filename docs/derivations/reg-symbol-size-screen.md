# Sim screen: does the symbol size move in-order delay by itself? (registration)

Status: **frozen before any row** (2026-12-14). Host sim only, no VM time. Roadmap node
`rate-hint-symbol-size`; paper §5.10 ("The symbol size"); owner 2026-12-14: "Derive a delay-dependent size".

## 1. Question

The VM session of `hint-symbol-size` (`scratchpad/rjres/hints/guard-host.txt`, base `f22abdf1`, cand `320a20d6`)
moved named Realtime from 512 to 1200 B and read, at δ = 50: goodput C/B 1.70 (c2) and 1.91 (c8), in-order delay
C/B 1.69 and 1.59, U@50 WORSE, delay rail broken. The VM rows (§2 of the derivation) point at one mechanism: the
512 B sender is host-bound below the 100 Mbit/s leg (wire 61 Mbit/s, RTT flat at 16 ms), the 1200 B sender fills it
(wire 96 Mbit/s, RTT 29 ms), and in-order delay minus RTT is the same on both arms (2.3 and 2.2 ms). The screen
separates the two readings that predict different things:

- **H-load:** s moves delay only through the offered load it allows (host per-datagram cost against link rate).
  With no host cost, d is flat in s; with a host cost that puts 512 below the link and 1200 above it, the VM's sign
  returns.
- **H-size:** s moves delay by itself (serialisation, hole granularity, a symbol-counted cap, the turn). Then d
  rises with s at zero host cost too.

## 2. Cell

`raptorpath/tests/sim_symbol_size_screen.rs` (prototype, not for merge), one leg mirroring the VM's c2 netem:
`SIM_LEG0=100,5,3,0.025,1265000,2` (100 Mbit/s, 5 ms ± 3 ms one way, Gilbert-Elliott loss 2.5 % with mean run 2 =
netem `gemodel p 1.3% r 50%`, queue 1 265 000 B = 1000 packets of 1 265 B). ρ = 1, unpaced `perf::client`, 30 MB.
The sim's queue is in bytes where netem's is in packets: a 512 B arm gets more packets of queue than on the VM.

Arms (full factorial, seeds 401–406, 6 per cell):

| factor | levels |
|---|---|
| s (`RWM_SYMBOL_SIZE_PROTO`, symbol size and perf chunk) | 512, 1200 |
| host cost (`SIM_CPU_US`, sender µs per datagram) | 0, 70 |
| dial point | Bulk (hint bulk), Auto (hint auto), δ = 5 (hint auto, `RWM_DELTA=5`), Realtime (hint realtime) |

70 µs per datagram caps the sender at ≈ 14 300 datagrams/s: about 66 Mbit/s of 578 B datagrams (below the link)
and 145 Mbit/s of 1 266 B ones (above it), the VM's relation of the two arms to the 100 Mbit/s leg.

Readings per row: g = bytes / completion (virtual s); d = in-order delay mean (`threadp1_parse.inorder_delay_stats`,
the VM's reader), RTT median and wire Mbit/s from `[DIAG]`. Scored per (dial point, host cost) with
`tools/l1/uscore.py` at that point's δ (0.005, 0.5, 5, 50), base = 512, cand = 1200, paired by seed.

## 3. Predictions (written before any row)

- **P1 (H-load, decides):** host cost 0: d(1200)/d(512) in [0.90, 1.10] at every dial point, and
  g(1200)/g(512) in [1.00, 1.20] (header fraction and per-datagram framing only).
- **P2 (H-load, decides):** host cost 70, Realtime: g ratio ≥ 1.25 and d ratio ≥ 1.25 (the VM's sign), with the
  512 arm's wire rate below 90 Mbit/s and the 1200 arm's above.
- **P3 (reported):** U at the cell's δ: host cost 0 SAME or BETTER at every point; host cost 70 WORSE at
  Realtime, BETTER at Bulk and Auto.

**Decision rule.** P1 and P2 hold: H-load; the symbol size has no δ-only optimum (derivation §4) and the paper
records it. P1 fails (d moves with s at zero host cost): H-size; derive s(δ) from that residual's slope and
register a VM sweep. P1 holds and P2 fails: H-load is not shown to be the VM's mechanism; report, no law.

## 4. Screen 1 result (96/96 rows `client_ok`; scorer and output in `symbol-size-screen/`)

**Reader correction.** The first scoring of this screen (committed in `81057c12`, d ≈ 400 ms) was wrong: the sim
log merges both peers, and the server's `[DIAG]` ticks (`cum=1/0/1`, `src=0`) broke the client's source-sent
curve. The scorer now keeps only the client's ticks (monotone source count). The table is the corrected reading.

| point | host cost | g 512 → 1200 (Mbit/s) | d 512 → 1200 (ms) | RTT (ms) | g ratio | d ratio | U at the point's δ |
|---|---|---|---|---|---|---|---|
| Bulk | 0 | 85.1 → 89.8 | 62.0 → 50.0 | 33 | 1.054 | 0.807 | DOMINATES |
| Bulk | 70 | 85.0 → 89.7 | 58.4 → 49.8 | 32 | 1.056 | 0.853 | DOMINATES |
| Auto | 0 | 84.9 → 89.8 | 62.6 → 52.0 | 33 | 1.058 | 0.831 | DOMINATES |
| Auto | 70 | 84.9 → 89.7 | 58.3 → 49.7 | 33 | 1.056 | 0.852 | WINS-PARTIAL |
| δ = 5 | 0 | 77.4 → 87.2 | 29.3 → 37.8 | 32 | 1.126 | 1.288 | LOSES-PARTIAL |
| δ = 5 | 70 | 78.7 → 88.3 | 30.7 → 41.1 | 32 | 1.123 | 1.340 | LOSES-PARTIAL |
| Realtime | 0 | 73.8 → 81.8 | 30.6 → 31.8 | 32 | 1.108 | 1.039 | SAME |
| Realtime | 70 | 74.0 → 82.0 | 29.8 → 30.9 | 32 | 1.107 | 1.038 | LOSES-PARTIAL |

- **P2 fails, and the cost model is the reason.** Both arms fill the link at both host costs (wire ≈ 101–106
  Mbit/s), so 70 µs per datagram capped neither: quinn coalesces DATAGRAM frames into one UDP packet (the VM's
  512 B rows carry 1.66 symbols per datagram, 1200 B rows 0.97), so a per-datagram cost does not price a small
  symbol as the VM's per-symbol cost does. Mis-modelled, not falsified.
- **P1** (host cost 0): g ratio in band everywhere; d ratio in band at Realtime only (1.039). Bulk and Auto are
  below the band (1200 has LESS delay, 0.81–0.83); δ = 5 is above it (1.29).
- What the cell does show: with nothing capping the sender, both sizes fill the link and both carry the same
  standing queue (RTT 32 ms against 15 ms unloaded). At Realtime d is 31–32 ms at both sizes, the VM's 1200 B
  arm's 31.6 ms. The sim has no 512 B arm that stays below the link, so no 512 B arm with the VM's 18.7 ms.

Screen 1 does not separate H-load from H-size at equal load (its arms differ in load at δ = 5). Reported, not
scored.

## 5. Screen 2 (registered after screen 1, before its rows): equal offered load

The direct test of "does d depend on s at equal load": the source is PACED (`SIM_PACE_MBIT`, payload rate; the
harness's `paced_client` follows the size seam), so both arms offer the same goodput and differ only in s.
Same leg, ρ = 1, 30 MB, no host cost, seeds 401–406.

| factor | levels |
|---|---|
| s | 512, 1200 |
| payload pace | 40 Mbit/s (both arms well below the link: wire ≈ 47 / 43), 70 Mbit/s (wire ≈ 82 / 75) |
| dial point | Bulk, δ = 5 (hint auto, `RWM_DELTA=5`), Realtime |

- **P4 (decides):** at every (point, pace), d(1200)/d(512) in [0.90, 1.10] and g ratio in [0.97, 1.03].
- **P5 (reported):** d at 70 above d at 40 for both arms (load, not size, moves delay).

P4 holds: H-load; d has no direct s term at the VM's operating point. P4 fails with d(1200) > 1.10·d(512): H-size;
its slope is the residual a law could use.

## 6. Screen 2 result (72/72 rows `client_ok`; same scorer, client ticks only)

| point | pace | g 512 → 1200 | d 512 → 1200 (ms) | RTT | wire 512 / 1200 | d ratio | U at δ |
|---|---|---|---|---|---|---|---|
| Bulk | 40 | 38.4 → 38.9 | 23.8 → 21.0 | 15 | 46 / 43 | 0.883 | DOMINATES |
| Bulk | 70 | 66.3 → 67.6 | 26.4 → 21.5 | 15 | 80 / 75 | 0.814 | DOMINATES |
| δ = 5 | 40 | 38.3 → 39.0 | 15.8 → 16.5 | 15 | 53 / 47 | 1.044 | SAME |
| δ = 5 | 70 | 66.5 → 67.4 | 15.7 → 15.1 | 16 | 94 / 82 | 0.963 | DOMINATES |
| Realtime | 40 | 38.1 → 39.0 | 15.6 → 16.6 | 15 | 53 / 47 | 1.067 | WORSE (p 0.03) |
| Realtime | 70 | 66.5 → 67.3 | 15.4 → 14.7 | 16 | 94 / 82 | 0.956 | SAME |

- **P4 fails as registered.** Four of six cells are in band. Bulk is out of it on the low side: 1200 has 12–19 %
  less delay. No cell meets the H-size clause (d(1200) > 1.10·d(512)). The largest rise is Realtime at
  40 Mbit/s, +1.0 ms (+6.7 %, WORSE at p = 0.03); at 70 Mbit/s the sign reverses (−0.7 ms). g ratio 1.012–1.024.
- **P5 fails, as reported:** at δ = 5 and Realtime, d does not rise from 40 to 70 Mbit/s (it is ≈ the RTT at
  both). Below the link this sim builds no queue; the queue appears only once the link is full (screen 1).
- **Decision.** §5's rule does not apply cleanly (P4 failed low at Bulk). Read as evidence: the VM's +13 ms is
  the link-saturation queue (H-load, §1). The ±10 % band cannot settle the Realtime residual: at δ = 50 a 1 ms
  change on 15 ms outweighs the whole header gain in U.
- Screen 1's δ = 5 cells (P1 failed high, d ×1.29–1.34 at equal RTT) are not H-load. There the 512 B arm sends
  more repair (coded share 0.117 against 0.045), so this is the repair law's count in symbols. The store binds in
  ≤ 5 % of ticks on either arm, so it is not the store.

## 7. Trace check (after the screens, reported): packet size and one-way delay

Paced 40 Mbit/s, Realtime, seeds 401–402, `SSZ_TRACE` (prototype branch). Per data packet on the client-to-server
leg: at 512 B, 66 % of packets exceed 1100 B (quinn coalesces two symbols) and the mean is 1013 B; at 1200 B the
mean is 1250 B. One-way delay mean 8.28 / 8.26 ms at 512 B against 8.16 / 8.16 ms at 1200 B. The symbol size
does not set the serialised packet, so the header-against-serialisation optimum (≈ 570 B at δ = 50 on this path)
has no term to act on in this engine. Paper §5.10.
