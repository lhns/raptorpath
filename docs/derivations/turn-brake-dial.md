# turn-brake-dial: the producer turn and the repair brake from the dial, with the named points fixed

**Status:** design and sim prototype (branch `brake-dial`), 2026-12-08. No VM, no default change at a named point.
Roadmap: `cc-defect-gate-spare-turn-size` (step 3 of the hint-keyed removal). Owner's line: Auto and Realtime keep
today's readings; only the settings between them move. Paper: §6.8, "The turn and the brake from the dial".

## 1. What is keyed today

- **Turn size.** `emit_batch_on = emit_batch ∧ reliable ∧ ¬coded_wire ∧ ¬use_packing`, `use_packing = hint ==
  Realtime`: 64-symbol turns at Bulk and Auto, one-symbol turns at Realtime (`sender_policy.rs`).
- **Packing.** The same bit picks the packer (1 ms flush, a symbol leaves when the next packet does not fit) or
  one packet per symbol (`frame_window_packet`).
- **The brake.** r_eff = min(r_law, spare), spare_i latched per turn, so it binds 0.998 at 64-symbol turns and
  0.005–0.006 at one-symbol turns on one c2 link (`turn-size-full-reading.md` §4).

## 2. Why the brief's "w = 0 at Realtime" is not the named point

Main's latch cuts at Realtime too: `spare_bind` 0.005–0.006 on every Realtime cell (`a_rt_gate`, `rt_symbol`, ρ < 1
`b_rt_rho`). A brake that never cuts at δ = 50 changes those repair slots, so the Realtime trace changes. At Auto the
turn-free reading is not the latch either (`full_share` 0.943 against `spare_bind` 0.998). So both named points keep
today's latch at today's turn size, and any new term weighs zero at both. (Coordinator agreed, 2026-12-08.)

## 3. The design

```text
   φ(δ)    = clamp(−log2 b(δ), 0, 1)                    b = span_horizon_b (shipped): φ = 0 at Auto and below, 1 at Realtime
   n_turn  = round(B^(1 − φ)),  B = RWM_EMIT_BURST = 64  first sends per producer turn: 64 / 22 / 8 / 3 / 1 at δ = 0.5 / 1.6 / 5 / 16 / 50
   τ_pack  = φ · 1 ms                                    the packer's hold: 0 / 0.25 / 0.5 / 0.75 / 1 ms
   r_eff   = r_law · (1 − c),   c = (1 − β)·L + β·g·F     L = today's latch (spare = 0), F = the full reading (turn-size-full-reading.md)
   β       = 4φ(1 − φ)  (S1, S2) or 0 (S0);   g = 1 − φ (S1) or (1 − φ)² (S2)
```

- **Named points by construction.** At φ = 0: n_turn = 64, τ_pack = 0, β = 0, so c = L. At φ = 1: n_turn = 1,
  τ_pack = 1 ms, β = 0, c = L. The engine computes today's values exactly there:
  - 64^1 = 64 and 64^0 = 1 are exact; φ = 1 at δ = 50 is exact (b = ½, −log2 ½ = 1);
  - with τ_pack = 0 the packet leaves in the push that framed it (the packer is never pending at a `select!`), as
    `frame_window_packet` did; with τ_pack = 1 ms the packer is today's;
  - k = 1 − c is exactly 1 or 0, and every seam applies `x.min(x·k)`, which is `x` or `x.min(0)`: today's
    `x.min(spare)` with spare ∈ {+∞, 0}, bit for bit for finite x ≥ 0.
- **No hint, one machine.** `use_packing` is deleted. The ρ conjunct of `emit_batch_on` stays (ρ debt, ADR-0084
  C5): at ρ < 1 turns are one symbol at every δ.
- **The seams** (the A′ review's list). The fractional cut is applied once, at seam 5; seams 1–3 see only its whole
  part, `x.min(x·k_whole)` with k_whole = 0 iff k = 0 (fix of 2026-12-08: applying the fractional k at every seam
  compounded it, §8). At both named points k ∈ {0, 1}, so every seam is today's `min(·, spare)`; the gate-off arm
  keeps its Copa-cwnd `min(·, spare)`:
  1. the cadenced rate before the taper (`flat_rate`);
  2. the taper bank's grant: `grant = clamp(min(owed, max(desire, rate))).min(1)`; the bank is fed the clamped
     rate, so it is one bank fed r·k, and a cut grant leaves `owed` banked as today;
  3. the density arm (`RWM_TAPER_R=0`);
  4. the shed budget (reads `flat_rate`, so it follows 1);
  5. the post-cache seam (`r_eff`, now `brake_cut(r, k)`);
  6. the proactive-slot guard: `k ≤ 0` (was spare ≤ 0; the same at both named points).
  - Repair placement keeps the per-path latch filter (`spare_of(id) > 0`): it picks a path, it sets no rate, and it
    is today's at both named points. In between it reads the turn (N ≥ 2 only).
- **The full reading** now updates at the decision reads (turn top, mid-turn check) whatever `RWM_DIAG` says, so
  the brake reads the same input with diagnostics off; the end-of-turn read is dropped.
- **Provenance.** φ: a composition of the shipped b(δ), no constant. B = 64: the shipped quantum (declared, status §8).
  1 ms: today's Realtime flush timeout, declared, no derivation (`hint-keyed-continuous.md` §4.3), kept so the named
  point does not move. β = 4φ(1 − φ): declared, the lowest-order polynomial that is 0 at both named points and 1
  between. g: declared shape (S1 log-linear, S2 squared). Log-linear in δ for n_turn and τ_pack: like every shipped
  dial function (b(δ), the scheduler weights).
- **Shape.** n_turn is monotone non-increasing in δ, τ_pack non-decreasing, both continuous before rounding (n_turn
  is a count). c ∈ [0, 1]. No N term in any of them.
- **Symbol size stays hint-keyed** (512 B at Realtime, 1200 otherwise). One size would change Realtime's first data
  datagram (48 against 1269 bytes, `sim_hint_identity`), so this step can neither carry it nor wait for it. Between
  the named points the Auto and Realtime carriers therefore still differ by the symbol size; the table runs both.
- **Recorded, not changed:** the packer still releases a full symbol only when the next packet does not fit or the
  hold ends (the latency defect of HKC §4.3): emit-on-full would move Realtime, whose perf chunk fills its symbol.

## 4. Proof the named points do not move (registered before any row)

`tests/sim_preset_identity.rs` on main + the test (`brake-base`) and on the candidate under each shape. Cells:
Bulk, Auto, Realtime hints at their own δ; ρ = 1 and ρ < 1; N = 1 and 2; a lossy 40 Mbit/s link and the saturated
c2 link (both legs at N = 2); plus `RWM_DIAG=0` and the legacy machine (quinn BBR, gate off) per hint. Line: every
socket trace byte-identical to main's, for every shape. Witness: `spare_bind` > 0 on the saturated Realtime cells
(the latch binds there, so a brake that dropped it would show).

## 5. The owner's table (registered before any row)

`tests/sim_brake_dial.rs`, c2 link, seed 42, δ = 0.5, 1.6, 5, 16, 50 on both carriers, shapes S0, S1, S2. Cells:
saturated ρ = 1 (40 MB), saturated ρ < 1 (sending phase), frames above β (200 chunks per 33 ms after a saturating
lead-in). Readings (`realtime-goodput-098/read.py`, the frame wait from `[LAT]`): goodput (object / virt),
coded share, in-order delay, frame wait, `spare_bind`, the brake's mean cut.

Predictions:
- Own-carrier named points (Auto δ = 0.5, Realtime δ = 50): identical across shapes (and to main, §4).
- S0, saturated: `spare_bind` follows n_turn (22 / 8 / 3: about 0.93 / 0.53 / 0.22 from the measured turn curve);
  coded share falls monotonically as δ falls, goodput rises.
- S1 between: c ≈ 0.76 at δ = 1.6 (weaker than S0's ≈ 0.93), ≈ 0.47 at δ = 5 (S0 ≈ 0.53), ≈ 0.23 at δ = 16 (S0 ≈ 0.22).
  S2 is weaker than S1 at δ = 5 (≈ 0.24) and 16.
- ρ < 1: S0 is today's at every δ (one-symbol turns, the latch reads 0.005–0.08); S1 and S2 cut between the named
  points through F (the only term that acts at ρ < 1).
- Lines: for each shape and carrier, coded share and goodput monotone in δ over the five points (2 % slack); the
  named points identical across shapes. In-order delay is reported as a direction only (the sim's delay witness
  D0 failed on this cell family, `realtime-goodput-098.md` §6.3).

## 6. Results (2026-12-08, scored as registered)

### 6.1 The named points do not move (§4)

Base `ae029e3b` (main `d7fb6f6d` + the test), candidate `0a1d7cda` (engine identical to the head), Docker, release,
`--cfg tokio_unstable`. **All 30 cells × 3 shapes: every socket trace byte-identical to main's** (Bulk, Auto, Realtime
at their own δ; ρ = 1 and ρ < 1; N = 1 and 2; lossy and saturated c2; `RWM_DIAG=0`; the legacy machine). Witness:
the latch binds at Realtime on the saturated cells (`spare_bind` 0.006 at N = 1, 0.011 at N = 2) and at Auto (1.000),
on base and candidate alike.

### 6.2 The owner's table (§5; seed 42, c2)

Saturated, ρ = 1, 40 MB: goodput Mbit/s · coded share · in-order delay ms (direction only) · `spare_bind` · mean cut c.

| carrier | δ | turn | S0 (lead) | S1 (g = 1 − φ) | S2 (g = (1 − φ)²) |
|---|---|---|---|---|---|
| Auto | 0.5 | 64 | 90.65 · 0.0116 · 52.7 · 0.992 · 0.992 | = S0 | = S0 |
| Auto | 1.6 | 22 | 89.81 · 0.0219 · 51.7 · 0.929 · 0.929 | 89.94 · 0.0175 · 44.2 · 0.930 · 0.769 | 89.66 · 0.0247 · 45.4 · 0.929 · 0.630 |
| Auto | 5 | 8 | 88.67 · 0.0387 · 39.2 · 0.522 · 0.522 | 89.01 · 0.0327 · 38.8 · 0.510 · 0.480 | 86.74 · 0.0621 · 33.4 · 0.533 · 0.240 |
| Auto | 16 | 3 | 85.36 · 0.0800 · 33.2 · 0.208 · 0.208 | 86.51 · 0.0669 · 33.8 · 0.206 · 0.226 | 84.48 · 0.0899 · 33.2 · 0.211 · 0.098 |
| Auto | 50 | 1 | 83.18 · 0.1059 · 32.6 · 0.023 · 0.023 | = S0 | = S0 |
| Realtime | 0.5 | 64 | 85.58 · 0.0096 · 59.7 · 0.995 · 0.995 | = S0 | = S0 |
| Realtime | 1.6 | 22 | 83.77 · 0.0365 · 39.0 · 0.628 · 0.628 | 85.20 · 0.0163 · 52.2 · 0.615 · 0.703 | 83.88 · 0.0311 · 47.9 · 0.621 · 0.560 |
| Realtime | 5 | 8 | 78.91 · 0.1005 · 30.7 · 0.265 · 0.265 | 82.26 · 0.0564 · 43.3 · 0.253 · 0.485 | 79.13 · 0.0938 · 31.4 · 0.268 · 0.241 |
| Realtime | 16 | 3 | 76.03 · 0.1360 · 31.3 · 0.102 · 0.102 | 78.62 · 0.1043 · 31.1 · 0.097 · 0.204 | 75.70 · 0.1406 · 30.4 · 0.100 · 0.069 |
| Realtime | 50 | 1 | 73.90 · 0.1551 · 29.8 · 0.005 · 0.005 | = S0 | = S0 |

Frames above β (200 chunks per 33 ms): coded share · frame wait ms (`[LAT]` A_x + R per frame symbol). The frame
clock starts from wall time, so these rows are not deterministic (the named-point rows differ by up to 8 % in virt
and 0.6 ms in frame wait across shapes, which is that noise).

| carrier | δ | S0 | S1 | S2 |
|---|---|---|---|---|
| Auto | 0.5 / 1.6 / 5 / 16 / 50 | 0.014 · 13.5 / 0.022 · 12.7 / 0.053 · 9.5 / 0.096 · 7.6 / 0.127 · 7.4 | 0.014 · 13.7 / 0.030 · 12.4 / 0.054 · 10.0 / 0.087 · 7.9 / 0.127 · 7.5 | 0.014 · 13.5 / 0.039 · 11.6 / 0.084 · 7.9 / 0.107 · 7.4 / 0.126 · 7.4 |
| Realtime | 0.5 / 1.6 / 5 / 16 / 50 | 0.016 · 9.2 / 0.051 · 7.4 / 0.118 · 4.7 / 0.162 · 4.8 / 0.175 · 4.9 | 0.016 · 9.8 / 0.051 · 8.0 / 0.082 · 6.4 / 0.132 · 5.0 / 0.175 · 4.7 | 0.017 · 10.6 / 0.058 · 6.9 / 0.118 · 4.8 / 0.161 · 5.0 / 0.176 · 4.8 |

Saturated, ρ < 1 (sending phase): coded share at δ = 0.5 / 1.6 / 5 / 16 / 50.

| carrier | S0 | S1 | S2 |
|---|---|---|---|
| Auto | 0.087 / 0.099 / 0.100 / 0.101 / 0.104 | 0.087 / **0.022** / **0.028** / 0.067 / 0.104 | 0.087 / **0.034** / **0.055** / 0.095 / 0.104 |
| Realtime | 0.131 / 0.142 / 0.147 / 0.150 / 0.151 | 0.131 / **0.030** / **0.043** / 0.106 / 0.151 | 0.131 / **0.053** / **0.088** / 0.138 / 0.151 |

### 6.3 Lines

| line | S0 | S1 | S2 |
|---|---|---|---|
| named points identical across shapes (saturated, ρ < 1) | holds | holds | holds |
| saturated: goodput and coded share monotone in δ, both carriers | holds | holds | holds |
| frames: coded share monotone, frame wait monotone (within the wall-clock noise) | holds | holds | holds |
| ρ < 1: coded share monotone in δ | holds | **fails** (dip to 0.022–0.043 between named points that read 0.087 and 0.15) | **fails** |

- **Why S1 and S2 dip at ρ < 1.** At ρ < 1 the turn is one symbol at every δ (the ρ conjunct), so at the Auto named
  point the latch barely binds (0.08). The turn-free term β·g·F then cuts harder between the named points than at
  either end: a brake stronger in the middle than at Auto. S0 has no such term and stays today's at ρ < 1.
- **What S1 buys at ρ = 1.** Up to +4 % goodput between the named points on the Realtime carrier (δ = 5: 82.3 against
  78.9) by cutting less of the repair the latch would cut. It is the same direction S0 already moves, not a new one.
- **The ρ < 1 completion.** Whether a lossy ρ < 1 object completes inside 20 s flips with δ and shape (the known
  abandonment DNF, `gate-realtime-goodput.md` §11.3); it is an outcome, not a reading, and is not scored.
- **Recommendation: S0.** It holds every line, it adds no term, and it removes the hint key: the turn quantum and the
  packer's hold are the only things that move. In-order delay falls and repair rises monotonically from Auto to
  Realtime on both carriers. Its limits: the brake between the named points still reads the turn (the latch at
  n_turn), so its strength there is the turn curve's (0.93 / 0.52 / 0.21 at 22 / 8 / 3 on c2), and at ρ < 1 nothing
  moves until the ρ conjunct goes.
- Single seed; dumps in `scratchpad/dk5/out-tbl1/`, reader `scratchpad/tblscripts/table.py` (not committed).

## 7. Owner's decision: S0 ships (2026-12-08)

S0 ships: the turn from the dial, today's latch at that turn, both named points unchanged. The full reading stays a
measured gauge; "derive the price of repair on a full path" is research (`full-term-research.md`). The S1/S2 code
and its test seam are removed from the branch; §6 and §8 keep their readings as the record.

## 8. The cut table, and why S1 showed less repair at Auto δ = 5 (a prototype defect)

The §6.2 rows for S1 and S2 were read on a prototype that applied the fractional cut at every seam: k at the
cadenced rate, k again at the taper bank's grant, and k again after the rate cache, so the repair kept was about k³,
not k. At the named points k ∈ {0, 1}, so the stacking is idempotent and every proof holds; between them it is not.
That is why the Auto hint at δ = 5 read LESS repair under S1 (coded 0.033) than under S0 (0.039) although S1's mean
cut is lower (0.48 against 0.52): S1 kept ≈ 0.52³ ≈ 0.14 of the law's rate on nearly every send, S0 kept 1 on 48 %
of sends and 0 on the rest. The fix (`bee946f5`) applies the fractional cut once, at the emission seam; the earlier
seams see only its whole part. Re-read with the fix, three seeds (42, 7, 1), saturated c2, ρ = 1; medians, per-seed
cut in brackets:

| hint | δ | S0 cut · coded · goodput · in-order | S1 cut · coded · goodput · in-order | S2 cut · coded · goodput · in-order |
|---|---|---|---|---|
| Auto | 1.6 | 0.929 (0.922–0.947) · 0.021 · 89.9 · 51.7 | 0.767 (0.765–0.767) · 0.030 · 89.2 · 46.9 | 0.643 (0.640–0.643) · 0.041 · 88.4 · 41.9 |
| Auto | 5 | 0.520 (0.515–0.522) · 0.043 · 88.2 · 39.2 | 0.484 (0.468–0.484) · 0.057 · 87.1 · 33.7 | 0.237 (0.236–0.242) · 0.084 · 84.8 · 32.5 |
| Auto | 16 | 0.208 (0.205–0.209) · 0.081 · 85.0 · 33.2 | 0.229 (0.226–0.234) · 0.085 · 84.9 · 32.5 | 0.098 (0.097–0.098) · 0.100 · 83.6 · 31.7 |
| Realtime | 1.6 | 0.627 (0.625–0.628) · 0.039 · 83.6 · 46.2 | 0.701 (0.697–0.704) · 0.054 · 82.4 · 42.3 | 0.565 (0.562–0.569) · 0.076 · 80.8 · 32.9 |
| Realtime | 5 | 0.265 (0.263–0.268) · 0.105 · 78.7 · 30.8 | 0.482 (0.475–0.485) · 0.089 · 79.9 · 32.1 | 0.240 (0.239–0.242) · 0.123 · 77.3 · 32.1 |
| Realtime | 16 | 0.101 (0.098–0.102) · 0.139 · 76.0 · 30.8 | 0.204 (0.201–0.205) · 0.129 · 76.8 · 31.3 | 0.069 (0.069–0.070) · 0.150 · 75.1 · 31.5 |

- With the cut applied once, repair now follows the mean cut in every row: a lower cut gives more repair and less
  goodput (S1 against S0 at Auto δ = 5: cut 0.48 against 0.52, coded 0.057 against 0.043).
- The S1 delay cost quoted from §6.2 (Realtime δ = 5: 30.7 → 43.3 ms) was mostly the compounding: with the fix S1
  reads 32.1 ms against S0's 30.8.
- The S0 rows are unchanged by the fix (k ∈ {0, 1} at every δ under S0).
- Raw: `scratchpad/dk5/out-cutq/` (fixed), `out-tbl1/` (§6.2, the compounded prototype), reader
  `scratchpad/tblscripts/cut.py`.

## 9. The shipped form (S0) on the final head: proof and the in-between rows on three seeds

**Proof** (head `097970f1`, base `ae029e3b` = main + the test): all 30 cells byte-identical to main (Bulk, Auto,
Realtime at their own δ; ρ = 1 and ρ < 1; N = 1 and 2; lossy and saturated c2; `RWM_DIAG=0`; the legacy machine).
Witness: `spare_bind` 1.000 (Auto c2) and 0.006 (Realtime c2), as on main.

**In-between rows**, c2, seeds 42 / 7 / 1 (medians; per-seed ranges in brackets), S0 against main at the same δ
(base `a387f8d6` = main + `sim_brake_dial`):

| hint | δ | turn | goodput S0 · main | coded S0 · main | in-order ms S0 · main | `spare_bind` S0 · main | frame wait ms S0 · main |
|---|---|---|---|---|---|---|---|
| Auto | 1.6 | 22 | 89.9 (89.8–90.0) · 90.6 | 0.021 · 0.012 | 51.7 · 49.7 | 0.929 · 0.994–1.000 | 14.4 · 14.5 |
| Auto | 5 | 8 | 88.2 (87.9–88.7) · 90.5 | 0.043 · 0.012 | 39.2 · 47.4 | 0.520 · 0.996–1.000 | 11.6 · 14.2 |
| Auto | 16 | 3 | 85.0 (84.9–85.4) · 90.5 | 0.081 · 0.012 | 33.2 · 49.1 | 0.205–0.209 · 1.000 | 8.0 · 14.2 |
| Realtime | 1.6 | 22 | 83.6 (82.5–83.8) · 75.1 | 0.039 · 0.150 | 46.2 · 31.2 | 0.627 · 0.005 | 7.4 · 4.9 |
| Realtime | 5 | 8 | 78.7 (78.5–78.9) · 74.6 | 0.105 · 0.153 | 30.8 · 30.6 | 0.265 · 0.005 | 4.6 · 4.9 |
| Realtime | 16 | 3 | 76.0 (75.8–76.0) · 74.6 | 0.139 · 0.156 | 30.8 · 29.2 | 0.101 · 0.005 | 4.7 · 4.9 |

- On main the in-between rows are the hint's machine at another δ: 64-symbol turns at the Auto hint (repair cut
  everywhere), one-symbol turns at the Realtime hint (repair kept everywhere). S0 replaces that step by the turn
  curve: on both hints repair rises and goodput falls monotonically from δ = 0.5 to 50, and the two hints agree in
  direction at every δ (they still differ by the symbol size).
- At ρ < 1 S0 moves nothing (one-symbol turns at every δ): coded share 0.10–0.11 (Auto hint) and 0.15 (Realtime hint)
  at every δ, as on main. Whether a lossy ρ < 1 object completes inside 20 s varies by seed (the known abandonment DNF).
- Frame wait is the wall-clock frame cell (noise ±1–4 ms between seeds); read as direction only.
- In-order delay is a direction only (the sim's delay witness failed on this cell family).
- Raw: `scratchpad/dk5/out-fin3/` (S0), `out-bse/` (main), reader `scratchpad/tblscripts/seeds.py`.
- **VM registration draft:** `reg-brake-dial.md`.

## 10. VM result (session `brake-dial-1`, 2026-12-09): MERGE-OK, and the Auto δ = 5 finding

The named points hold on the VM (stages Iα, Iʀ, Iρ: S identical to main), and every S row echoes its turn. The one
miss is stage MA (Auto hint, δ = 5, c2, n = 12 per arm): two BDFINDINGs, both outside the registered sim bands.

| reading (medians) | sim S0 · main (§9) | VM S · B |
|---|---|---|
| coded share | 0.043 · 0.012 (×3.6; band 1.8–6) | 0.0796 · 0.0053 (×15.2) |
| `spare_bind` | 0.520 · 0.996–1.000 | 0.414 · 0.992 |
| goodput, Mbit/s | 88.2 · 90.5 (×0.975; band 0.94–0.995) | 83.2 · 89.6 (×0.929) |
| in-order ms | 39.2 · 47.4 | 38.6 · 44.3 |
| law rate `[SPAN] rr` (S) | | 0.108 |
| proactive share Δpslot/Δsrc (S · B) | | 0.0825 · 0.001 |
| `[TRUTH]` loss · GSO factor (S · B) | ε = 0.0253 per packet | 0.0252 · 5.1, 0.0251 · 6.4 |

Why the sim under-predicted the ratio (read from the rows; the mechanism is not tested):
- **The ratio splits into two misses:** 15.2 = 3.6 × (0.0796/0.043) × (0.012/0.0053) = 3.6 × 1.85 × 2.26.
- **The larger factor, 2.26, is main's coded share.** Main's denominator is half the sim's (0.0053 against 0.012), while main's
  latch binds equally in both (≈ 0.99). The band was a ratio, so a smaller residual repair on main is read as more
  repair let through by S.
- **The other factor, 1.85, is S's own repair**, and it has two parts:
  - The cut is weaker on the VM: `spare_bind` 0.41 against the sim's 0.52, so the law's rate passes on 59 % of the reads instead of 48 %, a factor of 1.22.
  - The law's rate is higher: the coded share over the unlatched share is 0.136 on the VM and about 0.09 in the sim, a factor of about 1.5. This fits the loss the law sees. The VM loses whole skbs, about 5 datagrams each (GSO), so a datagram loss burst is about 5 times the sim's per-packet GE run at the same ε. Larger bursts raise the rate the law asks for. This is the same input mismatch the vm-knee plan's registered model line corrects for (σ² scaled by the GSO factor).
- **The goodput finding is the repair finding:** goodput ≈ link / (1 + D·coded) gives (1 + 0.0053)/(1 + 0.0796) = 0.931,
  against 0.929 measured. No other cost shows, and S's in-order delay stays lower (38.6 against 44.3 ms), as in the sim.

For the full-path research, the sim's δ = 5 Auto cut (0.52) is about 0.1 too strong for the VM, and the sim's per-packet
loss understates the law's rate on a GSO path. The vm-knee session reads both directly (`bind`, `gso`, r_pro).
Raw: `scratchpad/rjres/bd/` (score.txt, `ma/diag-ld/`).
