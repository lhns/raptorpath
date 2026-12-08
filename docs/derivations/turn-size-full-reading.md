# turn-size-full-reading: a "path is full" reading that agrees across turn sizes (gauge only)

**Status:** derivation in the paper (§6.8, "The full reading"), gauge built, registration below written before any
row. No behaviour change. Roadmap: `cc-defect-gate-spare-turn-size` (step 2 of the hint-keyed removal, owner
2026-12-08: "realtime and auto should behave the same just with different params").

## 1. Why

The brake r_eff = min(r_law, spare) reads a per-turn latch, so its bind follows turn size: 0.078 at 1, 0.535 at 8,
0.852 at 16, 0.998 at 64 on one saturated c2 link (`gate-realtime-goodput.md` §11, Auto). Realtime's turn is one
symbol through a hint equality (`use_packing`), so the brake reads 0.016 there and 0.99 at Auto. Step 3 sets the turn
size and the brake's strength from the dial; it needs a reading of "the path is full" that does not move with the
turn. The one candidate tried, the paused-wait share, read 0.33 at Realtime against 1.00 at Auto: time the producer
spends paused depends on how long a turn takes, so it carries the turn.

## 2. The reading (paper §6.8)

```text
   full_i ← 1 at a refusal (B_i ≥ β_i with a first send waiting);   full_i ← 0 at a reading with B_i = 0
   full_share_i = share of first sends on i staged with full_i;     full_time_i = share of turn-top time full
```

The refusal is the gate's own event and B_i its own reading; the clear is the end of the hand-off queue's busy
period. No constant, no dial, no turn. Gauge: `[HOFF] p<i>[… full_share=<x> full_time=<x>]` (gate on).

## 3. Registration (before any row)

Sim, `tests/sim_gate_turn_size.rs` (`GRTG_SIM=1`), c2 link (100 Mbit/s, GE 2.53 %), `bbr_rs` + gate, seed 42
registered, seed 7 reported. Readings are per-tick medians over late ticks (t ≥ 2 s; frames t ≥ 3 s); at ρ < 1 over
the sending phase (`full_share_sending`, §11.3 of `gate-realtime-goodput.md`: lossy ρ < 1 runs idle after it).

| # | cells | line |
|---|---|---|
| A1 saturated | `b_auto_b1` (1), `b_auto_b8` (8), `a_auto_gate` (64), `a_rt_gate` (Realtime, 1) | every `full_share` ≥ 0.90; max − min ≤ 0.05 |
| A0 contrast | the same cells' `spare_bind` | spans ≥ 0.5 (the turn-keyed reading moves; else the cells do not test anything) |
| H headroom | `f_pace70_b1`, `_b8`, `_b64`, `c_rt_pace70` | every `full_share` ≤ 0.05 |
| F interior | `f_frames200_b1`, `_b8`, `_b64` (Auto, 200 × 1196 B every 33 ms, ≈ 58 Mbit/s) | max − min ≤ 0.10; reported whether the share is interior (0.1–0.9); if not, the interior line is "setup not met" |
| P partial delivery (ρ < 1) | `b_auto_rho_nl`, `b_rt_rho_nl` against `f_nl_b1`, `f_nl_b64` (loss-free); `b_auto_rho`, `b_rt_rho` against `b_auto_b1`, `a_auto_gate` (lossy, sending phase) | \|Δ full_share\| ≤ 0.05 |
| I identity | base (the same test file on the parent commit) against the gauge build, every cell run on both | identical `virt`, `src@2s`, `cod/src`, `spare_bind`, turns per tick |

`full_time` is reported beside each line, not scored (its resolution is the turn-top spacing).
