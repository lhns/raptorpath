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

### 3.1 Amendment (2026-12-09): A1 is read as a median over ten seeds

The CI test (`spare_bind_follows_turn_size_not_hint`) read A1 on seed 42 alone. Main's own spread on the same three cells
(Realtime per-symbol, Auto at turn 1, Auto at turn 64; 20 MB, `a1_full_share_spread_over_seeds`, `GRTG_A1=1`) over ten seeds:

| seed | 42 | 7 | 1 | 2 | 3 | 301 | 302 | 303 | 304 | 305 |
|---|---|---|---|---|---|---|---|---|---|---|
| Realtime / Auto 1 / Auto 64 | 0.957 / 0.967 / 0.954 | 0.945 / 0.936 / 0.938 | 0.966 / 0.945 / 0.989 | 0.967 / 0.966 / 0.951 | 0.947 / 0.948 / 0.944 | 0.955 / 0.955 / 0.955 | 0.946 / 0.955 / **0.731** | 0.955 / 0.954 / **0.409** | 0.955 / 0.967 / 0.949 | 0.978 / 0.946 / 0.944 |
| spread | 0.013 | 0.009 | 0.044 | 0.016 | 0.004 | 0.000 | **0.224** | **0.546** | 0.018 | 0.034 |

On main two of ten seeds read the 64-burst cell far below 0.90, so a single seed's spread is not a property of the cell, and seed 42's 0.013
is only the fourth smallest. The registered numbers (every reading ≥ 0.90, spread ≤ 0.05) are kept; they are now read on the **median over
the ten seeds** (42, 7, 1, 2, 3, 301-305): the median of each cell's `full_share` ≥ 0.90 and the median of the per-seed spread ≤ 0.05. Main reads
0.955 / 0.955 / 0.947 (the cells) and a median spread of 0.017. The rule was fixed from main's rows above, before any row of a candidate was
run on these seeds. A candidate that fails it moves the full share beyond main's own seed-to-seed spread.

## 4. Results (2026-12-08, scored as registered)

Gauge build `8e44c85f` (rebased unchanged as `cc162529`), base `c23dc932` (the parent with the same test file; local), Docker, `--cfg tokio_unstable`,
seeds 42 and 7, every row `client_ok` except the lossy ρ < 1 rows (the expected DNF, read over the sending phase).

| line | cells | `full_share` seed 42 (seed 7) | `spare_bind` seed 42 | verdict |
|---|---|---|---|---|
| A1 | turn 1 / 8 / 64 / Realtime (1) | 0.944 / 0.944 / 0.943 / 0.968 (0.945 / 0.945 / 0.943 / 0.955); spread 0.025 (0.012) | 0.078 / 0.535 / 0.998 / 0.006 | **holds** |
| A0 | the same cells' `spare_bind` | spread 0.992 | | **holds** (the cells test the turn) |
| H | paced 70 % at 1 / 8 / 64, Realtime | 0.000 everywhere | 0.000 | **holds** |
| F | frames 200 at 1 / 8 / 64 | 0.756 / 0.758 / 0.720 (0.734 / 0.761 / 0.742); spread 0.038 (0.027); interior | 0.069 / 0.492 / 0.872 | **holds** |
| P loss-free | ρ < 1 Auto / Realtime (turn 1) against ρ = 1 at 1 / 64 | 0.934 / 0.945 against 0.946 / 0.957; max \|Δ\| 0.023 (0.024) | | **holds** |
| P lossy | ρ < 1 Auto / Realtime, sending phase, against `b_auto_b1` / `a_auto_gate` | 0.944 / 0.967 against 0.944 / 0.943; max \|Δ\| 0.024 (0.035) | | **holds** |
| I | 35 deterministic rows, base against gauge | every printed field identical (virt, turns, `hand_bind`, `spare_bind`, β, cod/src, src@2s) | | **holds** |

- **Agreement.** Across turn sizes 1, 8 and 64 on one link, `full_share` moves by at most 0.038 where `spare_bind`
  moves by 0.80–0.99. The Realtime hint reads as Auto at the same turn size.
- **I and the frame cells.** The six frame rows differ between the two builds after the lead-in (virt 8.4–16 s),
  and agree up to it (cod/src < 2 s and src@2s identical). The frame clock stamps the lead-in's end in wall time
  (`gate-realtime-goodput.md` §11.2, `perf.rs`), so these cells are not deterministic on one binary either. I is
  scored on the 35 deterministic rows. The release binary changes by the gauge's code (`binid: expected-change`).
- **`full_time`** reads 0.97–0.99 saturated, 0 with headroom and 0.42–0.46 on frames at every turn size: below the
  per-send share there, since the frames' idle gaps hold time but no sends.
- **Why the reading is below 1 on a saturated link** (dump `a_rt_gate` seed 42, gauge build `60c5171f`): per tick
  `full_share` 0.93-0.99 in the steady phase, `starve` 0.000-0.002 of turns and B p50 46. Each brief drain clears the
  latch until the next refusal, so the sends in between read not full; the first tick (0.68) holds the sends before
  the row's first refusal.
- **Other checks on the gauge head `60c5171f`.** The CI sim line (`ci.yml`), the deny tests and `--lib gates` pass.
  `--lib --release` passes except the two rcvbuf tests, which fail in the container on its `rmem_max` (granted 425 984
  against the 8 MB floor) and touch no gauge code. `s68_report.py` parses a real gauge-build `[HOFF]` line (the new
  fields sit in `paths[0]`).
- Raw rows: `scratchpad/dk5/out-tsg1/`, `out-tsb1/` (not committed).
