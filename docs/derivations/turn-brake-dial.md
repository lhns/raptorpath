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
- **The seams** (the A′ review's list), each through the one clamp `x ↦ x.min(x·k)` when the gate is on (the gate-off
  arm keeps its Copa-cwnd `min(·, spare)`):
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
