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
