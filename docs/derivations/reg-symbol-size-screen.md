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

## 4. Screen 1 result (96/96 rows `client_ok`; scorer `scratchpad/ssz_score.py`, output `ssz-score.txt`)

| point | host cost | g 512 → 1200 (Mbit/s) | d 512 → 1200 (ms) | g ratio | d ratio | U at the point's δ |
|---|---|---|---|---|---|---|
| Bulk | 0 | 85.1 → 89.8 | 415 → 418 | 1.054 | 1.007 | DOMINATES |
| Bulk | 70 | 85.0 → 89.7 | 413 → 418 | 1.056 | 1.013 | DOMINATES |
| Auto | 0 | 84.9 → 89.8 | 414 → 418 | 1.058 | 1.010 | WINS-PARTIAL |
| Auto | 70 | 84.9 → 89.7 | 411 → 417 | 1.056 | 1.013 | WINS-PARTIAL |
| δ = 5 | 0 | 77.4 → 87.2 | 366 → 417 | 1.126 | 1.142 | TRADE (d* 0.88) |
| δ = 5 | 70 | 78.7 → 88.3 | 387 → 418 | 1.123 | 1.080 | TRADE (d* 1.88) |
| Realtime | 0 | 73.8 → 81.8 | 377 → 399 | 1.108 | 1.058 | WORSE |
| Realtime | 70 | 74.0 → 82.0 | 377 → 399 | 1.107 | 1.058 | WORSE |

- **P2 fails, and the cell is the reason.** Both arms fill the link at both host costs (wire ≈ 101–106 Mbit/s
  estimated), so 70 µs per datagram capped neither: quinn coalesces about two 512 B DATAGRAM frames into one UDP
  packet (the VM's 512 B rows carry 1.66 symbols per datagram, 1200 B rows 0.97), so a per-datagram cost does not
  price a small symbol as the VM's per-symbol cost does. The cost was mis-modelled, not falsified.
- **The cell is not the VM's regime.** The unpaced perf client floods the sender: in-order delay is ≈ 400 ms
  against an RTT of 32 ms, the store at its cap (`win` max 1.00). The VM's R rows run at `win` ≤ 0.58 with delay
  − RTT ≈ 2 ms. At this saturation both arms carry the same backlog, and the 1200 arm gains its header fraction
  (494/578 → 1182/1266 payload per wire byte, +9 %).
- **P1** (host cost 0): g ratio in band everywhere; d ratio in band at Bulk, Auto and Realtime (1.007, 1.010,
  1.058), out at δ = 5 (1.142, from a 512 arm that ran 11 % slower, and so with less backlog).

Screen 1 cannot separate H-load from H-size at the VM's operating point. It is kept as reported, not scored.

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
