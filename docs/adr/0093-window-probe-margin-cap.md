# ADR-0093: Cap the substrate window at its probe margin, paired with the intake law

## Status: Proposed (2026-12-16). Derivation: paper §8.4, "The probe-margin cap". Ships only together with ADR-0092 (the intake's sojourn law), as one change: `docs/derivations/latency-fix-impl.md`. Roadmap `rel-law-window-cap`. Release 0.1 waits on it (owner: 0.1 waits for the latency fix).

## Context

- **Where the delay is.** Under a saturating download on the release soak topology (20 + 10 Mbit/s, 40 / 80 ms RTprop), most of the delay sits on each path's wire, not in the TUN intake: 100–250 ms per path, and a receiver in-order hold of 110–140 ms that follows it (`docs/derivations/latency-fix/delay-residual.md`).
- **What admits it.** `bbr_rs`'s window reads 4.7–9.5 BDP. Startup never exits on a held source (quinn's app-limited bit, v1's full-pipe test), Startup and ProbeBw add the receiver's ACK bursts (e, A), and b̂ over-reads (ledger K10). Fixing b̂ alone moves nothing: A grows to fill the window (`latency-fix/window-diagnosis.md`).
- **Why the bug route is not enough.** `bbr_rs` keeps v1's windows but not v1's pacer, so its window is the only brake. At honest inputs it still admits 1 BDP + A of wire queue.
- **The record.** `sender-queue-law.md` (Q-S5) gave up a brake below the window: W1.2 A cost −1.9 to −8.5 % at c2. It rested on the wire queue being ≤ b̂·m̂ + A ≈ 12 ms, which holds at c2/c8 and fails here.

## Decision

1. **The window.** Per path, W_i = min(W_i^v1, g(θ_i)·b̂_i·m̂_i + W_min), with g(θ) = 5/4 + θ·(2/ln 2 − 5/4) and θ_i = clamp((b̂_i(r)/b̂_i(r−1) − 1)/(1/4), 0, 1), updated per round.
   - 5/4 is BBR's ProbeBw up-probe gain, 2/ln 2 its Startup gain, and the 1/4 its full-pipe growth threshold (all cited, Linux `tcp_bbr.c`). W_min is v1's 4-packet floor, added.
   - In steady state θ = 0 and the cap is the ProbeBw window: W = (5/4)·b̂·m̂ + W_min, the form measured on the VM. A leaves the steady-state window.
   - While b̂ grows ≥ 25 % per round, the gain is Startup's, so the ramp after idle runs at Startup's pace. This is one continuous expression, with no count and no mode.
   - No cap before the first b̂ and m̂ sample (ADR-0061: no static default).
2. **It reads no δ, ρ or hint.** It bounds the wire queue at the probe's need and pushes an overload back to the intake, where ADR-0092 prices it with δ. One δ seat per queue; W1.2 A's δ-priced brake stays withdrawn.
3. **One change with ADR-0092.** Each law alone fails: the cap alone moves the queue into the unlawed intake (590–655 ms on unlimited rows), and the intake law alone never fires while the wire takes the queue. They are registered and merged together, with the cap as its own commit and gauge.
4. **Class.** A law change (it changes the window law), not a fix branch. The release binary changes (`binid: expected-change`).

## Consequences

- **Measured on the soak rig (steady-state form, VM1, n = 2).** The wire queue falls to 0–14 ms (from 92–233 ms on held rows, 35–90 on unlimited); Startup exits on held rows; goodput is at or above main on every saturated row; held-row ping p50 82–94 ms (from 90–410).
- **Stability is regime-dependent, and c2 is predicted to fail.** By §8.4's loop map the cap keeps the link only if (5/4)·m̂ + W_min/L ≥ R̄₀.
  - On the jitter-free soak legs R̄₀/m̂ ≈ 1.01–1.08, which holds.
  - On the stored c2 rows that carry no standing queue (P stage, 29 row groups) R̄₀/m̂ is 1.48–2.51, so the margin is 0.52–0.87, below 1 on every group.
  - The regime variable is R̄₀/m̂, which grows with jitter over delay and with ACK delay.
  - A screen with the steady-state form on the saturated c2 sim cells runs before anything is built, and its registered prediction is a contraction.
  - If it contracts, this form does not ship. The fix is a loop-excess term with its own derivation (a loop time read under load contains the cap's own queue), not a larger gain. The per-regime trade goes to the owner with the screen's numbers.
- **Every row moves.** A window change reaches every perf cell, so it needs an off-Bulk core VM session (offbulk-v3, A R P M) beside the kernel-TUN rig. The engine sim's base-vs-candidate identity traces move with it (quinn's pacer reads the window); the cap's commit lists every moved cell with the cap's gauges, and nothing is re-captured.
- **What it does not fix.** The reorder hold at capacity (R 32–45 ms on unlimited rows under the cap) is its own finding. Startup's 2×W_init floor, Startup's e, and b̂'s over-read stay separate fix branches; under the cap they matter less.
- **The hand-off gate reads the capped window.** β = 1.25·cwnd/srtt·L/s now follows a window near 1.3 BDP instead of the held 2·W_init (K15).
